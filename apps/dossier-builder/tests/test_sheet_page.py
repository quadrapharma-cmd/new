"""The product data sheet («ورقة بيانات المستحضر», sheet/index.html): the first step of a dossier (his words of 2/12: «اعمل ده فورم يتم
مليه بواسطة اليوزر او يرفعلك ورقه تقرا منها»). In Chromium, served from a made-up https origin under a policy like the artifact
frame's (scripts and workers from the page's own origin only), with pdf.js published beside the page as it is on claude.ai, and a
stand-in for claude.ai's runtime: its database and Claude in the page («sample»: what it is sent, what it answers). Every paper here
is made up; none is a real company's or product's."""
import base64
import io
import json
import re
from pathlib import Path

import pytest

pw = pytest.importorskip('playwright.sync_api')
APP = Path(__file__).resolve().parents[1]
PAGE = APP / 'sheet' / 'index.html'
PDFJS = APP / 'web' / 'vendor' / 'pdfjs'
CTRL = re.compile(rb'[\x00-\x08\x0b\x0c\x0e-\x1f]')                     # as web/build.py put(): the artifact host refuses raw control bytes,
JS_SAFE = lambda b: CTRL.sub(lambda m: b'\\x%02x' % m.group(0)[0], b)        # so pdf.js is published with them as hex escapes
ORIGIN = 'https://sheet.test/'
CSP = ("default-src 'none'; script-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com; worker-src 'self' blob:; connect-src 'self' blob: data:; "
       "img-src 'self' data: blob:; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com data:")

STAND_IN = r"""
(() => {
  window.__docs = new Map(); window.__sampled = []; window.__answer = null; window.__fail = null; window.__limits = { images: { maxCount: 5 } };
  const docs = window.__docs, listeners = [];
  const copy = (x) => (x === undefined ? undefined : JSON.parse(JSON.stringify(x)));
  const snap = (path) => ({ id: path.split('/').pop(), exists: docs.has(path), data: () => copy(docs.get(path)) });
  const emit = () => setTimeout(() => listeners.forEach((l) => l()), 0);
  window.__seed = (path, data) => { docs.set(path, data); emit(); };
  window.__writes = [];
  const isMap = (v) => !!v && typeof v === 'object' && !Array.isArray(v);
  const merge = (a, b) => { if (!isMap(a) || !isMap(b)) return b; const o = Object.assign({}, a); for (const k of Object.keys(b)) o[k] = merge(a[k], b[k]); return o; };
  const doc = (path) => ({                // as the store: set replaces; update merges maps key by key, needs the document, replaces the rest
    set: async (data) => { window.__writes.push({ path, op: 'set', data: copy(data) }); docs.set(path, copy(data)); emit(); },
    update: async (data) => { if (!docs.has(path)) throw { code: 'invalid_argument', message: 'no such document' };
      window.__writes.push({ path, op: 'update', data: copy(data) }); docs.set(path, merge(docs.get(path), copy(data))); emit(); },
    get: async () => snap(path) });
  const collection = (c) => ({ doc: (id) => doc(c + '/' + id), onSnapshot(cb) {
    const l = () => cb({ docs: [...docs.keys()].filter((p) => p.startsWith(c + '/') && p.split('/').length === 2).map(snap) });
    listeners.push(l); setTimeout(l, 0); return () => {}; } });
  const db = { doc, collection };
  const sample = Object.assign(async () => ({ text: '' }), {
    limits: async () => window.__limits,
    json: async (input, opts) => {
      const imgs = (opts && opts.images) || [];
      window.__sampled.push({ prompt: input, images: imgs.map((b) => ({ type: b.type, size: b.size })), tier: opts && opts.modelTier });
      if (window.__fail) { const code = window.__fail; window.__fail = null; throw { code, message: code }; }
      if (window.__failAt && window.__sampled.length === window.__failAt) throw { code: 'overloaded', message: 'overloaded' };
      if (window.__hold) await new Promise((res, rej) => { window.__release = res;      // a long reading, stopped by its signal as the runtime does
        if (opts && opts.signal) opts.signal.addEventListener('abort', () => rej({ code: 'cancelled', message: 'cancelled' })); });
      return copy(Array.isArray(window.__answers) && window.__answers.length ? window.__answers.shift() : window.__answer);
    } });
  window.__uploads = [];
  const assets = { upload: async (f) => { const id = [...crypto.getRandomValues(new Uint8Array(16))].map((b) => b.toString(16).padStart(2, '0')).join('');
    window.__uploads.push({ id, name: f.name, size: f.size, type: f.type }); return { id, url: '/_blob/' + id, sizeBytes: f.size, contentType: f.type }; } };
  window.__sent = []; window.__canSend = 'available'; window.__sendFail = null;      // the shell's comments, sent to Claude
  const comments = { canSendToClaude: async () => window.__canSend,
    anchorFor: async (node) => ({ path: 'body > ' + (node.dataset.ask || 'x'), x: 1, y: 1 }),
    sendToClaude: async (target) => { if (window.__sendFail) { const code = window.__sendFail; window.__sendFail = null; throw { code, message: code }; }
      window.__sent.push(copy(target)); return { threadId: 't' + window.__sent.length, commentId: 'c' + window.__sent.length }; } };
  window.__drive = { files: {}, children: {} }; window.__mcpCalls = []; window.__mcpFail = null;   // his Google Drive, as its connector answers
  const meta = (x) => { const m = Object.assign({}, x); delete m.content; delete m.exported; return m; };
  const mcp = { callTool: async (server, tool, input, opts) => {
    window.__mcpCalls.push({ server, tool, input: copy(input), opts: copy(opts) });
    if (server !== 'Google Drive') throw { code: 'not_in_manifest', message: server };
    if (window.__mcpFail) { const f = window.__mcpFail; window.__mcpFail = f.again ? f : null; throw Object.assign({ message: f.code }, f); }
    const D = window.__drive, x = D.files[input && input.fileId];
    if (tool === 'get_file_metadata') { if (!x) throw { code: 'tool_error', message: 'File not found: ' + input.fileId }; return { content: [], payload: meta(x) }; }
    if (tool === 'search_files') { const m = /^parentId = '([^']+)'$/.exec(input.query || '');
      return { content: [], payload: { files: ((m && D.children[m[1]]) || []).map((id) => meta(D.files[id])) } }; }
    if (tool === 'download_file_content') { if (!x) throw { code: 'tool_error', message: 'File not found: ' + input.fileId };
      if (x.big || +x.fileSize > 10 * 1048576) throw { code: 'tool_error',                // as the connector refuses (2/12)
        message: "This file is over Google's 10 MB limit for downloads through this connector, so it wasn't downloaded." };
      if (input.exportMimeType) return { content: [{ type: 'text', text: JSON.stringify({ content: x.exported, id: x.id, mimeType: input.exportMimeType,
        title: x.title }) }] };                                                         // the bytes in the JSON, and no payload: the page reads the text
      const told = { id: x.id, title: x.title, mimeType: x.mimeType, content: '(file sent separately)' };   // as the connector sends a file (2/12):
      return { content: [{ type: 'resource', resource: { uri: 'googledrive://file/' + x.id, mimeType: x.mimeType, blob: x.content } },   // its bytes
        { type: 'text', text: JSON.stringify(told) }], payload: told }; }                                                               // apart
    throw { code: 'not_in_manifest', message: tool }; } };
  window.claude = { use: async (n) => (n === 'db' ? db : n === 'sample' ? (window.__noSample ? null : sample) : n === 'assets' ? (window.__noAssets ? null : assets)
    : n === 'comments' ? (window.__noComments ? null : comments) : n === 'mcp' ? (window.__noMcp ? null : mcp) : null) };
})();
"""

ANSWER = {'country': 'EG', 'name': 'Examplin', 'dosage_form': 'Film-coated tablet', 'product_class': 'human', 'submission': 'new',
          'registration': 'imported', 'applicant': 'Example Pharma S.A.E.', 'holder': None,
          'manufacturers': [{'role': 'finished', 'name': 'Example Labs GmbH', 'country': 'Germany'}],
          'substances': [{'name': 'Examplinol', 'strength': '500 mg', 'maker': 'Example API Co.', 'maker_country': 'India'}],
          'packs': ['Carton of 3 blisters x 10 tablets'],
          'where': {'name': {'file': 'form.pdf', 'page': 1}, 'applicant': {'file': 'form.pdf', 'page': 2}}}


# ------------------------------------------------------------------ made-up papers
def text_pdf(path, pages):
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path))
    for lines in pages:
        y = 800
        for line in lines:
            c.drawString(60, y, line)
            y -= 18
        c.showPage()
    c.save()
    return path


def scanned_pdf(path):
    from PIL import Image, ImageDraw
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas
    img = Image.new('RGB', (1200, 1600), 'white')
    d = ImageDraw.Draw(img)
    for i, line in enumerate(['REGISTRATION FORM', 'Trade name: Examplin', 'Applicant: Example Pharma S.A.E.']):
        d.text((80, 100 + 60 * i), line, fill='black')
    buf = io.BytesIO()
    img.save(buf, 'PNG')
    buf.seek(0)
    c = canvas.Canvas(str(path))
    c.drawImage(ImageReader(buf), 0, 0, width=595, height=842)
    c.showPage()
    c.save()
    return path


def scanned_pages_pdf(path, n):
    """A made-up scanned file of n pages (a picture on each page, no text), like his combined licence files."""
    from PIL import Image, ImageDraw
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path))
    for i in range(1, n + 1):
        img = Image.new('RGB', (1200, 1600), 'white')
        ImageDraw.Draw(img).text((80, 100), f'MADE-UP APPROVAL, PAGE {i}: Examplin', fill='black')
        buf = io.BytesIO()
        img.save(buf, 'PNG')
        buf.seek(0)
        c.drawImage(ImageReader(buf), 0, 0, width=595, height=842)
        c.showPage()
    c.save()
    return path


def word_file(path):
    import docx
    d = docx.Document()
    d.add_paragraph('Product data for the registration file')
    t = d.add_table(rows=2, cols=2)
    t.cell(0, 0).text, t.cell(0, 1).text = 'Trade name', 'Examplin'
    t.cell(1, 0).text, t.cell(1, 1).text = 'Applicant', 'Example Pharma S.A.E.'
    d.save(str(path))
    return path


def png_bytes(color=(20, 60, 140, 255)):
    from PIL import Image
    buf = io.BytesIO()
    Image.new('RGBA', (120, 120), color).save(buf, 'PNG')
    return buf.getvalue()


