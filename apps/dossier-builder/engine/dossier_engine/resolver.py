"""Requirement resolver (02-LOGIC §5.1): profile + pack -> slots with reasons."""
from dataclasses import dataclass, field
from . import expr, materials
from .packs import number

LEVEL_RANK = {'NR': 0, 'O': 1, 'R': 2}


@dataclass
class Slot:
    req_id: str
    slot_id: str            # req_id or req_id@<api key>
    level: str              # R / O / NR / NA
    title: dict
    ctd: str
    doc_class: str
    module: int
    ectd: list = field(default_factory=list)   # eCTD 3.2.2 nodes (m1/eg or ICH)
    item: dict = None       # the API this slot is for (per-API expansion)
    reasons: list = field(default_factory=list)   # [{en, ar, source}]
    flags: list = field(default_factory=list)     # ASSUMPTION, CONFIRM_APPLICABILITY…

    @property
    def active(self):
        return self.level in ('R', 'O')

    def to_dict(self):
        return {k: getattr(self, k) for k in
                ('req_id', 'slot_id', 'level', 'title', 'ctd', 'ectd', 'doc_class', 'module', 'item', 'reasons', 'flags')}


def _cell_level(cell, env):
    if isinstance(cell, str):
        return cell, None
    for case in cell['cases']:
        if 'when' not in case or expr.evaluate(case['when'], env):
            return case['level'], case
    raise ValueError('no default case')  # pragma: no cover (lint forbids it)


def resolve(profile, pack, validate=True, today=None):
    if validate:
        profile.validate(today=today, pack=pack)
    env = profile.env(pack)
    col, col_assumed = profile.column()
    m1_note = pack.meta.get('module1_note')              # {when, en, ar}: said on every Module 1 item while the condition holds
    if m1_note and m1_note.get('when') and not expr.evaluate(m1_note['when'], env):
        m1_note = None
    slots = []
    apienv = {a.key: _api_env(a, pack) for a in profile.apis}
    for r in pack.requirements:
        base = dict(req_id=r['id'], title=r['title'], ctd=number(r),
                    doc_class=r['doc_class'], module=r['module'],
                    ectd=list(r['ectd']['nodes']))
        src = '; '.join(r['sources'])
        flags = ['ASSUMPTION_LOCAL_INNOVATOR'] if col_assumed and pack.egypt and not pack.meta.get('biological') else []
        if r.get('confirm_applicability'):
            flags.append('CONFIRM_APPLICABILITY')
        if not expr.evaluate(r['applies'], env):
            slots.append(Slot(slot_id=r['id'], level='NA', flags=flags, reasons=[{
                'en': f"Does not apply to this product ({r['applies']})."
                      + (f" Condition: {r['condition_note']}" if r.get('condition_note') else ''),
                'ar': 'لا ينطبق على هذا المنتج'
                      + (f" — الشرط: {r['condition_note']}" if r.get('condition_note') else '.'),
                'rule': r['applies'], 'source': src}], **base))
            continue
        level, case = _cell_level(r['required'][col], env)
        why = case.get('when') if case else None
        mx, cell = pack.matrix_name(), (r.get('matrix') or {}).get(col, level)
        reasons = [{'en': f"{mx['en']} column {col}: {cell}" + (f" (case: {why})" if why else ''),
                    'ar': f"{mx['ar']} العمود {col}: {cell}", 'source': src}]
        if case and case.get('reason'):
            reasons.append({**case['reason'], 'source': case.get('provenance', src), 'rule': why})
        if level in ('R', 'O'):                # where the source gives the section and not who needs it, the item says so: its own note, the
            note = (case or {}).get('note') or r.get('level_note') or (m1_note if r['module'] == 1 else None)      # case's, or the pack's for Module 1
            if note:
                reasons.append({'en': note['en'], 'ar': note['ar'], 'source': src, 'note': True})
                flags.append('CONFIRM_LEVEL')
        per = r.get('per')
        if not per:
            slots.append(Slot(slot_id=r['id'], level=level, reasons=reasons, flags=flags, **base))
            continue
        items = [a for a in profile.apis
                 if 'where' not in per or expr.evaluate(per['where'], {**env, **apienv[a.key]})]
        for a in items:
            ienv = {**env, **apienv[a.key]}
            lvl, rs, fl = level, list(reasons), list(flags)
            for c in r.get('item_cases', []):
                if expr.evaluate(c['when'], ienv):
                    if lvl != 'NR' and c['level'] != lvl:
                        lvl = c['level']
                        rs.append({**c.get('reason', {}), 'rule': c['when'], 'source': c.get('source', src)})
                        if c.get('provenance') == 'ASSUMPTION':
                            fl.append('ASSUMPTION')
                    if lvl != 'NR' and c.get('note'):           # what this case asks of the item at its level (a brief description …)
                        rs.append({**c['note'], 'rule': c['when'], 'source': c.get('source', src), 'note': True})
                    break
            slots.append(Slot(slot_id=f"{r['id']}@{a.key}", level=lvl, item=dict(apienv[a.key]),
                              reasons=rs, flags=fl, **base))
    return materials.annotate(slots, profile, pack)


def _api_env(a, pack=None):
    """The API's names for the pack's expressions: its name, manufacturer and option, and whether it is atypical (materials.py:
    the authority's list, or the dossier's word that the authority accepted it) with the basis."""
    c = materials.classify_api(a, pack) if pack is not None else {'class': 'typical', 'basis': ''}
    out = {'name': a.name, 'manufacturer': a.manufacturer, 'option': a.option, 'atypical': c['class'] == 'atypical',
           'atypical_basis': c['basis']}
    if getattr(a, 'substance', ''):
        out['substance'] = a.substance
    return out


OWNER = 'OWNER_DECISION'                   # the flag of an item the dossier's owner said does not apply (waive)


def waive(slots, waived):
    """The items the dossier's owner said do not apply to it ({slot_id: his reason} — the desk's «غير منطبق», given with his
    reason): each is NA from then on, his reason said last (the latest word on the item: the checklist shows it), flagged
    OWNER_DECISION. Only an item the matrix asks for (R or O); one it does not ask for stays as the matrix has it."""
    for s in slots:
        if s.slot_id not in (waived or {}) or not s.active:
            continue
        why = str(waived[s.slot_id] or '').strip()
        s.level = 'NA'
        s.reasons.append({'en': 'Not applicable by the decision of the dossier\'s owner' + (f': {why}' if why else '.'),
                          'ar': 'غير منطبق بقرار صاحب الملف' + (f': {why}' if why else '.'), 'source': 'owner'})
        s.flags.append(OWNER)
    return slots


def summary(slots):
    out = {'R': 0, 'O': 0, 'NR': 0, 'NA': 0}
    for s in slots:
        out[s.level] += 1
    return out


def diff(old, new):
    """02-LOGIC §5.3: added / removed / changed slots between two resolutions."""
    o = {s.slot_id: s for s in old if s.active}
    n = {s.slot_id: s for s in new if s.active}
    return {
        'added': sorted(set(n) - set(o)),
        'removed': sorted(set(o) - set(n)),
        'changed': sorted(k for k in set(o) & set(n) if o[k].level != n[k].level),
    }
