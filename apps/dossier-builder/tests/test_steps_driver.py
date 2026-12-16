"""eBOX step by step (steps/driver.py): the base program one step at a time on the made-up dossier, as a session runs it for the
page's requests — a step only after the one before it, each step's record for its tab, his word from the page (his two sheets,
his remarks, his choices, his approval of the first assessment) given to the base program as it takes it — and, at the end,
the same dossier the base program makes when the desk's worker runs it straight through (tests/test_desk_gate.py). Then the
same dossier on a machine that has nothing of it: what `keep` leaves for the page's store, and `restore` making it again.
Every file, sheet and asset id here is made up."""
import hashlib
import json
import os
import re
import shutil
import signal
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


def keep_j(d, *a):
    """keep's JSON output without the `records` key — the step/room/gaps tabs it re-asserts on every keep (driver._due_records,
    a safety net so a background press never leaves a tab spinning). records is checked on its own in the restore tests."""
    out = json.loads(drv('keep', d, *a)[1])
    out.pop('records', None)
    return out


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


def copy_of(src, to):
    """A copy of a dossier's folder that stands by itself. The build stage's record names its store by its whole path: a plain
    copy would write into the store of the dossier it was copied from, and its `finish` would remove that store. The record
    is given the copy's own store, and the driver's record of step 8's calls — which holds the list's files as they stood, in
    one line — the line of the record as it stands now."""
    shutil.copytree(src, to)
    to = Path(to)
    b = to / 'work' / 'build.json'
    rec = json.loads(b.read_text(encoding='utf-8')) if b.exists() else {}
    if rec.get('store'):
        was = driver.stamp(to / 'work')
        rec['store'] = str(to / 'work' / 'build' / 'store')
        b.write_text(json.dumps(rec, ensure_ascii=False), encoding='utf-8')
        calls = to / 'build-calls.json'
        if calls.exists():
            calls.write_text(calls.read_text(encoding='utf-8').replace(was, driver.stamp(to / 'work')), encoding='utf-8')
    return to


def own_check(d, seen=None):
    """The program's own check before step 10, as a session makes it (STEPS.md §5): every open note on an item that holds what the
    program made is settled — an original's note or Claude's own as corrected in the program's version, a note of the rules on the
    program's own document handed to its maker (made-up words). `seen`: the words the driver refuses, tried first."""
    code, out = drv('room', d, 'own')
    assert code == 0, out
    notes = json.loads(out)['open']
    if seen is not None and notes:
        n = notes[0]
        ruled = next((x for x in notes if 'corrected' not in x['may']), None)
        seen['own_said'] = {
            'unknown': drv('room', d, 'settle', json.dumps({'key': '0' * 10, 'how': 'handed', 'why': 'تجربة.'})),
            'not_arabic': drv('room', d, 'settle', json.dumps({'key': n['key'], 'how': n['may'][0], 'why': 'corrected it.'})),
            'one_option': drv('room', d, 'settle', json.dumps({'key': n['key'], 'how': 'asked', 'why': 'سؤال للتجربة.', 'item': 'بند للتجربة',
                                                                 'value': 'أ', 'options': [{'value': 'أ', 'where': '2.2'}]}, ensure_ascii=False)),
            'ruled_corrected': drv('room', d, 'settle', json.dumps({'key': ruled['key'], 'how': 'corrected', 'why': 'قيل إنها صُحِّحت.'},
                                                                   ensure_ascii=False)) if ruled else None,
            'twice': drv('room', d, 'settle', json.dumps([{'key': n['key'], 'how': 'handed', 'why': 'تجربة.', 'item': 'بند', 'who': 'المصنّع'}] * 2,
                                                         ensure_ascii=False))}
    words = [{'key': n['key'], 'how': 'corrected', 'why': 'صُحِّحت في نسخة البرنامج (تجربة).'} if 'corrected' in n['may'] else
             {'key': n['key'], 'how': 'handed', 'why': 'بيانات لدى الشركة المصنّعة (تجربة).', 'item': f"استكمال للتجربة: {n['key']}",
              'who': 'الشركة المصنّعة'} for n in notes]
    same = next((w for w in words if w['how'] == 'handed'), None) if seen is not None else None
    if same:                            # a request its maker already has in the company's list (step 7's, «شهادة GMP»): listed once
        same['item'] = 'شهادة GMP'
        seen['own_same'] = same['key']
    if words:
        code, out = drv('room', d, 'settle', json.dumps(words, ensure_ascii=False))
        assert code == 0, out
        assert json.loads(out) == {'settled': [w['key'] for w in words], 'left': 0}
        code, out = drv('room', d, 'own')
        assert code == 0 and json.loads(out)['open'] == [], out
    return notes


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
        if n == 3:
            seen['at3'] = copy_of(d, d.parent / 's-test-1-at-3')    # three steps done, nothing of Claude's yet (kept and made again, below)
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
    seen['at7'] = copy_of(d, d.parent / 's-test-1-at-7')            # the dossier as it waits for his review (kept and made again, below)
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
    seen['at7done'] = copy_of(d, d.parent / 's-test-1-at-7-done')   # the decisions made, step 8 not asked yet (kept and made again, below)
    # step 8: the program's part, then Claude's (here nothing is written: the items stay to do), closed
    seen['next'][8] = ask(d, doc, 8)
    code, out = drv('run', d, 8)
    assert code == 0, out
    seen['views']['8-running'] = record(d, 8)
    seen['at8'] = copy_of(d, d.parent / 's-test-1-at-8')            # the dossier as it is now, for step 8's own wait (below)
    seen['at8b'] = copy_of(d, d.parent / 's-test-1-at-8b')          # and once more, for step 8 written through the driver (`whole`)
    assert drv('close', d, 8, 'لم يُكتب مستند في هذه التجربة.')[0] == 0
    seen['views'][8] = record(d, 8)
    for n in (9, 10):
        seen['next'][n] = ask(d, doc, n)
        if n == 10:                                                 # the program's own check of what it made, first (his order of 7/12)
            seen['own_refused'] = drv('run', d, 10)
            seen['own'] = own_check(d, seen)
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
    copy_of(d, x)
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
    assert code == 0 and json.loads(out) == {'sheet': SHEET['id'], 'seal': None, 'letterhead': None}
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
    copy_of(seen['at8'], c)
    answers = tmp_path / 'countries.json'
    answers.write_text(json.dumps(COUNTRIES, ensure_ascii=False), encoding='utf-8')
    code, out = bt(c / 'work', 'write', 'M1-15', '@' + str(answers))
    assert code == 0 and 'gaps left in it (1)' in out, out
    row = next(r for r in record(c, 8)['tables'][2]['rows'] if r[1] == 'قائمة الدول')
    assert row[2] == 'كُتب، تنقصه بيانات قبل توقيعه وختمه' and row[3] == 'فراغات تكملها: ' + COUNTRIES['gaps'][0]['ar']


def test_an_item_he_says_does_not_apply_is_named_in_the_tabs(ran, tmp_path):
    """Items he answered «غير منطبق» (the build stage's `waived`, ctd.zip's `waived`): step 8's tab names them once each — an
    item of each substance by its code once — as neither written nor asked for nor missing, and step 9's tab counts them
    beside the required items still missing. Neither tab speaks of them when there are none."""
    _, _, seen = ran
    c = tmp_path / 's-test-1-waived'
    copy_of(seen['at8'], c)
    work = c / 'work'
    said = lambda v: [a['text'] for a in v['alerts'] if 'غير منطبقة بقرارك' in a['text']]      # noqa: E731
    assert not said(driver.v_fix(work, {'state': 'done'}))
    rec = json.loads((work / 'build.json').read_text(encoding='utf-8'))
    rec['waived'] = {'M5-04': 'لا دراسة سريرية لمستحضر مثيل', 'M3-S-07@zentorine': '', 'M3-S-07@other': ''}
    (work / 'build.json').write_text(json.dumps(rec, ensure_ascii=False), encoding='utf-8')
    assert said(driver.v_fix(work, {'state': 'done'})) == ['بنود غير منطبقة بقرارك: 3 (M3-S-07، M5-04) — لا تُكتب، ولا تُطلب، ولا تُعدّ ناقصة.']
    nine = lambda: {x['label']: x['value'] for x in driver.v_ectd(work)['numbers']}      # noqa: E731
    (work / 'ctdzip.json').write_text(json.dumps({'documents': 4, 'required_missing': []}), encoding='utf-8')
    assert 'غير منطبقة بقرارك' not in nine()
    (work / 'ctdzip.json').write_text(json.dumps({'documents': 4, 'required_missing': [], 'waived': [
        {'id': 'M5-04', 'ctd': '5.3.5', 'en': 'Clinical study reports', 'ar': 'تقارير الدراسات السريرية'}]}), encoding='utf-8')
    assert nine()['غير منطبقة بقرارك'] == 1 and nine()['بنود مطلوبة ناقصة'] == 0


def test_documents_joined_at_the_assembly_are_named_in_its_tab(tmp_path):
    """Documents of a plan under one path are joined by the assembly (assembled.json `joined`): step 5's tab says so once, each
    by its file name, beside «every page matches its source»; it says nothing of it when none were joined. Made-up record."""
    (tmp_path / 'plan.json').write_text(json.dumps({'docs': []}), encoding='utf-8')
    a = {'docs': 3, 'pages_checked': 5, 'wrong': [], 'searchable': 5, 'pages_in_docs': 5, 'bytes': 1000}
    (tmp_path / 'assembled.json').write_text(json.dumps(a), encoding='utf-8')
    notes = lambda v: [x['text'] for x in v['alerts'] if x['tone'] == 'note']      # noqa: E731
    assert not notes(driver.v_assemble(tmp_path))
    a['joined'] = ['Module 5/5.1 Table of contents of Module 5.pdf']
    (tmp_path / 'assembled.json').write_text(json.dumps(a), encoding='utf-8')
    v = driver.v_assemble(tmp_path)
    assert notes(v) == ['وردت مستندات تحت اسم واحد فجُمعت صفحاتها في مستند واحد، ولم يُكتب مستند فوق آخر: '
                        '5.1 Table of contents of Module 5.']
    assert v['alerts'][0]['tone'] == 'ok'


def test_a_step_run_again_says_its_own_lines_while_it_runs(tmp_path):
    """His «أعد الخطوة n»: while the step runs again, its record says what this run says — the stage's live lines — never the
    last lines of the run before it, whose log stays until this run ends (the tab said «يعمل الآن» with the old result). A stage
    of the step not begun yet in this run says nothing; once a stage ends, its log is read, without the program's error stream.
    Made-up lines."""
    d = tmp_path / 's-test-again'
    desk = d / 'work' / 'desk'
    desk.mkdir(parents=True)
    iso = lambda t: time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))      # noqa: E731
    at = lambda p, t: os.utime(p, (t, t))                                     # noqa: E731
    before, began = 1_800_000_000, 1_800_000_600                               # the run before, and this run ten minutes later
    old = '10:00:00 — المرحلة «assemble»\n10:00:01 كتابة 12 مستندًا\n10:03:00 المستندات 12 · الصفحات المطابقة لأصلها 40 من 42\n'
    for ext, t in (('.live', before + 180), ('.log', before + 181)):
        (desk / ('assemble' + ext)).write_text(old, encoding='utf-8')
        at(desk / ('assemble' + ext), t)
    (desk / 'assemble.live').write_text('10:10:00 — المرحلة «assemble»\n10:10:01 كتابة 11 مستندًا\n10:10:02 مطابقة كل صفحة بأصلها\n',
                                        encoding='utf-8')
    at(desk / 'assemble.live', began + 2)
    (d / 'steps.json').write_text(json.dumps({'steps': {'5': {'state': 'running', 'started': iso(began), 'pid': os.getpid()}}}),
                                  encoding='utf-8')
    assert driver.view(d, 5, quiet=True) == 0
    rec = json.loads((d / 'views' / '5.json').read_text(encoding='utf-8'))
    assert rec['said'] == ['كتابة 11 مستندًا', 'مطابقة كل صفحة بأصلها'] and rec['headline'] == 'يعمل الآن: مطابقة كل صفحة بأصلها'
    for s, t in (('fix', began + 5), ('build', before + 400)):                 # two stages: the second not begun in this run
        (desk / (s + '.log')).write_text(f'10:00:00 قالت المرحلة {s}\n', encoding='utf-8')
        at(desk / (s + '.log'), t)
    assert driver.live_lines(d / 'work', ['fix', 'build'], iso(began)) == ['قالت المرحلة fix']
    live = (desk / 'assemble.live').read_text(encoding='utf-8')                # the run ended: its log is the newer
    (desk / 'assemble.log').write_text(live + '10:13:00 المستندات 11 · الصفحات المطابقة لأصلها 42 من 42\n'
                                       '\n--- stderr ---\nwarning: a tool said something\n', encoding='utf-8')
    at(desk / 'assemble.log', began + 200)
    assert driver.live_lines(d / 'work', ['assemble'], iso(began)) == ['كتابة 11 مستندًا', 'مطابقة كل صفحة بأصلها',
                                                                        'المستندات 11 · الصفحات المطابقة لأصلها 42 من 42']
    (desk / 'assemble.live').unlink()                                           # a dossier from before the live lines: its log
    assert driver.live_lines(d / 'work', ['assemble'])[-1] == 'المستندات 11 · الصفحات المطابقة لأصلها 42 من 42'


def test_what_the_program_made_is_checked_before_the_report(ran):
    """His order of 7/12: «لو فيه ملاحظات مع اني المفروض ميطلعش ادام انت اللي عامل المستند بناءا علي القواعد عدلها». Step 10 waits
    while a note is open on an item that holds what the program made; `room own` lists each once with how it may be settled; a
    word the note cannot take is refused and nothing is kept; Claude's word is kept (a note handed to its maker joins the company's
    list) and the model made with the report says it in the note's place."""
    d, w, seen = ran
    code, out = seen['own_refused']
    assert code == 2 and 'notes are open on the items that hold what the program made' in out and 'room <dir> own' in out
    own = seen['own']
    assert own and all(re.fullmatch(r'[0-9a-f]{10}', n['key']) and set(n['may']) <= {'corrected', 'not_carried', 'handed', 'asked'}
                       and n['items'] and all(re.search(r'\[[^\]]+\]$', i) for i in n['items']) for n in own)
    assert [n['ours'] for n in own] == sorted((n['ours'] for n in own), reverse=True)      # the program's own documents first
    assert all(n['may'] == ['handed', 'asked'] for n in own if n['ours'] and (n['kind'] != 'finding' or n.get('by') != 'claude'))
    said = seen['own_said']
    assert said['unknown'][0] == 2 and 'not an open note' in said['unknown'][1]
    assert said['not_arabic'][0] == 2 and '«why» in formal Arabic' in said['not_arabic'][1]
    assert said['one_option'][0] == 2 and ('«options»' in said['one_option'][1] or '«how» is one of' in said['one_option'][1])
    assert said['ruled_corrected'] is None or (said['ruled_corrected'][0] == 2 and 'goes only when the document is corrected' in said['ruled_corrected'][1])
    assert said['twice'][0] == 2 and 'settled twice' in said['twice'][1]
    dec = json.loads((w.root / 'dossier.json').read_text(encoding='utf-8'))
    settled = dec['settled']
    assert set(settled) == {n['key'] for n in own}                        # what was refused left nothing behind
    assert all(x['by'] == 'claude' and x['how'] in ('corrected', 'handed') and x['why'] and x['at'] and x['note'] for x in settled.values())
    handed = [x['gap'] for x in settled.values() if x['how'] == 'handed']
    assert all(g in dec['report']['company_gaps'] for g in handed)
    assert all(x['gap'][2] == 'الشركة المصنّعة' for k, x in settled.items() if x['how'] == 'handed' and k != seen['own_same'])
    # a note handed with a request already in the list (the same item of the same party, asked at step 7 in another place): it
    # points to that row, and the list does not say it twice
    assert settled[seen['own_same']]['gap'] == ['شهادة GMP', 'Module 1، البند 1.2.4', 'الشركة المصنعة']
    assert [g for g in dec['report']['company_gaps'] if g[0] == 'شهادة GMP'] == [settled[seen['own_same']]['gap']]
    # the model made with the report: each note settled, said in its place; nothing left for the check
    m = json.loads((w.root / 'model.json').read_text(encoding='utf-8'))
    assert m['made']['stage'] == 'report'
    notes = [i for r in m['requirements'] for i in r['issues'] if i.get('key') in settled]
    assert notes and all(i.get('settled', {}).get('how') == settled[i['key']]['how'] and i['resolved'] for i in notes)
    code, out = drv('room', d, 'own')
    assert code == 0 and json.loads(out) == {'open': [], 'settled': len(settled)}
    summary = json.dumps(json.loads((d / 'summary.json').read_text(encoding='utf-8')), ensure_ascii=False)
    assert all(g[0] in summary for g in handed)                            # what is asked of its maker, in the results


def test_the_dossier_opens_for_his_review_after_step_ten(ran, tmp_path, monkeypatch):
    """«مراجعة الملف واستكماله» (`room <dir> view`): once step 10 is done, every item of the list under its module and group with
    its state — one the list does not ask for in this case but the dossier gives stays, as present — and each document of the
    CTD copy by where its bytes are in the zip: the page takes it out of the package's parts it keeps, checks it and opens it.
    While the page holds no package of this zip the documents are named, do not open, and the record says why. Refused before
    step 10 is done. The asset ids here are made up (no store in this test)."""
    import zipfile
    import zlib
    d, w, seen = ran
    code, out = drv('room', seen['at8'], 'view')
    assert code == 2 and 'REFUSED' in out and not (seen['at8'] / 'views' / 'room.json').exists()
    c = copy_of(d, tmp_path / 's-test-1-room')
    work, z = c / 'work', c / 'work' / 'ctdzip' / 'ctd.zip'
    wsf = work / 'desk' / 'state.json'
    ws = json.loads(wsf.read_text(encoding='utf-8'))
    ws.pop('package', None)                                                       # this test makes its own
    wsf.write_text(json.dumps(ws, ensure_ascii=False), encoding='utf-8')

    def room():
        code, out = drv('room', c, 'view')
        assert code == 0, out
        v = json.loads((c / 'views' / 'room.json').read_text(encoding='utf-8'))
        assert '/tmp/' not in json.dumps(v, ensure_ascii=False) and len(json.dumps(v, ensure_ascii=False).encode()) < driver.MOST_BYTES
        return v, [i for mod in v['modules'] for g in mod['groups'] for i in g['items']]

    v, items = room()
    assert v['zip_note'] == 'لم تُرفع حزمة التقديم إلى الصفحة بعد.' and 'zip' not in v
    assert v['of10'] == driver.step_of(driver.state_of(c), 10)['request']
    reqs = json.loads((work / 'model.json').read_text(encoding='utf-8'))['requirements']
    assert 'more' not in v and len(items) == sum(v['counts'].values()) and len(items) + v['na'] == len(reqs)
    assert all(v['counts'][k] == sum(i['st'] == k for i in items) for k in driver.ROOM_ORDER) and v['counts']['missing'] > 0
    assert [mod['m'] for mod in v['modules']] == sorted((mod['m'] for mod in v['modules']), key=int)
    assert all(i['s'] and i['t'] and i['st'] in driver.ROOM_ORDER for i in items)
    assert all(i.get('by') or i.get('a') for i in items if i['st'] == 'missing')  # who issues it, or how it is had
    placed = json.loads((work / 'ctdzip.json').read_text(encoding='utf-8'))['placed']
    held = [i for i in items if i.get('f')]
    assert held and {i['s'] for i in held} == set(placed) and all(len(f) == 1 for i in held for f in i['f'])   # named, none opens
    assert any(i['n'] == 'لا يطلبه جدول الهيئة لهذه الحالة، ويبقى في الملف لأنه قُدِّم.' for i in held if i.get('n'))
    # a package without the CTD copy, which the store had no room for (as a large dossier's is): the record says so, not that
    # nothing was uploaded — the package names what did not fit by its title, as the page shows it
    dl = json.loads((work / 'report.json').read_text(encoding='utf-8'))['deliver']
    other = min(Path(dl[k]).stat().st_size for k in ('zip', 'ectd40_zip'))       # room for the smallest other output only
    assert other < z.stat().st_size, 'this test needs an output smaller than the CTD copy'
    code, out = wk('package', work, driver.wmod().ROOM_KEEP + other)
    assert code == 0, out
    tight = json.loads(out[out.find('{'):])
    assert tight['out_of_room'][0] == 'ملف CTD للتقديم (ctd.zip)' and tight['upload'] and tight['delete'] == tight['kept'] == []
    fit = [t for k, t, _ in driver.wmod().PACKAGE if t not in tight['out_of_room']]
    assert len(fit) == 1
    tight_ids = {Path(f).name: f'{n:032x}' for n, f in enumerate(tight['upload'], 9000)}
    in_store = {tight_ids[Path(f).name]: Path(f).read_bytes() for f in tight['upload']}   # what the store holds of it
    (c / 'tight.json').write_text(json.dumps(tight_ids), encoding='utf-8')
    assert wk('packaged', work, c / 'tight.json')[0] == 0
    v, items = room()
    assert v['zip_note'] == 'لم تتسع مساحة الصفحة لنسخة CTD، فلا تُفتح مستنداتها هنا.' and 'zip' not in v
    assert [i.get('f') for i in items if i.get('f')] == [i.get('f') for i in held] and all(len(f) == 1 for i in held for f in i['f'])
    # the package in the page, its zip cut small, so that documents run across its parts
    monkeypatch.setenv('EBOX_PART_MOST', '40000')
    code, out = wk('package', work)
    assert code == 0, out
    second = json.loads(out[out.find('{'):])
    assert second['kept'] == fit and second['delete'] == []                       # the output already in the page, the same bytes: kept
    parts = second['upload']
    kept = {Path(f).name: Path(f).read_bytes() for f in parts}
    ids = {name: f'{n:032x}' for n, name in enumerate(kept, 7000)}
    (c / 'parts.json').write_text(json.dumps(ids), encoding='utf-8')
    assert wk('packaged', work, c / 'parts.json')[0] == 0
    store = {**in_store, **{ids[name]: body for name, body in kept.items()}}
    v, items = room()
    assert v['zip'] == {'key': 'ctd_zip', 'name': 'ctd.zip', 'sha256': hashlib.sha256(z.read_bytes()).hexdigest(), 'bytes': z.stat().st_size}
    assert 'zip_note' not in v
    pk = next(o for o in json.loads(wsf.read_text(encoding='utf-8'))['package']['outputs'] if o['key'] == 'ctd_zip')
    assert len(pk['parts']) > 2 and pk['sha256'] == v['zip']['sha256']

    def take(at, n, parts=None):                                                  # as the page does: only the parts that hold it
        got, start = b'', 0
        for p in parts or pk['parts']:
            lo, hi = max(at, start), min(at + n, start + p['length'])
            if lo < hi:
                body = store[p['asset']][p['offset']:p['offset'] + p['length']]
                assert hashlib.sha256(body).hexdigest() == p['sha256']
                got += body[lo - start:hi - start]
            start += p['length']
        return got

    across = 0
    with zipfile.ZipFile(z) as zf:
        for i in (i for i in items if i.get('f')):
            assert len(i['f']) == len(placed[i['s']])
            for f, full in zip(i['f'], placed[i['s']]):
                name, at, n, method, crc, size = f
                data = take(at, n)
                data = zlib.decompress(data, -15) if method == 8 else data
                assert name == Path(full).stem and len(data) == size and zlib.crc32(data) == crc and data == zf.read(full)
                assert data[:5] == b'%PDF-'
                across += at // 40000 != (at + n - 1) // 40000
    assert across                                                                 # at least one ran across two parts
    # no room in the store for the CTD copy, its eCTD 3.2.2 sequence in the package (a vaccine's, his word of 7/12): the documents
    # open from the sequence, each from the very file it was copied from — the same bytes as in the CTD copy
    whole_state, czf = wsf.read_text(encoding='utf-8'), work / 'ctdzip.json'
    whole_cz = czf.read_text(encoding='utf-8')
    ws = json.loads(whole_state)
    ws['package']['outputs'] = [o for o in ws['package']['outputs'] if o['key'] == 'zip']
    ws['package']['out_of_room'] = [t for k, t, _ in driver.wmod().PACKAGE if k != 'zip']
    wsf.write_text(json.dumps(ws, ensure_ascii=False), encoding='utf-8')
    v, items = room()
    sq = ws['package']['outputs'][0]
    assert v['zip'] == {'key': 'zip', 'name': '0000.zip', 'sha256': sq['sha256'], 'bytes': sq['bytes']} and v['zip_note'] == driver.ROOM_FROM_SEQ
    opened = 0
    with zipfile.ZipFile(z) as zf:
        for i in (i for i in items if i.get('f')):
            for f, full in zip(i['f'], placed[i['s']]):
                assert len(f) == 6
                name, at, n, method, crc, size = f
                data = take(at, n, sq['parts'])
                data = zlib.decompress(data, -15) if method == 8 else data
                assert len(data) == size and zlib.crc32(data) == crc and data == zf.read(full)
                opened += 1
    assert opened == sum(len(x) for x in placed.values())
    # a document whose file in the sequence is not its very bytes (two leaves on one file): named, does not open; the rest do
    cz, zp = json.loads(whole_cz), driver.zip_places(z)
    a = next(iter(cz['from']))
    b = next(p for p in cz['from'] if zp[p][3:5] != zp[a][3:5] and cz['from'][p] != cz['from'][a])
    cz['from'][a] = cz['from'][b]
    czf.write_text(json.dumps(cz, ensure_ascii=False), encoding='utf-8')
    v, items = room()
    got = {p: f for i in items for f, p in zip(i.get('f') or [], placed.get(i['s']) or [])}
    assert len(got[a]) == 1 and len(got[b]) == 6 and sum(len(f) == 1 for f in got.values()) == 1
    # the sequence in the page is an earlier run's: named, none opens, and why
    ws['package']['outputs'][0]['sha256'] = '0' * 64
    wsf.write_text(json.dumps(ws, ensure_ascii=False), encoding='utf-8')
    v, items = room()
    assert 'zip' not in v and v['zip_note'] == 'لم تتسع مساحة الصفحة لنسخة CTD، فلا تُفتح مستنداتها هنا.'
    wsf.write_text(whole_state, encoding='utf-8')
    czf.write_text(whole_cz, encoding='utf-8')
    # a package of an earlier run: named, none opens
    ws = json.loads(wsf.read_text(encoding='utf-8'))
    next(o for o in ws['package']['outputs'] if o['key'] == 'ctd_zip')['sha256'] = '0' * 64
    wsf.write_text(json.dumps(ws, ensure_ascii=False), encoding='utf-8')
    v, items = room()
    assert 'zip' not in v and 'تشغيل سابق' in v['zip_note'] and all(len(f) == 1 for i in items for f in i.get('f') or [])
    # his «غير منطبق»: shown, with his reason; an item not asked for in this case that holds nothing: counted, not shown
    r = {'slot': 'M5-04', 'ctd': '5.3.5', 'title': {'ar': 'تقارير الدراسات السريرية'}, 'state': 'not_applicable', 'flags': ['OWNER_DECISION'],
         'choice': {'choice': 'na', 'reason': 'مستحضر مثيل'}, 'why': [{'source': 'owner', 'ar': 'لا دراسة سريرية لمستحضر مثيل'}]}
    it = driver.room_item(r, {}, {}, {}, {})
    assert it['st'] == 'waived' and it['a'] == 'لا دراسة سريرية لمستحضر مثيل' and it['ch'] == ['na', 'مستحضر مثيل']
    assert driver.room_item(dict(r, flags=[], choice={}), {}, {}, {}, {}) is None
    # «المطلوب منك تجهيزه»: the items his to prepare, and once for each of their requirements what its document must show
    m = {r['slot']: r for r in reqs}
    pr = [i for i in items if i.get('pr')]
    assert pr and all(i['st'] in ('missing', 'optional') and (m[i['s']].get('obtain') or {}).get('state') not in driver.NOT_HIS for i in pr)
    assert {i['s'] for i in items if i['st'] in ('missing', 'optional') and (m[i['s']].get('obtain') or {}).get('state') not in driver.NOT_HIS} == {i['s'] for i in pr}
    assert v['sp'] and set(v['sp']) <= {m[i['s']]['req'] for i in pr}
    assert any(m[i['s']].get('acceptance_ar') for i in pr)                       # the model carries the pack's Arabic
    for i in pr:
        ar = m[i['s']].get('acceptance_ar')
        assert not ar or v['sp'][m[i['s']]['req']][0] == re.split('؛|(?<=\\.)\\s+', ar)[0].strip().rstrip('.')
    assert all(x and 'البرنامج' not in x and not x.endswith('.') for lines in v['sp'].values() for x in lines)


