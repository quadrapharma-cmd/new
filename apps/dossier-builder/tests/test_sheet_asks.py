"""One request per party for what the list still needs from it: each maker of a drug substance in English, the authority and the
product's manufacturer in Arabic, every document with what the reading found in the copy at hand; fees not requested; his own items
apart. A made-up product, made-up companies and made-up papers only."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'sheet'))

import asks as RQS  # noqa: E402
import run as RUN  # noqa: E402
from test_sheet_close import text_of  # noqa: E402
from test_sheet_path import TODAY  # noqa: E402
from test_sheet_run import product  # noqa: E402


def test_one_letter_per_party_with_each_document_and_what_was_found(tmp_path):
    folder = product(tmp_path)
    (folder / 'company.json').write_text(json.dumps({'name_en': 'Testa Pharma', 'signer': {'name_en': 'A. Example', 'title_en': 'MD'}}), encoding='utf-8')
    RUN.run(folder, TODAY)
    r = RQS.write(folder, json.loads((folder / 'company.json').read_text()))
    by = {x['party']: x for x in r['letters']}
    alpha, beta = by['Alpha Fine Chem Pvt. Ltd.'], by['Beta Minerals Co., Ltd.']
    assert alpha['lang'] == beta['lang'] == 'en'
    ta = text_of(alpha['file'])
    assert 'To: Alpha Fine Chem Pvt. Ltd.' in ta and 'Fictorin' in ta and 'Testa Pharma' in ta and 'GMP' in ta
    tb = text_of(beta['file'])
    assert 'expired' in tb.lower() or 'انتهت' in tb                                    # the expired certificate: what was found, said
    eda = next(x for x in r['letters'] if x['lang'] == 'ar' and 'هيئة' in x['party'])
    assert not any(i.startswith('1.1.3 ') for i in eda['items'])                          # fees are paid, not requested
    maker = by.get('Gamma Contract Manufacturing Co.')
    assert maker and maker['lang'] == 'ar' and any(i.startswith('1.2.4.1') for i in maker['items'])
    assert 'السادة/ Gamma Contract Manufacturing Co.' in text_of(maker['file'])
    assert json.loads((folder / 'out' / 'requests.json').read_text())['letters']


def test_the_one_command_writes_the_requests_and_says_them(tmp_path):
    folder = product(tmp_path)
    s = RUN.run(folder, TODAY)
    assert s['requests'] >= 3
    report = (folder / 'out' / 'report.txt').read_text(encoding='utf-8')
    assert '■ طلبات الأوراق من الجهات' in report and 'Alpha Fine Chem' in report
