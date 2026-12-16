"""A document the owner supplies for an item still open, taken through the program's own steps before it takes its place — never
placed as it came (the owner, 29/11/2026: «المستند الناقص اللي يترفع يعامل بكل الخطوات الي ان يرقي ان يدخل في مكانه لا تضعه كما
هو»):
  1. made a PDF: a PNG or JPEG photo a page (upright, by its EXIF), a Word or RTF file through LibreOffice; only the pages asked
     for, when one file holds several documents;
  2. made searchable: the pages without text of their own read by OCR (OCRmyPDF, the reading stage's two passes: the pages with
     no text, then those still short of it read again), English with Arabic when the dossier has Arabic — the pictures untouched;
  3. its form checked against the PDF rules (checks/pdf.py: an empty or damaged file, the version, security, JavaScript,
     attachments, comments, the size limit, bookmarks …) and what the program may fix, fixed (fixes.py, with its guard: another
     party's or the authority's document only where every page stays pixel for pixel the same, a digitally signed PDF never
     rewritten);
  4. checked again: what still stops it — a rule that blocks, a page still without text, a fix only its issuer may make — is said
     in plain words and the document is not placed: its item stays open, and the page says why;
  5. what it is (who issued it, its date, that it is valid, as Claude read them on its pages) recorded with it.
Then supplied.json, beside built.json: the eCTD stage puts it in the three outputs at its item's place and eBOX's copy at the item
itself, and the review and the reports read it as they read every other document."""
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pikepdf

from .common import NO_TEXT, Work, pdftext, soffice_pdf

PNG, JPEG = b'\x89PNG\r\n\x1a\n', b'\xff\xd8\xff'
WORD = ('.doc', '.docx', '.rtf', '.odt')


class Unfit(Exception):
    """The file cannot become a document of the dossier at all (not a PDF, a photo or a Word file; no page asked for)."""


def pages_arg(spec, n):
    """'1-3,5' → [0, 1, 2, 4] (0-based), within a document of n pages."""
    out = []
    for part in str(spec).replace(' ', '').split(','):
        m = re.fullmatch(r'(\d+)(?:-(\d+))?', part)
        if not m:
            raise Unfit(f'«{spec}»: pages are given as 1-3,5.')
        a, b = int(m.group(1)), int(m.group(2) or m.group(1))
        if not 1 <= a <= b <= n:
            raise Unfit(f'«{spec}»: the file has {n} page(s).')
        out += range(a - 1, b)
    return sorted(set(out))


def as_pdf(src, dst, tmp, pages=None):
    """The file as a PDF at dst: a PDF as it is, a photo as an upright page, a Word file through LibreOffice; only `pages`."""
    src = Path(src)
    data = src.read_bytes()
    if data[:5] == b'%PDF-':
        shutil.copyfile(src, dst)
    elif data[:8] == PNG or data[:3] == JPEG:
        from PIL import Image, ImageOps
        with Image.open(src) as im:
            ImageOps.exif_transpose(im).convert('RGB').save(dst, 'PDF', resolution=150)
    elif src.suffix.lower() in WORD:
        shutil.copyfile(soffice_pdf(src, tmp), dst)
    else:
        raise Unfit(f'{src.name}: a PDF, a PNG or JPEG photo, or a Word file.')
    if pages:
        with pikepdf.open(dst, allow_overwriting_input=True) as pdf:
            keep = pages_arg(pages, len(pdf.pages))
            out = pikepdf.new()
            for i in keep:
                out.pages.append(pdf.pages[i])
            out.save(dst)
    return dst


def language(w):
    """The OCR's languages: English, with Arabic when the dossier's received text has Arabic (the reading stage's rule)."""
    try:
        from .ocr import language as lang
        return lang(w)
    except Exception:
        return 'eng+ara'


