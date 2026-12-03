"""eBOX step by step (steps/driver.py): the base program one step at a time on the made-up dossier, as a session runs it for the
page's requests — a step only after the one before it, each step's record for its tab, his word from the page (his two sheets,
his remarks, his choices, his approval of the first assessment) given to the base program as it takes it — and, at the end,
the same dossier the base program makes when the desk's worker runs it straight through (tests/test_desk_gate.py)."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
APP = HERE.parent
sys.path.insert(0, str(APP / 'engine'))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(APP / 'steps'))

from dossier_engine.combined.common import Work  # noqa: E402

import combined_fixture  # noqa: E402
import driver  # noqa: E402
from test_decide import NEED  # noqa: E402
from test_decide_tool import cli  # noqa: E402
from test_desk_gate import gate, task  # noqa: E402,F401 — the base run, for the comparison
from test_desk_worker import wk  # noqa: E402

pytestmark = pytest.mark.skipif(bool(NEED), reason=f'tools missing: {NEED}')
DRIVER = APP / 'steps' / 'driver.py'
NOTE_AFTER = 'ملف للتجربة، وتُضاف عبوته الثانية لاحقًا.'
SHEET = {'id': 's-test-1', 'name': 'Zentorix', 'country': 'EG', 'dosage_form': 'Film-coated tablet', 'product_class': 'human',
         'submission': 'new', 'registration': 'imported', 'applicant': 'Example Pharma Ltd.', 'holder': '',
         'manufacturers': [{'role': 'finished', 'name': 'Example Pharma Ltd., Example City', 'country': 'Exampleland'}],
         'substances': [{'name': 'Zentorine', 'strength': '25 mg', 'maker': 'Example Actives Ltd., Example Town', 'maker_country': 'Exampleland'}],
         'packs': ['Box of 3 blisters x 10 tablets'], 'notes': 'ملف للتجربة.'}
COMPANY = {'id': 'c-test-1', 'name_ar': 'شركة المثال للأدوية', 'name_en': 'Example Pharma Ltd.', 'address_ar': 'مدينة المثال',
           'signer': {'name_ar': 'فلان الفلاني', 'title_ar': 'المدير المسؤول'}, 'consent': {'given': False, 'at': None},
           'stamp': None, 'signature': None}


def drv(*args):
    p = subprocess.run([sys.executable, str(DRIVER), *map(str, args)], capture_output=True, text=True, timeout=1200)
    return p.returncode, p.stdout + p.stderr


def bt(work, *args):
    """The build tool, as the session calls it for a company document."""
    p = subprocess.run([sys.executable, '-m', 'dossier_engine.combined.build', str(work), *map(str, args)], cwd=str(APP / 'engine'),
                       capture_output=True, text=True, timeout=600)
    return p.returncode, p.stdout + p.stderr


def record(d, n):
    code, out = drv('view', d, n)
    assert code == 0, out
    return json.loads((Path(d) / 'views' / f'{n}.json').read_text(encoding='utf-8'))


def ask(d, doc, n):
    """«التالي» as the page keeps it: the request for step n, known by its id; then what the driver says is next."""
    asked = doc.setdefault('asked', {})
    asked[str(n)] = {'id': f'r-{n}-{len(asked)}', 'at': '2026-12-03T10:00:00.000Z'}
    (Path(d) / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    assert drv('said', d, Path(d) / 'page-run.json')[0] == 0
    return json.loads(drv('next', d)[1])


@pytest.fixture(scope='module')
def ran(tmp_path_factory):
    d = tmp_path_factory.mktemp('steps') / 's-test-1'
    combined_fixture.build(d / 'received')
    doc = {'sheet': SHEET['id'], 'company': COMPANY['id'], 'source': {'uploads': [{'id': 'a' * 32, 'name': 'Combined dossier.pdf'}]}}
    inputs = d / 'page-inputs.json'
    inputs.write_text(json.dumps({'sheet': SHEET, 'company': COMPANY, 'run': doc}, ensure_ascii=False), encoding='utf-8')
    seen = {'views': {}, 'next': {}}
    code, out = drv('new', d, inputs, 'session_steps')
    assert code == 0, out
    seen['new'] = json.loads(out)
    seen['early'] = drv('run', d, 2)                                # a step before the one before it is done
    w = Work(d / 'work')
    start = time.time()
    for n in range(1, 7):
        if n == 5:
            doc['remarks'] = {'4': 'الملحق الأول يتبع 3.2.S.2.3.'}       # his remark on a step goes with his next «التالي»
        seen['next'][n] = ask(d, doc, n)
        code, out = drv('run', d, n)
        assert code == 0, out
        seen['views'][n] = record(d, n)
    seen['next']['after6'] = json.loads(drv('next', d)[1])
    # his product sheet changed before Claude's decisions began: his word as he left it, his remarks kept
    inputs.write_text(json.dumps({'sheet': dict(SHEET, notes=NOTE_AFTER), 'company': COMPANY, 'run': doc}, ensure_ascii=False), encoding='utf-8')
    seen['sheets'] = drv('sheets', d, inputs)
    # step 7: Claude's own — two tasks, the first assessment that waits for him, his word, the three other tasks
    seen['next'][7] = ask(d, doc, 7)
    assert drv('run', d, 7)[0] == 0
    seen['hold_early'] = drv('hold', d, 7)
    inputs.write_text(json.dumps({'sheet': dict(SHEET, notes='بعد أن بدأ القرار.'), 'company': COMPANY, 'run': doc}, ensure_ascii=False), encoding='utf-8')
    seen['sheets_late'] = drv('sheets', d, inputs)                   # the decisions began on the sheets as they were
    task(w, 'documents')
    seen['brief'] = cli(w, 'brief', 'product')[1]
    task(w, 'product')
    code, out = drv('hold', d, 7)
    assert code == 0, out
    seen['views']['7-needs'] = record(d, 7)
    held = seen['views']['7-needs']['held']
    q = seen['views']['7-needs']['questions'][0]
    # his choices as the page keeps them: under a plain form of the item's name, the name itself inside
    doc['choices'] = {'M1~2d~02': {'slot': 'M1-02', 'choice': 'have', 'reason': 'في الملف المجمّع ص 12', 'at': '2026-12-03T10:04:00.000Z'},
                      'M1-01': {'slot': 'M1-01', 'choice': 'request', 'reason': None, 'at': '2026-12-03T10:04:30.000Z'}}
    doc['answers'] = {q['id']: q['options'][0]['value']}
    doc['approved'] = {'held': 'an-older-assessment', 'at': '2026-12-03T10:05:00.000Z'}
    (d / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    seen['said_old'] = json.loads(drv('said', d, d / 'page-run.json')[1])
    seen['views']['7-choices'] = record(d, 7)
    doc['approved'] = {'held': held, 'at': '2026-12-03T10:06:00.000Z', 'note': 'راجعتُ البنود'}
    (d / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    seen['said'] = json.loads(drv('said', d, d / 'page-run.json')[1])
    seen['next']['7-approved'] = json.loads(drv('next', d)[1])
    seen['close_early'] = drv('close', d, 7)
    for name in ('pi', 'review', 'sequence'):
        task(w, name)
    code, out = drv('close', d, 7)
    assert code == 0, out
    seen['closed7'] = json.loads(out)
    seen['views'][7] = record(d, 7)
    for n in (4, 5, 6):
        seen['views'][f'{n}-after'] = json.loads((d / 'views' / f'{n}.json').read_text(encoding='utf-8'))
    # step 8: the program's part, then Claude's (here nothing is written: the items stay to do), closed
    seen['next'][8] = ask(d, doc, 8)
    code, out = drv('run', d, 8)
    assert code == 0, out
    seen['views']['8-running'] = record(d, 8)
    seen['at8'] = d.parent / 's-test-1-at-8'                         # the dossier as it is now, for step 8's own wait (below)
    shutil.copytree(d, seen['at8'])
    assert drv('close', d, 8, 'لم يُكتب مستند في هذه التجربة.')[0] == 0
    seen['views'][8] = record(d, 8)
    for n in (9, 10):
        seen['next'][n] = ask(d, doc, n)
        code, out = drv('run', d, n)
        assert code == 0, out
        seen['views'][n] = record(d, n)
    seen['took'] = time.time() - start
    seen['next']['end'] = json.loads(drv('next', d)[1])
    seen['status'] = drv('status', d)[1]
    return d, w, seen


def test_a_step_waits_for_the_one_before_it(ran):
    _, _, seen = ran
    code, out = seen['early']
    assert code == 2 and 'REFUSED' in out and 'الخطوة 1' in out
    assert seen['hold_early'][0] == 2 and seen['close_early'][0] == 2          # the assessment after two tasks; the close after five
    assert [l.split()[1] for l in seen['status'].splitlines()] == ['done'] * 10


def test_his_request_is_known_by_its_id_and_served_once(ran):
    _, _, seen = ran
    for n in list(range(1, 7)) + [8, 9, 10]:
        nx = seen['next'][n]
        assert nx['do'] == 'run' and nx['step'] == n and nx['refused'] is None and nx['request'] == seen['views'][n]['request']
    # nothing asked: the furthest step the dossier reached, whose record is sent again when the page may not hold it
    assert seen['next']['after6'] == {'do': None, 'last': {'step': 6, 'state': 'done'}}
    assert seen['next']['end'] == {'do': None, 'last': {'step': 10, 'state': 'done'}}
    assert seen['next']['7-approved'] == {'do': 'continue', 'step': 7, 'title': 'القرار', 'approved': True}


def test_each_step_has_a_record_for_its_tab(ran):
    _, _, seen = ran
    v = seen['views']
    assert [v[n]['title'] for n in range(1, 11)] == ['القراءة', 'المكرر', 'الصفحات المصوّرة', 'التقسيم', 'التجميع', 'الفحص', 'القرار',
                                                     'التصحيح وبناء الناقص', 'الملف الإلكتروني', 'التقرير']
    assert all(v[n]['state'] == 'done' and v[n]['headline'] and v[n]['numbers'] for n in range(1, 11))
    numbers = lambda n: {x['label']: x['value'] for x in v[n]['numbers']}          # noqa: E731
    assert numbers(1) == {'الملفات المستلمة': 2, 'الصفحات': 47, 'صفحات بلا نص': 21, 'الإشارات المرجعية': 6}
    assert v[1]['headline'] == 'قُرئ ما استُلم: ملفان، 47 صفحةً، منها 21 صفحةً بلا نص.'            # formal Arabic counts, the base program's rule
    assert v[2]['headline'] == 'استُبعد ما ورد مرتين: كتلة واحدة (10 صفحات)، وبقيت 37 صفحةً.'
    assert numbers(2)['كتل مكررة استُبعدت'] == 1 and numbers(2)['صفحاتها'] == 10 and numbers(2)['الصفحات الباقية'] == 37
    assert v[2]['tables'][0]['rows'][0][0] == '30–39' and v[2]['tables'][0]['rows'][0][3].startswith('20–29')
    assert numbers(3)['بقيت بلا نص'] == 0 and v[3]['alerts'][0]['tone'] == 'ok'
    assert numbers(4)['المستندات'] == 21 and len(v[4]['tables'][0]['rows']) == 21 and numbers(4)['صفحات تُركت'] == 6
    assert any('جدول محتويات' in r[1] for r in v[4]['tables'][1]['rows'])           # the program's reason, in the page's language
    assert numbers(5)['الصفحات المطابقة لأصلها'] == '٣١ من ٣١' and v[5]['tree'] and v[5]['tree'][0]['name'].startswith('Module')
    assert numbers(7)['المهام المنجزة'] == '٥ من ٥'                                 # a count in words: the digits the page writes its numbers in
    assert numbers(6)['الملاحظات'] == 4 and numbers(6)['حرجة'] == 1 and v[6]['tables'][0]['rows'][0][0] == 'حرجة'
    assert numbers(9)['ملفات التسلسل'] == 23 and 'راسبة' in numbers(9)['eCTD 3.2.2: قواعد النجاح/الرسوب']
    assert any(t['title'].startswith('eCTD 4.0') for t in v[9]['tables'])
    assert numbers(10)['المستندات'] == 21 and v[10]['tables'][0]['rows']
    pi = next(t['rows'] for t in v[8]['tables'] if t['title'] == 'معلومات المستحضر')   # each document by its Arabic name; its language in its column
    assert pi and all(r[0] in driver.PI_AR.values() and r[1] in ('الإنجليزية', 'العربية') for r in pi)
    assert all(v[n].get('look') for n in (1, 2, 3, 4, 5, 6, 8, 9))                   # what he is asked to look at before «التالي»
    for n in range(1, 11):                                                          # no folder of this machine reaches the page
        assert '/tmp/' not in json.dumps(v[n], ensure_ascii=False) and len(json.dumps(v[n], ensure_ascii=False).encode()) < driver.MOST_BYTES


def test_the_first_assessment_stays_as_step_7_left_it(ran, tmp_path):
    """Tab 7 shows the first assessment he approved. The later steps add to the model (a document written, an item left to him):
    the step's record made again then is still the assessment of its own time — until step 7 itself is his to hand over again."""
    d, _, seen = ran
    x = tmp_path / 's-test-1-later'
    shutil.copytree(d, x)
    kept = seen['views'][7]['assessment']
    assert json.loads((x / 'assessed.json').read_text(encoding='utf-8')) == kept
    m = json.loads((x / 'work' / 'model-page.json').read_text(encoding='utf-8'))
    m['assessment']['counts']['make'], m['assessment']['counts']['provide'] = 0, 99
    (x / 'work' / 'model-page.json').write_text(json.dumps(m, ensure_ascii=False), encoding='utf-8')
    again = record(x, 7)
    assert again['assessment'] == kept and {n['label']: n['value'] for n in again['numbers']} == {n['label']: n['value'] for n in seen['views'][7]['numbers']}
    st = json.loads((x / 'steps.json').read_text(encoding='utf-8'))
    assert driver.take_back(x, st, 6) == [7, 8, 9, 10] and not (x / 'assessed.json').exists()      # step 6 again: the assessment is made anew