def photo(path):
    from PIL import Image
    Image.new('RGB', (900, 1200), (250, 250, 245)).save(str(path), 'JPEG')
    return path


FORM = [['REGISTRATION APPLICATION FORM (made up for a test)', 'Trade name: Examplin', 'Dosage form: Film-coated tablet',
         'Active substance: Examplinol 500 mg, made by Example API Co., India'],
        ['Applicant: Example Pharma S.A.E., Cairo, Egypt', 'Manufacturer: Example Labs GmbH, Germany', 'Pack: Carton of 3 blisters x 10 tablets']]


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
    rel = url[len(ORIGIN):].split('?')[0]
    if rel in ('', 'index.html'):
        body = ('<!doctype html><html><head><meta charset=utf8><meta name=viewport content="width=device-width,initial-scale=1,viewport-fit=cover">'
                '<style>:root{color-scheme:light}body{margin:0}[hidden]{display:none!important}</style></head><body>'
                + PAGE.read_text(encoding='utf-8') + '</body></html>').encode('utf-8')
        return route.fulfill(status=200, body=body, headers={'Content-Type': 'text/html; charset=utf-8', 'Content-Security-Policy': CSP})
    if rel.startswith('_blob/'):
        return route.fulfill(status=200, body=png_bytes(), headers={'Content-Type': 'image/png'})
    if rel.startswith('pdfjs/') and (PDFJS / rel[6:]).is_file():
        return route.fulfill(status=200, body=JS_SAFE((PDFJS / rel[6:]).read_bytes()),
                             headers={'Content-Type': 'text/javascript', 'Content-Security-Policy': CSP})
    return route.fulfill(status=404, body=b'')


@pytest.fixture
def make(browser):
    made = []

    def open_page(width=390, dark=False, no_sample=False, no_assets=False, no_comments=False, no_mcp=False, hash=''):
        ctx = browser.new_context(viewport={'width': width, 'height': 900}, color_scheme='dark' if dark else 'light')
        ctx.route('**/*', serve)
        pg = ctx.new_page()
        pg.errors = []
        pg.on('pageerror', lambda e: pg.errors.append(str(e)))
        pg.on('console', lambda m: pg.errors.append(m.text) if m.type == 'error' and 'Content Security Policy' in m.text else None)
        if no_sample:
            pg.add_init_script('window.__noSample = true;')
        if no_assets:
            pg.add_init_script('window.__noAssets = true;')
        if no_comments:
            pg.add_init_script('window.__noComments = true;')
        if no_mcp:
            pg.add_init_script('window.__noMcp = true;')
        pg.add_init_script(STAND_IN)
        pg.goto(ORIGIN + 'index.html' + hash)
        pg.wait_for_selector('#saved-list p:has-text("لا أوراق"), #saved-list p:has-text("لا شركات"), #saved-list .sv, '
                             '#l-body p:has-text("احفظ ورقة"), #l-body p:has-text("لم يُعدّ"), #l-body details.grp, '
                             '#a-body p:has-text("احفظ ورقة"), #a-body p:has-text("لم يقرأ"), #a-body details.grp')   # (no string predicates: the policy forbids eval)
        made.append((ctx, pg))
        return pg
    yield open_page
    for ctx, pg in made:
        assert not pg.errors, pg.errors
        ctx.close()


def saved(pg):
    return pg.evaluate("[...window.__docs.entries()].filter(([p]) => p.startsWith('sheets/')).map(([p, d]) => Object.assign({ path: p }, d))")


def sampled(pg):
    return pg.evaluate('window.__sampled')


def read(pg, *files, answer=ANSWER):
    pg.evaluate('(a) => { window.__answer = a; }', answer)
    pg.set_input_files('#paper', [str(f) for f in files])
    pg.click('#read')
    pg.wait_for_selector('#read-msg.ok, #read-msg.bad', timeout=30000)
    return pg.inner_text('#read-msg')


def fill_by_hand(pg):
    pg.fill('#f-name', 'Examplin')
    pg.check('input[name=product_class][value=human]')
    pg.check('input[name=submission][value=new]')
    pg.check('input[name=registration][value=local]')
    pg.fill('#f-applicant', 'Example Pharma S.A.E.')
    pg.fill('#f-manufacturers-0-name', 'Example Pharma Plant')
    pg.fill('#f-substances-0-name', 'Examplinol')
    pg.fill('#f-substances-0-strength', '500 mg')
    pg.fill('#f-packs-0', 'Carton of 3 blisters x 10 tablets')


def fill_by_hand_rest(pg):
    """What a reading left empty, filled by hand before saving."""
    pg.check('input[name=product_class][value=human]')
    pg.check('input[name=submission][value=renewal]')
    pg.fill('#f-applicant', 'Example Pharma S.A.E.')
    pg.fill('#f-manufacturers-0-name', 'Example Pharma Plant')
    pg.fill('#f-packs-0', 'Carton of 2 sachets')


# ------------------------------------------------------------------ the tests
def test_filled_by_hand_checked_and_saved(make):
    pg = make()
    pg.click('#save')
    assert 'أكمل قبل الحفظ' in pg.inner_text('#save-msg') and pg.locator('.row.need').count() == 8 and not saved(pg)
    fill_by_hand(pg)
    pg.click('button[data-add=substances]')
    pg.fill('#f-substances-1-name', 'Examplinol B')
    pg.click('#save')
    pg.wait_for_selector('#save-msg.ok')
    [s] = saved(pg)
    assert s['name'] == 'Examplin' and s['country'] == 'EG' and s['registration'] == 'local' and s['packs'] == ['Carton of 3 blisters x 10 tablets']
    assert [x['name'] for x in s['substances']] == ['Examplinol', 'Examplinol B'] and s['manufacturers'] == [{'role': 'finished', 'name': 'Example Pharma Plant', 'country': ''}]
    pg.wait_for_selector('#saved-list .sv:has-text("Examplin")')                   # the list follows the database's snapshot
    assert pg.inner_text('#state') == 'محفوظة' and pg.locator('.row.need').count() == 0
    pg.fill('#f-name', 'Examplin Forte')                                   # the same sheet, saved again in its place
    assert pg.inner_text('#state') == 'تعديلات لم تُحفظ'
    pg.click('#save')
    pg.wait_for_selector('#state.saved')
    [s2] = saved(pg)
    assert s2['path'] == s['path'] and s2['name'] == 'Examplin Forte' and s2['created'] == s['created']


def test_a_text_pdf_fills_the_sheet_and_says_where(make, tmp_path):
    pg = make(width=1280)
    msg = read(pg, text_pdf(tmp_path / 'form.pdf', FORM))
    [call] = sampled(pg)
    assert call['images'] == [] and 'Example Pharma S.A.E.' in call['prompt'] and '--- page 2 ---' in call['prompt'] and '"form.pdf"' in call['prompt']
    assert 'مُلئت' in msg and 'من الورقة' in msg
    assert pg.input_value('#f-name') == 'Examplin' and pg.is_checked('input[name=registration][value=imported]')
    assert pg.input_value('#f-manufacturers-0-name') == 'Example Labs GmbH' and pg.input_value('#f-substances-0-maker') == 'Example API Co.'
    assert 'form.pdf' in pg.inner_text('#marks-applicant') and 'ص ٢' in pg.inner_text('#marks-applicant')
    pg.click('#save')
    pg.wait_for_selector('#save-msg.ok')
    [s] = saved(pg)
    assert s['from_paper']['name'] == {'file': 'form.pdf', 'page': 1} and s['papers'][0]['name'] == 'form.pdf' and s['holder'] == ''


def test_a_long_pdf_is_read_whole(make, tmp_path):
    """A combined file may hold the licence in its middle; reading pages 1–6 and the last two missed its substances' makers."""
    pg = make()
    pages = [[f'Page {i} of a made-up leaflet: Examplin film-coated tablets, each with 500 mg of Examplinol.'] for i in range(1, 10)]
    read(pg, text_pdf(tmp_path / 'leaflet.pdf', pages))
    [call] = sampled(pg)
    assert all(f'--- page {p} ---' in call['prompt'] for p in range(1, 10))


def test_a_scanned_page_goes_to_claude_as_a_picture(make, tmp_path):
    pg = make()
    read(pg, scanned_pdf(tmp_path / 'scan.pdf'))
    [call] = sampled(pg)
    assert len(call['images']) == 1 and call['images'][0]['type'] == 'image/jpeg' and call['images'][0]['size'] > 5000
    assert 'Image 1: file "scan.pdf", page 1' in call['prompt'] and pg.input_value('#f-name') == 'Examplin'


def test_where_pictures_cannot_go_a_scan_is_said_so(make, tmp_path):
    pg = make()
    pg.evaluate('window.__limits = {}')
    msg = read(pg, scanned_pdf(tmp_path / 'scan.pdf'))
    assert 'صفحات ممسوحة' in msg and not sampled(pg) and pg.input_value('#f-name') == ''


def test_a_word_file_and_a_photo(make, tmp_path):
    pg = make()
    read(pg, word_file(tmp_path / 'data.docx'), photo(tmp_path / 'paper.jpg'))
    [call] = sampled(pg)
    assert 'Trade name | Examplin' in call['prompt'] and 'Applicant | Example Pharma S.A.E.' in call['prompt']
    assert len(call['images']) == 1 and 'Image 1: file "paper.jpg"' in call['prompt']


def test_what_he_wrote_stays_and_the_paper_is_shown_beside_it(make, tmp_path):
    pg = make()
    pg.fill('#f-name', 'Examplin Forte')
    pg.check('input[name=registration][value=local]')
    msg = read(pg, text_pdf(tmp_path / 'form.pdf', FORM))
    assert 'تختلف الورقة' in msg and pg.input_value('#f-name') == 'Examplin Forte' and pg.is_checked('input[name=registration][value=local]')
    assert 'Examplin' in pg.inner_text('#marks-name .conf') and 'مستورد تام الصنع' in pg.inner_text('#marks-registration .conf')
    pg.click('#marks-name button[data-use]')
    assert pg.input_value('#f-name') == 'Examplin' and 'من الورقة' in pg.inner_text('#marks-name') and not pg.locator('#marks-name .conf').count()
    pg.click('#marks-registration button[data-keep]')
    assert pg.is_checked('input[name=registration][value=local]') and not pg.locator('#marks-registration .conf').count()


