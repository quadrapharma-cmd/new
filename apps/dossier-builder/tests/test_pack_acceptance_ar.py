"""«مواصفاته» in formal Arabic for the packs a new file is built on beyond the Egyptian one (his words of 6/12, «انت في اول التبويب لازم
تذكر اليوزر ما عليه ان يجهزه من مستندات و ما هي مواصفاتها»): the ICH Modules 2–5 every authority shares, and the Egyptian pack of
biological products (a vaccine, 7/12). Each pack's own file beside `acceptance_text`, item by item, loaded with the pack; a pack that
extends another takes the base pack's Arabic for the base's items."""
import pathlib
import re

import pytest

from dossier_engine import packs
from dossier_engine.yamlfast import load as yload

from test_pack_how_ar import KEPT


def own(pack):
    data = yload((pathlib.Path(packs.PACKS_DIR) / pack / 'requirements.yaml').read_text(encoding='utf-8'))
    return {r['id']: r for r in (data['requirements'] if isinstance(data, dict) else data)}


@pytest.mark.parametrize('pack', ['ich.ctd.m4.v1', 'eda.bio.gl004.v5'])
def test_every_item_given_specifications_says_them_in_arabic_too(pack):
    acc = yload((pathlib.Path(packs.PACKS_DIR) / pack / 'acceptance.ar.yaml').read_text(encoding='utf-8'))
    mine = {k for k, r in own(pack).items() if r.get('acceptance_text')}
    assert mine and set(acc) == mine, (sorted(mine - set(acc)), sorted(set(acc) - mine))
    loaded = {r['id']: r for r in packs.load(pack).requirements}
    for k in mine:
        r = loaded[k]
        ar = r.get('acceptance_text_ar')
        assert ar == acc[k] and re.search(r'[؀-ۿ]', ar), k
        assert all(x in ar for x in KEPT.findall(r['acceptance_text'])), (k, KEPT.findall(r['acceptance_text']), ar)
        assert not re.search(r'\b(If any|Imported|Local|Signed|Original|Valid|When|For)\b', ar), (k, ar)      # translated, not carried over


def test_an_item_the_egyptian_pack_words_alike_is_said_alike():
    nta = own('eda.ctd.nta065.v5')
    nta_ar = yload((pathlib.Path(packs.PACKS_DIR) / 'eda.ctd.nta065.v5' / 'acceptance.ar.yaml').read_text(encoding='utf-8'))
    ich_ar = yload((pathlib.Path(packs.PACKS_DIR) / 'ich.ctd.m4.v1' / 'acceptance.ar.yaml').read_text(encoding='utf-8'))
    same = 0
    for k, r in own('ich.ctd.m4.v1').items():
        twin = next((x for x, n in nta.items() if n.get('acceptance_text') and n['acceptance_text'].strip() == (r.get('acceptance_text') or '').strip()), None)
        if twin:
            same += 1
            assert ich_ar[k] == nta_ar[twin], k
    assert same >= 30


def test_a_vaccine_is_told_every_specification_in_arabic():
    """Every item of a biological file that has specifications has them in Arabic: its own Module 1 and the ICH Modules 2–5."""
    reqs = packs.load('eda.bio.gl004.v5').requirements
    with_text = [r for r in reqs if r.get('acceptance_text')]
    assert len(with_text) >= 100 and all(r.get('acceptance_text_ar') for r in with_text), [r['id'] for r in with_text if not r.get('acceptance_text_ar')]
