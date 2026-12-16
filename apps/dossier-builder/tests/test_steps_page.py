"""The dossier's steps as tabs (steps/index.html) — his words of 3/12: a tab for each step with the base program's results; the next
tab does not show until he presses «التالي»; the program asks him for what it needs. In Chromium, served from a made-up https origin
under a policy like the artifact frame's, with a stand-in for claude.ai's runtime: its database (documents and nested collections),
the comments sent to eBOX, the page's store of files, his Google Drive and the downloads it offers; and the PDF reader the page loads
from a script host (pdf.js, the very build both hosts serve). The step records the page draws are made up here in the shape
steps/driver.py writes them; no paper, company or product is real."""
import base64
import datetime
import hashlib
import io
import json
import re
import time
from pathlib import Path

import pytest

pw = pytest.importorskip('playwright.sync_api')
APP = Path(__file__).resolve().parents[1]
PAGE = APP / 'steps' / 'index.html'
ORIGIN = 'https://steps.test/'
# the frame's policy as its viewer sends it (read 6/12), kept stricter here: no 'unsafe-eval', no blob: scripts, nothing else outside
CSP = ("default-src 'none'; script-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com https://cdn.jsdelivr.net/npm/; worker-src 'self' blob:; "
       "connect-src 'self' blob: data:; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com data:")
BLOBS = {}                                                              # asset id → the bytes the page's store serves for it
# how the store answers an asset's next requests, in turn: 'hold' (the request is never answered, as one that stopped coming in) or an
# HTTP status; once they are used up the asset is served as stored. HELD keeps the held requests, SEEN every request for the store
ANSWER, HELD, SEEN = {}, [], []
STORE, ASKED = {'ranges': False}, []                                      # the store answers a ranged request (True, or 'other' / 'spoiled'
                                                                        # bytes than asked); each request to it: (asset, its Range)
# pdf.js 4.10.38 as the two script hosts serve it (npm's pdfjs-dist build, byte for byte the copy kept in web/vendor/pdfjs)
PDFJS_AT = {'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/4.10.38/': 'cdnjs', 'https://cdn.jsdelivr.net/npm/pdfjs-dist@4.10.38/build/': 'jsdelivr'}
PDFJS_SHA = {'pdf.min.mjs': '27fc2a057a00f92a4334ad06e17dbd7259912954e9fb7f76400bcca5fd190a9c',
             'pdf.worker.min.mjs': '1baa1844c89c80a5b2797c916e75ab29254be46d8e9cb53cb6364d7aad84be36'}
CDN = {'down': set(), 'served': []}                                     # hosts made not to answer; what each host served


def pdfjs(name):
    body = (APP / 'web' / 'vendor' / 'pdfjs' / name).read_bytes()
    assert hashlib.sha256(body).hexdigest() == PDFJS_SHA[name], name
    return body

STAND_IN = r"""
(() => {
  window.__docs = new Map(); window.__writes = [];
  const docs = window.__docs, listeners = new Set();
  const copy = (x) => (x === undefined ? undefined : JSON.parse(JSON.stringify(x)));
  const snap = (path) => ({ id: path.split('/').pop(), exists: docs.has(path), data: () => copy(docs.get(path)) });
  const emit = () => setTimeout(() => [...listeners].forEach((l) => l()), 0);
  window.__seed = (path, data) => { docs.set(path, data); emit(); };
  window.__drop = (path) => { docs.delete(path); emit(); };
  const isMap = (v) => !!v && typeof v === 'object' && !Array.isArray(v);
  const merge = (a, b) => { if (!isMap(a) || !isMap(b)) return b; const o = Object.assign({}, a); for (const k of Object.keys(b)) o[k] = merge(a[k], b[k]); return o; };
  const refused = (path) => window.__writeFail === true || (typeof window.__writeFail === 'string' && path.startsWith(window.__writeFail));   // every write, or those under one path
  const doc = (path) => ({                // as the store: set replaces; update merges maps key by key, needs the document, replaces the rest
    set: async (data) => { if (refused(path)) throw { code: 'unavailable', message: 'unavailable' };
      window.__writes.push({ path, op: 'set', data: copy(data) }); docs.set(path, copy(data)); emit(); },
    update: async (data) => { if (refused(path)) throw { code: 'unavailable', message: 'unavailable' };
      if (!docs.has(path)) throw { code: 'invalid_argument', message: 'no such document' };
      window.__writes.push({ path, op: 'update', data: copy(data) }); docs.set(path, merge(docs.get(path), copy(data))); emit(); },
    delete: async () => { if (window.__deleteFail && path.startsWith(window.__deleteFail)) throw { code: 'unavailable', message: 'unavailable' };
      window.__gone.push(path); docs.delete(path); emit(); },               // as the store: the documents nested under it stay
    get: async () => snap(path) });
  window.__subs = 0; window.__gone = [];
  const inside = (c) => { const depth = c.split('/').length + 1; return [...docs.keys()].filter((p) => p.startsWith(c + '/') && p.split('/').length === depth).map(snap); };
  const collection = (c) => ({ doc: (id) => doc(c + '/' + id),            // a collection holds the documents directly in it, not those nested deeper
    get: async () => { if ((window.__mute || []).includes(c)) throw { code: 'unavailable', message: 'unavailable' }; return { docs: inside(c) }; },
    onSnapshot(cb) {
    if ((window.__mute || []).includes(c)) return () => {};                           // the store out of reach: this one never answers
    const l = () => cb({ docs: inside(c) });
    listeners.add(l); window.__subs++; setTimeout(l, 0); return () => { listeners.delete(l); window.__subs--; }; } });
  const db = { doc, collection };
  const sample = Object.assign(async () => ({ text: '' }), { limits: async () => ({ images: { maxCount: 5 } }), json: async () => ({}) });
  window.__uploads = []; window.__deleted = []; window.__blobs = new Map(); window.__upFail = []; window.__gate = null;
  // as the store: a closed set of types (no Word, no archive), 20 MiB a file, a PDF that opens with markup refused; the bytes are kept
  const TAKES = /^(application\/pdf|image\/(png|jpeg|gif|webp|svg\+xml)|video\/(mp4|webm)|font\/[a-z0-9]+|text\/(csv|markdown|plain|css|javascript)|application\/json)$/;
  const assets = { upload: async (f, opts) => {
      const type = (opts && opts.type) || f.type || '';
      if (/\.(docx?|rtf|xlsx?)$/i.test(f.name) || !TAKES.test(type)) throw { code: 'unsupported_type', message: 'unsupported_type' };
      if (f.size > 20 * 1048576) throw { code: 'too_large', message: 'too_large' };
      if (window.__full) throw { code: 'quota_or_state', message: 'quota' };
      if (window.__upFail.length) { const code = window.__upFail.shift(); if (code) throw { code, message: code }; }
      if (window.__gate) await window.__gate;
      const bytes = new Uint8Array(await f.arrayBuffer());
      if (type === 'application/pdf' && bytes[0] === 0x3c) throw { code: 'unsupported_type', message: 'markup' };
      const id = [...crypto.getRandomValues(new Uint8Array(16))].map((b) => b.toString(16).padStart(2, '0')).join('');
      window.__blobs.set(id, bytes);
      window.__uploads.push({ id, name: f.name, size: f.size, type }); return { id, url: '/_blob/' + id, sizeBytes: f.size, contentType: type }; },
    delete: async (id) => { if (window.__assetFail) throw { code: 'store_unavailable', message: 'store_unavailable' }; window.__deleted.push(id); window.__blobs.delete(id); return { deleted: true }; },
    list: async () => { const live = window.__uploads.filter((u) => !window.__deleted.includes(u.id));
      return { assets: live, usage: { files: live.length, bytes: live.reduce((a, u) => a + u.size, 0), maxFiles: window.__maxFiles || 500, maxBytes: window.__room || 1e9 } }; } };
  window.__sent = []; window.__canSend = 'available'; window.__sendFail = null;      // the shell's comments, sent to eBOX
  const comments = { canSendToClaude: async () => window.__canSend,
    anchorFor: async (node) => { if (!node || !node.isConnected) throw { code: 'invalid', message: 'the element left the document' };
      return { at: node.id || Object.keys(node.dataset).join(',') }; },
    sendToClaude: async (target) => { if (window.__sendFail) { const code = window.__sendFail; window.__sendFail = null; throw { code, message: code }; }
      window.__sent.push(copy(target)); return { threadId: 't' + window.__sent.length, commentId: 'c' + window.__sent.length }; } };
  window.__drive = { files: {}, children: {} }; window.__mcpCalls = []; window.__mcpFail = null;   // his Google Drive, as its connector answers
  const meta = (x) => { const m = Object.assign({}, x); delete m.content; return m; };
  const mcp = { callTool: async (server, tool, input, opts) => {
    window.__mcpCalls.push({ server, tool, input: copy(input) });
    if (server !== 'Google Drive') throw { code: 'not_in_manifest', message: server };
    if (window.__mcpFail) { const f = window.__mcpFail; window.__mcpFail = null; throw Object.assign({ message: f.code }, f); }
    const D = window.__drive;
    if (tool === 'search_files') { const m = /^parentId = '([^']+)'$/.exec(input.query || ''), all = ((m && D.children[m[1]]) || []).map((id) => meta(D.files[id]));
      const size = input.pageSize || 100, from = input.pageToken ? +input.pageToken : 0, page = all.slice(from, from + (D.page || size));
      return { content: [], payload: Object.assign({ files: page }, from + page.length < all.length ? { nextPageToken: String(from + page.length) } : {}) }; }
    if (tool === 'get_file_metadata') { const x = D.files[input.fileId]; if (!x) throw { code: 'tool_error', message: 'File not found' }; return { content: [], payload: meta(x) }; }
    throw { code: 'not_in_manifest', message: tool }; } };
  window.__saved = [];
  const downloads = { save: async ({ filename, data }) => { if (window.__saveFail) { const code = window.__saveFail; window.__saveFail = null; throw { code, message: code }; }
    const bytes = new Uint8Array(await new Response(data).arrayBuffer());
    const hash = [...new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))].map((b) => b.toString(16).padStart(2, '0')).join('');
    window.__saved.push({ filename, size: bytes.length, sha256: hash, type: data.type || '' }); return { status: 'saved' }; } };
  const all = { db, sample, assets, comments, mcp, downloads };
  window.claude = { use: async (n) => ((window.__without || []).includes(n) ? null : all[n] || null) };
})();
"""

SID = 's-20261203-made01'
CID = 'c-20261203-made01'
SHEET = {'country': 'EG', 'name': 'Examplin', 'dosage_form': 'Film-coated tablet', 'product_class': 'human', 'submission': 'new', 'variations': '',
         'registration': 'imported', 'applicant': 'Example Pharma S.A.E.', 'holder': '',
         'manufacturers': [{'role': 'finished', 'name': 'Example Labs GmbH', 'country': 'Germany'}],
         'substances': [{'name': 'Examplinol', 'strength': '500 mg', 'maker': 'Example API Co.', 'maker_country': 'India'}],
         'packs': ['Carton of 3 blisters x 10 tablets'], 'notes': '', 'from_paper': {}, 'papers': [], 'reading_notes': [],
         'created': '2026-12-01T08:00:00.000Z', 'updated': '2026-12-01T08:00:00.000Z'}
COMPANY = {'name_ar': 'شركة المثال للأدوية', 'name_en': 'Example Pharma S.A.E.', 'address_ar': 'شارع المثال، القاهرة', 'address_en': '', 'cr': '', 'tax': '',
           'license': '', 'contact': {'phone': '', 'email': ''}, 'signer': {'name_ar': 'فلان الفلاني', 'name_en': '', 'title_ar': 'المدير العام', 'title_en': ''},
           'letterhead': None, 'stamp': None, 'signature': None, 'consent': {'given': False, 'at': None}, 'agent': {}, 'notes': '',
           'created': '2026-12-01T08:00:00.000Z', 'updated': '2026-12-01T08:00:00.000Z'}


def asked(*ns):
    return {str(n): {'id': f'r-made-{n}', 'at': '2026-12-02T09:00:00.000Z'} for n in ns}


def run_of(reached, *ns, **more):
    return dict({'sheet': SID, 'name': 'Examplin', 'company': CID, 'reached': reached, 'asked': asked(*ns),
                 'source': {'drive': None, 'files': [], 'uploads': [{'id': 'a' * 32, 'name': 'dossier.pdf', 'size': 2048, 'type': 'application/pdf'}]},
                 'created': '2026-12-01T08:00:00.000Z', 'updated': '2026-12-02T09:00:00.000Z'}, **more)


def record(n, state='done', **more):
    """A step's record as steps/driver.py `view` writes it."""
    names = {1: 'القراءة', 2: 'المكرر', 3: 'الصفحات المصوّرة', 4: 'التقسيم', 5: 'التجميع', 6: 'الفحص', 7: 'القرار', 8: 'التصحيح وبناء الناقص',
             9: 'الملف الإلكتروني', 10: 'التقرير'}
    return dict({'step': n, 'key': 'k%d' % n, 'title': names[n], 'does': '', 'state': state, 'at': '2026-12-02T09:05:00Z', 'started': '2026-12-02T09:01:00Z',
                 'headline': 'قُرئت 42 صفحة من 3 ملفات.', 'numbers': [{'label': 'الملفات', 'value': 3}, {'label': 'الصفحات', 'value': 42},
                                                                       {'label': 'صفحات بلا نص', 'value': 5, 'tone': 'warn'}],
                 'tables': [{'title': 'الملفات المستلمة', 'cols': ['الملف', 'النوع', 'الصفحات'], 'more': 0,
                             'rows': [['dossier.pdf', 'PDF', '40'], ['label.pdf', 'PDF', '2']]}],
                 'alerts': [{'tone': 'ok', 'text': 'قُرئ كل ملف استُلم.'}], 'request': f'r-made-{n}',
                 'look': 'راجع قائمة الملفات: إن نقص ملف فأضفه إلى المجلد ثم اضغط «أعد القراءة».' if n <= 6 else None}, **more)


ASSESSMENT = {
    'type': [{'label': 'الدولة', 'value': 'مصر (EG)'}, {'label': 'نوع الطلب', 'value': 'طلب تسجيل جديد'}],
    'counts': {'have': 1, 'make': 1, 'provide': 3, 'exempt': 1, 'optional': 0}, 'claimed': 0,
    'groups': [{'module': '1', 'items': [
        {'slot': 'M1-01', 'ctd': '1.1.1', 'title': 'نموذج الطلب', 'tri': 'make', 'open': True, 'kind': 'company'},
        {'slot': 'M1-02', 'ctd': '1.1.2', 'title': 'توكيل ممثل الشركة', 'tri': 'provide', 'from': 'شركتك', 'open': True, 'kind': 'company'},
        {'slot': 'M1-05', 'ctd': '1.2.1', 'title': 'شهادة المستحضر الصيدلاني', 'tri': 'provide', 'from': 'هيئة الدواء في بلد المنشأ', 'open': True, 'kind': 'authority',
         'act': 'أصل أو صورة من الجهة المُصدِرة.'},
        {'slot': 'M3.S@Examplinol|Example API Co. (IN)', 'ctd': '3.2.S', 'title': 'ملف المادة الفعالة', 'tri': 'provide', 'from': 'Example API Co.', 'open': True, 'kind': 'api'},
        {'slot': 'M3-P1', 'ctd': '3.2.P.1', 'title': 'وصف المستحضر وتركيبه', 'tri': 'have', 'open': False}]}],
    'provide_by': [{'name': 'شركتك', 'n': 1}, {'name': 'هيئة الدواء في بلد المنشأ', 'n': 1}, {'name': 'Example API Co.', 'n': 1}],
    'exempt': [{'slot': 'M1-07', 'ctd': '1.1.7', 'title': 'موافقات التغيير', 'why': 'الطلب تسجيل جديد.'}], 'exempt_more': 0, 'state': 'waiting', 'note': None}
QUESTIONS = [{'id': 'q1a2b3c4d', 'item': 'مدة الصلاحية', 'value': '24 شهرًا', 'why': 'ورد في الملف قيمتان.', 'state': 'open', 'answer': None,
              'options': [{'value': '24 شهرًا', 'where': 'النشرة، ص 3'}, {'value': '36 شهرًا', 'where': 'دراسة الثبات، ص 12'}]},
             {'id': 'q5e6f7a8b', 'item': 'ظروف التخزين', 'value': '', 'why': 'لم يحسمها الملف.', 'state': 'open', 'answer': None,
              'options': [{'value': 'أقل من 30°م'}, {'value': 'أقل من 25°م'}]}]


# ------------------------------------------------------------------ the page under the frame's policy
@pytest.fixture(scope='module')
def browser():
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


# the document a publish wraps the page in, byte for byte as version 50 was read back from his artifact (12/12): the page is tested
# inside it, never bare — its reset (the 14px body font, `img{max-width:100%}`, `[hidden]`, the phone's safe areas) is part of what he sees
SKELETON = ('<!doctype html><html><head><meta charset=utf8><meta name=viewport content="width=device-width,initial-scale=1,viewport-fit=cover"><style>:root{color-scheme:light;box-sizing:border-box;padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px)}html{scroll-padding-top:env(safe-area-inset-top,0px)}body{margin:0;padding:0;font:14px -apple-system,BlinkMacSystemFont,sans-serif;background:#fff;color:#000}img{max-width:100%}[hidden]:not([hidden=until-found i]){display:none!important}</style></head><body>\n',
            '\n</body></html>')


def serve(route):
    url = route.request.url
    for base, host in PDFJS_AT.items():
        if url.startswith(base):
            name = url[len(base):].split('?')[0]
            if host in CDN['down'] or name not in PDFJS_SHA:
                return route.abort()
            CDN['served'].append((host, name))
            return route.fulfill(status=200, body=pdfjs(name), headers={'Content-Type': 'text/javascript', 'Access-Control-Allow-Origin': '*'})
    if not url.startswith(ORIGIN):
        return route.abort()                                              # fonts and anything else outside: as offline
    rel = url[len(ORIGIN):].split('?')[0].split('#')[0]
    if rel in ('', 'index.html'):
        body = (SKELETON[0] + PAGE.read_text(encoding='utf-8') + SKELETON[1]).encode('utf-8')
        return route.fulfill(status=200, body=body, headers={'Content-Type': 'text/html; charset=utf-8', 'Content-Security-Policy': CSP})
    if rel.startswith('_blob/'):
        SEEN.append(rel[6:])
        if ANSWER.get(rel[6:]):
            how = ANSWER[rel[6:]].pop(0)
            if how == 'hold':
                return HELD.append((rel[6:], route))
            return route.fulfill(status=how, body=b'')
        if rel[6:] in BLOBS:
            body, rng = BLOBS[rel[6:]], route.request.headers.get('range')
            ASKED.append((rel[6:], rng))
            m = re.fullmatch(r'bytes=(\d+)-(\d+)', rng or '')
            if STORE['ranges'] and m:
                a, b = int(m[1]), min(int(m[2]), len(body) - 1)
                piece = body[a:b + 1]
                if STORE['ranges'] == 'other':                            # the store says it sends other bytes than were asked for
                    a, piece = a + 1, body[a + 1:b + 2]
                elif STORE['ranges'] == 'spoiled':                        # what it sends by itself is not what the part holds
                    piece = bytes([piece[0] ^ 0xFF]) + piece[1:]
                return route.fulfill(status=206, body=piece, headers={'Content-Type': 'application/pdf',
                                                                       'Content-Range': f'bytes {a}-{a + len(piece) - 1}/{len(body)}'})
            return route.fulfill(status=200, body=body, headers={'Content-Type': 'application/pdf'})
        return route.fulfill(status=404, body=b'')
    return route.fulfill(status=404, body=b'')


@pytest.fixture
def make(browser):
    made = []
    CDN['down'].clear()
    CDN['served'].clear()
    ANSWER.clear(); HELD.clear(); SEEN.clear(); ASKED.clear(); STORE['ranges'] = False

    def open_page(width=1280, dark=False, without=(), hash='', seed=None, bare=False, init='', clock=False, lang='ar'):
        ctx = browser.new_context(viewport={'width': width, 'height': 900}, color_scheme='dark' if dark else 'light')
        ctx.route('**/*', serve)
        pg = ctx.new_page()
        pg.errors = []
        pg.on('pageerror', lambda e: pg.errors.append(str(e)))
        pg.on('console', lambda m: pg.errors.append(m.text) if m.type == 'error' and 'Content Security Policy' in m.text else None)
        pg.add_init_script('window.__lang = %s;' % json.dumps(lang))       # the suite drives the Arabic interface; English (the page default) has its own tests
        if not bare:
            pg.add_init_script(STAND_IN)
            pg.add_init_script('window.__without = %s; %s' % (json.dumps(list(without)), init))
            if seed:
                pg.add_init_script('for (const [p, d] of Object.entries(%s)) window.__docs.set(p, d);' % json.dumps(seed, ensure_ascii=False))
        if clock:
            pg.clock.install()                                            # the page's own waits can then be passed in a moment
        pg.goto(ORIGIN + 'index.html' + hash)
        pg.set_default_timeout(8000)
        pg.wait_for_selector('#saved-list[data-state="has"], #saved-list[data-state="empty"], #saved-list[data-state="nostore"]', state='attached')
        made.append((ctx, pg))
        return pg
    yield open_page
    CDN['down'].clear()
    for ctx, pg in made:
        assert not pg.errors, pg.errors
        clean(pg)
        ctx.close()


def until(pg, js, timeout=8000):
    """Wait until the page says so. Asked from outside each time: under the frame's policy a string is not evaluated from inside the page."""
    end = time.time() + timeout / 1000
    while not pg.evaluate(js):
        assert time.time() < end, 'never: ' + js
        pg.wait_for_timeout(40)


def clean(pg):
    """Nothing of the program's insides is ever shown to him: an absent part is absent, not the word for it. And no id is given twice."""
    shown = pg.evaluate("[...document.querySelectorAll('header, main')].map((x) => x.textContent).join(' ')")
    found = re.search(r'(?<![A-Za-z0-9_])(null|undefined|NaN)(?![A-Za-z0-9_])|\[object ', shown)   # glued to Arabic too: \b does not part them
    assert not found, shown[max(0, found.start() - 80):found.end() + 40]
    twice = pg.evaluate("(() => { const seen = new Set(), twice = new Set(); for (const x of document.querySelectorAll('[id]')) { if (seen.has(x.id)) twice.add(x.id); seen.add(x.id); } return [...twice]; })()")
    assert not twice, twice                                               # a control is found by its id: one element for each


def doc(pg, path):
    return pg.evaluate('(p) => window.__docs.get(p) || null', path)


def tabs(pg):
    return pg.evaluate("[...document.querySelectorAll('#tabs button')].map((b) => b.dataset.tab)")


def open_tab(pg):
    return pg.evaluate("document.querySelector('#tabs button[aria-selected=true]').dataset.tab")


def sent(pg):
    return pg.evaluate('window.__sent')


def seeded(run=None, steps=None, sheet=True, company=True):
    s = {}
    if sheet:
        s['sheets/' + SID] = SHEET
    if company:
        s['companies/' + CID] = COMPANY
    if run:
        s['runs/' + SID] = run
    for n, rec in (steps or {}).items():
        s[f'runs/{SID}/steps/{n}'] = rec
    return s


def at(pg, tab):
    """The dossier opens by itself at the furthest tab it reached."""
    pg.wait_for_selector(f'#tab-{tab}[aria-selected=true]')
    clean(pg)
    return pg


def fill_product(pg):
    pg.fill('#f-name', 'Examplin')
    pg.check('input[name=product_class][value=human]')
    pg.check('input[name=submission][value=new]')
    pg.check('input[name=registration][value=local]')
    pg.fill('#f-applicant', 'Example Pharma S.A.E.')
    pg.fill('#f-manufacturers-0-name', 'Example Pharma Plant')
    pg.fill('#f-substances-0-name', 'Examplinol')
    pg.fill('#f-packs-0', 'Carton of 3 blisters x 10 tablets')


def fill_company(pg):
    pg.fill('#cf-name_ar', 'شركة المثال للأدوية')
    pg.fill('#cf-name_en', 'Example Pharma S.A.E.')
    pg.fill('#cf-address_ar', 'شارع المثال، القاهرة')
    pg.fill('#cf-signer-name_ar', 'فلان الفلاني')
    pg.fill('#cf-signer-title_ar', 'المدير العام')


def made_pdf(path, lines=('A made-up page for a test',)):
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path))
    for i, line in enumerate(lines):
        c.drawString(60, 800 - 18 * i, line)
    c.showPage()
    c.save()
    return path


# ------------------------------------------------------------------ a tab hands over to the next
def test_only_the_first_tab_shows_and_next_opens_the_one_after_it(make):
    pg = make()
    assert tabs(pg) == ['track', 'product']
    assert pg.inner_text('h1') == 'ملف التسجيل خطوة بخطوة'
    fill_product(pg)
    pg.click('#next-product button[data-next]')
    at(pg, 'company')
    assert tabs(pg) == ['track', 'product', 'company']
    sheets = pg.evaluate("[...window.__docs.keys()].filter((p) => p.startsWith('sheets/'))")
    assert len(sheets) == 1                                               # «التالي» saved the sheet by its own rules
    sid = sheets[0].split('/')[1]
    run = doc(pg, 'runs/' + sid)
    assert run['reached'] == 'company' and run['name'] == 'Examplin' and run['sheet'] == sid and not run.get('asked')
    fill_company(pg)
    pg.click('#next-company button[data-next]')
    at(pg, 'files')
    assert tabs(pg) == ['track', 'product', 'company', 'files']
    run = doc(pg, 'runs/' + sid)
    assert run['reached'] == 'files' and run['company'] == pg.evaluate("[...window.__docs.keys()].find((p) => p.startsWith('companies/'))").split('/')[1]
    assert sent(pg) == []                                                 # nothing is asked of eBOX before the files are handed over
    assert 'أضف ملفات المستحضر' in pg.inner_text('#next-files')
    assert pg.is_disabled('#next-files button[data-read]')


def test_the_steps_track_dates_match_the_engine_schedule():
    # his 9/12 «تبويب جديد في الاول و يمشي المسار بتاعه»: «المسار» must carry exactly the verified TCDC 17/09/2026 schedule the engine
    # computes (letters.cap_schedule), so the first tab and the generated CAP/cancellation letters never drift; the verified rules and
    # citations are present, and the panel-only items appear only under the «source pending» banner (eda-regulatory non-negotiable). Pure.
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


def test_the_track_is_the_first_tab_and_shows_the_verified_schedule(make):
    # his 9/12 «حدّث بتبويب جديد في الاول و يمشي المسار بتاعه في باقي التبويبات» + his answer «الاتنين»: a «المسار» tab, the first on
    # every non-cancelled dossier, carrying the verified 33-month registration-completion track; a cancelled dossier stays sheet-only.
    pg = make(seed=seeded(run_of('s2', 1, 2), {1: record(1), 2: record(2)}), hash='#s2')
    at(pg, 's2')
    assert tabs(pg)[0] == 'track' and pg.inner_text('#tab-track') == 'المسار'           # the first tab, and named «المسار»
    assert open_tab(pg) == 's2'                                                         # the dossier still opens at its furthest step, not the track
    pg.click('#tab-track')
    assert open_tab(pg) == 'track'
    t = pg.inner_text('#track-body')
    assert 'المسار — استكمال التسجيل في ٣٣ شهرًا' in t
    for s in ('17/09/2026', '17/12/2026', '17/03/2027', '17/09/2027', '17/03/2028', '17/09/2028', '17/03/2029', '17/06/2029'):
        assert s in t, s                                                               # the whole verified schedule
    assert pg.evaluate("document.querySelectorAll('#track-body .cap-step').length") == 8    # commencement + CAP deadline + 5 six-monthly + completion
    assert 'صندوق المثائل' in t and '450 لسنة 2023' in t and 'كل ٦ أشهر' in t and 'محطتين' in t
    assert 'GL.CAPP.027' in t and 'NP.CAPP.065' in t                                   # citations
    pend = pg.inner_text('#track-body .cap-pending')
    assert 'المصدر قيد التأكيد' in pend and 'Box ID' in pend and '1000 جنيه' in pend and 'المُلحق 1' in pend     # panel-only, under the banner
    assert pg.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    # a cancelled dossier is sheet-only: no track tab, as its steps are not shown either
    pg2 = make(seed=seeded(dict(run_of('s2', 1, 2), cancelled={'at': '2026-12-03T09:00:00.000Z'}), {1: record(1), 2: record(2)}), hash='#s2')
    until(pg2, "document.querySelector('#f-name').value === 'Examplin'")
    assert 'track' not in tabs(pg2) and tabs(pg2) == ['product']


def test_next_goes_on_with_a_sheet_that_lacks_data_and_says_what_is_missing(make):
    """His words of 3/12: «التالي» moves on even when information is missing; what is missing is said, and stops nothing."""
    pg = make()
    hint = pg.inner_text('#next-product [data-miss]')                      # said before he presses, under the button
    assert 'لم يُملأ بعد: الاسم التجاري للمستحضر' in hint and 'لا يمنع ذلك «التالي»' in hint and 'الخطوة ٧' in hint
    assert pg.inner_text('#row-name .req') == 'أساسي'
    pg.fill('#f-name', 'Examplin')
    until(pg, "!document.querySelector('#next-product [data-miss]').textContent.includes('الاسم التجاري')")
    pg.click('#next-product button[data-next]')
    at(pg, 'company')
    sid = pg.evaluate("[...window.__docs.keys()].find((p) => p.startsWith('sheets/'))").split('/')[1]
    sheet, run = doc(pg, 'sheets/' + sid), doc(pg, 'runs/' + sid)
    assert sheet['name'] == 'Examplin' and sheet['submission'] == '' and sheet['manufacturers'] == [] and sheet['packs'] == []
    assert run['reached'] == 'company' and run['name'] == 'Examplin'
    # the company sheet left empty: the dossier goes on with no company, and no empty company is written
    assert 'ولك أن تضغط «التالي» وتكملها لاحقًا' in pg.inner_text('#next-company') and not pg.query_selector('#next-company [data-company]')
    pg.click('#next-company button[data-next]')
    at(pg, 'files')
    run = doc(pg, 'runs/' + sid)
    assert run['reached'] == 'files' and not run.get('company')
    assert not pg.evaluate("[...window.__docs.keys()].some((p) => p.startsWith('companies/'))")
    # back in the sheet: what it still lacks is marked as waiting, and said again
    pg.click('#tab-product')
    assert pg.evaluate("document.querySelector('#row-submission').classList.contains('need')")              # marked by the save «التالي» made
    assert not pg.evaluate("document.querySelector('#row-name').classList.contains('need')")
    pg.fill('#f-applicant', 'Example Pharma S.A.E.')
    pg.click('#save')
    pg.wait_for_selector('#save-msg.ok')
    said = pg.inner_text('#save-msg')
    assert said.startswith('حُفظت الورقة.') and 'لم يُملأ بعد: نوع المستحضر، نوع الطلب، التصنيع، مواقع التصنيع، المواد الفعالة، العبوات المقدَّمة.' in said
    assert 'مقدِّم الطلب' not in said and pg.evaluate("document.querySelector('#row-submission').classList.contains('need')")
    assert pg.evaluate("getComputedStyle(document.querySelector('#row-submission .no')).backgroundColor") == 'rgb(251, 240, 223)'      # waiting, not an error
    pg.check('input[name=submission][value=new]')
    assert not pg.evaluate("document.querySelector('#row-submission').classList.contains('need')")


def test_a_sheet_with_nothing_in_it_is_not_saved_by_its_button_and_next_still_goes_on(make):
    pg = make()
    pg.click('#save')
    pg.wait_for_selector('#save-msg.bad')
    assert 'الورقة فارغة، فلم يُحفظ شيء' in pg.inner_text('#save-msg') and pg.evaluate('window.__docs.size') == 0
    pg.click('#next-product button[data-next]')                            # a dossier may begin with no data of his at all
    at(pg, 'company')
    sid = pg.evaluate("[...window.__docs.keys()].find((p) => p.startsWith('sheets/'))").split('/')[1]
    assert doc(pg, 'sheets/' + sid)['name'] == '' and doc(pg, 'sheets/' + sid)['country'] == 'EG' and doc(pg, 'runs/' + sid)['name'] == 'بلا اسم'
    pg.click('#csave')
    pg.wait_for_selector('#csave-msg.bad')
    assert 'الورقة فارغة، فلم يُحفظ شيء' in pg.inner_text('#csave-msg')
    assert not pg.evaluate("[...window.__docs.keys()].some((p) => p.startsWith('companies/'))")
    pg.fill('#cf-name_ar', 'شركة المثال للأدوية')                           # a company sheet with one value is saved, and linked by «التالي»
    hint = pg.inner_text('#next-company [data-miss]')
    assert 'لم يُملأ بعد: اسم الشركة بالإنجليزية، العنوان بالعربية، المفوَّض بالتوقيع.' in hint and 'الخطوة ٨' in hint
    pg.click('#next-company button[data-next]')
    at(pg, 'files')
    cid = pg.evaluate("[...window.__docs.keys()].find((p) => p.startsWith('companies/'))").split('/')[1]
    assert doc(pg, 'runs/' + sid)['company'] == cid and doc(pg, 'companies/' + cid)['name_ar'] == 'شركة المثال للأدوية'
    pg.click('#tab-product')
    assert pg.inner_text('#saved-list .sv b') == 'بلا اسم'


def test_a_dossier_without_a_company_is_offered_the_saved_ones(make):
    seed = seeded(run_of('company', company=None))
    seed['companies/c-20261203-made02'] = dict(COMPANY, name_ar='شركة ثانية للأدوية', name_en='Second Pharma', updated='2026-12-01T09:00:00.000Z')
    pg = make(seed=seed, hash='#company')
    at(pg, 'company')
    assert pg.input_value('#cf-name_ar') == '' and 'اختر شركة هذا الملف' in pg.inner_text('#next-company p')
    offered = pg.evaluate("[...document.querySelectorAll('#next-company [data-company]')].map((b) => b.textContent)")
    assert offered == ['شركة ثانية للأدوية', 'شركة المثال للأدوية']                 # the saved companies, the latest first
    pg.click('#next-company [data-company] >> text=شركة المثال للأدوية')
    until(pg, "document.querySelector('#cf-name_ar').value === 'شركة المثال للأدوية'")
    assert 'فُتحت بيانات «شركة المثال للأدوية»' in pg.inner_text('#next-company .msg') and not pg.query_selector('#next-company [data-company]')
    assert not doc(pg, 'runs/' + SID).get('company')                       # opened to be reviewed: linked only by «التالي»
    pg.click('#next-company button[data-next]')
    at(pg, 'files')
    assert doc(pg, 'runs/' + SID)['company'] == CID
    # the company linked stays when he clears the sheet and goes on
    pg.click('#tab-company')
    pg.click('#cnew')
    pg.wait_for_selector('#next-company p:has-text("شركة هذا الملف ما زالت «شركة المثال للأدوية»")')
    pg.click('#next-company button[data-next]')
    at(pg, 'files')
    assert doc(pg, 'runs/' + SID)['company'] == CID


def test_a_tab_not_reached_cannot_be_opened_by_its_address(make):
    pg = make(seed=seeded(run_of('files')), hash='#s4')
    at(pg, 'files')
    assert tabs(pg) == ['track', 'product', 'company', 'files']
    pg.evaluate("location.hash = '#s2'")
    pg.wait_for_timeout(150)
    assert open_tab(pg) == 'files' and not pg.query_selector('#tab-s2')


def test_the_dossier_opens_at_the_furthest_tab_it_reached(make):
    pg = make(seed=seeded(run_of('s2', 1, 2), {1: record(1), 2: record(2, headline='وردت 4 صفحات مرتين.')}))
    at(pg, 's2')
    assert tabs(pg) == ['track', 'product', 'company', 'files', 's1', 's2']
    assert pg.inner_text('#step-h') == 'الخطوة ٢ — المكرر'
    assert pg.inner_text('#headline') == 'وردت 4 صفحات مرتين.'
    assert pg.inner_text('#tab-s1 .mk') == '✓'
    assert pg.input_value('#f-name') == 'Examplin' and pg.input_value('#cf-name_ar') == 'شركة المثال للأدوية'      # its two sheets are open too
    pg.click('#tab-s1')
    assert pg.inner_text('#step-h') == 'الخطوة ١ — القراءة'


def test_the_bar_shows_how_far_the_dossier_stands_as_a_percentage(make):
    # a fresh page with no open dossier: the ring is not shown
    pg = make()
    assert pg.is_hidden('#bar-prog')
    # a dossier built to the end — all ten steps done → 100%
    pg = make(seed=seeded(run_of('s10', *range(1, 11)), {str(n): record(n) for n in range(1, 11)}))
    at(pg, 's10')
    assert not pg.is_hidden('#bar-prog')
    assert pg.inner_text('#bar-pct') == '١٠٠٪'
    # part-way — four steps done and the fifth waiting on him: a middle reading, neither empty nor full
    pg = make(seed=seeded(run_of('s5', 1, 2, 3, 4, 5),
                          {**{str(n): record(n) for n in range(1, 5)}, '5': record(5, 'needs')}))
    at(pg, 's5')
    mid = pg.inner_text('#bar-pct')
    assert re.fullmatch(r'[٠-٩]+٪', mid) and mid not in ('٠٪', '١٠٠٪')


# ------------------------------------------------------------------ the files
FOLDER = 'application/vnd.google-apps.folder'
EMPTY = {'drives': [], 'files': [], 'uploads': []}


def drive(pg, big=False):
    files = {'FOLDERmadeup01': {'id': 'FOLDERmadeup01', 'title': 'Examplin papers', 'mimeType': FOLDER},
             'f1': {'id': 'f1', 'title': 'Module 3.pdf', 'mimeType': 'application/pdf', 'fileSize': '2048000'},
             'f2': {'id': 'f2', 'title': 'نشرة المستحضر.docx', 'mimeType': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'fileSize': '40000'},
             'sub': {'id': 'sub', 'title': 'Module 1', 'mimeType': FOLDER},
             'f3': {'id': 'f3', 'title': 'licence.pdf', 'mimeType': 'application/pdf', 'fileSize': str(31 * 1048576 if big else 900000)},
             'g1': {'id': 'g1', 'title': 'notes', 'mimeType': 'application/vnd.google-apps.document'},
             'gone': {'id': 'gone', 'title': 'old.pdf', 'mimeType': 'application/pdf', 'fileSize': '10', 'trashed': True},
             'FOLDERmadeup03': {'id': 'FOLDERmadeup03', 'title': 'Examplin stability', 'mimeType': FOLDER},
             'f4': {'id': 'f4', 'title': 'stability.pdf', 'mimeType': 'application/pdf', 'fileSize': '700000'},
             'FILEmadeup0001': {'id': 'FILEmadeup0001', 'title': 'certificate.pdf', 'mimeType': 'application/pdf', 'fileSize': '5000'},
             'GDOCmadeup0001': {'id': 'GDOCmadeup0001', 'title': 'draft letter', 'mimeType': 'application/vnd.google-apps.document'}}
    children = {'FOLDERmadeup01': ['f1', 'f2', 'sub', 'g1', 'gone'], 'sub': ['f3'], 'FOLDERmadeup03': ['f4', 'f1']}
    pg.evaluate('([f, c]) => { window.__drive = { files: f, children: c }; }', [files, children])


def rows(pg):
    return pg.evaluate("document.querySelectorAll('#fl-files li[data-file]').length")


def stored(pg, asset):
    """What the page's store holds for an asset, byte for byte."""
    b64 = pg.evaluate("""(id) => { const b = window.__blobs.get(id); let s = '';
        for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000)); return btoa(s); }""", asset)
    return base64.b64decode(b64)


def test_drive_links_add_up_a_folder_with_what_is_under_it_and_a_single_file(make):
    """His words of 3/12: a new link must not replace the files of the one before it. Any number of links, each a folder or one file;
    each is listed anew or removed by itself."""
    pg = make(seed=seeded(run_of('files', source=EMPTY)))
    at(pg, 'files')
    drive(pg, big=True)
    pg.fill('#fl-link', 'https://example.com/folders/FOLDERmadeup01')
    pg.click('#fl-list')
    pg.wait_for_selector('#next-files .msg.bad')
    assert 'ضع رابط مجلد أو ملف على Google Drive' in pg.inner_text('#next-files .msg')
    pg.fill('#fl-link', 'https://drive.google.com/drive/folders/FOLDERmadeup01?usp=sharing')
    pg.click('#fl-list')
    pg.wait_for_selector('#fl-files li[data-file]')
    src = doc(pg, 'runs/' + SID)['source']
    d = src['drives'][0]
    assert (d['id'], d['kind'], d['name'], d['total'], d['more'], d['native']) == ('FOLDERmadeup01', 'folder', 'Examplin papers', 3, 0, ['notes'])
    assert [(f['id'], f['name'], f['path'], f['from']) for f in src['files']] == [
        ('f1', 'Module 3.pdf', None, 'FOLDERmadeup01'), ('f2', 'نشرة المستحضر.docx', None, 'FOLDERmadeup01'), ('f3', 'licence.pdf', 'Module 1', 'FOLDERmadeup01')]
    assert all(f['at'] for f in src['files']) and pg.input_value('#fl-link') == ''
    text = pg.inner_text('#fl-all')
    assert 'Examplin papers' in text and 'Module 1/licence.pdf' in text and 'مستندات Google (١)' in text
    big = pg.inner_text('#fl-files [data-big]')
    assert 'ما زاد على ١٠ ميجابايت (ملف واحد)' in big and 'أي شخص لديه الرابط' in big and 'ارفعه من جهازك' in big
    assert 'أُضيف من Google Drive: ٣ ملفات' in pg.inner_text('#next-files .msg')
    assert 'لديك ٣ ملفات' in pg.inner_text('#next-files') and pg.is_enabled('#next-files button[data-read]')
    first = {f['id']: f['at'] for f in src['files']}
    # a second folder: its files beside the first one's; a file both hold is there once
    pg.fill('#fl-link', 'https://drive.google.com/drive/folders/FOLDERmadeup03')
    pg.press('#fl-link', 'Enter')
    until(pg, "document.querySelectorAll('#fl-files li[data-file]').length === 4")
    src = doc(pg, 'runs/' + SID)['source']
    assert [d['id'] for d in src['drives']] == ['FOLDERmadeup01', 'FOLDERmadeup03'] and src['drives'][1]['total'] == 1
    assert [(f['id'], f['from']) for f in src['files']] == [('f1', 'FOLDERmadeup01'), ('f2', 'FOLDERmadeup01'), ('f3', 'FOLDERmadeup01'), ('f4', 'FOLDERmadeup03')]
    msg = pg.inner_text('#next-files .msg')
    assert 'أُضيف من Google Drive: ملف واحد' in msg and 'لم يُكرَّر: ملف واحد' in msg
    # one file by its own link; a Google document is not taken as it is
    pg.fill('#fl-link', 'https://drive.google.com/file/d/FILEmadeup0001/view?usp=drive_link')
    pg.click('#fl-list')
    until(pg, "document.querySelectorAll('#fl-files li[data-file]').length === 5")
    src = doc(pg, 'runs/' + SID)['source']
    assert (src['drives'][2]['id'], src['drives'][2]['kind'], src['drives'][2]['name']) == ('FILEmadeup0001', 'file', 'certificate.pdf')
    assert (src['files'][-1]['id'], src['files'][-1]['name'], src['files'][-1]['size']) == ('FILEmadeup0001', 'certificate.pdf', 5000)
    assert 'ملف على Google Drive' in pg.inner_text('#fl-files li.src[data-src="FILEmadeup0001"]')
    pg.fill('#fl-link', 'https://docs.google.com/document/d/GDOCmadeup0001/edit')
    pg.click('#fl-list')
    pg.wait_for_selector('#next-files .msg.bad')
    assert 'مستند Google' in pg.inner_text('#next-files .msg') and len(doc(pg, 'runs/' + SID)['source']['drives']) == 3
    # the first folder listed anew: what was added to it since comes in, and what was there keeps its time
    pg.evaluate("() => { window.__drive.files.f5 = { id: 'f5', title: 'new batch.pdf', mimeType: 'application/pdf', fileSize: '1200' }; window.__drive.children.FOLDERmadeup01.push('f5'); }")
    pg.click('#fl-files [data-redrive="FOLDERmadeup01"]')
    until(pg, "document.querySelectorAll('#fl-files li[data-file]').length === 6")
    src = doc(pg, 'runs/' + SID)['source']
    assert 'حُدّثت قائمة المجلد: ٤ ملفات، منها الجديد: ١' in pg.inner_text('#next-files .msg')
    assert {f['id']: f['at'] for f in src['files'] if f['id'] in first} == first and src['drives'][0]['total'] == 4
    assert sorted(f['id'] for f in src['files']) == ['FILEmadeup0001', 'f1', 'f2', 'f3', 'f4', 'f5']
    # the same link given again lists it anew, and holds it once
    pg.fill('#fl-link', 'https://drive.google.com/drive/folders/FOLDERmadeup01')
    pg.click('#fl-list')
    pg.wait_for_selector('#next-files .msg.ok:has-text("ولا جديد فيها")')
    assert len(doc(pg, 'runs/' + SID)['source']['drives']) == 3 and rows(pg) == 6
    # a link removed takes its own files only
    pg.click('#fl-files [data-undrive="FOLDERmadeup03"]')
    until(pg, "document.querySelectorAll('#fl-files li[data-file]').length === 5")
    src = doc(pg, 'runs/' + SID)['source']
    assert [d['id'] for d in src['drives']] == ['FOLDERmadeup01', 'FILEmadeup0001'] and 'f4' not in [f['id'] for f in src['files']]
    calls = pg.evaluate('window.__mcpCalls')
    assert {c['tool'] for c in calls} == {'search_files', 'get_file_metadata'} and all(c['server'] == 'Google Drive' for c in calls)   # reads only


def test_a_long_folder_is_listed_page_by_page_and_kept_within_the_store(make):
    pg = make(seed=seeded(run_of('files', source=EMPTY)))
    at(pg, 'files')
    files = {f'f{i}': {'id': f'f{i}', 'title': f'ملف مصنوع للاختبار رقم {i} ' + 'س' * 100 + '.pdf', 'mimeType': 'application/pdf', 'fileSize': '1000'} for i in range(700)}
    pg.evaluate('(f) => { window.__drive = { files: f, children: { FOLDERmadeup02: Object.keys(f) }, page: 100 }; }', files)
    pg.fill('#fl-link', 'https://drive.google.com/drive/folders/FOLDERmadeup02')
    pg.click('#fl-list')
    pg.wait_for_selector('#fl-files li[data-file]', timeout=20000)
    src = doc(pg, 'runs/' + SID)['source']
    d = src['drives'][0]
    assert 0 < len(src['files']) <= 600 and d['more'] == d['total'] - len(src['files']) and d['total'] > len(src['files'])
    assert d['name'] is None                                              # the folder's own name was not given: it is listed all the same
    assert len(json.dumps(doc(pg, 'runs/' + SID), ensure_ascii=False).encode('utf-8')) < 200 * 1024          # a document of the store holds 256 KiB
    assert 'يقرأ eBOX المجلد كله' in pg.inner_text('#fl-files')
    assert rows(pg) <= 300


def test_any_file_is_uploaded_by_what_it_holds(make, tmp_path):
    """His words of 3/12: «لا يرفع ملفات بعينها». A PDF or a picture goes into the page's store as it is; a Word file, an archive, or
    anything else the store does not take, goes inside a PDF that carries its bytes untouched, with their place and their SHA-256."""
    import pikepdf
    pg = make(seed=seeded(run_of('files', source=EMPTY)))
    at(pg, 'files')
    a = made_pdf(tmp_path / 'dossier.pdf')
    w, r, j, t, e = tmp_path / 'leaflet.docx', tmp_path / 'papers.rar', tmp_path / 'photo', tmp_path / 'notes.txt', tmp_path / 'empty.pdf'
    w.write_bytes(b'PK\x03\x04 a made-up Word file ' + bytes(range(256)) * 20)
    r.write_bytes(b'Rar!\x1a\x07\x01\x00 a made-up archive ' + bytes(range(255, -1, -1)) * 9)
    j.write_bytes(b'\xff\xd8\xff\xe0 a made-up picture, with no extension in its name')
    t.write_bytes('ملاحظات مصنوعة للاختبار'.encode('utf-8'))
    e.write_bytes(b'')
    pg.set_input_files('#fl-pick', [str(x) for x in (a, w, r, j, t, e)])
    until(pg, "document.querySelectorAll('#fl-files li[data-file]').length === 5")
    ups = doc(pg, 'runs/' + SID)['source']['uploads']
    assert [(u['name'], u['kind'], u['size']) for u in ups] == [('dossier.pdf', 'pdf', a.stat().st_size), ('leaflet.docx', 'word', w.stat().st_size),
                                                               ('papers.rar', 'archive', r.stat().st_size), ('photo', 'image', j.stat().st_size), ('notes.txt', 'other', t.stat().st_size)]
    assert all(re.fullmatch(r'[0-9a-f]{32}', u['id']) and u['at'] for u in ups)
    msg = pg.inner_text('#next-files .msg')
    assert 'رُفع ٥ ملفات' in msg and '«empty.pdf» ملف فارغ' in msg
    held = pg.evaluate('window.__uploads')
    assert [(x['name'], x['type']) for x in held] == [('dossier.pdf', 'application/pdf'), ('part-001.pdf', 'application/pdf'), ('part-001.pdf', 'application/pdf'),
                                                      ('photo.jpg', 'image/jpeg'), ('part-001.pdf', 'application/pdf')]
    for u, f in ((ups[0], a), (ups[3], j)):                               # as it is: the file itself, and its SHA-256 for the session to check
        assert 'parts' not in u and u['sha256'] == hashlib.sha256(f.read_bytes()).hexdigest() and stored(pg, u['id']) == f.read_bytes()
    for u, f in ((ups[1], w), (ups[2], r), (ups[4], t)):                  # carried: a sound PDF of one page, the file's bytes untouched inside it
        raw, want = stored(pg, u['id']), f.read_bytes()
        (p,) = u['parts']
        assert 'sha256' not in u and p['asset'] == u['id'] and p['length'] == len(want) and p['sha256'] == hashlib.sha256(want).hexdigest()
        assert raw[p['offset']:p['offset'] + p['length']] == want
        with pikepdf.open(io.BytesIO(raw)) as pdf:
            assert len(pdf.pages) == 1 and not pdf.check_pdf_syntax() and pdf.attachments['part-001.bin'].get_file().read_bytes() == want
    text = pg.inner_text('#fl-files')
    assert 'ملفات رفعتَها من جهازك' in text and 'Word' in pg.inner_text('#fl-files li[data-file="%s"]' % ups[1]['id'])
    assert 'ملف مضغوط' in pg.inner_text('#fl-files li[data-file="%s"]' % ups[2]['id']) and 'صورة' in pg.inner_text('#fl-files li[data-file="%s"]' % ups[3]['id'])
    pg.set_input_files('#fl-pick', str(w))                                # the same file again is not uploaded twice
    pg.wait_for_selector('#next-files .msg:has-text("«leaflet.docx» مرفوع من قبل")')
    assert len(pg.evaluate('window.__uploads')) == 5 and rows(pg) == 5
    pg.click('#fl-files [data-unup="%s"]' % ups[1]['id'])
    until(pg, "document.querySelectorAll('#fl-files li[data-file]').length === 4")
    assert [u['name'] for u in doc(pg, 'runs/' + SID)['source']['uploads']] == ['dossier.pdf', 'papers.rar', 'photo', 'notes.txt']
    assert pg.evaluate('window.__deleted') == [ups[1]['id']]              # taken out of the page's store too


def test_a_large_file_goes_in_parts_and_a_stopped_upload_leaves_nothing(make):
    pg = make(seed=seeded(run_of('files', source=EMPTY)))
    at(pg, 'files')
    give = """(name) => { const n = 33 * 1048576 + 12345, b = new Uint8Array(n);
        for (let i = 0; i < n; i += 997) b[i] = (i / 997) & 255;
        b.set([0x25, 0x50, 0x44, 0x46, 0x2d], 0);                         // a PDF, over what the store takes in one piece
        window.__big = b;
        const dt = new DataTransfer(); dt.items.add(new File([b], name, { type: 'application/pdf' }));
        document.querySelector('#fl-drop').dispatchEvent(new DragEvent('drop', { dataTransfer: dt, bubbles: true, cancelable: true })); }"""
    pg.evaluate("() => { window.__gate = new Promise((r) => { window.__open = r; }); }")       # the store holds the first part until told
    pg.evaluate(give, 'big scan.pdf')
    pg.wait_for_selector('#fl-up-now')
    assert 'big scan.pdf' in pg.inner_text('#fl-up-now') and 'الجزء ١ من ٣' in pg.inner_text('#fl-up-now')
    assert pg.is_disabled('#fl-pick') and pg.is_disabled('#fl-list')      # one thing at a time
    pg.click('#fl-up-now [data-stop-up]')
    assert 'يتوقف بعد هذا الجزء' in pg.inner_text('#fl-up-now')
    pg.evaluate("() => { window.__gate = null; window.__open(); }")
    pg.wait_for_selector('#next-files .msg.bad')
    assert 'أُوقف رفع «big scan.pdf»' in pg.inner_text('#next-files .msg')
    assert doc(pg, 'runs/' + SID)['source']['uploads'] == [] and not pg.query_selector('#fl-up-now')
    assert pg.evaluate('window.__deleted.length') == 1 and pg.evaluate('window.__blobs.size') == 0        # the part that did arrive is taken out again
    pg.evaluate(give, 'big scan.pdf')                                     # and again, let through
    until(pg, "document.querySelectorAll('#fl-files li[data-file]').length === 1", timeout=40000)
    u = doc(pg, 'runs/' + SID)['source']['uploads'][0]
    assert u['kind'] == 'pdf' and u['size'] == 33 * 1048576 + 12345 and len(u['parts']) == 3 and u['id'] == u['parts'][0]['asset'] and 'sha256' not in u
    assert [p['length'] for p in u['parts']] == [16 * 1048576, 16 * 1048576, 1048576 + 12345]
    assert pg.evaluate("""async (parts) => { const hex = async (b) => [...new Uint8Array(await crypto.subtle.digest('SHA-256', b))].map((x) => x.toString(16).padStart(2, '0')).join('');
        const whole = new Uint8Array(window.__big.length); let at = 0, good = true;
        for (const p of parts) { const blob = window.__blobs.get(p.asset), cut = blob.subarray(p.offset, p.offset + p.length);
          good = good && blob.length <= 20 * 1048576 && cut.length === p.length && (await hex(cut)) === p.sha256 && String.fromCharCode(...blob.subarray(0, 8)) === '%PDF-1.7';
          whole.set(cut, at); at += cut.length; }
        return good && at === window.__big.length && (await hex(whole)) === (await hex(window.__big)); }""", u['parts'])
    assert 'رُفع على ٣ أجزاء' in pg.inner_text('#fl-files li[data-file]')
    last = stored(pg, u['parts'][2]['asset'])                             # a part is a sound PDF
    import pikepdf
    with pikepdf.open(io.BytesIO(last)) as pdf:
        assert len(pdf.pages) == 1 and not pdf.check_pdf_syntax() and len(pdf.attachments['part-003.bin'].get_file().read_bytes()) == 1048576 + 12345


def test_a_file_the_store_has_no_room_for_is_said_before_anything_is_uploaded(make, tmp_path):
    pg = make(seed=seeded(run_of('files', source=EMPTY)), init='window.__room = 60000;')
    at(pg, 'files')
    pg.wait_for_selector('#fl-usage')
    assert 'المتاح' in pg.inner_text('#fl-usage')
    small, big = made_pdf(tmp_path / 'label.pdf'), tmp_path / 'scan.pdf'
    big.write_bytes(b'%PDF-1.4 ' + b'x' * 80000)
    pg.set_input_files('#fl-pick', [str(big), str(small)])
    until(pg, "document.querySelectorAll('#fl-files li[data-file]').length === 1")
    msg = pg.inner_text('#next-files .msg')
    assert 'رُفع ملف واحد' in msg and '«scan.pdf»' in msg and 'لا تتسع له مساحة الصفحة' in msg
    assert [u['name'] for u in pg.evaluate('window.__uploads')] == ['label.pdf']
    pg.wait_for_selector('#fl-usage:has-text("المستعمل")')
    pg.evaluate('window.__full = true')                                   # the store refusing at the upload itself: said, and the files after it are not tried
    one, two = made_pdf(tmp_path / 'one.pdf'), made_pdf(tmp_path / 'two.pdf')
    pg.set_input_files('#fl-pick', [str(one), str(two)])
    pg.wait_for_selector('#next-files .msg.bad:has-text("امتلأت مساحة الصفحة")')
    assert len(pg.evaluate('window.__uploads')) == 1 and '«two.pdf»' not in pg.inner_text('#next-files .msg')
    assert [u['name'] for u in doc(pg, 'runs/' + SID)['source']['uploads']] == ['label.pdf']


def test_the_stores_passing_trouble_is_tried_once_more(make, tmp_path):
    pg = make(seed=seeded(run_of('files', source=EMPTY)), init="window.__upFail = ['store_unavailable', 'store_unavailable', 'store_unavailable'];")
    at(pg, 'files')
    a = made_pdf(tmp_path / 'label.pdf')
    pg.set_input_files('#fl-pick', str(a))                                # twice out of reach: said, nothing kept
    pg.wait_for_selector('#next-files .msg.bad:has-text("لا تستجيب مساحة الصفحة الآن")')
    assert doc(pg, 'runs/' + SID)['source']['uploads'] == []
    pg.set_input_files('#fl-pick', str(a))                                # once out of reach: tried again, and in
    until(pg, "document.querySelectorAll('#fl-files li[data-file]').length === 1")
    assert 'رُفع ملف واحد' in pg.inner_text('#next-files .msg')


def test_the_files_tab_says_what_a_view_cannot_do(make):
    pg = make(seed=seeded(run_of('files', source=EMPTY)), without=('mcp',))
    at(pg, 'files')
    assert pg.is_visible('#fl-drive-off') and pg.is_disabled('#fl-list') and pg.is_hidden('#fl-up-off') and pg.is_enabled('#fl-pick')
    pg = make(seed=seeded(run_of('files', source=EMPTY)), without=('assets',))
    at(pg, 'files')
    assert pg.is_visible('#fl-up-off') and pg.is_disabled('#fl-pick') and pg.is_hidden('#fl-drive-off') and pg.is_enabled('#fl-list')


READ_SRC = {'drives': [{'id': 'FOLDERmadeup01', 'kind': 'folder', 'name': 'Examplin papers', 'listed': '2026-12-01T08:00:00.000Z', 'total': 2, 'more': 0, 'native': []}],
            'files': [{'id': 'f1', 'name': 'Module 3.pdf', 'size': 2048000, 'path': None, 'from': 'FOLDERmadeup01', 'at': '2026-12-01T08:00:00.000Z'},
                      {'id': 'f3', 'name': 'licence.pdf', 'size': 900000, 'path': 'Module 1', 'from': 'FOLDERmadeup01', 'at': '2026-12-01T08:00:00.000Z'}],
            'uploads': [{'id': 'a' * 32, 'name': 'papers.rar', 'size': 4096, 'type': '', 'kind': 'archive', 'at': '2026-12-01T08:00:00.000Z',
                         'parts': [{'asset': 'a' * 32, 'offset': 600, 'length': 4096, 'sha256': '0' * 64}]},
                        {'id': 'b' * 32, 'name': 'old letter.doc', 'size': 2048, 'type': '', 'kind': 'word', 'at': '2026-12-01T08:00:00.000Z',
                         'parts': [{'asset': 'b' * 32, 'offset': 600, 'length': 2048, 'sha256': '1' * 64}]}]}


def test_the_reading_is_asked_for_in_the_files_tab_and_each_file_shows_its_result(make):
    """His words of 3/12: «اربط الرفع بالقراءة و اظهار النتايج لليوزر». The reading is asked for where the files are, and what it gave
    for each file shows beside it: read and how many pages, an archive opened and what was in it, not read and why."""
    pg = make(seed=seeded(run_of('files', source=READ_SRC)))
    at(pg, 'files')
    assert 'لديك ٤ ملفات' in pg.inner_text('#next-files')
    keep = pg.inner_text('#fl-keep')                                      # what the reading means for his files, said before he presses
    assert 'يقرأ eBOX هذه الملفات' in keep and 'الصفحة الخاصة بك' in keep and 'لا يُنشر منها شيء في مكان آخر' in keep
    assert not pg.query_selector('#fl-files .chip')                       # nothing was read yet
    pg.click('#next-files button[data-read]')
    pg.wait_for_selector('#next-files [data-working]')
    assert open_tab(pg) == 'files' and tabs(pg)[-1] == 's1'               # asked where the files are; the step's own tab is there too
    run = doc(pg, 'runs/' + SID)
    assert run['reached'] == 's1' and re.fullmatch(r'r[0-9a-z]+', run['asked']['1']['id']) and isinstance(run['asked']['1']['src'], str)
    assert all(run['asked'][str(k)] is None for k in range(2, 11))        # the steps after it are his to hand over, one by one
    assert len(sent(pg)) == 1 and sent(pg)[0]['text'] == f'نفّذ الخطوة 1 (القراءة) — الملف «Examplin» ({SID}).' and sent(pg)[0]['anchor']
    assert 'أُرسل الطلب' in pg.inner_text('#next-files [data-working]') and 'أُرسل إلى eBOX' in pg.inner_text('#next-files .msg')
    assert not pg.query_selector('#fl-keep') and not pg.query_selector('#next-files button[data-read]')
    assert pg.evaluate("[...document.querySelectorAll('#fl-files li[data-file]')].every((x) => x.dataset.state === 'reading')")
    assert pg.get_attribute('#tab-s1', 'data-st') == 'sent'
    rid = run['asked']['1']['id']
    seed = "(r) => window.__seed('runs/%s/steps/1', r)" % SID
    # eBOX's session brings the files: what arrived, and what is still to come
    pg.evaluate(seed, record(1, 'running', request=rid, headline='يُحضر eBOX ملفاتك: وصل ٢ من ٤.', said=['وصل: Module 3.pdf'], inputs=[
        {'id': 'f1', 'name': 'Module 3.pdf', 'state': 'fetched'}, {'id': 'f3', 'name': 'licence.pdf', 'state': 'waiting'},
        {'id': 'a' * 32, 'name': 'papers.rar', 'state': 'fetched'}, {'id': 'b' * 32, 'name': 'old letter.doc', 'state': 'waiting'}]))
    pg.wait_for_selector('#fl-files li[data-file="f1"][data-state="fetched"]')
    assert 'وصل إلى eBOX' in pg.inner_text('#fl-files li[data-file="f1"]') and 'ينتظر الإحضار' in pg.inner_text('#fl-files li[data-file="f3"]')
    assert 'يُحضر eBOX ملفاتك' in pg.inner_text('#next-files [data-working]')
    # read: every file with what the reading gave for it
    pg.evaluate(seed, record(1, request=rid, headline='قُرئت 47 صفحة من 4 ملفات.', alerts=[{'tone': 'bad', 'text': 'ملف واحد لم يُقرأ.'}], inputs=[
        {'id': 'f1', 'name': 'Module 3.pdf', 'state': 'read', 'pages': 40, 'from': 1, 'to': 40},
        {'id': 'f3', 'name': 'licence.pdf', 'state': 'read', 'pages': 2, 'from': 41, 'to': 42, 'note': 'صفحتان بلا نص: تُقرآن في الخطوة ٣.'},
        {'id': 'a' * 32, 'name': 'papers.rar', 'state': 'opened', 'pages': 5, 'inside': [
            {'name': 'coa.pdf', 'state': 'read', 'pages': 5}, {'name': 'macro.xlsm', 'state': 'unread', 'note': 'نوع لا يُقرأ.'}]},
        {'id': 'b' * 32, 'name': 'old letter.doc', 'state': 'unread', 'note': 'تعذّر تحويله إلى PDF.'}]))
    pg.wait_for_selector('#fl-files li[data-file="f1"][data-state="read"]')
    f1, f3 = pg.inner_text('#fl-files li[data-file="f1"]'), pg.inner_text('#fl-files li[data-file="f3"]')
    assert 'قُرئ: ٤٠ صفحة' in f1 and 'ص ١–٤٠' in f1 and 'قُرئ: صفحتان' in f3 and 'ص ٤١–٤٢' in f3 and 'تُقرآن في الخطوة ٣' in f3
    rar = pg.inner_text('#fl-files li[data-file="%s"]' % ('a' * 32))
    assert 'فُتح وقُرئ ما فيه' in rar and 'ما بداخله: ملفان، ٥ صفحات' in rar and 'coa.pdf — ٥ صفحات' in rar and 'macro.xlsm — لم يُقرأ: نوع لا يُقرأ.' in rar
    word = pg.inner_text('#fl-files li[data-file="%s"][data-state="unread"]' % ('b' * 32))
    assert 'لم يُقرأ' in word and 'تعذّر تحويله إلى PDF.' in word and pg.query_selector('#fl-files li[data-state="unread"] .fnote.bad-t')
    assert pg.inner_text('#fl-read') == 'قُرئت 47 صفحة من 4 ملفات.' and 'ملف واحد لم يُقرأ.' in pg.inner_text('#fl-alerts li.bad')
    assert 'نتيجة كل ملف أمامه' in pg.inner_text('#next-files') and not pg.query_selector('#next-files .msg')       # «أُرسل» says nothing once it has ended
    assert not pg.query_selector('#fl-changed')
    pg.click('#next-files button[data-goto]')
    at(pg, 's1')
    assert len(sent(pg)) == 1
    # a reading that failed: the fault where the files are, and the way to ask again
    pg.click('#tab-files')
    pg.evaluate(seed, record(1, 'failed', request=rid, fault='لم يصل ملف واحد إلى eBOX: licence.pdf.', inputs=[
        {'id': 'f1', 'name': 'Module 3.pdf', 'state': 'fetched'}, {'id': 'f3', 'name': 'licence.pdf', 'state': 'missing', 'note': 'أكبر من ١٠ ميجابايت والمجلد غير مشارك بالرابط.'}]))
    pg.wait_for_selector('#next-files [data-failed]')
    assert 'لم يصل ملف واحد إلى eBOX' in pg.inner_text('#next-files [data-failed]') and pg.inner_text('#next-files button[data-read]') == 'أعد المحاولة'
    miss = pg.inner_text('#fl-files li[data-file="f3"][data-state="missing"]')
    assert 'لم يصل إلى eBOX' in miss and 'غير مشارك بالرابط' in miss
    pg.click('#next-files button[data-read]')
    pg.wait_for_selector('#next-files [data-working]')
    assert len(sent(pg)) == 2 and sent(pg)[1]['text'] == f'أعد الخطوة 1 (القراءة) — الملف «Examplin» ({SID}).' and doc(pg, 'runs/' + SID)['asked']['1']['id'] != rid


def test_files_added_after_the_reading_show_as_new_and_the_reading_is_asked_again(make, tmp_path):
    """His words of 3/12: once «التالي» was pressed no file could be added. Files are added at any time; what the reading did not
    see is said, and the reading is asked again from here."""
    rec = record(1, inputs=[{'id': 'a' * 32, 'name': 'dossier.pdf', 'state': 'read', 'pages': 40, 'from': 1, 'to': 40}])
    pg = make(seed=seeded(run_of('s2', 1, 2), {1: rec, 2: record(2)}), hash='#files')
    at(pg, 'files')
    assert 'قُرئت ملفاتك: نتيجة كل ملف أمامه' in pg.inner_text('#next-files') and pg.inner_text('#next-files button') == 'إلى الخطوة ١ ←'
    assert not pg.query_selector('#fl-changed') and pg.is_enabled('#fl-pick') and pg.is_enabled('#fl-list')     # the way in stays open after the reading
    pg.set_input_files('#fl-pick', str(made_pdf(tmp_path / 'label.pdf')))
    pg.wait_for_selector('#fl-files li[data-state="new"]')
    assert 'جديد: لم يُقرأ بعد' in pg.inner_text('#fl-files li[data-state="new"]')
    assert 'أُضيف ملف واحد بعد القراءة' in pg.inner_text('#fl-changed')
    pg.click('#fl-files [data-unup="%s"]' % ('a' * 32))                   # and one the reading saw is taken away
    pg.wait_for_selector('#fl-changed:has-text("أُزيل ملف واحد")')
    assert sent(pg) == []
    pg.click('#next-files button[data-read="again"]')                     # the steps after it would be handed over again: asked once more
    confirm = pg.inner_text('#next-files')
    assert 'تُعاد القراءة من أولها بكل الملفات' in confirm and 'الخطوات التي بعدها' in confirm and sent(pg) == []
    pg.click('#next-files button[data-cancel]')
    pg.wait_for_selector('#fl-changed')
    pg.click('#next-files button[data-read="again"]')
    pg.click('#next-files button[data-sure]')
    pg.wait_for_selector('#next-files [data-working]')
    after = doc(pg, 'runs/' + SID)
    assert sent(pg)[0]['text'] == f'أعد الخطوة 1 (القراءة) — الملف «Examplin» ({SID}).' and after['asked']['1']['id'] != 'r-made-1' and after['asked']['2'] is None
    assert after['reached'] == 's1' and open_tab(pg) == 'files' and tabs(pg)[-1] == 's1'


def test_a_file_that_did_not_arrive_is_said_and_the_reading_is_asked_again(make, tmp_path):
    """A file that did not reach eBOX may be seen to outside the page (its sharing on Google Drive), so nothing in the list
    changes: the reading is done on what arrived, the reason stands beside the file, and the reading is asked again from here.
    The record of a very long dossier names its first files only: a file it does not name is not called new for that."""
    told = 'لم يصل إلى eBOX سليمًا ملفان من ملفاتك، وقُرئ ما وصل. السبب أمام كل ملف في تبويب «الملفات».'
    lost = record(1, headline='قُرئ ما استُلم: ملفان، 45 صفحة.', alerts=[{'tone': 'bad', 'text': told}], inputs=[
        {'id': 'f1', 'state': 'read', 'pages': 40, 'from': 1, 'to': 40},
        {'id': 'f3', 'state': 'missing', 'note': 'تعذّر إحضاره من Google Drive.'},
        {'id': 'a' * 32, 'state': 'opened', 'pages': 5, 'inside': [{'name': 'coa.pdf', 'state': 'read', 'pages': 5}]},
        {'id': 'b' * 32, 'state': 'bad', 'note': 'وصل غير مطابق لما رُفع.'}])
    pg = make(seed=seeded(run_of('s1', 1, source=READ_SRC), {1: lost}), hash='#files')
    at(pg, 'files')
    assert told in pg.inner_text('#fl-alerts li.bad')
    say = pg.inner_text('#fl-lost')
    assert 'عالج السبب المذكور أمام كل ملف لم يصل (٢)' in say and '«اقرأ الملفات من جديد»' in say and 'ولك أن تمضي بما قُرئ' in say
    assert [b.inner_text() for b in pg.query_selector_all('#next-files button')] == ['اقرأ الملفات من جديد', 'إلى الخطوة ١ ←']
    assert not pg.query_selector('#fl-changed') and not pg.query_selector('#fl-files li[data-state="new"]')
    miss = pg.inner_text('#fl-files li[data-file="f3"][data-state="missing"]')
    bad = pg.inner_text('#fl-files li[data-file="%s"][data-state="bad"]' % ('b' * 32))
    assert 'لم يصل إلى eBOX' in miss and 'تعذّر إحضاره من Google Drive.' in miss and 'وصل غير سليم' in bad and 'غير مطابق' in bad
    pg.click('#next-files button[data-read="again"]')
    assert 'تُعاد القراءة من أولها بكل الملفات' in pg.inner_text('#next-files') and sent(pg) == []
    pg.click('#next-files button[data-sure]')
    pg.wait_for_selector('#next-files [data-working]')
    assert sent(pg)[0]['text'] == f'أعد الخطوة 1 (القراءة) — الملف «Examplin» ({SID}).' and doc(pg, 'runs/' + SID)['asked']['1']['id'] != 'r-made-1'
    # a record that names the first file only (the others are counted): none of them is new, nor gone, for that
    short = record(1, inputs=[{'id': 'f1', 'state': 'read', 'pages': 40, 'from': 1, 'to': 40}], inputs_more=3)
    pg = make(seed=seeded(run_of('s1', 1, source=READ_SRC), {1: short}), hash='#files')
    at(pg, 'files')
    assert 'قُرئ: ٤٠ صفحة' in pg.inner_text('#fl-files li[data-file="f1"]')
    assert 'نتائج بقية الملفات (٣)' in pg.inner_text('#fl-files li[data-cut="3"]') and '«١ القراءة»' in pg.inner_text('#fl-files li[data-cut="3"]')
    assert not pg.query_selector('#fl-files li[data-state="new"]') and not pg.query_selector('#fl-changed') and not pg.query_selector('#fl-lost')
    assert pg.inner_text('#next-files button') == 'إلى الخطوة ١ ←'
    pg.set_input_files('#fl-pick', str(made_pdf(tmp_path / 'label.pdf')))     # one added now is new by its time
    pg.wait_for_selector('#fl-changed')
    assert len(pg.query_selector_all('#fl-files li[data-state="new"]')) == 1 and 'أُضيف ملف واحد بعد القراءة' in pg.inner_text('#fl-changed')


def test_a_dossier_begun_with_one_folder_shows_as_it_was_and_goes_on(make):
    """A dossier begun before several links were held keeps its one folder; nothing of it reads as changed until it does change."""
    old = {'drive': 'https://drive.google.com/drive/folders/FOLDERmadeup01', 'drive_id': 'FOLDERmadeup01', 'listed': '2026-12-01T08:00:00.000Z', 'total': 2, 'more': 0,
           'native': ['notes'], 'files': [{'id': 'f1', 'name': 'Module 3.pdf', 'size': 2048000, 'path': None}, {'id': 'f3', 'name': 'licence.pdf', 'size': 900000, 'path': 'Module 1'}],
           'uploads': [{'id': 'a' * 32, 'name': 'dossier.pdf', 'size': 2048, 'type': 'application/pdf'}]}
    run = run_of('s1', 1, source=old)
    run['asked']['1']['src'] = 'FOLDERmadeup01|2026-12-01T08:00:00.000Z|' + 'a' * 32         # what the reading was asked on, as it was written then
    pg = make(seed=seeded(run, {1: record(1)}), hash='#files')
    at(pg, 'files')
    assert pg.evaluate("document.querySelectorAll('#fl-files li.src').length") == 2 and rows(pg) == 3
    assert 'مجلد على Google Drive' in pg.inner_text('#fl-files li.src[data-src="FOLDERmadeup01"]') and 'مستندات Google (١)' in pg.inner_text('#fl-files')
    assert not pg.query_selector('#fl-changed') and 'قُرئت ملفاتك؛ تفاصيل القراءة' in pg.inner_text('#next-files')
    drive(pg)
    pg.click('#fl-files [data-redrive="FOLDERmadeup01"]')                 # listed anew: written in the form that holds several links
    pg.wait_for_selector('#fl-files li[data-state="new"]')
    src = doc(pg, 'runs/' + SID)['source']
    assert src['drive_id'] is None and (src['drives'][0]['id'], src['drives'][0]['name']) == ('FOLDERmadeup01', 'Examplin papers')
    assert {f['id']: f['from'] for f in src['files']} == {'f1': 'FOLDERmadeup01', 'f2': 'FOLDERmadeup01', 'f3': 'FOLDERmadeup01'}
    assert pg.get_attribute('#fl-files li[data-state="new"]', 'data-file') == 'f2' and pg.evaluate("document.querySelectorAll('#fl-files li[data-state=new]').length") == 1
    assert 'أُضيف ملف واحد بعد القراءة' in pg.inner_text('#fl-changed')
    # a reading asked on the files as they were, and nothing else changed since: not said to have changed
    run2 = run_of('s1', 1, source=old)
    run2['asked']['1']['src'] = 'another|folder|'
    pg2 = make(seed=seeded(run2, {1: record(1)}), hash='#files')
    at(pg2, 'files')
    pg2.wait_for_selector('#fl-changed:has-text("تغيّرت الملفات بعد القراءة")')


def test_nothing_is_written_before_the_store_has_answered(make):
    pg = make(seed=seeded(run_of('s2', 1, 2), {1: record(1), 2: record(2)}), init="window.__mute = ['runs'];", clock=True)
    assert tabs(pg) == ['track', 'product'] and pg.input_value('#f-name') == ''      # where the dossier stands is not known: nothing is opened on a guess
    assert 'جارٍ تحميل بيانات الملف' in pg.inner_text('#next-product') and pg.is_disabled('#next-product button[data-next]')
    pg.clock.fast_forward(11000)
    pg.wait_for_selector('#next-product p:has-text("تعذّر الوصول إلى بيانات الملف الآن")')
    assert pg.is_disabled('#next-product button[data-next]')
    fill_product(pg)
    pg.click('#save')                                                      # his sheet is still saved by its own button
    pg.wait_for_selector('#save-msg.ok')
    assert pg.is_disabled('#next-product button[data-next]')
    assert not [w for w in pg.evaluate('window.__writes') if w['path'].startswith('runs/')]
    assert doc(pg, 'runs/' + SID)['reached'] == 's2'                       # the dossier that was there is as it was


def test_a_sheet_changed_later_is_saved_and_the_dossier_stays_where_it_stands(make):
    pg = make(seed=seeded(run_of('s2', 1, 2), {1: record(1), 2: record(2)}), hash='#product')
    at(pg, 'product')
    assert 'التالي: بيانات الشركة.' in pg.inner_text('#next-product')
    pg.fill('#f-name', 'Examplin Forte')
    pg.wait_for_selector('#next-product p:has-text("يحفظ «التالي» تعديلاتك")')
    pg.click('#next-product button[data-next]')
    at(pg, 'company')
    run = doc(pg, 'runs/' + SID)
    assert doc(pg, 'sheets/' + SID)['name'] == 'Examplin Forte' and run['name'] == 'Examplin Forte'
    assert run['reached'] == 's2' and run['asked']['2']['id'] == 'r-made-2' and len(tabs(pg)) == 6
    assert sent(pg) == []
    pg.click('#next-company button[data-next]')                            # nothing changed in the company: it only goes on
    at(pg, 'files')
    assert doc(pg, 'runs/' + SID)['company'] == CID and doc(pg, 'runs/' + SID)['reached'] == 's2'


# ------------------------------------------------------------------ a step's tab
def test_a_double_press_asks_once(make):
    pg = make(seed=seeded(run_of('s1', 1), {1: record(1)}))
    at(pg, 's1')
    pg.evaluate("{ const b = document.querySelector('#next-step [data-hand=\"2\"]'); b.click(); b.click(); }")
    at(pg, 's2')
    pg.wait_for_timeout(200)
    assert len(sent(pg)) == 1
    assert len([w for w in pg.evaluate('window.__writes') if w['path'] == 'runs/' + SID and 'asked' in w['data']]) == 1


def test_a_step_shows_its_record_and_next_hands_over_with_his_remark(make):
    pg = make(seed=seeded(run_of('s1', 1), {1: record(1)}))
    at(pg, 's1')
    assert pg.get_attribute('#step-state', 'data-state') == 'done' and pg.inner_text('#step-state') == 'تمّت'
    assert pg.inner_text('#headline') == 'قُرئت 42 صفحة من 3 ملفات.'
    assert [x.inner_text().split('\n')[0] for x in pg.query_selector_all('#numbers .num')] == ['٣', '٤٢', '٥']
    assert pg.query_selector('#numbers .num.warn') and pg.inner_text('#alerts li.ok') == 'قُرئ كل ملف استُلم.'
    assert pg.inner_text('details.tbl[data-table="0"] tbody tr:first-child') .split('\t') == ['dossier.pdf', 'PDF', '40']
    assert 'راجع قائمة الملفات' in pg.inner_text('#look')
    assert pg.is_disabled('#look [data-remark]')
    assert pg.evaluate("getComputedStyle(document.querySelector('#remark')).direction") == 'rtl'     # its Arabic hint is laid out as Arabic
    pg.fill('#remark', 'page 3 is blank')
    assert pg.evaluate("getComputedStyle(document.querySelector('#remark')).direction") == 'ltr'     # what he types takes its own direction
    assert 'stick' in pg.get_attribute('#next-step', 'class')              # the bar that holds «التالي» stays in view
    pg.fill('#remark', 'ملف الملصق ينقصه الوجه الخلفي')
    pg.click('#next-step [data-hand="2"]')                                # the remark he typed and did not save goes with the handover
    at(pg, 's2')
    run = doc(pg, 'runs/' + SID)
    assert run['remarks'] == {'1': 'ملف الملصق ينقصه الوجه الخلفي'} and run['reached'] == 's2' and run['asked']['2']['id'] and run['asked']['3'] is None
    assert run['asked']['1']['id'] == 'r-made-1'                          # the step before keeps its request
    assert sent(pg)[-1]['text'] == f'نفّذ الخطوة 2 (المكرر) — الملف «Examplin» ({SID}).'
    assert pg.get_attribute('#step-state', 'data-state') == 'sent'
    pg.click('#tab-s1')
    assert 'سُلّمت هذه الخطوة إلى الخطوة ٢' in pg.inner_text('#next-step')
    assert pg.input_value('#remark') == 'ملف الملصق ينقصه الوجه الخلفي'
    pg.fill('#remark', 'ملف الملصق ينقصه الوجه الخلفي، والنشرة قديمة')
    pg.click('#look [data-remark]')
    until(pg, "document.querySelector('#next-step .msg') && document.querySelector('#next-step .msg').textContent.includes('حُفظت ملاحظتك')")
    assert doc(pg, 'runs/' + SID)['remarks']['1'].endswith('والنشرة قديمة')
    assert len(sent(pg)) == 1                                             # a remark alone asks nothing of eBOX


def test_a_record_of_an_older_request_is_not_shown(make):
    pg = make(seed=seeded(run_of('s1', 1), {1: record(1, request='r-older')}))
    at(pg, 's1')
    assert pg.get_attribute('#step-state', 'data-state') == 'sent'
    assert not pg.query_selector('#headline') and not pg.query_selector('#next-step button')
    pg.evaluate("(r) => window.__seed('runs/%s/steps/1', r)" % SID, record(1))          # eBOX writes the record of his request: the tab follows by itself
    pg.wait_for_selector('#headline')
    assert pg.get_attribute('#step-state', 'data-state') == 'done' and pg.is_enabled('#next-step [data-hand="2"]')


def test_a_running_step_says_what_the_program_said_and_a_failed_one_is_tried_again(make):
    pg = make(seed=seeded(run_of('s3', 1, 2, 3), {1: record(1), 2: record(2), 3: record(3, state='running', headline='يعمل الآن: الصفحة 12 من 40',
                                                                                        said=['الصفحة 11 من 40', 'الصفحة 12 من 40'])}))
    at(pg, 's3')
    assert pg.get_attribute('#step-state', 'data-state') == 'running' and pg.inner_text('#tab-s3 .mk') == '…'
    assert 'الصفحة 12 من 40' in pg.inner_text('[data-working]') and not pg.query_selector('#next-step button')
    pg.evaluate("(r) => window.__seed('runs/%s/steps/3', r)" % SID, record(3, state='failed', fault='تعذّرت قراءة الصفحات المصوّرة.', said=['خطأ في الصفحة 13'],
                                                                           headline='تعذّرت قراءة الصفحات المصوّرة.'))
    pg.wait_for_selector('[data-failed]')
    assert pg.inner_text('[data-failed] .alerts li') == 'تعذّرت قراءة الصفحات المصوّرة.' and pg.inner_text('#tab-s3 .mk') == '!'
    pg.click('#next-step [data-again="3"]')
    until(pg, "document.querySelector('#step-state').dataset.state === 'sent'")
    run = doc(pg, 'runs/' + SID)
    assert run['asked']['3']['id'] != 'r-made-3' and run['reached'] == 's3'
    assert sent(pg)[-1]['text'] == f'أعد الخطوة 3 (الصفحات المصوّرة) — الملف «Examplin» ({SID}).'


def test_a_running_step_shows_a_moving_bar_and_a_climbing_percentage(make):
    """His ask of 10/12: «نسبة اكتمال مهمة كلود ... اعمل بار باشارة متحركة و عداد نسبة». While eBOX works a step — reading, checking,
    deciding, building — a striped bar moves and a counter climbs; the number only goes forward and never reaches a full 100 while it
    works, and when the step ends the bar gives way to the result."""
    now = time.strftime('%Y-%m-%dT%H:%M:%S.000Z', time.gmtime())          # anchored at this moment, so the counter starts near zero and climbs
    pg = make(seed=seeded(run_of('s6', 1, 2, 3, 4, 5, 6), {n: record(n) for n in range(1, 6)} |
                          {6: record(6, state='running', request='r-made-6', started=now, said=[], headline='يفحص eBOX ملفك الآن.')}))
    snap = lambda: pg.evaluate("""() => { const t = document.getElementById('work-track'); if (!t) return null;
      const b = document.getElementById('work-bar'), p = document.getElementById('work-pct');
      return { now: +t.getAttribute('aria-valuenow'), width: b.style.width, pct: p.textContent, cls: t.className }; }""")
    at(pg, 's6')
    pg.wait_for_selector('[data-working] #work-track[role="progressbar"]')
    s0 = snap()
    assert 'bar' in s0['cls'] and 'go' in s0['cls'] and 0 <= s0['now'] <= 96   # a striped, moving bar, already short of a full 100
    assert s0['width'] == '%d%%' % s0['now']                              # the fill matches the counter
    assert s0['pct'].endswith('%') and s0['pct'][:-1].strip()             # the counter: a number then a per-cent sign
    until(pg, "(() => { const t = document.getElementById('work-track'); return t && +t.getAttribute('aria-valuenow') > %d; })()" % s0['now'])
    s1 = snap()
    assert s0['now'] < s1['now'] <= 96 and s1['width'] == '%d%%' % s1['now']   # it climbs on its own, never past the cap
    # the step ends: the result takes the bar's place, and the ticking stops by itself
    pg.evaluate("(r) => window.__seed('runs/%s/steps/6', r)" % SID, record(6))
    pg.wait_for_selector('#work-bar', state='detached')
    assert not pg.query_selector('#work-track') and pg.get_attribute('#step-state', 'data-state') == 'done'


def test_reading_again_takes_the_later_tabs_back(make):
    pg = make(seed=seeded(run_of('s3', 1, 2, 3), {1: record(1), 2: record(2), 3: record(3)}), hash='#s1')
    at(pg, 's1')
    assert tabs(pg)[-1] == 's3'
    pg.click('#next-step [data-again="1"]')
    assert 'تُعاد القراءة من أولها' in pg.inner_text('#next-step') and sent(pg) == []      # asked once more before anything is withdrawn
    pg.click('#next-step [data-cancel]')
    assert doc(pg, 'runs/' + SID)['asked']['1']['id'] == 'r-made-1'
    pg.click('#next-step [data-again="1"]')                               # asked, and he goes to another tab: the question does not wait
    pg.click('#tab-s2')                                                   # for him here, where a later tap would take the steps back
    at(pg, 's2')
    pg.click('#tab-s1')
    at(pg, 's1')
    assert 'تُعاد القراءة من أولها' not in pg.inner_text('#next-step') and not pg.query_selector('#next-step [data-sure]')
    assert pg.is_enabled('#next-step [data-goto="s2"]')
    pg.click('#next-step [data-again="1"]')
    pg.click('#next-step [data-sure]')
    until(pg, "document.querySelectorAll('#tabs button').length === 5")
    run = doc(pg, 'runs/' + SID)
    assert run['reached'] == 's1' and run['asked']['1']['id'] != 'r-made-1' and run['asked']['2'] is None and run['asked']['3'] is None
    assert tabs(pg) == ['track', 'product', 'company', 'files', 's1'] and pg.get_attribute('#step-state', 'data-state') == 'sent'
    assert sent(pg)[-1]['text'].startswith('أعد الخطوة 1 (القراءة)')


def test_a_request_that_cannot_reach_claude_is_kept_for_the_chat(make):
    pg = make(seed=seeded(run_of('s1', 1), {1: record(1)}), init="window.__canSend = 'no_session';")
    at(pg, 's1')
    assert 'لا يصل الطلب إلى eBOX من هذا العرض' in pg.inner_text('#next-step')
    pg.click('#next-step [data-hand="2"]')
    at(pg, 's2')
    assert doc(pg, 'runs/' + SID)['asked']['2']['id'] and sent(pg) == []
    assert 'حُفظ طلبك' in pg.inner_text('#next-step .msg') and '«كمل»' in pg.inner_text('#next-step .msg')


def test_a_request_he_did_not_allow_writes_nothing(make):
    pg = make(seed=seeded(run_of('s1', 1), {1: record(1)}), init="window.__sendFail = 'consent_required';")
    at(pg, 's1')
    pg.click('#next-step [data-hand="2"]')
    pg.wait_for_selector('#next-step .msg.bad')
    assert 'يلزم أن تسمح للصفحة' in pg.inner_text('#next-step .msg')
    assert doc(pg, 'runs/' + SID)['asked'].get('2') is None and open_tab(pg) == 's1' and tabs(pg)[-1] == 's1'
    pg.click('#next-step [data-hand="2"]')                                 # he allowed it and pressed again
    at(pg, 's2')
    assert len(sent(pg)) == 1 and doc(pg, 'runs/' + SID)['asked']['2']['id']


def test_a_write_that_fails_leaves_the_tab_where_it_was(make):
    pg = make(seed=seeded(run_of('s1', 1), {1: record(1)}))
    at(pg, 's1')
    pg.evaluate('window.__writeFail = true')
    pg.click('#next-step [data-hand="2"]')
    pg.wait_for_selector('#next-step .msg.bad')
    assert 'تعذّر حفظ الطلب' in pg.inner_text('#next-step .msg') and tabs(pg)[-1] == 's1'


def test_the_tree_and_long_tables_fold(make):
    tree = [{'name': 'm1', 'docs': [], 'folders': [{'name': 'eg', 'docs': [{'name': 'cover-letter', 'pages': 1}, {'name': 'application-form', 'pages': 4}], 'folders': []}]},
            {'name': 'm3', 'docs': [{'name': 'quality-overall', 'pages': 12}], 'folders': []}]
    rows = [[f'doc-{i}', str(i)] for i in range(120)]
    pg = make(seed=seeded(run_of('s5', 1, 2, 3, 4, 5), {5: record(5, tree=tree, tables=[{'title': 'المستندات', 'cols': ['المستند', 'الصفحات'], 'rows': rows, 'more': 30}])}))
    at(pg, 's5')
    assert 'ثلاثة' not in pg.inner_text('#tree summary') and '٣ مستندات' in pg.inner_text('#tree > summary')
    assert not pg.is_visible('#tree li.doc:has-text("application-form")')           # a folder inside a folder is closed until he opens it
    pg.click('#tree summary:has-text("eg")')
    assert pg.inner_text('#tree li.doc:has-text("application-form") span') == '٤ صفحات'
    t = pg.query_selector('details.tbl[data-table="0"]')
    assert t.get_attribute('open') is None and '١٥٠ سطرًا' in t.inner_text()            # 120 shown and 30 counted
    t.query_selector('summary').click()
    assert 'وسطور أخرى لم تُعرض هنا: ٣٠' in t.inner_text()
    pg.evaluate("(r) => window.__seed('runs/%s/steps/5', r)" % SID, record(5, tree=tree, headline='بُنيت المجلدات.',
                                                                           tables=[{'title': 'المستندات', 'cols': ['المستند', 'الصفحات'], 'rows': rows, 'more': 30}]))
    until(pg, "document.querySelector('#headline').textContent === 'بُنيت المجلدات.'")
    assert pg.query_selector('details.tbl[data-table="0"]').get_attribute('open') is not None      # what he opened stays open when the record is written again


def test_what_a_record_holds_is_shown_as_text(make):
    bad = '<img src=x onerror="window.__hit = 1"><script>window.__hit = 1</script>'
    pg = make(seed=seeded(run_of('s1', 1, name=bad), {1: record(1, headline=bad, alerts=[{'tone': 'warn', 'text': bad}], look=bad,
                                                                tables=[{'title': bad, 'cols': [bad], 'rows': [[bad]], 'more': 0, 'note': bad}],
                                                                numbers=[{'label': bad, 'value': bad}])}))
    at(pg, 's1')
    assert pg.inner_text('#headline') == bad and pg.inner_text('#alerts li') == bad
    assert pg.evaluate("document.querySelectorAll('#step-body img, #step-body script').length") == 0 and pg.evaluate('window.__hit') is None


# ------------------------------------------------------------------ step 7: the first assessment, his choices, the questions, his approval
def step7(**more):
    return record(7, state='needs', held='2026-12-02T10:00:00Z', headline='ينتظر مراجعتك.', assessment=ASSESSMENT, questions=QUESTIONS, tables=[],
                  numbers=[], alerts=[{'tone': 'ask', 'text': 'التقييم الأولي جاهز.'}], **more)


def test_a_table_reads_as_arabic_and_keeps_a_code_on_one_line(make):
    """A sentence that opens with a Latin term («Module 1 …») is still an Arabic sentence, read right to left; a section's number or a
    rule's id is not broken across lines; on a phone a sentence keeps a readable width and the table scrolls in its own box."""
    rows = [['3.2.S.1.1', 'Module 1 الواردة على نموذج الاتحاد الأوروبي، ونماذج العبوة بلا نص عربي.', '2.2 CTD introduction', 'ص 14'],
            ['EG-PF-E06', 'لا تذكر النشرة شروط التخزين.', 'بيانات المستحضر و Module 1', '—']]
    rec = record(6, tables=[{'title': 'الملاحظات على الملف', 'cols': ['البند', 'الملاحظة', 'المستند', 'أين'], 'rows': rows, 'more': 0}])
    pg = make(width=390, seed=seeded(run_of('s6', 1, 2, 3, 4, 5, 6), {**{n: record(n) for n in range(1, 6)}, 6: rec}))
    at(pg, 's6')
    cells = pg.evaluate("""[...document.querySelectorAll('details.tbl[data-table="0"] tbody td')].map((td) =>
        [td.className, td.firstChild.getAttribute('dir'), getComputedStyle(td.firstChild).direction, getComputedStyle(td).whiteSpace])""")
    assert cells[0] == ['nw', 'auto', 'ltr', 'nowrap']                      # a section's number: one line, its own direction
    assert cells[1][:3] == ['long', 'rtl', 'rtl']                           # opens with a Latin term, and is an Arabic sentence
    assert cells[2][:3] == ['mid', 'auto', 'ltr']                           # a document's English name keeps its direction
    assert cells[3][:3] == ['', 'rtl', 'rtl']
    assert [c[0] for c in cells[4:]] == ['nw', 'mid', 'mid', 'nw'] and cells[6][1] == 'rtl'
    box = pg.evaluate("""(() => { const b = document.querySelector('details.tbl[data-table="0"] .tscroll');
        return [b.scrollWidth > b.clientWidth, document.documentElement.scrollWidth <= window.innerWidth]; })()""")
    assert box == [True, True]                                              # the table scrolls in its own box; the page does not


def test_the_assessment_waits_for_his_answers_and_his_approval(make):
    done = {n: record(n) for n in range(1, 7)}
    pg = make(seed=seeded(run_of('s7', *range(1, 8)), {**done, 7: step7()}))
    at(pg, 's7')
    assert pg.get_attribute('#step-state', 'data-state') == 'needs' and pg.inner_text('#tab-s7 .mk') == '؟'
    assert [x.inner_text() for x in pg.query_selector_all('#assess dl.case dd')] == ['مصر (EG)', 'طلب تسجيل جديد']
    assert pg.inner_text('#assess [data-count=provide]').startswith('٣')
    give = pg.inner_text('#assess details[data-tri=provide]')
    assert give.index('شركتك (١)') < give.index('هيئة الدواء في بلد المنشأ (١)') < give.index('Example API Co. (١)')     # by who issues it
    assert pg.inner_text('#assess details[data-tri=provide] .part-h:has-text("Example API Co.") bdi') == 'Example API Co.'    # a Latin name keeps its dot in an Arabic line
    assert 'stick' not in pg.get_attribute('#next-step', 'class')          # nothing to press in the foot bar: it does not cover the list
    pg.click('#assess details[data-tri=exempt] > summary')
    assert 'الطلب تسجيل جديد.' in pg.inner_text('#assess details[data-tri=exempt]')
    assert pg.is_disabled('#go [data-go="7"]') and 'أجب عن الأسئلة كلها أولًا (الباقي: ٢)' in pg.inner_text('#go')
    # what the program proposed stands first and reads as chosen; a company item: he provides it, it is in the file, the program
    # writes it, or it does not apply; an authority's item is never written by the program
    picks = lambda slot: [b.inner_text() + ('*' if b.get_attribute('aria-pressed') == 'true' else '')      # noqa: E731
                          for b in pg.query_selector_all(f'[data-assess="{slot}"] [data-choice]')]
    assert picks('M1-02') == ['سأوفّره*', 'هو موجود في الملف', 'تستطيع إعداده', 'غير منطبق']
    assert picks('M1-05') == ['سأوفّره*', 'هو موجود في الملف', 'غير منطبق']
    assert not pg.is_visible('[data-assess="M1-01"]')                      # what the program writes is folded: he opens it to change it
    pg.click('#assess details[data-tri=make] > summary')
    assert picks('M1-01') == ['تستطيع إعداده*', 'هو موجود في الملف', 'سأوفّره', 'غير منطبق']
    assert not pg.query_selector('[data-assess="M3-P1"] [data-choice]')    # what is in the file is not his to choose
    pg.click('[data-assess="M1-02"] [data-choice=write]')
    pg.wait_for_selector('[data-mine="M1-02"]')
    assert doc(pg, 'runs/' + SID)['choices']['M1-02'] == dict(doc(pg, 'runs/' + SID)['choices']['M1-02'], slot='M1-02', choice='write', reason=None)
    pg.click('[data-assess="M1-05"] [data-choice=na]')                     # not applicable takes its reason
    pg.click('[data-assess="M1-05"] [data-choice-ok]')
    assert 'اكتب السبب أولًا' in pg.inner_text('[data-assess="M1-05"]') and 'M1-05' not in doc(pg, 'runs/' + SID)['choices']
    pg.fill('[data-assess="M1-05"] input.why-in', 'المستحضر محلي في بلد المنشأ')
    pg.click('[data-assess="M1-05"] [data-choice-ok]')
    pg.wait_for_selector('[data-mine="M1-05"]')
    api = 'M3.S@Examplinol|Example API Co. (IN)'                           # a slot with dots and spaces: a plain key in the run document, the slot inside it
    pg.click(f'[data-assess="{api}"] [data-choice=have]')
    pg.fill(f'[data-assess="{api}"] input.why-in', 'ملف المادة، ص 40')
    pg.click(f'[data-assess="{api}"] [data-choice-ok]')
    pg.wait_for_selector(f'[data-mine="{api}"]')
    ch = doc(pg, 'runs/' + SID)['choices']
    assert ch['M1-05']['choice'] == 'na' and ch['M1-05']['reason'] == 'المستحضر محلي في بلد المنشأ'
    key = [k for k, v in ch.items() if v['slot'] == api][0]
    assert re.fullmatch(r'[A-Za-z0-9_~-]+', key) and ch[key]['choice'] == 'have' and ch[key]['reason'] == 'ملف المادة، ص 40'
    # the questions: one tap each, or another value
    pg.click('[data-q="q1a2b3c4d"] [data-answer]:has-text("36 شهرًا")')
    pg.wait_for_selector('[data-chosen="q1a2b3c4d"]')
    assert 'الباقي: ١' in pg.inner_text('#go') and pg.is_disabled('#go [data-go="7"]')
    pg.fill('[data-q="q5e6f7a8b"] input.why-in', 'يُحفظ في الثلاجة')
    pg.click('[data-q="q5e6f7a8b"] [data-answer-other]')
    pg.wait_for_selector('[data-chosen="q5e6f7a8b"]')
    assert doc(pg, 'runs/' + SID)['answers'] == {'q1a2b3c4d': '36 شهرًا', 'q5e6f7a8b': 'يُحفظ في الثلاجة'}
    assert sent(pg) == []                                                  # his answers wait in the page until he approves
    pg.fill('#go input.why-in', 'الصنف يُسوَّق محليًا')
    pg.click('#go [data-go="7"]')
    until(pg, "document.querySelector('#step-state').dataset.state === 'running'")
    run = doc(pg, 'runs/' + SID)
    assert run['approved']['held'] == '2026-12-02T10:00:00Z' and run['approved']['note'] == 'الصنف يُسوَّق محليًا' and run['approved']['at']
    assert sent(pg)[-1]['text'] == f'اعتمدتُ التقييم الأولي — أكمل الخطوة 7 — الملف «Examplin» ({SID}).'
    assert 'اعتمدتَ التقييم، ويكمل eBOX الآن' in pg.inner_text('[data-working]')
    assert not pg.query_selector('#assess [data-choice]') and not pg.query_selector('#go')       # approved: his choices are locked
    assert pg.get_attribute('#assess', 'data-open') == 'false'
    # his answers went with his approval: the page does not say in the same breath that they have not reached eBOX
    assert not pg.query_selector('[data-send-answers]') and 'لم تصل إلى eBOX' not in pg.inner_text('#step-body')
    # eBOX took the approval up (the record no longer waits) and he changes an answer: that one is his to send
    taken = dict(step7(), state='running', questions=[dict(QUESTIONS[0], state='answered', answer='36 شهرًا'),
                                                      dict(QUESTIONS[1], state='answered', answer='يُحفظ في الثلاجة')])
    pg.evaluate("(r) => window.__seed('runs/%s/steps/7', r)" % SID, taken)
    until(pg, "document.querySelector('[data-working] b').textContent.includes('يعمل eBOX الآن')")
    assert not pg.query_selector('[data-send-answers]')
    pg.click('[data-q="q1a2b3c4d"] [data-answer]:has-text("24 شهرًا")')
    pg.wait_for_selector('[data-send-answers]')


def test_a_word_on_an_item_given_by_mistake_has_its_way_back(make):
    """A tap saves his word on an item at once. What the program proposed is therefore one of the choices, so the tap is undone
    by another; and a line opened for a reason, or for where the paper is, can be closed without saving anything."""
    done = {n: record(n) for n in range(1, 7)}
    pg = make(seed=seeded(run_of('s7', *range(1, 8)), {**done, 7: step7()}))
    at(pg, 's7')
    pressed = lambda slot: [b.get_attribute('data-choice') for b in pg.query_selector_all(f'[data-assess="{slot}"] [data-choice][aria-pressed=true]')]   # noqa: E731
    saved = lambda: doc(pg, 'runs/' + SID).get('choices') or {}             # noqa: E731
    pg.click('[data-assess="M1-02"] [data-choice=request]')               # what the program proposed, and nothing of his saved: nothing is written
    pg.wait_for_timeout(150)
    assert saved() == {} and not pg.query_selector('[data-mine="M1-02"]') and pressed('M1-02') == ['request']
    pg.click('[data-assess="M1-02"] [data-choice=write]')                 # the tap by mistake
    pg.wait_for_selector('[data-mine="M1-02"]')
    assert pg.inner_text('[data-mine="M1-02"]') == 'اخترتَ: يُعِدّه البرنامج' and pressed('M1-02') == ['write']
    pg.click('[data-assess="M1-02"] [data-choice=request]')               # and its way back: his word now says what the program had proposed
    until(pg, "document.querySelector('[data-mine=\"M1-02\"]').textContent === 'اخترتَ: توفّره أنت'")
    assert saved()['M1-02']['choice'] == 'request' and saved()['M1-02']['reason'] is None and pressed('M1-02') == ['request']
    pg.click('[data-assess="M1-05"] [data-choice=na]')                    # a line opened by mistake: closed, and nothing is saved
    pg.fill('[data-assess="M1-05"] input.why-in', 'سبب لم يكتمل')
    assert pressed('M1-05') == ['na']
    pg.click('[data-assess="M1-05"] [data-choice-cancel]')
    until(pg, "!document.querySelector('[data-assess=\"M1-05\"] input.why-in')")
    assert 'M1-05' not in saved() and pressed('M1-05') == ['request'] and not pg.query_selector('[data-mine="M1-05"]')
    pg.click('[data-assess="M1-05"] [data-choice=have]')                  # the line again: what he typed and dropped is not brought back
    assert pg.input_value('[data-assess="M1-05"] input.why-in') == ''
    pg.click('[data-assess="M1-05"] [data-choice=request]')               # what the program proposed closes the line too
    until(pg, "!document.querySelector('[data-assess=\"M1-05\"] input.why-in')")
    assert 'M1-05' not in saved() and sent(pg) == []
    # a word of his that stands in the record alone (the program holds it; this dossier's page document does not): what the
    # program proposed is still its way back, never a button that does nothing
    held = dict(ASSESSMENT, groups=[{'module': '1', 'items': [dict(ASSESSMENT['groups'][0]['items'][1], choice='na', reason='لا ممثل للشركة.')]}])
    pg = make(seed=seeded(run_of('s7', *range(1, 8)), {**done, 7: dict(step7(), assessment=held)}))
    at(pg, 's7')
    assert pg.inner_text('[data-mine="M1-02"]') == 'اخترتَ: غير منطبق — لا ممثل للشركة.' and pressed('M1-02') == ['na']
    pg.click('[data-assess="M1-02"] [data-choice=request]')
    until(pg, "document.querySelector('[data-mine=\"M1-02\"]').textContent === 'اخترتَ: توفّره أنت'")
    assert saved()['M1-02']['choice'] == 'request' and pressed('M1-02') == ['request']


def test_an_approval_of_an_older_assessment_does_not_pass_a_new_one(make):
    done = {n: record(n) for n in range(1, 7)}
    run = run_of('s7', *range(1, 8), approved={'held': '2026-12-01T00:00:00Z', 'at': '2026-12-01T00:05:00Z', 'note': None},
                 answers={'q1a2b3c4d': '24 شهرًا', 'q5e6f7a8b': 'أقل من 30°م'})
    pg = make(seed=seeded(run, {**done, 7: step7()}))
    at(pg, 's7')
    assert pg.get_attribute('#step-state', 'data-state') == 'needs' and pg.is_enabled('#go [data-go="7"]')


def test_answers_given_after_the_approval_are_sent_by_their_own_button(make):
    done = {n: record(n) for n in range(1, 7)}
    qs = [dict(QUESTIONS[0], state='applied', answer='24 شهرًا', note='كُتبت في النشرة'), dict(QUESTIONS[1])]
    rec = record(7, state='done', held='2026-12-02T10:00:00Z', assessment=dict(ASSESSMENT, state='done'), questions=qs, tables=[], numbers=[], alerts=[])
    pg = make(seed=seeded(run_of('s7', *range(1, 8), approved={'held': '2026-12-02T10:00:00Z', 'at': '2026-12-02T10:30:00Z', 'note': None},
                                 answers={'q1a2b3c4d': '24 شهرًا'}), {**done, 7: rec}))
    at(pg, 's7')
    assert 'طُبِّق: «24 شهرًا» — كُتبت في النشرة' in pg.inner_text('[data-q="q1a2b3c4d"]')
    assert not pg.query_selector('[data-send-answers]')
    pg.click('[data-q="q5e6f7a8b"] [data-answer]:has-text("أقل من 25°م")')
    pg.wait_for_selector('[data-send-answers]')
    pg.click('[data-send-answers]')
    until(pg, 'window.__sent.length === 1')
    assert sent(pg)[0]['text'].startswith('إجاباتي عن أسئلة الخطوة 7 (القرار) محفوظة في الصفحة')
    assert pg.is_enabled('#next-step [data-hand="8"]')


# ------------------------------------------------------------------ step 8: a choice only he makes
def test_step_8_waits_for_his_choice_and_goes_on_after_it(make):
    done = {n: record(n) for n in range(1, 8)}
    q = [{'id': 'q9a8b7c6d', 'item': 'خطاب التفويض', 'value': '', 'why': 'يكتب eBOX «خطاب التفويض» باختيارك.', 'state': 'open', 'answer': None,
          'options': [{'value': 'باسم المدير العام'}, {'value': 'باسم مدير التسجيل'}]}]
    rec = record(8, state='needs', held='2026-12-02T12:00:00Z', headline='ينتظر مراجعتك.', questions=q, alerts=[{'tone': 'ask', 'text': 'تتوقف كتابة بعض مستندات الشركة.'}])
    pg = make(seed=seeded(run_of('s8', *range(1, 9)), {**done, 8: rec}))
    at(pg, 's8')
    assert pg.is_disabled('#go [data-go="8"]')
    pg.click('[data-q="q9a8b7c6d"] [data-answer]:has-text("باسم مدير التسجيل")')
    pg.wait_for_selector('[data-chosen="q9a8b7c6d"]')
    pg.click('#go [data-go="8"]')
    until(pg, "document.querySelector('#step-state').dataset.state === 'running'")
    run = doc(pg, 'runs/' + SID)
    assert run['resumed']['8']['held'] == '2026-12-02T12:00:00Z' and run['answers'] == {'q9a8b7c6d': 'باسم مدير التسجيل'}
    assert sent(pg)[-1]['text'] == f'أرسلتُ إجاباتي — أكمل الخطوة 8 — الملف «Examplin» ({SID}).'
    assert 'وصلت إجاباتك، ويكمل eBOX الآن' in pg.inner_text('[data-working]')
    assert not pg.query_selector('[data-send-answers]')                    # they went with his go-ahead


# ------------------------------------------------------------------ step 10: the report, the package, a Word file out of its carrying PDF
def carried(raw, name):
    """A file inside a carrying PDF, as steps/driver.py `carry` makes it: where its own bytes are in it."""
    pdf = b'%PDF-1.4\n% made up carrier\n' + raw + b'\n%%EOF\n'
    asset = hashlib.md5(pdf).hexdigest()
    BLOBS[asset] = pdf
    return asset, {'filename': name, 'offset': pdf.index(raw), 'length': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def test_the_report_is_opened_and_the_word_file_and_the_package_are_saved(make):
    word = b'PK\x03\x04 a made-up Word report ' + bytes(range(256)) * 4
    w_asset, w_carry = carried(word, 'تقرير الملف.docx')
    zip_a, zip_b = b'PK\x03\x04 first half of a made-up package ' * 50, b' second half ' * 70
    a1, c1 = carried(zip_a, 'p1')
    a2, c2 = carried(zip_b, 'p2')
    whole = zip_a + zip_b
    pdf_asset = 'b' * 32
    rec = record(10, headline='اكتمل التقرير بالعربية، Word و PDF، ومعه حزمة التسليم.', tables=[], numbers=[], alerts=[],
                 files=[{'title': 'تقرير الملف (PDF)', 'asset': pdf_asset, 'group': 'reports'},
                        {'title': 'تقرير الملف (Word)', 'asset': w_asset, 'group': 'reports', 'carry': w_carry},
                        {'title': 'خطاب التقديم', 'note': 'مسودة تنتظر توقيعك', 'asset': 'c' * 32, 'group': 'written'},
                        {'title': 'التسلسل 0000', 'asset': 'd' * 32, 'group': 'outputs'}],
                 package={'verdict': 'ready_with_risks', 'why': 'ينقص بندان.', 'out_of_room': [],
                          'outputs': [{'key': 'ectd32', 'title': 'eCTD 3.2.2 — التسلسل 0000', 'note': 'للرفع على بوابة الهيئة', 'filename': 'examplin-0000-ectd32.zip',
                                       'bytes': len(whole), 'sha256': hashlib.sha256(whole).hexdigest(),
                                       'parts': [{'asset': a1, 'offset': c1['offset'], 'length': c1['length'], 'sha256': c1['sha256']},
                                                 {'asset': a2, 'offset': c2['offset'], 'length': c2['length'], 'sha256': c2['sha256']}]}]})
    done = {n: record(n) for n in range(1, 10)}
    pg = make(seed=seeded(run_of('s10', *range(1, 11)), {**done, 10: rec}))
    at(pg, 's10')
    assert len(tabs(pg)) == 15 and tabs(pg)[-1] == 'outputs' and 'اكتملت الخطوات العشر' in pg.inner_text('#next-step') and not pg.query_selector('#next-step button')
    assert 'جاهز مع مخاطر' in pg.inner_text('#package') and 'ينقص بندان' in pg.inner_text('#package')
    assert pg.get_attribute('#results [data-result="تقرير الملف (PDF)"] button', 'data-view') == pdf_asset    # read inside the page (below)
    assert not pg.query_selector('#results a[href*="_blob"]')               # nothing points to the store from outside the frame
    assert not pg.query_selector('#results [data-result="التسلسل 0000"]')    # the outputs are the package above
    pg.click(f'#results [data-carried="{w_asset}"]')
    until(pg, 'window.__saved.length === 1')
    assert pg.evaluate('window.__saved[0]') == {'filename': 'تقرير الملف.docx', 'size': len(word), 'sha256': hashlib.sha256(word).hexdigest(), 'type': 'application/octet-stream'}
    pg.click('#package [data-output=ectd32]')
    until(pg, 'window.__saved.length === 2')
    assert pg.evaluate('window.__saved[1]') == {'filename': 'examplin-0000-ectd32.zip', 'size': len(whole), 'sha256': hashlib.sha256(whole).hexdigest(), 'type': 'application/zip'}
    assert 'حُفظ «examplin-0000-ectd32.zip»' in pg.inner_text('#package')
    # a part that did not arrive whole is never handed to him
    BLOBS[a2] = BLOBS[a2].replace(b'second', b'sEcond')
    pg.click('#package [data-output=ectd32]')
    pg.wait_for_selector('#package li .msg.bad')
    assert 'لم يصل سليمًا' in pg.inner_text('#package li .msg') and pg.evaluate('window.__saved.length') == 2
    pg.evaluate("window.__saveFail = 'declined'")
    pg.click(f'#results [data-carried="{w_asset}"]')
    until(pg, "[...document.querySelectorAll('#results .msg')].some((m) => m.textContent === 'لم يُحفظ.')")


def test_a_package_the_store_had_no_room_for_says_so(make):
    """His vaccine's of 7/12: a package none of whose outputs had room in the page's store — the tab says which, to ask eBOX
    for them, and offers nothing to download."""
    late = ['ملف CTD للتقديم (ctd.zip)', 'تسلسل eCTD 3.2.2', 'تسلسل eCTD 4.0']
    rec = record(10, headline='اكتمل التقرير بالعربية، Word و PDF، ومعه حزمة التسليم.', tables=[], numbers=[], alerts=[],
                 files=[{'title': 'تقرير الملف (PDF)', 'asset': 'b' * 32, 'group': 'reports'}],
                 package={'verdict': 'ready', 'why': '', 'outputs': [], 'out_of_room': late})
    done = {n: record(n) for n in range(1, 10)}
    pg = make(seed=seeded(run_of('s10', *range(1, 11)), {**done, 10: rec}))
    at(pg, 's10')
    box = pg.inner_text('#package')
    assert 'حزمة التقديم' in box and 'الملف جاهز للتقديم.' in box and 'نزّل' not in box and 'التنزيل غير متاح' not in box
    assert pg.inner_text('#package [data-late]') == 'لم تتسع مساحة الصفحة لـ: ' + '، '.join(late) + '؛ اطلبها من eBOX في المحادثة.'
    assert not pg.query_selector('#package ul') and not pg.query_selector('#package [data-output]')
    assert pg.query_selector('#results [data-result="تقرير الملف (PDF)"]')


def test_the_outputs_tab_gathers_the_dossier_s_deliverables_in_one_place(make):
    """«المخرجات» — his words of 7/12, «عايز المخرجات يبقى ليها مكان أنزلها منه على حالها وكل ما نكمل تتحدث»: a standing tab, after the
    review, that gathers this dossier's deliverables — the submission package and the result files — in one place, reusing step 10's own
    boxes under their own element ids, and following the latest build. It is reached by its own address and downloads the way step 10 does."""
    word = b'PK\x03\x04 a made-up Word report ' + bytes(range(256)) * 4
    w_asset, w_carry = carried(word, 'تقرير الملف.docx')
    zip_a, zip_b = b'PK\x03\x04 first half of a made-up package ' * 50, b' second half ' * 70
    a1, c1 = carried(zip_a, 'p1')
    a2, c2 = carried(zip_b, 'p2')
    whole = zip_a + zip_b
    rec = record(10, headline='اكتمل التقرير بالعربية، Word و PDF، ومعه حزمة التسليم.', tables=[], numbers=[], alerts=[],
                 files=[{'title': 'تقرير الملف (PDF)', 'asset': 'b' * 32, 'group': 'reports'},
                        {'title': 'تقرير الملف (Word)', 'asset': w_asset, 'group': 'reports', 'carry': w_carry}],
                 package={'verdict': 'ready_with_risks', 'why': 'ينقص بندان.', 'out_of_room': [],
                          'outputs': [{'key': 'ectd32', 'title': 'eCTD 3.2.2 — التسلسل 0000', 'note': 'للرفع على بوابة الهيئة', 'filename': 'examplin-0000-ectd32.zip',
                                       'bytes': len(whole), 'sha256': hashlib.sha256(whole).hexdigest(),
                                       'parts': [{'asset': a1, 'offset': c1['offset'], 'length': c1['length'], 'sha256': c1['sha256']},
                                                 {'asset': a2, 'offset': c2['offset'], 'length': c2['length'], 'sha256': c2['sha256']}]}]})
    done = {n: record(n) for n in range(1, 10)}
    pg = make(seed=seeded(run_of('s10', *range(1, 11)), {**done, 10: rec}), hash='#outputs')
    at(pg, 'outputs')
    assert tabs(pg)[-1] == 'outputs' and pg.inner_text('#tab-outputs') == 'المخرجات' and pg.evaluate('location.hash') == '#outputs'
    assert 'كل مخرجات هذا الملف في مكان واحد' in pg.inner_text('#out-body')
    # step 10's package and results, each under its own id so neither clashes with step 10's own
    assert 'جاهز مع مخاطر' in pg.inner_text('#out-package') and 'ينقص بندان' in pg.inner_text('#out-package')
    assert pg.query_selector('#out-results [data-result="تقرير الملف (PDF)"]')
    assert not pg.query_selector('#out-body #package') and not pg.query_selector('#out-body #results')
    # a download from here uses the very machinery of step 10
    pg.click('#out-package [data-output=ectd32]')
    until(pg, 'window.__saved.length === 1')
    assert pg.evaluate('window.__saved[0]') == {'filename': 'examplin-0000-ectd32.zip', 'size': len(whole), 'sha256': hashlib.sha256(whole).hexdigest(), 'type': 'application/zip'}
    assert 'حُفظ «examplin-0000-ectd32.zip»' in pg.inner_text('#out-package')


def test_the_outputs_tab_is_not_there_until_the_package_is_built(make):
    """No «المخرجات» tab before step 10 has produced outputs: a done step 10 that holds neither files nor a package shows no tab, and the
    address #outputs falls back to the furthest step reached."""
    done = {n: record(n) for n in range(1, 11)}            # step 10's default record: a headline and tables, but no files and no package
    pg = make(seed=seeded(run_of('s10', *range(1, 11)), done), hash='#outputs')
    at(pg, 's10')
    assert 'outputs' not in tabs(pg) and len(tabs(pg)) == 14


# a package of about 100 MB comes from the store in parts of 19 MB. On his computer it said «يُجمع الملف» and nothing more («لا يحدث أي شيء»)
def big_package():
    """A made-up package of three parts of 1 MiB each, so the page shows how much has come; each part in its carrying PDF in the store."""
    chunks = [hashlib.sha256(bytes([i])).digest() * 32768 for i in range(3)]
    parts = []
    for i, c in enumerate(chunks):
        a, carry = carried(c, 'p%d' % (i + 1))
        parts.append({'asset': a, 'offset': carry['offset'], 'length': carry['length'], 'sha256': carry['sha256']})
    whole = b''.join(chunks)
    return [x['asset'] for x in parts], whole, {'verdict': 'ready', 'why': '', 'out_of_room': [], 'outputs': [
        {'key': 'ectd32', 'title': 'eCTD 3.2.2 — التسلسل 0000', 'filename': 'examplin-0000-ectd32.zip', 'bytes': len(whole),
         'sha256': hashlib.sha256(whole).hexdigest(), 'parts': parts}]}


def package_page(make, pkg):
    rec = record(10, tables=[], numbers=[], alerts=[], files=[], package=pkg)
    pg = make(seed=seeded(run_of('s10', *range(1, 11)), {**{n: record(n) for n in range(1, 10)}, 10: rec}), clock=True)
    at(pg, 's10')
    return pg


def held(pg, n):
    """Wait until the store has been asked n times for what it holds unanswered."""
    end = time.time() + 8
    while len(HELD) < n:
        assert time.time() < end, 'held %d of %d' % (len(HELD), n)
        pg.wait_for_timeout(40)


PKG_MSG = "document.querySelector('#package li .msg').textContent"


def test_a_big_package_shows_how_much_has_come_and_asks_again_for_a_part_that_stopped(make):
    assets, whole, pkg = big_package()
    ANSWER[assets[1]] = ['hold', 503]                                     # the second part stops coming in, then the store is busy once
    pg = package_page(make, pkg)
    pg.click('#package [data-output=ectd32]')
    held(pg, 1)
    until(pg, f"{PKG_MSG} === 'يُجمع الملف: ٦٦٪ (٢ من ٣ ميجابايت)…'")      # the first and third came while the second waited: three at once
    assert sorted(SEEN) == sorted(assets) and pg.is_disabled('#package [data-output=ectd32]')
    pg.clock.fast_forward(61000)                                          # a minute without a byte: that part is asked for again, by itself
    until(pg, f"{PKG_MSG} === 'يُجمع الملف: ٦٦٪ (٢ من ٣ ميجابايت)، وأُعيد طلب جزء تأخّر وصوله (المحاولة ٢ من ٣)…'")
    pg.clock.fast_forward(2500)
    until(pg, f"{PKG_MSG}.includes('(المحاولة ٣ من ٣)')")                  # the busy answer is tried again too
    pg.clock.fast_forward(4500)
    until(pg, 'window.__saved.length === 1')
    assert pg.evaluate('window.__saved[0]') == {'filename': 'examplin-0000-ectd32.zip', 'size': len(whole), 'sha256': hashlib.sha256(whole).hexdigest(),
                                                'type': 'application/zip'}
    assert [SEEN.count(a) for a in assets] == [1, 3, 1]                    # only the part that stopped was asked for again
    until(pg, "document.querySelector('#package li .msg.ok') !== null")
    assert pg.inner_text('#package li .msg') == 'حُفظ «examplin-0000-ectd32.zip».' and not pg.is_disabled('#package [data-output=ectd32]')


def test_a_package_that_stops_coming_in_is_not_waited_on_for_ever(make):
    assets, whole, pkg = big_package()
    ANSWER[assets[1]] = ['hold'] * 3
    pg = package_page(make, pkg)
    pg.click('#package [data-output=ectd32]')
    for t in (1, 2, 3):
        held(pg, t)
        pg.clock.fast_forward(61000)
        if t < 3:
            until(pg, f"{PKG_MSG}.includes('(المحاولة {'٢٣'[t - 1]} من ٣)')")
            pg.clock.fast_forward(2000 * t + 500)
    pg.wait_for_selector('#package li .msg.bad')
    assert pg.inner_text('#package li .msg') == ('توقّف وصول الملف من مخزن الصفحة عند ٦٦٪: تحقّق من اتصالك بالإنترنت، ثم أعد المحاولة؛ '
                                                 'وإن تكرّر فأخبر eBOX بهذه الرسالة.')
    assert pg.evaluate('window.__saved.length') == 0 and not pg.is_disabled('#package [data-output=ectd32]')
    # a part the store refuses stops the others with it, and its reason stays
    SEEN.clear()
    ANSWER[assets[0]], ANSWER[assets[2]] = ['hold'], [403]
    pg.click('#package [data-output=ectd32]')
    pg.wait_for_selector('#package li .msg.bad')
    refused = 'رفض مخزن الصفحة طلب جزء من الملف: أعد تحميل الصفحة ثم أعد المحاولة؛ وإن تكرّر فأخبر eBOX بهذه الرسالة.'
    assert pg.inner_text('#package li .msg') == refused
    pg.clock.fast_forward(70000)
    pg.wait_for_timeout(200)
    assert SEEN.count(assets[0]) == 1 and pg.inner_text('#package li .msg') == refused
    # pressed again once the store answers: it comes whole
    pg.click('#package [data-output=ectd32]')
    until(pg, 'window.__saved.length === 1')
    assert pg.evaluate('window.__saved[0].sha256') == hashlib.sha256(whole).hexdigest()


def test_without_the_downloads_the_page_says_where_to_save_from(make):
    asset, carry = carried(b'PK made-up word', 'report.docx')
    rec = record(10, files=[{'title': 'تقرير الملف (Word)', 'asset': asset, 'group': 'reports', 'carry': carry}], tables=[], package=None)
    pg = make(seed=seeded(run_of('s10', *range(1, 11)), {**{n: record(n) for n in range(1, 10)}, 10: rec}), without=('downloads',))
    at(pg, 's10')
    assert not pg.query_selector('#results [data-carried]') and 'تنزيل ملفات Word غير متاح في هذا العرض' in pg.inner_text('#results')


def made_pages(n):
    """A made-up PDF of n A4 pages, each with large dark lines, so a drawn page shows ink."""
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    for p in range(n):
        c.setFont('Helvetica-Bold', 40)
        for i in range(8):
            c.drawString(60, 760 - 80 * i, 'Made-up page %d' % (p + 1))
        c.showPage()
    c.save()
    return buf.getvalue()


INK = """([n, root]) => { const c = document.querySelector(root + ' .pv-p[data-page="' + n + '"] canvas'); if (!c || !c.width) return 0;
  const px = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let ink = 0;
  for (let i = 0; i < px.length; i += 4) if (px[i + 3] > 0 && px[i] < 100) ink++; return ink; }"""


def drawn(pg, n, timeout=8000, root='dialog.pv'):
    """Page n of the open PDF is drawn: its canvas shows ink — in the viewer's dialog, or where `root` says (the review's own)."""
    end = time.time() + timeout / 1000
    while pg.evaluate(INK, [n, root]) < 500:
        assert time.time() < end, 'page %d never drawn' % n
        pg.wait_for_timeout(40)


def step10_with(files):
    rec = record(10, files=files, tables=[], package=None)
    return seeded(run_of('s10', *range(1, 11)), {**{n: record(n) for n in range(1, 10)}, 10: rec})


def test_a_pdf_result_is_read_inside_the_page_and_a_copy_of_it_is_saved(make):
    """His words of 6/12, «رافض يفتحه من هناك»: «فتح» was a link to the page's store, opened in a new tab outside the frame, where the
    store does not answer. The page now reads the file itself and draws it, each page as it comes into view, let go once far from it."""
    pdf = made_pages(12)
    asset = hashlib.md5(pdf).hexdigest()
    BLOBS[asset] = pdf
    pg = make(seed=step10_with([{'title': 'تقرير الملف (CTD)', 'note': 'PDF · ما فُعل في كل مستند', 'asset': asset, 'group': 'reports'}]))
    at(pg, 's10')
    assert not pg.query_selector('#results a[href*="_blob"]')
    pg.click(f'#results [data-view="{asset}"]')
    pg.wait_for_selector('dialog.pv[open]')
    assert pg.evaluate("document.querySelector('dialog.pv').matches(':modal') && document.body.classList.contains('pv-on')")
    drawn(pg, 1)
    assert pg.inner_text('dialog.pv .pv-n') == '١٢ صفحة' and pg.inner_text('dialog.pv .pv-h b') == 'تقرير الملف (CTD)'
    assert not pg.query_selector('dialog.pv .pv-p[data-page="12"] canvas')          # a page far from view is not drawn
    pg.evaluate("document.querySelector('dialog.pv .pv-pages').scrollTop = 1e9")
    drawn(pg, 12)
    until(pg, """!document.querySelector('dialog.pv .pv-p[data-page="1"] canvas')""")    # and the first, now far from view, is let go
    pg.click('dialog.pv [data-keep]')
    until(pg, 'window.__saved.length === 1')
    assert pg.evaluate('window.__saved[0]') == {'filename': 'تقرير الملف (CTD).pdf', 'size': len(pdf), 'sha256': hashlib.sha256(pdf).hexdigest(),
                                                'type': 'application/pdf'}
    assert 'حُفظ «تقرير الملف (CTD).pdf»' in pg.inner_text('dialog.pv')
    pg.keyboard.press('Escape')                                                    # Esc closes it, and he is back on «فتح»
    until(pg, "!document.querySelector('dialog.pv')")
    assert pg.evaluate("document.activeElement.dataset.view") == asset and not pg.evaluate("document.body.classList.contains('pv-on')")
    pg.click(f'#results [data-view="{asset}"]')
    drawn(pg, 1)
    pg.click('dialog.pv [data-shut]')
    until(pg, "!document.querySelector('dialog.pv')")
    assert {h for h, _ in CDN['served']} == {'cdnjs'}


def test_the_viewer_fits_a_phone_and_offers_no_copy_where_nothing_can_be_saved(make):
    pdf = made_pages(2)
    asset = hashlib.md5(pdf).hexdigest()
    BLOBS[asset] = pdf
    pg = make(width=390, without=('downloads',), seed=step10_with([{'title': 'نموذج الملف', 'asset': asset, 'group': 'reports'}]))
    at(pg, 's10')
    pg.click(f'#results [data-view="{asset}"]')
    drawn(pg, 1)
    assert not pg.query_selector('dialog.pv [data-keep]') and pg.inner_text('dialog.pv .pv-n') == 'صفحتان'
    assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth && document.querySelector('dialog.pv').getBoundingClientRect().width <= innerWidth")
    assert pg.evaluate("document.querySelector('dialog.pv canvas').getBoundingClientRect().width") <= 390 - 32 + 1


def test_the_viewer_comes_from_the_second_host_and_says_what_stopped_it(make):
    pdf = made_pages(1)
    asset, other, gone = hashlib.md5(pdf).hexdigest(), 'e' * 32, 'f' * 32
    BLOBS[asset], BLOBS[other] = pdf, b'PK\x03\x04 a made-up archive, not a PDF'
    seed = step10_with([{'title': 'تقرير الملف', 'asset': asset, 'group': 'reports'}, {'title': 'ليس PDF', 'asset': other, 'group': 'reports'},
                        {'title': 'لم يصل', 'asset': gone, 'group': 'reports'}])
    CDN['down'].add('cdnjs')                                   # the first host does not answer: the same build comes from the second
    pg = make(seed=seed)
    at(pg, 's10')
    pg.click(f'#results [data-view="{asset}"]')
    drawn(pg, 1)
    assert {h for h, _ in CDN['served']} == {'jsdelivr'}
    pg.click('dialog.pv [data-shut]')
    pg.click(f'#results [data-view="{other}"]')                # a file that is not a PDF is said, and not offered as one
    pg.wait_for_selector('dialog.pv .msg.bad')
    assert pg.inner_text('dialog.pv .msg.bad') == 'تعذّر عرض هذا الملف في الصفحة.' and pg.is_disabled('dialog.pv [data-keep]')
    pg.click('dialog.pv [data-shut]')
    pg.click(f'#results [data-view="{gone}"]')                 # nor is a file the store does not have
    pg.wait_for_selector('dialog.pv .msg.bad')
    assert pg.inner_text('dialog.pv .msg.bad') == 'لم يصل الملف من مخزن الصفحة: أعد المحاولة بعد لحظة.'
    pg.click('dialog.pv [data-shut]')
    CDN['down'].add('jsdelivr')                                # neither host answers: said, and the file can still be saved
    other_pg = make(seed=seed)
    at(other_pg, 's10')
    other_pg.click(f'#results [data-view="{asset}"]')
    other_pg.wait_for_selector('dialog.pv .msg.bad')
    assert 'تعذّر تحميل عارض الملفات' in other_pg.inner_text('dialog.pv .msg.bad')
    other_pg.click('dialog.pv [data-keep]')
    until(other_pg, 'window.__saved.length === 1')
    assert other_pg.evaluate('window.__saved[0].sha256') == hashlib.sha256(pdf).hexdigest()


# ------------------------------------------------------------------ ١١ «مراجعة الملف واستكماله»: the dossier opened for his review
PART = 1000                                                              # the made-up package's parts: each document runs across two or more


def ctd_copy(part_most=PART):
    """A made-up CTD copy — three documents in a zip, two deflated and one stored — cut into parts of `part_most` bytes, each inside a
    carrying PDF as the worker's `package` makes them (desk/worker.py pdf_part), in the page's store; and where each document's bytes
    are in the zip, as steps/driver.py `room` reads them from it."""
    import sys
    import zipfile
    for d in ('desk', 'steps'):
        if str(APP / d) not in sys.path:
            sys.path.insert(0, str(APP / d))
    import driver
    import worker
    docs = {'Examplin/m1/eg/1.1.9 SmPC (English).pdf': (made_pages(3), zipfile.ZIP_DEFLATED),
            'Examplin/m3/32p/3.2.P.1 Description and composition.pdf': (made_pages(2), zipfile.ZIP_STORED),
            'Examplin/m3/32s/3.2.S.1 General information.pdf': (made_pages(5), zipfile.ZIP_DEFLATED)}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('Examplin/00-navigator.html', '<p>made up</p>')
        for name, (pdf, how) in docs.items():
            z.writestr(name, pdf, compress_type=how)
    raw = buf.getvalue()
    path = Path(__import__('tempfile').mkdtemp()) / 'ctd.zip'
    path.write_bytes(raw)
    places = driver.zip_places(path)
    parts = []
    for i in range(0, len(raw), part_most):
        chunk = raw[i:i + part_most]
        pdf, at_ = worker.pdf_part(chunk, f'ctd.zip.part{len(parts) + 1:02d}', 'eBOX - ctd.zip')
        asset = hashlib.md5(pdf).hexdigest()
        BLOBS[asset] = pdf
        parts.append({'asset': asset, 'offset': at_, 'length': len(chunk), 'sha256': hashlib.sha256(chunk).hexdigest()})
    out = {'key': 'ctd_zip', 'title': 'ملف CTD للتقديم (ctd.zip)', 'note': 'CTD One Submission كما تستلمه الهيئة اليوم', 'filename': 'ctd.zip',
           'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(), 'parts': parts}
    files = {name: [Path(name).stem] + places[name] for name in docs}
    return out, files, {name: pdf for name, (pdf, _) in docs.items()}


def room_record(out, files, of10='r-made-10'):
    smpc, p1, s1 = (files[n] for n in sorted(files, key=lambda n: ('m1' not in n, '32p' not in n)))
    item = lambda s, c, t, st, **more: dict({'s': s, 'c': c, 't': t, 'st': st, 'lv': 'R'}, **more)        # noqa: E731
    return {'key': 'room', 'at': '2026-12-06T10:00:00Z', 'of10': of10, 'ended10': '2026-12-06T09:59:00Z',
            'zip': {'key': 'ctd_zip', 'name': 'ctd.zip', 'sha256': out['sha256'], 'bytes': out['bytes']},
            'counts': {'missing': 3, 'issue': 1, 'present': 2, 'optional': 1, 'auto': 1, 'waived': 1}, 'na': 4,
            'loose': [['خطاب التغطية', 'من الملف الوارد (ص 1)']],
            'modules': [
                {'m': '1', 'groups': [{'g': 'MODULE 1 — Administrative (NP.CAPP.065 v5, 01/11/2025)', 'items': [
                    item('M1-01', '1.1.1', 'نموذج الطلب + التعهد', 'missing', by='شركتك', a='يكتبه البرنامج', ch=['request', None], k='company'),
                    item('M1-03', '1.1.3', 'إيصالات الرسوم', 'missing', by='هيئة الدواء المصرية', a='إيصال من الإدارة المالية بهيئة الدواء المصرية.', k='authority'),
                    item('M1-09', '1.1.9', 'النشرة المقترحة عربي وإنجليزي Word + المرجع', 'issue', i='مهمة: نماذج العبوة بلا نص عربي.', ni=3,
                         o=['من الملف الوارد (ص 46)'], f=[smpc]),
                    item('M1-17', '1.1.16', 'تقرير التقييم غير المحجوب', 'optional', lv='O', by='جهات أخرى', a='من السلطة المرجعية.', k='other'),
                    item('M1-44', '1.0 (eCTD)', 'جدول التتبع', 'auto')]}]},
                {'m': '3', 'groups': [
                    {'g': 'MODULE 3 — Quality · 3.2.S (per API and per API manufacturer) — required for all dossier types', 'items': [
                        item('S-01@Examplinol (IN)|Example API Co.', '3.2.S.1.1', 'المعلومات العامة', 'present', u='Examplinol (IN)', o=['من الملف الوارد (ص 60)'], f=[s1])]},
                    {'g': 'MODULE 3 — 3.2.P Drug product (one m32p for all FPP manufacturers)', 'items': [
                        item('P-01', '3.2.P.1', 'وصف المستحضر وتركيبه', 'present', f=[p1]),
                        item('P-05', '3.2.P.5', 'ضبط المستحضر النهائي', 'missing', by='شركتك', a='من الشركة المصنِّعة.', k='company')]}]},
                {'m': '5', 'groups': [{'g': 'MODULE 5 — Clinical (generics: partial)', 'items': [
                    item('M5-04', '5.3.5', 'تقارير الدراسات السريرية', 'waived', a='لا دراسة سريرية لمستحضر مثيل.', ch=['na', 'لا دراسة سريرية لمستحضر مثيل.'], k='company')]}]}]}


def room_page(make, room, out, width=1280, hash='', without=(), **run):
    rec = record(10, tables=[], numbers=[], alerts=[], files=[], package={'verdict': 'not_ready', 'why': 'ينقص ثلاثة بنود.', 'out_of_room': [], 'outputs': [out]})
    return make(width=width, hash=hash, without=without, seed=seeded(run_of('s10', *range(1, 11), **run), {**{n: record(n) for n in range(1, 10)}, 10: rec, 'room': room}))


def shown_items(pg):
    return pg.evaluate("[...document.querySelectorAll('#room-tree .room-it')].filter((x) => !x.closest('[hidden]')).map((x) => x.dataset.slot)")


def test_after_the_ten_steps_the_dossier_opens_for_his_review_as_a_tree(make):
    """His words of 6/12: «بعد الخطوة العاشرة تفتح الملف بكل الكنترول المتاح لمساعدة اليوزر في المراجعة واضافة الناقص». Once step 10
    is done and eBOX has made the record of the review, a tab after it holds the dossier's items under their modules: the state of
    each, who issues what is missing, his word, its first problem; what he looks for is shown by a press or a word typed, the rest is
    hidden, nothing is drawn again. The tab is not there for a record of an earlier run."""
    out, files, _ = ctd_copy()
    old = room_page(make, room_record(out, files, of10='r-made-old'), out)              # a record of an earlier request for step 10
    at(old, 's10')
    assert 'room' not in tabs(old) and not old.query_selector('#next-step button')
    pg = room_page(make, room_record(out, files), out)
    at(pg, 's10')
    assert 'room' in tabs(pg) and tabs(pg)[-1] == 'outputs' and pg.inner_text('#tab-room') == '١١ مراجعة الملف واستكماله'
    assert 'وتُراجَع بنود الملف وتُستكمل في «مراجعة الملف واستكماله»' in pg.inner_text('#next-step')
    pg.click('#next-step [data-goto="room"]')
    at(pg, 'room')
    assert pg.evaluate('location.hash') == '#room' and pg.inner_text('#room-h') == 'مراجعة الملف واستكماله'
    assert pg.inner_text('#room-state') == 'بنود مطلوبة ناقصة: ٣'
    assert pg.evaluate("[...document.querySelectorAll('#room-counts [data-count]')].map((x) => x.dataset.count + ':' + x.querySelector('b').textContent)") == \
        ['missing:٣', 'issue:١', 'present:٢', 'optional:١', 'auto:١', 'waived:١']
    notes = pg.inner_text('#room-notes')
    assert 'لا يطلبها جدول الهيئة لهذه الحالة ولا مستند لها في الملف: ٤' in notes and 'حزمة التقديم' not in notes   # this run's package: documents open
    mods = pg.evaluate("[...document.querySelectorAll('#room-tree .room-mod > summary')].map((x) => x.textContent)")
    assert mods == ['Module 1 — المعلومات الإدارية ومعلومات المستحضر٥ بنود · ناقص ٢ · عليه ملاحظات ١',
                    'Module 3 — الجودة٣ بنود · ناقص ١', 'Module 5 — تقارير الدراسات السريرية' + 'بند واحد']
    assert not pg.evaluate("[...document.querySelectorAll('#room-tree .room-mod')].some((x) => x.open)")      # closed: the whole first, at a glance
    assert pg.evaluate("[...document.querySelectorAll('.room-mod[data-module=\"3\"] .room-grp > summary .gname')].map((x) => x.textContent)") == \
        ['3.2.S — المادة الفعالة', '3.2.P — المستحضر النهائي']
    pg.click('.room-mod[data-module="1"] > summary')
    m109 = pg.inner_text('.room-it[data-slot="M1-09"]')
    assert 'عليه ملاحظات' in m109 and 'ملاحظة مهمة: نماذج العبوة بلا نص عربي. — ومعها ملاحظتان أخريان' in m109 and 'مصدره: من الملف الوارد (ص 46)' in m109
    m101 = pg.inner_text('.room-it[data-slot="M1-01"]')
    assert 'يُصدره: شركتك' in m101 and 'يُستكمل: يكتبه البرنامج' in m101 and 'اختيارك: نطلبه' in m101
    # «الناقص»: the missing items only, their modules opened; the module with none is hidden
    pg.click('[data-show="missing"]')
    assert sorted(shown_items(pg)) == ['M1-01', 'M1-03', 'P-05'] and pg.is_hidden('.room-mod[data-module="5"]')
    assert pg.evaluate("document.querySelector('.room-mod[data-module=\"3\"]').open") and pg.is_hidden('.room-mod[data-module="3"] .room-grp[data-group="0"]')
    assert pg.inner_text('#room-shown') == 'المعروض: ٣ من ٩ بنود.'
    pg.click('[data-show="waived"]')
    assert shown_items(pg) == ['M5-04'] and 'سببك: لا دراسة سريرية لمستحضر مثيل.' in pg.inner_text('.room-it[data-slot="M5-04"]')
    assert 'غير منطبق بقرارك' in pg.inner_text('.room-it[data-slot="M5-04"]') and 'اختيارك في التقييم الأولي' not in pg.inner_text('.room-it[data-slot="M5-04"]')
    # a word typed: a number, or a name as it is written whatever its hamza or its last letter
    pg.click('[data-show="all"]')
    pg.fill('#room-q', '3.2.P')
    until(pg, "document.querySelector('#room-shown').textContent === 'المعروض: ٢ من ٩ بنود.'")
    assert sorted(shown_items(pg)) == ['P-01', 'P-05']
    pg.fill('#room-q', 'النشره المقترحه')
    until(pg, "document.querySelector('#room-shown').textContent === 'المعروض: ١ من ٩ بنود.'")
    assert shown_items(pg) == ['M1-09'] and pg.evaluate("document.activeElement.id") == 'room-q'
    pg.fill('#room-q', 'لا شيء يطابق هذا')
    until(pg, "document.querySelector('#room-shown').textContent === 'لا بند يطابق ما اخترتَه.'")
    pg.fill('#room-q', '')
    until(pg, "document.querySelector('#room-shown').textContent === ''")
    assert 'مستندات في الملف لا يضمها بند' in pg.inner_text('#room-loose summary')
    pg.click('[data-show="missing"]')
    pg.click('#tab-s10')                                                    # the tab and what he chose in it stay as he left them
    pg.click('#tab-room')
    assert pg.get_attribute('[data-show="missing"]', 'aria-pressed') == 'true' and sorted(shown_items(pg)) == ['M1-01', 'M1-03', 'P-05']
    clean(pg)


def test_a_document_of_the_dossier_is_shown_beside_the_list_from_the_package_the_page_keeps(make):
    """Each document of the CTD copy is shown beside the list, page by page (his words of 6/12: «عايزها تعرض المستند»): only the parts
    of the package that hold it are read, as far as it goes, and it is checked (its size and CRC-32, as the zip gives them) before it
    shows — deflated or stored, across two parts or in one. A part that does not come whole is said, and nothing wrong is shown; nor
    does a document show from another run's package: the item says why."""
    out, files, pdfs = ctd_copy()
    room = room_record(out, files)
    pg = room_page(make, room, out, hash='#room')
    at(pg, 'room')                                                          # the address names the tab: it opens there once its record is in
    assert 'اضغط «اعرضه» أمام أي بند في القائمة' in pg.inner_text('#room-front')    # beside the list from the first, waiting for an item
    pg.click('.room-mod[data-module="1"] > summary')
    smpc = 'Examplin/m1/eg/1.1.9 SmPC (English).pdf'
    f = files[smpc]
    need = [p['asset'] for i, p in enumerate(out['parts']) if i * PART < f[1] + f[2] and (i + 1) * PART > f[1]]
    assert len(need) >= 2                                                   # this document runs across parts
    SEEN.clear()
    pg.click('.room-it[data-slot="M1-09"] [data-doc]')
    drawn(pg, 1, root='#room-front')
    assert pg.inner_text('#room-front .pv-n') == '٣ صفحات' and pg.inner_text('#room-front .pv-h b') == '1.1.9 SmPC (English)'
    assert SEEN == need and not pg.query_selector('dialog.pv')               # those parts only, each once; in the page, not over it
    pg.click('#room-front [data-keep="room:keep"]')
    until(pg, 'window.__saved.length === 1')
    assert pg.evaluate('window.__saved[0]') == {'filename': '1.1.9 SmPC (English).pdf', 'size': len(pdfs[smpc]), 'sha256': hashlib.sha256(pdfs[smpc]).hexdigest(),
                                                'type': 'application/pdf'}
    pg.click('.room-mod[data-module="3"] > summary')
    for slot, pages in (('P-01', 'صفحتان'), ('S-01@Examplinol (IN)|Example API Co.', '٥ صفحات')):        # stored; deflated
        pg.click(f'.room-it[data-slot="{slot}"] [data-doc]')
        until(pg, "(document.querySelector('#room-front .pv-n') || {}).textContent === '%s'" % pages)
        drawn(pg, 1, root='#room-front')
    # a part spoiled in the store: said, and no page of it shown (a page of its own: what an earlier page read is not read again)
    s1 = files['Examplin/m3/32s/3.2.S.1 General information.pdf']
    i = (s1[1] + s1[2] // 2) // PART
    p = out['parts'][i]
    spoiled = bytearray(BLOBS[p['asset']])
    spoiled[p['offset'] + (s1[1] + s1[2] // 2) % PART] ^= 0xFF
    BLOBS[p['asset']] = bytes(spoiled)
    other = room_page(make, room, out, hash='#room')
    at(other, 'room')
    other.click('.room-mod[data-module="3"] > summary')
    other.click('.room-it[data-slot="S-01@Examplinol (IN)|Example API Co."] [data-doc]')
    other.wait_for_selector('#room-front .msg.bad')
    assert other.inner_text('#room-front .msg.bad') == 'لم يصل هذا المستند من حزمة التقديم سليمًا: أعد المحاولة؛ وإن تكرّر فأخبر eBOX بهذه الرسالة.'
    assert not other.query_selector('#room-front canvas') and other.is_disabled('#room-front [data-keep="room:keep"]')
    # another run's package in the page: the documents are named and do not show, and the record says why — beside the item too
    note = 'نسخة CTD في الصفحة من تشغيل سابق: تُفتح مستنداتها بعد أن تُرفع حزمة هذا التشغيل.'
    third = room_page(make, dict(room, zip=dict(room['zip'], sha256='0' * 64), zip_note=note), out, hash='#room')
    at(third, 'room')
    assert 'نسخة CTD في الصفحة من تشغيل سابق' in third.inner_text('#room-notes') and not third.query_selector('[data-doc]')
    third.click('.room-mod[data-module="1"] > summary')
    assert '1.1.9 SmPC (English)' in third.inner_text('.room-it[data-slot="M1-09"]')
    third.click('.room-it[data-slot="M1-09"] .room-acts [data-room-at]')
    assert third.inner_text('#room-front [data-why]') == '«1.1.9 SmPC (English)»: ' + note and not third.query_selector('#room-front .room-pv')
    # no room in the store for the CTD copy (a vaccine's, his word of 7/12): the documents open from the package's eCTD 3.2.2 sequence,
    # and the record says so; a record that reads the sequence while the page holds no sequence opens nothing
    spoiled[p['offset'] + (s1[1] + s1[2] // 2) % PART] ^= 0xFF                 # the part whole again
    BLOBS[p['asset']] = bytes(spoiled)
    seq_note = 'لم تتسع الصفحة لنسخة CTD، فتُفتح مستنداتها من تسلسل eCTD 3.2.2 بنصّها؛ وما ليس فيه بنصّه لا يُفتح هنا.'
    by_seq = dict(room, zip=dict(room['zip'], key='zip', name='0000.zip'), zip_note=seq_note)
    fourth = room_page(make, by_seq, dict(out, key='zip', title='تسلسل eCTD 3.2.2', filename='0000.zip'), hash='#room')
    at(fourth, 'room')
    assert seq_note in fourth.inner_text('#room-notes')
    fourth.click('.room-mod[data-module="3"] > summary')
    for slot, pages in (('P-01', 'صفحتان'), ('S-01@Examplinol (IN)|Example API Co.', '٥ صفحات')):
        fourth.click(f'.room-it[data-slot="{slot}"] [data-doc]')
        until(fourth, "(document.querySelector('#room-front .pv-n') || {}).textContent === '%s'" % pages)
        drawn(fourth, 1, root='#room-front')
    fifth = room_page(make, by_seq, out, hash='#room')
    at(fifth, 'room')
    assert seq_note in fifth.inner_text('#room-notes') and not fifth.query_selector('[data-doc]')


def test_a_document_comes_by_its_own_bytes_is_kept_and_the_next_is_made_ready(make):
    """His words of 6/12: «ليه عرض المستند بياخذ وقت كبير و التحميل بياخد وقت كبير». A document was had by reading its parts of the
    package from each part's start as far as it goes — up to 19 MB for one document. Where the store answers a request for some bytes
    of a file, only the document's own bytes are asked for; a document had is kept (shown again with nothing asked of the store), and
    while he reads one the first document of the next item that has one is made ready. What comes by itself and is not the document
    (other bytes than were asked for, or spoiled ones) is never shown: the parts are then read as before, and the document shows."""
    out, files, pdfs = ctd_copy()
    room = room_record(out, files)
    smpc, s1, p1 = ('Examplin/m1/eg/1.1.9 SmPC (English).pdf', 'Examplin/m3/32s/3.2.S.1 General information.pdf',
                    'Examplin/m3/32p/3.2.P.1 Description and composition.pdf')
    S01 = 'S-01@Examplinol (IN)|Example API Co.'

    def spans(name):                                                    # each part's bytes that hold the document, as the store is asked
        f, got = files[name], []
        for i, p in enumerate(out['parts']):
            lo, hi = max(f[1], i * PART), min(f[1] + f[2], (i + 1) * PART)
            if lo < hi:
                got.append((p['asset'], f"bytes={p['offset'] + lo - i * PART}-{p['offset'] + hi - i * PART - 1}"))
        return got

    def asked(want):                                                    # waited for through the browser: a request of the page is answered
        end = time.time() + 8                                           # only while the test calls it (a plain sleep answers none, and the
        while not set(want) <= set(ASKED):                              # page's next request then never comes)
            assert time.time() < end, ASKED
            pg.wait_for_timeout(40)

    def shown(pg, slot, pages):
        pg.click(f'.room-it[data-slot="{slot}"] [data-doc]')
        until(pg, "(document.querySelector('#room-front .pv-n') || {}).textContent === '%s'" % pages)
        drawn(pg, 1, root='#room-front')

    def saved(pg, name):                                                # the copy he saves is the document itself
        n = pg.evaluate('window.__saved.length')
        pg.click('#room-front [data-keep="room:keep"]')
        until(pg, 'window.__saved.length === %d' % (n + 1))
        assert pg.evaluate('window.__saved[%d].sha256' % n) == hashlib.sha256(pdfs[name]).hexdigest()

    STORE['ranges'] = True
    pg = room_page(make, room, out, hash='#room')
    at(pg, 'room')
    pg.click('.room-mod[data-module="1"] > summary')
    ASKED.clear()
    shown(pg, 'M1-09', '٣ صفحات')
    asked(spans(s1))
    assert len(spans(smpc)) >= 2 and ASKED == spans(smpc) + spans(s1)     # its own bytes, part by part; then the next item's document
    saved(pg, smpc)
    pg.click('.room-mod[data-module="3"] > summary')
    shown(pg, S01, '٥ صفحات')                                            # made ready while he read the one before: nothing asked for it
    asked(spans(p1))
    assert ASKED == spans(smpc) + spans(s1) + spans(p1)
    saved(pg, s1)
    n = len(ASKED)
    shown(pg, 'M1-09', '٣ صفحات')                                        # kept: shown again with nothing asked of the store
    shown(pg, 'P-01', 'صفحتان')
    pg.wait_for_timeout(300)
    assert len(ASKED) == n
    saved(pg, p1)
    # what comes by itself and is not the document: the parts read as before, and the document shows
    for how in ('other', 'spoiled'):
        STORE['ranges'] = how
        other = room_page(make, room, out, hash='#room')
        at(other, 'room')
        other.click('.room-mod[data-module="3"] > summary')
        ASKED.clear()
        shown(other, S01, '٥ صفحات')
        whole = [(a, None) for a, _ in spans(s1)]
        want = spans(s1)[:1] + whole if how == 'other' else spans(s1) + whole    # 'other': the store is not asked so again this visit
        assert ASKED[:len(want)] == want and (how == 'spoiled' or len(ASKED) == len(want)), (how, ASKED)
        saved(other, s1)


def test_what_was_done_with_an_items_notes_is_said_as_done_apart_from_its_problems(make):
    """His order of 7/12 (the review shows the real notes): in front of him, an item's notes dealt with are listed under «ما عولج
    من ملاحظاته», each with what was done, apart from its problems, and those past what the record holds are counted; in the list,
    its row counts them."""
    out, files, _ = ctd_copy()
    room = room_record(out, files)
    m109 = next(i for m in room['modules'] for g in m['groups'] for i in g['items'] if i['s'] == 'M1-09')
    m109.pop('ii', None)
    m109.update(ni=1, i='مهمة: نماذج العبوة بلا نص عربي.', ok=['لا يذكر الملخص درجة حرارة الحفظ. — صحّحها البرنامج في نسخته'], okm=2)
    pg = room_page(make, room, out, hash='#room')
    at(pg, 'room')
    pg.click('.room-mod[data-module="1"] > summary')
    row = '#room-tree .room-it[data-slot="M1-09"]'
    assert 'عولج من ملاحظاته: ٣' in pg.inner_text(row)
    pg.click(row + ' .room-acts [data-room-at]')
    until(pg, "!!document.querySelector('#room-front .room-ok')")
    assert pg.inner_text('#room-front .room-ok b') == 'ما عولج من ملاحظاته (٣)'
    assert pg.evaluate("[...document.querySelectorAll('#room-front .room-ok li')].map((x) => x.textContent)") == [
        'لا يذكر الملخص درجة حرارة الحفظ. — صحّحها البرنامج في نسخته']
    assert pg.inner_text('#room-front .room-ok .s') == 'ومعها ملاحظتان أخريان في التقرير.'
    assert pg.evaluate("[...document.querySelectorAll('#room-front .room-probs:not(.room-ok) li')].map((x) => x.textContent)") == [
        'مهمة: نماذج العبوة بلا نص عربي.']


def test_the_item_in_front_of_him_has_all_its_problems_what_he_does_in_it_and_the_items_before_and_after_it(make):
    """His words of 6/12: «الشجرة اللي في الاخر ضعيفة جدا عايزها تعرض المستند و تديني كنترول ازيد جدا عليها … الصفحة ديه اهم صفحة».
    On a wide screen the list and the item he chose stand side by side: its state, all its problems (the most serious first), what he
    does in it (its controls move there from its row), its documents one at a time, page by page; «السابق» and «التالي» go through
    the items the list shows, in its order, opening their module. His word saved draws the pane again without bringing the document
    again; leaving the tab lets the document go, and coming back shows it again."""
    out, files, _ = ctd_copy()
    room = room_record(out, files)
    m109 = next(i for m in room['modules'] for g in m['groups'] for i in g['items'] if i['s'] == 'M1-09')
    m109['ii'] = ['مهمة: نماذج العبوة بلا نص عربي.', 'مهمة: لا يذكر الملخص درجة حرارة الحفظ.', 'شكلية: رقم الإصدار غير مكتوب.']
    m109['f'] = [m109['f'][0], files['Examplin/m3/32p/3.2.P.1 Description and composition.pdf']]
    pg = room_page(make, room, out, hash='#room')
    at(pg, 'room')
    pg.click('.room-mod[data-module="1"] > summary')
    row = '#room-tree .room-it[data-slot="M1-09"]'
    assert pg.query_selector(row + ' [data-room-note]')                     # before he chooses it, its controls are in its row
    pg.click(row + ' .room-acts [data-room-at]')
    drawn(pg, 1, root='#room-front')
    assert pg.evaluate('document.activeElement.id') == 'room-front-h' and pg.inner_text('#room-front-h') == '1.1.9 النشرة المقترحة عربي وإنجليزي Word + المرجع'
    probs = pg.evaluate("[...document.querySelectorAll('#room-front .room-probs li')].map((x) => [x.textContent, x.className])")
    assert probs == [['مهمة: نماذج العبوة بلا نص عربي.', 'bad-t'], ['مهمة: لا يذكر الملخص درجة حرارة الحفظ.', 'bad-t'], ['شكلية: رقم الإصدار غير مكتوب.', '']]
    assert 'ملاحظاته (٣)' in pg.inner_text('#room-front .room-probs') and pg.inner_text('#room-pos') == 'البند ٣ من ٩'
    assert pg.get_attribute(row, 'aria-current') == 'true' and not pg.query_selector(row + ' [data-room-note]')
    assert pg.query_selector('#room-front [data-room-note="M1-09"]') and pg.is_disabled('#room-front [data-step="next"]') is False
    assert 'معروض في اللوحة المجاورة' in pg.inner_text(row) and pg.is_hidden('#room-front [data-room-back]')     # a wide screen: both in sight
    box = lambda s: pg.evaluate("(s) => { const r = document.querySelector(s).getBoundingClientRect(); return [r.left, r.right]; }", s)   # noqa: E731
    assert box('#room-front')[1] <= box('#room-tree')[0] + 1                # side by side: the list at the start (right), the item beside it
    # its two documents, one at a time
    pg.click('#room-front .room-doc [data-room-doc="1"]')
    until(pg, "(document.querySelector('#room-front .pv-n') || {}).textContent === 'صفحتان'")
    drawn(pg, 1, root='#room-front')
    assert pg.get_attribute('#room-front .room-doc [data-room-doc="1"]', 'aria-pressed') == 'true'
    assert pg.evaluate("document.activeElement.dataset.keep") == 'room:doc:1'        # his place kept across the pane drawn again
    # his note saved in front of him: the pane is drawn again, the document stays as it is — nothing is brought again
    pg.evaluate("document.querySelector('#room-front .room-pv').__kept = 1")
    SEEN.clear()
    pg.click('#room-front [data-room-note="M1-09"]')
    pg.fill('#room-front textarea', 'النص العربي في الملحق الثاني.')
    pg.click('#room-front [data-room-note-ok="M1-09"]')
    until(pg, "document.querySelector('#room-front') && document.querySelector('#room-front').textContent.includes('ملاحظتك: النص العربي في الملحق الثاني.')")
    assert pg.evaluate("document.querySelector('#room-front .room-pv').__kept") == 1 and SEEN == []
    drawn(pg, 1, root='#room-front')
    # «التالي»: the next item of the list — one with no document says so
    pg.click('#room-front [data-step="next"]')
    assert pg.inner_text('#room-pos') == 'البند ٤ من ٩' and pg.inner_text('#room-front-h') == '1.1.16 تقرير التقييم غير المحجوب'
    assert 'لا مستند لهذا البند في الملف بعد.' in pg.inner_text('#room-front') and not pg.query_selector('#room-front .room-pv')
    assert pg.query_selector('#room-front [data-room-pick="request"][data-slot="M1-17"]')        # his choice on it, in front of him
    assert pg.evaluate("document.activeElement.dataset.keep") == 'room:next'
    # what the list shows: «الناقص» — the item in front is not among them; «التالي» takes the first after it, opening its module
    pg.click('[data-show="missing"]')
    assert pg.inner_text('#room-pos') == 'لا تعرض القائمة هذا البند الآن.'
    pg.click('#room-front [data-step="next"]')
    assert pg.inner_text('#room-pos') == 'البند ٣ من ٣ مما تعرضه القائمة' and pg.inner_text('#room-front-h') == '3.2.P.5 ضبط المستحضر النهائي'
    assert pg.evaluate("document.querySelector('.room-mod[data-module=\"3\"]').open") and pg.is_disabled('#room-front [data-step="next"]')
    pg.click('#room-front [data-step="prev"]')
    assert pg.inner_text('#room-pos') == 'البند ٢ من ٣ مما تعرضه القائمة' and pg.inner_text('#room-front-h') == '1.1.3 إيصالات الرسوم'
    # leaving the tab lets the document go; back, it shows again
    pg.click('[data-show="all"]')
    pg.click(row + ' [data-doc]')
    drawn(pg, 1, root='#room-front')
    pg.click('#tab-s10')
    assert pg.evaluate("[...document.querySelectorAll('.room-pv canvas')].every((c) => c.width === 0)")
    pg.click('#tab-room')
    drawn(pg, 1, root='#room-front')
    assert pg.inner_text('#room-front-h') == '1.1.9 النشرة المقترحة عربي وإنجليزي Word + المرجع'
    clean(pg)


def test_an_item_of_many_documents_gives_them_in_a_list_to_pick_from(make):
    """An item of many documents (eighteen in a real stability item): past six they are a list to pick from — which one of how
    many — and the one he picks is shown, his place kept in the list; those the record could not name are counted."""
    out, files, _ = ctd_copy()
    room = room_record(out, files)
    m109 = next(i for m in room['modules'] for g in m['groups'] for i in g['items'] if i['s'] == 'M1-09')
    paths = sorted(files)
    m109['f'] = [[f'دراسة الثبات {j + 1}'] + files[paths[j % 3]][1:] for j in range(8)]
    m109['fm'] = 3
    pg = room_page(make, room, out, hash='#room')
    at(pg, 'room')
    pg.click('.room-mod[data-module="1"] > summary')
    pg.click('#room-tree .room-it[data-slot="M1-09"] .room-acts [data-room-at]')
    drawn(pg, 1, root='#room-front')
    assert pg.inner_text('#room-front .room-which').startswith('المستند ١ من ٨ في هذا البند')
    names = pg.evaluate("[...document.querySelectorAll('#room-docs option')].map((o) => o.textContent)")
    assert names == [f'دراسة الثبات {j + 1}' for j in range(8)] and not pg.query_selector('#room-front .room-doc .choose')
    assert pg.get_attribute('#room-front .room-pv', 'data-viewing') == 'دراسة الثبات 1'
    assert 'ومستندات أخرى في هذا البند لم تُعرض هنا: ٣؛ وهي كلها في حزمة التقديم.' in pg.inner_text('#room-front')
    pg.focus('#room-docs')
    pg.select_option('#room-docs', '5')
    until(pg, "(document.querySelector('#room-front .room-pv') || {dataset: {}}).dataset.viewing === 'دراسة الثبات 6'")
    drawn(pg, 1, root='#room-front')
    assert pg.inner_text('#room-front .room-which').startswith('المستند ٦ من ٨ في هذا البند')
    assert pg.evaluate("document.activeElement.id") == 'room-docs' and pg.input_value('#room-docs') == '5'
    clean(pg)



def prep_row(slot):
    return '#room-prep .prep-it[data-slot="%s"]' % slot


def test_what_is_his_to_prepare_comes_first_by_who_issues_it_with_its_specifications(make, tmp_path):
    """His words of 6/12: «انت في اول التبويب لازم تذكر اليوزر ما عليه ان يجهزه من مستندات و ما هي مواصفاتها او يعطيك مستندات خام
    انت تصنع منها المطلوب». At the top of the review, before the list: each item his to prepare (`pr`) under who issues it — his
    company, each API supplier, the authority, others — the required ones first, each with its specifications (`sp`, by requirement)
    and how it is had; its file («أضف ملفه»), or for his company's own a file it is written from («أضف ملفًا يُكتب منه», kept with the
    file as `write`). One the program writes is counted, not listed; the item in front of him gives its specifications too."""
    out, files, _ = ctd_copy()
    room = room_record(out, files)
    its = {i['s']: i for m in room['modules'] for g in m['groups'] for i in g['items']}
    for s in ('M1-03', 'M1-17', 'P-05'):
        its[s]['pr'] = 1
    api = 'S-02@Examplinol (IN)|Example API Co.'
    room['modules'][1]['groups'][0]['items'].append({'s': api, 'c': '3.2.S.1.2', 't': 'التركيب', 'st': 'missing', 'lv': 'R', 'u': 'Examplinol (IN)',
                                                     'by': 'Example API Co. — Examplinol (IN)', 'a': 'من مصنّع المادة الفعالة.', 'k': 'api', 'pr': 1})
    room['counts']['missing'] += 1
    room['sp'] = {'P-05': ['شهادة تحليل لكل تشغيلة', 'موقَّع ومختوم'], 'M1-03': ['مقروء'], 'S-02': ['الصيغة البنائية والجزيئية']}
    pg = room_page(make, room, out, hash='#room')
    at(pg, 'room')
    assert pg.evaluate("document.querySelector('#room-body .sheet-h').nextElementSibling.id") == 'room-prep'      # first, under the heading
    assert pg.evaluate("document.querySelector('#room-prep').open")
    assert 'المطلوب منك تجهيزه' in pg.inner_text('#room-prep > summary') and '٤ مستندات من ٤ جهات' in pg.inner_text('#room-prep > summary')
    hint = pg.inner_text('#room-prep > .hint')
    assert 'أضف ملفًا يُكتب منه' not in hint and 'ما تُصدره شركتك يكفي فيه أن تضيف ما يُكتب منه' in hint
    assert hint.endswith('ولا يُطلب منك شيء في بقية البنود الناقصة (١): يكتبها البرنامج.')             # M1-01: the program writes it
    assert 'افتح كل جهة' not in hint and pg.evaluate("[...document.querySelectorAll('#room-prep .prep-by')].every((g) => g.open)")   # a short list: open whole
    groups = pg.evaluate("[...document.querySelectorAll('#room-prep .prep-by')].map((g) => [g.dataset.prep, g.querySelector('summary').textContent, "
                         "[...g.querySelectorAll('.prep-it')].map((x) => x.dataset.slot)])")
    assert groups == [['company', 'من شركتكمستند واحد', ['P-05']], ['api', 'من مورّد المادة الفعالة: Example API Co. — Examplinol (IN)مستند واحد', [api]],
                      ['authority', 'من هيئة الدواء المصريةمستند واحد', ['M1-03']], ['other', 'من جهات أخرىمستند واحد', ['M1-17']]]
    p05 = pg.inner_text(prep_row('P-05'))
    assert 'مطلوب' in p05 and 'مواصفاته:' in p05 and 'شهادة تحليل لكل تشغيلة' in p05 and 'موقَّع ومختوم' in p05 and 'يُستكمل: من الشركة المصنِّعة.' in p05
    assert pg.evaluate("[...document.querySelectorAll('%s li')].map((x) => x.textContent)" % (prep_row('P-05') + ' .prep-spec')) == ['شهادة تحليل لكل تشغيلة', 'موقَّع ومختوم']
    acts = lambda s: pg.evaluate("[...document.querySelectorAll('%s .acts button')].map((b) => b.textContent)" % prep_row(s))     # noqa: E731
    assert acts('P-05') == ['اعرضه', 'أضف ملفه', 'أضف ملفًا يُكتب منه'] and acts('M1-03') == ['اعرضه', 'أضف ملفه'] and acts(api) == ['اعرضه', 'أضف ملفه']
    assert 'الصيغة البنائية والجزيئية' in pg.inner_text(prep_row(api))                       # an item of a substance: its requirement's
    m117 = pg.inner_text(prep_row('M1-17'))
    assert 'اختياري' in m117 and 'مواصفاته' not in m117 and 'يُستكمل: من السلطة المرجعية.' in m117
    # a file of his to write his company's item from: the wish goes with it; the item's document itself, as it was
    raw = made_pdf(tmp_path / 'batch-data.pdf', ('Made-up batch analysis data for a test',))
    assert chooser(pg, prep_row('P-05') + ' [data-write]', raw) is False
    until(pg, "Object.keys((window.__docs.get('runs/%s') || {}).gaps || {}).length === 1" % SID)
    (fid, e), = gaps_now(pg).items()
    assert (e['slot'], e['name'], e.get('write'), e.get('replace'), e.get('beside')) == ('P-05', 'batch-data.pdf', True, None, None)
    pg.wait_for_selector(prep_row('P-05') + ' .mine-t')
    assert 'أضفتَ له: batch-data.pdf' in pg.inner_text(prep_row('P-05'))
    fee = made_pdf(tmp_path / 'fee-receipt.pdf')
    assert chooser(pg, prep_row('M1-03') + ' [data-room-add]', fee) is False
    until(pg, "Object.keys((window.__docs.get('runs/%s') || {}).gaps || {}).length === 2" % SID)
    e = next(x for k, x in gaps_now(pg).items() if k != fid)
    assert (e['slot'], e['name'], e.get('write')) == ('M1-03', 'fee-receipt.pdf', None)
    # «اعرضه»: the item in front of him, with its specifications
    pg.click(prep_row('P-05') + ' [data-room-at]')
    pg.wait_for_selector('#room-front .room-on[data-slot="P-05"]')
    front = pg.inner_text('#room-front')
    assert 'مواصفاته:' in front and 'شهادة تحليل لكل تشغيلة' in front
    clean(pg)
    # a long list: by who issues it, each opened by him
    many = json.loads(json.dumps(room))
    many['modules'][1]['groups'][1]['items'] += [dict(its['P-05'], s=f'P-0{n}', c=f'3.2.P.{n}') for n in range(6, 12)]
    pg = room_page(make, many, out, hash='#room')
    at(pg, 'room')
    assert '١٠ مستندات من ٤ جهات' in pg.inner_text('#room-prep > summary') and 'افتح كل جهة لترى مستنداتها ومواصفاتها.' in pg.inner_text('#room-prep > .hint')
    assert pg.evaluate("document.querySelector('#room-prep').open") and not pg.evaluate("[...document.querySelectorAll('#room-prep .prep-by')].some((g) => g.open)")
    assert pg.inner_text('#room-prep .prep-by[data-prep="company"] > summary') == 'من شركتك٧ مستندات'
    pg.click('#room-prep .prep-by[data-prep="company"] > summary')
    assert 'شهادة تحليل لكل تشغيلة' in pg.inner_text(prep_row('P-05')) and 'مواصفاته' not in pg.inner_text(prep_row('P-06'))   # its own requirement's


def test_the_review_fits_a_phone(make):
    """On a phone the list and the item take turns: «اعرضه» shows the item in the list's place, «رجوع إلى البنود» brings the list back
    at that item, with its controls in its row again."""
    out, files, _ = ctd_copy()
    pg = room_page(make, room_record(out, files), out, width=390, hash='#room')
    at(pg, 'room')
    assert not pg.query_selector('#room-front')                             # the list alone until an item is shown
    for m in ('1', '3', '5'):
        pg.click(f'.room-mod[data-module="{m}"] > summary')
    assert pg.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    pg.click('.room-it[data-slot="M1-09"] [data-doc]')
    drawn(pg, 1, root='#room-front')
    assert pg.is_hidden('#room-tree') and pg.is_visible('#room-front [data-room-back]')
    assert pg.evaluate("document.querySelector('#room-front').getBoundingClientRect().width <= innerWidth && document.documentElement.scrollWidth <= innerWidth")
    pg.click('#room-front [data-step="next"]')
    assert pg.inner_text('#room-pos') == 'البند ٤ من ٩' and pg.is_hidden('#room-tree')
    pg.click('#room-front [data-room-back]')
    assert pg.is_visible('#room-tree') and not pg.query_selector('#room-front')
    assert pg.evaluate("document.activeElement.closest('.room-it').dataset.slot") == 'M1-17' and pg.query_selector('#room-tree .room-it[data-slot="M1-17"] [data-room-pick]')


def room_item(slot):
    return '.room-it[data-slot="%s"]' % slot


def test_in_the_review_he_marks_each_item_he_went_through_and_sees_how_far_he_went(make, tmp_path):
    """«راجعتُه» on each item of the review (his words of 6/12: «تفتح الملف بكل الكنترول المتاح لمساعدة اليوزر ليك في المراجعه»): kept at
    once in his dossier's record with what the item was when he marked it, counted at the top, and «لم تراجعه» shows only the items he
    has not reviewed. In front of him, «راجعتُه، والتالي» marks it and puts the next item the list shows in front. Pressed again, the
    mark is taken back. An item whose documents changed since he marked it (the file built again) says so, and is not counted."""
    import copy
    out, files, _ = ctd_copy()
    room = room_record(out, files)
    pg = room_page(make, room, out, hash='#room')
    at(pg, 'room')
    assert pg.inner_text('#room-seen') == 'راجعتَ ٠ من ٩ بنود. اضغط «راجعتُه» على كل بند تنتهي منه، ويُحفظ لك هنا.'
    pg.click('.room-mod[data-module="1"] > summary')
    pg.click(room_item('M1-09') + ' [data-room-seen]')
    until(pg, "!!((window.__docs.get('runs/%s') || {}).seen || {})['M1-09']" % SID)
    m = doc(pg, 'runs/' + SID)['seen']['M1-09']
    assert m['slot'] == 'M1-09' and len(m['fp']) == 8 and int(m['fp'], 16) >= 0 and m['at']
    pg.wait_for_selector(room_item('M1-09') + ' .chip.seen')
    assert pg.get_attribute(room_item('M1-09') + ' [data-room-seen]', 'aria-pressed') == 'true'
    assert pg.inner_text(room_item('M1-09') + ' [data-room-seen]') == '✓ راجعتُه' and pg.inner_text(room_item('M1-09') + ' .chip.seen') == 'راجعتَه'
    assert pg.inner_text('#room-seen') == 'راجعتَ ١ من ٩ بنود.' and pg.evaluate("document.activeElement.dataset.roomSeen") == 'M1-09'
    assert 'لم يُرسل بعد' not in pg.inner_text(room_item('M1-09')) and not pg.query_selector('#room-send [data-room-send], #room-send [data-room-update]')   # his own mark: nothing to send
    # «لم تراجعه»: the items he has not reviewed
    pg.click('[data-show="unseen"]')
    assert pg.is_hidden(room_item('M1-09')) and pg.is_visible(room_item('M1-01'))
    assert pg.inner_text('#room-shown') == 'المعروض: ٨ من ٩ بنود.'
    # in front of him: «راجعتُه، والتالي» marks it and puts the next item the list shows in front
    pg.click(room_item('M1-03') + ' [data-room-at]')
    pg.wait_for_selector('#room-front [data-room-seen-next="M1-03"]')
    pg.click('#room-front [data-room-seen-next="M1-03"]')
    until(pg, "!!((window.__docs.get('runs/%s') || {}).seen || {})['M1-03']" % SID)
    pg.wait_for_function("(document.querySelector('#room-front .room-on') || {dataset: {}}).dataset.slot === 'M1-17'")
    assert pg.inner_text('#room-seen') == 'راجعتَ ٢ من ٩ بنود.' and pg.is_hidden(room_item('M1-03'))
    # pressed again: taken back
    pg.click('[data-show="all"]')
    pg.click(room_item('M1-03') + ' [data-room-seen]')
    until(pg, "!((window.__docs.get('runs/%s') || {}).seen || {})['M1-03']" % SID)
    pg.wait_for_function("document.querySelector('#room-seen').innerText === 'راجعتَ ١ من ٩ بنود.'")
    assert pg.get_attribute(room_item('M1-03') + ' [data-room-seen]', 'aria-pressed') == 'false' and not pg.query_selector(room_item('M1-03') + ' .chip.seen')
    # the file built again: the document of M1-09 is not the one he reviewed (another CRC-32), the other items as they were
    seen = doc(pg, 'runs/' + SID)['seen']
    room2 = copy.deepcopy(room)
    it = next(x for g in room2['modules'][0]['groups'] for x in g['items'] if x['s'] == 'M1-09')
    it['f'] = [list(it['f'][0][:4]) + [it['f'][0][4] ^ 1] + list(it['f'][0][5:])]
    pg2 = room_page(make, room2, out, hash='#room', seen=seen)
    at(pg2, 'room')
    pg2.click('.room-mod[data-module="1"] > summary')
    assert 'تغيّر بعد أن راجعتَه؛ راجِعه مرة أخرى.' in pg2.inner_text(room_item('M1-09'))
    assert pg2.get_attribute(room_item('M1-09') + ' [data-room-seen]', 'aria-pressed') == 'false'
    assert pg2.inner_text('#room-seen') == 'راجعتَ ٠ من ٩ بنود؛ وتغيّر بعد مراجعتك: بند واحد.'
    pg2.click('[data-show="unseen"]')
    assert pg2.is_visible(room_item('M1-09'))                   # changed: shown again among those he has not reviewed
    pg3 = room_page(make, room, out, hash='#room', seen=seen)   # the same record: his mark holds
    at(pg3, 'room')
    assert pg3.inner_text('#room-seen') == 'راجعتَ ١ من ٩ بنود.'


def picks(pg, slot):
    """The choices an item offers him, the one that is his word now marked «*»."""
    return pg.evaluate("""(s) => [...[...document.querySelectorAll('.room-it')].find((x) => x.dataset.slot === s).querySelectorAll('[data-room-pick]')]
        .map((b) => b.textContent + (b.getAttribute('aria-pressed') === 'true' ? '*' : ''))""", slot)


def test_in_the_review_each_item_takes_his_word_its_file_and_a_note_and_one_press_sends_them(make, tmp_path):
    """His words of 6/12: «تفتح الملف بكل الكنترول المتاح لمساعدة اليوزر ليك في المراجعه و اضافه الناقص». An item he can act on takes
    his choice — «غير منطبق» with its reason, «نطلبه», «نكتبه» (not for what an authority issues), or «موجود في الملف» with where it
    is — its file when it is missing, and any item a note to eBOX. They wait in the page, each said as not sent yet, until one press
    sends them all; eBOX's record then holds them, and his answer to a note shows beside it."""
    out, files, _ = ctd_copy()
    room = room_record(out, files)
    pg = room_page(make, room, out, hash='#room')
    at(pg, 'room')
    assert 'ثم «أرسل إلى eBOX» مرة واحدة لكل ما أضفتَه' in pg.inner_text('#room-body > .hint')          # the tab's own word, not a box's in it
    pg.click('.room-mod[data-module="1"] > summary')
    assert picks(pg, 'M1-01') == ['موجود في الملف', 'نطلبه*', 'نكتبه', 'غير منطبق']        # his word in the first assessment, pressed
    assert picks(pg, 'M1-03') == ['موجود في الملف', 'نطلبه', 'غير منطبق']                  # the authority issues it: not the program's to write
    assert picks(pg, 'M1-09') == [] and pg.inner_text(room_item('M1-09') + ' [data-room-note]') == 'ملاحظة لـ eBOX'
    assert not pg.query_selector(room_item('M1-09') + ' [data-room-add]:not([data-beside])') and not pg.query_selector('#room-send [data-room-send], #room-send [data-room-update]')
    assert pg.inner_text(room_item('M1-09') + ' [data-room-add][data-beside]') == 'أضف مستندًا بجانبه'      # a document beside its own
    # «غير منطبق»: its reason first, or nothing is kept
    pg.click(room_item('M1-03') + ' [data-room-pick="na"]')
    assert pg.evaluate("document.activeElement.classList.contains('why-in')") and picks(pg, 'M1-03')[-1] == 'غير منطبق*'
    pg.click(room_item('M1-03') + ' [data-room-ok]')
    assert pg.inner_text(room_item('M1-03') + ' .msg.bad') == 'اكتب السبب أولًا.' and 'choices' not in doc(pg, 'runs/' + SID)
    pg.fill(room_item('M1-03') + ' input.why-in', '  الرسوم   تُسدَّد عند التقديم.  ')
    pg.press(room_item('M1-03') + ' input.why-in', 'Enter')                       # Enter keeps it, as «حفظ الاختيار»
    until(pg, "!!((window.__docs.get('runs/%s') || {}).choices || {})['M1-03']" % SID)
    c = doc(pg, 'runs/' + SID)['choices']['M1-03']
    assert (c['slot'], c['choice'], c['reason']) == ('M1-03', 'na', 'الرسوم تُسدَّد عند التقديم.') and c['at']
    pg.wait_for_selector(room_item('M1-03') + ' .mine-t')
    assert 'اخترتَ: غير منطبق — الرسوم تُسدَّد عند التقديم. لم يُرسل بعد' in pg.inner_text(room_item('M1-03'))
    assert not pg.query_selector(room_item('M1-03') + ' input.why-in')
    # «نكتبه»: kept at once, in place of his earlier word
    pg.click(room_item('M1-01') + ' [data-room-pick="write"]')
    until(pg, "!!((window.__docs.get('runs/%s') || {}).choices || {})['M1-01']" % SID)
    assert doc(pg, 'runs/' + SID)['choices']['M1-01']['choice'] == 'write' and doc(pg, 'runs/' + SID)['choices']['M1-01']['reason'] is None
    pg.wait_for_selector(room_item('M1-01') + ' .mine-t')
    m101 = pg.inner_text(room_item('M1-01'))
    assert 'اخترتَ: نكتبه لم يُرسل بعد' in m101 and 'اختيارك: نطلبه' not in m101 and picks(pg, 'M1-01')[2] == 'نكتبه*'
    # «موجود في الملف», then «إلغاء»: nothing kept
    pg.click('.room-mod[data-module="3"] > summary')
    pg.click(room_item('P-05') + ' [data-room-pick="have"]')
    assert pg.get_attribute(room_item('P-05') + ' input.why-in', 'placeholder') == 'أين هو؟ اسم الملف أو صفحاته (اختياري)'
    pg.fill(room_item('P-05') + ' input.why-in', 'مع شهادة التحليل')
    pg.click(room_item('P-05') + ' [data-room-no]')
    assert not pg.query_selector(room_item('P-05') + ' input.why-in') and 'P-05' not in doc(pg, 'runs/' + SID)['choices']
    # its file: one, for this item, as the files tab keeps it
    spec = made_pdf(tmp_path / 'fpp-spec.pdf')
    assert chooser(pg, room_item('P-05') + ' [data-room-add]', spec) is False
    pg.wait_for_selector(room_item('P-05') + ' li[data-gap]')
    (fid, e), = gaps_now(pg).items()
    assert (e['slot'], e['ctd'], e['title'], e['from'], e['name']) == ('P-05', '3.2.P.5', 'ضبط المستحضر النهائي', 'شركتك', 'fpp-spec.pdf')
    assert stored(pg, fid) == spec.read_bytes() and 'لم يُرسل بعد' in pg.inner_text(room_item('P-05') + ' li[data-gap]')
    assert pg.inner_text('#room-send [data-msg=room]') == 'رُفع ملف واحد. اضغط «أرسل إلى eBOX» حين تنتهي.'
    # a note on a document in the dossier
    pg.click(room_item('M1-09') + ' [data-room-note]')
    assert pg.evaluate('document.activeElement.tagName') == 'TEXTAREA'
    pg.fill(room_item('M1-09') + ' textarea', 'النشرة العربية في ملف منفصل؛ ضعها مع هذا البند.')
    pg.click('[data-room-note-ok="M1-09"]')
    until(pg, "!!((window.__docs.get('runs/%s') || {}).notes || {})['M1-09']" % SID)
    n = doc(pg, 'runs/' + SID)['notes']['M1-09']
    assert (n['slot'], n['text']) == ('M1-09', 'النشرة العربية في ملف منفصل؛ ضعها مع هذا البند.') and n['at']
    pg.wait_for_selector(room_item('M1-09') + ' .mine-t')
    assert 'ملاحظتك: النشرة العربية في ملف منفصل؛ ضعها مع هذا البند. لم يُرسل بعد' in pg.inner_text(room_item('M1-09'))
    assert pg.inner_text(room_item('M1-09') + ' [data-room-note]') == 'عدّل ملاحظتك' and not pg.query_selector(room_item('M1-09') + ' textarea')
    # one press sends them all
    assert pg.inner_text('#room-send p') == 'لم يُرسل إلى eBOX بعد: اختياران وملاحظة واحدة وملف واحد.'
    pg.click('[data-room-send]')
    until(pg, "!!(window.__docs.get('runs/%s') || {}).review" % SID)
    run = doc(pg, 'runs/' + SID)
    assert [x['text'] for x in sent(pg)] == [f'أرسلتُ ما أضفتُه في «مراجعة الملف واستكماله» — الملف «Examplin» ({SID}).']
    assert re.fullmatch(r'r[0-9a-z]+', run['review']['id']) and run['supply'] == run['review']      # his file goes with it
    pg.wait_for_selector('#room-send [data-msg=room].ok')
    assert pg.inner_text('#room-send [data-msg=room]') == 'أُرسل إلى eBOX: يعمل الآن، ويحدّث هذا التبويب بنفسه.'
    assert [b.inner_text() for b in pg.query_selector_all('#room-send .acts button')] == ['حدّث الملف بما أضفت', 'صحّح ملاحظات المراجعة']    # built again with it, once read
    assert pg.inner_text(room_item('M1-03') + ' .mine-t .chip') == 'أُرسل إلى eBOX' and 'لم يُرسل' not in pg.inner_text(room_item('M1-03'))
    assert pg.get_attribute(room_item('P-05') + ' li[data-gap]', 'data-state') == 'sent'
    # eBOX's record: his choices are in it, his file is in its item, his note is answered
    later = json.loads(json.dumps(room))
    its = {i['s']: i for m in later['modules'] for g in m['groups'] for i in g['items']}
    its['M1-03'].update(st='waived', a='الرسوم تُسدَّد عند التقديم.', ch=['na', 'الرسوم تُسدَّد عند التقديم.'], w=1)
    its['M1-03'].pop('by')
    its['M1-01'].update(a='بقرارك: يكتبه البرنامج حين يُعاد بناء الملف', ch=['write', None], w=1)
    answer = 'وجدتُ النشرة العربية في الملف الوارد (ص 50)، وتوضع في هذا البند حين يُعاد بناء الملف.'
    its['M1-09']['nt'] = ['النشرة العربية في ملف منفصل؛ ضعها مع هذا البند.', answer]
    its['P-05']['w'] = 1
    later.update(request=run['review']['id'], since10=3)
    pg.evaluate('([p, d]) => window.__seed(p, d)', [f'runs/{SID}/steps/gaps', gap_record({
        fid: {'state': 'placed', 'slot': 'P-05', 'ctd': '3.2.P.5', 'item': 'ضبط المستحضر النهائي', 'pages': 1}}, request=run['review']['id'])])
    pg.evaluate('([p, d]) => window.__seed(p, d)', [f'runs/{SID}/steps/room', later])
    # nothing waits to be sent: what is left is the file built again with it (and what his send said is gone)
    until(pg, "(document.querySelector('#room-send p') || {}).textContent === 'ما أضفتَه لم يدخل حزمة التقديم والتقرير بعد: ٣ بنود.'")
    assert pg.inner_text('#room-send [data-room-update]') == 'حدّث الملف بما أضفت' and not pg.query_selector('#room-send [data-room-send], #room-send [data-msg]')
    assert 'تغيّر في الملف بعد بناء حزمة التقديم: ٣ بنود؛ لا تدخل تغييراتها حزمة التقديم والتقرير حتى تضغط «حدّث الملف بما أضفت» في أسفل الصفحة.' \
        in pg.inner_text('#room-notes')
    m103 = pg.inner_text(room_item('M1-03'))
    assert 'سببك: الرسوم تُسدَّد عند التقديم.' in m103 and 'تغيّر بعد بناء حزمة التقديم، ولم يدخلها بعد.' in m103 and not pg.query_selector(room_item('M1-03') + ' .s .chip')
    m101 = pg.inner_text(room_item('M1-01'))
    assert 'اختيارك: نكتبه' in m101 and 'يُستكمل: بقرارك: يكتبه البرنامج حين يُعاد بناء الملف' in m101 and 'اخترتَ' not in m101
    m109 = pg.inner_text(room_item('M1-09'))
    assert 'ملاحظتك: النشرة العربية في ملف منفصل؛ ضعها مع هذا البند.' in m109 and 'ردّ eBOX: ' + answer in m109 and 'لم يُرسل' not in m109
    row = room_item('P-05') + ' li[data-gap]'
    assert pg.get_attribute(row, 'data-state') == 'placed' and 'وُضع في بنده' in pg.inner_text(row) and not pg.query_selector(row + ' [data-ungap]')
    # his note changed: waits again, eBOX's answer to the old one is not shown for it; taken away: said, and sent as well
    pg.click(room_item('M1-09') + ' [data-room-note]')
    assert pg.input_value(room_item('M1-09') + ' textarea') == 'النشرة العربية في ملف منفصل؛ ضعها مع هذا البند.'
    pg.fill(room_item('M1-09') + ' textarea', 'النشرة العربية في الدرايف.')
    pg.click('[data-room-note-ok="M1-09"]')
    until(pg, "((window.__docs.get('runs/%s') || {}).notes || {})['M1-09'].text === 'النشرة العربية في الدرايف.'" % SID)
    until(pg, "(document.querySelector('#room-send p') || {}).textContent === 'لم يُرسل إلى eBOX بعد: ملاحظة واحدة.'")
    assert 'ردّ eBOX' not in pg.inner_text(room_item('M1-09'))
    assert [b.inner_text() for b in pg.query_selector_all('#room-send .acts button')] == ['أرسل إلى eBOX', 'حدّث الملف بما أضفت', 'صحّح ملاحظات المراجعة']
    pg.click(room_item('M1-09') + ' [data-room-note]')
    pg.click('[data-room-note-del="M1-09"]')
    until(pg, "((window.__docs.get('runs/%s') || {}).notes || {})['M1-09'].text === ''" % SID)
    pg.wait_for_selector(room_item('M1-09') + ' .mine-t')
    assert 'حذفتَ ملاحظتك على هذا البند. لم يُرسل بعد' in pg.inner_text(room_item('M1-09'))
    assert pg.inner_text(room_item('M1-09') + ' [data-room-note]') == 'ملاحظة لـ eBOX'
    # on a phone, with his lines open, the page does not widen
    pg.click(room_item('P-05') + ' [data-room-pick="na"]')
    pg.click(room_item('M1-01') + ' [data-room-note]')
    pg.set_viewport_size({'width': 390, 'height': 800})
    assert pg.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    assert pg.evaluate("getComputedStyle(document.querySelector('#room-send')).position") == 'sticky'


def test_at_the_end_of_the_review_a_box_always_takes_his_notes_on_the_whole_file_and_one_press_sends_them(make):
    """His words of 16/12: «وقفت في الاخر بدون اي سبب او حاجة مفهومة» — the file ended with nothing left for eBOX to fix itself and no
    clear place for his notes. The end of the review tab always holds a box for his notes on the whole file; «أرسل ملاحظتك إلى eBOX»
    keeps the note (a line for each point) with his send in one press; each stays under the box, said sent, then read by eBOX, then
    with eBOX's answer, as its record says."""
    out, files, _ = ctd_copy()
    room = room_record(out, files)
    room['todo'] = {'notes': 0, 'write': 0, 'sign': 22}                  # all that is left waits on him or on others
    pg = room_page(make, room, out, hash='#room')
    at(pg, 'room')
    # at the end of the tab, after the items, before the bar of what waits; no «صحّح ملاحظات المراجعة» with nothing to fix
    assert pg.evaluate("(() => { const b = document.querySelector('#room-fn'), n = b.nextElementSibling;"
                       " return !!(document.querySelector('#room-two').compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING) && (!n || n.id === 'room-send'); })()")
    assert pg.inner_text('#room-fn-h') == 'ملاحظاتك على الملف' and not pg.query_selector('#room-fn-list') and not pg.query_selector('#room-send [data-room-fix]')
    assert pg.inner_text('#room-fn [data-room-fn]') == 'أرسل ملاحظتك إلى eBOX'
    # nothing typed: said, nothing sent
    pg.click('[data-room-fn]')
    assert pg.inner_text('#room-fn [data-msg=fn]') == 'اكتب ملاحظتك أولًا.' and pg.evaluate('document.activeElement.tagName') == 'TEXTAREA'
    assert not sent(pg) and 'notes' not in doc(pg, 'runs/' + SID)
    # his note, a line for each point: kept with his send in one press
    pg.fill('#room-fn textarea', '  الختم   غير واضح في المستندات المكتوبة.\n\nوأين شهادة التركيب؟ ')
    pg.click('[data-room-fn]')
    until(pg, "!!(window.__docs.get('runs/%s') || {}).review" % SID)
    run = doc(pg, 'runs/' + SID)
    (k, n), = run['notes'].items()
    text = 'الختم غير واضح في المستندات المكتوبة.\nوأين شهادة التركيب؟'
    assert (n['slot'], n['text'], n['at']) == ('file:' + run['review']['id'], text, run['review']['at']) and 'file' in k
    assert [x['text'] for x in sent(pg)] == [f'أرسلتُ ما أضفتُه في «مراجعة الملف واستكماله» — الملف «Examplin» ({SID}).']
    li = '#room-fn-list li[data-fn="%s"]' % n['slot']
    pg.wait_for_selector(li + '[data-state="sent"]')
    assert 'أُرسل إلى eBOX' in pg.inner_text(li) and pg.inner_text(li + ' p') == text and pg.input_value('#room-fn textarea') == ''
    assert pg.inner_text('#room-send [data-msg=room]') == 'أُرسل إلى eBOX: يعمل الآن، ويحدّث هذا التبويب بنفسه.' and not pg.query_selector('#room-fn [data-msg]')
    # eBOX's record: it reached eBOX, then its answer
    later = json.loads(json.dumps(room))
    later['fn'] = [[n['slot'], n['at'], None]]
    pg.evaluate('([p, d]) => window.__seed(p, d)', [f'runs/{SID}/steps/room', later])
    pg.wait_for_selector(li + '[data-state="read"]')
    assert 'وصلت ملاحظتك إلى eBOX، ولم يردّ عليها بعد.' in pg.inner_text(li) and 'أُرسل إلى eBOX' not in pg.inner_text(li)
    answer = 'وُضع الختم بدقة أعلى على المستندات المكتوبة كلها؛ وشهادة التركيب تُطلب من الشركة في قائمتها.'
    later.update(request=run['review']['id'], fn=[[n['slot'], n['at'], answer]])
    pg.evaluate('([p, d]) => window.__seed(p, d)', [f'runs/{SID}/steps/room', later])
    pg.wait_for_selector(li + '[data-state="answered"]')
    assert 'ردّ eBOX: ' + answer in pg.inner_text(li)
    # a second note goes under the first; on a phone the page does not widen
    pg.fill('#room-fn textarea', 'راجِع اسم المفوَّض بالتوقيع.')
    pg.click('[data-room-fn]')
    until(pg, "document.querySelectorAll('#room-fn-list li').length === 2")
    assert pg.get_attribute('#room-fn-list li:first-child', 'data-fn') == n['slot'] and len(sent(pg)) == 2
    assert pg.get_attribute('#room-fn-list li:last-child', 'data-state') == 'sent'
    pg.set_viewport_size({'width': 390, 'height': 800})
    assert pg.evaluate('document.documentElement.scrollWidth <= window.innerWidth')


def test_in_the_review_files_whose_items_he_leaves_to_claude_are_cut_into_their_items_or_write_one(make, tmp_path):
    """His words of 6/12: «اي ملف يتم إضافته ياخد منك كل الخطوات اللازمة لقرايته و فهمه و تقطيعه و تجهيزه ليطابق البند المطلوب او انت
    تستفاد منه في إنشاء مستند ناقص». Files whose items he does not know go into one box in the review, several at once; eBOX reads
    each whole and gives each document in it to its item — one file of several documents by its pages — or writes a missing item's
    document from it; an item he chose to have written takes a file to write it from. What became of each shows under each item it
    went to, and in the files tab."""
    out, files, _ = ctd_copy()
    pg = room_page(make, room_record(out, files), out, hash='#room')
    at(pg, 'room')
    assert pg.inner_text('#room-free-h') == 'ملفات لا تعرف بنودها' and 'أخذ لكل بند صفحاته' in pg.inner_text('#room-free')
    assert not pg.query_selector('#room-free-list')
    ap, coa = made_pdf(tmp_path / 'approvals.pdf', ('Made-up approvals, three documents',)), made_pdf(tmp_path / 'coa.pdf')
    assert chooser(pg, '#room-free [data-room-add]', ap, coa) is True          # several at once
    until(pg, "document.querySelectorAll('#room-free-list li[data-gap]').length === 2")
    ups = gaps_now(pg)
    assert sorted(x['name'] for x in ups.values()) == ['approvals.pdf', 'coa.pdf'] and all(x['slot'] is None for x in ups.values())
    a = next(k for k, x in ups.items() if x['name'] == 'approvals.pdf')
    c = next(k for k, x in ups.items() if x['name'] == 'coa.pdf')
    assert stored(pg, a) == ap.read_bytes() and stored(pg, c) == coa.read_bytes()
    assert pg.inner_text('#room-send [data-msg=room]') == 'رُفع ملفان. اضغط «أرسل إلى eBOX» حين تنتهي.'
    assert pg.inner_text('#room-send p') == 'لم يُرسل إلى eBOX بعد: ملفان.'
    assert 'لم يُرسل بعد' in pg.inner_text('#room-free-list li[data-gap="%s"]' % a)
    # «نكتبه»: the file he gives for the item is what its document is written from
    pg.click('.room-mod[data-module="1"] > summary')
    assert pg.inner_text(room_item('M1-01') + ' [data-room-add]') == 'أضف ملفه'
    pg.click(room_item('M1-01') + ' [data-room-pick="write"]')
    until(pg, "!!((window.__docs.get('runs/%s') || {}).choices || {})['M1-01']" % SID)
    pg.wait_for_selector(room_item('M1-01') + ' [data-room-add]:has-text("أضف ملفًا يُكتب منه")')
    assert pg.get_attribute(room_item('M1-01') + ' [data-room-add]', 'aria-label') == 'أضف ملفًا يُكتب منه نموذج الطلب + التعهد'
    pg.click('[data-room-send]')
    until(pg, "!!(window.__docs.get('runs/%s') || {}).review" % SID)
    run = doc(pg, 'runs/' + SID)
    assert run['supply'] == run['review'] and pg.get_attribute('#room-free-list li[data-gap="%s"]' % a, 'data-state') == 'sent'
    # eBOX's answer: the approvals held two documents — pages 1–2 are 3.2.P.5's, page 3 the assessment report's; the certificate
    # is what the application form is written from
    source = 'يكتب منه eBOX مستند بنده حين يُبنى الملف من جديد (الخطوة ٨).'
    pg.evaluate('([p, d]) => window.__seed(p, d)', [f'runs/{SID}/steps/gaps', gap_record({
        a: {'state': 'placed', 'slot': 'P-05', 'ctd': '3.2.P.5', 'item': 'ضبط المستحضر النهائي', 'pages': 3, 'taken': '1-2', 'word': 'وُضع في بنده',
            'parts': [{'state': 'placed', 'slot': 'M1-17', 'ctd': '1.1.16', 'item': 'تقرير التقييم غير المحجوب', 'pages': 1, 'taken': '3', 'word': 'وُضع في بنده'}]},
        c: {'state': 'source', 'slot': 'M1-01', 'ctd': '1.1.1', 'item': 'نموذج الطلب + التعهد', 'pages': 1, 'note': source, 'word': 'يُكتب منه مستند بنده'}},
        request=run['review']['id'], step9='done', after9=2)])
    pg.wait_for_selector(room_item('M1-01') + ' li[data-gap="%s"][data-state="source"]' % c)
    assert not pg.query_selector('#room-free-list')                       # each is under its items now
    m101 = pg.inner_text(room_item('M1-01') + ' li[data-gap]')
    assert 'coa.pdf' in m101 and 'يُكتب منه مستند بنده' in m101 and source in m101
    pg.click('.room-mod[data-module="3"] > summary')
    p05 = room_item('P-05') + ' li[data-gap="%s"]' % a
    assert pg.get_attribute(p05, 'data-state') == 'placed' and not pg.query_selector(p05 + ' [data-ungap]')   # in the dossier: taken out only through eBOX
    t = pg.inner_text(p05)
    assert 'وُضع في بنده' in t and 'أُخذت منه لهذا البند الصفحات ١–٢.' in t and 'وفي هذا الملف مستندات لبنود أخرى: بند واحد.' in t
    m117 = room_item('M1-17') + ' li[data-gap="%s"]' % a
    t = pg.inner_text(m117)
    assert pg.get_attribute(m117, 'data-state') == 'placed' and 'أُخذت منه لهذا البند الصفحات ٣.' in t and 'وفي هذا الملف مستندات لبنود أخرى: بند واحد.' in t
    assert pg.evaluate("[...document.querySelectorAll('.room-it li[data-gap]')].map((x) => x.closest('.room-it').dataset.slot).sort()") == ['M1-01', 'M1-17', 'P-05']
    # the files tab: each file once, where it went, and the items of its parts
    pg.click('#tab-files')
    pg.wait_for_selector('#fl-gaps:not([hidden])')
    row = '#fl-gap-list li[data-gap="%s"]' % a
    t = pg.inner_text(row)
    assert 'بنده: 3.2.P.5 — ضبط المستحضر النهائي (ص ١–٢)' in t and 'أُخذت منه' not in t
    assert pg.evaluate("(r) => [...document.querySelectorAll(r + ' .gap-parts li')].map((x) => x.dataset.part + ':' + x.dataset.state)", row) == ['M1-17:placed']
    assert 'وُضع في بنده 1.1.16 — تقرير التقييم غير المحجوب (ص ٣)' in pg.inner_text(row + ' .gap-parts li')
    assert 'يُكتب منه: 1.1.1 — نموذج الطلب + التعهد' in pg.inner_text('#fl-gap-list li[data-gap="%s"]' % c)
    pg.set_viewport_size({'width': 390, 'height': 800})
    assert pg.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    pg.click('#tab-room')
    assert pg.evaluate('document.documentElement.scrollWidth <= window.innerWidth')


GD_BIG = ('أكبر من ١٠ ميجابايت ولم يُتَح إحضاره بالرابط: اجعل مشاركته على Google Drive «أي شخص لديه الرابط» (مُشاهد)، ثم اضغط «حدّث القائمة» '
          'وأرسله إلى eBOX؛ أو ارفعه من جهازك في «ملفات لا تعرف بنودها».')


def gd_files(pg):
    return pg.evaluate("[...document.querySelectorAll('#room-drive-list li[data-gap]')].map((x) => x.dataset.gap + ':' + x.dataset.state)")


def test_in_the_review_a_drive_folder_he_links_sends_its_files_for_what_the_file_lacks(make):
    """His words of 8/12: «ضيف في اخر تبويب لينك فولدر درايف لتحديث النواقص». In the review, the link of a folder (or of one file) on his
    Google Drive, listed with his connector: its files go to eBOX with «أرسل إلى eBOX», each read whole and given to the item it is for,
    or what a missing document is written from, or refused with the reason beside it. He adds to the folder and presses «حدّث القائمة»:
    only what is new is sent, and one that did not come is sent again. A file the dossier's own files hold is not taken twice; a link
    taken away takes with it only what was not sent."""
    out, files, _ = ctd_copy()
    own = {'drives': [{'id': 'GDstab00001', 'kind': 'folder', 'name': 'Examplin stability', 'listed': '2026-12-02T08:00:00.000Z', 'total': 1, 'more': 0, 'native': []}],
           'files': [{'id': 'GDown000001', 'name': 'stability.pdf', 'size': 700000, 'path': None, 'from': 'GDstab00001', 'at': '2026-12-02T08:00:00.000Z'}], 'uploads': []}
    bare = room_page(make, room_record(out, files), out, hash='#room', without=('mcp',), source=own)
    at(bare, 'room')
    assert 'Google Drive غير متاح في هذا العرض' in bare.inner_text('#room-drive') and not bare.is_enabled('#room-drive [data-gd-add]')
    pg = room_page(make, room_record(out, files), out, hash='#room', source=own)
    at(pg, 'room')
    pdf, word = 'application/pdf', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    drv = {'GDfold00001': {'id': 'GDfold00001', 'title': 'Examplin missing papers', 'mimeType': FOLDER},
           'GDcoa000001': {'id': 'GDcoa000001', 'title': 'coa.pdf', 'mimeType': pdf, 'fileSize': '120000'},
           'GDcep000001': {'id': 'GDcep000001', 'title': 'cep.docx', 'mimeType': word, 'fileSize': '40000'},
           'GDsub000001': {'id': 'GDsub000001', 'title': 'Module 1', 'mimeType': FOLDER},
           'GDscan00001': {'id': 'GDscan00001', 'title': 'gmp scan.pdf', 'mimeType': pdf, 'fileSize': str(31 * 1048576)},
           'GDnote00001': {'id': 'GDnote00001', 'title': 'notes', 'mimeType': 'application/vnd.google-apps.document'},
           'GDown000001': {'id': 'GDown000001', 'title': 'stability.pdf', 'mimeType': pdf, 'fileSize': '700000'},
           'GDone000001': {'id': 'GDone000001', 'title': 'certificate.pdf', 'mimeType': pdf, 'fileSize': '5000'},
           'GDdoc000001': {'id': 'GDdoc000001', 'title': 'draft letter', 'mimeType': 'application/vnd.google-apps.document'}}
    kids = {'GDfold00001': ['GDcoa000001', 'GDcep000001', 'GDsub000001', 'GDnote00001', 'GDown000001'], 'GDsub000001': ['GDscan00001']}
    pg.evaluate('([f, c]) => { window.__drive = { files: f, children: c }; }', [drv, kids])
    assert pg.inner_text('#room-drive-h') == 'ما ينقص الملف من Google Drive' and 'حدّث القائمة' in pg.inner_text('#room-drive .hint')
    assert not pg.query_selector('#room-drive-list') and pg.is_enabled('#room-drive [data-gd-add]')
    pg.fill('#room-link', 'https://example.com/folders/GDfold00001')
    pg.click('#room-drive [data-gd-add]')
    pg.wait_for_selector('#room-drive [data-msg=gd].bad')
    assert 'ضع رابط مجلد أو ملف على Google Drive' in pg.inner_text('#room-drive [data-msg=gd]')
    # a folder: its files and those of its subfolders; Google's own documents and a file of the dossier's files are not taken
    pg.fill('#room-link', 'https://drive.google.com/drive/folders/GDfold00001?usp=sharing')
    pg.click('#room-drive [data-gd-add]')
    until(pg, "document.querySelectorAll('#room-drive-list li[data-gap]').length === 3")
    g = doc(pg, 'runs/' + SID)['gap_drive']
    assert [(d['id'], d['kind'], d['name'], d['total'], d['native']) for d in g['drives']] == [('GDfold00001', 'folder', 'Examplin missing papers', 3, ['notes'])]
    assert [(f['id'], f['name'], f['path'], f['from']) for f in g['files']] == [
        ('GDcoa000001', 'coa.pdf', None, 'GDfold00001'), ('GDcep000001', 'cep.docx', None, 'GDfold00001'), ('GDscan00001', 'gmp scan.pdf', 'Module 1', 'GDfold00001')]
    assert all(f['at'] for f in g['files']) and pg.input_value('#room-link') == '' and 'GDown000001' not in json.dumps(g)
    msg = pg.inner_text('#room-drive [data-msg=gd]')
    assert 'أُضيف من Google Drive: ٣ ملفات.' in msg and 'لم يُكرَّر: ملف واحد' in msg and msg.endswith('ثم اضغط «أرسل إلى eBOX».')
    li = pg.inner_text('#room-drive-list li[data-gd="GDfold00001"]')
    assert 'Examplin missing papers' in li and 'مجلد، ٣ ملفات' in li and 'مستندات Google في المجلد لا تُنزَّل كما هي: ١' in li
    assert gd_files(pg) == ['GDcoa000001:new', 'GDcep000001:new', 'GDscan00001:new']
    assert 'من Google Drive' in pg.inner_text('#room-drive-list li[data-gap="GDcoa000001"]') and 'لم يُرسل بعد' in pg.inner_text('#room-drive-list li[data-gap="GDcoa000001"]')
    assert pg.inner_text('#room-send p') == 'لم يُرسل إلى eBOX بعد: ٣ ملفات.'
    # one file by its own link, given with Enter; a Google document is said, not taken
    pg.fill('#room-link', 'https://drive.google.com/file/d/GDone000001/view?usp=drive_link')
    pg.press('#room-link', 'Enter')
    until(pg, "document.querySelectorAll('#room-drive-list li[data-gap]').length === 4")
    g = doc(pg, 'runs/' + SID)['gap_drive']
    assert (g['drives'][1]['id'], g['drives'][1]['kind'], g['drives'][1]['name']) == ('GDone000001', 'file', 'certificate.pdf')
    assert 'ملف، ملف واحد' in pg.inner_text('#room-drive-list li[data-gd="GDone000001"]')
    pg.fill('#room-link', 'https://docs.google.com/document/d/GDdoc000001/edit')
    pg.click('#room-drive [data-gd-add]')
    pg.wait_for_selector('#room-drive [data-msg=gd].bad')
    assert 'مستند Google' in pg.inner_text('#room-drive [data-msg=gd]') and len(doc(pg, 'runs/' + SID)['gap_drive']['drives']) == 2
    pg.click('#room-drive-list [data-gd-drop="GDone000001"]')                 # not sent yet: it goes with its link
    until(pg, "document.querySelectorAll('#room-drive-list li[data-gap]').length === 3")
    assert [d['id'] for d in doc(pg, 'runs/' + SID)['gap_drive']['drives']] == ['GDfold00001']
    # «أرسل إلى eBOX»
    pg.click('[data-room-send]')
    until(pg, "!!(window.__docs.get('runs/%s') || {}).review" % SID)
    run = doc(pg, 'runs/' + SID)
    assert run['supply'] == run['review'] and gd_files(pg) == ['GDcoa000001:sent', 'GDcep000001:sent', 'GDscan00001:sent']
    first = {f['id']: f['at'] for f in run['gap_drive']['files']}
    # eBOX's answer: the certificate went into 3.2.P.5, the other is what the application form is written from, the scan did not come
    source = 'يكتب منه eBOX مستند بنده حين يُبنى الملف من جديد (الخطوة ٨).'
    pg.evaluate('([p, d]) => window.__seed(p, d)', [f'runs/{SID}/steps/gaps', gap_record({
        'GDcoa000001': {'state': 'placed', 'slot': 'P-05', 'ctd': '3.2.P.5', 'item': 'ضبط المستحضر النهائي', 'pages': 2, 'word': 'وُضع في بنده', 'at': first['GDcoa000001']},
        'GDcep000001': {'state': 'source', 'slot': 'M1-01', 'ctd': '1.1.1', 'item': 'نموذج الطلب + التعهد', 'pages': 1, 'note': source, 'word': 'يُكتب منه مستند بنده',
                        'at': first['GDcep000001']},
        'GDscan00001': {'state': 'missing', 'note': GD_BIG, 'word': 'لم يصل', 'at': first['GDscan00001']}}, request=run['review']['id'], step9='done', after9=1)])
    until(pg, "document.querySelectorAll('#room-drive-list li[data-gap]').length === 1")
    assert gd_files(pg) == ['GDscan00001:missing'] and GD_BIG in pg.inner_text('#room-drive-list li[data-gap="GDscan00001"]')
    assert 'في بنودها منها: ٢' in pg.inner_text('#room-drive-list li[data-gd="GDfold00001"]')
    pg.click('.room-mod[data-module="3"] > summary')
    assert pg.get_attribute(room_item('P-05') + ' li[data-gap="GDcoa000001"]', 'data-state') == 'placed'
    assert 'من Google Drive' in pg.inner_text(room_item('P-05') + ' li[data-gap="GDcoa000001"]')
    pg.click('.room-mod[data-module="1"] > summary')
    assert source in pg.inner_text(room_item('M1-01') + ' li[data-gap="GDcep000001"]')
    # he adds to the folder and lists it anew: what is new goes, and the one that did not come is sent again; the rest keep their time
    pg.evaluate("() => { window.__drive.files.GDnew000001 = { id: 'GDnew000001', title: 'letter of access.pdf', mimeType: 'application/pdf', fileSize: '9000' };"
                " window.__drive.children.GDfold00001.push('GDnew000001'); }")
    pg.click('#room-drive-list [data-gd-relist="GDfold00001"]')
    until(pg, "document.querySelectorAll('#room-drive-list li[data-gap]').length === 2")
    g = doc(pg, 'runs/' + SID)['gap_drive']
    at2 = {f['id']: f['at'] for f in g['files']}
    assert sorted(at2) == ['GDcep000001', 'GDcoa000001', 'GDnew000001', 'GDscan00001'] and g['drives'][0]['total'] == 4
    assert (at2['GDcoa000001'], at2['GDcep000001']) == (first['GDcoa000001'], first['GDcep000001']) and at2['GDscan00001'] > first['GDscan00001']
    assert sorted(gd_files(pg)) == ['GDnew000001:new', 'GDscan00001:new'] and GD_BIG not in pg.inner_text('#room-drive-list')
    msg = pg.inner_text('#room-drive [data-msg=gd]')
    assert 'حُدّثت قائمة المجلد: ٤ ملفات، منها الجديد: ١.' in msg and 'ويُحاول eBOX من جديد إحضار ما لم يصل منه: ملف واحد.' in msg
    assert msg.endswith('ثم اضغط «أرسل إلى eBOX».') and pg.inner_text('#room-send p') == 'لم يُرسل إلى eBOX بعد: ملفان.'
    pg.click('[data-room-send]')
    until(pg, "(window.__docs.get('runs/%s') || {}).review.id !== %s" % (SID, json.dumps(run['review']['id'])))
    assert sorted(gd_files(pg)) == ['GDnew000001:sent', 'GDscan00001:sent']
    # the link taken away: what was sent stays, with eBOX's answer on it
    pg.click('#room-drive-list [data-gd-drop="GDfold00001"]')
    pg.wait_for_selector('#room-drive-list li[data-gd-left]')
    g = doc(pg, 'runs/' + SID)['gap_drive']
    assert g['drives'] == [] and sorted((f['id'], f['from']) for f in g['files']) == [(k, None) for k in sorted(at2)]
    assert 'أُزيل الرابط؛ وبقي ما أُرسل منه إلى eBOX: ٤ ملفات.' in pg.inner_text('#room-drive [data-msg=gd]')
    assert 'أُرسل منها إلى eBOX قبل إزالتها: ملفان' in pg.inner_text('#room-drive-list li[data-gd-left]')
    assert pg.get_attribute(room_item('P-05') + ' li[data-gap="GDcoa000001"]', 'data-state') == 'placed'
    pg.set_viewport_size({'width': 390, 'height': 800})
    assert pg.evaluate('document.documentElement.scrollWidth <= window.innerWidth')


def test_in_the_review_a_file_he_gives_in_the_place_of_an_items_document_goes_to_claude_to_take_its_place(make, tmp_path):
    """His words of 6/12: «اي ملف يتم إضافته ياخد منك كل الخطوات اللازمة لقرايته و فهمه و تقطيعه و تجهيزه ليطابق البند المطلوب». An
    item whose document came with the dossier (or was a file of his) takes one file of his in its place: «استبدل مستنده» beside it,
    the file marked as given for that, and what eBOX made of it shown under the item. An item without such a document (one the
    program writes) has no such button; a missing item keeps «أضف ملفه»."""
    out, files, _ = ctd_copy()
    room = room_record(out, files)
    for it in (it for m in room['modules'] for g in m['groups'] for it in g['items'] if it['s'] in ('P-01', 'M1-09')):
        it['r'] = 1                                                        # their documents came with the dossier
    pg = room_page(make, room, out, hash='#room')
    at(pg, 'room')
    pg.click('.room-mod[data-module="1"] > summary')
    pg.click('.room-mod[data-module="3"] > summary')
    swap = room_item('P-01') + ' [data-room-add][data-swap="1"]'
    assert pg.inner_text(swap) == 'استبدل مستنده' and pg.get_attribute(swap, 'aria-label') == 'استبدل مستند وصف المستحضر وتركيبه'
    assert pg.inner_text(room_item('M1-09') + ' [data-room-add][data-swap="1"]') == 'استبدل مستنده'            # one with a problem too
    assert pg.evaluate("[...document.querySelectorAll('.room-it')].filter((x) => x.querySelector('[data-room-add]')).map((x) => x.dataset.slot"
                       " + ':' + x.querySelector('[data-room-add]').textContent).sort()") == [
        'M1-01:أضف ملفه', 'M1-03:أضف ملفه', 'M1-09:استبدل مستنده', 'M1-17:أضف ملفه', 'P-01:استبدل مستنده', 'P-05:أضف ملفه',
        'S-01@Examplinol (IN)|Example API Co.:أضف مستندًا بجانبه']                     # one it cannot replace takes one beside it
    newer = made_pdf(tmp_path / 'composition-2026.pdf', ('Made-up description and composition, the newer issue',))
    assert chooser(pg, swap, newer) is False                               # one file, for that item
    until(pg, "document.querySelectorAll('%s li[data-gap]').length === 1" % room_item('P-01'))
    ((k, u),) = gaps_now(pg).items()
    assert (u['name'], u['slot'], u['ctd'], u['replace']) == ('composition-2026.pdf', 'P-01', '3.2.P.1', True) and stored(pg, k) == newer.read_bytes()
    row = room_item('P-01') + ' li[data-gap="%s"]' % k
    t = pg.inner_text(row)
    assert 'أضفتَه ليحلّ محلّ مستند البند.' in t and 'لم يُرسل بعد' in t and pg.query_selector(row + ' [data-ungap]')
    assert pg.inner_text('#room-send p') == 'لم يُرسل إلى eBOX بعد: ملف واحد.'
    assert chooser(pg, swap, newer) is False                               # the same file again for the same item: not twice
    pg.wait_for_selector('#room-send [data-msg=room]:has-text("مرفوع من قبل لهذا البند")')
    assert len(gaps_now(pg)) == 1
    pg.click('[data-room-send]')
    until(pg, "!!(window.__docs.get('runs/%s') || {}).review" % SID)
    run = doc(pg, 'runs/' + SID)
    assert run['supply'] == run['review'] and pg.get_attribute(row, 'data-state') == 'sent' and 'أضفتَه ليحلّ محلّ مستند البند.' in pg.inner_text(row)
    # eBOX's answer: it is the item's document, newer — it took the place of the one in the dossier
    swapped = 'حلّ محلّ مستند البند الذي كان في الملف. قُرئت صفحة واحدة بالتعرف الضوئي فصارت قابلة للبحث.'
    pg.evaluate('([p, d]) => window.__seed(p, d)', [f'runs/{SID}/steps/gaps', gap_record({
        k: {'state': 'placed', 'slot': 'P-01', 'ctd': '3.2.P.1', 'item': 'وصف المستحضر وتركيبه', 'pages': 1, 'note': swapped, 'word': 'وُضع في بنده'}},
        request=run['review']['id'], step9='done', after9=2)])
    pg.wait_for_selector(row + '[data-state="placed"]')
    t = pg.inner_text(row)
    assert 'حلّ محلّ مستند البند الذي كان في الملف.' in t and 'أضفتَه ليحلّ' not in t and not pg.query_selector(row + ' [data-ungap]')
    assert pg.inner_text(swap) == 'استبدل مستنده'                         # a newer one still can, later
    pg.click('#tab-files')
    pg.wait_for_selector('#fl-gaps:not([hidden])')
    t = pg.inner_text('#fl-gap-list li[data-gap="%s"]' % k)
    assert 'بنده: 3.2.P.1 — وصف المستحضر وتركيبه' in t and 'حلّ محلّ مستند البند الذي كان في الملف.' in t
    pg.set_viewport_size({'width': 390, 'height': 800})
    pg.click('#tab-room')
    assert pg.evaluate('document.documentElement.scrollWidth <= window.innerWidth')


def later_than(iso, seconds=1):
    """A moment after `iso` (the page's own clock wrote it): eBOX's work on his press began after it."""
    t = datetime.datetime.fromisoformat(iso.replace('Z', '+00:00')) + datetime.timedelta(seconds=seconds)
    return t.strftime('%Y-%m-%dT%H:%M:%SZ')


def test_his_press_builds_the_file_again_with_what_he_added_and_the_review_shows_how_far_it_went(make):
    """His words of 6/12: «اي ملف يتم إضافته ياخد منك كل الخطوات اللازمة لقرايته و فهمه و تقطيعه و تجهيزه ليطابق البند المطلوب». What he
    added since the package was built goes into it by one press, «حدّث الملف بما أضفت», asked once more before it goes: steps 9 and 10
    are asked again with the press's own id (step 8 first, by eBOX, when an item waits to be written). Meanwhile the review tab
    stays and shows how far it went — a step that waits for him or failed with the way to its tab, and his press again for one that
    failed, from where it stopped — and its items come back with the new package's record."""
    out, files, _ = ctd_copy()
    room = room_record(out, files)
    its = {i['s']: i for m in room['modules'] for g in m['groups'] for i in g['items']}
    its['M1-01'].update(a='بقرارك: يكتبه البرنامج حين يُعاد بناء الملف', ch=['write', None], w=1)
    its['P-05']['w'] = 1
    room.update(since10=2, write=1)
    pg = room_page(make, room, out, hash='#room')
    at(pg, 'room')
    assert pg.inner_text('#room-send p') == 'ما أضفتَه لم يدخل حزمة التقديم والتقرير بعد: بندان.'
    assert [b.inner_text() for b in pg.query_selector_all('#room-send .acts button')] == ['حدّث الملف بما أضفت', 'صحّح ملاحظات المراجعة']
    assert pg.get_attribute('#room-send [data-room-fix]', 'class') == 'btn'                        # what he added goes first
    assert 'يبني الملف الإلكتروني والتقرير وحزمة التقديم من جديد بكل ما أضفتَ، دون أن تطلب الخطوات واحدةً واحدة' in pg.inner_text('#room-send')
    # asked once more: it takes minutes, and what is written first is said
    pg.click('#room-send [data-room-update]')
    assert pg.inner_text('#room-send p') == ('يُعاد بناء الملف الإلكتروني (eCTD) والتقرير وحزمة التقديم بكل ما أضفتَ، ويُكتب أولًا ما اخترتَ أن يكتبه البرنامج. '
                                              'يستغرق ذلك دقائق، وتعود البنود هنا بعد أن تُرفع حزمة التقديم الجديدة. أتريد ذلك؟')
    pg.click('#room-send [data-room-cancel]')
    assert pg.inner_text('#room-send p') == 'ما أضفتَه لم يدخل حزمة التقديم والتقرير بعد: بندان.' and not sent(pg)
    pg.click('#room-send [data-room-update]')
    pg.click('#room-send [data-room-update][data-sure]')
    until(pg, "!!(window.__docs.get('runs/%s') || {}).update" % SID)
    run = doc(pg, 'runs/' + SID)
    u = run['update']
    assert [x['text'] for x in sent(pg)] == [f'حدّث الملف بما أضفتُه في «مراجعة الملف واستكماله» — الملف «Examplin» ({SID}).']
    assert (u['of10'], u['review'], u['write'], u['began']) == ('r-made-10', None, True, u['at']) and re.fullmatch(r'r[0-9a-z]+', u['id'])
    a9, a10 = run['asked']['9'], run['asked']['10']
    assert a9['update'] == a10['update'] == u['id'] and a9['id'] not in ('r-made-9', a10['id']) and a10['id'] != 'r-made-10'
    assert run['asked']['8']['id'] == 'r-made-8' and 'review' not in run and 'supply' not in run       # step 8 is eBOX's to run again
    # the tab stays and shows how far it went; the other tabs say the steps are asked
    pg.wait_for_selector('#room-upd')
    assert 'room' in tabs(pg) and open_tab(pg) == 'room' and pg.inner_text('#room-state') == 'يُحدَّث الملف بما أضفتَ'
    assert not pg.query_selector('#room-tree, #room-free, #room-counts')
    rows = lambda: pg.evaluate("[...document.querySelectorAll('#room-upd li')].map((x) => x.dataset.upd + ':' + x.querySelector('.chip').textContent)")   # noqa: E731
    assert rows() == ['8:في الانتظار', '9:في الانتظار', '10:في الانتظار']
    assert 'يكتب البرنامج ما اخترتَ أن يكتبه (الخطوة ٨)' in pg.inner_text('#room-upd') and 'الملف الإلكتروني (الخطوة ٩)' in pg.inner_text('#room-upd')
    assert pg.inner_text('#room-body [data-msg=room]') == 'أُرسل إلى eBOX: يعمل الآن، ويحدّث هذا التبويب بنفسه.'
    assert pg.get_attribute('#tab-s9', 'data-st') == 'sent' and pg.get_attribute('#tab-s10', 'data-st') == 'sent'
    seed = lambda n, r: pg.evaluate('([p, d]) => window.__seed(p, d)', [f'runs/{SID}/steps/{n}', r])     # noqa: E731
    began = later_than(u['at'])
    seed(8, record(8, state='running', started=began))                     # eBOX runs step 8 again: its request stands
    seed(9, record(9, state='waiting', request=None))
    until(pg, "document.querySelector('#room-upd [data-upd=\"8\"]').dataset.st === 'running'")
    assert rows() == ['8:يعمل الآن', '9:في الانتظار', '10:في الانتظار']
    seed(8, record(8, state='needs', started=began, held=began))           # a choice only he makes: the way to it
    pg.wait_for_selector('#room-upd-needs')
    assert pg.inner_text('#room-upd-needs') == 'تنتظر الخطوة ٨ إجاباتك في تبويبها، ثم يستمر تحديث الملف بنفسه.'
    pg.click('#room-upd [data-upd="8"] [data-goto]')
    assert open_tab(pg) == 's8'
    pg.click('#tab-room')
    seed(8, record(8, started=began, ended=later_than(u['at'], 60)))
    seed(9, record(9, state='failed', request=a9['id'], started=later_than(u['at'], 61), fault='تعذّر التحقق من الملف الإلكتروني.'))
    pg.wait_for_selector('#room-send [data-room-update="again"]')
    assert rows() == ['8:تمّت', '9:تعذّرت', '10:في الانتظار']
    assert pg.inner_text('#room-send p') == 'تعذّرت الخطوة ٩ («الملف الإلكتروني»): سببها في تبويبها. بعد معالجته اضغط «أعد المحاولة» فيُستأنف تحديث الملف من حيث توقّف.'
    assert not pg.query_selector('#room-body [data-msg=room]')                 # «يعمل الآن» of his press is not said under a failure
    assert pg.evaluate("getComputedStyle(document.querySelector('#room-upd')).listStyleType") == 'arabic-indic'
    # again, from the step that failed: the step 10 he pressed it in stays the one whose review is shown
    pg.click('#room-send [data-room-update="again"]')
    until(pg, "(window.__docs.get('runs/%s') || {}).update.id !== '%s'" % (SID, u['id']))
    run = doc(pg, 'runs/' + SID)
    u2 = run['update']
    assert sent(pg)[-1]['text'] == f'أعد تحديث الملف بما أضفتُه في «مراجعة الملف واستكماله» — الملف «Examplin» ({SID}).'
    assert (u2['of10'], u2['write'], u2['began']) == ('r-made-10', True, u['at']) and run['asked']['9']['update'] == run['asked']['10']['update'] == u2['id']
    assert run['asked']['9']['id'] != a9['id'] and run['asked']['8']['id'] == 'r-made-8'
    a9, a10 = run['asked']['9'], run['asked']['10']
    pg.wait_for_selector('#room-upd [data-upd="9"][data-st="none"]')
    assert rows() == ['8:تمّت', '9:في الانتظار', '10:في الانتظار']                # step 8 did its part in the first press
    seed(9, record(9, request=a9['id'], started=later_than(u2['at'])))
    seed(10, record(10, request=a10['id'], started=later_than(u2['at'], 2), tables=[], numbers=[], alerts=[], files=[]))
    pg.wait_for_selector('#room-upd [data-upd="10"][data-st="done"]')
    assert 'اكتمل التقرير؛ تُرفع النتائج وحزمة التقديم، ثم تعود البنود هنا.' in pg.inner_text('#room-body')
    pg.set_viewport_size({'width': 390, 'height': 800})
    assert pg.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    pg.set_viewport_size({'width': 1280, 'height': 900})
    # the review of the new package: the items are back, nothing left out of it
    new = room_record(out, files, of10=a10['id'])
    seed('room', new)
    pg.wait_for_selector('#room-tree')
    assert not pg.query_selector('#room-upd') and not pg.query_selector('#room-send [data-room-update]') and pg.inner_text('#room-state') == 'بنود مطلوبة ناقصة: ٣'
    assert 'عالج eBOX' not in pg.inner_text('#room-notes')                     # no round of eBOX's on the notes in this press


def test_his_press_sends_what_he_added_first_then_the_file_is_built_again_with_it(make, tmp_path):
    """What he added and did not send goes with the press: his send and the press are one, and the review shows eBOX reading it
    first. The press stays out of reach where nothing he added waits."""
    out, files, _ = ctd_copy()
    room = room_record(out, files)
    pg = room_page(make, room, out, hash='#room')
    at(pg, 'room')
    assert not pg.query_selector('#room-send [data-room-update]')          # nothing added since the package: nothing to build again
    pg.click('.room-mod[data-module="1"] > summary')
    pg.click(room_item('M1-01') + ' [data-room-pick="write"]')
    until(pg, "!!((window.__docs.get('runs/%s') || {}).choices || {})['M1-01']" % SID)
    spec = made_pdf(tmp_path / 'fees.pdf')
    assert chooser(pg, room_item('M1-03') + ' [data-room-add]', spec) is False
    pg.wait_for_selector(room_item('M1-03') + ' li[data-gap]')
    until(pg, "(document.querySelector('#room-send p') || {}).textContent === 'لم يُرسل إلى eBOX بعد: اختيار واحد وملف واحد.'")
    assert [b.inner_text() for b in pg.query_selector_all('#room-send .acts button')] == ['أرسل إلى eBOX', 'حدّث الملف بما أضفت', 'صحّح ملاحظات المراجعة']
    pg.click('#room-send [data-room-update]')
    assert pg.inner_text('#room-send p').startswith('يُعاد بناء الملف الإلكتروني (eCTD) والتقرير وحزمة التقديم بكل ما أضفتَ، ويُرسل إلى eBOX معه ما لم يُرسل بعد، '
                                                     'ويُكتب أولًا ما اخترتَ أن يكتبه البرنامج.')
    pg.click('#room-send [data-room-update][data-sure]')
    until(pg, "!!(window.__docs.get('runs/%s') || {}).update" % SID)
    run = doc(pg, 'runs/' + SID)
    u = run['update']
    assert [x['text'] for x in sent(pg)] == [f'أرسلتُ ما أضفتُه في «مراجعة الملف واستكماله»، وحدّث الملف به — الملف «Examplin» ({SID}).']
    assert run['review']['id'] == run['supply']['id'] == u['review'] == u['id'] and u['write'] is True
    pg.wait_for_selector('#room-upd')
    assert pg.evaluate("[...document.querySelectorAll('#room-upd li')].map((x) => x.dataset.upd + ':' + x.querySelector('.chip').textContent)") == \
        ['review:أُرسل إلى eBOX', '8:في الانتظار', '9:في الانتظار', '10:في الانتظار']
    # eBOX read what he sent: the record before the package, with his send answered
    later = json.loads(json.dumps(room))
    later['request'] = u['id']
    pg.evaluate('([p, d]) => window.__seed(p, d)', [f'runs/{SID}/steps/room', later])
    pg.wait_for_selector('#room-upd [data-upd="review"][data-st="done"]')
    assert pg.inner_text('#room-upd [data-upd="review"] .chip') == 'تمّت' and pg.query_selector('#room-upd')



def test_his_press_to_fix_the_review_notes_asks_claude_to_settle_each_then_builds_the_file_again(make):
    """His order of 7/12: «لو فيه ملاحظات … عدلها حتي لو عملت زرار عام اني التقرير اللي طلعه اداة المراجعة يتم تصلحيها منك من مستند ناقص
    او ملاحظة تتعدل». While the review has a note or a required item missing, «صحّح ملاحظات المراجعة» is at its foot, asked once more
    before it goes: steps 9 and 10 are asked again with the press's id and `fix` — eBOX's round on every note first. The tab shows how
    far it went: eBOX's round, step 8 when the round writes anything, step 9, what is left settled after it, step 10; «أعد المحاولة»
    keeps the round. The review of the new package says what the round made of the notes, and the questions it left for him in step
    7's tab, with the way to it."""
    out, files, _ = ctd_copy()
    room = room_record(out, files)
    pg = room_page(make, room, out, hash='#room')
    at(pg, 'room')
    assert pg.inner_text('#room-send p') == 'بقي في المراجعة: بند واحد عليه ملاحظات، و٣ بنود مطلوبة ناقصة.'
    assert [b.inner_text() for b in pg.query_selector_all('#room-send .acts button')] == ['صحّح ملاحظات المراجعة']
    assert pg.get_attribute('#room-send [data-room-fix]', 'class') == 'btn primary' and not pg.query_selector('#room-asks')
    assert '«صحّح ملاحظات المراجعة» يعالج eBOX به كل ملاحظة في هذا التبويب وكل بند ناقص يكتبه البرنامج' in pg.inner_text('#room-send')
    # asked once more: what it does, and that it takes minutes
    pg.click('#room-send [data-room-fix]')
    said = pg.inner_text('#room-send p')
    assert said.startswith('يقرأ eBOX كل ملاحظة في هذا التبويب ويعالجها: ما في مستندات البرنامج يُصحَّح فيها') and said.endswith('يستغرق ذلك دقائق، '
                                                                                                                 'وتعود البنود هنا بعد أن تُرفع حزمة التقديم الجديدة. أتريد ذلك؟')
    assert 'يُطلب منها في قائمتها' in said and 'يُسأل عنه في تبويب «القرار»' in said
    pg.click('#room-send [data-room-cancel]')
    assert pg.inner_text('#room-send p').startswith('بقي في المراجعة') and not sent(pg)
    pg.click('#room-send [data-room-fix]')
    pg.click('#room-send [data-room-fix][data-sure]')
    until(pg, "!!(window.__docs.get('runs/%s') || {}).update" % SID)
    run = doc(pg, 'runs/' + SID)
    u = run['update']
    assert [x['text'] for x in sent(pg)] == [f'صحّح ملاحظات المراجعة في «مراجعة الملف واستكماله» — الملف «Examplin» ({SID}).']
    assert u['fix'] == u['id'] and (u['of10'], u['review'], u['write'], u['began']) == ('r-made-10', None, None, u['at'])
    a9, a10 = run['asked']['9'], run['asked']['10']
    assert a9['update'] == a10['update'] == u['id'] and run['asked']['8']['id'] == 'r-made-8' and 'review' not in run
    pg.wait_for_selector('#room-upd')
    rows = lambda: pg.evaluate("[...document.querySelectorAll('#room-upd li')].map((x) => x.dataset.upd + ':' + x.querySelector('.chip').textContent)")   # noqa: E731
    assert rows() == ['fix:أُرسل إلى eBOX', '9:في الانتظار', 'left:في الانتظار', '10:في الانتظار']
    assert 'أن يعالج eBOX ملاحظات المراجعة، ثم يُبنى الملف من جديد' in pg.inner_text('#room-body') and pg.inner_text('#room-state') == 'تُصحَّح ملاحظات المراجعة'
    assert not pg.query_selector('#room-send [data-room-fix], #room-tree')       # once: the items come back with the new package
    seed = lambda n, r: pg.evaluate('([p, d]) => window.__seed(p, d)', [f'runs/{SID}/steps/{n}', r])     # noqa: E731
    # eBOX's round done (the record of the review says it): step 8 writes what it named
    done = json.loads(json.dumps(room))
    done.update(fix={'request': u['id'], 'at': later_than(u['at']), 'write': 1, 'how': {'handed': 1, 'asked': 1}}, asks=1)
    seed('room', done)
    pg.wait_for_selector('#room-upd [data-upd="fix"][data-st="done"]')
    assert rows() == ['fix:تمّت', '8:في الانتظار', '9:في الانتظار', 'left:في الانتظار', '10:في الانتظار']
    assert 'يكتب البرنامج ما يُصحَّح وما ينقص (الخطوة ٨)' in pg.inner_text('#room-upd')
    seed(8, record(8, started=later_than(u['at'], 2), ended=later_than(u['at'], 60)))
    seed(9, record(9, state='failed', request=a9['id'], started=later_than(u['at'], 61), fault='تعذّر التحقق من الملف الإلكتروني.'))
    pg.wait_for_selector('#room-send [data-room-update="again"]')
    assert rows() == ['fix:تمّت', '8:تمّت', '9:تعذّرت', 'left:في الانتظار', '10:في الانتظار']
    # again, from the step that failed: the round stands with the first press's id
    pg.click('#room-send [data-room-update="again"]')
    until(pg, "(window.__docs.get('runs/%s') || {}).update.id !== '%s'" % (SID, u['id']))
    run = doc(pg, 'runs/' + SID)
    u2 = run['update']
    assert sent(pg)[-1]['text'] == f'أعد تصحيح ملاحظات المراجعة في «مراجعة الملف واستكماله» — الملف «Examplin» ({SID}).'
    assert (u2['fix'], u2['began'], u2['of10']) == (u['id'], u['at'], 'r-made-10') and u2['id'] != u['id']
    a9, a10 = run['asked']['9'], run['asked']['10']
    assert a9['update'] == a10['update'] == u2['id']
    pg.wait_for_selector('#room-upd [data-upd="9"][data-st="none"]')
    assert rows() == ['fix:تمّت', '8:تمّت', '9:في الانتظار', 'left:في الانتظار', '10:في الانتظار']
    seed(9, record(9, request=a9['id'], started=later_than(u2['at'])))
    pg.wait_for_selector('#room-upd [data-upd="left"][data-st="running"]')     # what is left after step 9: settled before the report
    seed(10, record(10, request=a10['id'], started=later_than(u2['at'], 2), tables=[], numbers=[], alerts=[], files=[]))
    pg.wait_for_selector('#room-upd [data-upd="left"][data-st="done"]')
    assert rows() == ['fix:تمّت', '8:تمّت', '9:تمّت', 'left:تمّت', '10:تمّت']
    pg.set_viewport_size({'width': 390, 'height': 800})
    assert pg.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    pg.set_viewport_size({'width': 1280, 'height': 900})
    # the review of the new package: what the round made of the notes, and his question in step 7's tab
    new = room_record(out, files, of10=a10['id'])
    new.update(fix={'request': u['id'], 'at': later_than(u['at']), 'write': 1, 'how': {'handed': 2, 'asked': 1}}, asks=1)
    seed('room', new)
    pg.wait_for_selector('#room-tree')
    line = next(x for x in pg.inner_text('#room-notes').split('\n') if 'عالج eBOX' in x)
    assert line.startswith('عالج eBOX ملاحظات المراجعة ') and line.endswith(': كُتب من جديد بند واحد، وملاحظتان طُلب استكمالهما ممن يصدر بياناتها، '
                                                                              'وسؤال واحد لك في تبويب «القرار». وكل ملاحظة مكتوب بجانبها في بندها ما صار إليه أمرها.')
    assert pg.inner_text('#room-asks p') == 'سؤال واحد ينتظر قرارك في تبويب «القرار»: اختر فيه بضغطة، ثم أرسل إجابتك إلى eBOX.'
    assert not pg.query_selector('#room-upd') and pg.inner_text('#room-send [data-room-fix]') == 'صحّح ملاحظات المراجعة'    # and his next press
    pg.click('#room-asks [data-goto]')
    assert open_tab(pg) == 's7'
    pg.click('#tab-room')
    seed('room', dict(new, asks=3))
    until(pg, "(document.querySelector('#room-asks p') || {}).textContent === '٣ أسئلة تنتظر قرارك في تبويب «القرار»: اختر في كلٍّ منها بضغطة، ثم أرسل إجاباتك إلى eBOX.'")
    from test_formal_arabic import colloquial
    assert not colloquial(pg.inner_text('#room-body'))


def test_his_press_to_fix_the_review_notes_shows_only_while_ebox_has_something_to_fix(make):
    """His words of 15/12: «انت بتعيد و تزيد ليه في نفس الخطوة». The review's record says what eBOX itself may still fix (`todo`: its
    open notes, the items step 8 writes). «صحّح ملاحظات المراجعة» is at the tab's foot only while there is such a thing; when all
    that is left waits on him or on others, the foot says what and on whom — the program's drafts for his signature and stamp, the
    items still missing by who gives them, those given later — and no press builds the file again for nothing. What he adds brings
    «حدّث الملف بما أضفت» as before. A press answered with nothing to fix says so in the tab's notes."""
    out, files, _ = ctd_copy()
    room = room_record(out, files)
    room['todo'] = {'notes': 0, 'write': 0, 'sign': 1, 'later': 1, 'by': {'company': 1, 'authority': 1}, 'an': 'هيئة الدواء المصرية'}
    pg = room_page(make, room, out, hash='#room')
    at(pg, 'room')
    assert pg.inner_text('#room-send p') == ('ما بقي في المراجعة لا يصحّحه eBOX بنفسه: مسودة واحدة كتبها البرنامج تنتظر توقيعك وختمك؛ '
                                             'وبندان مطلوبان ناقصان يُطلبان ممن يصدرهما: ١ من شركتك، و١ من هيئة الدواء المصرية؛ '
                                             'وبند واحد ناقص يُكتب لاحقًا، وسبب ذلك في بنده.')
    assert not pg.query_selector('#room-send [data-room-fix], #room-send [data-room-update], #room-send button')
    assert pg.inner_text('#room-others') == 'لذلك لا يظهر «صحّح ملاحظات المراجعة». وحين تضيف إلى بندٍ مستندَه الناقص أو نسخةً موقَّعة منه، ' \
                                            'يظهر «حدّث الملف بما أضفت» فيُبنى الملف بما أضفتَ.'
    seed = lambda r: pg.evaluate('([p, d]) => window.__seed(p, d)', [f'runs/{SID}/steps/room', r])     # noqa: E731
    # a dossier as large as his: past a hundred, the counted noun follows its last part
    big = dict(room, counts=dict(room['counts'], missing=104, issue=23),
               todo={'notes': 0, 'write': 0, 'sign': 23, 'later': 1, 'by': {'company': 62, 'api': 27, 'authority': 10, 'other': 4}, 'an': 'هيئة الدواء المصرية'})
    seed(big)
    until(pg, "(document.querySelector('#room-send p') || {}).textContent === %s" % json.dumps(
        'ما بقي في المراجعة لا يصحّحه eBOX بنفسه: ٢٣ مسودةً كتبها البرنامج تنتظر توقيعك وختمك؛ و١٠٣ بنود مطلوبة ناقصة تُطلب ممن يصدرها: '
        '٦٢ من شركتك، و٢٧ من مصنّعي المواد الفعالة، و١٠ من هيئة الدواء المصرية، و٤ من جهات أخرى؛ وبند واحد ناقص يُكتب لاحقًا، وسبب ذلك في بنده.',
        ensure_ascii=False))
    # drafts that lack data their pages do not give (16/12, his «فين الختم و الامضاء»): said so, and that eBOX seals them with the seal
    # he recorded once their data come — never «waiting for your signature» on a draft that cannot be signed yet
    seed(dict(big, todo=dict(big['todo'], sign=0, data=22, seal=1)))
    until(pg, "(document.querySelector('#room-send p') || {}).textContent === %s" % json.dumps(
        'ما بقي في المراجعة لا يصحّحه eBOX بنفسه: ٢٢ مسودةً كتبها البرنامج تنقصها بيانات مذكورة في آخر كلٍّ منها، ويضع eBOX عليها ختمك وتوقيعك '
        'المسجّلين حين تصل بياناتها ويُحدَّث الملف؛ و١٠٣ بنود مطلوبة ناقصة تُطلب ممن يصدرها: ٦٢ من شركتك، و٢٧ من مصنّعي المواد الفعالة، '
        'و١٠ من هيئة الدواء المصرية، و٤ من جهات أخرى؛ وبند واحد ناقص يُكتب لاحقًا، وسبب ذلك في بنده.', ensure_ascii=False))
    seed(dict(big, todo={'notes': 0, 'write': 0, 'sign': 1, 'data': 2}, counts=dict(room['counts'], missing=0, issue=3)))
    until(pg, "(document.querySelector('#room-send p') || {}).textContent === %s" % json.dumps(
        'ما بقي في المراجعة لا يصحّحه eBOX بنفسه: مسودة واحدة كتبها البرنامج تنتظر توقيعك وختمك؛ ومسودتان كتبهما البرنامج تنقصهما بيانات '
        'مذكورة في آخر كلٍّ منهما، وتُوقَّعان وتُختمان حين تكتملان.', ensure_ascii=False))
    seed(dict(big, todo={'notes': 0, 'write': 0, 'by': {'api': 3}}, counts=dict(room['counts'], missing=3, issue=0)))
    until(pg, "(document.querySelector('#room-send p') || {}).textContent === 'ما بقي في المراجعة لا يصحّحه eBOX بنفسه: ٣ بنود مطلوبة ناقصة تُطلب من مصنّعي المواد الفعالة.'")
    # something eBOX fixes itself: an open note, or an item step 8 writes — the press, as before
    for todo in ({'notes': 1, 'write': 0, 'sign': 1}, {'notes': 0, 'write': 2, 'by': {'api': 1}}):
        seed(dict(room, todo=todo))
        pg.wait_for_selector('#room-send [data-room-fix]')
        assert pg.inner_text('#room-send p') == 'بقي في المراجعة: بند واحد عليه ملاحظات، و٣ بنود مطلوبة ناقصة.'
        assert pg.get_attribute('#room-send [data-room-fix]', 'class') == 'btn primary' and not pg.query_selector('#room-others')
    # what he adds: «حدّث الملف بما أضفت», never the press for nothing
    seed(dict(room, since10=1))
    pg.wait_for_selector('#room-send [data-room-update]')
    assert [b.inner_text() for b in pg.query_selector_all('#room-send .acts button')] == ['حدّث الملف بما أضفت']
    assert not pg.query_selector('#room-others')
    # nothing left at all: no foot
    seed(dict(room, todo={'notes': 0, 'write': 0}, counts=dict(room['counts'], missing=0, issue=0)))
    until(pg, "!document.querySelector('#room-send')")
    # his press answered with nothing to fix (`room fixed` said `same`): the tab's notes say so
    seed(dict(room, fix={'request': 'fx-1', 'at': '2026-12-06T10:00:00Z', 'write': None, 'how': None, 'same': 1}))
    until(pg, "(document.querySelector('#room-notes') || {}).textContent.includes('فلم يُعَد بناء الملف لأجله')")
    line = next(x for x in pg.inner_text('#room-notes').split('\n') if 'فلم يُعَد بناء الملف' in x)
    assert line.startswith('طلبتَ «صحّح ملاحظات المراجعة» ') and line.endswith('، ولم يبقَ في المراجعة ما يصحّحه eBOX بنفسه، فلم يُعَد بناء الملف لأجله.')
    assert 'عالج eBOX ملاحظات المراجعة' not in pg.inner_text('#room-notes')
    pg.set_viewport_size({'width': 390, 'height': 800})
    seed(big)
    until(pg, "!!document.querySelector('#room-others')")
    assert pg.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    from test_formal_arabic import colloquial
    assert not colloquial(pg.inner_text('#room-body'))


def test_his_retry_in_a_steps_own_tab_keeps_his_press(make):
    """A step that failed inside his «صحّح ملاحظات المراجعة»: «أعد المحاولة» in that step's own tab asks again what the press asked —
    that step and the ones after it, with the press's id — as «أعد تصحيح ملاحظات المراجعة» in the review does. On 8/12 it asked the step
    alone: step 10 fell out of the press, the review tab went, and eBOX's round was not asked again. A request left so is mended by the
    same press; «التالي» from a step done in it goes on with it; outside a press, no press's id stays on a step asked again."""
    out, files, _ = ctd_copy()
    U = {'id': 'r-press', 'at': '2026-12-02T10:00:00.000Z', 'began': '2026-12-02T10:00:00.000Z', 'of10': 'r-made-10', 'review': None,
         'write': None, 'fix': 'r-press'}
    rec10 = record(10, tables=[], numbers=[], alerts=[], files=[], package={'verdict': 'not_ready', 'why': 'ينقص ثلاثة بنود.', 'out_of_room': [], 'outputs': [out]})
    failed = lambda rid: record(9, state='failed', request=rid, fault='تعذّر التحقق من الملف الإلكتروني.')     # noqa: E731
    pressed = lambda n, rid: {'id': rid, 'at': U['at'], 'update': U['id']}                                     # noqa: E731
    again = f'أعد تصحيح ملاحظات المراجعة في «مراجعة الملف واستكماله» — الملف «Examplin» ({SID}).'

    def page(a9, a10, rec9, steps=None, **more):
        run = run_of('s10' if a10 else 's9', *range(1, 9), update=U, **more)
        run['asked'].update({'9': a9, '10': a10})
        return make(seed=seeded(run, {**{n: record(n) for n in range(1, 9)}, 9: rec9, 10: rec10, 'room': room_record(out, files), **(steps or {})}))

    def asked_again(pg, was):
        until(pg, "((window.__docs.get('runs/%s') || {}).asked || {})['9'].id !== '%s'" % (SID, was))
        return doc(pg, 'runs/' + SID)

    # in the press: its step 9 failed — asked again with step 10, both with the press's id; the review stays
    pg = page(pressed(9, 'r-p9'), pressed(10, 'r-p10'), failed('r-p9'))
    at(pg, 's10')
    assert tabs(pg)[-1] == 'room'
    pg.click('#tab-s9')
    assert pg.inner_text('#next-step [data-again="9"]') == 'أعد المحاولة'
    pg.click('#next-step [data-again="9"]')
    run = asked_again(pg, 'r-p9')
    a9, a10 = run['asked']['9'], run['asked']['10']
    assert sent(pg)[-1]['text'] == again and run['update'] == U and run['reached'] == 's10'
    assert a9['update'] == a10['update'] == 'r-press' and a10['id'] not in ('r-p10', a9['id'])
    assert run['asked']['8'] == {'id': 'r-made-8', 'at': '2026-12-02T09:00:00.000Z'}
    assert tabs(pg)[-1] == 'room'
    # a request an earlier page left without step 10 (the press lost, the review tab gone): the same press mends it
    pg = page(pressed(9, 'r-p9b'), None, failed('r-p9b'))
    at(pg, 's9')
    assert 'room' not in tabs(pg)
    pg.click('#next-step [data-again="9"]')
    run = asked_again(pg, 'r-p9b')
    assert sent(pg)[-1]['text'] == again and run['asked']['9']['update'] == run['asked']['10']['update'] == 'r-press' and run['reached'] == 's10'
    until(pg, "[...document.querySelectorAll('#tabs button')].some((b) => b.dataset.tab === 'room')")
    # step 9 done in the press, step 10 left out of it: «التالي» asks step 10 in the press
    pg = page(pressed(9, 'r-p9c'), None, record(9, request='r-p9c'))
    at(pg, 's9')
    pg.click('#next-step [data-hand="10"]')
    until(pg, "!!(((window.__docs.get('runs/%s') || {}).asked || {})['10'] || {}).id" % SID)
    run = doc(pg, 'runs/' + SID)
    assert run['asked']['10']['update'] == 'r-press' and run['asked']['9']['id'] == 'r-p9c' and run['reached'] == 's10'
    assert sent(pg)[-1]['text'] == f'نفّذ الخطوة 10 (التقرير) — الملف «Examplin» ({SID}).'
    # outside a press — the one before was served by its step 10 — step 9 asked again carries no press's id
    fid = '3' * 32
    up = {'id': fid, 'name': 'proxy.pdf', 'size': 4096, 'type': 'application/pdf', 'kind': 'pdf', 'at': '2026-12-03T09:00:00.000Z', 'sha256': '0' * 64,
          'slot': 'M1-02', 'ctd': '1.1.2', 'title': 'توكيل ممثل الشركة', 'from': 'شركتك'}
    G = gap_record({fid: {'state': 'placed', 'slot': 'M1-02', 'ctd': '1.1.2', 'item': 'توكيل ممثل الشركة', 'pages': 1, 'word': 'وُضع في بنده'}},
                   request='rmade1', step9='done', after9=1, open_more=0, open=[])
    pg = page(pressed(9, 'r-p9d'), pressed(10, 'r-p10d'), record(9, request='r-p9d'), gaps={fid: up}, supply={'id': 'rmade1', 'at': '2026-12-03T09:01:00.000Z'},
              steps={10: dict(rec10, request='r-p10d'), 'gaps': G})
    at(pg, 's10')
    pg.click('#tab-files')
    pg.wait_for_selector('#fl-gaps:not([hidden])')
    pg.click('#fl-gaps [data-gap-redo]')
    run = asked_again(pg, 'r-p9d')
    assert sent(pg)[-1]['text'] == f'أعد الخطوة 9 (الملف الإلكتروني) — الملف «Examplin» ({SID}).'
    assert run['asked']['9']['update'] is None and run['asked']['10'] is None and run['reached'] == 's9'

# ------------------------------------------------------------------ the page itself
@pytest.mark.parametrize('width', [390, 1280])
def test_no_sideways_scroll_and_the_strip_scrolls_on_a_phone(make, width):
    done = {n: record(n) for n in range(1, 7)}
    pg = make(width=width, seed=seeded(run_of('s7', *range(1, 8)), {**done, 7: step7()}))
    at(pg, 's7')
    for tab in ('s7', 's1', 'files', 'company', 'product'):
        pg.click('#tab-' + tab)
        assert pg.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), tab
    assert pg.evaluate("getComputedStyle(document.querySelector('#tabs')).flexWrap") == ('nowrap' if width == 390 else 'wrap')


def test_dark_theme_and_a_view_without_the_store(make):
    pg = make(dark=True, seed=seeded(run_of('s1', 1), {1: record(1)}))
    at(pg, 's1')
    assert pg.evaluate("getComputedStyle(document.body).backgroundColor") == 'rgb(15, 21, 19)'
    bare = make(bare=True)                                                 # no runtime at all: the sheet is still a form, and says why nothing is kept
    fill_product(bare)
    bare.click('#next-product button[data-next]')
    bare.wait_for_selector('#next-product .msg.bad')
    assert 'لا يُحفظ شيء في هذا العرض' in bare.inner_text('#next-product .msg') and tabs(bare) == ['track', 'product']


def test_a_new_sheet_is_a_new_dossier_and_a_saved_one_brings_its_tabs(make):
    pg = make(seed=seeded(run_of('s2', 1, 2), {1: record(1), 2: record(2)}))
    at(pg, 's2')
    pg.click('#tab-product')
    pg.click('#new')
    until(pg, "document.querySelectorAll('#tabs button').length === 2")
    assert pg.input_value('#f-name') == ''
    pg.click('#saved-list .sv')
    until(pg, "document.querySelectorAll('#tabs button').length === 6")
    pg.click('#tab-s2')
    assert pg.inner_text('#step-h') == 'الخطوة ٢ — المكرر' and pg.get_attribute('#step-state', 'data-state') == 'done'
    assert pg.evaluate('window.__subs') == 5                               # sheets, companies, reads, runs, and one dossier's steps at a time


# ------------------------------------------------------------------ a new sheet is a new dossier: nothing of the one before stays
def in_view(pg, sel):
    return pg.evaluate("(s) => { const r = document.querySelector(s).getBoundingClientRect(); return r.height > 0 && r.top >= 0 && r.bottom <= window.innerHeight; }", sel)


def test_a_new_sheet_leaves_nothing_of_the_dossier_that_was_open(make, tmp_path):
    pg = make(seed=seeded(run_of('s2', 1, 2), {1: record(1), 2: record(2)}), hash='#files')
    at(pg, 'files')
    pg.fill('#fl-link', 'https://drive.google.com/drive/folders/FOLDERmadeup09')        # typed for this dossier, not yet listed
    pg.click('#tab-product')
    pg.set_input_files('#paper', str(made_pdf(tmp_path / 'paper.pdf')))                  # a paper chosen for this dossier, not yet read
    pg.wait_for_selector('#files li')
    pg.fill('#drive-link', 'https://drive.google.com/file/d/FILEmadeup0001/view')
    assert pg.input_value('#cf-name_ar') == 'شركة المثال للأدوية'                         # its company is open in its tab
    before = pg.evaluate('window.__writes.length')
    pg.click('#new')
    until(pg, "document.querySelectorAll('#tabs button').length === 2")
    assert 'ورقة جديدة فارغة' in pg.inner_text('#save-msg') and 'الملف السابق باقٍ' in pg.inner_text('#save-msg')
    assert pg.input_value('#f-name') == '' and pg.input_value('#f-applicant') == '' and pg.input_value('#f-substances-0-name') == ''
    assert not pg.query_selector('form[data-t=product] input[type=radio]:checked')
    assert pg.inner_text('#state') == 'ورقة جديدة' and pg.inner_text('#cstate') == 'ورقة جديدة'
    assert pg.input_value('#cf-name_ar') == '' and pg.input_value('#cf-signer-name_ar') == ''      # the company of the dossier he left is not carried over
    assert not pg.query_selector('#files li') and pg.input_value('#drive-link') == '' and pg.input_value('#fl-link') == ''
    assert not pg.query_selector('#saved-list .sv.on') and pg.query_selector('#saved-list .sv')   # the one before stays saved, and is not the open one
    assert pg.evaluate('window.__writes.length') == before                                # a new sheet writes nothing, and takes nothing away
    assert doc(pg, 'sheets/' + SID)['name'] == 'Examplin' and doc(pg, 'runs/' + SID)['reached'] == 's2'
    fill_product(pg)
    pg.fill('#f-name', 'Otherin')
    pg.click('#next-product button[data-next]')
    at(pg, 'company')
    assert tabs(pg) == ['track', 'product', 'company']
    assert pg.input_value('#cf-name_ar') == '' and pg.inner_text('#cstate') == 'ورقة جديدة'       # the new dossier's company is his to choose
    assert not pg.query_selector('#next-company .msg') or pg.inner_text('#next-company .msg') == ''
    pg.click('#tab-product')
    pg.click('#saved-list .sv:has-text("Examplin")')                       # the dossier before, opened again: its own tabs and its own company
    until(pg, "document.querySelectorAll('#tabs button').length === 6")
    assert pg.input_value('#f-name') == 'Examplin' and pg.input_value('#cf-name_ar') == 'شركة المثال للأدوية'
    pg.click('#saved-list .sv:has-text("Otherin")')                        # and the new one again: no company of the other one in it
    until(pg, "document.querySelectorAll('#tabs button').length === 3")
    assert pg.input_value('#f-name') == 'Otherin' and pg.input_value('#cf-name_ar') == ''


def test_unsaved_edits_are_asked_about_beside_the_button_and_can_be_kept(make):
    pg = make(seed=seeded(run_of('s2', 1, 2), {1: record(1), 2: record(2)}), hash='#product')
    at(pg, 'product')
    pg.set_viewport_size({'width': 1280, 'height': 700})
    pg.fill('#f-applicant', 'Changed Pharma')
    pg.evaluate('window.scrollTo(0, document.body.scrollHeight)')
    y = pg.evaluate('window.scrollY')
    pg.click('#new')
    pg.wait_for_selector('#ask:not([hidden])')
    assert pg.evaluate("!!document.querySelector('form[data-t=product] .foot #ask')") and in_view(pg, '#ask')    # asked where he pressed, in view
    assert pg.evaluate('window.scrollY') == y and 'بيانات المستحضر' in pg.inner_text('#ask-t')
    assert pg.input_value('#f-applicant') == 'Changed Pharma' and len(tabs(pg)) == 6      # nothing is dropped before his answer
    pg.click('#ask-no')
    assert pg.is_hidden('#ask') and pg.input_value('#f-applicant') == 'Changed Pharma'
    pg.click('#new')
    pg.click('#ask-save')                                                  # his edits kept first, then the new sheet
    until(pg, "document.querySelectorAll('#tabs button').length === 2")
    assert doc(pg, 'sheets/' + SID)['applicant'] == 'Changed Pharma' and pg.input_value('#f-applicant') == '' and pg.is_hidden('#ask')
    pg.click('#saved-list .sv')
    until(pg, "document.querySelectorAll('#tabs button').length === 6")
    pg.fill('#f-applicant', 'Dropped Pharma')
    pg.click('#tab-company')
    pg.fill('#cf-cr', '12345')                                             # the company sheet of this dossier has an edit too
    pg.click('#tab-product')
    pg.click('#new')
    pg.wait_for_selector('#ask:not([hidden])')
    assert 'بيانات المستحضر وبيانات الشركة' in pg.inner_text('#ask-t')
    pg.click('#ask-go')                                                    # left without them, by his word
    until(pg, "document.querySelectorAll('#tabs button').length === 2")
    assert doc(pg, 'sheets/' + SID)['applicant'] == 'Changed Pharma' and doc(pg, 'companies/' + CID)['cr'] == ''
    assert pg.input_value('#f-applicant') == '' and pg.input_value('#cf-cr') == '' and pg.inner_text('#cstate') == 'ورقة جديدة'
    pg.reload()                                                            # and no draft of the dossier he left comes back
    pg.wait_for_selector('#saved-list .sv', state='attached')
    pg.wait_for_timeout(300)
    assert pg.input_value('#f-name') == '' and pg.input_value('#cf-cr') == '' and tabs(pg) == ['track', 'product']


def test_a_saved_sheet_opened_over_unsaved_edits_asks_beside_the_list(make):
    seed = seeded(run_of('company'))
    seed['sheets/s-20261203-made02'] = dict(SHEET, name='Secondin', updated='2026-12-01T09:00:00.000Z')
    pg = make(seed=seed, hash='#product')
    at(pg, 'product')
    name = pg.input_value('#f-name')
    other = 'Secondin' if name == 'Examplin' else 'Examplin'
    pg.fill('#f-holder', 'An edit')
    pg.click(f'#saved-list .sv:has-text("{other}")')
    pg.wait_for_selector('#ask:not([hidden])')
    assert pg.evaluate("document.querySelector('#ask').nextElementSibling.id") == 'saved-list' and pg.input_value('#f-name') == name
    pg.click('#ask-go')
    until(pg, f"document.querySelector('#f-name').value === '{other}'")
    assert pg.input_value('#f-holder') == '' and pg.is_hidden('#ask')
    pg.click('#tab-product')
    pg.fill('#f-holder', 'Another edit')
    pg.click(f'#saved-list .sv:has-text("{name}")')
    pg.wait_for_selector('#ask:not([hidden])')
    pg.fill('#f-holder', 'Another edit, still his')                        # he goes on working instead of answering
    assert pg.is_visible('#ask')
    pg.click('#ask-no')
    assert pg.input_value('#f-name') == other and pg.input_value('#f-holder') == 'Another edit, still his'


def test_a_new_company_sheet_clears_only_the_company(make):
    pg = make(seed=seeded(run_of('files')), hash='#company')
    at(pg, 'company')
    pg.click('#cnew')
    until(pg, "document.querySelector('#cf-name_ar').value === ''")
    assert 'ورقة شركة جديدة فارغة' in pg.inner_text('#csave-msg') and 'الشركة السابقة باقية' in pg.inner_text('#csave-msg')
    assert tabs(pg) == ['track', 'product', 'company', 'files'] and pg.input_value('#f-name') == 'Examplin'      # the dossier is as it was
    assert doc(pg, 'runs/' + SID)['company'] == CID and doc(pg, 'companies/' + CID)['name_ar'] == 'شركة المثال للأدوية'


# ------------------------------------------------------------------ files for the items still missing («ملفات البنود الناقصة»)
def gap_record(entries, **more):
    """Their record as steps/driver.py `gaps <dir> view` writes it (runs/<sheet id>/steps/gaps)."""
    return dict({'key': 'gaps', 'at': '2026-12-03T10:00:00.000Z', 'request': None, 'step9': 'waiting', 'entries': entries, 'after9': 0}, **more)


def chooser(pg, where, *files):
    """His files given through the picker a button opens: whether it takes several."""
    with pg.expect_file_chooser() as fc:
        (pg.locator(where) if isinstance(where, str) else where).click()
    many = fc.value.is_multiple()
    fc.value.set_files([str(f) for f in files])
    return many


def gaps_now(pg):
    return {k: x for k, x in (doc(pg, 'runs/' + SID).get('gaps') or {}).items() if x}       # a key set to null is taken away by the store


def test_an_item_he_is_to_provide_takes_his_file_and_what_claude_made_of_it_shows_beside_it(make, tmp_path):
    """His words of 2/12: «اربط ما بين … اضافه ملفات اخري لسد اي ملفات ناقصه … و اظهار النتايج لليوزر». After the first assessment each
    item he is to provide has its place in the files tab for its file; a file whose item he does not know goes under «ملف لبند آخر».
    They go to eBOX together, and what eBOX made of each shows beside it."""
    done = {n: record(n) for n in range(1, 7)}
    pg = make(seed=seeded(run_of('s7', *range(1, 8)), {**done, 7: step7()}))
    at(pg, 's7')
    pg.click('#assess-gaps [data-goto=files]')
    at(pg, 'files')
    assert pg.is_visible('#fl-gaps') and pg.inner_text('#fl-gaps-h') == 'ملفات البنود الناقصة'
    heads = pg.evaluate("[...document.querySelectorAll('#fl-gap-list li.src')].map((x) => x.querySelector('div').firstChild.textContent)")
    assert heads == ['شركتك', 'هيئة الدواء في بلد المنشأ', 'Example API Co.', 'ملف لبند آخر']          # by who issues it, as the assessment
    slots = pg.evaluate("[...document.querySelectorAll('#fl-gap-list [data-gap-item]')].map((x) => x.dataset.gapItem)")
    assert slots == ['M1-02', 'M1-05', 'M3.S@Examplinol|Example API Co. (IN)']     # not what the program writes, nor what is there
    assert pg.is_disabled('#fl-gaps [data-gap-send]')
    cert = made_pdf(tmp_path / 'certificate.pdf')
    assert chooser(pg, '[data-gap-add="M1-05"]', cert) is False                  # an item takes one file
    pg.wait_for_selector('#fl-gap-list li[data-gap]')
    run = doc(pg, 'runs/' + SID)
    (fid, e), = run['gaps'].items()
    assert (e['slot'], e['ctd'], e['title'], e['from']) == ('M1-05', '1.2.1', 'شهادة المستحضر الصيدلاني', 'هيئة الدواء في بلد المنشأ')
    assert e['id'] == fid and e['name'] == 'certificate.pdf' and e['sha256'] == hashlib.sha256(cert.read_bytes()).hexdigest() and e['at']
    assert stored(pg, fid) == cert.read_bytes() and 'supply' not in run and run['source'] == run_of('s7')['source']   # his other files as they were
    row = '#fl-gap-list li[data-gap="%s"]' % fid
    assert pg.get_attribute(row, 'data-state') == 'new' and 'لم يُرسل بعد' in pg.inner_text(row)
    assert pg.evaluate("(id) => document.querySelector('[data-gap-item=\"M1-05\"]').nextElementSibling.dataset.gap === id", fid)    # under its item
    assert 'رُفع ملف واحد' in pg.inner_text('#fl-gaps [data-msg=gaps]')
    letter, table = tmp_path / 'letter.docx', tmp_path / 'table.xlsx'
    letter.write_bytes(b'PK\x03\x04 a made-up letter ' + bytes(range(256)) * 4)
    table.write_bytes(b'PK\x03\x04 a made-up table ' + bytes(range(256)) * 4)
    assert chooser(pg, '#fl-gap-list [data-gap-other] [data-gap-add]', letter, table) is True       # several, each placed by eBOX
    until(pg, "document.querySelectorAll('#fl-gap-list li[data-gap]').length === 2")
    msg = pg.inner_text('#fl-gaps [data-msg=gaps]')
    assert 'رُفع ملف واحد' in msg and '«table.xlsx»: نوع لا يصير مستندًا في الملف: قدّمه PDF، أو صورة PNG أو JPEG، أو ملف Word.' in msg
    wid = next(k for k, x in gaps_now(pg).items() if x['name'] == 'letter.docx')
    w = gaps_now(pg)[wid]
    assert w['slot'] is None and 'title' not in w and [p['asset'] for p in w['parts']] == [wid]     # a Word file, carried inside a PDF
    assert pg.evaluate("(id) => document.querySelector('[data-gap-other]').nextElementSibling.dataset.gap === id", wid)
    assert chooser(pg, '[data-gap-add="M1-05"]', cert) is False                  # the same file for the same item is not uploaded twice
    pg.wait_for_selector('#fl-gaps [data-msg=gaps]:has-text("«certificate.pdf» مرفوع من قبل لهذا البند")')
    assert len(pg.evaluate('window.__uploads')) == 2
    # sent together: eBOX is told, and the run document says which files the send carries
    assert pg.inner_text('#fl-gaps [data-gap-send]') == 'أرسل الملفات إلى eBOX (٢)'
    pg.click('#fl-gaps [data-gap-send]')
    until(pg, "!!(window.__docs.get('runs/%s') || {}).supply" % SID)
    sup = doc(pg, 'runs/' + SID)['supply']
    assert [x['text'] for x in sent(pg)] == [f'أضفتُ ملفات لبنود ناقصة — الملف «Examplin» ({SID}).']
    assert re.fullmatch(r'r[0-9a-z]+', sup['id']) and sup['at'] >= max(x['at'] for x in gaps_now(pg).values())
    pg.wait_for_selector('#fl-gaps-wait')
    assert pg.get_attribute(row, 'data-state') == 'sent' and 'أُرسل إلى eBOX' in pg.inner_text(row) and pg.is_disabled('#fl-gaps [data-gap-send]')
    # eBOX's answer: the certificate waits for step 9, the letter is not for an item of this dossier, and why
    why = 'ليس مستندًا لبند ناقص في هذا الملف: صفحاته مذكرة داخلية.'
    pg.evaluate('([p, d]) => window.__seed(p, d)', [f'runs/{SID}/steps/gaps', gap_record({
        fid: {'state': 'waiting', 'slot': 'M1-05', 'ctd': '1.2.1', 'item': 'شهادة المستحضر الصيدلاني', 'pages': 2, 'word': 'قُبل: يدخل بنده مع الخطوة ٩'},
        wid: {'state': 'refused', 'note': why, 'word': 'لم يُوضع'}}, request=sup['id'])])
    until(pg, "document.querySelector('#fl-gap-list li[data-gap=\"%s\"]').dataset.state === 'waiting'" % fid)
    assert 'قُبل: يدخل بنده مع الخطوة ٩' in pg.inner_text(row) and 'صفحتان' in pg.inner_text(row) and not pg.query_selector('#fl-gaps-wait')
    wrow = '#fl-gap-list li[data-gap="%s"]' % wid
    assert pg.get_attribute(wrow, 'data-state') == 'refused' and why in pg.inner_text(wrow) and 'لم يُوضع' in pg.inner_text(wrow)
    pg.click(wrow + ' [data-ungap]')                                          # what was not placed is taken out, and out of the page's store
    until(pg, "!document.querySelector('#fl-gap-list li[data-gap=\"%s\"]')" % wid)
    assert list(gaps_now(pg)) == [fid] and pg.evaluate('window.__deleted') == [wid]
    # an item named with dots and spaces takes its file as well; on a phone the section does not widen the page
    photo = tmp_path / 'photo.png'
    photo.write_bytes(b'\x89PNG\r\n\x1a\n a made-up picture')
    assert chooser(pg, pg.locator('#fl-gap-list [data-gap-item] [data-gap-add]').nth(2), photo) is False
    until(pg, "document.querySelectorAll('#fl-gap-list li[data-gap]').length === 2")
    assert [x['slot'] for x in gaps_now(pg).values() if x['name'] == 'photo.png'] == ['M3.S@Examplinol|Example API Co. (IN)']
    assert pg.inner_text('#fl-gaps [data-gap-send]') == 'أرسل الملفات إلى eBOX (١)'
    pg.set_viewport_size({'width': 390, 'height': 800})
    assert pg.evaluate('document.documentElement.scrollWidth <= window.innerWidth')


def test_once_the_dossier_is_built_the_list_is_what_is_still_missing_and_step_9_takes_his_files_in(make):
    fid = '3' * 32
    up = {'id': fid, 'name': 'proxy.pdf', 'size': 4096, 'type': 'application/pdf', 'kind': 'pdf', 'at': '2026-12-03T09:00:00.000Z', 'sha256': '0' * 64,
          'slot': 'M1-02', 'ctd': '1.1.2', 'title': 'توكيل ممثل الشركة', 'from': 'شركتك'}
    G = gap_record({fid: {'state': 'placed', 'slot': 'M1-02', 'ctd': '1.1.2', 'item': 'توكيل ممثل الشركة', 'note': 'أُصلح رأس الملف.', 'pages': 1, 'word': 'وُضع في بنده'}},
                   request='rmade1', step9='done', after9=1, open_more=0,
                   open=[{'slot': 'M1-05', 'ctd': '1.2.1', 'title': 'شهادة المستحضر الصيدلاني', 'from': 'هيئة الدواء في بلد المنشأ', 'kind': 'authority'}])
    run = run_of('s10', *range(1, 11), gaps={fid: up}, supply={'id': 'rmade1', 'at': '2026-12-03T09:01:00.000Z'})
    pg = make(seed=seeded(run, {**{n: record(n) for n in range(1, 11)}, 'gaps': G}))
    at(pg, 's10')
    pg.click('#tab-files')
    pg.wait_for_selector('#fl-gaps:not([hidden])')
    assert pg.evaluate("[...document.querySelectorAll('#fl-gap-list [data-gap-item]')].map((x) => x.dataset.gapItem)") == ['M1-05']   # the record's list
    row = '#fl-gap-list li[data-gap="%s"]' % fid
    text = pg.inner_text(row)
    assert pg.get_attribute(row, 'data-state') == 'placed' and 'وُضع في بنده' in text and 'بنده: 1.1.2 — توكيل ممثل الشركة' in text and 'أُصلح رأس الملف.' in text
    assert not pg.query_selector(row + ' [data-ungap]')                     # in the dossier now: taken out only through eBOX
    assert 'وُضع ملف واحد في بنوده بعد بناء الملف' in pg.inner_text('#fl-gaps-after') and pg.is_disabled('#fl-gaps [data-gap-send]')
    pg.click('#fl-gaps [data-gap-redo]')                                     # into the outputs: step 9 again
    at(pg, 's9')
    run = doc(pg, 'runs/' + SID)
    assert run['asked']['9']['id'] != 'r-made-9' and run['asked']['10'] is None and run['reached'] == 's9'
    assert sent(pg)[-1]['text'] == f'أعد الخطوة 9 (الملف الإلكتروني) — الملف «Examplin» ({SID}).'


# ------------------------------------------------------------------ a dossier cancelled: everything the page holds for it, and nothing else
SID2 = 's-20261203-made02'
A_UP, A_RES, A_PART, A_KEPT, A_BOTH, A_STAMP, A_OTHER = (c * 32 for c in 'abcdef1')            # A_UP: the upload run_of gives a dossier
A_GAP, A_GAP2 = '4' * 32, '5' * 32                                                        # a file he gave for an item still missing, in two parts


def two_dossiers():
    """A dossier at its last step — his upload, the steps' records, its results and package, what was kept of it — beside another
    dossier whose record points at one of the same files, and a company's sheet with its stamp."""
    last = record(10, files=[{'title': 'التقرير', 'group': 'reports', 'asset': A_RES}, {'title': 'الملخص', 'group': 'reports', 'asset': A_BOTH}],
                  package={'verdict': 'not_ready', 'outputs': [{'key': 'ctd', 'title': 'CTD', 'filename': 'ctd.zip', 'bytes': 10,
                                                                'parts': [{'asset': A_PART, 'offset': 0, 'length': 10}]}]})
    gap = {'id': A_GAP, 'name': 'letter.docx', 'size': 40, 'type': '', 'kind': 'word', 'at': '2026-12-03T09:00:00.000Z', 'slot': None,
           'parts': [{'asset': A_GAP, 'offset': 900, 'length': 20, 'sha256': '0' * 64}, {'asset': A_GAP2, 'offset': 900, 'length': 20, 'sha256': '1' * 64}]}
    seed = seeded(run_of('s10', *range(1, 11), gaps={A_GAP: gap}), {**{n: record(n) for n in range(1, 10)}, 10: last})
    seed['kept/' + SID] = {'kind': 'made-up', 'asset': A_KEPT, 'sha256': '0' * 64}
    seed['companies/' + CID] = dict(COMPANY, stamp={'id': A_STAMP, 'name': 'stamp.png', 'type': 'image/png', 'size': 10})
    seed['sheets/' + SID2] = dict(SHEET, name='Otherin', updated='2026-11-30T08:00:00.000Z')
    seed['runs/' + SID2] = dict(run_of('s10', *range(1, 11)), sheet=SID2, name='Otherin', updated='2026-11-30T09:00:00.000Z',
                                source={'drive': None, 'files': [], 'uploads': [{'id': A_OTHER, 'name': 'other.pdf', 'size': 9, 'type': 'application/pdf'}]})
    seed[f'runs/{SID2}/steps/10'] = record(10, files=[{'title': 'الملخص', 'group': 'reports', 'asset': A_BOTH}])
    seed['kept/' + SID2] = {'kind': 'made-up', 'asset': '2' * 32, 'sha256': '0' * 64}
    return seed


def of(pg, sid):
    return pg.evaluate("(sid) => [...window.__docs.keys()].filter((p) => p.split('/').includes(sid)).sort()", sid)


# ---- the life-cycle he asked for on 11/12 (open · close · delete · restore · generate): «احذف الملف» moves a dossier to the Trash,
# «استرجِع» brings it back whole, «احذف نهائيًا» erases it for good, «أغلق الملف» puts it away, «كرِّر الملف» generates an independent copy.
def to_trash(pg):
    """«احذف الملف» on the open dossier, then «نعم، انقله إلى السلة»: a soft delete — it leaves his lists, all its data kept."""
    pg.click('#cancel')
    pg.wait_for_selector('#cancel-ask:not([hidden])')
    pg.click('#cancel-yes')
    pg.wait_for_selector('#save-msg.ok')


def open_trash(pg):
    """Open «الرئيسية» then «سلة المحذوفات» (there must be something in the Trash)."""
    if pg.is_hidden('#bar-list'):
        pg.click('#bar-home')
    pg.wait_for_selector('#bar-list:not([hidden])')
    pg.wait_for_selector('#pm-trash:not([hidden])')           # the snapshot has settled the trashed file into the list
    if pg.get_attribute('#pm-trash', 'aria-pressed') != 'true':
        pg.click('#pm-trash')
    until(pg, "(document.querySelector('#pm-files-h') || {}).textContent === 'سلة المحذوفات'")


def erase_forever(pg, sid):
    """In the Trash: «احذف نهائيًا» then «نعم، امحُه نهائيًا» — the real, irreversible erase."""
    pg.click(f'#bar-items [data-forever="{sid}"]')
    pg.click(f'#bar-items [data-forever-yes="{sid}"]')


def trash_names(pg):
    return pg.evaluate("[...document.querySelectorAll('#bar-items .tr-info b')].map((b) => b.textContent)")


def test_a_dossier_moved_to_the_trash_keeps_all_its_data_and_leaves_his_lists(make):
    pg = make(seed=two_dossiers())
    at(pg, 's10')
    other, keep = of(pg, SID2), of(pg, SID)
    pg.click('#tab-product')
    pg.set_viewport_size({'width': 1280, 'height': 700})
    pg.click('#cancel')
    pg.wait_for_selector('#cancel-ask:not([hidden])')
    assert in_view(pg, '#cancel-ask') and pg.evaluate("document.activeElement.id") == 'cancel-no'       # asked where he pressed; «لا» is the one at hand
    said = pg.inner_text('#cancel-t')
    assert '«Examplin»' in said and 'سلة المحذوفات' in said and 'تبقى بياناته' in said and 'تسترجعه' in said   # the Trash, not a final delete
    pg.click('#cancel-no')                                                   # not moved: nothing changed, nobody told
    assert pg.is_hidden('#cancel-ask') and of(pg, SID) == keep and sent(pg) == [] and pg.evaluate('window.__deleted') == []
    pg.click('#cancel')
    pg.click('#cancel-yes')
    pg.wait_for_selector('#save-msg.ok')
    assert 'نُقل الملف «Examplin» إلى سلة المحذوفات' in pg.inner_text('#save-msg')
    assert of(pg, SID) == keep and sent(pg) == [] and pg.evaluate('window.__deleted') == [] and pg.evaluate('window.__gone') == []   # every document kept, nobody told, nothing erased
    assert of(pg, SID2) == other and doc(pg, 'companies/' + CID)['stamp']['id'] == A_STAMP          # the other dossier and the company's sheet as they were
    assert tabs(pg) == ['track', 'product'] and pg.input_value('#f-name') == '' and pg.input_value('#cf-name_ar') == ''
    assert pg.is_hidden('#cancel') and pg.inner_text('#state') == 'ورقة جديدة'                      # the open sheet is new now
    assert pg.evaluate("[...document.querySelectorAll('#saved-list .sv b')].map((b) => b.textContent)") == ['Otherin']   # gone from his files
    open_trash(pg)
    assert trash_names(pg) == ['Examplin']                                   # it is in the Trash, whole


def test_erasing_a_dossier_for_good_from_the_trash_takes_everything_the_page_held_for_it(make):
    pg = make(seed=two_dossiers())
    at(pg, 's10')
    other = of(pg, SID2)
    pg.click('#tab-product')
    to_trash(pg)                                                             # soft first: it must be in the Trash before it can be erased
    open_trash(pg)
    pg.click(f'#bar-items [data-forever="{SID}"]')                           # «احذف نهائيًا» asks once before the irreversible step
    assert 'لا يمكن استرجاعه' in pg.inner_text('#bar-items .tr-warn') and sent(pg) == [] and pg.evaluate('window.__deleted') == []
    pg.click(f'#bar-items [data-forever-yes="{SID}"]')
    pg.wait_for_selector('#bar-items .msg.ok')
    done = pg.inner_text('#bar-items .msg')
    assert 'مُحي الملف «Examplin» نهائيًا' in done and 'أُبلغ eBOX' in done and 'بيانات الشركة باقية' in done
    assert of(pg, SID) == []                                               # its sheet, its run, each step's record, what was kept of it
    assert sorted(pg.evaluate('window.__deleted')) == sorted([A_UP, A_RES, A_PART, A_KEPT, A_GAP, A_GAP2])    # its own files; not the one the other dossier shows
    assert of(pg, SID2) == other and doc(pg, 'companies/' + CID)['stamp']['id'] == A_STAMP          # the other dossier and the company's sheet as they were
    gone = pg.evaluate('window.__gone')
    assert gone[-1] == 'sheets/' + SID and gone[-2] == 'runs/' + SID       # the sheet last: an erase cut short is still in the Trash
    told = sent(pg)
    assert len(told) == 1 and told[0]['text'].startswith('ألغيتُ هذا الملف') and told[0]['text'].endswith(f'الملف «Examplin» ({SID}).')
    assert trash_names(pg) == []                                           # the Trash is empty now
    pg.click('#pm-trash')                                                  # back to «ملفاتك»: the other dossier is there, whole
    assert listed_ids(pg) == [SID2]


def test_a_sheet_that_never_began_is_erased_and_nobody_is_told(make):
    pg = make(seed=seeded())
    pg.click('#saved-list .sv')
    until(pg, "document.querySelector('#f-name').value === 'Examplin'")
    assert pg.is_visible('#cancel')
    to_trash(pg)
    assert len(of(pg, SID)) == 1 and pg.is_hidden('#cancel')               # soft: the lone sheet is kept, the open sheet is new
    pg.fill('#f-name', 'A new one')                                        # a sheet not saved yet has nothing to move
    assert pg.is_hidden('#cancel')
    open_trash(pg)
    erase_forever(pg, SID)
    pg.wait_for_selector('#bar-items .msg.ok')
    msg = pg.inner_text('#bar-items .msg')
    assert 'مُحي الملف «Examplin» نهائيًا' in msg and 'eBOX' not in msg    # it never woke eBOX, so it is not told
    assert of(pg, SID) == [] and sent(pg) == [] and pg.evaluate('window.__deleted') == []
    assert doc(pg, 'companies/' + CID)['name_ar'] == 'شركة المثال للأدوية'


def test_an_erase_cut_short_is_finished_by_the_same_button(make):
    pg = make(seed=two_dossiers(), init="window.__deleteFail = 'runs/%s/steps/7';" % SID)
    at(pg, 's10')
    pg.click('#tab-product')
    to_trash(pg)                                                             # soft first, then try to erase it for good
    open_trash(pg)
    pg.click(f'#bar-items [data-forever="{SID}"]')
    pg.click(f'#bar-items [data-forever-yes="{SID}"]')
    pg.wait_for_selector('#bar-items .msg.bad')
    msg = pg.inner_text('#bar-items .msg')
    assert 'لم يكتمل محو الملف' in msg and 'اضغط «احذف نهائيًا» مرة أخرى' in msg
    assert doc(pg, 'sheets/' + SID)['trashed']['at'] and doc(pg, 'runs/' + SID)['cancelled']['at']    # still in the Trash, and marked for eBOX's session
    assert trash_names(pg) == ['Examplin']                                   # it did not leave the Trash
    pg.evaluate('window.__deleteFail = null')
    pg.click(f'#bar-items [data-forever-yes="{SID}"]')                        # the warning is still shown: the same button finishes it
    pg.wait_for_selector('#bar-items .msg.ok')
    assert of(pg, SID) == [] and len(of(pg, SID2)) == 4 and len(sent(pg)) == 2


def test_an_erase_cut_short_stays_in_the_trash_until_it_is_finished(make):
    # a dossier whose erase did not finish: trashed, its run marked cancelled, some of its docs still in the store
    run = dict(run_of('s2', 1, 2), cancelled={'at': '2026-12-03T09:00:00.000Z'})
    seed = seeded(run, {1: record(1), 2: record(2)})
    seed['sheets/' + SID] = dict(SHEET, trashed={'at': '2026-12-03T09:00:00.000Z'})
    pg = make(seed=seed)
    pg.wait_for_selector('#saved-list')
    assert pg.evaluate("[...document.querySelectorAll('#saved-list .sv b')].map((b) => b.textContent)") == []   # not in his files
    open_trash(pg)
    assert trash_names(pg) == ['Examplin']
    erase_forever(pg, SID)
    pg.wait_for_selector('#bar-items .msg.ok')
    assert of(pg, SID) == []


def test_an_erase_he_did_not_let_the_page_send_deletes_nothing(make):
    pg = make(seed=two_dossiers(), init="window.__sendFail = 'consent_required';")
    at(pg, 's10')
    pg.click('#tab-product')
    to_trash(pg)
    open_trash(pg)
    pg.click(f'#bar-items [data-forever="{SID}"]')
    pg.click(f'#bar-items [data-forever-yes="{SID}"]')
    pg.wait_for_selector('#bar-items .msg.bad')                            # he has not let the page comment in his name yet: said, nothing deleted
    assert 'لم يُرسل' in pg.inner_text('#bar-items .msg')
    assert len(of(pg, SID)) == 13 and 'cancelled' not in doc(pg, 'runs/' + SID) and pg.evaluate('window.__deleted') == []
    assert trash_names(pg) == ['Examplin']                                 # still in the Trash, untouched
    pg.click(f'#bar-items [data-forever-yes="{SID}"]')                      # allowed now: the same press goes through
    pg.wait_for_selector('#bar-items .msg.ok')
    assert of(pg, SID) == [] and len(sent(pg)) == 1


def test_an_erase_with_no_session_of_claude_goes_through_and_says_where_to_say_it(make):
    pg = make(seed=two_dossiers(), init="window.__canSend = 'no_session';")
    at(pg, 's10')
    pg.click('#tab-product')
    to_trash(pg)
    open_trash(pg)
    erase_forever(pg, SID)
    pg.wait_for_selector('#bar-items .msg.ok')
    assert 'قل له في المحادثة: «ألغِ الملف Examplin»' in pg.inner_text('#bar-items .msg')
    assert of(pg, SID) == [] and sent(pg) == []


def test_moving_to_the_trash_asks_first_about_unsaved_edits_of_the_company_sheet(make):
    pg = make(seed=seeded(run_of('files')), hash='#company')
    at(pg, 'company')
    pg.fill('#cf-cr', '12345')
    pg.click('#tab-product')
    pg.click('#cancel')
    pg.click('#cancel-yes')
    pg.wait_for_selector('#ask:not([hidden])')
    assert 'بيانات الشركة' in pg.inner_text('#ask-t') and pg.is_hidden('#cancel-ask') and len(of(pg, SID)) == 2
    pg.click('#ask-save')                                                  # the company's edit is kept first, then the dossier moves to the Trash
    pg.wait_for_selector('#save-msg.ok')
    assert len(of(pg, SID)) == 2 and doc(pg, 'companies/' + CID)['cr'] == '12345'   # soft: its documents are kept, the company's edit saved
    assert pg.evaluate('window.__deleted') == [] and sent(pg) == []
    open_trash(pg)                                                         # now erase it for good
    erase_forever(pg, SID)
    pg.wait_for_selector('#bar-items .msg.ok')
    assert of(pg, SID) == [] and pg.evaluate('window.__deleted') == [A_UP] and sent(pg) == []


def test_a_view_that_cannot_delete_files_erases_nothing_but_can_still_use_the_trash(make):
    pg = make(seed=two_dossiers(), without=('assets',))
    at(pg, 's10')
    pg.click('#tab-product')
    to_trash(pg)                                                           # a soft delete touches no file store: it still moves to the Trash
    assert len(of(pg, SID)) == 13
    open_trash(pg)
    erase_forever(pg, SID)
    pg.wait_for_selector('#bar-items .msg.bad')
    assert 'غير متاح في هذا العرض' in pg.inner_text('#bar-items .msg') and len(of(pg, SID)) == 13 and sent(pg) == []


def test_a_file_restored_from_the_trash_comes_back_whole(make):
    pg = make(seed=two_dossiers())
    at(pg, 's10')
    keep = of(pg, SID)
    pg.click('#tab-product')
    to_trash(pg)
    open_trash(pg)
    assert trash_names(pg) == ['Examplin']
    pg.click(f'#bar-items [data-restore="{SID}"]')
    pg.wait_for_selector('#bar-items .msg.ok')
    assert 'استُرجع «Examplin»' in pg.inner_text('#bar-items .msg') and trash_names(pg) == []     # out of the Trash
    assert of(pg, SID) == keep and doc(pg, 'sheets/' + SID).get('trashed') is None               # every document as it was, the marker gone
    assert pg.evaluate('window.__deleted') == [] and sent(pg) == []
    pg.click('#pm-trash')                                                  # back to «ملفاتك»: it is listed again
    assert set(listed_ids(pg)) == {SID, SID2}
    pg.click(f'#bar-items [data-bar-open="{SID}"]')                        # and it opens whole, at its review
    at(pg, 's10')
    assert pg.input_value('#f-name') == 'Examplin'


def test_closing_a_file_puts_it_away_untouched_and_opens_a_new_sheet(make):
    pg = make(seed=two_dossiers())
    at(pg, 's10')
    keep, before = of(pg, SID), pg.evaluate('window.__writes.length')
    pg.click('#tab-product')
    assert pg.is_visible('#close-file')
    pg.click('#close-file')
    pg.wait_for_selector('#save-msg.ok')
    assert 'أُغلق الملف «Examplin»' in pg.inner_text('#save-msg')
    assert tabs(pg) == ['track', 'product'] and pg.input_value('#f-name') == '' and open_tab(pg) == 'product'
    assert of(pg, SID) == keep and pg.evaluate('window.__writes.length') == before and sent(pg) == []   # nothing written, nothing erased, nobody told
    pg.click('#bar-home')
    pg.wait_for_selector('#bar-list:not([hidden])')
    assert pg.is_hidden('#pm-trash')                                       # closing is not deleting: the Trash is empty, so its button is not even offered
    assert set(listed_ids(pg)) == {SID, SID2}                              # still in his files, whole


def test_duplicating_a_file_makes_an_independent_copy_with_the_product_data_only(make):
    pg = make(seed=two_dossiers())
    at(pg, 's10')
    was = of(pg, SID)
    pg.click('#tab-product')
    assert pg.is_visible('#dup-file')
    pg.click('#dup-file')
    pg.wait_for_selector('#save-msg.ok')
    assert 'Examplin (نسخة)' in pg.inner_text('#save-msg')
    assert pg.input_value('#f-name') == 'Examplin (نسخة)' and open_tab(pg) == 'product'
    nid = pg.evaluate("(a) => [...window.__docs.keys()].filter((p) => p.startsWith('sheets/')).map((p) => p.split('/')[1]).find((id) => !a.includes(id))",
                      [SID, SID2])
    copy = doc(pg, 'sheets/' + nid)
    assert copy['name'] == 'Examplin (نسخة)' and copy['dosage_form'] == 'Film-coated tablet'    # the product data carried over
    assert copy['papers'] == [] and copy['drive_reads'] == [] and copy['from_paper'] == {}       # none of the original's files or reading
    assert of(pg, nid) == ['runs/' + nid, 'sheets/' + nid]                 # a run and a sheet, nothing else: no steps, no kept
    run = doc(pg, 'runs/' + nid)
    assert run['company'] == CID and run['reached'] == 'company' and run['name'] == 'Examplin (نسخة)'   # same company, back at the start
    assert of(pg, SID) == was and sent(pg) == []                           # the original untouched, nobody told


# ---- the last deep test of 12/12: what a person meets in the Trash and around it
def home_stats(pg):
    return pg.evaluate("[...document.querySelectorAll('#pm-dash .pm-stat b')].map((b) => b.textContent)")


def test_the_home_tallies_count_only_the_files_not_in_the_trash(make):
    seed, CID2, SID3, SID4 = two_companies()
    pg = make(seed=seed)
    at(pg, 's10')
    pg.click('#bar-home')
    assert home_stats(pg) == ['٤', '٢', '٣', '١']                           # four files, two companies, three substances, one at submission
    seed['sheets/' + SID2] = dict(seed['sheets/' + SID2], trashed={'at': '2026-12-03T09:00:00.000Z'})
    pg = make(seed=seed)                                                   # Otherin in the Trash: its company and its substance were only its own
    at(pg, 's10')
    pg.click('#bar-home')
    pg.wait_for_selector('#pm-trash:not([hidden])')
    assert home_stats(pg) == ['٣', '١', '٢', '١']                           # a file in the Trash is not one of his files
    pg.keyboard.press('Escape')
    pg.click('#tab-product')
    to_trash(pg)                                                           # and Examplin now — the one that had reached submission
    pg.click('#bar-home')
    assert home_stats(pg) == ['٢', '١', '٢', '٠'] and pg.inner_text('#pm-trash') == 'سلة المحذوفات (٢)'


def test_the_home_opens_on_his_files_never_on_the_trash_he_left_open(make):
    pg = make(seed=two_dossiers())
    at(pg, 's10')
    pg.click('#tab-product')
    to_trash(pg)
    open_trash(pg)
    assert 'نُقل «Examplin» إلى هنا' in pg.inner_text('#bar-items .msg.ok')  # said once, where he looks for the file he moved
    pg.keyboard.press('Escape')                                            # he leaves with the Trash on show
    assert pg.is_hidden('#bar-list')
    pg.click('#bar-home')
    assert pg.inner_text('#pm-files-h') == 'ملفاتك' and pg.get_attribute('#pm-trash', 'aria-pressed') == 'false'
    assert pg.is_visible('#pm-dash') and listed_ids(pg) == [SID2]          # «الرئيسية» is the home and his files, whatever he looked at last
    assert pg.inner_text('#pm-trash') == 'سلة المحذوفات (١)'
    pg.click('#pm-trash')
    assert trash_names(pg) == ['Examplin'] and not pg.query_selector('#bar-items .msg')    # what the Trash said was read; it is not said again
    pg.click(f'#bar-items [data-forever="{SID}"]')                         # an erase half-asked…
    assert pg.is_visible(f'#bar-items [data-forever-yes="{SID}"]')
    pg.click('#bar-close')                                                 # …and he leaves
    pg.click('#bar-home')
    assert pg.inner_text('#pm-files-h') == 'ملفاتك' and listed_ids(pg) == [SID2]
    pg.click('#pm-trash')
    assert trash_names(pg) == ['Examplin'] and not pg.query_selector('#bar-items [data-forever-yes]')   # the question is asked afresh, never left armed
    assert sent(pg) == [] and pg.evaluate('window.__deleted') == [] and len(of(pg, SID)) == 13         # and nothing was erased


def test_the_trash_says_once_what_was_moved_there(make):
    pg = make(seed=two_dossiers())
    at(pg, 's10')
    pg.click('#tab-product')
    to_trash(pg)
    pg.click('#bar-home')
    pg.wait_for_selector('#pm-trash:not([hidden])')
    assert not pg.query_selector('#bar-items .msg')                        # not among his files: it is said in the Trash
    pg.click('#pm-trash')
    assert pg.inner_text('#bar-items .msg.ok') == 'نُقل «Examplin» إلى هنا. «استرجِع» يعيده بكامل بياناته.'
    pg.click('#pm-trash')                                                  # back to his files…
    pg.click('#pm-trash')                                                  # …and into the Trash again: read once, not kept
    assert trash_names(pg) == ['Examplin'] and not pg.query_selector('#bar-items .msg')


def test_moving_to_the_trash_asks_first_about_unsaved_edits_of_the_product_sheet(make):
    pg = make(seed=two_dossiers())
    at(pg, 's10')
    pg.click('#tab-product')
    pg.fill('#f-name', 'Examplin XR')                                      # an edit he has not saved
    pg.click('#cancel')
    pg.click('#cancel-yes')
    pg.wait_for_selector('#ask:not([hidden])')
    assert 'بيانات المستحضر' in pg.inner_text('#ask-t') and pg.is_hidden('#cancel-ask')
    assert doc(pg, 'sheets/' + SID).get('trashed') is None and doc(pg, 'sheets/' + SID)['name'] == 'Examplin'   # nothing moved, nothing written
    pg.click('#ask-no')                                                    # he stays: the sheet and his edit as they are
    assert pg.is_hidden('#ask') and pg.input_value('#f-name') == 'Examplin XR' and doc(pg, 'sheets/' + SID).get('trashed') is None
    pg.click('#cancel')
    pg.click('#cancel-yes')
    pg.wait_for_selector('#ask:not([hidden])')
    pg.click('#ask-save')                                                  # his edit is kept first, then the file moves
    until(pg, "document.querySelector('#save-msg').textContent.includes('نُقل الملف «Examplin XR» إلى سلة المحذوفات')")
    kept = doc(pg, 'sheets/' + SID)
    assert kept['name'] == 'Examplin XR' and kept['trashed']['at'] and pg.input_value('#f-name') == ''
    open_trash(pg)
    assert trash_names(pg) == ['Examplin XR']
    pg.click(f'#bar-items [data-restore="{SID}"]')
    pg.wait_for_selector('#bar-items .msg.ok')
    back = doc(pg, 'sheets/' + SID)
    assert back['name'] == 'Examplin XR' and back.get('trashed') is None   # what comes back is the file as he left it


def test_moving_to_the_trash_without_saving_keeps_the_file_as_last_saved(make):
    pg = make(seed=two_dossiers())
    at(pg, 's10')
    pg.click('#tab-product')
    pg.fill('#f-name', 'Examplin XR')
    pg.click('#cancel')
    pg.click('#cancel-yes')
    pg.wait_for_selector('#ask:not([hidden])')
    pg.click('#ask-go')                                                    # «دون حفظ»: his choice — the edit goes, the file moves as saved
    until(pg, "document.querySelector('#save-msg').textContent.includes('إلى سلة المحذوفات')")
    kept = doc(pg, 'sheets/' + SID)
    assert kept['name'] == 'Examplin' and kept['trashed']['at'] and pg.input_value('#f-name') == ''
    open_trash(pg)
    assert trash_names(pg) == ['Examplin']


def test_the_keyboard_keeps_its_place_in_the_trash(make):
    seed = two_dossiers()
    seed['sheets/' + SID2] = dict(seed['sheets/' + SID2], trashed={'at': '2026-12-01T09:00:00.000Z'})   # Otherin is in the Trash already
    pg = make(seed=seed)
    at(pg, 's10')
    pg.click('#tab-product')
    to_trash(pg)
    open_trash(pg)
    assert trash_names(pg) == ['Examplin', 'Otherin']                       # the latest moved first
    pg.focus(f'#bar-items [data-forever="{SID}"]')
    pg.keyboard.press('Enter')                                             # «احذف نهائيًا» by the keyboard: the question, with «تراجع» at hand
    assert pg.evaluate("document.activeElement.dataset.foreverNo") == SID
    pg.keyboard.press('Enter')                                             # «تراجع»: back on the button he came from
    assert pg.evaluate("document.activeElement.dataset.forever") == SID and not pg.query_selector('#bar-items [data-forever-yes]')
    pg.keyboard.press('Enter')
    pg.keyboard.press('Shift+Tab')                                         # from «تراجع» to «نعم، امحُه نهائيًا»
    assert pg.evaluate("document.activeElement.dataset.foreverYes") == SID
    pg.keyboard.press('Enter')
    pg.wait_for_selector('#bar-items .msg.ok')
    assert of(pg, SID) == [] and trash_names(pg) == ['Otherin']
    until(pg, "document.activeElement.dataset.restore === '%s'" % SID2)    # erased: the focus is on what is left in the Trash, not lost to the page
    pg.keyboard.press('Enter')                                             # «استرجِع» the other by the keyboard
    pg.wait_for_selector('#bar-items .msg.ok')
    until(pg, "document.activeElement.id === 'pm-trash'")                  # the Trash is empty: the focus is on the way back to his files
    assert trash_names(pg) == [] and doc(pg, 'sheets/' + SID2).get('trashed') is None


def test_a_repaint_from_the_store_leaves_the_keyboard_where_it_stands(make):
    seed, CID2, SID3, SID4 = two_companies()
    pg = make(seed=seed)
    at(pg, 's10')
    pg.click('#bar-home')
    pg.wait_for_selector(f'#bar-items [data-bar-open="{SID4}"]')

    def answers(mark):
        """The store answers (as it does whenever eBOX writes a line of its work): every row of «الرئيسية» is built anew."""
        pg.evaluate("(s) => { document.querySelector(s).__old = true; }", mark)
        pg.evaluate("(p) => window.__seed(p, Object.assign({}, window.__docs.get(p), { seen: String(Math.random()) }))", 'runs/' + SID2)
        until(pg, "!document.querySelector(%s).__old" % json.dumps(mark))

    def stays(sel):
        pg.focus(sel)
        answers(sel)
        assert pg.evaluate("(s) => document.activeElement === document.querySelector(s)", sel), sel   # on the same control of the new list

    stays(f'#bar-items [data-bar-open="{SID4}"]')                          # a file of his
    stays(f'#bar-cos [data-co="{CID2}"]')                                  # a company down the side
    stays('#bar-cos [data-co=""]')                                         # «بلا شركة محدّدة»
    stays('#pm-dash .pm-cta')                                              # «ابدأ ملفًا جديدًا»
    for sel in ('#bar-q', '#bar-close'):                                   # and a repaint takes the focus from nowhere else
        pg.focus(sel)
        answers(f'#bar-items [data-bar-open="{SID4}"]')
        assert pg.evaluate("(s) => document.activeElement === document.querySelector(s)", sel), sel
    pg.evaluate("(p) => window.__seed(p, Object.assign({}, window.__docs.get(p), { trashed: { at: '2026-12-01T09:00:00.000Z' } }))", 'sheets/' + SID3)
    open_trash(pg)
    assert trash_names(pg) == ['Thirdin']
    stays(f'#bar-items [data-restore="{SID3}"]')                           # in the Trash as well
    stays(f'#bar-items [data-forever="{SID3}"]')
    pg.keyboard.press('Enter')                                             # the question is asked; «تراجع» is at hand and stays at hand
    assert pg.evaluate("document.activeElement.dataset.foreverNo") == SID3
    answers(f'#bar-items [data-forever-no="{SID3}"]')
    assert pg.evaluate("document.activeElement.dataset.foreverNo") == SID3
    assert pg.evaluate("window.__gone") == [] and sent(pg) == []           # nothing was erased, nothing was sent


def test_a_file_erased_while_it_was_still_open_leaves_nothing_of_it_on_the_page(make):
    """A dossier in the Trash can still be open in the page: a draft of it brought back when the page loads, or a move to the Trash whose
    answer was lost on its way. Once it is erased for good nothing of it stays — the page returns to a new sheet, and «حفظ» makes a
    new file, never the erased one again under its old id."""
    seed = two_dossiers()
    seed['sheets/' + SID] = dict(seed['sheets/' + SID], trashed={'at': '2026-12-01T09:00:00.000Z'})
    draft = {'form': dict(SHEET, name='Examplin edited'), 'from': {}, 'id': SID, 'created': SHEET['created'], 'papers': [], 'reads': [], 'co': None}
    pg = make(seed=seed, init="localStorage.setItem('ebox-sheet-draft', %s);" % json.dumps(json.dumps(draft, ensure_ascii=False)))
    until(pg, "document.querySelector('#f-name').value === 'Examplin edited'")
    assert pg.inner_text('#save-msg') == 'استُعيدت ورقة لم تُحفظ بعد.' and pg.inner_text('#bar-name') == 'Examplin'   # open, with his unsaved edit
    open_trash(pg)
    assert trash_names(pg) == ['Examplin']
    erase_forever(pg, SID)
    pg.wait_for_selector('#bar-items .msg.ok')
    assert of(pg, SID) == [] and trash_names(pg) == []
    until(pg, "document.querySelector('#bar-name').textContent === 'ملف جديد'")       # nothing of it is open any more
    assert pg.input_value('#f-name') == '' and pg.evaluate("localStorage.getItem('ebox-sheet-draft')") is None
    assert open_tab(pg) == 'product' and pg.inner_text('#bar-where') == 'لم يُحفظ بعد'
    pg.click('#bar-close')
    pg.fill('#f-name', 'Newin')
    pg.click('#save')
    pg.wait_for_selector('#save-msg.ok')
    sheets = pg.evaluate("[...window.__docs.keys()].filter((p) => p.startsWith('sheets/'))")
    assert 'sheets/' + SID not in sheets and len(sheets) == 2                        # Otherin, and the new one under an id of its own


def test_a_file_whose_erase_was_cut_short_cannot_be_restored_only_finished(make):
    """An erase for good that began and did not finish has told eBOX to delete the dossier's work, marked its run and removed part of
    its files: it cannot come back whole. The Trash says so on its row and offers it no «استرجِع» — only the same «احذف نهائيًا»,
    which finishes it."""
    pg = make(seed=two_dossiers(), init="window.__deleteFail = 'runs/%s/steps/7';" % SID)
    at(pg, 's10')
    pg.click('#tab-product')
    to_trash(pg)
    open_trash(pg)
    assert pg.locator(f'#bar-items [data-restore="{SID}"]').count() == 1 and pg.locator('#bar-items [data-half]').count() == 0   # whole: it can come back
    erase_forever(pg, SID)
    pg.wait_for_selector('#bar-items .msg.bad')                              # cut short: its run is marked for eBOX's session, part of it is gone
    assert doc(pg, 'runs/' + SID)['cancelled']['at'] and A_UP in pg.evaluate('window.__deleted')
    pg.click(f'#bar-items [data-forever-no="{SID}"]')                        # he steps back from the question
    assert pg.locator(f'#bar-items [data-restore="{SID}"]').count() == 0     # «استرجِع» is not offered for it any more
    half = pg.inner_text(f'#bar-items [data-half="{SID}"]')
    assert 'بدأ محوه نهائيًا ولم يكتمل' in half and 'فلا يُسترجع' in half and '«احذف نهائيًا» يُكمل محوه' in half
    assert pg.evaluate("document.activeElement.getAttribute('data-forever')") == SID      # the keyboard stands on the one button the row has
    clean(pg)
    # a «استرجِع» left over from before the list knew (a press racing the store's answer) is refused, and says why
    pg.evaluate("(sid) => { const b = document.createElement('button'); b.setAttribute('data-restore', sid); document.querySelector('#bar-items').append(b); b.click(); }", SID)
    pg.wait_for_selector('#bar-items .msg.bad')
    assert 'فلا يُسترجع' in pg.inner_text('#bar-items .msg') and doc(pg, 'sheets/' + SID)['trashed']['at']      # still in the Trash
    pg.evaluate('window.__deleteFail = null')
    erase_forever(pg, SID)                                                   # the same button finishes it
    pg.wait_for_selector('#bar-items .msg.ok')
    assert of(pg, SID) == [] and trash_names(pg) == [] and len(of(pg, SID2)) == 4


def test_the_trash_tells_a_half_erased_file_from_a_whole_one(make):
    run = dict(run_of('s2', 1, 2), cancelled={'at': '2026-12-03T09:00:00.000Z'})
    seed = seeded(run, {1: record(1), 2: record(2)})
    seed['sheets/' + SID] = dict(SHEET, trashed={'at': '2026-12-03T09:00:00.000Z'})
    seed['sheets/' + SID2] = dict(SHEET, name='Otherin', trashed={'at': '2026-12-02T09:00:00.000Z'})
    seed['runs/' + SID2] = dict(run_of('s2', 1, 2), sheet=SID2, name='Otherin')
    for lang, note, erase in (('ar', 'بدأ محوه نهائيًا ولم يكتمل، فلا يُسترجع: «احذف نهائيًا» يُكمل محوه.', 'احذف نهائيًا'),
                              ('en', 'Its erase for good began and did not finish, so it cannot be restored: «Delete for good» finishes it.', 'Delete for good')):
        pg = make(seed=seed, lang=lang)
        pg.click('#bar-home')
        pg.wait_for_selector('#pm-trash:not([hidden])')
        pg.click('#pm-trash')
        pg.wait_for_selector('#bar-items .tr-row')
        assert trash_names(pg) == ['Examplin', 'Otherin']
        rows = pg.evaluate("[...document.querySelectorAll('#bar-items .tr-row')].map((r) => [...r.querySelectorAll('.tr-acts button')].map((b) => b.textContent))")
        assert rows[0] == [erase] and len(rows[1]) == 2 and rows[1][1] == erase        # the half-erased one: only the erase; the whole one: restore and erase
        assert pg.inner_text(f'#bar-items [data-half="{SID}"]') == note and pg.locator(f'#bar-items [data-half="{SID2}"]').count() == 0
        assert pg.evaluate("getComputedStyle(document.querySelector('#bar-items [data-half]')).color === getComputedStyle(document.querySelector('#bar-items .tr-info span:not(.tr-half)')).color") is False   # it stands out from the row's quiet lines
        clean(pg)
        pg.click(f'#bar-items [data-restore="{SID2}"]')                        # the whole one comes back as ever
        pg.wait_for_selector('#bar-items .msg.ok')
        assert doc(pg, 'sheets/' + SID2).get('trashed') is None and trash_names(pg) == ['Examplin']


def test_a_file_whose_erase_began_outside_the_trash_names_the_buttons_that_finish_it(make):
    """A dossier whose run is marked for the erase while its sheet is not in the Trash (an erase begun before the Trash existed, or
    in another window): it opens as its sheet only, and the page names the two presses that finish the erase as they are called now."""
    run = dict(run_of('s2', 1, 2), cancelled={'at': '2026-12-03T09:00:00.000Z'})
    for lang, words, old in (('ar', ('بدأ محو هذا الملف نهائيًا ولم يكتمل', '«احذف الملف»', '«احذف نهائيًا»', '«سلة المحذوفات»'), 'إلغاء الملف'),
                             ('en', ('The erase of this file for good began and did not finish', '«Delete the file»', '«Delete for good»', '«Trash»'), 'Cancel the file')):
        pg = make(seed=seeded(run, {1: record(1), 2: record(2)}), lang=lang)
        until(pg, "document.querySelector('#f-name').value === 'Examplin'")
        said = pg.inner_text('#next-product')
        assert all(w in said for w in words) and old not in said, said
        assert tabs(pg) == ['product'] and pg.is_visible('#cancel')              # its sheet only, and the first of the two buttons is there
        pg.click('#cancel')
        pg.click('#cancel-yes')
        pg.wait_for_selector('#save-msg.ok')
        pg.click('#bar-home')
        pg.wait_for_selector('#pm-trash:not([hidden])')
        pg.click('#pm-trash')
        pg.wait_for_selector(f'#bar-items [data-half="{SID}"]')
        assert pg.locator(f'#bar-items [data-restore="{SID}"]').count() == 0
        erase_forever(pg, SID)                                                   # the second one, in the Trash
        pg.wait_for_selector('#bar-items .msg.ok')
        assert of(pg, SID) == []


def test_a_copy_whose_company_link_could_not_be_saved_says_so(make):
    for lang, note in (('ar', 'لم يُحفظ ربط النسخة بشركة الأصل: اخترها في تبويب «بيانات الشركة».'),
                       ('en', 'The copy’s link to the original’s company was not saved: choose it in the «Company data» tab.')):
        pg = make(seed=two_dossiers(), lang=lang)
        at(pg, 's10')
        pg.click('#tab-product')
        pg.evaluate("window.__writeFail = 'runs/'")                              # the copy's sheet is written; its run is refused
        pg.click('#dup-file')
        pg.wait_for_selector('#save-msg.ok')
        said = pg.inner_text('#save-msg')
        assert note in said and ('Examplin (نسخة)' if lang == 'ar' else 'Examplin (copy)') in said
        nid = pg.evaluate("(a) => [...window.__docs.keys()].filter((p) => p.startsWith('sheets/')).map((p) => p.split('/')[1]).find((id) => !a.includes(id))",
                          [SID, SID2])
        assert of(pg, nid) == ['sheets/' + nid]                                  # the copy is there, with no run: no company linked yet
        pg.evaluate('window.__writeFail = null')
        clean(pg)


def test_the_page_keeps_to_formal_arabic_and_names_no_real_product():
    text = PAGE.read_text(encoding='utf-8')
    said = re.sub(r'(?m)(^|\s)//.*$', '', re.sub(r'(?s)/\*.*?\*/|<!--.*?-->', '', text))      # what the page says; the comments quote his own words
    for word in ('دلوقتي', 'عايز', 'عاوز', 'مش', 'كده', 'ازاي', 'إزاي', 'بتاع', 'لسه', 'علشان', 'عشان', 'ليه', 'إيه', 'ده', 'دي', 'اللي', 'فين', 'برضه', 'كمان'):
        found = re.search(r'(?<![\u0621-\u0652])' + word + r'(?![\u0621-\u0652])', said)
        assert not found, (word, said[max(0, found.start() - 60):found.end() + 60])
    # his products are never named in the page — nor in this file: they are known here only by a digest of each name
    low = text.lower()
    words = set(re.findall(r'[a-z]+', low)) | set(re.findall(r'[a-z]+-[a-z]+', low)) | set(re.findall(r'[\u0621-\u064A]+', low))
    real = {'2a92b4e42b46c1be', '53d361071ccf86ce', 'c1ac72554b571516', 'cda8601cac562669'}
    assert not [w for w in words if hashlib.sha256(w.encode('utf-8')).hexdigest()[:16] in real]
    assert '<title>ملف التسجيل خطوة بخطوة</title>' in text.split('\n')[0]
    assert 'alert(' not in text and 'confirm(' not in text and 'innerHTML' not in text


# ------------------------------------------------------------------ the program's own bar, on every tab
# His words of 6/12: «ليه مافيش بار للتحكم في البرنامج نفسه لنفرض عايز ابدا ملف جديد قبل ما انتهي من القديم».
ROOM_AR = 'مراجعة الملف واستكماله'
ROOM_LIGHT = {'key': 'room', 'at': '2026-12-06T10:00:00Z', 'of10': 'r-made-10', 'ended10': '2026-12-06T09:59:00Z', 'counts': {}, 'modules': []}


def mine():
    """Two dossiers of his: Examplin in its review after the ten steps, and Otherin at step 3."""
    seed = seeded(run_of('s10', *range(1, 11)), {**{n: record(n) for n in range(1, 11)}, 'room': ROOM_LIGHT})
    seed['sheets/' + SID2] = dict(SHEET, name='Otherin', applicant='Other Pharma', updated='2026-11-30T08:00:00.000Z')
    seed['runs/' + SID2] = dict(run_of('s3', 1, 2, 3), sheet=SID2, name='Otherin', updated='2026-11-30T09:00:00.000Z')
    return seed


def bar(pg):
    return [pg.inner_text('#bar-name'), pg.inner_text('#bar-where')]


def listed(pg):
    return pg.evaluate("[...document.querySelectorAll('#bar-items .sv')].map((b) => [b.dataset.barOpen, b.getAttribute('aria-current'),"
                       " [...b.children].map((x) => x.textContent)])")


def test_the_bar_names_the_dossier_open_on_every_tab_and_lists_his_dossiers(make):
    pg = make(seed=mine())
    at(pg, 's10')
    assert tabs(pg)[-1] == 'room' and bar(pg) == ['Examplin', ROOM_AR] and pg.text_content('#bar-home') == 'الرئيسية'
    for tab in ('room', 's4', 'files', 'company', 'product'):                 # on every tab, the same bar — only «الرئيسية» now
        pg.click('#tab-' + tab)
        assert pg.is_visible('#bar') and pg.is_visible('#bar-home') and pg.evaluate("!document.querySelector('#bar-new') && !document.querySelector('#bar-mine')"), tab
    pg.click('#tab-s10')
    assert pg.is_hidden('#bar-list') and pg.get_attribute('#bar-home', 'aria-expanded') == 'false'
    pg.click('#bar-home')                                                    # «الرئيسية» تفتح «مدير المنتجات»
    assert pg.is_visible('#bar-list') and pg.get_attribute('#bar-home', 'aria-expanded') == 'true'
    rows = listed(pg)
    assert [r[0] for r in rows] == [SID, SID2]                              # the latest first, as the saved sheets are
    assert rows[0][1] == 'true' and rows[0][2][0] == 'Examplin' and rows[0][2][-2] == 'مفتوح الآن · ' + ROOM_AR
    assert rows[1][1] is None and rows[1][2][:3] == ['Otherin', 'Other Pharma', 'الخطوة ٣ — الصفحات المصوّرة']
    assert rows[1][2][-1].startswith('آخر تحديث ') and pg.evaluate("document.activeElement.dataset.barOpen") == SID
    pg.keyboard.press('Escape')                                              # closed by Escape, and the focus back on «الرئيسية»
    assert pg.is_hidden('#bar-list') and pg.evaluate("document.activeElement.id") == 'bar-home'
    pg.click('#bar-home')
    pg.click('#bar-close')                                                   # or by the toolbar's «إغلاق»
    assert pg.is_hidden('#bar-list')
    pg.click('#bar-home')
    pg.click(f'#bar-items [data-bar-open="{SID}"]')                         # the dossier already open: the list only closes
    assert pg.is_hidden('#bar-list') and open_tab(pg) == 's10'


def test_the_home_opens_on_a_program_overview_with_the_files_below(make):
    """His ask of 11/12: «الرئيسية» as a real program home — what eBOX is, live tallies from his own files, the ten-step journey and
    the decisions eBOX makes — with the file manager right below it, and stepping aside while he searches."""
    pg = make(seed=mine())
    at(pg, 's10')
    pg.click('#bar-home')
    assert pg.is_visible('#pm-dash')
    assert 'eBOX' in pg.inner_text('#pm-dash .pm-hero') and 'eCTD' in pg.inner_text('#pm-dash .pm-hero')   # the program names itself and what it builds
    stats = pg.evaluate("[...document.querySelectorAll('#pm-dash .pm-stat b')].map((b) => b.textContent)")
    assert len(stats) == 4 and stats[0] == '٢'                             # live from his own files: the two seeded dossiers
    assert pg.evaluate("document.querySelectorAll('#pm-dash .pm-rail .pm-step').length") == 10   # the ten-step journey
    assert 'القراءة' in pg.inner_text('#pm-dash .pm-rail') and 'التقرير' in pg.inner_text('#pm-dash .pm-rail')   # the real step names
    assert pg.evaluate("document.querySelectorAll('#pm-dash .pm-card').length") >= 5 and 'موجود' in pg.inner_text('#pm-dash')   # the have/build/request/exempt decision
    assert pg.is_visible('#pm-files-h') and listed_ids(pg) == [SID, SID2]  # the file manager lives right below the home
    pg.fill('#bar-q', 'Otherin')                                           # searching: the results take the whole area, the home steps aside
    until(pg, "document.querySelector('#pm-dash').hidden === true")
    assert pg.is_hidden('#pm-files-h') and listed_ids(pg) == [SID2]
    pg.fill('#bar-q', '')
    until(pg, "document.querySelector('#pm-dash').hidden === false")
    assert pg.is_visible('#pm-dash') and listed_ids(pg) == [SID, SID2]


def test_another_dossier_opens_from_the_bar_where_it_stands_and_the_one_left_stays(make):
    pg = make(seed=mine())
    at(pg, 's10')
    before = pg.evaluate('window.__writes.length')
    pg.click('#bar-home')
    pg.click(f'#bar-items [data-bar-open="{SID2}"]')
    at(pg, 's3')                                                             # its furthest tab: step 3 of Otherin
    assert tabs(pg) == ['track', 'product', 'company', 'files', 's1', 's2', 's3'] and pg.is_hidden('#bar-list')
    assert bar(pg) == ['Otherin', 'الخطوة ٣ — الصفحات المصوّرة']
    pg.click('#tab-product')
    assert pg.input_value('#f-name') == 'Otherin'
    pg.click('#bar-home')
    rows = listed(pg)
    assert rows[1][0] == SID2 and rows[1][1] == 'true' and rows[1][2][2] == 'مفتوح الآن · الخطوة ٣ — الصفحات المصوّرة'
    assert rows[0][2][2] == 'الخطوة ١٠ — التقرير'                           # the one left: as its run says, and nothing of it changed
    pg.click(f'#bar-items [data-bar-open="{SID}"]')                         # and back to it, at its review
    at(pg, 's10')
    until(pg, "document.querySelector('#bar-where').textContent === '%s'" % ROOM_AR)
    assert tabs(pg)[-1] == 'room' and pg.inner_text('#bar-name') == 'Examplin'
    assert pg.evaluate('window.__writes.length') == before and sent(pg) == []   # moving between dossiers writes nothing and tells nobody


def test_a_new_dossier_from_a_step_tab_leaves_the_open_one_as_it_is(make):
    pg = make(seed=mine())
    at(pg, 's10')
    before = pg.evaluate('window.__writes.length')
    was = of(pg, SID)
    pg.click('#bar-home')                                                    # «ملف جديد» الآن من داخل «مدير المنتجات»
    pg.click('#pm-new')
    pg.wait_for_selector('#save-msg.ok')
    assert tabs(pg) == ['track', 'product'] and open_tab(pg) == 'product' and pg.input_value('#f-name') == '' and pg.input_value('#cf-name_ar') == ''
    assert pg.inner_text('#save-msg') == 'ورقة جديدة فارغة لملف جديد. الملف الذي كان مفتوحًا محفوظ في «الرئيسية» كما هو، وتعود إليه متى شئت.'
    assert bar(pg) == ['ملف جديد', 'لم يُحفظ بعد'] and pg.inner_text('#state') == 'ورقة جديدة' and pg.is_hidden('#bar-list')
    assert of(pg, SID) == was and pg.evaluate('window.__writes.length') == before and sent(pg) == []
    pg.click('#bar-home')                                                    # nothing was open: a fresh sheet, and nothing said of another
    pg.click('#pm-new')
    assert pg.inner_text('#save-msg') == 'ورقة جديدة فارغة لملف جديد.'
    pg.click('#bar-home')
    assert [r[1] for r in listed(pg)] == [None, None]                        # no dossier is open now
    pg.click(f'#bar-items [data-bar-open="{SID}"]')
    at(pg, 's10')
    pg.wait_for_function('(w) => document.querySelector("#bar-where").innerText === w', arg=ROOM_AR)   # its review's record comes after the tab
    assert bar(pg) == ['Examplin', ROOM_AR]


def listed_ids(pg):
    return pg.evaluate("[...document.querySelectorAll('#bar-items .sv')].map((s) => s.dataset.barOpen)")


def companies(pg):
    return pg.evaluate("[...document.querySelectorAll('#bar-cos .co-pick')].map((b) => "
                       "[b.querySelector('b').textContent, b.querySelector('span').textContent, b.dataset.co, b.getAttribute('aria-pressed')])")


def two_companies():
    """His dossiers across two companies, and one with no company yet — «مدير المنتجات» groups them by company and searches them."""
    CID2, SID3, SID4 = 'c-20261203-made02', 's-20261203-made03', 's-20261203-made04'
    seed = seeded(run_of('s10', *range(1, 11)), {**{n: record(n) for n in range(1, 11)}, 'room': ROOM_LIGHT})   # SID «Examplin» under CID
    seed['companies/' + CID2] = dict(COMPANY, name_ar='شركة ثانية للأدوية', name_en='Second Pharma', updated='2026-12-01T09:00:00.000Z')
    seed['sheets/' + SID4] = dict(SHEET, name='Examplin Forte', applicant='Example Pharma S.A.E.',
                                  substances=[{'name': 'Examplinol', 'strength': '1000 mg', 'maker': 'Example API Co.', 'maker_country': 'India'}],
                                  updated='2026-11-30T12:00:00.000Z')                                     # a second product of the same company
    seed['runs/' + SID4] = dict(run_of('s2', 1, 2), sheet=SID4, name='Examplin Forte', company=CID, updated='2026-11-30T12:30:00.000Z')
    seed['sheets/' + SID2] = dict(SHEET, name='Otherin', applicant='Other Pharma',
                                  substances=[{'name': 'Otherinol', 'strength': '', 'maker': '', 'maker_country': ''}], updated='2026-11-30T08:00:00.000Z')
    seed['runs/' + SID2] = dict(run_of('s3', 1, 2, 3), sheet=SID2, name='Otherin', company=CID2, updated='2026-11-30T09:00:00.000Z')
    seed['sheets/' + SID3] = dict(SHEET, name='Thirdin', applicant='Third Pharma',
                                  substances=[{'name': 'Thirdinol', 'strength': '', 'maker': '', 'maker_country': ''}], updated='2026-11-29T08:00:00.000Z')   # no run yet → no company
    return seed, CID2, SID3, SID4


def test_the_products_are_managed_by_company_each_company_with_its_count(make):
    seed, CID2, SID3, SID4 = two_companies()
    pg = make(seed=seed)
    at(pg, 's10')
    pg.click('#bar-home')
    cos = companies(pg)                                                      # the companies down the side, «بلا شركة محدّدة» last
    assert [c[0] for c in cos] == ['شركة المثال للأدوية', 'شركة ثانية للأدوية', 'بلا شركة محدّدة']
    assert [c[1] for c in cos] == ['٢ ملفات', '١ ملف', '١ ملف']
    assert cos[0][3] == 'true' and listed_ids(pg) == [SID, SID4]            # the open dossier's company is shown, its products in front, latest first
    pg.click(f'#bar-cos [data-co="{CID2}"]')                                # another company → its products in the main area
    assert listed_ids(pg) == [SID2] and pg.inner_text('#bar-co-name').startswith('شركة ثانية للأدوية')
    pg.click('#bar-cos [data-co=""]')                                       # files with no company yet, kept apart
    assert listed_ids(pg) == [SID3] and 'بلا شركة محدّدة' in pg.inner_text('#bar-co-name')


def test_products_can_be_searched_by_product_company_or_active_ingredient(make):
    seed, CID2, SID3, SID4 = two_companies()
    pg = make(seed=seed)
    at(pg, 's10')
    pg.click('#bar-home')
    only = lambda sid: "[...document.querySelectorAll('#bar-items .sv')].map((s)=>s.dataset.barOpen).join() === '%s'" % sid
    pg.fill('#bar-q', 'Otherin')                                           # by product name — across every company
    until(pg, only(SID2))
    assert pg.evaluate("document.activeElement.id") == 'bar-q'             # typing keeps the box and its caret
    pg.fill('#bar-q', 'ثانية')                                             # by company name (Arabic)
    until(pg, only(SID2))
    pg.fill('#bar-q', 'Second')                                            # by company name (English)
    until(pg, only(SID2))
    pg.fill('#bar-q', 'Thirdinol')                                         # by active ingredient
    until(pg, only(SID3))
    pg.fill('#bar-q', 'Examplinol')                                        # an active shared by two products of one company
    until(pg, "document.querySelectorAll('#bar-items .sv').length === 2")
    assert set(listed_ids(pg)) == {SID, SID4}
    pg.fill('#bar-q', 'زقزقة')                                             # nothing matches: said, and no file shown
    until(pg, "document.querySelectorAll('#bar-items .sv').length === 0")
    assert 'لا ملف يطابق' in pg.inner_text('#bar-items')
    assert pg.evaluate("document.querySelector('#bar-co-name').textContent") == 'نتائج البحث'   # the heading alone: no count, and no word for the absent count
    clean(pg)
    pg.fill('#bar-q', 'Otherin')
    until(pg, "document.querySelector('#bar-co-name').textContent === 'نتائج البحث(١ ملف)'")
    pg.fill('#bar-q', 'زقزقة')
    until(pg, "document.querySelector('#bar-co-name').textContent === 'نتائج البحث'")
    pg.fill('#bar-q', '')                                                  # cleared: back to the chosen company's products
    until(pg, "document.querySelectorAll('#bar-items .sv').length === 2")
    assert set(listed_ids(pg)) == {SID, SID4}


def test_unsaved_edits_are_asked_about_under_the_bar_before_he_leaves_the_dossier(make):
    pg = make(seed=mine())
    at(pg, 's10')
    pg.click('#tab-product')
    pg.fill('#f-name', 'Examplin Forte')
    pg.click('#tab-s10')
    assert pg.inner_text('#bar-name') == 'Examplin'                           # the name as saved, not as he types it
    pg.set_viewport_size({'width': 1280, 'height': 700})
    pg.click('#bar-home')                                                    # «ملف جديد» من المدير: المدير يُغلق، والسؤال يظهر في رأس الصفحة بجانب التبويبات
    pg.click('#pm-new')
    pg.wait_for_selector('#ask:not([hidden])')
    assert pg.is_hidden('#bar-list')
    assert pg.evaluate("!!document.querySelector('#ask').closest('header')") and in_view(pg, '#ask')    # on a step's tab too
    assert pg.inner_text('#ask-t') == 'في بيانات المستحضر تعديلات لم تُحفظ.' and pg.evaluate("document.activeElement.id") == 'ask-save'
    assert pg.evaluate("getComputedStyle(document.querySelector('#ask')).color") == 'rgb(24, 35, 31)'   # the page's ink, not the bar's
    pg.click('#ask-no')                                                      # back to his edits: nothing left, nothing written
    assert pg.is_hidden('#ask') and open_tab(pg) == 's10' and doc(pg, 'sheets/' + SID)['name'] == 'Examplin'
    pg.click('#bar-home')
    pg.click(f'#bar-items [data-bar-open="{SID2}"]')
    pg.wait_for_selector('#bar-list #ask:not([hidden])')                     # another dossier from the list: asked inside the list, where he pressed
    pg.click('#ask-go')                                                      # left without them: the other dossier opens
    at(pg, 's3')
    assert bar(pg) == ['Otherin', 'الخطوة ٣ — الصفحات المصوّرة'] and pg.is_hidden('#bar-list')
    assert doc(pg, 'sheets/' + SID)['name'] == 'Examplin'
    pg.click('#tab-product')
    pg.fill('#f-name', 'Otherin Plus')
    pg.click('#bar-home')
    pg.click('#pm-new')
    pg.click('#ask-save')                                                    # kept first, then the new sheet
    pg.wait_for_selector('#save-msg.ok')
    until(pg, "document.querySelector('#f-name').value === ''")
    assert doc(pg, 'sheets/' + SID2)['name'] == 'Otherin Plus' and bar(pg) == ['ملف جديد', 'لم يُحفظ بعد']


@pytest.mark.parametrize('width', [390, 1280])
def test_the_bar_on_a_phone_and_in_the_dark(make, width):
    pg = make(width=width, dark=True, seed=mine())
    at(pg, 's10')
    pg.click('#bar-home')
    assert pg.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    assert pg.evaluate("getComputedStyle(document.querySelector('#bar-list')).backgroundColor") == 'rgb(24, 32, 29)'
    boxes = pg.evaluate("[...document.querySelectorAll('#bar-items .sv')].map((b) => Math.round(b.getBoundingClientRect().left))")
    assert (len(set(boxes)) == 1) == (width == 390)                         # one column on a phone, side by side on a wide screen
    assert pg.evaluate("document.querySelector('#bar-home').getBoundingClientRect().height") >= 44   # «الرئيسية» hittable on a phone
    pg.click('#bar-close')                                                   # the full-screen manager covers the appbar: it closes by its own «إغلاق»
    for b in ('#bar-name', '#bar-where', '#bar-home'):                       # each drawn whole inside the bar, and on top: nothing of it cut off or covered
        assert pg.evaluate("""(s) => { const e = document.querySelector(s), r = e.getBoundingClientRect(), n = document.querySelector('#bar').getBoundingClientRect();
            const h = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
            return r.top >= n.top && r.bottom <= n.bottom && r.left >= n.left && r.right <= n.right && !!h && (h === e || e.contains(h)); }""", b), b


def test_the_bar_in_a_view_without_the_store(make):
    bare = make(bare=True)
    assert bar(bare) == ['ملف جديد', 'لم يُحفظ بعد'] and bare.text_content('#bar-home') == 'الرئيسية'
    bare.click('#bar-home')
    assert bare.inner_text('#bar-items') == 'لا تُحفظ الملفات في هذا العرض؛ افتح الصفحة من claude.ai.'
    bare.click('#pm-new')                                                    # «ملف جديد» من شريط أدوات المدير، والمدير يملأ الشاشة فوق شريط البرنامج
    assert bare.is_hidden('#bar-list') and bare.inner_text('#save-msg') == 'ورقة جديدة فارغة لملف جديد.'


def test_home_is_on_every_tab_and_opens_the_manager(make):
    pg = make(seed=mine())
    at(pg, 's10')
    for tab in tabs(pg):                                                     # «الرئيسية» حاضر على كل تبويب
        pg.click('#tab-' + tab)
        assert pg.is_visible('#bar-home'), tab
    pg.click('#tab-s10')
    was = of(pg, SID)
    pg.click('#bar-home')                                                    # «الرئيسية» تفتح «مدير المنتجات» — لا تبدأ ملفًا جديدًا ولا تنقله لتبويب آخر
    assert pg.is_visible('#bar-list') and open_tab(pg) == 's10'              # ما زال في مكانه من الملف المفتوح
    assert pg.inner_text('#bar-name') == 'Examplin' and of(pg, SID) == was   # والملف المفتوح لم يتغيّر
    assert pg.evaluate("[...document.querySelectorAll('#bar-items .sv')].length") >= 1   # وكل ملفاته أمامه في المدير


# ------------------------------------------------------------------ a link on Google Drive read where it is (his words of 6/12: «اي لينك لفولدر علي
# الدرايف ما يتمش احضاره الا لو اليوزر طلب انما يتم قرايته في مكانه و استخلاص البيانات منه»): the page asks eBOX — a comment, and the request in
# the store — and fills the sheet with what eBOX writes back; nothing of the files comes into the page. eBOX's part is played here as
# STEPS.md §8 has the session write it.
READ_ANSWER = {'name': 'Examplin', 'dosage_form': 'Film-coated tablet', 'applicant': 'Example Pharma S.A.E.', 'registration': 'imported',
               'substances': [{'name': 'Examplinol', 'strength': '500 mg', 'maker': 'Example API Co.', 'maker_country': 'India'}],
               'events': [], 'remarks': ['الموافقة على المصدر الثاني للمادة الفعالة ما زالت مبدئية.'],
               'where': {'name': {'file': 'Examplin approval.pdf', 'page': 2}, 'applicant': {'file': 'Examplin approval.pdf', 'page': 1}}}
APPROVAL = [{'name': 'Examplin approval.pdf', 'drive': 'https://drive.google.com/open?id=f1', 'pages': '1-2'}]


def reads(pg):
    """The requests to read a link where it is, by id (each listing is kept apart, under the request)."""
    return pg.evaluate("Object.fromEntries([...window.__docs.entries()].filter(([p]) => /^reads\\/[^/]+$/.test(p)).map(([p, d]) => [p.slice(6), d]))")


def ask_read(pg, link, tone='ok'):
    pg.fill('#drive-link', link)
    pg.click('#drive-read')
    pg.wait_for_selector(f'#drive-msg.{tone}' if tone else '#drive-msg:not(.run):not(:empty)')
    return pg.inner_text('#drive-msg')


def claude(pg, rid, **data):
    """The session that watches the page, writing what became of the request (STEPS.md §8)."""
    pg.evaluate('([p, d]) => window.__seed(p, Object.assign({}, window.__docs.get(p), d))', ['reads/' + rid, data])


def test_a_drive_link_is_read_where_it_is_and_what_claude_found_fills_the_sheet(make):
    pg = make()
    drive(pg, big=True)
    assert pg.is_visible('#drive-read') and pg.inner_text('#drive-read') == 'اقرأه من مكانه' and pg.inner_text('#drive-go') == 'أحضره إلى الصفحة'
    how = pg.inner_text('#drive-how')
    assert 'أيًّا كان حجمه' in how and 'ولا يُنقل منه شيء إلى هذه الصفحة' in how and 'حتى ١٠ ميجابايت' in how
    assert 'ضع رابط ملف أو مجلد' in ask_read(pg, 'https://example.com/folders/FOLDERmadeup01', 'bad') and not sent(pg) and not reads(pg)
    msg = ask_read(pg, 'https://drive.google.com/drive/folders/FOLDERmadeup01?usp=sharing')
    assert msg == 'أُرسل إلى eBOX: يقرأ المجلد من مكانه على Google Drive، ثم تمتلئ الخانات هنا وفي «بيانات الشركة» بما يجده.'
    [rid] = reads(pg)
    [c] = sent(pg)
    assert c['text'] == f'اقرأ من مكانه على Google Drive ما يملأ «بيانات المستحضر» — الطلب ({rid}).'
    r = reads(pg)[rid]
    assert (r['tab'], r['id'], r['kind'], r['name'], r['sheet'], r['state'], r['sent'], r['listed'], r['files']) == (
        'product', 'FOLDERmadeup01', 'folder', 'Examplin papers', None, 'asked', True, True, 4)
    assert r['link'] == 'https://drive.google.com/drive/folders/FOLDERmadeup01?usp=sharing'
    got = doc(pg, f'reads/{rid}/listing/0')
    assert [(f['id'], f['size'], f['path']) for f in got['files']] == [('f1', 2048000, None), ('f2', 40000, None), ('f3', 31 * 1048576, 'Module 1')]
    assert got['gdocs'] == [{'id': 'g1', 'name': 'notes', 'mime': 'application/vnd.google-apps.document', 'path': None}] and got['more'] == 0
    assert {x['tool'] for x in pg.evaluate('window.__mcpCalls')} == {'get_file_metadata', 'search_files'}   # listed with his connector, nothing brought
    pg.wait_for_selector('#drive-stop', state='visible')            # once the store gives the request back as asked
    assert pg.input_value('#drive-link') == '' and pg.is_visible('#drive-stop') and not pg.query_selector('#files li')
    assert 'ما زال eBOX يعمل عليه' in ask_read(pg, 'https://drive.google.com/drive/folders/FOLDERmadeup01', '') and len(sent(pg)) == 1
    claude(pg, rid, state='reading', say='يقرأ eBOX ثلاثة مستندات من المجلد (٤٢ صفحة)…')
    pg.wait_for_selector('#drive-msg.run:has-text("ثلاثة مستندات")')
    claude(pg, rid, state='done', answer=READ_ANSWER, papers=APPROVAL, said='ولم يجد eBOX في المجلد سعر المستحضر.')
    pg.wait_for_selector('#drive-msg.ok:has-text("مما قرأه eBOX")')
    assert pg.inner_text('#drive-msg') == 'مُلئت ٥ خانات مما قرأه eBOX من الرابط. راجع الخانات المعلَّمة ثم احفظ. ولم يجد eBOX في المجلد سعر المستحضر.'
    assert pg.input_value('#f-name') == 'Examplin' and pg.input_value('#f-substances-0-maker') == 'Example API Co.'
    assert 'Examplin approval.pdf' in pg.inner_text('#marks-name') and 'ما زالت مبدئية' in pg.inner_text('#read-notes')
    assert reads(pg)[rid]['applied'] and pg.is_hidden('#drive-stop') and pg.inner_text('#state') != 'محفوظة'
    pg.click('#save')
    pg.wait_for_selector('#save-msg.ok')
    sid = pg.evaluate("[...window.__docs.keys()].find((p) => p.startsWith('sheets/'))")[7:]
    s = doc(pg, 'sheets/' + sid)
    assert [e['rid'] for e in s['drive_reads']] == [rid] and s['papers'][-1] == dict(s['papers'][-1], name='Examplin approval.pdf', drive=APPROVAL[0]['drive'])
    # the same link is one of the dossier's files: he does not give it again in «الملفات»
    until(pg, f"!!(window.__docs.get('runs/{sid}') || {{}}).source")
    src = doc(pg, 'runs/' + sid)['source']
    assert [(d['id'], d['kind'], d['name'], d['total'], d['native']) for d in src['drives']] == [('FOLDERmadeup01', 'folder', 'Examplin papers', 3, ['notes'])]
    assert [(f['id'], f['path'], f['from']) for f in src['files']] == [('f1', None, 'FOLDERmadeup01'), ('f2', None, 'FOLDERmadeup01'), ('f3', 'Module 1', 'FOLDERmadeup01')]
    assert src['joined'] == [rid] and 'reached' not in doc(pg, 'runs/' + sid)
    pg.fill('#f-name', '')                                                   # applied once: the request seen again fills nothing again
    claude(pg, rid, said='ولم يجد eBOX في المجلد سعر المستحضر.')
    pg.wait_for_timeout(150)
    assert pg.input_value('#f-name') == ''


def test_a_link_read_for_a_dossier_joins_its_files_once_and_stays_away_once_he_takes_it_out(make):
    pg = make(seed=seeded(run_of('files', source=EMPTY)))
    at(pg, 'files')
    drive(pg)
    pg.click('#tab-product')
    ask_read(pg, 'https://drive.google.com/drive/folders/FOLDERmadeup03')
    [rid] = reads(pg)
    assert reads(pg)[rid]['sheet'] == SID and [e['rid'] for e in doc(pg, 'sheets/' + SID)['drive_reads']] == [rid]      # kept with the saved sheet
    until(pg, f"(window.__docs.get('runs/{SID}').source.drives || []).length === 1")
    src = doc(pg, 'runs/' + SID)['source']
    assert [(f['id'], f['from']) for f in src['files']] == [('f4', 'FOLDERmadeup03'), ('f1', 'FOLDERmadeup03')] and src['joined'] == [rid]
    assert doc(pg, 'runs/' + SID)['reached'] == 'files' and pg.inner_text('#state') == 'محفوظة'
    pg.click('#tab-files')
    until(pg, "document.querySelectorAll('#fl-files li[data-file]').length === 2")
    pg.click('#fl-files [data-undrive="FOLDERmadeup03"]')
    until(pg, "document.querySelectorAll('#fl-files li[data-file]').length === 0")
    pg.click('#tab-product')
    pg.fill('#f-name', 'Examplin Forte')
    pg.click('#save')
    pg.wait_for_selector('#save-msg.ok')
    pg.wait_for_timeout(200)
    src = doc(pg, 'runs/' + SID)['source']
    assert src['drives'] == [] and src['files'] == [] and src['joined'] == [rid]                 # taken out by him: not brought back by a save
    # a link he gave in «الملفات» already stays there as it is
    pg.click('#tab-files')
    pg.fill('#fl-link', 'https://drive.google.com/drive/folders/FOLDERmadeup01')
    pg.click('#fl-list')
    until(pg, "document.querySelectorAll('#fl-files li[data-file]').length === 3")
    pg.click('#tab-product')
    ask_read(pg, 'https://drive.google.com/drive/folders/FOLDERmadeup01')
    until(pg, f"window.__docs.get('runs/{SID}').source.joined.length === 2")
    src = doc(pg, 'runs/' + SID)['source']
    assert [d['id'] for d in src['drives']] == ['FOLDERmadeup01'] and len(src['files']) == 3


def test_an_answer_fills_only_the_sheet_it_was_asked_for(make):
    pg = make(seed=seeded(run_of('files', source=EMPTY)))
    at(pg, 'files')
    drive(pg)
    pg.click('#tab-company')
    msg = ask_read(pg, 'https://drive.google.com/file/d/FILEmadeup0001/view')
    assert 'يقرأ الملف من مكانه' in msg
    [rid] = reads(pg)
    assert sent(pg)[0]['text'] == f'اقرأ من مكانه على Google Drive ما يملأ «بيانات الشركة» — الطلب ({rid}).'
    assert (reads(pg)[rid]['tab'], reads(pg)[rid]['kind'], reads(pg)[rid]['sheet'], reads(pg)[rid]['files']) == ('company', 'file', CID, 1)
    assert 'joined' not in doc(pg, 'runs/' + SID)['source']                      # a company's papers are not the dossier's files
    pg.click('#tab-product')
    pg.click('#new')                                                            # another dossier before the answer came
    until(pg, "document.querySelectorAll('#tabs button').length === 2")
    claude(pg, rid, state='done', answer={'name_en': 'Example Pharma Egypt', 'tax': '123-456-789', 'where': {'tax': {'file': 'certificate.pdf', 'page': 1}}},
           papers=[{'name': 'certificate.pdf', 'drive': 'https://drive.google.com/open?id=FILEmadeup0001'}])
    pg.wait_for_timeout(200)
    assert pg.input_value('#cf-tax') == '' and not reads(pg)[rid].get('applied') and not pg.inner_text('#drive-msg')
    pg.click('#saved-list .sv')                                                 # the dossier it was asked for, and its company with it
    until(pg, "document.querySelectorAll('#tabs button').length === 4")
    pg.click('#tab-company')
    until(pg, "document.querySelector('#cf-tax').value === '123-456-789'")
    assert pg.input_value('#cf-name_en') == 'Example Pharma S.A.E.'             # a value he wrote stays, and the paper's is shown beside it
    assert 'Example Pharma Egypt' in pg.inner_text('form[data-t=company]') and reads(pg)[rid]['applied']
    assert 'مُلئت خانة واحدة مما قرأه eBOX من الرابط' in pg.inner_text('#drive-msg') and 'يختلف ما فيه عمّا كتبتَه في خانة واحدة' in pg.inner_text('#drive-msg')


CO_ANSWER = {'name_en': 'Example Biologicals Ltd.', 'address_en': 'Plot 1, Example Road, Example City, India', 'license': 'Manufacturing licence No. 0000 (made up)',
             'cr': None, 'tax': None, 'signer': {'name_ar': None, 'name_en': None, 'title_ar': None, 'title_en': None},
             'remarks': ['لا سجل تجاري ولا بطاقة ضريبية في المجلد.', 'شهادة GMP في المجلد انتهت صلاحيتها.'],
             'where': {'name_en': {'file': 'licence.pdf', 'page': 1}, 'address_en': {'file': 'licence.pdf', 'page': 1}, 'license': {'file': 'licence.pdf', 'page': 2}}}
LICENCE = {'name': 'licence.pdf', 'drive': 'https://drive.google.com/open?id=f3', 'pages': '1-2'}


def test_the_first_reading_of_the_products_link_fills_the_company_sheet_too(make):
    """His words of 7/12: «لازم اول قرايه بياناتها تتسجل عندك و تستخدمها طول الرحلة». The product sheet's link is read once: eBOX's
    answer carries the data of the company the dossier is made in the name of, and the company sheet fills by itself with it — no
    button, no second request — once; the box above it says where it came from, with its remarks, until he saves it."""
    pg = make()
    drive(pg)
    msg = ask_read(pg, 'https://drive.google.com/drive/folders/FOLDERmadeup01?usp=sharing')
    assert msg == 'أُرسل إلى eBOX: يقرأ المجلد من مكانه على Google Drive، ثم تمتلئ الخانات هنا وفي «بيانات الشركة» بما يجده.'
    [rid] = reads(pg)
    claude(pg, rid, state='done', answer=dict(READ_ANSWER, applicant='', holder='Example Biologicals Ltd.'), company=CO_ANSWER,
           papers=APPROVAL + [LICENCE], said='ولم يجد eBOX في المجلد سعر المستحضر.')
    pg.wait_for_selector('#drive-msg.ok:has-text("مما قرأه eBOX")')
    assert pg.inner_text('#drive-msg') == ('مُلئت ٥ خانات مما قرأه eBOX من الرابط. راجع الخانات المعلَّمة ثم احفظ. '
                                           'ومنه مُلئت «بيانات الشركة» ببيانات «Example Biologicals Ltd.» لتراجعها. ولم يجد eBOX في المجلد سعر المستحضر.')
    r = reads(pg)[rid]
    assert r['applied'] and r['co_applied']
    until(pg, "JSON.parse(localStorage.getItem('ebox-company-draft') || '{}').co === %s" % json.dumps(rid))    # kept as his unsaved sheet is
    pg.evaluate('window.scrollTo(0, document.body.scrollHeight)')
    pg.click('#next-product button[data-next]')
    at(pg, 'company')
    assert pg.input_value('#cf-name_en') == 'Example Biologicals Ltd.' and pg.input_value('#cf-license') == 'Manufacturing licence No. 0000 (made up)'
    assert pg.input_value('#cf-address_en') == 'Plot 1, Example Road, Example City, India' and pg.input_value('#cf-cr') == ''
    assert 'licence.pdf' in pg.inner_text('#cmarks-license') and pg.inner_text('#cstate') == 'ورقة جديدة لم تُحفظ'
    top = pg.inner_text('#co-read')
    assert ('ملأ eBOX هذه الورقة مما وجده في «Examplin papers» حين قرأه أول مرة: ٣ خانات من بيانات «Example Biologicals Ltd.». '
            'راجع الخانات المعلَّمة ثم احفظ.') in top
    assert 'لا سجل تجاري ولا بطاقة ضريبية في المجلد.' in top and 'شهادة GMP في المجلد انتهت صلاحيتها.' in top
    assert not pg.query_selector('[data-coread]') and len(sent(pg)) == 1 and len(reads(pg)) == 1          # nothing asked of eBOX again
    pg.click('#next-company button[data-next]')
    at(pg, 'files')
    sid = pg.evaluate("[...window.__docs.keys()].find((p) => p.startsWith('sheets/'))")[7:]
    cid = doc(pg, 'runs/' + sid)['company']
    c = doc(pg, 'companies/' + cid)
    assert c['name_en'] == 'Example Biologicals Ltd.' and c['reading_notes'] == CO_ANSWER['remarks']
    assert [(p['name'], p['drive']) for p in c['papers']] == [('licence.pdf', LICENCE['drive'])]          # the paper its data came from
    pg.click('#tab-company')
    assert pg.is_hidden('#co-read')                                                     # saved: the sheet speaks for itself
    pg.fill('#cf-name_en', '')                                                           # applied once: the reading seen again fills nothing again
    claude(pg, rid, said='ولم يجد eBOX في المجلد سعر المستحضر.')
    pg.wait_for_timeout(200)
    assert pg.input_value('#cf-name_en') == ''
    clean(pg)


def test_the_company_found_by_the_first_reading_waits_for_a_free_sheet_and_never_takes_the_dossiers_own(make):
    """A dossier that has its company keeps it: the company part is not applied over it. A dossier without one takes it when its
    company sheet is a new one left blank — here after he set aside the saved company he had opened. And a reading that found none
    of the company's papers says so above the sheet, with nothing offered to read again."""
    pg = make(seed=seeded(run_of('files', source=EMPTY)))
    at(pg, 'files')
    drive(pg)
    pg.click('#tab-product')
    ask_read(pg, 'https://drive.google.com/drive/folders/FOLDERmadeup03')
    [rid] = reads(pg)
    claude(pg, rid, state='done', answer=dict(READ_ANSWER, holder='Example Biologicals Ltd.'), company=CO_ANSWER, papers=[LICENCE], said='ولم يجد eBOX في المجلد سعر المستحضر.')
    pg.wait_for_selector('#drive-msg.ok:has-text("مما قرأه eBOX")')
    assert 'بيانات الشركة' not in pg.inner_text('#drive-msg') and not reads(pg)[rid].get('co_applied')
    pg.click('#tab-company')
    assert pg.input_value('#cf-name_en') == 'Example Pharma S.A.E.' and pg.is_hidden('#co-read')      # the dossier's own company, as it was
    assert doc(pg, 'companies/' + CID) == COMPANY

    asked_read = {'tab': 'product', 'link': CO_LINK, 'id': 'FOLDERmadeup01', 'kind': 'folder', 'name': 'Examplin papers', 'sheet': SID,
                  'at': '2026-12-07T09:00:00.000Z', 'sent': True, 'listed': True, 'files': 4, 'state': 'asked'}
    kept = dict(SHEET, drive_reads=[{'rid': CO_RID, 'link': CO_LINK, 'id': 'FOLDERmadeup01', 'kind': 'folder', 'name': 'Examplin papers',
                                     'at': '2026-12-07T09:00:00.000Z', 'off': False}])
    pg2 = make(seed={**seeded(dict(run_of('company', source=EMPTY), company=None)), 'sheets/' + SID: kept, 'reads/' + CO_RID: asked_read})
    at(pg2, 'company')
    pg2.click(f'#next-company [data-company="{CID}"]')                                   # he opens a saved company while eBOX reads
    until(pg2, "document.querySelector('#cf-name_en').value === 'Example Pharma S.A.E.'")
    claude(pg2, CO_RID, state='done', answer=READ_ANSWER, company=CO_ANSWER, papers=[LICENCE], applied='2026-12-07T09:30:00.000Z')
    pg2.wait_for_timeout(300)
    assert not reads(pg2)[CO_RID].get('co_applied') and pg2.input_value('#cf-name_en') == 'Example Pharma S.A.E.' and pg2.is_hidden('#co-read')
    pg2.click('#cnew')                                                                   # then sets it aside for a new sheet: the reading's company fills it
    until(pg2, "document.querySelector('#cf-name_en').value === 'Example Biologicals Ltd.'")
    assert reads(pg2)[CO_RID]['co_applied'] and 'مما وجده في «Examplin papers»' in pg2.inner_text('#co-read')
    assert doc(pg2, 'companies/' + CID) == COMPANY
    clean(pg2)

    pg3 = make(seed={**seeded(dict(run_of('company', source=EMPTY), company=None)),
                     'sheets/' + SID: dict(SHEET, drive_reads=[{'rid': CO_RID, 'link': CO_LINK, 'id': 'FOLDERmadeup01', 'kind': 'folder', 'name': 'Examplin papers',
                                                                'at': '2026-12-07T09:00:00.000Z', 'off': False}]),
                     'reads/' + CO_RID: {'tab': 'product', 'link': CO_LINK, 'id': 'FOLDERmadeup01', 'kind': 'folder', 'name': 'Examplin papers', 'sheet': SID,
                                         'at': '2026-12-07T09:00:00.000Z', 'sent': True, 'listed': True, 'files': 4, 'state': 'done', 'answer': READ_ANSWER,
                                         'company': None, 'papers': APPROVAL, 'applied': '2026-12-07T09:30:00.000Z'}})
    at(pg3, 'company')
    pg3.wait_for_selector('#co-read:not([hidden])')
    assert pg3.inner_text('#co-read').endswith('لم يجد eBOX في «Examplin papers» أوراقَ الشركة التي يُقدَّم الملف باسمها. '
                                               'املأ بياناتها في الورقة، أو ضع رابط أوراقها واضغط «اقرأه من مكانه».')
    assert not pg3.query_selector('[data-coread]') and pg3.input_value('#cf-name_en') == ''
    clean(pg3)


CO_RID, CO_LINK = 'rd-20261207-made01', 'https://drive.google.com/drive/folders/FOLDERmadeup01?usp=sharing'


def co_offered(make):
    """A dossier without a company whose product sheet was read from a Drive link, on its company sheet."""
    kept = dict(SHEET, applicant='', holder='Example Biologicals Ltd.',
                drive_reads=[{'rid': CO_RID, 'link': CO_LINK, 'id': 'FOLDERmadeup01', 'kind': 'folder', 'name': 'Examplin papers', 'at': '2026-12-06T23:23:01.139Z', 'off': False}])
    run = run_of('company', source=EMPTY)
    run.pop('company')
    pg = make(seed={**seeded(run), 'sheets/' + SID: kept,
                    'reads/' + CO_RID: {'tab': 'product', 'link': CO_LINK, 'id': 'FOLDERmadeup01', 'kind': 'folder', 'name': 'Examplin papers', 'sheet': None,
                                        'at': '2026-12-06T23:23:01.139Z', 'sent': True, 'listed': True, 'files': 4, 'state': 'done', 'answer': READ_ANSWER,
                                        'applied': '2026-12-06T23:44:07.468Z'}})
    at(pg, 'company')
    drive(pg)
    pg.wait_for_selector('#co-read:not([hidden])')
    return pg


def co_asked(pg):
    pg.click('#co-read [data-coread]')
    until(pg, "[...window.__docs.keys()].filter((p) => /^reads\\/[^/]+$/.test(p)).length === 2")
    [rid] = [r for r in reads(pg) if r != CO_RID]
    return rid


def test_a_dossier_read_from_a_drive_link_offers_the_same_link_for_its_company(make):
    """His choice of 7/12, a vaccine made in its maker's name: «eBOX يقرا بياناتها من فولدر اللقاح نفسه ويملا بيها صفحة الشركة». While the
    dossier has no company, the company sheet offers the link the product sheet was read from, read where it is for the dossier's applicant,
    else its holder; eBOX's answer fills the sheet; «التالي» saves it, links it and shows the files from the top."""
    pg = co_offered(make)
    top = pg.inner_text('#co-read')
    assert 'قُرئت بيانات المستحضر من «Examplin papers» على Google Drive' in top and 'صاحب الترخيص «Example Biologicals Ltd.»' in top
    bar = pg.inner_text('#next-company')
    assert bar.startswith('اقرأ بيانات الشركة من رابط المستحضر، أو اختر شركة محفوظة، أو املأ بياناتها في الورقة. ولك أن تضغط «التالي» وتكملها لاحقًا.')
    assert pg.query_selector('#next-company [data-coread]') and pg.query_selector(f'#next-company [data-company="{CID}"]')      # the saved ones stay offered
    rid = co_asked(pg)
    r = reads(pg)[rid]
    assert (r['tab'], r['link'], r['id'], r['kind'], r['sheet'], r['state'], r['dossier'], r['company'], r['role']) == (
        'company', CO_LINK, 'FOLDERmadeup01', 'folder', None, 'asked', SID, 'Example Biologicals Ltd.', 'holder')
    assert sent(pg)[-1]['text'] == f'اقرأ من مكانه على Google Drive ما يملأ «بيانات الشركة» — الطلب ({rid}).'
    pg.wait_for_selector('#co-read .msg.ok:has-text("أُرسل إلى eBOX")')
    assert not pg.query_selector('#co-read [data-coread]') and not pg.query_selector('#next-company [data-coread]')      # asked once
    assert pg.is_visible('#co-read [data-costop]') and pg.inner_text('#drive-msg') == '' and pg.is_hidden('#drive-stop')   # said once, where he asked
    claude(pg, rid, state='reading', say='يقرأ eBOX الرابط الآن على Google Drive (٤ ملفات).')
    pg.wait_for_selector('#co-read .msg.run:has-text("يقرأ eBOX الرابط الآن")')
    claude(pg, rid, state='done', answer={'name_en': 'Example Biologicals Ltd.', 'address_en': 'Plot 1, Example Road, Example City, India',
                                          'license': 'Manufacturing licence No. 0000 (made up)',
                                          'where': {'name_en': {'file': 'licence.pdf', 'page': 1}, 'address_en': {'file': 'licence.pdf', 'page': 1}}},
           papers=[{'name': 'licence.pdf', 'drive': 'https://drive.google.com/open?id=f3'}], said='ولم يجد eBOX في المجلد الختم ولا التوقيع.')
    until(pg, "document.querySelector('#cf-name_en').value === 'Example Biologicals Ltd.'")
    assert pg.input_value('#cf-address_en') == 'Plot 1, Example Road, Example City, India' and reads(pg)[rid]['applied']
    pg.wait_for_selector('#co-read .msg.ok:has-text("مُلئت ٣ خانات مما قرأه eBOX من الرابط")')
    assert not pg.query_selector('#co-read [data-costop]') and pg.inner_text('#drive-msg') == ''
    pg.evaluate('window.scrollTo(0, document.body.scrollHeight)')
    pg.click('#next-company button[data-next]')
    at(pg, 'files')
    cid = doc(pg, 'runs/' + SID)['company']
    assert cid != CID and doc(pg, 'companies/' + cid)['name_en'] == 'Example Biologicals Ltd.' and doc(pg, 'runs/' + SID)['reached'] == 'files'
    assert doc(pg, 'companies/' + CID) == COMPANY                                       # the saved one is as it was
    assert pg.evaluate('window.scrollY') == 0                                           # the files are seen from the top
    pg.click('#tab-company')
    assert pg.is_hidden('#co-read')                                                     # the company is the dossier's now
    clean(pg)


def test_a_company_read_from_the_product_link_is_withdrawn_where_it_was_asked(make):
    pg = co_offered(make)
    rid = co_asked(pg)
    pg.click('#co-read [data-costop]')
    until(pg, f"(window.__docs.get('reads/{rid}') || {{}}).state === 'withdrawn'")
    pg.wait_for_selector('#co-read [data-coread]')                                     # offered again
    pg.wait_for_timeout(300)                                                           # the store's word of the withdrawal has come back
    assert pg.inner_text('#drive-msg') == 'أُلغي طلب قراءة الرابط.' and pg.is_hidden('#drive-stop')
    claude(pg, rid, state='done', answer={'name_en': 'Example Biologicals Ltd.'})      # an answer after he withdrew it is not applied
    pg.wait_for_timeout(300)
    assert pg.input_value('#cf-name_en') == '' and not reads(pg)[rid].get('applied')
    clean(pg)


def test_a_request_withdrawn_or_failed_is_said_and_where_claude_cannot_be_reached_the_chat_is(make):
    pg = make(init="window.__canSend = 'no_session';")
    drive(pg)
    msg = ask_read(pg, 'https://drive.google.com/drive/folders/FOLDERmadeup03', 'bad')
    assert msg == 'حُفظ طلبك، ولم يصل إلى eBOX من الصفحة. قل لـ eBOX في المحادثة: «كمل».' and not sent(pg)
    [rid] = reads(pg)
    assert reads(pg)[rid]['sent'] is False and reads(pg)[rid]['state'] == 'asked'
    until(pg, "!!localStorage.getItem('ebox-sheet-draft')")
    draft = pg.evaluate("JSON.parse(localStorage.getItem('ebox-sheet-draft'))")
    assert [e['rid'] for e in draft['reads']] == [rid]                         # an unsaved sheet keeps its request in its draft
    pg.click('#drive-stop')
    pg.wait_for_selector('#drive-msg:has-text("أُلغي طلب قراءة الرابط.")')
    until(pg, f"window.__docs.get('reads/{rid}').state === 'withdrawn'")
    claude(pg, rid, state='done', answer=READ_ANSWER)                         # an answer to a request he withdrew fills nothing
    pg.wait_for_timeout(200)
    assert pg.input_value('#f-name') == '' and pg.is_hidden('#drive-stop')
    pg.evaluate("window.__canSend = 'available'")
    pg.click('#tab-product')                                                  # shown again: whether eBOX can be asked is looked at again
    pg.wait_for_timeout(100)
    ask_read(pg, 'https://drive.google.com/drive/folders/FOLDERmadeup01')
    rid2 = [r for r in reads(pg) if r != rid][0]
    claude(pg, rid2, state='failed', why='لا يصل eBOX إلى هذا المجلد: شاركه مع حسابك، ثم اطلب القراءة مرة أخرى.')
    pg.wait_for_selector('#drive-msg.bad:has-text("لا يصل eBOX إلى هذا المجلد")')
    assert pg.is_hidden('#drive-stop') and pg.input_value('#f-name') == ''


def test_a_link_his_drive_does_not_give_is_not_asked_and_without_his_connector_claude_lists_it(make):
    pg = make()
    drive(pg)
    msg = ask_read(pg, 'https://drive.google.com/file/d/NOSUCHmade001/view', 'bad')
    assert 'File not found' in msg and not sent(pg) and not reads(pg)
    msg = ask_read(pg, 'https://docs.google.com/document/d/GDOCmadeup0001/edit')        # a Google document is read where it is too
    [rid] = reads(pg)
    assert doc(pg, f'reads/{rid}/listing/0')['gdocs'][0]['id'] == 'GDOCmadeup0001' and reads(pg)[rid]['files'] == 1
    bare = make(without=('mcp',))
    assert bare.is_visible('#drive-read') and bare.is_hidden('#drive-go') and 'حتى ١٠ ميجابايت' not in bare.inner_text('#drive-how')
    ask_read(bare, 'https://drive.google.com/drive/folders/FOLDERmadeup01')
    [rid] = reads(bare)
    r = reads(bare)[rid]
    assert (r['kind'], r['name'], r['listed'], r['files']) == ('folder', None, False, None) and not doc(bare, f'reads/{rid}/listing/0')
    nostore = make(without=('db',))
    assert nostore.is_hidden('#drive-read') and nostore.is_visible('#drive-go')       # without the store: only bringing it here, as before


def test_erasing_a_dossier_takes_what_claude_was_asked_to_read_for_it(make):
    pg = make(seed=seeded(run_of('files', source=EMPTY)))
    at(pg, 'files')
    drive(pg)
    pg.click('#tab-product')
    ask_read(pg, 'https://drive.google.com/drive/folders/FOLDERmadeup03')
    [rid] = reads(pg)
    to_trash(pg)
    assert reads(pg) and doc(pg, f'reads/{rid}/listing/0') and doc(pg, 'sheets/' + SID)   # soft: the reading eBOX was asked for is kept
    open_trash(pg)
    erase_forever(pg, SID)
    pg.wait_for_selector('#bar-items .msg.ok')
    assert not reads(pg) and not doc(pg, f'reads/{rid}/listing/0') and not doc(pg, 'sheets/' + SID)


@pytest.mark.parametrize('width', [390, 1280])
def test_the_link_box_on_a_phone_and_in_the_dark(make, width):
    pg = make(width=width, dark=True)
    drive(pg)
    ask_read(pg, 'https://drive.google.com/drive/folders/FOLDERmadeup01')
    pg.wait_for_selector('#drive-stop', state='visible')
    assert pg.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    for b in ('#drive-read', '#drive-go', '#drive-stop', '#drive-msg'):
        assert pg.evaluate("""(s) => { const e = document.querySelector(s), r = e.getBoundingClientRect(), n = document.querySelector('#drive').getBoundingClientRect();
            const h = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
            return r.width > 0 && r.left >= n.left - 1 && r.right <= n.right + 1 && !!h && (h === e || e.contains(h)); }""", b), b
    assert pg.evaluate("getComputedStyle(document.querySelector('#drive-read')).color") != pg.evaluate("getComputedStyle(document.querySelector('#drive-go')).color")


S01 = 'S-01@Examplinol (IN)|Example API Co.'


def edits_now(pg):
    return {k: x for k, x in (doc(pg, 'runs/' + SID).get('edits') or {}).items() if x}      # a key set to null is taken away by the store


def edits_are(pg, n):
    until(pg, "Object.values((window.__docs.get('runs/%s') || {}).edits || {}).filter(Boolean).length === %d" % (SID, n))


def pressed(pg):
    """The pages of the document in front of him that he has chosen."""
    return pg.evaluate("[...document.querySelectorAll('#room-front .pv-p[aria-pressed=\"true\"]')].map((b) => +b.dataset.page)")


def marks(pg):
    """What his edits will do to each page of the document in front of him, as its pages say it."""
    return dict(pg.evaluate("[...document.querySelectorAll('#room-front .pv-p[data-mark]')].map((b) => [+b.dataset.page, b.dataset.mark])"))


def faint(pg):
    """The pages of the document in front of him that his edits take out of it: shown faint."""
    return pg.evaluate("[...document.querySelectorAll('#room-front .pv-p[data-out]')].map((b) => +b.dataset.page)")


def ed_rows(pg):
    """His edits as the item in front of him says them: [what, its chip, the press on it]."""
    return pg.evaluate("""[...document.querySelectorAll('#room-front .room-eds li')].map((li) => [li.children[0].textContent,
        li.querySelector('.chip').textContent, (li.querySelector('button') || {}).textContent || null])""")


def in_front(pg, slot, module):
    if not pg.evaluate("(m) => document.querySelector('.room-mod[data-module=\"' + m + '\"]').open", module):
        pg.click(f'.room-mod[data-module="{module}"] > summary')
    pg.click(room_item(slot) + ' .room-acts [data-room-at]')
    drawn(pg, 1, root='#room-front')
    until(pg, "(document.querySelector('#room-ed [data-ed-op=\"remove\"]') || {disabled: true}).disabled === false")     # its pages known: what he does can be pressed


def test_in_the_review_he_chooses_pages_of_the_document_in_front_of_him_and_takes_them_out_turns_or_moves_them(make):
    """His words of 6/12: «تعرض المستند و تديني كنترول ازيد جدا عليها تعديل استبدال رفع … و انت تعدلها و تظبطها». In the document in
    front of him he chooses pages — pressed in its view, or typed as their numbers (Arabic digits too) — and takes them out («احذفها»),
    turns them («دوّرها») or moves them to another item («انقلها إلى البند»), each asked once before it is kept. Kept in the run
    document with the item, the document's place among its documents, its CRC-32 and size in the package he saw and his pages; then
    its pages say what will become of them, each item says them, «تراجع» takes one back, and one press sends them with the rest."""
    out, files, _ = ctd_copy()
    room = room_record(out, files)
    pg = room_page(make, room, out, hash='#room')
    at(pg, 'room')
    s1 = files['Examplin/m3/32s/3.2.S.1 General information.pdf']
    in_front(pg, S01, '3')
    assert pg.inner_text('#room-ed > p.s') == ('عدّل هذا المستند: اختر صفحات منه فاحذفها أو أدرها أو انقلها إلى بند آخر، أو أخرجه كله من البند. '
                                              'لا يتغيّر الملف حتى تضغط «حدّث الملف بما أضفت».')
    assert [b.inner_text() for b in pg.query_selector_all('#room-ed button')] == ['اختر صفحات', 'أخرج المستند من البند', 'أرسل الطلب']   # and «أرسل الطلب» of room C
    assert not pg.query_selector('#room-front .pv-pages.pv-sel, #room-front .pv-p[role="button"]')       # its pages are not pressed until he chooses
    pg.click('[data-ed-sel]')
    assert pg.evaluate('document.activeElement.id') == 'room-ed-p' and pg.inner_text('[data-ed-sel]') == 'إنهاء اختيار الصفحات'
    assert pg.inner_text('#room-ed-n') == 'لم تختر صفحة بعد.' and all(pg.is_disabled(f'[data-ed-op="{op}"]') for op in ('drop', 'turn', 'move'))
    # pressed in its view, by the pointer or the keyboard
    pg.click('#room-front .pv-p[data-page="2"]')
    pg.click('#room-front .pv-p[data-page="4"]')
    assert pressed(pg) == [2, 4] and pg.input_value('#room-ed-p') == '2,4' and pg.inner_text('#room-ed-n') == 'اخترتَ الصفحات ٢، ٤ من ٥ صفحات.'
    assert not pg.is_disabled('[data-ed-op="drop"]') and pg.get_attribute('#room-front .pv-p[data-page="4"]', 'aria-label') == 'الصفحة ٤'
    pg.focus('#room-front .pv-p[data-page="4"]')
    pg.keyboard.press('Enter')
    assert pressed(pg) == [2]
    # typed: Arabic digits, a dash and an Arabic comma; pages it does not have are said, and nothing can be pressed
    pg.fill('#room-ed-p', '١–٣، ٥')
    assert pressed(pg) == [1, 2, 3, 5] and pg.inner_text('#room-ed-n') == 'اخترتَ الصفحات ١–٣، ٥ من ٥ صفحات.'
    pg.fill('#room-ed-p', '4-7')
    assert pg.inner_text('#room-ed-n') == 'اكتب أرقام صفحات بين ١ و٥، مثل 1-3, 5.' and pressed(pg) == [] and pg.is_disabled('[data-ed-op="drop"]')
    # «احذفها»: asked, then kept
    pg.fill('#room-ed-p', '1-2')
    pg.click('[data-ed-op="drop"]')
    assert pg.inner_text('#room-ed-ask') == 'تُحذف من «3.2.S.1 General information» الصفحات ١–٢ حين يُحدَّث الملف بما أضفت. أتريد ذلك؟'
    assert [b.inner_text() for b in pg.query_selector_all('#room-ed button')] == ['نعم، احذفها', 'إلغاء'] and pg.evaluate('document.activeElement.dataset.edOk') == '1'
    assert not edits_now(pg)
    pg.click('[data-ed-ok]')
    edits_are(pg, 1)
    (i1, e1), = edits_now(pg).items()
    assert {k: v for k, v in e1.items() if k != 'at'} == {'s': S01, 'k': 0, 'crc': s1[4], 'size': s1[5], 'op': 'drop', 'p': '1-2', 'name': '3.2.S.1 General information'}
    assert re.fullmatch(r'\d{4}-\d\d-\d\dT[\d:.]+Z', e1['at'])
    until(pg, "!!document.querySelector('#room-front .pv-p[data-page=\"1\"][data-mark]')")
    assert marks(pg) == {1: 'تُحذف', 2: 'تُحذف'} and pg.inner_text('[data-ed-sel]') == 'اختر صفحات' and not pg.query_selector('#room-ed-p')
    assert ed_rows(pg) == [['تُحذف من «3.2.S.1 General information» الصفحات ١–٢', 'لم يُرسل بعد', 'تراجع']]
    # «دوّرها»: the way he chose
    pg.click('[data-ed-sel]')
    pg.click('#room-front .pv-p[data-page="3"]')
    pg.select_option('#room-ed-a', '180')
    pg.click('[data-ed-op="turn"]')
    assert pg.inner_text('#room-ed-ask') == 'تُدار الصفحة ٣ من «3.2.S.1 General information» نصف دورة حين يُحدَّث الملف بما أضفت. أتريد ذلك؟'
    pg.click('[data-ed-ok]')
    edits_are(pg, 2)
    # «انقلها إلى البند»: the item first, then asked
    pg.click('[data-ed-sel]')
    pg.fill('#room-ed-p', '5')
    pg.click('[data-ed-op="move"]')
    assert pg.inner_text('#room-ed-n') == 'اختر أولًا البند الذي تُنقل إليه الصفحات.' and pg.evaluate('document.activeElement.id') == 'room-ed-to'
    assert not pg.query_selector('#room-ed-ask')
    to = pg.evaluate("[...document.querySelectorAll('#room-ed-to option')].map((o) => [o.value, o.textContent])")
    assert to[0] == ['', 'اختر البند الذي تُنقل إليه…'] and ['P-05', '3.2.P.5 — ضبط المستحضر النهائي'] in to and S01 not in [v for v, _ in to]
    assert len(to) == 1 + 8                                                 # every other item of the dossier
    pg.select_option('#room-ed-to', 'P-05')
    assert pg.inner_text('#room-ed-n') == 'اخترتَ الصفحة ٥ من ٥ صفحات.'
    pg.click('[data-ed-op="move"]')
    assert pg.inner_text('#room-ed-ask') == ('تُنقل الصفحة ٥ من «3.2.S.1 General information» إلى البند 3.2.P.5 «ضبط المستحضر النهائي» حين يُحدَّث الملف بما أضفت: '
                                            'تخرج من هذا المستند، وتوضع في ذلك البند مستندًا قائمًا بذاته. أتريد ذلك؟')
    pg.click('[data-ed-ok]')
    edits_are(pg, 3)
    assert sorted((x['op'], x['p'], x.get('a'), x.get('to')) for x in edits_now(pg).values()) == [('drop', '1-2', None, None), ('move', '5', None, 'P-05'), ('turn', '3', 180, None)]
    until(pg, "!!document.querySelector('#room-front .pv-p[data-page=\"5\"][data-mark]')")
    assert marks(pg) == {1: 'تُحذف', 2: 'تُحذف', 3: 'تُدار نصف دورة', 5: 'تُنقل إلى بند آخر'} and faint(pg) == [1, 2, 5]     # a page turned stays
    assert ed_rows(pg)[1:] == [['تُدار الصفحة ٣ من «3.2.S.1 General information» نصف دورة', 'لم يُرسل بعد', 'تراجع'],
                               ['تُنقل الصفحة ٥ من «3.2.S.1 General information» إلى البند 3.2.P.5 «ضبط المستحضر النهائي»', 'لم يُرسل بعد', 'تراجع']]
    assert pg.inner_text('#room-send p') == 'لم يُرسل إلى eBOX بعد: ٣ تعديلات.'
    assert 'تعديلاتك على مستنداته: ٣' in pg.inner_text(room_item(S01)) and 'تعديلاتك على مستنداته: ١' in pg.inner_text(room_item('P-05'))
    # the item his page goes to says it too, and «تراجع» there takes it back
    pg.click(room_item('P-05') + ' .room-acts [data-room-at]')
    pg.wait_for_selector('#room-front .room-eds')
    assert ed_rows(pg) == [['تُنقل إليه الصفحة ٥ من «3.2.S.1 General information» (البند 3.2.S.1.1 «المعلومات العامة»)', 'لم يُرسل بعد', 'تراجع']]
    pg.click('#room-front .room-eds [data-room-unedit]')
    edits_are(pg, 2)
    pg.wait_for_selector('#room-front .room-eds', state='detached')
    assert pg.inner_text('#room-send p') == 'لم يُرسل إلى eBOX بعد: تعديلان.'
    # one press sends them with the rest
    pg.click('[data-room-send]')
    until(pg, "!!(window.__docs.get('runs/%s') || {}).review" % SID)
    in_front(pg, S01, '3')
    assert [r[1:] for r in ed_rows(pg)] == [['أُرسل إلى eBOX', 'تراجع']] * 2 and marks(pg) == {1: 'تُحذف', 2: 'تُحذف', 3: 'تُدار نصف دورة'}
    # on a phone, choosing pages: the page does not widen
    pg.click('[data-ed-sel]')
    pg.set_viewport_size({'width': 390, 'height': 800})
    pg.wait_for_selector('#room-ed-p')
    assert pg.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    pg.click('#room-front .pv-p[data-page="4"]')
    assert pressed(pg) == [4]


def test_in_the_review_a_document_taken_out_of_its_item_and_what_claude_made_of_his_edits(make):
    """A whole document taken out of its item («أخرج المستند من البند») is asked first — as is taking out all its pages, which says
    the document leaves its item. Once eBOX has read his edits its record says each beside its item and whether it is in the file
    yet; «تراجع» on one is an edit of his that takes it back («ألغِ التراجع» lets go of that before it is sent); one eBOX could not
    take says why, and «أزله» lets go of it. What the file was made with is let go of from the run document when he next edits."""
    out, files, _ = ctd_copy()
    room = room_record(out, files)
    pg = room_page(make, room, out, hash='#room')
    at(pg, 'room')
    smpc = files['Examplin/m1/eg/1.1.9 SmPC (English).pdf']
    in_front(pg, 'M1-09', '1')
    pg.click('[data-ed-op="remove"]')
    assert pg.inner_text('#room-ed-ask') == ('يُخرج «1.1.9 SmPC (English)» من هذا البند حين يُحدَّث الملف بما أضفت، فلا يكون في الملف الإلكتروني ولا في حزمة التقديم. '
                                            'أتريد ذلك؟')
    assert [b.inner_text() for b in pg.query_selector_all('#room-ed button')] == ['نعم، أخرجه', 'إلغاء']
    pg.click('[data-ed-no]')
    assert not pg.query_selector('#room-ed-ask') and pg.evaluate('document.activeElement.dataset.edSel') == '1' and not edits_now(pg)
    pg.click('[data-ed-sel]')
    pg.fill('#room-ed-p', '1-3')
    pg.click('[data-ed-op="drop"]')
    assert pg.inner_text('#room-ed-ask') == 'هذه كل صفحات «1.1.9 SmPC (English)»: يُخرج المستند من هذا البند حين يُحدَّث الملف بما أضفت. أتريد ذلك؟'
    pg.click('[data-ed-no]')
    assert pg.input_value('#room-ed-p') == '1-3' and pressed(pg) == [1, 2, 3]                # his choice stays as it was
    pg.click('[data-ed-sel]')                                               # done choosing
    assert pressed(pg) == [] and not pg.query_selector('#room-ed-p')
    pg.click('[data-ed-op="remove"]')
    pg.click('[data-ed-ok]')
    edits_are(pg, 1)
    (rm, e1), = edits_now(pg).items()
    assert {k: v for k, v in e1.items() if k != 'at'} == {'s': 'M1-09', 'k': 0, 'crc': smpc[4], 'size': smpc[5], 'op': 'remove', 'name': '1.1.9 SmPC (English)'}
    until(pg, "!!document.querySelector('#room-front .pv-p[data-mark]')")
    assert marks(pg) == {p: 'يُخرج المستند من البند' for p in (1, 2, 3)}
    assert ed_rows(pg) == [['يُخرج «1.1.9 SmPC (English)» من هذا البند', 'لم يُرسل بعد', 'تراجع']]
    in_front(pg, S01, '3')
    pg.click('[data-ed-sel]')
    pg.click('#room-front .pv-p[data-page="1"]')
    pg.click('[data-ed-op="drop"]')
    pg.click('[data-ed-ok]')
    edits_are(pg, 2)
    dr = next(i for i, x in edits_now(pg).items() if x['op'] == 'drop')
    pg.click('[data-room-send]')
    until(pg, "!!(window.__docs.get('runs/%s') || {}).review" % SID)
    run = doc(pg, 'runs/' + SID)
    # eBOX's record: the one taken, waiting for the file to be built again; the other refused, and why
    why = 'الصفحة الأولى غلاف المستند، وحذفها يُسقط عنوانه.'
    later = json.loads(json.dumps(room))
    its = {i['s']: i for m in later['modules'] for g in m['groups'] for i in g['items']}
    its['M1-09'].update(ed=[[rm, 'أخرجتَ «1.1.9 SmPC (English)» من هذا البند.', 'wait']], w=1)
    later.update(request=run['review']['id'], since10=1, eds={rm: ['taken'], dr: ['refused', why]})
    pg.evaluate('([p, d]) => window.__seed(p, d)', [f'runs/{SID}/steps/room', later])
    pg.wait_for_selector('#room-front .room-eds .chip.bad')
    assert ed_rows(pg) == [['تُحذف من «3.2.S.1 General information» الصفحة ١ — ' + why, 'لم يُقبل', 'أزله']] and marks(pg) == {}
    pg.click('#room-front .room-eds [data-room-unedit]')
    edits_are(pg, 1)
    pg.wait_for_selector('#room-front .room-eds', state='detached')
    assert rm in edits_now(pg)
    in_front(pg, 'M1-09', '1')
    assert ed_rows(pg) == [['أخرجتَ «1.1.9 SmPC (English)» من هذا البند.', 'لم يدخل الملف بعد', 'تراجع']] and len(marks(pg)) == 3
    assert not pg.query_selector('#room-send p') or 'لم يُرسل' not in pg.inner_text('#room-send p')
    # «تراجع»: an edit of his that takes it back, said as not sent yet; «ألغِ التراجع» lets go of it
    pg.click('#room-front .room-eds [data-room-undo]')
    edits_are(pg, 2)
    (u, eu), = [(i, x) for i, x in edits_now(pg).items() if i != rm]
    assert {k: v for k, v in eu.items() if k != 'at'} == {'op': 'undo', 'u': rm, 's': 'M1-09'}
    pg.wait_for_selector('#room-front .room-eds [data-room-unedit]')
    assert ed_rows(pg) == [['أخرجتَ «1.1.9 SmPC (English)» من هذا البند.', 'تراجعتَ عنه — لم يُرسل بعد', 'ألغِ التراجع']] and marks(pg) == {}
    assert pg.inner_text('#room-send p') == 'لم يُرسل إلى eBOX بعد: تعديل واحد.'
    pg.click('#room-front .room-eds [data-room-unedit]')
    edits_are(pg, 1)
    pg.wait_for_selector('#room-front .room-eds [data-room-undo]')
    assert ed_rows(pg) == [['أخرجتَ «1.1.9 SmPC (English)» من هذا البند.', 'لم يدخل الملف بعد', 'تراجع']] and len(marks(pg)) == 3
    # the file built again with it: in the file, its document gone from the item; his next edit lets go of it in the run document
    done = json.loads(json.dumps(later))
    its = {i['s']: i for m in done['modules'] for g in m['groups'] for i in g['items']}
    its['M1-09'].update(ed=[[rm, 'أخرجتَ «1.1.9 SmPC (English)» من هذا البند.', 'done']], st='missing', f=[])
    its['M1-09'].pop('w')
    done.update(since10=0, eds={rm: ['taken']})
    pg.evaluate('([p, d]) => window.__seed(p, d)', [f'runs/{SID}/steps/room', done])
    pg.wait_for_selector('#room-front .room-eds .chip.ready')
    assert ed_rows(pg) == [['أخرجتَ «1.1.9 SmPC (English)» من هذا البند.', 'في الملف', 'تراجع']] and not pg.query_selector('#room-front .room-pv, #room-ed')
    assert pg.inner_text('#room-doc .hint') == 'لا مستند لهذا البند في الملف بعد.'
    in_front(pg, S01, '3')
    pg.click('[data-ed-sel]')
    pg.click('#room-front .pv-p[data-page="2"]')
    pg.select_option('#room-ed-a', '270')
    pg.click('[data-ed-op="turn"]')
    pg.click('[data-ed-ok]')
    until(pg, "!((window.__docs.get('runs/%s') || {}).edits || {})['%s']" % (SID, rm))
    until(pg, "!!document.querySelector('#room-front .pv-p[data-page=\"2\"][data-mark]')")
    (_, e2), = edits_now(pg).items()
    assert (e2['op'], e2['p'], e2['a']) == ('turn', '2', 270) and marks(pg) == {2: 'تُدار ربع دورة'}


def reqs_now(pg):
    return {k: x for k, x in (doc(pg, 'runs/' + SID).get('reqs') or {}).items() if x}      # a key set to null is taken away by the store


def test_in_the_review_he_asks_claude_for_a_content_change_on_a_document_and_sees_it_as_before_after(make):
    """His words of 6/12: «عايزها تعرض المستند و تديني كنترول ازيد جدا عليها تعديل». A change in a document's content he cannot make
    himself — a wrong date, name or number — he asks eBOX for, in the document in front of him: he writes the request, may name its
    pages, and one press keeps it. It waits said «لم يُرسل بعد» until he sends his review; then eBOX's record carries it back as
    «بعد ← قبل» once done. He takes one back before eBOX reads it with «تراجع»."""
    out, files, _ = ctd_copy()
    room = room_record(out, files)
    smpc = files['Examplin/m1/eg/1.1.9 SmPC (English).pdf']
    pg = room_page(make, room, out, hash='#room')
    at(pg, 'room')
    in_front(pg, 'M1-09', '1')                                             # the SmPC in front of him (three pages)
    assert 'اطلب من eBOX تعديلًا في محتوى هذا المستند' in pg.inner_text('#room-ed .room-req-new')
    req = '#room-ed .room-req-new textarea'
    # nothing typed: nothing kept, and he is told
    pg.click('#room-ed [data-room-req]')
    pg.wait_for_selector('#room-send [data-msg=room].bad')
    assert pg.inner_text('#room-send [data-msg=room]') == 'اكتب طلبك أولًا.' and 'reqs' not in doc(pg, 'runs/' + SID)
    # a page out of its range: not kept either
    pg.fill(req, 'صحّح تاريخ الإصدار في الصفحة الأولى إلى 1 ديسمبر 2026.')
    pg.fill('#room-rq-p', '9')
    pg.click('#room-ed [data-room-req]')
    pg.wait_for_selector('#room-send [data-msg=room].bad')
    assert 'أرقام الصفحات غير صحيحة' in pg.inner_text('#room-send [data-msg=room]') and 'reqs' not in doc(pg, 'runs/' + SID)
    # his request, with its pages, kept at one press — on the document he sees, by its CRC-32 and size in the package
    pg.fill('#room-rq-p', '1')
    pg.click('#room-ed [data-room-req]')
    until(pg, "!!(window.__docs.get('runs/%s') || {}).reqs" % SID)
    (rid, e), = reqs_now(pg).items()
    assert (e['s'], e['k'], e['text'], e['p']) == ('M1-09', 0, 'صحّح تاريخ الإصدار في الصفحة الأولى إلى 1 ديسمبر 2026.', '1')
    assert (e['crc'], e['size']) == (smpc[4], smpc[5]) and e['at'] and not pg.evaluate('window.__sent.length')
    # in front of him, as not sent yet, with «تراجع»; and the send box counts it
    row = '#room-front .room-reqs li[data-req="%s"]' % rid
    pg.wait_for_selector(row)
    assert 'طلبتَ: صحّح تاريخ الإصدار في الصفحة الأولى إلى 1 ديسمبر 2026.' in pg.inner_text(row) and 'صفحات' in pg.inner_text(row)
    assert pg.inner_text(row + ' .chip') == 'لم يُرسل بعد' and pg.query_selector(row + ' [data-room-req-undo]')
    assert pg.inner_text('#room-send p') == 'لم يُرسل إلى eBOX بعد: طلب واحد.'
    # «تراجع» before it is sent: gone from the item, nothing waits to be sent
    pg.click(row + ' [data-room-req-undo]')
    until(pg, "!document.querySelector('#room-front .room-reqs')")
    assert not pg.query_selector('#room-send [data-room-send]')             # nothing left to send; the review's own buttons stay
    # another request, this one sent with his review; its chip flips to «أُرسل إلى eBOX»
    before = set(reqs_now(pg))
    pg.fill(req, 'غيّر اسم المستحضر إلى Examplin 500.')
    pg.click('#room-ed [data-room-req]')
    until(pg, "Object.keys((window.__docs.get('runs/%s') || {}).reqs || {}).length === %d" % (SID, len(before) + 1))
    rid2 = (set(reqs_now(pg)) - before).pop()
    row2 = '#room-front .room-reqs li[data-req="%s"]' % rid2
    assert pg.inner_text('#room-send p') == 'لم يُرسل إلى eBOX بعد: طلب واحد.'
    pg.click('[data-room-send]')
    until(pg, "!!(window.__docs.get('runs/%s') || {}).review" % SID)
    run = doc(pg, 'runs/' + SID)
    pg.wait_for_selector(row2 + ' .chip:has-text("أُرسل إلى eBOX")')
    # eBOX's record carries the request back as done, with its before/after and what it changed
    later = json.loads(json.dumps(room))
    its = {i['s']: i for m in later['modules'] for g in m['groups'] for i in g['items']}
    its['M1-09']['rq'] = [[rid2, 'غيّر اسم المستحضر إلى Examplin 500.', '1', 'done',
                           [['Examplin 500', 'Examplin']], 'غُيِّر على الصفحة الأولى.']]
    later['request'] = run['review']['id']
    pg.evaluate('([p, d]) => window.__seed(p, d)', [f'runs/{SID}/steps/room', later])
    pg.wait_for_selector(row2 + ' .room-ba')
    assert pg.inner_text(row2 + ' .chip') == 'نُفِّذ'
    assert pg.evaluate("[...document.querySelectorAll('%s .room-ba li')].map((x) => x.textContent)" % row2) == ['«Examplin 500» ← «Examplin»']
    assert 'ما غُيِّر: غُيِّر على الصفحة الأولى.' in pg.inner_text(row2) and not pg.query_selector(row2 + ' [data-room-req-undo]')
    assert not pg.query_selector('#room-send [data-room-send]')             # done and in the record: nothing waits
    clean(pg)


def test_in_the_review_a_document_he_adds_beside_an_items_own_goes_to_claude_as_such(make, tmp_path):
    """«أضف مستندًا بجانبه» on an item that has its documents: one file of his — a PDF or Word file, not a picture — kept as the
    review's files are, and marked to go beside the item's own documents, not in their place."""
    out, files, _ = ctd_copy()
    room = room_record(out, files)
    pg = room_page(make, room, out, hash='#room')
    at(pg, 'room')
    pg.click('.room-mod[data-module="3"] > summary')
    add = room_item('P-01') + ' [data-room-add][data-beside]'
    assert pg.inner_text(add) == 'أضف مستندًا بجانبه' and pg.get_attribute(add, 'aria-label') == 'أضف مستندًا بجانب مستندات وصف المستحضر وتركيبه'
    assert not pg.query_selector(room_item('P-05') + ' [data-beside]')       # a missing item takes its own file
    photo = tmp_path / 'photo.png'
    photo.write_bytes(b'\x89PNG\r\n\x1a\n a made-up picture')
    assert chooser(pg, add, photo) is False and pg.get_attribute('#room-pick', 'accept') == '.pdf,.doc,.docx,.rtf,.odt'
    pg.wait_for_selector('#room-send [data-msg=room].bad')
    assert pg.inner_text('#room-send [data-msg=room]') == '«photo.png»: يوضع بجانب مستندات البند ملف PDF أو Word فقط.' and not gaps_now(pg)
    annex = made_pdf(tmp_path / 'p1-annex.pdf')
    chooser(pg, add, annex)
    pg.wait_for_selector(room_item('P-01') + ' li[data-gap]')
    (fid, e), = gaps_now(pg).items()
    assert (e['slot'], e['ctd'], e['title'], e['name'], e.get('beside'), e.get('replace')) == ('P-01', '3.2.P.1', 'وصف المستحضر وتركيبه', 'p1-annex.pdf', True, None)
    assert stored(pg, fid) == annex.read_bytes()
    assert 'أضفتَه ليوضع بجانب مستندات البند.' in pg.inner_text(room_item('P-01') + ' li[data-gap]')
    assert pg.inner_text('#room-send p') == 'لم يُرسل إلى eBOX بعد: ملف واحد.'


# ---- English leads the interface, العربية one click away (the page default is English; the suite above drives Arabic) ----
def test_english_is_the_default_interface(make):
    """English leads: the page opens left-to-right in English, and the toggle offers العربية."""
    pg = make(lang='en')
    assert pg.get_attribute('#wrap', 'dir') == 'ltr' and pg.get_attribute('#wrap', 'lang') == 'en'
    assert pg.inner_text('.ttl h1') == 'Registration file, step by step'
    assert 'A tab for each step' in pg.inner_text('.ttl p')
    assert pg.inner_text('#bar-home') == 'Home'
    assert pg.inner_text('#bar-lang') == 'عربي' and pg.get_attribute('#bar-lang', 'aria-label') == 'Switch to Arabic'
    pg.click('#bar-home')                                             # the product manager reads in English too
    assert pg.inner_text('#bar-list-h') == 'Product manager' and pg.inner_text('#pm-new') == 'New file'


def test_the_arabic_interface_is_unchanged_under_the_toggle(make):
    """العربية stays exactly as it was: right-to-left, the same words, and the toggle offering English."""
    pg = make()                                                      # the suite's default is Arabic
    assert pg.get_attribute('#wrap', 'dir') == 'rtl' and pg.get_attribute('#wrap', 'lang') == 'ar'
    assert pg.inner_text('.ttl h1') == 'ملف التسجيل خطوة بخطوة'
    assert pg.inner_text('#bar-home') == 'الرئيسية' and pg.inner_text('#bar-lang') == 'EN'
    assert pg.get_attribute('#bar-lang', 'aria-label') == 'التحويل إلى الإنجليزية'


def test_the_completion_ring_reads_in_english_with_latin_numerals(make):
    """In English the ring shows Latin digits and an English label, where العربية shows Arabic-Indic numerals."""
    pg = make(lang='en', seed=seeded(run_of('s10', *range(1, 11)), {str(n): record(n) for n in range(1, 11)}))
    at(pg, 's10')
    assert pg.inner_text('#bar-pct') == '100%'
    assert 'File completion' in pg.get_attribute('#bar-prog', 'title')


def test_the_product_sheet_and_panels_read_in_english(make):
    """The first screen reads in English: the sheet heading and state, its field labels, the reader, and the saved list —
    and the company and files panels carry their English headings even before they open."""
    pg = make(lang='en')
    assert pg.inner_text('#sheet-h') == 'Product data' and pg.inner_text('#state') == 'New sheet'
    assert pg.inner_text('#reader-h') == 'Upload a sheet for eBOX to read'
    assert pg.inner_text('#saved-h') == 'Saved sheets'
    main = pg.inner_text('main')
    for label in ('Product trade name', 'Dosage form', 'Active substances', 'Manufacturing sites', 'Required'):
        assert label in main, label
    assert 'Next' in pg.inner_text('#next-product')
    assert pg.evaluate("document.querySelector('#csheet-h').textContent") == 'Company data'
    assert pg.evaluate("document.querySelector('#fl-h').textContent") == 'Product files'
    assert pg.evaluate("document.querySelector('#fl-up-h').textContent") == 'Upload from your device'


def test_the_tab_strip_and_step_heading_read_in_english(make):
    """Once the file has run, the steps along the tab strip and the open step's heading read in English."""
    pg = make(lang='en', seed=seeded(run_of('s10', *range(1, 11)), {str(n): record(n) for n in range(1, 11)}))
    at(pg, 's10')
    tabs = pg.inner_text('#tabs')
    assert 'Reading' in tabs and 'The report' in tabs and 'Product data' in tabs
    assert pg.inner_text('#step-h') == 'Step 10 — The report'


def test_the_file_list_and_the_trash_read_in_english(make):
    """His interface is English: «Your files», each row's place and date, the Trash and all it says — no Arabic left in them.
    Only what shows follows the language: the line to eBOX stays as STEPS.md reads it."""
    arabic = "/[؀-ۿ]/.test(['#pm-files-h', '#pm-trash', '#bar-items'].map((q) => document.querySelector(q).textContent).join(' '))"
    pg = make(lang='en')
    pg.click('#bar-home')
    assert pg.inner_text('#pm-files-h') == 'Your files' and pg.inner_text('#bar-items') == 'No saved files yet: every file you start is kept here.'
    pg = make(lang='en', seed=two_dossiers())
    at(pg, 's10')
    pg.click('#bar-home')
    assert pg.inner_text('#pm-files-h') == 'Your files' and pg.is_hidden('#pm-trash') and home_stats(pg)[0] == '2'
    rows = listed(pg)
    assert rows[0][2][-2].startswith('Open now · ') and rows[0][2][-1].startswith('Last updated ') and rows[1][2][-1].startswith('Last updated ')
    assert pg.inner_text('#bar-co-name .count') == '(2 files)' and pg.inner_text('#bar-cos .co-pick span') == '2 files'
    assert not pg.evaluate(arabic)
    pg.fill('#bar-q', 'zzz')
    until(pg, "document.querySelector('#bar-items').textContent === 'No file matches «zzz».'")
    assert pg.inner_text('#bar-co-name') == 'Search results'
    pg.fill('#bar-q', 'other')
    until(pg, "document.querySelector('#bar-co-name').textContent === 'Search results(1 file)'")
    pg.fill('#bar-q', '')
    pg.keyboard.press('Escape')
    pg.click('#tab-product')
    pg.click('#cancel')
    pg.wait_for_selector('#cancel-ask:not([hidden])')
    assert 'The file «Examplin» will be moved to the Trash' in pg.inner_text('#cancel-t')
    pg.click('#cancel-yes')
    until(pg, "document.querySelector('#save-msg').textContent.startsWith('The file «Examplin» was moved to the Trash.')")
    pg.click('#bar-home')
    pg.wait_for_selector('#pm-trash:not([hidden])')
    assert pg.inner_text('#pm-trash') == 'Trash (1)' and pg.inner_text('#pm-files-h') == 'Your files' and home_stats(pg)[0] == '1'
    pg.click('#pm-trash')
    assert pg.inner_text('#pm-files-h') == 'Trash' and pg.inner_text('#pm-trash') == '↩ Your files'
    assert pg.inner_text('#bar-items .msg.ok') == '«Examplin» was moved here. «Restore» brings it back with all its data.'
    assert pg.inner_text('#bar-items .hint').startswith('The files here are out of your lists but not erased.')
    assert pg.inner_text(f'#bar-items [data-restore="{SID}"]') == 'Restore' and pg.inner_text(f'#bar-items [data-forever="{SID}"]') == 'Delete for good'
    assert pg.inner_text('#bar-items .tr-info span:last-child').startswith('Deleted ') and not pg.evaluate(arabic)
    pg.click(f'#bar-items [data-forever="{SID}"]')
    assert pg.inner_text('#bar-items .tr-warn') == 'It will be erased for good and cannot be restored. Are you sure?'
    assert pg.inner_text(f'#bar-items [data-forever-yes="{SID}"]') == 'Yes, erase it for good' and pg.inner_text('#bar-items [data-forever-no]') == 'Cancel'
    pg.click('#bar-items [data-forever-no]')
    pg.click(f'#bar-items [data-restore="{SID}"]')
    pg.wait_for_selector('#bar-items .msg.ok')
    assert pg.inner_text('#bar-items .msg') == '«Examplin» was restored with all its data. It is now under «Your files».'
    assert pg.inner_text('#bar-items .muted') == 'The Trash is empty.' and not pg.evaluate(arabic)
    pg.click('#pm-trash')                                                  # back to his files, and the same file to the Trash again — to erase it
    pg.click(f'#bar-items [data-bar-open="{SID}"]')
    until(pg, "document.querySelector('#bar-list').hidden")
    pg.click('#tab-product')
    to_trash(pg)
    pg.click('#bar-home')
    pg.wait_for_selector('#pm-trash:not([hidden])')
    pg.click('#pm-trash')
    erase_forever(pg, SID)
    pg.wait_for_selector('#bar-items .msg.ok')
    assert pg.inner_text('#bar-items .msg') == ('The file «Examplin» was erased for good. The company data stays under «Saved companies».'
                                                ' eBOX was told to stop work on it and delete what it held of it on its machine.')
    assert not pg.evaluate(arabic) and of(pg, SID) == []
    told = sent(pg)
    assert len(told) == 1 and told[0]['text'].startswith('ألغيتُ هذا الملف') and told[0]['text'].endswith(f'الملف «Examplin» ({SID}).')   # eBOX is told in its own words, whatever the interface


def test_an_erase_the_page_could_not_send_says_why_in_english(make):
    pg = make(lang='en', seed=two_dossiers(), init="window.__sendFail = 'consent_required';")
    at(pg, 's10')
    pg.click('#tab-product')
    to_trash(pg)
    pg.click('#bar-home')
    pg.wait_for_selector('#pm-trash:not([hidden])')
    pg.click('#pm-trash')
    erase_forever(pg, SID)
    pg.wait_for_selector('#bar-items .msg.bad')
    assert pg.inner_text('#bar-items .msg') == 'Not sent: you need to allow the page to comment in your name, then press again.'
    assert len(of(pg, SID)) == 13 and pg.evaluate('window.__deleted') == []          # nothing erased
    pg.click(f'#bar-items [data-forever-yes="{SID}"]')                               # allowed now: the same press goes through
    pg.wait_for_selector('#bar-items .msg.ok')
    assert of(pg, SID) == [] and len(sent(pg)) == 1


def test_what_a_sheet_says_of_its_saving_reads_in_english(make):
    """The words of a sheet's own saving follow the interface: a draft brought back, a save the store refused, a file with no name
    yet, and a request that was kept but did not reach eBOX from the page."""
    draft = {'form': {'name': 'Draftin'}, 'from': {}, 'id': None, 'created': None, 'papers': [], 'reads': [], 'co': None}
    pg = make(lang='en', init="localStorage.setItem('ebox-sheet-draft', %s);" % json.dumps(json.dumps(draft)))
    until(pg, "document.querySelector('#f-name').value === 'Draftin'")
    assert pg.inner_text('#save-msg') == 'A sheet that was not saved yet was restored.'
    pg.evaluate('window.__writeFail = true')
    pg.click('#save')
    pg.wait_for_selector('#save-msg.bad')
    assert pg.inner_text('#save-msg') == 'Saving failed (unavailable). Try again.'
    seed = seeded(run_of('s1', 1), {1: record(1)})
    seed['sheets/' + SID] = dict(SHEET, name='')                                     # saved with no name yet
    pg = make(lang='en', seed=seed, init="window.__canSend = 'no_session';")
    at(pg, 's1')
    pg.click('#tab-product')
    pg.click('#cancel')
    pg.wait_for_selector('#cancel-ask:not([hidden])')
    assert pg.inner_text('#cancel-t').startswith('The file «Untitled» will be moved to the Trash')
    pg.click('#cancel-no')
    pg.click('#tab-s1')
    pg.click('#next-step [data-hand="2"]')
    at(pg, 's2')
    assert pg.inner_text('#next-step .msg') == 'Your request was saved, but it did not reach eBOX from the page. Tell eBOX in the chat: «continue».'
    assert sent(pg) == [] and doc(pg, 'runs/' + SID)['asked']['2']['id']
    pg = make(lang='en', seed=seeded(run_of('s1', 1), {1: record(1)}))
    at(pg, 's1')
    pg.click('#next-step [data-hand="2"]')
    at(pg, 's2')
    until(pg, "!!document.querySelector('#next-step .msg')")
    assert pg.inner_text('#next-step .msg') == 'Sent to eBOX: it is working now, and updates this tab by itself.'
    assert sent(pg)[-1]['text'].startswith('نفّذ الخطوة 2 (') and sent(pg)[-1]['text'].endswith(f' — الملف «Examplin» ({SID}).')   # the line to eBOX keeps its Arabic frame
