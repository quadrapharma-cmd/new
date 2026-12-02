"""Step 4's technical part (his words of 2/12: «أشتغل أنا على الملف بنفسي ... البرنامج أستخدمه بس في الحاجات الفنية: بناء الـ eCTD والـ
XML والفحص»). Claude reads, cuts, names and places every document himself and writes PLACEMENT.json ([{key, file, title}]: the
list's item key, the prepared file, its title). The program then makes the authority's dossier for the case in his sheet, puts
each document in its item, writes the CTD folders and the authority's eCTD sequences with their XML, and validates them. Its record
(OUT/dossier.json) is the page's fourth tab: each item's document or what it still waits for, the outputs, the checks.

    python3 sheet/dossier.py SHEET.json LIST.json PLACEMENT.json OUT [--inputs INPUTS.json] [--final]

Without --final it is a working copy (marked «not for submission», whatever is missing); with --final the authority's gate decides,
and a dossier the gate stops is said so and given as a working copy. INPUTS.json (inputs/<sheet>, as the page saves it) carries his
word on each item: an item the authority's rules require and he exempted is not counted as missing but said apart — it takes a
justification in its place (Claude writes it from his reason and places it), or the gate stops the final dossier all the same."""
import argparse
import dataclasses
import datetime
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import requirements as R  # noqa: E402   (it puts the engine and desk/ on the path)

from dossier_engine.app import exporter  # noqa: E402
from dossier_engine.app.store import Store, StoreError  # noqa: E402
from dossier_engine.combined.ectd40 import IG_ZIP  # noqa: E402
from dossier_engine.writers.ectd40 import Profile40  # noqa: E402

SUBMISSION = {'new': 'maa', 'renewal': 'renewal', 'sample': 'maa'}       # a variation: its class's type (var-pac-n … var-pac-ii), from the list


def pages(path):
    try:
        from pypdf import PdfReader
        return len(PdfReader(str(path)).pages) if str(path).lower().endswith('.pdf') else None
    except Exception:                                      # a file pypdf cannot open is said by the store's own checks
        return None


