"""Step 4's technical part (his words of 2/12: «البرنامج أستخدمه بس في الحاجات الفنية: بناء الـ eCTD والـ XML والفحص»): documents Claude
placed on the list's items become the authority's CTD folders and eCTD sequences with their XML, validated — a working copy until
nothing required is missing; asked for the final one, the gate says what stops it. Made-up documents only."""
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'sheet'))

import dossier as D  # noqa: E402
import requirements as R  # noqa: E402
from test_sheet_page import MADE_UP_SHEET, text_pdf  # noqa: E402


@pytest.fixture(scope='module')
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp('sheet-dossier')
    lst = R.make_list(MADE_UP_SHEET)
    items = [i for i in lst['items'] if i['ctd'] in ('1.2.4.1', '3.2.P.1')]
    place = [{'key': i['key'], 'file': str(text_pdf(root / f"{i['key']}.pdf", [[f"{i['ctd']} {i['title_en']} (made up)", 'Examplin 500 mg'] * 3])),
              'title': i['title_en']} for i in items]
    place.append({'key': 'no-such-item', 'file': str(root / 'x.pdf'), 'title': 'x'})
    return root, lst, place, D.build(MADE_UP_SHEET, lst, place, root / 'working'), D.build(MADE_UP_SHEET, lst, place, root / 'final', final=True)


def test_placed_documents_become_the_ctd_folders_and_the_ectd_sequences(built):
    root, lst, place, rec, _ = built
    assert [p['ctd'] for p in rec['placed']] == ['1.2.4.1', '3.2.P.1'] and rec['placed'][0]['pages'] == 1
    assert rec['refused'] == [{'key': 'no-such-item', 'file': 'x.pdf', 'why': 'لا بند بهذا المفتاح في القائمة.'}]
    assert set(rec['outputs']) == {'ctd-working', 'ectd32-working', 'ectd40-working'} and all((root / 'working' / f).is_file() for f in rec['outputs'].values())
    assert rec['validation'] and all(v['ok'] for v in rec['validation'].values()) and not rec['final']
    assert rec['missing'] and all(m['key'] and m['ctd'] for m in rec['missing'])        # what still waits, named as the list names it


def test_the_final_dossier_is_stopped_by_the_gate_and_says_so(built):
    *_, final = built
    assert final['stopped'] and not final['final'] and final['outputs']                   # a working copy all the same
