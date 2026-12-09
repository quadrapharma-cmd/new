"""Item E — a GMP certificate is placed at ONE eCTD section, deterministically. The EG M1 eCTD Spec draft v1.0
(App. 2, M1 guidance p.13) folds both the finished-product manufacturer's GMP (M1-37) and the active-substance
manufacturer's GMP (M1-38) into eCTD section 1.2.2.3; section 1.2.2.21 overlaps and is NOT used. So whatever the
extractor decides about whose certificate it is — the FPP's, an API maker's, or undecided — the physical eCTD
node is always 1.2.2.3. These tests lock that invariant against a future rulepack edit that re-splits the two."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / '..' / 'engine'))

from dossier_engine import packs, extract  # noqa: E402

PK = packs.load('eda.ctd.nta065.v5')
NODES = lambda rid: (PK.by_id[rid].get('ectd') or {}).get('nodes')


def test_both_gmp_items_place_at_ectd_1_2_2_3():
    assert NODES('M1-37') == ['1.2.2.3']        # GMP certificate(s) of FPP manufacturer(s)
    assert NODES('M1-38') == ['1.2.2.3']        # GMP certificate(s) of API manufacturer(s)


def test_no_requirement_places_at_1_2_2_21():
    """1.2.2.21 overlaps 1.2.2.3 for GMP and is deliberately unused — nothing may resolve there."""
    offenders = [r['id'] for r in PK.requirements if '1.2.2.21' in ((r.get('ectd') or {}).get('nodes') or [])]
    assert offenders == [], offenders


def test_gmp_ectd_placement_is_deterministic_whatever_the_certificate_names():
    """kind_homes orders M1-37/M1-38 by whose GMP it is, but every home resolves to the same eCTD node 1.2.2.3,
    so the physical placement never depends on that (undecidable) FPP-vs-API guess."""
    cases = [
        ('GMP for Acme Pharma finished product', 'Acme Pharma', ['Granules India']),   # FPP-named
        ('GMP certificate of Granules India API site', 'Acme Pharma', ['Granules India']),  # API-named
        ('good manufacturing practice certificate', 'Acme Pharma', ['Granules India']),  # ambiguous -> gmp_whose None
        ('good manufacturing practice certificate', None, []),                           # no context at all
    ]
    for text, fpp, makers in cases:
        homes = extract.kind_homes('gmp', PK, text, fpp=fpp, makers=makers)
        assert homes, (text, fpp, makers)
        assert all(NODES(h) == ['1.2.2.3'] for h in homes), (text, homes, [NODES(h) for h in homes])
