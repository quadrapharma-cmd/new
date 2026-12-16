"""Small python-docx toolkit with correct Arabic (RTL) paragraphs and runs."""
import shutil, subprocess, tempfile
from pathlib import Path
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, Cm, RGBColor
from ..xmltext import xml_safe

AR_FONT = 'Arial'          # Word/LibreOffice substitute a font with Arabic glyphs if missing
DRAFT = 'DRAFT — unsigned · مسودة — غير موقّعة'


class MissingData(ValueError):
    def __init__(self, fields):
        self.fields = fields
        super().__init__('missing data: ' + ', '.join(fields))


def new_doc(landscape=False, letterhead=None, draft=True):
    d = Document()
    s = d.sections[0]
    s.page_height, s.page_width = Cm(29.7), Cm(21.0)
    if landscape:
        s.orientation = WD_ORIENT.LANDSCAPE
        s.page_width, s.page_height = s.page_height, s.page_width
    for m in ('left_margin', 'right_margin'):
        setattr(s, m, Cm(2))
    s.top_margin, s.bottom_margin = Cm(2), Cm(1.8)
    st = d.styles['Normal']
    st.font.name, st.font.size = 'Arial', Pt(10.5)
    st.element.rPr.rFonts.set(qn('w:cs'), AR_FONT)
    hp = s.header.paragraphs[0]
    if letterhead:
        hp.text = letterhead
        hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if draft:
        p = s.header.add_paragraph()
        r = p.add_run(DRAFT)
        r.font.size, r.font.bold, r.font.color.rgb = Pt(9), True, RGBColor(0xB4, 0x23, 0x18)
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    return d


LETTERHEAD = 'eBOX letterhead'      # the name of the picture of the company's sheet in a document's header: it is put once


def letterhead_bands(image):
    """Where a blank sheet of the company's letterhead prints: (the share of its height taken from the top by its logo band, the
    share taken from the bottom by its footer band). The bands are the rows clearly darker than the sheet's own paper in its top and
    bottom thirds; a light pattern over the whole sheet is paper, not a band."""
    import numpy as np
    from PIL import Image
    with Image.open(image) as im:
        g = np.asarray(im.convert('L'), dtype=np.float32)
    h = g.shape[0]
    paper = float(np.median(g))
    inked = np.nonzero((g < min(200.0, paper - 40.0)).mean(axis=1) > 0.01)[0]
    top = [r for r in inked if r < h / 3]
    bottom = [r for r in inked if r > 2 * h / 3]
    return ((max(top) + 1) / h if top else 0.0), ((h - min(bottom)) / h if bottom else 0.0)


def put_letterhead(doc, image, gap=Cm(0.5)):
    """The company's letterhead under every page of `doc`, as printed paper: the picture of its blank sheet fills the page behind
    the text (from the header, so on every page; its proportions kept, centred, what passes the page's edge cut), and the margins
    keep the text off its logo band and its footer band. A picture no taller than it is wide (a strip) is the head of the page
    only. A document that has it already is left as it is. True when it was put."""
    from PIL import Image
    from docx.oxml import parse_xml
    from docx.oxml.ns import nsdecls
    from docx.shared import Emu
    with Image.open(image) as im:
        iw, ih = im.size
    top, bottom = letterhead_bands(image)
    strip = ih / iw <= 1.2
    put = False
    for s in doc.sections:
        hdr = s.header
        if any(e.get('name') == LETTERHEAD for e in hdr._element.iter(qn('wp:docPr'))):
            continue
        pw, ph = int(s.page_width), int(s.page_height)
        k = pw / iw if strip else max(pw / iw, ph / ih)
        cx, cy = int(iw * k), int(ih * k)
        x, y = (pw - cx) // 2, 0 if strip else (ph - cy) // 2
        p = hdr.paragraphs[0].insert_paragraph_before() if hdr.paragraphs else hdr.add_paragraph()
        p.paragraph_format.space_before = p.paragraph_format.space_after = Pt(0)
        run = p.add_run()
        run.add_picture(str(image), width=Emu(cx), height=Emu(cy))
        inline = run._r.find('.//' + qn('wp:inline'))
        pid = inline.find(qn('wp:docPr')).get('id')
        anchor = parse_xml(
            f'<wp:anchor {nsdecls("wp", "a", "pic", "r")} distT="0" distB="0" distL="0" distR="0" simplePos="0" relativeHeight="0" '
            f'behindDoc="1" locked="1" layoutInCell="1" allowOverlap="1"><wp:simplePos x="0" y="0"/>'
            f'<wp:positionH relativeFrom="page"><wp:posOffset>{x}</wp:posOffset></wp:positionH>'
            f'<wp:positionV relativeFrom="page"><wp:posOffset>{y}</wp:posOffset></wp:positionV>'
            f'<wp:extent cx="{cx}" cy="{cy}"/><wp:effectExtent l="0" t="0" r="0" b="0"/><wp:wrapNone/>'
            f'<wp:docPr id="{pid}" name="{LETTERHEAD}"/><wp:cNvGraphicFramePr/></wp:anchor>')
        anchor.append(inline.find(qn('a:graphic')))
        inline.getparent().replace(inline, anchor)
        head = y + int(top * cy)                                      # where its logo band ends, from the page's top
        foot = 0 if strip else ph - (y + int((1 - bottom) * cy))      # how much of the page's foot its footer band takes
        most = int(ph * 0.3)                                          # never more than a third of the page to one band
        if top:
            s.top_margin = max(int(s.top_margin), min(head + int(gap), most))
        if bottom and not strip:
            s.bottom_margin = max(int(s.bottom_margin), min(foot + int(gap), most))
        put = True
    return put


