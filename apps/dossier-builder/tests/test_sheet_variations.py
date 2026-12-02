"""The variations path (point 21): each change the papers show that is not yet approved finally is set against the authority's own
variation items (the EDA Variation Self-Guided Tool snapshot, GL.CAPP.026 v6) — its class, its conditions, what it asks — and a variation
request gets its own list: the administrative items, the sections the change rewrites made from the state after it, and each asked thing
in the item that holds it, «ready» only from a paper dated after the change. A made-up product, made-up companies and made-up papers only."""
import json
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'sheet'))

import facts as F  # noqa: E402
import path as P  # noqa: E402
import run as RUN  # noqa: E402
import variations as VA  # noqa: E402
from test_sheet_path import OTHER, TODAY, papers, sheet, variation  # noqa: E402

NEW_SOURCE = variation('2', '2023-02-10', 'preliminary', kind='source_added', substance='Sodium picosulfate', maker='Omega Synth Pvt. Ltd.',
                       final_within_months=24)
COMPOSITION = variation('3', '2023-06-01', 'preliminary', kind='composition_change', total='18.0 g')
STABILITY = {'pages': '4', 'type': 'stability_decision', 'title': 'قرار الثبات', 'issuer': 'authority', 'date': '2025-03-01', 'stage': 'final',
             'facts': {'manufacturer': OTHER}}                       # a later paper of the authority naming another manufacturer: a transfer
FEE = {'pages': '5', 'type': 'fee_receipt', 'title': 'إيصال', 'issuer': 'authority', 'date': '2025-02-01',
       'facts': {'no': '123', 'for': 'site_transfer', 'to': 'DELTA PHARMA'}}


def proposal(*docs, answers=None, **over):
    return VA.proposal(F.state(papers(*docs), answers, TODAY), answers, sheet(**over))


def test_each_change_of_the_papers_gets_the_authoritys_item_its_class_and_what_to_ask():
    V = proposal(NEW_SOURCE, COMPOSITION, STABILITY)
    by = {c['kind']: c for c in V['changes']}
    assert [x['id'] for x in by['source_added']['items']] == ['H-05'] and by['source_added']['class'] == 'PAC-II'
    assert by['source_added']['deadline'] == '2025-02-10' and by['source_added']['overdue'] and by['source_added']['stage'] == 'preliminary'
    assert [x['id'] for x in by['site_transfer']['items']] == ['H-42', 'H-43', 'H-44', 'H-45'] and by['site_transfer']['class'] == 'PAC-B'
    assert by['site_transfer']['stage'] == 'inferred' and any('ينتقل كله' in n for n in by['site_transfer']['notes'])
    assert [x['id'] for x in by['composition_change']['items']] == ['H-62'] and any('الأشمل H-62' in n for n in by['composition_change']['notes'])
    assert (V['class'], V['submission_type'], V['mode']) == ('PAC-II', 'var-pac-ii', 'grouping')       # a group: its highest class
    asks = {a['text'][:25]: a['place'] for a in by['source_added']['items'][0]['asks']}
    assert asks['Analysis of the first pro'] == ['M1-34'] and asks['Results of stability test'] == ['P-16']
    assert asks['Comparative in-vitro diss'] == ['P-02'] and asks['Amendment of the relevant'] == []
    q = {x['id']: x for x in V['questions']}
    assert set(q) == {'var:composition_change:2023-06-01:item', 'var:site_transfer:delta:moves', 'var:site_transfer:delta:conditions'}
    assert set(q['var:composition_change:2023-06-01:item']['choices']) == {'H-61', 'H-64', 'H-62'}
    cond = q['var:site_transfer:delta:conditions']['ar']
    assert 'No change in FPP container closure system.' in cond and cond.count('No change in FPP container closure system.') == 1   # once
    assert '\u200e' not in cond and '(5)' in cond and '(6)' not in cond
    text = VA.report(V)
    assert '3.2.P.8 الثبات' in text and 'var-pac-ii' in text and 'PAC-II: تغيير أثره كبير' in text and 'السطر 5' in text


