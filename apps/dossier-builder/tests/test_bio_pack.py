"""EDA's biological products pack (rulepacks/eda.bio.gl004.v5): Module 1 from EDREX.GL.Bioinn.004 v5.0 (25/05/2026) — Annex I for a
new registration, Annex II for re-registration — on the ICH CTD for Modules 2–5, with the biosimilar comparability of
EDREX.GL.Bioinn.005 v4.0. A vaccine, a plasma-derived product and a biosimilar each take what the guideline asks of them; every
Module 1 item sits at an element of the Egyptian Module 1 eCTD tree; a biological is refused on the human pharmaceuticals pack
and the country's biological pack is chosen for it. Made-up products."""
import csv
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'engine'))

from dossier_engine import packs  # noqa: E402
from dossier_engine.profile import Api, Profile, ProfileError  # noqa: E402
from dossier_engine.resolver import resolve  # noqa: E402

BIO = packs.load('eda.bio.gl004.v5')
EG_M1 = HERE.parents[2] / 'docs' / 'ctd' / 'ectd' / 'EG-PROVISIONAL-PROFILE-v0' / 'folders.csv'


def levels(**kw):
    extra = kw.pop('extra', {})
    prof = Profile(biological=True, dossier_kind=kw.pop('dossier_kind', 'innovator'), apis=[Api('Exampligen antigen', 'Example Bio GmbH')],
                   extra=extra, **kw)
    return {s.slot_id.split('@')[0]: s.level for s in resolve(prof, BIO)}


def test_the_pack_is_clean_and_stands_on_the_common_ctd():
    assert packs.lint(BIO) == [] and BIO.base.id == 'ich.ctd.m4.v1' and BIO.egypt and BIO.meta['biological']
    m1 = [r for r in BIO.requirements if r['module'] == 1]
    assert len(m1) == 96 and all(r['sources'][0].startswith('EDREX.GL.Bioinn.004 v5.0') for r in m1)


def test_every_module_1_item_sits_at_an_element_of_the_egyptian_tree():
    tree = {r['ctd_number']: r['kind'] for r in csv.DictReader(EG_M1.open(encoding='utf-8')) if r['ctd_number']}
    for r in (r for r in BIO.requirements if r['module'] == 1):
        for n in r['ectd']['nodes']:
            assert tree.get(n) in ('leaf container', 'pi-doc container'), (r['id'], n, tree.get(n))     # 1.3.1 takes the product information


def test_an_imported_vaccine_new_registration():
    lv = levels(origin='imported', licence='imported', extra={'bio_type': 'vaccine'})
    assert lv['B1-02'] == 'R' and lv['B1-03'] == 'NA'                               # the registration form, not the renewal one
    assert lv['B1-79'] == 'R' and lv['B1-78'] == 'R'                                # the summary protocol; the SOPs of the analysis
    assert lv['B1-06'] == 'NA'                                                       # no Arabic insert for a vaccine
    assert lv['B1-15'] == 'R' and lv['B1-17'] == 'R' and lv['B1-19'] == 'NA'         # PSUR and RMP of an imported product
    assert lv['B1-64'] == 'R' and lv['B1-28'] == 'R' and lv['B1-50'] == 'NA'         # CPP, agency agreement; no local declaration
    assert all(lv[f'B1-{n}'] == 'NA' for n in range(80, 85))                         # no plasma documents
    assert all(lv[f'B1-{n}'] == 'NA' for n in range(67, 72))                         # no reliance documents on the normal pathway
    assert lv['A-02'] == 'R' and lv['M5-07'] == 'O' and lv['M5-04'] == 'O'          # viral safety; not a small molecule's studies


def test_a_local_plasma_derived_product_re_registration():
    lv = levels(origin='local', activity='re_registration', extra={'bio_type': 'plasma_derived', 'plasma_supplier_approved': 'no'})
    assert lv['B1-03'] == 'R' and lv['B1-02'] == 'NA' and lv['B1-11'] == 'R' and lv['B1-16'] == 'R' and lv['B1-15'] == 'NA'
    assert all(lv[f'B1-{n}'] == 'R' for n in range(80, 85)) and lv['B1-54'] == 'R'
    assert lv['B1-64'] == 'NA' and lv['B1-19'] == 'R' and lv['B1-50'] == 'R' and lv['B1-62'] == 'R' and lv['B1-63'] == 'R'
    assert lv['B1-79'] == 'NA'                                                       # the summary protocol is Annex I's (new)


def test_a_biosimilar_on_the_reliance_pathway():
    lv = levels(origin='imported', licence='imported', dossier_kind='generic', extra={'bio_type': 'biosimilar', 'bio_pathway': 'reliance'})
    assert lv['B1-08'] == 'R' and all(lv[f'B1-{n}'] == 'R' for n in range(67, 72))
    assert lv['M4-01'] == 'R' and lv['M2-NCO'] == 'R' and lv['M5-08'] == 'R' and lv['M5-12'] == 'R'   # the comparability exercise
    assert lv['B1-06'] == 'R'                                                        # an Arabic insert unless it is exempt
    assert levels(origin='imported', licence='imported', extra={'ar_insert': 'exempt'})['B1-06'] == 'NA'


