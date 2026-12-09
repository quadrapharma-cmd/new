"""The desk page («مكتب eBOX», desk/index.html) in Chromium, with a stand-in for claude.ai's runtime (its database, the «Claude
Code Remote» connector, the asset store): where each request goes — a dossier's own work session first, the desk's scheduled
task (a new session) next, the session the desk was made in last — and what the page shows when none is reachable; the work
session's link; the note while reading Drive folders is not allowed; no error and no sideways scroll on a phone."""
import json
import re
from pathlib import Path

import pytest

pw = pytest.importorskip('playwright.sync_api')
PAGE = Path(__file__).resolve().parents[1] / 'desk' / 'index.html'
MAIN = 'session_01LcrRaPNd7k7FvK6ziA9n4b'

STAND_IN = r"""
(() => {
  window.__calls = []; window.__fail = {}; window.__docs = new Map();
  const docs = window.__docs, listeners = [];
  const copy = (x) => (x === undefined ? undefined : JSON.parse(JSON.stringify(x)));
  const plainObj = (x) => x && typeof x === 'object' && !Array.isArray(x);
  const merge = (a, b) => { const o = Object.assign({}, a);           // update(): nested objects merge, anything else replaces
    for (const [k, v] of Object.entries(b)) o[k] = plainObj(v) && plainObj(o[k]) ? merge(o[k], v) : v; return o; };
  const snap = (path) => ({ id: path.split('/').pop(), exists: docs.has(path), data: () => copy(docs.get(path)), metadata: { fromCache: false } });
  const emit = () => setTimeout(() => listeners.forEach((l) => l()), 0);
  window.__seed = (path, data) => { docs.set(path, data); emit(); };
  const doc = (path) => ({
    set: async (data) => { docs.set(path, copy(data)); emit(); },
    update: async (data) => { docs.set(path, merge(docs.get(path) || {}, copy(data))); emit(); },   // nested objects merge, as the database's
    get: async () => snap(path),
    onSnapshot(cb) { const l = () => cb(snap(path)); listeners.push(l); setTimeout(l, 0); return () => {}; },
  });
  const query = (coll, order, lim) => ({
    orderBy: (f, dir) => query(coll, [f, dir || 'asc'], lim),
    limit: (n) => query(coll, order, n),
    doc: (id) => doc(coll + '/' + id),
    onSnapshot(cb) {
      const l = () => {
        let ds = [...docs.keys()].filter((p) => p.startsWith(coll + '/') && p.split('/').length === 2).map(snap);
        if (order) ds.sort((a, b) => { const x = a.data()[order[0]] || '', y = b.data()[order[0]] || ''; return (x < y ? -1 : x > y ? 1 : 0) * (order[1] === 'desc' ? -1 : 1); });
        if (lim) ds = ds.slice(0, lim);
        cb({ docs: ds, size: ds.length, empty: !ds.length, metadata: { fromCache: false } });
      };
      listeners.push(l); setTimeout(l, 0); return () => {};
    },
  });
  const db = { doc, collection: (c) => query(c, null, null) };
  const mcp = { callTool: async (server, tool, input) => {
    window.__calls.push({ server, tool, input });
    const code = window.__fail[tool + ':' + (input.session_id || input.trigger_id || '')] || window.__fail[tool];
    if (code) throw { code, message: code };
    if (server === 'Google Drive' && tool === 'search_files') {          // a made-up folder: its files, as the connector answers
      const id = (input.query.match(/parentId = '([^']+)'/) || [])[1];
      if (input.pageToken) return { payload: JSON.stringify((window.__drive || {})[id + ':' + input.pageToken] || { files: [] }) };
      return { payload: JSON.stringify((window.__drive || {})[id] || { files: [] }) };
    }
    return { payload: { ok: true } };
  } };
  const assets = { upload: async (f) => ({ id: 'f'.repeat(32), url: '/_blob/' + 'f'.repeat(32), sizeBytes: f.size, contentType: f.type }) };
  const user = { can: async () => true };
  // the asset store's files as the page fetches them (/_blob/<id>: made-up bytes, base64 in window.__blobs), and what it saves
  window.__blobs = {}; window.__saved = [];
  const realFetch = window.fetch.bind(window);
  window.fetch = async (url, opts) => {
    const m = String(url).match(/\/_blob\/([0-9a-f]{32})$/);
    if (!m) return realFetch(url, opts);
    if (window.__blobs[m[1]] == null) return new Response('', { status: 404 });
    const bin = atob(window.__blobs[m[1]]), bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return new Response(bytes, { status: 200, headers: { 'Content-Type': 'application/pdf' } });
  };
  const downloads = { save: async ({ filename, data }) => {
    const b = new Uint8Array(await data.arrayBuffer());
    const h = [...new Uint8Array(await crypto.subtle.digest('SHA-256', b))].map((x) => x.toString(16).padStart(2, '0')).join('');
    window.__saved.push({ filename, size: b.length, sha256: h });
    return { status: 'saved' };
  } };
  window.claude = { use: async (n) => ({ db, mcp, assets, user, downloads })[n] || null };
})();
"""

RUNNING = {'name': 'ملف للتجربة', 'status': 'running', 'session': 'session_0WorkerTest1', 'created': '2026-11-22T10:00:00Z',
           'updated': '2026-11-22T10:05:00Z', 'stages': {'read': 'done', 'repeats': 'running'}, 'source': {'drive': None, 'uploads': []}}


