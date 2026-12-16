"""The one model of a dossier (desk/model.py — step 1 of the new design, apps/dossier-builder-v2/docs/redesign-2026-12.md §11) on the
made-up dossier, run as a desk session runs it after the reports: every received page in its place; the authority's list for the
case exactly as the engine resolves it, each item with its state, its documents where the engine places them and its reference in
the library; the facts with every place that states them, and the made-up dossier's planted conflict (1.25 mg in 3.2.P.1, 1.25 mcg
in 2.2) settled by the correction of 2.2; the decisions with their owners; readiness on three levels; the report in formal Arabic;
the engine's own files in the work folder left exactly as they were; and another country's list from the same folder."""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
APP = HERE.parent
sys.path.insert(0, str(APP / 'engine'))
sys.path.insert(0, str(HERE))

from dossier_engine.combined import ebox  # noqa: E402
from dossier_engine.combined.common import Work  # noqa: E402

from test_decide import NEED  # noqa: E402
from test_desk_worker import run  # noqa: E402,F401   the made-up dossier through every stage, as a desk session runs it
from test_formal_arabic import colloquial  # noqa: E402

pytestmark = pytest.mark.skipif(bool(NEED), reason=f'tools missing: {NEED}')
MODEL = APP / 'desk' / 'model.py'
STATES = {'present', 'issue', 'missing', 'optional', 'auto', 'not_applicable'}


def digest(root):
    """Every file the engine wrote in the work folder (the model's own files and the scratch folder aside), by its bytes."""
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.rglob('*'))
            if p.is_file() and p.name not in ('model.json', 'model-page.json', 'model-full.json') and not p.name.startswith('model-report.')
            and 'tmp' not in p.relative_to(root).parts}


def strings(x):
    if isinstance(x, dict):
        for v in x.values():
            yield from strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from strings(v)
    elif isinstance(x, str):
        yield x


@pytest.fixture(scope='module')
def built(run):
    root, w, _, _ = run
    before = digest(w.root)
    p = subprocess.run([sys.executable, str(MODEL), str(w.root)], capture_output=True, text=True, timeout=900)
    assert p.returncode == 0, p.stdout + p.stderr
    said = json.loads(p.stdout[p.stdout.index('{'):])
    return root, w, json.loads((w.root / 'model.json').read_text(encoding='utf-8')), said, before


def test_the_engine_files_are_left_as_they_were(built):
    _, w, _, _, before = built
    assert digest(w.root) == before
    assert not list((w.root / 'tmp').glob('model-*'))                  # the full program's copy made for the model is gone


def test_every_received_page_has_its_place(built):
    _, _, m, _, _ = built
    pg = m['pages']
    assert (pg['total'], pg['in_documents'], pg['left_out'], pg['repeated'], pg['without_place']) == (47, 31, 6, 10, [])
    assert pg['repeated_blocks'][0]['pages'] == '30–39' and pg['repeated_blocks'][0]['same_as'] == '20–29'
    assert {'pages': '3', 'kind': 'document', 'what': '3.2.S.1.1 Nomenclature (Zentorine (EX))'} in pg['map']


def test_the_list_is_the_engines_own_and_every_document_where_the_engine_puts_it(built):
    _, w, m, _, _ = built
    tmp = w.root / 'tmp' / 'test-list'
    try:
        made = ebox.make(Work(w.root), 'EG', root=tmp, built=True)
        slots = made['st'].slots(made['did'])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    assert [r['slot'] for r in m['requirements']] == [s.slot_id for s in slots]
    assert {r['level'] for r in m['requirements']} <= {'R', 'O', 'NR', 'NA'} and {r['state'] for r in m['requirements']} <= STATES
    placed = [d for d in m['documents'] if d.get('slot')]
    assert len(placed) == len(made['placed']) == 20 and sum(1 for d in m['documents'] if d.get('not_placed')) == len(made['not_asked']) == 4
    by = {d['ctd']: d for d in m['documents'] if d['origin'] in ('received', 'corrected')}
    assert by['3.2.S.2.3']['pages'] == list(range(20, 30)) and by['3.2.S.2.3']['cut_by'] == 'decision'
    assert by['2.2']['origin'] == 'corrected' and by['2.2']['correction']['edits'] == [['1.25 mcg', '1.25 mg']]
    assert by['2.2']['not_placed']['why'] == 'not_asked'                 # Module 2 is not in the authority's table for this case: said
    assert sorted(d['pi']['lang'] for d in m['documents'] if d['origin'] == 'product_information') == ['ar', 'en', 'en']
    assert all('/tmp/' not in s and str(w.root) not in s for s in strings(m))      # no machine's path in the model


def test_each_item_its_state_its_evidence_and_its_reference(built):
    _, _, m, _, _ = built
    r = {x['slot']: x for x in m['requirements']}
    p1 = r['P-01']
    assert p1['state'] == 'issue' and p1['documents'] and p1['ctd'] == '3.2.P.1'
    assert [i['rule'] for i in p1['issues'] if i['kind'] == 'finding'] == ['heading_number']      # its own heading, not 2.2's unit
    assert r['M1-01']['state'] == 'missing' and r['M1-01']['obtain']['state'] == 'to do'          # the program writes it
    gmp = next(x for x in m['requirements'] if x['slot'].startswith('M1-38@'))                      # the substance maker's GMP
    assert gmp['state'] == 'missing' and gmp['party'].startswith('api:')
    s11 = next(x for x in m['requirements'] if x['slot'].startswith('S-01@'))
    assert s11['state'] == 'issue' and any(i['kind'] == 'review' for i in s11['issues'])           # a substance's section reviewed
    assert all(x['why'] and x['why'][0].get('ar') for x in m['requirements'] if x['state'] == 'not_applicable')
    active = [x for x in m['requirements'] if x['level'] in ('R', 'O')]
    assert all(x['reference'] and all(c['code'] for c in x['reference']) for x in active)      # each item its source in the library
    for x in (x for x in active if x['module'] == 1):     # Module 1: the CTD guidance in force, or the eCTD guidance said as a draft
        assert any(c['code'] == 'NP.CAPP.065' and c['version'] == '5' and c['effective'] == '2025-11-01' for c in x['reference']) \
            or any(c['status'] == 'draft' for c in x['reference']), x['slot']
    p1_ref = {(c['code'], c['version'], c['effective']) for c in p1['reference']}
    assert ('GL.CAPP.020', '2', '2023-03-12') in p1_ref                                   # the quality module guideline in force
    c = m['counts']
    assert c['required'] == 71 and c['by_state']['missing'] == 56 and c['coverage'] == round(100 * 15 / 71)


