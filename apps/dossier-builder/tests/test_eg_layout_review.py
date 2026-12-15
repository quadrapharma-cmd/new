"""A Module 1 received in Egypt's own layout (NP.CAPP.065's numbers: 1.1.4, 1.2.2.1 …), in eBOX's copy — the copy the review reads.

The sequence already placed each such document by the EDA number it was filed under (ectd.eg_received). eBOX's copy placed it by
the eCTD node of that number, and EDA's numbers and the EG eCTD nodes share their digits: «1.2.2.1» is EDA's conformity
certificate (rolling submission only) and also the eCTD node of the registration-form item, so a real dossier's certificates sat in
items that were not theirs, and the kind rule then spoke of them as wrong documents (15/12: most of its review notes). Now:
- a document goes to the item its EDA number names, as in the sequence; where a written or supplied document took that item's place
  in the sequence, it is said replaced, as the sequence leaves it out;
- it carries the number as `filed`, and the kind rule does not overrule the filing in an item of that number (1.0 is the cover
  letter's and the tracking table's): it read a file checklist and an old cover letter there as a stability study and a leaflet;
  moved to an item whose numbers do not include it, it is judged there;
- another authority's pack is as before.
Also: the container closure system's printed components read as a leaflet are not a wrong kind there (3.2.P.7), and the review's
uniformity of dosage units question is not asked of a product for the skin. Made-up files."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
from fixtures_pdf import make_pdf_lines  # noqa: E402
from dossier_engine import extract, packs  # noqa: E402
from dossier_engine.combined import ebox  # noqa: E402
from dossier_engine.combined.common import Work  # noqa: E402
from dossier_engine.combined.ctdzip import profile_of  # noqa: E402

STABILITY = ['Stability study approval', 'Accelerated stability study: 40 C / 75 % RH, 6 months',
             'Long term stability study: 30 C / 65 % RH', 'Approved shelf life: 24 months']
COA = ['Certificate of analysis', 'Batch number: 123', 'Manufacturing date: 01/2026', 'Expiry date: 01/2028', 'Results: complies']
EG = 'Module 1 - EG layout'


def work(tmp_path, docs, country='EG', built=None, form='cutaneous powder'):
    """A work folder whose CTD folder holds `docs` [(EDA number, title, lines)] in Egypt's own layout."""
    w = Work(tmp_path / 'w')
    folder = tmp_path / 'ctd'
    plan = []
    for code, title, lines in docs:
        p = f'{EG}/{code} {title}.pdf'
        (folder / p).parent.mkdir(parents=True, exist_ok=True)
        make_pdf_lines(folder / p, lines, title=title)
        plan.append({'path': p, 'ctd': code, 'title': f'{code} {title}'})
    w.save('plan.json', {'docs': plan})
    w.save('assembled.json', {'folder': str(folder)})
    w.save('dossier.json', {'names': {'product': 'Examplex'}, 'ectd': {
        'country': country, 'product': {'dosageform': form},
        'envelope': {'submission_type': 'maa', 'registration': 'local', 'invented_name': 'Examplex'},
        'substances': {'Examplium': {'substance': 'examplium', 'manufacturer': 'Example Chem'}}}})
    if built:
        w.save('built.json', built)
    return w, folder


def made(tmp_path, w):
    m = ebox.make(w, root=tmp_path / 'eb')
    docs = {d['filename']: d for d in m['st'].documents(m['did'])}
    return m, docs


def kinds(d):
    return [f for f in d.get('findings') or [] if f['rule'] == 'DOC-KIND']


def test_numbers_of_a_section_code():
    assert packs.numbers('1.2.2.1–4') == ['1.2.2.1', '1.2.2.2', '1.2.2.3', '1.2.2.4']
    assert packs.numbers('I.5 · II.5') == ['I.5', 'II.5']
    assert packs.numbers('1.0 (eCTD)') == ['1.0']
    assert packs.numbers('1.1.17.2') == ['1.1.17.2'] and packs.numbers('') == [] and packs.numbers(None) == []


def test_a_document_goes_to_the_item_of_its_eda_number_not_of_the_ectd_node_that_shares_its_digits(tmp_path):
    """«1.2.2.1» is EDA's conformity certificate (an item of a rolling submission only, so not asked here) — not the item whose
    eCTD node is 1.2.2.1; «1.1.17.2» is its own item, and carries the number it was filed under."""
    w, _ = work(tmp_path, [('1.2.2.1', 'Conformity certificate', ['Certificate of conformity', 'Batch 123 conforms']),
                           ('1.1.17.2', 'Tax card', ['Tax card', 'Tax registration number 123-456-789'])])
    m, docs = made(tmp_path, w)
    assert [(x['node'], x['level']) for x in m['not_asked']] == [('1.2.2.1', 'NA')]
    assert m['not_asked'][0]['item'] == '1.2.2.1–4'                   # the EDA item of that number, said by its own numbers
    assert {d['slot_id'] for d in docs.values()} == {'M1-19'}           # not in the registration form's item
    assert docs['1.1.17.2 Tax card.pdf']['meta'].get('filed') == '1.1.17.2'


