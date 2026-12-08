"""Regulatory Reviewer: pack lint, review run on a seeded dossier, response cycle, letters, sign-off, AI suggestions."""
import io, json
import pytest
from fastapi.testclient import TestClient
from fixtures_pdf import make_pdf_lines
from dossier_engine import packs
from dossier_engine.app.api import create_app
from dossier_engine.review import pack as rpack, checks

PROFILE = dict(dossier_kind='generic', origin='local', licence='own', activity='new', pharmacopoeial=True, dosage_specifics=['coated'],
               apis=[dict(name='Paracetamol', manufacturer='Granules India', option='CEP')])
PRODUCT = dict(name='Examplol 500 mg', dosageform='film-coated tablet', manufacturer='Example Pharma', indication='pain-and-fever')
ENV = dict(tracking='P-MAA-0001', applicant='Example Pharma S.A.E.', invented_name='Examplol 500 mg film-coated tablets', inn=['paracetamol'], description='Initial MAA', portal_id='EXAMPLE-0001')
DATA = {'apis': [dict(name='Paracetamol', manufacturer='Granules India', option='CEP', spec_standard='Ph. Eur. 11.5', cep_no='R1-CEP 2019-123', cep_status='valid', address_gmp='Plot 1, Hyderabad')],
        'batches': [dict(no='EX-23-001', kind='fpp', size='120000', scale='pilot', date='2025-02-10', site='Cairo'),
                    dict(no='PA-001', kind='api', api='Paracetamol', size='50 kg'), dict(no='PA-002', kind='api', api='Paracetamol', size='50 kg')],
        'specs': {'product': [dict(test='Description', limit='white tablets'), dict(test='Identification', limit='IR + HPLC'), dict(test='Assay', limit='95.0–105.0%'),
                              dict(test='Related substances', limit='NMT 0.2%'), dict(test='Dissolution', limit='NLT 80% (Q) in 30 min')]},
        'results': {'EX-23-001': {'Description': 'white tablets', 'Identification': 'complies', 'Assay': '99.1', 'Related substances': '0.05', 'Dissolution': '94'}},
        'composition': [dict(name='Paracetamol', standard='Ph. Eur.', function='active', grade='powder'), dict(name='Opadry II white', standard='in-house', function='', grade='85F18422')]}


def test_pack_is_clean_and_cited():
    p = rpack.load()
    assert rpack.lint(p, packs.load('eda.ctd.nta065.v5'), checks.CHECKS) == []
    assert p.counts()['total'] >= 80
    for q in p.questions:
        assert q['source'].get('code'), q['id']
        if q['layer'] == 'intl':
            assert q['anchor']['code'], q['id']
        assert q['question']['ar'] and q['deficiency']['ar'], q['id']


@pytest.fixture()
def seeded(tmp_path):
    c = TestClient(create_app(tmp_path / 'ws'))
    did = c.post('/api/dossiers', json=dict(name='Examplol 500 mg FCT', profile=PROFILE, product=PRODUCT, envelope=ENV)).json()['id']

    def up(slot, name, lines, title):
        pdf = make_pdf_lines(tmp_path / name, lines, title)
        r = c.post(f'/api/dossiers/{did}/slots/{slot}/documents', files={'file': (name, io.BytesIO(pdf.read_bytes()), 'application/pdf')}, data={'meta': json.dumps({})})
        assert r.status_code == 201, r.text
    up('M1-43', 'cover.pdf', ['Cover letter', 'We confirm that the submitted data are true, complete and correct.'], 'Cover letter')
    up('P-12', 'imp.pdf', ['Impurities', 'Potential impurities discussed per ICH Q3A. Elemental impurities risk assessment per ICH Q3D attached. Mutagenic impurities assessed per ICH M7. Benzene: not used.'], '3.2.P.5.5')
    up('P-02', 'dev.pdf', ['Pharmaceutical development', 'Reference product: Referenzol 500 mg. QTPP defined. Critical quality attributes (CQA) and critical process parameters (CPP) identified.'], '3.2.P.2')
    up('P-07', 'pv.pdf', ['Process validation', 'Summary of results for one batch only.'], '3.2.P.3.5')
    assert c.put(f'/api/dossiers/{did}/data', json=DATA).status_code == 200
    return c, did