def test_without_claude_in_the_page_the_sheet_still_works(make, tmp_path):
    pg = make(no_sample=True)
    assert pg.is_visible('#read-off')
    pg.set_input_files('#paper', str(text_pdf(tmp_path / 'form.pdf', FORM)))
    assert pg.is_disabled('#read')
    fill_by_hand(pg)
    pg.click('#save')
    pg.wait_for_selector('#save-msg.ok')
    assert len(saved(pg)) == 1


def test_a_refusal_is_said_plainly(make, tmp_path):
    pg = make()
    pg.evaluate("window.__fail = 'not_granted'")
    msg = read(pg, text_pdf(tmp_path / 'form.pdf', FORM))
    assert 'الأذونات' in msg and pg.input_value('#f-name') == '' and len(sampled(pg)) == 1   # no second try after his «no»


OLD_WORD = Path(__file__).resolve().parent / 'data' / 'dermacure-undertaking.doc'     # made up: «Dermacure» of «إكزامبل فارم», saved as Word 97–2003


def test_an_old_word_file_is_read_and_other_kinds_are_refused_with_the_way(make, tmp_path):
    """His «CTD - Overall Table of Contents (template).doc» was refused (2/12): an old Word file is read in the page, Arabic and tables too."""
    pg = make()
    (tmp_path / 'sheet.xlsx').write_bytes(b'PK made up')
    pg.set_input_files('#paper', [str(OLD_WORD), str(tmp_path / 'sheet.xlsx')])
    assert 'نوع لا يُقرأ هنا' in pg.inner_text('#read-msg') and pg.locator('#files li').count() == 1
    assert 'Word' in pg.inner_text('#files li') and pg.is_enabled('#read')
    pg.click('#read')
    pg.wait_for_selector('#read-msg.ok, #read-msg.bad', timeout=30000)
    [call] = sampled(pg)
    assert 'إقرار' in call['prompt'] and 'نتعهد ببدء دراسة الثبات' in call['prompt'] and 'Trade name | Dermacure' in call['prompt']
    assert 'اسم الشركة | إكزامبل فارم' in call['prompt'] and not re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', call['prompt'])


def test_an_old_word_files_letterhead_comes_first_once_and_a_table_row_is_one_line(make):
    """Made up with python-docx and saved as Word 97–2003 by LibreOffice: a letterhead of two lines, a table, a second page. The page reads
    a .doc as the engine does (engine/dossier_engine/msdoc.py: the same text, character for character, on his own files too) and puts
    the letterhead first, where a company writes its name."""
    pg = make()
    pg.set_input_files('#paper', str(Path(__file__).resolve().parent / 'data' / 'examplin-coa-letterhead.doc'))
    pg.click('#read')
    pg.wait_for_function('() => window.__sampled.length === 1', timeout=30000)
    text = sampled(pg)[0]['prompt'].split('(Word document) ===', 1)[1].strip().split('\n')
    assert text[:3] == ['إكزامبل فارم — Example Pharma S.A.E.', 'Cairo, Egypt', 'Certificate of analysis (made up for a test)']
    assert 'Product | Examplin 500 mg film-coated tablets' in text and 'Batch | EX-0001' in text and text[-1] == 'Second page of the made-up certificate.'
    assert sum('Example Pharma' in line for line in text) == 1


def word_style_rtf(path):
    """An RTF as Word writes Arabic (code page 1256, a font of charset 178), under a .doc name: a header, a table, a field, a \\u."""
    ar = lambda s: ''.join("\\'%02x" % b for b in s.encode('cp1256'))
    path.write_bytes(('{\\rtf1\\ansi\\ansicpg1256\\deff0{\\fonttbl{\\f0\\fnil\\fcharset178 Arial;}{\\f1\\fnil\\fcharset0 Arial;}}{\\*\\generator Made up;}'
                      '{\\header {\\f1 Example Pharma letterhead\\par}}\\f0\\rtlpar ' + ar('إقرار وتعهد') + '\\par\\trowd\\cellx3000\\cellx6000\\intbl '
                      + ar('اسم الشركة') + '\\cell\\f1 Example Pharma\\cell\\row\\pard\\f1 Field: {\\field{\\*\\fldinst PAGE}{\\fldrslt 1}} done'
                      '\\uc1\\u8212?end\\par}').encode('latin-1'))
    return path


def web_page_doc(path):
    """A page Word saved as «Web Page» under a .doc name, in Windows-1256."""
    path.write_bytes(('<html><head><meta http-equiv=Content-Type content="text/html; charset=windows-1256"><title>Made up</title></head><body>'
                      '<p>إقرار</p><table><tr><td><p>Trade name</p></td><td><p>Examplin</p><p>500 mg</p></td></tr><tr><td>اسم الشركة</td>'
                      '<td>Example Pharma</td></tr></table><p>End of the made-up page.</p></body></html>').encode('cp1256'))
    return path


def test_a_doc_is_read_by_what_it_is_inside_as_the_engine_reads_it(make, tmp_path):
    """His Module 1 «.doc» (2/12) is RTF under a .doc name, and the page refused it. A «.doc» may be Word 97–2003, RTF or a page
    Word saved for the web: each is read by what it is inside, to the same text the engine gives, character for character."""
    from dossier_engine import msdoc, officefiles
    data = Path(__file__).resolve().parent / 'data'
    files = {'module-1-examplin-rtf.doc': (data / 'module-1-examplin-rtf.doc', officefiles.rtf_text),     # made up, saved as RTF by LibreOffice
             'word-style-ar.doc': (word_style_rtf(tmp_path / 'word-style-ar.doc'), officefiles.rtf_text),
             'web-page.doc': (web_page_doc(tmp_path / 'web-page.doc'), officefiles.html_text),
             'dermacure-protocol.doc': (data / 'dermacure-protocol.doc', msdoc.doc_text)}
    pg = make()
    pg.set_input_files('#paper', [str(f) for f, _ in files.values()])
    assert pg.locator('#files li').count() == 4
    pg.click('#read')
    pg.wait_for_function('() => window.__sampled.length === 1', timeout=30000)
    prompt = sampled(pg)[0]['prompt']
    got = dict(re.findall(r'=== FILE "([^"]+)" \(Word document\) ===\n(.*?)(?=\n=== FILE "|\Z)', prompt, re.S))
    for name, (path, engine) in files.items():
        assert got[name].strip() == engine(path.read_bytes()).strip(), name
    assert 'اسم الشركة | إكزامبل فارم' in got['module-1-examplin-rtf.doc'] and 'اسم الشركة | Example Pharma' in got['word-style-ar.doc']
    assert 'Field: 1 done—end' in got['word-style-ar.doc'] and 'letterhead' not in got['word-style-ar.doc']
    assert 'Trade name | Examplin  500 mg' in got['web-page.doc'] and 'Made up' not in got['web-page.doc']


def test_a_damaged_old_word_file_is_said_plainly(make, tmp_path):
    pg = make()
    (tmp_path / 'old.doc').write_bytes(b'\xd0\xcf\x11\xe0 made up, not a Word file')
    msg = read(pg, tmp_path / 'old.doc')
    assert 'تعذّرت قراءة ملف Word «old.doc»؛ قد يكون تالفًا' in msg and not sampled(pg)
    pg.click('#files button[data-drop]')
    renamed = tmp_path / 'data.doc'                                    # a .docx under an old name is read as what it is
    renamed.write_bytes(word_file(tmp_path / 'data.docx').read_bytes())
    read(pg, renamed)
    [call] = sampled(pg)
    assert 'Trade name | Examplin' in call['prompt']


# ------------------------------------------------------------------ a paper on his Google Drive, fetched by the page with his connector
def b64(path):
    return base64.b64encode(Path(path).read_bytes()).decode()


def drive_with(pg, tmp_path):
    """A made-up Drive: a PDF, an old Word file, a Google document, a spreadsheet the reader does not take and a sub-folder, in one folder."""
    form = b64(text_pdf(tmp_path / 'form.pdf', FORM))
    files = {
        'F1formpdf0001': {'id': 'F1formpdf0001', 'title': 'Examplin registration form.pdf', 'mimeType': 'application/pdf', 'fileSize': '2048', 'content': form},
        'W1olddoc00001': {'id': 'W1olddoc00001', 'title': 'Dermacure undertaking', 'mimeType': 'application/msword', 'fileSize': '19456', 'content': b64(OLD_WORD)},
        'G1gdoc0000001': {'id': 'G1gdoc0000001', 'title': 'Examplin plan', 'mimeType': 'application/vnd.google-apps.document', 'exported': form},
        'X1sheet000001': {'id': 'X1sheet000001', 'title': 'prices.xlsx', 'fileSize': '900',
                          'mimeType': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'content': 'UEs='},
        'D2sub00000001': {'id': 'D2sub00000001', 'title': 'old', 'mimeType': 'application/vnd.google-apps.folder'},
        'D1folder00001': {'id': 'D1folder00001', 'title': 'Examplin', 'mimeType': 'application/vnd.google-apps.folder'},
    }
    pg.evaluate('(f) => { window.__drive = { files: f, children: { D1folder00001: ["X1sheet000001", "W1olddoc00001", "D2sub00000001", "G1gdoc0000001", "F1formpdf0001"] } }; }',
                files)


def fetch(pg, link):
    pg.fill('#drive-link', link)
    pg.click('#drive-go')
    pg.wait_for_function("() => !document.querySelector('#read-msg').classList.contains('run') && document.querySelector('#read-msg').textContent")
    return pg.inner_text('#read-msg')


