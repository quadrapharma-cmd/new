"""A new file's reading to fill (his words of 2/12: «مش عايز معلومة واحدة تهرب منك»): every page listed with whether it carries text or
must be read as a picture, a Word file made PDF first, every file inside an archive its own reading — and the file stays «not read» until
every page belongs to a document. Made-up files only."""
import json
import sys
import zipfile
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'sheet'))

import readings as RD  # noqa: E402
import topdf  # noqa: E402


def mixed_pdf(path):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path), pagesize=A4)
    for i in (1, 2):
        c.drawString(72, 760, f'Made-up certificate page {i}: Examplinol 500 mg, batch X00{i}, assay 99.{i} %')
        c.showPage()
    c.setFillColorRGB(0.2, 0.3, 0.6)
    c.rect(100, 300, 300, 300, fill=1)                         # a scanned page: a picture, no text
    c.showPage()
    c.save()
    return path


def test_every_page_is_listed_with_text_or_picture_and_none_counts_read(tmp_path):
    [e] = RD.new(mixed_pdf(tmp_path / 'certs.pdf'))
    assert (e['name'], e['pages'], e['how'], e['text_pages'], e['picture_pages']) == ('certs.pdf', 3, 'mixed', '1-2', '3')
    reg = {'files': [e]}
    assert RD.coverage(reg)[0]['missing'] == [1, 2, 3] and not RD.complete(reg)
    e['docs'] = [{'pages': '1-2', 'type': 'api_coa'}, {'pages': '3', 'type': 'other'}]
    assert RD.complete(reg)


def test_pictures_count_their_frames(tmp_path):
    from PIL import Image
    Image.new('RGB', (40, 40), (200, 30, 30)).save(tmp_path / 'stamp.png')
    frames = [Image.new('RGB', (40, 40), c) for c in ((0, 0, 0), (90, 90, 90))]
    frames[0].save(tmp_path / 'scan.tif', save_all=True, append_images=frames[1:])
    assert RD.new(tmp_path / 'stamp.png')[0]['pages'] == 1
    t = RD.new(tmp_path / 'scan.tif')[0]
    assert (t['pages'], t['how'], t['picture_pages']) == (2, 'pictures', '1-2')


def test_a_word_file_is_made_pdf_and_counted(tmp_path):
    if not topdf.office():
        pytest.skip('LibreOffice is not installed here')
    from docx import Document
    d = Document()
    for i in range(3):
        d.add_paragraph(f'Made-up method of analysis, section {i + 1}: column C18, 1.0 ml/min, 254 nm, injection 20 µl.')
    d.save(tmp_path / 'method.docx')
    [e] = RD.new(tmp_path / 'method.docx', work=tmp_path / 'w')
    assert e['pages'] >= 1 and e['how'] == 'text' and Path(e['converted']).exists() and e['path'].endswith('method.docx')


def test_every_file_inside_an_archive_is_its_own_reading(tmp_path):
    mixed_pdf(tmp_path / 'a.pdf')
    from PIL import Image
    Image.new('RGB', (30, 30)).save(tmp_path / 'b.png')
    with zipfile.ZipFile(tmp_path / 'bundle.zip', 'w') as z:
        z.write(tmp_path / 'a.pdf', 'a.pdf')
        z.write(tmp_path / 'b.png', 'sub/b.png')
    got = RD.new(tmp_path / 'bundle.zip', work=tmp_path / 'w')
    assert [(e['name'], e['pages']) for e in got] == [('bundle.zip / a.pdf', 3), ('bundle.zip / sub/b.png', 1)]
    assert all(Path(e['path']).exists() for e in got)


def test_a_kind_it_cannot_open_is_said_and_never_counted_read(tmp_path):
    (tmp_path / 'data.xyz').write_bytes(b'\x00\x01')
    [e] = RD.new(tmp_path / 'data.xyz')
    assert e['pages'] is None and 'لا يُقرأ هنا' in e['pending'] and not RD.coverage({'files': [e]})[0]['complete']


def test_the_command_writes_the_reading_to_fill_and_it_goes_in_the_register(tmp_path, capsys):
    mixed_pdf(tmp_path / 'certs.pdf')
    assert RD.main(['new', str(tmp_path / 'certs.pdf'), '--out', str(tmp_path / 'e.json')]) == 0
    assert 'text 1-2 | pictures 3' in capsys.readouterr().out
    assert RD.main(['add', str(tmp_path / 'r.json'), str(tmp_path / 'e.json')]) == 0
    assert RD.main(['check', str(tmp_path / 'r.json')]) == 1                     # listed, not yet read
    assert json.loads((tmp_path / 'r.json').read_text())['files'][0]['picture_pages'] == '3'
