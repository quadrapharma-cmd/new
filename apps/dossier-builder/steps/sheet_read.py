#!/usr/bin/env python3
"""eBOX step by step: a link on his Google Drive read where it is, for the product sheet or the company sheet (STEPS.md §8).

His words of 6/12: «اي لينك لفولدر علي الدرايف ما يتمش احضاره الا لو اليوزر طلب انما يتم قرايته في مكانه و استخلاص البيانات منه و
المستندات اللي انت هتحتاجها في شغلك نزلها و اشتغل». The page asks for it with «اقرأه من مكانه»: a comment that wakes the session that
watches the page, and the request in the page's store (reads/<request id>, and the link's files as his connector listed them,
reads/<request id>/listing/0). The session reads the link where it is: it chooses the documents that hold the sheet's data, brings
those alone to this machine (by the shared link, whatever their size; else by his connector), reads them page by page, and writes
back what fills the sheet. Nothing of the files goes into the page. A product sheet's link is read once for the whole dossier (his
words of 7/12: «لازم اول قرايه بياناتها تتسجل عندك و تستخدمها طول الرحلة»): the same answer carries the data of the company the
dossier is made in the name of, which fills the company sheet by itself, and what was brought stays for the dossier's step 1.

  python3 steps/sheet_read.py plan   <dir>                                what is asked: the sheet, the link, its files, where it stands
  python3 steps/sheet_read.py fetch  <dir> <file id> […]                  the chosen documents by their shared link, into <dir>/fetch
  python3 steps/sheet_read.py take   <dir> <saved result> [<file id>] […] a document his connector gave (its saved result, the session's
                                                                          transcript, or the file's own bytes and its id)
  python3 steps/sheet_read.py text   <dir> <file id> [--pages a-b] [--no-ocr]
                                                                          its text page by page, <dir>/text/<file id>.txt (scans read by
                                                                          OCR); an archive opened into its files, each read by its id (<id>~<n>)
  python3 steps/sheet_read.py look   <dir> <file id> <page>               that page as a picture, <dir>/look/<file id>-<page>.png: a date, a
                                                                          number or a stamp the OCR left in doubt, read by the session itself
  python3 steps/sheet_read.py prompt <dir>                                what the sheet asks of a paper: the page's own words (the
                                                                          product's, then the company's for its `company`)
  python3 steps/sheet_read.py answer <dir> <answer.json>                  Claude's answer checked, and <dir>/done.json for the store

<dir> is one folder a request, <scratchpad>/reads/<request id>: ArtifactData `get` of `reads/<request id>` and of
`reads/<request id>/listing/0` with `out_dir: <dir>` puts the store's copies under it. A link the page could not list (`listed`
false) is listed by the session with his connector; the files it reads from it are then named in <dir>/listing.json
([{"id", "name"}]). Every line printed is one JSON object; a request that is not to be served now says why (exit 2)."""
import concurrent.futures
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(APP / 'engine'))
import driver  # noqa: E402
import drive_link  # noqa: E402

RID = re.compile(r'rd-[a-z0-9-]{6,40}')
DRIVE_ID = re.compile(r'[A-Za-z0-9_-]{10,}')
PAGE = HERE / 'index.html'
PROMPTS = {'product': 'PRODUCT_PROMPT', 'company': 'COMPANY_PROMPT'}
SHEET_AR = {'product': 'بيانات المستحضر', 'company': 'بيانات الشركة'}
MOST_OCR = 40                              # scanned pages read by OCR in one call; `--pages` for the others
SURE = 20.0                                # % of a page's words read with low confidence (under 70) up to which its reading stands
MOST_DONE = 200 * 1024                     # what is written back stays well inside a document of the store (256 KiB)
ARABIC = re.compile(r'[؀-ۿ]')
CO_ALSO = '''THE COMPANY
The same documents also give the data of the company this dossier is made in the name of: the applicant you named above, or the
holder when the documents name no applicant. Answer it too, as "company" beside the sheet's answer, in the shape of the company data
sheet below, from that company's own papers among the documents: its manufacturing licence or GMP certificate, the certificate of
pharmaceutical product, a letter on its letterhead, a power of attorney it signed. The papers of another company (an importer, a
distributor, a laboratory) are not its own. Give null for what its papers do not state, and "company": null when none of its papers
is among the documents.
'''


