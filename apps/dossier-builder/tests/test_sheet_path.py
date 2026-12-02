"""From the papers read to the requirements path (his words of 2/12: «حط نقطة مهمة في دا تقييم الملف بعد قرايته لبيان موقفه من مسار
المتطلبات يعني ايه اللي محتاج dmf و ايه الي مش محتاج التكافؤ الحيوي»): the reading register that refuses a skipped page, the state the
approvals make in the order of their dates, and the path — DMF or the shortened path per substance, equivalence, and what waits on an
approval not yet read — decided by the program's own rules. A made-up product, made-up companies and made-up papers only."""
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'sheet'))

import facts as F  # noqa: E402
import path as P  # noqa: E402
import readings as RD  # noqa: E402

TODAY = '2026-12-02'
MAKER = 'Gamma Contract Manufacturing Co.'
OTHER = 'Delta Pharma Industries'


def licence(**over):
    x = {'name': 'Fictorin', 'dosage_form': 'Powder for oral solution', 'reg_no': '11111/2020', 'valid_to': '2030-05-01', 'licence': 'toll',
         'holder': 'Testa Pharma', 'manufacturer': MAKER, 'total': '20.0 g',
         'composition': [{'name': 'Sodium picosulfate', 'qty': 10, 'unit': 'mg', 'function': 'active'},
                         {'name': 'Light magnesium oxide', 'qty': 3, 'unit': 'g', 'function': 'active'}],
         'sources': [{'substance': 'Sodium picosulfate', 'maker': 'Alpha Fine Chem Pvt. Ltd.', 'country': 'India'},
                     {'substance': 'Light magnesium oxide', 'maker': 'Beta Minerals Co., Ltd.', 'country': 'China'}],
         'shelf_life_months': 24, 'price': 10, 'currency': 'جنيه'}
    x.update(over)
    return {'pages': '1', 'type': 'registration_licence', 'title': 'إخطار تسجيل نهائي', 'issuer': 'authority', 'date': '2020-05-01',
            'stage': 'final', 'facts': x}


def variation(pages, date, stage, **facts):
    return {'pages': pages, 'type': 'variation', 'title': 'موافقة', 'issuer': 'authority', 'date': date, 'stage': stage, 'facts': facts}


def papers(*docs, pages=None):
    docs = [licence()] + list(docs)
    n = pages or max(max(RD.pages_of(d['pages'])) for d in docs)
    return {'files': [{'name': 'made-up papers.pdf', 'pages': n, 'how': 'pictures', 'docs': docs}]}


def sheet(**over):
    s = {'id': 's-made-up', 'country': 'EG', 'product_class': 'human', 'submission': 'renewal', 'name': 'Fictorin',
         'dosage_form': 'Powder for oral solution', 'registration': 'toll', 'holder': 'Testa Pharma'}
    s.update(over)
    return s


# the register ----------------------------------------------------------------------------------------------------------------------

def test_pages_are_read_as_ranges_and_a_bad_range_is_refused():
    assert RD.pages_of('1-3, 5') == {1, 2, 3, 5}
    assert RD.pages_of('2–4') == {2, 3, 4}
    assert RD.pages_of(None) == set()
    with pytest.raises(ValueError):
        RD.pages_of('4-2')
    with pytest.raises(ValueError):
        RD.pages_of('p1')


def test_a_file_with_a_page_no_document_accounts_for_is_not_read(tmp_path):
    r = {'files': [{'name': 'a.pdf', 'pages': 5, 'how': 'pictures', 'docs': [{'pages': '1-3', 'type': 'other'}, {'pages': '5', 'type': 'blank'}]},
                   {'name': 'b.pdf', 'pages': None, 'how': 'text', 'pending': 'its pictures wait', 'docs': [{'part': 'A', 'type': 'other'}]}]}
    c = {x['file']: x for x in RD.coverage(r)}
    assert c['a.pdf']['missing'] == [4] and not c['a.pdf']['complete']
    assert not c['b.pdf']['complete'] and c['b.pdf']['pending']
    assert not RD.complete(r)
    r['files'][0]['docs'].append({'pages': '4', 'type': 'other'})
    del r['files'][1]
    assert RD.complete(r)
    f = tmp_path / 'r.json'
    f.write_text(json.dumps(r), encoding='utf-8')
    assert RD.main(['check', str(f)]) == 0


