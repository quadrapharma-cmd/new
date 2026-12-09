"""Watch over the eCTD provisional values (plan item C/F).

``docs/ctd/ectd/EG-PROVISIONAL-VALUES.yaml`` is the single swap-list of everything in the eCTD tooling
that the Egyptian Drug Authority has not yet issued. These tests derive the LIVE provisional inventory
from the actual source files and assert that (a) the register still matches the sources, and (b) every
provisional marker is intact -- so a provisional value cannot be silently promoted to "EDA-final" without
a test failing here. When EDA publishes a final spec, change the source, update the register, and these
pass again (see the register's header for the standing procedure).
"""
import hashlib
import pathlib

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]     # apps/dossier-builder
REPO = ROOT.parents[1]                                 # repo root
ECTD = REPO / 'docs' / 'ctd' / 'ectd'
V0 = ECTD / 'EG-PROVISIONAL-PROFILE-v0'                 # eCTD v3.2.2
V4 = ECTD / 'EG-PROVISIONAL-PROFILE-v4-v0'              # eCTD v4.0
REGISTER = ECTD / 'EG-PROVISIONAL-VALUES.yaml'


def _yaml(path):
    with open(path, encoding='utf-8') as f:
        return yaml.safe_load(f)


def _item(item_id):
    for it in _yaml(REGISTER)['items']:
        if it['id'] == item_id:
            return it
    raise AssertionError(f'register has no item {item_id!r}')


def _tokens(vocab_path, provenance):
    return {v['value'] for v in _yaml(vocab_path)['values'] if v.get('provenance') == provenance}


# ---- the register itself -----------------------------------------------------

def test_register_exists_and_is_provisional():
    reg = _yaml(REGISTER)
    assert reg['status'] == 'PROVISIONAL'
    assert {it['id'] for it in reg['items']} == {
        'registration-type-cv', 'marketing-type-cv',
        'ectd-322-regional-dtd', 'ectd-40-regional-oids',
    }


# ---- 3.2.2 envelope vocabularies --------------------------------------------

def test_registration_type_matches_register():
    reg = _item('registration-type-cv')
    vocab = V0 / 'vocab' / 'registration-type.yaml'
    assert _yaml(vocab)['status'] == 'PROVISIONAL'                                   # marker intact
    assert _tokens(vocab, 'ASSUMPTION') == set(reg['provisional']['assumption_tokens'])
    assert _tokens(vocab, 'EG-DRAFT') == set(reg['provisional']['eg_draft_tokens'])


def test_marketing_type_matches_register():
    reg = _item('marketing-type-cv')
    vocab = V0 / 'vocab' / 'marketing-type.yaml'
    assert _yaml(vocab)['status'] == 'PROVISIONAL'                                   # marker intact
    assert _tokens(vocab, 'ASSUMPTION') == set(reg['provisional']['assumption_tokens'])
    assert _tokens(vocab, 'EG-DRAFT') == set(reg['provisional']['eg_draft_tokens'])


# ---- 3.2.2 regional DTD ------------------------------------------------------

def test_dtd_checksums_match_register():
    """A swap to a different DTD/stylesheet cannot pass unnoticed: live md5 must equal the pinned fingerprint."""
    reg = _item('ectd-322-regional-dtd')
    for rel, want in reg['checksums_md5'].items():
        f = V0 / rel
        assert f.exists(), f'missing provisional util file {rel}'
        got = hashlib.md5(f.read_bytes()).hexdigest()
        assert got == want, f'{rel}: md5 {got} != register {want} -- update the register when EDA issues its DTD'


def test_dtd_writer_still_flags_provisional():
    reg = _item('ectd-322-regional-dtd')
    src = (ROOT / 'engine' / 'dossier_engine' / 'writers' / 'ectd32.py').read_text(encoding='utf-8')
    assert reg['marker_writer'] in src                                              # "not an EDA-issued DTD"


# ---- 4.0 regional OIDs -------------------------------------------------------

def test_v4_oids_are_all_placeholders():
    """Every regional OID root in the v4 CV files must stay a placeholder; a real OID must come with a register update."""
    reg = _item('ectd-40-regional-oids')
    marker = reg['marker']                                                          # EG-PLACEHOLDER
    seen = 0
    for cv in sorted((V4 / 'cv').glob('*.yaml')):
        for line in cv.read_text(encoding='utf-8').splitlines():
            s = line.strip()
            if s.startswith('oid:'):
                seen += 1
                assert marker in s, f'{cv.name}: non-placeholder OID {s!r} -- update the register when EDA registers real OIDs'
    assert seen >= 10, f'expected many v4 OIDs, found only {seen}'


def test_v4_writer_still_flags_provisional():
    reg = _item('ectd-40-regional-oids')
    src = (ROOT / 'engine' / 'dossier_engine' / 'writers' / 'ectd40.py').read_text(encoding='utf-8')
    assert reg['marker_writer'] in src                                              # "not an EDA format"
    assert reg['marker'] in src                                                     # EG-PLACEHOLDER in the writer's own comment