@pytest.fixture(scope='module')
def browser():
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture
def page(browser, tmp_path):
    html = ('<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,'
            'viewport-fit=cover"><style>:root{color-scheme:light}body{margin:0}[hidden]{display:none!important}</style></head><body>'
            + PAGE.read_text(encoding='utf-8') + '</body></html>')
    f = tmp_path / 'desk.html'
    f.write_text(html, encoding='utf-8')
    pg = browser.new_page(viewport={'width': 390, 'height': 844})
    errors = []
    pg.on('pageerror', lambda e: errors.append(str(e)))
    pg.add_init_script(STAND_IN)
    pg.errors = errors
    pg.open = lambda: (pg.goto(f.as_uri()), pg.wait_for_function('window.__calls !== undefined'))
    yield pg
    assert not errors, errors
    pg.close()


def seed(pg, path, data):
    pg.evaluate('([p, d]) => window.__seed(p, d)', [path, data])


def calls(pg):
    return pg.evaluate('window.__calls')


def messages(pg):
    return pg.evaluate("[...window.__docs.entries()].filter(([p]) => p.startsWith('messages/')).map(([, d]) => d)")


def test_a_new_dossier_starts_its_own_session(page):
    page.open()
    seed(page, 'config/desk', {'trigger_id': 'trig_0DeskTest1'})
    page.click('nav.tabs button[data-tab="new"]')
    note = page.locator('#nf-drive-state')
    note.wait_for(state='visible')
    assert 'لم تُفعَّل' in note.inner_text()                                     # Drive folders are not read yet
    page.fill('#nf-name', 'ملف للتجربة')
    page.fill('#nf-drive', 'https://drive.google.com/drive/folders/abc123')
    assert page.locator('#nf-country').input_value() == 'EG'                     # Egypt unless another country is chosen
    page.select_option('#nf-country', 'SA')
    page.click('#nf-go')
    page.wait_for_function("window.__calls.some((c) => c.server === 'Claude Code Remote')")
    c = [x for x in calls(page) if x['server'] == 'Claude Code Remote']
    assert '\nالدولة: SA\n' in c[0]['input']['text']
    d = page.evaluate("[...window.__docs.entries()].find(([p]) => p.startsWith('dossiers/'))[1]")
    assert d['country'] == 'SA'
    assert len(c) == 1 and c[0]['server'] == 'Claude Code Remote' and c[0]['tool'] == 'fire_trigger'
    assert c[0]['input']['trigger_id'] == 'trig_0DeskTest1' and c[0]['input']['text'].startswith('[مكتب eBOX] ملف جديد\nالمعرّف: d-')
    assert 'مجلد Drive: https://drive.google.com/drive/folders/abc123' in c[0]['input']['text']
    page.wait_for_function("[...window.__docs.keys()].some((p) => p.startsWith('messages/'))")
    m = messages(page)
    assert len(m) == 1 and m[0]['delivered'] is True and m[0]['dossier'].startswith('d-')
    assert 'جلسة عمل خاصة به' in page.locator('#nf-msg').inner_text()
    seed(page, 'config/desk', {'trigger_id': 'trig_0DeskTest1', 'drive_read': True})
    page.click('nav.tabs button[data-tab="new"]')
    page.wait_for_timeout(100)
    assert not note.is_visible()


def _png():
    import io
    from PIL import Image, ImageDraw
    im = Image.new('RGB', (120, 60), 'white')
    ImageDraw.Draw(im).line([(5, 50), (40, 10), (70, 45), (115, 8)], fill='navy', width=3)      # a made-up mark
    buf = io.BytesIO()
    im.save(buf, 'PNG')
    return buf.getvalue()


def test_a_drive_folder_is_listed_here_with_his_own_drive(page):
    # the work session has no Drive tools: the page lists the folder and its subfolders, and the session downloads each by its id
    page.open()
    seed(page, 'config/desk', {'trigger_id': 'trig_0DeskTest1', 'drive_read': True})
    page.evaluate('''window.__drive = {
      top1: { files: [{ id: 'fileA', title: 'Module 1.pdf', mimeType: 'application/pdf', fileSize: '1200' },
                      { id: 'sub1', title: 'Module 3', mimeType: 'application/vnd.google-apps.folder' },
                      { id: 'gdoc1', title: 'Notes', mimeType: 'application/vnd.google-apps.document' }], nextPageToken: 'p2' },
      sub1: { files: [{ id: 'fileB', title: 'P.1.pdf', mimeType: 'application/pdf', fileSize: '3400' }] } }''')
    page.click('nav.tabs button[data-tab="new"]')
    page.fill('#nf-name', 'ملف للتجربة')
    page.fill('#nf-drive', 'https://drive.google.com/drive/folders/top1?usp=sharing')
    page.click('#nf-go')
    page.wait_for_function("window.__calls.some((c) => c.server === 'Claude Code Remote')")
    drive = [x for x in calls(page) if x['server'] == 'Google Drive']
    assert {x['input']['query'] for x in drive} == {"parentId = 'top1'", "parentId = 'sub1'"}
    assert any(x['input'].get('pageToken') == 'p2' for x in drive)                  # every page of a folder
    d = page.evaluate("[...window.__docs.entries()].find(([p]) => p.startsWith('dossiers/'))[1]")
    assert d['source']['drive_files'] == [{'id': 'fileA', 'name': 'Module 1.pdf', 'size': 1200, 'path': None},
                                          {'id': 'fileB', 'name': 'P.1.pdf', 'size': 3400, 'path': 'Module 3'}]
    text = [x for x in calls(page) if x['server'] == 'Claude Code Remote'][0]['input']['text']
    assert 'ملفات المجلد: 2 ملفًا' in text and 'مستندات Google لا تُنزَّل بالرابط: 1' in text