def say(obj, code=0):
    print(json.dumps(obj, ensure_ascii=False))
    return code


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def request_of(d):
    """(the request id, the request, its listing or None) from the store's copies under <dir>, or (None, why, None)."""
    d = Path(d)
    rid = d.name
    if not RID.fullmatch(rid):
        return None, f'the folder is named by the request id (rd-…): {d}', None
    req = driver.read(d / 'reads' / f'{rid}.json')
    if not isinstance(req, dict):
        return None, f'no copy of the request: ArtifactData get (collection reads, doc_id {rid}, out_dir {d})', None
    listing = driver.read(d / 'reads' / rid / 'listing' / '0.json')
    return rid, req, listing if isinstance(listing, dict) else None


def files_of(req, listing, d):
    """Every file the session may read for this request, by id: the page's listing (files and Google's own documents), what the
    session listed itself (<dir>/listing.json), and the link itself when it is one file."""
    out = {}
    rows = lambda v: [x for x in v if isinstance(x, dict) and DRIVE_ID.fullmatch(str(x.get('id') or ''))] if isinstance(v, list) else []  # noqa: E731
    for f in rows((listing or {}).get('files')):
        out[f['id']] = {'id': f['id'], 'name': str(f.get('name') or f['id']), 'size': f.get('size') if isinstance(f.get('size'), int) else None,
                        'path': f.get('path') or None, 'kind': 'file'}
    for g in rows((listing or {}).get('gdocs')):
        out[g['id']] = {'id': g['id'], 'name': str(g.get('name') or g['id']), 'size': None, 'path': g.get('path') or None, 'kind': 'google',
                        'mime': g.get('mime')}
    for f in rows(driver.read(Path(d) / 'listing.json')):
        out.setdefault(f['id'], {'id': f['id'], 'name': str(f.get('name') or f['id']), 'size': f.get('size') if isinstance(f.get('size'), int) else None,
                                 'path': f.get('path') or None, 'kind': 'file'})
    if req.get('kind') == 'file' and DRIVE_ID.fullmatch(str(req.get('id') or '')):
        out.setdefault(req['id'], {'id': req['id'], 'name': str(req.get('name') or req['id']), 'size': None, 'path': None, 'kind': 'file'})
    fetch = Path(d) / 'fetch'
    for m in sorted(fetch.glob('*.members.json')) if fetch.is_dir() else []:      # an archive of the link, opened here by `text`
        aid = m.name[:-len('.members.json')]
        if aid not in out:
            continue
        for x in driver.read(m) or []:
            if isinstance(x, dict) and re.fullmatch(re.escape(aid) + r'~\d{1,4}', str(x.get('id') or '')):
                out[x['id']] = {'id': x['id'], 'name': f"{out[aid]['name']} › {x.get('name')}"[:300], 'size': x.get('size'),
                                'path': out[aid]['path'], 'kind': 'member', 'of': aid}
    return out


def plan(d):
    rid, req, listing = request_of(d)
    if rid is None:
        return say({'error': req}, 1)
    st = req.get('state')
    head = {'request': rid, 'sheet': req.get('tab'), 'sheet_ar': SHEET_AR.get(req.get('tab')), 'kind': req.get('kind'), 'link': req.get('id'),
            'state': st, 'listed': bool(listing)}
    if req.get('tab') == 'product':                           # the same answer carries the company's data: the company sheet fills by itself
        head['also'] = 'company'
    if req.get('tab') == 'company' and req.get('dossier'):    # the company a dossier is made in the name of: its applicant, else its holder
        head['for'] = {'company': clean(req.get('company'), 200) or None, 'role': req.get('role') if req.get('role') in ('applicant', 'holder') else None}
    if req.get('tab') not in PROMPTS or not DRIVE_ID.fullmatch(str(req.get('id') or '')):
        return say(dict(head, then='refused', why='not a request of the page (its sheet or its link is not one the page writes)'), 2)
    if st == 'withdrawn':
        return say(dict(head, then='withdrawn', why='he withdrew the request in the page: read nothing, write nothing'), 2)
    if st in ('done', 'failed'):
        return say(dict(head, then='served', why=f'already {st}: a new press of his is a new request'), 2)
    files = files_of(req, listing, d)
    fetch = Path(d) / 'fetch'
    there = {i for i in files if (fetch / f'{i}.bin').is_file()}
    head.update(then='read', files=len(files), more=(listing or {}).get('more') or 0, here=sorted(there),
                list=None if listing or req.get('kind') == 'file' or (Path(d) / 'listing.json').is_file() else 'the page could not list it: list the link with the connector '
                '(search_files, parentId, every page, each subfolder), and name the files you read in <dir>/listing.json')
    say(head)
    for f in sorted(files.values(), key=lambda x: ((x['path'] or '').lower(), x['name'].lower())):
        say({'id': f['id'], 'kind': f['kind'], 'size': f['size'], 'path': f['path'], 'name': f['name']})
    return 0