def test_his_answers_choose_the_item_and_what_moves_and_a_final_or_dropped_change_is_not_filed():
    ans = {'var:composition_change:2023-06-01:item': 'H-61', 'var:site_transfer:delta:moves': 'making',
           'var:site_transfer:delta:conditions': 'no', 'source_added:sodium picosulfate|omega synth': 'final', 'site_transfer:delta': 'pending'}
    V = proposal(NEW_SOURCE, COMPOSITION, STABILITY, answers=ans)
    by = {c['kind']: c for c in V['changes']}
    assert 'source_added' not in by                                    # final by his word: in the state, nothing to file
    assert [x['id'] for x in by['site_transfer']['items']] == ['H-42'] and any('لا يصح به' in n for n in by['site_transfer']['notes'])
    assert [x['id'] for x in by['composition_change']['items']] == ['H-61'] and V['class'] == 'PAC-B'
    assert [q['id'] for q in V['questions']] == ['var:composition_change:2023-06-01:conditions']     # H-61 has conditions; H-62 had none
    gone = proposal(NEW_SOURCE, answers={'source_added:sodium picosulfate|omega synth': 'dropped'})
    assert not gone['changes'] and gone['class'] is None and VA.report(gone) == ''


def test_the_items_he_writes_in_the_sheet_join_and_an_unknown_one_is_said():
    assert VA.ids_of({'variations': 'H-42 h45, H 5'}) == ['H-42', 'H-45', 'H-05'] and VA.ids_of({'variations': ['H-01']}) == ['H-01']
    V = proposal(variations='H-46 H-999')
    assert [x['id'] for c in V['changes'] for x in c['items']] == ['H-46'] and V['changes'][0]['stage'] == 'sheet'
    assert V['class'] == 'PAC-N' and V['mode'] == 'single' and any('H-999' in n for n in V['notes'])
    both = proposal(NEW_SOURCE, variations='H-05 H-46')                # an item a change of the papers already holds is not repeated
    assert [[x['id'] for x in c['items']] for c in both['changes']] == [['H-05'], ['H-46']]


def test_every_thing_the_authoritys_tool_asks_has_its_place_in_the_list():
    asks = [r for v in VA.VAR.items for r in v['requirements']]
    assert len(asks) > 100 and all(VA.place_of(r) is not None for r in asks)
    assert VA.place_of('Batch analysis for first three consecutive production batches at CADC labs.') == ('M1-34',)    # CADC before batches
    assert VA.named('M1-34').startswith('1.2.2') and VA.named('P-07') == '3.2.P.3.5 التحقق من العملية'


def test_a_variation_list_holds_the_administrative_items_the_sections_the_change_rewrites_and_what_it_asks():
    rd = papers(NEW_SOURCE, STABILITY, FEE)
    S = F.state(rd, {}, TODAY)
    V = VA.proposal(S, {}, sheet(submission='variation'))
    work = {i: 'filed' for i in VA.to_file(V)}
    after, _ = F.fill(sheet(submission='variation'), F.state(rd, work, TODAY), prefer='papers')
    L = VA.list_of(after, V)
    reqs = {i['req'] for i in L['items']}
    assert {'M1-02', 'M1-03', 'M1-04', 'M1-07', 'M1-43', 'M1-44'} <= reqs                            # M1-07: the preliminary approval
    assert {'M1-18', 'M1-20', 'M1-24', 'M1-37', 'P-03', 'P-05', 'P-07', 'R-02', 'A-01', 'M1-09', 'M1-11'} <= reqs   # the move of manufacture
    assert {'M1-34', 'P-16', 'P-02'} <= reqs and 'M1-01' not in reqs and 'P-09' not in reqs
    s_items = [i for i in L['items'] if i['req'].startswith('S-')]
    assert s_items and all('Omega' in i['slot'] for i in s_items)                     # the new source's own items only, not the approved one's
    m134 = next(i for i in L['items'] if i['req'] == 'M1-34')
    assert m134['level'] == 'R' and m134['word'] == 'provide' and m134['since'] == '2025-03-01'      # from the latest change it holds
    assert any(a.startswith('H-05: Analysis') for a in m134['asks']) and any(a.startswith('H-42: Batch analysis') for a in m134['asks'])
    assert L['case']['class'] == 'PAC-II' and L['case']['submission_type'] == 'var-pac-ii' and L['case']['mode'] == 'grouping'
    assert [c['kind'] for c in L['case']['changes']] == ['source_added', 'site_transfer']
    none = VA.list_of(sheet(submission='variation'), VA.proposal(F.state(papers(), {}, TODAY), {}, sheet()))
    assert {i['req'] for i in none['items']} == {'M1-02', 'M1-03', 'M1-04', 'M1-43', 'M1-44'} and any('لم يُعرف التغيير' in n for n in none['notes'])


