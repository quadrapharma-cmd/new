"""The «decide» stage (Claude inside the program) on the made-up dossier, with a stand-in for the Claude API
(tests/claude_script.py): every task's tools reach the decisions file, a wrong decision is refused with its reason (what Claude
would read and correct), the stages run again after the tasks that change them, the cost is counted, and the program goes on
to the eCTD sequence and the reports. No network, no key, no cost."""
import json
import shutil
import sys
from pathlib import Path

import re

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'engine'))
sys.path.insert(0, str(HERE))

from dossier_engine.combined import assemble, checks, decide, ocr, read, repeats, report, split  # noqa: E402
from dossier_engine.combined.common import Work  # noqa: E402

import combined_fixture  # noqa: E402
from claude_script import ScriptedClient  # noqa: E402

NEED = [t for t in ('ocrmypdf', 'tesseract', 'pdftoppm', 'pdftotext', 'soffice') if not shutil.which(t)]
pytestmark = pytest.mark.skipif(bool(NEED), reason=f'tools missing: {NEED}')

SUBST = 'Module 3/3.2.S Zentorine (EX)'
M2 = 'Module 2/2.2 CTD introduction.pdf'
MOCK = 'Module 1 - EU layout as received (for reference)/1.3.2 Mock-ups.pdf'
PIL = [{'t': 'PACKAGE LEAFLET'}, {'h': '1. What Zentorix is'}, {'p': 'Each tablet contains 10 mg of zentorine.'},
       {'rows': [['Zentorine', '10 mg']]}, {'b': 'Keep below 25 °C.'}]
PIL_AR_WRONG = [{'t': 'النشرة الداخلية'}, {'h': '1. ما هو Zentorix'}, {'p': 'يحتوي كل قرص على 20 mg من zentorine.'},
                {'rows': [['Zentorine', '10 mg']]}, {'b': 'يُحفظ في درجة حرارة أقل من 25 °C.'}]
PIL_AR = [dict(b) for b in PIL_AR_WRONG]
PIL_AR[2] = {'p': 'يحتوي كل قرص على 10 mg من zentorine.'}