def test_a_drive_file_link_brings_the_paper_into_the_reader_and_the_sheet_keeps_where_it_came_from(make, tmp_path):
    pg = make(width=1280)
    drive_with(pg, tmp_path)
    assert pg.is_visible('#drive-link')
    assert 'ضع رابط ملف أو مجلد على Google Drive' in fetch(pg, 'https://example.com/form.pdf') and not pg.evaluate('window.__mcpCalls.length')
    msg = fetch(pg, 'https://drive.google.com/file/d/F1formpdf0001/view?usp=sharing')
    assert 'أُحضر من Google Drive: «Examplin registration form.pdf»' in msg and 'من Google Drive' in pg.inner_text('#files li')
    assert pg.input_value('#drive-link') == ''
    calls = pg.evaluate('window.__mcpCalls')
    assert [(c['server'], c['tool'], c['input']) for c in calls] == [
        ('Google Drive', 'get_file_metadata', {'fileId': 'F1formpdf0001', 'excludeContentSnippets': True}),
        ('Google Drive', 'download_file_content', {'fileId': 'F1formpdf0001'})] and all(c['opts'] == {'cache': False} for c in calls)
    pg.evaluate('(a) => { window.__answer = a; }', ANSWER)
    pg.click('#read')
    pg.wait_for_selector('#read-msg.ok:has-text("من الورقة")', timeout=30000)     # (the fetch's own word was «ok» too)
    [call] = sampled(pg)
    assert 'Example Pharma S.A.E.' in call['prompt'] and '"Examplin registration form.pdf"' in call['prompt'] and pg.input_value('#f-name') == 'Examplin'
    pg.click('#save')
    pg.wait_for_selector('#save-msg.ok')
    [s] = saved(pg)
    assert s['papers'][0] == dict(s['papers'][0], name='Examplin registration form.pdf', drive='https://drive.google.com/open?id=F1formpdf0001')


def test_a_drive_folder_shows_its_files_to_choose_and_a_google_document_comes_as_pdf(make, tmp_path):
    pg = make()
    drive_with(pg, tmp_path)
    msg = fetch(pg, 'https://drive.google.com/drive/u/0/folders/D1folder00001?usp=drive_link')
    assert 'اختر من ملفات المجلد' in msg and pg.is_visible('#drive-pick')
    head = pg.inner_text('#drive-pick-h')
    assert 'في المجلد ٣ ملفات تُقرأ' in head and 'وما سواها (٢) لا يُقرأ هنا' in head
    names = pg.locator('#drive-list li bdi').all_inner_texts()
    assert names == ['Dermacure undertaking', 'Examplin plan', 'Examplin registration form.pdf']        # by name; the spreadsheet and the folder left out
    assert 'مستند Google، يُحضَر بصيغة PDF' in pg.inner_text('#drive-list li:nth-child(2)')
    pg.uncheck('#dp-2')
    assert pg.inner_text('#drive-take') == 'أحضر المختار (٢)'
    pg.click('#drive-take')
    pg.wait_for_selector('#read-msg.ok')
    assert pg.locator('#files li bdi').all_inner_texts() == ['Dermacure undertaking.doc', 'Examplin plan.pdf'] and pg.is_hidden('#drive-pick')
    calls = pg.evaluate('window.__mcpCalls')
    assert calls[0]['tool'] == 'search_files' and calls[0]['input'] == {'query': "parentId = 'D1folder00001'", 'pageSize': 100, 'excludeContentSnippets': True}
    assert calls[-1]['input'] == {'fileId': 'G1gdoc0000001', 'exportMimeType': 'application/pdf'}
    pg.set_input_files('#paper', [str(photo(tmp_path / 'a.jpg')), str(photo(tmp_path / 'b.jpg'))])   # four now: the folder's choice stops there
    fetch(pg, 'https://drive.google.com/drive/folders/D1folder00001')
    assert 'تُقرأ ٤ ملفات على الأكثر' in pg.inner_text('#read-msg') and pg.is_hidden('#drive-pick')


def test_drive_refusals_are_said_by_their_cause_and_a_busy_drive_is_asked_once_more(make, tmp_path):
    pg = make()
    drive_with(pg, tmp_path)
    link = 'https://drive.google.com/file/d/F1formpdf0001/view'
    for code, said in (('server_not_connected', 'الموصلات (Connectors)'), ('needs_reauth', 'أعد وصله'), ('not_in_manifest', '«الأذونات»'),
                       ('blocked_by_policy', 'سياسة مؤسستك')):
        pg.evaluate('(c) => { window.__mcpFail = { code: c }; }', code)
        assert said in fetch(pg, link) and pg.locator('#files li').count() == 0, code
    assert 'File not found: N0such000001' in fetch(pg, 'https://drive.google.com/open?id=N0such000001')
    pg.evaluate("() => { window.__mcpCalls.length = 0; window.__mcpFail = { code: 'server_unavailable', retryable: true, retryAfterMs: 5 }; }")
    assert 'أُحضر من Google Drive' in fetch(pg, link)
    assert [c['tool'] for c in pg.evaluate('window.__mcpCalls')] == ['get_file_metadata', 'get_file_metadata', 'download_file_content']
    pg.evaluate("() => { window.__mcpFail = { code: 'server_unavailable', retryable: true, again: true }; }")
    pg.click('#files button[data-drop]')
    assert 'لا يستجيب Google Drive الآن' in fetch(pg, link) and pg.locator('#files li').count() == 0
    pg.evaluate('() => { window.__mcpFail = null; }')
    assert '«prices.xlsx»: نوع لا يُقرأ هنا' in fetch(pg, 'https://docs.google.com/spreadsheets/d/X1sheet000001/edit')


def test_a_drive_file_over_ten_megabytes_is_not_asked_for_and_the_way_is_said(make, tmp_path):
    pg = make()
    drive_with(pg, tmp_path)
    pg.evaluate("""() => { const D = window.__drive, f = D.files;      // a PDF of known size over Google's 10 MB, and a Google document too big once exported
        f.B1bigpdf00001 = { id: 'B1bigpdf00001', title: 'Examplin stability.pdf', mimeType: 'application/pdf', fileSize: String(12 * 1048576),
          content: f.F1formpdf0001.content };
        f.G2bigdoc00001 = { id: 'G2bigdoc00001', title: 'Examplin long plan', mimeType: 'application/vnd.google-apps.document', big: true };
        D.children.D1folder00001.push('B1bigpdf00001'); }""")
    msg = fetch(pg, 'https://drive.google.com/file/d/B1bigpdf00001/view')
    assert '«Examplin stability.pdf» أكبر من ١٠ ميجابايت' in msg and 'نزّله من Drive وارفعه هنا' in msg and pg.locator('#files li').count() == 0
    assert [c['tool'] for c in pg.evaluate('window.__mcpCalls')] == ['get_file_metadata']                    # not asked for at all
    msg = fetch(pg, 'https://docs.google.com/document/d/G2bigdoc00001/edit')
    assert '«Examplin long plan» أكبر من ١٠ ميجابايت' in msg and 'تأكّد أن الرابط صحيح' not in msg      # the refusal by its cause
    fetch(pg, 'https://drive.google.com/drive/folders/D1folder00001')
    assert 'في المجلد ٤ ملفات تُقرأ (واحد منها أكبر من ١٠ ميجابايت' in pg.inner_text('#drive-pick-h')
    big = pg.locator('#drive-list li', has_text='Examplin stability.pdf')
    assert big.locator('input').is_disabled() and not big.locator('input').is_checked() and 'نزّله من Drive وارفعه هنا' in big.inner_text()
    assert pg.inner_text('#drive-take') == 'أحضر المختار (٣)'                                               # the other three
    pg.click('#drive-take')
    pg.wait_for_selector('#read-msg.ok')
    asked = [c['input'].get('fileId') for c in pg.evaluate('window.__mcpCalls') if c['tool'] == 'download_file_content']
    assert pg.locator('#files li').count() == 3 and 'B1bigpdf00001' not in asked


def test_without_his_drive_in_this_view_the_link_is_not_offered(make):
    pg = make(no_mcp=True)
    assert pg.is_hidden('#drive') and pg.is_visible('#drop')
    off = make(no_sample=True)
    assert off.is_hidden('#drive')


def test_a_saved_sheet_opens_and_unsaved_work_is_not_lost_by_a_click(make):
    pg = make()
    pg.evaluate('''() => window.__seed('sheets/s-20261202-abc123', { name: 'Examplin', applicant: 'Example Pharma S.A.E.', country: 'SA',
      product_class: 'vaccine', submission: 'renewal', registration: 'imported', manufacturers: [{ role: 'release', name: 'Example Labs GmbH', country: 'Germany' }],
      substances: [{ name: 'Examplinol', strength: '0.5 ml', maker: 'Example API Co.', maker_country: 'India' }], packs: ['1 vial'],
      from_paper: { name: { file: 'cpp.pdf', page: 1 } }, papers: [], created: '2026-12-02T08:00:00Z', updated: '2026-12-02T08:00:00Z' })''')
    pg.click('.sv')
    assert pg.input_value('#f-name') == 'Examplin' and pg.input_value('#f-country') == 'SA' and pg.is_checked('input[name=product_class][value=vaccine]')
    assert pg.input_value('#f-manufacturers-0-role') == 'release' and 'cpp.pdf' in pg.inner_text('#marks-name') and pg.inner_text('#state') == 'محفوظة'
    pg.fill('#f-name', 'Examplin 2')
    pg.click('#new')
    assert pg.is_visible('#ask')
    pg.click('#ask-no')
    assert pg.input_value('#f-name') == 'Examplin 2'
    pg.click('#new')
    pg.click('#ask-go')
    assert pg.input_value('#f-name') == '' and pg.inner_text('#state') == 'ورقة جديدة'


@pytest.mark.parametrize('width,dark', [(390, False), (390, True), (720, False), (1280, True)])
def test_no_sideways_scroll_and_both_themes(make, width, dark):
    pg = make(width=width, dark=dark)
    assert pg.evaluate('document.documentElement.scrollWidth <= document.documentElement.clientWidth')
    bg = pg.evaluate('getComputedStyle(document.body).backgroundColor')
    assert bg == ('rgb(15, 21, 19)' if dark else 'rgb(243, 246, 245)')
    if width >= 960:                                                          # the sheet beside the reader on a laptop
        a, b = pg.locator('.sheet').bounding_box(), pg.locator('.reader').bounding_box()
        assert abs(a['y'] - b['y']) < 2 and a['x'] > b['x']                   # Arabic reads from the right: the sheet first


# ------------------------------------------------------------------ step 2: the company (his words of 2/12: «بيانات الشركة كاملة: الورق الرسمي،
# والختم والتوقيع بموافقتك، واسم المفوَّض بالتوقيع ووظيفته، وبيانات الوكيل»)
COMPANY_ANSWER = {'name_ar': 'شركة المثال للأدوية', 'name_en': 'Example Pharma S.A.E.', 'address_ar': '١ شارع المثال، القاهرة', 'address_en': '1 Example St., Cairo',
                  'cr': '123456', 'tax': '987-654-321', 'license': 'Pharmaceutical factory licence No. 42 — EDA', 'phone': '+20 2 5550 0000',
                  'email': 'ra@example.com', 'signer': {'name_ar': None, 'name_en': 'Dr. Sample Person', 'title_ar': None, 'title_en': 'Managing Director'},
                  'agent': None, 'where': {'cr': {'file': 'cr.pdf', 'page': 1}, 'phone': {'file': 'cr.pdf', 'page': 1}}}