def fetch(d, ids):
    rid, req, listing = request_of(d)
    if rid is None:
        return say({'error': req}, 1)
    files = files_of(req, listing, d)
    out = Path(d) / 'fetch'
    out.mkdir(parents=True, exist_ok=True)
    came = 0
    for i in ids:
        f = files.get(i)
        if not f:
            say({'id': i, 'refused': 'not a file of this link'})
            continue
        if f['kind'] == 'google':
            say({'id': i, 'refused': "a Google document: download_file_content with exportMimeType 'application/pdf', then take"})
            continue
        if f['kind'] == 'member' and not (out / f'{i}.bin').is_file():
            say({'id': i, 'refused': f"a file inside an archive: text {f['of']} opens it"})
            continue
        if (out / f'{i}.bin').is_file():
            came += 1
            say({'id': i, 'here': (out / f'{i}.bin').stat().st_size})
            continue
        ok, what = drive_link.fetch_one({'id': i, 'name': f['name'], 'size': f['size']}, out)
        came += ok
        say({'id': i, 'arrived': what} if ok else {'id': i, 'not_by_link': what, 'then': 'download_file_content (10 MB at most), then take'})
    return say({'asked': len(ids), 'here': came, 'left': len(ids) - came}, 0 if came == len(ids) else 2)


def take(d, words):
    """As `driver.py inputs take`, for this request's files: nothing of a file is printed."""
    rid, req, listing = request_of(d)
    if rid is None:
        return say({'error': req}, 1)
    files = files_of(req, listing, d)
    out = Path(d) / 'fetch'
    out.mkdir(parents=True, exist_ok=True)
    files = {i: f for i, f in files.items() if f['kind'] != 'member'}
    need = {i for i in files if not (out / f'{i}.bin').is_file()}
    got, no, i = {}, [], 0
    while i < len(words):
        p = Path(words[i])
        fid = words[i + 1] if i + 1 < len(words) and not Path(words[i + 1]).exists() else None
        i += 2 if fid else 1
        if not p.is_file():
            no.append(f'{p.name}: not a file')
            continue
        found = {}
        if p.suffix == '.jsonl':
            with open(p, 'rb') as fh:
                for line in fh:
                    if b'content' in line and any(x.encode() in line for x in need - set(found)):
                        try:
                            driver.drive_results(json.loads(line), need, found)
                        except ValueError:
                            continue
        else:
            raw = p.read_bytes()
            if raw.lstrip()[:1] in (b'{', b'['):
                try:
                    driver.drive_results(json.loads(raw.decode('utf-8')), set(files), found)
                except (ValueError, UnicodeDecodeError):
                    pass
            if not found and fid:
                if fid in files:
                    found[fid] = raw
                else:
                    no.append(f'{fid}: not a file of this link')
            elif not found:
                no.append(f"{p.name}: no file of this link in it (the file's own bytes: give its id after it)")
        for k, raw in found.items():
            tmp = out / f'{k}.part'
            tmp.write_bytes(raw)
            if driver.looks_html(tmp, files[k]['name']):
                tmp.unlink()
                no.append(f'{k}: a web page, not the file')
                continue
            os.replace(tmp, out / f'{k}.bin')
            (out / f'{k}.nolink').unlink(missing_ok=True)
            got[k] = len(raw)
    return say({'took': [{'id': k, 'bytes': n} for k, n in got.items()], 'refused': no}, 0 if got or not words else 2)


