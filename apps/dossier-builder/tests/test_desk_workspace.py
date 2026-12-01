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
    assert c['input']['message'].startswith('[مكتب eBOX] رد\nالمعرّف: d-1\nالطلب: m-')            # its own id, for its state
    assert '\nالسؤال: q1a2b3c4d — مدة الصلاحية\n' in c['input']['message']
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
    assert c['input']['message'].startswith('[مكتب eBOX] مستند\nالمعرّف: d-1\nالطلب: m-')
    assert '\nالبند: M1-02 — 1.1.2 — توكيل ممثل الشركة\nالجهة: شركتك\nالملف: poa.pdf (' in c['input']['message']
    up = doc(page)['item_uploads']
    assert len(up) == 1 and up[0]['item'] == 'M1-02' and up[0]['party'] == 'company' and up[0]['asset'] == 'f' * 32
    page.wait_for_function("document.querySelector('[data-item=\"M1-02\"]').innerText.includes('رفعته — يجهّزه Claude')")
    draft = page.locator('[data-item="M1-31"]')
    assert 'مسودة تنتظر توقيعك' in draft.inner_text() and draft.locator('button', has_text='ارفع الموقّعة').count() == 1
    draft.locator('input[type=file]').set_input_files(files=[{'name': 'signed.pdf', 'mimeType': 'application/pdf', 'buffer': pdf}])
    page.wait_for_function("window.__calls.filter((c) => c.server === 'Claude Code Remote').length === 2")
    assert link_calls(page)[1]['input']['message'].endswith('\nنسخة موقّعة من مسودة كتبها البرنامج.')


def test_a_choice_of_his_is_a_question_not_a_document_and_the_list_in_its_parts(page):
    # his words of 29/11 on the desk's logic: a choice that is his (the S-part option of a maker) is asked with one tap, not
    # counted as a document to bring; the missing list says first what his company gives, then each other party's, with its letter
    d = workspace()
    d['questions'].append({'id': 'qfeedbeef', 'item': 'ما طريقة تقديم بيانات المادة الفعالة لهذا المصنّع؟', 'value': '',
                           'why': 'يكتب Claude «بيان طريقة تقديم المادة الفعالة» (3.2.S (front)) باختيارك.',
                           'options': [{'value': 'Option 2: CEP', 'where': ''}, {'value': 'Option 3: APIMF / DMF', 'where': ''}],
                           'state': 'open', 'answer': None, 'note': None})
    d['todo']['parties'][0]['items'].append({'id': 'S-15@exampline', 'ctd': '3.2.S (front)', 'title': 'بيان طريقة تقديم المادة الفعالة',
                                             'state': 'decide', 'q': 'qfeedbeef',
                                             'note': 'قرار منك لا مستند: ما طريقة تقديم بيانات المادة الفعالة لهذا المصنّع؟'})
    card = opened(page, d).locator('.card').first
    assert 'بنود ناقصة: ٦١' in card.inner_text() and 'أسئلة لك: ٢' in card.inner_text()           # a decision is no missing document
    card.click()
    row = page.locator('[data-item="S-15@exampline"]')
    row.wait_for()
    assert row.locator('.chip.decide').inner_text() == 'قرار منك'
    assert row.locator('button', has_text='اختر').count() == 1 and row.locator('button', has_text='ارفع').count() == 0
    chips = page.locator('[data-party="company"] summary .chip').all_inner_texts()
    assert chips == ['قرار منك ١', 'ناقص ٢'], chips
    heads = page.locator('#todo .part-h').all_inner_texts()
    assert heads == ['من شركتك', 'من جهات أخرى — لكل جهة خطاب طلب واحد تُرسله إليها']
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    row.locator('button', has_text='اختر').click()                                   # one tap: his own question, under his finger
    page.wait_for_function('''() => { const q = document.querySelector('[data-q="qfeedbeef"]'), r = q.getBoundingClientRect();
      return r.top >= 0 && r.bottom <= innerHeight && q.contains(document.activeElement); }''')
    assert page.evaluate('document.activeElement.innerText') == 'Option 2: CEP'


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


def test_a_supplied_document_said_on_its_line_refused_or_placed(page):
    d = workspace()
    company = d['todo']['parties'][0]
    company['items'][0].update(state='refused', at=ago(5), note='لم يدخل الملف: الملف محمي بكلمة مرور، ولا يرفع الحماية إلا مُصدره — ارفع نسخة أصلح.')
    company['items'].append({'id': 'M1-09', 'ctd': '1.3.1', 'title': 'النشرة الداخلية', 'state': 'arrived', 'at': ago(4),
                             'note': 'تحقق Claude: نشرة المستحضر المعتمدة بتاريخ 01/03/2026', 'done': ['قُرئت 2 صفحة بالتعرف الضوئي فصارت قابلة للبحث']})
    d['item_uploads'] = [{'asset': 'a' * 32, 'name': 'poa-old.pdf', 'item': 'M1-02', 'party': 'company', 'at': ago(9)}]
    opened(page, d).locator('.card').first.click()
    row = page.locator('[data-item="M1-02"]')
    row.wait_for()
    assert 'لم يدخل الملف' in row.inner_text() and 'كلمة مرور' in row.inner_text()      # the older upload is not «on its way»
    assert row.locator('button', has_text='ارفع غيره').count() == 1
    ok = page.locator('[data-item="M1-09"]')
    assert 'جُهّز ووُضع في الملف' in ok.inner_text() and 'تحقق Claude' in ok.inner_text() and 'التعرف الضوئي' in ok.inner_text()
    assert ok.locator('button').count() == 0                                             # nothing to upload for it now


def test_several_documents_or_a_drive_folder_for_the_missing_items(page):
    opened(page).locator('.card').first.click()
    page.locator('#bulk').wait_for()
    page.evaluate("window.__drive = { fold1: { files: [{ id: 'gmp1', title: 'GMP.pdf', mimeType: 'application/pdf', fileSize: '900' }] } }")
    pdf = b'%PDF-1.4\n%made-up\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n'
    page.locator('#bulk input[type=file]').set_input_files(files=[{'name': 'cpp.pdf', 'mimeType': 'application/pdf', 'buffer': pdf},
                                                                   {'name': 'coa.pdf', 'mimeType': 'application/pdf', 'buffer': pdf}])
    page.fill('#bulk input[type=url]', 'هذا المجلد https://drive.google.com/drive/folders/fold1?usp=sharing')
    page.click('#bulk button')
    page.wait_for_function("window.__calls.some((c) => c.server === 'Claude Code Remote')")
    c = link_calls(page)[0]
    assert c['input']['priority'] == 'next' and c['input']['message'].startswith('[مكتب eBOX] مستندات\nالمعرّف: d-1\n')
    assert 'cpp.pdf (' in c['input']['message'] and 'مجلد Drive: ' in c['input']['message'] and '— 1 ملفًا' in c['input']['message']
    b = doc(page)['bulk_uploads'][0]
    assert [f['name'] for f in b['files']] == ['cpp.pdf', 'coa.pdf'] and b['drive']['kind'] == 'folder' and b['drive']['files'][0]['id'] == 'gmp1'


