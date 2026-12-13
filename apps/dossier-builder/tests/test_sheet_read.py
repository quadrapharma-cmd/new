"""eBOX step by step: a link on his Google Drive read where it is, for the product sheet or the company sheet (steps/sheet_read.py;
STEPS.md §8). His words of 6/12: a link is not brought into the page unless he asks; it is read where it is, whatever its size, the
data taken from it, and only the documents the work needs come to the session's machine. Here: what the request asks and where it
stands, the chosen documents brought by their shared link (any size) or out of his connector's result, their text page by page,
and Claude's answer checked before it is written back for the page. Every file, id and link here is made up; Google Drive is a
stand-in on this machine."""
import base64
import http.server
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
APP = HERE.parent
sys.path.insert(0, str(APP / 'engine'))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(APP / 'steps'))

import combined_fixture  # noqa: E402
from test_steps_inputs import NEED, SIGN_IN, Shared, docx_of, pdf_of  # noqa: E402

import sheet_read  # noqa: E402

pytestmark = pytest.mark.skipif(bool(NEED), reason=f'tools missing: {NEED}')
TOOL = APP / 'steps' / 'sheet_read.py'
AT = '2026-12-06T09:00:00.000Z'
RID = 'rd-20261206-made01'
FOLDER = '1made-up-folder_AAAAAAAAAAAAAAAAA'
F = {k: f'1made-up-file_{k}_' + 'x' * 16 for k in ('approval', 'leaflet', 'scan', 'word', 'private', 'photo', 'bundle')}
GDOC = '1made-up-gdoc_' + 'y' * 16
LISTED = [{'id': F['approval'], 'name': 'Examplin approval.pdf', 'size': 4200, 'path': None},
          {'id': F['leaflet'], 'name': 'leaflet.pdf', 'size': 64 * 1048576, 'path': 'Module 1'},
          {'id': F['scan'], 'name': 'licence scan.pdf', 'size': 9000, 'path': 'Module 1'},
          {'id': F['word'], 'name': 'composition.docx', 'size': 30000, 'path': None},
          {'id': F['private'], 'name': 'price letter.pdf', 'size': 700, 'path': None},
          {'id': F['photo'], 'name': 'carton.png', 'size': 50000, 'path': None},
          {'id': F['bundle'], 'name': 'papers.zip', 'size': 90000, 'path': None}]


def paper(*pages):
    """A made-up PDF: each page its lines of text, or ('scan', words) for a page that is a picture only — ('scan', words, how) for a
    sheet that lay wrongly on the scanner: turned 90 or 180 degrees (anticlockwise), or 'mirror' (no turn reads it)."""
    import io
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for pg in pages:
        if isinstance(pg, tuple) and len(pg) > 2:
            laid_page(c, list(pg[1]), pg[2])
        elif isinstance(pg, tuple):
            combined_fixture.picture_page(c, list(pg[1]))
        else:
            combined_fixture.text_page(c, list(pg), header=False)
    c.save()
    return buf.getvalue()


def laid_page(c, lines, how):
    """A scan of a sheet that lay wrongly on the scanner: the picture of its lines turned (or mirrored) on an upright page."""
    import io
    from PIL import Image, ImageDraw, ImageFont, ImageOps
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.utils import ImageReader
    im = Image.new('L', (1240, 1754), 255)
    d, f = ImageDraw.Draw(im), ImageFont.truetype(combined_fixture.FONT, 34)
    for n, w in enumerate(lines):
        d.text((90, 160 + n * 70), w, font=f, fill=0)
    im = ImageOps.mirror(im) if how == 'mirror' else im.rotate(how, expand=True, fillcolor=255)
    buf = io.BytesIO()
    im.save(buf, 'PNG')
    buf.seek(0)
    c.drawImage(ImageReader(buf), 0, 0, width=A4[0], height=A4[0] * im.size[1] / im.size[0])
    c.showPage()


