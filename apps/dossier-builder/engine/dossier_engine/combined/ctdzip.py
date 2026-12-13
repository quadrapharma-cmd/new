"""Stage 9c — the CTD One Submission package (ctd.zip): the CTD content numbered per NP.CAPP.065 v5, wrapped for the EDA
Marketing Authorization Submission Portal (EDREX NP.BioInn/CAPP.001 v1/2026, effective 20/12/2026), as the full program's
export writes it (`writers/ctd.py`: «Module N/NN section title/…», 00-navigator.html, 00-checklist.csv).

The documents are the eCTD sequence's own (the same files, byte for byte, as the 3.2.2 and 4.0 sequences). Each is given the
item of EDA's matrix whose eCTD headings hold it (`resolver.resolve` on the EDA pack, with the product's case read from the
dossier: the registration type gives local or imported, each drug substance and its manufacturer gives the per-substance
items of 3.2.S). A document whose heading the matrix marks «not required» or «not applicable» for this case is still put in
(the company gave it): the item is opened as optional, and the checklist says why. A document no item takes is named in
ctdzip.json and the report, never dropped silently. ctdzip.json is written; only the zip is kept (ctdzip/ctd.zip), not the folder
it was made from."""
import re
import shutil
import zipfile
from pathlib import Path

from .. import packs
from ..profile import Api, Profile
from ..resolver import OWNER, resolve, waive
from ..routes import route_of, specifics_of
from ..writers import ctd as wctd
from ..writers import ectd32
from ..writers.ectd40 import Profile40
from .common import Work, say
from .ectd40 import docs_of

PACK = 'eda.ctd.nta065.v5'
LICENCE = {v: k for k, v in ectd32.REG_TYPE.items()}


BIO_PACK = 'eda.bio.gl004.v5'

# The EDA MA Submission Portal instructions the package is wrapped for (published; effective 20/12/2026).
PORTAL = 'EDREX NP.BioInn/CAPP.001 v1/2026'
PORTAL_EFFECTIVE = '20/12/2026'


def portal_folder(env):
    """The MA Submission Portal's single root folder for this submission (EDREX NP.BioInn/CAPP.001 v1/2026, effective 20/12/2026, §5–6): the
    «regulatory activity» number and the «submission» suffix, e.g. 00_1. A new marketing-authorisation application (submission
    type «maa…») is the New Registration activity «00»; every other activity starts at «01» (§5.2). The program builds the
    initial/complete submission, so the suffix is «1»."""
    stype = str((env or {}).get('submission_type') or 'maa')
    return f"{'00' if stype.startswith('maa') else '01'}_1"


def biological(E):
    return ((E or {}).get('product_class') or {}).get('class') == 'biological'


def pack_of(E):
    """EDA's pack for this dossier: the biological products pack (EDREX.GL.Bioinn.004 v5) for a biological, else NP.CAPP.065's."""
    return BIO_PACK if biological(E) else PACK


def bio_extra(pc):
    """The biological pack's questions answered from the product's class (decide stage, set_product_class)."""
    return {'bio_type': pc.get('bio_type') or 'other', 'bio_pathway': 'reliance' if str(pc.get('pathway', '')).startswith('reliance') else
            pc.get('pathway') or 'normal', 'solvent': 'yes' if pc.get('solvent') else 'no',
            'albumin_stabilizer': 'yes' if pc.get('albumin_stabilizer') else 'no',
            'plasma_supplier_approved': 'no' if pc.get('plasma_supplier_approved') is False else 'yes',
            'ar_insert': 'exempt' if pc.get('ar_insert_exempt') else 'required'}


