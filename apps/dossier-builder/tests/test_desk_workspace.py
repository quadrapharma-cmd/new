"""The desk page as the owner's workspace (desk/index.html, with the stand-in for claude.ai's runtime of test_desk_page.py):
where the work is and the time left; a question answered with one tap (his choice kept in the dossier and sent to its own
session, joining its running turn); every item still missing under the party that issues it, with the one count, each
party's letter and an upload on each line that reaches the session; a fault of the program apart from his needs; what he
says of the case when he starts it, and the Drive link taken out of whatever was pasted with it; a phone's width.
Made-up dossiers."""
import datetime
import json

import pytest

from test_desk_page import browser, calls, messages, page, seed  # noqa: F401  (the fixtures and helpers of the desk page's tests)

pytest.importorskip('playwright.sync_api')


def ago(minutes):
    t = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=minutes)
    return t.strftime('%Y-%m-%dT%H:%M:%SZ')


def workspace():
    return {
        'name': 'ملف للتجربة', 'status': 'running', 'session': 'session_0WorkerTest1', 'created': ago(30), 'updated': ago(1),
        'source': {'drive': None, 'uploads': []},
        'stages': {'read': 'done', 'repeats': 'done', 'ocr': 'done', 'split': 'done', 'assemble': 'done', 'checks': 'done',
                   'decide': 'running'},
        'progress': {'times': {'read': {'start': ago(30), 'end': ago(26)}, 'decide': {'start': ago(3)}}, 'eta_min': 25,
                     'total_min': None},
        'questions': [{'id': 'q1a2b3c4d', 'item': 'مدة الصلاحية', 'value': '36 شهرًا',
                       'why': 'الترخيص ونموذج التسجيل يذكران 36 شهرًا، والنشرة المعتمدة سنتين.',
                       'options': [{'value': '36 شهرًا', 'where': 'الترخيص ص 36'}, {'value': 'سنتان', 'where': 'النشرة ص 41'}],
                       'state': 'open', 'answer': None, 'note': None}],
        'todo': {'points': {'required': 80, 'closed': 18, 'open': 62}, 'parties': [
            {'key': 'company', 'kind': 'company', 'name': 'شركتك', 'letter': None, 'items': [
                {'id': 'M1-02', 'ctd': '1.1.2', 'title': 'توكيل ممثل الشركة', 'state': 'missing', 'note': 'تصدره الشركة على ورقها.'},
                {'id': 'M1-31', 'ctd': '1.5.1', 'title': 'شهادة التركيب', 'state': 'draft',
                 'note': 'كتبه البرنامج: اطبعه ووقّعه واختمه، ثم ارفع نسخته الموقّعة.'}]},
            {'key': 'api:example api co.', 'kind': 'api', 'name': 'Example API Co. — Exampline', 'letter': 'c' * 32, 'items': [
                {'id': 'S-01@exampline', 'ctd': '3.2.S.1', 'title': 'المعلومات العامة', 'state': 'missing', 'note': ''}]}]},
        'errors': [{'stage': 'ectd', 'text': 'تعذّر إعداد مراجعة المقيّم وقائمة النواقص حسب الجهة وخطابات الطلب: ValueError: …',
                    'at': None}],
        'needs': ['رقم التتبع الذي تعطيه الهيئة: يُكتب في التسلسل حين يصل.'],
    }


def opened(pg, data=None):
    pg.open()
    seed(pg, 'dossiers/d-1', data or workspace())
    pg.locator('.card').first.wait_for()
    return pg


def link_calls(pg):
    return [x for x in calls(pg) if x['server'] == 'Claude Code Remote']


def doc(pg, path='dossiers/d-1'):
    return pg.evaluate('(p) => window.__docs.get(p)', path)


def test_the_work_shows_where_it_is_and_what_is_left(page):
    opened(page)
    card = page.locator('.card').first
    assert 'أسئلة لك: ١' in card.inner_text() and 'بنود ناقصة: ٦٢' in card.inner_text()        # on the list already
    card.click()
    pr = page.locator('#progress')
    pr.wait_for()
    t = pr.inner_text()
    assert 'المرحلة ٧ من ١١: قرارات Claude، بدأت منذ ٣ دقائق' in t and 'الباقي تقديرًا نحو ٢٥ دقيقة' in t
    assert '٥٥٪' in t and 'استغرقت ٤ دقائق' in t                                                # 6 of 11 stages; the reading's time
    assert page.locator('#progress [role=progressbar]').get_attribute('aria-valuenow') == '55'