def test_the_register_says_what_is_wrong_with_itself():
    r = {'files': [{'name': 'a.pdf', 'pages': 2, 'docs': [{'pages': '1', 'type': 'leter'}, {'pages': '2-3', 'type': 'variation', 'facts': {'kind': 'x'}},
                                                          {'pages': '1', 'type': 'price_approval', 'date': '1/6/2023'}]}]}
    p = ' '.join(RD.problems(r))
    assert 'leter' in p and "variation's kind" in p and 'go past' in p and 'stage' in p and '1/6/2023' in p


# the state -------------------------------------------------------------------------------------------------------------------------

def test_one_company_under_two_spellings_and_two_companies_with_one_word():
    assert F.same_maker('Kappa Labs Pvt. Ltd.', 'KAPPA LABS PVT. LTD')
    assert not F.same_maker('Pharma Co. Ltd.', 'Pharmaceutical Industries Co.')        # generic words alone decide nothing
    assert F.same_maker('Gamma Contract Manufacturing Co.', 'GAMMA CONTRACT MANUFACTURING')
    assert not F.same_maker('Northfield Ensign Industry Co., Ltd.', 'Southfield Ensign Industry Co., Ltd.')
    # a city's name first is not the company: two makers of one town are two (found on his papers, 2/12), whatever the spelling
    assert not F.same_maker('Rivertown Alba Chemical Co., Ltd', 'Rivertown Albion Chemical Co., Ltd')
    assert not F.same_maker('RIVERTOWN ALBA', 'Rivertown Albion Pharmaceutical Co.')
    assert F.same_maker('Rivertown Al Ba Chemical Co. Ltd', 'Rivertown Alba Chemical Co., Ltd')            # one word written in two parts
    assert F.same_maker('Rivertown Alba', 'RIVERTOWN ALBA CHEMICAL CO., LTD.')                             # the shorter name of one maker
    assert F.same_maker('Delta Pharma', 'Delta Pharma for Pharmaceutical Industries')
    assert F.same_substance('Citric acid monohydrate', 'Citric acid anhydrous')
    assert not F.same_substance('Citric acid', 'Ascorbic acid')


def test_the_licence_sets_the_state_with_where_each_fact_was_read():
    S = F.state(papers(), today=TODAY)
    assert S['product']['licence']['value'] == 'toll' and S['product']['licence']['from']['pages'] == '1'
    assert S['manufacturer']['name'] == MAKER
    assert [s['name'] for s in S['substances']] == ['Sodium picosulfate', 'Light magnesium oxide']
    assert S['substances'][0]['strength'] == '10 mg' and S['substances'][0]['makers'][0]['state'] == 'approved'
    assert not S['pending'] and not S['questions']


def test_a_final_approval_changes_the_state_and_a_preliminary_one_waits_with_its_deadline():
    S = F.state(papers(variation('2', '2023-01-10', 'final', kind='source_added', substance='Light magnesium oxide', maker='Kappa Oxides Ltd.'),
                       variation('3', '2023-02-10', 'preliminary', kind='source_added', substance='Sodium picosulfate', maker='Omega Synth Pvt. Ltd.',
                                 final_within_months=24)), today=TODAY)
    lmo = S['substances'][1]['makers']
    assert [m['name'] for m in lmo] == ['Beta Minerals Co., Ltd.', 'Kappa Oxides Ltd.'] and lmo[1]['state'] == 'approved'
    sps = S['substances'][0]['makers']
    assert sps[1]['name'] == 'Omega Synth Pvt. Ltd.' and sps[1]['state'] == 'pending'
    p = S['pending'][0]
    assert p['id'] == 'source_added:sodium picosulfate|omega synth' and p['deadline'] == '2025-02-10' and p['overdue']
    assert 'هل صدرت الموافقة النهائية' in S['questions'][0]['ar']
    S2 = F.state(papers(variation('3', '2023-02-10', 'preliminary', kind='source_added', substance='Sodium picosulfate', maker='Omega Synth Pvt. Ltd.')),
                 {'source_added:sodium picosulfate|omega synth': 'final'}, TODAY)
    m = S2['substances'][0]['makers'][1]
    assert m['state'] == 'approved' and m['from']['his_word'] and not S2['pending']            # obtained by his word, and said so
    assert S2['applied'][0]['from']['his_word']
    S3 = F.state(papers(variation('3', '2023-02-10', 'preliminary', kind='source_added', substance='Sodium picosulfate', maker='Omega Synth Pvt. Ltd.')),
                 {'source_added:sodium picosulfate|omega synth': 'dropped'}, TODAY)
    assert len(S3['substances'][0]['makers']) == 1 and not S3['pending'] and 'عدلت الشركة' in S3['notes'][0]