SCRIPT = {
    'documents': [
        [('set_names', {'substances': {'Zentorine-Drug Substance': 'Zentorine (EX)'}, 'product': 'Zentorix tablets (EX)'})],
        [('place_pages', {'pages': '100-120', 'path': f'{SUBST}/x.pdf', 'ctd': '3.2.S.2.3', 'title': 'x'}),     # no such pages
         ('leave_out', {'pages': '30', 'why': 'cover'})],                                                     # a repeated page
        [('place_pages', {'pages': '20-29', 'path': f'{SUBST}/3.2.S.2 Manufacture/3.2.S.2.3 Control of materials.pdf',
                          'ctd': '3.2.S.2.3', 'title': '3.2.S.2.3 Control of materials (Zentorine)',
                          'note': 'Annexure 1 is cited in 3.2.S.2.3.'}),
         ('finish', {'summary': 'Annexure 1 filed under 3.2.S.2.3.'})],
    ],
    'product': [
        [('set_envelope', {'applicant': 'Example Pharma Ltd.', 'invented_name': 'Zentorix', 'inn': ['zentorine'],
                           'registration': 'imported-finished', 'marketing': 'local',
                           'description': 'Initial marketing authorisation application of Zentorix 10 mg tablets'}),
         ('set_product', {'product_name': 'Zentorix', 'dosage_form': 'Film-coated tablet', 'manufacturer': 'Example Pharma Ltd., Example City',
                          'indication': 'example indication', 'substances': [{'name': 'Zentorine (EX)', 'folder': 'zentorine-ex',
                                                                              'substance': 'zentorine',
                                                                              'manufacturer': 'Example Actives Ltd., Example Town'}],
                          'product_folder': 'zentorix', 'indication_folder': 'example-indication'}),
         ('set_product_card', {'row_count': 3, 'rows': [['الاسم', 'Zentorix 10 mg', 'ص 46'], ['المادة الفعالة', 'zentorine 10 mg', 'ص 14']]}),
         ('set_cover', {'subject_html': 'eCTD sequence 0000 of <b>Zentorix</b>', 'opening': 'Please find enclosed eCTD sequence 0000.',
                        'product': [['Name', 'Zentorix 10 mg film-coated tablets']], 'content': ['Module 1 (EG)', 'Module 2', 'Module 3']})],
        [('set_product_card', {'row_count': 2, 'rows': [['الاسم', 'Zentorix 10 mg', 'ص 46'], ['المادة الفعالة', 'zentorine 10 mg', 'ص 14']]}),
         ('set_eg_m1', {'intro': 'Module 1 الوارد مكتوب على نموذج الاتحاد الأوروبي.', 'row_count': 1,
                        'rows': [['1.1.1 نموذج الطلب والتعهد', 'غير موجود', 'الشركة']]}),
         ('set_titles', {'title': 'ملف تسجيل Zentorix', 'subtitle': 'بناه البرنامج', 'ectd_title': 'ملف eCTD لـ Zentorix',
                         'ectd_subtitle': 'التسلسل 0000'}),
         ('add_to_confirm', {'item': 'المتقدم', 'value': 'Example Pharma Ltd.', 'why': 'يُغيَّر إن كان المتقدم الوكيل المصري'}),
         ('add_company_gap', {'item': 'شهادة GMP', 'where': 'الوحدة 1، البند 1.2.4', 'who': 'الشركة المصنعة'}),
         ('finish', {'summary': 'Envelope, product, cover, card, Module 1.'})],
    ],
    'pi': [
        [('write_pi_document', {'key': 'PIL_AR', 'title': 'النشرة', 'ectd_title': 'Package leaflet (Arabic)', 'block_count': 5,
                                'blocks': PIL_AR})],                                                         # before the English
        [('write_pi_document', {'key': 'SPC', 'title': 'Summary of Product Characteristics', 'ectd_title': 'SmPC (English)',
                                'header': 'Zentorix 10 mg film-coated tablets', 'creator': 'Example Pharma Ltd.', 'block_count': 3,
                                'blocks': [{'t': 'SUMMARY OF PRODUCT CHARACTERISTICS'}, {'h': '1. NAME'}, {'p': 'Zentorix 10 mg tablets'}]}),
         ('write_pi_document', {'key': 'PIL', 'title': 'Package Leaflet', 'ectd_title': 'Package leaflet (English)', 'block_count': 5,
                                'blocks': PIL})],
        [('write_pi_document', {'key': 'PIL_AR', 'title': 'النشرة الداخلية', 'ectd_title': 'Package leaflet (Arabic)', 'block_count': 5,
                                'blocks': PIL_AR_WRONG})],                                                   # a number changed
        [('write_pi_document', {'key': 'PIL_AR', 'title': 'النشرة الداخلية', 'ectd_title': 'Package leaflet (Arabic)', 'block_count': 5,
                                'creator_ar': 'الترجمة العربية للنشرة', 'blocks': PIL_AR}),
         ('add_pi_change', {'where': 'SmPC 2', 'old': '1.25 mcg', 'new': '1.25 mg', 'source': '3.2.P.1 (p 14)'}),
         ('correct_in_pdf', {'doc': M2, 'page': 1, 'old': '1.25 mcg', 'new': '1.25 mcgx', 'note': 'unit'})],      # adds a character
        [('correct_in_pdf', {'doc': M2, 'page': 1, 'old': '1.25 mcg', 'new': '1.25 mg', 'note': 'corrected: 1.25 mcg -> 1.25 mg'}),
         ('add_translation_note', {'text': 'تُرجمت النشرة فقرةً فقرة.'}),
         ('finish', {'summary': 'SmPC, leaflet EN/AR, one correction.'})],
    ],
    'review': [
        [('add_finding', {'severity': 'major', 'text': 'لا تذكر النشرة شروط التخزين كما في 3.2.P.8.', 'where': 'ص 18',
                          'action': 'توحيد شروط التخزين.'}),
         ('finish', {'summary': 'One finding.'})],
    ],
    'sequence': [
        [('set_leaf', {'doc': M2, 'file': 'Bad Name.pdf'}),                                                   # not an ICH file name
         ('set_leaf', {'doc': M2, 'title': 'Introduction to the dossier'}),
         ('set_m1_leaf', {'doc': MOCK, 'title': 'Mock-ups of the current packs - Egyptian artwork to follow'}),
         ('finish', {'summary': 'Two titles.'})],                                                 # refused: a decision of its turn was
        [('finish', {'summary': 'Two titles; the bad file name dropped.'})],
    ],
}