def test_the_new_dossier_takes_one_file_or_a_folder(page):
    page.open()
    seed(page, 'config/desk', {'trigger_id': 'trig_0DeskTest1'})
    page.click('nav.tabs button[data-tab="new"]')
    assert page.is_checked('#nf-kind-folder')
    page.fill('#nf-name', 'ملف للتجربة')
    page.fill('#nf-drive', 'https://drive.google.com/file/d/1AbCdEfGhIjKlMnOp/view?usp=sharing')
    assert page.is_checked('#nf-kind-file') and 'الملف المجمّع وحده' in page.inner_text('#nf-drive-hint')   # the link says it
    page.click('#nf-go')
    page.wait_for_function("window.__calls.some((c) => c.server === 'Claude Code Remote')")
    d = page.evaluate("[...window.__docs.entries()].find(([p]) => p.startsWith('dossiers/'))[1]")
    assert d['source']['drive_files'] == [{'id': '1AbCdEfGhIjKlMnOp', 'name': '', 'size': None, 'path': None}]
    assert 'ملف Drive واحد (source.drive_files، يُعرف اسمه عند تنزيله): 1AbCdEfGhIjKlMnOp' in link_calls(page)[0]['input']['text']
    assert not [x for x in calls(page) if x['server'] == 'Google Drive']                          # one file: nothing to list


def test_every_result_in_its_section_and_what_the_dossier_holds(page):
    d = workspace()
    d['results'] = [{'title': 'تقرير الملف (CTD)', 'note': 'PDF', 'asset': 'a' * 32, 'group': 'reports'},
                    {'title': 'تسلسل eCTD 3.2.2', 'note': 'كما تستلمه الهيئة', 'asset': 'b' * 32, 'group': 'outputs'},
                    {'title': 'ملف CTD للتقديم (ctd.zip)', 'note': 'أكبر من 20 ميجابايت: في جلسة العمل', 'group': 'outputs'},
                    {'title': 'شهادة التركيب (M1-31) — PDF', 'note': 'جاهز للتوقيع', 'asset': 'c' * 32, 'group': 'written'},
                    {'title': 'SmPC (English) — Word', 'note': 'كتبها البرنامج', 'asset': 'd' * 32, 'group': 'pi'},
                    {'title': 'قديم بلا قسم', 'note': '', 'url': 'https://drive.google.com/x'}]
    d['contents'] = {'count': 3, 'modules': [
        {'module': '1', 'docs': [{'node': '', 'title': 'Cover letter for sequence 0000', 'origin': 'made'}]},
        {'module': '3', 'docs': [{'node': '3.2.P.1', 'title': 'Description and composition', 'pages': 4, 'origin': 'received',
                                  'corrected': '1.25 mcg -> 1.25 mg'},
                                 {'node': '3.2.S.2.1', 'title': 'GMP certificate', 'pages': 2, 'origin': 'supplied'}]}]}
    opened(page, d).locator('.card').first.click()
    r = page.locator('#results')
    r.wait_for()
    assert [g.get_attribute('data-group') for g in r.locator('.res-group').all()] == ['reports', 'outputs', 'written', 'pi', 'other']
    assert r.locator('[data-group=outputs] li').count() == 2 and r.locator('[data-group=outputs] a').count() == 1   # the big one says where it is
    c = page.locator('#contents')
    assert 'محتوى الملف (٣ مستندًا)' in c.inner_text()
    c.locator('[data-module="3"] summary').click()
    m3 = c.locator('[data-module="3"]').inner_text()
    assert '3.2.P.1 — Description and composition' in m3 and 'صحّحه البرنامج: 1.25 mcg -> 1.25 mg' in m3 and 'رفعته' in m3 and 'من ملفك' in m3


