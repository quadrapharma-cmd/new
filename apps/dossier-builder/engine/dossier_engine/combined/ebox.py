"""Stage 11 — the dossier handed to eBOX's full program, for any country it serves.

The desk's program makes a combined file ready for Egypt. eBOX's full program (`app/`: the store, the export, the review desk,
the missing items by party) knows every authority it has a pack for: Egypt, the EU, the Gulf, the US, and other countries. This
stage makes one of its dossiers from this work folder — the authority's pack chosen by the country (`dossier.json → ectd.country`,
Egypt when none is said), the product's case as `ctdzip.profile_of` reads it, every document of the CTD folder (the corrected
copy where a correction was made, and the product information this program wrote) placed in the item of that authority whose
headings hold it — and then, for any country but Egypt, asks the full program for that authority's outputs as a working copy: the
CTD folders and, where the authority takes one, its eCTD sequence with its validation, all marked «not for submission», never
recorded (exporter `_working_copy`). Egypt's three outputs are the eCTD stage's own (ectd, ectd40, ctdzip): no second copy of them
is made, and ebox.json counts what is still missing from the store's own gate. A document that no item of that authority takes,
or one its matrix does not ask for in this case, is named in ebox.json, never dropped silently. ebox.json is written; the full
program's own folder is `ebox/`, removed after the review (`release`: the outputs the delivery takes are kept in ebox-out/)."""
import dataclasses
import re
import shutil
from pathlib import Path

from .. import packs
from ..app.store import Store, StoreError
from ..app import exporter
from ..writers.ectd40 import Profile40
from .common import Work, say
from .ctdzip import biological, pack_of, profile_of
from .ectd import eda_hit, eda_m1, eda_number
from .ectd40 import IG_ZIP

KEPT = 'ebox-out'                                         # another country's outputs, kept after eBOX's store is removed
EG_LAYOUT = 'Module 1 - EG layout'                        # a Module 1 received in Egypt's own layout (ectd.Builder.eg_received)


def documents(w, built=True):
    """(node, file, title, substance, meta) for every document of the CTD folder, the corrected copy where there is one, the
    product information the corrections stage wrote, (built) what the build stage wrote for a missing item (built.json), each
    with the item it was written for, what the owner supplied for an open item (supplied.json, by the item's slot), and what he
    placed beside an item's own in the review (page_edits.json `extra`, by the item's slot) — as his edits in the review left
    each (ectd.json `page_edits`): one he took out of its item is not here, one whose pages he took out or turned is its edited
    copy in the sequence (meta `edited`, and the pages of the file received that stay)."""
    plan = w.load('plan.json')
    folder = Path(w.load('assembled.json')['folder'])
    fixed = w.load('fixed.json', {}) or {}
    edits = edited_of(w)
    out = []

    def mine(doc, key):
        """The document as his edits left it: None (taken out of its item), or with its edited copy."""
        e = (edits or {}).get(key)
        if not e:
            return doc
        if e.get('removed'):
            return None
        return dict(doc, file=e['file'], meta={**doc['meta'], 'edited': True, **({'pages': e['pages']} if e.get('pages') else {})})
    for d in plan['docs']:
        f = (fixed.get('docs') or {}).get(d['path'])
        src = Path(f['pdf']) if f else folder / d['path']
        m = re.search(r'/3\.2\.S ([^/]+)/', d['path'])
        out.append(mine({'node': d['ctd'], 'file': src, 'title': re.sub(rf"^{re.escape(d['ctd'])}\s+", '', d['title']),
                         'substance': m.group(1) if m else None, 'meta': {}, 'path': d['path']}, d['path']))
    for p in fixed.get('pi') or []:
        out.append(mine({'node': '1.3.1', 'file': Path(p['pdf']), 'title': p.get('title') or 'Product information', 'substance': None,
                         'meta': {'pi_type': p.get('type'), 'lang': p.get('lang')}, 'path': p['pdf']}, key_in(w, p['pdf'])))
    for b in (w.load('built.json', []) or []) if built else []:
        out.append(mine({'node': b['node'], 'file': Path(b['pdf']), 'title': b['title'], 'substance': b.get('substance'),
                         'meta': {'built': b.get('how'), 'draft_unsigned': bool(b.get('sign')), 'redo': b.get('redo')},
                         'path': b['pdf'], 'req': b['req']}, key_in(w, b['pdf'])))
    for x in [x for x in w.load('supplied.json', []) or [] if x.get('state', 'ready') == 'ready']:   # the owner's, through the steps
        out.append(mine({'node': x['node'], 'file': Path(x['pdf']), 'title': x['title'], 'substance': x.get('substance'),
                         'meta': {'supplied': x.get('name')}, 'path': x['pdf'], 'slot': x['slot']}, key_in(w, x['pdf'])))
    for x in beside_of(w) if edits is not None else []:  # placed beside an item's own in the review (what the eCTD stage placed)
        out.append(mine({'node': x['node'], 'file': x['file'], 'title': x['title'], 'substance': x.get('substance'),
                         'meta': {x['why']: True}, 'path': str(x['file']), 'slot': x['item']}, key_in(w, x['file'])))
    return [x for x in out if x]