def test_the_first_assessment_waits_for_his_review(ran):
    _, _, seen = ran
    need = seen['views']['7-needs']
    assert need['state'] == 'needs' and need['held'] and need['headline'] == 'ينتظر مراجعتك.'
    a = need['assessment']
    assert {x['label'] for x in a['type']} >= {'الدولة', 'نوع الطلب', 'نوع التسجيل'}
    assert a['counts']['provide'] > 0 and a['counts']['make'] > 0 and a['counts']['exempt'] > 0
    items = {i['slot']: i for g in a['groups'] for i in g['items']}
    assert items['M1-01']['tri'] == 'make' and items['M1-01'].get('choice') is None and items['M1-01']['open'] is True
    assert sum(a['counts'].values()) == len(items) + len(a['exempt']) + a['exempt_more']      # every counted item is shown
    assert a['exempt'] and all(x['why'] for x in a['exempt']) and sum(x['n'] for x in a['provide_by']) == a['counts']['provide']
    assert need['questions'] and need['questions'][0]['options'] and need['questions'][0]['state'] == 'open'
    assert any(x['tone'] == 'ask' for x in need['alerts'])
    # his word on two items and a question; an approval of an assessment he did not see is not taken
    assert seen['said_old']['choices'] == 2 and seen['said_old']['answers'] == 1 and seen['said_old']['approved'] is False
    ch = seen['views']['7-choices']
    items = {i['slot']: i for g in ch['assessment']['groups'] for i in g['items']}
    assert ch['state'] == 'needs' and items['M1-02']['tri'] == 'have' and items['M1-02']['choice'] == 'have' and items['M1-01']['tri'] == 'provide'
    assert ch['questions'][0]['state'] == 'answered' and ch['questions'][0]['answer']
    assert seen['said'] == {'answers': 0, 'choices': 0, 'remarks': 0, 'approved': True, 'resumed': False, 'later': 0, 'refused': []}   # nothing given twice
    done = seen['views'][7]
    assert done['state'] == 'done' and [r[1] for r in done['tables'][0]['rows']] == ['اكتمل'] * 5
    assert any(t['title'] == 'القرارات وأسبابها' and t['rows'] for t in done['tables'])
    case = [r[1] for t in done['tables'] if t['title'] == 'القرارات وأسبابها' for r in t['rows']
            if r[1].split(':')[0] in ('نوع الطلب', 'نوع التسجيل', 'التسويق')]
    assert case and not any(re.search('[A-Za-z]', x) for x in case)                 # the case in the base program's Arabic words, never its codes