def test_the_company_stamp_and_signature_with_the_owners_yes(page):
    page.open()
    seed(page, 'config/desk', {'trigger_id': 'trig_0DeskTest1'})
    page.click('nav.tabs button[data-tab="new"]')
    page.fill('#nf-name', 'ملف للتجربة')
    page.fill('#nf-drive', 'https://drive.google.com/drive/folders/abc123')
    png = _png()
    page.set_input_files('#nf-stamp', files=[{'name': 'stamp.png', 'mimeType': 'image/png', 'buffer': png}])
    page.click('#nf-go')
    assert page.locator('#nf-msg').inner_text() == 'ارفع صورة الختم وصورة التوقيع معًا.'
    page.set_input_files('#nf-sign', files=[{'name': 'sign.png', 'mimeType': 'image/png', 'buffer': png}])
    page.fill('#nf-signer', 'Example Signatory')
    page.fill('#nf-signer-title', 'Regulatory Affairs Manager')
    page.click('#nf-go')
    assert 'وافق على استخدام الختم والتوقيع' in page.locator('#nf-msg').inner_text()   # never without his yes
    assert [x for x in calls(page) if x['server'] == 'Claude Code Remote'] == []
    page.check('#nf-seal-ok')
    page.click('#nf-go')
    page.wait_for_function("window.__calls.some((c) => c.server === 'Claude Code Remote')")
    text = [x for x in calls(page) if x['server'] == 'Claude Code Remote'][0]['input']['text']
    assert 'الختم والتوقيع: مرفوعان (' in text and 'باسم Example Signatory، Regulatory Affairs Manager' in text
    d = page.evaluate("[...window.__docs.entries()].find(([p]) => p.startsWith('dossiers/'))[1]")
    assert d['seal']['name'] == 'Example Signatory' and d['seal']['stamp']['asset'] and d['seal']['signature']['asset']
    assert d['seal']['said'].startswith('أوافق على أن يضع البرنامج هذا الختم وهذا التوقيع')


def test_the_seal_added_to_a_dossier_already_started(page):
    page.open()
    seed(page, 'dossiers/d-1', dict(RUNNING))
    page.locator('.card').first.click()
    panel = page.locator('#seal-panel')
    panel.wait_for()
    png = _png()
    page.set_input_files('#ds-stamp', files=[{'name': 'stamp.png', 'mimeType': 'image/png', 'buffer': png}])
    page.set_input_files('#ds-sign', files=[{'name': 'sign.png', 'mimeType': 'image/png', 'buffer': png}])
    page.fill('#ds-signer', 'Example Signatory')
    page.click('#ds-seal-go')
    assert page.locator('#ds-seal-msg').inner_text() == 'وافق على استخدام الختم والتوقيع في هذا الملف.'   # never without his yes
    page.check('#ds-seal-ok')
    page.click('#ds-seal-go')
    page.wait_for_function("window.__calls.some((c) => c.server === 'Claude Code Remote')")
    c = [x for x in calls(page) if x['server'] == 'Claude Code Remote'][0]
    assert c['tool'] == 'send_message' and c['input']['session_id'] == 'session_0WorkerTest1'          # to the dossier's own session
    assert c['input']['message'].startswith('[مكتب eBOX] رسالة\nالمعرّف: d-1\nالطلب: m-')                # its own id, for its state
    assert '\nأضاف المالك ختم الشركة وتوقيع المفوَّض' in c['input']['message']
    d = page.evaluate("window.__docs.get('dossiers/d-1')")
    assert d['seal']['name'] == 'Example Signatory' and d['status'] == 'running'                       # merged, nothing else lost
    page.wait_for_function("document.querySelector('#seal-panel').innerText.includes('مرفوعان باسم Example Signatory')")


def test_the_hand_signed_copies_go_to_the_dossiers_session(page):
    page.open()
    seed(page, 'dossiers/d-2', dict(RUNNING, summary={'built': 3, 'built_to_sign': 2}))
    page.locator('.card').first.click()
    page.locator('#signed-panel').wait_for()
    assert 'مسودات تنتظر توقيع الشركة: ٢' in page.locator('#signed-panel').inner_text()
    page.set_input_files('#sg-files', files=[{'name': 'signed-1.pdf', 'mimeType': 'application/pdf', 'buffer': b'%PDF-1.4 made up'},
                                             {'name': 'signed-2.pdf', 'mimeType': 'application/pdf', 'buffer': b'%PDF-1.4 made up'}])
    page.click('#sg-go')
    page.wait_for_function("window.__calls.some((c) => c.server === 'Claude Code Remote')")
    c = [x for x in calls(page) if x['server'] == 'Claude Code Remote'][0]
    assert c['tool'] == 'send_message' and c['input']['session_id'] == 'session_0WorkerTest1'
    assert 'رفع المالك نسخًا موقّعة' in c['input']['message'] and 'signed-1.pdf، signed-2.pdf' in c['input']['message']
    d = page.evaluate("window.__docs.get('dossiers/d-2')")
    assert [u['name'] for u in d['signed_uploads']] == ['signed-1.pdf', 'signed-2.pdf'] and d['status'] == 'running'