def photo(*words):
    """A made-up photo of a carton: large words, as a phone takes them."""
    import io
    from PIL import Image, ImageDraw, ImageFont
    im, buf = Image.new('RGB', (1400, 900), 'white'), io.BytesIO()
    d, f = ImageDraw.Draw(im), ImageFont.truetype(combined_fixture.FONT, 64)
    for n, w in enumerate(words):
        d.text((80, 120 + n * 110), w, font=f, fill='black')
    im.save(buf, 'PNG')
    return buf.getvalue()


@pytest.fixture(scope='module')
def drive():
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Shared)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    Shared.files = {}
    yield f'http://127.0.0.1:{srv.server_address[1]}/download?id={{id}}&export=download', Shared.files
    srv.shutdown()


def request(tmp_path, state='asked', tab='product', listing=True, **more):
    """The store's copies as ArtifactData `get` saves them under the request's folder."""
    d = tmp_path / 'reads' / RID
    (d / 'reads' / RID / 'listing').mkdir(parents=True, exist_ok=True)
    req = dict({'tab': tab, 'link': f'https://drive.google.com/drive/folders/{FOLDER}', 'id': FOLDER, 'kind': 'folder', 'name': 'Examplin papers',
                'sheet': None, 'at': AT, 'sent': True, 'listed': listing, 'files': len(LISTED) + 1, 'state': state}, **more)
    (d / 'reads' / f'{RID}.json').write_text(json.dumps(req), encoding='utf-8')
    if listing:
        (d / 'reads' / RID / 'listing' / '0.json').write_text(json.dumps({
            'drive': {'id': FOLDER, 'kind': 'folder', 'name': 'Examplin papers'}, 'listed': AT, 'files': LISTED, 'more': 0, 'native': ['notes'],
            'gdocs': [{'id': GDOC, 'name': 'notes', 'mime': 'application/vnd.google-apps.document', 'path': None}]}), encoding='utf-8')
    return d


def tool(cmd, d, *more, url=None):
    env = dict(os.environ, **({'EBOX_DRIVE_LINK': url, 'NO_PROXY': '127.0.0.1', 'no_proxy': '127.0.0.1'} if url else {}))
    p = subprocess.run([sys.executable, str(TOOL), cmd, str(d), *map(str, more)], capture_output=True, text=True, timeout=600, env=env)
    lines = [] if cmd == 'prompt' else [json.loads(x) for x in p.stdout.splitlines() if x.startswith('{')]
    return p.returncode, lines, p.stdout


def test_plan_says_what_is_asked_and_lists_the_files_of_the_link(tmp_path):
    d = request(tmp_path)
    code, [head, *rows], _ = tool('plan', d)
    assert code == 0 and (head['request'], head['sheet'], head['sheet_ar'], head['kind'], head['state'], head['then']) == (
        RID, 'product', 'بيانات المستحضر', 'folder', 'asked', 'read')
    assert head['files'] == 8 and head['listed'] and head['list'] is None and head['here'] == [] and head['also'] == 'company'   # read once for both sheets
    assert [(r['path'], r['name']) for r in rows] == [(None, 'carton.png'), (None, 'composition.docx'), (None, 'Examplin approval.pdf'), (None, 'notes'),
                                                      (None, 'papers.zip'), (None, 'price letter.pdf'), ('Module 1', 'leaflet.pdf'),
                                                      ('Module 1', 'licence scan.pdf')]
    assert next(r for r in rows if r['name'] == 'notes')['kind'] == 'google'
    for state, then in (('withdrawn', 'withdrawn'), ('done', 'served'), ('failed', 'served')):
        code, [head], _ = tool('plan', request(tmp_path / state, state=state))
        assert code == 2 and head['then'] == then, state
    code, [head], _ = tool('plan', request(tmp_path / 'other', tab='settings'))
    assert code == 2 and head['then'] == 'refused'
    code, [head], _ = tool('plan', request(tmp_path / 'bare', listing=False))       # a link the page could not list: listed here
    assert code == 0 and head['files'] == 0 and 'search_files' in head['list']
    code, [head, *_], _ = tool('plan', request(tmp_path / 'co', tab='company', dossier='p-20261207-made01', company='Example  Biologicals Ltd.', role='holder'))
    assert code == 0 and (head['sheet_ar'], head['for']) == ('بيانات الشركة', {'company': 'Example Biologicals Ltd.', 'role': 'holder'})   # whose data
    assert 'also' not in head
    code, [head, *_], _ = tool('plan', request(tmp_path / 'co2', tab='company'))
    assert code == 0 and 'for' not in head                                          # a link of his own for the company sheet: its company