@pytest.fixture(scope='module')
def done(tmp_path_factory):
    root = tmp_path_factory.mktemp('decide')
    combined_fixture.build(root / 'received')
    w = Work(root / 'work')
    read.run(root / 'received', w)
    repeats.run(w)
    ocr.run(w)
    split.run(w)
    assemble.run(w)
    checks.run(w)
    dec = {'ctd_folder': 'Zentorix dossier', 'ectd': {'today': '2026-11-22'}}
    (w.root / 'dossier.json').write_text(json.dumps(dec), encoding='utf-8')
    (w.root / 'decide.json').write_text('{}', encoding='utf-8')         # the program's own start, not a person's decisions
    assemble.run(w)
    client = ScriptedClient(SCRIPT, w)
    rec = decide.run(w, client=client, budget_usd=5)
    return w, client, rec


def test_every_task_finished_and_costed(done):
    w, client, rec = done
    assert rec['finished'] and all(rec['tasks'][t]['finished'] for t in decide.TASKS)
    calls = sum(len(v) for v in SCRIPT.values())
    assert rec['budget']['calls'] == calls
    assert abs(rec['budget']['spent_usd'] - calls * 0.0158) < 1e-6                 # 1200 in, 300 out, 800 cache write, 5000 read
    log = (w.root / 'decide' / 'log.jsonl').read_text(encoding='utf-8').splitlines()
    assert any('"tool": "place_pages"' in l and '"ok": true' in l for l in log)


def test_wrong_decisions_are_refused_with_the_reason(done):
    _, client, _ = done
    errs = client.errors()
    assert any('do not exist' in e for e in errs)                                   # pages beyond the dossier
    assert any('received twice' in e for e in errs)                                 # a page of the repeated block
    assert any('row_count' in e for e in errs)                                      # a list cut short
    assert any('English leaflet (PIL) first' in e for e in errs)
    assert any('الأرقام' in e for e in errs)                                          # the translation's numbers
    assert any('تحذف ولا تضيف' in e for e in errs)                                    # an edit that adds a character
    assert any('lower case letters' in e for e in errs)                             # a file name ICH does not allow
    assert any(e.startswith('Not finished: 1 of') for e in errs)                     # finish with a refused decision in its turn
    assert len(errs) == 8


def test_decisions_reach_the_program(done):
    w, _, _ = done
    dec = w.decisions()
    assert dec['names']['product'] == 'Zentorix tablets (EX)'
    assert dec['plan'] == [{'pages': '20-29', 'path': f'{SUBST}/3.2.S.2 Manufacture/3.2.S.2.3 Control of materials.pdf',
                            'ctd': '3.2.S.2.3', 'title': '3.2.S.2.3 Control of materials (Zentorine)'}]
    plan = w.load('plan.json')
    annex = next(d for d in plan['docs'] if d['ctd'] == '3.2.S.2.3')
    assert annex['pages'] == list(range(20, 30)) and annex['by'] == 'decision'
    assert all(d['path'].startswith(SUBST) for d in plan['docs'] if d['ctd'].startswith('3.2.S'))
    assert dec['ectd']['envelope']['registration'] == 'imported-finished' and dec['ectd']['envelope']['identifier']
    assert dec['report']['company_gaps'][0][1] == 'Module 1، البند 1.2.4'           # the glossary: «Module N», never «الوحدة N»
    assert [x['blocks'] for x in dec['pi']['documents']] == ['SPC', 'PIL', 'PIL_AR']
    assert dec['fixes'] == [{'doc': M2, 'page': 1, 'edits': [['1.25 mcg', '1.25 mg']], 'note': 'corrected: 1.25 mcg -> 1.25 mg'}]
    assert dec['findings'][0]['rule'] == 'reviewer'
    assert dec['ectd']['leaves'][M2] == {'title': 'Introduction to the dossier'}
    assert dec['ectd']['substances']['Zentorine (EX)']['manufacturer'] == 'Example Actives Ltd., Example Town'   # its own maker