def test_the_authoritys_letter_goes_to_the_dossiers_session(page):
    page.open()
    seed(page, 'dossiers/d-3', dict(RUNNING, status='finished'))
    page.locator('.card').first.click()
    page.locator('#response-panel').wait_for()
    page.click('#rp-go')
    assert page.locator('#rp-msg').inner_text() == 'اختر خطاب الجهة (PDF).'
    page.set_input_files('#rp-letter', files=[{'name': 'letter.pdf', 'mimeType': 'application/pdf', 'buffer': b'%PDF-1.4 made up'}])
    page.set_input_files('#rp-files', files=[{'name': 'spec.pdf', 'mimeType': 'application/pdf', 'buffer': b'%PDF-1.4 made up'}])
    page.fill('#rp-notes', 'المواصفات المحدَّثة')
    page.click('#rp-go')
    page.wait_for_function("window.__calls.some((c) => c.server === 'Claude Code Remote')")
    c = [x for x in calls(page) if x['server'] == 'Claude Code Remote'][0]
    assert c['tool'] == 'send_message' and c['input']['session_id'] == 'session_0WorkerTest1'
    assert c['input']['message'].startswith('[مكتب eBOX] رد على الجهة\nالمعرّف: d-3') and 'المستندات: spec.pdf' in c['input']['message']
    d = page.evaluate("window.__docs.get('dossiers/d-3')")
    assert d['responses'][0]['letter']['name'] == 'letter.pdf' and d['responses'][0]['notes'] == 'المواصفات المحدَّثة'


def test_a_dossiers_requests_go_to_its_session(page):
    page.open()
    seed(page, 'config/desk', {'trigger_id': 'trig_0DeskTest1'})
    seed(page, 'dossiers/d-1', RUNNING)
    page.locator('button.card').first.click()
    link = page.locator('a.btn', has_text='جلسة العمل')
    assert link.get_attribute('href') == 'https://claude.ai/code/session_0WorkerTest1'
    page.locator('button.btn', has_text='إيقاف').click()
    page.wait_for_function('window.__calls.length >= 1')
    c = calls(page)[-1]
    assert c['tool'] == 'send_message' and c['input']['session_id'] == 'session_0WorkerTest1' and c['input']['priority'] == 'now'
    assert c['input']['message'].startswith('[مكتب eBOX] إيقاف\nالمعرّف: d-1')
    page.click('nav.tabs button[data-tab="files"]')
    page.locator('button.card').first.click()
    page.locator('button.btn', has_text=re.compile('^اسأل Claude$')).click()
    page.fill('#chat-in', 'عن ملف «ملف للتجربة»: أين وصل؟')
    page.click('#chat-go')
    page.wait_for_function('window.__calls.length >= 2')
    c = calls(page)[-1]
    assert c['tool'] == 'send_message' and c['input']['session_id'] == 'session_0WorkerTest1'
    assert c['input']['priority'] == 'next'                                       # it joins the work that runs, never stops it
    assert c['input']['message'].startswith('[مكتب eBOX] رسالة\nالمعرّف: d-1\nالطلب: m-')


def test_resume_goes_on_in_its_session_and_restart_starts_a_new_one(page):
    # «متابعة»: the dossier's own session, whose work folder holds what is done (it brings its program up to date itself,
    # WORKER.md §3) — no reading or OCR again; «إعادة»: a new session with the latest program, from the start
    page.open()
    seed(page, 'config/desk', {'trigger_id': 'trig_0DeskTest1'})
    seed(page, 'dossiers/d-1', {**RUNNING, 'status': 'stopped'})
    page.locator('button.card').first.click()
    page.locator('button.btn', has_text=re.compile('^متابعة$')).click()
    page.wait_for_function('window.__calls.length >= 1')
    page.wait_for_timeout(300)
    c = calls(page)
    assert [x['tool'] for x in c] == ['send_message'] and c[0]['input']['session_id'] == 'session_0WorkerTest1'
    assert c[0]['input']['message'].startswith('[مكتب eBOX] متابعة\nالمعرّف: d-1')
    page.click('nav.tabs button[data-tab="files"]')                                   # a phone: the request opened the chat
    page.locator('button.card').first.click()
    page.locator('button.btn', has_text=re.compile('^من البداية$')).click()
    page.wait_for_function('window.__calls.length >= 2')
    c = calls(page)
    assert c[1]['tool'] == 'fire_trigger' and c[1]['input']['trigger_id'] == 'trig_0DeskTest1'
    assert c[1]['input']['text'].startswith('[مكتب eBOX] إعادة\nالمعرّف: d-1')


def test_resume_with_its_session_gone_starts_a_new_one(page):
    page.open()
    seed(page, 'config/desk', {'trigger_id': 'trig_0DeskTest1'})
    seed(page, 'dossiers/d-1', {**RUNNING, 'status': 'stopped'})
    page.evaluate("window.__fail['send_message:session_0WorkerTest1'] = 'not_found'")
    page.locator('button.card').first.click()
    page.locator('button.btn', has_text=re.compile('^متابعة$')).click()
    page.wait_for_function("window.__calls.some((c) => c.tool === 'fire_trigger')")
    assert [x['tool'] for x in calls(page)] == ['send_message', 'fire_trigger']


def test_a_session_gone_hands_the_request_to_a_new_one(page):
    page.open()
    seed(page, 'config/desk', {'trigger_id': 'trig_0DeskTest1'})
    seed(page, 'dossiers/d-1', {**RUNNING, 'status': 'stopped'})
    page.evaluate("window.__fail['send_message:session_0WorkerTest1'] = 'tool_error'")
    page.locator('button.card').first.click()
    page.locator('button.btn', has_text=re.compile('^اسأل Claude$')).click()
    page.fill('#chat-in', 'عن ملف «ملف للتجربة»: أين وصل؟')
    page.click('#chat-go')
    page.wait_for_function('window.__calls.length >= 2')
    c = calls(page)
    assert [x['tool'] for x in c] == ['send_message', 'fire_trigger']
    assert c[1]['input']['text'] == c[0]['input']['message'] and c[1]['input']['text'].startswith('[مكتب eBOX] رسالة\nالمعرّف: d-1')


