"""What a reading leaves unnamed or writes as text is said as such, never filled in or crashed on (found on his own product's papers,
2/12): a substance whose maker is not written among named ones keeps an unknown maker — no CEP question about it, no letter to an
unknown party, never the product's manufacturer; a composition a reference paper words as text is not a table; an approval of sources
read without its source's name says so. A made-up product, made-up companies and made-up papers only."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'sheet'))

import asks as AS  # noqa: E402
import close as CL  # noqa: E402
import facts as F  # noqa: E402
import path as PA  # noqa: E402
import requirements as RQ  # noqa: E402
from test_sheet_close import made_up, the_list  # noqa: E402
from test_sheet_path import TODAY, sheet  # noqa: E402

SUBS = [{'name': 'Examplinol', 'strength': '5 mg', 'maker': 'Alpha Fine Chem Pvt. Ltd.', 'maker_country': 'India'},
        {'name': 'Testamide', 'strength': '2 mg', 'maker': '', 'maker_country': ''}]
MAKERS = [{'role': 'finished', 'name': 'Gamma Contract Pharma', 'country': 'Egypt'}]


def test_a_substance_without_a_named_maker_among_named_ones_keeps_an_unknown_maker():
    s = sheet(substances=SUBS, manufacturers=MAKERS, dosage_form='Film-coated tablet')
    lst = RQ.make_list(s, at=TODAY + 'T00:00:00Z')
    makers = {(i.get('from') or {}).get('name', '').split(' — ')[0] for i in lst['items'] if (i.get('from') or {}).get('kind') == 'api'}
    assert RQ.UNKNOWN_MAKER in makers and 'Gamma Contract Pharma' not in makers and 'Alpha Fine Chem Pvt. Ltd.' in makers
    assert any('لم يُكتب مصنِّع «Testamide»' in n for n in RQ.checks_of(s))
    status = {i['key']: {'state': 'not_ready'} for i in lst['items']}
    letters, own = AS.parties(dict(lst, status=status))
    assert not any(RQ.UNKNOWN_MAKER in p['name'] for p in letters.values())                 # no letter to an unknown party
    assert any((i.get('from') or {}).get('name', '').startswith(RQ.UNKNOWN_MAKER) for i in own)
    blank = sheet(substances=[dict(x, maker='') for x in SUBS], manufacturers=MAKERS, dosage_form='Film-coated tablet')
    named = {(i.get('from') or {}).get('name', '').split(' — ')[0] for i in RQ.make_list(blank, at=TODAY + 'T00:00:00Z')['items']
             if (i.get('from') or {}).get('kind') == 'api'}
    assert named == {'Gamma Contract Pharma'}                       # none named at all: asked of the product's manufacturer, as said


def test_no_cep_question_is_asked_about_a_maker_nobody_named():
    rd = made_up()
    s = sheet(substances=SUBS, manufacturers=MAKERS, dosage_form='Film-coated tablet')
    P = PA.assess(rd, s, today=TODAY)
    asked = [q['id'] for q in P['questions'] if q['id'].startswith('cep:')]
    assert asked and not any('testamide' in q for q in asked)


def test_a_composition_written_as_text_is_not_a_table_and_an_unread_source_is_said_so():
    ref = {'pages': '8', 'type': 'reference', 'title': 'نشرة مرجعية', 'issuer': 'Made-up Agency', 'facts': {'composition': 'Examplinol 5 mg per 1 g'}}
    src = {'pages': '9', 'type': 'variation', 'title': 'موافقة مصادر', 'issuer': 'authority', 'date': '2020-01-01', 'stage': 'final',
           'facts': {'kind': 'source_added'}}
    rd = made_up(ref, src)
    lst = the_list(rd)
    closed = CL.close(rd, lst, today=TODAY)                          # no TypeError on the text
    assert closed['status']
    assert F.table_rows('Examplinol 5 mg per 1 g') == [] and F.table_rows([{'name': 'x'}, 'y']) == [{'name': 'x'}]
    said = F.what_of(src['facts'])
    assert 'None' not in said and 'مصدر لم يُقرأ اسمه' in said