def test_the_sequence_and_the_reports(done):
    w, _, _ = done
    e = w.load('ectd.json')
    failed = [r['rule'] for r in w.load('validation.json') if not r['ok'] and r['kind'] == 'P/F']
    assert failed == ['EG-PF-E06']                                                  # only the tracking number EDA gives
    leaf = next(l for l in e['leaves'] if l['doc'] == M2)
    assert leaf['title'] == 'Introduction to the dossier' and leaf['source'].endswith('.fixed.pdf')
    assert any(x[3] == 'Mock-ups of the current packs - Egyptian artwork to follow' for x in e['m1'])
    assert any(x[2].endswith('ar/pl.pdf') for x in e['m1'])
    # his run of 29/11: every drug substance carried the product's maker; now its own, in the eCTD and in ctd.zip's case
    attrs = [a for l in e['leaves'] for k, a in (l.get('attrs') or {}).items() if k in ('2.3.S', '3.2.S')]
    assert attrs and all(a['manufacturer'] == 'example actives ltd., example town' for a in attrs)
    from dossier_engine.combined.ctdzip import profile_of
    assert [a.manufacturer for a in profile_of(e['envelope'], w.decisions()['ectd']).apis] == ['Example Actives Ltd., Example Town']
    out = report.run(w)
    assert Path(out['ctd']['pdf']).stat().st_size > 5000 and Path(out['ectd']['pdf']).exists()


def test_a_substance_without_its_own_maker_is_refused(tmp_path):
    """set_product takes each drug substance's own manufacturer, as its certificate of analysis, DMF, CEP or GMP certificate names
    it (his run of 29/11: none was asked for, and the product's maker stood for all three)."""
    from dossier_engine.combined.decide.brain import ToolError
    from dossier_engine.combined.decide.store import Store
    w = Work(tmp_path / 'w')
    (w.root / 'dossier.json').write_text('{}', encoding='utf-8')
    st = Store(w, None)
    a = {'product_name': 'Zentorix', 'dosage_form': 'Film-coated tablet', 'manufacturer': 'Example Pharma Ltd., Example City',
         'indication': 'example indication', 'product_folder': 'zentorix', 'indication_folder': 'example-indication',
         'substances': [{'name': 'Zentorine (EX)', 'folder': 'zentorine-ex', 'substance': 'zentorine'}]}
    with pytest.raises(ToolError, match='its «manufacturer»'):
        st.product(a)
    a['substances'][0]['manufacturer'] = 'Example Actives Ltd., Example Town'
    assert st.product(a) == 'Recorded.'
    assert st.d['ectd']['substances']['Zentorine (EX)']['manufacturer'] == 'Example Actives Ltd., Example Town'


def test_the_request_is_the_owners_word_a_renewal_stays_one(tmp_path):
    """His run of 3/12: his product sheet said the renewal of a registration, and the envelope said «maa» (a new registration)
    whatever was said, so the first assessment called the file a new application and left out the re-registration items
    (NP.CAPP.065 1.1.7 the variation approvals, 1.1.17.10 the drug substance makers' declaration). The request is now the owner's
    word (intake.json «submission»), else what the dossier shows (set_envelope «submission»), else a new registration; a renewal is
    EDA's submission type «renewal» (TG v1/2026 §4.3, Annex 6) and stays one when the product's class is recorded after it."""
    from dossier_engine import packs
    from dossier_engine.combined.ctdzip import PACK, profile_of
    from dossier_engine.combined.decide.brain import ToolError
    from dossier_engine.combined.decide.store import Store
    from dossier_engine.resolver import resolve
    a = {'applicant': 'Example Pharma Ltd.', 'invented_name': 'Zentorix', 'inn': ['zentorine'], 'registration': 'toll',
         'marketing': 'local', 'description': 'Example submission.'}

    def store(name, intake=None):
        w = Work(tmp_path / name)
        (w.root / 'dossier.json').write_text('{}', encoding='utf-8')
        if intake is not None:
            (w.root / 'intake.json').write_text(json.dumps(intake), encoding='utf-8')
        return Store(w, None)

    st = store('none')                                      # nothing said, nothing given: a new registration, as before
    assert st.envelope(a) == 'Recorded.'
    assert st.d['ectd']['envelope']['submission_type'] == 'maa'
    st = store('said', {'submission': 'renewal'})           # his word in his sheet, without Claude repeating it
    assert 'renewal' in st.envelope(a)
    env = st.d['ectd']['envelope']
    assert env['submission_type'] == 'renewal'
    with pytest.raises(ToolError, match='his word'):        # Claude cannot say otherwise than he said
        st.envelope({**a, 'submission': 'new'})
    assert st.product_class({'class': 'human'}) == 'Recorded.'
    assert st.d['ectd']['envelope']['submission_type'] == 'renewal'       # the class recorded after it keeps the renewal
    st = store('shown', {'submission': 'sample'})           # a word the envelope has no type for: what the dossier shows
    st.envelope({**a, 'submission': 'renewal'})
    assert st.d['ectd']['envelope']['submission_type'] == 'renewal'
    with pytest.raises(ToolError, match='one of'):
        st.envelope({**a, 'submission': 'variation'})
    bio = {'class': 'biological', 'bio_type': 'recombinant', 'pathway': 'normal', 'evidence': 'Example evidence, p. 1.'}
    st = store('bio-new')
    st.product_class(bio)
    st.envelope(a)
    assert st.d['ectd']['envelope']['submission_type'] == 'maa-nt'       # a biological's new application: its pathway's type
    st = store('bio-renewal', {'submission': 'renewal'})
    st.product_class(bio)
    st.envelope(a)
    assert st.d['ectd']['envelope']['submission_type'] == 'renewal'      # a biological's renewal is EDA's «renewal» too (TG p.64)
    st.product_class({**bio, 'pathway': 'fast_track'})
    assert st.d['ectd']['envelope']['submission_type'] == 'renewal'

    pk = packs.load(PACK)                                   # the list follows: the re-registration items are asked for

    def levels(stype):
        E = {'envelope': {'submission_type': stype, 'registration': 'toll'}, 'substances': {}}
        prof = profile_of(E['envelope'], E)
        return prof.activity, {s.slot_id: s.level for s in resolve(prof, pk, validate=False)}
    act, new = levels('maa')
    assert act == 'new' and new['M1-07'] in ('NA', 'NR') and new['M1-27'] in ('NA', 'NR')
    act, ren = levels('renewal')
    assert act == 're_registration' and ren['M1-07'] == 'R' and ren['M1-27'] == 'O'


