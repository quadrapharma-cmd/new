"""Other authorities' own Module 1 and Egypt's list for biologicals (point 22): the common items of Modules 2–5 carry the same numbers in
every list, and the items of an authority's own Module 1 are judged by the program's rule for the same paper, matched by what the item is
(its title) — the leaflet, the artwork, the manufacturer's GMP certificate, the certificates of analysis, the CPP, the attorney's letter —
while a declaration or a form of the authority's own has no rule and the report names it for Claude to judge. A new registration, with no
licence among the papers, takes the manufacturer the sheet names. A made-up product, made-up companies and made-up papers only."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'sheet'))

import close as CL  # noqa: E402
import requirements as RQ  # noqa: E402
import run as RUN  # noqa: E402

TODAY = '2026-12-02'
MAKER, SOURCE = 'Kappa Labs', 'Northfield Ensign'


def sheet(**over):
    s = {'id': 's-abroad', 'country': 'SA', 'product_class': 'human', 'submission': 'new', 'registration': 'imported', 'name': 'Fictolin',
         'dosage_form': 'Film-coated tablets', 'applicant': 'Example Pharma', 'manufacturers': [{'role': 'finished', 'name': MAKER, 'country': 'Jordan'}],
         'substances': [{'name': 'Paracetamol', 'strength': '500 mg', 'maker': SOURCE, 'maker_country': 'India'}]}
    s.update(over)
    return s


def doc(pages, kind, title, issuer='other', **facts):
    return {'pages': pages, 'type': kind, 'title': title, 'issuer': issuer, 'date': '2025-06-01', 'facts': facts}


def papers():
    docs = [doc('1', 'smpc', 'SmPC'), doc('2', 'leaflet', 'Patient leaflet'), doc('3', 'artwork', 'Carton'),
            doc('4', 'gmp_certificate', 'GMP certificate', manufacturer='KAPPA LABS'), doc('5', 'api_coa', 'CoA', substance='Paracetamol', maker=SOURCE),
            doc('6', 'cpp', 'Certificate of pharmaceutical product', issuer='authority'), doc('7', 'power_of_attorney', 'Letter of authorisation')]
    return {'files': [{'name': 'made-up papers.pdf', 'pages': 7, 'how': 'text', 'docs': docs}]}


def by_title(lst, status, title):
    i = next(i for i in lst['items'] if i['title_en'].startswith(title))
    return status.get(i['key']) or {}


def test_an_authoritys_own_module_1_is_judged_by_the_rule_for_the_same_paper():
    lst = RQ.make_list(sheet())
    assert lst['case']['pack'] == 'gcc.ctd.m1.v1' and lst['case']['manufacturer'] == MAKER
    st = CL.close(papers(), lst, {}, TODAY)['status']
    assert by_title(lst, st, 'Summary of Product Characteristics')['state'] == 'ready'
    assert by_title(lst, st, 'Patient information leaflet — Arabic')['state'] == 'ready'
    assert by_title(lst, st, 'Artwork (mock-ups)')['state'] == 'ready'
    gmp = by_title(lst, st, 'GMP certificate')
    assert gmp['state'] == 'ready' and MAKER in gmp['why']                        # the sheet's maker: no licence names one
    coas = by_title(lst, st, 'Certificates of analysis — drug substance and finished product')
    assert coas['state'] == 'partial' and '«Paracetamol» من «Northfield Ensign»' in coas['why'] and 'وتنقص: المستحضر' in coas['why']
    assert by_title(lst, st, 'Cover letter')['state'] == 'partial'                 # the documents step writes it
    assert not by_title(lst, st, 'Pork-content declaration')                      # a declaration of the company's own: no rule
    p16 = next(i for i in lst['items'] if i['req'] == 'P-16')                     # the common items keep their own rules
    assert st[p16['key']]['state'] == 'not_ready'


def test_the_same_papers_close_the_european_and_the_international_lists_too():
    for country, smpc, art, gmp in (('DE', 'SmPC, labelling and package leaflet', 'Mock-up', None),
                                    ('JO', 'Summary of product characteristics', 'Artwork / mock-ups', 'Manufacturing licence / GMP certificate')):
        lst = RQ.make_list(sheet(country=country))
        st = CL.close(papers(), lst, {}, TODAY)['status']
        assert by_title(lst, st, smpc)['state'] == 'ready' and by_title(lst, st, art)['state'] == 'ready', country
        if gmp:
            assert by_title(lst, st, gmp)['state'] == 'ready'
    us = RQ.make_list(sheet(country='US'))
    st = CL.close(papers(), us, {}, TODAY)['status']
    assert by_title(us, st, 'Draft carton and container labels')['state'] == 'ready' and by_title(us, st, 'Draft labeling text')['state'] == 'ready'
    assert not by_title(us, st, 'Application form: FDA form 356h') and not by_title(us, st, 'Annotated comparison with listed drug')


def test_egypts_list_for_biologicals_and_an_imported_products_cpp():
    bio = RQ.make_list(sheet(country='EG', product_class='biological', dosage_form='Solution for injection'))
    st = CL.close(papers(), bio, {}, TODAY)['status']
    assert by_title(bio, st, 'Certificate of Pharmaceutical Product (CPP)')['state'] == 'ready'
    assert by_title(bio, st, 'GMP certificate(s) of every manufacturer')['state'] == 'ready'
    assert by_title(bio, st, 'Letter of attorney for the company representative')['state'] == 'ready'
    assert by_title(bio, st, 'Certificate of analysis of the active ingredient')['state'] == 'ready'
    assert by_title(bio, st, 'Certificate of analysis of the finished product')['state'] == 'not_ready'
    assert not by_title(bio, st, 'Certificates of analysis of the excipients')              # no paper type for it: no rule
    assert not by_title(bio, st, 'MAH declaration that the submitted insert')
    eg = RQ.make_list(sheet(country='EG'))
    st = CL.close(papers(), eg, {}, TODAY)['status']
    cpp = next(i for i in eg['items'] if i['req'] == 'M1-14')
    assert st[cpp['key']]['state'] == 'ready' and 'CPP' in CL.KIND_AR['cpp']
    m137 = next(i for i in eg['items'] if i['req'] == 'M1-37')
    assert st[m137['key']]['state'] == 'ready' and MAKER in st[m137['key']]['why']        # a new registration: no licence, the sheet's maker


def test_a_manufacturer_no_paper_and_no_sheet_names_is_said_so():
    C = CL.Context({'files': []}, {}, TODAY, 'new')
    r = CL.for_maker(C, 'gmp_certificate')
    assert r['state'] == 'not_ready' and 'None' not in r['why'] and 'لم يُعرف مصنِّع المستحضر' in r['why']


def test_one_command_writes_another_authoritys_cover_letter_and_names_what_no_rule_judges(tmp_path):
    folder = tmp_path / 'fictolin'
    folder.mkdir()
    (folder / 'readings.json').write_text(json.dumps(papers(), ensure_ascii=False), encoding='utf-8')
    (folder / 'sheet.json').write_text(json.dumps(sheet(), ensure_ascii=False), encoding='utf-8')
    RUN.run(folder, TODAY)
    lst = json.loads((folder / 'out' / 'list.json').read_text(encoding='utf-8'))
    cover = by_title(lst, lst['status'], 'Cover letter')
    assert cover['state'] == 'written' and (folder / 'out' / 'docs' / 'cover-letter.docx').exists()
    report = (folder / 'out' / 'report.txt').read_text(encoding='utf-8')
    loose = next(line for line in report.splitlines() if 'بلا حكم بعد، إذ لا قاعدة لها في البرنامج، فيحكم فيها Claude بنفسه' in line)
    pork = next(i for i in lst['items'] if i['title_en'].startswith('Pork-content declaration'))
    assert f"{pork['ctd']} {pork['title_ar']}" in loose and 'Cover letter' not in loose and 'خطاب التغطية' not in loose