def test_a_renamed_source_keeps_its_old_name_and_an_older_approval_is_in_the_licence():
    S = F.state(papers(variation('2', '2021-01-01', 'final', kind='source_renamed', substance='Light magnesium oxide',
                                 old_maker='Beta Minerals Co., Ltd.', maker='Beta New Minerals Group'),
                       variation('3', '2019-01-01', 'final', kind='source_added', substance='Light magnesium oxide', maker='Old Source Ltd.')), today=TODAY)
    m = S['substances'][1]['makers']
    assert m[0]['name'] == 'Beta New Minerals Group' and m[0]['was'] == 'Beta Minerals Co., Ltd.' and len(m) == 1
    assert any('سابقة لإخطار التسجيل' in n for n in S['notes'])


def test_a_composition_change_waits_with_its_lapse_and_what_the_later_papers_show():
    change = variation('2', '2023-06-01', 'preliminary', kind='composition_change', total='18.0 g',
                       composition=[{'name': 'Sodium picosulfate', 'qty': 10, 'unit': 'mg', 'function': 'active'},
                                    {'name': 'Light magnesium oxide', 'qty': 3.5, 'unit': 'g', 'function': 'active'}],
                       final_within_months=24, final_counts_from='first_batch', lapses_unless_produced_within_months=6)
    coa = {'pages': '3', 'type': 'product_coa', 'title': 'CoA', 'issuer': 'lab', 'date': '2024-01-05',
           'facts': {'batch': 'X001', 'mfg': '2023-09', 'composition': 'new'}}
    spec = {'pages': '4', 'type': 'product_spec', 'title': 'Spec', 'issuer': 'company', 'date': '2024-02-01', 'facts': {'total': '18.0 g'}}
    S = F.state(papers(change, coa, spec), today=TODAY)
    p = S['pending'][0]
    assert p['lapse']['ok'] and 'X001' in p['lapse']['ar'] and p['deadline'] == '2025-09'
    assert len(p['evidence']) == 2 and S['composition']['total'] == '20.0 g'
    late = F.state(papers(change), today=TODAY)['pending'][0]['lapse']
    assert not late['ok'] and 'تسقط' in late['ar']
    S2 = F.state(papers(change, coa), {p['id']: 'final'}, TODAY)
    assert S2['composition']['total'] == '18.0 g' and S2['substances'][1]['strength'] == '3.5 g'


def test_a_later_paper_of_the_authority_naming_another_manufacturer_is_a_transfer_to_ask_about():
    stab = {'pages': '2', 'type': 'stability_decision', 'title': 'قرار الثبات', 'issuer': 'authority', 'date': '2025-03-01', 'stage': 'final',
            'facts': {'manufacturer': OTHER}}
    fee = {'pages': '3', 'type': 'fee_receipt', 'title': 'إيصال', 'issuer': 'authority', 'date': None, 'facts': {'no': '123', 'for': 'site_transfer', 'to': 'DELTA PHARMA'}}
    company = {'pages': '4', 'type': 'product_spec', 'title': 'Spec', 'issuer': 'company', 'date': '2025-04-01', 'facts': {'manufacturer': 'Zeta Labs'}}
    S = F.state(papers(stab, fee, company), today=TODAY)
    assert [p['id'] for p in S['pending']] == ['site_transfer:delta'] and S['pending'][0]['stage'] == 'inferred'
    assert [e['what'] for e in S['pending'][0]['evidence']] == ['إيصال رسوم نقل التصنيع رقم 123']
    assert 'لم تُقرأ موافقة نقل التصنيع' in S['questions'][0]['ar'] and S['manufacturer']['name'] == MAKER
    S2 = F.state(papers(stab, fee), {'site_transfer:delta': 'final'}, TODAY)
    assert S2['manufacturer']['name'] == OTHER and S2['manufacturer']['was'] == MAKER and not S2['pending']


def test_the_latest_price_and_what_a_paper_prints_otherwise():
    price = {'pages': '2', 'type': 'price_approval', 'title': 'تسعير', 'issuer': 'authority', 'date': '2021-01-01', 'stage': 'final',
             'facts': {'price': 55.5, 'currency': 'جنيه', 'valid_to': '2025'}}       # a year alone: expired only once that year is over
    art = {'pages': '3', 'type': 'artwork', 'title': 'العلبة', 'issuer': 'company', 'date': '2020-04-01',
           'facts': {'says': {'price': 10, 'total': '20 g', 'manufacturer': 'GAMMA CONTRACT MANUFACTURING', 'shelf_life_months': 36}}}
    S = F.state(papers(price, art), today=TODAY)
    assert S['price']['value'] == 55.5 and S['price']['expired']
    price['facts']['valid_to'] = '2026'
    assert not F.state(papers(price), today=TODAY)['price']['expired']
    d = F.differences(S, art)
    assert len(d) == 2 and any('السعر' in x and '55.5' in x for x in d) and any('الصلاحية' in x for x in d)