def test_the_request_reads_in_formal_arabic():
    """«نوع الطلب» on his page says the renewal in words, not EDA's token."""
    sys.path.insert(0, str(HERE.parent / 'desk'))
    import model
    assert model.SUBMISSION_AR['renewal'] == 'طلب إعادة تسجيل (تجديد التسجيل)'
    assert model.SUBMISSION_AR['maa'] == 'طلب تسجيل جديد'


def test_a_module_1_in_egypts_own_layout_goes_in_whole(done, tmp_path):
    """His dossier of 29/11 brought Egypt's own Module 1 (the form, the licence, the receipt, the pricing…), filed «for reference»
    only: the eCTD took none of it, so ctd.zip lacked it too. Now each document is at its EDA item's EG element, in the eCTD and
    in ctd.zip; a document the program wrote again for the same item, the cover letter it writes and an unknown number stay out,
    each with why. Made-up documents (a copy of the test dossier, so the other tests keep theirs)."""
    import shutil
    import zipfile
    from dossier_engine.combined import ctdzip, ectd
    w0, _, _ = done
    w = Work(tmp_path / 'work')
    shutil.copytree(w0.root, w.root, dirs_exist_ok=True)
    plan = w.load('plan.json')
    folder = w.ctd / (w.decisions().get('ctd_folder') or 'CTD')
    src = next(d for d in plan['docs'] if d['path'].startswith('Module 1 - EU layout') and d['ctd'] == '1.3.2')   # a page with content
    eg = 'Module 1 - EG layout as received (for reference)'
    for code, title in (('1.1.4', 'Registration licence'), ('1.1.1', 'Application form'), ('1.0', 'Covering letter'), ('9.9', 'Other')):
        path = f'{eg}/{code} {title}.pdf'
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(folder / src['path'], folder / path)
        plan['docs'].append({**src, 'path': path, 'ctd': code, 'title': f'{code} {title}'})
    w.save('plan.json', plan)
    form = tmp_path / 'form.pdf'
    shutil.copyfile(folder / src['path'], form)
    w.save('built.json', [{'item': 'M1-01', 'req': 'M1-01', 'node': '1.2.1', 'title': 'Application form (Annex I)', 'pdf': str(form)}])
    rec = ectd.run(w)
    placed = {x['ctd']: x for x in rec['eg_m1']['placed']}
    out = {x['ctd']: x['why'] for x in rec['eg_m1']['out']}
    assert set(placed) == {'1.1.4'} and placed['1.1.4']['req'] == 'M1-04'
    assert out['1.1.1'].startswith('M1-01: the document written') and 'cover letter' in out['1.0'] and 'no EDA Module 1 item' in out['9.9']
    leaf = next(x for x in rec['m1'] if x[6] and x[6].endswith('1.1.4 Registration licence.pdf'))
    assert leaf[0] == 'm1-2-3-4-reglic' and leaf[3] == 'Registration licence'
    assert (Path(rec['sequence']) / 'm1' / 'eg' / leaf[2]).exists()
    z = ctdzip.run(w)
    names = zipfile.ZipFile(z['zip']).namelist()
    assert any('1.1.4' in n and n.endswith('.pdf') for n in names)                 # in ctd.zip, at EDA's item 1.1.4
    from docx import Document
    out = report.run(w)                                                            # the eCTD report says it, in Arabic
    text = re.sub('[\u200b\u200e\u200f]', '', '\n'.join(p.text for p in Document(out['ectd']['docx']).paragraphs))
    assert 'وُضع 1 مستندًا منها في عناصر Module 1 المصرية' in text


