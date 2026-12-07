"""«المطلوب منك تجهيزه» at the start of a file (his words of 6/12, on a new file: «ليه الملف في الاول مدانيش اي مستندات مطلوبة
بمواصفاتها زي ما اتفقنا»): once the product sheet is saved, the steps page shows what he must prepare for the product, by who issues
it, each with what its document must show — from the table steps/needs.py writes into the page from the program's own rules. Here:
the page's table is the one the rules give now, and the page's list is the list sheet/requirements.py makes, on many made-up sheets
(every authority, both kinds of product, each kind of making and of request, routes and solutions read from the dosage form in
English and in Arabic, substances the authority calls atypical, makers not written). No sheet, company or product here is real."""
import copy
import sys
from pathlib import Path

import pytest

from test_steps_page import SHEET, SID, at, browser, clean, fill_product, make, run_of, seeded, until  # noqa: F401  (the page's stand-in and its fixtures)

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / 'sheet'))
sys.path.insert(0, str(APP / 'steps'))
import needs  # noqa: E402
import requirements as RQ  # noqa: E402


def sheet(**over):
    s = copy.deepcopy(SHEET)
    s.update(over)
    return s


ODD = 'Magnesium Oxide'                    # a name on the authority's list of atypical drug substances (NP.CAPP.066)
CASES = {
    'local tablet': sheet(registration='local', dosage_form='Film-coated tablet', applicant='Example Pharma S.A.E.',
                          manufacturers=[{'role': 'finished', 'name': 'Example Pharma Plant', 'country': 'Egypt'}]),
    'imported injection, an atypical substance': sheet(registration='imported', dosage_form='Solution for injection', substances=[
        {'name': 'Examplinol', 'strength': '5 mg/ml', 'maker': 'Example API Co.', 'maker_country': 'India'},
        {'name': ODD, 'strength': '1 mg/ml', 'maker': 'Mineral Example Ltd.', 'maker_country': 'China'}]),
    'toll eye drops, a maker not written': sheet(registration='toll', dosage_form='قطرة للعين محلول', substances=[
        {'name': 'Examplinol', 'strength': '0.5%', 'maker': 'Example API Co.', 'maker_country': 'India'},
        {'name': 'Exampladine', 'strength': '0.1%', 'maker': '', 'maker_country': ''}]),
    'local cream, a renewal': sheet(registration='local', submission='renewal', dosage_form='كريم موضعي'),
    'a sample file, no form, no substance': sheet(submission='sample', dosage_form='', substances=[]),
    'no maker for any substance': sheet(registration='local', substances=[{'name': 'Examplinol', 'strength': '10 mg', 'maker': '', 'maker_country': ''}]),
    'a patch acts through the skin': sheet(dosage_form='Transdermal patch'),
    'an oral solution': sheet(dosage_form='Oral solution'),
    'a dry syrup is not a solution': sheet(dosage_form='Dry syrup for suspension'),
    'a vaccine, imported': sheet(product_class='vaccine', registration='imported', dosage_form='Suspension for injection', substances=[
        {'name': 'Example Toxoid', 'strength': '25 Lf', 'maker': 'Example Biologicals', 'maker_country': 'India'},
        {'name': 'Example Antigen', 'strength': '10 mcg', 'maker': 'Example Biologicals', 'maker_country': 'India'}]),
    'a biological product, local renewal': sheet(product_class='biological', registration='local', submission='renewal', dosage_form='Powder for infusion'),
    'another authority (GCC)': sheet(country='SA', registration='imported', dosage_form='Capsule, hard'),
    'a country no pack names, a vaccine': sheet(country='XX', product_class='vaccine', dosage_form='Suspension for injection'),
}


def python_list(s):
    """sheet/requirements.py's list for the sheet: what is his to prepare (slot → word), and how many the program writes."""
    items = RQ.items_of(s)[0]
    return ({i['slot']: (i['word'], i['title_ar']) for i in items if i['word'] in ('provide', 'optional')},
            sum(1 for i in items if i['word'] == 'make'))


def page_list(pg, where='fl'):
    return pg.evaluate("""(w) => { const d = document.querySelector('#' + w + '-needs-list'); if (!d) return null;
      return { make: +d.dataset.make, items: [...d.querySelectorAll('li.prep-it')].map((li) => [li.dataset.slot, li.dataset.word, li.querySelector('.t').textContent]) }; }""", where)