REGISTER = [['COMMERCIAL REGISTER EXTRACT (made up for a test)', 'Company: Example Pharma S.A.E.', 'Register No. 123456', 'Address: 1 Example St., Cairo',
             'Managing Director: Dr. Sample Person']]


def company_tab(pg):
    pg.click('#tab-company')
    pg.wait_for_selector('[data-pane=company]:not([hidden])')


def test_the_company_by_hand_with_its_letterhead_stamp_signature_and_his_consent(make, tmp_path):
    pg = make(width=1280)
    company_tab(pg)
    assert 'الشركات المحفوظة' in pg.inner_text('#saved-h') and pg.is_disabled('#cf-consent')
    pg.click('#csave')
    assert 'أكمل قبل الحفظ' in pg.inner_text('#csave-msg') and pg.locator('#company .row.need').count() == 4
    pg.fill('#cf-name_ar', 'شركة المثال للأدوية')
    pg.fill('#cf-name_en', 'Example Pharma S.A.E.')
    pg.fill('#cf-address_ar', '١ شارع المثال، القاهرة')
    pg.fill('#cf-signer-name_ar', 'د. مثال')
    pg.fill('#cf-signer-title_ar', 'العضو المنتدب')
    (tmp_path / 'stamp.png').write_bytes(png_bytes())
    (tmp_path / 'sign.png').write_bytes(png_bytes((0, 0, 0, 255)))
    pg.set_input_files('input[data-file=stamp]', str(tmp_path / 'stamp.png'))
    pg.wait_for_selector('#cfile-stamp-msg.ok')
    pg.set_input_files('input[data-file=signature]', str(tmp_path / 'sign.png'))
    pg.wait_for_selector('#cfile-signature-msg.ok')
    pg.set_input_files('input[data-file=letterhead]', str(word_file(tmp_path / 'letterhead.docx')))
    pg.wait_for_selector('#cfile-letterhead-msg.ok')
    assert pg.locator('#cfile-stamp img').count() == 1 and 'letterhead.docx' in pg.inner_text('#cfile-letterhead')
    assert pg.is_enabled('#cf-consent')
    pg.check('#cf-consent')
    pg.click('#csave')
    pg.wait_for_selector('#csave-msg.ok')
    [c] = [d for d in saved_all(pg) if d['path'].startswith('companies/')]
    ups = {u['name']: u['id'] for u in pg.evaluate('window.__uploads')}
    assert c['name_en'] == 'Example Pharma S.A.E.' and c['signer']['title_ar'] == 'العضو المنتدب' and c['stamp']['id'] == ups['stamp.png']
    assert c['signature']['id'] == ups['sign.png'] and c['letterhead']['name'] == 'letterhead.docx' and c['consent']['given'] is True
    assert 'الختم والتوقيع' in c['consent']['words'] and c['agent'] == {f: '' for f in ('name', 'address', 'license', 'contact', 'phone', 'email')}
    pg.wait_for_selector('#saved-list .sv:has-text("شركة المثال للأدوية")')        # the list follows the database's snapshot
    assert not [d for d in saved_all(pg) if d['path'].startswith('sheets/')]
    pg.click('#tab-product')                                                   # the product sheet keeps its own list
    assert 'لا أوراق محفوظة' in pg.inner_text('#saved-list')


def test_removing_the_pictures_withdraws_the_consent(make, tmp_path):
    pg = make()
    company_tab(pg)
    (tmp_path / 'stamp.png').write_bytes(png_bytes())
    pg.set_input_files('input[data-file=stamp]', str(tmp_path / 'stamp.png'))
    pg.wait_for_selector('#cfile-stamp-msg.ok')
    pg.check('#cf-consent')
    pg.click('[data-unfile=stamp]')
    assert pg.is_disabled('#cf-consent') and not pg.is_checked('#cf-consent')


def test_a_company_paper_is_read_into_the_company_sheet(make, tmp_path):
    pg = make(hash='#company')
    assert pg.is_visible('[data-pane=company]') and 'السجل التجاري' in pg.inner_text('#read-hint')
    msg = read(pg, text_pdf(tmp_path / 'cr.pdf', REGISTER), answer=COMPANY_ANSWER)
    [call] = sampled(pg)
    assert 'company data sheet' in call['prompt'] and 'Register No. 123456' in call['prompt'] and 'مُلئت' in msg
    assert pg.input_value('#cf-name_en') == 'Example Pharma S.A.E.' and pg.input_value('#cf-cr') == '123456'
    assert pg.input_value('#cf-contact-phone') == '+20 2 5550 0000' and pg.input_value('#cf-signer-name_en') == 'Dr. Sample Person'
    assert 'cr.pdf' in pg.inner_text('#cmarks-cr') and 'cr.pdf' in pg.inner_text('#cmarks-contact')
    assert pg.input_value('#f-name') == ''                                       # the product sheet is not touched


def test_without_the_asset_store_the_files_say_so(make):
    pg = make(no_assets=True)
    company_tab(pg)
    assert pg.locator('#company .pick.off').count() == 3 and 'رفع الملفات غير متاح' in pg.inner_text('#cfile-stamp-msg')


def saved_all(pg):
    return pg.evaluate("[...window.__docs.entries()].map(([p, d]) => Object.assign({ path: p }, d))")


# ------------------------------------------------------------------ step 3: the authority's list (his words of 2/12: «٣ ديه انت تعملها و تقول
# لليوزر جهز دول او اديني الملفات افحصها و ابلغك بجاهزيه المستندات»)
MADE_UP_SHEET = {'id': 's-test', 'country': 'EG', 'name': 'Examplin', 'dosage_form': 'Film-coated tablet', 'product_class': 'human',
                 'submission': 'renewal', 'registration': 'local', 'applicant': 'Example Pharma S.A.E.', 'holder': '',
                 'manufacturers': [{'role': 'finished', 'name': 'Other Labs', 'country': 'Egypt'}],
                 'substances': [{'name': 'Examplinol', 'strength': '500 mg', 'maker': 'Example API Co.', 'maker_country': 'India'}],
                 'packs': ['Carton of 3 x 10'], 'notes': '', 'updated': '2026-12-02T08:00:00Z', 'created': '2026-12-02T08:00:00Z'}


@pytest.fixture(scope='module')
def made_list():
    import sys
    sys.path.insert(0, str(APP / 'sheet'))
    import requirements
    return requirements, requirements.make_list(MADE_UP_SHEET, at='2026-12-02T09:00:00Z')


def test_the_list_is_the_authoritys_for_the_case_in_the_sheet(made_list):
    requirements, lst = made_list
    items = lst['items']
    assert len(items) > 50 and len({i['key'] for i in items}) == len(items) and all(i['word'] in ('make', 'provide', 'exempt', 'optional') for i in items)
    assert lst['case']['authority'] == 'هيئة الدواء المصرية' and lst['counts']['make'] > 0 and lst['counts']['provide'] > 0
    assert all(i['from'] for i in items if i['word'] == 'provide') and not any(i['from'] for i in items if i['word'] != 'provide')
    assert any('Toll' in n for n in lst['notes'])                        # «تصنيع محلي» with another company's site: said to him
    new = requirements.make_list(dict(MADE_UP_SHEET, submission='new'))  # a re-registration is not a new registration
    assert {i['slot']: i['level'] for i in new['items']} != {i['slot']: i['level'] for i in items}
    assert requirements.make_list(MADE_UP_SHEET)['items'][0]['key'] == items[0]['key']       # the same item, the same key, every time


def list_page(make, lst, status=None):
    pg = make(width=1280, hash='#list')
    pg.evaluate('([s, l]) => { window.__seed("sheets/s-test", s); window.__seed("lists/s-test", l); }', [MADE_UP_SHEET, dict(lst, status=status or {})])
    pg.wait_for_selector('#l-body details.grp')
    return pg


def test_the_list_tab_says_what_comes_first(make):
    pg = make(hash='#list')
    assert pg.is_visible('[data-pane=list]') and not pg.is_visible('#reader') and 'احفظ ورقة المستحضر أولًا' in pg.inner_text('#l-body')
    pg.evaluate('(s) => window.__seed("sheets/s-test", s)', MADE_UP_SHEET)
    pg.wait_for_selector('#l-body p:has-text("لم يُعدّ Claude قائمة هذا الملف بعد")')


def test_the_list_as_claude_made_it_with_his_checks(make, made_list):
    _, lst = made_list
    prov = [i for i in lst['items'] if i['word'] == 'provide']
    pg = list_page(make, lst, {prov[0]['key']: {'state': 'ready', 'why': 'ساري حتى ٢٠٢٧.'}, prov[1]['key']: {'state': 'not_ready', 'why': 'منتهي الصلاحية.'}})
    assert pg.get_attribute('details[data-grp=provide]', 'open') is not None and pg.get_attribute('details[data-grp=exempt]', 'open') is None
    one, two = pg.locator(f'li[data-key="{prov[0]["key"]}"]'), pg.locator(f'li[data-key="{prov[1]["key"]}"]')
    assert 'جاهز' in one.inner_text() and 'ساري حتى' in one.inner_text() and 'غير جاهز' in two.inner_text() and 'منتهي' in two.inner_text()
    assert 'Toll' in pg.inner_text('.notes') and 'هيئة الدواء المصرية' in pg.inner_text('.case') and 'إعادة تسجيل' in pg.inner_text('.case')
    heads = pg.locator('details[data-grp=provide] h4').all_inner_texts()
    assert 'هيئة الدواء المصرية' in heads and len(heads) >= 2                # grouped by who gives them
    assert pg.evaluate('document.documentElement.scrollWidth <= document.documentElement.clientWidth')