def test_the_path_says_the_variations_and_asks_its_questions():
    r = P.assess(papers(NEW_SOURCE, STABILITY), sheet(), today=TODAY)
    assert [c['kind'] for c in r['variations']['changes']] == ['source_added', 'site_transfer']
    assert any(q['id'] == 'var:site_transfer:delta:moves' for q in r['questions'])
    text = P.report(r)
    assert 'خامسًا: مسار التغييرات (Variations)' in text and 'البند H-05 (PAC-II)' in text and 'سابعًا: أسئلة يتحدد بها المسار' in text


def test_one_command_files_a_variation_request_on_the_state_after_the_change(tmp_path):
    folder = tmp_path / 'fictorin'
    folder.mkdir()
    (folder / 'readings.json').write_text(json.dumps(papers(NEW_SOURCE, STABILITY, FEE), ensure_ascii=False), encoding='utf-8')
    (folder / 'sheet.json').write_text(json.dumps(sheet(submission='variation'), ensure_ascii=False), encoding='utf-8')
    s = RUN.run(folder, TODAY, build=True)
    lst = json.loads((folder / 'out' / 'list.json').read_text(encoding='utf-8'))
    assert lst['case']['variation']['class'] == 'PAC-II' and s['items'] == len(lst['items']) < 60
    st = {i['req']: lst['status'].get(i['key']) or {} for i in lst['items']}
    assert st['M1-03']['state'] == 'ready' and 'نقل التصنيع' in st['M1-03']['why']          # the fee paid for the transfer counts
    assert st['M1-07']['state'] == 'ready' and 'الموافقة المبدئية' in st['M1-07']['why']
    assert st['M1-34']['state'] == 'partial' and 'CADC' in st['M1-34']['why'] and 'H-42: Batch analysis' in st['M1-34']['why']
    assert st['P-03']['state'] == 'ready' and OTHER in st['P-03']['why'] and 'كما يطلبه طلب التغيير' in st['P-03']['why']
    assert 'بقولك' not in json.dumps(st, ensure_ascii=False)                     # he never said it: the request takes it as given
    assert st['P-16']['state'] == 'partial' and 'H-05: Results of stability' in st['P-16']['why']
    cover = zipfile.ZipFile(folder / 'out' / 'docs' / 'cover-letter.docx').read('word/document.xml').decode('utf-8')
    assert 'Variation PAC-II' in cover and 'H-05, H-42, H-43, H-44, H-45' in cover
    v = s['dossier']['validation']
    assert v['eCTD 3.2.2']['ok'] and v['eCTD 4.0']['ok'] and s['dossier']['missing'] < 40     # mode given (EG-PF-E04); only its own items
    report = (folder / 'out' / 'report.txt').read_text(encoding='utf-8')
    assert 'خامسًا: مسار التغييرات' in report and 'var-pac-ii' in report