def _rtl(p):
    ppr = p._p.get_or_add_pPr()
    b = OxmlElement('w:bidi')
    ppr.append(b)
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT


def _run_rtl(r):
    rpr = r._r.get_or_add_rPr()
    rtl = OxmlElement('w:rtl')
    rpr.append(rtl)
    r.font.name = AR_FONT
    rpr.rFonts.set(qn('w:cs'), AR_FONT)


def para(doc_or_cell, text, ar=False, bold=False, size=None, align=None, bullet=False):
    text = xml_safe(text)
    p = doc_or_cell.add_paragraph()
    if ar:
        _rtl(p)
    if bullet:
        text = ('\u200f● ' if ar else '● ') + text
    r = p.add_run(text)
    r.bold = bold
    if size:
        r.font.size = Pt(size)
        if ar:
            r._r.get_or_add_rPr().append(_szcs(size))
    if ar:
        _run_rtl(r)
    if align == 'center':
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    return p


def heading(p, level):
    """Paragraph `p` made a heading at `level` (1: the document's title, 2: a section of it), its look unchanged: Word's navigation
    pane and the PDF's bookmarks are made from it. A written document of ten pages or more without bookmarks fails the authority's
    check (NTA065-BM; a real dossier, 16/12: a 1.2.3.2 specification grew to ten pages on the company's letterhead)."""
    pPr = p._p.get_or_add_pPr()
    for old in pPr.findall(qn('w:outlineLvl')):
        pPr.remove(old)
    e = OxmlElement('w:outlineLvl')
    e.set(qn('w:val'), str(max(0, min(8, level - 1))))
    pPr.insert_element_before(e, 'w:divId', 'w:cnfStyle', 'w:rPr', 'w:sectPr', 'w:pPrChange')
    return p


def _szcs(size):
    e = OxmlElement('w:szCs')
    e.set(qn('w:val'), str(int(size * 2)))
    return e


def table(doc, header, rows, widths=None, ar=False):
    t = doc.add_table(rows=1, cols=len(header))
    t.style = 'Table Grid'
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    if ar:
        tblpr = t._tbl.tblPr
        b = OxmlElement('w:bidiVisual')
        tblpr.append(b)
    for i, h in enumerate(header):
        c = t.rows[0].cells[i]
        c.text = ''
        para(c, str(h), ar=ar, bold=True)
        c.paragraphs[0]._p.getparent().remove(c.paragraphs[0]._p)
    for row in rows:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ''
            para(cells[i], '' if v is None else str(v), ar=ar and _has_ar(str(v)))
            cells[i].paragraphs[0]._p.getparent().remove(cells[i].paragraphs[0]._p)
    if widths:
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)
    return t


def _has_ar(s):
    return any('؀' <= ch <= 'ۿ' for ch in s)


def require(data, keys):
    miss = [k for k in keys if data.get(k) in (None, '', [])]
    if miss:
        raise MissingData(miss)


def find_soffice():
    """LibreOffice on PATH, or in its standard place on macOS / Windows (desktop builds)."""
    import os, sys
    exe = shutil.which('soffice') or shutil.which('libreoffice')
    if exe:
        return exe
    cands = ['/Applications/LibreOffice.app/Contents/MacOS/soffice'] if sys.platform == 'darwin' else []
    if os.name == 'nt':
        for base in (os.environ.get('PROGRAMFILES', r'C:\Program Files'), os.environ.get('PROGRAMFILES(X86)', r'C:\Program Files (x86)')):
            cands.append(os.path.join(base, 'LibreOffice', 'program', 'soffice.exe'))
    return next((c for c in cands if os.path.exists(c)), None)