def test_a_general_message_starts_a_session(page):
    page.open()
    seed(page, 'config/desk', {'trigger_id': 'trig_0DeskTest1'})
    page.click('nav.tabs button[data-tab="chat"]')
    page.fill('#chat-in', 'كم ملفًا اكتمل؟')
    page.click('#chat-go')
    page.wait_for_function('window.__calls.length >= 1')
    c = calls(page)
    assert len(c) == 1 and c[0]['tool'] == 'fire_trigger' and c[0]['input']['text'] == '[مكتب eBOX] رسالة\nكم ملفًا اكتمل؟'


def test_each_file_has_its_own_chat_thread(page):
    # his 9/12 «كل ملف يتفتح ليه شات منفصل علشان مبقاش تايه في شات واحد و ميت ملف»: an open file's chat shows that file's
    # messages alone, titled by it, and a message written there belongs to that file — no mixing across a hundred files
    page.open()
    seed(page, 'dossiers/d-1', {**RUNNING, 'name': 'ملف ألف', 'session': 'session_0A'})
    seed(page, 'dossiers/d-2', {**RUNNING, 'name': 'ملف باء', 'session': 'session_0B'})
    seed(page, 'messages/m-1', {'dossier': 'd-1', 'from': 'claude', 'text': 'رد على ألف', 'at': '2026-11-22T10:01:00Z'})
    seed(page, 'messages/m-2', {'dossier': 'd-2', 'from': 'claude', 'text': 'رد على باء', 'at': '2026-11-22T10:02:00Z'})
    page.locator('button.card', has_text='ملف ألف').first.click()
    page.locator('button.btn', has_text=re.compile('^اسأل Claude$')).click()
    page.wait_for_selector('#chat-list .bubble')
    body = page.locator('#chat-list').inner_text()
    assert 'رد على ألف' in body and 'رد على باء' not in body                       # this file's thread alone
    assert 'محادثة ملف «ملف ألف»' in page.locator('#chat-title').inner_text()
    page.fill('#chat-in', 'سؤال عن ألف')                                           # a message here belongs to this file
    page.click('#chat-go')
    page.wait_for_function('window.__calls.length >= 1')
    last = calls(page)[-1]
    assert last['input'].get('session_id') == 'session_0A'
    assert 'المعرّف: d-1' in (last['input'].get('message') or last['input'].get('text') or '')


def test_the_library_groups_by_company_and_searches(page):
    # his 9/12 «تخلي جوا البرنامج الشركة بمنتجاتها و فيه بحث كمان بالمنتج او الشركة او المادة الفعاله»: «مكتبك» groups the files by
    # their company with its products under it, and the search finds a file by product, company or active ingredient
    page.open()
    seed(page, 'dossiers/d-a1', {**RUNNING, 'name': 'ملف ألفا', 'company': 'Alpha Pharma', 'product': 'Alfacure', 'substances': ['alfaxine']})
    seed(page, 'dossiers/d-a2', {**RUNNING, 'name': 'ملف بيتا', 'company': 'Alpha Pharma', 'product': 'Zincap', 'substances': ['zincine']})
    seed(page, 'dossiers/d-b1', {**RUNNING, 'name': 'ملف جاما', 'company': 'Beta Labs', 'product': 'Gammapro', 'substances': ['gammaxine']})
    seed(page, 'dossiers/d-x', {**RUNNING, 'name': 'ملف بلا شركة', 'company': None, 'product': None, 'substances': None})
    page.wait_for_function("document.querySelectorAll('#file-groups .co').length === 3")
    heads = page.locator('#file-groups .co .co-h b').all_inner_texts()
    assert heads == ['Alpha Pharma', 'Beta Labs', 'ملفات بلا شركة محدّدة']            # companies sorted, the no-company group last
    alpha = page.locator('#file-groups .co').nth(0)
    assert alpha.locator('.card').count() == 2                                        # its products under it
    assert 'ملف ألفا' in alpha.inner_text() and 'ملف بيتا' in alpha.inner_text()
    assert 'ملفات' in alpha.locator('.co-h').inner_text()                             # a count of two
    assert 'المادة الفعّالة: alfaxine' in alpha.inner_text()                           # the active ingredient on the card
    beta = page.locator('#file-groups .co').nth(1)
    assert beta.locator('.card').count() == 1 and 'ملفات' not in beta.locator('.co-h').inner_text()
    srch = page.locator('.file-search input')
    srch.fill('gammaxine')                                                            # by active ingredient
    page.wait_for_function("document.querySelectorAll('#file-groups .card').length === 1")
    assert page.locator('#file-groups .co .co-h b').all_inner_texts() == ['Beta Labs'] and 'ملف جاما' in page.locator('#file-groups').inner_text()
    srch.fill('alpha')                                                                # by company
    page.wait_for_function("document.querySelectorAll('#file-groups .card').length === 2")
    assert page.locator('#file-groups .co .co-h b').all_inner_texts() == ['Alpha Pharma']
    srch.fill('Alfacure')                                                             # by product
    page.wait_for_function("document.querySelectorAll('#file-groups .card').length === 1")
    assert 'ملف ألفا' in page.locator('#file-groups').inner_text()
    srch.fill('zzz-nothing')                                                          # nothing matches
    page.wait_for_function("document.querySelectorAll('#file-groups .card').length === 0")
    assert 'لا ملف يطابق «zzz-nothing».' in page.locator('#file-groups').inner_text()