def pages_of(spec, n):
    if not spec:
        return None
    m = re.fullmatch(r'(\d+)(?:-(\d+))?', spec)
    if not m:
        raise ValueError('--pages a-b')
    a, b = int(m.group(1)), int(m.group(2) or m.group(1))
    return [p for p in range(max(1, a), min(n, b) + 1)]


def measure(tsv):
    """A reading by Tesseract's own table of its words, as the program measures a page read (pdfcraft._quality, _flat): {words,
    low: the % of them read with a confidence under 70, mean, flat: the share of its longer words (three characters or more)
    that lie flat — wider than tall}."""
    conf, flat, long = [], 0, 0
    for line in (tsv or '').splitlines()[1:]:
        f = line.split('\t')
        if len(f) < 12 or f[0] != '5' or not f[11].strip():
            continue
        try:
            c, w, h = float(f[10]), int(f[8]), int(f[9])
        except ValueError:
            continue
        conf.append(c)
        if len(f[11].strip()) >= 3:
            long, flat = long + 1, flat + (1 if w >= h else 0)
    n = len(conf)
    return {'words': n, 'low': round(100.0 * sum(1 for c in conf if c < 70) / n, 1) if n else 0.0,
            'mean': round(sum(conf) / n, 1) if n else 0.0, 'flat': flat / long if long else 0.0}


def sure(q):
    return bool(q['words']) and q['low'] <= SURE


def quick(pdf, pages):
    """The pages read by Tesseract alone, with the program's own models at 300 dpi, several at once: seconds a page, its words in
    their lines (the program's own reading, `pdfcraft.ocr`, writes a searchable PDF: half a minute a page and more, and the text
    taken back from it runs Arabic words together). A page whose reading is doubtful as it is scanned — more than SURE % of its
    words read with low confidence, or no word at all: a sheet scanned lying on its side or upside down reads as nonsense, with
    as many characters as a good page (a real scan, 13/12) — is read again turned, and the turn is taken by the program's own
    rule for a photo (pdfcraft.turns_after, turn_of). → {page: {text, turn: 0/90/180/270 clockwise, sure: whether the reading
    kept is one to rest on} or None}, or None when Tesseract or the renderer is not here."""
    from dossier_engine import pdfcraft
    tess, ppm, info = shutil.which('tesseract'), shutil.which('pdftoppm'), pdfcraft.ocr_info()
    if not tess or not ppm or not info:
        return None
    lang = {'ar+en': 'ara+eng', 'ar': 'ara', 'en': 'eng'}.get(info.get('language'), 'eng')
    env = dict(os.environ, OMP_THREAD_LIMIT='1')           # one thread each: several pages at once, not every page on every core
    if 'TESSDATA_PREFIX' not in env and pdfcraft.tessdata():
        env['TESSDATA_PREFIX'] = os.path.join(pdfcraft.tessdata(), '')
    with tempfile.TemporaryDirectory(prefix='sheet-read-') as tmp:
        src = Path(tmp) / 'in.pdf'
        src.write_bytes(pdf)

        def read(png, to):
            """One picture read: (its text, its measure), or None. The text and the table of its words in one reading."""
            r = subprocess.run([tess, str(png), str(to), '-l', lang, '--psm', '3', '-c', 'tessedit_create_txt=1', '-c', 'tessedit_create_tsv=1'],
                               capture_output=True, text=True, timeout=300, env=env)
            if r.returncode != 0:
                return None
            return Path(f'{to}.txt').read_text(encoding='utf-8'), measure(Path(f'{to}.tsv').read_text(encoding='utf-8'))

        def one(p):
            png = Path(tmp) / f'p{p}'
            try:
                subprocess.run([ppm, '-r', '300', '-gray', '-png', '-singlefile', '-f', str(p), '-l', str(p), str(src), str(png)],
                               capture_output=True, timeout=180, check=True)
                got = {0: read(f'{png}.png', f'{png}-0')}
                if got[0] is None:
                    return p, None
                turn = 0
                if not sure(got[0][1]):                 # doubtful as it is scanned: read turned too, and the better turn kept
                    from PIL import Image
                    rots = pdfcraft.turns_after(got[0][1])
                    with Image.open(f'{png}.png') as im:
                        for r in rots:                  # r clockwise: PIL turns the other way round
                            im.transpose({90: Image.Transpose.ROTATE_270, 180: Image.Transpose.ROTATE_180,
                                          270: Image.Transpose.ROTATE_90}[r]).save(f'{png}-t{r}.png')
                    for r in rots:
                        got[r] = read(f'{png}-t{r}.png', f'{png}-{r}') or ('', measure(''))
                    turn = pdfcraft.turn_of({r: x[1] for r, x in got.items()}, rots)
            except (OSError, ValueError, subprocess.SubprocessError):
                return p, None
            return p, {'text': got[turn][0], 'turn': turn, 'sure': sure(got[turn][1])}
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(4, os.cpu_count() or 1))) as ex:
            return dict(ex.map(one, pages))