def test_review_run_findings_and_verdicts(seeded):
    c, did = seeded
    r = c.post(f'/api/dossiers/{did}/review', json={'strictness': 'international', 'actor': 'mona'})
    assert r.status_code == 201, r.text
    run, fs = r.json()['run'], r.json()['findings']
    q = {f['question_id']: f for f in fs}
    assert run['verdict'] == 'not_ready' and run['dept_verdicts']['screening']['verdict'] == 'reject'      # 26 required M1 items missing
    assert q['SC-COVER-01']['verdict'] == 'adequate' and q['SC-COVER-01']['payload']['evidence'][0]['page'] == 1
    assert q['QM-S32-02']['verdict'] == 'adequate' and q['QM-P2-01']['verdict'] == 'adequate'
    assert q['QM-P35-01']['verdict'] == 'deficient' and q['QM-P35-01']['origin'] == 'text'
    assert q['QM-P54-01']['verdict'] == 'deficient' and q['QM-P54-01']['severity'] == 'critical'
    assert q['QM-P1-01']['verdict'] == 'deficient' and 'Opadry' in q['QM-P1-01']['payload']['evidence'][1]['value']
    assert q['SC-CEP-01']['verdict'] == 'adequate' and q['QM-P51-01']['verdict'] == 'adequate'
    assert any(f['question_id'].startswith('MISSING-M1-') and f['severity'] == 'critical' for f in fs)
    assert any(f['question_id'].startswith('NP040-') and f['origin'] == 'data' for f in fs)       # the data cross-checks flow into the quality findings
    assert run['clock']['track'] == 'c2_track_c' and [s['wds'] for s in run['clock']['stages']] == [15, 60, 10, 60]
    assert all(f['payload']['source'].get('code') for f in fs)
    # the international layer is present at the default strictness and absent at 'eda'
    assert any(f['layer'] == 'intl' for f in fs)
    r2 = c.post(f'/api/dossiers/{did}/review', json={'strictness': 'eda'}).json()
    assert not any(f['layer'] == 'intl' for f in r2['findings'])
    assert r2['run']['previous_run_id'] == run['id'] and set(r2['run']['diff']) == {'closed', 'new', 'still_open'}
    assert len(c.get(f'/api/dossiers/{did}/review').json()['runs']) == 2


def test_response_cycle_reassess_and_override(seeded):
    c, did = seeded
    r = c.post(f'/api/dossiers/{did}/review', json={}).json()
    run, q = r['run'], {f['question_id']: f for f in r['findings']}
    rid, f = run['id'], q['QM-P54-01']
    assert c.post(f'/api/dossiers/{did}/review/{rid}/findings/{f["id"]}/responses', json={'text': '', 'by': 'mona'}).status_code == 422
    r = c.post(f'/api/dossiers/{did}/review/{rid}/findings/{f["id"]}/responses', json={'text': 'Second batch EX-23-002 added.', 'by': 'mona'})
    assert r.status_code == 201 and r.json()['finding']['status'] == 'answered'
    r = c.post(f'/api/dossiers/{did}/review/{rid}/findings/{f["id"]}/reassess').json()
    assert r['finding']['status'] == 'not_accepted' and r['finding']['verdict'] == 'deficient'          # nothing changed yet
    data = json.loads(json.dumps(DATA))
    data['batches'].append(dict(no='EX-23-002', kind='fpp', size='120000', scale='pilot', date='2025-03-01', site='Cairo'))
    data['results']['EX-23-002'] = dict(data['results']['EX-23-001'])
    c.put(f'/api/dossiers/{did}/data', json=data)
    r = c.post(f'/api/dossiers/{did}/review/{rid}/findings/{f["id"]}/reassess').json()
    assert r['finding']['status'] == 'accepted' and r['finding']['verdict'] == 'adequate'
    assert r['finding']['responses'][-1]['result'] == 'accepted'
    # override needs a reason and lands in the audit log
    f2 = q['QM-P35-01']
    assert c.post(f'/api/dossiers/{did}/review/{rid}/findings/{f2["id"]}', json={'action': 'override', 'verdict': 'adequate', 'by': 'karim'}).status_code == 422
    r = c.post(f'/api/dossiers/{did}/review/{rid}/findings/{f2["id"]}', json={'action': 'override', 'verdict': 'adequate', 'reason': 'validation in annex', 'by': 'karim'}).json()
    assert r['finding']['origin'] == 'human' and r['finding']['override']['reason'] == 'validation in annex'
    events = [a['event'] for a in c.get(f'/api/dossiers/{did}/audit').json()]
    assert 'review.run' in events and 'review.finding.override' in events and 'review.finding.reassessed' in events