def key_in(w, path):
    """A file's key in his edits in the review: its path in the work folder (ectd.Builder.key_of)."""
    try:
        return Path(path).resolve().relative_to(Path(w.root).resolve()).as_posix()
    except ValueError:
        return str(path)


def edited_of(w):
    """His edits in the review as the eCTD stage applied them (ectd.json `page_edits`): {key: {removed, file: the edited copy in
    the sequence, pages: the pages of the file received that stay}}; None before the eCTD stage has run."""
    e = w.load('ectd.json')
    if not isinstance(e, dict):
        return None
    seq = Path(e.get('sequence') or '')
    out = {}
    for k, x in (e.get('page_edits') or {}).items():
        if not isinstance(x, dict) or x.get('state') != 'applied':
            continue
        if x.get('removed'):
            out[k] = {'removed': True}
        elif x.get('hrefs') and (seq / x['hrefs'][0]).is_file():
            out[k] = {'removed': False, 'file': seq / x['hrefs'][0], 'pages': x.get('pages')}
    return out


def beside_of(w):
    """The documents he placed beside an item's own in the review (page_edits.json `extra`) that the eCTD stage placed (those it
    could not are in ectd.json `extra_out`): {item, node, title, substance, file, why: moved | added}. Pages he moved are the
    document the stage made of them (work/edits/<id>.pdf)."""
    pe, e = w.load('page_edits.json', {}) or {}, w.load('ectd.json', {}) or {}
    gone = [x for x in e.get('extra_out') or [] if isinstance(x, dict)]
    out_ = {(x.get('item'), x.get('node'), x.get('title')) for x in gone}
    ids = {x.get('id') for x in gone if x.get('id')}
    out = []
    for x in pe.get('extra') or []:
        if not isinstance(x, dict) or not all(isinstance(x.get(k), str) and x[k].strip() for k in ('node', 'title', 'item')):
            continue
        xid = re.sub(r'[^A-Za-z0-9_-]', '', str(x.get('id') or ''))[:60]
        if isinstance(x.get('from'), str) and x['from'].strip():
            if not xid:
                continue
            f = Path(w.root) / 'edits' / f'{xid}.pdf'
        elif isinstance(x.get('pdf'), str) and x['pdf'].strip():
            f = Path(x['pdf']) if Path(x['pdf']).is_absolute() else Path(w.root) / x['pdf']
        else:
            continue
        if (xid and xid in ids) or (x['item'], x['node'], x['title'].strip()) in out_ or (x['item'], x['node'], x['title']) in out_ \
                or not f.is_file():
            continue
        out.append({'item': x['item'], 'node': x['node'], 'title': x['title'].strip(), 'substance': x.get('substance'), 'file': f,
                    'why': 'moved' if x.get('why') == 'moved' or x.get('from') else 'added'})
    return out