def test_a_biological_is_refused_on_the_human_pack_and_its_own_pack_is_chosen():
    human = packs.load('eda.ctd.nta065.v5')
    with pytest.raises(ProfileError) as e:
        resolve(Profile(biological=True, apis=[Api('A', 'B')]), human)
    assert 'P-BIOLOGICAL' in [p['code'] for p in e.value.problems]
    assert packs.for_country('EG')['id'] == 'eda.ctd.nta065.v5'
    assert packs.for_country('EG', biological=True)['id'] == 'eda.bio.gl004.v5'
    assert packs.for_country('SA', biological=True)['id'] == packs.for_country('SA')['id']      # no biological pack there: the country's


def test_the_desk_records_a_biological_and_builds_it_on_its_pack(tmp_path):
    """The decide stage's set_product_class: refused answers with their reason; the eCTD submission type follows the class; the case
    the desk builds is a biological on its pack, its column and questions answered; the CTD report says it."""
    import json
    from dossier_engine.combined.common import Work
    from dossier_engine.combined.ctdzip import pack_of, profile_of
    from dossier_engine.combined.decide.brain import ToolError
    from dossier_engine.combined.decide.store import Store
    from dossier_engine.combined.report import Doc, bio_section
    w = Work(tmp_path / 'w')
    (w.root / 'dossier.json').write_text(json.dumps({'ectd': {'envelope': {'submission_type': 'maa', 'registration': 'imported-finished'},
                                                              'substances': {'Antigen': {'substance': 'exampligen antigen'}}}}), encoding='utf-8')
    st = Store(w, None)
    for bad, why in (({'class': 'vaccine', 'evidence': 'x'}, '«class» is'), ({'class': 'biological', 'bio_type': 'serum', 'evidence': 'x'}, '«bio_type»'),
                     ({'class': 'biological', 'bio_type': 'vaccine', 'pathway': 'slow', 'evidence': 'x'}, '«pathway»'),
                     ({'class': 'biological', 'bio_type': 'vaccine', 'solvent': 'yes', 'evidence': 'x'}, '«solvent» is true or false'),
                     ({'class': 'biological', 'bio_type': 'vaccine'}, '«evidence» is missing')):
        with pytest.raises(ToolError) as e:
            st.product_class(bad)
        assert why in str(e.value), (bad, str(e.value))
    assert st.product_class({'class': 'biological', 'bio_type': 'vaccine', 'pathway': 'normal', 'evidence': 'SmPC p. 3: a vaccine',
                             'solvent': True}) == 'Recorded.'
    E = json.loads((w.root / 'dossier.json').read_text(encoding='utf-8'))['ectd']
    assert E['envelope']['submission_type'] == 'maa-nt' and pack_of(E) == 'eda.bio.gl004.v5'
    prof = profile_of(E['envelope'], E)
    assert prof.biological and prof.dossier_kind == 'innovator' and prof.extra['bio_type'] == 'vaccine' and prof.extra['solvent'] == 'yes'
    lv = {s.slot_id.split('@')[0]: s.level for s in resolve(prof, BIO)}
    assert lv['B1-79'] == 'R' and lv['B1-44'] == 'R' and lv['B1-76'] == 'R' and lv['B1-06'] == 'NA'      # summary protocol, the solvent's papers
    for kind, path, sub in (('biosimilar', 'normal', 'maa-bios'), ('recombinant', 'fast_track', 'maa-ft'), ('other', 'reliance_2', 'maa-rl2')):
        st.product_class({'class': 'biological', 'bio_type': kind, 'pathway': path, 'evidence': 'x'})
        assert json.loads((w.root / 'dossier.json').read_text(encoding='utf-8'))['ectd']['envelope']['submission_type'] == sub
    st.product_class({'class': 'human', 'evidence': 'a tablet'})
    E = json.loads((w.root / 'dossier.json').read_text(encoding='utf-8'))['ectd']
    assert E['envelope']['submission_type'] == 'maa' and pack_of(E) == 'eda.ctd.nta065.v5' and not profile_of({}, E).biological
    doc = Doc('t')
    bio_section(doc, {'product_class': {'class': 'biological', 'bio_type': 'vaccine', 'pathway': 'normal'}, 'envelope': {'submission_type': 'maa-nt'}})
    text = json.dumps(doc.blocks, ensure_ascii=False)
    assert 'المستحضر الحيوي' in text and 'لقاح' in text and 'EDREX.GL.Bioinn.004' in text and 'maa-nt' in text