def test_the_pages_table_is_the_one_the_rules_give_now():
    assert needs.main(['check']) == 0                     # «python3 steps/needs.py write» after a pack changes


@pytest.mark.parametrize('case', list(CASES))
def test_the_page_lists_what_the_rules_list(make, case):
    s = CASES[case]
    pg = make(seed={**seeded(run_of('files')), 'sheets/' + SID: s})
    at(pg, 'files')
    want, made = python_list(s)
    pg.wait_for_selector('#fl-needs-list')
    got = page_list(pg)
    assert {slot: word for slot, word, _ in got['items']} == {slot: w for slot, (w, _) in want.items()}, case
    assert len(got['items']) == len(want)                 # each once
    for slot, _, text in got['items']:
        assert want[slot][1] in text, (slot, text)        # its title as the rules give it (an exemption's or a local product's too)
    assert got['make'] == made, case


def test_the_product_tab_says_where_the_list_comes_and_shows_it_once_the_sheet_is_saved(make):
    pg = make()
    at(pg, 'product')
    assert 'بعد حفظ الورقة تظهر هنا المستندات المطلوب منك تجهيزها لهذا المستحضر' in pg.inner_text('#pr-needs')
    assert not pg.query_selector('#pr-needs-list')
    fill_product(pg)
    pg.click('#save')
    pg.wait_for_selector('#pr-needs-list')
    sid = pg.evaluate("[...window.__docs.keys()].find((p) => p.startsWith('sheets/'))").split('/')[1]
    s = pg.evaluate('(p) => window.__docs.get(p)', 'sheets/' + sid)
    want, made = python_list(s)
    got = page_list(pg, 'pr')
    assert {slot: word for slot, word, _ in got['items']} == {slot: w for slot, (w, _) in want.items()} and got['make'] == made
    assert 'المطلوب منك تجهيزه' in pg.inner_text('#pr-needs-list > summary')
    assert not pg.query_selector('#pr-needs p:has-text("القائمة للورقة المحفوظة")')
    pg.fill('#f-name', 'Examplin Forte')                  # changed, not saved yet: the list is the saved sheet's, and says so
    pg.wait_for_selector('#pr-needs p:has-text("القائمة للورقة المحفوظة؛ تتغير بتعديلاتك حين تحفظها.")')
    pg.click('#save')
    pg.wait_for_selector('#pr-needs p:has-text("القائمة للورقة المحفوظة")', state='detached')
    clean(pg)


def test_a_variation_is_told_its_documents_come_from_its_items(make):
    pg = make(seed={**seeded(run_of('files')), 'sheets/' + SID: sheet(submission='variation', variations='Change of the shelf life')})
    at(pg, 'files')
    assert 'طلب تغيير على مستحضر مسجّل: تُحدَّد مستنداته ببنود التغيير' in pg.inner_text('#fl-needs')
    assert not pg.query_selector('#fl-needs-list')


def test_each_document_says_what_it_must_show_and_who_issues_it(make):
    s = CASES['imported injection, an atypical substance']
    pg = make(seed={**seeded(run_of('files')), 'sheets/' + SID: s})
    at(pg, 'files')
    pg.wait_for_selector('#fl-needs-list')
    heads = pg.evaluate("[...document.querySelectorAll('#fl-needs-list details > summary')].map((x) => x.textContent)")      # the groups, inside the list
    assert any('من شركتك' in h for h in heads) and any('Example API Co.' in h for h in heads) and any('Mineral Example Ltd.' in h for h in heads)
    assert any('من هيئة الدواء المصرية' in h for h in heads)
    specs = pg.evaluate("[...document.querySelectorAll('#fl-needs-list li.prep-it')].filter((li) => li.querySelector('ul.prep-spec li')).length")
    assert specs >= 10                                     # what each document must show, from the authority's own acceptance text
    assert pg.evaluate("[...document.querySelectorAll('#fl-needs-list li.prep-it')].every((li) => /مطلوب|اختياري/.test(li.textContent))")


def test_the_list_fits_a_phone_open_or_folded(make):
    pg = make(width=390, seed={**seeded(run_of('files')), 'sheets/' + SID: CASES['toll eye drops, a maker not written']})
    at(pg, 'files')
    pg.wait_for_selector('#fl-needs-list')
    assert pg.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    pg.evaluate("document.querySelectorAll('#fl-needs details').forEach((d) => { d.open = true; })")
    assert pg.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    clean(pg)