def test_the_facts_with_their_places_and_the_conflict_settled(built):
    _, _, m, _, _ = built
    f = {x['key']: x for x in m['facts']}
    where = lambda k: [(v['shown'], [(s['ctd'], s['in']) for s in v['sources']]) for v in f[k]['values']]     # noqa: E731
    assert where('shelf_life') == [('24 شهرًا', [('3.2.P.8.1', 18)])]
    assert where('retest_period') == [('36 شهرًا (3 سنوات)', [('3.2.S.7.1', 11)])]
    assert [v['value'] for v in f['storage']['values']] == [25] and len(f['storage']['values'][0]['sources']) == 2   # the leaflet in English and in Arabic
    st = f['qty:stearate']
    assert st['name'] == 'كمية «Magnesium stearate» في الوحدة' and st['conflict']
    assert [(v['shown'], v['reference'], [s['in'] for s in v['sources']]) for v in st['values']] == [('1.25 mcg', False, [41]), ('1.25 mg', True, [14])]
    act = f['qty:zentorine']
    assert not act['conflict'] and {s['ctd'] for s in act['values'][0]['sources']} >= {'3.2.P.1', '2.2', '1.3.1'}
    assert not any('zentorix' in k for k in f)                                    # the product's own name is no component
    q = next(x for x in m['questions'] if x['kind'] == 'conflict')
    assert q['fact'] == 'qty:stearate' and not q['open'] and q['settled'] == ['صُحِّح «1.25 mcg» إلى «1.25 mg» في النسخة المقدَّمة.']
    two = next(d for d in m['documents'] if d['ctd'] == '2.2')
    assert {i['kind'] for i in two['issues']} == {'finding', 'conflict'} and all(i.get('resolved') for i in two['issues'])
    assert [x['text'] for x in m['questions'] if x['open']] == ['المتقدم: Example Pharma Ltd.؟']


def test_decisions_with_their_owners_and_readiness_on_three_levels(built):
    _, _, m, _, _ = built
    cut = next(d for d in m['decisions'] if d['what'] == 'تقسيم')
    assert cut['by'] == 'claude' and cut['evidence'] == 'Annexure 1 is cited in 3.2.S.2.3.' and cut['choice'] == 'الصفحات 20-29 في 3.2.S.2.3'
    assert any(d['what'] == 'تصحيح' and d['evidence'] == 'corrected: 1.25 mcg -> 1.25 mg' for d in m['decisions'])
    assert any(d['by'] == 'program' for d in m['decisions']) and all(d['confidence'] is None for d in m['decisions'])
    t, a, s = (m['readiness'][k] for k in ('technical', 'administrative', 'scientific'))
    assert t['ran'] and not t['ok'] and 'EG-PF-E06' in t['ectd32_failed']
    assert not a['ok'] and len(a['missing']) == 56 and a['required'] == 71
    assert s['ran'] and s['verdict'] == 'not_ready' and s['critical'] == 26
    case = {v['key']: v for v in m['case']['values']}
    assert case['country']['value'] == 'مصر (EG)' and case['registration']['code'] == 'imported-finished'
    assert case['applicant']['source'] == {'kind': 'decision', 'by': 'claude', 'task': 'product'}


def test_the_report_in_formal_arabic(built):
    _, w, m, said, _ = built
    assert said['report'] == {'html': 'report/model-report.html', 'pdf': 'report/model-report.pdf', 'docx': 'report/model-report.docx'}
    html = (w.root / 'report' / 'model-report.html').read_text(encoding='utf-8')
    for head in ('الخلاصة', 'الجاهزية بثلاثة مستويات', 'الأسئلة التي تنتظر قرارك', 'الحالة', 'قائمة المطلوب', 'سجل الحقائق', 'القرارات',
                 'الجهات والطلبات', 'المستندات', 'الصفحات الواردة', 'حدود هذه النسخة من النموذج'):
        assert f'>{head}<' in html or f'>{head}</' in html, head
    assert 'تعارضات حُسمت بتصحيح النسخة المقدَّمة' in html
    assert (w.root / 'report' / 'model-report.pdf').stat().st_size > 20000 and (w.root / 'report' / 'model-report.docx').stat().st_size > 5000
    assert not colloquial(html)


def test_another_countrys_list_from_the_same_folder(built, tmp_path):
    _, w, _, _, _ = built
    copy = tmp_path / 'work'
    shutil.copytree(w.root, copy)
    p = subprocess.run([sys.executable, str(MODEL), str(copy), '--country', 'SA', '--no-report'], capture_output=True, text=True, timeout=900)
    assert p.returncode == 0, p.stdout + p.stderr
    m = json.loads((copy / 'model.json').read_text(encoding='utf-8'))
    assert m['case']['pack'] == 'gcc.ctd.m1.v1' and m['case']['values'][0] == {
        'key': 'country', 'label': 'الدولة', 'value': 'السعودية (SA)', 'code': None, 'source': {'kind': 'choice', 'by': 'you'}}
    assert all(r['library'].startswith(('GCC/', 'ICH/')) for r in m['requirements'] if r.get('library'))
    assert m['pages']['without_place'] == [] and m['counts']['requirements'] != 101