def test_the_documents_chosen_come_by_their_shared_link_whatever_their_size_and_a_private_one_by_his_connector(tmp_path, drive):
    url, shared = drive
    d = request(tmp_path)
    big = pdf_of(['Examplin 500 mg film-coated tablets', 'Package leaflet: information for the patient'], *[['page of the leaflet']] * 40)
    shared.update({F['approval']: pdf_of(['Registration approval', 'Trade name: Examplin']), F['leaflet']: big})
    code, lines, out = tool('fetch', d, F['approval'], F['leaflet'], F['private'], GDOC, '1not-of-this-link_zzzzzz', url=url)
    by = {x.get('id'): x for x in lines}
    assert by[F['approval']]['arrived'] == len(shared[F['approval']]) and by[F['leaflet']]['arrived'] == len(big)
    assert 'web page' in by[F['private']]['not_by_link'] and 'download_file_content' in by[F['private']]['then']
    assert 'exportMimeType' in by[GDOC]['refused'] and by['1not-of-this-link_zzzzzz']['refused'] == 'not a file of this link'
    assert code == 2 and lines[-1] == {'asked': 5, 'here': 2, 'left': 3}
    assert (d / 'fetch' / f"{F['private']}.nolink").is_file() and 'Examplin approval.pdf' not in out and 'leaflet.pdf' not in out   # ids, never names
    saved = tmp_path / 'result.json'                                         # his connector's result, as the session's tools saved it
    saved.write_text(json.dumps({'id': F['private'], 'title': 'price letter.pdf', 'content': base64.b64encode(pdf_of(['Price: 120 EGP'])).decode()}))
    code, [took], _ = tool('take', d, saved)
    assert code == 0 and took['took'][0]['id'] == F['private'] and not (d / 'fetch' / f"{F['private']}.nolink").exists()
    (tmp_path / 'page.html').write_bytes(SIGN_IN)
    code, [took], _ = tool('take', d, tmp_path / 'page.html', F['scan'])
    assert code == 2 and took['refused'] == [f"{F['scan']}: a web page, not the file"]
    code, lines, _ = tool('fetch', d, F['approval'], url=url)                # what is here is not brought twice
    assert lines[0] == {'id': F['approval'], 'here': (d / 'fetch' / f"{F['approval']}.bin").stat().st_size}


def test_each_document_is_read_page_by_page(tmp_path):
    d = request(tmp_path)
    (d / 'fetch').mkdir()
    (d / 'fetch' / f"{F['approval']}.bin").write_bytes(paper(['Registration approval', 'Trade name: Examplin'], ('scan', ['Signed and stamped']),
                                                               ['Applicant: Example Pharma S.A.E.']))
    (d / 'fetch' / f"{F['word']}.bin").write_bytes(docx_of('Composition of Examplin', 'Examplinol 500 mg'))
    code, [r], _ = tool('text', d, F['approval'], '--no-ocr')
    assert code == 0 and (r['kind'], r['pages'], r['with_text'], r['scanned'], r['not_read']) == ('pdf', 3, 2, 1, [2])
    body = Path(r['out']).read_text(encoding='utf-8')
    assert body.index('=== page 1 ===') < body.index('Trade name: Examplin') < body.index('=== page 2 ===') < body.index('=== page 3 ===') < body.index('Example Pharma')
    code, [r], _ = tool('text', d, F['word'])
    assert (r['kind'], r['pages']) == ('docx', 1) and 'Examplinol 500 mg' in Path(r['out']).read_text(encoding='utf-8')
    code, [r], _ = tool('text', d, F['leaflet'])
    assert code == 1 and 'fetch' in r['error']