def thin(t):
    return len(re.sub(r'\s+', '', t or '')) < 25


def read_scans(pdf, texts, todo):
    """`todo` pages of the PDF read by OCR into `texts`: (pages read, pages not read, pages still weak — next to nothing read on
    them, or a reading too doubtful to rest on — and {page: the turn it was read in} for a page read turned)."""
    from dossier_engine import pdfcraft
    if not todo or not pdfcraft.ocr_info():
        return [], list(todo), [], {}
    got = quick(pdf, todo)
    if got is not None:
        done = [p for p in todo if got.get(p) is not None]
        for p in done:
            texts[p - 1] = got[p]['text'] or ''
        return (done, [p for p in todo if p not in done], [p for p in done if thin(texts[p - 1]) or not got[p]['sure']],
                {p: got[p]['turn'] for p in done if got[p]['turn']})
    got = pdfcraft.ocr(pdf, pages=todo)
    if got and got[1] and len(got[1]) >= max(todo):          # its texts reach the last page it was asked to read
        for p in todo:
            texts[p - 1] = got[1][p - 1] or ''
        return list(todo), [], list((got[2] or {}).get('weak') or []), {}
    return [], list(todo), [], {}


def open_archive(d, fid, data, name):
    """An archive of the link opened here: each file in it saved as <dir>/fetch/<id>~<n>.bin, the list in <id>.members.json."""
    from dossier_engine import archives, officefiles
    try:
        got = archives.unpack(name, data)
    except archives.ArchiveError as e:
        return say({'id': fid, 'kind': 'archive', 'error': e.en, 'said': e.ar}, 2)
    out, members = Path(d) / 'fetch', []
    for n, (path, blob) in enumerate(got['files'], 1):
        mid = f'{fid}~{n}'
        (out / f'{mid}.bin').write_bytes(blob)
        members.append({'id': mid, 'name': path, 'size': len(blob), 'kind': officefiles.sniff(path, blob)})
    (out / f'{fid}.members.json').write_text(json.dumps(members, ensure_ascii=False), encoding='utf-8')
    return say({'id': fid, 'kind': 'archive', 'members': members, 'skipped': got.get('skipped') or [],
                'then': 'text <member id> for the files the sheet needs'})


def earlier(path):
    """{page: text} of a reading written before (<dir>/text/<id>.txt), so that a call for other pages keeps it."""
    try:
        parts = re.split(r'^=== page (\d+) ===\n', path.read_text(encoding='utf-8'), flags=re.M)[1:]
    except OSError:
        return {}
    return {int(parts[i]): parts[i + 1].rstrip('\n') for i in range(0, len(parts) - 1, 2)}


def turns(d, fid):
    """{page: the turn (clockwise) its reading was taken in} of a document's pages read turned (<dir>/text/<id>.turned.json)."""
    try:
        got = json.loads((Path(d) / 'text' / f'{fid}.turned.json').read_text(encoding='utf-8'))
        return {int(k): int(v) for k, v in got.items() if int(v) in (90, 180, 270)}
    except (OSError, ValueError, AttributeError):
        return {}


