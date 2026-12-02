"""Each paper cut into its item by the pages the reading names, each written document made PDF, what cannot be cut said with the reason —
and the working copy of the dossier built from that placement by the same command. A made-up product and made-up papers only."""
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'sheet'))

import place as PL  # noqa: E402
import run as RUN  # noqa: E402
import topdf  # noqa: E402
from test_sheet_path import TODAY  # noqa: E402
from test_sheet_run import product  # noqa: E402


def labelled_pdf(path, n, label):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path), pagesize=A4)
    for k in range(1, n + 1):
        c.drawString(72, 760, f'{label} page {k} of {n} (made up, for the placement test)')
        c.showPage()
    c.save()
    return path


def text_of(pdf):
    from pypdf import PdfReader
    return [p.extract_text() for p in PdfReader(str(pdf)).pages]


def with_files(tmp_path, drop_path=None):
    folder = product(tmp_path)
    rd = json.loads((folder / 'readings.json').read_text(encoding='utf-8'))
    for f in rd['files']:
        if f['name'] != drop_path:
            f['path'] = str(labelled_pdf(folder / (f['name'].replace(' ', '-')), f['pages'], f['name']))
    (folder / 'readings.json').write_text(json.dumps(rd, ensure_ascii=False), encoding='utf-8')
    return folder


def test_each_paper_is_cut_into_its_item_by_the_pages_read(tmp_path):
    folder = with_files(tmp_path)
    s = RUN.run(folder, TODAY)
    pl = json.loads((folder / 'out' / 'placement.json').read_text(encoding='utf-8'))
    lst = json.loads((folder / 'out' / 'list.json').read_text(encoding='utf-8'))
    req = {i['key']: i['req'] for i in lst['items']}
    by_req = {req[p['key']]: p for p in pl['placed']}
    lic = text_of(by_req['M1-04']['file'])
    assert len(lic) == 1 and 'made-up papers.pdf page 1 of' in lic[0]
    coa = text_of(next(p['file'] for p in pl['placed'] if req[p['key']] == 'M1-35' and 'ص5' in ' '.join(p['sources'])))
    assert len(coa) == 1 and 'page 5 of' in coa[0]
    methods = text_of(by_req['P-10']['file'])                                # the method (page 1) and its validation (page 2)
    assert [t.split(' of ')[0][-6:] for t in methods] == ['page 1', 'page 2']
    assert s['placed'] == len(pl['placed']) and all(Path(p['file']).exists() for p in pl['placed'])
    assert all(lst['status'][p['key']]['state'] in PL.PLACE for p in pl['placed'])
    if topdf.office():
        assert 'M1-31' in by_req and len(text_of(by_req['M1-31']['file'])) >= 1     # the written certificate, as PDF
    assert '■ التسكين في البنود' in (folder / 'out' / 'report.txt').read_text(encoding='utf-8')


def test_a_paper_whose_file_is_not_in_the_reading_is_said_not_cut(tmp_path):
    folder = with_files(tmp_path, drop_path='validation.pdf')
    RUN.run(folder, TODAY)
    pl = json.loads((folder / 'out' / 'placement.json').read_text(encoding='utf-8'))
    lst = json.loads((folder / 'out' / 'list.json').read_text(encoding='utf-8'))
    p10 = next(i['key'] for i in lst['items'] if i['req'] == 'P-10')
    u = next(u for u in pl['unplaced'] if u['key'] == p10)
    assert 'مسار الملف غير مسجل في القراءة' in u['why'] and not any(p['key'] == p10 for p in pl['placed'])


def test_the_same_command_builds_the_working_copy_from_the_placement(tmp_path):
    folder = with_files(tmp_path)
    s = RUN.run(folder, TODAY, build=True)
    d = s['dossier']
    assert d and d['refused'] == 0 and d['outputs'] and d['validation']
    rec = json.loads((folder / 'out' / 'dossier' / 'dossier.json').read_text(encoding='utf-8'))
    assert len(rec['placed']) == s['placed'] and not rec['final']                  # a working copy, never for submission
    assert '■ نسخة العمل من الملف (ليست للتقديم)' in (folder / 'out' / 'report.txt').read_text(encoding='utf-8')


@pytest.mark.parametrize('ext', ['.png', '.tif'])
def test_a_picture_paper_becomes_its_pages(tmp_path, ext):
    from PIL import Image
    src = tmp_path / ('scan' + ext)
    frames = [Image.new('RGB', (60, 80), c) for c in ((250, 250, 250), (200, 200, 200))]
    frames[0].save(src, save_all=True, append_images=frames[1:]) if ext == '.tif' else frames[0].save(src)
    pdf = PL.as_pdf(src, tmp_path / 'w')
    assert len(text_of(pdf)) == (2 if ext == '.tif' else 1)