def test_a_photo_and_a_scanned_page_are_read_by_ocr(tmp_path):
    from dossier_engine import pdfcraft
    if not pdfcraft.ocr_info():
        pytest.skip('no text recognition on this machine')
    d = request(tmp_path)
    (d / 'fetch').mkdir()
    (d / 'fetch' / f"{F['photo']}.bin").write_bytes(photo('EXAMPLIN 500 MG', 'FILM-COATED TABLETS'))
    (d / 'fetch' / f"{F['scan']}.bin").write_bytes(paper(['Licence to manufacture human medicines, Example Pharma S.A.E.'], ('scan', ['LICENCE No. 4711', 'Example Pharma S.A.E.']),
                                                       ('scan', ['Valid until 2029'])))
    code, [r], _ = tool('text', d, F['photo'])
    assert code == 0 and (r['kind'], r['ocr']) == ('image', [1]) and 'EXAMPLIN' in Path(r['out']).read_text(encoding='utf-8').upper()
    code, [r], _ = tool('text', d, F['scan'], '--pages', '2')                # the page asked for first
    body = Path(r['out']).read_text(encoding='utf-8')
    assert (r['pages'], r['scanned'], r['ocr'], r['not_read']) == (3, 2, [2], [3]) and '4711' in body.split('=== page 3 ===')[0]
    code, [r], _ = tool('text', d, F['scan'], '--pages', '3')                # then another: the page read before stays read
    body = Path(r['out']).read_text(encoding='utf-8')
    assert (r['ocr'], r['earlier'], r['not_read']) == ([3], [2], []) and '4711' in body and '2029' in body
    code, [r], _ = tool('look', d, F['scan'], 2)                             # a page as a picture, for what the OCR leaves in doubt
    from PIL import Image
    with Image.open(r['look']) as im:
        assert code == 0 and r['page'] == 2 and max(im.size) <= 2000 and im.size == tuple(r['size']) and im.size[1] > im.size[0]
    code, [r], _ = tool('look', d, F['photo'], 1)
    assert code == 0 and Path(r['look']).is_file()
    assert tool('look', d, F['scan'], 9)[1][0]['error'] == 'no such page'
    (d / 'fetch' / f"{F['word']}.bin").write_bytes(docx_of('Composition of Examplin'))
    assert 'read its text' in tool('look', d, F['word'], 1)[1][0]['error']


LICENCE = ['MANUFACTURING LICENCE No. 4711', 'Example Pharma S.A.E., 10 Example Street, Example City',
           'Licensed to manufacture human medicines: tablets, capsules and syrups', 'Issued on 01 March 2024 and valid until 28 February 2029',
           'Commercial register number 123456, tax card 987-654-321', 'The responsible manager is a registered pharmacist',
           'This licence is renewed every five years on request']