def test_an_items_problems_are_all_given_and_cut_short_only_when_the_record_would_not_fit():
    """His words of 6/12 (the review, «الصفحة ديه اهم صفحة»): every problem of an item is in front of him, not its first alone —
    the most serious first, each up to ROOM_PROB_CUT characters, ROOM_PROBS_MOST of them; one problem is `i` alone. A record too
    big for the page's store keeps six of each, shorter, then the first one only."""
    sev = ['minor', 'critical', 'major'] + ['minor'] * 30
    r = {'slot': 'M1-09', 'ctd': '1.1.9', 'title': {'ar': 'النشرة'}, 'state': 'issue', 'documents': [],
         'issues': [{'severity': s, 'text': f'ملاحظة رقم {n} ' + 'ب' * 400} for n, s in enumerate(sev)] + [{'severity': 'major', 'text': 'حُلّت', 'resolved': True}]}
    it = driver.room_item(r, {}, {}, {}, {})
    assert it['ni'] == len(sev) and len(it['ii']) == driver.ROOM_PROBS_MOST and it['i'] == it['ii'][0]
    assert [x.split(':')[0] for x in it['ii'][:3]] == ['حرجة', 'مهمة', 'شكلية'] and it['ii'][0].startswith('حرجة: ملاحظة رقم 1 ')
    assert all(len(x) <= driver.ROOM_PROB_CUT for x in it['ii']) and not any('حُلّت' in x for x in it['ii'])
    one = driver.room_item(dict(r, issues=r['issues'][1:2]), {}, {}, {}, {})
    assert one['i'].startswith('حرجة: ') and one['ni'] == 1 and 'ii' not in one
    many = lambda k: {'modules': [{'m': '1', 'groups': [{'g': 'g', 'items': [dict(it, s=f'X-{n}') for n in range(k)]}]}]}      # noqa: E731
    size = lambda v: len(json.dumps(v, ensure_ascii=False).encode('utf-8'))      # noqa: E731
    v = driver.room_fit(many(10))
    assert all(len(i['ii']) == driver.ROOM_PROBS_MOST for i in v['modules'][0]['groups'][0]['items'])
    v = driver.room_fit(many(40))                                                 # too big whole: six of each, shorter
    its = v['modules'][0]['groups'][0]['items']
    assert size(v) <= driver.MOST_BYTES and len(its) == 40 and all(len(i['ii']) == 6 and all(len(x) <= 160 for x in i['ii']) for i in its)
    v = driver.room_fit(many(120))                                                # still too big: the first only, every item kept
    its = v['modules'][0]['groups'][0]['items']
    assert size(v) <= driver.MOST_BYTES and len(its) == 120 and not any('ii' in i for i in its) and all(i['i'] and i['ni'] == len(sev) for i in its)



def test_the_notes_of_a_document_outside_the_submitted_file_are_not_its_items_in_the_review():
    """His order of 7/12 (the review shows the real notes): a document the submitted file does not hold — the received original kept
    for reference beside the program's copy, a page of «Not applicable» left out — is named as outside the file, with why; its notes
    are not its item's problems; an item whose every document is outside the file is missing, and says why."""
    docs = {'D001': {'id': 'D001', 'origin': 'received', 'pages': [10, 11], 'in_package': False, 'out_why': 'محفوظ للمرجع للتجربة'},
            'D002': {'id': 'D002', 'origin': 'product_information', 'in_package': True},
            'D003': {'id': 'D003', 'origin': 'received', 'pages': [20], 'in_package': False, 'out_why': 'لا يضم إلا «Not applicable» للتجربة'}}
    r = {'slot': 'B1-04', 'ctd': '1.3.1', 'title': {'ar': 'ملخص خصائص المستحضر'}, 'state': 'present', 'documents': ['D001', 'D002'],
         'out': [{'doc': 'D001', 'why': 'محفوظ للمرجع للتجربة'}],
         'issues': [{'severity': 'critical', 'text': 'ملاحظة على الأصل للتجربة.', 'doc': 'D001', 'out': True},
                    {'severity': 'minor', 'text': 'ملاحظة على نسخة البرنامج للتجربة.', 'doc': 'D002'}]}
    it = driver.room_item(r, docs, {}, {}, {})
    assert it['ni'] == 1 and it['i'] == 'شكلية: ملاحظة على نسخة البرنامج للتجربة.' and 'ii' not in it
    assert it['o'] == ['من الملف الوارد (ص 10–11)، خارج الملف المقدَّم', 'معلومات المستحضر، كتبها البرنامج']
    assert it['n'] == 'من مستنداته خارج الملف المقدَّم: محفوظ للمرجع للتجربة.'
    gone = {'slot': 'P-12', 'ctd': '3.2.P.5.5', 'title': {'ar': 'توصيف الشوائب'}, 'state': 'missing', 'level': 'R', 'documents': ['D003'],
            'issuer': {'kind': 'company', 'name': 'شركتك'}, 'out': [{'doc': 'D003', 'why': 'لا يضم إلا «Not applicable» للتجربة'}],
            'issues': [{'severity': 'major', 'text': 'ملاحظة على الصفحة المتروكة للتجربة.', 'doc': 'D003', 'out': True}]}
    it = driver.room_item(gone, docs, {}, {}, {})
    assert it['st'] == 'missing' and 'i' not in it and it['a'] == 'مستنده خارج الملف المقدَّم: لا يضم إلا «Not applicable» للتجربة.'
    assert 'n' not in it and it['pr'] == 1 and it['by'] == 'شركتك'


def test_a_note_dealt_with_is_said_as_done_with_what_was_done_never_as_a_problem():
    """His order of 7/12: a note the program dealt with — corrected in its copy, not carried into it, asked of whoever holds the
    data, asked of him — is said under what was done with the item's notes, with what was done, once; never among its problems.
    In a record too big for the page's store they give way — three each and shorter, then none, counted — before the problems."""
    docs = {'D001': {'id': 'D001', 'origin': 'corrected', 'pages': [3]}}
    r = {'slot': 'P-05', 'ctd': '3.2.P.3.3', 'title': {'ar': 'وصف التصنيع'}, 'state': 'issue', 'documents': ['D001'],
         'issues': [{'severity': 'major', 'text': 'ملاحظة مفتوحة للتجربة.', 'doc': 'D001'},
                    {'severity': 'critical', 'text': 'ملاحظة عولجت للتجربة.', 'doc': 'D001', 'resolved': 'صحّحها البرنامج في نسخته'},
                    {'severity': 'major', 'text': 'ملاحظة عولجت للتجربة.', 'doc': 'D001', 'resolved': 'صحّحها البرنامج في نسخته'},
                    {'severity': 'minor', 'text': 'ملاحظة على أصل محفوظ للمرجع.', 'doc': 'D001', 'resolved': 'للتجربة', 'out': True}]}
    it = driver.room_item(r, docs, {}, {}, {})
    assert it['ni'] == 1 and it['i'] == 'مهمة: ملاحظة مفتوحة للتجربة.' and 'ii' not in it
    assert it['ok'] == ['ملاحظة عولجت للتجربة. — صحّحها البرنامج في نسخته'] and 'okm' not in it
    every = dict(r, state='present', issues=[{'severity': 'minor', 'text': f'ملاحظة {n} للتجربة', 'resolved': 'طُلب بيانها ممن يملكها'}
                                             for n in range(30)])
    it = driver.room_item(every, docs, {}, {}, {})
    assert 'ni' not in it and 'i' not in it and len(it['ok']) == driver.ROOM_PROBS_MOST and it['okm'] == 10
    assert it['ok'][0] == 'ملاحظة 0 للتجربة — طُلب بيانها ممن يملكها'
    size = lambda v: len(json.dumps(v, ensure_ascii=False).encode('utf-8'))      # noqa: E731
    fat = lambda k: {'modules': [{'m': '3', 'groups': [{'g': 'g', 'items': [                                    # noqa: E731
        {'s': f'X-{n}', 'st': 'issue', 'ni': 2, 'i': 'مهمة: مشكلة', 'ii': ['مهمة: مشكلة', 'شكلية: أخرى'],
         'ok': [f'ملاحظة {j} عولجت ' + 'ج' * 280 for j in range(20)], 'okm': 5} for n in range(k)]}]}]}
    v = driver.room_fit(fat(20))                                                  # too big whole: three each, shorter, counted
    got = v['modules'][0]['groups'][0]['items']
    assert size(v) <= driver.MOST_BYTES and len(got) == 20 and 'more' not in v
    assert all(len(i['ok']) == 3 and all(len(x) <= 160 for x in i['ok']) and i['okm'] == 22 and len(i['ii']) == 2 for i in got)
    v = driver.room_fit(fat(400))                                                 # still too big: none, counted; the problems stay
    got = v['modules'][0]['groups'][0]['items']
    assert size(v) <= driver.MOST_BYTES and len(got) == 400 and all('ok' not in i and i['okm'] == 25 and len(i['ii']) == 2 for i in got)


def test_an_items_specifications_are_the_authoritys_words_and_give_way_before_items():
    """«مواصفاته» (his words of 6/12: «ما عليه ان يجهزه من مستندات و ما هي مواصفاتها»): what an item's document must show — the
    pack's acceptance text in formal Arabic, a line for each part, then what the authority asks of the document itself — without
    the program's own notes (a bracket or a sentence about the program), each line once. An item still missing that the program
    does not write is his to prepare (`pr`); one it writes is not. In a record too big for the page's store they give way — three
    lines each, then none — before any item does."""
    r = {'slot': 'M1-02', 'req': 'M1-02', 'ctd': '1.1.2', 'title': {'ar': 'توكيل ممثل الشركة'}, 'state': 'missing', 'issuer': {'kind': 'other'},
         'acceptance_ar': 'ساري؛ يسمّي ممثل الشركة؛ موثَّق كما صدر. وفي eCTD: الملف form-af.pdf.',
         'conditions': [{'id': 'valid', 'ar': 'سارٍ يوم التقديم (يقرأ البرنامج تاريخه وينبّه قبل انتهائه بـ 90 يومًا).'},
                        {'id': 'word', 'ar': 'Word (.docx): النشرة المقترحة (SmPC و PIL) بالعربية والإنجليزية. في eCTD يحوّلها البرنامج إلى PDF.'},
                        {'id': 'dated', 'ar': 'مؤرَّخ.'}, {'id': 'again', 'ar': 'ساري.'}]}
    assert driver.spec_lines(r) == ['ساري', 'يسمّي ممثل الشركة', 'موثَّق كما صدر', 'وفي eCTD: الملف form-af.pdf', 'سارٍ يوم التقديم',
                                    'Word (.docx): النشرة المقترحة (SmPC و PIL) بالعربية والإنجليزية', 'مؤرَّخ']
    assert driver.spec_lines({}) == [] and len(driver.spec_lines({'acceptance_ar': '؛'.join(f'شرط {n}' for n in range(30))})) == driver.ROOM_SPEC_MOST
    it = driver.room_item(r, {}, {}, {}, {})
    assert it['pr'] == 1 and it['k'] == 'other'
    for st in driver.NOT_HIS:                                                     # the program writes it: nothing for him to prepare
        assert 'pr' not in driver.room_item(dict(r, issuer={'kind': 'company'}, obtain={'state': st}), {}, {}, {}, {})
    assert driver.room_item(dict(r, issuer={'kind': 'company'}, obtain={'state': 'cannot'}), {}, {}, {}, {})['pr'] == 1
    assert 'pr' not in driver.room_item(dict(r, state='issue', documents=[]), {}, {}, {}, {})
    many = lambda k: {'sp': {f'X-{n}': [f'سطر {j} ' + 'ج' * 200 for j in range(8)] for n in range(k)},             # noqa: E731
                      'modules': [{'m': '1', 'groups': [{'g': 'g', 'items': [dict(it, s=f'X-{n}') for n in range(k)]}]}]}
    size = lambda v: len(json.dumps(v, ensure_ascii=False).encode('utf-8'))      # noqa: E731
    v = driver.room_fit(many(30))
    assert all(len(x) == 8 for x in v['sp'].values()) and 'more' not in v
    v = driver.room_fit(many(60))                                                 # too big whole: three lines each, every item kept
    assert size(v) <= driver.MOST_BYTES and len(v['sp']) == 60 and all(len(x) == 3 for x in v['sp'].values()) and 'more' not in v
    v = driver.room_fit(many(150))                                                # still too big: none, every item kept
    assert size(v) <= driver.MOST_BYTES and 'sp' not in v and len(v['modules'][0]['groups'][0]['items']) == 150 and 'more' not in v


def test_every_document_of_an_item_is_named_for_the_review_so_each_opens_there():
    """An item of many documents (eighteen in a real stability item): each is named with its place in the CTD copy, so each opens
    in the review; past ROOM_FILES_MOST they are counted (`fm`)."""
    places = {f'Examplin/m3/32p/stability-{n:02d}.pdf': [1000 * n, 10, 8, n, 20] for n in range(45)}
    r = {'slot': 'P-10', 'ctd': '3.2.P.8', 'title': {'ar': 'الثبات'}, 'state': 'present', 'documents': []}
    it = driver.room_item(r, {}, {}, {'P-10': list(places)[:18]}, places)
    assert len(it['f']) == 18 and 'fm' not in it and it['f'][17] == ['stability-17', 17000, 10, 8, 17, 20]
    it = driver.room_item(r, {}, {}, {'P-10': list(places)}, places)
    assert len(it['f']) == driver.ROOM_FILES_MOST == 40 and it['fm'] == 5