def test_the_sheet_takes_the_papers_blanks_keeps_his_word_and_says_the_difference():
    S = F.state(papers(), today=TODAY)
    out, diffs = F.fill({'id': 's1', 'name': 'Fictorin', 'registration': 'local'}, S)
    assert out['registration'] == 'local' and out['manufacturers'][0]['name'] == MAKER and out['from_paper']['manufacturers']['page'] == 1
    assert [s['maker'] for s in out['substances']] == ['Alpha Fine Chem Pvt. Ltd.', 'Beta Minerals Co., Ltd.']
    assert [d['field'] for d in diffs] == ['registration'] and 'تصنيع محلي' in diffs[0]['ar'] and 'Toll' in diffs[0]['ar']
    out2, _ = F.fill({'id': 's1', 'registration': 'local'}, S, prefer='papers')
    assert out2['registration'] == 'toll'


# the path --------------------------------------------------------------------------------------------------------------------------

def test_a_typical_substance_needs_its_full_file_and_an_atypical_one_the_shortened_path():
    r = P.assess(papers(), sheet(), today=TODAY)
    a = {x['name']: x for x in r['apis']}
    assert a['Sodium picosulfate']['class'] == 'typical' and a['Sodium picosulfate']['need'] == 'full' and 'DMF' in a['Sodium picosulfate']['ar']
    lmo = a['Light magnesium oxide']
    assert lmo['class'] == 'atypical' and lmo['need'] == 'shortened' and lmo['listed_as']
    assert any(t.startswith('3.2.S.2.2') and 'TSE/BSE' in t for t in lmo['asks']) and lmo['levels'].get('O', 0) >= 3
    assert any(q['id'] == 'cep:sodium picosulfate|alpha fine' for q in r['questions'])
    assert not any(q['id'].startswith('cep:') and 'magnesium' in q['id'] for q in r['questions'])
    text = P.report(r)
    assert 'ما يلزمه ملف DMF' in text and 'التكافؤ الحيوي' in text and 'Toll' in text


def test_equivalence_follows_the_dosage_form_read():
    sol = P.assess(papers(), sheet(), today=TODAY)['equivalence']
    assert sol['basis'] == 'aqueous_solution' and 'GL.CAPP.024 §2.2' in sol['ar'] and '5.3.1.2' in sol['ar']
    tab = P.assess({'files': [{'name': 'x.pdf', 'pages': 1, 'docs': [licence(dosage_form='Film-coated tablets')]}]}, sheet(dosage_form=''), today=TODAY)
    assert tab['equivalence']['basis'] == 'study'
    cream = P.assess({'files': [{'name': 'x.pdf', 'pages': 1, 'docs': [licence(dosage_form='Cream')]}]}, sheet(dosage_form=''), today=TODAY)
    assert cream['equivalence']['basis'] == 'local'


def test_an_approval_not_yet_read_is_a_branch_with_the_items_it_brings():
    r = P.assess(papers(variation('2', '2023-02-10', 'preliminary', kind='source_added', substance='Sodium picosulfate', maker='Omega Synth Pvt. Ltd.')),
                 sheet(), today=TODAY)
    b = r['branches'][0]
    assert b['id'] == 'source_added:sodium picosulfate|omega synth'
    assert any(s.startswith('S-05@Sodium picosulfate|Omega') for s in b['added']) and not b['gone']
    assert 'يُضاف 18 بندًا' in b['if_final']
    sps = next(a for a in r['apis'] if a['name'] == 'Sodium picosulfate')
    assert [m['state'] for m in sps['makers']] == ['approved', 'pending']
    assert 'ملف DMF كامل' in P.report(r)


def test_a_cep_read_or_said_changes_how_the_substance_is_filed():
    cep = {'pages': '2', 'type': 'cep', 'title': 'CEP', 'issuer': 'other', 'date': '2024-01-01',
           'facts': {'substance': 'Sodium picosulfate', 'maker': 'ALPHA FINE CHEM', 'number': 'R0-CEP 0000-000'}}
    r = P.assess(papers(cep), sheet(), today=TODAY)
    sps = next(a for a in r['apis'] if a['name'] == 'Sodium picosulfate')
    assert sps['makers'][0]['option'] == 'CEP' and sps['makers'][0]['option_from']['pages'] == '2'
    assert not any(q['id'].startswith('cep:') for q in r['questions'])
    said = P.assess(papers(), sheet(), {'cep:sodium picosulfate|alpha fine': 'yes'}, TODAY)
    assert next(a for a in said['apis'] if a['name'] == 'Sodium picosulfate')['makers'][0]['option'] == 'CEP'
    q = next(q for q in P.assess(papers(), sheet(), today=TODAY)['questions'] if q['id'].startswith('cep:'))
    assert 'يتغير المطلوب' in q['effect'] and 'غير مطلوب' in q['effect']