def test_a_page_scanned_on_its_side_or_upside_down_is_read_turned_and_a_doubtful_reading_is_said(tmp_path):
    """A real reading (13/12): a commercial register scanned lying on its side came back as thousands of characters of nonsense,
    and no page of it was listed weak — a session that trusted the list would have answered from nonsense. A page whose reading
    is doubtful as it is scanned is read again turned, the turn taken by the program's own rule for a photo: it is listed in
    `turned`, and `look` shows it upright. A page no turn reads stays as it is and is listed in `weak`, however many characters
    came out of it. Made-up pages."""
    from dossier_engine import pdfcraft
    if not pdfcraft.ocr_info():
        pytest.skip('no text recognition on this machine')
    d = request(tmp_path)
    (d / 'fetch').mkdir()
    (d / 'fetch' / f"{F['scan']}.bin").write_bytes(paper(('scan', LICENCE), ('scan', LICENCE, 90), ('scan', LICENCE, 180), ('scan', LICENCE, 'mirror')))
    code, [r], _ = tool('text', d, F['scan'], '--pages', '1-2')
    pages = sheet_read.earlier(Path(r['out']))
    assert code == 0 and (r['scanned'], r['ocr'], r['not_read'], r['weak'], r['turned']) == (4, [1, 2], [3, 4], [], [2])
    for n in (1, 2):                                                        # the page on its side reads as the upright one does
        assert 'MANUFACTURING LICENCE No. 4711' in pages[n] and 'valid until 28 February 2029' in pages[n], pages[n]
    code, [r], _ = tool('text', d, F['scan'])                               # the rest; the pages read before keep their reading and their turn
    pages = sheet_read.earlier(Path(r['out']))
    assert (r['ocr'], r['earlier'], r['not_read'], r['weak'], r['turned']) == ([3, 4], [1, 2], [], [4], [2, 3])
    assert 'Commercial register number 123456' in pages[3] and 'renewed every five years' in pages[3], pages[3]
    assert 'LICENCE' not in pages[4] and not sheet_read.thin(pages[4])       # characters enough, and not one word of the page
    assert sheet_read.turns(d, F['scan']) == {2: 90, 3: 180}
    from PIL import Image
    for n, wide in ((1, False), (2, True)):                                 # the page on its side is shown upright: its lines lie flat
        code, [r], _ = tool('look', d, F['scan'], n)
        with Image.open(r['look']) as im:
            assert code == 0 and (im.size[0] > im.size[1]) is wide and r.get('turned') == (90 if wide else None)
    # the measure of a reading, from the reader's own table of its words (level 5: a word; its width, height, confidence, text)
    head = 'level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n'
    row = lambda w, h, conf, text, level=5: f'{level}\t1\t1\t1\t1\t1\t0\t0\t{w}\t{h}\t{conf}\t{text}\n'    # noqa: E731
    q = sheet_read.measure(head + row(400, 40, -1, '', 4) + row(90, 30, 96.5, 'Licence') + row(20, 30, 91, 'No') + row(30, 80, 40, 'xq1') +
                           row(60, 30, 69.9, '4711') + row(10, 10, 95, ' '))
    assert q == {'words': 4, 'low': 50.0, 'mean': 74.3, 'flat': 2 / 3} and not sheet_read.sure(q)
    assert sheet_read.measure('') == {'words': 0, 'low': 0.0, 'mean': 0.0, 'flat': 0.0} and not sheet_read.sure(sheet_read.measure(''))
    assert sheet_read.sure({'words': 10, 'low': sheet_read.SURE, 'mean': 80.0, 'flat': 1.0})


OMIT = object()
CO = {'name_en': 'Example Biologicals Ltd.', 'address_en': 'Plot 1, Example Road, Example City', 'license': 'Manufacturing licence No. 0000 (made up)',
      'signer': {'name_ar': None, 'name_en': None, 'title_ar': None, 'title_en': None}, 'cr': None,
      'remarks': ['لا سجل تجاري ولا بطاقة ضريبية في المجلد.'], 'where': {'name_en': {'file': 'Examplin approval.pdf', 'page': 2}}}


def answer_file(tmp_path, **over):
    a = {'answer': {'name': 'Examplin', 'applicant': 'Example Pharma S.A.E.', 'substances': [{'name': 'Examplinol', 'strength': '500 mg', 'maker': None, 'maker_country': None}],
                    'events': [{'date': '2026-01-10', 'what': 'registration licence issued, final', 'file': 'Examplin approval.pdf', 'page': 1}],
                    'remarks': ['لا تذكر الأوراق مصدر المادة الفعالة.'], 'where': {'name': {'file': 'Examplin approval.pdf', 'page': 1}}},
         'company': None, 'papers': [{'id': F['approval'], 'pages': '1-3'}, {'id': F['word']}],
         'said': 'قرأ Claude مستندين من المجلد، ولم يجد فيهما مصدر المادة الفعالة.'}
    a.update(over)
    a = {k: v for k, v in a.items() if v is not OMIT}
    p = tmp_path / 'answer.json'
    p.write_text(json.dumps(a, ensure_ascii=False), encoding='utf-8')
    return p