def test_claudes_decisions_show_in_the_earlier_tabs(ran):
    """After the decisions the cut, the folder and the findings are other: their records are made again."""
    _, _, seen = ran
    assert seen['closed7'] == {'step': 7, 'state': 'done', 'records_again': [4, 5, 6]}
    before, after = seen['views'][4], seen['views']['4-after']
    assert not any(r[5] == 'قرار' for r in before['tables'][0]['rows']) and any(r[5] == 'قرار' for r in after['tables'][0]['rows'])
    assert 'بقرار من Claude' in after['headline']
    six = {x['label']: x['value'] for x in seen['views']['6-after']['numbers']}
    assert six['الملاحظات'] == 5 and 'أضافها Claude' in seen['views']['6-after']['headline']


def test_his_sheets_and_remarks_reach_claude_as_his_word(ran):
    d, w, seen = ran
    said = json.loads((w.root / 'intake.json').read_text(encoding='utf-8'))
    assert said['submission'] == 'new' and said['registration'] == 'imported' and said['manufacturer'].startswith('Example Pharma')
    assert said['product']['substances'][0]['maker'].startswith('Example Actives') and said['company']['name_ar'] == COMPANY['name_ar']
    assert said['remarks'] == {'الخطوة 4 (التقسيم)': 'الملحق الأول يتبع 3.2.S.2.3.'}
    part = seen['brief'].split('WHAT THE OWNER SAID (his word')[1].split("EDA'S MODULE 1")[0]
    assert 'Example Actives Ltd.' in part and 'الملحق الأول يتبع 3.2.S.2.3.' in part and 'Box of 3 blisters' in part
    assert seen['new']['seal'] is None and seen['new']['uploads'] == 1            # no consent in the sheet: no seal
    # a sheet he changed before Claude's decisions began is his word as he left it (his remarks kept); after, it is refused
    code, out = seen['sheets']
    assert code == 0 and json.loads(out) == {'sheet': SHEET['id'], 'seal': None}
    assert said['product']['notes'] == NOTE_AFTER and NOTE_AFTER in part
    code, out = seen['sheets_late']
    assert code == 2 and 'REFUSED' in out and 'بعد أن بدأ القرار' not in json.dumps(said, ensure_ascii=False)
    assert json.loads((d / 'inputs.json').read_text(encoding='utf-8'))['sheet']['notes'] == NOTE_AFTER


def test_step_eight_is_the_programs_part_then_claudes(ran):
    _, _, seen = ran
    run8, done8 = seen['views']['8-running'], seen['views'][8]
    assert run8['state'] == 'running' and any('يكتب Claude الآن' in a['text'] for a in run8['alerts']) and run8['tables'][2]['rows']
    n = {x['label']: x['value'] for x in done8['numbers']}
    assert done8['state'] == 'done' and n['تصحيحات داخل المستندات'] == 1 and n['وثائق معلومات المستحضر'] == 3 and n['لم تُكتب بعد'] > 0


def test_a_gap_left_in_a_written_document_is_said_in_words(ran, tmp_path):
    """A company document written while its pages lack a fact keeps that gap as the build tool takes it ({what, why, ar}); the
    tab's row says it in its formal Arabic words — never the record's raw form — beside what still waits for his signature."""
    from test_desk_build import COUNTRIES
    _, _, seen = ran
    c = tmp_path / 's-test-1-gap'
    shutil.copytree(seen['at8'], c)
    answers = tmp_path / 'countries.json'
    answers.write_text(json.dumps(COUNTRIES, ensure_ascii=False), encoding='utf-8')
    code, out = bt(c / 'work', 'write', 'M1-15', '@' + str(answers))
    assert code == 0 and 'gaps left in it (1)' in out, out
    row = next(r for r in record(c, 8)['tables'][2]['rows'] if r[1] == 'قائمة الدول')
    assert row[2] == 'كُتب، ينتظر توقيعك وختمك' and row[3] == 'فراغات تكملها: ' + COUNTRIES['gaps'][0]['ar']


