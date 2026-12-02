"""The reading register (his words of 2/12: «عايز انت اللي تعمل اي عمليات قراية و فهم و تقرا كامل الصفحات لاستخراج كافة المعلومات ...
مش عايز معلومة واحدة تهرب منك»). Claude reads every page himself; this keeps what he read exact: each file with its pages, each
document in its pages with its type, issuer, date, reference, stage and the facts it states. A file counts as read only when every
one of its pages belongs to a document (a blank page too, said so), and a fact is used later only with its file and pages.

    python3 sheet/readings.py check READINGS.json     # file by file: pages, pages read, missing; exit 1 while any is missing
    python3 sheet/readings.py add READINGS.json FILE.json   # one file's reading added, or put in place of that file's earlier one
    python3 sheet/readings.py new FILE [--name NAME] [--work DIR] [--out OUT.json]   # the reading to fill: every page listed, none read yet

READINGS.json: {"sheet": id, "files": [{"name", "pages": n | null, "how": "pictures" | "text" | "parsed" | "mixed",
"pending": optional words (a file read from its text while its pictures wait), "docs": [{"pages": "1-3, 5", "type": one of TYPES,
"title", "issuer", "date": "YYYY-MM-DD" | "YYYY-MM" | "YYYY", "ref", "stage": "final" | "preliminary" (an approval), "signed": bool,
"facts": {...}, "notes": [...]}]}]}. A specification (product_spec, api_spec) gives its tests as facts.tests [{test, limit, method}]; a
certificate of analysis its results as facts.results {test: result} (or its tests with a result each) — the tables of 3.2.P.5.1/5.4 and
3.2.S.4.1/4.4 are written from them, and two specifications of one product are compared test by test."""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from topdf import OFFICE  # noqa: E402

TYPES = {'registration_licence', 'variation', 'price_approval', 'composition', 'api_coa', 'product_coa', 'product_spec',
         'stability_decision', 'stability_data', 'fee_receipt', 'smpc', 'leaflet', 'artwork', 'method', 'validation', 'chromatograms',
         'cep', 'dmf', 'api_gmp', 'import_approval', 'gmp_certificate', 'manufacturing_licence', 'toll_licence', 'commercial_register',
         'contract', 'inspection_report', 'pv_approval', 'reference', 'manufacturing_method', 'batch_record', 'letter', 'api_spec',
         'api_process', 'packaging_spec', 'power_of_attorney', 'development', 'api_stability', 'other_report', 'cpp', 'authority_query', 'blank', 'other'}
VARIATIONS = {'source_added', 'source_renamed', 'composition_change', 'site_transfer'}
DATE = re.compile(r'^\d{4}(-\d{2}(-\d{2})?)?$')


def unwrap(doc):
    return {**doc['data'], 'id': doc.get('id')} if isinstance(doc, dict) and isinstance(doc.get('data'), dict) else (doc or {})


def pages_of(spec):
    """«1-3, 5» → {1, 2, 3, 5}; None or «» → an empty set."""
    out = set()
    for part in re.split(r'[,،]', str(spec or '')):
        part = part.strip().replace('–', '-')
        if not part:
            continue
        a, _, b = part.partition('-')
        if not a.strip().isdigit() or (b and not b.strip().isdigit()):
            raise ValueError(f'pages «{spec}»: «{part}» is not a page or a range')
        lo, hi = int(a), int(b or a)
        if hi < lo:
            raise ValueError(f'pages «{spec}»: {lo}-{hi} runs backwards')
        out.update(range(lo, hi + 1))
    return out


def docs(readings, type=None):
    """(file, doc) for every document read, in the files' order; of one type when asked."""
    for f in unwrap(readings).get('files') or []:
        for d in f.get('docs') or []:
            if type is None or d.get('type') == type:
                yield f, d