def test_his_word_from_the_review_reaches_the_list_and_his_notes_wait_for_claudes_answer(ran, tmp_path):
    """What he gives in «مراجعة الملف واستكماله» (STEPS.md §4c): `said` takes his choices into the list at once and keeps his notes
    for Claude's answer; `next` says `review` while what he sent is not answered whole — with `files` when his files went with it;
    `room <dir> notes` lists the notes that wait, `room <dir> answer` answers one (formal Arabic, and only a note of his). The
    record says who issues each item to come (`k`), his choice made since the package with what is done with the item now and
    that it is not in the package yet (`w`), each note with its answer, and when what he sent is answered whole (`request`)."""
    d, w, seen = ran
    c = copy_of(d, tmp_path / 's-test-1-review')

    def room():
        code, out = drv('room', c, 'view')
        assert code == 0, out
        v = json.loads((c / 'views' / 'room.json').read_text(encoding='utf-8'))
        return v, {i['s']: i for mod in v['modules'] for g in mod['groups'] for i in g['items']}

    def page(**more):
        doc.update(more)
        (c / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
        code, out = drv('said', c, c / 'page-run.json')
        assert code == 0, out
        return json.loads(out)

    v, items = room()
    assert 'request' not in v and 'since10' not in v and not any('w' in i or 'nt' in i for i in items.values())
    assert all(i.get('k') in (None, 'company', 'authority', 'api', 'other') for i in items.values())
    assert {i.get('k') for i in items.values() if i['st'] == 'missing'} - {None} and not any('k' in i for i in items.values() if i['st'] == 'present')
    a = next(s for s, i in items.items() if i['st'] == 'missing' and i.get('k') == 'company')
    b = next(s for s, i in items.items() if i['st'] == 'missing' and s != a)
    p = next(s for s, i in items.items() if i['st'] == 'present')
    key = lambda s: re.sub(r'[^A-Za-z0-9_-]', lambda m: '~%x~' % ord(m.group()), s)        # noqa: E731  as the page names it
    doc = json.loads((c / 'run.json').read_text(encoding='utf-8'))
    got = page(choices=dict(doc.get('choices') or {}, **{
                   key(a): {'slot': a, 'choice': 'write', 'reason': None, 'at': '2026-12-05T09:00:00.000Z'},
                   key(b): {'slot': b, 'choice': 'na', 'reason': 'لا يلزم لهذا المستحضر.', 'at': '2026-12-05T09:00:10.000Z'}}),
               notes={key(p): {'slot': p, 'text': '  النشرة   العربية في ملف منفصل. ', 'at': '2026-12-05T09:01:00.000Z'},
                      key(a): {'slot': a, 'text': '', 'at': '2026-12-05T09:01:30.000Z'}},           # one he wrote and took away
               review={'id': 'rv-1', 'at': '2026-12-05T09:02:00.000Z'})
    assert (got['choices'], got['notes'], got['refused']) == (2, 1, [])
    assert json.loads(drv('next', c)[1]) == {'do': 'review', 'request': 'rv-1', 'files': False, 'notes': 1, 'reqs': 0}
    v, items = room()
    assert (items[a]['st'], items[a]['ch'], items[a]['a'], items[a]['w']) == ('missing', ['write', None], driver.LATE_W['write'], 1)
    assert (items[b]['st'], items[b]['ch'], items[b]['w']) == ('waived', ['na', 'لا يلزم لهذا المستحضر.'], 1)
    assert items[p]['nt'] == ['النشرة العربية في ملف منفصل.', None] and 'nt' not in items[a] and 'w' not in items[p]
    assert v['since10'] == 2 and 'request' not in v                              # his note waits for its answer
    # Claude answers his note: only a note of his, only in Arabic, with no path of this machine
    code, out = drv('room', c, 'notes')
    assert code == 0 and json.loads(out) == {'notes': [{'slot': p, 'ctd': items[p]['c'], 'title': items[p]['t'], 'state': 'present',
                                                         'note': 'النشرة العربية في ملف منفصل.', 'at': '2026-12-05T09:01:00.000Z'}], 'answered': 0}
    assert drv('room', c, 'answer', a, 'تمّ.')[0] == 2 and drv('room', c, 'answer', p, 'Done.')[0] == 2
    code, out = drv('room', c, 'answer', p, f'وجدتُها في {c}/received/x.pdf، وتوضع في بندها حين يُعاد بناء الملف.')
    assert code == 0 and json.loads(out)['left'] == 0, out
    v, items = room()
    assert items[p]['nt'] == ['النشرة العربية في ملف منفصل.', 'وجدتُها في …/x.pdf، وتوضع في بندها حين يُعاد بناء الملف.']
    assert v['request'] == 'rv-1' and json.loads(drv('room', c, 'notes')[1]) == {'notes': [], 'answered': 1}
    assert json.loads(drv('next', c)[1])['do'] is None
    # his note changed: it waits again, the answer to the old one gone; taken away: gone, and what he sent is answered
    assert page(notes=dict(doc['notes'], **{key(p): {'slot': p, 'text': 'النشرة العربية في الدرايف.', 'at': '2026-12-05T10:00:00.000Z'}}),
                review={'id': 'rv-2', 'at': '2026-12-05T10:01:00.000Z'})['notes'] == 1
    assert json.loads(drv('next', c)[1]) == {'do': 'review', 'request': 'rv-2', 'files': False, 'notes': 1, 'reqs': 0}
    v, items = room()
    assert items[p]['nt'] == ['النشرة العربية في الدرايف.', None] and v['request'] == 'rv-1'
    assert 'notes' not in page(notes=dict(doc['notes'], **{key(p): {'slot': p, 'text': '', 'at': '2026-12-05T10:02:00.000Z'}}),
                               review={'id': 'rv-3', 'at': '2026-12-05T10:03:00.000Z'})
    v, items = room()
    assert 'nt' not in items[p] and v['request'] == 'rv-3' and json.loads(drv('room', c, 'notes')[1]) == {'notes': [], 'answered': 0}
    # his files went with it: answered once their own record answers them (STEPS.md §4b)
    page(review={'id': 'rv-4', 'at': '2026-12-05T11:00:00.000Z'}, supply={'id': 'rv-4', 'at': '2026-12-05T11:00:00.000Z'})
    assert json.loads(drv('next', c)[1]) == {'do': 'review', 'request': 'rv-4', 'files': True, 'notes': 0, 'reqs': 0}
    v, _ = room()
    assert v['request'] == 'rv-3'
    # kept with the dossier
    assert driver.bundle_of(c, driver.state_of(c))['room'] == json.loads((c / driver.ROOM_NOTES).read_text(encoding='utf-8'))


def test_his_notes_on_the_whole_file_wait_for_claudes_answer_as_an_items_do_and_the_record_says_the_last_of_them(ran, tmp_path):
    """The box at the end of the review (his words of 16/12: «وقفت في الاخر بدون اي سبب او حاجة مفهومة»): each of his notes on the
    whole file comes under its own slot `file:<id>`. `said` keeps it with its lines; `next` counts it with his other notes; `room
    <dir> notes` lists it as the whole file's; `room <dir> answer` answers it, at more length than an item's; the record says the
    last of them (`fn`: slot, its time as the page kept it, the answer) and no item takes one; what he sent is answered whole only
    once they are."""
    d, w, seen = ran
    c = copy_of(d, tmp_path / 's-test-1-file-notes')
    key = lambda s: re.sub(r'[^A-Za-z0-9_-]', lambda m: '~%x~' % ord(m.group()), s)        # noqa: E731  as the page names it
    doc = json.loads((c / 'run.json').read_text(encoding='utf-8'))

    def page(**more):
        doc.update(more)
        (c / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
        code, out = drv('said', c, c / 'page-run.json')
        assert code == 0, out
        return json.loads(out)

    def room():
        code, out = drv('room', c, 'view')
        assert code == 0, out
        v = json.loads((c / 'views' / 'room.json').read_text(encoding='utf-8'))
        return v, {i['s']: i for mod in v['modules'] for g in mod['groups'] for i in g['items']}

    one, two = 'file:rfn1', 'file:rfn2'
    got = page(notes={key(one): {'slot': one, 'text': '  الختم   غير واضح في المستندات المكتوبة.\n\n  وأين شهادة التركيب؟ ', 'at': '2026-12-16T19:00:00.000Z'}},
               review={'id': 'rv-f1', 'at': '2026-12-16T19:00:00.000Z'})
    assert got['notes'] == 1
    assert json.loads(drv('next', c)[1]) == {'do': 'review', 'request': 'rv-f1', 'files': False, 'notes': 1, 'reqs': 0}
    text = 'الختم غير واضح في المستندات المكتوبة.\nوأين شهادة التركيب؟'
    code, out = drv('room', c, 'notes')
    assert code == 0 and json.loads(out) == {'notes': [{'slot': one, 'ctd': '', 'title': 'الملف كله', 'state': None, 'note': text,
                                                         'at': '2026-12-16T19:00:00.000Z'}], 'answered': 0}
    v, items = room()
    assert v['fn'] == [[one, '2026-12-16T19:00:00.000Z', None]] and 'request' not in v and not any('nt' in i for i in items.values())
    answer = 'وُضع الختم بدقة أعلى على المستندات المكتوبة كلها، وطُلبت شهادة التركيب من الشركة في قائمتها. ' * 9
    assert driver.ANSWER_MOST < len(answer.strip()) < driver.FILE_ANSWER_MOST
    code, out = drv('room', c, 'answer', one, answer)
    assert code == 0 and json.loads(out)['left'] == 0, out
    v, _ = room()
    assert v['fn'] == [[one, '2026-12-16T19:00:00.000Z', answer.strip()]] and v['request'] == 'rv-f1'
    assert json.loads(drv('next', c)[1])['do'] is None
    # a second waits; the first stays answered, both said in their order
    page(notes=dict(doc['notes'], **{key(two): {'slot': two, 'text': 'راجِع اسم المفوَّض بالتوقيع.', 'at': '2026-12-16T19:30:00.000Z'}}),
         review={'id': 'rv-f2', 'at': '2026-12-16T19:30:00.000Z'})
    assert json.loads(drv('next', c)[1]) == {'do': 'review', 'request': 'rv-f2', 'files': False, 'notes': 1, 'reqs': 0}
    v, _ = room()
    assert v['fn'] == [[one, '2026-12-16T19:00:00.000Z', answer.strip()], [two, '2026-12-16T19:30:00.000Z', None]] and v['request'] == 'rv-f1'
    # the record says the last ten of them
    page(notes=dict(doc['notes'], **{key(f'file:rfm{i:02}'): {'slot': f'file:rfm{i:02}', 'text': f'ملاحظة {i}.', 'at': f'2026-12-16T20:{i:02}:00.000Z'}
                                     for i in range(10)}), review={'id': 'rv-f3', 'at': '2026-12-16T20:30:00.000Z'})
    v, _ = room()
    assert [x[0] for x in v['fn']] == [f'file:rfm{i:02}' for i in range(10)]
    assert len(json.loads(drv('room', c, 'notes')[1])['notes']) == 11      # all that wait are listed for Claude


def test_his_press_to_build_the_file_again_serves_his_send_first_then_step_8_for_an_item_to_write_then_9_and_10(ran, tmp_path):
    """«حدّث الملف بما أضفت» (STEPS.md §4d): the page asks steps 9 and 10 again, each with the press's id (`update`). `next` gives
    what he sent first (his send from the review), then step 8 again while an item he chose to have written since step 8 ended
    waits (`write`: its items; the request of step 8 that stands) — never over a step 8 that waits for him or failed — then 9 and
    10, each with the press's id. The review's record counts the items step 8 writes first (`write`)."""
    d, w, seen = ran
    c = copy_of(d, tmp_path / 's-test-1-update')
    key = lambda s: re.sub(r'[^A-Za-z0-9_-]', lambda m: '~%x~' % ord(m.group()), s)        # noqa: E731  as the page names it
    doc = json.loads((c / 'run.json').read_text(encoding='utf-8'))

    def page(**more):
        doc.update(more)
        (c / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
        code, out = drv('said', c, c / 'page-run.json')
        assert code == 0, out
        return json.loads(out)

    def room():
        code, out = drv('room', c, 'view')
        assert code == 0, out
        v = json.loads((c / 'views' / 'room.json').read_text(encoding='utf-8'))
        return v, {i['s']: i for mod in v['modules'] for g in mod['groups'] for i in g['items']}

    v, items = room()
    assert 'write' not in v and driver.to_write(c) == []
    a = next(s for s, i in items.items() if i['st'] == 'missing' and i.get('k') == 'company')
    time.sleep(1.1)                                                     # his choice comes after the package was built (a clock of seconds)
    of10, r8 = doc['asked']['10']['id'], doc['asked']['8']['id']
    up = {'id': 'up-1', 'at': '2026-12-06T12:00:00.000Z', 'of10': of10, 'review': 'rv-u', 'write': True}
    got = page(choices=dict(doc.get('choices') or {}, **{key(a): {'slot': a, 'choice': 'write', 'reason': None, 'at': '2026-12-06T11:59:00.000Z'}}),
               review={'id': 'rv-u', 'at': up['at']}, update=up,
               asked=dict(doc['asked'], **{'9': {'id': 'r-9-up', 'at': up['at'], 'update': 'up-1'}, '10': {'id': 'r-10-up', 'at': up['at'], 'update': 'up-1'}}))
    assert got['choices'] == 1 and driver.to_write(c) == [a]
    assert json.loads(drv('next', c)[1]) == {'do': 'review', 'request': 'rv-u', 'files': False, 'notes': 0, 'reqs': 0}      # what he sent, first
    v, items = room()
    assert (v['write'], v['since10'], v['request'], items[a]['w']) == (1, 1, 'rv-u', 1)
    assert json.loads(drv('next', c)[1]) == {'do': 'run', 'step': 8, 'title': 'التصحيح وبناء الناقص', 'request': r8, 'refused': None,
                                             'update': 'up-1', 'write': [a]}
    # step 8 run again: Claude's part goes on, or waits for him — never run again over it
    st = driver.state_of(c)
    st['steps']['8'] = {'state': 'running', 'started': driver.now(), 'request': r8, 'program': driver.now()}
    driver.write(c / 'steps.json', st)
    assert json.loads(drv('next', c)[1]) == {'do': 'continue', 'step': 8, 'title': 'التصحيح وبناء الناقص', 'resumed': False}
    st['steps']['8'].update(state='needs', held=driver.now())
    driver.write(c / 'steps.json', st)
    got = json.loads(drv('next', c)[1])
    assert (got['do'], got['step'], got['request'], got['update']) == ('run', 9, 'r-9-up', 'up-1') and got['refused'] and 'write' not in got
    st['steps']['8'] = {'state': 'done', 'started': st['steps']['8']['started'], 'ended': driver.now(), 'request': r8}
    driver.write(c / 'steps.json', st)
    assert driver.to_write(c) == []
    assert json.loads(drv('next', c)[1]) == {'do': 'run', 'step': 9, 'title': 'الملف الإلكتروني', 'request': 'r-9-up', 'refused': None, 'update': 'up-1'}
    st['steps']['9'] = {'state': 'done', 'started': driver.now(), 'ended': driver.now(), 'request': 'r-9-up'}
    driver.write(c / 'steps.json', st)
    assert json.loads(drv('next', c)[1]) == {'do': 'run', 'step': 10, 'title': 'التقرير', 'request': 'r-10-up', 'refused': None, 'update': 'up-1'}
    # a step asked by his own hand carries no `update`
    assert 'update' not in ask(c, doc, 9)



def test_his_press_to_fix_the_review_notes_gives_claudes_round_then_step_8_then_9_a_second_round_and_10(ran, tmp_path):
    """«صحّح ملاحظات المراجعة» (his order of 7/12, STEPS.md §4e) is «حدّث الملف بما أضفت» with `fix`, the press's first id. `next` gives
    Claude's round on every open note of the review first — `room all`: each note with its items' issuers, and the items still
    missing with who issues each, whether the program writes it and his choice on it. Only while the press goes on does Claude's
    word take a note on an item that holds nothing the program made (handed or asked: never «corrected» by a word). `fixed` keeps
    the items step 8 writes for it — only one the company issues and the program writes, never one his choice keeps for himself,
    its why in formal Arabic — and «أعد المحاولة» keeps the round. Then step 8 with them, step 9, a second round on what the file
    built again still has (nothing written again in it), and step 10 only once every note is settled. The review's record says
    what the round made of the notes, and how many of his questions wait in step 7's tab."""
    d, w, seen = ran
    c = copy_of(d, tmp_path / 's-test-1-fix')
    doc = json.loads((c / 'run.json').read_text(encoding='utf-8'))
    slot = lambda x: re.search(r'\[([^\]]+)\]$', x).group(1)                  # noqa: E731  an item as `room` names it: its slot last

    def page(**more):
        doc.update(more)
        (c / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
        code, out = drv('said', c, c / 'page-run.json')
        assert code == 0, out

    def said(*args):
        code, out = drv('room', c, *args)
        return code, (json.loads(out) if code == 0 else out)

    def view():
        code, out = drv('room', c, 'view')
        assert code == 0, out
        return json.loads((c / 'views' / 'room.json').read_text(encoding='utf-8'))

    code, got = said('all')
    assert code == 0, got
    notes, missing = got['open'], got['missing']
    assert said('own') == (0, {'open': [], 'settled': got['settled']}) and notes    # the program's own check left none; the review more
    assert all(n['may'] == ['handed', 'asked'] and n['issuers'] and not n['ours'] for n in notes)   # on items holding nothing it made
    assert len({n['key'] for n in notes}) == len(notes)
    company = [m for m in missing if m['writes'] and not m.get('his')]
    others = [m for m in missing if not m['writes']]
    kept = [m for m in missing if m.get('his') in ('have', 'request', 'na') and m['writes']]
    assert company and kept and others and all(m['why_not'] for m in others)
    assert all(m['issuer'].endswith('(company)') for m in company) and any(not m['issuer'].endswith('(company)') for m in others)
    hand = lambda n, more='': {'key': n['key'], 'how': 'handed', 'why': f'بيانات لا تحملها صفحات الملف (تجربة){more}.',  # noqa: E731
                               'item': f"استكمال للتجربة: {n['key']}", 'who': 'الشركة المصنّعة'}
    # without his press: Claude's word takes only the program's own notes, and there is no round to keep
    code, out = said('settle', json.dumps(hand(notes[0]), ensure_ascii=False))
    assert code == 2 and 'room <dir> own' in out
    code, out = said('fixed', json.dumps({'write': []}))
    assert code == 2 and 'no «صحّح ملاحظات المراجعة»' in out
    base = view()
    assert 'fix' not in base
    # his press (the page's own words for it: tests/test_steps_page.py)
    time.sleep(1.1)                                                     # what Claude settles now comes after (a clock of seconds)
    at, of10, r8 = driver.now(), doc['asked']['10']['id'], doc['asked']['8']['id']
    up = {'id': 'fx-1', 'at': at, 'began': at, 'of10': of10, 'review': None, 'write': None, 'fix': 'fx-1'}
    page(update=up, asked=dict(doc['asked'], **{'9': {'id': 'r-9-fx', 'at': at, 'update': 'fx-1'},
                                                 '10': {'id': 'r-10-fx', 'at': at, 'update': 'fx-1'}}))
    assert json.loads(drv('next', c)[1]) == {'do': 'fix', 'round': 1, 'request': 'fx-1', 'update': 'fx-1', 'open': len(notes)}
    made = c / 'work' / 'model.json'                                    # a model made by an earlier program: its notes had no keys
    raw, old = made.read_bytes(), json.loads(made.read_text(encoding='utf-8'))
    for r in old['requirements']:
        for i in r.get('issues') or []:
            i.pop('key', None)
    made.write_text(json.dumps(old, ensure_ascii=False), encoding='utf-8')
    got = json.loads(drv('next', c)[1])                                 # never «nothing to settle»: made again first
    assert (got['do'], got['round'], 'open' in got) == ('fix', 1, False) and 'earlier program' in got['refused'] and '$W model $D/work' in got['refused']
    code, out = said('all')
    assert code == 2 and 'earlier program' in out
    code, out = drv('run', c, 10)
    assert code == 2 and 'earlier program' in out
    made.write_bytes(raw)
    code, out = said('settle', json.dumps({'key': notes[0]['key'], 'how': 'corrected', 'why': 'قيل إنها صُحِّحت.'}, ensure_ascii=False))
    assert code == 2 and 'goes only when the document is corrected (or its item written anew)' in out     # never «corrected» by a word
    assert said('settle', json.dumps(hand(notes[0]), ensure_ascii=False)) == (0, {'settled': [notes[0]['key']], 'left': len(notes) - 1})
    q = {'key': notes[1]['key'], 'how': 'asked', 'why': 'قرار لا يملكه إلا صاحب الملف (تجربة).', 'item': 'بند للتجربة', 'value': 'أ',
         'options': [{'value': 'أ', 'where': '3.2.P.1'}, {'value': 'ب', 'where': '3.2.P.5.1'}]}
    assert said('settle', json.dumps(q, ensure_ascii=False))[0] == 0
    # what step 8 writes for it: only an item the company issues and the program writes, never one his choice keeps
    a, why = slot(company[0]['item']), 'يُكتب من صفحات الملف (تجربة).'
    for words, part in (({'write': 'M1-15'}, 'an empty list'), ({'write': [{'item': 'no-such-item', 'why': why}]}, 'not an item'),
                        ({'write': [{'item': slot(others[0]['item']), 'why': why}]}, 'does not write it'),
                        ({'write': [{'item': slot(kept[0]['item']), 'why': why}]}, 'his choice'),
                        ({'write': [{'item': a, 'why': 'written from the pages.'}]}, 'formal Arabic')):
        code, out = said('fixed', json.dumps(words, ensure_ascii=False))
        assert code == 2 and part in out, (words, out)
    assert said('fixed', json.dumps({'write': [{'item': a, 'why': why}] * 2}, ensure_ascii=False)) == \
        (0, {'fix': 'fx-1', 'write': [a], 'open': len(notes) - 2})
    v = view()
    assert v['fix'] == {'request': 'fx-1', 'at': v['fix']['at'], 'write': 1, 'how': {'handed': 1, 'asked': 1}} and v['fix']['at'] >= at
    assert v['asks'] == (base.get('asks') or 0) + 1 and v['write'] == 1    # his question waits in step 7's tab; one item to write
    assert any(x['item'] == 'بند للتجربة' and x['state'] == 'open' for x in record(c, 7)['questions'])
    step8 = {'do': 'run', 'step': 8, 'title': 'التصحيح وبناء الناقص', 'request': r8, 'refused': None, 'update': 'fx-1', 'write': [a],
             'fix': [{'item': a, 'why': why}]}
    assert json.loads(drv('next', c)[1]) == step8
    # «أعد المحاولة»: a new press keeps the first one's id, and Claude's round with it
    page(update=dict(up, id='fx-2'), asked=dict(doc['asked'], **{'9': {'id': 'r-9-fx2', 'at': at, 'update': 'fx-2'},
                                                                  '10': {'id': 'r-10-fx2', 'at': at, 'update': 'fx-2'}}))
    assert json.loads(drv('next', c)[1]) == dict(step8, update='fx-2')
    # step 8 built again failed in it (its runs are the program's own: tests above): the round's item still waits, and «أعد المحاولة»
    # from step 8 gives it with the round's words
    st = driver.state_of(c)
    st['steps']['8'] = {'state': 'failed', 'started': driver.now(), 'ended': driver.now(), 'request': r8, 'fault': 'تعذّر للتجربة.'}
    driver.write(c / 'steps.json', st)
    assert driver.to_write(c) == [a]
    page(update=dict(up, id='fx-3'), asked=dict(doc['asked'], **{str(n): {'id': f'r-{n}-fx3', 'at': at, 'update': 'fx-3'} for n in (8, 9, 10)}))
    assert json.loads(drv('next', c)[1]) == dict(step8, request='r-8-fx3', update='fx-3')
    # step 8 and step 9 built again: the round is not done again
    st['steps']['8'] = {'state': 'done', 'started': driver.now(), 'ended': driver.now(), 'request': 'r-8-fx3'}
    driver.write(c / 'steps.json', st)
    assert driver.to_write(c) == []
    assert json.loads(drv('next', c)[1]) == {'do': 'run', 'step': 9, 'title': 'الملف الإلكتروني', 'request': 'r-9-fx3', 'refused': None,
                                             'update': 'fx-3'}
    code, out = said('fixed', json.dumps({'write': []}))
    assert code == 2 and 'built again' in out
    st['steps']['9'] = {'state': 'failed', 'started': driver.now(), 'ended': driver.now(), 'request': 'r-9-fx3'}
    driver.write(c / 'steps.json', st)
    got = json.loads(drv('next', c)[1])                                 # a step 9 that failed: never a round over it
    assert (got['do'], got['step'], got['update']) == ('run', 10, 'fx-3') and got['refused']
    st['steps']['9']['state'] = 'done'
    driver.write(c / 'steps.json', st)
    left = len(notes) - 2
    assert json.loads(drv('next', c)[1]) == {'do': 'fix', 'round': 2, 'request': 'fx-1', 'update': 'fx-3', 'open': left}
    code, out = drv('run', c, 10)
    assert code == 2 and f'{left} notes of the review are open' in out and 'صحّح ملاحظات المراجعة' in out
    rest = said('all')[1]['open']
    assert len(rest) == left and notes[0]['key'] not in {n['key'] for n in rest}
    assert said('settle', json.dumps([hand(n, ' — الجولة الثانية') for n in rest], ensure_ascii=False)) == \
        (0, {'settled': [n['key'] for n in rest], 'left': 0})
    assert json.loads(drv('next', c)[1]) == {'do': 'run', 'step': 10, 'title': 'التقرير', 'request': 'r-10-fx3', 'refused': None,
                                             'update': 'fx-3'}
    assert view()['fix']['how'] == {'handed': len(notes) - 1, 'asked': 1}
    # step 10 served it: the press is over — Claude's word takes the program's own notes only again; the record keeps the round
    st['steps']['10'] = dict(st['steps']['10'], request='r-10-fx3', started=driver.now(), ended=driver.now())
    driver.write(c / 'steps.json', st)
    assert driver.fix_press(c) is None and said('own')[1]['open'] == []
    code, out = said('fixed', json.dumps({'write': []}))
    assert code == 2 and 'no «صحّح ملاحظات المراجعة»' in out
    assert view()['fix']['request'] == 'fx-1'


def test_his_press_to_fix_the_review_notes_with_nothing_left_that_ebox_fixes_builds_nothing_again(ran, tmp_path):
    """His words of 15/12: «انت بتعيد و تزيد ليه في نفس الخطوة». The review's record says what eBOX itself may still fix — its open
    notes and the items step 8 writes (`todo`) — and what waits on others: the program's drafts for his signature and stamp, the
    items still missing by who gives them, those given at a later stage (the page shows «صحّح ملاحظات المراجعة» only while eBOX has
    something to fix: tests/test_steps_page.py). A press with nothing left to fix — Claude's round writes and settles nothing, no
    note is open, nothing of his waits, steps 9 and 10 alone asked and done after every step before them — is not built again:
    `room fixed` says `same`, steps 9 and 10 take the press as they are, each record saying so first, and the review's record is
    made again. Anything that would change the file builds it again as before."""
    d, w, seen = ran
    c = copy_of(d, tmp_path / 's-test-1-same')
    doc = json.loads((c / 'run.json').read_text(encoding='utf-8'))
    made = c / 'work' / 'model.json'
    m = json.loads(made.read_text(encoding='utf-8'))
    M = driver.mmod()
    # the file after presses that settled every note, with step 8 unable to write what is missing (only their issuers hold it)
    for r in m['requirements']:
        for i in r.get('issues') or []:
            if i.get('kind') != 'to_sign' and M.open_issue(i, out=True):
                i['resolved'] = 'طُلب استكمالها ممن يصدر بياناتها: للتجربة'
        if r.get('state') == 'missing' and (r.get('issuer') or {}).get('kind') == 'company' and (r.get('obtain') or {}).get('state') in (None, 'to do'):
            r['obtain'] = {'state': 'cannot', 'by': None, 'note': 'لا ترد بياناته في صفحات الملف (تجربة).'}
    miss = [r for r in m['requirements'] if r.get('state') == 'missing']
    later = next(r for r in miss if (r.get('issuer') or {}).get('kind') == 'company')
    later['obtain'] = {'state': 'later', 'by': None, 'note': 'يقوم مقامه ملف في تسلسل eCTD (تجربة).'}
    made.write_text(json.dumps(m, ensure_ascii=False), encoding='utf-8')

    def page(**more):
        doc.update(more)
        (c / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
        code, out = drv('said', c, c / 'page-run.json')
        assert code == 0, out

    def room_rec():
        code, out = drv('room', c, 'view')
        assert code == 0, out
        return json.loads((c / 'views' / 'room.json').read_text(encoding='utf-8'))

    v = room_rec()
    todo, by, given_later = v['todo'], {}, 0
    for r in miss:                                                      # the program gives it later, or whoever issues it gives it
        if (r.get('obtain') or {}).get('state') in ('later', 'built'):
            given_later += 1
            continue
        k = (r.get('issuer') or {}).get('kind')
        k = k if k in ('company', 'api', 'authority') else 'other'
        by[k] = by.get(k, 0) + 1
    assert given_later >= 1 and by.get('company') and len(by) > 1
    assert (todo['notes'], todo['write'], todo.get('later'), todo.get('by')) == (0, 0, given_later, by) and v['counts']['missing'] == len(miss)
    assert todo['write'] + todo['later'] + sum(todo['by'].values()) == v['counts']['missing']
    assert ('an' in todo) == ('authority' in by) and all(re.search(r'[؀-ۿ]', todo[k]) for k in ('an',) if k in todo)
    signs = {i.get('doc') for r in m['requirements'] for i in r.get('issues') or [] if i.get('kind') == 'to_sign' and M.open_issue(i)}
    assert todo.get('sign', 0) == len(signs)
    # a model that cannot tell its notes (an earlier program's): no `todo`, the page offers the press as before
    old = json.loads(made.read_text(encoding='utf-8'))
    for r in old['requirements']:
        for i in r.get('issues') or []:
            if i.get('kind') != 'to_sign':
                i.pop('key', None)
                i.pop('resolved', None)
    raw = made.read_bytes()
    made.write_text(json.dumps(old, ensure_ascii=False), encoding='utf-8')
    assert 'todo' not in room_rec()
    made.write_bytes(raw)
    # his press all the same (a page of an earlier version, or one sent before the record came)
    time.sleep(1.1)
    at, of10 = driver.now(), doc['asked']['10']['id']
    was9, was10 = record(c, 9), record(c, 10)
    up = {'id': 'fx-s', 'at': at, 'began': at, 'of10': of10, 'review': None, 'write': None, 'fix': 'fx-s'}
    page(update=up, asked=dict(doc['asked'], **{'9': {'id': 'r-9-s', 'at': at, 'update': 'fx-s'}, '10': {'id': 'r-10-s', 'at': at, 'update': 'fx-s'}}))
    assert json.loads(drv('next', c)[1]) == {'do': 'fix', 'round': 1, 'request': 'fx-s', 'update': 'fx-s', 'open': 0}
    # what would build it again: each keeps the press as before
    u, run = driver.fix_press(c), json.loads((c / 'run.json').read_text(encoding='utf-8'))
    assert driver.fix_same(c, run, u)
    assert not driver.fix_same(c, run, dict(u, write=True)) and not driver.fix_same(c, run, dict(u, review='rv-1'))
    with8 = dict(run, asked=dict(run['asked'], **{'8': {'id': 'r-8-s', 'at': at, 'update': 'fx-s'}}))
    assert not driver.fix_same(c, with8, u)                             # «أعد المحاولة» from step 8: step 8 is in the press
    dj = c / 'work' / 'dossier.json'
    keep = dj.read_bytes()
    dossier = json.loads(keep)
    dossier.setdefault('settled', {})['k-test'] = {'how': 'handed', 'why': 'للتجربة.', 'at': driver.now()}
    dj.write_text(json.dumps(dossier, ensure_ascii=False), encoding='utf-8')
    assert not driver.fix_same(c, run, u)                               # Claude's word on a note in this press: the report says it
    dj.write_bytes(keep)
    st0 = (c / 'steps.json').read_bytes()
    st = driver.state_of(c)
    st['steps']['7']['ended'] = driver.now()                            # a step before them changed since: they are made again
    driver.write(c / 'steps.json', st)
    assert not driver.fix_same(c, run, u)
    (c / 'steps.json').write_bytes(st0)
    # an answer of his to a question of step 7, given or applied since the file was built: it is built again (one the build saw
    # as it is changes nothing)
    w = driver.wmod()
    ws = w.where(c / 'work') / 'state.json'
    ws0 = ws.read_bytes()
    s9 = driver.state_of(c)['steps']['9']['started']
    for a, same in (({'value': '36 شهرًا', 'at': driver.now()}, False),
                    ({'value': '36 شهرًا', 'at': s9, 'applied': True, 'applied_at': driver.now()}, False),
                    ({'value': '36 شهرًا', 'at': '2000-01-01T00:00:00Z', 'applied': True, 'applied_at': '2000-01-01T00:00:00Z'}, True),
                    ({'value': '36 شهرًا', 'at': '2000-01-01T00:00:00Z'}, True)):
        wst = json.loads(ws0)
        wst.setdefault('answers', {})['q-test'] = a
        ws.write_text(json.dumps(wst, ensure_ascii=False), encoding='utf-8')
        assert driver.fix_same(c, run, u) is same, a
    ws.write_bytes(ws0)
    # nothing to fix: steps 9 and 10 take the press as they are
    code, out = drv('room', c, 'fixed', json.dumps({'write': []}))
    assert code == 0, out
    got = json.loads(out)
    assert {k: got[k] for k in ('fix', 'write', 'open', 'same')} == {'fix': 'fx-s', 'write': [], 'open': 0, 'same': [9, 10]}
    assert got['views'] == {k: str(c.resolve() / 'views' / f'{k}.json') for k in ('9', '10', 'room')}
    assert json.loads(drv('next', c)[1]) == {'do': None, 'last': {'step': 10, 'state': 'done'}}
    st = driver.state_of(c)
    for n, was, rid in ((9, was9, 'r-9-s'), (10, was10, 'r-10-s')):
        s = st['steps'][str(n)]
        assert s['request'] == rid and s['same']['was'] == was['request'] and (s['started'], s['ended']) == (was['started'], was['ended'])
        now_ = json.loads((c / 'views' / f'{n}.json').read_text(encoding='utf-8'))
        assert now_['request'] == rid and now_['alerts'][0] == {'tone': 'ok', 'text': driver.SAME_W[n]} and now_['alerts'][1:] == was['alerts']
        assert {k: x for k, x in now_.items() if k not in ('at', 'request', 'alerts', 'same')} == {k: x for k, x in was.items() if k not in ('at', 'request', 'alerts')}
        assert 'لم يُعَد بناء' in now_['alerts'][0]['text'] and 'صحّح ملاحظات المراجعة' in now_['alerts'][0]['text']
    v = room_rec()
    assert v['of10'] == 'r-10-s' and v['fix'] == {'request': 'fx-s', 'at': v['fix']['at'], 'write': None, 'how': None, 'same': 1}
    code, out = drv('room', c, 'fixed', json.dumps({'write': []}))
    assert code == 2 and 'no «صحّح ملاحظات المراجعة»' in out           # served: no second answer to it
    # the step run again: its record no longer says so
    st['steps']['9'] = {'state': 'done', 'started': driver.now(), 'ended': driver.now(), 'request': 'r-9-s'}
    driver.write(c / 'steps.json', st)
    assert record(c, 9)['alerts'][:1] != [{'tone': 'ok', 'text': driver.SAME_W[9]}]
    # a press with something of his to put in: built again as before
    (c / 'steps.json').write_bytes(st0)
    time.sleep(1.1)
    at2 = driver.now()
    up2 = {'id': 'fx-t', 'at': at2, 'began': at2, 'of10': of10, 'review': None, 'write': True, 'fix': 'fx-t'}
    page(update=up2, asked=dict(doc['asked'], **{'9': {'id': 'r-9-t', 'at': at2, 'update': 'fx-t'}, '10': {'id': 'r-10-t', 'at': at2, 'update': 'fx-t'}}))
    code, out = drv('room', c, 'fixed', json.dumps({'write': []}))
    assert code == 0 and json.loads(out) == {'fix': 'fx-t', 'write': [], 'open': 0}, out
    got = json.loads(drv('next', c)[1])
    assert (got['do'], got['step'], got['request'], got['update']) == ('run', 9, 'r-9-t', 'fx-t')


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
    copy_of(d, c)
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
    # this run's package: an output of the very bytes the page holds keeps its parts there; the earlier run's parts of the others
    # are deleted before the upload (the vaccine's of 7/12: its earlier package left no room for the new one)
    code, out = wk('package', c / 'work')
    assert code == 0, out
    p2 = json.loads(out[out.find('{'):])
    dl2 = json.loads((c / 'work' / 'report.json').read_text(encoding='utf-8'))['deliver']
    same = [o['key'] for o in outs if hashlib.sha256(Path(dl2[o['key']]).read_bytes()).hexdigest() == o['sha256']]
    assert p2['kept'] == [o['title'] for o in outs if o['key'] in same] and len(same) < len(outs)
    assert sorted(p2['delete']) == sorted(x['asset'] for o in outs if o['key'] not in same for x in o['parts'])
    assert 'package' not in record(c, 10)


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
    # the store's copy of the run document is read once: a wake that did not read it from the store again is told to
    code, out = drv('page', d, 's-made-1')
    assert code == 1 and 'collection runs' in out and not (store / 'runs' / 's-made-1.json').exists()
    # the next wake: his sheets are read from the store again; as they were, nothing is done with them
    put('runs', 's-made-1', run)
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
                                                         'asked': [2, 3, 4], 'kept': 'kept/s-made-3'}
    assert not (d / 'steps.json').exists() and not (d / 'page-inputs.json').exists() and not (d / 'work').exists()
    code, out = drv('said', d, store / 'runs' / 's-made-3.json')                # his word is given to a dossier, never to an empty folder:
    assert code == 2 and 'REFUSED' in out and not (d / 'steps.json').exists()    # one begun by it could no longer be brought back
    code, out = drv('fail', d, 2, 'تعذّرت هذه الخطوة.')                           # nor is a failure: the folder would pass for a
    assert code == 2 and 'REFUSED' in out and not (d / 'steps.json').exists()    # dossier of that one step, and `page` would not say lost
    code, out = drv('restore', d, 's-made-3')                                   # and nothing of this one was kept in his page
    assert code == 0 and json.loads(out)['then'] == 'lost' and 'لم تبقَ' in json.loads(out)['tell'] and not (d / 'work').exists()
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
    cut = {'do': 'run', 'step': 1, 'title': 'القراءة', 'request': 'r-1-0', 'refused': None, 'interrupted': True, 'files': 'placed'}     # his files stand: the reading itself
    assert json.loads(drv('next', d)[1]) == cut
    # a run of this program, still going, and its number given to another program: each says when it is up — the machine lets the
    # starter go on before the started program's words are set (an empty /proc/<pid>/cmdline, 35 times in 300 here)
    up = 'import time; print(1, flush=True); time.sleep(120)'
    going = subprocess.Popen([sys.executable, '-c', up, 'driver.py'], stdout=subprocess.PIPE)
    other = subprocess.Popen([sys.executable, '-c', up, 'test_steps_driver.py'], stdout=subprocess.PIPE)
    try:
        assert going.stdout.readline() and other.stdout.readline()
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
            p.stdout.close()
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


SLEEP = 'import time; time.sleep(300)'
WITH_A_CHILD = ('import subprocess, sys, time\n'
                'k = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)", "stage"])\n'
                'open(sys.argv[-1], "w").write(str(k.pid))\ntime.sleep(300)')


def state_of_pid(pid):
    """A process as the machine shows it: None once it is gone, 'Z' ended and not yet collected."""
    try:
        return Path(f'/proc/{pid}/stat').read_text(errors='replace').rsplit(')', 1)[-1].split()[0]
    except OSError:
        return None


@pytest.mark.skipif(not Path('/proc/self').exists(), reason='the machine does not show its processes')
def test_a_dossier_he_cancelled_is_stopped_and_removed(tmp_path):
    """«إلغاء الملف» in the page deletes the dossier there; here its work is stopped and its folder removed — only on his word as
    the store holds it (the run document carries `cancelled`, or is not there any more), only for that dossier's own folder, and
    never another dossier's run or a process that merely stands in the folder. What the folder knew it had put in the page's
    store is said, for the session to clear what is left of it: never his uploads, never the company's images."""
    d, doc = bare(tmp_path, 'mine')
    other, _ = bare(tmp_path, 'other')
    sid, run_file = SHEET['id'], d / 'store' / 'runs' / f"{SHEET['id']}.json"
    (d / 'received' / 'Combined dossier.pdf').write_bytes(b'%PDF-1.4 made up')
    a = {k: c * 32 for k, c in zip(('result', 'part', 'line', 'part_id', 'kept', 'kept_store', 'upload', 'stamp'), '12345678')}
    put = lambda f, v: (f.parent.mkdir(parents=True, exist_ok=True), f.write_text(json.dumps(v, ensure_ascii=False), encoding='utf-8'))    # noqa: E731
    put(d / 'uploaded.json', {'0' * 64: {'asset': a['result'], 'carry': None}})
    ws = json.loads((d / 'work' / 'desk' / 'state.json').read_text(encoding='utf-8'))
    ws['package'] = {'outputs': [{'title': 'CTD', 'parts': [{'asset': a['part'], 'offset': 9, 'length': 9, 'sha256': '0' * 64}]}]}
    put(d / 'work' / 'desk' / 'state.json', ws)
    (d / 'upload-lines.txt').write_text(f'- "report.pdf" (9 bytes, application/pdf) → "/_blob/{a["line"]}" (id {a["line"]})\n', encoding='utf-8')
    put(d / 'part-ids.json', {'ctd.zip.001.pdf': a['part_id']})
    put(d / 'kept.json', {'kind': 'ebox-steps-kept', 'version': 1, 'asset': a['kept'], 'sha256': '0' * 64, 'offset': 9, 'length': 9})
    put(d / 'store' / 'kept' / f'{sid}.json', {'kind': 'ebox-steps-kept', 'version': 1, 'asset': a['kept_store'], 'sha256': '1' * 64})
    inputs = json.loads((d / 'inputs.json').read_text(encoding='utf-8'))
    put(d / 'inputs.json', dict(inputs, company={'stamp': {'id': a['stamp']}}, run={'source': {'uploads': [{'id': a['upload']}]}}))

    def whole():
        return (d / 'steps.json').exists() and (d / 'received' / 'Combined dossier.pdf').exists() and (d / 'work' / 'desk' / 'state.json').exists()

    # nothing says he cancelled it: nothing is touched
    code, out = drv('cancel', d, sid)
    assert code == 2 and 'REFUSED' in out and whole()
    put(run_file, dict(doc, asked={'1': {'id': 'r-1', 'at': '2026-12-03T10:00:00.000Z'}}))      # the run document, as he left it
    code, out = drv('cancel', d, sid)
    assert code == 2 and 'REFUSED' in out and whole()
    assert json.loads(drv('page', d, sid)[1])['then'] is None
    # he cancelled it: nothing of it is run, and his word is not given to it
    cancelled = dict(doc, asked={'1': {'id': 'r-1', 'at': '2026-12-03T10:00:00.000Z'}}, cancelled={'at': '2026-12-03T10:05:00.000Z'})
    put(run_file, cancelled)
    assert json.loads(drv('page', d, sid)[1]) == {'run': str(run_file), 'then': 'cancelled', 'inputs': None, 'get': []}
    code, out = drv('said', d, run_file)
    assert code == 2 and 'REFUSED' in out and run_file.exists() and not (d / 'run.json').exists()
    # only that dossier's own folder: not another dossier's, not a link to it, not from inside it
    assert drv('cancel', other, 's-made-9', '--gone')[0] == 2 and (other / 'steps.json').exists()
    put(other / 'store' / 'runs' / 's-made-9.json', {'cancelled': {'at': '2026-12-03T10:05:00.000Z'}})
    code, out = drv('cancel', other, 's-made-9')
    assert code == 2 and 'not the folder of dossier s-made-9' in out and (other / 'steps.json').exists()
    (tmp_path / sid).symlink_to(d)
    code, out = drv('cancel', tmp_path / sid, sid)
    assert code == 2 and 'a link' in out and whole()
    inside = subprocess.run([sys.executable, str(DRIVER), 'cancel', '.', sid], cwd=str(d), capture_output=True, text=True, timeout=60)
    assert inside.returncode == 2 and 'from outside' in inside.stdout and whole()
    assert drv('cancel', d, '..', '--gone')[0] == 1 and drv('cancel', d, 'a/b', '--gone')[0] == 1 and whole()
    # what works on it: a step's run with a stage under it, a run named from beside the folder, a stage left by a run that died
    child_pid = tmp_path / 'child.pid'
    going = subprocess.Popen([sys.executable, '-c', WITH_A_CHILD, 'driver.py', 'run', str(d), '3', str(child_pid)])
    beside = subprocess.Popen([sys.executable, '-c', SLEEP, 'driver.py', 'restore', 'mine', sid], cwd=str(tmp_path))
    left_pid = tmp_path / 'left.pid'
    subprocess.run([sys.executable, '-c', 'import subprocess, sys\nk = subprocess.Popen([sys.executable, "-c", sys.argv[1], "worker.py", "stage", '
                    'sys.argv[2]], start_new_session=True)\nopen(sys.argv[3], "w").write(str(k.pid))', SLEEP, str(d / 'work'), str(left_pid)],
                   check=True, timeout=60)
    # and what does not: another dossier's run, a process that only stands in the folder, a program that only looks like one
    others = [subprocess.Popen([sys.executable, '-c', SLEEP, 'driver.py', 'run', str(other), '3']),
              subprocess.Popen([sys.executable, '-c', SLEEP, 'note'], cwd=str(d)),
              subprocess.Popen([sys.executable, '-c', SLEEP, 'driver.py', 'run', str(tmp_path / 'mine-2'), '3'])]
    try:
        until(lambda: child_pid.exists() and child_pid.read_text().isdigit() and left_pid.exists() and left_pid.read_text().isdigit(), 30)
        child, left = int(child_pid.read_text()), int(left_pid.read_text())
        assert all(state_of_pid(x) not in (None, 'Z') for x in (going.pid, beside.pid, child, left))
        st = json.loads((d / 'steps.json').read_text(encoding='utf-8'))
        st['steps']['3'] = {'state': 'running', 'started': '2026-12-03T10:00:00Z', 'request': 'r-3', 'pid': going.pid}
        put(d / 'steps.json', st)
        t = time.time()
        code, out = drv('cancel', d, sid)
        assert code == 0, out
        assert json.loads(out) == {'cancelled': sid, 'stopped': 3, 'removed': True, 'kept': sorted([a['kept'], a['kept_store']]),
                                   'assets': sorted([a['result'], a['part'], a['line'], a['part_id']])}
        assert time.time() - t < 6                                              # each ended when told to: none was waited out
        assert not d.exists() and (other / 'steps.json').exists()
        going.wait(10), beside.wait(10)
        assert all(state_of_pid(x) in (None, 'Z') for x in (going.pid, beside.pid, child, left))
        assert all(x.poll() is None for x in others)                            # and the others go on
    finally:
        for x in (going, beside, *others):
            x.kill()
            x.wait()
        for f in (child_pid, left_pid):
            if f.exists() and f.read_text().isdigit() and state_of_pid(int(f.read_text())) not in (None, 'Z'):
                os.kill(int(f.read_text()), signal.SIGKILL)
    # said again: nothing is there, and nothing fails; and a dossier that never was on this machine
    assert json.loads(drv('cancel', d, sid, '--gone')[1]) == {'cancelled': sid, 'stopped': 0, 'removed': False, 'kept': [], 'assets': []}
    code, out = drv('page', d, sid)
    assert code == 1 and 'he cancelled this dossier' in out and f'cancel {d} {sid} --gone' in out


def test_a_process_that_will_not_end_is_made_to(tmp_path):
    """A process that does not end when it is told to is made to, after a few seconds — and one held still by someone else is
    ended all the same."""
    stubborn = subprocess.Popen([sys.executable, '-c', 'import signal, time\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\n'
                                 'open(__import__("sys").argv[1], "w").write("ready")\ntime.sleep(300)', str(tmp_path / 'ready')])
    try:
        until(lambda: (tmp_path / 'ready').exists(), 30)
        t = time.time()
        assert driver.end_all([stubborn.pid]) == []
        assert 5 < time.time() - t < 12 and stubborn.wait(10) == -signal.SIGKILL
    finally:
        stubborn.kill()
        stubborn.wait()
    assert driver.end_all([stubborn.pid]) == [] and driver.end_all([]) == []     # one that is gone, and none at all


# ---------------------------------------------------------------------------------------------- kept in his page, and made again
WHY_NOT = 'لا تذكر صفحات الملف ما يلزم لكتابته؛ تقدّمه الشركة.'
ASKED = 'ما طريقة تقديم هذه البيانات لهذا المصنّع؟'
HIS_WORDS = '3/12 10:05 — «تُضاف العبوة الثانية بعد التسجيل.»\n'
RECEIVED = ['Combined dossier.pdf', 'MODULE - I ZENTORIX.doc']
STAMP, SIGNATURE = '5' * 32, '6' * 32                                 # the company sheet's two images in the page's store
NOTHING_NEW = {'answers': 0, 'choices': 0, 'remarks': 0, 'approved': False, 'resumed': False, 'later': 0, 'refused': []}


def keep_of(d, asset):
    """`keep`, the kept file as the page's store would hold it, and `kept` given the upload call's own line for that asset:
    (what `keep` printed, the file's bytes, what `kept` printed, the pointer document)."""
    code, out = drv('keep', d)
    assert code == 0, out
    k = json.loads(out)
    pdf = Path(k['upload']).read_bytes()
    assert pdf.startswith(b'%PDF-') and len(pdf) == k['bytes']
    code, out = drv('kept', d, f'- "{k["upload"]}" ({len(pdf)} bytes, application/pdf) → "/_blob/{asset}" (id {asset})')
    assert code == 0, out
    return k, pdf, json.loads(out), json.loads((Path(d) / 'kept.json').read_text(encoding='utf-8'))


def machine(to, src, ptr=None, received=True, sid='s-test-1'):
    """A machine that has nothing of the dossier: its folder with the page's documents as the session reads them into it — the
    run document, and the pointer to the kept file when one was saved — and, when `received`, his files brought again."""
    (to / 'store' / 'runs').mkdir(parents=True)
    shutil.copy(src / 'page-run.json', to / 'store' / 'runs' / f'{sid}.json')
    if ptr is not None:
        (to / 'store' / 'kept').mkdir()
        (to / 'store' / 'kept' / f'{sid}.json').write_text(json.dumps(ptr, ensure_ascii=False), encoding='utf-8')
    if received:
        shutil.copytree(src / 'received', to / 'received')
    return to


def fetch(m, ptr, pdf):
    """The kept file read from the page's store into the machine (Artifact read with `out_dir`): named by its asset."""
    (m / 'kept').mkdir(exist_ok=True)
    (m / 'kept' / f"{ptr['asset']}.pdf").write_bytes(pdf)


def restore(m, *more, sid='s-test-1'):
    code, out = drv('restore', m, sid, *more)
    try:
        return code, json.loads(out)
    except ValueError:
        raise AssertionError(out)


def bare_of(v, *more):
    """A step's record without the time it was drawn at."""
    return {k: x for k, x in v.items() if k not in ('at', *more)}


def held(m):
    """The run document as the page holds it, as `said` last took it: the store's copy is read once (the next wake `get`s it
    anew), and the driver keeps what it took as <dir>/run.json. A change of his is then written where a new `get` puts it."""
    return json.loads((Path(m) / 'run.json').read_text(encoding='utf-8'))


def until(cond, seconds):
    end = time.time() + seconds
    while not cond():
        assert time.time() < end, 'waited too long'
        time.sleep(0.1)


def test_a_dossier_kept_before_his_choices_were_dated_takes_their_dates_from_his_page(whole, tmp_path):
    """A dossier the program kept before it kept when he gave each choice: made again, each choice is dated as his page dates the
    same choice — not the time it is made again, which would show what he chose before steps 8 to 10 as given after them (the
    review would say it is not in the submission files yet, and «حدّث الملف بما أضفت» would ask step 8 for it again)."""
    import gzip
    c, got = whole
    (tmp_path / 'kept.pdf').write_bytes(got['pdf'])
    b, why = driver.unpack(tmp_path / 'kept.pdf', got['ptr'])
    assert b and why is None and b['worker']['choices'] and all(x.get('at') for x in b['worker']['choices'].values())
    for x in b['worker']['choices'].values():                                     # as the program kept a dossier before
        del x['at']
    raw = gzip.compress(json.dumps(b, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8'), 9, mtime=0)
    pdf, at = driver.wmod().pdf_part(raw, 'kept.json.gz', 'eBOX - kept')
    ptr = dict(got['ptr'], asset='d' * 32, sha256=hashlib.sha256(raw).hexdigest(), offset=at, length=len(raw))
    m = machine(tmp_path / 's-test-1', c, ptr)
    fetch(m, ptr, pdf)
    (m / 'seal').mkdir()
    for k, name in (('stamp', STAMP), ('signature', SIGNATURE)):
        (m / 'seal' / f'{name}.png').write_bytes(got['images'][k])
    code, r = restore(m)
    assert code == 0 and r['then'] == 'restored' and r['steps'] == {str(n): 'done' for n in range(1, 11)}, r
    page = json.loads((m / 'store' / 'runs' / 's-test-1.json').read_text(encoding='utf-8'))['choices']
    page = {str(x.get('slot') or k): driver.second_of(x['at']) for k, x in page.items()}
    ws = driver.wstate(m / 'work')
    assert {i: x['at'] for i, x in ws['choices'].items()} == {i: page[i] for i in ws['choices']} and len(ws['choices']) == 2
    assert drv('room', m, 'view')[0] == 0
    v = json.loads((m / 'views' / 'room.json').read_text(encoding='utf-8'))
    assert (v.get('since10'), v.get('write')) == (None, None)
    assert driver.second_of('2026-12-05T22:33:34.074Z') == '2026-12-05T22:33:34Z' and driver.second_of('') is None
    assert wk('choice', m / 'work', 'M1-01', 'write', '', 'yesterday')[0] == 1                      # a time it cannot read is refused


@pytest.fixture(scope='module')
def kept7(ran):
    """The dossier as it waited for his review of the first assessment, kept: (its folder, the kept file's bytes, the pointer)."""
    src = ran[2]['at7']
    k, pdf, said, ptr = keep_of(src, '7' * 32)
    assert 'step8' not in k and said == {'set': {'collection': 'kept', 'doc_id': 's-test-1', 'file_path': str(src / 'kept.json')}, 'delete': None}
    return src, pdf, ptr


ROOM_NOTE = {'slot': 'M1-09', 'text': 'ملاحظة للتجربة على النشرة.', 'at': '2026-12-04T08:00:00.000Z'}   # as the page keeps it in the run document
ROOM_ANSWER = 'ردّ للتجربة.'


@pytest.fixture(scope='module')
def whole(ran, tmp_path_factory):
    """The same dossier taken to its end as a session takes his: the company's stamp and signature given with his consent, step
    8's documents written through the driver (`build`) — one from an answers file, one generated, a choice asked of him and
    answered, a call the tool refused, the item written with his choice, the rest left with their reason, `finish` — then
    steps 9 and 10, the results and the package in the page's store, his words kept, and the dossier kept."""
    from test_desk_build import COMPOSITION, COUNTRIES, S_OPTION, made_up_image
    _, _, seen = ran
    base = tmp_path_factory.mktemp('whole')
    c = base / 's-test-1'
    copy_of(seen['at8b'], c)
    work, got = c / 'work', {'texts': {'composition': json.dumps(COMPOSITION, ensure_ascii=False)}}
    for name, v in (('countries', COUNTRIES), ('option', S_OPTION)):
        got['texts'][name] = json.dumps(v, ensure_ascii=False)
        (base / f'{name}.json').write_text(got['texts'][name], encoding='utf-8')
    # his company sheet as it is with his consent and its two images (inputs.json: his two sheets as `new` kept them)
    inputs = json.loads((c / 'inputs.json').read_text(encoding='utf-8'))
    inputs['company'] = dict(COMPANY, consent={'given': True, 'at': '2026-12-01T09:00:00.000Z'}, stamp={'id': STAMP}, signature={'id': SIGNATURE})
    (c / 'inputs.json').write_text(json.dumps(inputs, ensure_ascii=False), encoding='utf-8')
    seal = driver.seal_of(inputs)
    got['images'] = {k: made_up_image(base / f'{k}.png', k).read_bytes() for k in ('stamp', 'signature')}
    code, out = drv('build', c, 'seal', base / 'stamp.png', base / 'signature.png', seal['name'], seal['title'], seal['said'])
    assert code == 0 and 'sealed' in out, out
    assert drv('build', c, 'list')[0] == 0                                      # a call that only reads
    code, out = drv('build', c, 'write', 'M1-15', '@' + str(base / 'countries.json'))
    assert code == 0 and 'gaps left in it (1)' in out, out
    code, out = drv('build', c, 'generate', 'M1-31', got['texts']['composition'])          # the answers in the call itself
    assert code == 0 and 'generated:' in out, out
    items = json.loads((work / 'build.json').read_text(encoding='utf-8'))['items']
    n = next(i for i, x in enumerate(items, 1) if x['req'] == 'S-15')
    got['item'] = items[n - 1]['item']
    got['qid'] = 'q' + hashlib.sha1(('build:' + got['item']).encode('utf-8')).hexdigest()[:8]
    code, out = drv('build', c, 'ask', f'#{n}', ASKED, 'DMF', 'CEP', 'كاملة في 3.2.S')      # an item by its number in the list
    assert code == 0 and 'asked:' in out, out
    assert drv('hold', c, 8)[0] == 0
    doc = json.loads((c / 'page-run.json').read_text(encoding='utf-8'))
    doc['answers'] = dict(doc.get('answers') or {}, **{got['qid']: 'CEP'})
    doc['resumed'] = {'8': {'held': record(c, 8)['held'], 'at': '2026-12-03T11:01:00.000Z'}}
    (c / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    said = json.loads(drv('said', c, c / 'page-run.json')[1])
    assert said['answers'] == 1 and said['resumed'] is True and not said['refused']
    got['refused'] = drv('build', c, 'write', 'NO-SUCH-ITEM', '{}')             # a call the tool does not take
    code, out = drv('build', c, 'write', got['item'], '@' + str(base / 'option.json'))
    assert code == 0 and 'written:' in out, out
    got['cannot'] = 0
    for k, x in enumerate(json.loads((work / 'build.json').read_text(encoding='utf-8'))['items'], 1):
        if x['state'] == 'to do':
            assert drv('build', c, 'cannot', f'#{k}', WHY_NOT)[0] == 0
            got['cannot'] += 1
    code, out = drv('build', c, 'finish')
    assert code == 0, out
    assert drv('close', c, 8)[0] == 0
    for k in (9, 10):
        ask(c, doc, k)
        if k == 10:
            own_check(c)
        code, out = drv('run', c, k)
        assert code == 0, out
    files = [f for call in json.loads(drv('results', c)[1])['upload'] for f in call]
    (c / 'upload-lines.txt').write_text(json.dumps({f: f'{k:032x}' for k, f in enumerate(files, 1)}), encoding='utf-8')
    code, out = drv('uploaded', c, c / 'upload-lines.txt')
    assert code == 0 and json.loads(out)['left'] == [], out
    code, out = wk('package', work)
    assert code == 0, out
    parts = json.loads(out[out.find('{'):])['upload']
    (c / 'parts.json').write_text(json.dumps({Path(f).name: f'{k:032x}' for k, f in enumerate(parts, 5000)}), encoding='utf-8')
    assert wk('packaged', work, c / 'parts.json')[0] == 0
    (c / 'said.txt').write_text(HIS_WORDS, encoding='utf-8')                    # his words from the page's threads (STEPS.md §6)
    doc['notes'] = {'M1-09': ROOM_NOTE}                                          # a note of his on an item of the review, and Claude's answer
    (c / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    assert json.loads(drv('said', c, c / 'page-run.json')[1])['notes'] == 1
    assert drv('room', c, 'answer', 'M1-09', ROOM_ANSWER)[0] == 0
    got['views'] = {k: record(c, k) for k in range(1, 11)}
    got['keep'], got['pdf'], got['said'], got['ptr'] = keep_of(c, 'c' * 32)
    return c, got


def test_what_is_done_from_step_eight_on_is_kept_in_its_order(whole, tmp_path):
    """Every call of the build tool that changes the list of the company's items goes through the driver (`build`), which keeps
    it with what it was given — the item by its id, never by its number in one list; an answers object as the text sent, and as
    a file under answers/ — then the close of step 8 and each later step's run. A call the tool refused is not kept, nor one
    that only reads. Each kept event begins where the one before it ended (the list's own files, in one line): a call made
    beside the driver shows, and so does a file given to the tool that is not one of the files read."""
    c, got = whole
    work = c / 'work'
    code, out = got['refused']
    assert code == 2 and 'REFUSED' in out
    log = json.loads((c / 'build-calls.json').read_text(encoding='utf-8'))
    ev = log['events']
    assert [e.get('cmd') or ('close' if 'close' in e else f"run {e['run']}") for e in ev] == \
        ['write', 'generate', 'ask', 'write'] + ['cannot'] * got['cannot'] + ['finish', 'close', 'run 9', 'run 10']
    assert got['cannot'] > 5 and log['supplied'] is False and log['asks'] is None
    first, gen, asked, second = ev[:4]
    assert (first['text'], gen['text'], second['text']) == (got['texts']['countries'], got['texts']['composition'], got['texts']['option'])
    for e in (first, gen, second):                                              # the answers as sent: a file by its item and its own text
        name = e['args'][1].removeprefix('@answers/')
        assert e['args'][1].startswith('@answers/') and name == driver.answers_name(e['args'][0], e['text'])
        assert (c / 'answers' / name).read_text(encoding='utf-8') == e['text']
    assert asked['args'] == [got['item'], ASKED, 'DMF', 'CEP', 'كاملة في 3.2.S'] and second['args'][0] == got['item']
    ids = {x['item'] for x in json.loads((work / 'build.json').read_text(encoding='utf-8'))['items']}
    assert all(e['args'][0] in ids for e in ev if e.get('cmd') in driver.BUILD_ITEM)          # never «#3»
    at = log['base']
    for e in ev:
        if 'stamp' in e:
            assert e['before'] == at
            at = e['stamp']
    assert at == driver.stamp(work) and ev[-3] == {'close': 8, 'note': 'كُتبت مستندات الشركة التي تكفي لها صفحات الملف.'}
    shas = {driver.sha_of(c / 'received' / n) for n in RECEIVED}
    assert driver.calls_ok(work, log, shas) == (True, None) and got['keep']['step8'] == 'kept'
    no = lambda log_, w=work: driver.calls_ok(w, log_, shas)                     # noqa: E731
    assert no(None)[0] is False and 'not kept' in no(None)[1]
    assert 'earlier run' in no(dict(log, supplied=True))[1]
    assert 'beside' in no(dict(log, events=ev[:1] + ev[2:]))[1]                  # a call missing from what was kept
    outside = [dict(ev[0], files={'1': {'name': 'signed elsewhere.pdf', 'sha256': 'f' * 64}})] + ev[1:]
    assert 'signed elsewhere.pdf' in no(dict(log, events=outside))[1]
    other = tmp_path / 'work'
    other.mkdir()
    for name in driver.BUILD_OWN:
        if (work / name).exists():
            shutil.copy(work / name, other / name)
    assert no(log, other) == (True, None)
    (other / 'build.json').write_text((other / 'build.json').read_text(encoding='utf-8') + ' ', encoding='utf-8')
    assert 'beside' in no(log, other)[1]                                         # the list changed, and no kept call changed it


def test_the_whole_dossier_comes_back_on_a_machine_that_has_nothing_of_it(whole, tmp_path):
    """The session's machine was replaced after step 10. From what `keep` left in the page's store — one file and a pointer to
    it — `restore` reads the same files again, puts Claude's decisions and his own word back by the base program's own
    commands, and makes each step again in its order: step 8's documents are written again from the kept calls, signed and
    stamped again, without being thought out again. Every tab's record is the one the page holds, nothing of his word is given
    twice, nothing is left to do, and the dossier kept again is the same record. Then he asks for the report again: the
    results made on this machine take the place of the ones in the store."""
    c, got = whole
    ptr, m = got['ptr'], machine(tmp_path / 's-test-1', c, got['ptr'])
    run = m / 'store' / 'runs' / 's-test-1.json'
    assert got['said'] == {'set': {'collection': 'kept', 'doc_id': 's-test-1', 'file_path': str(c / 'kept.json')}, 'delete': None}
    assert json.loads(drv('page', m, 's-test-1')[1])['then'] == 'lost'
    assert restore(m) == (0, {'then': 'read', 'asset': ptr['asset'], 'out_dir': str(m / 'kept')})
    fetch(m, ptr, got['pdf'])
    code, r = restore(m)                                                        # his files are there; the company's two images are not
    assert r['then'] == 'inputs' and r['seal'] == {'stamp': STAMP, 'signature': SIGNATURE, 'dir': str(m / 'seal')} and r['missing'] == []
    assert sorted(x['name'] for x in r['need']) == RECEIVED and all(x['bytes'] == (c / 'received' / x['name']).stat().st_size for x in r['need'])
    (m / 'seal').mkdir()
    for name in (STAMP, SIGNATURE):                                             # an image that is not the one the documents were stamped with
        (m / 'seal' / f'{name}.png').write_bytes(got['images']['signature'])
    assert restore(m)[1]['then'] == 'inputs' and not (m / 'work').exists()
    (m / 'seal' / f'{STAMP}.png').write_bytes(got['images']['stamp'])
    start = time.time()
    code, r = restore(m, 'session_other')                                       # another session makes it again: a product's own chat
    assert code == 0 and r == {'then': 'restored', 'steps': {str(n): 'done' for n in range(1, 11)}, 'made_again': list(range(1, 11)), 'back': [],
                               'why_back': None, 'differs': [], 'records': [], 'extra': [], 'later': [], 'seal': True, 'letterhead': None, 'program_changed': False, 'gaps': False}, r
    print(f'\nrestore: {time.time() - start:.0f} s for the ten steps')
    assert restore(m) == (0, r)                                                 # asked again: the same answer, nothing made twice
    for n in range(1, 11):                                                      # each tab's record, as the page holds it
        assert bare_of(record(m, n)) == bare_of(got['views'][n]), n
    assert json.loads(drv('page', m, 's-test-1')[1]) == {'run': str(run), 'then': None, 'inputs': None, 'get': []}
    assert json.loads(drv('said', m, run)[1]) == NOTHING_NEW
    assert json.loads(drv('next', m)[1]) == {'do': None, 'last': {'step': 10, 'state': 'done'}}
    kept = json.loads(drv('keep', m)[1])                                        # the same dossier is the same record
    recs = kept.pop('records')
    assert kept == {'upload': None, 'unchanged': True, 'step8': 'kept'}
    assert {str(n) for n in range(1, 11)} <= {r['doc_id'] for r in recs}        # keep re-asserts the ten step tabs on the restored machine
    ws, was = driver.wstate(m / 'work'), driver.wstate(c / 'work')
    assert ws['package'] == was['package'] and ws['results'] == was['results']
    # the session that serves the dossier is this machine's own, and no part of the record: kept by one session and made
    # again by another, the dossier is `unchanged` (13/12: a product's chat was asked to upload the same dossier again)
    assert (ws['session'], was['session']) == ('session_other', 'session_steps')
    his = lambda s: ({q: [a.get(k) for k in ('value', 'applied', 'note')] for q, a in s['answers'].items()},          # noqa: E731
                     {i: [x.get(k) for k in ('choice', 'reason')] for i, x in s['choices'].items()})
    assert his(ws) == his(was) and got['qid'] in ws['answers'] and set(ws['choices']) == {'M1-01', 'M1-02'}
    dated = lambda s: {i: x.get('at') for i, x in s['choices'].items()}         # noqa: E731
    assert dated(ws) == dated(was) and all(dated(was).values())                 # his choices, dated as he gave them — not as made again
    # the review after it: what he chose before the steps ran is in them, on this machine as before it was replaced
    there = copy_of(c, tmp_path / 'there')
    room = lambda x: (drv('room', x, 'view'), json.loads((x / 'views' / 'room.json').read_text(encoding='utf-8')))[1]   # noqa: E731
    assert [room(x).get(k) for x in (there, m) for k in ('since10', 'write')] == [None] * 4
    built = lambda x: sorted(b['req'] for b in json.loads((x / 'work' / 'built.json').read_text(encoding='utf-8')))  # noqa: E731
    assert built(m) == built(c) == ['M1-15', 'M1-31', 'S-15']
    assert (m / 'said.txt').read_text(encoding='utf-8') == HIS_WORDS
    notes = json.loads((m / driver.ROOM_NOTES).read_text(encoding='utf-8'))
    assert notes == json.loads((c / driver.ROOM_NOTES).read_text(encoding='utf-8')) and notes['notes']['M1-09']['answer'] == ROOM_ANSWER
    seal = json.loads((m / 'work' / 'seal.json').read_text(encoding='utf-8'))
    assert seal['name'] == COMPANY['signer']['name_ar'] and Path(seal['stamp']).read_bytes() == got['images']['stamp']
    # «التقرير» asked again
    doc, before = held(m), json.loads((m / 'uploaded.json').read_text(encoding='utf-8'))
    doc['asked']['10'] = {'id': 'r-10-again', 'at': '2026-12-04T09:00:00.000Z'}
    run.write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    assert drv('said', m, run)[0] == 0
    nx = json.loads(drv('next', m)[1])
    assert (nx['do'], nx['step'], nx['request'], nx['refused']) == ('run', 10, 'r-10-again', None)
    code, out = drv('run', m, 10)
    assert code == 0, out
    changed = [f for call in json.loads(drv('results', m)[1])['upload'] for f in call]
    new = {f: f'{k:032x}' for k, f in enumerate(changed, 9000)}
    (m / 'upload-lines.txt').write_text(json.dumps(new), encoding='utf-8')
    done = json.loads(drv('uploaded', m, m / 'upload-lines.txt')[1])
    after = json.loads((m / 'uploaded.json').read_text(encoding='utf-8'))
    assert changed and done['left'] == [] and done['delete']
    assert set(done['delete']) == {v['asset'] for v in before.values()} - {v['asset'] for v in after.values()}
    shown = {f['asset'] for f in record(m, 10)['files']}
    assert set(new.values()) <= shown and not set(done['delete']) & shown
    assert json.loads(drv('keep', m)[1])['step8'] == 'kept'                     # and what is kept next follows the dossier


# ---------------------------------------------------------------------------------------------- files for the items still missing
GAP_AT, SENT_AT, LATE_AT = '2026-12-04T09:00:00.000Z', '2026-12-04T09:05:00.000Z', '2026-12-04T09:10:00.000Z'
NOT_HIS = 'ليس مستندًا لبند ناقص في هذا الملف: صفحاته مذكرة داخلية.'


def pdf_bytes(*lines):
    import io
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    combined_fixture.text_page(c, list(lines))
    c.save()
    return buf.getvalue()


def docx_bytes(*lines):
    import io
    import docx
    doc, buf = docx.Document(), io.BytesIO()
    for line in lines:
        doc.add_paragraph(line)
    doc.save(buf)
    return buf.getvalue()


def gap_upload(asset, name, raw, slot, at, parts=False):
    """A file he added in the files tab for an item, as the page keeps it (the run document's `gaps`): (its entry, the store's
    bytes of it) — a PDF the store took as it is, or any other file carried inside a PDF (index.html `carried`)."""
    sha = hashlib.sha256(raw).hexdigest()
    e = {'name': name, 'size': len(raw), 'type': '' if parts else 'application/pdf', 'kind': 'other' if parts else 'pdf', 'at': at,
         'id': asset, 'slot': slot, 'title': 'بند مصطنع', 'ctd': ''}
    if not parts:
        return dict(e, sha256=sha), {asset: raw}
    head = b'%PDF-1.7\n%\xe2\xe3\xcf\xd3\n7 0 obj\n<< /Type /EmbeddedFile /Length ' + str(len(raw)).encode() + b' >>\nstream\n'
    e['parts'] = [{'asset': asset, 'offset': len(head), 'length': len(raw), 'sha256': sha}]
    return e, {asset: head + raw + b'\nendstream\nendobj\n%%EOF\n'}


def gaps_of(d, *args):
    code, out = drv('gaps', d, *args)
    try:
        return code, json.loads(out)
    except ValueError:
        return code, out


def gap_record(d):
    code, out = drv('gaps', d, 'view')
    assert code == 0, out
    return json.loads(Path(out.strip()).read_text(encoding='utf-8'))


def bring(d, store, *more):
    """The session brings what `gaps plan` asks for (Artifact `read` of each asset into `out_dir`), then `take`."""
    code, plan = gaps_of(d, 'plan', *more)
    assert code == 0, plan
    for a in plan['assets']['ids']:
        if a in store:
            (Path(plan['assets']['out_dir']) / f'{a}.pdf').write_bytes(store[a])
    code, took = gaps_of(d, 'take', *more)
    assert code == 0, took
    return plan, took


def test_a_file_he_adds_for_a_missing_item_goes_into_its_item_and_comes_back(whole, tmp_path):
    """After «التالي» the files tab takes files for the items he is to provide, never into the reading: each file brought and
    checked as his other files are, read by Claude, and given to its item the base program's own way (the build tool's
    `supply`, kept as any call that changes the list). Once step 9 made the list, at once; before it, the file waits and goes in
    when step 9 runs — and the eCTD stage runs again with it. A file that is no document, did not arrive, is for an item that has
    its document, or is no item's is said, each with its reason; one added after his send waits for the next. Then the machine is
    replaced: the dossier comes back with his files in their items, and their record is the one the page holds."""
    c0, got = whole
    c = copy_of(c0, tmp_path / 'here' / 's-test-1')
    work = c / 'work'
    opens = list(driver.open_items(work))
    have = next(s for s, i in driver.model_items(work).items() if not i['open'])
    a, w = opens[0], opens[1]
    A = {k: f'{n:032x}' for n, k in enumerate(('cert', 'word', 'sheet', 'gone', 'memo', 'late'), 0xe0)}
    raw = {'cert': pdf_bytes('Certificate of suitability', 'A made-up certificate for a made-up substance, valid until 2029.'),
           'word': docx_bytes('Letter of access', 'A made-up letter of access to a made-up file, dated 1 December 2026.'),
           'sheet': b'PK\x03\x04 a made-up table nobody reads here', 'gone': pdf_bytes('A file the store no longer holds'),
           'memo': pdf_bytes('Internal memo', 'A made-up note that is no document of the dossier.'), 'late': pdf_bytes('Added after the send')}
    names = {'cert': 'certificate.pdf', 'word': 'letter.docx', 'sheet': 'table.xlsx', 'gone': 'gone.pdf', 'memo': 'memo.pdf', 'late': 'late.pdf'}
    ups, store = {}, {}
    for k, slot, at, parts in (('cert', a, GAP_AT, False), ('word', None, GAP_AT, True), ('sheet', w, GAP_AT, True),
                               ('gone', w, GAP_AT, False), ('memo', None, GAP_AT, False), ('late', w, LATE_AT, False)):
        ups[A[k]], held_ = gap_upload(A[k], names[k], raw[k], slot, at, parts)
        store.update(held_)
    del store[A['gone']]
    doc = held(c)
    doc.update(gaps=ups, supply={'id': 'g-1', 'at': SENT_AT})                   # «أرسل الملفات إلى Claude»
    (c / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    assert drv('said', c, c / 'page-run.json')[0] == 0
    assert json.loads(drv('next', c)[1]) == {'do': 'gaps', 'request': 'g-1'}
    plan, took = bring(c, store)
    assert plan['files'] == 5 and sorted(plan['assets']['ids']) == sorted(A[k] for k in ('cert', 'word', 'sheet', 'gone', 'memo'))
    by = {x['id']: x for x in took['took']}
    assert set(by) == {A['cert'], A['word'], A['memo']} and took['after9'] is True
    assert (by[A['cert']]['asked'], by[A['word']]['asked'], by[A['word']]['kind']) == (a, None, 'word')
    assert by[A['word']]['look'].endswith('.pdf') and Path(by[A['word']]['look']).is_file() and by[A['word']]['pages'] >= 1
    assert {x['id']: x['why'] for x in took['not']} == {A['sheet']: driver.GAP_KIND, A['gone']: driver.GAP_THERE[driver.NOT_THERE['asset']]}
    assert [x[0] for x in took['items']] == opens
    assert gaps_of(c, 'take')[1]['took'] == took['took']                         # taken, not answered yet: listed again
    # Claude's own mistakes change nothing
    before = driver.stamp(work)
    for wrong in (('no-such-item', '--seen', 'x'), (a,), (a, '--seen', 'x', '--pages', '3-9'), (a, '--seen', ' ')):
        assert gaps_of(c, 'give', A['cert'], *wrong)[0] == 2, wrong
    assert driver.gaps_state(c)['entries'][A['cert']]['state'] == 'taken' and driver.stamp(work) == before
    # step 9 made the list: the file goes into its item at once
    code, out = gaps_of(c, 'give', A['cert'], a, '--seen', 'A made-up certificate of suitability, valid until 2029.')
    assert code == 0 and out['state'] == 'placed', out
    sup = json.loads((work / 'supplied.json').read_text(encoding='utf-8'))
    assert [(x['item'], x['state'], x['name']) for x in sup] == [(a, 'ready', 'certificate.pdf')] and a not in driver.open_items(work)
    for slot in (a, have):                                                      # an item that has its document takes no other
        code, out = gaps_of(c, 'give', A['word'], slot, '--seen', 'A made-up letter of access.')
        assert code == 0 and (out['state'], out['note']) == ('refused', driver.GAP_NOT_OPEN), out
    assert gaps_of(c, 'refuse', A['memo'], NOT_HIS)[0] == 0
    assert gaps_of(c, 'refuse', A['cert'], NOT_HIS)[0] == 2                      # placed: in the dossier
    v = gap_record(c)
    st = {k: x['state'] for k, x in v['entries'].items()}
    assert st == {A['cert']: 'placed', A['word']: 'refused', A['sheet']: 'refused', A['gone']: 'missing', A['memo']: 'refused'}
    assert v['entries'][A['memo']]['note'] == NOT_HIS and v['entries'][A['cert']]['word'] == 'وُضع في بنده'
    assert v['request'] == 'g-1' and v['step9'] == 'done' and v['after9'] == 1      # every file of his send answered
    assert [x['slot'] for x in v['open']] == opens[1:] and A['late'] not in v['entries']
    assert json.loads(drv('next', c)[1])['do'] is None
    # before step 9 made the list: the file waits, and goes in when step 9 runs
    st = driver.state_of(c)
    assert driver.take_back(c, st, 8) == [9, 10]                                # as when he asks for step 8 again
    driver.write(c / 'steps.json', st)
    code, out = gaps_of(c, 'give', A['word'], w, '--seen', 'A made-up letter of access, dated 1 December 2026.')
    assert code == 0 and out['state'] == 'waiting', out
    assert gap_record(c)['entries'][A['word']]['state'] == 'waiting' and 'open' not in gap_record(c)
    ask(c, doc, 9)
    code, out = drv('run', c, 9)
    assert code == 0 and json.loads(out)['gaps'] == {'placed': 1, 'refused': 0}, out
    sup = json.loads((work / 'supplied.json').read_text(encoding='utf-8'))
    assert sorted((x['item'], x['state'], x['name']) for x in sup) == sorted([(a, 'ready', 'certificate.pdf'), (w, 'ready', 'letter.docx')])
    assert not {a, w} & driver.review_slots(work)                               # the list made again counts them as there
    r9 = record(c, 9)
    assert r9['state'] == 'done' and r9['alerts'][0] == {'tone': 'ok', 'text': 'ما أضفتَه لبنود ناقصة: وُضع ملف واحد في بنوده ودخل التسلسل.'}
    log = json.loads((c / 'build-calls.json').read_text(encoding='utf-8'))
    tail = [e.get('cmd') or ('close' if 'close' in e else f"run {e['run']}") for e in log['events']][-7:]
    assert tail == ['close', 'run 9', 'run 10', 'supply', 'run 9', 'supply', 'run 9']
    shas = {driver.sha_of(c / 'received' / n) for n in RECEIVED} | set(driver.gap_files(c))
    assert driver.calls_ok(work, log, shas) == (True, None)
    # the machine is replaced: his files come back in their items
    k, pdf, _, ptr = keep_of(c, 'd' * 32)
    assert k['step8'] == 'kept'
    m = machine(tmp_path / 'there' / 's-test-1', c, ptr)
    assert restore(m)[1]['then'] == 'read'
    fetch(m, ptr, pdf)
    code, r = restore(m)
    assert r['then'] == 'inputs' and r['gaps'] == sorted([A['cert'], A['word']]) and r['missing'] == []
    _, took = bring(m, store, '--for', 's-test-1')
    assert {x['id']: x.get('state') for x in took['took']} == {A['cert']: 'placed', A['word']: 'placed'}
    (m / 'seal').mkdir()
    for name, kind in ((STAMP, 'stamp'), (SIGNATURE, 'signature')):
        (m / 'seal' / f'{name}.png').write_bytes(got['images'][kind])
    code, r = restore(m)
    assert code == 0 and (r['then'], r['back'], r['differs'], r['gaps']) == ('restored', [], [], True), r
    assert r['steps'] == {**{str(n): 'done' for n in range(1, 10)}, '10': 'waiting'}
    sup_m = json.loads((m / 'work' / 'supplied.json').read_text(encoding='utf-8'))
    assert sorted((x['item'], x['state'], x['name']) for x in sup_m) == sorted((x['item'], x['state'], x['name']) for x in sup)
    assert bare_of(gap_record(m)) == bare_of(gap_record(c)) and bare_of(record(m, 9)) == bare_of(record(c, 9))
    kept = json.loads(drv('keep', m)[1])
    recs = kept.pop('records')
    assert kept == {'upload': None, 'unchanged': True, 'step8': 'kept'}
    assert {str(n) for n in range(1, 10)} <= {r['doc_id'] for r in recs}        # the step tabs re-asserted on the restored machine


def test_a_document_he_supplied_keeps_its_time_on_another_machine(whole, tmp_path):
    """A real dossier (13/12): made again on another machine, the documents he had supplied — in the package since its last
    build — were dated when the dossier was made again, so the review said of each that it was given after the package and
    waits for the file to be built again. A kept `supply` carries the time the document was first given (the tool's own, in
    supplied.json) and is given back with it: the review reads on the new machine as it read before, and the dossier kept
    there is the same record. A dossier kept before its calls were dated: a document that a later kept run of step 10 put in
    the package is dated when its step 8 began; one given after the last package, when it is made again. A made-up file."""
    c0, got = whole
    c = copy_of(c0, tmp_path / 'here' / 's-test-1')
    work = c / 'work'
    a = list(driver.open_items(work))[0]
    asset = f'{0xf7:032x}'
    up, store = gap_upload(asset, 'certificate.pdf', pdf_bytes('Certificate of suitability', 'A made-up certificate, valid until 2029.'), a, GAP_AT)
    doc = held(c)
    doc.update(gaps={asset: up}, supply={'id': 'g-t', 'at': SENT_AT})
    (c / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    assert drv('said', c, c / 'page-run.json')[0] == 0
    bring(c, store)
    time.sleep(1.1)                                                             # given after the package was built (a clock of seconds)
    code, out = gaps_of(c, 'give', asset, a, '--seen', 'A made-up certificate of suitability, valid until 2029.')
    assert code == 0 and out['state'] == 'placed', out

    def room(x):
        code, out = drv('room', x, 'view')
        assert code == 0, out
        v = json.loads((x / 'views' / 'room.json').read_text(encoding='utf-8'))
        return v, {i['s']: i for mod in v['modules'] for g in mod['groups'] for i in g['items']}

    given = lambda x: {r['item']: r['at'] for r in json.loads((x / 'work' / 'supplied.json').read_text(encoding='utf-8'))}    # noqa: E731
    v, items = room(c)
    assert v['since10'] == 1 and items[a]['w'] == 1                             # given after the package: it waits for the next one
    last = json.loads((c / 'build-calls.json').read_text(encoding='utf-8'))['events'][-1]
    assert (last['cmd'], last['at']) == ('supply', given(c)[a])                 # one time for the document and for its call
    for k in (9, 10):
        ask(c, doc, k)
        if k == 10:
            own_check(c)
        code, out = drv('run', c, k)
        assert code == 0, out
    v, items = room(c)
    assert v.get('since10') is None and 'w' not in items[a]                     # in the package now
    # the machine is replaced: the document comes back dated as he gave it
    k, pdf, _, ptr = keep_of(c, 'd' * 32)
    (tmp_path / 'kept.pdf').write_bytes(pdf)
    b, why = driver.unpack(tmp_path / 'kept.pdf', ptr)
    assert b and why is None, why
    ev = b['build']['events']
    assert all(('at' in e) == (e.get('cmd') == 'supply') for e in ev)           # the one call whose time is his dossier's, not a machine's
    assert [e['at'] for e in ev if e.get('cmd') == 'supply'] == [given(c)[a]]
    m = machine(tmp_path / 'there' / 's-test-1', c, ptr)
    assert restore(m)[1]['then'] == 'read'
    fetch(m, ptr, pdf)
    assert restore(m)[1]['then'] == 'inputs'
    bring(m, store, '--for', 's-test-1')
    (m / 'seal').mkdir()
    for name, kind in ((STAMP, 'stamp'), (SIGNATURE, 'signature')):
        (m / 'seal' / f'{name}.png').write_bytes(got['images'][kind])
    code, r = restore(m)
    assert code == 0 and (r['then'], r['back'], r['differs']) == ('restored', [], []), r
    assert given(m) == given(c)
    v, items = room(m)
    assert v.get('since10') is None and 'w' not in items[a]                     # the review as it read before the machine was replaced
    kept = json.loads(drv('keep', m)[1])
    assert (kept['upload'], kept['unchanged']) == (None, True)                  # the same dossier is the same record
    # a dossier kept before its calls were dated: what a later package holds is dated when its step 8 began, before the package
    import gzip
    old = [{x: y for x, y in e.items() if x != 'at'} for e in ev]
    i = next(n for n, e in enumerate(old) if e.get('cmd') == 'supply')
    began8 = driver.second_of(b['steps']['steps']['8']['started'])
    assert began8 and began8 < given(c)[a] and any(e.get('run') == 10 for e in old[i + 1:])
    assert driver.supplied_at(ev, i, began8) == given(c)[a]                     # kept with its time: as kept
    assert driver.supplied_at(old, i, began8) == began8                         # in the package since: dated before it
    assert driver.supplied_at(old + [dict(old[i])], len(old), began8) is None   # given after the last package: dated when made again
    b['build']['events'] = old
    raw = gzip.compress(json.dumps(b, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8'), 9, mtime=0)
    pdf2, off = driver.wmod().pdf_part(raw, 'kept.json.gz', 'eBOX - kept')
    ptr2 = dict(ptr, asset='e' * 32, sha256=hashlib.sha256(raw).hexdigest(), offset=off, length=len(raw))
    o = machine(tmp_path / 'before' / 's-test-1', c, ptr2)
    fetch(o, ptr2, pdf2)
    assert restore(o)[1]['then'] == 'inputs'
    bring(o, store, '--for', 's-test-1')
    (o / 'seal').mkdir()
    for name, kind in ((STAMP, 'stamp'), (SIGNATURE, 'signature')):
        (o / 'seal' / f'{name}.png').write_bytes(got['images'][kind])
    code, r = restore(o)
    assert code == 0 and (r['then'], r['back'], r['differs']) == ('restored', [], []), r
    assert given(o) == {a: began8}
    v, items = room(o)
    assert v.get('since10') is None and 'w' not in items[a]                     # not said to wait for a package it is in
    _, pdf3, _, ptr3 = keep_of(o, 'f' * 32)                                     # kept anew, with the time it now has
    (tmp_path / 'kept3.pdf').write_bytes(pdf3)
    b2, why = driver.unpack(tmp_path / 'kept3.pdf', ptr3)
    assert b2 and why is None and [e['at'] for e in b2['build']['events'] if e.get('cmd') == 'supply'] == [began8], why


def test_the_files_of_a_drive_folder_he_links_in_the_review_go_to_the_items_still_missing(whole, tmp_path):
    """His words of 8/12: «ضيف في اخر تبويب لينك فولدر درايف لتحديث النواقص». The files of the Google Drive links he gives in the
    review (the run document's `gap_drive`) go with his send as the files he adds there do, each to the item Claude finds for it:
    brought by its shared link first (steps/drive_link.py --gaps), else out of his connector's result (`gaps got`), then read and
    given to its item, or refused with the reason. One that did not come is said with what to do; listed again («حدّث القائمة») and
    sent, it is tried anew, its shared link too — once for that listing. A file listed after his send waits for the next one."""
    import base64
    import http.server
    import threading
    from test_steps_inputs import Shared, by_link

    class Link(Shared):
        files = {}

    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Link)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f'http://127.0.0.1:{srv.server_address[1]}/download?id={{id}}&export=download'
    try:
        c0, _ = whole
        c = copy_of(c0, tmp_path / 's-test-1')
        work = c / 'work'
        opens = list(driver.open_items(work))
        folder = '1made-up-gap-folder_' + 'y' * 12
        F = {k: f'1made-up-gap_{k}_' + 'x' * 12 for k in ('cert', 'memo', 'hidden', 'big', 'late')}
        raw = {'cert': pdf_bytes('Certificate of suitability', 'A made-up certificate for a made-up substance, valid until 2029.'),
               'memo': pdf_bytes('Internal memo', 'A made-up note that is no document of the dossier.'),
               'hidden': pdf_bytes('Letter of access', 'A made-up letter of access, shared with his own account only.'),
               'big': pdf_bytes('Batch analyses', 'A made-up scan, listed larger than his connector gives.'),
               'late': pdf_bytes('Added to the folder after the send')}
        size = {**{k: len(v) for k, v in raw.items()}, 'big': 12 * 1048576}
        files = [{'id': F[k], 'name': f'{k}.pdf', 'size': size[k], 'path': 'Module 1' if k == 'cert' else None, 'from': folder,
                  'at': LATE_AT if k == 'late' else GAP_AT} for k in F]
        doc = held(c)
        doc.update(gap_drive={'drives': [{'id': folder, 'kind': 'folder', 'name': 'Made-up papers', 'listed': GAP_AT, 'total': 5, 'more': 0,
                                          'native': []}], 'files': files}, supply={'id': 'g-d1', 'at': SENT_AT})        # «أرسل إلى Claude»
        (c / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
        assert drv('said', c, c / 'page-run.json')[0] == 0
        assert json.loads(drv('next', c)[1]) == {'do': 'gaps', 'request': 'g-d1'}
        code, plan = gaps_of(c, 'plan')
        assert code == 0 and plan['files'] == 4 and plan['assets']['ids'] == [] and plan['ready'] is False, plan
        assert plan['drive'] == [{'id': F[k], 'bytes': size[k], 'how': 'link'} for k in ('cert', 'memo', 'hidden', 'big')]
        # by the shared link first: two are shared, two are not (Google's sign-in page is never taken for the file)
        Link.files.update({F['cert']: raw['cert'], F['memo']: raw['memo']})
        code, lines, end = by_link(url, c, '--gaps')
        assert code == 0 and end == {'tried': 4, 'arrived': 2, 'left': 2}, (lines, end)
        assert not any(n in ' '.join(lines) for n in ('cert.pdf', 'memo.pdf', 'Made-up papers'))      # ids and sizes only
        fetch = c / 'gaps' / 'fetch'
        assert (fetch / (F['cert'] + '.bin')).read_bytes() == raw['cert'] and (fetch / (F['hidden'] + '.nolink')).is_file()
        code, plan = gaps_of(c, 'plan')
        assert plan['drive'] == [{'id': F['hidden'], 'bytes': size['hidden'], 'how': 'connector'}, {'id': F['big'], 'bytes': size['big'], 'how': 'none'}]
        assert plan['ready'] is False
        # his connector gives the one not shared by link; one that is not of his send is refused
        saved = tmp_path / 'mcp-Google_Drive-download_file_content-1.txt'
        saved.write_text(json.dumps({'content': base64.b64encode(raw['hidden']).decode(), 'id': F['hidden'], 'mimeType': 'application/pdf',
                                     'title': 'hidden.pdf'}), encoding='utf-8')
        assert gaps_of(c, 'got', saved) == (0, {'took': [{'id': F['hidden'], 'bytes': size['hidden'], 'as_listed': True}], 'refused': [], 'left': [F['big']]})
        blob = tmp_path / 'late.pdf'
        blob.write_bytes(raw['late'])
        code, out = gaps_of(c, 'got', blob, F['late'])
        assert code == 2 and out['took'] == [] and 'not a Drive file of this dossier' in out['refused'][0]
        assert not (fetch / (F['late'] + '.bin')).exists()
        code, plan = gaps_of(c, 'plan')
        assert plan['drive'] == [{'id': F['big'], 'bytes': size['big'], 'how': 'none'}] and plan['ready'] is True
        code, took = gaps_of(c, 'take')
        by = {x['id']: x for x in took['took']}
        assert code == 0 and set(by) == {F['cert'], F['memo'], F['hidden']} and all(x['asked'] is None for x in by.values()), took
        assert all(Path(x['look']).is_file() and x['pages'] == 1 and x['kind'] == 'pdf' for x in by.values())
        assert took['not'] == [{'id': F['big'], 'name': 'big.pdf', 'why': driver.GAP_THERE[driver.NOT_THERE['big']]}]
        code, out = gaps_of(c, 'give', F['cert'], opens[0], '--seen', 'A made-up certificate of suitability, valid until 2029.')
        assert code == 0 and out['state'] == 'placed', out
        code, out = gaps_of(c, 'give', F['hidden'], opens[1], '--seen', 'A made-up letter of access.')
        assert code == 0 and out['state'] == 'placed', out
        assert gaps_of(c, 'refuse', F['memo'], NOT_HIS)[0] == 0
        sup = json.loads((work / 'supplied.json').read_text(encoding='utf-8'))
        assert [(x['item'], x['name']) for x in sup] == [(opens[0], 'cert.pdf'), (opens[1], 'hidden.pdf')]
        v = gap_record(c)
        assert {k: x['state'] for k, x in v['entries'].items()} == {F['cert']: 'placed', F['memo']: 'refused', F['hidden']: 'placed', F['big']: 'missing'}
        assert v['entries'][F['big']]['note'] == driver.GAP_THERE[driver.NOT_THERE['big']] and v['entries'][F['big']]['at'] == GAP_AT
        assert 'أي شخص لديه الرابط' in v['entries'][F['big']]['note'] and 'حدّث القائمة' in v['entries'][F['big']]['note']
        assert v['request'] == 'g-d1' and json.loads(drv('next', c)[1])['do'] is None
        # he shares it by link, lists the folder again («حدّث القائمة»: the one that did not come is listed anew) and sends again
        doc = held(c)
        doc['gap_drive']['files'][3]['at'] = '2026-12-04T09:12:00.000Z'
        doc['supply'] = {'id': 'g-d2', 'at': '2026-12-04T09:15:00.000Z'}
        (c / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
        assert drv('said', c, c / 'page-run.json')[0] == 0
        assert json.loads(drv('next', c)[1]) == {'do': 'gaps', 'request': 'g-d2'}
        v = gap_record(c)                                                       # not answered yet: shown as sent
        assert v['request'] == 'g-d1' and 'state' not in v['entries'][F['big']] and v['entries'][F['big']]['at'] == '2026-12-04T09:12:00.000Z'
        code, plan = gaps_of(c, 'plan')
        assert plan['files'] == 2 and plan['drive'] == [{'id': F['big'], 'bytes': size['big'], 'how': 'link'}, {'id': F['late'], 'bytes': size['late'], 'how': 'link'}]
        Link.files[F['big']] = raw['big']                                       # the late one is still not shared
        code, lines, end = by_link(url, c, '--gaps')
        assert code == 0 and end == {'tried': 2, 'arrived': 1, 'left': 1}, (lines, end)
        assert 'its size changed since it was listed' in next(l for l in lines if l.startswith(F['big']))
        code, plan = gaps_of(c, 'plan')                                         # tried once for that listing: not again by link
        assert plan['drive'] == [{'id': F['late'], 'bytes': size['late'], 'how': 'connector'}]
        assert gaps_of(c, 'got', blob, F['late'])[1]['took'] == [{'id': F['late'], 'bytes': size['late'], 'as_listed': True}]
        code, took = gaps_of(c, 'take')
        assert {x['id'] for x in took['took']} == {F['big'], F['late']} and took['not'] == [], took
        code, out = gaps_of(c, 'give', F['big'], opens[2], '--seen', 'Made-up batch analyses.')
        assert code == 0 and out['state'] == 'placed', out
        assert gaps_of(c, 'refuse', F['late'], NOT_HIS)[0] == 0
        v = gap_record(c)
        assert {k: x['state'] for k, x in v['entries'].items()} == {F['cert']: 'placed', F['memo']: 'refused', F['hidden']: 'placed',
                                                                     F['big']: 'placed', F['late']: 'refused'}
        assert v['request'] == 'g-d2' and json.loads(drv('next', c)[1])['do'] is None
        log = json.loads((c / 'build-calls.json').read_text(encoding='utf-8'))
        shas = {driver.sha_of(c / 'received' / n) for n in RECEIVED} | set(driver.gap_files(c))
        assert driver.calls_ok(work, log, shas) == (True, None)
        # a link he removes: what went into the dossier stays; what did not is gone from here, its link to be tried anew
        doc = held(c)
        doc['gap_drive']['files'] = [f for f in doc['gap_drive']['files'] if f['id'] in (F['cert'], F['hidden'], F['big'])]
        (fetch / (F['late'] + '.nolink')).write_text('not shared by link\n', encoding='utf-8')
        (c / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
        assert drv('said', c, c / 'page-run.json')[0] == 0
        v = gap_record(c)
        assert set(v['entries']) == {F['cert'], F['hidden'], F['big']} and not (fetch / (F['late'] + '.nolink')).exists()
    finally:
        srv.shutdown()


def pages_pdf(*pages):
    """A made-up PDF of several pages, each with its own lines: one file holding several documents."""
    import io
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for lines in pages:
        combined_fixture.text_page(c, list(lines))                     # each page ended there
    c.save()
    return buf.getvalue()


def test_one_file_of_several_documents_goes_into_each_of_its_items_and_a_file_he_gives_to_write_one_from_reaches_the_build(whole, tmp_path):
    """His words of 6/12: «اي ملف يتم إضافته ياخد منك كل الخطوات اللازمة لقرايته و فهمه و تقطيعه و تجهيزه ليطابق البند المطلوب او
    انت تستفاد منه في إنشاء مستند ناقص». A file whose items he leaves to Claude, holding two documents, goes into both items, each
    with its pages (a part of the file, given as a file is: at once once step 9 made the list, else when step 9 runs); a file he
    gives for an item the program writes is what it is written from — the build's brief names it — and one for an item another
    party issues is not. Then the machine is replaced: the parts come back in their items, and their record is the one the page
    holds."""
    c0, got = whole
    c = copy_of(c0, tmp_path / 'here' / 's-test-1')
    work = c / 'work'
    opens = list(driver.open_items(work))
    wr = next(s for s in opens if driver.item_issuer(work, s) == 'company')       # an item still missing that the program writes
    theirs = next(s for s in opens if driver.item_issuer(work, s) == 'authority')  # one the authority issues
    a, b = [s for s in opens if s not in (wr, theirs)][:2]
    done = next(x['item'] for x in json.loads((work / 'build.json').read_text(encoding='utf-8'))['items'] if x['state'] == 'built')
    A = {k: f'{n:032x}' for n, k in enumerate(('two', 'src', 'more'), 0xf0)}
    raw = {'two': pages_pdf(['Certificate of suitability', 'A made-up certificate, page one.'], ['Certificate, page two.'],
                            ['Letter of access', 'A made-up letter of access, dated 1 December 2026.']),
           'src': pdf_bytes('Manufacturing licence', 'A made-up licence: number 123, issued 1 March 2026.'),
           'more': pages_pdf(['A made-up declaration.'], ['A made-up statement, page one.'], ['A made-up statement, page two.'])}
    ups, store = {}, {}
    for k, slot in (('two', None), ('src', wr), ('more', None)):
        ups[A[k]], held_ = gap_upload(A[k], f'{k}.pdf', raw[k], slot, GAP_AT)
        store.update(held_)
    doc = held(c)
    doc.update(gaps={A['two']: ups[A['two']], A['src']: ups[A['src']]}, supply={'id': 'g-2', 'at': SENT_AT})
    (c / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    assert drv('said', c, c / 'page-run.json')[0] == 0
    _, took = bring(c, store)
    by = {x['id']: x for x in took['took']}
    assert (by[A['two']]['asked'], by[A['two']]['pages'], by[A['src']]['asked']) == (None, 3, wr)
    # one file, two documents: each into its item with its pages
    seen = 'A made-up certificate of suitability, two pages, valid until 2029.'
    code, out = gaps_of(c, 'give', A['two'], a, '--seen', seen, '--pages', '1-2')
    assert code == 0 and out['state'] == 'placed', out
    assert gaps_of(c, 'give', A['two'], b, '--also', '--seen', 'x', '--pages', '4')[0] == 2         # no page 4
    assert gaps_of(c, 'give', A['two'], a, '--also', '--seen', 'x', '--pages', '3')[0] == 2         # its item already
    assert gaps_of(c, 'give', A['src'], b, '--also', '--seen', 'x')[0] == 2                         # not given yet: no part of it
    code, out = gaps_of(c, 'give', A['two'], b, '--also', '--seen', 'A made-up letter of access, dated 1 December 2026.', '--pages', '3')
    assert code == 0 and (out['state'], out['slot'], out['parts']) == ('placed', b, 1), out
    assert gaps_of(c, 'give', A['two'], b, '--also', '--seen', 'x', '--pages', '3')[0] == 2         # one part an item
    sup = {x['item']: x for x in json.loads((work / 'supplied.json').read_text(encoding='utf-8'))}
    assert (sup[a]['name'], sup[a]['pages_taken'], sup[b]['name'], sup[b]['pages_taken']) == ('two.pdf', '1-2', 'two.pdf', '3')
    assert sup[a]['state'] == sup[b]['state'] == 'ready' and not {a, b} & set(driver.open_items(work))
    # a file to write an item from: the program's own item takes it, another party's does not
    code, out = gaps_of(c, 'use', A['src'], theirs, '--seen', 'A made-up manufacturing licence, number 123.')
    assert code == 0 and (out['state'], out['note']) == ('refused', driver.GAP_NOT_WRITTEN), out
    code, out = gaps_of(c, 'use', A['src'], done, '--seen', 'A made-up manufacturing licence, number 123.')
    assert code == 0 and (out['state'], out['note']) == ('refused', driver.GAP_NOT_OPEN), out          # written already: not missing
    code, out = gaps_of(c, 'use', A['src'], wr, '--seen', 'A made-up manufacturing licence, number 123, issued 1 March 2026.')
    assert code == 0 and (out['state'], out['note']) == ('source', driver.GAP_SOURCE), out
    assert driver.to_write(c) == [wr] and set(driver.written_from(c)) == {wr}     # step 8 writes it first when the file is built again
    look = str(c / 'gaps' / driver.gaps_state(c)['entries'][A['src']]['look'])                    # what `build brief` lists for it
    assert driver.gap_sources(c, wr) == [{'look': look, 'pages': None, 'seen': 'A made-up manufacturing licence, number 123, issued 1 March 2026.'}]
    assert driver.gap_sources(c, a) == []
    v = gap_record(c)
    two, src = v['entries'][A['two']], v['entries'][A['src']]
    assert (two['state'], two['slot'], two['taken'], two['word'], two['pages']) == ('placed', a, '1-2', 'وُضع في بنده', 3)   # the file's own count
    assert [(p['slot'], p['state'], p['taken'], p['word'], p['pages']) for p in two['parts']] == [(b, 'placed', '3', 'وُضع في بنده', 1)]
    assert (src['state'], src['slot'], src['word'], src['note']) == ('source', wr, 'يُكتب منه مستند بنده', driver.GAP_SOURCE)
    assert v['request'] == 'g-2' and v['after9'] == 2
    # before step 9 made the list: the file and its part wait, and go in when step 9 runs
    st = driver.state_of(c)
    assert driver.take_back(c, st, 8) == [9, 10]
    driver.write(c / 'steps.json', st)
    p, q = [s for s, i in driver.model_items(work).items() if i['open'] and s not in (a, b, wr, theirs)][:2]
    doc = held(c)
    doc.update(gaps={**doc['gaps'], A['more']: ups[A['more']]}, supply={'id': 'g-3', 'at': LATE_AT})
    (c / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    assert drv('said', c, c / 'page-run.json')[0] == 0
    _, took = bring(c, store)
    assert [x['id'] for x in took['took'] if 'state' not in x] == [A['more']]
    assert gaps_of(c, 'give', A['more'], p, '--seen', 'A made-up declaration.', '--pages', '1')[1]['state'] == 'waiting'
    code, out = gaps_of(c, 'give', A['more'], q, '--also', '--seen', 'A made-up statement, two pages.', '--pages', '2-3')
    assert code == 0 and out['state'] == 'waiting', out
    ask(c, doc, 9)
    code, out = drv('run', c, 9)
    assert code == 0 and json.loads(out)['gaps'] == {'placed': 2, 'refused': 0}, out
    sup = {x['item']: x for x in json.loads((work / 'supplied.json').read_text(encoding='utf-8'))}
    assert {s: (sup[s]['name'], sup[s]['pages_taken']) for s in (a, b, p, q)} == {a: ('two.pdf', '1-2'), b: ('two.pdf', '3'), p: ('more.pdf', '1'),
                                                                                q: ('more.pdf', '2-3')}
    more = gap_record(c)['entries'][A['more']]
    assert (more['state'], [(x['slot'], x['state']) for x in more['parts']]) == ('placed', [(q, 'placed')])
    # the machine is replaced: the parts come back in their items, the file to write from with them
    k, pdf, _, ptr = keep_of(c, 'e' * 32)
    m = machine(tmp_path / 'there' / 's-test-1', c, ptr)
    assert restore(m)[1]['then'] == 'read'
    fetch(m, ptr, pdf)
    code, r = restore(m)
    assert r['then'] == 'inputs' and r['gaps'] == sorted(A.values()), r
    _, took = bring(m, store, '--for', 's-test-1')
    assert {x['id']: x.get('state') for x in took['took']} == {A['two']: 'placed', A['src']: 'source', A['more']: 'placed'}
    (m / 'seal').mkdir()
    for name, kind in ((STAMP, 'stamp'), (SIGNATURE, 'signature')):
        (m / 'seal' / f'{name}.png').write_bytes(got['images'][kind])
    code, r = restore(m)
    assert code == 0 and (r['then'], r['back'], r['differs'], r['gaps']) == ('restored', [], [], True), r
    sup_m = {x['item']: x for x in json.loads((m / 'work' / 'supplied.json').read_text(encoding='utf-8'))}
    assert {s: (x['name'], x['pages_taken'], x['state']) for s, x in sup_m.items()} == {s: (x['name'], x['pages_taken'], x['state']) for s, x in sup.items()}
    assert bare_of(gap_record(m)) == bare_of(gap_record(c))
    assert [x['seen'] for x in driver.gap_sources(m, wr)] == ['A made-up manufacturing licence, number 123, issued 1 March 2026.']


def test_a_file_he_gives_in_the_place_of_an_items_document_takes_it_and_comes_back(whole, tmp_path):
    """His words of 6/12 («اي ملف يتم إضافته ياخد منك كل الخطوات اللازمة لقرايته و فهمه و تقطيعه و تجهيزه ليطابق البند المطلوب»): in
    the review an item that has its document takes a file of his in its place («استبدل مستنده»: `replace` in the run document).
    Given — Claude read it and found it is that item's document — the base program prepares it as any file of his, and the
    item's documents of the CTD folder give way to it: once step 9 runs again they are out of eBOX's copy, the eCTD sequence and
    ctd.zip, said why, and his file is in their place; the other items as they were. A file for an item that has its document,
    not given to replace it, is refused as before, and a document the program wrote is not replaced. Then the machine is
    replaced: his file comes back in its item's place."""
    c0, got = whole
    c = copy_of(c0, tmp_path / 'here' / 's-test-1')
    work = c / 'work'
    m = json.loads((work / 'model.json').read_text(encoding='utf-8'))
    docs = {x['id']: x for x in m['documents']}
    kinds = lambda r: {docs[i]['origin'] for i in r.get('documents') or [] if i in docs}          # noqa: E731
    have = [r for r in m['requirements'] if r['state'] in ('present', 'issue') and kinds(r) and kinds(r) <= {'received', 'corrected'}]
    mine = next(r['slot'] for r in have if not r['ctd'].startswith('1'))        # an item of Modules 2–5 holding received documents
    other = next(r['slot'] for r in have if r['slot'] != mine)                    # one that keeps its own
    wrote = next(r['slot'] for r in m['requirements'] if r['state'] in ('present', 'issue') and kinds(r) == {'written'})
    eb = json.loads((work / 'ebox.json').read_text(encoding='utf-8'))
    plan = {d['path'] for d in json.loads((work / 'plan.json').read_text(encoding='utf-8'))['docs']}
    paths = eb['held'][mine]['paths']
    assert paths and set(paths) <= plan and wrote not in eb['held'] and other in eb['held']
    code, out = drv('room', c, 'view')
    assert code == 0, out
    v = json.loads((c / 'views' / 'room.json').read_text(encoding='utf-8'))
    items = {i['s']: i for mod in v['modules'] for g in mod['groups'] for i in g['items']}
    assert items[mine].get('r') == 1 and items[other].get('r') == 1 and 'r' not in items[wrote]
    assert not any(i.get('r') for i in items.values() if i['st'] in ('missing', 'optional'))
    before = {k: json.loads((work / f'{k}.json').read_text(encoding='utf-8')) for k in ('ectd', 'ctdzip')}
    A = {k: f'{n:032x}' for n, k in enumerate(('new', 'plain', 'wrote'), 0xd0)}
    raw = {'new': pdf_bytes('Specification', 'A made-up specification, version 2, approved on 1 December 2026.'),
           'plain': pdf_bytes('Specification', 'A made-up specification, again.'),
           'wrote': pdf_bytes('Declaration', 'A made-up declaration, signed.')}
    ups, store = {}, {}
    for k, slot, swap in (('new', mine, True), ('plain', other, False), ('wrote', wrote, True)):
        e, b = gap_upload(A[k], f'{k}.pdf', raw[k], slot, GAP_AT)
        ups[A[k]] = dict(e, **({'replace': True} if swap else {}))
        store.update(b)
    doc = held(c)
    doc.update(gaps=ups, supply={'id': 'g-9', 'at': SENT_AT})
    (c / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    assert drv('said', c, c / 'page-run.json')[0] == 0
    _, took = bring(c, store)
    by = {x['id']: x for x in took['took']}
    assert [by[A[k]].get('swap') for k in ('new', 'plain', 'wrote')] == [True, None, True]
    seen = 'مواصفات مصطنعة للمستحضر، الإصدار الثاني، معتمدة في 1 ديسمبر 2026 (made-up).'
    code, out = gaps_of(c, 'give', A['new'], mine, '--seen', seen)
    assert code == 0 and out['state'] == 'placed' and out['note'].startswith(driver.GAP_SWAPPED), out
    sup = {x['item']: x for x in json.loads((work / 'supplied.json').read_text(encoding='utf-8'))}
    assert (sup[mine]['replace'], sup[mine]['state'], sup[mine]['node'], sup[mine]['seen']) == (paths, 'ready', eb['held'][mine]['node'], seen)
    code, out = gaps_of(c, 'give', A['plain'], other, '--seen', 'x')              # not given to replace it: it has its document
    assert code == 0 and (out['state'], out['note']) == ('refused', driver.GAP_NOT_OPEN), out
    code, out = gaps_of(c, 'give', A['wrote'], wrote, '--seen', 'x')              # the program's own: not replaced by a file
    assert code == 0 and (out['state'], out['note']) == ('refused', driver.GAP_NOT_SWAP), out
    assert {x['item'] for x in json.loads((work / 'supplied.json').read_text(encoding='utf-8'))} == {mine}
    g = gap_record(c)['entries']
    assert (g[A['new']]['state'], g[A['new']]['word'], g[A['plain']]['state'], g[A['wrote']]['state']) == ('placed', 'وُضع في بنده', 'refused', 'refused')
    # step 9 again: the received documents give way to his file, said why; nothing else moves
    ask(c, doc, 9)
    code, out = drv('run', c, 9)
    assert code == 0, out
    e = json.loads((work / 'ectd.json').read_text(encoding='utf-8'))
    assert {p: e['left_out'].get(p) for p in paths} == {p: 'his own document, supplied for its item, takes its place' for p in paths}
    assert not any(l.get('doc') in paths for l in e['leaves'])
    assert {k: v for k, v in e['left_out'].items() if k not in paths} == before['ectd']['left_out']
    was, now = ({l['href']: l for l in x['leaves']} for x in (before['ectd'], e))       # each leaf by its place in the sequence
    gone = {h for h, l in was.items() if l.get('doc') in paths}
    at = [h for h, l in now.items() if l['source'] == sup[mine]['pdf']]
    assert len(at) == 1 and at[0] in gone and set(now) == set(was) - gone | set(at)        # his file, at the place of what it replaces
    assert (now[at[0]]['code'], now[at[0]]['attrs'], now[at[0]]['doc']) == (was[at[0]]['code'], was[at[0]]['attrs'], None)
    assert 'supplied by the owner' in now[at[0]]['note']
    assert all((l['code'], l['title'], l['doc'], Path(l['source']).name) == (was[h]['code'], was[h]['title'], was[h]['doc'], Path(was[h]['source']).name)
               for h, l in now.items() if h not in at)                                   # every other leaf as it was
    assert driver.why_ar(e['left_out'][paths[0]]) == 'حلّ محله ملف قدّمتَه لبنده'
    cz = json.loads((work / 'ctdzip.json').read_text(encoding='utf-8'))
    assert len(cz['placed'][mine]) == 1 and Path(cz['placed'][mine][0]).name.lower().endswith('.pdf')
    assert {k: x for k, x in cz['placed'].items() if k != mine} == {k: x for k, x in before['ctdzip']['placed'].items() if k != mine}
    eb2 = json.loads((work / 'ebox.json').read_text(encoding='utf-8'))
    assert mine not in eb2['held'] and {x['item'] for x in eb2['replaced'] if x.get('by') == 'supplied'} == {mine}
    assert {k: x for k, x in eb2['held'].items()} == {k: x for k, x in eb['held'].items() if k != mine}
    # a newer file of his for the same item takes the place of the first, and of what the first took
    doc = held(c)
    newer = pdf_bytes('Specification', 'A made-up specification, version 3, approved on 5 December 2026.')
    e3, b3 = gap_upload(f'{0xd9:032x}', 'newer.pdf', newer, mine, LATE_AT)
    store.update(b3)
    doc.update(gaps={**doc['gaps'], e3['id']: dict(e3, replace=True)}, supply={'id': 'g-10', 'at': '2026-12-04T09:20:00.000Z'})
    (c / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    assert drv('said', c, c / 'page-run.json')[0] == 0
    bring(c, store)
    code, out = gaps_of(c, 'give', e3['id'], mine, '--seen', 'مواصفات مصطنعة، الإصدار الثالث، معتمدة في 5 ديسمبر 2026 (made-up).')
    assert code == 0 and out['state'] == 'placed', out
    sup = {x['item']: x for x in json.loads((work / 'supplied.json').read_text(encoding='utf-8'))}
    assert (sup[mine]['name'], sup[mine]['replace']) == ('newer.pdf', paths)
    g = gap_record(c)['entries']                                                 # one file an item: the first gave way
    assert (g[A['new']]['state'], g[A['new']]['note'], g[e3['id']]['state']) == ('replaced', driver.GAP_REPLACED, 'placed')
    # the machine is replaced: his file comes back in its item's place
    k, pdf, _, ptr = keep_of(c, 'd' * 32)
    mm = machine(tmp_path / 'there' / 's-test-1', c, ptr)
    assert restore(mm)[1]['then'] == 'read'
    fetch(mm, ptr, pdf)
    code, r = restore(mm)
    assert r['then'] == 'inputs', r
    bring(mm, store, '--for', 's-test-1')
    (mm / 'seal').mkdir()
    for name, kind in ((STAMP, 'stamp'), (SIGNATURE, 'signature')):
        (mm / 'seal' / f'{name}.png').write_bytes(got['images'][kind])
    code, r = restore(mm)
    assert code == 0 and (r['then'], r['back'], r['gaps']) == ('restored', [], True), r
    sup_m = {x['item']: x for x in json.loads((mm / 'work' / 'supplied.json').read_text(encoding='utf-8'))}
    assert (sup_m[mine]['name'], sup_m[mine]['replace'], sup_m[mine]['state']) == ('newer.pdf', paths, 'ready')
    e_m = json.loads((mm / 'work' / 'ectd.json').read_text(encoding='utf-8'))
    assert all(e_m['left_out'].get(p) == 'his own document, supplied for its item, takes its place' for p in paths)
    gm = gap_record(mm)['entries']                                               # each as it was: the first not asked again
    assert (gm[A['new']]['state'], gm[e3['id']]['state']) == ('replaced', 'placed')


def test_a_file_he_gives_to_write_an_item_from_is_in_its_brief_while_it_is_written(ran, tmp_path):
    """In step 8, while the company's documents are written: the brief of an item he gave a file for to write it from
    («أضف ملفًا يُكتب منه», `gaps use`) ends with that file — its pages to read and what Claude saw in it — and no other item's
    does; once he takes the file out of the page, the brief no longer names it."""
    c = copy_of(ran[2]['at8b'], tmp_path / 'here' / 's-test-1')
    items = json.loads((c / 'work' / 'build.json').read_text(encoding='utf-8'))['items']
    wr, other = items[0]['item'], items[1]['item']
    fid = 'f9' * 16
    up, store = gap_upload(fid, 'licence.pdf', pdf_bytes('Manufacturing licence', 'A made-up licence: number 123, issued 1 March 2026.'), wr, GAP_AT)
    doc = held(c)
    doc.update(gaps={fid: dict(up, write=True)}, supply={'id': 'g-1', 'at': SENT_AT})      # «أضف ملفًا يُكتب منه»: the wish goes with it
    (c / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    assert drv('said', c, c / 'page-run.json')[0] == 0
    _, took = bring(c, store)
    assert [(x['id'], x.get('write')) for x in took['took']] == [(fid, True)] and driver.gaps_state(c)['entries'][fid]['write'] is True
    seen = 'A made-up manufacturing licence, number 123, issued 1 March 2026.'
    code, out = gaps_of(c, 'use', fid, wr, '--seen', seen, '--pages', '1')
    assert code == 0 and (out['state'], out['note']) == ('source', driver.GAP_SOURCE), out
    code, brief = drv('build', c, 'brief', wr)
    assert code == 0 and 'HIS FILES TO WRITE IT FROM' in brief, brief
    look = c / 'gaps' / driver.gaps_state(c)['entries'][fid]['look']
    assert look.is_file() and brief.rstrip().endswith(f'- {look} (pages 1): {seen}')                  # after the brief's own words
    code, brief = drv('build', c, 'brief', other)
    assert code == 0 and 'HIS FILES' not in brief, brief
    doc = held(c)                                                            # he takes it out of the page
    doc['gaps'] = {}
    (c / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    assert drv('said', c, c / 'page-run.json')[0] == 0
    code, brief = drv('build', c, 'brief', wr)
    assert code == 0 and 'HIS FILES' not in brief and driver.gap_sources(c, wr) == [], brief


def test_a_dossier_that_was_only_read_comes_back_and_goes_on(ran, tmp_path):
    """The machine was replaced early — three steps done, nothing of Claude's yet — and his «التالي» for the fourth arrives on
    one that has nothing of the dossier. The kept record holds no decision: the reading is made again and compared with the
    one kept, each tab's record is the one he saw, and the step he asked runs as it ran on the machine the dossier never left."""
    _, _, seen = ran
    src = seen['at3']
    k, pdf, _, ptr = keep_of(src, '3' * 32)
    assert 'step8' not in k
    (tmp_path / 'kept.pdf').write_bytes(pdf)
    b, _ = driver.unpack(tmp_path / 'kept.pdf', ptr)
    assert [b['steps']['steps'].get(str(n), {}).get('state', 'waiting') for n in range(1, 5)] == ['done'] * 3 + ['waiting']
    assert b['decisions']['decide'] is None and b['decisions']['dossier'] is None and b['build'] is None and b['worker']['assessment'] is None
    m = machine(tmp_path / 's-test-1', src, ptr)
    run = m / 'store' / 'runs' / 's-test-1.json'
    doc = json.loads(run.read_text(encoding='utf-8'))
    doc['asked']['4'] = {'id': seen['views'][4]['request'], 'at': '2026-12-03T10:00:00.000Z'}        # «التالي», pressed since
    run.write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    said = json.loads(drv('page', m, 's-test-1')[1])
    assert (said['then'], said['asked']) == ('lost', [2, 3, 4])
    fetch(m, ptr, pdf)
    code, r = restore(m)
    assert code == 0 and r == {'then': 'restored', 'steps': {'1': 'done', '2': 'done', '3': 'done', **{str(n): 'waiting' for n in range(4, 11)}},
                               'made_again': [1, 2, 3], 'back': [], 'why_back': None, 'differs': [], 'records': [], 'extra': [], 'later': [],
                               'seal': None, 'letterhead': None, 'program_changed': False, 'gaps': False}, r
    assert not (m / 'work' / 'decide.json').exists() and not (m / 'work' / 'dossier.json').exists()
    for n in (1, 2, 3):
        assert bare_of(record(m, n)) == bare_of(seen['views'][n]), n
    assert json.loads(drv('page', m, 's-test-1')[1])['then'] is None
    assert json.loads(drv('said', m, run)[1]) == NOTHING_NEW
    nx = json.loads(drv('next', m)[1])
    assert (nx['do'], nx['step'], nx['request'], nx['refused']) == ('run', 4, seen['views'][4]['request'], None)
    code, out = drv('run', m, 4)
    assert code == 0, out
    assert bare_of(record(m, 4), 'started', 'ended') == bare_of(seen['views'][4], 'started', 'ended')
    k, _, said, now = keep_of(m, '4' * 32)                                      # the dossier went on: another file takes the kept one's place
    assert said['delete'] == '3' * 32 and now['sha256'] != ptr['sha256']


def test_a_dossier_waiting_for_his_review_comes_back_and_goes_on(ran, kept7, tmp_path):
    """The machine was replaced while the first assessment waited for him — the long wait of a dossier. Nothing kept: nothing is
    pretended. With the kept file: his files are asked for, one that came back under another name is put where the reading had
    it and one that was never read is set aside and said; a restore cut off midway is taken up after the last step made (a
    second call meanwhile waits); the assessment he is shown is the one he was shown, under the same wait, so his approval in
    the page still answers it. Then the dossier goes on — his choices, his approval, Claude's three other tasks — to the very
    records the dossier that never left its machine has."""
    d, _, seen = ran
    src, pdf, ptr = kept7
    m = machine(tmp_path / 's-test-1', src, received=False)
    code, r = restore(m)
    assert code == 0 and r['then'] == 'lost' and r['tell'] == driver.lost_reply() and not (m / 'work').exists()
    (m / 'store' / 'kept').mkdir()
    (m / 'store' / 'kept' / 's-test-1.json').write_text(json.dumps(ptr), encoding='utf-8')
    assert restore(m) == (0, {'then': 'read', 'asset': '7' * 32, 'out_dir': str(m / 'kept')})
    fetch(m, ptr, pdf)
    code, r = restore(m)
    assert r['then'] == 'inputs' and r['received'] == str(m / 'received') and r['seal'] is None and r['missing'] == RECEIVED
    shutil.copytree(src / 'received', m / 'received')
    os.replace(m / 'received' / RECEIVED[1], m / 'received' / 'MODULE - I ZENTORIX (1).doc')        # as a second download names it
    (m / 'received' / 'added later.txt').write_text('ملف أضيف إلى المجلد بعد القراءة.', encoding='utf-8')
    going = subprocess.Popen([sys.executable, str(DRIVER), 'restore', str(m), 's-test-1', 'session_other', '--fetched'],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        prog = lambda: driver.read(m / 'restore.json') or {}                    # noqa: E731
        until(lambda: prog().get('pid') == going.pid, 60)
        assert restore(m)[1]['then'] == 'wait'
        until(lambda: 1 in (prog().get('done') or []), 600)
    finally:
        os.killpg(going.pid, signal.SIGKILL)                                    # cut off, with whatever stage it was in
        going.wait()
    assert not (m / 'steps.json').exists() and json.loads(drv('page', m, 's-test-1')[1])['then'] == 'lost'
    before = prog()['done']
    code, r = restore(m, 'session_other', '--fetched')
    assert code == 0 and r == {'then': 'restored', 'steps': {**{str(n): 'done' for n in range(1, 7)}, '7': 'needs', '8': 'waiting', '9': 'waiting',
                                                             '10': 'waiting'},
                               'made_again': [1, 2, 3, 4, 5, 6], 'back': [], 'why_back': None, 'differs': [], 'records': [],
                               'extra': ['added later.txt'], 'later': [], 'seal': None, 'letterhead': None, 'program_changed': False, 'gaps': False}, r
    assert before and set(before) <= {1, 2, 3, 4, 5, 6}
    assert sorted(p.name for p in (m / 'received').iterdir()) == RECEIVED and (m / 'received-not-read' / 'added later.txt').exists()
    assert driver.wstate(m / 'work')['session'] == 'session_other'
    need, v = seen['views']['7-needs'], record(m, 7)
    assert bare_of(v) == bare_of(need) and v['held'] and v['state'] == 'needs'
    for n in (1, 2, 3):
        assert bare_of(record(m, n)) == bare_of(seen['views'][n]), n
    run = m / 'store' / 'runs' / 's-test-1.json'
    assert json.loads(drv('said', m, run)[1]) == NOTHING_NEW                    # his remark was given, and is not given twice
    assert json.loads(drv('next', m)[1]) == {'do': None, 'last': {'step': 7, 'state': 'needs'}}
    # his word in the page, as in the dossier that never left its machine
    doc, q = held(m), v['questions'][0]
    doc['choices'] = {'M1~2d~02': {'slot': 'M1-02', 'choice': 'have', 'reason': 'في الملف المجمّع ص 12', 'at': '2026-12-03T10:04:00.000Z'},
                      'M1-01': {'slot': 'M1-01', 'choice': 'request', 'reason': None, 'at': '2026-12-03T10:04:30.000Z'}}
    doc['answers'] = {q['id']: q['options'][0]['value']}
    doc['approved'] = {'held': v['held'], 'at': '2026-12-03T10:06:00.000Z', 'note': 'راجعتُ البنود'}
    run.write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    assert json.loads(drv('said', m, run)[1]) == dict(NOTHING_NEW, answers=1, choices=2, approved=True)
    assert json.loads(drv('next', m)[1]) == {'do': 'continue', 'step': 7, 'title': 'القرار', 'approved': True}
    w = Work(m / 'work')
    for name in ('pi', 'review', 'sequence'):
        task(w, name)
    code, out = drv('close', m, 7)
    assert code == 0 and json.loads(out) == {'step': 7, 'state': 'done', 'records_again': [4, 5, 6]}, out
    assert bare_of(record(m, 7), 'ended') == bare_of(seen['views'][7], 'ended')
    for n in (4, 5, 6):
        assert bare_of(json.loads((m / 'views' / f'{n}.json').read_text(encoding='utf-8'))) == bare_of(seen['views'][f'{n}-after']), n
    # what is kept next takes the place of the file kept before the machine was replaced
    k, _, said, now = keep_of(m, 'e' * 32)
    assert said['delete'] == '7' * 32 and now['asset'] == 'e' * 32 and now['sha256'] != ptr['sha256'] and 'step8' not in k


def test_a_dossier_whose_decisions_are_made_comes_back_as_step_seven_left_it(ran, tmp_path):
    """The machine was replaced between Claude's decisions and his «التالي» for step 8. The decisions come back whole — the five
    tasks, his answer applied in them, his choices — the cut, the folder and the findings are made again with them, and what
    the sequence task looked at (the corrections and the sequence, as that task left them) by the decide tool's own rule. Tab
    7 shows the assessment he approved. Step 8 then runs on them as it ran on the machine the dossier never left."""
    _, _, seen = ran
    src = seen['at7done']
    k, pdf, _, ptr = keep_of(src, '9' * 32)
    assert 'step8' not in k
    m = machine(tmp_path / 's-test-1', src, ptr)
    fetch(m, ptr, pdf)
    code, r = restore(m)
    assert code == 0 and r == {'then': 'restored', 'steps': {**{str(n): 'done' for n in range(1, 8)}, '8': 'waiting', '9': 'waiting', '10': 'waiting'},
                               'made_again': [1, 2, 3, 4, 5, 6, 7], 'back': [], 'why_back': None, 'differs': [], 'records': [], 'extra': [],
                               'later': [], 'seal': None, 'letterhead': None, 'program_changed': False, 'gaps': False}, r
    assert bare_of(record(m, 7)) == bare_of(seen['views'][7])
    for n in (1, 2, 3):
        assert bare_of(record(m, n)) == bare_of(seen['views'][n]), n
    for n in (4, 5, 6):
        assert bare_of(record(m, n)) == bare_of(seen['views'][f'{n}-after']), n
    run = m / 'store' / 'runs' / 's-test-1.json'
    assert json.loads(drv('said', m, run)[1]) == NOTHING_NEW
    assert json.loads(drv('next', m)[1]) == {'do': None, 'last': {'step': 7, 'state': 'done'}}
    assert keep_j(m) == {'upload': None, 'unchanged': True}
    assert (m / 'work' / 'ectd.json').exists() and (m / 'work' / 'fixed.json').exists()      # as the sequence task left them
    doc = held(m)                                                               # «التالي»
    doc['asked']['8'] = {'id': seen['views']['8-running']['request'], 'at': '2026-12-03T10:30:00.000Z'}
    run.write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    assert drv('said', m, run)[0] == 0 and json.loads(drv('next', m)[1])['do'] == 'run'
    code, out = drv('run', m, 8)
    assert code == 0, out
    assert bare_of(record(m, 8), 'started') == bare_of(seen['views']['8-running'], 'started')


def one_written(ran, tmp_path):
    """The dossier in Claude's part of step 8, one company document written through the driver: (its folder, the answers sent)."""
    from test_desk_build import COUNTRIES
    x = tmp_path / 'first' / 's-test-1'
    copy_of(ran[2]['at8b'], x)
    text = json.dumps(COUNTRIES, ensure_ascii=False)
    (tmp_path / 'countries.json').write_text(text, encoding='utf-8')
    code, out = drv('build', x, 'write', 'M1-15', '@' + str(tmp_path / 'countries.json'))
    assert code == 0, out
    return x, text


def test_a_dossier_in_the_middle_of_step_eight_comes_back_and_goes_on(ran, tmp_path):
    """The machine was replaced while Claude was writing the company's documents — the long part of step 8. What was written
    through the driver is written again from the kept call, not thought out again; the step is where it was, and Claude goes
    on with the items left."""
    x, _ = one_written(ran, tmp_path)
    k, pdf, _, ptr = keep_of(x, 'a' * 32)
    assert k['step8'] == 'kept'
    m = machine(tmp_path / 's-test-1', x, ptr)
    fetch(m, ptr, pdf)
    code, r = restore(m)
    assert code == 0 and r['then'] == 'restored', r
    assert r['steps'] == {**{str(n): 'done' for n in range(1, 8)}, '8': 'running', '9': 'waiting', '10': 'waiting'}
    assert (r['made_again'], r['back'], r['why_back'], r['records'], r['differs']) == ([1, 2, 3, 4, 5, 6, 7, 8], [], None, [], [])
    assert bare_of(record(m, 8)) == bare_of(record(x, 8))
    state = lambda w: [(i['item'], i['state']) for i in json.loads((w / 'work' / 'build.json').read_text(encoding='utf-8'))['items']]  # noqa: E731
    assert state(m) == state(x) and ('M1-15', 'built') in state(m)
    assert json.loads(drv('said', m, m / 'store' / 'runs' / 's-test-1.json')[1]) == NOTHING_NEW
    assert json.loads(drv('next', m)[1]) == {'do': 'continue', 'step': 8, 'title': 'التصحيح وبناء الناقص', 'resumed': False}
    assert keep_j(m) == {'upload': None, 'unchanged': True, 'step8': 'kept'}
    todo = next(i for i, st in state(m) if st == 'to do')                       # and the next item, through the driver as before
    assert drv('build', m, 'cannot', todo, WHY_NOT)[0] == 0
    assert json.loads(drv('keep', m)[1])['step8'] == 'kept'


def test_a_list_changed_beside_the_driver_is_claudes_to_write_again(ran, tmp_path):
    """Step 8's documents are written again by themselves only when every call that changed the list was kept. The build tool
    called beside the driver: `keep` says so at once, and after a restore the dossier comes back up to Claude's decisions, step
    8 is his request to be served anew, and what Claude had written is there as files to send again — through the driver."""
    x, text = one_written(ran, tmp_path)
    assert json.loads(drv('keep', x)[1])['step8'] == 'kept'
    todo = next(i['item'] for i in json.loads((x / 'work' / 'build.json').read_text(encoding='utf-8'))['items'] if i['state'] == 'to do')
    assert bt(x / 'work', 'cannot', todo, WHY_NOT)[0] == 0                       # the tool itself, not through `build`
    k, pdf, _, ptr = keep_of(x, 'd' * 32)
    assert k['step8'].startswith('to be sent again after a restore: ') and 'beside' in k['step8']
    m = machine(tmp_path / 's-test-1', x, ptr)
    fetch(m, ptr, pdf)
    code, r = restore(m)
    assert code == 0 and r['then'] == 'restored', r
    assert r['steps'] == {**{str(n): 'done' for n in range(1, 8)}, '8': 'waiting', '9': 'waiting', '10': 'waiting'}
    assert (r['made_again'], r['back'], r['records'], r['differs']) == ([1, 2, 3, 4, 5, 6, 7], [8], [8], []) and 'beside' in r['why_back']
    name = driver.answers_name('M1-15', text)
    assert (m / 'answers' / name).read_text(encoding='utf-8') == text           # what Claude wrote, to send again
    was = json.loads((m / 'build-calls.kept.json').read_text(encoding='utf-8'))
    assert was['ok'] is False and [(e['cmd'], e['args']) for e in was['events']] == [('write', ['M1-15', '@answers/' + name])]
    assert record(m, 8)['state'] == 'waiting'
    run = m / 'store' / 'runs' / 's-test-1.json'
    assert json.loads(drv('said', m, run)[1]) == NOTHING_NEW
    assert json.loads(drv('next', m)[1]) == {'do': 'run', 'step': 8, 'title': 'التصحيح وبناء الناقص', 'refused': None,
                                             'request': held(m)['asked']['8']['id']}
    code, out = drv('run', m, 8)
    assert code == 0, out
    code, out = drv('build', m, 'write', 'M1-15', '@' + str(m / 'answers' / name))
    assert code == 0 and 'gaps left in it (1)' in out, out
    assert json.loads(drv('keep', m)[1])['step8'] == 'kept'


def test_what_cannot_be_made_again_is_not_pretended(kept7, tmp_path):
    """`restore` makes the dossier again only on the very files that were read, from the very record that was kept. Otherwise it
    says `lost`, with the cause in words for him, and nothing is made: the reading is his to ask again."""
    import gzip
    src, pdf, ptr = kept7

    def at(name, pointer=ptr, file=pdf, sid='s-test-1'):
        m = machine(tmp_path / name, src, pointer, sid=sid)
        if file is not None:
            fetch(m, pointer, file)
        return m

    # one of his files is no longer the file that was read
    m = at('changed')
    f = m / 'received' / RECEIVED[1]
    f.write_bytes(f.read_bytes() + b' ')
    code, r = restore(m)
    assert r['then'] == 'inputs' and r['missing'] == [RECEIVED[1]]              # brought again first (STEPS.md §4)
    code, r = restore(m, '--fetched')
    assert code == 0 and r['then'] == 'lost' and RECEIVED[1] in r['why'] and r['tell'].startswith(driver.LOST) and 'ليست كما قُرئت' in r['tell'] and r['tell'].endswith(driver.HIS_NEXT)
    assert sorted(p.name for p in (m / 'received').iterdir()) == RECEIVED       # the folder stays as it was brought
    assert not (m / 'work').exists() and not (m / 'steps.json').exists() and not (m / 'received-not-read').exists()
    # the kept file is not the one its pointer names
    bad = bytearray(pdf)
    bad[ptr['offset'] + 10] ^= 0xFF
    code, r = restore(at('damaged', file=bytes(bad)))
    assert r['then'] == 'lost' and 'SHA-256' in r['why'] and 'تعذّرت قراءة' in r['tell']
    # another dossier's record
    code, r = restore(at('other', sid='s-other'), sid='s-other')
    assert r['then'] == 'lost' and 'another dossier' in r['why']
    # a pointer that names no file of the store
    code, r = restore(at('pointer', pointer=dict(ptr, asset='not-an-asset'), file=None))
    assert r['then'] == 'lost' and r['why'].startswith('nothing of this dossier was kept')
    # he has asked the reading again since: what was kept is of the earlier reading
    m = at('asked-again')
    run = m / 'store' / 'runs' / 's-test-1.json'
    doc = json.loads(run.read_text(encoding='utf-8'))
    doc['asked']['1'] = {'id': 'r-1-again', 'at': '2026-12-04T09:00:00.000Z'}
    run.write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    code, r = restore(m)
    assert r['then'] == 'lost' and 'قراءةً سابقة' in r['tell'] and not (m / 'work').exists()
    # the files are the same, and the program reads them otherwise now (here: a record that says one page more): the reading is
    # compared before Claude's decisions are put back on its pages
    (tmp_path / 'kept.pdf').write_bytes(pdf)
    b, why = driver.unpack(tmp_path / 'kept.pdf', ptr)
    assert why is None and b['reading']['pages'] == 47
    b['reading']['pages'] += 1
    raw = gzip.compress(json.dumps(b, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8'), 9, mtime=0)
    pdf2, where = driver.wmod().pdf_part(raw, 'kept.json.gz', 'eBOX - kept')
    ptr2 = dict(ptr, asset='8' * 32, sha256=hashlib.sha256(raw).hexdigest(), offset=where, length=len(raw))
    m = at('reading', pointer=ptr2, file=pdf2)
    code, r = restore(m)
    assert code == 0 and (r['then'], r['step']) == ('lost', 1) and 'لا تطابق القراءة' in r['tell'], r
    assert not (m / 'steps.json').exists() and not (m / 'work' / 'decide.json').exists()
    assert json.loads(drv('page', m, 's-test-1')[1])['then'] == 'lost'


def test_the_kept_file_follows_the_dossier(ran, tmp_path):
    """`keep` gives one file to upload — a PDF that carries the record, as the store takes PDF — and `kept` the pointer to save
    and the file kept before it, to delete. The record is the dossier's own: no time of its own and nothing of this machine,
    so the same dossier is the same record and is not uploaded twice; his word changes it. Before the reading there is nothing
    to keep."""
    d, doc = bare(tmp_path, 'empty')
    assert keep_j(d) == {'upload': None, 'nothing': True} and drv('kept', d, 'a' * 32)[0] == 1
    x = tmp_path / 's-test-1'
    copy_of(ran[2]['at7'], x)
    (x / 'kept.json').unlink(missing_ok=True)                                   # (the snapshot may have been kept by a test above)
    k1 = json.loads(drv('keep', x)[1])
    p1 = Path(k1['upload'])
    assert p1.parent == x / 'kept' and p1.read_bytes().startswith(b'%PDF-') and {k: v for k, v in k1.items() if k != 'records'} == {'upload': str(p1), 'bytes': p1.stat().st_size}
    assert json.loads(drv('keep', x)[1]) == k1                                  # asked again before it is recorded: the same file
    b, why = driver.unpack(p1, json.loads((x / 'kept' / 'pending.json').read_text(encoding='utf-8')))
    assert why is None and (b['kind'], b['version'], b['sheet']) == ('ebox-steps-kept', 1, 's-test-1')
    assert sorted(f[0] for f in b['reading']['files']) == RECEIVED and b['reading']['pages'] == 47 and b['reading']['kept']
    assert all(f[2] == driver.sha_of(x / 'received' / f[0]) and f[1] == (x / 'received' / f[0]).stat().st_size for f in b['reading']['files'])
    assert [b['steps']['steps'][str(n)]['state'] for n in range(1, 8)] == ['done'] * 6 + ['needs'] and b['build'] is None and b['seal'] is None
    assert b['worker']['assessment'] == {'state': 'waiting', 'note': None} and 'session' not in b['worker']
    tasks = b['decisions']['decide']['tasks']
    assert tasks['documents']['finished'] and tasks['product']['finished'] and not (tasks.get('pi') or {}).get('finished')
    assert b['intake']['remarks'] == {'الخطوة 4 (التقسيم)': 'الملحق الأول يتبع 3.2.S.2.3.'} and b['inputs']['sheet']['notes'] == NOTE_AFTER
    text = json.dumps(b, ensure_ascii=False)
    assert str(tmp_path) not in text and '/tmp/' not in text and '"pid"' not in text and set(b['marks']) == {'3', '4', '5', '6', '8', '9'}
    said = json.loads(drv('kept', x, 'a' * 32)[1])                              # the asset id alone
    assert said == {'set': {'collection': 'kept', 'doc_id': 's-test-1', 'file_path': str(x / 'kept.json')}, 'delete': None}
    ptr = json.loads((x / 'kept.json').read_text(encoding='utf-8'))
    assert set(ptr) == {'kind', 'version', 'asset', 'sha256', 'offset', 'length', 'at'} and (ptr['kind'], ptr['asset']) == ('ebox-steps-kept', 'a' * 32)
    assert not p1.exists() and not (x / 'kept' / 'pending.json').exists()
    assert keep_j(x) == {'upload': None, 'unchanged': True}
    # his word changes the dossier: another file; one made and never recorded is not left behind
    doc = json.loads((x / 'page-run.json').read_text(encoding='utf-8'))
    files = []
    for remark in ('الملاحظة الثالثة مقصودة.', 'الملاحظتان الثالثة والرابعة مقصودتان.'):
        doc['remarks']['6'] = remark
        (x / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
        assert json.loads(drv('said', x, x / 'page-run.json')[1])['remarks'] == 1
        files.append(Path(json.loads(drv('keep', x)[1])['upload']))
    assert len({p1.name, files[0].name, files[1].name}) == 3 and not files[0].exists() and files[1].exists()
    said = json.loads(drv('kept', x, f'- "{files[1]}" ({files[1].stat().st_size} bytes, application/pdf) → "/_blob/{"b" * 32}" (id {"b" * 32})')[1])
    assert said['delete'] == 'a' * 32 and json.loads((x / 'kept.json').read_text(encoding='utf-8'))['asset'] == 'b' * 32
    assert drv('kept', x, 'b' * 32)[0] == 1                                      # nothing waits to be recorded


def test_the_small_rules_of_keeping_and_making_again(tmp_path):
    """The rules `keep` and `restore` stand on, each alone: where his files go under the received folder, how far a kept dossier
    answers what the page asks now, an item's name in a kept call, an answers file's name, the kept file checked against its
    pointer, and when step 8 is not made again by itself."""
    # his files: each where the reading had it, by what it holds
    r = tmp_path / 'received'
    (r / 'sub').mkdir(parents=True)
    (r / 'a.pdf').write_bytes(b'A' * 10)
    (r / 'sub' / 'b.pdf').write_bytes(b'B' * 20)
    need = [[rel, (r / rel).stat().st_size, driver.sha_of(r / rel), 1, 1, 1] for rel in ('a.pdf', 'sub/b.pdf')]
    assert driver.inputs_in(r, need) == ([], [], {})
    os.replace(r / 'a.pdf', r / 'x')                                            # each under the other's name, and a file never read
    os.replace(r / 'sub' / 'b.pdf', r / 'a.pdf')
    os.replace(r / 'x', r / 'sub' / 'b.pdf')
    (r / 'new.txt').write_text('later', encoding='utf-8')
    assert driver.inputs_in(r, need) == ([], ['new.txt'], {'a.pdf': 'sub/b.pdf', 'sub/b.pdf': 'a.pdf'})
    assert (r / 'a.pdf').read_bytes() == b'B' * 20                              # looking moves nothing
    aside = tmp_path / 'aside'
    assert driver.inputs_in(r, need, aside)[0] == []
    assert (r / 'a.pdf').read_bytes() == b'A' * 10 and (r / 'sub' / 'b.pdf').read_bytes() == b'B' * 20
    assert sorted(p.name for p in aside.iterdir()) == ['new.txt'] and driver.inputs_in(r, need) == ([], [], {})
    (r / 'sub' / 'b.pdf').unlink()                                              # one of them gone: nothing is moved
    (r / 'other.txt').write_text('x', encoding='utf-8')
    assert driver.inputs_in(r, need, aside) == (['sub/b.pdf'], ['other.txt'], {}) and (r / 'other.txt').exists()
    assert driver.inputs_in(tmp_path / 'nowhere', need) == (['a.pdf', 'sub/b.pdf'], [], {})
    # how far the kept dossier answers the page
    b = {'steps': {'steps': {'1': {'state': 'done', 'request': 'r1'}, '2': {'state': 'done', 'request': 'r2'},
                             '3': {'state': 'running', 'request': 'r3'}, '4': {'state': 'waiting'}}}}
    asked = lambda **ids: {'asked': {k[1:]: {'id': v} for k, v in ids.items()}}          # noqa: E731
    assert driver.reach(b, asked(n1='r1', n2='r2', n3='r3', n4='r4')) == 3
    assert driver.reach(b, asked(n1='r1', n2='r2-again', n3='r3')) == 1 and driver.reach(b, asked(n1='r1-again', n2='r2')) == 0
    assert driver.reach(b, {}) == 0 and driver.reach(b, {'asked': {'1': None}}) == 0 and driver.reach({}, asked(n1='r1')) == 0
    # an item as a kept call names it
    work = tmp_path / 'work'
    work.mkdir()
    (work / 'build.json').write_text(json.dumps({'items': [{'item': 'M1-15', 'req': 'M1-15'}, {'item': 'S-15@One|Maker A', 'req': 'S-15'},
                                                           {'item': 'S-03@One|Maker A', 'req': 'S-03'}, {'item': 'S-03@Two|Maker B', 'req': 'S-03'}]}),
                                     encoding='utf-8')
    assert [driver.item_id(work, x) for x in ('M1-15', '#2', 'S-15', 'S-03', '#9', 'S-03@Two|Maker B')] == \
        ['M1-15', 'S-15@One|Maker A', 'S-15@One|Maker A', 'S-03', '#9', 'S-03@Two|Maker B']
    one, two = driver.answers_name('S-15@One|Maker A', '{"a": 1}'), driver.answers_name('S-15@Two|Maker B', '{"a": 1}')
    assert one.startswith('S-15-') and one != two and one == driver.answers_name('S-15@One|Maker A', '{"a": 1}') != driver.answers_name('S-15@One|Maker A', '{"a": 2}')
    assert driver.asks_of({'S-15@One|Maker A': {'question': 'q', 'options': ['a'], 'at': 'now'}}) == {'S-15@One|Maker A': {'question': 'q', 'options': ['a']}}
    # the kept file against its pointer
    import gzip
    raw = gzip.compress(json.dumps({'kind': driver.KEPT, 'version': 1, 'sheet': 's'}).encode('utf-8'), 9, mtime=0)
    pdf, where = driver.wmod().pdf_part(raw, 'kept.json.gz', 'eBOX - kept')
    (tmp_path / 'k.pdf').write_bytes(pdf)
    ptr = {'offset': where, 'length': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}
    assert driver.unpack(tmp_path / 'k.pdf', ptr) == ({'kind': driver.KEPT, 'version': 1, 'sheet': 's'}, None)
    assert 'SHA-256' in driver.unpack(tmp_path / 'k.pdf', dict(ptr, offset=where + 1))[1]
    assert 'could not be read' in driver.unpack(tmp_path / 'none.pdf', ptr)[1] and 'could not be read' in driver.unpack(tmp_path / 'k.pdf', {})[1]
    plain = b'not a record'
    (tmp_path / 'p.bin').write_bytes(plain)
    assert 'could not be read' in driver.unpack(tmp_path / 'p.bin', {'offset': 0, 'length': len(plain), 'sha256': hashlib.sha256(plain).hexdigest()})[1]
    other = gzip.compress(b'{"kind": "something else", "version": 1}', 9, mtime=0)
    (tmp_path / 'o.bin').write_bytes(other)
    assert 'not a record' in driver.unpack(tmp_path / 'o.bin', {'offset': 0, 'length': len(other), 'sha256': hashlib.sha256(other).hexdigest()})[1]
    # step 8 is not made again by itself: said before anything of it is run
    give = lambda: None                                                         # noqa: E731
    assert driver.events_again(tmp_path / 'd', {'build': {'ok': False, 'why': 'the calls of step 8 were not kept'}}, 8, None, give) == \
        ('back', 'the calls of step 8 were not kept')
    state, why = driver.events_again(tmp_path / 'd', {'build': {'ok': True, 'events': []}, 'seal': {'name': 'x'}}, 8, None, give)
    assert state == 'back' and 'stamp and signature' in why and not (tmp_path / 'd').exists()


def test_his_edits_of_documents_in_the_review_reach_the_file_and_come_back_on_another_machine(whole, tmp_path):
    """His words of 6/12 («تعرض المستند و تديني كنترول ازيد جدا عليها تعديل استبدال رفع»): in the document in front of him he takes
    pages out, turns one, moves one to another item, and takes a whole document out of its item (`edits` in the run document, each
    with the item he opened, the document's place in it and its CRC-32 in the package he saw). `said` keeps each in his own terms
    (the places among the pages the sequence places of the document), or refuses it with why; the record says each beside its item,
    waiting for the file to be built again. Step 9 again applies them all — the sequence, ctd.zip — and the record says them done.
    One taken back comes out of the next build. On another machine they come back as they were."""
    import io
    import zipfile
    import pikepdf
    c0, got = whole
    c = copy_of(c0, tmp_path / 'here' / 's-test-1')
    work = c / 'work'
    e0, cz0 = (json.loads((work / f'{k}.json').read_text(encoding='utf-8')) for k in ('ectd', 'ctdzip'))
    places = driver.zip_places(work / 'ctdzip' / 'ctd.zip')
    doc_of = lambda slot, k=0: e0['docs'][cz0['from'][cz0['placed'][slot][k]]]                 # noqa: E731
    m2_5 = [s for s, names in cz0['placed'].items() if not names[0].split('/')[1].startswith('Module 1')]
    a, ia = next((s, k) for s in m2_5 for k in range(len(cz0['placed'][s]))          # a document of four pages or more (any of its item's)
                 if doc_of(s, k)['n'] >= 4 and not doc_of(s, k)['key'].startswith('edits/'))
    b = next(s for s in m2_5 if s != a and doc_of(s)['key'] != doc_of(a, ia)['key'])
    to = next(s for s in m2_5 if s not in (a, b))
    ka, kb, n = doc_of(a, ia)['key'], doc_of(b)['key'], doc_of(a, ia)['n']
    pa, pb = places[cz0['placed'][a][ia]], places[cz0['placed'][b][0]]
    at = lambda m: f'2026-12-05T10:{m:02d}:00.000Z'                                             # noqa: E731
    mine = lambda op, slot=a, p=None, **k: dict({'s': slot, 'k': ia if slot == a else 0, 'crc': (pa if slot == a else pb)[3],
                                                 'size': (pa if slot == a else pb)[4], 'op': op}, **({'p': p} if p else {}), **k)    # noqa: E731
    edits = {'e1': mine('drop', p='1', at=at(1)), 'e2': mine('turn', p='2', a=90, at=at(2)), 'e3': mine('move', p='3', to=to, at=at(3)),
             'e4': mine('remove', slot=b, at=at(4)),
             'x1': dict(mine('drop', p='1', at=at(5)), crc=pa[3] ^ 1), 'x2': mine('drop', p='999', at=at(6)),
             'x3': mine('move', p='1', to=a, at=at(7)), 'x4': {'op': 'undo', 'u': 'nope', 'at': at(8)}, 'x5': dict(mine('drop', p='1', at=at(9)), k=99)}
    doc = held(c)
    doc['edits'] = edits
    (c / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    code, out = drv('said', c, c / 'page-run.json')
    assert code == 0 and json.loads(out)['edits'] == 4 and json.loads(out)['edits_refused'] == 5, out
    eds = json.loads((c / 'room-notes.json').read_text(encoding='utf-8'))['edits']
    assert {i: eds[i]['state'] for i in edits} == {**{i: 'taken' for i in ('e1', 'e2', 'e3', 'e4')}, **{i: 'refused' for i in ('x1', 'x2', 'x3', 'x4', 'x5')}}
    assert [eds[i]['why'] for i in ('x1', 'x2', 'x3', 'x4', 'x5')] == [driver.EDIT_WHY[k] for k in ('changed', 'pages', 'to', 'undo', 'gone')]
    assert (eds['e1']['pages'], eds['e2']['pages'], eds['e3']['pages'], eds['e3']['to']) == ([0], [1], [2], to)
    pe = json.loads((work / 'page_edits.json').read_text(encoding='utf-8'))
    assert pe['from'] == ['e1', 'e2', 'e3', 'e4'] and set(pe['specs']) == {ka, kb}
    assert (pe['specs'][ka]['keep'], pe['specs'][ka]['rot'], pe['specs'][kb]['keep']) == ([1] + list(range(3, n)), {'1': 90}, [])
    assert [(x['id'], x['from'], x['keep'], x['item'], x['why']) for x in pe['extra']] == [('e3', ka, [2], to, 'moved')]
    code, out = drv('room', c, 'view')
    assert code == 0, out
    v = json.loads((c / 'views' / 'room.json').read_text(encoding='utf-8'))
    items = {i['s']: i for mod in v['modules'] for g in mod['groups'] for i in g['items']}
    assert [(x[0], x[2]) for x in items[a]['ed']] == [('e1', 'wait'), ('e2', 'wait'), ('e3', 'wait')] and items[a]['w'] == 1
    assert [x[0] for x in items[b]['ed']] == ['e4'] and [x[0] for x in items[to]['ed']] == ['e3']
    assert items[a]['ed'][0][1].startswith('حذفتَ من «') and 'ربع دورة باتجاه عقارب الساعة' in items[a]['ed'][1][1]
    assert items[to]['ed'][0][1].startswith('نقلتَ إليه الصفحة 3 من «')
    assert v['eds'] == {**{i: ['taken'] for i in ('e1', 'e2', 'e3', 'e4')}, **{i: ['refused', eds[i]['why']] for i in ('x1', 'x2', 'x3', 'x4', 'x5')}}
    # the file built again with them: the sequence, ctd.zip; the record says them done
    for k in (9, 10):
        ask(c, doc, k)
        if k == 10:
            own_check(c)
        code, out = drv('run', c, k)
        assert code == 0, out
    e, cz = (json.loads((work / f'{k}.json').read_text(encoding='utf-8')) for k in ('ectd', 'ctdzip'))
    assert e['validation']['pf_fail'] == e0['validation']['pf_fail']             # no rule broken by them (the made-up sheet gives no EDA tracking number)
    assert e['page_edits'][ka]['state'] == 'applied' and e['page_edits'][kb]['removed'] is True
    assert e['extra_out'] == [] and e['page_edits_in'] == pe
    with zipfile.ZipFile(cz['zip']) as zf:
        def pages(name):
            with pikepdf.open(io.BytesIO(zf.read(name))) as pdf:
                return [int(p.obj.get('/Rotate', 0)) for p in pdf.pages]
        now_a = next(x for x in cz['placed'][a] if e['docs'][cz['from'][x]]['key'] == ka)
        assert pages(now_a) == [90] + [0] * (n - 3)                                  # pages 1 and 3 out, page 2 turned
        assert not any(e['docs'][cz['from'][x]]['key'] == kb for x in cz['placed'].get(b) or [])
        moved = [x for x in cz['placed'][to] if e['docs'][cz['from'][x]]['key'] == 'edits/e3.pdf']
        assert len(moved) == 1 and pages(moved[0]) == [0] and len(cz['placed'][to]) == len(cz0['placed'][to]) + 1
    code, out = drv('room', c, 'view')
    assert code == 0, out
    v = json.loads((c / 'views' / 'room.json').read_text(encoding='utf-8'))
    items = {i['s']: i for mod in v['modules'] for g in mod['groups'] for i in g['items']}
    assert [(x[0], x[2]) for x in items[a]['ed']] == [('e1', 'done'), ('e2', 'done'), ('e3', 'done')] and 'w' not in items[a]
    # one taken back: out of the next build (his page 3 stays where it was)
    doc = held(c)
    doc['edits'] = {'u1': {'op': 'undo', 'u': 'e3', 'at': at(20)}}
    (c / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    assert json.loads(drv('said', c, c / 'page-run.json')[1])['edits'] == 1
    pe2 = json.loads((work / 'page_edits.json').read_text(encoding='utf-8'))
    assert pe2['extra'] == [] and pe2['specs'][ka]['keep'] == list(range(1, n)) and pe2['from'] == ['e1', 'e2', 'e4']
    code, out = drv('room', c, 'edits')
    assert code == 0 and {x['id']: x['state'] for x in json.loads(out)['edits']}['e3'] == 'undone', out
    # another machine: his edits come back as they were, and the file is made with them
    k, pdf, _, ptr = keep_of(c, 'e' * 32)
    mm = machine(tmp_path / 'there' / 's-test-1', c, ptr)
    assert restore(mm)[1]['then'] == 'read'
    fetch(mm, ptr, pdf)
    code, r = restore(mm)
    if r.get('then') == 'inputs':
        (mm / 'seal').mkdir(exist_ok=True)
        for name, kind in ((STAMP, 'stamp'), (SIGNATURE, 'signature')):
            (mm / 'seal' / f'{name}.png').write_bytes(got['images'][kind])
        code, r = restore(mm)
    assert code == 0 and r['then'] == 'restored', r
    assert json.loads((mm / 'work' / 'page_edits.json').read_text(encoding='utf-8')) == pe2
    e_m = json.loads((mm / 'work' / 'ectd.json').read_text(encoding='utf-8'))
    assert e_m['page_edits'][ka]['state'] == 'applied' and e_m['page_edits'][kb]['removed'] is True


def test_his_edit_requests_to_claude_on_a_document_carry_the_before_after_into_the_review(whole, tmp_path):
    """His words of 6/12 («تعديل»): beside his own page edits, he asks Claude on a document for a content change only Claude can
    make (`reqs` in the run document, each with the item he opened, the document's place in it and its CRC-32 and size in the
    package he saw, the pages he points to, and his words). `said` keeps each for Claude; `room <dir> reqs` lists those that wait,
    each with the document under work to correct (a request on a document that changed since is listed `stale`, never with a file);
    Claude records its before/after (`room <dir> did`) or says the program cannot edit it (`room <dir> cannot`). The record carries
    each beside its item as «بعد ← قبل» or the reason; `next` says `review` while one waits, and what he sent is answered whole only
    once every request is settled; one he withdrew before Claude read it is set aside. Kept with the dossier, they come back."""
    c0, got = whole
    c = copy_of(c0, tmp_path / 'here' / 's-test-1')
    work = c / 'work'
    e0, cz0 = (json.loads((work / f'{k}.json').read_text(encoding='utf-8')) for k in ('ectd', 'ctdzip'))
    places = driver.zip_places(work / 'ctdzip' / 'ctd.zip')
    doc_of = lambda slot, k=0: e0['docs'][cz0['from'][cz0['placed'][slot][k]]]                 # noqa: E731
    m2_5 = [s for s, names in cz0['placed'].items() if not names[0].split('/')[1].startswith('Module 1')]
    a, ia = next((s, k) for s in m2_5 for k in range(len(cz0['placed'][s]))
                 if doc_of(s, k)['n'] >= 2 and not doc_of(s, k)['key'].startswith('edits/'))
    b = next(s for s in m2_5 if s != a and doc_of(s)['key'] != doc_of(a, ia)['key'])
    pa, pb = places[cz0['placed'][a][ia]], places[cz0['placed'][b][0]]
    at = lambda m: f'2026-12-05T11:{m:02d}:00.000Z'                                             # noqa: E731
    req = lambda slot=a, **k: dict({'s': slot, 'k': ia if slot == a else 0, 'crc': (pa if slot == a else pb)[3],
                                    'size': (pa if slot == a else pb)[4]}, **k)                 # noqa: E731
    reqs = {'q1': req(text='  صحّح تاريخ الإصدار في الصفحة الأولى. ', p='1', at=at(1)),
            'q2': req(slot=b, text='غيّر اسم الشركة إلى الاسم المعتمد.', at=at(2)),
            'z1': dict(req(text='طلب على مستند تغيّر منذ رآه.', at=at(3)), crc=pa[3] ^ 1),       # the document changed since he saw it
            'z2': req(text='   ', at=at(4)),                                                    # no words: not kept
            'z3': {'s': a, 'k': ia, 'size': pa[4], 'text': 'بلا رقم تحقّق', 'at': at(5)}}        # no CRC-32: not kept
    doc = held(c)
    doc['reqs'], doc['review'] = reqs, {'id': 'rv-r1', 'at': at(6)}
    (c / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    code, out = drv('said', c, c / 'page-run.json')
    assert code == 0 and json.loads(out)['reqs'] == 3, out                                      # q1, q2 and the since-changed z1
    kept = json.loads((c / 'room-notes.json').read_text(encoding='utf-8'))['reqs']
    assert set(kept) == {'q1', 'q2', 'z1'} and all(kept[i]['state'] == 'wait' for i in kept)
    assert kept['q1']['text'] == 'صحّح تاريخ الإصدار في الصفحة الأولى.' and kept['q1']['p'] == '1' and kept['q2']['p'] is None
    # `next` says review while a request waits; the record counts them; what he sent is not answered whole yet
    assert json.loads(drv('next', c)[1]) == {'do': 'review', 'request': 'rv-r1', 'files': False, 'notes': 0, 'reqs': 3}

    def room():
        code, out = drv('room', c, 'view')
        assert code == 0, out
        v = json.loads((c / 'views' / 'room.json').read_text(encoding='utf-8'))
        return v, {i['s']: i for mod in v['modules'] for g in mod['groups'] for i in g['items']}

    v, items = room()
    assert v['reqs'] == 3 and items[a]['w'] == 1 and items[b]['w'] == 1 and 'request' not in v
    assert [x[:4] for x in items[a]['rq']] == [['q1', 'صحّح تاريخ الإصدار في الصفحة الأولى.', '1', 'wait'],
                                               ['z1', 'طلب على مستند تغيّر منذ رآه.', None, 'wait']]
    assert items[b]['rq'] == [['q2', 'غيّر اسم الشركة إلى الاسم المعتمد.', None, 'wait', None, None]]
    # `room reqs`: q1/q2 with the document under work to correct; the since-changed z1 is listed stale, with no file
    code, out = drv('room', c, 'reqs')
    assert code == 0, out
    rq = {x['id']: x for x in json.loads(out)['reqs']}
    assert set(rq) == {'q1', 'q2', 'z1'}
    assert Path(rq['q1']['where']).is_file() and rq['q1']['pages'] == '1' and rq['q1']['item'] == a and rq['q1']['key'] == doc_of(a, ia)['key']
    assert rq['q2']['item'] == b and Path(rq['q2']['where']).is_file() and 'pages' not in rq['q2']
    assert rq['z1'].get('stale') == driver.EDIT_WHY['changed'] and 'where' not in rq['z1']
    # Claude records q1's before/after; a bad list, a note not in Arabic, and an unknown id are refused
    pairs = json.dumps([['٢٠٢٦-١٢-٠١', '٢٠٢٥-١٢-٠١']], ensure_ascii=False)
    assert drv('room', c, 'did', 'q1', '--edits', '[]', 'تصحيح.')[0] == 2                        # an empty list of pairs
    assert drv('room', c, 'did', 'q1', '--edits', pairs, 'date corrected.')[0] == 2             # the note not in Arabic
    assert drv('room', c, 'did', 'nope', '--edits', pairs, 'تصحيح.')[0] == 2                     # no request by this id
    code, out = drv('room', c, 'did', 'q1', '--edits', pairs, 'صُحِّح تاريخ الإصدار إلى 1 ديسمبر 2026.')
    assert code == 0 and json.loads(out) == {'id': 'q1', 'state': 'done', 'edits': 1, 'left': 2}, out
    assert drv('room', c, 'did', 'q1', '--edits', pairs, 'تصحيح ثانٍ.')[0] == 2                  # already answered
    # Claude says the program cannot edit the scanned original z1, and records q2's cannot-reason (Arabic required)
    assert drv('room', c, 'cannot', 'q2', 'cannot.')[0] == 2
    assert json.loads(drv('room', c, 'cannot', 'q2', 'يتطلّب اعتماد الشركة للاسم الجديد أولًا.')[1])['left'] == 1
    assert json.loads(drv('room', c, 'cannot', 'z1', 'تغيّر المستند منذ طلبك؛ افتحه من جديد وأعد طلبك.')[1])['left'] == 0
    # the record carries each beside its item as «بعد ← قبل» or the reason; what he sent is now answered whole
    v, items = room()
    assert items[a]['rq'] == [['q1', 'صحّح تاريخ الإصدار في الصفحة الأولى.', '1', 'done', [['٢٠٢٦-١٢-٠١', '٢٠٢٥-١٢-٠١']],
                               'صُحِّح تاريخ الإصدار إلى 1 ديسمبر 2026.'], ['z1', 'طلب على مستند تغيّر منذ رآه.', None, 'cannot', None,
                               'تغيّر المستند منذ طلبك؛ افتحه من جديد وأعد طلبك.']]
    assert items[b]['rq'][0][3:] == ['cannot', None, 'يتطلّب اعتماد الشركة للاسم الجديد أولًا.'] and 'reqs' not in v
    assert 'w' not in items[a] and 'w' not in items[b] and v['request'] == 'rv-r1'
    assert json.loads(drv('room', c, 'reqs')[1]) == {'reqs': []} and json.loads(drv('next', c)[1])['do'] is None
    # one he withdraws before Claude reads it is set aside: gone from the list and the record
    doc = held(c)
    doc['reqs'] = dict(doc['reqs'], q4=req(text='طلب سأتراجع عنه.', at=at(20)))
    (c / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    assert json.loads(drv('said', c, c / 'page-run.json')[1])['reqs'] == 1
    assert [x['id'] for x in json.loads(drv('room', c, 'reqs')[1])['reqs']] == ['q4']
    doc['reqs'] = dict(doc['reqs'], w1={'u': 'q4', 'at': at(21)})
    (c / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    assert 'reqs' not in json.loads(drv('said', c, c / 'page-run.json')[1])                     # a withdraw is no new request
    assert json.loads((c / 'room-notes.json').read_text(encoding='utf-8'))['reqs']['q4']['state'] == 'withdrawn'
    assert json.loads(drv('room', c, 'reqs')[1]) == {'reqs': []}
    v, items = room()
    assert [x[0] for x in items[a]['rq']] == ['q1', 'z1']                                        # the withdrawn q4 is not shown
    # kept with the dossier: his requests and their before/after come back as they were
    room_kept = driver.bundle_of(c, driver.state_of(c))['room']['reqs']
    assert room_kept['q1']['state'] == 'done' and room_kept['q1']['edits'] == [['٢٠٢٦-١٢-٠١', '٢٠٢٥-١٢-٠١']]
    assert room_kept['q2']['state'] == 'cannot' and room_kept['q4']['state'] == 'withdrawn'


def test_a_file_he_adds_beside_an_items_documents_is_placed_beside_them_and_comes_back_on_another_machine(whole, tmp_path):
    """His words of 6/12 («تعديل استبدال رفع»): in the review an item that has its documents takes a file of his beside them
    («أضف مستندًا بجانبه»: `beside` in the run document). Claude reads it and gives it to that item whole (`gaps give`): it takes
    no document's place — it is one of his edits (`add`), said in the item, and placed at the item's heading beside its own
    documents when the file is built again (the sequence, ctd.zip), under his file's name. A PDF, or a Word file made PDF; a
    picture is refused, said why. On another machine, where his Word file is made PDF again (another file showing the same
    pages), both come back placed. One he takes back («تراجع») leaves the next build, and the files tab says so."""
    import io
    import zipfile
    import pikepdf
    c0, got = whole
    c = copy_of(c0, tmp_path / 'here' / 's-test-1')
    work = c / 'work'
    e0, cz0 = (json.loads((work / f'{k}.json').read_text(encoding='utf-8')) for k in ('ectd', 'ctdzip'))
    known = driver.model_items(work)
    a, b = [s for s, names in cz0['placed'].items() if s in known and not names[0].split('/')[1].startswith('Module 1')][:2]
    A = {k: f'{n:032x}' for n, k in enumerate(('pdf', 'word', 'pic'), 0xe0)}
    raw = {'pdf': pdf_bytes('Annex', 'A made-up annex to the specification, dated 1 December 2026.'),
           'word': docx_bytes('Method note (made-up)', 'A made-up method note written for a software test only.'),
           'pic': got['images']['stamp']}
    ups, store = {}, {}
    for k, slot, name in (('pdf', a, 'annex one.pdf'), ('word', b, 'method note.docx'), ('pic', a, 'photo.png')):
        e, by = gap_upload(A[k], name, raw[k], slot, GAP_AT, parts=k != 'pdf')
        ups[A[k]] = dict(e, beside=True)
        store.update(by)
    doc = held(c)
    doc.update(gaps=ups, supply={'id': 'g-b1', 'at': SENT_AT})
    (c / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    assert drv('said', c, c / 'page-run.json')[0] == 0
    _, took = bring(c, store)
    by = {x['id']: x for x in took['took']}
    assert all(by[A[k]].get('beside') for k in A) and (by[A['word']]['kind'], by[A['pic']]['kind']) == ('word', 'image')
    code, out = gaps_of(c, 'give', A['pdf'], a, '--seen', 'x', '--pages', '1')          # whole, or not at all
    assert code == 2 and 'no --pages' in out, out
    seen = 'ملحق مصطنع للمواصفات، مؤرخ في 1 ديسمبر 2026 (made-up).'
    outs = {k: gaps_of(c, 'give', A[k], s, '--seen', seen) for k, s in (('pdf', a), ('word', b), ('pic', a))}
    assert {k: (o[0], o[1]['state'], o[1]['note']) for k, o in outs.items()} == {
        'pdf': (0, 'placed', driver.GAP_BESIDE), 'word': (0, 'placed', driver.GAP_BESIDE), 'pic': (0, 'refused', driver.GAP_BESIDE_KIND)}
    ga, gb = 'g-' + A['pdf'], 'g-' + A['word']
    eds = json.loads((c / 'room-notes.json').read_text(encoding='utf-8'))['edits']
    assert {i: (x['op'], x['state'], x['s'], x['name']) for i, x in eds.items()} == {ga: ('add', 'taken', a, 'annex one'),
                                                                                    gb: ('add', 'taken', b, 'method note')}
    pe = json.loads((work / 'page_edits.json').read_text(encoding='utf-8'))
    assert pe['specs'] == {} and pe['from'] == [ga, gb]
    assert [(x['id'], x['item'], x['title'], x['pdf'], x['why']) for x in pe['extra']] == [(ga, a, 'annex one', f'edits/{ga}.pdf', 'added'),
                                                                                         (gb, b, 'method note', f'edits/{gb}.pdf', 'added')]
    assert (work / 'edits' / f'{ga}.pdf').read_bytes() == raw['pdf']
    sup = lambda w: json.loads((w / 'supplied.json').read_text(encoding='utf-8')) if (w / 'supplied.json').exists() else None   # noqa: E731
    assert sup(work) == sup(c0 / 'work')                                               # no document of the list given: none replaced
    code, out = drv('room', c, 'view')
    assert code == 0, out
    v = json.loads((c / 'views' / 'room.json').read_text(encoding='utf-8'))
    items = {i['s']: i for mod in v['modules'] for g in mod['groups'] for i in g['items']}
    assert (items[a]['ed'], items[b]['ed']) == ([[ga, 'أضفتَ «annex one» بجانب مستنداته', 'wait']], [[gb, 'أضفتَ «method note» بجانب مستنداته', 'wait']])
    # the file built again: each beside its item's own documents, under his file's name
    for k in (9, 10):
        ask(c, doc, k)
        if k == 10:
            own_check(c)
        code, out = drv('run', c, k)
        assert code == 0, out

    def placed(w, was):
        e, cz = (json.loads((w / f'{k}.json').read_text(encoding='utf-8')) for k in ('ectd', 'ctdzip'))
        assert e['extra_out'] == [] and e['validation']['pf_fail'] == e0['validation']['pf_fail']
        out = {}
        with zipfile.ZipFile(cz['zip']) as zf:
            for slot, i in ((a, ga), (b, gb)):
                mine = [x for x in cz['placed'][slot] if e['docs'][cz['from'][x]]['key'] == f'edits/{i}.pdf']
                assert len(mine) == 1 and len(cz['placed'][slot]) == len(was['placed'][slot]) + 1, (slot, cz['placed'][slot])
                with pikepdf.open(io.BytesIO(zf.read(mine[0]))) as pdf:
                    out[i] = len(pdf.pages)
        assert {k: x for k, x in cz['placed'].items() if k not in (a, b)} == {k: x for k, x in was['placed'].items() if k not in (a, b)}
        return out, {l['key']: l['title'] for l in e['leaves'] if l.get('key') in (f'edits/{ga}.pdf', f'edits/{gb}.pdf')}
    assert placed(work, cz0) == ({ga: 1, gb: 1}, {f'edits/{ga}.pdf': 'annex one', f'edits/{gb}.pdf': 'method note'})
    code, out = drv('room', c, 'view')
    assert code == 0, out
    v = json.loads((c / 'views' / 'room.json').read_text(encoding='utf-8'))
    items = {i['s']: i for mod in v['modules'] for g in mod['groups'] for i in g['items']}
    assert (items[a]['ed'][0][2], items[b]['ed'][0][2]) == ('done', 'done')
    # another machine: his Word file made PDF again — another file, the same pages — and both placed as they were
    k, pdf, _, ptr = keep_of(c, 'b' * 32)
    mm = machine(tmp_path / 'there' / 's-test-1', c, ptr)
    assert restore(mm)[1]['then'] == 'read'
    fetch(mm, ptr, pdf)
    code, r = restore(mm)
    assert r['then'] == 'inputs', r
    bring(mm, store, '--for', 's-test-1')
    (mm / 'seal').mkdir()
    for name, kind in ((STAMP, 'stamp'), (SIGNATURE, 'signature')):
        (mm / 'seal' / f'{name}.png').write_bytes(got['images'][kind])
    code, r = restore(mm)
    assert code == 0 and r['then'] == 'restored', r
    assert hashlib.sha256((mm / 'work' / 'edits' / f'{gb}.pdf').read_bytes()).hexdigest() != eds[gb]['sha']
    assert placed(mm / 'work', cz0)[0] == {ga: 1, gb: 1}
    # taken back: out of the next build, and the files tab says so
    doc = held(c)
    doc['edits'] = {'u1': {'op': 'undo', 'u': gb, 'at': '2026-12-05T11:00:00.000Z'}}
    (c / 'page-run.json').write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
    assert json.loads(drv('said', c, c / 'page-run.json')[1])['edits'] == 1
    assert [x['id'] for x in json.loads((work / 'page_edits.json').read_text(encoding='utf-8'))['extra']] == [ga]
    code, out = drv('room', c, 'edits')
    assert code == 0 and {x['id']: x['state'] for x in json.loads(out)['edits']} == {ga: 'done', gb: 'undone', 'u1': 'taken'}, out
    g = gap_record(c)['entries']
    assert (g[A['word']]['state'], g[A['word']]['note'], g[A['pdf']]['state']) == ('refused', 'تراجعتَ عنه في المراجعة: لا يوضع في الملف.', 'placed')
