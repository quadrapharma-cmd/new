"""The company's own paper, stamp and signature on the documents the program writes: a Word letterhead's header and footer, a page
picture's bands, a PDF letterhead's first page; the stamp and signature only with the consent saved in the company's sheet, and then no
«DRAFT» line. Made-up company files only."""
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'sheet'))

import docs as DC  # noqa: E402
import marks as MK  # noqa: E402
import run as RUN  # noqa: E402
import sync as SY  # noqa: E402
from docx import Document  # noqa: E402
from test_sheet_close import made_up, the_list  # noqa: E402
from test_sheet_path import TODAY  # noqa: E402
from test_sheet_run import product  # noqa: E402

DRAFT = MK.DRAFT


def png(path, size=(300, 120), color=(30, 60, 150)):
    from PIL import Image
    Image.new('RGB', size, color).save(path)
    return path


def letterhead_docx(path, tmp_path):
    d = Document()
    s = d.sections[0]
    s.header.paragraphs[0].text = 'TESTA PHARMA S.A.E. (made up)'
    s.header.add_paragraph().add_run().add_picture(str(png(tmp_path / 'logo.png')), width=MK.Cm(3))
    s.footer.paragraphs[0].text = '1 Made-up Street, Example City'
    d.save(path)
    return path


def pictures(part):
    return len(part._element.findall('.//' + MK.qn('a:blip')))


def text(part):
    return '\n'.join(p.text for p in part.paragraphs)


def written(tmp_path, company, files):
    rd = made_up()
    lst = the_list(rd)
    done = DC.write(rd, lst, tmp_path / 'out', company=company, today=TODAY, files=files)
    cert = next(v for v in done.values() if 'composition' in v['files'][0])
    return cert, Document(cert['files'][0])


def test_with_consent_the_paper_stamp_and_signature_go_on_and_the_draft_line_goes(tmp_path):
    files = {'letterhead': str(letterhead_docx(tmp_path / 'lh.docx', tmp_path)), 'stamp': str(png(tmp_path / 'stamp.png', (200, 200))),
             'signature': str(png(tmp_path / 'sig.png', (300, 100), (10, 10, 10)))}
    company = {'name_en': 'Testa Pharma', 'signer': {'name_en': 'A. Example', 'title_en': 'Managing Director'}, 'consent': {'given': True}}
    cert, d = written(tmp_path, company, files)
    h, f = d.sections[0].header, d.sections[0].footer
    assert 'TESTA PHARMA S.A.E.' in text(h) and pictures(h) == 1 and 'Made-up Street' in text(f)
    assert DRAFT not in text(h)
    sig = next(p for p in d.paragraphs if p.text.startswith('Signature:'))
    assert len(sig._p.findall('.//' + MK.qn('a:blip'))) == 2 and 'Company stamp:' in sig.text
    assert 'بالختم والتوقيع بموافقة الشركة' in cert['why'] and 'على الورق الرسمي' in cert['why']


def test_without_consent_the_paper_goes_on_and_it_stays_a_draft(tmp_path):
    files = {'letterhead': str(letterhead_docx(tmp_path / 'lh.docx', tmp_path)), 'stamp': str(png(tmp_path / 'stamp.png')),
             'signature': str(png(tmp_path / 'sig.png'))}
    cert, d = written(tmp_path, {'name_en': 'Testa Pharma', 'consent': {'given': False}}, files)
    assert DRAFT in text(d.sections[0].header) and 'TESTA PHARMA' in text(d.sections[0].header)
    sig = next(p for p in d.paragraphs if p.text.startswith('Signature:'))
    assert not sig._p.findall('.//' + MK.qn('a:blip')) and 'لم تُعطَ الموافقة' in cert['why']


@pytest.mark.parametrize('kind', ['page.png', 'strip.png', 'page.pdf'])
def test_a_picture_or_pdf_letterhead_gives_its_bands(tmp_path, kind):
    if kind == 'page.pdf':
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas
        c = canvas.Canvas(str(tmp_path / kind), pagesize=A4)
        c.drawString(72, 800, 'TESTA PHARMA (made-up letterhead)')
        c.drawString(72, 30, 'Made-up address line')
        c.showPage()
        c.save()
        lh = tmp_path / kind
    else:
        lh = png(tmp_path / kind, (1240, 1754) if kind == 'page.png' else (1240, 220))
    _, d = written(tmp_path, {'consent': {'given': False}}, {'letterhead': str(lh)})
    assert pictures(d.sections[0].header) == 1 and pictures(d.sections[0].footer) == (0 if kind == 'strip.png' else 1)


def test_the_company_files_are_found_by_their_asset_id_and_pull_lists_what_to_fetch(tmp_path):
    folder = product(tmp_path)
    company = {'name_en': 'Testa Pharma', 'consent': {'given': True}, 'signer': {'name_en': 'A. Example', 'title_en': 'MD'},
               'stamp': {'id': 'a' * 32, 'name': 'stamp.png', 'type': 'image/png'}, 'signature': {'id': 'b' * 32, 'name': 's.png', 'type': 'image/png'}}
    dump = tmp_path / 'dump'
    for path, data in {'sheets/s-made-up': {'name': 'Fictorin'}, 'companies/c-1': company}.items():
        (dump / (path + '.json')).parent.mkdir(parents=True, exist_ok=True)
        (dump / (path + '.json')).write_text(json.dumps(data), encoding='utf-8')
    got = SY.pull(dump, 's-made-up', folder)
    assert json.loads(Path(got['company_files']).read_text())['stamp']['id'] == 'a' * 32
    (folder / 'company').mkdir()
    png(folder / 'company' / ('a' * 32 + '.png'), (200, 200))
    png(folder / 'company' / ('b' * 32 + '.png'), (300, 100))
    assert set(RUN.company_files(folder, company)) == {'stamp', 'signature'}
    assert 'company_files' not in SY.pull(dump, 's-made-up', folder)               # fetched: nothing left to list
    s = RUN.run(folder, TODAY)
    report = (folder / 'out' / 'report.txt').read_text(encoding='utf-8')
    assert s['documents'] == 6 and 'بالختم والتوقيع بموافقة الشركة' in report
