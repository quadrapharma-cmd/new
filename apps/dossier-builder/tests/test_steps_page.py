"""The dossier's steps as tabs (steps/index.html) — his words of 3/12: a tab for each step with the base program's results; the next
tab does not show until he presses «التالي»; the program asks him for what it needs. In Chromium, served from a made-up https origin
under a policy like the artifact frame's, with a stand-in for claude.ai's runtime: its database (documents and nested collections),
the comments sent to Claude, the page's store of files, his Google Drive and the downloads it offers. The step records the page draws
are made up here in the shape steps/driver.py writes them; no paper, company or product is real."""
import hashlib
import json
import re
import time
from pathlib import Path

import pytest

pw = pytest.importorskip('playwright.sync_api')
APP = Path(__file__).resolve().parents[1]
PAGE = APP / 'steps' / 'index.html'
ORIGIN = 'https://steps.test/'
CSP = ("default-src 'none'; script-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com; worker-src 'self' blob:; connect-src 'self' blob: data:; "
       "img-src 'self' data: blob:; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com data:")
BLOBS = {}                                                              # asset id → the bytes the page's store serves for it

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
  const doc = (path) => ({                // as the store: set replaces; update merges maps key by key, needs the document, replaces the rest
    set: async (data) => { if (window.__writeFail) throw { code: 'unavailable', message: 'unavailable' };
      window.__writes.push({ path, op: 'set', data: copy(data) }); docs.set(path, copy(data)); emit(); },
    update: async (data) => { if (window.__writeFail) throw { code: 'unavailable', message: 'unavailable' };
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
  window.__uploads = []; window.__deleted = [];
  const assets = { upload: async (f) => {
      if (/\.(docx?|rtf|xlsx?)$/i.test(f.name)) throw { code: 'unsupported_type', message: 'unsupported_type' };     // as the store: no Word file
      if (window.__full) throw { code: 'quota_or_state', message: 'quota' };
      const id = [...crypto.getRandomValues(new Uint8Array(16))].map((b) => b.toString(16).padStart(2, '0')).join('');
      window.__uploads.push({ id, name: f.name, size: f.size, type: f.type }); return { id, url: '/_blob/' + id, sizeBytes: f.size, contentType: f.type }; },
    delete: async (id) => { if (window.__assetFail) throw { code: 'store_unavailable', message: 'store_unavailable' }; window.__deleted.push(id); return { deleted: true }; },
    list: async () => ({ assets: window.__uploads, usage: { files: window.__uploads.length, bytes: 0, maxFiles: 500, maxBytes: 1e9 } }) };
  window.__sent = []; window.__canSend = 'available'; window.__sendFail = null;      // the shell's comments, sent to Claude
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


def serve(route):
    url = route.request.url
    if not url.startswith(ORIGIN):
        return route.abort()                                              # fonts and anything else outside: as offline
    rel = url[len(ORIGIN):].split('?')[0].split('#')[0]
    if rel in ('', 'index.html'):
        body = ('<!doctype html><html><head><meta charset=utf8><meta name=viewport content="width=device-width,initial-scale=1,viewport-fit=cover">'
                '<style>:root{color-scheme:light}body{margin:0}[hidden]{display:none!important}</style></head><body>'
                + PAGE.read_text(encoding='utf-8') + '</body></html>').encode('utf-8')
        return route.fulfill(status=200, body=body, headers={'Content-Type': 'text/html; charset=utf-8', 'Content-Security-Policy': CSP})
    if rel.startswith('_blob/'):
        if rel[6:] in BLOBS:
            return route.fulfill(status=200, body=BLOBS[rel[6:]], headers={'Content-Type': 'application/pdf'})
        return route.fulfill(status=404, body=b'')
    return route.fulfill(status=404, body=b'')


@pytest.fixture
def make(browser):
    made = []

    def open_page(width=1280, dark=False, without=(), hash='', seed=None, bare=False, init='', clock=False):
        ctx = browser.new_context(viewport={'width': width, 'height': 900}, color_scheme='dark' if dark else 'light')
        ctx.route('**/*', serve)
        pg = ctx.new_page()
        pg.errors = []
        pg.on('pageerror', lambda e: pg.errors.append(str(e)))
        pg.on('console', lambda m: pg.errors.append(m.text) if m.type == 'error' and 'Content Security Policy' in m.text else None)
        if not bare:
            pg.add_init_script(STAND_IN)
            pg.add_init_script('window.__without = %s; %s' % (json.dumps(list(without)), init))
            if seed:
                pg.add_init_script('for (const [p, d] of Object.entries(%s)) window.__docs.set(p, d);' % json.dumps(seed, ensure_ascii=False))
        if clock:
            pg.clock.install()                                            # the page's own waits can then be passed in a moment
        pg.goto(ORIGIN + 'index.html' + hash)
        pg.set_default_timeout(8000)
        pg.wait_for_selector('#saved-list p:has-text("لا أوراق"), #saved-list p:has-text("لا تُحفظ"), #saved-list .sv', state='attached')
        made.append((ctx, pg))
        return pg
    yield open_page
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
    found = re.search(r'\b(null|undefined|NaN)\b|\[object ', shown)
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
    assert tabs(pg) == ['product']
    assert pg.inner_text('h1') == 'ملف التسجيل خطوة بخطوة'
    fill_product(pg)
    pg.click('#next-product button[data-next]')
    at(pg, 'company')
    assert tabs(pg) == ['product', 'company']
    sheets = pg.evaluate("[...window.__docs.keys()].filter((p) => p.startsWith('sheets/'))")
    assert len(sheets) == 1                                               # «التالي» saved the sheet by its own rules
    sid = sheets[0].split('/')[1]
    run = doc(pg, 'runs/' + sid)
    assert run['reached'] == 'company' and run['name'] == 'Examplin' and run['sheet'] == sid and not run.get('asked')
    fill_company(pg)
    pg.click('#next-company button[data-next]')
    at(pg, 'files')
    assert tabs(pg) == ['product', 'company', 'files']
    run = doc(pg, 'runs/' + sid)
    assert run['reached'] == 'files' and run['company'] == pg.evaluate("[...window.__docs.keys()].find((p) => p.startsWith('companies/'))").split('/')[1]
    assert sent(pg) == []                                                 # nothing is asked of Claude before the files are handed over
    assert 'أضف ملفات المستحضر' in pg.inner_text('#next-files')
    assert pg.is_disabled('#next-files button[data-next]')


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
    assert tabs(pg) == ['product', 'company', 'files']
    pg.evaluate("location.hash = '#s2'")
    pg.wait_for_timeout(150)
    assert open_tab(pg) == 'files' and not pg.query_selector('#tab-s2')


def test_the_dossier_opens_at_the_furthest_tab_it_reached(make):
    pg = make(seed=seeded(run_of('s2', 1, 2), {1: record(1), 2: record(2, headline='وردت 4 صفحات مرتين.')}))
    at(pg, 's2')
    assert tabs(pg) == ['product', 'company', 'files', 's1', 's2']
    assert pg.inner_text('#step-h') == 'الخطوة ٢ — المكرر'
    assert pg.inner_text('#headline') == 'وردت 4 صفحات مرتين.'
    assert pg.inner_text('#tab-s1 .mk') == '✓'
    assert pg.input_value('#f-name') == 'Examplin' and pg.input_value('#cf-name_ar') == 'شركة المثال للأدوية'      # its two sheets are open too
    pg.click('#tab-s1')
    assert pg.inner_text('#step-h') == 'الخطوة ١ — القراءة'


# ------------------------------------------------------------------ the files
def drive(pg, big=False):
    files = {'f1': {'id': 'f1', 'title': 'Module 3.pdf', 'mimeType': 'application/pdf', 'fileSize': '2048000'},
             'f2': {'id': 'f2', 'title': 'نشرة المستحضر.docx', 'mimeType': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'fileSize': '40000'},
             'sub': {'id': 'sub', 'title': 'Module 1', 'mimeType': 'application/vnd.google-apps.folder'},
             'f3': {'id': 'f3', 'title': 'licence.pdf', 'mimeType': 'application/pdf', 'fileSize': str(31 * 1048576 if big else 900000)},
             'g1': {'id': 'g1', 'title': 'notes', 'mimeType': 'application/vnd.google-apps.document'},
             'gone': {'id': 'gone', 'title': 'old.pdf', 'mimeType': 'application/pdf', 'fileSize': '10', 'trashed': True}}
    pg.evaluate('(f) => { window.__drive = { files: f, children: { FOLDERmadeup01: ["f1", "f2", "sub", "g1", "gone"], sub: ["f3"] } }; }', files)


def test_a_drive_folder_is_listed_with_its_subfolders(make):
    pg = make(seed=seeded(run_of('files', source={'files': [], 'uploads': []})))
    at(pg, 'files')
    drive(pg, big=True)
    pg.fill('#fl-link', 'https://example.com/folders/FOLDERmadeup01')
    pg.click('#fl-list')
    pg.wait_for_selector('#next-files .msg.bad')
    assert 'ضع رابط مجلد على Google Drive' in pg.inner_text('#next-files .msg')
    pg.fill('#fl-link', 'https://drive.google.com/drive/folders/FOLDERmadeup01?usp=sharing')
    pg.click('#fl-list')
    pg.wait_for_selector('#fl-drive-files li')
    src = doc(pg, 'runs/' + SID)['source']
    assert src['drive_id'] == 'FOLDERmadeup01' and src['drive'] == 'https://drive.google.com/drive/folders/FOLDERmadeup01'
    assert [(f['id'], f['name'], f['path']) for f in src['files']] == [('f1', 'Module 3.pdf', None), ('f2', 'نشرة المستحضر.docx', None), ('f3', 'licence.pdf', 'Module 1')]
    assert src['native'] == ['notes'] and src['total'] == 3 and src['more'] == 0
    text = pg.inner_text('[data-pane=files]')
    assert 'Module 1/licence.pdf' in text and 'مستندات Google (١)' in text
    assert 'أكبر من ١٠ ميجابايت' in pg.inner_text('#fl-drive-h [data-big]') and 'أي شخص لديه الرابط' in pg.inner_text('#fl-drive-h [data-big]')
    assert 'لديك ٣ ملفات' in pg.inner_text('#next-files') and pg.is_enabled('#next-files button[data-next]')
    assert all(c['tool'] == 'search_files' and c['server'] == 'Google Drive' for c in pg.evaluate('window.__mcpCalls'))
    pg.click('[data-undrive]')
    until(pg, "!document.querySelector('#fl-drive-files li')")
    src = doc(pg, 'runs/' + SID)['source']
    assert src['files'] == [] and src['drive'] is None


def test_a_long_folder_is_listed_page_by_page_and_kept_within_the_store(make):
    pg = make(seed=seeded(run_of('files', source={'files': [], 'uploads': []})))
    at(pg, 'files')
    files = {f'f{i}': {'id': f'f{i}', 'title': f'ملف مصنوع للاختبار رقم {i} ' + 'س' * 100 + '.pdf', 'mimeType': 'application/pdf', 'fileSize': '1000'} for i in range(700)}
    pg.evaluate('(f) => { window.__drive = { files: f, children: { FOLDERmadeup02: Object.keys(f) }, page: 100 }; }', files)
    pg.fill('#fl-link', 'https://drive.google.com/drive/folders/FOLDERmadeup02')
    pg.click('#fl-list')
    pg.wait_for_selector('#fl-drive-files li', timeout=20000)
    src = doc(pg, 'runs/' + SID)['source']
    assert 0 < len(src['files']) <= 600 and src['more'] == src['total'] - len(src['files']) and src['total'] > len(src['files'])
    assert len(json.dumps(doc(pg, 'runs/' + SID), ensure_ascii=False).encode('utf-8')) < 200 * 1024          # a document of the store holds 256 KiB
    assert 'يقرأ Claude المجلد كله' in pg.inner_text('#fl-drive-h')
    assert pg.evaluate("document.querySelectorAll('#fl-drive-files li').length") <= 201


def test_files_are_uploaded_and_a_word_file_is_sent_to_the_drive_folder(make, tmp_path):
    pg = make(seed=seeded(run_of('files', source={'files': [], 'uploads': []})))
    at(pg, 'files')
    a, b = made_pdf(tmp_path / 'dossier.pdf'), made_pdf(tmp_path / 'label.pdf')
    w = tmp_path / 'leaflet.docx'
    w.write_bytes(b'PK made up')
    pg.set_input_files('#fl-pick', [str(a), str(w), str(b)])
    until(pg, "document.querySelectorAll('#fl-uploads li').length === 2")
    ups = doc(pg, 'runs/' + SID)['source']['uploads']
    assert [u['name'] for u in ups] == ['dossier.pdf', 'label.pdf'] and all(re.fullmatch(r'[0-9a-f]{32}', u['id']) for u in ups)
    msg = pg.inner_text('#next-files .msg')
    assert 'رُفع ملفان' in msg and '«leaflet.docx»: نوع لا يُرفع هنا' in msg and 'مجلد Drive' in msg
    pg.click('#fl-uploads [data-unup="0"]')
    until(pg, "document.querySelectorAll('#fl-uploads li').length === 1")
    assert [u['name'] for u in doc(pg, 'runs/' + SID)['source']['uploads']] == ['label.pdf']
    assert pg.evaluate('window.__deleted') == [ups[0]['id']]                # taken out of the page's store too


def test_a_file_dropped_here_is_held_to_what_the_picker_offers(make):
    """The picker offers PDF and pictures; a file dragged in passes it by. The page's store would take a text file — which is
    no paper of a dossier — so the page itself says no, before anything is uploaded."""
    pg = make(seed=seeded(run_of('files', source={'files': [], 'uploads': []})))
    at(pg, 'files')
    pg.evaluate("""() => { const dt = new DataTransfer();
        dt.items.add(new File(['made-up notes'], 'notes.txt', { type: 'text/plain' }));
        dt.items.add(new File(['x'], 'pack.zip', { type: 'application/zip' }));
        dt.items.add(new File(['%PDF-1.4 made up'], 'label.pdf', { type: 'application/pdf' }));
        dt.items.add(new File(['made up'], 'photo', { type: 'image/jpeg' }));
        document.querySelector('#fl-drop').dispatchEvent(new DragEvent('drop', { dataTransfer: dt, bubbles: true, cancelable: true })); }""")
    until(pg, "document.querySelectorAll('#fl-uploads li').length === 2")
    assert [u['name'] for u in pg.evaluate('window.__uploads')] == ['label.pdf', 'photo']        # by its name or by its kind
    assert [u['name'] for u in doc(pg, 'runs/' + SID)['source']['uploads']] == ['label.pdf', 'photo']
    msg = pg.inner_text('#next-files .msg')
    assert 'رُفع ملفان' in msg and '«notes.txt»: نوع لا يُرفع هنا' in msg and '«pack.zip»: نوع لا يُرفع هنا' in msg


def test_next_in_the_files_tab_hands_over_to_the_reading(make):
    pg = make(seed=seeded(run_of('files')))
    at(pg, 'files')
    assert 'لديك ملف واحد' in pg.inner_text('#next-files')
    keep = pg.inner_text('#fl-keep')                                      # what «التالي» means for his files, said before he presses
    assert 'يقرأ Claude هذه الملفات' in keep and 'الصفحة الخاصة بك' in keep and 'لا يُنشر منها شيء في مكان آخر' in keep
    pg.click('#next-files button[data-next]')
    at(pg, 's1')
    run = doc(pg, 'runs/' + SID)
    assert run['reached'] == 's1' and re.fullmatch(r'r[0-9a-z]+', run['asked']['1']['id']) and isinstance(run['asked']['1']['src'], str)
    assert all(run['asked'][str(k)] is None for k in range(2, 11))        # the steps after it are his to hand over, one by one
    assert len(sent(pg)) == 1 and sent(pg)[0]['text'] == f'نفّذ الخطوة 1 (القراءة) — الملف «Examplin» ({SID}).' and sent(pg)[0]['anchor']
    assert tabs(pg)[-1] == 's1' and pg.get_attribute('#step-state', 'data-state') == 'sent'
    assert 'أُرسل الطلب' in pg.inner_text('[data-working]') and 'أُرسل إلى Claude' in pg.inner_text('#next-step .msg')
    assert not pg.query_selector('#next-step button')                     # no «التالي» before the step ends
    pg.click('#tab-files')
    assert 'سُلّمت الملفات إلى الخطوة ١' in pg.inner_text('#next-files') and not pg.query_selector('#fl-keep')
    pg.click('#next-files button[data-next]')                             # handed over already: it only goes to the tab
    at(pg, 's1')
    assert len(sent(pg)) == 1


def test_files_changed_after_the_reading_say_so(make):
    run = run_of('s1', 1)
    run['asked']['1']['src'] = '||' + 'a' * 32                             # what the reading was asked on: the same upload
    pg = make(seed=seeded(run, {1: record(1)}), hash='#files')
    at(pg, 'files')
    assert 'سُلّمت الملفات إلى الخطوة ١' in pg.inner_text('#next-files') and pg.inner_text('#next-files button') == 'إلى الخطوة ١ ←'
    run['asked']['1']['src'] = '||' + 'f' * 32
    pg.evaluate("(r) => window.__seed('runs/%s', r)" % SID, run)
    pg.wait_for_selector('#next-files p:has-text("تغيّرت الملفات بعد القراءة")')
    assert '«أعد القراءة»' in pg.inner_text('#next-files')


def test_nothing_is_written_before_the_store_has_answered(make):
    pg = make(seed=seeded(run_of('s2', 1, 2), {1: record(1), 2: record(2)}), init="window.__mute = ['runs'];", clock=True)
    assert tabs(pg) == ['product'] and pg.input_value('#f-name') == ''      # where the dossier stands is not known: nothing is opened on a guess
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
    assert run['reached'] == 's2' and run['asked']['2']['id'] == 'r-made-2' and len(tabs(pg)) == 5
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
    assert len(sent(pg)) == 1                                             # a remark alone asks nothing of Claude


def test_a_record_of_an_older_request_is_not_shown(make):
    pg = make(seed=seeded(run_of('s1', 1), {1: record(1, request='r-older')}))
    at(pg, 's1')
    assert pg.get_attribute('#step-state', 'data-state') == 'sent'
    assert not pg.query_selector('#headline') and not pg.query_selector('#next-step button')
    pg.evaluate("(r) => window.__seed('runs/%s/steps/1', r)" % SID, record(1))          # Claude writes the record of his request: the tab follows by itself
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
    until(pg, "document.querySelectorAll('#tabs button').length === 4")
    run = doc(pg, 'runs/' + SID)
    assert run['reached'] == 's1' and run['asked']['1']['id'] != 'r-made-1' and run['asked']['2'] is None and run['asked']['3'] is None
    assert tabs(pg) == ['product', 'company', 'files', 's1'] and pg.get_attribute('#step-state', 'data-state') == 'sent'
    assert sent(pg)[-1]['text'].startswith('أعد الخطوة 1 (القراءة)')


def test_a_request_that_cannot_reach_claude_is_kept_for_the_chat(make):
    pg = make(seed=seeded(run_of('s1', 1), {1: record(1)}), init="window.__canSend = 'no_session';")
    at(pg, 's1')
    assert 'لا يصل الطلب إلى Claude من هذا العرض' in pg.inner_text('#next-step')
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
    assert 'اعتمدتَ التقييم، ويكمل Claude الآن' in pg.inner_text('[data-working]')
    assert not pg.query_selector('#assess [data-choice]') and not pg.query_selector('#go')       # approved: his choices are locked
    assert pg.get_attribute('#assess', 'data-open') == 'false'
    # his answers went with his approval: the page does not say in the same breath that they have not reached Claude
    assert not pg.query_selector('[data-send-answers]') and 'لم تصل إلى Claude' not in pg.inner_text('#step-body')
    # Claude took the approval up (the record no longer waits) and he changes an answer: that one is his to send
    taken = dict(step7(), state='running', questions=[dict(QUESTIONS[0], state='answered', answer='36 شهرًا'),
                                                      dict(QUESTIONS[1], state='answered', answer='يُحفظ في الثلاجة')])
    pg.evaluate("(r) => window.__seed('runs/%s/steps/7', r)" % SID, taken)
    until(pg, "document.querySelector('[data-working] b').textContent.includes('يعمل Claude الآن')")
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
    q = [{'id': 'q9a8b7c6d', 'item': 'خطاب التفويض', 'value': '', 'why': 'يكتب Claude «خطاب التفويض» باختيارك.', 'state': 'open', 'answer': None,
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
    assert 'وصلت إجاباتك، ويكمل Claude الآن' in pg.inner_text('[data-working]')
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
    assert len(tabs(pg)) == 13 and 'اكتملت الخطوات العشر' in pg.inner_text('#next-step') and not pg.query_selector('#next-step button')
    assert 'جاهز مع مخاطر' in pg.inner_text('#package') and 'ينقص بندان' in pg.inner_text('#package')
    assert pg.get_attribute('#results [data-result="تقرير الملف (PDF)"] a', 'href') == '/_blob/' + pdf_asset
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


def test_without_the_downloads_the_page_says_where_to_save_from(make):
    asset, carry = carried(b'PK made-up word', 'report.docx')
    rec = record(10, files=[{'title': 'تقرير الملف (Word)', 'asset': asset, 'group': 'reports', 'carry': carry}], tables=[], package=None)
    pg = make(seed=seeded(run_of('s10', *range(1, 11)), {**{n: record(n) for n in range(1, 10)}, 10: rec}), without=('downloads',))
    at(pg, 's10')
    assert not pg.query_selector('#results [data-carried]') and 'تنزيل ملفات Word غير متاح في هذا العرض' in pg.inner_text('#results')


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
    assert 'لا يُحفظ شيء في هذا العرض' in bare.inner_text('#next-product .msg') and tabs(bare) == ['product']


def test_a_new_sheet_is_a_new_dossier_and_a_saved_one_brings_its_tabs(make):
    pg = make(seed=seeded(run_of('s2', 1, 2), {1: record(1), 2: record(2)}))
    at(pg, 's2')
    pg.click('#tab-product')
    pg.click('#new')
    until(pg, "document.querySelectorAll('#tabs button').length === 1")
    assert pg.input_value('#f-name') == ''
    pg.click('#saved-list .sv')
    until(pg, "document.querySelectorAll('#tabs button').length === 5")
    pg.click('#tab-s2')
    assert pg.inner_text('#step-h') == 'الخطوة ٢ — المكرر' and pg.get_attribute('#step-state', 'data-state') == 'done'
    assert pg.evaluate('window.__subs') == 4                               # sheets, companies, runs, and one dossier's steps at a time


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
    until(pg, "document.querySelectorAll('#tabs button').length === 1")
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
    assert tabs(pg) == ['product', 'company']
    assert pg.input_value('#cf-name_ar') == '' and pg.inner_text('#cstate') == 'ورقة جديدة'       # the new dossier's company is his to choose
    assert not pg.query_selector('#next-company .msg') or pg.inner_text('#next-company .msg') == ''
    pg.click('#tab-product')
    pg.click('#saved-list .sv:has-text("Examplin")')                       # the dossier before, opened again: its own tabs and its own company
    until(pg, "document.querySelectorAll('#tabs button').length === 5")
    assert pg.input_value('#f-name') == 'Examplin' and pg.input_value('#cf-name_ar') == 'شركة المثال للأدوية'
    pg.click('#saved-list .sv:has-text("Otherin")')                        # and the new one again: no company of the other one in it
    until(pg, "document.querySelectorAll('#tabs button').length === 2")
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
    assert pg.input_value('#f-applicant') == 'Changed Pharma' and len(tabs(pg)) == 5      # nothing is dropped before his answer
    pg.click('#ask-no')
    assert pg.is_hidden('#ask') and pg.input_value('#f-applicant') == 'Changed Pharma'
    pg.click('#new')
    pg.click('#ask-save')                                                  # his edits kept first, then the new sheet
    until(pg, "document.querySelectorAll('#tabs button').length === 1")
    assert doc(pg, 'sheets/' + SID)['applicant'] == 'Changed Pharma' and pg.input_value('#f-applicant') == '' and pg.is_hidden('#ask')
    pg.click('#saved-list .sv')
    until(pg, "document.querySelectorAll('#tabs button').length === 5")
    pg.fill('#f-applicant', 'Dropped Pharma')
    pg.click('#tab-company')
    pg.fill('#cf-cr', '12345')                                             # the company sheet of this dossier has an edit too
    pg.click('#tab-product')
    pg.click('#new')
    pg.wait_for_selector('#ask:not([hidden])')
    assert 'بيانات المستحضر وبيانات الشركة' in pg.inner_text('#ask-t')
    pg.click('#ask-go')                                                    # left without them, by his word
    until(pg, "document.querySelectorAll('#tabs button').length === 1")
    assert doc(pg, 'sheets/' + SID)['applicant'] == 'Changed Pharma' and doc(pg, 'companies/' + CID)['cr'] == ''
    assert pg.input_value('#f-applicant') == '' and pg.input_value('#cf-cr') == '' and pg.inner_text('#cstate') == 'ورقة جديدة'
    pg.reload()                                                            # and no draft of the dossier he left comes back
    pg.wait_for_selector('#saved-list .sv', state='attached')
    pg.wait_for_timeout(300)
    assert pg.input_value('#f-name') == '' and pg.input_value('#cf-cr') == '' and tabs(pg) == ['product']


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
    assert tabs(pg) == ['product', 'company', 'files'] and pg.input_value('#f-name') == 'Examplin'      # the dossier is as it was
    assert doc(pg, 'runs/' + SID)['company'] == CID and doc(pg, 'companies/' + CID)['name_ar'] == 'شركة المثال للأدوية'


# ------------------------------------------------------------------ a dossier cancelled: everything the page holds for it, and nothing else
SID2 = 's-20261203-made02'
A_UP, A_RES, A_PART, A_KEPT, A_BOTH, A_STAMP, A_OTHER = (c * 32 for c in 'abcdef1')            # A_UP: the upload run_of gives a dossier


def two_dossiers():
    """A dossier at its last step — his upload, the steps' records, its results and package, what was kept of it — beside another
    dossier whose record points at one of the same files, and a company's sheet with its stamp."""
    last = record(10, files=[{'title': 'التقرير', 'group': 'reports', 'asset': A_RES}, {'title': 'الملخص', 'group': 'reports', 'asset': A_BOTH}],
                  package={'verdict': 'not_ready', 'outputs': [{'key': 'ctd', 'title': 'CTD', 'filename': 'ctd.zip', 'bytes': 10,
                                                                'parts': [{'asset': A_PART, 'offset': 0, 'length': 10}]}]})
    seed = seeded(run_of('s10', *range(1, 11)), {**{n: record(n) for n in range(1, 10)}, 10: last})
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


def test_a_dossier_is_cancelled_with_everything_the_page_holds_for_it(make):
    pg = make(seed=two_dossiers())
    at(pg, 's10')
    other = of(pg, SID2)
    pg.click('#tab-product')
    pg.set_viewport_size({'width': 1280, 'height': 700})
    pg.click('#cancel')
    pg.wait_for_selector('#cancel-ask:not([hidden])')
    assert in_view(pg, '#cancel-ask') and pg.evaluate("document.activeElement.id") == 'cancel-no'       # asked where he pressed; «لا» is the one at hand
    said = pg.inner_text('#cancel-t')
    assert '«Examplin»' in said and 'نهائيًا' in said and 'بيانات الشركة تبقى' in said and 'Google Drive' in said
    pg.click('#cancel-no')                                                   # not cancelled: nothing changed, nobody told
    assert pg.is_hidden('#cancel-ask') and len(of(pg, SID)) == 13 and sent(pg) == [] and pg.evaluate('window.__deleted') == []
    pg.click('#cancel')
    pg.click('#cancel-yes')
    pg.wait_for_selector('#save-msg.ok')
    done = pg.inner_text('#save-msg')
    assert 'أُلغي الملف «Examplin» وحُذف من الصفحة' in done and 'أُبلغ Claude' in done and 'بيانات الشركة باقية' in done
    assert of(pg, SID) == []                                               # its sheet, its run, each step's record, what was kept of it
    assert sorted(pg.evaluate('window.__deleted')) == sorted([A_UP, A_RES, A_PART, A_KEPT])        # its own files; not the one the other dossier shows
    assert of(pg, SID2) == other and doc(pg, 'companies/' + CID)['stamp']['id'] == A_STAMP          # the other dossier and the company's sheet as they were
    gone = pg.evaluate('window.__gone')
    assert gone[-1] == 'sheets/' + SID and gone[-2] == 'runs/' + SID       # the sheet last: a cancelling cut short is still listed
    told = sent(pg)
    assert len(told) == 1 and told[0]['text'].startswith('ألغيتُ هذا الملف') and told[0]['text'].endswith(f'الملف «Examplin» ({SID}).')
    assert tabs(pg) == ['product'] and pg.input_value('#f-name') == '' and pg.input_value('#cf-name_ar') == ''
    assert pg.is_hidden('#cancel') and pg.inner_text('#state') == 'ورقة جديدة'
    assert pg.evaluate("[...document.querySelectorAll('#saved-list .sv b')].map((b) => b.textContent)") == ['Otherin']
    assert pg.evaluate("localStorage.getItem('ebox-steps-open')") == ''
    pg.click('#tab-product')
    pg.click('#saved-list .sv')                                            # the other dossier opens whole
    until(pg, "document.querySelectorAll('#tabs button').length === 13")
    assert pg.input_value('#f-name') == 'Otherin' and pg.is_visible('#cancel')


def test_a_sheet_that_never_began_is_cancelled_and_nobody_is_told(make):
    pg = make(seed=seeded())
    pg.click('#saved-list .sv')
    until(pg, "document.querySelector('#f-name').value === 'Examplin'")
    assert pg.is_visible('#cancel')
    pg.click('#cancel')
    pg.click('#cancel-yes')
    pg.wait_for_selector('#save-msg.ok')
    assert 'أُلغي الملف «Examplin»' in pg.inner_text('#save-msg') and 'Claude' not in pg.inner_text('#save-msg')
    assert of(pg, SID) == [] and sent(pg) == [] and pg.evaluate('window.__deleted') == []
    assert doc(pg, 'companies/' + CID)['name_ar'] == 'شركة المثال للأدوية' and pg.is_hidden('#cancel')
    pg.fill('#f-name', 'A new one')                                        # a sheet not saved yet has nothing to cancel
    assert pg.is_hidden('#cancel')


def test_a_cancelling_cut_short_is_finished_by_the_same_button(make):
    pg = make(seed=two_dossiers(), init="window.__deleteFail = 'runs/%s/steps/7';" % SID)
    at(pg, 's10')
    pg.click('#tab-product')
    pg.click('#cancel')
    pg.click('#cancel-yes')
    pg.wait_for_selector('#save-msg.bad')
    assert 'لم يكتمل حذف الملف' in pg.inner_text('#save-msg') and 'اضغط «إلغاء الملف» مرة أخرى' in pg.inner_text('#save-msg')
    assert doc(pg, 'sheets/' + SID) and doc(pg, 'runs/' + SID)['cancelled']['at']                  # still listed, and marked for Claude's session
    assert tabs(pg) == ['product'] and pg.input_value('#f-name') == 'Examplin'                    # no step of a cancelled dossier is shown or asked
    bar = pg.inner_text('#next-product')
    assert 'أُلغي هذا الملف ولم يكتمل حذفه' in bar and pg.is_disabled('#next-product button[data-next]')
    pg.evaluate('window.__deleteFail = null')
    pg.click('#cancel')
    pg.click('#cancel-yes')
    pg.wait_for_selector('#save-msg.ok')
    assert of(pg, SID) == [] and len(of(pg, SID2)) == 4 and len(sent(pg)) == 2


def test_a_cancelled_dossier_opened_later_shows_its_sheet_only(make):
    pg = make(seed=seeded(dict(run_of('s2', 1, 2), cancelled={'at': '2026-12-03T09:00:00.000Z'}), {1: record(1), 2: record(2)}), hash='#s2')
    until(pg, "document.querySelector('#f-name').value === 'Examplin'")
    assert tabs(pg) == ['product'] and open_tab(pg) == 'product'
    assert 'أُلغي هذا الملف ولم يكتمل حذفه' in pg.inner_text('#next-product') and pg.is_disabled('#next-product button[data-next]')
    pg.click('#cancel')
    pg.click('#cancel-yes')
    pg.wait_for_selector('#save-msg.ok')
    assert of(pg, SID) == []


def test_a_cancel_he_did_not_let_the_page_send_deletes_nothing(make):
    pg = make(seed=two_dossiers(), init="window.__sendFail = 'consent_required';")
    at(pg, 's10')
    pg.click('#tab-product')
    pg.click('#cancel')
    pg.click('#cancel-yes')
    pg.wait_for_selector('#next-product .msg.bad')                         # he has not let the page comment in his name yet: said, nothing deleted
    assert 'لم يُرسل' in pg.inner_text('#next-product .msg') and pg.inner_text('#save-msg') == ''
    assert len(of(pg, SID)) == 13 and 'cancelled' not in doc(pg, 'runs/' + SID) and pg.evaluate('window.__deleted') == []
    assert pg.is_enabled('#save') and pg.is_enabled('#cancel') and len(tabs(pg)) == 13
    pg.click('#cancel')                                                      # allowed now: the same press goes through
    pg.click('#cancel-yes')
    pg.wait_for_selector('#save-msg.ok')
    assert of(pg, SID) == [] and len(sent(pg)) == 1


def test_a_cancel_with_no_session_of_claude_goes_through_and_says_where_to_say_it(make):
    pg = make(seed=two_dossiers(), init="window.__canSend = 'no_session';")
    at(pg, 's10')
    pg.click('#tab-product')
    pg.click('#cancel')
    pg.click('#cancel-yes')
    pg.wait_for_selector('#save-msg.ok')
    assert 'قل له في المحادثة: «ألغِ الملف Examplin»' in pg.inner_text('#save-msg')
    assert of(pg, SID) == [] and sent(pg) == []


def test_cancelling_asks_first_about_unsaved_edits_of_the_company_sheet(make):
    pg = make(seed=seeded(run_of('files')), hash='#company')
    at(pg, 'company')
    pg.fill('#cf-cr', '12345')
    pg.click('#tab-product')
    pg.click('#cancel')
    pg.click('#cancel-yes')
    pg.wait_for_selector('#ask:not([hidden])')
    assert 'بيانات الشركة' in pg.inner_text('#ask-t') and pg.is_hidden('#cancel-ask') and len(of(pg, SID)) == 2
    pg.click('#ask-save')                                                  # the company's edit kept, then the dossier cancelled
    pg.wait_for_selector('#save-msg.ok')
    assert of(pg, SID) == [] and doc(pg, 'companies/' + CID)['cr'] == '12345'
    assert pg.evaluate('window.__deleted') == [A_UP] and sent(pg) == []


def test_a_view_that_cannot_delete_files_cancels_nothing(make):
    pg = make(seed=two_dossiers(), without=('assets',))
    at(pg, 's10')
    pg.click('#tab-product')
    pg.click('#cancel')
    pg.click('#cancel-yes')
    pg.wait_for_selector('#save-msg.bad')
    assert 'غير متاح في هذا العرض' in pg.inner_text('#save-msg') and len(of(pg, SID)) == 13 and sent(pg) == []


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