def test_a_received_module_1_keeps_its_titles_its_names_and_its_leaflet_documents(done, tmp_path):
    """A real dossier, 13/12, its Module 1 received in Egypt's own layout: every title lost its first word (titles carry no
    number), a second document of one long title got a file name of 66 letters (EG allows 64), and the nine documents of EDA's
    leaflet item that are not the proposed leaflet — the leaflet approved before, the reference product's and its translation,
    the sources of its data — were left out as replaced by the product information the program writes. Now the titles are
    whole, the names within 64 letters, and Claude places each such document at its own EG node (set_m1_leaf node): the case
    file lists what stayed out and the nodes that hold documents, and a node that cannot hold one is refused with why.
    Made-up documents."""
    import shutil
    from dossier_engine.combined import ectd
    from dossier_engine.combined.decide.brain import ToolError
    from dossier_engine.combined.decide.case import Case
    from dossier_engine.combined.decide.store import Store
    from dossier_engine.combined.decide.tasks import first_message, handlers
    w0, _, _ = done
    w = Work(tmp_path / 'work')
    shutil.copytree(w0.root, w.root, dirs_exist_ok=True)
    plan = w.load('plan.json')
    folder = w.ctd / (w.decisions().get('ctd_folder') or 'CTD')
    src = next(d for d in plan['docs'] if d['path'].startswith('Module 1 - EU layout') and d['ctd'] == '1.3.2')   # a page with content
    eg = 'Module 1 - EG layout as received'
    long = 'Written confirmation of the registration licence for the product made at the second site'
    made = (('1.1.4', 'Registration licence of the product', 'a'), ('1.1.4', long, 'b'), ('1.1.4', long, 'c'),
            ('1.1.9', 'Last approved SmPC - English (29-05-2022)', ''), ('1.1.9', 'Reference SmPC - English translation', ''),
            ('1.1.9', 'Proposed SmPC - English', ''))
    paths = []
    for code, title, mark in made:
        path = f'{eg}/{code} {title}{" " + mark if mark else ""}.pdf'
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(folder / src['path'], folder / path)
        plan['docs'].append({**src, 'path': path, 'ctd': code, 'title': title})          # as Claude titles them: no number
        paths.append(path)
    w.save('plan.json', plan)
    assert (w.load('fixed.json', {}) or {}).get('pi')                             # the program wrote the product information
    rec = ectd.run(w)
    leaves = {q: x for x in rec['m1'] for q in paths if x[6] and str(x[6]).endswith(q)}      # by the source it is made from
    out = {x['path']: x['why'] for x in rec['eg_m1']['out']}
    assert leaves[paths[0]][3] == 'Registration licence of the product'           # the first word is kept
    assert leaves[paths[1]][3] == leaves[paths[2]][3] == long
    names = [Path(leaves[p][2]).name for p in paths[:3]]
    assert len(set(names)) == 3 and all(len(n) <= 64 for n in names)              # two of one long title: two names within 64
    assert all(out[p] == 'the product information the program writes takes its place' for p in paths[3:])
    assert next(r for r in w.load('validation.json') if r['rule'] == 'EG-PF-15.4')['ok']
    brief = first_message('sequence', w, Case(w))                                # Claude reads what stayed out, and where to put it
    assert f'{paths[3]} | 1.1.9 | the product information the program writes takes its place' in brief
    assert '\n1.2.5.1 The Reference Product Documents\n' in brief and '\n1.3.5 Product Information already approved' in brief
    assert '\n1.3.1 ' not in brief.split('EG MODULE 1 NODES')[1] and '\n1.0 ' not in brief.split('EG MODULE 1 NODES')[1]
    s = handlers('sequence', Store(w, None))['set_m1_leaf']
    for node, said in (('1.3.1', 'product information the program writes'), ('1.0', 'cover letter'),
                       ('1.2.5', 'holds sections, not documents: one of 1.2.5.1, 1.2.5.2'), ('9.9', 'not a node')):
        with pytest.raises(ToolError, match=re.escape(said)):
            s({'doc': paths[3], 'node': node})
    with pytest.raises(ToolError, match="Egypt's own layout"):
        s({'doc': MOCK, 'node': '1.3.5'})                                        # a Module 1 received in the EU layout: not here
    with pytest.raises(ToolError, match='not both'):
        s({'doc': paths[3], 'node': '1.3.5', 'skip': True})
    assert s({'doc': paths[3], 'skip': True}) == 'Recorded.'                     # left out first, then placed: the place wins
    assert s({'doc': paths[3], 'node': '1.3.5'}) == 'Recorded.'
    assert s({'doc': paths[4], 'node': '1.2.5.1', 'title': 'Reference SmPC (English translation)'}) == 'Recorded.'
    rec = ectd.run(w)
    leaves = {q: x for x in rec['m1'] for q in paths if x[6] and str(x[6]).endswith(q)}      # by the source it is made from
    out = {x['path']: x['why'] for x in rec['eg_m1']['out']}
    assert leaves[paths[3]][0] == 'm1-3-5-approved' and leaves[paths[3]][2].startswith('13-pi/135-approved/')
    assert leaves[paths[3]][3] == 'Last approved SmPC - English (29-05-2022)'
    assert leaves[paths[4]][0] == 'm1-2-5-1-refproddoc' and leaves[paths[4]][3] == 'Reference SmPC (English translation)'
    assert leaves[paths[4]][2].startswith('12-form/125-refprod/1251-refproddoc/')
    assert out[paths[5]] == 'the product information the program writes takes its place'      # the proposed one: replaced
    placed = {x['path']: x for x in rec['eg_m1']['placed']}
    assert placed[paths[3]]['node'] == '1.3.5' and placed[paths[3]]['by'] == 'decision'
    for p in paths[3:5]:
        assert (Path(rec['sequence']) / 'm1' / 'eg' / leaves[p][2]).exists()
    assert all(r['ok'] for r in w.load('validation.json') if r['rule'] in ('EG-PF-9.4', 'EG-PF-15.4', 'EG-PF-15.6', 'EG-PF-15.8'))


