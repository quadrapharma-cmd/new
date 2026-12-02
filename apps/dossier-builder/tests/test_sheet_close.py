"""Items closed from the papers read and the documents written from them (his words of 2/12: «زود النتايج اللي تقفل بيها نقاط و تعمل
منها مستندات»): each item's state by a rule that names its paper and pages — the right kind, party, substance and maker, valid on the day —
and the documents the program writes through the engine's generators, with what is missing left as a line to fill. A made-up product,
made-up companies and made-up papers only."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'sheet'))

import close as CL  # noqa: E402
import docs as DC  # noqa: E402
import facts as F  # noqa: E402
import requirements as RQ  # noqa: E402
import round as RO  # noqa: E402
from test_sheet_path import TODAY, licence, papers, sheet, variation  # noqa: E402

COMP = {'pages': '2', 'type': 'composition', 'title': 'بيان التركيب', 'issuer': 'company', 'signed': True,
        'facts': {'label': 'current', 'composition_total': '20.0 g', 'components': [
            {'name': 'Sodium picosulfate', 'qty': 10, 'unit': 'mg', 'function': 'active', 'standard': 'BP 2020'},
            {'name': 'Light magnesium oxide', 'qty': 3, 'unit': 'g', 'function': 'active', 'standard': 'BP 2020'},
            {'name': 'Sucrose', 'qty': 16.89, 'unit': 'g', 'function': 'sweetener', 'standard': 'BP 2020'},
            {'name': 'Orange flavour', 'qty': 0.1, 'unit': 'g', 'function': 'flavour', 'standard': 'In-House'}]}}


def coa(pages, substance, maker, mfg, exp, standard='BP 2020'):
    return {'pages': pages, 'type': 'api_coa', 'title': 'شهادة تحليل', 'issuer': 'maker', 'date': mfg, 'signed': True,
            'facts': {'substance': substance, 'maker': maker, 'batch': f'B-{pages}', 'mfg': mfg, 'exp': exp, 'standard': standard}}


def made_up(*more):
    sites = {'pages': '3', 'type': 'letter', 'title': 'خطاب', 'issuer': 'authority', 'date': '2021-01-01',
             'facts': {'sites': [{'maker': 'Alpha Fine Chem Pvt. Ltd.', 'site': 'Plot 1, Made-up Industrial Area'}]}}
    fee = {'pages': '4', 'type': 'fee_receipt', 'title': 'إيصال', 'issuer': 'authority', 'facts': {'no': '777', 'for': 'site_transfer'}}
    return papers(COMP, sites, fee, coa('5', 'Sodium picosulfate', 'ALPHA FINE CHEM', '2026-03', '2029-02'),
                  coa('6', 'Light magnesium oxide', 'Beta Minerals Co., Ltd.', '2021-01', '2024-01'),
                  variation('7', '2023-02-10', 'preliminary', kind='source_added', substance='Sodium picosulfate', maker='Omega Synth Pvt. Ltd.'),
                  *more)


def the_list(rd):
    S = F.state(rd, today=TODAY)
    filled, _ = F.fill(sheet(), S)
    filled['substances'] = F.rows(S, pending=True)            # a sheet that lists the pending maker too, as a sheet may
    return RQ.make_list(filled, at=TODAY + 'T00:00:00Z')


def by_slot(lst, findings):
    return {i['slot']: findings.get(i['key']) for i in lst['items']}


def test_compendial_standards_are_read_with_their_edition():
    assert CL.compendial('BP2022') and CL.compendial('USP 42 / BP 2019') and CL.compendial('Ph. Eur. 11')
    assert not CL.compendial('In-House') and not CL.compendial('step-by-step') and not CL.compendial('')


def test_items_are_closed_by_their_rules_with_the_paper_and_pages():
    rd = made_up()
    lst = the_list(rd)
    r = CL.close(rd, lst, today=TODAY)
    s = by_slot(lst, r['status'])
    assert s['M1-04']['state'] == 'ready' and s['M1-04']['sources'] == [{'name': 'made-up papers.pdf', 'pages': '1'}]
    assert s['M1-03']['state'] == 'not_ready' and '777' in s['M1-03']['why'] and 'نقل التصنيع' in s['M1-03']['why']
    assert s['M1-07']['state'] == 'partial' and 'Omega Synth' in s['M1-07']['why']
    assert s['M1-35@Sodium picosulfate|Alpha Fine Chem Pvt. Ltd.']['state'] == 'ready'
    lmo = s['M1-35@Light magnesium oxide|Beta Minerals Co., Ltd.']
    assert lmo['state'] == 'partial' and 'انتهت صلاحية' in lmo['why'] and lmo['sources'][0]['pages'] == '6'
    assert s['M1-35@Sodium picosulfate|Omega Synth Pvt. Ltd.']['state'] == 'not_ready'
    assert s['S-01@Sodium picosulfate|Alpha Fine Chem Pvt. Ltd.']['state'] == 'ready'
    assert s['S-04@Sodium picosulfate|Alpha Fine Chem Pvt. Ltd.']['state'] == 'ready'
    assert s['S-04@Light magnesium oxide|Beta Minerals Co., Ltd.']['state'] == 'partial'          # no site read
    assert s['S-04@Sodium picosulfate|Omega Synth Pvt. Ltd.']['state'] == 'partial' and 'مبدئية' in s['S-04@Sodium picosulfate|Omega Synth Pvt. Ltd.']['why']
    assert 'DMF' in s['S-05@Sodium picosulfate|Alpha Fine Chem Pvt. Ltd.']['why']
    assert 'TSE/BSE' in s['S-05@Light magnesium oxide|Beta Minerals Co., Ltd.']['why']
    assert s['M1-31']['state'] == 'ready' and 'الوزن الكلي 20.0 g' in s['M1-31']['why']
    assert s['P-08']['state'] == 'partial' and 'Orange flavour' in s['P-08']['why']
    assert s['M5-04']['state'] == 'ready' and 'GL.CAPP.024' in s['M5-04']['why']
    exempt = [i['key'] for i in lst['items'] if i['word'] in ('exempt', 'optional')]
    assert exempt and not any(k in r['status'] for k in exempt)
    assert all(v['state'] in RO.STATES for v in r['status'].values())


def test_a_recent_certificate_is_asked_for_an_old_batch():
    rd = made_up(coa('8', 'Sodium picosulfate', 'Omega Synth Pvt. Ltd.', '2022-01', '2027-01'))
    lst = the_list(rd)
    s = by_slot(lst, CL.close(rd, lst, today=TODAY)['status'])
    assert 'أكثر من سنتين' in s['M1-35@Sodium picosulfate|Omega Synth Pvt. Ltd.']['why']


def test_the_findings_go_into_the_list_by_the_round(tmp_path):
    rd = made_up()
    lst = the_list(rd)
    for name, x in (('r.json', rd), ('l.json', lst)):
        (tmp_path / name).write_text(json.dumps(x, ensure_ascii=False), encoding='utf-8')
    assert CL.main([str(tmp_path / 'r.json'), str(tmp_path / 'l.json'), str(tmp_path / 'f.json'), '--today', TODAY]) == 0
    fnd = json.loads((tmp_path / 'f.json').read_text(encoding='utf-8'))
    out = RO.apply(lst, fnd, at=TODAY + 'T00:00:00Z')
    assert len(out['status']) == len(fnd['status']) > 40 and out['reads'][-1]['found'] > 10


def text_of(path):
    from docx import Document
    d = Document(path)
    return '\n'.join([p.text for p in d.paragraphs] + [' | '.join(c.text for c in r.cells) for t in d.tables for r in t.rows])


def test_the_composition_certificate_and_the_waiver_are_written_with_the_lines_to_fill(tmp_path):
    rd = made_up()
    lst = the_list(rd)
    done = DC.write(rd, lst, tmp_path, today=TODAY)
    keys = {i['req']: i['key'] for i in lst['items']}
    cert, waiver = done[keys['M1-31']], done[keys['M5-04']]
    assert cert['state'] == waiver['state'] == 'written'
    t = text_of(cert['files'][0])
    assert 'Total unit weight: 20000 mg' in t and 'Orange flavour | flavour | 100' in t and DC.BLANK in t
    assert 'اسم المفوَّض بالتوقيع' in cert['why'] and 'لا يساوي' not in cert['why']
    w = text_of(waiver['files'][0])
    assert 'GL.CAPP.024, §2.2' in w and 'Reference product: ' + DC.BLANK in w and 'Sodium picosulfate 10 mg' in w
    company = {'name_en': 'Testa Pharma', 'signer': {'name_en': 'A. Example', 'title_en': 'Managing Director'}}
    done2 = DC.write(rd, lst, tmp_path / 'signed', company=company, today=TODAY)
    t2 = text_of(done2[keys['M1-31']]['files'][0])
    assert 'Name: A. Example' in t2 and 'Title: Managing Director' in t2 and 'تُكمل' not in done2[keys['M1-31']]['why']


def test_a_pending_change_of_composition_gets_both_certificates_named(tmp_path):
    change = variation('9', '2024-01-01', 'preliminary', kind='composition_change', total='19.0 g', composition=[
        {'name': 'Sodium picosulfate', 'qty': 10, 'unit': 'mg', 'function': 'active', 'standard': 'BP 2020'},
        {'name': 'Light magnesium oxide', 'qty': 3, 'unit': 'g', 'function': 'active', 'standard': 'BP 2020'},
        {'name': 'Sucrose', 'qty': 15.99, 'unit': 'g', 'function': 'sweetener', 'standard': 'BP 2020'}])
    rd = made_up(change)
    lst = the_list(rd)
    keys = {i['req']: i['key'] for i in lst['items']}
    cert = DC.write(rd, lst, tmp_path, today=TODAY)[keys['M1-31']]
    assert [Path(f).name for f in cert['files']] == ['composition-certificate-approved.docx', 'composition-certificate-new.docx']
    assert 'Total unit weight: 19000 mg' in text_of(cert['files'][1]) and 'وعلى الجديد' in cert['why']


def test_a_total_that_does_not_add_up_is_said(tmp_path):
    bad = json.loads(json.dumps(COMP))
    bad['facts']['components'][2]['qty'] = 15.0
    rd = papers(bad)
    lst = the_list(rd)
    keys = {i['req']: i['key'] for i in lst['items']}
    cert = DC.write(rd, lst, tmp_path, today=TODAY)
    assert 'لا يساوي' in cert[keys['M1-31']]['why'] and '18110' in cert[keys['M1-31']]['why']


def test_a_dosage_form_that_is_not_a_solution_gets_no_waiver(tmp_path):
    rd = {'files': [{'name': 'x.pdf', 'pages': 2, 'docs': [licence(dosage_form='Film-coated tablets'), COMP]}]}
    S = F.state(rd, today=TODAY)
    filled, _ = F.fill(sheet(dosage_form=''), S)
    lst = RQ.make_list(filled, at=TODAY + 'T00:00:00Z')
    done = DC.write(rd, lst, tmp_path, today=TODAY)
    assert not any('be-waiver' in f for v in done.values() for f in v['files'])


def test_every_document_written_has_its_pdf(tmp_path):
    import topdf
    if not topdf.office():
        import pytest
        pytest.skip('LibreOffice is not installed here')
    from pypdf import PdfReader
    rd = made_up()
    lst = the_list(rd)
    done = DC.write(rd, lst, tmp_path, today=TODAY)
    for v in done.values():
        assert len(v['pdfs']) == len(v['files']) and 'pdf_error' not in v
        for f in v['pdfs']:
            assert Path(f).suffix == '.pdf' and len(PdfReader(f).pages) >= 1
    cert = next(v for v in done.values() if 'composition' in v['files'][0])
    assert 'Composition certificate' in PdfReader(cert['pdfs'][0]).pages[0].extract_text()


def test_the_nineteen_kinds_left_have_their_rules(tmp_path):
    rd = made_up()
    lst = the_list(rd)
    company = {'name_en': 'Testa Pharma', 'signer': {'name_en': 'A. Example', 'title_en': 'Managing Director'}}
    with_co, without = CL.close(rd, lst, today=TODAY, company=company), CL.close(rd, lst, today=TODAY)
    s, s0 = by_slot(lst, with_co['status']), by_slot(lst, without['status'])
    need = [i for i in lst['items'] if i['word'] not in ('exempt', 'optional')]
    assert not [i['slot'] for i in need if i['key'] not in with_co['status']]                 # every item has its state now
    assert s['M1-01']['state'] == 'ready' and s0['M1-01']['state'] == 'partial' and 'ورقة الشركة' in s0['M1-01']['why']
    assert s['M1-25']['state'] == 'ready' and s0['M1-25']['state'] == 'not_ready'
    assert s['M1-32']['state'] == 'partial' and 'وزناهما الجزيئيان' in s['M1-32']['why']
    assert s['M1-43']['state'] == 'partial' and 'رقم التتبع' in s['M1-43']['why']
    sps, lmo = 'Sodium picosulfate|Alpha Fine Chem Pvt. Ltd.', 'Light magnesium oxide|Beta Minerals Co., Ltd.'
    assert s[f'S-06@{sps}']['state'] == 'partial' and 'DMF' in s[f'S-06@{sps}']['why']        # typical: the maker's file is needed
    assert s[f'S-07@{lmo}']['state'] == 'ready'                                                 # atypical: from its pharmacopoeia
    assert s[f'S-11@{sps}']['state'] == 'ready' and s[f'S-13@{sps}']['state'] == 'not_ready'
    assert s[f'S-14@{sps}']['state'] == 'partial' and 'الصلاحية' in s[f'S-14@{sps}']['why']
    assert s['P-02']['state'] == 'not_ready' and s['M5-01']['state'] == 'ready'
    assert s['P-13']['state'] == 'not_ready' and s['A-01']['state'] == 'not_ready'            # no specification read yet
    rd2 = made_up({'pages': '8', 'type': 'dmf', 'title': 'DMF', 'issuer': 'maker', 'date': '2025-01-01',
                   'facts': {'substance': 'Sodium picosulfate', 'maker': 'Alpha Fine Chem Pvt. Ltd.'}},
                  {'pages': '9', 'type': 'product_spec', 'title': 'Spec', 'issuer': 'company', 'date': '2025-02-01', 'signed': True, 'facts': {}},
                  {'pages': '10', 'type': 'stability_decision', 'title': 'قرار الثبات', 'issuer': 'authority', 'date': '2025-02-01', 'stage': 'final',
                   'facts': {}})
    s2 = by_slot(lst, CL.close(rd2, lst, today=TODAY, company=company)['status'])
    assert s2[f'S-06@{sps}']['state'] == s2[f'S-09@{sps}']['state'] == s2[f'S-05@{sps}']['state'] == 'ready'
    assert s2['P-13']['state'] == 'ready' and 'معتمدة من الهيئة' in s2['P-13']['why']


def test_the_engine_generators_write_what_the_papers_allow_and_say_the_lines_to_fill(tmp_path):
    rd = made_up()
    lst = the_list(rd)
    keys = {i['req']: i['key'] for i in lst['items']}
    company = {'name_en': 'Testa Pharma', 'signer': {'name_en': 'A. Example', 'title_en': 'Managing Director'}, 'phone': '+20 000', 'email': 'x@example.com'}
    done = DC.write(rd, lst, tmp_path, company=company, today=TODAY)
    form = done[keys['M1-01']]
    t1 = text_of(form['files'][0])
    assert 'Annex I' in t1 and 'Fictorin' in t1 and 'Gamma Contract Manufacturing' in t1 and 'Testa Pharma' in t1
    assert 'portal_username' in form['blanks'] and 'trade_name' not in form['blanks'] and 'تُملأ فيه الخانات' in form['why']
    assert 'Omega Synth' in t1                                          # its preliminary approval, in the variations table
    cover, track = done[keys['M1-43']], done[keys['M1-44']]
    assert 'sequence 0000' in text_of(cover['files'][0]) and cover['blanks'] == ['tracking']
    assert 'Tracking table' in text_of(track['files'][0])
    stab = done[keys['P-16']]
    assert stab['keep_state'] and 'zone IVa' in text_of(stab['files'][0]) and 'Fictorin' in text_of(stab['files'][0])
    assert keys['M1-32'] not in done                                   # no salt data read: nothing written, the rule says what is needed
    salted = json.loads(json.dumps(rd))
    comp = next(d for f in salted['files'] for d in f['docs'] if d['type'] == 'composition')['facts']['components']
    comp[0].update(salt_of='Picosulfuric acid', mw=481.4, mw_base=437.4, claim_as='salt')
    comp[1].update(salt_of='Magnesium oxide', mw=40.3, mw_base=40.3, claim_as='base')
    salt = DC.write(salted, lst, tmp_path / 's', company=company, today=TODAY)[keys['M1-32']]
    t2 = text_of(salt['files'][0])
    assert 'Equivalence (salt) calculation' in t2 and '481.4 / 437.4' in t2


def test_a_document_written_beside_an_items_papers_keeps_the_items_state(tmp_path):
    import run as RUN
    from test_sheet_run import product
    folder = product(tmp_path)
    RUN.run(folder, TODAY)
    lst = json.loads((folder / 'out' / 'list.json').read_text(encoding='utf-8'))
    p16 = next(i['key'] for i in lst['items'] if i['req'] == 'P-16')
    st = lst['status'][p16]
    assert st['state'] != 'written' and 'تعهد الثبات' in st['why']


def test_an_item_he_exempted_takes_the_justification_of_his_own_reason(tmp_path):
    import run as RUN
    from test_sheet_run import product
    folder = product(tmp_path)
    RUN.run(folder, TODAY)
    lst = json.loads((folder / 'out' / 'list.json').read_text(encoding='utf-8'))
    att = next(i for i in lst['items'] if i['req'] == 'M1-02')                        # the letter of attorney, required here
    ins = next(i for i in lst['items'] if i['req'] == 'M1-12')
    (folder / 'inputs.json').write_text(json.dumps({'choices': {
        att['key']: {'choice': 'exempt', 'reason': 'The licence holder files the dossier itself; no representative acts for it.'},
        ins['key']: {'choice': 'exempt'}}}), encoding='utf-8')
    RUN.run(folder, TODAY)
    after = json.loads((folder / 'out' / 'list.json').read_text(encoding='utf-8'))
    st = after['status'][att['key']]
    assert st['state'] == 'written' and 'بعلتك' in st['why']
    f = json.loads((folder / 'out' / 'findings.json').read_text(encoding='utf-8'))['status'][att['key']]['files'][0]
    assert 'no representative acts for it' in text_of(f) and '1.1.2' in text_of(f)
    assert after['status'][ins['key']]['state'] == 'partial' and 'علة الإعفاء' in after['status'][ins['key']]['why']
    pl = json.loads((folder / 'out' / 'placement.json').read_text(encoding='utf-8'))
    assert any(p['key'] == att['key'] for p in pl['placed'])                           # it takes the item's place in the dossier


def test_specification_and_batch_tables_come_from_the_tests_read(tmp_path):
    spec = {'pages': '8', 'type': 'product_spec', 'title': 'Spec', 'issuer': 'company', 'date': '2025-02-01', 'signed': True, 'facts': {'tests': [
        {'test': 'Assay of sodium picosulfate', 'limit': '90.0–110.0 %', 'method': 'HPLC (in-house)'},
        {'test': 'Water (KF)', 'limit': 'NMT 5.0 %', 'method': 'Ph. Eur. 2.5.12'}]}}
    coa = {'pages': '9', 'type': 'product_coa', 'title': 'CoA', 'issuer': 'lab', 'date': '2025-03-01', 'signed': True,
           'facts': {'batch': 'F001', 'mfg': '2025-02', 'results': {'Assay of sodium picosulfate': '99.1 %', 'Water (KF)': '1.2 %'}}}
    api = {'pages': '10', 'type': 'api_coa', 'title': 'API CoA', 'issuer': 'maker', 'date': '2026-03-01', 'signed': True,
           'facts': {'substance': 'Sodium picosulfate', 'maker': 'Alpha Fine Chem Pvt. Ltd.', 'batch': 'A77', 'mfg': '2026-03', 'exp': '2029-02',
                     'tests': [{'test': 'Assay (anhydrous)', 'limit': '98.5–100.5 %', 'result': '99.6 %'}]}}
    rd = made_up(spec, coa, api)
    lst = the_list(rd)
    keys = {i['slot']: i['key'] for i in lst['items']}
    done = DC.write(rd, lst, tmp_path, today=TODAY)
    p51, p54 = done[keys['P-09']], done[keys['P-11']]
    assert p51['keep_state'] and p54['keep_state']
    t1, t2 = text_of(p51['files'][0]), text_of(p54['files'][0])
    assert '3.2.P.5.1' in t1 and 'Assay of sodium picosulfate | 90.0–110.0 % | HPLC (in-house)' in t1
    assert '3.2.P.5.4' in t2 and 'F001' in t2 and 'Water (KF) | NMT 5.0 % | 1.2 %' in t2
    s41 = done[keys['S-08@Sodium picosulfate|Alpha Fine Chem Pvt. Ltd.']]
    s44 = done[keys['S-10@Sodium picosulfate|Alpha Fine Chem Pvt. Ltd.']]
    assert 'Assay (anhydrous) | 98.5–100.5 %' in text_of(s41['files'][0]) and 'A77' in text_of(s44['files'][0]) and '99.6 %' in text_of(s44['files'][0])
    assert keys['S-08@Light magnesium oxide|Beta Minerals Co., Ltd.'] not in done                 # no tests read for it: nothing invented


def test_two_specifications_and_two_methods_that_should_agree_are_compared():
    import compare as CMP
    a = {'pages': '8', 'type': 'product_spec', 'title': 'Spec A', 'date': '2023-06-14', 'facts': {'tests': [
        {'test': 'Mass uniformity', 'limit': '20.0 gm ± 5 %'}, {'test': 'Water (KF)', 'limit': 'NMT 5.0 %'}, {'test': 'pH', 'limit': '3.5–6.5'},
        {'test': 'Assay of sodium picosulphate', 'limit': '90–110 %'}]}}
    b = {'pages': '9', 'type': 'product_spec', 'title': 'Spec B', 'date': '2025-11-20', 'signed': True, 'facts': {'tests': [
        {'test': 'Uniformity of mass', 'limit': '20.0 g ±7.5 %'}, {'test': 'Water', 'limit': 'not more than 7.5%'},
        {'test': 'Assay — sodium picosulfate (HPLC)', 'limit': '90-110%'}]}}
    m1 = {'pages': '10', 'type': 'method', 'title': 'Method 1', 'facts': {'params': {'Sodium picosulfate': {
        'technique': 'HPLC', 'column': 'C18 100 × 4.6 mm, 5 µm', 'flow': '1.5 ml/min', 'wavelength': '263 nm'}}}}
    m2 = {'pages': '11', 'type': 'method', 'title': 'Method 2', 'facts': {'params': {'sodium picosulphate': {
        'technique': 'HPLC', 'column': 'C18 150 × 4.6 mm, 4 µm', 'flow': '1.2 ml/min', 'wavelength': '263 nm'}}}}
    rd = made_up(a, b, m1, m2)
    found = CMP.compare(rd)
    specs = [x['ar'] for x in found if x['what'] == 'spec']
    assert len(specs) == 3                                                    # mass, water, and pH in one only — not the assay
    assert any('Mass uniformity' in s and '±7.5' in s for s in specs) and any('«pH» في «Spec A»' in s for s in specs)
    meth = [x['ar'] for x in found if x['what'] == 'method']
    assert len(meth) == 1 and 'العمود' in meth[0] and 'معدل التدفق' in meth[0] and 'الطول الموجي' not in meth[0]
    lst = the_list(rd)
    s = by_slot(lst, CL.close(rd, lst, today=TODAY)['status'])
    assert s['P-09']['state'] == 'partial' and 'تختلف المواصفات المقروءة في 3' in s['P-09']['why']
    assert 'معدل التدفق' in s['P-10']['why']
