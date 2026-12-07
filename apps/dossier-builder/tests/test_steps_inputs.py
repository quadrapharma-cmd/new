"""eBOX step by step: his files brought for the reading (steps/driver.py `inputs`, steps/drive_link.py; STEPS.md §4).

The files tab lists what he gave — any number of Google Drive links (a folder, or one file) and files of any kind and size
uploaded to the page's store (what the store does not take as it is, or a large file, in parts, each inside a PDF). The session
brings the bytes into the dossier's folder: a Drive file by its shared link where it is shared, else out of his connector's
result; an asset as the store gives it. Here: what is still to bring, each file checked and placed as the reading takes it —
an archive opened, two files of one name both kept, a file named by what it holds — a file that did not arrive said and never
skipped silently, and what became of each file in step 1's record, by the id the files tab knows it by.
Every file, id and link here is made up; Google Drive is a stand-in on this machine."""
import base64
import hashlib
import http.server
import io
import json
import os
import subprocess
import sys
import threading
import urllib.parse
import zipfile
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
APP = HERE.parent
sys.path.insert(0, str(APP / 'engine'))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(APP / 'steps'))

from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.pdfgen import canvas  # noqa: E402

import combined_fixture  # noqa: E402
import driver  # noqa: E402
from test_decide import NEED  # noqa: E402
from test_steps_driver import COMPANY, SHEET, drv, record  # noqa: E402

pytestmark = pytest.mark.skipif(bool(NEED), reason=f'tools missing: {NEED}')
LINK = APP / 'steps' / 'drive_link.py'
AT = '2026-12-03T09:00:00.000Z'
FOLDER = '1made-up-folder_AAAAAAAAAAAAAAAAA'
F = {k: f'1made-up-file_{k}_' + 'x' * 16 for k in ('combined', 'word', 'one', 'bare', 'big', 'twin')}
A = {k: f'{n:032x}' for n, k in enumerate(('leaflet', 'zip1', 'zip2', 'docx', 'changed', 'cut1', 'cut2', 'gone', 'broken', 'photo'), 0xa0)}
NOT_ALL = 'لم يصل إلى Claude سليمًا 5 ملفات من ملفاتك، وقُرئ ما وصل. ملفات مضغوطة تعذّر فتحها: 1. السبب أمام كل ملف في تبويب «الملفات».'
SIGN_IN = b'<!DOCTYPE html>\n<html><head><title>Sign in</title></head><body>Sign in to continue to Drive</body></html>'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def pdf_of(*pages):
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for lines in pages:
        combined_fixture.text_page(c, list(lines))
    c.save()
    return buf.getvalue()


def docx_of(*lines):
    import docx
    doc, buf = docx.Document(), io.BytesIO()
    for line in lines:
        doc.add_paragraph(line)
    doc.save(buf)
    return buf.getvalue()