def test_files_given_on_an_item_in_general_and_by_links_round_after_round(make, made_list, tmp_path):
    """His words of 2/12: «إمكانية رفع ملفات تاني في العام او لينك لفولدرات تانيه تكمل بيها الناقص ... و اليوزر يقولك كمل»."""
    _, lst = made_list
    key = next(i['key'] for i in lst['items'] if i['word'] == 'provide')
    pg = list_page(make, lst)
    pg.set_input_files(f'input[data-up="{key}"]', str(text_pdf(tmp_path / 'gmp.pdf', [['A made-up certificate for a test']])))
    pg.wait_for_selector('#l-msg.ok')
    files = pg.evaluate('window.__docs.get("inputs/s-test").files')
    assert files[key]['name'] == 'gmp.pdf' and 'وصل، وينتظر الفحص' in pg.inner_text(f'li[data-key="{key}"]')
    pg.set_input_files('input[data-general]', [str(text_pdf(tmp_path / 'part1.pdf', [['Made-up part one']])), str(text_pdf(tmp_path / 'part2.pdf', [['Made-up part two']]))])
    pg.wait_for_selector('#l-msg.ok:has-text("أرسل إلى Claude")')           # «كمل» is now a click on the page, not a word in the chat
    general = pg.evaluate('window.__docs.get("inputs/s-test").general')
    assert [g['name'] for g in general] == ['part1.pdf', 'part2.pdf'] and 'لم يقرأ Claude بعد: ٢' in pg.inner_text('#l-body .give')
    pg.fill('#l-link', 'https://example.com/folder')
    pg.click('button[data-addlink]')
    assert 'ليس رابط Google Drive' in pg.inner_text('#l-msg')
    for url in ('https://drive.google.com/drive/folders/MADEUP1', 'https://drive.google.com/drive/folders/MADEUP2'):
        pg.fill('#l-link', url)
        pg.click('button[data-addlink]')
        pg.wait_for_selector(f'#l-body .give li:has-text("{url[-7:]}")')
    pg.fill('#l-link', 'https://drive.google.com/drive/folders/MADEUP1')
    pg.click('button[data-addlink]')
    assert 'مضاف من قبل' in pg.inner_text('#l-msg')
    doc = pg.evaluate('window.__docs.get("inputs/s-test")')
    assert [x['url'][-7:] for x in doc['links']] == ['MADEUP1', 'MADEUP2'] and doc['files'][key]['name'] == 'gmp.pdf' and len(doc['general']) == 2
    pg.click('button[data-unlink="https://drive.google.com/drive/folders/MADEUP2"]')
    pg.wait_for_selector('#l-msg.ok:has-text("أُزيل الرابط")')
    assert [x['url'][-7:] for x in pg.evaluate('window.__docs.get("inputs/s-test").links')] == ['MADEUP1']
    pg.click(f'li[data-key="{key}"] button[data-unup]')
    pg.wait_for_selector(f'li[data-key="{key}"] .chip:has-text("لم يصل")')
    assert pg.evaluate('window.__docs.get("inputs/s-test").files')[key] is None


def test_what_claude_read_and_found_shows_on_the_list(make, made_list):
    _, lst = made_list
    prov = [i for i in lst['items'] if i['word'] == 'provide']
    inputs = {'general': [{'id': 'a' * 32, 'name': 'combined.pdf', 'size': 4096, 'at': '2026-12-02T09:00:00Z'},
                          {'id': 'b' * 32, 'name': 'late.pdf', 'size': 4096, 'at': '2026-12-02T10:00:00Z'}],
              'drive': 'https://drive.google.com/drive/folders/OLDONE', 'updated': '2026-12-02T09:00:00Z'}
    l2 = dict(lst, seen={'a' * 32: '2026-12-02T09:30:00Z', 'https://drive.google.com/drive/folders/OLDONE': '2026-12-02T09:30:00Z'},
              reads=[{'at': '2026-12-02T09:30:00Z', 'files': 2, 'found': 14}],
              status={prov[0]['key']: {'state': 'partial', 'why': 'ينقصه ختم الجهة.', 'sources': [{'name': 'combined.pdf', 'pages': '12–14'}]}})
    pg = make(width=1280, hash='#list')
    pg.evaluate('([s, l, i]) => { window.__seed("sheets/s-test", s); window.__seed("inputs/s-test", i); window.__seed("lists/s-test", l); }', [MADE_UP_SHEET, l2, inputs])
    pg.wait_for_selector('#l-body details.grp')
    give = pg.inner_text('#l-body .give')
    assert 'آخر قراءة' in give and 'ووجد مستندات ١٤' in give and 'لم يقرأ Claude بعد: ١' in give and 'OLDONE' in give   # the first page's folder kept
    assert pg.locator('#l-body .give li:has-text("late.pdf") .chip.wait').count() == 1 and pg.locator('#l-body .give li:has-text("combined.pdf") .chip.ready').count() == 1
    row = pg.inner_text(f'li[data-key="{prov[0]["key"]}"]')
    assert 'ناقص جزئيًا' in row and 'وُجد في' in row and 'combined.pdf' in row and '12–14' in row


# ------------------------------------------------------------------ his word on every item (2/12: «خلي كل المستندات فيها اوبشن ان اليوزر يعفيها
# او يرفعها او يقولك اعملها»), and the case read from the dosage form (a powder for an oral solution is exempt from a BE study)
def test_a_powder_for_an_oral_solution_is_exempt_from_the_equivalence_study(made_list):
    requirements, _ = made_list
    lst = requirements.make_list(dict(MADE_UP_SHEET, dosage_form='Powder for oral solution'))
    be = next(i for i in lst['items'] if i['ctd'] == '5.3.1.2')
    assert be['word'] == 'make' and 'مبرر الإعفاء' in be['title_ar'] and 'معفى' in be['note']
    tablets = requirements.make_list(MADE_UP_SHEET)                     # a tablet is not: the study report is to be given
    assert next(i for i in tablets['items'] if i['ctd'] == '5.3.1.2')['word'] == 'provide'
    assert requirements.route_of('Cream')['local_action'] and not requirements.route_of('Oral suspension')['aqueous_solution']


def test_his_word_on_an_item_comes_first(make, made_list):
    _, lst = made_list
    it = next(i for i in lst['items'] if i['word'] == 'provide' and i['level'] == 'R')
    pg = list_page(make, lst)
    pg.click(f'li[data-key="{it["key"]}"] button[data-choose=exempt]')
    pg.wait_for_selector(f'details[data-grp=exempt] li[data-key="{it["key"]}"]')          # moved to «غير مطلوب»
    row = pg.locator(f'li[data-key="{it["key"]}"]')
    assert 'بقرارك' in row.inner_text() and 'اقترح البرنامج: يلزم أن يُوفَّر' in row.inner_text()
    assert 'خطاب مبرر' in row.inner_text()                     # the rules require it: a justification takes its place in the dossier
    assert pg.evaluate('window.__docs.get("inputs/s-test").choices')[it['key']]['choice'] == 'exempt'
    pg.fill(f'input[data-reason="{it["key"]}"]', 'Not needed for a re-registration of this product.')
    pg.press(f'input[data-reason="{it["key"]}"]', 'Tab')
    pg.wait_for_selector('#l-msg:has-text("حُفظ سبب الإعفاء")')
    assert pg.evaluate('window.__docs.get("inputs/s-test").choices')[it['key']]['reason'].startswith('Not needed')
    pg.click(f'li[data-key="{it["key"]}"] button[data-choose=make]')
    pg.wait_for_selector(f'details[data-grp=make] li[data-key="{it["key"]}"]')
    pg.click(f'li[data-key="{it["key"]}"] button[data-choose=provide]')                  # the list's own word: his override removed
    pg.wait_for_selector(f'details[data-grp=provide] li[data-key="{it["key"]}"]')
    assert pg.evaluate('window.__docs.get("inputs/s-test").choices')[it['key']] is None
    assert 'بقرارك' not in pg.inner_text(f'li[data-key="{it["key"]}"]')


def test_he_corrects_or_adds_to_claudes_result_on_an_item(make, made_list):
    """His words of 2/12: «حتي بعد ما تقرا كل المستندات او اللينكات و تظهر نتيجة شغلك اليوزر يقدر يحط لينكات او ملفات يعدل في نتيجة شغلك للأفضل»."""
    _, lst = made_list
    it = [i for i in lst['items'] if i['word'] == 'provide'][0]
    k = it['key']
    pg = list_page(make, lst, {k: {'state': 'not_ready', 'why': 'منتهي الصلاحية.', 'at': '2026-12-02T09:00:00Z'}})
    row = f'li[data-key="{k}"]'
    assert 'غير جاهز' in pg.inner_text(row)
    pg.click(f'{row} details.fix > summary')
    pg.fill(f'{row} input[data-ilink-in]', 'https://drive.google.com/file/d/NEWCERT')
    pg.click(f'{row} button[data-ilink]')
    pg.wait_for_selector(f'{row} .chip:has-text("تعديل منك ينتظر الفحص")')
    assert pg.evaluate('window.__docs.get("inputs/s-test").item_links')[k][0]['url'].endswith('NEWCERT')
    pg.fill(f'{row} input[data-note]', 'The valid certificate is on its second page.')
    pg.press(f'{row} input[data-note]', 'Tab')
    pg.wait_for_selector('#l-msg:has-text("حُفظت ملاحظتك")')
    assert pg.evaluate('window.__docs.get("inputs/s-test").notes')[k]['text'].startswith('The valid')
    pg.click(f'{row} button[data-verdict=ready]')
    pg.wait_for_selector(f'{row} .chip:has-text("جاهز بقرارك")')
    assert 'جاهز' in pg.inner_text('.count.ready') and pg.evaluate('window.__docs.get("inputs/s-test").verdicts')[k]['state'] == 'ready'
    pg.click(f'{row} button[data-verdict=none]')
    pg.wait_for_selector(f'{row} .chip:has-text("تعديل منك ينتظر الفحص")')           # his link and note still wait for Claude
    pg.click(f'{row} button[data-verdict=recheck]')
    pg.wait_for_selector('#l-msg:has-text("سيعيد Claude فحص البند")')
    assert pg.evaluate('window.__docs.get("inputs/s-test").verdicts')[k]['state'] == 'recheck'
    pg.click(f'{row} button[data-unilink]')
    pg.wait_for_selector('#l-msg:has-text("أُزيل الرابط")')
    assert pg.evaluate('window.__docs.get("inputs/s-test").item_links')[k] is None