def test_a_filed_document_is_not_overruled_by_the_kind_rule_in_its_item_but_is_judged_when_moved(tmp_path):
    """The kind rule reads this tax card's words as a stability study and refuses them in the tax card's item (it does, unfiled);
    filed under the item's own number, it stands. Moved to another item, it is judged there."""
    w, folder = work(tmp_path, [('1.1.17.2', 'Tax card', STABILITY)])
    assert extract.kind_check('M1-19', 'x.pdf', (folder / f'{EG}/1.1.17.2 Tax card.pdf').read_bytes())['ok'] is False
    m, docs = made(tmp_path, w)
    d = docs['1.1.17.2 Tax card.pdf']
    assert d['slot_id'] == 'M1-19' and not kinds(d)
    slots = {s.req_id: s.slot_id for s in m['st'].slots(m['did'])}
    m['st'].move_document(m['did'], d['id'], slots['M1-04'])
    moved = next(x for x in m['st'].documents(m['did']) if x['slot_id'] == slots['M1-04'])
    assert kinds(moved)


def test_a_number_several_items_share_is_the_filing_of_each(tmp_path):
    """«1.0» names two items (the cover letter, the tracking table): the document goes to the first, as the sequence puts it, filed
    under 1.0 — a checklist whose words the kind rule reads as a stability study stands there (it does not, unfiled)."""
    w, folder = work(tmp_path, [('1.0', 'Registration file checklist', STABILITY)])
    assert extract.kind_check('M1-43', 'x.pdf', (folder / f'{EG}/1.0 Registration file checklist.pdf').read_bytes())['ok'] is False
    m, docs = made(tmp_path, w)
    d = docs['1.0 Registration file checklist.pdf']
    assert d['slot_id'] == 'M1-43' and d['meta'].get('filed') == '1.0' and not kinds(d)


def test_a_received_document_whose_item_the_program_wrote_is_replaced_as_in_the_sequence(tmp_path):
    received = [('1.2.1', 'Composition certificate', ['Composition', 'Each gram contains 2 mg examplium'])]
    w, folder = work(tmp_path, received)
    m, docs = made(tmp_path, w)
    assert docs['1.2.1 Composition certificate.pdf']['slot_id'] == 'M1-31' and not m['replaced']
    written = tmp_path / 'written.pdf'
    make_pdf_lines(written, ['Composition certificate', 'Each gram contains 2 mg examplium'])
    w2, _ = work(tmp_path / 'b', received, built=[{'node': '1.2.8.1', 'pdf': str(written), 'title': 'Composition certificate',
                                                  'req': 'M1-31', 'item': 'M1-31', 'how': 'generate'}])
    m2, docs2 = made(tmp_path / 'b', w2)
    assert [(x['node'], x['item']) for x in m2['replaced']] == [('1.2.1', 'M1-31')]
    assert '1.2.1 Composition certificate.pdf' not in docs2
    m3 = ebox.make(w2, root=tmp_path / 'b' / 'eb3', built=False)       # what the build stage asks: the received one, not replaced
    assert not m3['replaced'] and any(d['slot_id'] == 'M1-31' for d in m3['st'].documents(m3['did']))


def test_another_authoritys_pack_is_as_before(tmp_path):
    w, _ = work(tmp_path, [('1.1.17.2', 'Tax card', ['Tax card', 'Tax registration number 123-456-789'])], country='SA')
    E = w.load('dossier.json')['ectd']
    assert ebox.eg_of(w, E, packs.for_country('SA')) is None
    m, docs = made(tmp_path, w)
    assert all(not d['meta'].get('filed') for d in docs.values())


def test_the_printed_components_of_the_container_are_not_a_wrong_kind_there(tmp_path):
    """A specification of a cap, a label, a carton and a leaflet reads as a leaflet; in 3.2.P.7 that is what it is."""
    p = tmp_path / 'printing.pdf'
    make_pdf_lines(p, ['Printed packaging material specification', 'Leaflet: size 120 x 160 mm, paper 40 g/m2'])
    pk = packs.load(packs.for_country('EG')['id'])
    assert extract.kind_check('P-15', p.name, p.read_bytes(), known_kind='smpc', pack=pk)['ok'] is True
    assert extract.kind_check('P-15', p.name, p.read_bytes(), known_kind='smpc')['ok'] is True
    assert extract.container_item('P-15', pk) and not extract.container_item('P-09', pk)


@pytest.mark.parametrize('form,asked', [('cutaneous powder', False), ('cream', False), ('film-coated tablets', True),
                                        ('powder for solution for injection', True), ('oral suspension', False)])
def test_uniformity_of_dosage_units_is_not_asked_of_a_product_for_the_skin(form, asked):
    from dossier_engine import expr
    from dossier_engine.review import pack as review_pack
    q = next(x for x in review_pack.load().questions if x['id'] == 'CD-A3-06')
    env = profile_of({}, {'product': {'dosageform': form}}).env()
    assert bool(expr.evaluate(q['applies'], env)) is asked