def build(sheet, lst, placement, out, final=False, at=None, inputs=None):
    sheet = R.unwrap(sheet)
    choices = (R.unwrap(inputs) or {}).get('choices') or {} if inputs else {}
    out = Path(out)
    if (out / 'store').exists():
        shutil.rmtree(out / 'store')
    prof, pack, meta, notes = R.case_of(sheet)
    makers = [m for m in sheet.get('manufacturers') or [] if (m.get('name') or '').strip()]
    finished = next((m['name'] for m in makers if m.get('role') == 'finished'), makers[0]['name'] if makers else '')
    country = (sheet.get('country') or 'EG').upper()
    product = {'name': sheet.get('name') or '', 'dosageform': sheet.get('dosage_form') or '', 'manufacturer': finished, 'indication': None}
    envelope = {'applicant': sheet.get('applicant') or '', 'invented_name': sheet.get('name') or '',
                'inn': [s['name'] for s in sheet.get('substances') or [] if s.get('name')], 'marketing': 'local', 'tracking': '',
                'country': country, 'description': '',
                'submission_type': ((lst.get('case') or {}).get('variation') or {}).get('submission_type') or SUBMISSION.get(sheet.get('submission'), 'maa')}
    st = Store(out / 'store')
    try:
        did = st.create_dossier(sheet.get('name') or 'Dossier', dataclasses.asdict(prof), product, envelope, pack=meta['id'])
    except (StoreError, ValueError):                       # a value the authority's envelope does not take: its default, said
        envelope['submission_type'] = 'maa'
        notes.append('نوع الطلب لا يُكتب في غلاف eCTD لهذه الهيئة كما هو؛ كُتب «طلب تسجيل».')
        did = st.create_dossier(sheet.get('name') or 'Dossier', dataclasses.asdict(prof), product, envelope, pack=meta['id'])
    by_key = {i['key']: i for i in lst['items']}
    placed, refused = [], []
    for p in placement:
        it = by_key.get(p.get('key'))
        f = Path(p.get('file') or '')
        if not it or not f.is_file():
            refused.append({'key': p.get('key'), 'file': f.name, 'why': 'لا بند بهذا المفتاح في القائمة.' if not it else 'الملف غير موجود.'})
            continue
        try:
            st.add_document(did, it['slot'], f.name, f.read_bytes(), title=p.get('title') or it['title_en'] or it['title_ar'])
            placed.append({'key': it['key'], 'ctd': it['ctd'], 'title': p.get('title') or it['title_ar'], 'file': f.name, 'pages': pages(f),
                           'size': f.stat().st_size})
        except StoreError as ex:
            refused.append({'key': it['key'], 'ctd': it['ctd'], 'file': f.name, 'why': ex.args[0] if ex.args else str(ex)})
    gate = st.gate(did)
    working, stopped = not final, None
    variation = (lst.get('case') or {}).get('variation') or {}
    sub = {'mode': variation['mode']} if variation.get('mode') else {}     # a variation's sequence says single or grouping (EG-PF-E04)
    try:
        res = exporter.export(st, did, list(pack.outputs_for(country)), True, sub, Profile40(), IG_ZIP, working=working)
    except exporter.ExportError as ex:                     # the gate stops a submission: said, and a working copy all the same
        stopped = {'code': getattr(ex, 'code', None), 'ar': getattr(ex, 'ar', None) or str(ex)}
        working = True
        res = exporter.export(st, did, list(pack.outputs_for(country)), True, sub, Profile40(), IG_ZIP, working=True)
    base = Path(st.root) / 'exports' / did / res['id']
    outputs = {}
    for k, v in (res.get('downloads') or {}).items():
        src = base / Path(v).name
        if src.exists():
            dst = out / src.name
            shutil.copyfile(src, dst)
            outputs[k] = dst.name
    by_slot = {i['slot']: i for i in lst['items']}
    missing, exempted = [], []
    for m in gate.get('missing_required') or []:                        # the gate names the items by their slot
        sid = m if isinstance(m, str) else (m.get('slot_id') or m.get('slot'))
        if variation and sid not in by_slot:                            # a variation asks only its own list's items
            continue
        it = by_slot.get(sid) or {}
        row = {'key': it.get('key'), 'slot': sid, 'ctd': it.get('ctd'), 'title': it.get('title_ar') or sid}
        mine = choices.get(it.get('key')) or {}
        if mine.get('choice') == 'exempt':                              # his word: the rules require it, he says not here
            exempted.append(dict(row, reason=mine.get('reason')))
        else:
            missing.append(row)
    if exempted:
        notes.append(f'أعفيتَ {len(exempted)} من البنود التي تطلبها قواعد الهيئة في هذه الحالة؛ يوضع مكان كلٍّ منها خطاب مبرر يكتبه Claude بسببك، '
                     'وإلا أوقف فحص الهيئة الملف النهائي.')
    record = {'sheet': sheet.get('id'), 'made_at': at or datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
              'final': not working, 'stopped': stopped, 'notes': notes, 'placed': placed, 'refused': refused, 'missing': missing, 'exempted': exempted,
              'outputs': outputs, 'drive': {},
              'validation': {k: {'ok': bool(v.get('ok')), 'fail': (v.get('counts') or {}).get('fail', 0), 'warn': (v.get('counts') or {}).get('warn', 0)}
                             for k, v in (res.get('validation') or {}).items()}}
    (out / 'dossier.json').write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding='utf-8')
    return record


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('sheet'); ap.add_argument('list'); ap.add_argument('placement'); ap.add_argument('out')
    ap.add_argument('--inputs')
    ap.add_argument('--final', action='store_true')
    a = ap.parse_args(argv)
    rd = lambda p: json.loads(Path(p).read_text(encoding='utf-8'))      # noqa: E731
    Path(a.out).mkdir(parents=True, exist_ok=True)
    rec = build(rd(a.sheet), rd(a.list), rd(a.placement), a.out, final=a.final, inputs=rd(a.inputs) if a.inputs else None)
    v = ', '.join(f"{k}: {'ok' if x['ok'] else 'fail'} ({x['fail']})" for k, x in rec['validation'].items())
    print(f"placed {len(rec['placed'])}, refused {len(rec['refused'])}, missing required {len(rec['missing'])}, exempted by him {len(rec['exempted'])}, "
          f"outputs {sorted(rec['outputs'])}"
          f"{', ' + v if v else ''}{' — STOPPED: ' + rec['stopped']['ar'] if rec['stopped'] else ''}", file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
