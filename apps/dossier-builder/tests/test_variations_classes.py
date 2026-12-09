"""Item B — a variation's eCTD submission type follows the product's regulatory family (EG eCTD TG draft Annex 6):
a pharmaceutical is filed under var-pac-* (the PAC magnitude for every change); an innovator (originator) product
under the innovative family (ibv-* for a quality change, ipv-admc for an administrative one); a biological or a
vaccine under the biological family (np-*/not-* for a quality change by magnitude, np-adminc for an administrative
one). The change's magnitude (PAC) still comes from the variations guide GL.CAPP.026 v6; only the code name changes.
A group is an administrative submission only when every change in it is administrative, else a quality submission.
Made-up products, companies and papers only."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / '..' / 'engine'))
sys.path.insert(0, str(HERE.parent / 'sheet'))

from dossier_engine.variations import Variations  # noqa: E402

VAR = Variations()

QUALITY = {                                                            # family → {PAC → Annex 6 quality-change code}
    'pharmaceutical': {'PAC-N': 'var-pac-n', 'PAC-A': 'var-pac-a', 'PAC-B': 'var-pac-b', 'PAC-II': 'var-pac-ii'},
    'innovative': {'PAC-N': 'ibv-qcnoimp', 'PAC-A': 'ibv-minqualc', 'PAC-B': 'ibv-modqualc', 'PAC-II': 'ibv-majqualc'},
    'biological': {'PAC-N': 'not-qcnoimp', 'PAC-A': 'not-minqc', 'PAC-B': 'np-modqualc', 'PAC-II': 'np-majqualc'},
}


def test_the_product_class_or_kind_picks_the_annex_6_family():
    assert VAR.family('human') == 'pharmaceutical' and VAR.family(None) == 'pharmaceutical'
    assert VAR.family('biological') == 'biological' and VAR.family('vaccine') == 'biological'
    assert VAR.family({'class': 'biological'}) == 'biological'          # the eCTD env's product_class dict form
    assert VAR.family('human', dossier_kind='innovator') == 'innovative'
    assert VAR.family('biological', dossier_kind='innovator') == 'innovative'   # an innovator wins over biological


def test_a_quality_change_takes_its_familys_code_at_its_pac_magnitude():
    for fam, by_pac in QUALITY.items():
        pc, dk = ('human', 'innovator') if fam == 'innovative' else ({'biological': 'biological'}.get(fam, 'human'), None)
        for pac, code in by_pac.items():
            assert VAR.submission_type(pac, pc, dk, 'quality') == code, (fam, pac)


def test_an_administrative_change_takes_the_single_administrative_code():
    assert VAR.submission_type('PAC-II', 'biological', domain='administrative') == 'np-adminc'      # no magnitude
    assert VAR.submission_type('PAC-N', 'biological', domain='administrative') == 'np-adminc'
    assert VAR.submission_type('PAC-A', 'human', dossier_kind='innovator', domain='administrative') == 'ipv-admc'
    assert VAR.submission_type('PAC-B', 'human', domain='administrative') == 'var-pac-b'            # pharma: still var-pac-*


def test_a_group_is_administrative_only_when_every_change_is_administrative():
    assert VAR.domain_of(['H-01']) == 'administrative'                 # H-01: name/address of the API maker
    assert VAR.domain_of(['H-01', 'H-28']) == 'administrative'         # both Administrative
    assert VAR.domain_of(['H-01', 'H-08']) == 'quality'               # H-08 is a manufacturing-process change
    assert VAR.domain_of(['H-11']) == 'quality' and VAR.domain_of([]) == 'quality'


def test_plan_is_backward_compatible_for_a_pharmaceutical_and_branches_for_the_others():
    p = VAR.plan(['H-62'])                                             # PAC-II excipient change, no class given
    assert (p['class'], p['submission_type'], p['family'], p['domain']) == ('PAC-II', 'var-pac-ii', 'pharmaceutical', 'quality')
    assert VAR.plan(['H-62'], product_class='biological')['submission_type'] == 'np-majqualc'
    assert VAR.plan(['H-62'], product_class='vaccine')['submission_type'] == 'np-majqualc'
    assert VAR.plan(['H-62'], dossier_kind='innovator')['submission_type'] == 'ibv-majqualc'
    grp = VAR.plan(['H-01', 'H-28'], product_class='biological')       # all administrative, PAC-N
    assert (grp['class'], grp['domain'], grp['submission_type']) == ('PAC-N', 'administrative', 'np-adminc')


# ---- the product-sheet planner (sheet/variations.py) branches on the sheet's product_class ----
import facts as F  # noqa: E402
import variations as VA  # noqa: E402
from test_sheet_path import TODAY, papers, sheet, variation  # noqa: E402

COMPOSITION = variation('3', '2023-06-01', 'preliminary', kind='composition_change', total='18.0 g')   # PAC-II (H-62), a quality change


def _plan(product_class=None, dossier_kind=None):
    over = {k: v for k, v in (('product_class', product_class), ('dossier_kind', dossier_kind)) if v is not None}
    return VA.proposal(F.state(papers(COMPOSITION), None, TODAY), None, sheet(**over))


def test_sheet_keeps_the_pharmaceutical_code_for_a_human_product():
    V = _plan('human')
    assert (V['class'], V['submission_type'], V['family'], V['domain']) == ('PAC-II', 'var-pac-ii', 'pharmaceutical', 'quality')
    assert not any('Annex 6' in n for n in V['notes'])                 # no family note for the pharmaceutical default


def test_sheet_flips_the_code_for_a_biological_or_vaccine_and_states_the_basis():
    for pc in ('biological', 'vaccine'):
        V = _plan(pc)
        assert (V['submission_type'], V['family']) == ('np-majqualc', 'biological'), pc
        assert any('المنتجات الحيوية' in n and 'GL.CAPP.026' in n for n in V['notes']), pc
        assert 'np-majqualc' in VA.report(V) and 'المنتجات الحيوية' in VA.report(V)


def test_sheet_flips_the_code_for_an_innovator_dossier():
    V = _plan('human', dossier_kind='innovator')
    assert (V['submission_type'], V['family']) == ('ibv-majqualc', 'innovative')
    assert any('المنتجات المبتكرة' in n for n in V['notes'])