def test_his_word_is_written_alone_so_a_change_from_another_tab_stays(make, made_list):
    _, lst = made_list
    a, b, c = [i for i in lst['items'] if i['word'] == 'provide'][:3]
    pg = list_page(make, lst)
    pg.click(f'li[data-key="{a["key"]}"] button[data-choose=make]')
    pg.wait_for_selector(f'details[data-grp=make] li[data-key="{a["key"]}"]')
    pg.evaluate('(k) => { window.__docs.get("inputs/s-test").choices[k] = { choice: "exempt", at: "2026-12-02T10:00:00Z", reason: null }; }', b['key'])
    pg.click(f'li[data-key="{c["key"]}"] button[data-choose=make]')              # this page has not heard of the other tab's word yet
    pg.wait_for_selector(f'details[data-grp=make] li[data-key="{c["key"]}"]')
    ch = pg.evaluate('window.__docs.get("inputs/s-test").choices')
    assert (ch[a['key']]['choice'], ch[b['key']]['choice'], ch[c['key']]['choice']) == ('make', 'exempt', 'make')
    writes = pg.evaluate('window.__writes.filter((w) => w.path === "inputs/s-test")')
    assert [w['op'] for w in writes] == ['set', 'update'] and list(writes[1]['data']['choices']) == [c['key']]


def test_a_list_older_than_his_sheets_says_so(make, made_list):
    _, lst = made_list
    pg = list_page(make, lst)
    assert pg.locator('#l-body .stale').count() == 0
    pg.evaluate('(s) => window.__seed("sheets/s-test", s)', dict(MADE_UP_SHEET, updated='2026-12-02T10:00:00Z'))
    pg.wait_for_selector('#l-body .stale')
    text = pg.inner_text('#l-body .stale')
    assert 'عُدّلت ورقة المستحضر بعد إعداد القائمة' in text and 'أرسل إلى Claude» في أعلى الصفحة ليعيدها' in text and 'ما رفعته وما قررته' in text
    pg.evaluate('(c) => window.__seed("companies/c-test", c)', {'name': 'Example Pharma S.A.E.', 'updated': '2026-12-02T08:30:00Z'})
    pg.wait_for_selector('#l-body .stale:has-text("حُفظت ورقة الشركة ولم تدخل في هذه القائمة")')


# ------------------------------------------------------------------ a combined file read whole (his words of 2/12: «الصفحة لما رفعت الاخطار
# معرفتش تقرا اسماء الموردين»: the licence with the substances' makers sat in the middle of a combined scan, past the pages read)
PART = [{'name': 'Examplin', 'substances': [{'name': 'Examplinol', 'strength': '500 mg'}], 'events': [{'date': '2019-02-28', 'what': 'preliminary: source added'}]},
        {'substances': [{'name': 'Examplinol', 'maker': 'Example API Co.', 'maker_country': 'India'}], 'registration': 'toll',
         'events': [{'date': '2021-12-09', 'what': 'final registration licence'}]},
        {'events': [{'date': '2023-05-01', 'what': 'final: source renamed'}]}]
MERGED = {'name': 'Examplin', 'dosage_form': 'Powder for oral solution', 'registration': 'toll',
          'substances': [{'name': 'Examplinol', 'strength': '500 mg', 'maker': 'Example API Co.', 'maker_country': 'India'},
                         {'name': 'Examplinol', 'strength': '500 mg', 'maker': 'Second API Co.', 'maker_country': 'China'}],
          'remarks': ['أُضيف المصدر الثاني بموافقة مبدئية، ولم يرد في الإخطار النهائي ضمن المصادر المسموح بالإنتاج منها.'],
          'where': {'substances': {'file': 'combined.pdf', 'page': 7}}}


def test_a_combined_scan_is_read_whole_in_parts_and_put_together(make, tmp_path):
    pg = make()
    pg.evaluate('(a) => { window.__answers = a; }', PART + [MERGED])
    msg = read(pg, scanned_pages_pdf(tmp_path / 'combined.pdf', 12), answer=None)
    calls = sampled(pg)
    assert [len(c['images']) for c in calls] == [5, 5, 2, 0]                         # every page, five pictures a call, then the putting together
    assert all(f'this is part {i}' in calls[i - 1]['prompt'] for i in (1, 2, 3)) and '--- page 6: a scanned page, see image 1 ---' in calls[1]['prompt']
    assert 'Toll' in calls[0]['prompt'] and '«المورد»' in calls[0]['prompt'] and 'one entry for each substance and each of its manufacturers' in calls[0]['prompt']
    merge = calls[3]['prompt']
    assert 'THE PARTS' in merge and '=== PART 3 ===' in merge and 'Example API Co.' in merge and 'source renamed' in merge and 'latest date' in merge
    makers = [pg.input_value(f'#f-substances-{i}-maker') for i in (0, 1)]          # one row for each substance and each of its makers
    assert makers == ['Example API Co.', 'Second API Co.'] and pg.input_value('#f-substances-1-maker_country') == 'China'
    assert pg.is_checked('input[name=registration][value=toll]') and 'combined.pdf' in pg.inner_text('#row-substances')
    assert 'المسموح بالإنتاج' in pg.inner_text('#read-notes') and pg.is_visible('#read-notes')
    assert 'قرأ ١٢ صفحة في ٣ أجزاء' in msg and 'لم تُقرأ' not in msg
    fill_by_hand_rest(pg)
    pg.click('#save')
    pg.wait_for_selector('#save-msg.ok')
    assert saved(pg)[0]['reading_notes'] == MERGED['remarks']


def test_a_part_that_fails_is_said_and_the_rest_put_together(make, tmp_path):
    pg = make()
    pg.evaluate('(a) => { window.__answers = a; window.__failAt = 2; }', [PART[0], PART[2], MERGED])
    msg = read(pg, scanned_pages_pdf(tmp_path / 'combined.pdf', 12), answer=None)
    assert len(sampled(pg)) == 4 and 'THE PARTS' in sampled(pg)[3]['prompt'] and '=== PART 2 ===' in sampled(pg)[3]['prompt']
    assert 'لم تُقرأ: «combined.pdf» (ص ٦–١٠)' in msg and pg.input_value('#f-name') == 'Examplin'


def test_a_long_reading_can_be_stopped(make, tmp_path):
    pg = make()
    pg.evaluate('window.__hold = true')
    pg.set_input_files('#paper', str(scanned_pages_pdf(tmp_path / 'combined.pdf', 3)))
    pg.click('#read')
    pg.wait_for_selector('#read:has-text("إيقاف القراءة"):not([disabled])')
    pg.click('#read')
    pg.wait_for_selector('#read-msg.bad:has-text("أُلغيت القراءة")')
    assert pg.inner_text('#read') == 'اقرأ الورقة' and pg.input_value('#f-name') == ''


# ------------------------------------------------------------------ ٤ تقييم الملف (his words of 2/12: «حط نقطة مهمة في دا تقييم الملف بعد قرايته
# لبيان موقفه من مسار المتطلبات»): the reading register, the requirements path, the questions with his answer saved, what was written
ASSESS_PATH = {
    'sheet': 's-test', 'made_at': '2026-01-01T09:00:00Z', 'product': 'Examplin',
    'case': {'ar': ['نوع الطلب: تسجيل جديد (من الورقة).', 'نوع الترخيص: تصنيع لدى الغير (Toll) («a.pdf»، ص1).']},
    'apis': [{'name': 'Examplinol', 'class': 'typical', 'need': 'full', 'ar': 'مادة فعالة نمطية: يلزم ملفها الكامل (DMF) من كل مصنِّع.', 'asks': [],
              'makers': [{'name': 'Example API Co.', 'state': 'approved', 'option': 'FULL'}, {'name': 'Second API Co.', 'state': 'pending', 'option': 'FULL'}]},
             {'name': 'Magnesium oxide', 'class': 'atypical', 'need': 'shortened', 'ar': 'مادة فعالة غير نمطية: لا يلزم لها ملف DMF كامل.',
              'asks': ['3.2.S.3.1: البند S.3.1 اختياري.'], 'makers': [{'name': 'Example Minerals', 'state': 'approved', 'option': 'FULL'}]}],
    'equivalence': {'basis': 'aqueous_solution', 'ar': 'لا تُطلب دراسة تكافؤ حيوي: محلول مائي عند استعماله (GL.CAPP.024 §2.2).'},
    'branches': [{'id': 'source_added:examplinol|second', 'ar': 'إضافة مصدر: إن صدرت الموافقة النهائية يُضاف 18 بندًا.',
                  'notes': ['مهلة الموافقة النهائية حتى 1/1/2025، وقد انقضت']}],
    'differences': [{'ar': 'نوع الترخيص: في الورقة «تصنيع محلي»، وفي الأوراق «Toll».'}],
    'questions': [{'id': 'source_added:examplinol|second', 'ar': 'هل صدرت الموافقة النهائية على المصدر الثاني؟',
                   'choices': {'final': 'صدرت الموافقة النهائية', 'pending': 'لم تصدر بعد', 'dropped': 'عدلت الشركة عنه'}},
                  {'id': 'cep:examplinol|example', 'ar': 'هل لدى «Example API Co.» شهادة CEP؟', 'choices': {'yes': 'لديه CEP', 'no': 'لا، يُقدَّم ملف DMF'},
                   'effect': 'يتغير المطلوب في 5 بنود'}],
    'notes': []}
ASSESS_REG = {'sheet': 's-test', 'made_at': '2026-01-01T09:00:00Z', 'files': [
    {'file': 'a.pdf', 'pages': 3, 'read': 3, 'missing': [], 'how': 'pictures', 'pending': None, 'complete': True, 'docs': 2},
    {'file': 'b.pdf', 'pages': None, 'read': None, 'missing': [], 'how': 'text', 'pending': 'تُراجع صوره حين يُرفع', 'complete': False, 'docs': 4}]}
ASSESS_OUT = {'sheet': 's-test', 'made_at': '2026-01-01T09:00:00Z',
              'documents': [{'name': 'composition-certificate-approved.docx', 'ctd': '1.2.1', 'why': 'كُتبت شهادة التركيب؛ مسودة حتى توقَّع.'}],
              'numbers': [{'title': 'تقرير التحقق', 'file': 'v.pdf', 'pages': '1-2', 'injections': 6, 'missing': [],
                           'findings': [{'ar': '«ملاءمة النظام»: القيمة 500.12 مكتوبة مرتين، ولم تعطها الحقن الخام إلا مرة واحدة؛ نُسخت قيمة حقنة مكان أخرى.'}]}]}


def assess_page(make, width=1280, **docs):
    pg = make(width=width, hash='#assess')
    pg.evaluate('(d) => { for (const [p, v] of Object.entries(d)) window.__seed(p, v); }', {'sheets/s-test': MADE_UP_SHEET, **docs})
    return pg