def text(d, fid, spec=None, ocr=True):
    """Each page's text of one document brought here, into <dir>/text/<id>.txt, a line «=== page N ===» before each page. A PDF's
    own text; its pages without text read by OCR (up to MOST_OCR a call, the pages asked for with `--pages` first; a page read by
    an earlier call is kept); a picture read by OCR; a Word, Excel or other office file as one page; an archive opened into its
    files, each read then by its own id. `weak`: the pages read whose reading is not one to rest on (next to nothing read, or
    too many doubtful words); `turned`: the pages read turned, as they were scanned on their side or upside down."""
    from dossier_engine import officefiles, pdfcraft
    rid, req, listing = request_of(d)
    if rid is None:
        return say({'error': req}, 1)
    files = files_of(req, listing, d)
    src = Path(d) / 'fetch' / f'{fid}.bin'
    if fid not in files or not src.is_file():
        return say({'id': fid, 'error': 'not brought here yet: fetch (or take) it first'}, 1)
    data, name = src.read_bytes(), files[fid]['name']
    kind = officefiles.sniff(name, data)
    if kind == 'archive':
        return open_archive(d, fid, data, name)
    texts, scanned, read_ocr, not_read, weak, before, turned = [], [], [], [], [], [], {}
    out = Path(d) / 'text'
    was = earlier(out / f'{fid}.txt')
    if kind == 'image':
        texts, scanned = [''], [1]
        if not thin(was.get(1)):
            texts, before = [was[1]], [1]
        else:
            page = pdfcraft.photo_page(data, name or 'image.png')[0] if ocr and pdfcraft.ocr_info() else None
            read_ocr, not_read, weak, turned = read_scans(page, texts, [1]) if page else ([], [1], [], {})
    elif kind == 'pdf':
        texts = pdfcraft.page_texts(data)
        if texts is None:
            return say({'id': fid, 'kind': 'pdf', 'error': 'the PDF does not open (damaged, or a password)'}, 2)
        texts = list(texts)
        n = len(texts)
        scanned = [p for p in range(1, n + 1) if thin(texts[p - 1])]
        before = [p for p in scanned if not thin(was.get(p))]
        for p in before:
            texts[p - 1] = was[p]
        want = pages_of(spec, n)
        todo = [p for p in scanned if p not in before and (want is None or p in want)][:MOST_OCR]
        not_read = [p for p in scanned if p not in todo and p not in before]
        if ocr:
            read_ocr, left, weak, turned = read_scans(data, texts, todo)
            not_read = sorted(set(not_read) | set(left))
        else:
            not_read = sorted(set(not_read) | set(todo))
    elif kind in officefiles.OFFICE:
        texts = [officefiles.text(kind, data, name)]
    else:
        return say({'id': fid, 'kind': kind, 'error': 'not a document this tool reads (a PDF, a picture, an office file or an archive)'}, 2)
    out.mkdir(parents=True, exist_ok=True)
    body = '\n'.join(f'=== page {i} ===\n{t or ""}' for i, t in enumerate(texts, 1))
    (out / f'{fid}.txt').write_text(body, encoding='utf-8')
    turned = {**{p: t for p, t in turns(d, fid).items() if p in before}, **turned}      # a page read before keeps its turn
    if turned or (out / f'{fid}.turned.json').exists():
        (out / f'{fid}.turned.json').write_text(json.dumps({str(p): t for p, t in sorted(turned.items())}), encoding='utf-8')
    return say({'id': fid, 'kind': kind, 'pages': len(texts), 'with_text': sum(1 for t in texts if (t or '').strip()), 'scanned': len(scanned),
                'ocr': read_ocr, 'earlier': before, 'not_read': not_read, 'weak': weak, 'turned': sorted(turned),
                'chars': len(body), 'out': str(out / f'{fid}.txt')})


