"""The company's own paper, stamp and signature on the documents the program writes (step 2 of 2/12, the company's sheet: «الورق الرسمي،
صورة الختم، صورة التوقيع، الموافقة على الختم والتوقيع»). The letterhead goes on every document: a Word letterhead gives its header and
footer (their text and pictures); a picture or a PDF of a whole blank page gives its top band as the header and its bottom band as the
footer; a picture of a strip is the header. The stamp and the signature go in the signature block only with his consent saved in the
company's sheet; a document so signed loses its «DRAFT — unsigned» line, and without the consent it stays a draft he prints and signs.

    python3 sheet/marks.py DOCX [--letterhead FILE] [--stamp PNG] [--signature PNG] [--consent]"""
import argparse
import io
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'engine'))

from docx import Document  # noqa: E402
from docx.oxml.ns import qn  # noqa: E402
from docx.shared import Cm, Emu  # noqa: E402

from dossier_engine.generate.docx_kit import DRAFT  # noqa: E402

WIDTH = Cm(17)                                          # A4 with 2 cm margins


def clear(part):
    for p in list(part.paragraphs):
        p._p.getparent().remove(p._p)
    for t in list(part.tables):
        t._tbl.getparent().remove(t._tbl)


def copy_into(src, dst):
    """The text and pictures of a header or footer, paragraph by paragraph (a table's cells as paragraphs)."""
    paras = list(src.paragraphs) + [p for t in src.tables for row in t.rows for c in row.cells for p in c.paragraphs]
    for p in paras:
        q = dst.add_paragraph()
        q.alignment = p.alignment
        for r in p.runs:
            blip = r._r.find('.//' + qn('a:blip'))
            if blip is not None and blip.get(qn('r:embed')) in src.part.related_parts:
                ext = r._r.find('.//' + qn('wp:extent'))
                w = Emu(int(ext.get('cx'))) if ext is not None else WIDTH
                q.add_run().add_picture(io.BytesIO(src.part.related_parts[blip.get(qn('r:embed'))].blob), width=min(w, WIDTH))
            elif r.text:
                n = q.add_run(r.text)
                n.bold, n.italic, n.font.size = r.bold, r.italic, r.font.size


def bands(img_path):
    """(header picture, footer picture or None) as PNG bytes: a whole page gives its top and bottom bands, a strip is the header."""
    from PIL import Image
    with Image.open(img_path) as im:
        im = im.convert('RGB')
        w, h = im.size
        if h / w <= 1.2:
            out = io.BytesIO()
            im.save(out, 'PNG')
            return out.getvalue(), None
        top, bottom = im.crop((0, 0, w, int(h * 0.17))), im.crop((0, int(h * 0.9), w, h))
        a, b = io.BytesIO(), io.BytesIO()
        top.save(a, 'PNG')
        bottom.save(b, 'PNG')
        return a.getvalue(), b.getvalue()


def page_picture(pdf, work):
    """The first page of a PDF letterhead as a picture (pdftoppm)."""
    stem = Path(work) / 'letterhead'
    subprocess.run(['pdftoppm', '-f', '1', '-l', '1', '-r', '150', '-png', '-singlefile', str(pdf), str(stem)], check=True, capture_output=True)
    return stem.with_suffix('.png')


def letterhead_on(doc, letterhead, draft):
    lh = Path(letterhead)
    for s in doc.sections:
        clear(s.header)
        clear(s.footer)
    if lh.suffix.lower() == '.docx':
        src = Document(str(lh)).sections[0]
        for s in doc.sections:
            copy_into(src.header, s.header)
            copy_into(src.footer, s.footer)
    else:
        with tempfile.TemporaryDirectory() as work:
            pic = page_picture(lh, work) if lh.suffix.lower() == '.pdf' else lh
            head, foot = bands(pic)
        for s in doc.sections:
            s.header.add_paragraph().add_run().add_picture(io.BytesIO(head), width=WIDTH)
            if foot:
                s.footer.add_paragraph().add_run().add_picture(io.BytesIO(foot), width=WIDTH)
    if draft:
        for s in doc.sections:
            p = s.header.add_paragraph()
            r = p.add_run(DRAFT)
            r.bold = True


def apply(docx, letterhead=None, stamp=None, signature=None, consent=False):
    """The company's marks put on a written document; [Arabic notes on what was and was not put]."""
    doc = Document(str(docx))
    notes = []
    signed = bool(consent and (stamp or signature))
    if letterhead:
        letterhead_on(doc, letterhead, draft=not signed)
        notes.append('على الورق الرسمي للشركة')
    if (stamp or signature) and not consent:
        notes.append('بلا ختم ولا توقيع: لم تُعطَ الموافقة عليهما في ورقة الشركة، فيبقى مسودة تُطبع وتُوقَّع')
    elif signed:
        for p in doc.paragraphs:
            if p.text.startswith('Signature:'):
                for r in list(p.runs):
                    r._r.getparent().remove(r._r)
                p.add_run('Signature: ')
                if signature:
                    p.add_run().add_picture(str(signature), height=Cm(1.6))
                else:
                    p.add_run('______________________')
                p.add_run('     Company stamp: ')
                if stamp:
                    p.add_run().add_picture(str(stamp), height=Cm(2.6))
        if not letterhead:                                 # signed: the draft line goes
            for s in doc.sections:
                for p in list(s.header.paragraphs):
                    if DRAFT in p.text:
                        p._p.getparent().remove(p._p)
        notes.append('بالختم والتوقيع بموافقة الشركة' if stamp and signature else 'بالتوقيع وحده' if signature else 'بالختم وحده')
    doc.save(str(docx))
    return notes


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('docx')
    ap.add_argument('--letterhead')
    ap.add_argument('--stamp')
    ap.add_argument('--signature')
    ap.add_argument('--consent', action='store_true')
    a = ap.parse_args(argv)
    print('؛ '.join(apply(a.docx, a.letterhead, a.stamp, a.signature, a.consent)) or 'لم يُوضع شيء.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