def test_the_desk_hands_it_with_the_two_reports(built, tmp_path):
    _, w, _, _, _ = built
    copy = tmp_path / 'work'
    shutil.copytree(w.root, copy)
    p = subprocess.run([sys.executable, str(APP / 'desk' / 'worker.py'), 'summary', str(copy)], capture_output=True, text=True, timeout=900)
    assert p.returncode == 0, p.stdout + p.stderr
    handed = json.loads(p.stdout[p.stdout.index('{'):])
    assert [r['title'] for r in handed['reports']] == ['تقرير الملف (CTD)', 'تقرير تسلسل eCTD 0000', 'نموذج الملف']
    got = next(u for u in handed['upload'] if u['title'] == 'نموذج الملف')
    assert got['group'] == 'reports' and got['fits'] and Path(got['file']) == copy / 'report' / 'model-report.pdf'


def test_his_choices_and_his_word_on_the_case(built, tmp_path):
    """His choice for an item still to come and his word on the case, through the worker as the session records them: a «not
    applicable» with his reason leaves the missing list (said with his reason, a decision of his); the page's view carries it."""
    _, w, _, _, _ = built
    copy = tmp_path / 'work'
    shutil.copytree(w.root, copy)
    wk = lambda *a: subprocess.run([sys.executable, str(APP / 'desk' / 'worker.py'), *map(str, a)], capture_output=True, text=True,  # noqa: E731
                                   timeout=900)
    assert wk('choice', copy, 'M1-02', 'na').returncode == 1                                  # «غير منطبق» needs his reason
    assert wk('choice', copy, 'M1-02', 'na', 'الشركة هي المتقدم نفسه').returncode == 0
    assert wk('choice', copy, 'M1-15', 'request').returncode == 0
    assert wk('case', copy, 'ok').returncode == 0
    assert wk('sent', copy, 'other', '2026-12-10').returncode == 0                            # he sent «جهات أخرى» its request
    r = wk('model', copy)
    assert r.returncode == 0, r.stdout + r.stderr
    m = json.loads((copy / 'model.json').read_text(encoding='utf-8'))
    req = {x['slot']: x for x in m['requirements']}
    assert req['M1-02']['state'] == 'not_applicable' and req['M1-02']['why'][0]['ar'] == 'غير منطبق بقرارك: الشركة هي المتقدم نفسه'
    assert req['M1-15']['state'] == 'missing' and req['M1-15']['choice']['choice'] == 'request'
    assert m['counts']['by_state']['missing'] == 55 and m['case']['check']['ok'] is True and m['made']['stage'] == 'report'
    mine = [d for d in m['decisions'] if d['by'] == 'you']
    assert {(d['what'], d['choice']) for d in mine} == {('بند لم يكتمل', 'غير منطبق'), ('بند لم يكتمل', 'نطلبه'), ('الحالة', 'صحيحة')}
    assert req['M1-14']['due'] == {'days': 66, 'from': 'sent', 'date': '2027-02-14', 'estimate': True}       # 45 + 21 from that day
    view = json.loads((copy / 'desk' / 'record.json').read_text(encoding='utf-8'))['model']
    assert next(x for x in view['parties'] if x['key'] == 'other')['sent'] == '2026-12-10'
    ch = view['changes']                                  # step 4: since the whole model the reports made (model-full.json)
    assert {x['slot']: (x['before'], x['after']) for x in ch['items']} == {'M1-02': ('missing', 'not_applicable')}
    assert ch['coverage'] == [21, 21] and not any(ch['documents'].values()) and ch['ran'] == []
    assert {(x['what'], x['choice']) for x in ch['decisions']} >= {('بند لم يكتمل', 'غير منطبق'), ('الحالة', 'صحيحة')}
    assert m['readiness']['administrative']['required'] == 70           # his «غير منطبق» leaves the required list
    row = next(i for g in view['modules'] for i in g['items'] if i['slot'] == 'M1-02')
    assert row['state'] == 'not_applicable' and row['choice']['reason'] == 'الشركة هي المتقدم نفسه' and view['case_check']['ok'] is True


def test_the_parties_their_dates_their_messages_and_validity(built):
    """Step 3: each item still to come its issuer and the days it usually takes (an estimate; the embassy's legalisation added
    where the item must be legalised), the expected submission date from the slowest, one ready message to each party that is
    not his company or the authority, in its language, with what the authority asks of each document."""
    import datetime
    _, _, m, _, _ = built
    s = m['schedule']
    cpp = next(r for r in m['requirements'] if r['req'] == 'M1-14')
    assert cpp['due']['days'] == 45 + 21 and cpp['due']['estimate'] and {c['id'] for c in cpp['conditions']} >= {'legalized', 'valid'}
    assert cpp['due']['date'] == (datetime.date.fromisoformat(m['made']['at'][:10]) + datetime.timedelta(days=66)).isoformat()
    assert s['expected'] == cpp['due']['date'] and s['slowest']['slot'] == 'M1-14' and s['review_months'] == 6 and s['estimate']
    api = next(p for p in s['parties'] if p['kind'] == 'api')
    assert api['email']['lang'] == 'en' and api['email']['subject'] == 'Documents required for the registration of Zentorix tablets (EX) (Egypt)'
    assert '- 1.2.4.2 GMP certificate(s) of API manufacturer(s) (Valid on the day of submission)' in api['email']['body']
    assert 'the program' not in api['email']['body'] and api['email']['body'].endswith('Kind regards,\nExample Pharma Ltd.')
    assert {p['kind']: p['email'] is None for p in s['parties']} == {'company': True, 'authority': True, 'other': False, 'api': False}
    assert s['validity'] == []                                     # the made-up dossier holds no dated certificate


