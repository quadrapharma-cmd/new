"""EG eCTD 3.2.2 envelope vocabularies (TG Annex 6) reach the page.

The EG provisional profile v0 already carries the full submission-type catalogue, the submission units and the modes under
vocab/. These tests check that the writer exposes them (Profile32.values) and that the API hands them to the page through the
dossier's authority (ectd_values), which used to be None for EG so the page fell back to a hardcoded ten-type subset."""
import pytest
from fastapi.testclient import TestClient
from dossier_engine.app.api import create_app
from dossier_engine.writers.ectd32 import default_profile

GENERIC = dict(dossier_kind='generic', origin='imported',
               apis=[dict(name='Neomycin sulphate', manufacturer='Example API Co.', option='DMF')])
PRODUCT = dict(name='Dermacure', dosageform='topical powder', manufacturer='Example Pharm Co.', indication='skin-infections')
ENV = dict(applicant='Example Pharm Co.', invented_name='Dermacure', inn=['neomycin sulphate'])


def test_the_eg_profile_exposes_the_full_annex6_vocabularies():
    v = default_profile().values
    st = v['submission_types']
    assert len(st) == 50                                             # the whole Annex-6 catalogue, not a subset
    by = {t['value']: t for t in st}
    # every type is grouped by administration, so the page can show readable optgroups
    assert {t['group'] for t in st} == {'pharma', 'innovative', 'biologicals', 'shared'}
    assert all(t['group'] != 'other' for t in st)
    # the variation flag that makes a mode required is carried per type
    assert by['var-pac-b']['variation'] is True and by['maa']['variation'] is False
    assert by['np-majqualc']['variation'] is True and by['maa-inn']['variation'] is False
    # the units include re-examination (missing from the old page fallback) and the four modes are complete
    assert {u['value'] for u in v['units']} == {
        'initial', 'validation-response', 'response', 'additional-info', 'corrigendum', 'reformat', 're-examination'}
    assert [m['value'] for m in v['modes']] == ['single', 'grouping', 'parallel-single', 'parallel-grouping']
    assert v['languages'] == ['ar', 'en']


def test_an_eg_dossiers_authority_carries_the_full_submission_vocabularies(tmp_path):
    c = TestClient(create_app(tmp_path / 'ws', auth_enabled=False))
    r = c.post('/api/dossiers', json=dict(name='Dermacure', country='EG', profile=GENERIC, product=PRODUCT, envelope=ENV))
    assert r.status_code == 201, r.text
    au = c.get(f"/api/dossiers/{r.json()['id']}").json()['authority']
    assert au['ectd_region'] == 'eg'
    val = au['ectd_values']                                          # was None for EG before the catalogue was activated
    assert val and len(val['submission_types']) == 50
    assert {t['value'] for t in val['submission_types']} >= {'maa', 'var-pac-b', 'maa-inn', 'np-majqualc', 're-examination'} - {'re-examination'}
    assert 're-examination' in {u['value'] for u in val['units']}
    assert len(val['modes']) == 4
    # the objects reach the page with the fields the picker needs
    one = val['submission_types'][0]
    assert set(one) >= {'value', 'label', 'group', 'variation'}