def test_the_submission_package_first_and_saved_whole(page):
    """His words of 29/11: «حزمة التقديم الأول، بعدها اللي ناقص، والباقي مطوي». The package comes before the questions and the
    missing list; «الآن» says whether the dossier is ready to submit; «تنزيل» fetches the parts (PDFs carrying them — desk/worker.py
    `pdf_part`), checks each part's SHA-256 and saves the zip whole; a part that is not what was recorded is said and nothing is
    saved. The results: the reports open, the rest folded. Made-up bytes."""
    import base64
    import hashlib
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location('desk_worker', Path(__file__).resolve().parents[1] / 'desk' / 'worker.py')
    wmod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wmod)
    raw = bytes((i * 7 + 3) % 256 for i in range(50000))
    blobs, parts = {}, []
    for n, (a, b) in enumerate(((0, 30000), (30000, 50000))):
        pdf, at = wmod.pdf_part(raw[a:b], f'ctd.zip.part{n + 1:02d}', f'eBOX - ctd.zip - part {n + 1} of 2')
        aid = 'a' * 31 + str(n)
        blobs[aid] = base64.b64encode(pdf).decode()
        parts.append({'asset': aid, 'offset': at, 'length': b - a, 'sha256': hashlib.sha256(raw[a:b]).hexdigest()})
    pdf, at = wmod.pdf_part(b'tampered' * 100, 'zip.part01', 'eBOX - 0000.zip - part 1 of 1')
    blobs['b' * 32] = base64.b64encode(pdf).decode()
    d = workspace()
    d['status'] = 'needs'
    d['summary'] = {'review_verdict': 'not_ready', 'review_critical': 3}
    d['package'] = {'verdict': 'not_ready', 'why': 'ملاحظات حرجة مفتوحة عند المقيّم.', 'out_of_room': ['تسلسل eCTD 4.0'], 'outputs': [
        {'key': 'ctd_zip', 'title': 'ملف CTD للتقديم (ctd.zip)', 'note': 'CTD One Submission كما تستلمه الهيئة اليوم', 'filename': 'ctd.zip',
         'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(), 'parts': parts},
        {'key': 'zip', 'title': 'تسلسل eCTD 3.2.2', 'note': '', 'filename': '0000.zip', 'bytes': 800, 'sha256': '0' * 64,
         'parts': [{'asset': 'b' * 32, 'offset': at, 'length': 800, 'sha256': hashlib.sha256(b'x' * 800).hexdigest()}]}]}
    d['results'] = [{'group': 'reports', 'title': 'تقرير الملف (CTD)', 'note': 'PDF', 'asset': 'd' * 32},
                    {'group': 'outputs', 'title': 'تسلسل eCTD 3.2.2', 'note': 'أكبر من أن يُرفع في الصفحة'},
                    {'group': 'written', 'title': 'شهادة التركيب (M1-31) — PDF', 'note': 'كتبه البرنامج', 'asset': 'e' * 32}]
    opened(page, d).locator('.card').first.click()
    page.locator('#package').wait_for()
    page.evaluate('(b) => Object.assign(window.__blobs, b)', blobs)
    order = page.evaluate("""() => ['#package', '#questions', '#todo', '#results'].map((s) => document.querySelector(s))
      .every((x, i, a) => !i || (a[i - 1].compareDocumentPosition(x) & Node.DOCUMENT_POSITION_FOLLOWING))""")
    assert order                                                                     # the package, then what is missing, then the rest
    r = page.locator('#readiness')
    assert 'الجاهزية للتقديم: غير جاهز' in r.inner_text() and r.locator('a', has_text='حزمة التقديم').count() == 1
    pk = page.locator('#package')
    assert 'غير جاهز' in pk.inner_text() and 'ملاحظات حرجة مفتوحة عند المقيّم.' in pk.inner_text() and 'تسلسل eCTD 4.0' in pk.inner_text()
    assert page.locator('#results [data-group="outputs"]').count() == 0                # in the package, not again among the results
    assert page.evaluate("document.querySelector('#results details[data-group=\"written\"]').open") is False
    assert page.locator('#results [data-group="reports"] li').count() == 1
    page.locator('[data-output="ctd_zip"] button', has_text='تنزيل').click()
    page.wait_for_function('window.__saved.length === 1')
    saved = page.evaluate('window.__saved[0]')
    assert saved == {'filename': 'ctd.zip', 'size': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}
    assert 'حُفظ «ctd.zip»' in page.locator('[data-output="ctd_zip"] .msg-line').inner_text()
    page.locator('[data-output="zip"] button', has_text='تنزيل').click()
    page.wait_for_function("document.querySelector('[data-output=\"zip\"] .msg-line').innerText.includes('لم يصل سليمًا')")
    assert page.evaluate('window.__saved.length') == 1                               # a part not as recorded: nothing saved
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')


def test_a_program_update_reaches_a_dossier_by_itself(page):
    """His words of 29/11: «تحديث البرنامج يوصل للملفات لوحده». With config/desk.program newer than a dossier's own number, the
    page sends «تحديث» to that dossier's own work session once — at rest only, kept in the dossier first so it is not sent twice
    — and «الآن» says it. It never starts a new session by itself (a whole run): a dossier whose session has ended waits for his
    tap; one he stopped stays stopped; one up to date or running is not sent it. Made-up dossiers."""
    page.open()
    page.evaluate("window.__fail['send_message:session_0WorkerTest4'] = 'tool_error'")
    seed(page, 'config/desk', {'trigger_id': 'trig_0DeskTest1', 'program': {'n': 3, 'from': 'fix', 'note': 'تصحيح في كتابة المستندات الناقصة.'}})
    rows = (('d-1', 'needs', 2, 'session_0WorkerTest1', 'ملف قديم'), ('d-2', 'needs', 3, 'session_0WorkerTest2', 'ملف محدّث'),
            ('d-3', 'running', 1, 'session_0WorkerTest3', 'ملف يعمل'), ('d-4', 'finished', 1, 'session_0WorkerTest4', 'ملف انتهت جلسته'),
            ('d-5', 'stopped', 1, 'session_0WorkerTest5', 'ملف أوقفته'))
    for k, status, n, sess, name in rows:
        d = workspace()
        d.update(status=status, program=n, session=sess, name=name, created='2026-11-2%sT10:00:00Z' % k[-1])
        seed(page, 'dossiers/' + k, d)
    page.wait_for_function("window.__docs.get('dossiers/d-4').update_sent && window.__docs.get('dossiers/d-4').update_sent.reached === false")
    page.wait_for_timeout(300)
    calls_ = link_calls(page)
    sent = [c for c in calls_ if c['tool'] == 'send_message']
    assert [c['input']['session_id'] for c in sent] == ['session_0WorkerTest1', 'session_0WorkerTest4']   # the second refused
    assert not [c for c in calls_ if c['tool'] == 'fire_trigger']                                        # no new session by itself
    m = sent[0]['input']['message']
    assert m.startswith('[مكتب eBOX] تحديث\nالمعرّف: d-1\nالطلب: m-') and m.endswith('\nالبرنامج: 3\nمن: fix\nما تغيّر: تصحيح في كتابة المستندات الناقصة.')
    assert doc(page)['update_sent']['n'] == 3 and doc(page, 'dossiers/d-4')['update_sent']['reached'] is False
    assert 'update_sent' not in doc(page, 'dossiers/d-5') and 'update_sent' not in doc(page, 'dossiers/d-3')
    assert [x for x in messages(page) if x['kind'] == 'تحديث' and x['dossier'] == 'd-1' and x['delivered']]
    seed(page, 'dossiers/d-1', doc(page))                                                       # drawn again: not sent twice
    page.wait_for_timeout(300)
    assert len([c for c in link_calls(page) if c['tool'] == 'send_message']) == 2
    page.locator('.card', has_text='ملف قديم').click()
    assert 'صدر تحديث للبرنامج: تصحيح في كتابة المستندات الناقصة. — أُرسل إلى جلسة العمل لتُعيد الملف به.' in page.locator('#program-update').inner_text()
    page.locator('.back').click()
    page.locator('.card', has_text='ملف أوقفته').click()
    assert 'الملف متوقّف بطلبك' in page.locator('#program-update').inner_text()
    page.locator('.back').click()
    page.locator('.card', has_text='ملف انتهت جلسته').click()
    line = page.locator('#program-update')
    assert 'انتهت جلسة عمل هذا الملف' in line.inner_text()
    line.locator('button', has_text='حدّث الملف').click()                                       # his tap: a new session may run it
    page.wait_for_function("window.__calls.some((c) => c.tool === 'fire_trigger')")
    fired = [c for c in link_calls(page) if c['tool'] == 'fire_trigger'][0]['input']
    assert fired['trigger_id'] == 'trig_0DeskTest1' and fired['text'].startswith('[مكتب eBOX] تحديث\nالمعرّف: d-4\n')
    # the database merges what a write leaves out: his tap's write clears «not reached», and the button goes
    page.wait_for_function("window.__docs.get('dossiers/d-4').update_sent.reached === null")
    page.wait_for_function("!document.querySelector('#program-update button')")
    assert 'أُرسل إلى جلسة العمل لتُعيد الملف به.' in page.locator('#program-update').inner_text()


def test_the_home_says_what_runs_what_waits_and_everything_that_happens(page):
    """His words of 30/11: «انا لسه شايف ان واجهة البرنامج زي ما هي ؟ فين اللي اتفقنا عليه من تغيير المنطق و التفاعليه للواجهة».
    Agreed on 29/11: «أعلى الصفحة يرد على ٣ أسئلة على طول: شغال دلوقتي، مستني منك، جاهز للتقديم». The home, before the list of
    dossiers: what runs now in every dossier (its stage, its clock, the last thing said); what waits for him — a fault of the
    program with its reason, his questions answered there with one tap, the documents, the drafts; the packages; and everything
    that happens in all of them. A dossier's title carries its product; the made-up examples stay out. Made-up dossiers."""
    page.open()
    run = workspace()
    run.update(name='ملف أ', product='Exampline 5 mg tablets', questions=[], created=ago(40),
               now={'state': 'running', 'stage': 'decide', 'since': ago(3), 'last': ago(1)},
               events=[{'at': ago(1), 'kind': 'say', 'text': 'أقرأ صفحات شهادة التحليل.'}])
    wait = workspace()
    wait.update(name='ملف ب', status='needs', session='session_0WorkerTest2', created=ago(30), now={'state': 'needs'}, errors=[],
                stages={k: 'done' for k in ('read', 'repeats', 'ocr', 'split', 'assemble', 'checks', 'decide', 'fix', 'build', 'ectd', 'report')},
                events=[{'at': ago(20), 'kind': 'status', 'text': 'اكتمل الإعداد وينتظر اختيارك.'}], summary={'built_to_sign': 1},
                package={'verdict': 'not_ready', 'why': 'ملاحظة حرجة.', 'outputs': [{'key': 'ctd_zip', 'title': 'ملف CTD للتقديم (ctd.zip)',
                         'note': '', 'filename': 'ctd.zip', 'bytes': 1000, 'sha256': '0' * 64, 'parts': []}]})
    bad = workspace()
    bad.update(name='ملف ج', status='failed', session='session_0WorkerTest3', questions=[], todo=None, created=ago(20), now={'state': 'failed'},
               errors=[{'stage': 'split', 'text': 'توقفت مرحلة التقسيم بخطأ في البرنامج.', 'at': ago(15)}],
               stages={'read': 'done', 'repeats': 'done', 'ocr': 'done', 'split': 'failed'},
               events=[{'at': ago(15), 'kind': 'error', 'text': 'تعذّرت مرحلة «تقسيم الملف إلى مستندات CTD».'}])
    made_up = workspace()
    made_up.update(name='مثال مصطنع', example=True, created=ago(10), events=[{'at': ago(0), 'kind': 'say', 'text': 'سطر من المثال.'}])
    for k, d in (('d-1', run), ('d-2', wait), ('d-3', bad), ('d-4', made_up)):
        seed(page, 'dossiers/' + k, d)
    page.locator('#home-feed').wait_for()
    order = page.evaluate("""() => ['#home-now', '#home-waits', '#home-ready', '#home-feed', '#all-files'].map((s) => document.querySelector(s))
      .every((x, i, a) => x && (!i || (a[i - 1].compareDocumentPosition(x) & Node.DOCUMENT_POSITION_FOLLOWING)))""")
    assert order                                                                     # all of it before the list of dossiers
    now = page.locator('#home-now').inner_text()
    assert 'يعمل الآن' in now and '«ملف أ — Exampline 5 mg tablets» — المرحلة ٧ من ١١: قرارات Claude' in now and 'أقرأ صفحات شهادة التحليل.' in now
    waits = page.locator('#home-waits')
    t = waits.inner_text()
    assert 'تعذّر «ملف ج» في «تقسيم الملف إلى مستندات CTD»' in t and 'توقفت مرحلة التقسيم بخطأ في البرنامج.' in t and 'يُستأنف الملف وحده' in t
    assert 'بندًا ناقصًا في «ملف ب»' in t and '١ مسودة تنتظر توقيعك في «ملف ب»' in t and 'مثال مصطنع' not in t
    ready = page.locator('#home-ready').inner_text()
    assert '«ملف ب»' in ready and 'غير جاهز' in ready and 'ملف CTD للتقديم (ctd.zip)' in ready
    feed = page.locator('#home-feed').inner_text()
    assert '«ملف أ — Exampline 5 mg tablets»' in feed and 'اكتمل الإعداد وينتظر اختيارك.' in feed and 'سطر من المثال.' not in feed
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    waits.locator('[data-q="q1a2b3c4d"] .opt', has_text='سنتان').click()           # his choice, from the home, one tap
    page.wait_for_function("window.__calls.some((c) => c.tool === 'send_message' && c.input.message.startsWith('[مكتب eBOX] رد'))")
    c = [x for x in link_calls(page) if x['tool'] == 'send_message'][0]['input']
    assert c['session_id'] == 'session_0WorkerTest2' and '\nاختيار المالك: سنتان' in c['message']
    assert doc(page, 'dossiers/d-2')['answers']['q1a2b3c4d']['value'] == 'سنتان'
    page.locator('[data-wait="todo:d-2"] button', has_text='افتح').click()           # straight to that dossier's list
    page.locator('.back').wait_for()
    page.wait_for_function("(() => { const r = document.querySelector('#todo').getBoundingClientRect(); return r.top < innerHeight; })()")



def with_model():
    """The made-up dossier with its one model (desk/model.py's page view): the dossier screen."""
    d = workspace()
    d['model'] = {
        'at': ago(2), 'stage': 'decide', 'stage_ar': 'بعد قرارات الحالة', 'program': 1,
        'case': [{'label': 'الدولة', 'value': 'مصر (EG)', 'source': 'اختيارك'},
                 {'label': 'نوع التسجيل', 'value': 'مستورد تام الصنع (imported-finished)', 'source': 'قرار Claude'}],
        'case_check': None,
        'readiness': {'technical': {'ok': False, 'ran': True, 'failed': 1, 'rules': ['EG-PF-E06']},
                      'administrative': {'ok': False, 'required': 71, 'covered': 15, 'missing': 56, 'with_issue': 12},
                      'scientific': {'ok': False, 'ran': True, 'verdict': 'not_ready', 'critical': 26, 'major': 67, 'verdict_ar': 'غير جاهز',
                                     'why': 'لن يجتاز الملف الفحص الأولي.'}},
        'counts': {'requirements': 101, 'required': 71, 'coverage': 21, 'critical_open': 56, 'documents': 24, 'facts': 7, 'conflicts': 1,
                   'questions': 1, 'pages': 47, 'pages_without_place': 0,
                   'by_state': {'present': 2, 'issue': 12, 'missing': 56, 'optional': 4, 'auto': 1, 'not_applicable': 26}},
        'conflicts': [{'text': 'كمية «Magnesium stearate» في الوحدة: 1.25 mcg أم 1.25 mg؟', 'open': True, 'reference': '1.25 mg', 'settled': []}],
        'modules': [
            {'module': '1', 'items': [
                {'slot': 'M1-02', 'ctd': '1.1.2', 'title': 'توكيل ممثل الشركة', 'sub': None, 'state': 'missing', 'level': 'R', 'ev': [],
                 'more': 0, 'issue': None, 'issues': 0, 'act': 'لا يكتبه البرنامج: يُطلب من مُصدره', 'party': 'other', 'choice': None},
                {'slot': 'M1-09', 'ctd': '1.1.9', 'title': 'النشرة المقترحة', 'sub': None, 'state': 'issue', 'level': 'R', 'ev': ['SPC (ص 46)'],
                 'more': 2, 'issue': 'مهمة: Module 1 الواردة على نموذج الاتحاد الأوروبي.', 'issues': 3, 'act': None, 'party': None, 'choice': None}]},
            {'module': '3', 'items': [
                {'slot': 'P-01', 'ctd': '3.2.P.1', 'title': 'الوصف والتركيب', 'sub': None, 'state': 'present', 'level': 'R',
                 'ev': ['3.2.P.1 Description and composition (ص 14)'], 'more': 0, 'issue': None, 'issues': 0, 'act': None, 'party': None,
                 'choice': None}]}]}
    return d


def test_the_dossier_screen_the_case_readiness_and_the_list(page):
    opened(page, with_model()).locator('.card').first.click()
    page.locator('#list').wait_for()
    case = page.locator('#case').inner_text()
    assert 'مصر (EG)' in case and 'اختيارك' in case and 'بعد قرارات الحالة' in case and 'قرار Claude' in case
    levels = page.locator('#ready li')
    assert levels.count() == 3
    t = page.locator('#ready').inner_text()
    assert 'غير سليم' in t and 'EG-PF-E06' in t and 'المغطّى ١٥ من ٧١' in t and 'غير جاهز' in t
    lst = page.locator('#list')
    assert 'المغطّى ٢١٪ من ٧١ بندًا مطلوبًا' in lst.inner_text()
    assert 'تعارض: كمية «Magnesium stearate» في الوحدة: 1.25 mcg أم 1.25 mg؟ (المرجع في 3.2.P.1: 1.25 mg)' in lst.inner_text()
    m1 = page.locator('[data-req="M1-02"]')
    assert 'ناقص' in m1.inner_text() and 'يُستكمل: لا يكتبه البرنامج: يُطلب من مُصدره' in m1.inner_text() and m1.locator('.opt').count() == 4
    spc = page.locator('[data-req="M1-09"]')
    assert 'الدليل: SPC (ص 46)' in spc.inner_text() and 'ومستندات أخرى: ٢' in spc.inner_text()
    assert 'مهمة: Module 1 الواردة على نموذج الاتحاد الأوروبي. (وملاحظات أخرى: ٢)' in spc.inner_text() and spc.locator('.opt').count() == 0
    assert page.locator('details[data-module="1"]').evaluate('(e) => e.open') and not page.locator('details[data-module="3"]').evaluate('(e) => e.open')
    order = page.evaluate("""() => ['#case', '#ready', '#questions', '#todo', '#list', '#progress'].map((q) => document.querySelector(q))
                             .every((x, i, a) => !i || (a[i - 1].compareDocumentPosition(x) & Node.DOCUMENT_POSITION_FOLLOWING))""")
    assert order                                                     # the dossier first, the machine's stages at the bottom
    assert not page.errors


def test_an_item_choice_is_kept_and_reaches_the_session(page):
    opened(page, with_model()).locator('.card').first.click()
    row = page.locator('[data-req="M1-02"]')
    row.wait_for()
    row.locator('.opt', has_text='نطلبه').click()
    page.wait_for_function("window.__calls.some((c) => c.server === 'Claude Code Remote')")
    assert doc(page)['item_choices']['M1-02']['choice'] == 'request'
    sent = link_calls(page)[0]['input']
    assert sent['session_id'] == 'session_0WorkerTest1' and sent['message'].startswith('[مكتب eBOX] بند\nالمعرّف: d-1\nالطلب: m-')
    assert '\nالبند: M1-02 — 1.1.2 — توكيل ممثل الشركة\n' in sent['message'] and sent['message'].endswith('\nاختيار المالك: نطلبه')
    row = page.locator('[data-req="M1-02"]')
    row.locator('.opt', has_text='غير منطبق').click()
    assert 'اكتب السبب' in row.locator('.msg-line').inner_text() and len(link_calls(page)) == 1      # no reason, nothing sent
    row.locator('input[type=text]').fill('الشركة هي المتقدم نفسه')
    row.locator('.opt', has_text='غير منطبق').click()
    page.wait_for_function("window.__calls.filter((c) => c.server === 'Claude Code Remote').length === 2")
    assert doc(page)['item_choices']['M1-02'] == {'choice': 'na', 'reason': 'الشركة هي المتقدم نفسه', 'at': doc(page)['item_choices']['M1-02']['at']}
    assert link_calls(page)[1]['input']['message'].endswith('\nاختيار المالك: غير منطبق\nالسبب: الشركة هي المتقدم نفسه')
    page.wait_for_function("document.querySelector('[data-req=\"M1-02\"]').innerText.includes('اخترت: غير منطبق — الشركة هي المتقدم نفسه')")
    assert [m['text'] for m in messages(page)][-1] == 'اخترت للبند 1.1.2 «توكيل ممثل الشركة»: غير منطبق — الشركة هي المتقدم نفسه'


def test_his_word_on_the_case(page):
    opened(page, with_model()).locator('.card').first.click()
    case = page.locator('#case')
    case.wait_for()
    case.locator('button', has_text='فيها خطأ').click()
    assert 'اكتب ما الخطأ أولًا' in case.locator('.msg-line').inner_text() and not link_calls(page)
    case.locator('button', has_text='الحالة صحيحة').click()
    page.wait_for_function("window.__calls.some((c) => c.server === 'Claude Code Remote')")
    assert doc(page)['case_check']['ok'] is True
    m = link_calls(page)[0]['input']['message']
    assert m.startswith('[مكتب eBOX] الحالة\nالمعرّف: d-1\nالطلب: m-') and m.endswith('\nرأي المالك: صحيحة')
    page.wait_for_function("document.querySelector('#case').innerText.includes('أكّدتَ أن الحالة صحيحة.')")
    page.locator('#case input[type=text]').fill('المستحضر يُصنَّع محليًا لا مستورد')
    page.locator('#case button', has_text='فيها خطأ').click()
    page.wait_for_function("window.__calls.filter((c) => c.server === 'Claude Code Remote').length === 2")
    assert doc(page)['case_check']['ok'] is False and doc(page)['case_check']['note'] == 'المستحضر يُصنَّع محليًا لا مستورد'
    assert link_calls(page)[1]['input']['message'].endswith('\nرأي المالك: فيها خطأ: المستحضر يُصنَّع محليًا لا مستورد')


def test_the_dossier_screen_fits_a_phone(page):
    opened(page, with_model()).locator('.card').first.click()
    page.locator('#list').wait_for()
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    assert not page.errors


def with_parties():
    """The dossier screen with step 3: each party's expected date, its ready message, the validity alerts."""
    d = with_model()
    d['model']['dates'] = {'expected': '2027-01-01', 'from': 'today', 'estimate': True, 'review_months': 6, 'review_end': '2027-07-02',
                           'slowest': {'slot': 'S-01@exampline', 'ctd': '3.2.S.1', 'title': 'المعلومات العامة', 'party': 'api:example api co.', 'days': 30}}
    d['model']['parties'] = [
        {'key': 'company', 'kind': 'company', 'name': 'شركتك', 'due': '2026-12-04', 'sent': None, 'email': None,
         'how': 'مستندات شركتك: يكتبها البرنامج أو تُعِدّها أنت، ثم تُوقَّع وتُختم.',
         'items': [{'slot': 'M1-02', 'ctd': '1.1.2', 'title': 'توكيل ممثل الشركة', 'days': 3, 'due': '2026-12-04', 'asked': []}]},
        {'key': 'api:example api co.', 'kind': 'api', 'name': 'Example API Co. — Exampline', 'due': '2027-01-01', 'sent': None, 'how': None,
         'email': {'lang': 'en', 'subject': 'Documents required for the registration of Examplix (Egypt)', 'attach': 'خطاب الطلب لهذه الجهة (في الصفحة)',
                   'body': 'Dear Example API Co.,\n\nPlease send us the following documents by 01 January 2027:\n\n- 3.2.S.1 General information\n\n'
                           'Kind regards,\nExample Pharma Ltd.'},
         'items': [{'slot': 'S-01@exampline', 'ctd': '3.2.S.1', 'title': 'المعلومات العامة', 'days': 30, 'due': '2027-01-01', 'asked': []}]}]
    d['model']['validity'] = [{'doc': 'D020', 'title': 'GMP certificate', 'ctd': '1.2.4.1', 'until': '2026-12-20', 'when': 'before', 'must_be_valid': True}]
    return d


def test_the_expected_date_and_the_validity_alerts(page):
    opened(page, with_parties()).locator('.card').first.click()
    ready = page.locator('#ready')
    ready.wait_for()
    assert page.locator('#ready [data-expected]').get_attribute('data-expected') == '2027-01-01'      # the latest party's date
    t = ready.inner_text()
    assert '(تقدير)' in t and 'يحدده أبطأ ناقص: 3.2.S.1 المعلومات العامة' in t
    assert page.locator('#ready [data-expected] bdi[dir=ltr]').inner_text() == '3.2.S.1'          # its own island, not «S.1.3.2»
    assert 'GMP certificate' in page.locator('#validity').inner_text() and 'تنتهي صلاحيته قبل الموعد المتوقع للتقديم' in t
    assert 'وتطلب الهيئة سريانه يوم التقديم' in t


def test_a_ready_message_for_each_party_and_the_day_it_was_sent(page):
    opened(page, with_parties()).locator('.card').first.click()
    box = page.locator('[data-mail="api:example api co."]')
    box.wait_for()
    assert box.locator('textarea').input_value().startswith('Dear Example API Co.,') and 'Documents required' in box.locator('input[readonly]').input_value()
    href = box.locator('a', has_text='افتحها في Gmail').get_attribute('href')
    assert href.startswith('https://mail.google.com/mail/?view=cm&fs=1&to=&su=Documents%20required') and '&body=Dear%20Example' in href
    box.locator('input[type=email]').fill('regulatory@example-api.test')
    box.locator('input[type=email]').dispatch_event('change')
    page.wait_for_function("(window.__docs.get('dossiers/d-1').contacts || {})['api:example api co.'] === 'regulatory@example-api.test'")
    box = page.locator('[data-mail="api:example api co."]')
    assert 'to=regulatory%40example-api.test' in box.locator('a', has_text='افتحها في Gmail').get_attribute('href')
    own = page.locator('[data-mail="company"]')
    assert 'يكتبها البرنامج أو تُعِدّها أنت' in own.inner_text() and own.locator('textarea').count() == 0       # no letter to himself
    box.locator('button', has_text='أرسلتُ الطلب').click()
    page.wait_for_function("window.__calls.some((c) => c.server === 'Claude Code Remote')")
    today = page.evaluate('new Date().toISOString().slice(0, 10)')
    assert doc(page)['parties_sent'] == {'api:example api co.': today}
    m = link_calls(page)[0]['input']['message']
    assert m.startswith('[مكتب eBOX] طلب أُرسل\nالمعرّف: d-1\nالطلب: m-') and m.endswith(f'\nالجهة: api:example api co. — Example API Co. — Exampline\nيوم: {today}')
    later = page.evaluate("(t) => { const x = new Date(t + 'T12:00:00'); x.setDate(x.getDate() + 30); return x.toISOString().slice(0, 10); }", today)
    # the supplier's date now counts from today: the latest of the parties' dates (his company's 4 December, the supplier's today + 30)
    page.wait_for_function("(v) => document.querySelector('#ready [data-expected]').dataset.expected === v", arg=max(later, '2026-12-04'))
    assert 'أُرسل الطلب' in page.locator('[data-mail="api:example api co."]').inner_text()
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth') and not page.errors


def test_what_changed_since_the_last_whole_model(page):
    """Step 4: a change (his choice, a document) reruns only what it touches; the screen says what changed and what ran again."""
    d = with_parties()
    d['model']['changes'] = {'since': ago(20), 'coverage': [21, 23], 'count': 3,
                             'items': [{'slot': 'M1-02', 'ctd': '1.1.2', 'title': 'توكيل ممثل الشركة', 'before': 'missing', 'after': 'not_applicable'}],
                             'documents': {'added': [{'ctd': '1.2.4.2', 'title': 'GMP certificate', 'origin': 'supplied'}], 'removed': [], 'changed': []},
                             'facts': [], 'decisions': [{'what': 'بند لم يكتمل', 'subject': 'M1-02', 'choice': 'غير منطبق', 'by': 'you'}], 'readiness': [],
                             'ran': [{'stage': 'ectd', 'name': 'تسلسل eCTD والتحقق منه', 'minutes': 2.4}, {'stage': 'report', 'name': 'التقريران والتسليم', 'minutes': 0.3}]}
    opened(page, d).locator('.card').first.click()
    ch = page.locator('#changes')
    ch.wait_for()
    t = ch.inner_text()
    assert '1.1.2 توكيل ممثل الشركة: ناقص ← لا ينطبق' in t and 'مستند جديد: 1.2.4.2 GMP certificate' in t
    assert 'قرار: بند لم يكتمل — M1-02: غير منطبق' in t and 'المغطّى من المطلوب ٢١٪ ثم ٢٣٪' in t
    assert 'أُعيد ما يتأثر فقط: تسلسل eCTD والتحقق منه (٢ د)، التقريران والتسليم (أقل من دقيقة)' in t
    assert page.evaluate("document.querySelector('#ready').compareDocumentPosition(document.querySelector('#changes')) & Node.DOCUMENT_POSITION_FOLLOWING")


def test_the_last_gate_the_portal_data_and_the_tracking_number(page):
    d = with_parties()
    d['model']['submission'] = {'decision': None, 'tracking': None, 'cover': {'slot': 'M1-43', 'state': 'missing', 'documents': []},
                                'portal': [{'label': 'الاسم التجاري', 'value': 'Examplix'}, {'label': 'المادة الفعالة وتركيزها', 'value': 'exampline 5 mg'}],
                                'paper': [{'slot': 'M1-14', 'ctd': '1.1.13', 'title': 'شهادة CPP', 'words': 'Hard copy also required — EG draft §2.7',
                                           'state': 'missing'}]}
    opened(page, d).locator('.card').first.click()
    box = page.locator('#submit')
    box.wait_for()
    t = box.inner_text()
    assert 'نقدّم الملف؟ ٠ من ٣ مستويات جاهزة؛ والقرار لك رغم ذلك.' in t and 'Examplix' in t and 'exampline 5 mg' in t
    assert '1.1.13 شهادة CPP — Hard copy also required — EG draft §2.7' in t and 'خطاب التغطية: ناقص.' in t
    assert box.locator('button', has_text='انسخ').count() == 2
    box.locator('button', has_text='ليس بعد').click()
    assert 'اكتب ما تنتظره' in box.locator('.msg-line').inner_text() and not link_calls(page)
    box.locator('button', has_text='نعم، نقدّم').click()
    page.wait_for_function("window.__calls.some((c) => c.server === 'Claude Code Remote')")
    assert doc(page)['submit_decision']['go'] is True
    assert link_calls(page)[0]['input']['message'].endswith('\nقرار المالك: نقدّم')
    page.wait_for_function("document.querySelector('#submit').innerText.includes('قرّرتَ التقديم.')")
    page.locator('#submit input[aria-label="رقم التتبع"]').fill('EG/2026/0123')
    page.locator('#submit button', has_text='أرسل الرقم').click()
    page.wait_for_function("window.__calls.filter((c) => c.server === 'Claude Code Remote').length === 2")
    m = link_calls(page)[1]['input']['message']
    assert m.startswith('[مكتب eBOX] رقم التتبع\nالمعرّف: d-1\nالطلب: m-') and m.endswith('\nالرقم: EG/2026/0123')
    page.wait_for_function("document.querySelector('#submit').innerText.includes('رقم التتبع: EG/2026/0123')")
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth') and not page.errors


def test_the_authoritys_letter_and_the_anticipated_questions(page):
    d = with_parties()
    d['model']['letters'] = [{'date': '2027-03-01', 'number': 'EX-123', 'due': '2027-05-30', 'open': 1, 'days_left': 89, 'points': [
        {'no': '1', 'text': 'Provide the end-of-shelf-life specification.', 'ctd': '3.2.P.5.1', 'state': 'answered', 'answer': 'Provided in 3.2.P.5.1.'},
        {'no': '2', 'text': 'Justify the retest period.', 'ctd': '3.2.S.7.1', 'state': 'open', 'answer': None}]}]
    d['model']['anticipated'] = 1
    d['model']['modules'][1]['items'][0]['expect'] = ['Provide the end-of-shelf-life specification.']
    opened(page, d).locator('.card').first.click()
    box = page.locator('#letters')
    box.wait_for()
    t = box.inner_text()
    assert 'خطاب' in t and 'رقم EX-123' in t and 'مفتوحة: ١' in t and 'والباقي ٨٩ يومًا' in t
    assert 'الرد: Provided in 3.2.P.5.1.' in page.locator('[data-point="1"]').inner_text() and 'أُجيب' in page.locator('[data-point="1"]').inner_text()
    assert 'مفتوحة' in page.locator('[data-point="2"]').inner_text()
    assert page.locator('[data-point="1"] .s bdi').all_inner_texts() == ['Provide the end-of-shelf-life specification.', 'Provided in 3.2.P.5.1.']
    assert page.evaluate("document.querySelector('#letters').compareDocumentPosition(document.querySelector('#case')) & Node.DOCUMENT_POSITION_FOLLOWING")
    assert 'أسئلة متوقعة: ١' in page.locator('#list').inner_text()
    page.locator('details[data-module="3"] > summary').click()
    assert 'سؤال متوقع (سألته الهيئة في ملف سابق): Provide the end-of-shelf-life specification.' in page.locator('[data-req="P-01"]').inner_text()
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth') and not page.errors


def test_a_ctd_number_keeps_its_order_in_an_arabic_line(page):
    """3.2.S.4.1 written by the work session inside an Arabic line is its own left-to-right island (without it the browser shows
    «S.4.1.3.2»): in everything that happens, in what needs him and in Claude's reply."""
    d = workspace()
    d['events'] = [{'at': ago(1), 'kind': 'stage', 'text': 'بُني 3.2.S.4.1 من دستور الأدوية الوارد في الملف'}]
    d['needs'] = ['ارفع 3.2.P.5.1 الموقّع']
    opened(page, d)
    seed(page, 'messages/m-1', {'dossier': 'd-1', 'from': 'claude', 'text': 'أُضيف 3.2.S.4.1 إلى الملف.', 'at': ago(1)})
    page.locator('.card').first.click()
    page.locator('#happening').wait_for()
    assert '3.2.S.4.1' in page.locator('#happening bdi[dir=ltr]').all_inner_texts()
    assert 'بُني 3.2.S.4.1 من دستور الأدوية الوارد في الملف' in page.locator('#happening').inner_text()
    assert page.locator('#needs bdi[dir=ltr]').all_inner_texts() == ['3.2.P.5.1']
    page.wait_for_function("[...document.querySelectorAll('#chat-list .bubble bdi[dir=ltr]')].some((b) => b.textContent === '3.2.S.4.1')")
    assert not page.errors


def with_assessment(state='waiting'):
    """The dossier screen with the first assessment (his words of 1/12): the type, each item in the file, prepared by the program, to be
    provided and by whom, or exempt and why — waiting for his review, or done."""
    d = with_model()
    m = d['model']
    for g in m['modules']:
        for i in g['items']:
            i.update({'tri': 'provide' if i['state'] == 'missing' else 'have', 'from': 'جهات أخرى' if i['state'] == 'missing' else None,
                      'tnote': None, 'claimed': False, 'party_kind': 'other' if i['state'] == 'missing' else 'company'})
    row = {'sub': None, 'state': 'missing', 'level': 'R', 'ev': [], 'more': 0, 'issue': None, 'issues': 0, 'act': None, 'party': None,
           'choice': None, 'claimed': False}
    m['modules'][0]['items'] += [
        {**row, 'slot': 'M1-31', 'ctd': '1.5.1', 'title': 'شهادة التركيب', 'tri': 'make', 'from': None, 'party_kind': 'company',
         'tnote': 'من صفحات الملف، وما لا تذكره الصفحات يبقى فراغًا تكمله أنت.'},
        {**row, 'slot': 'M1-13@exampline', 'ctd': '1.2.4.2', 'title': 'شهادة GMP لمصنّع المادة الفعالة', 'tri': 'provide',
         'from': 'Example API Co. — Exampline', 'party_kind': 'api', 'tnote': None}]
    d['status'] = 'needs' if state == 'waiting' else d['status']
    m['assessment'] = {
        'state': state, 'at': ago(1), 'done_at': ago(0) if state == 'done' else None, 'note': None, 'claimed': 0, 'exempt_more': 0,
        'type': [{'label': 'الدولة', 'value': 'مصر (EG)'}, {'label': 'نوع الطلب', 'value': 'طلب تسجيل جديد'},
                 {'label': 'نوع التسجيل', 'value': 'مستورد تام الصنع'}],
        'counts': {'have': 2, 'make': 1, 'provide': 2, 'exempt': 1, 'optional': 0},
        'provide_by': [{'key': 'api:example api co.', 'kind': 'api', 'name': 'Example API Co. — Exampline', 'n': 1},
                       {'key': 'other', 'kind': 'other', 'name': 'جهات أخرى', 'n': 1}],
        'exempt': [{'slot': 'M1-07', 'ctd': '1.1.7', 'title': 'موافقات التغييرات', 'sub': None,
                    'why': 'لا ينطبق على هذا المنتج — الشرط: Re-registration only.'}]}
    return d


def test_the_first_assessment_waits_for_his_review(page):
    """At the start (his words of 1/12): the dossier's type, what it is exempt from and why, and each item — in the file, prepared by the
    program, or to be provided and by whom — first on the screen, on the dossier's card and in «ينتظرك», until he reviews it."""
    opened(page, with_assessment())
    assert 'التقييم الأولي ينتظر مراجعتك' in page.locator('.card').first.inner_text()
    assert page.locator('[data-wait="assess:d-1"]').count() == 1
    page.locator('[data-wait="assess:d-1"] button', has_text='راجِعه').click()
    box = page.locator('#assess')
    box.wait_for()
    assert page.evaluate("document.querySelector('#assess').compareDocumentPosition(document.querySelector('#case')) & Node.DOCUMENT_POSITION_FOLLOWING")
    assert page.locator('button', has_text='متابعة').count() == 0              # the way on is his review, not «متابعة»
    t = box.inner_text()
    assert 'ينتظر مراجعتك' in t and 'مستورد تام الصنع' in t and 'يلزم أن توفّره: ٢' in t and 'مُعفى منه: ١' in t and 'يُعِدّه البرنامج: ١' in t
    give = page.locator('#assess details[data-tri="provide"]')
    assert give.evaluate('(e) => e.open') and 'Example API Co. — Exampline (١)' in give.inner_text() and 'جهات أخرى (١)' in give.inner_text()
    assert page.locator('[data-assess="M1-13@exampline"] .opt').all_inner_texts() == ['هو موجود في الملف', 'غير منطبق']
    assert page.locator('[data-assess="M1-02"] .opt').all_inner_texts() == ['هو موجود في الملف', 'تستطيع إعداده', 'غير منطبق']
    assert not page.locator('#assess details[data-tri="make"]').evaluate('(e) => e.open')
    page.locator('#assess details[data-tri="make"] > summary').click()
    assert page.locator('[data-assess="M1-31"] .opt').all_inner_texts() == ['هو موجود في الملف', 'سأوفّره', 'غير منطبق']
    page.locator('#assess details[data-tri="exempt"] > summary').click()
    assert 'السبب: لا ينطبق على هذا المنتج — الشرط: Re-registration only.' in page.locator('[data-exempt="M1-07"]').inner_text()
    assert page.locator('[data-exempt="M1-07"] .s bdi').all_inner_texts() == ['Re-registration only.']   # its full stop at its end
    assert page.locator('#now .waits a').first.inner_text() == 'التقييم الأولي ينتظر مراجعتك'          # first of what waits for him
    assert page.locator('#assess h2').evaluate('(h) => getComputedStyle(h).fontSize') == '15px'
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth') and not page.errors


def test_his_word_on_the_assessments_items_and_his_approval(page):
    """«ده عندك» with where it is, «سأوفّره» on what the program would write, each to the dossier's session; then «راجعتُ التقييم —
    تابِع» lets the work go on, and the assessment steps back below the case."""
    opened(page, with_assessment()).locator('.card').first.click()
    row = page.locator('[data-assess="M1-02"]')
    row.wait_for()
    row.locator('.opt', has_text='هو موجود في الملف').click()
    assert 'اكتب أين هو' in row.locator('.msg-line').inner_text() and not link_calls(page)
    row.locator('input[type=text]').fill('الملف المجمّع ص 12')
    row.locator('.opt', has_text='هو موجود في الملف').click()
    page.wait_for_function("window.__calls.some((c) => c.server === 'Claude Code Remote')")
    assert doc(page)['item_choices']['M1-02']['choice'] == 'have' and doc(page)['item_choices']['M1-02']['reason'] == 'الملف المجمّع ص 12'
    m = link_calls(page)[0]['input']['message']
    assert m.startswith('[مكتب eBOX] بند\nالمعرّف: d-1\nالطلب: m-') and m.endswith('\nاختيار المالك: موجود في الملف\nالمكان: الملف المجمّع ص 12')
    page.wait_for_function("document.querySelector('[data-assess=\"M1-02\"]').innerText.includes('اخترت: موجود في الملف — الملف المجمّع ص 12')")
    assert [x['text'] for x in messages(page)][-1] == 'اخترت للبند 1.1.2 «توكيل ممثل الشركة»: هو موجود في الملف — الملف المجمّع ص 12'
    page.locator('#assess details[data-tri="make"] > summary').click()
    page.locator('[data-assess="M1-31"] .opt', has_text='سأوفّره').click()
    page.wait_for_function("window.__calls.filter((c) => c.server === 'Claude Code Remote').length === 2")
    assert doc(page)['item_choices']['M1-31']['choice'] == 'request' and link_calls(page)[1]['input']['message'].endswith('\nاختيار المالك: نطلبه')
    page.locator('#assess input[aria-label="ملاحظة مع اعتماد التقييم"]').fill('الشهادة الناقصة تصل الأسبوع القادم')
    page.locator('#assess button', has_text='راجعتُ التقييم — تابِع').click()
    page.wait_for_function("window.__calls.filter((c) => c.server === 'Claude Code Remote').length === 3")
    m = link_calls(page)[2]['input']['message']
    assert m.startswith('[مكتب eBOX] التقييم\nالمعرّف: d-1\nالطلب: m-')
    assert m.endswith('\nرأي المالك: راجعتُ التقييم — تابِع\nملاحظة: الشهادة الناقصة تصل الأسبوع القادم')
    assert doc(page)['assessment_ok']['note'] == 'الشهادة الناقصة تصل الأسبوع القادم'
    page.wait_for_function("document.querySelector('#assess').innerText.includes('اعتمدتَه')")
    assert page.evaluate("document.querySelector('#case').compareDocumentPosition(document.querySelector('#assess')) & Node.DOCUMENT_POSITION_FOLLOWING")
    assert 'اعتمدتَ التقييم' in page.locator('#assess').inner_text() and 'الشهادة الناقصة تصل الأسبوع القادم' in page.locator('#assess').inner_text()
    assert page.locator('#assess button', has_text='راجعتُ التقييم — تابِع').count() == 0
    page.locator('.back').click()
    page.locator('.card').first.wait_for()
    assert page.locator('[data-wait="assess:d-1"]').count() == 0 and 'التقييم الأولي ينتظر' not in page.locator('.card').first.inner_text()
    assert not page.errors


def test_an_assessment_done_stays_short_below_the_case(page):
    opened(page, with_assessment('done')).locator('.card').first.click()
    box = page.locator('#assess')
    box.wait_for()
    assert 'اعتمدتَه' in box.inner_text() and page.locator('#assess details.stages-box').evaluate('(e) => !e.open')
    assert page.evaluate("document.querySelector('#case').compareDocumentPosition(document.querySelector('#assess')) & Node.DOCUMENT_POSITION_FOLLOWING")
    row = page.locator('[data-req="M1-02"]')
    assert 'التقييم: يلزم أن توفّره، ويُصدره جهات أخرى' in row.inner_text() and row.locator('.opt').count() == 4
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth') and not page.errors


def test_two_quick_choices_keep_each_its_own_value(page):
    """The database merges nested objects: each choice writes its own item only. Writing the whole list from the screen's copy put
    an older value back when he chose twice before the screen was drawn again (his «نكتبه» on one item, then a tap on another)."""
    d = with_assessment('done')
    d['item_choices'] = {'M1-31': {'choice': 'request', 'reason': None, 'at': ago(5)}}
    opened(page, d).locator('.card').first.click()
    page.locator('[data-req="M1-31"]').wait_for()
    page.evaluate("""() => {                                      // both taps in one moment, before the first one comes back
      const tap = (row, word) => [...document.querySelectorAll('[data-req="' + row + '"] .opt')].find((b) => b.textContent === word).click();
      tap('M1-31', 'نكتبه'); tap('M1-13@exampline', 'نطلبه'); }""")
    page.wait_for_function("window.__calls.filter((c) => c.server === 'Claude Code Remote').length === 2")
    page.wait_for_timeout(100)
    got = doc(page)['item_choices']
    assert got['M1-31']['choice'] == 'write' and got['M1-13@exampline']['choice'] == 'request'
    assert not page.errors


def test_from_the_start_asks_for_his_review_again(page):
    """«من البداية» is a new run: his approval of the last run's first assessment is cleared, so the new one waits for him."""
    d = with_assessment('done')
    d.update(status='finished', assessment_ok={'at': ago(30), 'note': None})
    opened(page, d).locator('.card').first.click()
    page.locator('button', has_text='من البداية').click()
    page.wait_for_function("window.__calls.some((c) => c.server === 'Claude Code Remote')")
    assert doc(page)['assessment_ok'] is None
    assert not page.errors


def test_the_gate_has_its_way_on_when_the_model_could_not_be_made(page):
    """The model could not be made when the assessment was ready: the worker's own record of the gate still shows it, with the
    way on («راجعتُ التقييم — تابِع»), and no «متابعة» that would run on with Claude's decisions half done."""
    d = with_model()
    d.update(status='needs', assessment={'state': 'waiting', 'at': ago(1), 'done_at': None, 'note': None})
    opened(page, d)
    assert page.locator('[data-wait="assess:d-1"]').count() == 1
    page.locator('.card').first.click()
    box = page.locator('#assess')
    box.wait_for()
    assert 'تعذّر عرض تفاصيله هنا' in box.inner_text() and page.locator('button', has_text='متابعة').count() == 0
    box.locator('button', has_text='راجعتُ التقييم — تابِع').click()
    page.wait_for_function("window.__calls.some((c) => c.server === 'Claude Code Remote')")
    assert link_calls(page)[0]['input']['message'].startswith('[مكتب eBOX] التقييم\nالمعرّف: d-1\n')
    assert not page.errors


def test_how_another_partys_item_is_obtained_in_the_assessment(page):
    d = with_assessment()
    for g in d['model']['modules']:
        for i in g['items']:
            if i['slot'] == 'M1-02':
                i['act'] = 'يُصدره الوكيل في بلد المنشأ ويُصدَّق عليه'
    opened(page, d).locator('.card').first.click()
    row = page.locator('[data-assess="M1-02"]')
    row.wait_for()
    assert 'يُستكمل: يُصدره الوكيل في بلد المنشأ ويُصدَّق عليه' in row.inner_text()
    assert not page.errors