def test_the_submission_gate_portal_data_and_paper(built, tmp_path):
    """Step 5: the portal's data ready to copy, the cover letter's item, what the library says goes on paper (its own words), his
    word at the last gate, and the tracking number written into the envelope for the sequence."""
    _, w, m, _, _ = built
    sb = m['submission']
    portal = {x['label']: x['value'] for x in sb['portal']}
    assert portal['الاسم التجاري'] == 'Zentorix' and portal['المادة الفعالة وتركيزها'] == 'zentorine 10 mg'
    assert portal['مصنّعو المواد الفعالة'] == 'Zentorine (EX): Example Actives Ltd., Example Town' and 'رقم التتبع' not in portal
    assert [(x['ctd'], x['words']) for x in sb['paper']] == [('1.1.10', 'hard copy to unit administrator if soft accepted'),
                                                            ('1.1.13', 'Hard copy also required — EG draft §2.7')]
    assert sb['cover'] == {'slot': 'M1-43', 'state': 'missing', 'documents': []} and sb['decision'] is None
    copy = tmp_path / 'work'
    shutil.copytree(w.root, copy)
    wk = lambda *a: subprocess.run([sys.executable, str(APP / 'desk' / 'worker.py'), *map(str, a)], capture_output=True, text=True,  # noqa: E731
                                   timeout=900)
    assert wk('tracking', copy, 'not a number!').returncode == 1
    assert wk('submit', copy, 'go').returncode == 0 and wk('tracking', copy, 'EG/2026/0123').returncode == 0
    assert json.loads((copy / 'dossier.json').read_text(encoding='utf-8'))['ectd']['envelope']['tracking'] == 'EG/2026/0123'
    assert wk('model', copy).returncode == 0
    sb = json.loads((copy / 'model.json').read_text(encoding='utf-8'))['submission']
    assert sb['decision']['go'] is True and sb['tracking'] == 'EG/2026/0123'
    assert {x['label']: x['value'] for x in sb['portal']}['رقم التتبع'] == 'EG/2026/0123'


def test_the_authoritys_letter_its_points_and_the_questions_learned(built, tmp_path):
    """Step 6: the authority's letter after submission, its points each an open problem of the item its CTD section is in until
    the response answers it; each point kept for the desk (no product, company or person in it) and, in another dossier for the
    same country, an anticipated question on its item."""
    _, w, _, _, _ = built
    copy = tmp_path / 'work'
    shutil.copytree(w.root, copy)
    wk = lambda *a: subprocess.run([sys.executable, str(APP / 'desk' / 'worker.py'), *map(str, a)], capture_output=True, text=True,  # noqa: E731
                                   timeout=900)
    letter = {'date': '2027-03-01', 'number': 'EX-123', 'due': '2027-05-30', 'points': [
        {'no': '1', 'text': 'Provide the end-of-shelf-life specification of the finished product.', 'ctd': '3.2.P.5.1'},
        {'no': '2', 'text': 'Justify the retest period of the drug substance.', 'ctd': '3.2.S.7.1'}]}
    (tmp_path / 'letter.json').write_text(json.dumps(letter), encoding='utf-8')
    assert wk('points', copy, '{"points": []}').returncode == 1
    assert wk('points', copy, f"@{tmp_path / 'letter.json'}").returncode == 0 and wk('model', copy).returncode == 0
    m = json.loads((copy / 'model.json').read_text(encoding='utf-8'))
    L = m['letters'][0]
    assert (L['open'], L['due'], [q['items'] for q in L['points']][0]) == (2, '2027-05-30', ['P-09'])
    assert L['points'][1]['items'][0].startswith('S-14@Zentorine (EX)')
    p09 = next(r for r in m['requirements'] if r['slot'] == 'P-09')
    assert p09['state'] == 'issue' and any(i['kind'] == 'authority' and 'النقطة 1' in i['text'] for i in p09['issues'])
    answers = {'sections': {'answers': {'rows': [['1', 'end-of-shelf-life', 'Provided in 3.2.P.5.1.', '3.2.P.5.1']]}}}
    (tmp_path / 'answers.json').write_text(json.dumps(answers), encoding='utf-8')
    assert wk('answered', copy, f"@{tmp_path / 'answers.json'}").returncode == 0 and wk('learn', copy).returncode == 0
    out = json.loads((copy / 'learn-out.json').read_text(encoding='utf-8'))
    assert [x['collection'] for x in out] == ['learned', 'learned'] and set(out[0]['data']) == {'country', 'ctd', 'text', 'dosage_form', 'letter_date', 'at'}
    assert 'Zentorix' not in json.dumps(out) and 'Example' not in json.dumps(out)              # no product, company or person
    assert wk('model', copy).returncode == 0
    m = json.loads((copy / 'model.json').read_text(encoding='utf-8'))
    assert [q['state'] for q in m['letters'][0]['points']] == ['answered', 'open'] and m['letters'][0]['open'] == 1
    other = tmp_path / 'other'                                     # another dossier of his, for the same country
    shutil.copytree(w.root, other)
    (tmp_path / 'learned.json').write_text(json.dumps([x['data'] for x in out]), encoding='utf-8')
    assert wk('learned', other, f"@{tmp_path / 'learned.json'}").returncode == 0 and wk('model', other).returncode == 0
    m = json.loads((other / 'model.json').read_text(encoding='utf-8'))
    assert [(x['slot'], x['ctd']) for x in m['anticipated']][0] == ('P-09', '3.2.P.5.1') and len(m['anticipated']) == 2
    view = json.loads((other / 'model-page.json').read_text(encoding='utf-8'))
    assert view['anticipated'] == 2 and next(i for g in view['modules'] for i in g['items'] if i['slot'] == 'P-09')['expect'] == [
        'Provide the end-of-shelf-life specification of the finished product.']