def test_a_scanned_document_nothing_was_read_on_is_content_not_a_heading():
    """A real dossier, 14/12, its Module 1 received in Egypt's own layout: a scanned tax card and a stamp-duty receipt, pages
    with no text the reading or the OCR could take, were left out of the sequence as «a heading or a statement only». A
    picture is content, even when the OCR read its heading only; a typed page holding only its heading, a «not applicable»
    and a «----» are still left out, a scanned «not applicable» too. Made-up pages."""
    from dossier_engine.combined import ectd
    b = ectd.Builder.__new__(ectd.Builder)
    typed = {1: '1.1.3 Stamp duty receipt of the made-up product', 3: 'Not applicable to the made-up product.', 5: '----------'}
    b.text = [typed.get(p, '') for p in range(1, 7)]
    b.ocr = [typed.get(p, {4: 'Not applicable', 6: '1.1.3 Stamp duty receipt'}.get(p, '')) for p in range(1, 7)]
    b.header = set()
    assert b.statement_only({'pages': [2]}) is None                               # a scanned receipt, nothing read on it
    assert b.statement_only({'pages': [1, 2]}) is None                            # its typed heading before it
    assert b.heading_only(2) is False and b.heading_only(1) is True
    assert b.statement_only({'pages': [1]}) == 'a heading only'
    assert b.statement_only({'pages': [6]}) is None                               # a scan whose words read are its heading only
    assert b.statement_only({'pages': [3]}) == b.statement_only({'pages': [4]}) == '«Not applicable» only'
    assert b.statement_only({'pages': [5]}) == 'empty («----»)'


def test_without_a_key_the_program_goes_on(tmp_path, monkeypatch):
    monkeypatch.delenv('ANTHROPIC_API_KEY', raising=False)
    w = Work(tmp_path / 'w')
    rec = decide.run(w)
    assert rec['skipped'] == 'no key' and w.load('decide.json')['skipped'] == 'no key'


def test_a_persons_decisions_are_left_as_they_are(tmp_path):
    w = Work(tmp_path / 'w')
    (w.root / 'dossier.json').write_text(json.dumps({'plan': [{'pages': '1', 'drop': 'cover'}]}), encoding='utf-8')
    assert decide.run(w, client=ScriptedClient({}))['skipped'] == 'decisions made by a person'