def problems(readings):
    """What is wrong with the register itself, in plain words; [] when it is sound."""
    out = []
    for f in unwrap(readings).get('files') or []:
        name = f.get('name') or '?'
        n = f.get('pages')
        for d in f.get('docs') or []:
            t = d.get('type')
            if t not in TYPES:
                out.append(f'{name}: type «{t}» is not one of {sorted(TYPES)}')
            if t == 'variation' and (d.get('facts') or {}).get('kind') not in VARIATIONS:
                out.append(f"{name} p{d.get('pages')}: a variation's kind must be one of {sorted(VARIATIONS)}")
            if t in ('registration_licence', 'variation', 'price_approval', 'stability_decision') and d.get('stage') not in ('final', 'preliminary'):
                out.append(f"{name} p{d.get('pages')}: an approval says its stage (final or preliminary)")
            if d.get('date') and not DATE.match(str(d['date'])):
                out.append(f"{name} p{d.get('pages')}: date «{d['date']}» is not YYYY-MM-DD, YYYY-MM or YYYY")
            try:
                ps = pages_of(d.get('pages'))
            except ValueError as ex:
                out.append(f'{name}: {ex}')
                continue
            if n and ps and max(ps) > n:
                out.append(f"{name}: pages «{d.get('pages')}» go past its {n} pages")
    return out


def coverage(readings):
    """File by file: its pages, the pages its documents account for, those missing, and whether it is read — the check that no page
    was skipped. A file whose pages are not known (read from a text that carries no page breaks) is read only as text: said so."""
    out = []
    for f in unwrap(readings).get('files') or []:
        n = f.get('pages')
        seen = set()
        for d in f.get('docs') or []:
            try:
                seen |= pages_of(d.get('pages'))
            except ValueError:
                pass
        missing = sorted(set(range(1, n + 1)) - seen) if n else []
        out.append({'file': f.get('name'), 'pages': n, 'read': len(seen & set(range(1, (n or 0) + 1))) if n else None,
                    'missing': missing, 'how': f.get('how'), 'pending': f.get('pending'),
                    'complete': bool(n) and not missing and not f.get('pending')})
    return out


IMAGES = {'.png', '.jpg', '.jpeg', '.webp', '.tif', '.tiff', '.bmp', '.gif'}
ARCHIVES = {'.zip', '.rar', '.7z', '.tar', '.gz', '.tgz'}


def pdf_pages(path):
    """[(page, has_text)] for a PDF: a page carries text when it has at least 30 characters that are not spaces."""
    from pypdf import PdfReader
    out = []
    for n, pg in enumerate(PdfReader(str(path)).pages, 1):
        try:
            txt = pg.extract_text() or ''
        except Exception:                                   # a page whose text cannot be taken is read as a picture
            txt = ''
        out.append((n, len(re.sub(r'\s', '', txt)) >= 30))
    return out


def spans(ns):
    """[1, 2, 3, 5] → «1-3, 5»."""
    out, ns = [], sorted(ns)
    for n in ns:
        if out and n == out[-1][1] + 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return ', '.join(f'{a}-{b}' if a != b else str(a) for a, b in out)