def test_the_first_assessment_each_item_its_word_and_who_gives_it(built):
    """His words of 1/12: at the start, the dossier's type, what it is exempt from and why, and for every item — in the file, prepared
    by the program, or to be provided and by whom; the build stage's own outcome where it ran (what it cannot write, his company gives)."""
    _, w, m, _, _ = built
    a, by = m['assessment'], m['counts']['by_state']
    assert sum(a['counts'].values()) == len(m['requirements']) and a['state'] is None and a['claimed'] == 0
    assert a['counts']['have'] == by.get('present', 0) + by.get('issue', 0) and a['counts']['exempt'] == by['not_applicable']
    assert a['counts']['optional'] == by.get('optional', 0) and len(a['exempt']) == a['counts']['exempt'] and all(e['why'] for e in a['exempt'])
    assert [x['label'] for x in a['type']][:3] == ['الدولة', 'نوع الطلب', 'نوع التسجيل']
    req = {x['slot']: x for x in m['requirements']}
    for r in m['requirements']:
        if r['state'] == 'missing' and r['issuer']['kind'] != 'company':          # another party's document: never written, asked of it
            assert r['tri']['word'] == 'provide' and r['tri']['from'] == r['issuer'], r['slot']
    states = {}
    for x in json.loads((w.root / 'build.json').read_text(encoding='utf-8'))['items']:
        r = req[x['item']]
        states[x['state']] = states.get(x['state'], 0) + 1
        if r['state'] == 'missing':
            assert r['tri']['word'] == ('provide' if x['state'] == 'cannot' else 'make'), x['item']
    assert states == {'to do': 28, 'cannot': 7, 'later': 2}                       # the made-up run: its build stage listed, not written
    assert a['counts'] == {'have': 14, 'make': 31, 'provide': 26, 'exempt': 26, 'optional': 4}
    assert [(g['kind'], g['n']) for g in a['provide_by']] == [('company', 7), ('authority', 5), ('api', 2), ('other', 12)]
    assert sum(g['n'] for g in a['provide_by']) == a['counts']['provide'] and not [t for t in strings(a) if colloquial(t)]
    view = json.loads((w.root / 'model-page.json').read_text(encoding='utf-8'))
    row = next(i for g in view['modules'] for i in g['items'] if i['slot'] == 'M1-02')
    assert (row['tri'], row['party_kind'], row['from']) == ('provide', 'other', 'جهات أخرى')
    assert view['assessment']['counts'] == a['counts'] and len(view['assessment']['exempt']) == 26


def test_the_assessment_waits_for_his_review_and_his_word_on_its_items(built, tmp_path):
    """The work waits for his review of the first assessment (assess), his word on its items comes one by one — «موجود في الملف» (with
    where), «تستطيع إعداده», «سأوفّره» — and his approval lets the work go on (assessed)."""
    _, w, _, _, _ = built
    copy = tmp_path / 'work'
    shutil.copytree(w.root, copy)
    wk = lambda *a: subprocess.run([sys.executable, str(APP / 'desk' / 'worker.py'), *map(str, a)], capture_output=True, text=True,  # noqa: E731
                                   timeout=900)
    st = lambda: json.loads((copy / 'desk' / 'state.json').read_text(encoding='utf-8'))                                  # noqa: E731
    r = wk('assess', copy)
    assert r.returncode == 0, r.stdout + r.stderr
    s = st()
    assert s['assessment']['state'] == 'waiting' and s['status'] == 'needs' and any(n.startswith('راجع التقييم الأولي') for n in s['needs_own'])
    assert s['model']['assessment']['state'] == 'waiting' and 'ينتظر مراجعتك' in s['headline']
    assert wk('choice', copy, 'M1-02', 'have', 'في الملف المجمّع ص 12').returncode == 0         # an item he says is in the file
    assert wk('choice', copy, 'M1-15', 'write').returncode == 0                                  # one the program may write
    assert wk('choice', copy, 'M1-01', 'request').returncode == 0                                # one his company gives
    assert wk('assessed', copy, 'راجعتُ البنود').returncode == 0
    s = st()
    assert s['assessment']['state'] == 'done' and s['assessment']['note'] == 'راجعتُ البنود' and s['assessment']['done_at']
    assert s['status'] != 'needs' and not any(n.startswith('راجع التقييم الأولي') for n in s.get('needs_own', []))
    m = json.loads((copy / 'model.json').read_text(encoding='utf-8'))
    req = {x['slot']: x for x in m['requirements']}
    assert req['M1-02']['state'] == 'missing' and req['M1-02']['tri']['word'] == 'have' and req['M1-02']['tri']['claimed']
    assert 'في الملف المجمّع ص 12' in req['M1-02']['tri']['note'] and m['assessment']['claimed'] == 1
    assert req['M1-15']['tri']['word'] == 'make' and req['M1-15']['tri']['note'].startswith('بقرارك')
    assert req['M1-01']['tri']['word'] == 'provide' and req['M1-01']['tri']['from']['kind'] == 'company'
    assert m['assessment']['state'] == 'done' and s['model']['assessment']['state'] == 'done'


def test_a_shelf_life_of_a_process_material_is_not_the_products():
    """His vaccine (7/12): «Although 0.02 % Thiomersal saline solution was found to be stable till the end of 8th month, the shelf
    life of 4 month shall be assigned…» (3.2.P.3.5, 2.3.P) was read as the product's shelf life, against its 24 months — a
    conflict that is not one, on the product information the program wrote. The subject of the sentence decides: a saline, a
    buffer, a bulk, an intermediate is not the product. Made-up sentences."""
    sys.path.insert(0, str(APP / 'desk'))
    import model as M
    read = lambda text: [M.months(m.group(1), m.group(2)) for rx in M.FACTS[0][2][:2] for m in rx.finditer(M.norm(text))  # noqa: E731
                         if not M.of_a_material(M.norm(text), m)]
    assert read('The stability of the saline was studied for 8 months. Although 0.02 % Thiomersal saline solution was found to be '
                'stable till the end of 8th month, - but the shelf life of 4 month shall be assigned to it.') == []
    assert read('A shelf life of 6 months is assigned to the final bulk.') == []
    assert read('The Bulk Example Vaccine has a shelf life of 36 months when stored at 2-8 C.') == []
    assert read('The phosphate buffer has a shelf life of 1 month.') == []
    assert read('6.3 Shelf life: 24 months from the date of manufacture.') == [24, 24]
    assert read('Shelf life of the finished product: 24 months.') == [24]
    assert read('The stability data support a shelf life of 24 months for the vaccine.') == [24]