def slot_of_req(slots, doc):
    """The item a built document was written for: its requirement, and its substance where the item is one a substance."""
    mine = [s for s in slots if s.req_id == doc['req']]
    per = [s for s in mine if s.item and s.item.get('name') == doc.get('substance')]
    return (per or [s for s in mine if not s.item] or mine or [None])[0]


# the product information the program writes (the corrections stage, fixed.json `pi`), each kind in the item the pack keeps for it
# where the pack has one for it that applies to this dossier: EDA's biological pack keeps the SmPC, the English insert (imported:
# B1-05; local: B1-10) and the Arabic insert (B1-06) in items of their own, all at 1.3.1. A kind with no item of its own (the
# labelling texts), or a pack with one item for all of it (NTA065's M1-09): where its node takes it (slot_for).
PI_ITEMS = {('spc', None): ('B1-04',), ('pl', 'en'): ('B1-05', 'B1-10'), ('pl', 'ar'): ('B1-06',)}


def slot_for_pi(slots, doc):
    """The item a product-information document the program wrote goes to: the first of its kind's own items (PI_ITEMS) that
    applies to this dossier; else where its node takes it (slot_for)."""
    m = doc.get('meta') or {}
    for r in PI_ITEMS.get((m.get('pi_type'), m.get('lang'))) or PI_ITEMS.get((m.get('pi_type'), None)) or ():
        s = next((x for x in slots if x.req_id == r and x.active), None)
        if s:
            return s
    return slot_for(slots, doc)


def slot_for(slots, doc):
    node = doc['node']
    while True:
        cands = [s for s in slots if node in s.ectd or s.ctd.split(' (')[0] == node]
        if cands or node.count('.') <= 1:
            break
        node = node.rsplit('.', 1)[0]
    return by_substance(cands, doc)


def by_substance(cands, doc):
    """Of the items a document may go to, its own: where they are one per substance, the substance's it is a document of (none when
    it says no substance of theirs: a Module 1 document has no substance folder), else the first."""
    if any(s.item for s in cands):
        per = [s for s in cands if s.item and s.item['name'] == doc['substance']]
        cands = per or [s for s in cands if not s.item]
    return cands[0] if cands else None


def eg_of(w, E, meta, built=True):
    """What placing a Module 1 received in Egypt's own layout takes («Module 1 - EG layout as received»: each document under EDA's
    own number), for EDA's pack only — the one the sequence reads those numbers from (ctdzip.pack_of): EDA's numbers and their items
    (ectd.eda_m1), the EG Module 1's elements, Claude's decisions on its documents (dossier.json → ectd.m1) and the items whose
    received documents a document written or supplied for them takes the place of, as in the sequence (`newer`: not a substance's own
    item; built=False: what the build stage wrote is not counted) — {requirement: 'written' | 'supplied'}. None for another pack."""
    if meta['id'] != pack_of(E):
        return None
    from ..writers.ectd32 import Profile32
    from .common import PROFILE_EG
    newer = {}
    for x, how in ([(x, 'written') for x in w.load('built.json', []) or []] if built else []) + \
            [(x, 'supplied') for x in w.load('supplied.json', []) or [] if x.get('node') and x.get('state', 'ready') == 'ready']:
        if '@' not in str(x.get('item', '')):
            newer.setdefault(x.get('req') or str(x.get('item', '')).split('@')[0], how)
    return {'items': eda_m1(E), 'rows': Profile32(PROFILE_EG).m1, 'newer': newer,
            'over': {x['from']: x for x in (E.get('m1') or []) if isinstance(x, dict) and x.get('from')}}