def test_the_assessment_tab_shows_the_register_the_path_and_what_was_written(make):
    pg = assess_page(make, **{'paths/s-test': ASSESS_PATH, 'registers/s-test': ASSESS_REG, 'outputs/s-test': ASSESS_OUT})
    pg.wait_for_selector('#a-body [data-q]')
    text = pg.inner_text('#a-body')
    assert 'سجل القراءة: 1 من 2 ملفًا مقروءة كاملة' in text and 'ينتظر' in text and 'مقروء كاملًا' in text and 'تُراجع صوره' in text
    assert 'نمطية: ملف DMF كامل' in text and 'غير نمطية: بلا ملف DMF' in text and 'موافقته مبدئية' in text and 'S.3.1 اختياري' in text
    assert pg.locator('[data-be="aqueous_solution"]').count() == 1 and 'مهلة الموافقة النهائية' in text and 'Toll' in text
    assert 'composition-certificate-approved.docx' in text and 'يُرفع إلى الصفحة بموافقتك' in text
    assert 'نُسخت قيمة حقنة' in text and '1 ملاحظة' in text
    assert pg.locator('#a-body [data-q]').count() == 2 and pg.locator('#a-body .chip.wait:has-text("ينتظر إجابتك")').count() == 2
    assert pg.evaluate('document.documentElement.scrollWidth <= window.innerWidth')


def test_his_answer_is_saved_alone_and_the_page_asks_for_a_new_run(make):
    pg = assess_page(make, width=390, **{'paths/s-test': ASSESS_PATH})
    pg.click('[data-q="source_added:examplinol|second"] button[data-answer=final]')
    pg.wait_for_selector('[data-q="source_added:examplinol|second"] .chip.ready:has-text("صدرت الموافقة النهائية")')
    assert pg.evaluate('window.__docs.get("inputs/s-test").answers["source_added:examplinol|second"].choice') == 'final'
    assert 'حُفظت إجابتك' in pg.inner_text('#a-msg') and pg.locator('#a-body .stale').count() == 1
    pg.click('[data-q="cep:examplinol|example"] button[data-answer=no]')
    pg.wait_for_selector('[data-q="cep:examplinol|example"] .chip.ready')
    writes = pg.evaluate('window.__writes.filter((w) => w.path === "inputs/s-test")')
    assert [w['op'] for w in writes] == ['set', 'update'] and list(writes[1]['data']['answers']) == ['cep:examplinol|example']
    assert pg.locator('[data-q="source_added:examplinol|second"] button[data-answer=final][aria-pressed=true]').count() == 1
    assert pg.evaluate('document.documentElement.scrollWidth <= window.innerWidth')


def test_before_claude_has_read_the_tab_says_what_to_do(make):
    pg = assess_page(make)
    pg.wait_for_selector('#a-body p.muted:has-text("لم يقرأ Claude أوراق هذا الملف بعد")')
    assert 'كمل' in pg.inner_text('#a-body')


ASSESS_VARIATIONS = {'class': 'PAC-B', 'class_ar': 'PAC-B: تغيير أثره بسيط', 'submission_type': 'var-pac-b', 'mode': 'grouping', 'notes': [],
                     'changes': [{'id': 'site_transfer:delta', 'kind': 'site_transfer', 'what': 'نقل التصنيع إلى «Delta Example Labs»', 'stage': 'inferred',
                                  'deadline': None, 'overdue': False, 'class': 'PAC-B', 'notes': ['افتُرض أن التصنيع ينتقل كله حتى تجيب.'],
                                  'items': [{'id': 'H-42', 'pac': 'PAC-B', 'request': 'Replacement or addition of a manufacturing site (made-up wording)',
                                             'asks': [{'text': 'x', 'place': ['P-07']}, {'text': 'y', 'place': []}], 'conditions': ['a', 'b', 'c']}]}]}


def test_a_variation_request_is_offered_in_the_sheet_and_its_path_and_class_are_shown(make, made_list):
    requirements, _ = made_list
    pg = make()
    fill_by_hand(pg)
    pg.check('input[name=submission][value=variation]')
    pg.fill('#f-variations', 'H-42 H-45')
    pg.click('#save')
    pg.wait_for_selector('#save-msg.ok')
    [s] = saved(pg)
    assert s['submission'] == 'variation' and s['variations'] == 'H-42 H-45'
    pg = assess_page(make, width=390, **{'paths/s-test': dict(ASSESS_PATH, variations=ASSESS_VARIATIONS)})
    pg.wait_for_selector('#a-body [data-var="site_transfer:delta"]')
    text = pg.inner_text('#a-body')
    assert 'مسار التغييرات: PAC-B: تغيير أثره بسيط (نوع التقديم var-pac-b)' in text and 'H-42 (PAC-B)' in text
    assert 'عدد ما يطلبه: 2، وعدد شروطه: 3' in text and 'لم تُقرأ له موافقة' in text and 'ينتقل كله' in text
    assert pg.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    lst = requirements.make_list(dict(MADE_UP_SHEET, submission='variation'), variation={
        'items': requirements.items_of(MADE_UP_SHEET)[0][:3], 'meta': {'id': 'eda.ctd.nta065.v5'}, 'authority': 'الهيئة', 'notes': [],
        'case': {'class': 'PAC-B', 'class_ar': 'PAC-B: تغيير أثره بسيط', 'submission_type': 'var-pac-b', 'mode': 'single',
                 'changes': [{'id': 'sheet', 'kind': None, 'what': 'x', 'stage': 'sheet', 'items': ['H-42']}]}})
    pg = list_page(make, lst)
    assert 'تغيير على مستحضر مسجّل' in pg.inner_text('#l-body')
    assert 'فئة التغيير: PAC-B: تغيير أثره بسيط؛ نوع التقديم في eCTD: var-pac-b؛ البنود: H-42.' in pg.inner_text('[data-var-class="PAC-B"]')


def test_the_authoritys_letters_after_submission_are_shown_point_by_point(make):
    out = dict(ASSESS_OUT, letters=[{'ref': 'Q-1', 'date': '2026-11-01', 'due': '2026-12-31', 'days_left': 29, 'overdue': False, 'open': 1,
                                     'draft': 'reply-q-1.docx', 'points': [
                                         {'no': 1, 'text': 'تُقدَّم المواصفات المعتمدة.', 'ctd': '3.2.P.5.1', 'state': 'open', 'items': ['3.2.P.5.1 المواصفات']},
                                         {'no': 2, 'text': 'نقطة أُجيب عنها.', 'ctd': None, 'state': 'answered', 'items': []}]}])
    pg = assess_page(make, width=390, **{'paths/s-test': ASSESS_PATH, 'outputs/s-test': out})
    pg.wait_for_selector('#a-body [data-letter="Q-1"]')
    text = pg.inner_text('#a-body')
    assert 'خطابات الهيئة بعد التقديم (النقاط المفتوحة: 1)' in text and 'يلزم الرد حتى 2026-12-31؛ الأيام الباقية: 29' in text
    assert 'مسودة الرد: reply-q-1.docx' in text and 'النقطة 1: تُقدَّم المواصفات المعتمدة. ← 3.2.P.5.1 المواصفات' in text
    assert pg.locator('[data-letter="Q-1"] li[data-state=answered]').count() == 1 and 'لم يذكر الخطاب قسمًا' in text
    assert pg.evaluate('document.documentElement.scrollWidth <= window.innerWidth')


def test_the_work_goes_to_claude_from_the_page_and_says_it_is_working_till_the_results_come(make, made_list):
    _, lst = made_list
    pg = list_page(make, lst)
    pg.wait_for_selector('[data-ask="go"]:not([disabled])')
    pg.click('[data-ask="go"]')
    pg.wait_for_selector('[data-working]')
    [sent] = pg.evaluate('window.__sent')
    assert sent['text'] == 'أكمل العمل — الملف «Examplin» (s-test).' and sent['anchor']['path'] == 'body > go'
    assert pg.evaluate('window.__docs.get("inputs/s-test").asked.what') == 'go'
    assert 'أُرسل إلى Claude: يقرأ الجديد' in pg.inner_text('#l-msg') and 'ويعمل الآن' in pg.inner_text('[data-working]')
    later = dict(lst, made_at='2999-01-01T00:00:00Z')                        # Claude's results written after the click: no longer working
    pg.evaluate('(l) => window.__seed("lists/s-test", l)', later)
    pg.wait_for_selector('[data-ask="go"]')
    pg.wait_for_function('() => !document.querySelector("[data-working]")')
    assert 'اضغط «أرسل إلى Claude»' in pg.inner_text('#l-body')            # the messages point at the button, not the chat


def test_a_new_sheet_asks_claude_for_its_list_and_the_chat_is_said_where_sending_is_not_possible(make):
    pg = make(width=390, hash='#list')
    pg.evaluate('(s) => window.__seed("sheets/s-test", s)', MADE_UP_SHEET)
    pg.wait_for_selector('[data-ask="list"]:not([disabled])')
    assert 'اطلب منه إعدادها' in pg.inner_text('#l-body')
    pg.evaluate('window.__sendFail = "consent_required"')
    pg.click('[data-ask="list"]')
    pg.wait_for_selector('#l-msg.bad')
    assert 'تسمح للصفحة بأن تعلّق باسمك' in pg.inner_text('#l-msg') and not pg.evaluate('window.__sent.length')
    pg.click('[data-ask="list"]')
    pg.wait_for_function('() => window.__sent.length === 1')
    assert pg.evaluate('window.__sent[0].text') == 'أعدَّ قائمة المتطلبات — الملف «Examplin» (s-test).'
    assert pg.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    none = make(width=1280, hash='#list')                                    # no Claude session watching: the button waits, the chat is said
    none.evaluate('window.__canSend = "no_session"')
    none.evaluate('(s) => window.__seed("sheets/s-test", s)', MADE_UP_SHEET)
    none.wait_for_selector('[data-ask="list"][disabled]')
    assert 'لا تتصل الآن جلسة Claude بهذه الصفحة' in none.inner_text('#l-body')
    off = make(width=1280, hash='#list', no_comments=True)                 # no comments in this view: no button, the chat as before
    off.evaluate('(s) => window.__seed("sheets/s-test", s)', MADE_UP_SHEET)
    off.wait_for_selector('#l-body p.muted:has-text("لم يُعدّ Claude")')
    assert not off.locator('[data-ask]').count() and 'قل له في المحادثة: «أعدّ قائمة المتطلبات»' in off.inner_text('#l-body')