def test_the_cap_track_dates_match_the_engine_schedule():
    # «المسار» in the page must carry exactly the verified TCDC 17/09/2026 schedule the engine computes (letters.cap_schedule),
    # so the page and the generated letters never drift; the verified rules and citations are present, and the panel-only items
    # appear only under the «source pending» banner (eda-regulatory non-negotiable). A pure check — no browser.
    from dossier_engine.generate import letters
    html = PAGE.read_text(encoding='utf-8')
    dmy = lambda d: d.strftime('%d/%m/%Y')
    commence, submit = dmy(letters.CAP_START), dmy(letters._add_months(letters.CAP_START, letters.CAP_SUBMIT_MONTHS))
    sched = [dmy(d) for _, d in letters.cap_schedule()]
    assert commence == '17/09/2026' and submit == '17/12/2026' and len(sched) == 6     # also guards the engine constants
    for s in [commence, submit, *sched]:
        assert s in html, s
    for token in ('صندوق المثائل', '450 لسنة 2023', 'GL.CAPP.027', 'NP.CAPP.065', 'كل ٦ أشهر', 'محطتين'):
        assert token in html, token                                                    # verified rules + citations
    assert 'المصدر قيد التأكيد' in html                                                 # panel-only items only under the banner
    for token in ('Box ID', '1000 جنيه', 'المُلحق 1'):
        assert token in html, token


def test_the_company_page_shows_the_track_above_its_products(page):
    # his 9/12 «تبويب جديد في الاول و يمشي المسار بتاعه» + «الشركة بمنتجاتها»: a company header opens the company page — the verified
    # 33-month registration-completion track (TCDC 17/09/2026) above the company's own products, and back returns to the company page
    page.open()
    seed(page, 'dossiers/d-a1', {**RUNNING, 'name': 'ملف ألفا', 'company': 'Alpha Pharma', 'product': 'Alfacure', 'substances': ['alfaxine']})
    seed(page, 'dossiers/d-a2', {**RUNNING, 'name': 'ملف بيتا', 'company': 'Alpha Pharma', 'product': 'Zincap', 'substances': ['zincine']})
    seed(page, 'dossiers/d-b1', {**RUNNING, 'name': 'ملف جاما', 'company': 'Beta Labs', 'product': 'Gammapro'})
    page.wait_for_function("document.querySelectorAll('#file-groups .co').length === 2")
    page.locator('button.co-h', has_text='Alpha Pharma').click()
    track = page.locator('#track')
    track.wait_for()
    t = track.inner_text()
    for s in ('17/09/2026', '17/12/2026', '17/03/2027', '17/09/2027', '17/03/2028', '17/09/2028', '17/03/2029', '17/06/2029'):
        assert s in t, s                                                               # the whole verified schedule
    assert track.locator('.cap-step').count() == 8                                     # commencement + CAP deadline + 5 six-monthly + completion
    assert 'صندوق المثائل' in t and '450 لسنة 2023' in t and 'كل ٦ أشهر' in t and 'محطتين' in t
    assert 'GL.CAPP.027' in t and 'NP.CAPP.065' in t                                   # citations
    pend = track.locator('.cap-pending').inner_text()
    assert 'المصدر قيد التأكيد' in pend and 'Box ID' in pend and '1000 جنيه' in pend     # panel-only, under the banner
    assert page.locator('#co-products').inner_text().startswith('مستحضرات الشركة')
    assert page.locator('button.card').count() == 2                                    # only this company's products
    v = page.locator('#view-files').inner_text()
    assert 'ملف ألفا' in v and 'ملف بيتا' in v and 'ملف جاما' not in v and 'Alpha Pharma' in v
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    page.locator('.back', has_text='كل الملفات').click()                                # back to the whole library
    page.wait_for_function("!!document.querySelector('#file-groups')")
    assert page.locator('#file-groups .co').count() == 2
    page.locator('button.co-h', has_text='Alpha Pharma').click()                        # open a product from the company page…
    page.locator('button.card', has_text='ملف ألفا').first.click()
    page.wait_for_function("!!document.querySelector('#progress')")                     # the file view
    page.locator('.back', has_text='كل الملفات').click()                                # …and back returns to the company page, not the library
    track.wait_for()
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')


def test_without_a_scheduled_task_the_desks_own_session(page):
    page.open()
    page.click('nav.tabs button[data-tab="chat"]')
    page.fill('#chat-in', 'سؤال')
    page.click('#chat-go')
    page.wait_for_function('window.__calls.length >= 1')
    c = calls(page)
    assert len(c) == 1 and c[0]['tool'] == 'send_message' and c[0]['input']['session_id'] == MAIN


def test_nothing_reachable_is_said_and_kept_to_copy(page):
    page.open()
    seed(page, 'config/desk', {'trigger_id': 'trig_0DeskTest1'})
    page.evaluate("window.__fail['fire_trigger'] = 'not_granted'")
    page.click('nav.tabs button[data-tab="chat"]')
    page.fill('#chat-in', 'سؤال')
    page.click('#chat-go')
    page.wait_for_function("[...window.__docs.keys()].some((p) => p.startsWith('messages/'))")
    assert [x['tool'] for x in calls(page)] == ['fire_trigger']                   # the connector refused: no other route tried
    m = messages(page)
    assert m[0]['delivered'] is False and m[0]['carried'] == '[مكتب eBOX] رسالة\nسؤال'
    page.locator('.bubble .meta button').wait_for()
    assert 'لم تصل إلى Claude' in page.locator('.bubble .meta').first.inner_text()
    assert page.locator('#conn-t').inner_text() == 'Claude عبر المحادثة'