def test_letter_report_sign_off_and_ai(seeded):
    c, did = seeded
    r = c.post(f'/api/dossiers/{did}/review', json={}).json()
    rid = r['run']['id']
    assert c.get(f'/api/dossiers/{did}/review/{rid}/letters/quality/file').status_code == 404
    m = c.post(f'/api/dossiers/{did}/review/{rid}/letters/quality').json()
    assert m['docx'] and m['items'] > 5
    d = c.get(f'/api/dossiers/{did}/review/{rid}/letters/quality/file?fmt=docx')
    assert d.status_code == 200 and d.content[:2] == b'PK' and 'attachment' in d.headers['content-disposition']
    p = c.get(f'/api/dossiers/{did}/review/{rid}/letters/quality/file?fmt=pdf')
    assert p.status_code == 200 and p.content[:5] == b'%PDF-'
    assert c.post(f'/api/dossiers/{did}/review/{rid}/reports/quality').status_code == 201
    # second assessor must be a different person
    assert c.post(f'/api/dossiers/{did}/review/{rid}/sign', json={'role': 'assessor', 'by': 'mona'}).status_code == 200
    assert c.post(f'/api/dossiers/{did}/review/{rid}/sign', json={'role': 'peer', 'by': 'mona'}).status_code == 422
    run = c.post(f'/api/dossiers/{did}/review/{rid}/sign', json={'role': 'peer', 'by': 'karim'}).json()['run']
    assert run['signed']['peer']['by'] == 'karim'
    grevp = [f for f in c.get(f'/api/dossiers/{did}/review/{rid}').json()['findings'] if f['question_id'] == 'IN-GREVP-01'][0]
    assert grevp['verdict'] == 'adequate'
    # AI: prompt carries the section's documents; a suggestion never enters the letter before confirmation
    pr = c.get(f'/api/dossiers/{did}/review/{rid}/ai?dept=quality&ctd=3.2.P.5').json()
    assert 'imp.pdf' in [x['filename'] for x in pr['documents']] and 'Return ONLY a JSON object' in pr['prompt']
    fid = pr['findings'][0]
    ans = {'answers': [{'id': fid, 'verdict': 'deficient', 'finding_en': 'The applicant should provide X.', 'finding_ar': 'يجب تقديم X.',
                        'evidence': [{'doc': 'imp.pdf', 'page': 1, 'excerpt': 'Potential impurities discussed'}, {'doc': 'imp.pdf', 'page': 1, 'excerpt': 'text that is not there'}], 'confidence': 0.8}]}
    r = c.post(f'/api/dossiers/{did}/review/{rid}/ai', json={'answers': ans}).json()
    f = r['findings'][0]
    assert f['payload']['ai']['evidence'][0]['verified'] is True and f['payload']['ai']['evidence'][1]['verified'] is False
    before = c.post(f'/api/dossiers/{did}/review/{rid}/letters/quality').json()['items']
    r = c.post(f'/api/dossiers/{did}/review/{rid}/findings/{fid}', json={'action': 'confirm', 'by': 'mona'}).json()
    assert r['finding']['origin'] == 'ai' and r['finding']['confirmed_by'] == 'mona' and r['finding']['verdict'] == 'deficient'
    assert c.post(f'/api/dossiers/{did}/review/{rid}/ai/server?ids=' + fid).status_code == 501     # no key on this machine
    pack = c.get('/api/review/pack').json()
    assert pack['lint'] == [] and pack['counts']['total'] >= 80 and any(d['id'] == 'cadc' for d in pack['departments'])


def test_reliance_route_abbreviates_and_adds_reliance_questions(seeded):
    c, did = seeded
    r = c.post(f'/api/dossiers/{did}/review', json={'reliance': True}).json()
    fs = r['findings']
    assert any(f['dept'] == 'reliance' for f in fs)
    assert all(f['severity'] != 'critical' or f['payload'].get('abbreviated') is None for f in fs if f['dept'] == 'quality' and not f['question_id'].startswith('MISSING-'))
    assert r['run']['clock']['track'] == 'c2_track_c'