def test_an_active_substances_own_documents_do_not_give_the_products_shelf_life():
    """A maker's letter giving its API «Duration of shelf life 6 years», and an API supplier's CoA «Shelf life 3 years when properly
    stored», were read as the product's shelf life (a real dossier, 16/12: a conflict that is not one). An active substance's own
    documents — in its own item (`req@api`), given for it, or filed under a number only a substance's items carry — are not read
    for the product's shelf life or storage; the item, when there is one, decides over the number. Made-up texts."""
    import types
    sys.path.insert(0, str(APP / 'desk'))
    import model as M
    api = 'M1-35@Example base (Eastfield)|Eastfield Biochem'
    slots = [types.SimpleNamespace(slot_id=api, ctd='1.2.3.1', ectd=['1.2.9']),
             types.SimpleNamespace(slot_id='M1-37', ctd='1.2.4.1', ectd=['1.2.2.3']),
             types.SimpleNamespace(slot_id='M1-38@Example base (Eastfield)|Eastfield Biochem', ctd='1.2.4.2', ectd=['1.2.2.3']),
             types.SimpleNamespace(slot_id='M1-36', ctd='1.2.3.2', ectd=['1.2.8.2']),
             types.SimpleNamespace(slot_id='P-16', ctd='3.2.P.8.1', ectd=['3.2.P.8.1'])]
    nodes = M.api_nodes_of(slots)
    assert nodes == {'1.2.3.1', '1.2.9', '1.2.4.2'}                  # 1.2.2.3 holds the product's GMP too
    docs = [{'id': 'D001', 'ctd': '3.2.P.8.1', 'slot': 'P-16'},
            {'id': 'D002', 'ctd': '1.2.9', 'slot': api, 'substance': 'Example base (Eastfield)'},
            {'id': 'D003', 'ctd': '1.2.3.1'},
            {'id': 'D004', 'ctd': '1.1.4'},
            {'id': 'D005', 'ctd': '1.2.3.1', 'slot': 'M1-36'}]
    texts = {'D001': 'Shelf life: 24 months. Store below 30 °C.',
             'D002': 'The batches indicated below: Duration of shelf life 6 years. Store below 25 °C.',
             'D003': 'Storage: store in a cool & dry place. Shelf life 3 years when properly stored.',
             'D004': 'Shelf life: 24 months from the date of manufacture.',
             'D005': 'Specifications of the finished product. Shelf life: 24 months.'}
    w = types.SimpleNamespace(pages_text=lambda: [], decisions=lambda: {})
    facts = {f['key']: f for f in M.facts_of(w, docs, lambda n: '', texts, nodes)}
    shelf = {v['value']: sorted({s['doc'] for s in v['sources']}) for v in facts['shelf_life']['values']}
    assert shelf == {24: ['D001', 'D004', 'D005']} and not facts['shelf_life']['conflict']
    assert [v['value'] for v in facts['storage']['values']] == [30]
    unslotted = {f['key']: f for f in M.facts_of(w, docs, lambda n: '', texts)}       # without the numbers, D003 still counts
    assert unslotted['shelf_life']['conflict'] and 36 in {v['value'] for v in unslotted['shelf_life']['values']}


def test_the_programs_own_check_of_what_it_made_lists_each_note_once_and_takes_claudes_word():
    """His order of 7/12 («ادام انت اللي عامل المستند بناءا علي القواعد عدلها»): every open note of an item that holds what the program
    made is listed once, those on its own documents first; a note of the rules on its own document is only handed to whoever holds
    the data or asked of him (it goes for real when the rule no longer finds it); Claude's word on a note settles it in every model
    made after; the same words on the original and on the program's copy are two notes; a signature waited for is no note."""
    sys.path.insert(0, str(APP / 'desk'))
    import model as M
    docs = [{'id': 'D001', 'origin': 'received', 'pages': [3]}, {'id': 'D002', 'origin': 'corrected', 'pages': [4]},
            {'id': 'D003', 'origin': 'written', 'written': {'to_sign': True}}, {'id': 'D004', 'origin': 'received', 'pages': [9]}]
    sign = '«Example salt» مكتوب «0.01 %» في مواضع، و«≤ 0.01 %» في 3.2.P.1.'
    findings = [{'rule': 'limit_sign', 'severity': 'minor', 'text': sign, 'action': None, 'by': 'program', 'pages': [3, 4],
                 'documents': ['D001', 'D002']},
                {'rule': 'reviewer', 'severity': 'major', 'text': 'ملاحظة للتجربة على العبوات.', 'action': 'يُراجع.', 'by': 'claude',
                 'pages': [4], 'documents': ['D002']},
                {'rule': 'units', 'severity': 'critical', 'text': 'ملاحظة على بند لا يحمل ما صنعه البرنامج.', 'action': None,
                 'by': 'program', 'pages': [9], 'documents': ['D004']}]
    question = {'kind': 'review', 'severity': 'minor', 'text': 'سؤال المراجع للتجربة.', 'question': 'XX-01', 'dept': 'quality'}

    def model(settled=None):
        ds = [dict(d) for d in docs]
        M.document_issues(ds, [dict(f) for f in findings], [], settled)
        q = dict(question, key=M.note_key(question, True))
        M.settle(q, settled, True)
        by = {d['id']: d for d in ds}
        reqs = [{'slot': slot, 'documents': ids, 'issues': [{**i, 'doc': x} for x in ids for i in by[x]['issues']] + extra}
                for slot, ids, extra in (('A', ['D001', 'D002'], []), ('B', ['D003'], [q]), ('C', ['D004'], []))]
        return {'documents': ds, 'requirements': reqs}

    m = model()
    own = M.own_notes(m)
    assert [(n['kind'], n['ours'], n['severity'], n['items']) for n in own] == [
        ('finding', True, 'major', ['A']), ('finding', True, 'minor', ['A']), ('review', True, 'minor', ['B']),
        ('finding', False, 'minor', ['A'])]
    by = {(n['ours'], n.get('rule') or n.get('question')): n for n in own}
    assert by[(True, 'reviewer')]['may'] == ['corrected', 'handed', 'asked']           # Claude's own note may say what it corrected
    assert by[(True, 'limit_sign')]['may'] == by[(True, 'XX-01')]['may'] == ['handed', 'asked']     # the rules' and the reviewer's: not
    assert by[(False, 'limit_sign')]['may'] == list(M.HOW) and by[(False, 'limit_sign')]['documents'] == ['D001']
    assert by[(True, 'limit_sign')]['key'] != by[(False, 'limit_sign')]['key'] and by[(True, 'limit_sign')]['documents'] == ['D002']
    assert by[(True, 'limit_sign')]['key'] == M.own_notes(model())[1]['key']        # the same key in every model of the dossier
    # Claude's word: the note settled, said in its place, in the model made after, and gone from the check
    word = {by[(True, 'reviewer')]['key']: {'how': 'corrected', 'why': 'صُحِّحت العبوات في 2.2 من 3.2.P.7.', 'at': '2026-12-07T10:00:00Z'},
            by[(True, 'XX-01')]['key']: {'how': 'handed', 'why': 'بيانات لدى المصنّع.'},
            by[(False, 'limit_sign')]['key']: {'how': 'nonsense', 'why': 'لا يُقبل.'},
            by[(True, 'limit_sign')]['key']: {'how': 'corrected', 'why': 'قيل إنها صُحِّحت.'}}    # a word a note of the rules does not take
    m2 = model(word)
    left = M.own_notes(m2)
    assert [(n['ours'], n.get('rule') or n.get('question')) for n in left] == [(True, 'limit_sign'), (False, 'limit_sign')]
    held = next(i for r in m2['requirements'] for i in r['issues'] if i.get('rule') == 'reviewer')
    assert held['resolved'].startswith(M.HOW_AR['corrected']) and 'صُحِّحت العبوات' in held['resolved'] and held['settled']['how'] == 'corrected'
    q2 = next(i for i in m2['requirements'][1]['issues'] if i['kind'] == 'review')
    assert q2['resolved'].startswith(M.HOW_AR['handed']) and not M.open_issue(q2)
    assert [n['key'] for n in M.own_notes(m, word)] == [n['key'] for n in left]      # the word read before the model is made again
    assert not colloquial(' '.join(M.HOW_AR.values()))
    # his «صحّح ملاحظات المراجعة» (8/12): every item's notes — C's too, which holds nothing the program made: handed or asked only
    every = M.own_notes(m, every=True)
    c = [n for n in every if n['items'] == ['C']]
    assert [(n['documents'], n['ours'], n['may'], n['severity']) for n in c] == [(['D004'], False, ['handed', 'asked'], 'critical')]
    assert [n['key'] for n in every if n['items'] != ['C']] == [n['key'] for n in own]
    assert c[0]['key'] not in [n['key'] for n in M.own_notes(model({c[0]['key']: {'how': 'handed', 'why': 'بيانات لدى المصنّع.'}}), every=True)]
    m3 = model()
    for i in m3['requirements'][2]['issues']:
        i['out'] = True                                                 # an original kept outside the file: no note of it there
    assert not [n for n in M.own_notes(m3, every=True) if n['items'] == ['C']]