def profile_of(env, E):
    over = dict(E.get('ctd_profile') or {})                     # the dossier may say the case itself (dossier.json → ectd.ctd_profile)
    if env.get('submission_type') == 'renewal':                 # the renewal of a registration: the packs' re-registration items
        over.setdefault('activity', 're_registration')          # (NP.CAPP.065 1.1.7, 1.1.17.10, the inspection report; Bioinn.004's)
    form = (E.get('product') or {}).get('dosageform') or ''
    if form.strip():                                            # what its dosage form says, where the dossier does not say it itself:
        if 'admin_route' not in over:                           # else the profile's defaults, an oral tablet, are asked of a vaccine
            over['admin_route'] = route_of(form)['admin_route']    # for injection (a real dossier, 7/12)
        sp = specifics_of(form, solvent=bool((E.get('product_class') or {}).get('solvent')))
        if sp and 'dosage_specifics' not in over:
            over['dosage_specifics'] = sp
    if biological(E):                                           # a biological: its class's facts; an original or a biosimilar's column
        pc = E['product_class']
        over = {'biological': True, 'dossier_kind': 'generic' if pc.get('bio_type') == 'biosimilar' else 'innovator',
                **over, 'extra': {**bio_extra(pc), **(over.get('extra') or {})}}
    licence = over.pop('licence', None) or LICENCE.get(env.get('registration'), 'own')
    manuf = E.get('manufacturer', '')
    mats = E.get('materials') or {}                             # what the decide stage read of the materials (set_materials)
    said = mats.get('substances') or {}
    apis = [Api(name=name, manufacturer=(s or {}).get('manufacturer') or manuf, substance=(s or {}).get('substance') or '',
                atypical=(said.get(name) or {}).get('atypical') or '') for name, s in (E.get('substances') or {}).items()]
    excipients = [{k: e.get(k) for k in ('name', 'standard', 'novel', 'origin')} for e in mats.get('excipients') or []]
    return Profile(licence=licence, origin='imported' if licence.startswith('imported') else 'local', apis=apis,
                   **{'excipients': excipients, **{k: v for k, v in over.items() if k in Profile.__dataclass_fields__ and k != 'apis'}})


def place(slots, docs, E):
    """{slot_id: [files]} and the documents no item takes. A substance made by two makers is two items of each 3.2.S heading, one
    for each maker: a document goes to its own maker's (the sequence names both the substance and the maker on each of its
    documents, ectd.py). Found by the substance's name alone, the later maker's item took both makers' documents and the first
    maker's stayed empty (a real dossier, 6/12).
    Module 1 has such items too (a certificate of analysis from each maker), and the sequence names no substance on a Module 1
    document: one written or supplied for an item goes to that item (`Doc.slot`, which the eCTD stage records), and a received
    one goes to a maker's item only where the heading has no other item. With several makers nothing says whose a received one
    is: it stays unplaced, never guessed (a real dossier, 13/12: none of five certificates was placed, and each maker's item
    read as missing)."""
    subs, manuf = E.get('substances') or {}, E.get('manufacturer', '')
    key = lambda sub, mk: ((sub or '').strip().lower(), (mk or '').strip().lower())          # noqa: E731
    both = {key((s or {}).get('substance', name), (s or {}).get('manufacturer') or manuf): name for name, s in subs.items()}
    alone = {}                                                  # a substance of one maker: found by its name alone
    for name, s in subs.items():
        alone.setdefault(key((s or {}).get('substance', name), '')[0], []).append(name)
    files, unplaced = {}, []
    for d in docs:
        node = d.node
        cands = [s for s in slots if node in s.ectd]
        while not cands and node.count('.') > 1:                # 3.2.S.7.1 → 3.2.S.7: EDA's item holds the whole section
            node = node.rsplit('.', 1)[0]
            cands = [s for s in slots if node in s.ectd]
        if any(s.item for s in cands):
            k = key(d.substance, d.manufacturer)
            name = both.get(k) or (alone[k[0]][0] if len(alone.get(k[0]) or []) == 1 else None)
            per = [s for s in cands if s.item and s.item['name'] == name]
            if not per and d.slot:                              # a Module 1 document written or supplied for one maker's item: the
                per = [s for s in cands if s.slot_id == d.slot]     # sequence names no substance on it, the eCTD stage names its item
            if not per and not k[0] and len(cands) == 1:        # a received one that names no substance, where the heading's only
                per = cands                                     # item is one maker's: no other item could be its own
            cands = per or [s for s in cands if not s.item]
        if not cands:
            unplaced.append({'node': d.node, 'title': d.title, 'file': Path(d.file).name})
            continue
        s = cands[0]
        if not s.active:
            s.reasons.append({'en': f'Provided by the company, though the matrix marks it {s.level} for this case.',
                              'ar': 'قدّمته الشركة مع أن الجدول لا يطلبه لهذه الحالة.', 'source': PACK})
            s.level = 'O'
        title = re.sub(rf'^{re.escape(d.node)}\s+', '', d.title)          # the writer puts the item's number in front itself
        f = {'file': d.file, 'title': title}
        if d.node == '1.3.1' and d.pi_type:
            f['title'] = f'{title} ({d.pi_type}, {d.lang})'
        files.setdefault(s.slot_id, []).append(f)
    return files, unplaced