def test_an_answer_changes_what_was_recorded(tmp_path):
    """The owner's answer can differ from the value recorded first (13/12: a pack the program had left out, which he registers):
    the value, the change of the product information and the finding's action recorded again take the earlier ones' place —
    one row an item, never the old row beside the new one — and a change whose new text is the company's own is taken back."""
    from dossier_engine.combined.decide.brain import ToolError
    from dossier_engine.combined.decide.store import Store
    from dossier_engine.combined.decide.tasks import handlers
    w = Work(tmp_path / 'w')
    (w.root / 'decide.json').write_text('{}', encoding='utf-8')
    review, pi = handlers('review', Store(w, None)), None
    ask = {'item': 'عبوة 20 قرصًا', 'value': 'غير مطلوب تسجيلها', 'why': 'ليست في 3.2.P.7.',
           'options': [{'value': 'غير مطلوب تسجيلها', 'where': '3.2.P.7 ص 40'}, {'value': 'مطلوب تسجيلها', 'where': 'النشرة ص 52'}]}
    assert review['add_to_confirm'](ask) == 'Recorded.'
    assert review['add_to_confirm']({'item': 'المتقدم', 'value': 'Example Pharma Ltd.', 'why': 'كما في SmPC.'}) == 'Recorded.'
    assert review['add_to_confirm'](ask) == 'Already recorded.'
    said = review['add_to_confirm']({**ask, 'value': 'مطلوب تسجيلها', 'why': 'قرّر صاحب الملف تسجيلها.'})
    assert 'takes the place' in said
    rep = w.decisions()['report']
    assert rep['to_confirm'] == [['عبوة 20 قرصًا', 'مطلوب تسجيلها', 'قرّر صاحب الملف تسجيلها.'], ['المتقدم', 'Example Pharma Ltd.', 'كما في SmPC.']]
    assert [o['value'] for o in rep['choices']['عبوة 20 قرصًا']] == ['غير مطلوب تسجيلها', 'مطلوب تسجيلها']      # his choices stay

    find = {'severity': 'major', 'text': 'تذكر النشرة عبوة 20 قرصًا ولا تذكرها 3.2.P.7.', 'where': 'ص 40، ص 52',
            'action': 'تحدد الشركة العبوات المطلوب تسجيلها.'}
    assert review['add_finding'](find) == 'Recorded.'
    assert review['add_finding']({**find, 'text': 'لا بيانات ثبات معجّل.', 'where': 'ص 60', 'action': 'تُقدَّم.'}) == 'Recorded.'
    assert review['add_finding'](find) == 'Already recorded.'
    assert 'stands with' in review['add_finding']({**find, 'action': 'تقدّم الشركة بيانات العبوة في 3.2.P.7.'})
    fs = w.decisions()['findings']
    assert [(f['order'], f['action']) for f in fs] == [(20, 'تقدّم الشركة بيانات العبوة في 3.2.P.7.'), (30, 'تُقدَّم.')]      # in its place
    assert fs[0]['text'] == find['text'] and fs[0]['where'] == 'ص 40، ص 52' and fs[0]['rule'] == 'reviewer'

    pi = handlers('pi', Store(w, None))
    cut = {'where': 'Package leaflet – Presentation', 'old': '10 tablets; 20 tablets', 'new': '10 tablets', 'source': '3.2.P.7 (p 40)'}
    unit = {'where': 'SmPC 2', 'old': '1.25 mcg', 'new': '1.25 mg', 'source': '3.2.P.1 (p 14)'}
    assert pi['add_pi_change'](cut) == 'Recorded.' and pi['add_pi_change'](unit) == 'Recorded.'
    assert pi['add_pi_change'](cut) == 'Already recorded.'
    assert 'takes the place' in pi['add_pi_change']({**unit, 'new': '1.25 mg per dose'})                # the same text, written otherwise
    assert 'taken back' in pi['add_pi_change']({**cut, 'new': cut['old'], 'source': 'قرار صاحب الملف.'})  # the company's text stands
    assert w.decisions()['report']['pi_changes'] == [['SmPC 2', '1.25 mcg', '1.25 mg per dose', '3.2.P.1 (p 14)']]
    with pytest.raises(ToolError, match='nothing to take back'):
        pi['add_pi_change']({**cut, 'new': cut['old']})                                               # no change of it recorded
