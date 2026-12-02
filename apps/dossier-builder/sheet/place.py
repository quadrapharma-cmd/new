"""Each paper put in its item, cut from the files by the pages the reading names (his words of 2/12: «زود النتايج اللي تقفل بيها نقاط و
تعمل منها مستندات»). After the run, every item with a paper found (ready or partial) gets one PDF: the pages its findings name, taken
from the files the readings list — a Word file made PDF first, a picture made a page — joined in order; an item the program wrote gets
its document as PDF. What cannot be cut is said with the reason (pages not known, a file whose path is not in the reading). The
placement is what dossier.py builds the dossier from.

    python3 sheet/place.py PRODUCT_DIR          # after run.py: PRODUCT_DIR/out/placed/*.pdf and PRODUCT_DIR/out/placement.json

placement.json: {"placed": [{key, file, title, ctd, sources}], "unplaced": [{key, ctd, title, why}]}; its "placed" is dossier.py's PLACEMENT."""
import json
import logging
import re
import sys
from pathlib import Path

logging.getLogger('pypdf').setLevel(logging.ERROR)      # a damaged cross-reference it mends is not his concern

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import readings as RD  # noqa: E402
import topdf  # noqa: E402

PLACE = ('ready', 'partial', 'written')


def safe(s):
    return re.sub(r'[^A-Za-z0-9.]+', '_', str(s or '')).strip('_') or 'item'


def as_pdf(path, work):
    """The file as a PDF to take pages from: itself, its conversion, or a picture made a page."""
    path = Path(path)
    ext = path.suffix.lower()
    if ext == '.pdf':
        return path
    if ext in topdf.OFFICE:
        return topdf.convert(path, work)
    if ext in RD.IMAGES:
        from PIL import Image
        out = Path(work) / (path.stem + '.pdf')
        out.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(path) as im:
            frames = []
            for i in range(getattr(im, 'n_frames', 1)):
                im.seek(i)
                frames.append(im.convert('RGB'))
            frames[0].save(out, save_all=True, append_images=frames[1:])
        return out
    raise RuntimeError(f'«{path.name}»: نوع لا يُجعل PDF')


def place(folder):
    """{'placed': [...], 'unplaced': [...]} for the product's items, with the cut PDFs in PRODUCT_DIR/out/placed."""
    from pypdf import PdfReader, PdfWriter
    folder = Path(folder)
    out = folder / 'out'
    lst = json.loads((out / 'list.json').read_text(encoding='utf-8'))
    findings = json.loads((out / 'findings.json').read_text(encoding='utf-8')).get('status') or {}
    rd = json.loads((folder / 'readings.json').read_text(encoding='utf-8'))
    files = {f.get('name'): f for f in RD.unwrap(rd).get('files') or []}
    dest, work = out / 'placed', out / 'placed' / '.work'
    work.mkdir(parents=True, exist_ok=True)
    for old in dest.glob('*.pdf'):                             # a run's placement is made whole each time
        old.unlink()
    cache, placed, unplaced = {}, [], []
    for i in lst.get('items') or []:
        st = (lst.get('status') or {}).get(i['key']) or {}
        if st.get('state') not in PLACE:
            continue
        title = i.get('title_en') or i.get('title_ar')
        name = f"{safe(i.get('ctd'))}-{i['key']}.pdf"
        if st['state'] == 'written':
            f0 = findings.get(i['key']) or {}
            made = [Path(p) for p in (f0.get('pdfs') or f0.get('files') or [])]        # its PDF when docs.py made one
            if not made:
                unplaced.append({'key': i['key'], 'ctd': i.get('ctd'), 'title': i.get('title_ar'), 'why': 'كتبه البرنامج ولم يُعثر على ملفه.'})
                continue
            try:
                pdf = as_pdf(made[0], work)
            except RuntimeError as ex:
                unplaced.append({'key': i['key'], 'ctd': i.get('ctd'), 'title': i.get('title_ar'), 'why': str(ex)})
                continue
            (dest / name).write_bytes(Path(pdf).read_bytes())
            placed.append({'key': i['key'], 'file': str(dest / name), 'title': title, 'ctd': i.get('ctd'),
                           'sources': [made[0].name] + ([f'وغيره: {", ".join(p.name for p in made[1:])}'] if len(made) > 1 else [])})
            continue
        w, used, why = PdfWriter(), [], []
        for s in st.get('sources') or []:
            f = files.get(s.get('name'))
            try:
                pages = RD.pages_of(s.get('pages'))
            except ValueError:
                pages = set()
            if not pages:
                why.append(f"«{s.get('name')}»، {s.get('pages') or 'بلا صفحات'}: صفحاته غير محددة")
                continue
            if not f or not (f.get('converted') or f.get('path')):
                why.append(f"«{s.get('name')}»: مسار الملف غير مسجل في القراءة")
                continue
            src = Path(f.get('converted') or f.get('path'))
            try:
                if str(src) not in cache:
                    cache[str(src)] = PdfReader(str(as_pdf(src, work)))
                r = cache[str(src)]
            except Exception as ex:                          # a file that cannot be opened is said, the others still cut
                why.append(f"«{s.get('name')}»: {ex}")
                continue
            for n in sorted(pages):
                if 1 <= n <= len(r.pages):
                    w.add_page(r.pages[n - 1])
            used.append(f"{s.get('name')} ص{s.get('pages')}")
        extra = [] if st['state'] == 'written' else [Path(x) for x in ((findings.get(i['key']) or {}).get('pdfs') or [])]
        for x in extra:                                       # a document written beside the item's papers (a commitment) goes after them
            try:
                r = PdfReader(str(x))
                for pg in r.pages:
                    w.add_page(pg)
                used.append(x.name)
            except Exception as ex:
                why.append(f'«{x.name}»: {ex}')
        if not used:
            none = 'يكتبه Claude من البيانات؛ لا ورقة تُقطع له حتى يُكتب.' if i.get('word') == 'make' else 'لا ورقة له في القراءة.'
            unplaced.append({'key': i['key'], 'ctd': i.get('ctd'), 'title': i.get('title_ar'), 'why': '؛ '.join(why) or none})
            continue
        with open(dest / name, 'wb') as fh:
            w.write(fh)
        placed.append({'key': i['key'], 'file': str(dest / name), 'title': title, 'ctd': i.get('ctd'), 'sources': used,
                       **({'not_cut': why} if why else {})})
    result = {'placed': placed, 'unplaced': unplaced}
    (out / 'placement.json').write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding='utf-8')
    return result


def main(argv=None):
    a = (argv if argv is not None else sys.argv[1:])
    if len(a) != 1:
        print(__doc__)
        return 2
    r = place(a[0])
    print(f"سُكّن {len(r['placed'])} بندًا في ملفاتها؛ لم يُسكَّن {len(r['unplaced'])}.")
    for u in r['unplaced']:
        print(f"- {u['ctd']} {u['title']}: {u['why']}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