def test_his_cep_word_reaches_the_list_where_he_wrote_the_substances_himself():
    """Found on his papers (2/12): he answered that the makers hold a CEP and the list still asked each of them for its full DMF, because
    the sheet's rows he wrote were kept as he wrote them, without how each maker's substance is filed."""
    import requirements as RQ
    mine = [{'name': 'Sodium picosulfate', 'strength': '10 mg', 'maker': 'Alpha Fine Chem Pvt. Ltd.', 'maker_country': 'India'},
            {'name': 'Light magnesium oxide', 'strength': '3 g', 'maker': 'Beta Minerals Co., Ltd.', 'maker_country': 'China'}]
    S = F.state(papers(), {'cep:sodium picosulfate|alpha fine': 'yes'}, TODAY)
    filled, _ = F.fill(sheet(substances=mine, manufacturers=[{'role': 'finished', 'name': MAKER, 'country': 'Egypt'}], applicant='Testa Pharma',
                             packs=['Sachet of 20 g']), S)
    rows = {r['name']: r for r in filled['substances']}
    assert rows['Sodium picosulfate'] == dict(mine[0], option='CEP') and 'option' not in rows['Light magnesium oxide']   # his row, the filing added
    items = [i for i in RQ.make_list(filled, at=TODAY + 'T00:00:00Z')['items'] if (i.get('from') or {}).get('kind') == 'api']
    opts = {(i.get('item') or {}).get('name'): (i.get('item') or {}).get('option') for i in items}
    assert opts == {'Sodium picosulfate': 'CEP', 'Light magnesium oxide': 'FULL'}
    other = [dict(mine[0], maker='Alpha Organics Ltd.'), mine[1]]                  # a maker he names otherwise does not take the CEP said of another
    assert not any(r.get('option') for r in F.fill(sheet(substances=other), S)[0]['substances'])
    import close as CL                                                             # the CEP the list then asks for is judged, never left unjudged
    lst = RQ.make_list(filled, at=TODAY + 'T00:00:00Z')
    asked = [i for i in lst['items'] if i.get('req') in ('M1-39', 'S-16')]
    assert len(asked) == 2 and all(i['item']['manufacturer'] == 'Alpha Fine Chem Pvt. Ltd.' for i in asked)
    answers = {'cep:sodium picosulfate|alpha fine': 'yes'}
    st = CL.close(papers(), lst, answers, TODAY)['status']
    assert all(st[i['key']]['state'] == 'not_ready' and 'شهادة CEP' in st[i['key']]['why'] for i in asked)
    cep = {'pages': '2', 'type': 'cep', 'title': 'CEP', 'issuer': 'other', 'date': '2024-01-01',
           'facts': {'substance': 'Sodium picosulfate', 'maker': 'ALPHA FINE CHEM', 'number': 'R0-CEP 0000-000'}}
    st = CL.close(papers(cep), lst, answers, TODAY)['status']
    assert all(st[i['key']]['state'] == 'ready' for i in asked)


def test_where_the_sheet_says_otherwise_than_the_papers_the_path_follows_the_papers_and_says_so():
    r = P.assess(papers(), sheet(registration='local', manufacturers=[{'role': 'finished', 'name': OTHER}]), today=TODAY)
    assert {d['field'] for d in r['differences']} == {'registration', 'manufacturers'}
    assert r['sheet']['registration'] == 'toll' and r['case']['licence'] == 'toll'
    assert 'بُني المسار على الأوراق' in P.report(r)


def test_the_command_line_prints_the_path(tmp_path, capsys):
    (tmp_path / 'r.json').write_text(json.dumps(papers()), encoding='utf-8')
    (tmp_path / 's.json').write_text(json.dumps(sheet()), encoding='utf-8')
    assert P.main([str(tmp_path / 'r.json'), str(tmp_path / 's.json'), '--today', TODAY, '--json', str(tmp_path / 'p.json')]) == 0
    assert 'مسار المتطلبات — Fictorin' in capsys.readouterr().out
    assert json.loads((tmp_path / 'p.json').read_text(encoding='utf-8'))['equivalence']['basis'] == 'aqueous_solution'
