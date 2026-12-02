"""The page and the product's folder in step: what the page holds goes into the folder before the run (pull), what the run made becomes
the page's documents (push) — and the page shows them: the list with its findings, the fourth tab with the register, the path, the
questions, the documents and the numbers. An answer given in the page comes back by the next pull and changes the path by the next
run. A made-up product, made-up companies and made-up papers only."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'sheet'))

import run as RUN  # noqa: E402
import sync as SY  # noqa: E402
from test_sheet_page import browser, make  # noqa: E402,F401   the page under the frame-like policy, with a stand-in runtime
from test_sheet_path import TODAY, sheet  # noqa: E402
from test_sheet_run import product  # noqa: E402

SID = 's-made-up'


def dump_of(tmp_path, docs):
    """A folder as ArtifactData's out_dir saves reads: <collection>/<doc_id>.json, each the document's own fields."""
    d = tmp_path / 'dump'
    for path, data in docs.items():
        p = d / (path + '.json')
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    return d


def test_pull_puts_the_page_in_the_folder(tmp_path):
    folder = product(tmp_path)
    (folder / 'answers.json').write_text(json.dumps({'cep:x|y': 'no'}), encoding='utf-8')            # said in the chat earlier
    dump = dump_of(tmp_path, {f'sheets/{SID}': dict(sheet(), updated='2026-12-01T10:00:00Z'),
                              f'inputs/{SID}': {'sheet': SID, 'answers': {'q1': {'choice': 'final', 'at': '2026-12-02T10:00:00Z'}}},
                              f'lists/{SID}': {'items': [], 'status': {}, 'company': 'c-2'},
                              'companies/c-1': {'name_en': 'Other Co', 'updated': '2026-12-02T00:00:00Z'},
                              'companies/c-2': {'name_en': 'Testa Pharma', 'updated': '2026-11-01T00:00:00Z'}})
    got = SY.pull(dump, SID, folder)
    assert set(got) == {'sheet', 'inputs', 'answers', 'list', 'company'}
    assert json.loads((folder / 'answers.json').read_text()) == {'cep:x|y': 'no', 'q1': 'final'}
    assert json.loads((folder / 'company.json').read_text())['name_en'] == 'Testa Pharma'                 # the list's own company
    assert json.loads((folder / 'sheet.json').read_text())['id'] == SID


def test_push_without_a_finished_run_says_so(tmp_path):
    folder = product(tmp_path)
    try:
        SY.push(folder, SID)
    except SystemExit as ex:
        assert 'run sheet/run.py first' in str(ex)
    else:
        raise AssertionError('a push without a run must stop')


def test_run_push_and_the_page_shows_it_then_his_answer_changes_the_path(make, tmp_path):      # noqa: F811
    folder = product(tmp_path)
    page_sheet = dict(sheet(), updated='2026-12-01T10:00:00Z')
    SY.pull(dump_of(tmp_path / 'first', {f'sheets/{SID}': page_sheet}), SID, folder)
    RUN.run(folder, TODAY)
    docs, writes = SY.push(folder, SID, {'lists': 4})
    assert [(w['collection'], w['doc_id'], w.get('if_version')) for w in writes] == [('lists', SID, 4), ('paths', SID, None),
                                                                                    ('registers', SID, None), ('outputs', SID, None)]
    assert all(Path(w['file_path']).exists() for w in writes)
    assert docs['paths']['questions'] and docs['registers']['files'][0]['complete'] and docs['outputs']['documents']
    q = next(q for q in docs['paths']['questions'] if q['id'].startswith('source_added:'))
    var = docs['paths']['variations']                                    # the variations path reaches the page too
    assert var['class'] == 'PAC-II' and [x['id'] for x in var['changes'][0]['items']] == ['H-05'] and var['changes'][0]['items'][0]['asks']

    pg = make(width=1280, hash='#assess')
    pg.evaluate('(d) => { for (const [p, v] of Object.entries(d)) window.__seed(p, v); }',
                {f'sheets/{SID}': page_sheet, **{f'{c}/{SID}': json.loads(Path(w['file_path']).read_text(encoding='utf-8'))
                                                 for c, w in zip(SY.COLLECTIONS, writes)}})
    pg.wait_for_selector(f'[data-q="{q["id"]}"]')
    text = pg.inner_text('#a-body')
    assert 'غير نمطية: بلا ملف DMF' in text and 'نمطية: ملف DMF كامل' in text and 'سجل القراءة: 2 من 2' in text
    assert 'composition-certificate-approved.docx' in text and 'نُسخت قيمة حقنة' in text
    assert pg.locator(f'[data-var="{var["changes"][0]["id"]}"]').count() == 1 and 'مسار التغييرات: PAC-II' in text
    pg.click(f'[data-q="{q["id"]}"] button[data-answer=final]')
    pg.wait_for_selector(f'[data-q="{q["id"]}"] .chip.ready')
    pg.click('#tab-list')
    pg.wait_for_selector('#l-body .chip')
    assert 'كتبه Claude' in pg.inner_text('#l-body')                                   # the written items, in the list tab too

    inputs = pg.evaluate(f'window.__docs.get("inputs/{SID}")')
    SY.pull(dump_of(tmp_path / 'second', {f'sheets/{SID}': page_sheet, f'inputs/{SID}': inputs,
                                          f'lists/{SID}': json.loads(Path(writes[0]['file_path']).read_text(encoding='utf-8'))}), SID, folder)
    assert json.loads((folder / 'answers.json').read_text())[q['id']] == 'final'
    RUN.run(folder, TODAY)
    docs2, _ = SY.push(folder, SID)
    assert not any(x['id'] == q['id'] for x in docs2['paths']['questions'])               # answered: no longer asked
    assert not any(b['id'] == q['id'] for b in docs2['paths']['branches'])                # and no longer a branch: the maker is in
    sps = next(a for a in docs2['paths']['apis'] if a['name'] == 'Sodium picosulfate')
    assert all(m['state'] == 'approved' for m in sps['makers']) and len(sps['makers']) == 2