def eg_slot(slots, doc, eg):
    """The item a document of a Module 1 received in Egypt's own layout goes to: the EDA item its number names — the one the
    sequence puts it in (ectd.eda_hit), else a Module 1 item numbered so with no element in the EG Module 1 (NP.CAPP.065's CEP,
    1.2.4.3: in 3.2.R) —, a substance's own where that item is one per substance (by_substance). By the EG element of the same number
    it went elsewhere: EDA's 1.2.2.1 is the CADC certificate of a rolling submission, not the letter of attorney at the element
    1.2.2.1; its 1.2.1 the composition, not the application form at 1.2.1; its 1.2.4.2 the API makers' GMP, not the licence holder's
    declaration at 1.2.4.2 (a real dossier, 15/12: 37 of its documents in items not theirs, each with the kind rule's objection).
    → (slot or None, the requirement)."""
    num = eda_number(doc['node'])
    hit = eda_hit(eg['items'], num, doc['title'], eg['rows'])
    named = list(dict.fromkeys([r for r, _ in eg['items'].get(num, [])]
                               + [s.req_id for s in slots if str(s.module) == '1' and num in packs.numbers(s.ctd)]))
    req = hit[0] if hit else named[0] if named else None
    if not req:
        return None, None
    return by_substance([s for s in slots if s.req_id == req], doc), req