def test_the_answer_is_checked_and_written_for_the_page(tmp_path):
    d = request(tmp_path)
    code, [r], _ = tool('answer', d, answer_file(tmp_path))
    assert code == 0 and r['filled'] == ['name', 'applicant', 'substances'] and r['papers'] == 2
    done = json.loads((d / 'done.json').read_text(encoding='utf-8'))
    assert done['state'] == 'done' and done['answer']['name'] == 'Examplin' and done['said'].startswith('قرأ Claude')
    assert done['papers'] == [{'name': 'Examplin approval.pdf', 'drive': f"https://drive.google.com/open?id={F['approval']}", 'pages': '1-3'},
                              {'name': 'composition.docx', 'drive': f"https://drive.google.com/open?id={F['word']}", 'pages': None}]
    assert done['company'] is None and r['company'] == []                     # none of the company's papers in the folder
    code, [r], _ = tool('answer', d, answer_file(tmp_path, company=CO))       # his words of 7/12: the first reading gives the company's data too
    done = json.loads((d / 'done.json').read_text(encoding='utf-8'))
    assert code == 0 and r['company'] == ['name_en', 'address_en', 'license'] and done['company'] == CO and done['answer']['name'] == 'Examplin'
    code, [r], _ = tool('answer', d, answer_file(tmp_path, answer={}, papers=[], company=CO))
    assert code == 0 and r['filled'] == [] and r['company'] == ['name_en', 'address_en', 'license']     # the company alone is something found
    for over, word in ((dict(answer={'trade_name': 'Examplin'}), 'keys the sheet does not ask for'),
                       (dict(papers=[{'id': '1not-of-this-link_zzzzzz'}]), 'not a file of this link'),
                       (dict(said='Read 2 files.'), 'formal Arabic'), (dict(said='قرأ Claude الملف /tmp/x.pdf'), 'no address'),
                       (dict(answer={'name': 'Examplin', 'remarks': ['no source']}), 'remarks'),
                       (dict(answer={'name': 'Examplin', 'where': {'name': {'file': 'a.pdf', 'page': '1'}}}), 'where'),
                       (dict(answer={}, papers=[]), 'write `failed`'),
                       (dict(company=OMIT), 'company: the data of the company'), (dict(company=['Example']), 'company: the data of the company'),
                       (dict(company=dict(CO, substances=[])), 'company: keys the sheet does not ask for'),
                       (dict(company=dict(CO, remarks=['no register'])), 'company.remarks'),
                       (dict(company=dict(CO, where={'name': {'file': 'a.pdf', 'page': 1}})), 'company.where')):
        code, [r], _ = tool('answer', d, answer_file(tmp_path, **over))
        assert code == 2 and any(word in x for x in r['refused']), (over, r)
    company = request(tmp_path / 'company', tab='company')
    code, [r], _ = tool('answer', company, answer_file(tmp_path, answer={'name_en': 'Example Pharma S.A.E.', 'phone': '+20 2 0000 0000',
                                                                        'signer': {'name_ar': 'فلان الفلاني', 'name_en': '', 'title_ar': 'المدير العام', 'title_en': ''}},
                                                       company=OMIT))
    assert code == 0 and r['filled'] == ['name_en', 'phone', 'signer'] and 'company' not in r
    assert 'company' not in json.loads((company / 'done.json').read_text(encoding='utf-8'))
    code, [r], _ = tool('answer', company, answer_file(tmp_path, answer={'name_en': 'Example Pharma S.A.E.'}, company=CO))
    assert code == 2 and any('only a product sheet' in x for x in r['refused'])
    code, [r], _ = tool('answer', request(tmp_path / 'gone', state='withdrawn'), answer_file(tmp_path))
    assert code == 2 and 'withdrawn' in r['refused']