def new(path, name=None, work=None):
    """[the reading to fill for the file — one entry, or one per file inside an archive]: every page listed with whether it carries text or
    must be read as a picture, and no document yet, so the file stays «not read» until every page belongs to a document."""
    path = Path(path)
    name = name or path.name
    ext = path.suffix.lower()
    work = Path(work) if work else path.parent / (path.name + '.work')
    if ext in ARCHIVES:                                       # every file inside, each its own reading («archive / inner»)
        import subprocess
        dest = work / 'unpacked'
        dest.mkdir(parents=True, exist_ok=True)
        r = subprocess.run(['bsdtar', '-xf', str(path), '-C', str(dest)], capture_output=True, text=True)
        if r.returncode != 0:
            return [{'name': name, 'path': str(path), 'pages': None, 'how': None, 'docs': [], 'pending': f'لم يُفتح الأرشيف: {r.stderr.strip()[:200]}'}]
        out = []
        for inner in sorted(p for p in dest.rglob('*') if p.is_file()):
            out += new(inner, f'{name} / {inner.relative_to(dest).as_posix()}', work / 'inner' / inner.relative_to(dest).as_posix())
        return out
    entry = {'name': name, 'path': str(path), 'docs': []}
    src = path
    if ext in OFFICE:
        import topdf
        try:
            src = topdf.convert(path, work)
            entry['converted'] = str(src)
        except RuntimeError as ex:
            return [{**entry, 'pages': None, 'how': None, 'pending': f'لم يُحوَّل إلى PDF: {ex}'}]
    if src.suffix.lower() == '.pdf':
        try:
            pages = pdf_pages(src)
        except Exception as ex:
            return [{**entry, 'pages': None, 'how': None, 'pending': f'لم يُفتح الملف: {ex}'}]
        text = [n for n, t in pages if t]
        pics = [n for n, t in pages if not t]
        entry.update(pages=len(pages), how='text' if not pics else 'pictures' if not text else 'mixed',
                     text_pages=spans(text), picture_pages=spans(pics))
        return [entry]
    if ext in IMAGES:
        n = 1
        try:
            from PIL import Image
            with Image.open(path) as im:
                n = getattr(im, 'n_frames', 1)
        except Exception:
            pass
        return [{**entry, 'pages': n, 'how': 'pictures', 'text_pages': '', 'picture_pages': spans(range(1, n + 1))}]
    return [{**entry, 'pages': None, 'how': None, 'pending': f'نوع الملف «{ext or "بلا امتداد"}» لا يُقرأ هنا؛ يُقرأ بغير البرنامج ويُقال ذلك.'}]


def add(readings, entry):
    """(the register with one file's reading added — or put in place of the same file's earlier reading —, replaced or not)."""
    r = unwrap(readings) if readings else {}
    files = [f for f in r.get('files') or [] if f.get('name') != entry.get('name')]
    replaced = len(files) != len(r.get('files') or [])
    return {**{k: v for k, v in r.items() if k != 'id'}, 'files': files + [entry]}, replaced


def complete(readings):
    return all(c['complete'] for c in coverage(readings)) and not problems(readings)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('check').add_argument('readings')
    ad = sub.add_parser('add')
    ad.add_argument('readings')
    ad.add_argument('entry')
    nw = sub.add_parser('new')
    nw.add_argument('file')
    nw.add_argument('--name')
    nw.add_argument('--work')
    nw.add_argument('--out')
    a = ap.parse_args(argv)
    if a.cmd == 'new':
        entries = new(a.file, a.name, a.work)
        for e in entries:
            print(f"{e['name']} | pages {e['pages']} | {e.get('how')} | text {e.get('text_pages') or '-'} | pictures {e.get('picture_pages') or '-'}"
                  + (f" | {e['pending']}" if e.get('pending') else ''))
        if a.out:
            Path(a.out).write_text(json.dumps(entries if len(entries) > 1 else entries[0], ensure_ascii=False, indent=1), encoding='utf-8')
        return 0
    if a.cmd == 'add':
        f = Path(a.readings)
        entry = json.loads(Path(a.entry).read_text(encoding='utf-8'))
        r, replaced = add(json.loads(f.read_text(encoding='utf-8')) if f.exists() else {}, entry)
        bad = problems({'files': [entry]})
        for p in bad:
            print('PROBLEM', p)
        if bad:
            return 2                                       # a broken reading is not put in the register
        f.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding='utf-8')
        c = coverage({'files': [entry]})[0]
        print(f"{'replaced' if replaced else 'added'}: {c['file']} | pages {c['pages']} | read {c['read']} | "
              + ('read' if c['complete'] else 'PENDING: ' + c['pending'] if c['pending'] else f"MISSING pages {c['missing']}"))
        return 0
    r = json.loads(Path(a.readings).read_text(encoding='utf-8'))
    for p in problems(r):
        print('PROBLEM', p)
    for c in coverage(r):
        state = 'read' if c['complete'] else ('PENDING: ' + c['pending'] if c['pending'] else f"MISSING pages {c['missing']}")
        print(f"{c['file']} | pages {c['pages']} | read {c['read']} | {c['how']} | {state}")
    return 0 if complete(r) else 1


if __name__ == '__main__':
    sys.exit(main())