def test_the_report_says_a_note_dealt_with_as_done():
    """His order of 7/12, in the model's report: an item's open notes are its problems, the worst first (four, then counted); a note
    dealt with is said as done, with what was done, once; a note of a document outside the submitted file is not the item's."""
    sys.path.insert(0, str(APP / 'desk'))
    import model as M
    r = {'issues': [{'severity': 'minor', 'text': 'ملاحظة شكلية للتجربة.'},
                    {'severity': 'critical', 'text': 'ملاحظة حرجة للتجربة.'},
                    {'severity': 'major', 'text': 'ملاحظة عولجت للتجربة.', 'resolved': 'صحّحها البرنامج في نسخته'},
                    {'severity': 'critical', 'text': 'ملاحظة عولجت للتجربة.', 'resolved': 'صحّحها البرنامج في نسخته'},
                    {'severity': 'critical', 'text': 'ملاحظة على أصل محفوظ للمرجع.', 'out': True},
                    {'severity': 'major', 'text': 'ملاحظة أخرى على الأصل.', 'resolved': 'للتجربة', 'out': True}]}
    assert M.notes_said(r) == ['حرجة: ملاحظة حرجة للتجربة.', 'شكلية: ملاحظة شكلية للتجربة.',
                               'عولجت: ملاحظة عولجت للتجربة. — صحّحها البرنامج في نسخته']
    many = {'issues': [{'severity': 'minor', 'text': f'ملاحظة {n}.', 'resolved': 'طُلب بيانها ممن يملكها'} for n in range(6)]}
    said = M.notes_said(many)
    assert said[:4] == [f'عولجت: ملاحظة {n}. — طُلب بيانها ممن يملكها' for n in range(4)] and len(said) == 5 and 'عولجت' in said[4]
    assert M.notes_said({'issues': []}) == ['—'] and not any(colloquial(x) for x in said)