def test_a_request_that_did_not_arrive_is_said_on_the_dossier_and_sent_again(page):
    # his run of 29/11: his «متابعة» (02:49) and the seal (01:00) never reached the dossier's session, and the page said so only in
    # the chat. One tool refused is not the connector refused: every way is tried, why each failed is kept with the request, the
    # dossier itself says it, and «أعد الإرسال» sends it again
    page.open()
    seed(page, 'config/desk', {'trigger_id': 'trig_0DeskTest1'})
    seed(page, 'dossiers/d-1', {**RUNNING, 'status': 'stopped'})
    page.evaluate("window.__fail['fire_trigger'] = 'blocked_by_policy'; window.__fail['send_message'] = 'blocked_by_policy'")
    page.locator('button.card').first.click()
    page.locator('button.btn', has_text=re.compile('^متابعة$')).click()
    page.wait_for_function("[...window.__docs.keys()].some((p) => p.startsWith('messages/'))")
    assert [x['tool'] for x in calls(page)] == ['send_message', 'fire_trigger', 'send_message']
    m = messages(page)[0]
    assert m['delivered'] is False and m['why'].count('blocked_by_policy') == 3 and m['why'].startswith('send_message: ')
    page.click('nav.tabs button[data-tab="files"]')
    page.locator('button.card').first.click()
    box = page.locator('#stuck')
    box.wait_for()
    assert 'طلبات لم تصل إلى Claude (١)' in box.inner_text() and 'سياسة الحساب تمنع هذه الطريقة' in box.inner_text()
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    page.evaluate('window.__fail = {}')
    n = len(calls(page))
    box.locator('button', has_text='أعد الإرسال').click()
    page.wait_for_function(f'window.__calls.length > {n}')
    c = calls(page)[n]
    assert c['tool'] == 'send_message' and c['input']['session_id'] == 'session_0WorkerTest1' and c['input']['message'] == m['carried']
    page.wait_for_function("!document.querySelector('#stuck')")                   # it arrived: the dossier no longer says it
    m = messages(page)[0]
    assert m['delivered'] is True and m['carried'] is None


def test_his_no_to_a_send_is_not_asked_again_in_a_row(page):
    page.open()
    seed(page, 'config/desk', {'trigger_id': 'trig_0DeskTest1'})
    seed(page, 'dossiers/d-1', {**RUNNING, 'status': 'stopped'})
    page.evaluate("window.__fail['send_message'] = 'approval_required'")
    page.locator('button.card').first.click()
    page.locator('button.btn', has_text=re.compile('^متابعة$')).click()
    page.wait_for_function("[...window.__docs.keys()].some((p) => p.startsWith('messages/'))")
    assert [x['tool'] for x in calls(page)] == ['send_message']                   # his «no»: no second prompt in a row
    assert messages(page)[0]['why'] == 'send_message: approval_required'


def iso_ago(minutes):
    import datetime as dt
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=minutes)).strftime('%Y-%m-%dT%H:%M:%SZ')


LIVE = {**RUNNING, 'stages': {'read': 'done', 'repeats': 'done', 'ocr': 'running'},
        'now': {'state': 'running', 'stage': 'ocr', 'what': 'التعرف الضوئي على الصفحات الممسوحة'},
        'events': [{'at': '2026-11-29T16:30:00Z', 'kind': 'stage', 'text': 'بدأت مرحلة «قراءة الملفات الواردة صفحةً صفحة».'},
                   {'at': '2026-11-29T16:31:00Z', 'kind': 'say', 'text': 'قراءة ملف التجربة.pdf'}]}


def test_now_and_everything_that_happens_as_it_happens(page):
    # his words of 29/11: «عايز اليوزر يبقي ليه علاقة مفتوحة مع البرنامج و واجهة ديناميكية تعرض كل ما يحدث» — what runs and since
    # when, its clock running; the last thing said; every event with its time; his request where it is (sent, arrived, at work,
    # done); a silent session said after a while
    page.open()
    d = {**LIVE, 'now': {**LIVE['now'], 'since': iso_ago(3), 'last': iso_ago(0)},
         'events': LIVE['events'] + [{'at': iso_ago(0), 'kind': 'claude', 'text': 'أقرأ صفحات المواصفات لأكتب تبرير المواصفات.'}]}
    seed(page, 'dossiers/d-1', d)
    seed(page, 'messages/m-1', {'from': 'you', 'text': 'متابعة: ملف للتجربة', 'kind': 'متابعة', 'at': iso_ago(4), 'delivered': True,
                                'carried': None, 'dossier': 'd-1'})
    page.locator('button.card').first.click()
    now = page.locator('#now')
    now.wait_for()
    t = now.inner_text()
    assert 'يعمل الآن' in t and 'المرحلة ٣ من ١١: التعرف الضوئي على الصفحات الممسوحة' in t and 'أقرأ صفحات المواصفات' in t
    clock = now.locator('.clock').first.inner_text()
    page.wait_for_function('(c) => document.querySelector("#now .clock").textContent !== c', arg=clock, timeout=4000)   # it ticks
    assert 'وصل إلى Claude' in t and not now.locator('.stale').is_visible()
    tl = page.locator('#happening .tl')
    rows = tl.locator('li:not(.day)')
    assert 'أقرأ صفحات المواصفات' in rows.first.inner_text()                                   # the newest first
    assert tl.locator('li.you').count() == 1 and 'أُرسل' in tl.locator('li.you').inner_text()
    seed(page, 'dossiers/d-1', {**d, 'requests': {'m-1': {'took': iso_ago(3), 'what': 'متابعة'}}})
    page.wait_for_function("document.querySelector('#now').innerText.includes('يعمل عليه الآن')")
    seed(page, 'dossiers/d-1', {**d, 'requests': {'m-1': {'took': iso_ago(3), 'done': iso_ago(0), 'what': 'متابعة', 'outcome': 'تم'}},
                                'events': d['events'] + [{'at': iso_ago(0), 'kind': 'request', 'text': 'انتهى طلبك «متابعة»: تم', 'ref': 'm-1'}]})
    page.wait_for_function("!document.querySelector('#now .steps')")                              # done: no longer an open request
    assert 'انتهى طلبك «متابعة»: تم' in page.locator('#now').inner_text()                          # …and the last thing that happened
    assert 'انتهى' in page.locator('#happening li.you').inner_text()
    seed(page, 'dossiers/d-1', {**d, 'now': {**d['now'], 'last': iso_ago(10)}})                  # silent for ten minutes
    page.wait_for_function("document.querySelector('#now .stale') && !document.querySelector('#now .stale').hidden")
    assert 'لم يصل من جلسة العمل شيء منذ' in page.locator('#now .stale').inner_text()
    seed(page, 'dossiers/d-1', {**d, 'status': 'needs', 'stages': {k: 'done' for k in ('read', 'repeats', 'ocr')},
                                'now': {'state': 'needs', 'since': iso_ago(2), 'last': iso_ago(2)}})
    page.wait_for_function("document.querySelector('#now').innerText.includes('لا شيء يعمل الآن')")
    assert 'آخر تشغيل انتهى' in page.locator('#now').inner_text()
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')