def test_a_question_is_answered_with_one_tap(page):
    opened(page).locator('.card').first.click()
    q = page.locator('[data-q="q1a2b3c4d"]')
    q.wait_for()
    assert 'الترخيص ص 36' in q.inner_text() and 'ما أخذه البرنامج' in q.inner_text()
    q.locator('.opt', has_text='سنتان').click()
    page.wait_for_function("window.__calls.some((c) => c.server === 'Claude Code Remote')")
    c = link_calls(page)[0]
    assert c['tool'] == 'send_message' and c['input']['session_id'] == 'session_0WorkerTest1' and c['input']['priority'] == 'next'
    assert c['input']['message'].startswith('[مكتب eBOX] رد\nالمعرّف: d-1\nالسؤال: q1a2b3c4d — مدة الصلاحية\n')
    assert c['input']['message'].endswith('\nاختيار المالك: سنتان')
    assert doc(page)['answers']['q1a2b3c4d']['value'] == 'سنتان'
    page.wait_for_function("document.querySelector('[data-q=\"q1a2b3c4d\"]').innerText.includes('يطبّقه Claude')")
    q = page.locator('[data-q="q1a2b3c4d"]')
    assert q.locator('.opt[aria-pressed="true"]').inner_text().startswith('سنتان')
    page.fill('[data-q="q1a2b3c4d"] input[type=text]', '30 شهرًا')                               # a value of his own
    page.click('[data-q="q1a2b3c4d"] button.btn.sm')
    page.wait_for_function("window.__calls.filter((c) => c.server === 'Claude Code Remote').length === 2")
    assert link_calls(page)[1]['input']['message'].endswith('\nاختيار المالك: 30 شهرًا')
    assert [m['text'] for m in messages(page)] == ['اخترت لـ«مدة الصلاحية»: سنتان', 'اخترت لـ«مدة الصلاحية»: 30 شهرًا']


def test_an_applied_answer_is_said_and_closed(page):
    d = workspace()
    d['questions'][0].update(state='applied', answer='سنتان', note='غُيّرت الصلاحية في النشرة والملخص.')
    opened(page, d).locator('.card').first.click()
    q = page.locator('[data-q="q1a2b3c4d"]')
    q.wait_for()
    assert 'طُبِّق: «سنتان» — غُيّرت الصلاحية في النشرة والملخص.' in q.inner_text()
    assert q.locator('input').count() == 0 and q.locator('.opt[disabled]').count() == 2
    assert 'أسئلتك وقراراتك' in page.locator('#questions h2').inner_text()


def test_the_missing_items_by_party_with_their_uploads(page):
    opened(page).locator('.card').first.click()
    todo = page.locator('#todo')
    todo.wait_for()
    assert 'جاهز ١٨ من ٨٠ بندًا مطلوبًا' in todo.inner_text()
    assert page.locator('#todo details.party').count() == 2
    letter = page.locator('[data-party="api:example api co."] a', has_text='خطاب الطلب')
    assert letter.get_attribute('href') == '/_blob/' + 'c' * 32
    row = page.locator('[data-item="M1-02"]')
    assert 'ناقص' in row.inner_text() and '1.1.2 — توكيل ممثل الشركة' in row.inner_text()
    row.locator('input[type=file]').set_input_files(files=[{'name': 'notes.txt', 'mimeType': 'text/plain', 'buffer': b'x'}])
    assert 'ارفع PDF أو صورة' in page.locator('[data-item="M1-02"] .msg-line').inner_text()        # refused, nothing sent
    assert link_calls(page) == []
    pdf = b'%PDF-1.4\n%made-up\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n'
    page.locator('[data-item="M1-02"] input[type=file]').set_input_files(files=[{'name': 'poa.pdf', 'mimeType': 'application/pdf', 'buffer': pdf}])
    page.wait_for_function("window.__calls.some((c) => c.server === 'Claude Code Remote')")
    c = link_calls(page)[0]
    assert c['input']['priority'] == 'next' and c['input']['session_id'] == 'session_0WorkerTest1'
    assert c['input']['message'].startswith('[مكتب eBOX] مستند\nالمعرّف: d-1\nالبند: M1-02 — 1.1.2 — توكيل ممثل الشركة\nالجهة: شركتك\nالملف: poa.pdf (')
    up = doc(page)['item_uploads']
    assert len(up) == 1 and up[0]['item'] == 'M1-02' and up[0]['party'] == 'company' and up[0]['asset'] == 'f' * 32
    page.wait_for_function("document.querySelector('[data-item=\"M1-02\"]').innerText.includes('رفعته — يضعه Claude')")
    draft = page.locator('[data-item="M1-31"]')
    assert 'مسودة تنتظر توقيعك' in draft.inner_text() and draft.locator('button', has_text='ارفع الموقّعة').count() == 1
    draft.locator('input[type=file]').set_input_files(files=[{'name': 'signed.pdf', 'mimeType': 'application/pdf', 'buffer': pdf}])
    page.wait_for_function("window.__calls.filter((c) => c.server === 'Claude Code Remote').length === 2")
    assert link_calls(page)[1]['input']['message'].endswith('\nنسخة موقّعة من مسودة كتبها البرنامج.')