def test_a_file_link_and_what_the_session_listed_itself_are_files_of_the_request(tmp_path):
    d = request(tmp_path, listing=False, kind='file', id=F['approval'], link=f"https://drive.google.com/file/d/{F['approval']}/view", name='Examplin approval.pdf')
    code, [head, row], _ = tool('plan', d)
    assert head['list'] is None and (row['id'], row['name']) == (F['approval'], 'Examplin approval.pdf')
    bare = request(tmp_path / 'bare', listing=False)
    (bare / 'listing.json').write_text(json.dumps([{'id': F['word'], 'name': 'composition.docx', 'size': 30000}]), encoding='utf-8')
    code, [head, row], _ = tool('plan', bare)                                # listed by the session: nothing more to list
    assert head['list'] is None and head['files'] == 1 and (row['name'], row['size']) == ('composition.docx', 30000)
    code, [r], _ = tool('answer', bare, answer_file(tmp_path, papers=[{'id': F['word']}]))
    assert code == 0 and r['papers'] == 1


def test_an_archive_of_the_link_is_opened_and_each_of_its_files_is_read_and_named_as_his(tmp_path):
    import io
    import zipfile
    d = request(tmp_path)
    (d / 'fetch').mkdir()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('approval.pdf', paper(['Registration approval', 'Trade name: Examplin 500 mg film-coated tablets']))
        z.writestr('old/composition.docx', docx_of('Composition of Examplin', 'Examplinol 500 mg'))
    (d / 'fetch' / f"{F['bundle']}.bin").write_bytes(buf.getvalue())
    code, [r], _ = tool('text', d, F['bundle'])
    assert code == 0 and r['kind'] == 'archive' and [(m['id'], m['name'], m['kind']) for m in r['members']] == [
        (F['bundle'] + '~1', 'approval.pdf', 'pdf'), (F['bundle'] + '~2', 'old/composition.docx', 'docx')]
    code, [r], _ = tool('text', d, F['bundle'] + '~1')
    assert code == 0 and r['kind'] == 'pdf' and 'Trade name: Examplin' in Path(r['out']).read_text(encoding='utf-8')
    code, [head, *rows], _ = tool('plan', d)
    assert head['files'] == 10 and ('papers.zip › old/composition.docx', 'member') in [(x['name'], x['kind']) for x in rows]
    code, lines, _ = tool('fetch', d, F['bundle'] + '~2')                    # it is here: nothing is asked of his Drive
    assert lines[0] == {'id': F['bundle'] + '~2', 'here': (d / 'fetch' / f"{F['bundle']}~2.bin").stat().st_size}
    code, [r], _ = tool('answer', d, answer_file(tmp_path, papers=[{'id': F['bundle'] + '~1', 'pages': '1'}]))
    done = json.loads((d / 'done.json').read_text(encoding='utf-8'))
    assert code == 0 and done['papers'] == [{'name': 'papers.zip › approval.pdf', 'drive': f"https://drive.google.com/open?id={F['bundle']}", 'pages': '1'}]
    (d / 'fetch' / f"{F['bundle']}~2.bin").unlink()                         # a file of it gone from here is opened again, not fetched
    code, lines, _ = tool('fetch', d, F['bundle'] + '~2')
    assert lines[0] == {'id': F['bundle'] + '~2', 'refused': f"a file inside an archive: text {F['bundle']} opens it"}


def test_the_prompt_is_the_pages_own(tmp_path):
    code, _, out = tool('prompt', request(tmp_path))
    product, _, co = out.partition('\nTHE COMPANY\n')
    assert code == 0 and product.strip() == sheet_read.prompt_of('product').strip() and '"substances"' in product
    assert 'the applicant you named above' in co and co.strip().endswith(sheet_read.prompt_of('company').strip()) and '"signer"' in co
    code, _, out = tool('prompt', request(tmp_path / 'c', tab='company'))
    assert '"signer"' in out and '"substances"' not in out