def test_he_writes_to_claude_while_it_works_and_his_typing_is_kept(page):
    page.open()
    seed(page, 'dossiers/d-1', {**LIVE, 'now': {**LIVE['now'], 'since': iso_ago(2), 'last': iso_ago(0)}})
    page.locator('button.card').first.click()
    box = page.locator('#happening textarea')
    box.wait_for()
    box.click()
    box.type('اكتب تبرير المواصفات من مونوجراف')
    seed(page, 'dossiers/d-1', {**LIVE, 'now': {**LIVE['now'], 'since': iso_ago(2), 'last': iso_ago(0)},
                                'events': LIVE['events'] + [{'at': iso_ago(0), 'kind': 'say', 'text': 'سطر جديد من البرنامج'}]})
    page.wait_for_function("document.querySelector('#happening').innerText.includes('سطر جديد من البرنامج')")   # drawn again…
    assert page.locator('#happening textarea').input_value() == 'اكتب تبرير المواصفات من مونوجراف'      # …his words kept
    assert page.evaluate("document.activeElement === document.querySelector('#happening textarea')")
    page.keyboard.type(' BP 2022')
    page.locator('#happening form.talk button[type=submit]').click()
    page.wait_for_function("window.__calls.some((c) => c.tool === 'send_message')")
    c = [x for x in calls(page) if x['tool'] == 'send_message'][0]
    assert c['input']['session_id'] == 'session_0WorkerTest1' and c['input']['priority'] == 'next'       # joins the work, never stops it
    assert c['input']['message'].startswith('[مكتب eBOX] رسالة\nالمعرّف: d-1\nالطلب: m-')
    assert c['input']['message'].endswith('اكتب تبرير المواصفات من مونوجراف BP 2022')
    page.wait_for_function("[...window.__docs.keys()].some((p) => p.startsWith('messages/'))")
    m = messages(page)[0]
    assert m['text'] == 'اكتب تبرير المواصفات من مونوجراف BP 2022' and m['kind'] == 'رسالة' and m['delivered'] is True
    page.wait_for_function("document.querySelector('#happening li.you') && document.querySelector('#happening li.you').innerText.includes('BP 2022')")
    assert page.locator('#happening textarea').input_value() == ''


def test_a_request_that_did_not_arrive_is_sent_again_by_the_page(page):
    page.open()
    seed(page, 'dossiers/d-1', RUNNING)
    seed(page, 'messages/m-2', {'from': 'you', 'text': 'متابعة: ملف للتجربة', 'kind': 'متابعة', 'at': iso_ago(2), 'delivered': False,
                                'carried': '[مكتب eBOX] متابعة\nالمعرّف: d-1\nالطلب: m-2\nتابع.', 'dossier': 'd-1', 'why': 'send_message: server_unavailable'})
    page.wait_for_function("window.__calls.some((c) => c.tool === 'send_message')", timeout=10000)
    c = [x for x in calls(page) if x['tool'] == 'send_message'][0]
    assert c['input']['message'] == '[مكتب eBOX] متابعة\nالمعرّف: d-1\nالطلب: m-2\nتابع.' and c['input']['session_id'] == 'session_0WorkerTest1'
    page.wait_for_function("window.__docs.get('messages/m-2').delivered === true")
    m = page.evaluate("window.__docs.get('messages/m-2')")
    assert m['auto_resent'] and m['carried'] is None
    page.wait_for_timeout(1500)
    assert len([x for x in calls(page) if x['tool'] == 'send_message']) == 1                      # once, never in a loop


def test_no_sideways_scroll_on_a_phone(page):
    page.open()
    seed(page, 'config/desk', {'trigger_id': 'trig_0DeskTest1'})
    seed(page, 'dossiers/d-1', RUNNING)
    for tab in ('files', 'new', 'chat'):
        page.click(f'nav.tabs button[data-tab="{tab}"]')
        page.wait_for_timeout(100)
        assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), tab
    page.click('nav.tabs button[data-tab="files"]')
    page.locator('button.card').first.click()
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