def test_a_fault_of_the_program_is_apart_from_his_needs(page):
    opened(page).locator('.card').first.click()
    e = page.locator('#errors')
    e.wait_for()
    assert 'أعطال في البرنامج' in e.inner_text() and '«تسلسل eCTD والتحقق منه»: تعذّر إعداد مراجعة المقيّم' in e.inner_text()
    assert 'لا في ملفك' in e.inner_text()
    assert page.locator('#needs h2').inner_text().strip() == 'ملاحظات أخرى تحتاج إليك'
    assert 'تعذّر' not in page.locator('#needs').inner_text()


def test_an_older_dossier_shows_as_before(page):
    # a dossier written before the workspace (no progress, questions, todo or errors): its stages and needs, nothing broken
    d = {'name': 'ملف قديم', 'status': 'needs', 'session': 'session_0WorkerTest1', 'created': ago(600), 'updated': ago(500),
         'source': {'drive': None, 'uploads': []}, 'stages': {s: 'done' for s in ('read', 'repeats', 'ocr', 'split', 'assemble', 'checks',
                                                                                    'decide', 'fix', 'build', 'ectd', 'report')},
         'needs': ['تأكيد المتقدم: «Example Pharma Ltd.» — من الترخيص']}
    opened(page, d).locator('.card').first.click()
    page.locator('#progress').wait_for()
    assert 'تمّت المراحل كلها' in page.locator('#progress').inner_text()
    assert page.locator('#questions').count() == 0 and page.locator('#todo').count() == 0 and page.locator('#errors').count() == 0
    assert page.locator('#needs h2').inner_text().strip() == 'ما يحتاج إليك'


def test_the_case_said_at_the_start_and_the_drive_link_out_of_the_pasted_text(page):
    page.open()
    seed(page, 'config/desk', {'trigger_id': 'trig_0DeskTest1'})
    page.click('nav.tabs button[data-tab="new"]')
    page.fill('#nf-name', 'ملف للتجربة')
    page.fill('#nf-drive', 'المجلد: https://drive.google.com/drive/folders/abc123 ملفات إضافية (اختياري)')
    page.select_option('#nf-sub', 'renewal')
    page.select_option('#nf-class', 'vaccine')
    page.fill('#nf-maker', 'Example Bio Co.')
    page.click('#nf-go')
    page.wait_for_function("window.__calls.some((c) => c.server === 'Claude Code Remote')")
    d = page.evaluate("[...window.__docs.entries()].find(([p]) => p.startsWith('dossiers/'))[1]")
    assert d['source']['drive'] == 'https://drive.google.com/drive/folders/abc123'
    assert d['intake'] == {'submission': 'renewal', 'product_class': 'vaccine', 'manufacturer': 'Example Bio Co.'}
    text = link_calls(page)[0]['input']['text']
    assert 'قال المالك عن الملف (intake في سجل الملف): نوع التقديم: إعادة تسجيل، نوع المستحضر: لقاح، المصنّع الحالي: Example Bio Co.' in text
    page.click('nav.tabs button[data-tab="new"]')
    page.fill('#nf-drive', 'نص بلا رابط')
    page.click('#nf-go')
    assert 'ليس رابطًا من Google Drive' in page.locator('#nf-msg').inner_text()


def test_the_workspace_fits_a_phone(page):
    opened(page).locator('.card').first.click()
    page.locator('#todo').wait_for()
    for sel in ('#progress', '#questions', '#todo', '#errors'):
        assert page.locator(sel).is_visible(), sel
    assert page.evaluate('document.documentElement.scrollWidth') <= 391                         # no sideways scroll at 390 px
    json.dumps(doc(page))