def copied_from(plan, files, root, seq):
    """{a document's name in the zip: the sequence's file it is a copy of}: the writer takes an item's files in the order of their
    dates (writers/ctd.py), and names them in that order in its plan."""
    out = {}
    for slot, paths in plan.items():
        for p, f in zip(paths, sorted(files.get(slot, []), key=lambda f: f.get('date', ''))):
            try:
                out[f'{root}/{p}'] = Path(f['file']).resolve().relative_to(Path(seq).resolve()).as_posix()
            except ValueError:
                continue
    return out


def run(work, rec=None):
    w = work if isinstance(work, Work) else Work(work)
    rec = rec or w.load('ectd.json')
    env = rec['envelope']
    E = (w.load('dossier.json', {}) or {}).get('ectd') or {}
    pk = packs.load(pack_of(E))
    slots = resolve(profile_of(env, E), pk, validate=False)
    docs = docs_of(rec, rec['sequence'], Profile40().v32)
    files, unplaced = place(slots, docs, E)
    waive(slots, {s: r for s, r in w.waived().items() if s not in files})      # his «غير منطبق»: not asked for, said why (one with
                                                                                # a document of the dossier is there, and stays)
    out_dir = w.root / 'ctdzip'
    if out_dir.exists():
        shutil.rmtree(out_dir)
    code = portal_folder(env)
    say('كتابة ملف CTD One Submission (ctd.zip) كما تستلمه الهيئة اليوم')
    r = wctd.write(out_dir, code, slots, files, nav_title=env.get('invented_name') or 'Dossier')
    root = Path(r['path'])
    zpath = w.root / 'ctdzip' / 'ctd.zip'
    with zipfile.ZipFile(zpath, 'w', zipfile.ZIP_DEFLATED) as z:
        for p in sorted(root.rglob('*')):
            if p.is_file():
                z.write(p, p.relative_to(root.parent).as_posix())
    shutil.rmtree(root)                                          # the zip is the output: the folder it was made from is a second copy
    req = [s for s in slots if s.level == 'R']
    out = {'zip': str(zpath), 'activity': code.split('_')[0], 'submission': code,
           'portal': PORTAL, 'portal_effective': PORTAL_EFFECTIVE,
           'documents': len(docs) - len(unplaced), 'unplaced': unplaced,
           'required': len(req), 'required_missing': [{'id': s.slot_id, 'ctd': s.ctd, 'en': s.title['en'], 'ar': s.title['ar']}
                                                      for s in req if s.slot_id in r['missing']],
           'waived': [{'id': s.slot_id, 'ctd': s.ctd, 'en': s.title['en'], 'ar': s.title['ar']} for s in slots if OWNER in s.flags],
           'files': len(r['files']),
           # each item's documents as the zip holds them (their names in it): the page opens one from the package it keeps
           'placed': {slot: [f'{root.name}/{p}' for p in paths] for slot, paths in (r.get('plan') or {}).items()},
           # each of them, the sequence's file it is a copy of (byte for byte): what a page he chose in the review is read against
           'from': copied_from(r.get('plan') or {}, files, root.name, rec['sequence'])}
    w.save('ctdzip.json', out)
    say(f"ctd.zip: المجلد الجذر «{code}» وفق بوابة تقديم طلبات التسجيل بالهيئة ({PORTAL}، تسري اعتبارًا من {PORTAL_EFFECTIVE}؛ رقم النشاط التنظيمي ورقم التقديم) · "
        f"{out['documents']} مستندًا في بنودها · بنود مطلوبة ناقصة: {len(out['required_missing'])} · "
        f"مستندات بلا بند: {len(unplaced)}" + (f" · غير منطبقة بقرار صاحب الملف: {len(out['waived'])}" if out['waived'] else ''))
    return out