def test_what_the_submitted_file_does_not_hold_is_not_its_items_problem(tmp_path):
    """His order of 7/12 (the review shows the real notes): once step 9 has made the submitted file, a document outside it — the
    received Module 1 kept for reference beside what the program wrote from it, a table of contents the XML replaces, a page that
    says only «Not applicable» — keeps its notes, but they are not its item's: not its state, not its worst note, not a technical
    question that names its file, not a conflict only it holds. An item that holds nothing in the file is what the file makes of it:
    made at export, or missing — said why, in formal Arabic, and asked of its issuer. The program's own check still asks whether the
    original's note is carried into its copy. Before step 9, or once anything the file is made from is written again, no document
    is said to be outside it."""
    import os
    sys.path.insert(0, str(APP / 'desk'))
    import model as M
    ref = M.REFERENCE + '1.3.1 SPC.pdf'
    docs = [{'id': 'D001', 'origin': 'received', 'slot': 'PI', 'file': 'ctd/CTD/' + ref, 'in_package': False, 'out_why': M.out_words(None, ref)},
            {'id': 'D002', 'origin': 'product_information', 'slot': 'PI', 'file': 'pi/spc-en.pdf', 'in_package': True},
            {'id': 'D003', 'origin': 'received', 'slot': 'TOC', 'file': 'ctd/CTD/Module 3/3.1 Table of contents.pdf', 'in_package': False,
             'out_why': M.out_words('table of contents: the eCTD XML replaces it', 'Module 3/3.1 Table of contents.pdf'),
             'check': {'findings': [{'severity': 'block', 'rule': 'DOC-KIND', 'ar': 'يبدو أن هذا الملف مواصفات للتجربة.'}]}},
            {'id': 'D004', 'origin': 'received', 'slot': 'NA', 'file': 'ctd/CTD/Module 3/3.2.P.5.5 Impurities.pdf', 'in_package': False,
             'out_why': M.out_words('«Not applicable» only', 'Module 3/3.2.P.5.5 Impurities.pdf')},
            {'id': 'D005', 'origin': 'received', 'slot': 'STUDY', 'file': 'ctd/CTD/Module 5/5.3.1 Study.pdf', 'in_package': True}]
    findings = [{'rule': 'units', 'severity': 'critical', 'text': '«Example salt»: «1 mcg» هنا، و«1 mg» في 3.2.P.1.', 'action': None,
                 'by': 'program', 'pages': [1], 'documents': ['D001']},
                {'rule': 'reviewer', 'severity': 'major', 'text': 'ملاحظة على الدراسة للتجربة.', 'action': None, 'by': 'claude',
                 'pages': [9], 'documents': ['D005']}]
    M.document_issues(docs, findings, [])
    assert all(i['out'] for d in docs if d['in_package'] is False for i in d['issues']) and docs[0]['issues'] and docs[0]['worst'] is None
    assert docs[4]['worst'] == 'major' and not any(i.get('out') for i in docs[4]['issues'])

    def slot(sid, ctd, **k):
        return {'slot_id': sid, 'req_id': sid, 'ctd': ctd, 'module': ctd[0], 'title': {'ar': sid, 'en': sid}, 'level': 'R', **k}

    class Lib:
        def record_status(self, lid):
            return None

        def reference(self, lid):
            return []
    board = {'slots': [slot('PI', '1.3.1'), slot('TOC', '3.1', produced_by=M.GENERATED), slot('NA', '3.2.P.5.5'), slot('STUDY', '5.3.1'),
                       slot('EMPTY', '5.3.2')]}
    review = [{'question': 'TECH-TOC', 'dept': 'technical', 'ctd': '3.1', 'severity': 'critical', 'text': 'يبدو أن هذا الملف مواصفات للتجربة.',
               'missing': False, 'items': ['TOC'], 'file': '3.1 Table of contents.pdf'},
              {'question': 'TECH-STUDY', 'dept': 'technical', 'ctd': '5.3.1', 'severity': 'minor', 'text': 'خطوط غير مدمجة للتجربة.',
               'missing': False, 'items': ['STUDY'], 'file': '5.3.1 Study.pdf'}]
    reqs = {r['slot']: r for r in M.requirements_of(board, docs, review, Lib(), {}, {})}
    assert reqs['PI']['state'] == 'present' and reqs['PI']['worst'] is None and reqs['PI']['out'] == [{'doc': 'D001', 'why': docs[0]['out_why']}]
    assert reqs['TOC']['state'] == 'auto' and reqs['TOC']['issues'] and all(i['out'] for i in reqs['TOC']['issues'])
    assert reqs['NA']['state'] == 'missing' and reqs['NA']['out'][0]['why'].startswith('لا يضم إلا «Not applicable»')
    assert reqs['STUDY']['state'] == 'issue' and len(reqs['STUDY']['issues']) == 2 and not any(i.get('out') for i in reqs['STUDY']['issues'])
    assert reqs['EMPTY']['state'] == 'missing' and reqs['EMPTY']['out'] is None
    M.triage(list(reqs.values()))
    t = reqs['NA']['tri']
    assert t['word'] == 'provide' and t['note'] == M.out_note(reqs['NA']) and t['note'].startswith('مستنده خارج الملف المقدَّم: لا يضم إلا')
    own = M.own_notes({'documents': docs, 'requirements': list(reqs.values())})   # is the original's note carried into the program's copy?
    assert [(n['items'], n['documents'], n['ours'], n.get('rule')) for n in own] == [(['PI'], ['D001'], False, 'units')]
    f = {'key': 'qty', 'name': 'كمية «Example salt» في الوحدة', 'values': [{'shown': '1 mg', 'reference': True}, {'shown': '1 mcg'}]}
    outside = [{'id': 'D001', 'issues': [{'kind': 'conflict', 'fact': 'qty', 'severity': 'major', 'out': True}]}]
    assert M.conflict_question(f, outside) | {'text': None} == {'kind': 'conflict', 'fact': 'qty', 'text': None, 'reference': '1 mg',
                                                               'open': False, 'settled': [M.OUT_ONLY]}
    assert M.conflict_question(f, outside + [{'id': 'D002', 'issues': [{'kind': 'conflict', 'fact': 'qty', 'severity': 'major'}]}])['open']
    assert M.out_words(None, ref).startswith('محفوظ للمرجع') and M.out_words('a reason the program does not know', 'x.pdf') == 'لم يدخل الملف المقدَّم'
    assert M.out_words('تكتب الشركة «Not Applicable»، وهذا غير صحيح.', 'x.pdf').startswith('تكتب الشركة')        # Claude's own words, as they are
    assert not colloquial(' '.join([rep for _, rep in M.OUT_AR] + [M.OUT_ONLY, M.out_words(None, ref), M.out_note(reqs['NA'])]))
    w = Work(tmp_path / 'work')
    (w.root / 'ectd.json').write_text(json.dumps({'docs': {'m1/eg/x.pdf': {'key': 'Module 1/x.pdf'}}, 'left_out': {'Module 3/y.pdf': 'z'}}))
    assert M.package_of(w, 'decide') is None and M.package_of(w, 'report')[:2] == ({'Module 1/x.pdf'}, {'Module 3/y.pdf': 'z'})
    t0 = (w.root / 'ectd.json').stat().st_mtime
    (w.root / 'built.json').write_text('[]')
    os.utime(w.root / 'built.json', (t0 + 5, t0 + 5))
    assert M.package_of(w, 'report') is None                    # written again since the file was made: it is not this file's