def test_the_ebox_stage_makes_a_biological_dossier_on_its_pack(tmp_path):
    """eBOX's full program takes the desk's biological on EDA's biological pack: the case as the desk read it (no fallback to the
    defaults), Module 1 of GL.Bioinn.004 with its conditions, the store's gate counting what is missing, and the store removed after
    the review. Made-up product."""
    import json
    from dossier_engine.combined import ebox
    from dossier_engine.combined.common import Work
    w = Work(tmp_path / 'w')
    (tmp_path / 'ctd').mkdir()
    w.save('plan.json', {'docs': []})
    w.save('assembled.json', {'folder': str(tmp_path / 'ctd')})
    w.save('dossier.json', {'names': {'product': 'Exampligen vaccine'}, 'ectd': {
        'country': 'EG', 'envelope': {'submission_type': 'maa-nt', 'invented_name': 'Exampligen', 'applicant': 'Example Bio Co.'},
        'product_class': {'class': 'biological', 'bio_type': 'vaccine', 'pathway': 'normal', 'solvent': True, 'evidence': 'SmPC p. 3'},
        'substances': {'Antigen': {'substance': 'exampligen antigen'}}}})
    m = ebox.make(w)
    assert m['meta']['id'] == 'eda.bio.gl004.v5' and m['pk'].id == 'eda.bio.gl004.v5'
    prof = m['st'].dossier(m['did'])['profile']
    assert prof['biological'] is True and prof['extra']['bio_type'] == 'vaccine' and prof['extra']['solvent'] == 'yes'   # not the defaults
    lv = {s.slot_id.split('@')[0]: s.level for s in m['st'].slots(m['did'])}
    assert lv['B1-79'] == 'R' and lv['B1-76'] == 'R' and lv['B1-06'] == 'NA'
    out = ebox.run(w)
    assert out['pack'] == 'eda.bio.gl004.v5' and out['missing_required'] > 0 and out['working_copy'] is False
    eb = ebox.release(w)
    assert eb['store'] is None and not (w.root / 'ebox').exists()


def _pi_work(tmp_path, origin):
    """A made-up biological's work folder with the product information the corrections stage wrote (fixed.json `pi`)."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    from dossier_engine.combined.common import Work
    w = Work(tmp_path / 'w')
    (tmp_path / 'ctd').mkdir()
    pis = []
    for t, lang in (('spc', 'en'), ('pl', 'en'), ('outer', 'en'), ('impack', 'en'), ('pl', 'ar')):
        f = tmp_path / f'{t}-{lang}.pdf'
        c = canvas.Canvas(str(f), pagesize=A4)
        c.drawString(72, 760, f'Exampligen {t} {lang}')
        c.save()
        pis.append({'type': t, 'lang': lang, 'pdf': str(f), 'title': f'{t} ({lang})'})
    w.save('fixed.json', {'docs': {}, 'pi': pis})
    w.save('plan.json', {'docs': []})
    w.save('assembled.json', {'folder': str(tmp_path / 'ctd')})
    w.save('dossier.json', {'names': {'product': 'Exampligen'}, 'ectd': {
        'country': 'EG', 'envelope': {'submission_type': 'maa-nt', 'invented_name': 'Exampligen', 'applicant': 'Example Bio Co.',
                                      'registration': 'imported-finished' if origin == 'imported' else 'local'},
        'product_class': {'class': 'biological', 'bio_type': 'recombinant', 'pathway': 'normal', 'evidence': 'SmPC p. 1'},
        'substances': {'Antigen': {'substance': 'exampligen antigen'}}}})
    return w


@pytest.mark.parametrize('origin,english', [('imported', 'B1-05'), ('local', 'B1-10')])
def test_the_product_information_the_program_wrote_goes_to_its_own_items(tmp_path, origin, english):
    """The biological pack keeps the SmPC, the English insert and the Arabic insert in items of their own (all at 1.3.1): the
    program's English leaflet is the English insert's item (imported B1-05, local B1-10), not the SmPC's, so that item is not shown
    missing; the Arabic leaflet is B1-06; the labelling texts, with no item of their own, stay with the SmPC. Made-up product."""
    from dossier_engine.combined import ebox
    w = _pi_work(tmp_path, origin)
    m = ebox.make(w)
    lv = {s.slot_id.split('@')[0]: s.level for s in m['st'].slots(m['did'])}
    assert lv[english] in ('R', 'O') and lv['B1-06'] in ('R', 'O'), lv
    at = {Path(p['path']).stem: p['item'].split('@')[0] for p in m['placed']}
    assert at == {'spc-en': 'B1-04', 'pl-en': english, 'outer-en': 'B1-04', 'impack-en': 'B1-04', 'pl-ar': 'B1-06'}, at


def test_a_leaflet_whose_own_item_does_not_apply_stays_where_its_node_takes_it(tmp_path):
    """An Arabic leaflet of a vaccine (no Arabic insert is asked of a vaccine: B1-06 does not apply) is not dropped: it goes where
    its node takes it, as before (the first item at 1.3.1). Made-up product."""
    from dossier_engine.combined import ebox
    w = _pi_work(tmp_path, 'imported')
    d = w.load('dossier.json')
    d['ectd']['product_class']['bio_type'] = 'vaccine'
    w.save('dossier.json', d)
    m = ebox.make(w)
    at = {Path(p['path']).stem: p['item'].split('@')[0] for p in m['placed']}
    assert at['pl-ar'] == 'B1-04' and at['pl-en'] == 'B1-05' and at['spc-en'] == 'B1-04', at