def make(w, country=None, root=None, built=True):
    """eBOX's dossier made from this work folder in its own store (root: <work>/ebox), every document placed in its item:
    {st, did, pk, meta, country, root, placed, unplaced, not_asked}. built=False: without what the build stage wrote (the build
    stage asks this dossier what is missing)."""
    dec = w.load('dossier.json', {}) or {}
    E = dec.get('ectd') or {}
    env = E.get('envelope') or {}
    country = (country or E.get('country') or (w.load('country.json', {}) or {}).get('code') or 'EG').upper()      # the desk's choice: country.json
    meta = packs.for_country(country, biological=biological(E))          # a biological: the authority's biological pack, where it has one
    if not meta:
        raise SystemExit(f'لا توجد جهة رقابية للدولة {country} في البرنامج.')
    root = Path(root or w.root / 'ebox')
    if root.exists():
        shutil.rmtree(root)
    st = Store(root)
    prof = profile_of(env, E)
    pdict = dataclasses.asdict(prof)
    pk = st.pack(meta['id'])
    if not pk.egypt:                                      # Egypt's licence kinds are Egypt's own: elsewhere the product is the company's
        pdict.update(licence='own')
    prod = E.get('product') or {}
    product = {'name': prod.get('product-name') or env.get('invented_name', ''), 'dosageform': prod.get('dosageform', ''),
               'manufacturer': prod.get('manufacturer') or E.get('manufacturer', ''), 'indication': E.get('indication')}
    envelope = {'application_uuid': env.get('identifier'), 'applicant': env.get('applicant'), 'invented_name': env.get('invented_name'),
                'inn': env.get('inn') or [], 'marketing': env.get('marketing', 'local'), 'tracking': env.get('tracking', ''),
                'country': country, 'submission_type': env.get('submission_type', 'maa'), 'description': env.get('description', '')}
    name = (dec.get('names') or {}).get('product') or env.get('invented_name') or 'Dossier'
    say(f'إنشاء الملف في برنامج eBOX الكامل: {name} — {pk.authority["name"]["ar"] if isinstance(pk.authority.get("name"), dict) else meta["id"]}')
    try:
        did = st.create_dossier(name, pdict, product, envelope, pack=meta['id'])
    except (StoreError, ValueError) as ex:                # the case as read does not fit this authority's own rules: say it, take its defaults
        say(f'بيانات الحالة لا تناسب قواعد هذه الجهة ({ex}); أُخذت القيم الافتراضية.')
        pdict = dataclasses.asdict(type(prof)(apis=prof.apis))
        did = st.create_dossier(name, pdict, product, envelope, pack=meta['id'])
    slots = st.slots(did)
    placed, unplaced, not_asked, replaced = [], [], [], []
    docs = documents(w, built=built)
    # a company document written again (build redo: the received one is not valid as it is) takes the received one's place
    redone = {s.slot_id for s in (slot_of_req(slots, d) for d in docs if d['meta'].get('redo')) if s}
    swapped = swapped_of(w)                               # and a file of the owner's given in a received document's place
    # a Module 1 received in Egypt's own layout: each document in the EDA item its number names (eg_slot), where the sequence puts it
    eg = eg_of(w, E, meta, built) if any(d['path'].startswith(EG_LAYOUT) for d in docs) else None
    for doc in docs:
        req = filed = None
        o = (eg['over'].get(doc['path']) or {}) if eg else {}
        if doc.get('slot'):
            s = next((x for x in slots if x.slot_id == doc['slot']), None)
        elif doc.get('req'):
            s = slot_of_req(slots, doc)
        elif doc['meta'].get('pi_type'):
            s = slot_for_pi(slots, doc)
        elif eg and doc['path'].startswith(EG_LAYOUT) and not o.get('node') and not o.get('skip'):
            s, req = eg_slot(slots, doc, eg)
            filed = eda_number(doc['node']) if s else None   # the company's own filing: the kind rule does not overrule it (store.filed_here)
        else:                                             # Claude's place for it (set_m1_leaf) or his «skip»: where its node takes it
            s = slot_for(slots, doc)
        if doc['path'] in swapped:
            replaced.append({'node': doc['node'], 'title': doc['title'], 'item': s.slot_id if s else None, 'by': 'supplied'})
            continue
        if s and s.slot_id in redone and not doc.get('req'):
            replaced.append({'node': doc['node'], 'title': doc['title'], 'item': s.slot_id})
            continue
        if req and s and req in eg['newer']:              # what was written or supplied for its item takes its place, as in the sequence
            replaced.append({'node': doc['node'], 'title': doc['title'], 'item': s.slot_id,
                             **({'by': 'supplied'} if eg['newer'][req] == 'supplied' else {})})
            continue
        if not s:
            unplaced.append({'node': doc['node'], 'title': doc['title'], 'from': doc['path']})
            continue
        if not s.active:
            not_asked.append({'node': doc['node'], 'title': doc['title'], 'item': s.ctd, 'level': s.level})
            continue
        try:
            st.add_document(did, s.slot_id, Path(doc['file']).name, Path(doc['file']).read_bytes(), title=doc['title'],
                            meta={**doc['meta'], 'filed': filed} if filed else doc['meta'])
            placed.append({'node': doc['node'], 'item': s.slot_id, 'path': doc['path']})
        except StoreError as ex:
            unplaced.append({'node': doc['node'], 'title': doc['title'], 'from': doc['path'], 'refused': ex.args[0] if ex.args else str(ex)})
    # his «غير منطبق» (the desk's list): the copy no longer asks for those items — the board, what is missing by party and the
    # review leave them out, said with his reason. An item that holds a document of the dossier is not waived: it is there.
    held = {p['item'] for p in placed}
    waived = st.set_waived(did, {s: r for s, r in w.waived().items() if s not in held}) if w.waived() else {}
    say(f'المستندات في بنود الجهة: {len(placed)} · بلا بند: {len(unplaced)} · لا يطلبها جدول الجهة لهذه الحالة: {len(not_asked)}'
        + (f' · حلّ محلها ما كُتب من جديد: {len(replaced)}' if replaced else '')
        + (f' · غير منطبقة بقرار صاحب الملف: {len(waived)}' if waived else ''))
    return {'st': st, 'did': did, 'pk': pk, 'meta': meta, 'country': country, 'root': root, 'placed': placed, 'unplaced': unplaced,
            'not_asked': not_asked, 'replaced': replaced, 'waived': waived, 'held': held_of(w, slots, placed)}


def swapped_of(w):
    """The documents of the CTD folder (their plan paths) that a file of the owner's takes the place of (build.py supply
    --replace: supplied.json `replace`), each with its item's slot."""
    return {p: x.get('item') for x in w.load('supplied.json', []) or [] if x.get('state', 'ready') == 'ready' and x.get('node')
            for p in x.get('replace') or []}