def look(d, fid, page):
    """One page of a document brought here as a picture (150 dpi, at most 2000 pixels a side), <dir>/look/<id>-<page>.png: what the
    OCR left in doubt — a date, a number, a name under a stamp — read by the session itself from the page. A page `text` read
    turned (scanned on its side, or upside down) is shown upright."""
    from dossier_engine import officefiles, pdfcraft
    rid, req, listing = request_of(d)
    if rid is None:
        return say({'error': req}, 1)
    files = files_of(req, listing, d)
    src = Path(d) / 'fetch' / f'{fid}.bin'
    if fid not in files or not src.is_file():
        return say({'id': fid, 'error': 'not brought here yet: fetch (or take) it first'}, 1)
    data, name = src.read_bytes(), files[fid]['name']
    kind = officefiles.sniff(name, data)
    if kind == 'image':
        pdf = pdfcraft.photo_page(data, name or 'image.png')[0]
        page = 1 if page == 1 else None
    elif kind == 'pdf':
        pdf = data
        n = len(pdfcraft.page_texts(data) or [])
        page = page if 1 <= page <= n else None
    else:
        return say({'id': fid, 'kind': kind, 'error': 'only a PDF or a picture has pages to look at: read its text'}, 2)
    if page is None:
        return say({'id': fid, 'error': 'no such page'}, 2)
    out = Path(d) / 'look'
    out.mkdir(parents=True, exist_ok=True)
    png = out / f'{fid}-{page}.png'
    raw = pdfcraft.page_png(pdf, page, 150) if pdf else None
    if not raw:
        return say({'id': fid, 'error': 'the page could not be drawn'}, 2)
    from PIL import Image
    import io
    im = Image.open(io.BytesIO(raw))
    turn = turns(d, fid).get(page)                      # a page its reading found lying on its side or upside down: shown upright
    if turn:
        im = im.transpose({90: Image.Transpose.ROTATE_270, 180: Image.Transpose.ROTATE_180, 270: Image.Transpose.ROTATE_90}[turn])
    im.thumbnail((2000, 2000))
    im.save(png, 'PNG')
    return say({'id': fid, 'page': page, 'look': str(png), 'size': list(im.size), **({'turned': turn} if turn else {}), 'then': 'Read that picture'})


def prompt_of(tab):
    """The page's own words to Claude for a paper of this sheet (steps/index.html), the JSON it answers in."""
    page = PAGE.read_text(encoding='utf-8')
    m = re.search(r'const ' + PROMPTS[tab] + r' = `(.*?)`;', page, re.S)
    return m.group(1) if m else None


def keys_of(prompt):
    """The answer's keys, as the prompt names them: each `"key":` that begins a line of its JSON shape, and the keys of its
    one-line pairs («"name_ar": …, "name_en": …»)."""
    shape = prompt[prompt.index('{'):] if '{' in prompt else ''
    keys = set()
    for line in shape.splitlines():
        m = re.match(r'\s*"(\w+)":', line)
        if not m:
            continue
        keys.add(m.group(1))
        depth = 0                                  # a pair after it on the same line is the sheet's own only outside [ ] and { }
        for i, c in enumerate(line[m.end():], m.end()):
            depth += c in '[{'
            depth -= c in ']}'
            if c == ',' and depth == 0:
                k = re.match(r',\s*"(\w+)":', line[i:])
                if k:
                    keys.add(k.group(1))
    return keys


def prompt(d):
    rid, req, _ = request_of(d)
    if rid is None:
        return say({'error': req}, 1)
    p = prompt_of(req.get('tab'))
    if not p:
        return say({'error': 'the page has no prompt for this sheet'}, 1)
    print(p)
    if req.get('tab') == 'product':
        print('\n' + CO_ALSO + '\n' + prompt_of('company'))
    return 0


def clean(v, most):
    return re.sub(r'\s+', ' ', str(v or '')).strip()[:most]


def has(v):
    """A value the sheet takes: some text, alone or in a list or a group."""
    if isinstance(v, dict):
        return any(has(x) for x in v.values())
    if isinstance(v, list):
        return any(has(x) for x in v)
    return bool(clean(v, 10))


def problems(a, keys, name):
    """What is wrong in one sheet's answer, against the keys its prompt names."""
    bad, pre = [], '' if name == 'answer' else name + '.'
    unknown = sorted(set(a) - keys)
    if unknown:
        bad.append(f'{name}: keys the sheet does not ask for: {unknown}')
    where = a.get('where', {})
    if not isinstance(where, dict) or any(k not in keys or not isinstance(v, dict) or not isinstance(v.get('file'), str)
                                          or not (v.get('page') is None or isinstance(v.get('page'), int)) for k, v in where.items()):
        bad.append(pre + 'where: {key: {"file": its name, "page": a number or null}} for keys the sheet asks for')
    rem = a.get('remarks', [])
    if not isinstance(rem, list) or any(not isinstance(x, str) or not ARABIC.search(x) for x in rem):
        bad.append(pre + 'remarks: short sentences in formal Arabic')
    return bad