def test_a_biological_is_asked_the_biologicals_specification_question_not_q6a():
    """His vaccine's 3.2.S.4.5 and 3.2.P.5.6 (7/12) were each asked to justify the specification with the ICH Q6A decision trees —
    a guideline for chemical substances. A biological is asked IN-Q6B-01 (ICH Q6B, the WHO recommendations or the monograph for
    a vaccine) on the same items; a chemical product still IN-Q6A-01. Made-up profiles."""
    from dossier_engine import expr
    from dossier_engine.profile import Profile
    p = rpack.load()

    def asked(prof):                                        # as the review run asks them (review/run.py run_review)
        env, out = {**prof.env(), 'reliance': False, 'strictness': 'international'}, set()
        for q in p.questions:
            try:
                if expr.evaluate(q.get('applies', 'true'), env):
                    out.add(q['id'])
            except expr.ExprError:
                continue
        return out
    chemical, vaccine = asked(Profile()), asked(Profile(biological=True, dossier_kind='innovator'))
    assert 'IN-Q6A-01' in chemical and 'IN-Q6B-01' not in chemical
    assert 'IN-Q6B-01' in vaccine and 'IN-Q6A-01' not in vaccine
    q6b = p.by_id['IN-Q6B-01']
    assert q6b['evidence']['slots'] == p.by_id['IN-Q6A-01']['evidence']['slots'] and p.scope(q6b) == 'core'
    assert 'Q6A' not in q6b['question']['en'] + q6b['deficiency']['en']


def test_a_biological_is_not_asked_a_chemical_substances_questions():
    """His vaccine (8/12) was asked for its antigen's IUPAC name and CAS number, its NMR spectra, its impurities against ICH Q3A, its
    elemental and mutagenic impurities (ICH Q3D, M7) and a synthesis's solvents, the Q6A universal tests, its regulatory starting
    material's synthetic steps (ICH Q11), the executed record of a BE batch, a Q1E extrapolation and a Q1B photostability study:
    each a chemical substance's question, by the guideline's own scope (Q3A, Q3B, Q6A and M7 do not cover biologicals, Q3D not
    vaccines; Q5C rests a biological's shelf life on real-time data and decides light case by case). A biological is not asked
    them; a chemical product still is, and a biological is still asked the questions that are its own. Made-up profiles."""
    from dossier_engine import expr
    from dossier_engine.profile import Api, Profile
    p = rpack.load()

    def asked(prof):                                        # as the review run asks them (review/run.py run_review)
        env, out = {**prof.env(), 'reliance': False, 'strictness': 'international'}, set()
        for q in p.questions:
            try:
                if expr.evaluate(q.get('applies', 'true'), env):
                    out.add(q['id'])
            except expr.ExprError:
                continue
        return out
    chemical_only = {'QM-S11-01', 'QM-S12-01', 'QM-S13-01', 'QM-S31-01', 'QM-S32-01', 'QM-S32-02', 'QM-S41-01', 'QM-P51-01',
                     'QM-P55-01', 'QM-R11-01', 'IN-Q11-01', 'IN-Q1E-01', 'IN-Q1B-01', 'IN-Q6A-01'}
    api = Api(name='Exampline', manufacturer='Example Chemicals', option='FULL')
    chemical = asked(Profile(apis=[api]))
    vaccine = asked(Profile(biological=True, dossier_kind='innovator', admin_route='parenteral', dosage_specifics=['sterile', 'suspension'],
                            apis=[Api(name='Exampligen antigen', manufacturer='Example Biologicals', option='FULL')]))
    assert chemical_only <= chemical
    assert not chemical_only & vaccine
    assert {'IN-Q6B-01', 'IN-NITRO-01', 'IN-EL-01', 'IN-CCI-01', 'IN-STER-01', 'IN-INUSE-01', 'QM-S5-01', 'QM-S6-01', 'QM-P8-01'} <= vaccine
    for qid in chemical_only - {'IN-Q6A-01'}:               # each says why, beside its condition
        assert 'biological' in p.by_id[qid]['applies']


def test_a_biological_is_not_asked_a_generics_bioequivalence_tables_nor_q3b_nor_a_chemicals_stress_testing():
    """His vaccine (8/12) was still asked for the bioequivalence summary tables of GL.CAPP.024 (a generic's BE study), for its
    organic impurities against ICH Q3B (which does not cover biological/biotechnological products) and for forced degradation to
    10-30% with chromatograms per API (a chemical's stress testing: a biological's follows ICH Q5C). A biological is not asked them;
    a chemical product is, as before; each says why beside its condition. Made-up profiles."""
    from dossier_engine import expr
    from dossier_engine.profile import Api, Profile
    p = rpack.load()

    def asked(prof):                                        # as the review run asks them (review/run.py run_review)
        env, out = {**prof.env(), 'reliance': False, 'strictness': 'international'}, set()
        for q in p.questions:
            try:
                if expr.evaluate(q.get('applies', 'true'), env):
                    out.add(q['id'])
            except expr.ExprError:
                continue
        return out
    three = {'BE-43', 'CD-A3-04', 'ST-26'}
    chemical = asked(Profile(apis=[Api(name='Exampline', manufacturer='Example Chemicals', option='FULL')]))
    vaccine = asked(Profile(biological=True, dossier_kind='innovator', admin_route='parenteral', dosage_specifics=['sterile', 'suspension'],
                            apis=[Api(name='Exampligen antigen', manufacturer='Example Biologicals', option='FULL')]))
    assert three <= chemical
    assert not three & vaccine
    assert {'IN-Q6B-01', 'QM-P8-01'} <= vaccine
    for qid in three:
        assert 'biological' in p.by_id[qid]['applies']