def held_of(w, slots, placed):
    """Each item that holds documents of the CTD folder (received, or their corrected copy), with its place and those documents'
    plan paths: what a file of the owner's may take the place of once eBOX's store is removed (build.py supply --replace)."""
    plan = {d['path'] for d in (w.load('plan.json', {}) or {}).get('docs') or []}
    by = {s.slot_id: s for s in slots}
    out = {}
    for p in placed:
        s = by.get(p['item'])
        if not s or p.get('path') not in plan:
            continue
        x = out.setdefault(s.slot_id, {'req': s.req_id, 'ctd': s.ctd, 'node': (list(s.ectd or []) or [s.ctd or ''])[0],
                                       'substance': (s.item or {}).get('name') if isinstance(s.item, dict) else None,
                                       'title': (s.title or {}).get('ar'), 'en': (s.title or {}).get('en'), 'doc_class': s.doc_class,
                                       'paths': []})
        x['paths'].append(p['path'])
    return out


def run(work, country=None):
    w = work if isinstance(work, Work) else Work(work)
    if (w.root / KEPT).exists():                          # another country's outputs from an earlier run: never mixed with this one's
        shutil.rmtree(w.root / KEPT)
    m = make(w, country)
    st, did, pk, meta, country, root = m['st'], m['did'], m['pk'], m['meta'], m['country'], m['root']
    placed, unplaced, not_asked = m['placed'], m['unplaced'], m['not_asked']
    out = {'country': country, 'pack': meta['id'], 'dossier': did, 'store': str(root), 'placed': len(placed), 'unplaced': unplaced,
           'not_asked': not_asked, 'replaced': m.get('replaced') or [], 'held': m['held']}
    if country == 'EG':                                   # Egypt's three outputs are the eCTD stage's own: no second copy of them
        out.update(missing_required=len(st.gate(did).get('missing_required') or []), files={}, validation={}, report=None,
                   skipped={}, working_copy=False)
    else:
        say('نسخة العمل بمخرجات الجهة كلها، مع التحقق')
        res = exporter.export(st, did, list(pk.outputs_for(country)), True, {}, Profile40(), IG_ZIP, working=True)
        base = Path(st.root) / 'exports' / did / res['id']
        out.update(missing_required=res['missing_required'], files={k: str(base / Path(v).name) for k, v in res['downloads'].items()},
                   validation=res.get('validation') or {}, report=str(base / 'validation-report.html') if res.get('report') else None,
                   skipped=(res.get('ectd') or {}).get('skipped') or {}, working_copy=True)
    files = out['files']
    w.save('ebox.json', out)
    vs = ' · '.join(f"{k}: {'مطابق' if v['ok'] else 'غير مطابق'} ({v['counts'].get('fail', 0)} راسبة)" for k, v in out['validation'].items())
    say((f"مخرجات {country}: {', '.join(files)}" if files else 'مخرجات مصر الثلاث هي مخرجات مرحلة eCTD نفسها')
        + (f' · {vs}' if vs else '') + f" · بنود مطلوبة ناقصة: {out['missing_required']}")
    return out


def release(work):
    """After the review nothing reads eBOX's store (a copy of every document and, for another country, its working copy's
    folders): the outputs the delivery takes (another country's working copies and their validation report) are moved to
    ebox-out/, and the store is removed. ebox.json says so (`store` none). Returns ebox.json."""
    w = work if isinstance(work, Work) else Work(work)
    eb = w.load('ebox.json')
    if not eb or not eb.get('store') or not Path(eb['store']).exists():
        return eb
    keep = w.root / KEPT
    if keep.exists():
        shutil.rmtree(keep)
    moved = {}
    for k, f in list((eb.get('files') or {}).items()) + [('report', eb.get('report'))]:
        if f and Path(f).exists():
            keep.mkdir(parents=True, exist_ok=True)
            moved[k] = str(shutil.move(f, keep / Path(f).name))
    shutil.rmtree(eb['store'], ignore_errors=True)
    eb.update(files={k: v for k, v in moved.items() if k != 'report'}, report=moved.get('report'), store=None)
    w.save('ebox.json', eb)
    say('حُذفت نسخة برنامج eBOX الكامل من الملف بعد المراجعة' + (f"؛ بقيت مخرجات {eb['country']} في {KEPT}/" if moved else ''))
    return eb
