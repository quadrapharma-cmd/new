"""«كيفية الحصول عليه» is said in Arabic for every item of the Egyptian pack (eBOX stage 3, 16/11/2026: station 7 puts it in front of every
item that is still open, and it stood in English in an Arabic page). The Arabic is the pack's own file, item by item."""
import pathlib
import re

from dossier_engine import packs
from dossier_engine.yamlfast import load as yload

PACK = 'eda.ctd.nta065.v5'
FILE = pathlib.Path(packs.PACKS_DIR) / PACK / 'how.ar.yaml'
ACCEPTANCE = pathlib.Path(packs.PACKS_DIR) / PACK / 'acceptance.ar.yaml'
# what an English acceptance text names as it is, and its Arabic keeps so: guidelines, certificates, forms, files
KEPT = re.compile(r'\bICH [A-Z]\d+[A-Z]?(?:\(R\d\))?|\b[\w-]+\.(?:pdf|docx?|xml)\b|\b(?:CEP|DMF|GMP|eCTD|INN|SmPC|PIL|NMR)\b')


def test_every_item_that_says_how_says_it_in_arabic_too():
    reqs = packs.load(PACK).requirements
    how = yload(FILE.read_text(encoding='utf-8'))
    with_how = {r['id'] for r in reqs if (r.get('rebuild') or {}).get('needs')}
    assert with_how and set(how) == with_how, (sorted(with_how - set(how)), sorted(set(how) - with_how))
    for r in reqs:
        ar = (r.get('rebuild') or {}).get('needs_ar')
        assert ar == how[r['id']] and re.search(r'[؀-ۿ]', ar), r['id']
        assert not re.search(r'\b(tool|sheet|From|Re-obtain)\b', ar), (r['id'], ar)      # translated, not carried over


def test_the_board_gives_it_beside_the_english():
    from fastapi.testclient import TestClient
    from dossier_engine.app.api import create_app
    import tempfile
    c = TestClient(create_app(pathlib.Path(tempfile.mkdtemp()) / 'ws'))
    did = c.post('/api/dossiers', headers={'X-DB': '1'}, json={'name': 'Dermacure (made up)', 'profile': {'dossier_kind': 'generic', 'origin': 'local', 'licence': 'own', 'activity': 'new',
                 'apis': [{'name': 'Exampletine', 'manufacturer': 'Example API Co.', 'option': 'CEP'}]}, 'product': {'name': 'Dermacure 20 mg', 'dosageform': 'cream', 'manufacturer': 'Example Pharm'},
                 'envelope': {}}).json()['id']
    slots = c.get(f'/api/dossiers/{did}/board', headers={'X-DB': '1'}).json()['slots']
    gmp = next(s for s in slots if s['req_id'] == 'M1-37')
    assert gmp['how'] == 'Re-obtain from authority.' and gmp['how_ar'] == 'يُعاد استخراجه من السلطة التي أصدرته.'
    assert all(s.get('how_ar') for s in slots if s.get('how'))
    items = [i for g in c.get(f'/api/dossiers/{did}/missing', headers={'X-DB': '1'}).json()['parties'] for i in g['items']]
    assert items and all(i['how_ar'] for i in items if i['how'])


def test_every_item_given_specifications_says_them_in_arabic_too():
    """«مواصفاته» (his words of 6/12, the review's «المطلوب منك تجهيزه»: «و ما هي مواصفاتها»): what each item's document must show,
    in formal Arabic, item by item — the pack's own file beside `acceptance_text` — and loaded with the pack. Codes, guidelines and
    file names stay as the English names them."""
    reqs = packs.load(PACK).requirements
    acc = yload(ACCEPTANCE.read_text(encoding='utf-8'))
    with_acc = {r['id'] for r in reqs if r.get('acceptance_text')}
    assert with_acc and set(acc) == with_acc, (sorted(with_acc - set(acc)), sorted(set(acc) - with_acc))
    for r in reqs:
        ar = r.get('acceptance_text_ar')
        if r['id'] not in with_acc:
            assert ar is None, r['id']
            continue
        assert ar == acc[r['id']] and re.search(r'[؀-ۿ]', ar), r['id']
        assert all(k in ar for k in KEPT.findall(r['acceptance_text'])), (r['id'], KEPT.findall(r['acceptance_text']), ar)