def zip_of(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for name, raw in files.items():
            z.writestr(name, raw)
    return buf.getvalue()


def png_of(words):
    from PIL import Image, ImageDraw
    im, buf = Image.new('RGB', (900, 1200), 'white'), io.BytesIO()
    ImageDraw.Draw(im).text((60, 80), words, fill='black')
    im.save(buf, 'PNG')
    return buf.getvalue()


def carried(raw):
    """Bytes inside a PDF as the page carries a part (index.html `carried`): they lie in it as they are, from `offset` on."""
    head = b'%PDF-1.7\n%\xe2\xe3\xcf\xd3\n7 0 obj\n<< /Type /EmbeddedFile /Length ' + str(len(raw)).encode() + b' >>\nstream\n'
    return head + raw + b'\nendstream\nendobj\n%%EOF\n', len(head)


def direct(asset, name, raw, kind='pdf', mime='application/pdf'):
    """An upload the store took as it is: (its entry in the dossier's list, {asset: the stored bytes})."""
    return {'id': asset, 'name': name, 'size': len(raw), 'type': mime, 'kind': kind, 'at': AT, 'sha256': sha(raw)}, {asset: raw}


def in_parts(assets, name, raw, kind):
    """An upload carried in parts, each inside a PDF: (its entry, {asset: the stored PDF})."""
    step = -(-len(raw) // len(assets))
    parts, store = [], {}
    for i, asset in enumerate(assets):
        piece = raw[i * step:(i + 1) * step]
        store[asset], offset = carried(piece)
        parts.append({'asset': asset, 'offset': offset, 'length': len(piece), 'sha256': sha(piece)})
    return {'id': assets[0], 'name': name, 'size': len(raw), 'type': '', 'kind': kind, 'at': AT, 'parts': parts}, store


class Shared(http.server.BaseHTTPRequestHandler):
    """Google Drive's download link, stood in: a file shared by link is given to anyone; any other answers with the sign-in page."""
    files = {}

    def do_GET(self):                                    # noqa: N802
        fid = (urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get('id') or [''])[0]
        body = self.files.get(fid)
        kind = 'application/octet-stream' if body is not None else 'text/html; charset=utf-8'
        body = SIGN_IN if body is None else body
        self.send_response(200)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


@pytest.fixture(scope='module')
def drive():
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Shared)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    Shared.files = {}
    yield f'http://127.0.0.1:{srv.server_address[1]}/download?id={{id}}&export=download', Shared.files
    srv.shutdown()


def by_link(url, d, *more):
    p = subprocess.run([sys.executable, str(LINK), str(d), *map(str, more)], capture_output=True, text=True, timeout=300,
                       env={**os.environ, 'EBOX_DRIVE_LINK': url, 'NO_PROXY': '127.0.0.1', 'no_proxy': '127.0.0.1'})
    lines = (p.stdout + p.stderr).strip().splitlines()
    return p.returncode, lines[:-1], json.loads(lines[-1])


def inp(d, *args):
    code, out = drv('inputs', d, *args)
    try:
        return code, json.loads(out)
    except ValueError:
        return code, out


def dossier(tmp, source, sid='s-test-1'):
    """A dossier's folder as a wake leaves it before the reading: his sheets taken (`new`), his request for step 1 given
    (`said`), and what `next` says of it."""
    d = Path(tmp) / sid
    d.mkdir(parents=True)
    doc = {'sheet': sid, 'company': COMPANY['id'], 'source': source, 'asked': {'1': {'id': 'r-1-0', 'at': AT}}}
    (d / 'page-inputs.json').write_text(json.dumps({'sheet': dict(SHEET, id=sid), 'company': COMPANY, 'run': doc}, ensure_ascii=False), encoding='utf-8')
    code, out = drv('new', d, d / 'page-inputs.json', 'session_steps')
    assert code == 0, out
    made = json.loads(out)
    (d / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    assert drv('said', d, d / 'page-run.json')[0] == 0
    return d, doc, made, json.loads(drv('next', d)[1])


def again(d, doc, rid):
    """He asks for the reading again («اقرأ الملفات من جديد», «أعد المحاولة»): a new request, as the page keeps it."""
    doc['asked']['1'] = {'id': rid, 'at': AT}
    (d / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    assert drv('said', d, d / 'page-run.json')[0] == 0
    return json.loads(drv('next', d)[1])


def store_gives(d, store, *assets):
    """Artifact `read` of an asset with `out_dir`: the file named by its asset id and its type's extension."""
    (d / 'fetch').mkdir(exist_ok=True)
    for a in assets:
        (d / 'fetch' / (a + ('.png' if store[a][:4] == b'\x89PNG' else '.pdf'))).write_bytes(store[a])


def tree(folder):
    return sorted(p.relative_to(folder).as_posix() for p in Path(folder).rglob('*') if p.is_file())


@pytest.fixture(scope='module')
def brought(tmp_path_factory, drive):
    """One dossier with everything the files tab can list: two links (a folder and a single file) and nine uploads — and each
    way a file arrives, or does not."""
    url, shared = drive
    base = tmp_path_factory.mktemp('inputs')
    made = base / 'made'
    combined_fixture.build(made)
    raw = {'combined': (made / 'Combined dossier.pdf').read_bytes(), 'word': (made / 'MODULE - I ZENTORIX.doc').read_bytes(),
           'one': pdf_of(['Annex A', 'Certificate of analysis of batch QA-1'], ['Annex A, page 2', 'The batch complies.']),
           'twin': pdf_of(['Annex B', 'Certificate of suitability, a made-up one']),
           'bare': pdf_of(['Stability summary', 'Storage below 30 C, 24 months.']),
           'leaflet': pdf_of(['Package leaflet', 'Read all of this leaflet carefully.']),
           'docx': docx_of('Pharmacovigilance summary', 'A made-up Word file that carries no extension.'),
           'photo': png_of('A photographed certificate, made up'),
           'zip': zip_of({'inner/one.pdf': pdf_of(['Inside the archive', 'A made-up certificate.']),
                          'two.docx': docx_of('Process validation scheme', 'A made-up Word file inside an archive.'),
                          'table.xlsx': b'PK\x03\x04 not a sheet anyone reads here'}),
           'changed': pdf_of(['A file that changed on its way']), 'gone': pdf_of(['A file the store no longer holds']),
           'cut': bytes(range(256)) * 40, 'broken': b'PK\x03\x04' + b'\x00' * 64 + b'this is not an archive'}
    files = [{'id': F['combined'], 'name': 'Combined dossier.pdf', 'size': len(raw['combined']), 'path': None, 'from': FOLDER, 'at': AT},
             {'id': F['word'], 'name': 'MODULE - I ZENTORIX.doc', 'size': len(raw['word']), 'path': 'Module 1/word', 'from': FOLDER, 'at': AT},
             {'id': F['bare'], 'name': 'Stability summary', 'size': len(raw['bare']), 'path': None, 'from': FOLDER, 'at': AT},
             {'id': F['big'], 'name': 'big scan.pdf', 'size': 30 * 1048576, 'path': 'scans', 'from': FOLDER, 'at': AT},
             {'id': F['twin'], 'name': 'annex.pdf', 'size': len(raw['twin']), 'path': None, 'from': FOLDER, 'at': AT},
             {'id': F['one'], 'name': 'annex.pdf', 'size': len(raw['one']), 'path': None, 'from': F['one'], 'at': AT}]
    ups, store = [], {}
    for entry, held in (direct(A['leaflet'], 'leaflet.pdf', raw['leaflet']),
                        in_parts([A['zip1'], A['zip2']], 'papers.zip', raw['zip'], 'archive'),
                        in_parts([A['docx']], 'Word file', raw['docx'], 'word'),
                        direct(A['changed'], 'changed.pdf', raw['changed']),
                        in_parts([A['cut1'], A['cut2']], 'cut.bin', raw['cut'], 'other'),
                        direct(A['gone'], 'gone.pdf', raw['gone']),
                        in_parts([A['broken']], 'broken.zip', raw['broken'], 'archive'),
                        direct(A['photo'], 'photo.png', raw['photo'], 'image', 'image/png')):
        ups.append(entry)
        store.update(held)
    ups.append({'id': 'not-an-asset', 'name': 'odd.pdf', 'size': 10, 'type': 'application/pdf', 'kind': 'pdf', 'at': AT, 'sha256': '0' * 64})
    store[A['changed']] = raw['changed'] + b'\n% changed since he uploaded it'
    store[A['cut2']] = store[A['cut2']][:-40] + b'x' * 40                      # a part whose bytes are not the ones he uploaded
    store[A['photo']] = png_of('The same picture, stored in another encoding')
    del store[A['gone']]
    source = {'drives': [{'id': FOLDER, 'kind': 'folder', 'name': 'Zentorix', 'listed': AT, 'total': 5, 'more': 0, 'native': ['Notes']},
                         {'id': F['one'], 'kind': 'file', 'name': 'annex.pdf', 'listed': AT, 'total': 1, 'more': 0, 'native': []}],
              'files': files, 'uploads': ups, 'drive': None, 'drive_id': None, 'listed': None, 'total': None, 'more': None, 'native': None}
    d, doc, new, nx = dossier(base, source)
    seen = {'new': new, 'next': nx, 'raw': raw, 'doc': doc}
    seen['plan1'] = inp(d, 'plan')
    seen['view-fetching'] = record(d, 1)
    seen['run-early'] = drv('run', d, 1)
    seen['place-twice'] = None
    store_gives(d, store, *[a for a in seen['plan1'][1]['assets']['ids'] if a in store])
    shared.update({F['combined']: raw['combined'], F['twin']: raw['twin']})     # two of his Drive files are shared by link
    seen['link'] = by_link(url, d)
    seen['plan2'] = inp(d, 'plan')
    # his connector's results: one the session's tools saved to a file, one that is the file's own bytes, one that came back
    # inside the conversation (the session's transcript holds it)
    saved = base / 'mcp-Google_Drive-download_file_content-1.txt'
    saved.write_text(json.dumps({'content': base64.b64encode(raw['word']).decode(), 'id': F['word'], 'mimeType': 'application/msword',
                                 'title': 'MODULE - I ZENTORIX.doc'}), encoding='utf-8')
    blob = base / 'mcp-Google_Drive-blob-1.pdf'
    blob.write_bytes(raw['one'])
    inline = json.dumps({'content': base64.b64encode(raw['bare']).decode(), 'id': F['bare'], 'mimeType': 'application/pdf', 'title': 'Stability summary'})
    talk = base / 'transcript.jsonl'
    talk.write_text('\n'.join(json.dumps(x) for x in (
        {'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'name': 'download_file_content', 'input': {'fileId': F['bare']}}]}},
        {'type': 'user', 'message': {'role': 'user', 'content': [{'type': 'tool_result', 'content': [{'type': 'text', 'text': inline}]}]}},
        {'type': 'user', 'message': {'role': 'user', 'content': 'content of another talk, no file in it'}})) + '\n', encoding='utf-8')
    seen['take'] = [inp(d, 'take', saved), inp(d, 'take', blob, F['one']), inp(d, 'take', talk),
                    inp(d, 'take', blob, '1made-up-file_of_another_dossier'), inp(d, 'take', base / 'no-such-file')]
    seen['plan3'] = inp(d, 'plan')
    seen['view-arrived'] = record(d, 1)
    seen['place'] = inp(d, 'place')
    seen['tree'] = tree(d / 'received')
    seen['view-placed'] = record(d, 1)
    seen['plan-placed'], seen['place-twice'] = inp(d, 'plan'), drv('inputs', d, 'place')
    seen['next-placed'] = json.loads(drv('next', d)[1])
    code, out = drv('run', d, 1)
    assert code == 0, out
    seen['view'] = record(d, 1)
    seen['after'] = (inp(d, 'plan'), drv('inputs', d, 'place'))
    return d, seen


def test_what_is_still_to_bring_is_said_and_the_reading_waits_for_it(brought):
    """His request for the reading: `next` hands step 1 out with his files to bring first. `plan` says what is not on this
    machine yet — every asset of his uploads (each part of a file carried in parts), every Drive file with how it is tried —
    and marks the step as running: its record says his files are being brought, each file by its id waiting, and the reading
    itself is refused until they are placed."""
    d, seen = brought
    assert seen['new']['links'] == 2 and seen['new']['drive_files'] == 6 and seen['new']['uploads'] == 9
    nx = seen['next']
    assert (nx['do'], nx['step'], nx['request'], nx['refused'], nx['files']) == ('run', 1, 'r-1-0', None, 'bring')
    code, p = seen['plan1']
    assert code == 0 and p['files'] == 15 and p['there'] == 0 and p['ready'] is False and p['partial'] == []
    assert p['assets'] == {'out_dir': str(d / 'fetch'), 'ids': [A[k] for k in ('leaflet', 'zip1', 'zip2', 'docx', 'changed', 'cut1', 'cut2', 'gone', 'broken', 'photo')]}
    assert [(x['id'], x['how']) for x in p['drive']] == [(F[k], 'link') for k in ('combined', 'word', 'bare', 'big', 'twin', 'one')]
    assert p['drive'][3]['bytes'] == 30 * 1048576
    v = seen['view-fetching']
    assert v['state'] == 'running' and v['request'] == 'r-1-0' and v['headline'] == 'يُحضر Claude ملفاتك: وصل 0 من 15.' and 'said' not in v
    states = {x['id']: x['state'] for x in v['inputs']}
    assert len(states) == 15 and states.pop('not-an-asset') == 'bad' and set(states.values()) == {'waiting'}
    code, out = seen['run-early']
    assert code == 2 and 'REFUSED' in out and 'inputs' in out


def test_a_drive_file_comes_by_its_shared_link_or_out_of_the_connectors_result(brought):
    """The shared link is tried first for every Drive file: nothing of a file passes through the conversation, whatever its
    size. One that is not shared answers with Google's sign-in page, which is never taken for the file: it is left for his
    connector when the connector gives a file of that size, and has no way otherwise. A connector's result is taken from the
    file the session's tools saved, from the file's own bytes with its id, or from the session's transcript; nothing of a file
    is printed, and a file of another dossier is refused."""
    d, seen = brought
    code, lines, end = seen['link']
    assert code == 0 and end == {'tried': 6, 'arrived': 2, 'left': 4}
    said = {l.split()[0]: l for l in lines}
    assert set(said) == set(F.values()) and 'arrived' in said[F['combined']] and 'arrived' in said[F['twin']]
    assert all('not shared by link' in said[F[k]] for k in ('word', 'bare', 'big', 'one'))
    assert not any(name in ' '.join(lines) for name in ('Combined', 'annex', 'ZENTORIX', 'Stability'))        # ids and sizes only
    assert (d / 'fetch' / (F['combined'] + '.bin')).read_bytes() == seen['raw']['combined']
    assert not list((d / 'fetch').glob('*.part')) and (d / 'fetch' / (F['big'] + '.nolink')).exists()
    code, p = seen['plan2']
    assert [(x['id'], x['how']) for x in p['drive']] == [(F['word'], 'connector'), (F['bare'], 'connector'), (F['big'], 'none'), (F['one'], 'connector')]
    assert p['assets']['ids'] == [A['gone']] and p['ready'] is False                # the store did not give it: `place` says so
    saved, blob, talk, other, nothing = seen['take']
    assert saved == (0, {'took': [{'id': F['word'], 'bytes': len(seen['raw']['word']), 'as_listed': True}], 'refused': [],
                         'left': sorted([F['bare'], F['big'], F['one']])})
    assert blob[1]['took'] == [{'id': F['one'], 'bytes': len(seen['raw']['one']), 'as_listed': True}] and blob[1]['left'] == sorted([F['bare'], F['big']])
    assert talk == (0, {'took': [{'id': F['bare'], 'bytes': len(seen['raw']['bare']), 'as_listed': True}], 'refused': [], 'left': [F['big']]})
    assert other[0] == 2 and other[1]['took'] == [] and 'not a Drive file of this dossier' in other[1]['refused'][0]
    assert nothing[0] == 2 and 'not a file' in nothing[1]['refused'][0]
    for k in ('word', 'one', 'bare'):
        assert (d / 'fetch' / (F[k] + '.bin')).read_bytes() == seen['raw'][k] and not (d / 'fetch' / (F[k] + '.nolink')).exists()
    code, p = seen['plan3']
    assert p['there'] == 12 and p['drive'] == [{'id': F['big'], 'bytes': 30 * 1048576, 'how': 'none'}]      # two of them are found changed at `place`
    v = seen['view-arrived']
    assert v['headline'] == 'يُحضر Claude ملفاتك: وصل 12 من 15.'
    assert sorted(x['id'] for x in v['inputs'] if x['state'] == 'waiting') == sorted([F['big'], A['gone']])


def test_his_files_stand_as_the_reading_takes_them_and_what_did_not_arrive_is_said(brought):
    """`place`: the folder the reading reads, made from what was brought. A Drive file under its subfolder; two files of one
    name both there; a PDF and a Word file that carry no extension named by what they hold; an upload carried in parts joined,
    each part checked; an archive opened into a folder of its name. A file that did not arrive, or not as he gave it, is said —
    which, and why, in words he can act on — and what arrived is read."""
    d, seen = brought
    code, p = seen['place']
    assert code == 0 and p['files'] == 15 and p['placed'] == 11 and p['received'] == str(d / 'received')
    assert sorted(p['missing']) == sorted([F['big'], A['gone']]) and sorted(p['bad']) == sorted([A['changed'], A['cut1'], 'not-an-asset'])
    assert p['unread'] == [A['broken']]
    assert p['tell'] == NOT_ALL
    assert seen['tree'] == sorted(['Combined dossier.pdf', 'Module 1/word/MODULE - I ZENTORIX.doc', 'Stability summary.pdf', 'annex.pdf', 'annex (2).pdf',
                                   'leaflet.pdf', 'papers.zip/inner/one.pdf', 'papers.zip/two.docx', 'papers.zip/table.xlsx', 'Word file.docx', 'photo.png'])
    raw = seen['raw']
    assert (d / 'received' / 'annex.pdf').read_bytes() == raw['twin'] and (d / 'received' / 'annex (2).pdf').read_bytes() == raw['one']
    assert (d / 'received' / 'Word file.docx').read_bytes() == raw['docx'] and (d / 'received' / 'Stability summary.pdf').read_bytes() == raw['bare']
    fetch = d / 'fetch'
    assert (fetch / f"joined-{A['zip1']}.bin").read_bytes() == raw['zip'] and not list(fetch.glob(A['zip2'] + '.*'))      # joined: its parts are not kept
    assert list(fetch.glob(A['cut1'] + '.*')) and not (fetch / f"joined-{A['cut1']}.bin").exists()                       # not joined: nothing is pretended
    v = seen['view-placed']
    by = {x['id']: x for x in v['inputs']}
    assert v['state'] == 'running' and by[F['combined']] == {'id': F['combined'], 'state': 'fetched'} and by[A['zip1']]['state'] == 'fetched'
    assert by[F['big']]['state'] == 'missing' and 'أكبر من ١٠ ميجابايت' in by[F['big']]['note'] and 'ارفعه من جهازك' in by[F['big']]['note']
    assert by[A['gone']]['state'] == 'missing' and 'ارفعه من جديد' in by[A['gone']]['note']
    assert all(by[k]['state'] == 'bad' and by[k]['note'] for k in (A['changed'], A['cut1'], 'not-an-asset'))
    assert by[A['broken']]['state'] == 'unread' and by[A['broken']]['note']
    # the folder stands for this request: nothing is brought or placed twice, and the reading is next
    assert seen['plan-placed'] == (0, {'ready': True, 'placed': True, 'then': 'run <dir> 1'})
    code, out = seen['place-twice']
    assert code == 2 and 'REFUSED' in out and 'run <dir> 1' in out
    nx = seen['next-placed']
    assert (nx['do'], nx['step'], nx['files'], nx.get('interrupted')) == ('run', 1, 'placed', True)


def test_the_files_tab_is_told_what_the_reading_made_of_each_file(brought):
    """Step 1's record names each file by the id the files tab lists it under: read, with its pages and where they stand in
    the whole; an archive with what was in it, file by file; a Word copy of pages that are in a PDF set aside; a file that did
    not arrive, with what he does about it. The record's first alert says that not everything arrived."""
    d, seen = brought
    v = seen['view']
    assert v['state'] == 'done' and v['request'] == 'r-1-0' and v.get('inputs_more') is None
    by = {x['id']: x for x in v['inputs']}
    assert len(by) == 15
    whole = by[F['combined']]
    assert (whole['state'], whole['pages'], whole['to'] - whole['from'] + 1) == ('read', 47, 47) and 'note' not in whole
    assert by[F['word']]['state'] == 'aside' and 'نسخة Word من جزء في ملف PDF' in by[F['word']]['note']
    assert (by[F['one']]['state'], by[F['one']]['pages']) == ('read', 2) and (by[F['twin']]['state'], by[F['twin']]['pages']) == ('read', 1)
    assert (by[F['bare']]['state'], by[F['bare']]['pages']) == ('read', 1) and by[A['leaflet']]['state'] == 'read'
    assert by[A['docx']]['state'] == 'read' and by[A['docx']]['pages'] >= 1 and 'Word' in by[A['docx']]['note']
    assert by[A['photo']]['state'] == 'read' and by[A['photo']]['pages'] == 1 and 'صورة' in by[A['photo']]['note']
    packed = by[A['zip1']]
    inside = {x['name']: x for x in packed['inside']}
    assert packed['state'] == 'opened' and set(inside) == {'inner/one.pdf', 'two.docx', 'table.xlsx'} and 'inside_more' not in packed
    assert inside['inner/one.pdf'] == {'name': 'inner/one.pdf', 'state': 'read', 'pages': 1}
    assert inside['two.docx']['state'] == 'read' and inside['table.xlsx']['state'] == 'unread' and 'PDF' in inside['table.xlsx']['note']
    assert packed['pages'] == 1 + inside['two.docx']['pages']
    assert {k: by[k]['state'] for k in (F['big'], A['gone'], A['changed'], A['cut1'], 'not-an-asset', A['broken'])} == \
        {F['big']: 'missing', A['gone']: 'missing', A['changed']: 'bad', A['cut1']: 'bad', 'not-an-asset': 'bad', A['broken']: 'unread'}
    spans = sorted((x['from'], x['to']) for x in list(by.values()) if x.get('from'))
    assert v['alerts'][0] == {'tone': 'bad', 'text': NOT_ALL}
    files = json.loads((d / 'work' / 'read' / 'files.json').read_text(encoding='utf-8'))
    assert len(files) == 11 and spans[0][0] == 1 and all(a[1] < b[0] for a, b in zip(spans, spans[1:]))
    # the reading he asked for is served: his files are brought again only when he asks again
    (code, out), (code2, out2) = seen['after']
    assert code == 2 and 'REFUSED' in out and code2 == 2 and 'REFUSED' in out2


def test_he_asks_again_and_only_what_he_lists_now_is_read(brought, drive, tmp_path):
    """«اقرأ الملفات من جديد»: a new request. What was brought stays on the machine and is not fetched twice; a file he removed
    from the list is no longer under the folder the reading reads; a link that was not shared is tried again, and one he shared
    since arrives by it."""
    import shutil
    src, seen = brought
    url, shared = drive
    d = tmp_path / 's-test-1'
    shutil.copytree(src, d, ignore=shutil.ignore_patterns('work', 'views'))
    shutil.copytree(src / 'work', d / 'work')
    doc = json.loads(json.dumps(seen['doc']))
    s = doc['source']
    s['uploads'] = [u for u in s['uploads'] if u['name'] in ('leaflet.pdf', 'papers.zip')]
    s['files'] = [f for f in s['files'] if f['id'] in (F['combined'], F['big'])]
    s['files'][1]['size'] = len(seen['raw']['leaflet'])                          # the same file of his, now a small one, and shared
    shared[F['big']] = seen['raw']['leaflet']
    try:
        nx = again(d, doc, 'r-1-1')
        assert (nx['do'], nx['request'], nx['files']) == ('run', 'r-1-1', 'bring')
        code, p = inp(d, 'plan')
        assert code == 0 and p['files'] == 4 and p['there'] == 3 and p['assets']['ids'] == [] and p['drive'] == [{'id': F['big'], 'bytes': s['files'][1]['size'], 'how': 'link'}]
        assert by_link(url, d)[2] == {'tried': 1, 'arrived': 1, 'left': 0}
        code, p = inp(d, 'plan')
        assert p['there'] == 4 and p['ready'] is True and p['drive'] == []
        code, p = inp(d, 'place')
        assert code == 0 and p['placed'] == 6 and p['missing'] == p['bad'] == p['unread'] == [] and 'tell' not in p
        assert tree(d / 'received') == sorted(['Combined dossier.pdf', 'scans/big scan.pdf', 'leaflet.pdf', 'papers.zip/inner/one.pdf', 'papers.zip/two.docx',
                                               'papers.zip/table.xlsx'])
    finally:
        del shared[F['big']]


def test_a_drive_file_changed_since_it_was_brought_is_brought_again(drive, tmp_path):
    """A file brought for an earlier request stays on the machine and is not fetched twice — unless the page lists it now with
    another size: he changed it on his Drive, and the reading he asks for again reads it as it is now."""
    url, shared = drive
    was, now_, same = pdf_of(['The file as it was']), pdf_of(['The file as it is now'], ['with a second page']), pdf_of(['A file that did not change'])
    d, doc, _, _ = dossier(tmp_path, {'drives': [{'id': FOLDER, 'kind': 'folder', 'name': 'x', 'more': 0}], 'uploads': [], 'files': [
        {'id': F['one'], 'name': 'one.pdf', 'size': len(was), 'path': None, 'from': FOLDER, 'at': AT},
        {'id': F['twin'], 'name': 'two.pdf', 'size': len(same), 'path': None, 'from': FOLDER, 'at': AT}]})
    shared.update({F['one']: was, F['twin']: same})
    try:
        assert inp(d, 'plan')[1]['there'] == 0 and by_link(url, d)[2] == {'tried': 2, 'arrived': 2, 'left': 0}
        assert inp(d, 'plan')[1]['ready'] is True and inp(d, 'place')[1]['placed'] == 2
        assert drv('run', d, 1)[0] == 0 and {x['id']: x.get('pages') for x in record(d, 1)['inputs']} == {F['one']: 1, F['twin']: 1}
        shared[F['one']] = now_                                                  # changed on his Drive; «حدّث القائمة» lists its size now
        doc['source']['files'][0]['size'] = len(now_)
        assert again(d, doc, 'r-1-1')['files'] == 'bring'
        code, p = inp(d, 'plan')
        assert p['there'] == 1 and p['drive'] == [{'id': F['one'], 'bytes': len(now_), 'how': 'link'}]
        assert (d / 'received' / 'one.pdf').read_bytes() == was                  # what was read stays as it was read until his files are placed anew
        assert by_link(url, d)[2] == {'tried': 1, 'arrived': 1, 'left': 0}
        assert inp(d, 'plan')[1]['ready'] is True and inp(d, 'place')[1]['placed'] == 2
        assert (d / 'received' / 'one.pdf').read_bytes() == now_ and (d / 'received' / 'two.pdf').read_bytes() == same
        assert drv('run', d, 1)[0] == 0 and {x['id']: x.get('pages') for x in record(d, 1)['inputs']} == {F['one']: 2, F['twin']: 1}
    finally:
        shared.pop(F['one'], None)
        shared.pop(F['twin'], None)


def test_a_file_his_first_reading_brought_is_not_downloaded_again(drive, tmp_path):
    """His words of 7/12: «لازم اول قرايه بياناتها تتسجل عندك و تستخدمها طول الرحلة». The product sheet's link was read where it is
    (STEPS.md §8), and the documents chosen for it came to this machine then: step 1 takes those from the reading — the same Drive
    file, of the size his Drive lists now, and a file, not a web page — and brings only the others by their link."""
    url, shared = drive
    one, two, three = pdf_of(['The approval, as the reading brought it']), pdf_of(['A leaflet']), pdf_of(['A licence as it is now'], ['page 2'])
    d, _, _, _ = dossier(tmp_path, {'drives': [{'id': FOLDER, 'kind': 'folder', 'name': 'x', 'more': 0}], 'uploads': [], 'files': [
        {'id': F['one'], 'name': 'approval.pdf', 'size': len(one), 'path': None, 'from': FOLDER, 'at': AT},
        {'id': F['twin'], 'name': 'leaflet.pdf', 'size': len(two), 'path': None, 'from': FOLDER, 'at': AT},
        {'id': F['bare'], 'name': 'licence.pdf', 'size': len(three), 'path': None, 'from': FOLDER, 'at': AT}]})
    reads = tmp_path / 'reads'
    for rid, fid, raw in (('rd-20261207-made01', F['one'], one), ('rd-20261207-made01', F['twin'], SIGN_IN),    # a sign-in page is no file of his
                          ('rd-20261207-made02', F['bare'], pdf_of(['The licence before he changed it']))):          # nor one he changed since
        (reads / rid / 'fetch').mkdir(parents=True, exist_ok=True)
        (reads / rid / 'fetch' / f'{fid}.bin').write_bytes(raw)
    shared.update({F['twin']: two, F['bare']: three})                         # the approval is not shared by link: it can only come from the reading
    try:
        assert inp(d, 'plan')[1]['there'] == 0
        code, lines, last = by_link(url, d, '--reads', reads)
        assert code == 0 and last == {'tried': 3, 'from_reads': 1, 'arrived': 2, 'left': 0}
        assert f"{F['one']} {len(one)} from the reading: {len(one)} bytes" in lines
        got = d / 'fetch' / f"{F['one']}.bin"
        assert got.read_bytes() == one and got.stat().st_ino == (reads / 'rd-20261207-made01' / 'fetch' / f"{F['one']}.bin").stat().st_ino   # no second copy
        assert (d / 'fetch' / f"{F['twin']}.bin").read_bytes() == two and (d / 'fetch' / f"{F['bare']}.bin").read_bytes() == three
        assert inp(d, 'plan')[1]['ready'] is True and inp(d, 'place')[1]['placed'] == 3
        assert drv('run', d, 1)[0] == 0 and {x['id']: x.get('pages') for x in record(d, 1)['inputs']} == {F['one']: 1, F['twin']: 1, F['bare']: 2}
        assert (reads / 'rd-20261207-made01' / 'fetch' / f"{F['one']}.bin").read_bytes() == one          # the reading keeps its own
        p = subprocess.run([sys.executable, str(LINK), str(d), '--reads', str(tmp_path / 'nowhere')], capture_output=True, text=True, timeout=60)
        assert p.returncode == 1 and '--reads' in p.stdout                                              # a folder that is not there is said
    finally:
        shared.pop(F['twin'], None)
        shared.pop(F['bare'], None)


def test_a_dossier_made_again_brings_his_files_as_every_reading_does(drive, tmp_path):
    """The session's machine was replaced after he handed over past the reading. `restore` asks for his files, and the session
    brings them as it brings them for any reading — an upload as the store gives it, a Drive file by its shared link or out of
    the connector's result — for the dossier being made again (`--for`: it has no step to mark yet). A file he renamed since
    stands where the reading had it; one he added since is no part of that reading: set aside, his to read when he asks again.
    Each tab's record is the one the page holds. Then he asks for the reading again: the reading waits until his files are
    brought for that request, and the file he added is read."""
    from test_steps_driver import ask, bare_of, fetch, held, keep_of, machine, restore
    url, shared = drive
    one, two = pdf_of(['A file shared by link']), pdf_of(['A file that is not shared'], ['Its second page'])
    leaflet, added = pdf_of(['Package leaflet', 'Uploaded in two parts.']), pdf_of(['A file he added after the reading'])
    up, store = in_parts([A['zip1'], A['zip2']], 'leaflet.pdf', leaflet, 'pdf')
    a, doc, _, _ = dossier(tmp_path / 'a', {'drives': [{'id': FOLDER, 'kind': 'folder', 'name': 'x', 'more': 0}], 'uploads': [up], 'files': [
        {'id': F['one'], 'name': 'one.pdf', 'size': len(one), 'path': 'a', 'from': FOLDER, 'at': AT},
        {'id': F['twin'], 'name': 'two.pdf', 'size': len(two), 'path': None, 'from': FOLDER, 'at': AT}]})
    blob = tmp_path / 'connector.pdf'                                           # the connector's result for the file that is not shared
    blob.write_bytes(two)
    shared[F['one']] = one

    def bring(d, *more):
        code, p = inp(d, 'plan', *more)
        assert code == 0 and [(x['id'], x['how']) for x in p['drive']] == [(F['one'], 'link'), (F['twin'], 'link')], p
        store_gives(d, store, *p['assets']['ids'])
        assert by_link(url, d, *more)[2] == {'tried': 2, 'arrived': 1, 'left': 1}
        assert inp(d, 'plan', *more)[1]['drive'] == [{'id': F['twin'], 'bytes': len(two), 'how': 'connector'}]
        assert inp(d, 'take', blob, F['twin'], *more)[0] == 0
        assert inp(d, 'plan', *more)[1]['ready'] is True
        return inp(d, 'place', *more), p['assets']['ids']

    try:
        (code, p), ids = bring(a)
        assert code == 0 and p['placed'] == 3 and ids == [A['zip1'], A['zip2']]
        assert drv('run', a, 1)[0] == 0
        ask(a, doc, 2)
        assert drv('run', a, 2)[0] == 0
        was = {n: record(a, n) for n in (1, 2)}
        assert {x['id']: x['state'] for x in was[1]['inputs']} == {F['one']: 'read', F['twin']: 'read', A['zip1']: 'read'}
        _, pdf, _, ptr = keep_of(a, 'b' * 32)
        # a machine that has nothing of the dossier; in his page since: a file renamed, a file added
        b = machine(tmp_path / 'b' / 's-test-1', a, ptr, received=False)
        run = b / 'store' / 'runs' / 's-test-1.json'
        now_ = json.loads(run.read_text(encoding='utf-8'))
        now_['source']['files'][0]['name'] = 'renamed one.pdf'
        entry, more = direct(A['leaflet'], 'added.pdf', added)
        now_['source']['uploads'].append(entry)
        store.update(more)
        run.write_text(json.dumps(now_, ensure_ascii=False), encoding='utf-8')
        assert json.loads(drv('page', b, 's-test-1')[1])['then'] == 'lost'
        assert restore(b)[1]['then'] == 'read'
        fetch(b, ptr, pdf)
        code, r = restore(b)
        assert r['then'] == 'inputs' and r['seal'] is None and sorted(x['name'] for x in r['need']) == r['missing'] == ['a/one.pdf', 'leaflet.pdf', 'two.pdf']
        (code, p), ids = bring(b, '--for', 's-test-1')
        assert code == 0 and p['placed'] == 4 and ids == [A['zip1'], A['zip2'], A['leaflet']]
        assert not (b / 'steps.json').exists()                                  # no step marked: the dossier is not on this machine yet
        code, r = restore(b, '--fetched')
        assert code == 0 and (r['then'], r['made_again'], r['extra'], r['back'], r['differs']) == ('restored', [1, 2], ['added.pdf'], [], []), r
        assert tree(b / 'received') == ['a/one.pdf', 'leaflet.pdf', 'two.pdf'] and tree(b / 'received-not-read') == ['added.pdf']
        for n in (1, 2):
            assert bare_of(record(b, n)) == bare_of(was[n]), n
        # «اقرأ الملفات من جديد»: the page withdraws the later requests; his files are brought for this request before it is read
        assert drv('said', b, run)[0] == 0
        doc = held(b)
        doc['asked'] = {'1': doc['asked']['1'], **{str(k): None for k in range(2, 11)}}
        nx = again(b, doc, 'r-1-1')
        assert (nx['do'], nx['request'], nx['files']) == ('run', 'r-1-1', 'bring')
        code, out = drv('run', b, 1)
        assert code == 2 and 'REFUSED' in out and 'inputs <dir> plan' in out
        code, p = inp(b, 'plan')
        assert (p['there'], p['ready'], p['assets']['ids'], p['drive']) == (4, True, [], [])
        assert inp(b, 'place')[1]['placed'] == 4 and drv('run', b, 1)[0] == 0
        assert tree(b / 'received') == ['a/renamed one.pdf', 'added.pdf', 'leaflet.pdf', 'two.pdf']
        assert {x['id']: x['state'] for x in record(b, 1)['inputs']} == {F['one']: 'read', F['twin']: 'read', A['zip1']: 'read', A['leaflet']: 'read'}
    finally:
        shared.pop(F['one'], None)


def test_nothing_arrived_is_the_requests_result(drive, tmp_path):
    """None of his files could be brought: the step is failed with the reason, as his request's result — its tab shows it with
    «أعد المحاولة» — and nothing is read. A dossier with no file at all is told so."""
    url, _ = drive
    one = pdf_of(['A file that is not shared'])
    d, doc, _, _ = dossier(tmp_path, {'drives': [{'id': FOLDER, 'kind': 'folder', 'name': 'x', 'more': 0}],
                                      'files': [{'id': F['one'], 'name': 'one.pdf', 'size': len(one), 'path': None, 'from': FOLDER, 'at': AT}], 'uploads': []})
    code, out = drv('inputs', d, 'place')
    assert code == 2 and 'REFUSED' in out and 'plan' in out                      # what is to bring is asked first
    assert inp(d, 'plan')[1]['drive'] == [{'id': F['one'], 'bytes': len(one), 'how': 'link'}]
    assert by_link(url, d)[2] == {'tried': 1, 'arrived': 0, 'left': 1}
    code, p = inp(d, 'plan')
    assert p['drive'] == [{'id': F['one'], 'bytes': len(one), 'how': 'connector'}] and p['ready'] is False
    code, p = inp(d, 'place')                                                   # the connector did not give it either
    assert code == 2 and p['placed'] == 0 and p['missing'] == [F['one']]
    assert p['tell'] == 'لم يصل إلى Claude أيٌّ من ملفاتك: السبب أمام كل ملف في تبويب «الملفات». عالجه ثم اضغط «أعد المحاولة».'
    v = record(d, 1)
    assert v['state'] == 'failed' and v['fault'] == p['tell'] and v['request'] == 'r-1-0'
    assert v['inputs'] == [{'id': F['one'], 'state': 'missing', 'note': driver.NOT_THERE['drive']}]
    assert json.loads(drv('next', d)[1]) == {'do': None, 'last': {'step': 1, 'state': 'failed'}}
    code, out = drv('run', d, 1)                                                # the reading itself reads the folder as it is: nothing in it
    assert not tree(d / 'received')
    # no file at all
    e, _, made, _ = dossier(tmp_path / 'empty', {'drives': [], 'files': [], 'uploads': []}, sid='s-test-2')
    assert (made['links'], made['drive_files'], made['uploads']) == (0, 0, 0)
    code, p = inp(e, 'plan')
    assert p['files'] == 0 and p['ready'] is True
    code, p = inp(e, 'place')
    assert code == 2 and p['tell'] == 'لا ملفات في هذا الملف: أضف ملفات المستحضر في تبويب «الملفات» ثم اطلب القراءة.'
    assert record(e, 1)['state'] == 'failed'


def test_a_dossier_listed_the_older_way_and_a_folder_listed_in_part(tmp_path):
    """A dossier begun before the links were several holds one folder (`drive_id`, its files without `from`): read as one
    link. A folder the page could list only in part (`more`) is completed from the list the session wrote itself."""
    one, two = pdf_of(['The first file']), pdf_of(['The second file'])
    extra = '1made-up-file_listed_by_the_session'
    d, _, made, _ = dossier(tmp_path, {'drive': 'https://drive.google.com/drive/folders/' + FOLDER, 'drive_id': FOLDER, 'listed': AT, 'total': 2, 'more': 1,
                                       'native': [], 'files': [{'id': F['one'], 'name': 'one.pdf', 'size': len(one), 'path': 'a'}], 'uploads': []})
    assert (made['links'], made['drive_files']) == (1, 1)
    code, p = inp(d, 'plan')
    listed = d / 'fetch' / f'listed-{FOLDER}.json'
    assert p['files'] == 1 and p['partial'] == [{'folder': FOLDER, 'more': 1, 'write': str(listed)}] and p['ready'] is False
    listed.write_text(json.dumps([{'id': F['one'], 'name': 'one.pdf', 'size': len(one), 'path': 'a'},
                                  {'id': extra, 'name': 'two.pdf', 'size': len(two), 'path': 'a/b'}]), encoding='utf-8')
    code, p = inp(d, 'plan')
    assert p['files'] == 2 and p['partial'] == [] and [x['id'] for x in p['drive']] == [F['one'], extra]
    for fid, raw in ((F['one'], one), (extra, two)):
        (d / 'fetch' / 'blob.pdf').write_bytes(raw)
        assert inp(d, 'take', d / 'fetch' / 'blob.pdf', fid)[0] == 0
    (d / 'fetch' / 'blob.pdf').unlink()
    code, p = inp(d, 'plan')
    assert p['there'] == 2 and p['ready'] is True
    code, p = inp(d, 'place')
    assert code == 0 and p['placed'] == 2 and tree(d / 'received') == ['a/b/two.pdf', 'a/one.pdf']


def test_the_small_rules_of_bringing_his_files(tmp_path):
    """A name is one safe name on this machine; a second file of a name is numbered, whatever the letters' case, and never
    takes a folder's place; a web page is never taken for a file; base64 in either alphabet; a very long list stays within
    the record, the files left out counted."""
    assert driver.seg('a/b\\c\x00d.pdf') == 'a b c d.pdf' and driver.seg('..') == 'file' and driver.seg('', 'folder') == 'folder'
    long = driver.seg('ملف' * 80 + '.pdf')
    assert len(long.encode('utf-8')) <= 180 and long.endswith('.pdf')
    files, folders = set(), set()
    for rel, want in (('a.pdf', 'a.pdf'), ('A.PDF', 'A (2).PDF'), ('a.pdf', 'a (3).pdf'), ('x/y.pdf', 'x/y.pdf'), ('x', 'x (2)'), ('x/y.pdf/z', 'x/y.pdf (2)/z')):
        got = driver.free_rel(files, folders, rel)
        assert got == want, rel
        driver.claim(files, folders, got)
    page = tmp_path / 'p.bin'
    page.write_bytes(b'\xef\xbb\xbf\n <!DOCTYPE HTML><html>')
    assert driver.looks_html(page, 'scan.pdf') and not driver.looks_html(page, 'saved page.html')
    assert driver.b64_bytes('aGVsbG8gd29ybGQ') == b'hello world' and driver.b64_bytes('-_-_') == b'\xfb\xff\xbf' and driver.b64_bytes('+/+/') == b'\xfb\xff\xbf'
    assert driver.b64_bytes('not base64 !') is None
    d = tmp_path / 'd'
    (d / 'work').mkdir(parents=True)
    rows = [{'id': f'{n:032x}', 'via': 'upload', 'name': f'{n}.pdf', 'size': 1, 'state': 'missing', 'note': driver.NOT_THERE['asset']} for n in range(900)]
    (d / 'received.json').write_text(json.dumps({'at': AT, 'placed': AT, 'entries': rows}), encoding='utf-8')
    ins, more, counts = driver.inputs_view(d, done=True)
    assert 0 < len(ins) < 900 and len(ins) + more == 900 and counts == {'lost': 900, 'shut': 0}
    assert len(json.dumps(ins, ensure_ascii=False).encode('utf-8')) <= driver.INPUTS_BYTES