def answer(d, path):
    """Claude's answer for the sheet, checked: {"answer": {…the prompt's keys…}, "papers": [{"id", "pages"}], "said": "…"}, and for
    the product sheet "company": {…the company sheet's keys…} or null — the same papers read once for the whole dossier. Each paper is
    a file of this link, named as the link names it, with its Drive address; `said` is one sentence of formal Arabic for him (what was
    read, what was not found). Writes <dir>/done.json — ArtifactData `update` of reads/<id> with that file."""
    rid, req, listing = request_of(d)
    if rid is None:
        return say({'error': req}, 1)
    if req.get('state') in ('withdrawn', 'done', 'failed'):
        return say({'refused': f"the request is {req.get('state')}: nothing is written"}, 2)
    try:
        got = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError) as e:
        return say({'refused': f'not JSON: {e}'}, 2)
    if not isinstance(got, dict):
        return say({'refused': ['one JSON object: {"answer", "papers", "said"}']}, 2)
    bad = []
    a = got.get('answer')
    if not isinstance(a, dict):
        bad.append('answer: one JSON object, as the sheet asks')
        a = {}
    bad += problems(a, keys_of(prompt_of(req.get('tab')) or ''), 'answer')
    co = got.get('company')
    if req.get('tab') == 'product':
        if 'company' not in got or not (co is None or isinstance(co, dict)):
            bad.append('company: the data of the company the dossier is made in the name of, in the company sheet\'s shape, from the same '
                       'papers (`prompt` prints it after the product\'s), or null when none of its papers is there')
        elif co is not None:
            bad += problems(co, keys_of(prompt_of('company') or ''), 'company')
    elif 'company' in got:
        bad.append('company: only a product sheet\'s request carries the company\'s data beside its answer')
    files = files_of(req, listing, d)
    papers = []
    for p in got.get('papers') if isinstance(got.get('papers'), list) else []:
        f = files.get(str((p or {}).get('id') or '')) if isinstance(p, dict) else None
        if not f:
            bad.append(f'papers: {p!r} is not a file of this link')
            continue
        papers.append({'name': f['name'][:150], 'drive': f'https://drive.google.com/open?id={f.get("of") or f["id"]}',
                       'pages': clean(p.get('pages'), 40) or None})
    said = clean(got.get('said'), 500)
    if not said or not ARABIC.search(said) or re.search(r'https?:|[/\\]|\b[a-z_]+\(', said):
        bad.append('said: one sentence of formal Arabic for him — what was read, what was not found — no address, path or code')
    filled = [k for k, v in a.items() if k not in ('where', 'remarks', 'events') and has(v)]
    co_filled = [k for k, v in (co or {}).items() if k not in ('where', 'remarks') and has(v)] if isinstance(co, dict) else []
    if not filled and not co_filled and not papers:
        bad.append('nothing found and no paper read: write `failed` with the reason instead')
    if bad:
        return say({'refused': bad}, 2)
    done = {'state': 'done', 'answer': a, 'papers': papers, 'said': said, 'done': now()}
    if req.get('tab') == 'product':
        done['company'] = co
    raw = json.dumps(done, ensure_ascii=False)
    if len(raw.encode('utf-8')) > MOST_DONE:
        return say({'refused': f'too long for the store ({len(raw.encode("utf-8"))} bytes): shorten the remarks and the events'}, 2)
    (Path(d) / 'done.json').write_text(raw, encoding='utf-8')
    out = {'written': str(Path(d) / 'done.json'), 'filled': filled, 'papers': len(papers), 'then': f'ArtifactData update reads/{rid} file_path done.json'}
    if req.get('tab') == 'product':
        out['company'] = co_filled
    return say(out)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    cmd, d, rest = argv[0], Path(argv[1]), argv[2:]
    if cmd == 'plan' and not rest:
        return plan(d)
    if cmd == 'fetch' and rest:
        return fetch(d, rest)
    if cmd == 'take' and rest:
        return take(d, rest)
    if cmd == 'text' and rest:
        spec = rest[rest.index('--pages') + 1] if '--pages' in rest and rest.index('--pages') + 1 < len(rest) else None
        return text(d, rest[0], spec, ocr='--no-ocr' not in rest)
    if cmd == 'look' and len(rest) == 2 and rest[1].isdigit():
        return look(d, rest[0], int(rest[1]))
    if cmd == 'prompt' and not rest:
        return prompt(d)
    if cmd == 'answer' and len(rest) == 1:
        return answer(d, rest[0])
    print(__doc__)
    return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