def to_pdf(docx_path, out_dir=None):
    """LibreOffice headless conversion (Arabic shaping by the layout engine)."""
    exe = find_soffice()
    if not exe:
        raise RuntimeError('LibreOffice not found — install it free from https://www.libreoffice.org/download/ '
                           '(التحويل إلى PDF يحتاج إلى LibreOffice على هذا الحاسوب: libreoffice.org)')
    docx_path = Path(docx_path)
    out_dir = Path(out_dir or docx_path.parent)
    with tempfile.TemporaryDirectory() as prof:
        subprocess.run([exe, f'-env:UserInstallation={Path(prof).as_uri()}', '--headless', '--convert-to', 'pdf',
                        '--outdir', str(out_dir), str(docx_path)], check=True, capture_output=True, timeout=180)
    pdf = out_dir / (docx_path.stem + '.pdf')
    if not pdf.exists():
        raise RuntimeError(f'conversion failed for {docx_path}')
    return pdf


def to_docx(data):
    """An old-format Word file (.doc bytes) as .docx bytes — LibreOffice headless; raises when it is not installed."""
    exe = find_soffice()
    if not exe:
        raise RuntimeError('LibreOffice not found')
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / 'in.doc'
        src.write_bytes(data)
        subprocess.run([exe, f'-env:UserInstallation={(Path(tmp) / "profile").as_uri()}', '--headless', '--convert-to', 'docx',
                        '--outdir', tmp, str(src)], check=True, capture_output=True, timeout=180)
        out = Path(tmp) / 'in.docx'
        if not out.exists():
            raise RuntimeError('conversion failed')
        return out.read_bytes()


W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'


def basic_pdf(docx_path, out_dir=None):
    """Text-only PDF of a DOCX (paragraphs and table rows), for machines without LibreOffice: Latin text, Helvetica,
    searchable. Good enough for tool-generated tables such as the tracking table; letters stay Word drafts."""
    from docx import Document
    docx_path = Path(docx_path)
    out_dir = Path(out_dir or docx_path.parent)
    lines = []
    for child in Document(str(docx_path)).element.body.iterchildren():
        tag = child.tag.rsplit('}', 1)[-1]
        if tag == 'p':
            lines.append(''.join(t.text or '' for t in child.iter(W + 't')))
        elif tag == 'tbl':
            for row in child.iter(W + 'tr'):
                lines.append(' | '.join(' '.join(t.text or '' for t in tc.iter(W + 't')).strip() for tc in row.iter(W + 'tc')))
            lines.append('')
    return text_pdf(lines, out_dir / (docx_path.stem + '.pdf'))


def text_pdf(lines, out_path, width=100, per_page=60):
    """A minimal PDF 1.7 writer: Helvetica 9.5 pt, WinAnsi text (other scripts become «?»), one text object per page."""
    import textwrap
    wrapped = []
    for ln in lines:
        wrapped += textwrap.wrap(ln, width) or ['']
    pages = [wrapped[i:i + per_page] for i in range(0, max(len(wrapped), 1), per_page)] or [['']]

    def pdf_str(s):
        b = s.encode('cp1252', 'replace')
        return b.replace(b'\\', b'\\\\').replace(b'(', b'\\(').replace(b')', b'\\)')

    objs = [b'<< /Type /Catalog /Pages 2 0 R >>', None,
            b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>']
    kids = []
    for pg in pages:
        content = b'BT /F1 9.5 Tf 11.5 TL 40 800 Td ' + b' '.join(b'(' + pdf_str(ln) + b') Tj T*' for ln in pg) + b' ET'
        objs.append(b'<< /Length %d >>\nstream\n' % len(content) + content + b'\nendstream')
        objs.append(b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents %d 0 R /Resources << /Font << /F1 3 0 R >> >> >>'
                    % (len(objs)))
        kids.append(len(objs))
    objs[1] = b'<< /Type /Pages /Kids [' + b' '.join(b'%d 0 R' % k for k in kids) + b'] /Count %d >>' % len(kids)
    out = bytearray(b'%PDF-1.7\n%\xe2\xe3\xcf\xd3\n')
    offs = []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b'%d 0 obj\n' % i + o + b'\nendobj\n'
    x = len(out)
    out += b'xref\n0 %d\n0000000000 65535 f \n' % (len(objs) + 1) + b''.join(b'%010d 00000 n \n' % o for o in offs)
    out += b'trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (len(objs) + 1, x)
    Path(out_path).write_bytes(bytes(out))
    return Path(out_path)