def test_a_vaccine_for_injection_is_asked_an_injections_questions_not_a_tablets():
    """His vaccine (7/12), a suspension for injection, was asked for its dissolution, disintegration, friability and water content:
    the case the desk builds kept the profile's defaults, an oral tablet, whatever its dosage form said. The case reads the dosage
    form — the reading of the product sheet's list (routes.py) — where the dossier does not say it itself: an injection is
    parenteral and sterile, a ready suspension a suspension; it is asked for its sterility, endotoxins, container closure and
    sterilisation, never a tablet's tests, nor the particulate matter of a solution, nor the diluents of one made up or diluted. A tablet is asked as before, and a powder for an
    oral solution keeps a tablet's route and no more (his other dossier: nothing of its review changes). Made-up dossiers."""
    from dossier_engine import expr
    from dossier_engine.combined.ctdzip import profile_of
    from dossier_engine.routes import specifics_of
    p = rpack.load()

    def asked(prof):                                        # as the review run asks them (review/run.py run_review)
        env, out = {**prof.env(), 'reliance': False, 'strictness': 'international'}, set()
        for q in p.questions:
            try:
                if expr.evaluate(q.get('applies', 'true'), env):
                    out.add(q['id'])
            except expr.ExprError:
                continue
        return out
    vaccine = {'product': {'dosageform': 'suspension for injection'}, 'substances': {'Antigen': {'substance': 'exampligen antigen'}},
               'product_class': {'class': 'biological', 'bio_type': 'vaccine', 'pathway': 'normal', 'evidence': 'x'}}
    prof = profile_of({}, vaccine)
    assert prof.biological and prof.admin_route == 'parenteral' and prof.dosage_specifics == ['sterile', 'suspension']
    q = asked(prof)
    assert not q & {'CD-65-03', 'CD-A1-01', 'CD-A1-02', 'CD-A1-03', 'CD-A1-04', 'CD-A1-05', 'CD-A2-01', 'CD-A3-06', 'CD-A4-01', 'CD-A5-03',
                    'IN-DISS-01', 'CD-A1-06', 'ST-19'}               # a ready suspension: not made up nor diluted (ST-19)
    assert {'CD-A1-07', 'CD-A1-08', 'CD-A4-02', 'CD-A4-03', 'IN-CCI-01', 'IN-STER-01', 'IN-EL-01', 'QM-P2-03'} <= q
    tablet = asked(profile_of({}, {'product': {'dosageform': 'Film-coated tablets'}}))
    assert {'CD-65-03', 'CD-A1-02', 'CD-A1-04', 'CD-A1-05', 'IN-DISS-01', 'CD-A4-01'} <= tablet and not tablet & {'CD-A4-02', 'IN-STER-01'}
    assert asked(profile_of({}, {'product': {'dosageform': 'powder for oral solution'}})) == asked(profile_of({}, {}))
    solution = asked(profile_of({}, {'product': {'dosageform': 'solution for injection'}}))
    assert {'CD-A1-06', 'CD-A4-02', 'ST-19'} <= solution                     # a solution for injection: its particulate matter, its diluents
    assert profile_of({}, {**vaccine, 'ctd_profile': {'admin_route': 'oral'}}).admin_route == 'oral'     # the dossier's own word stands
    for form, solvent, want in (('Powder for solution for injection', True, ['sterile', 'powder_inj_with_solvent']),
                                ('Lyophilised powder for injection with solvent', False, ['sterile', 'powder_inj_with_solvent']),
                                ('Powder for injection', False, ['sterile']), ('Eye drops, suspension', False, ['suspension']),
                                ('Powder for oral suspension', False, []), ('Oral suspension', False, ['suspension']),
                                ('معلق للحقن', False, ['sterile', 'suspension']), ('Film-coated tablets', False, []), ('', False, [])):
        assert specifics_of(form, solvent) == want, form
