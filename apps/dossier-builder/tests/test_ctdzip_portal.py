"""Item D — the CTD One Submission package (ctd.zip) is wrapped for the EDA MA Submission Portal
(EDREX:NP.BioInn/CAPP.001 v1/2026): the ZIP's single root folder is the «regulatory activity + submission» number
(a new registration → 00_1), the navigator still shows the product's invented name, and folder/file names carry none
of the portal's forbidden characters «* ? % & #» (notice §6.3)."""
from datetime import date
import pytest
from fixtures_pdf import make_pdf
from dossier_engine import packs
from dossier_engine.profile import Profile, Api
from dossier_engine.resolver import resolve
from dossier_engine.writers.ctd import write, clean
from dossier_engine.combined.ctdzip import portal_folder


def test_portal_folder_maps_the_submission_type_to_the_activity_and_submission_number():
    # a new marketing-authorisation application (maa…) is the New Registration activity 00; initial submission → 00_1 (§5.2)
    for st in ('maa', 'maa-inn', 'maa-nt', 'maa-ft', 'maa-sb', 'maa-rl1', 'maa-rl2', 'maa-bios'):
        assert portal_folder({'submission_type': st}) == '00_1', st
    # every other regulatory activity starts at 01
    for st in ('renewal', 'var-pac-b', 'var-pac-ii', 'np-majqualc', 'ipv-admc', 'ibv-minqualc', 'asmf', 'cep', 'withdrawal'):
        assert portal_folder({'submission_type': st}) == '01_1', st
    # a missing type defaults to a new registration
    assert portal_folder({}) == '00_1' and portal_folder(None) == '00_1'


def test_the_name_cleaner_strips_the_portal_forbidden_characters():
    out = clean('Safety % Efficacy & Cost #1 of *x? data')
    assert not any(c in out for c in '*?%&#'), out
    assert 'Safety' in out and 'Efficacy' in out and 'Cost' in out


@pytest.fixture()
def slots():
    p = Profile(licence='own', activity='re_registration', dosage_specifics=['coated'], pharmacopoeial=True,
                apis=[Api('Paracetamol', 'Granules India', 'CEP')])
    return resolve(p, packs.load('eda.ctd.nta065.v5'), today=date(2026, 11, 6))


def test_the_root_folder_is_the_portal_code_while_the_navigator_shows_the_product(tmp_path, slots):
    f = str(make_pdf(tmp_path / 'x.pdf', 'x'))
    files = {s.slot_id: [dict(file=f)] for s in slots if s.active and s.req_id not in ('M1-07', 'P-07')}
    rep = write(tmp_path / 'out', '00_1', slots, files, nav_title='Dramrin 50 mg')
    assert rep['path'].replace('\\', '/').endswith('/00_1')              # the single root folder is the portal code
    assert (tmp_path / 'out' / '00_1' / '00-checklist.csv').is_file()    # module folders and helpers sit inside it
    assert any(x.startswith('Module 1/') for x in rep['files'])
    nav = (tmp_path / 'out' / '00_1' / '00-navigator.html').read_text(encoding='utf-8')
    assert '<title>Dramrin 50 mg - CTD navigator</title>' in nav         # the product name is the navigator title, not 00_1


def test_the_portal_instructions_and_effective_date_are_the_verified_ones():
    """The package is wrapped for the EDA MA Submission Portal — EDREX NP.BioInn/CAPP.001 v1/2026, effective 20/12/2026
    (verified from the live EDA source). These are the firm instrument (published), so they are asserted directly: the
    effective date cannot be changed silently without this test forcing a re-verification against the source."""
    from dossier_engine.combined import ctdzip
    assert ctdzip.PORTAL == 'EDREX NP.BioInn/CAPP.001 v1/2026'
    assert ctdzip.PORTAL_EFFECTIVE == '20/12/2026'
    # the build line and ctdzip.json both carry them, so the report can state the portal and when it takes effect
    import inspect
    src = inspect.getsource(ctdzip.run)
    assert "'portal': PORTAL" in src and "'portal_effective': PORTAL_EFFECTIVE" in src


def test_the_3_2_2_backbone_names_the_eg_draft_and_stays_provisional(tmp_path):
    """The eCTD 3.2.2 regional backbone names the EDA Module 1 draft v1.0/2026 it is structured on, and keeps the
    'not an EDA-issued DTD' marker (guarded too by test_provisional_watch) — the UUID identifier, no OID."""
    from datetime import date
    from dossier_engine.writers.ectd32 import write, Envelope, Product, Doc
    f = str(make_pdf(tmp_path / 'cover.pdf', 'cover'))
    env = Envelope(identifier='11111111-2222-4333-8444-555555555555', submission_type='maa', tracking=['T-1'],
                   unit='initial', applicant='Acme Pharma', invented_name='Dramrin', registration='local',
                   marketing='local', inn=['paracetamol'])
    prod = Product(name='Dramrin', dosageform='tablet', manufacturer='Acme', indication='pain')
    write(tmp_path / 'seq', env, prod, [Doc(node='1.0', file=f, title='Cover letter')])
    xml = (tmp_path / 'seq' / '0000' / 'm1' / 'eg' / 'eg-regional.xml').read_text(encoding='utf-8')
    assert 'drafts v1.0/2026' in xml                                     # names the EDA Module 1 eCTD draft (D1)
    assert 'not an EDA-issued DTD' in xml                                # the provisional marker stays intact
    assert '<identifier>11111111-2222-4333-8444-555555555555</identifier>' in xml   # a UUID, not an OID
    assert '2.16.840' not in xml and '2.25.' not in xml                  # no OID on the 3.2.2 track