def make_searchable(path, w, log):
    """The pages without text read by OCR, in place (two passes, as the reading stage does).
    → (pages with text, pages, pages that OCR gave their text, a note when the OCR could not run)."""
    def have(pdf):
        return [len(t.strip()) >= NO_TEXT for t in pdftext(pdf)]
    before = have(path)
    if all(before):
        return len(before), len(before), 0, None
    ocr = shutil.which('ocrmypdf')
    if not ocr:
        return sum(before), len(before), 0, 'OCRmyPDF is not on this machine'
    lang = language(w)
    one, two = Path(str(path) + '.ocr1.pdf'), Path(str(path) + '.ocr2.pdf')
    note = None
    with open(log, 'a') as f:
        r = subprocess.run([ocr, '--mode', 'skip', '-l', lang, '--optimize', '0', '--output-type', 'pdf', str(path), str(one)],
                           stdout=f, stderr=subprocess.STDOUT)
        if r.returncode == 0:
            again = [i + 1 for i, ok in enumerate(have(one)) if not ok]
            if again:
                r2 = subprocess.run([ocr, '--mode', 'redo', '--pages', ','.join(map(str, again)), '-l', lang, '--optimize', '0',
                                     '--output-type', 'pdf', str(one), str(two)], stdout=f, stderr=subprocess.STDOUT)
                if r2.returncode == 0:
                    shutil.move(two, one)
            shutil.move(one, path)
        else:
            note = f'OCRmyPDF stopped (exit {r.returncode})'
    for x in (one, two):
        x.unlink(missing_ok=True)
    after = have(path)
    return sum(after), len(after), max(0, sum(after) - sum(before)), note


def form(path, doc_class, title=None, subject=None):
    """The PDF rules on the file, and what the program may fix, fixed in place: {done, refused, still} (Arabic, for the page).
    title, subject: written in its properties when it has no title (its item's, as a written document's is)."""
    from .. import fixes
    from ..checks.pdf import check
    report = check(str(path), doc_class=doc_class)
    got = fixes.apply(str(path), [f.to_dict() for f in report.findings], doc_class,
                      info={'/Title': title, '/Subject': subject or ''} if title else {})
    if got.get('data'):
        Path(path).write_bytes(got['data'])
    after = check(str(path), doc_class=doc_class)
    still = [f for f in after.findings if f.severity == 'block']        # the desk makes an eCTD: its readiness rules count too
    return {'done': [x['ar'] for x in got.get('done') or []], 'refused': [x['ar'] for x in got.get('refused') or []],
            'still': [{'rule': f.rule, 'action': f.action,
                       'ar': f.ar + (' — لا يغيّره إلا من أصدره: اطلب منه نسخة سليمة.' if f.action == 're_obtain' else '')} for f in still],
            'warn': [f.ar for f in after.findings if f.severity != 'block'][:6]}


def prepare(work, src, dst, doc_class='company_technical', pages=None, title=None, subject=None):
    """The supplied file through the steps, to dst. → {state: 'ready'|'refused', why: [...], done: [...], warn: [...], pages,
    searchable}. Unfit: it cannot be made a document at all."""
    w = work if isinstance(work, Work) else Work(work)
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=str(dst.parent)) as tmp:
        cur = Path(tmp) / 'doc.pdf'
        as_pdf(src, cur, tmp, pages)
        searchable, n, read, note = make_searchable(cur, w, dst.with_suffix('.ocr.log'))
        f = form(cur, doc_class, title, subject)
        why = [x['ar'] for x in f['still']]
        if searchable < n:
            why.append(f'صفحات بلا نص بعد التعرف الضوئي: {n - searchable} من {n}'
                       + (' (تعذّر التعرف الضوئي على هذا الجهاز)' if note else '') + '؛ تحتاج نسخة أوضح.')
        done = ([f'قُرئت {read} صفحة بالتعرف الضوئي فصارت قابلة للبحث'] if read else []) + f['done']
        shutil.copyfile(cur, dst)
    return {'state': 'refused' if why else 'ready', 'why': (why + f['refused']) if why else [], 'done': done, 'warn': f['warn'],
            'pages': n, 'searchable': searchable}
