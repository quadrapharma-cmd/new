"""The product's materials classified, and EDA's rules applied to each class (dossier_engine/materials.py, rulepacks/
eda.ctd.nta065.v5/materials.yaml): an API on EDA's list of atypical APIs, or one EDA accepted, takes the shortened DMF of
NP.CAPP.066 v3 (S.3.1, S.4.2–4.3, S.5 and S.7 optional; the others required with what is enough; a free TSE/BSE declaration); a
candidate or a family member keeps the full DMF with what to do; an excipient is compendial or not, novel, or of human or animal
origin, and the last two set the matrix's 3.2.A.3 and 3.2.A.2. Made-up products and companies."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'engine'))

from dossier_engine import materials, packs  # noqa: E402
from dossier_engine.profile import Api, Profile  # noqa: E402
from dossier_engine.resolver import resolve  # noqa: E402

EG = packs.load('eda.ctd.nta065.v5')
OPTIONAL = ('S-06', 'S-09', 'S-12', 'S-14')                # S.3.1, S.4.2–4.3, S.5, S.7
REQUIRED = ('S-01', 'S-02', 'S-03', 'S-04', 'S-05', 'S-07', 'S-08', 'S-10', 'S-11', 'S-13')


def slots(*apis, excipients=()):
    prof = Profile(apis=list(apis), excipients=list(excipients))
    return prof, {s.slot_id: s for s in resolve(prof, EG)}


def test_an_api_on_edas_list_takes_the_shortened_dmf():
    a = Api('Sodium Chloride BP', 'Example Salt Co.')
    _, by = slots(a)
    assert all(by[f'{r}@{a.key}'].level == 'O' for r in OPTIONAL)
    assert all(by[f'{r}@{a.key}'].level == 'R' for r in REQUIRED)
    notes = ' '.join(x['en'] for x in by[f'S-05@{a.key}'].reasons if x.get('note'))
    assert 'brief description' in notes and 'TSE/BSE declaration' in notes and 'NP.CAPP.066' in notes
    s15 = ' '.join(x['ar'] for x in by[f'S-15@{a.key}'].reasons)
    assert 'غير نمطية' in s15 and 'Sodium Chloride' in s15
    assert by[f'S-05@{a.key}'].item['atypical'] is True and by[f'S-05@{a.key}'].item['atypical_basis'] == 'list'


def test_names_are_matched_without_grades_and_by_their_synonyms():
    for name, listed in (('Dextrose Monohydrate USP', 'Glucose'), ('Glycerin', 'Glycerol'), ('Sodium hydrogen carbonate', 'Sodium Bicarbonate'),
                         ('Macrogol 4000', 'Polyethylene Glycol'), ('Sodium sulphate anhydrous', 'Sodium Sulfate'),
                         ('Citric acid monohydrate BP', 'Citric Acid'), ('Anhydrous citric acid (Ph. Eur.)', 'Citric Acid'),
                         ('Heavy Magnesium Oxide BP', 'Magnesium Oxide'), ('Magnesium oxide, light (Ph. Eur.)', 'Magnesium Oxide'),
                         ('MgO', 'Magnesium Oxide'), ('Magnesium citrate', None), ('Magnesium hydroxide', None)):
        c = materials.classify_api(Api(name, 'X'), EG)
        assert (c['listed_as'] if c['class'] == 'atypical' else None) == listed, name
    short = Api('NaCl', 'X', substance='sodium chloride')            # the desk's short name: matched by its substance
    assert materials.classify_api(short, EG)['class'] == 'atypical'


def test_an_api_edas_letter_accepted_is_atypical_and_a_candidate_is_not_yet():
    ok, wait = Api('L-Arginine', 'Example Amino Co.', atypical='eda'), Api('Glycine', 'Example Amino Co.', atypical='candidate')
    _, by = slots(ok, wait)
    assert all(by[f'{r}@{ok.key}'].level == 'O' for r in OPTIONAL)
    assert all(by[f'{r}@{wait.key}'].level == 'R' for r in OPTIONAL)                 # the full DMF until EDA accepts it
    said = ' '.join(x['ar'] for x in by[f'S-15@{wait.key}'].reasons)
    assert 'إدارة ملف الجودة' in said and '1000 جنيه' in said and 'لا يذكر' in said        # the practice, and that no text sets it


def test_a_member_of_a_family_the_list_names_is_confirmed_first():
    a = Api('Hydroxypropyl Cellulose', 'Example Cell Co.')
    c = materials.classify_api(a, EG)
    assert c['class'] == 'typical' and c['basis'] == 'to_confirm' and 'Cellulose' in c['listed_as']
    _, by = slots(a)
    assert all(by[f'{r}@{a.key}'].level == 'R' for r in OPTIONAL)


def test_a_typical_api_and_the_cep_route_are_as_before():
    a, cep = Api('Zentorine', 'Example Pharma Ltd.'), Api('Sodium Chloride', 'Example Salt Co.', option='CEP')
    _, by = slots(a, cep)
    assert all(by[f'{r}@{a.key}'].level == 'R' for r in OPTIONAL + REQUIRED)
    assert by[f'S-05@{cep.key}'].level == 'NR' and by[f'S-07@{cep.key}'].level == 'NR'   # the CEP case comes first


def test_excipients_are_classified_and_set_the_matrix():
    api = Api('Zentorine', 'Example Pharma Ltd.')
    _, plain = slots(api, excipients=[{'name': 'Microcrystalline cellulose', 'standard': 'Ph. Eur.'}])
    assert plain['A-02'].level == 'NA' and plain['A-03'].level == 'NA'
    _, by = slots(api, excipients=[{'name': 'Gelatin', 'standard': 'Ph. Eur.'}, {'name': 'Magnesium stearate', 'standard': 'USP-NF'},
                                   {'name': 'Example polymer X', 'standard': 'In-house', 'novel': True},
                                   {'name': 'Stearic acid', 'standard': 'Ph. Eur.', 'origin': 'vegetable'}])
    assert by['A-02'].level == 'R' and by['A-03'].level == 'R'                       # animal origin; novel
    notes = {x['en'].split('»')[0].strip('«'): x['en'] for x in by['P-08'].reasons if x.get('note')}
    assert 'Of human or animal origin' in notes['Gelatin'] and 'Compendial' in notes['Gelatin']
    assert 'May be of animal origin' in notes['Magnesium stearate']
    assert 'Novel' in notes['Example polymer X'] and 'Not compendial' in notes['Example polymer X']
    assert 'animal' not in notes['Stearic acid'].lower()                              # the dossier says vegetable


def test_the_store_takes_the_excipients_from_the_composition():
    from dossier_engine.app.store import Store
    prof = Profile(apis=[Api('Zentorine', 'Example Pharma Ltd.')])
    d = {'data': {'composition': [{'name': 'Zentorine', 'function': '', 'standard': 'In-house'},
                                  {'name': 'Gelatin capsule shell', 'function': 'capsule shell', 'standard': 'Ph. Eur.'}]}}
    got = Store._with_materials(prof, d)
    assert [e['name'] for e in got.excipients] == ['Gelatin capsule shell']            # the API is not an excipient


def test_other_authorities_classify_nothing():
    eu = packs.load(next(m['id'] for m in packs.available() if (m.get('authority') or {}).get('id') == 'EU'))
    c = materials.classify_api(Api('Sodium Chloride', 'X'), eu)
    assert c['class'] == 'typical' and c['basis'] == ''


def test_the_desk_records_the_materials_and_the_report_says_the_rules(tmp_path):
    """The decide stage's set_materials (Claude reads 3.2.P.1, 3.2.P.4 and the S-parts): wrong answers refused with their reason;
    the case the desk builds takes the classes; the CTD report has the section «تصنيف المواد والقواعد المطبقة»."""
    import json
    import pytest
    from dossier_engine.combined.common import Work
    from dossier_engine.combined.ctdzip import profile_of
    from dossier_engine.combined.decide.brain import ToolError
    from dossier_engine.combined.decide.store import Store
    from dossier_engine.combined.report import Doc, materials_section
    w = Work(tmp_path / 'w')
    (w.root / 'dossier.json').write_text(json.dumps({'ectd': {'substances': {
        'Arginine': {'folder': 'arginine-example', 'substance': 'l-arginine'},
        'Salt': {'folder': 'salt-example', 'substance': 'sodium chloride'}}}}), encoding='utf-8')
    st = Store(w, None)
    for bad, why in (({'substances': [{'name': 'Other', 'atypical': ''}], 'excipients': []}, 'is not a substance of set_product'),
                     ({'substances': [{'name': 'Arginine', 'atypical': 'eda'}], 'excipients': []}, '«evidence» is missing'),
                     ({'substances': [{'name': 'Arginine', 'atypical': 'yes'}], 'excipients': []}, 'atypical is'),
                     ({'substances': [], 'excipients': [{'name': 'Gelatin', 'standard': 'Ph. Eur.', 'origin': 'bovine'}]}, 'origin is'),
                     ({'substances': {}, 'excipients': []}, 'are lists')):
        with pytest.raises(ToolError) as e:
            st.materials(bad)
        assert why in str(e.value), (bad, str(e.value))
    assert st.materials({'substances': [{'name': 'Arginine', 'atypical': 'eda', 'evidence': 'EDA letter 123/2026 of 01/10/2026, p. 12'},
                                        {'name': 'Salt', 'atypical': ''}],
                         'excipients': [{'name': 'Gelatin', 'standard': 'Ph. Eur.', 'function': 'capsule shell', 'origin': 'animal', 'pages': '40'},
                                        {'name': 'Magnesium stearate', 'standard': 'USP-NF', 'function': 'lubricant'}]}) == 'Recorded.'
    E = json.loads((w.root / 'dossier.json').read_text(encoding='utf-8'))['ectd']
    prof = profile_of({}, E)
    assert {a.name: (a.atypical, a.substance) for a in prof.apis} == {'Arginine': ('eda', 'l-arginine'), 'Salt': ('', 'sodium chloride')}
    by = {s.slot_id: s for s in resolve(prof, EG)}
    assert all(by[f'{r}@{a.key}'].level == 'O' for a in prof.apis for r in OPTIONAL)    # accepted by EDA; on the list by its substance
    assert by['A-02'].level == 'R'                                                       # gelatin, of animal origin
    doc = Doc('t')
    materials_section(doc, E)
    text = json.dumps(doc.blocks, ensure_ascii=False)
    assert 'تصنيف المواد والقواعد المطبقة' in text and 'EDA letter 123/2026' in text and 'الملف المختصر' in text
    assert 'من أصل بشري أو حيواني' in text and 'أصلها يُقَرّ به المورّد' in text
    plain = Doc('t')
    materials_section(plain, {'substances': {'Zentorine': {'substance': 'zentorine'}}})
    assert plain.blocks == []                                                            # nothing to say: no section