def test_step_eight_waits_for_a_choice_only_he_makes(ran, tmp_path):
    """The writing of a company document that turns on a choice of his (the build tool's `ask`): step 8 waits with the question
    in its record, his answer and his go-ahead reach it once, an older go-ahead is not taken, and the item is then written with
    his choice where it stands. The base program's build stage is not run again for it — it starts its list anew, and a document
    written before the wait would be gone. The step is closed neither over his choice nor over a written document the eCTD step
    would not take. On a copy of the dossier as it was after the program's part of step 8."""
    from dossier_engine.combined import build as build_tool
    from test_desk_build import COUNTRIES, S_OPTION
    _, _, seen = ran
    c = seen['at8']
    work = c / 'work'
    code, out = drv('hold', c, 8)
    assert code == 2 and 'REFUSED' in out                                       # nothing asked of him: nothing to wait for
    for name, v in (('countries', COUNTRIES), ('option', S_OPTION)):
        (tmp_path / f'{name}.json').write_text(json.dumps(v, ensure_ascii=False), encoding='utf-8')
    code, out = bt(work, 'write', 'M1-15', '@' + str(tmp_path / 'countries.json'))            # a document written before the question
    assert code == 0, out
    rec = json.loads((work / 'build.json').read_text(encoding='utf-8'))
    it = next(x for x in rec['items'] if x['req'] == 'S-15')
    q = 'ما طريقة تقديم هذه البيانات لهذا المصنّع؟'
    code, out = bt(work, 'ask', it['item'], q, 'DMF', 'CEP', 'كاملة في 3.2.S')
    assert code == 0 and 'asked:' in out, out
    code, out = drv('hold', c, 8)
    assert code == 0 and 'waits for him' in out, out
    v = record(c, 8)
    qid = 'q' + hashlib.sha1(('build:' + it['item']).encode('utf-8')).hexdigest()[:8]
    assert v['state'] == 'needs' and v['held'] and v['headline'] == 'ينتظر مراجعتك.' and any(a['tone'] == 'ask' for a in v['alerts'])
    assert [(x['id'], x['item'], x['state'], [o['value'] for o in x['options']]) for x in v['questions']] == \
        [(qid, q, 'open', ['DMF', 'CEP', 'كاملة في 3.2.S'])]
    row = lambda v, name: next(r for r in v['tables'][2]['rows'] if r[1] == name)         # noqa: E731
    assert row(v, 'بيان طريقة تقديم المادة الفعالة')[2] == 'ينتظر اختيارك'
    assert qid not in [x['id'] for x in record(c, 7)['questions']]             # step 7's questions are the values to confirm
    assert json.loads(drv('next', c)[1]) == {'do': None, 'last': {'step': 8, 'state': 'needs'}}      # it waits: nothing for the session to do
    doc = json.loads((c / 'page-run.json').read_text(encoding='utf-8'))
    doc['answers'] = dict(doc.get('answers') or {}, **{qid: 'CEP'})
    doc['resumed'] = {'8': {'held': 'an-older-wait', 'at': '2026-12-03T11:00:00.000Z'}}
    (c / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    got = json.loads(drv('said', c, c / 'page-run.json')[1])
    assert got['answers'] == 1 and got['resumed'] is False and not got['refused']
    v = record(c, 8)
    assert v['state'] == 'needs' and v['questions'][0]['state'] == 'answered' and v['questions'][0]['answer'] == 'CEP'
    doc['resumed'] = {'8': {'held': v['held'], 'at': '2026-12-03T11:01:00.000Z'}}
    (c / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    got = json.loads(drv('said', c, c / 'page-run.json')[1])
    assert got == {'answers': 0, 'choices': 0, 'remarks': 0, 'approved': False, 'resumed': True, 'later': 0, 'refused': []}
    assert json.loads(drv('next', c)[1]) == {'do': 'continue', 'step': 8, 'title': 'التصحيح وبناء الناقص', 'resumed': True,
                                             'chosen': {it['item']: 'CEP'}}      # what he chose, for the item it is written with
    assert json.loads(drv('said', c, c / 'page-run.json')[1])['resumed'] is False            # his go-ahead is taken once
    v = record(c, 8)                                                            # he chose: no longer waiting for him, and not written yet
    assert v['state'] == 'running' and row(v, 'بيان طريقة تقديم المادة الفعالة')[2:] == ['لم يُكتب بعد', 'اخترت: «CEP» — يكتبه Claude.']
    assert row(v, 'قائمة الدول')[2].startswith('كُتب') and not any(a['tone'] == 'ask' for a in v['alerts'])
    code, out = drv('close', c, 8)
    assert code == 2 and 'he chose' in out, out                                 # never closed over his choice
    code, out = bt(work, 'write', it['item'], '@' + str(tmp_path / 'option.json'))            # with his choice, where the item stands
    assert code == 0 and 'written:' in out, out
    code, out = drv('close', c, 8)
    assert code == 2 and 'finish' in out, out                                   # written, and not handed to the eCTD step
    w = Work(work)
    for n, x in enumerate(json.loads((work / 'build.json').read_text(encoding='utf-8'))['items'], 1):
        if x['state'] == 'to do':
            build_tool.cmd_cannot(w, f'#{n}', 'لا تذكر صفحات الملف ما يلزم لكتابته؛ تقدّمه الشركة.')
    code, out = bt(work, 'finish')
    assert code == 0, out
    assert drv('close', c, 8)[0] == 0
    v = record(c, 8)
    assert v['state'] == 'done' and all(row(v, name)[2].startswith('كُتب') for name in ('قائمة الدول', 'بيان طريقة تقديم المادة الفعالة'))
    taken = json.loads((work / 'built.json').read_text(encoding='utf-8'))
    assert {b['req'] for b in taken} == {'M1-15', 'S-15'}                       # the one written before the wait reaches the eCTD step too


def test_the_results_and_the_package_reach_the_report_tab(ran, tmp_path):
    """Step 10's results go to the page's store by the driver's own list — each result's file, a Word file inside a valid PDF
    with where its own bytes are in it, in calls of 25 at most — and the upload calls' own lines give each file its asset: the
    record gives the page every result by its own file's asset, never one file under another's title, with the submission
    package as the base program cuts it. Step 10 run again: nothing of the run before it is shown as this run's, a file that
    did not change is not uploaded again, and one that changed gets its new asset (the old one said, to delete). The asset
    ids here are made up (no store in this test)."""
    import pikepdf
    d, w, seen = ran
    early = seen['views'][10]                                                     # the record right after the run: nothing is the page's yet
    assert not early.get('files') and 'package' not in early and any(a['tone'] == 'note' and 'تُرفع نتائج هذا التشغيل' in a['text'] for a in early['alerts'])
    up = json.loads((d / 'summary.json').read_text(encoding='utf-8'))['upload']
    word, pdfs = [x for x in up if x['file'].endswith('.docx')], [x for x in up if x['file'].endswith('.pdf')]
    assert word and pdfs
    code, out = drv('results', d)
    assert code == 0, out
    plan = json.loads(out)
    files = [f for call in plan['upload'] for f in call]
    carrying = [f for f in files if Path(f).parent == d / 'carry']
    assert all(len(call) <= 25 for call in plan['upload']) and plan['in_the_store'] == 0 and plan['too_big'] == []
    assert len(carrying) == len(word) and set(files) - set(carrying) == {x['file'] for x in pdfs}
    index = json.loads((d / 'carry' / 'index.json').read_text(encoding='utf-8'))
    of = {}                                                                       # a Word result's file → its carrying PDF
    for x in word:
        raw = Path(x['file']).read_bytes()
        name = 'c-' + hashlib.sha256(raw).hexdigest()[:16] + '.pdf'
        m, pdf = index[name], (d / 'carry' / name).read_bytes()
        assert m == {'filename': Path(x['file']).name, 'offset': m['offset'], 'length': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}
        assert pdf[m['offset']:m['offset'] + m['length']] == raw                  # the file's own bytes, as they are
        with pikepdf.open(d / 'carry' / name) as doc:                             # and a PDF a reader opens
            assert len(doc.pages) == 1
        of[x['file']] = str(d / 'carry' / name)
    ids = {f: f'{n:032x}' for n, f in enumerate(files, 1)}
    line = lambda f, n=None: f'- "{f}" ({n or Path(f).stat().st_size} bytes, application/pdf) → "/_blob/{ids[f]}" (id {ids[f]})'    # noqa: E731
    said = d / 'upload-lines.txt'
    said.write_text(f'Assets uploaded: 2 of 2 files.\n{line(files[0])}\n- "/somewhere/else.pdf" (10 bytes, application/pdf) → "/_blob/{"f" * 32}" (id {"f" * 32})\n',
                    encoding='utf-8')
    code, out = drv('uploaded', d, said)                                          # a file that is no result's: nothing is kept
    assert code == 1 and 'REFUSED' in out and 'else.pdf' in out and not (d / 'uploaded.json').exists()
    said.write_text(line(files[0], Path(files[0]).stat().st_size + 1), encoding='utf-8')
    code, out = drv('uploaded', d, said)                                          # a size that is not the file's
    assert code == 1 and 'upload it again' in out and not (d / 'uploaded.json').exists()
    first, rest = files[:3], files[3:]
    said.write_text('Assets uploaded: 3 of 3 files are now stored in the artifact.\n' + '\n'.join(map(line, first)), encoding='utf-8')
    code, out = drv('uploaded', d, said)                                          # the first call's lines, as the tool printed them
    assert code == 0 and json.loads(out) == {'placed': 3, 'left': rest, 'delete': []}, out
    said.write_text(json.dumps({(Path(f).name if f == carrying[0] else f): ids[f] for f in rest}), encoding='utf-8')
    code, out = drv('uploaded', d, said)                                          # the rest as a JSON object; a bare name that is one file's
    assert code == 0 and json.loads(out) == {'placed': len(up), 'left': [], 'delete': []}, out
    assert not any(Path(f).exists() for f in carrying)
    code, out = wk('package', w.root)
    assert code == 0, out
    parts = json.loads(out[out.find('{'):])['upload']
    (d / 'parts.json').write_text(json.dumps({Path(f).name: f'{n:032x}' for n, f in enumerate(parts, 5000)}), encoding='utf-8')
    code, out = wk('packaged', w.root, d / 'parts.json')
    assert code == 0, out
    v = record(d, 10)
    shown = {f['title']: f for f in v['files']}
    assert len(shown) == len(up) and all(f.get('group') for f in shown.values())
    for x in pdfs:
        assert shown[x['title']]['asset'] == ids[x['file']] and 'carry' not in shown[x['title']]     # each title, its own file
    for x in word:
        assert shown[x['title']]['asset'] == ids[of[x['file']]] and shown[x['title']]['carry'] == index[Path(of[x['file']]).name]
    assert not any('تُرفع' in a['text'] for a in v['alerts'])
    outs = v['package']['outputs']
    assert {o['key'] for o in outs} >= {'zip', 'ctd_zip'} and all(o['filename'].endswith('.zip') and o['sha256'] and o['parts'] for o in outs)
    assert all(set(x) == {'asset', 'offset', 'length', 'sha256'} for o in outs for x in o['parts'])
    assert sum(x['length'] for x in outs[0]['parts']) == outs[0]['bytes']
    assert '/tmp/' not in json.dumps(v, ensure_ascii=False) and len(json.dumps(v, ensure_ascii=False).encode()) < driver.MOST_BYTES
    # step 10 again (on a copy: the other tests keep this dossier as it is)
    c = tmp_path / 's-test-1-again'
    shutil.copytree(d, c)
    time.sleep(1.1)                                                               # the package's time is kept to the second
    code, out = drv('run', c, 10)
    assert code == 0, out
    again = record(c, 10)
    assert not again.get('files') and 'package' not in again and any('تُرفع نتائج هذا التشغيل' in a['text'] for a in again['alerts'])
    plan = json.loads(drv('results', c)[1])
    changed = [f for call in plan['upload'] for f in call]
    assert changed and plan['in_the_store'] == len(up) - len(changed) > 0         # the reports are written anew; the documents are the same
    was = json.loads((c / 'uploaded.json').read_text(encoding='utf-8'))
    new = {f: f'{n:032x}' for n, f in enumerate(changed, 9000)}
    said = c / 'upload-lines.txt'
    said.write_text(json.dumps(new), encoding='utf-8')
    got = json.loads(drv('uploaded', c, said)[1])
    now = json.loads((c / 'uploaded.json').read_text(encoding='utf-8'))
    assert got['placed'] == len(up) and got['left'] == [] and len(got['delete']) == len(changed)
    assert set(got['delete']) == {v['asset'] for v in was.values()} - {v['asset'] for v in now.values()}
    v2 = record(c, 10)
    shown2 = {f['title']: f['asset'] for f in v2['files']}
    assert len(shown2) == len(up) and set(new.values()) <= set(shown2.values()) and not set(got['delete']) & set(shown2.values())
    assert 'package' not in v2 and any('تُرفع حزمة التقديم' in a['text'] for a in v2['alerts'])     # the package of the run before it is not this run's


def test_his_sheet_changed_before_the_decisions_is_his_word(tmp_path):
    """On a dossier that has not begun: the sheet he changed replaces the earlier one in his word to Claude, and his remarks
    said before stay; a paper without a product sheet is refused."""
    d = tmp_path / 'd'
    inputs = tmp_path / 'inputs.json'
    inputs.write_text(json.dumps({'sheet': SHEET, 'company': COMPANY, 'run': {}}, ensure_ascii=False), encoding='utf-8')
    assert drv('new', d, inputs)[0] == 0
    run = tmp_path / 'run.json'
    run.write_text(json.dumps({'remarks': {'1': 'ملف التحليل يُضاف لاحقًا.', '99': 'لا خطوة بهذا الرقم.'}}, ensure_ascii=False), encoding='utf-8')
    assert json.loads(drv('said', d, run)[1])['remarks'] == 1                   # a remark is a step's
    other = dict(SHEET, registration='local', packs=['Box of 1 blister x 10 tablets'])
    inputs.write_text(json.dumps({'sheet': other, 'company': dict(COMPANY, name_en='Example Pharma Co.'), 'run': {}}, ensure_ascii=False), encoding='utf-8')
    assert drv('sheets', d, inputs)[0] == 0
    said = json.loads((d / 'work' / 'intake.json').read_text(encoding='utf-8'))
    assert said['registration'] == 'local' and said['product']['packs'] == ['Box of 1 blister x 10 tablets']
    assert said['company']['name_en'] == 'Example Pharma Co.' and said['remarks'] == {'الخطوة 1 (القراءة)': 'ملف التحليل يُضاف لاحقًا.'}
    inputs.write_text(json.dumps({'company': COMPANY}, ensure_ascii=False), encoding='utf-8')
    assert drv('sheets', d, inputs)[0] == 1 and json.loads((d / 'work' / 'intake.json').read_text(encoding='utf-8')) == said
    # a remark he emptied in the page is no longer said to Claude; said twice, nothing is given twice
    run.write_text(json.dumps({'remarks': {'1': '', '2': 'الصفحات 30–39 ليست تكرارًا.'}}, ensure_ascii=False), encoding='utf-8')
    assert json.loads(drv('said', d, run)[1])['remarks'] == 2
    assert json.loads((d / 'work' / 'intake.json').read_text(encoding='utf-8'))['remarks'] == {'الخطوة 2 (المكرر)': 'الصفحات 30–39 ليست تكرارًا.'}
    assert json.loads(drv('said', d, run)[1])['remarks'] == 0
    run.write_text(json.dumps({'remarks': {'2': '  '}}, ensure_ascii=False), encoding='utf-8')
    assert json.loads(drv('said', d, run)[1])['remarks'] == 1
    assert 'remarks' not in json.loads((d / 'work' / 'intake.json').read_text(encoding='utf-8'))


def test_the_pages_documents_are_taken_as_the_store_saved_them(tmp_path):
    """The session reads the page's documents into <dir>/store, each a file named by the document's id: `page` says what this
    wake does with them — `new` at a dossier's first request, `sheets` when he changed a sheet before the decisions began,
    nothing otherwise — and his two sheets are read from the store again at every wake until then."""
    d = tmp_path / 's-made-1'
    store = d / 'store'
    sheet = {k: v for k, v in SHEET.items() if k != 'id'}                       # in the store a document's id is its name, not a field
    company = {k: v for k, v in COMPANY.items() if k != 'id'}

    def put(coll, name, doc):
        f = store / coll / f'{name}.json'
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')

    def page(at=d, sid='s-made-1'):
        return json.loads(drv('page', at, sid)[1])

    code, out = drv('page', d, 's-made-1')
    assert code == 1 and 'collection runs' in out                              # nothing read from the store yet
    run = {'sheet': 's-made-1', 'company': 'c-made-1', 'asked': {'1': {'id': 'r-1', 'at': '2026-12-03T10:00:00.000Z'}}}
    put('runs', 's-made-1', run)
    assert page() == {'run': str(store / 'runs' / 's-made-1.json'), 'then': None, 'inputs': None, 'get': ['sheets/s-made-1', 'companies/c-made-1']}
    put('sheets', 's-made-1', sheet)
    assert page()['get'] == ['companies/c-made-1']
    put('companies', 'c-made-1', company)
    said = page()
    assert said['then'] == 'new' and said['get'] == [] and said['inputs'] == str(d / 'page-inputs.json')
    inputs = json.loads(Path(said['inputs']).read_text(encoding='utf-8'))
    assert inputs == {'sheet': dict(sheet, id='s-made-1'), 'company': dict(company, id='c-made-1'), 'run': run}
    assert drv('new', d, said['inputs'])[0] == 0
    assert json.loads((d / 'steps.json').read_text(encoding='utf-8'))['sheet'] == 's-made-1'
    assert drv('said', d, said['run'])[0] == 0 and json.loads(drv('next', d)[1])['request'] == 'r-1'
    # the next wake: his sheets are read from the store again; as they were, nothing is done with them
    assert page()['get'] == ['sheets/s-made-1', 'companies/c-made-1']
    put('sheets', 's-made-1', sheet)
    put('companies', 'c-made-1', company)
    assert page() == {'run': str(store / 'runs' / 's-made-1.json'), 'then': None, 'inputs': None, 'get': []}
    # he changed his product sheet before the decisions began: his word as he left it
    put('sheets', 's-made-1', dict(sheet, packs=['Box of 1 blister x 10 tablets']))
    put('companies', 'c-made-1', company)
    said = page()
    assert said['then'] == 'sheets' and drv('sheets', d, said['inputs'])[0] == 0
    assert json.loads((d / 'work' / 'intake.json').read_text(encoding='utf-8'))['product']['packs'] == ['Box of 1 blister x 10 tablets']
    # once the decisions began they stand on the sheets as they were: the sheets are not asked for
    st = json.loads((d / 'steps.json').read_text(encoding='utf-8'))
    st['steps']['7'] = {'state': 'running'}
    (d / 'steps.json').write_text(json.dumps(st), encoding='utf-8')
    assert page() == {'run': str(store / 'runs' / 's-made-1.json'), 'then': None, 'inputs': None, 'get': []}
    # a dossier whose run names no company sheet
    e = tmp_path / 's-made-2'
    store = e / 'store'
    put('runs', 's-made-2', {'sheet': 's-made-2'})
    assert page(e, 's-made-2')['get'] == ['sheets/s-made-2']
    put('sheets', 's-made-2', sheet)
    said = page(e, 's-made-2')
    assert said['then'] == 'new' and json.loads(Path(said['inputs']).read_text(encoding='utf-8'))['company'] is None
    assert drv('new', e, said['inputs'])[0] == 0 and 'company' not in json.loads((e / 'work' / 'intake.json').read_text(encoding='utf-8'))


def same(a, b, keys):
    return [{k: x.get(k) for k in keys} for x in a] == [{k: x.get(k) for k in keys} for x in b]


def test_the_dossier_is_the_base_programs(ran, gate):  # noqa: F811
    """Step by step, the same dossier as the base program run straight through by the desk's worker: the cut, the pages left
    out, the findings, the corrections, the sequence's leaves and its validation, the CTD copy, the review's counts."""
    _, w, seen = ran
    base, _ = gate
    load = lambda x, name: json.loads((x.root / name).read_text(encoding='utf-8'))          # noqa: E731
    assert same(load(w, 'plan.json')['docs'], load(base, 'plan.json')['docs'], ('path', 'ctd', 'title', 'pages', 'by'))
    assert load(w, 'plan.json')['removed'] == load(base, 'plan.json')['removed']
    assert same(load(w, 'findings.json'), load(base, 'findings.json'), ('rule', 'severity', 'text', 'where', 'action', 'by'))
    assert {k: (v['page'], v['edits']) for k, v in load(w, 'fixed.json')['docs'].items()} == \
        {k: (v['page'], v['edits']) for k, v in load(base, 'fixed.json')['docs'].items()}
    assert same(load(w, 'ectd.json')['leaves'], load(base, 'ectd.json')['leaves'], ('code', 'folder', 'file', 'title', 'pages', 'doc'))
    assert load(w, 'ectd.json')['validation'] == load(base, 'ectd.json')['validation']
    assert same(load(w, 'validation.json'), load(base, 'validation.json'), ('rule', 'kind', 'ok'))
    assert load(w, 'ectd40.json')['validation'] == load(base, 'ectd40.json')['validation']
    assert [m['id'] for m in load(w, 'ctdzip.json')['required_missing']] == [m['id'] for m in load(base, 'ctdzip.json')['required_missing']]
    assert load(w, 'review.json')['counts'] == load(base, 'review.json')['counts']
    assert all((w.report / n).stat().st_size > 1000 for n in ('ctd-report.pdf', 'ctd-report.docx', 'ectd-report.pdf', 'ectd-report.docx'))
    print(f'\nstep by step: {seen["took"]:.0f} s for the ten steps')


def test_a_step_run_again_takes_back_the_steps_after_it(ran, tmp_path):
    """Run again without touching the dossier's own work: the gate's record alone, on a copy."""
    d, _, _ = ran
    copy = tmp_path / 'again'
    (copy / 'work').mkdir(parents=True)
    (copy / 'views').mkdir()
    for n in range(1, 11):
        (copy / 'views' / f'{n}.json').write_text('{}', encoding='utf-8')
    (copy / 'work' / 'decide.json').write_text('{"finished": true}', encoding='utf-8')
    (copy / 'work' / 'dossier.json').write_text('{"plan": []}', encoding='utf-8')
    w, item = driver.wmod(), 'مدة الصلاحية'
    his = {'value': '24 شهرًا', 'at': '2026-12-03T10:05:00Z'}                    # an answer of his, applied in the decisions that stand
    state = copy / 'work' / 'desk' / 'state.json'
    state.parent.mkdir()
    state.write_text(json.dumps({'log': [], 'answers': {w.qid(item): dict(his, applied=True, note='كُتبت في النشرة.', applied_at='2026-12-03T10:20:00Z')}},
                                ensure_ascii=False), encoding='utf-8')
    answers = lambda: json.loads(state.read_text(encoding='utf-8'))['answers']    # noqa: E731
    st = json.loads((d / 'steps.json').read_text(encoding='utf-8'))
    assert driver.take_back(copy, st, 4) == [5, 6, 7, 8, 9, 10]                  # the cut again: the pages are the same pages
    assert answers()[w.qid(item)]['applied'] is True                            # and the decisions stand, his answer applied in them
    assert (copy / 'work' / 'decide.json').exists() and not (copy / 'views' / '5.json').exists() and (copy / 'views' / '4.json').exists()
    assert all(st['steps'][str(k)]['state'] == 'waiting' for k in range(5, 11)) and st['steps']['3']['state'] == 'done'
    assert driver.gate(st, 6) and driver.gate(st, 5) is None
    assert driver.take_back(copy, st, 1) == [2, 3, 4]                           # the reading again: Claude's decisions set aside
    assert not (copy / 'work' / 'decide.json').exists() and not (copy / 'work' / 'dossier.json').exists()
    assert len(list((copy / 'work').glob('before-*/decide.json'))) == 1
    # his answer stands as his word, and is applied in no decision now: when the decisions made anew ask the same question, it
    # reads «answered» — his value to write into them — never «applied» with the line of the decisions that are gone
    assert answers() == {w.qid(item): his}
    (copy / 'work' / 'dossier.json').write_text(json.dumps({'report': {'to_confirm': [[item, '36 شهرًا', 'ورد في الملف قيمتان.']]}}, ensure_ascii=False),
                                               encoding='utf-8')
    q = w.questions(copy / 'work', w.load(copy / 'work'))[0]
    assert (q['id'], q['state'], q['answer'], q['note']) == (w.qid(item), 'answered', '24 شهرًا', None)


def test_a_failed_step_is_said_plainly(tmp_path):
    d = tmp_path / 'empty'
    inputs = tmp_path / 'inputs.json'
    inputs.write_text(json.dumps({'sheet': SHEET, 'company': None, 'run': {}}, ensure_ascii=False), encoding='utf-8')
    assert drv('new', d, inputs)[0] == 0
    code, out = drv('run', d, 1)                                               # nothing received
    assert code == 2
    v = record(d, 1)
    assert v['state'] == 'failed' and v['fault'] == 'لا ملفات في المجلد الوارد، فلم يُقرأ شيء.' and v['headline'] == v['fault']
    assert drv('run', d, 2)[0] == 2                                            # and the next step does not start


def bare(tmp_path, name='d'):
    """A dossier that has not begun, and its run document as the page keeps it."""
    d = tmp_path / name
    inputs = tmp_path / f'{name}-inputs.json'
    inputs.write_text(json.dumps({'sheet': SHEET, 'company': None, 'run': {}}, ensure_ascii=False), encoding='utf-8')
    assert drv('new', d, inputs)[0] == 0
    return d, {'sheet': SHEET['id']}


def test_a_failure_before_the_step_began_answers_his_request(tmp_path):
    """A file of his could not be fetched: the step never began, and the failure is still his request's result. Its tab shows it
    (the page shows a record only of his last request), and the same request is not handed out again; pressed again, it is a
    new request."""
    d, doc = bare(tmp_path)
    assert ask(d, doc, 1)['request'] == 'r-1-0'
    assert drv('fail', d, 1, 'تعذّر إحضار ملفين من المجلد: اجعل مشاركة المجلد بالرابط ثم اضغط «أعد المحاولة».')[0] == 0
    v = record(d, 1)
    assert v['state'] == 'failed' and v['request'] == 'r-1-0' and v['fault'].startswith('تعذّر إحضار ملفين') and v['headline'] == v['fault']
    assert json.loads(drv('next', d)[1]) == {'do': None, 'last': {'step': 1, 'state': 'failed'}}
    nx = ask(d, doc, 1)                                                         # «أعد المحاولة»
    assert nx['do'] == 'run' and nx['step'] == 1 and nx['request'] == 'r-1-1' and nx['refused'] is None
    code, out = drv('fail', d, 99, 'لا خطوة بهذا الرقم.')
    assert code == 1 and '1–10' in out
    assert '99' not in json.loads((d / 'steps.json').read_text(encoding='utf-8'))['steps']       # and no step is made up for it


def test_a_dossier_whose_folder_is_gone_is_not_pretended(tmp_path):
    """The dossier's folder lives on the session's machine. When it is gone and he had handed over past the reading, the
    program does not begin a dossier under his old requests, as if the steps he saw were still there: `page` says so, nothing is
    made, and the reading is his to ask again. Once he does, the page has withdrawn the later requests, and it is a new dossier."""
    d = tmp_path / 's-made-3'
    store = d / 'store'

    def put(coll, name, doc):
        f = store / coll / f'{name}.json'
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')

    at = '2026-12-03T10:00:00.000Z'
    run = {'sheet': 's-made-3', 'reached': 's4', 'asked': {'1': {'id': 'r-1', 'at': at}, '2': {'id': 'r-2', 'at': at}, '3': {'id': 'r-3', 'at': at},
                                                           '4': {'id': 'r-4', 'at': at}, '5': None}}
    put('runs', 's-made-3', run)
    assert json.loads(drv('page', d, 's-made-3')[1]) == {'run': str(store / 'runs' / 's-made-3.json'), 'then': 'lost', 'inputs': None, 'get': [],
                                                         'asked': [2, 3, 4]}
    assert not (d / 'steps.json').exists() and not (d / 'page-inputs.json').exists() and not (d / 'work').exists()
    run['asked'] = {'1': {'id': 'r-1-again', 'at': at}, **{str(k): None for k in range(2, 11)}}      # «أعد القراءة» in the page
    run['reached'] = 's1'
    put('runs', 's-made-3', run)
    assert json.loads(drv('page', d, 's-made-3')[1])['get'] == ['sheets/s-made-3']
    put('sheets', 's-made-3', {k: v for k, v in SHEET.items() if k != 'id'})
    said = json.loads(drv('page', d, 's-made-3')[1])
    assert said['then'] == 'new' and 'asked' not in said
    assert drv('new', d, said['inputs'])[0] == 0 and drv('said', d, said['run'])[0] == 0
    assert json.loads(drv('next', d)[1])['request'] == 'r-1-again'


def test_an_answer_to_a_question_not_asked_now_waits(tmp_path):
    """His answers stay in the page. One whose question the dossier does not ask now — the decisions were set aside by a reading
    made again, or are not made yet — is not a refusal to report to him at every wake: it waits, and is given when asked again
    (the dossier that ran above: his answer at the first assessment)."""
    d, doc = bare(tmp_path)
    doc['answers'] = {'q0a1b2c3d': '24 شهرًا'}
    (d / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    for _ in range(2):                                                          # not taken as given: it waits at each wake
        got = json.loads(drv('said', d, d / 'page-run.json')[1])
        assert got['answers'] == 0 and got['later'] == 1 and got['refused'] == []
    assert json.loads((d / 'steps.json').read_text(encoding='utf-8'))['said']['answers'] == {}


def test_a_step_cut_off_is_run_again_and_one_still_going_is_waited_for(tmp_path):
    """A program's step is one process on the session's machine. Cut off before its end, it would stay «running» for ever — and
    the page gives no button on a running step: `next` says to run it again under the same request. While it is still going,
    `next` says to wait, and a second run of it is refused (two would write over each other). Step 8 cut off inside the
    program's part is the program's to run again, not Claude's part to go on with."""
    d, doc = bare(tmp_path)
    assert ask(d, doc, 1)['request'] == 'r-1-0'
    f = d / 'steps.json'
    st = json.loads(f.read_text(encoding='utf-8'))

    def running(n, pid, **more):
        st['steps'][str(n)] = dict({'state': 'running', 'started': '2026-12-03T10:00:00Z', 'request': doc['asked'][str(n)]['id'], 'pid': pid}, **more)
        f.write_text(json.dumps(st, ensure_ascii=False), encoding='utf-8')

    ended = subprocess.Popen([sys.executable, '-c', 'pass'])
    ended.wait()
    running(1, ended.pid)                                                       # as a run cut off leaves it
    cut = {'do': 'run', 'step': 1, 'title': 'القراءة', 'request': 'r-1-0', 'refused': None, 'interrupted': True}
    assert json.loads(drv('next', d)[1]) == cut
    going = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)', 'driver.py'])     # a run of this program, still going
    other = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)', 'test_steps_driver.py'])   # its number given to another program
    try:
        assert driver.alive(going.pid) and not driver.alive(ended.pid) and not driver.alive(None)
        assert not driver.alive(other.pid) and not driver.alive(os.getpid())    # never another program, never the one that asks
        running(1, other.pid)
        assert json.loads(drv('next', d)[1]) == cut
        running(1, going.pid)
        assert json.loads(drv('next', d)[1]) == {'do': 'wait', 'step': 1, 'title': 'القراءة'}
        code, out = drv('run', d, 1)
        assert code == 2 and 'REFUSED' in out and 'still running' in out
        assert json.loads(f.read_text(encoding='utf-8'))['steps']['1']['pid'] == going.pid      # and nothing of it was touched
    finally:
        for p in (going, other):
            p.kill()
            p.wait()
    assert json.loads(drv('next', d)[1]) == cut
    code, out = drv('run', d, 1)                                                # run again: it ends, with its own result (nothing received)
    assert code == 2 and 'REFUSED' not in out
    s1 = json.loads(f.read_text(encoding='utf-8'))['steps']['1']
    assert s1['state'] == 'failed' and s1['request'] == 'r-1-0' and 'pid' not in s1
    # step 8: cut off inside the program's part, the program's to run again; once its part is done, Claude's to go on with
    st = json.loads(f.read_text(encoding='utf-8'))
    for n in range(1, 8):
        st['steps'][str(n)] = {'state': 'done', 'request': f'r-{n}'}
    doc['asked'] = {str(n): {'id': f'r-{n}', 'at': '2026-12-03T10:00:00.000Z'} for n in range(1, 9)}
    (d / 'run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    running(8, ended.pid)
    assert json.loads(drv('next', d)[1]) == {'do': 'run', 'step': 8, 'title': 'التصحيح وبناء الناقص', 'request': 'r-8', 'refused': None, 'interrupted': True}
    running(8, None, program='2026-12-03T10:10:00Z')
    assert json.loads(drv('next', d)[1]) == {'do': 'continue', 'step': 8, 'title': 'التصحيح وبناء الناقص', 'resumed': False}

