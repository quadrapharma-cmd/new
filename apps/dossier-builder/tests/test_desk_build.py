"""The desk's «build» stage (combined/build.py) on the made-up dossier, as a desk session uses it (desk/WORKER.md): after the
corrections, the open items the company itself issues are listed from eBOX's own copy of the dossier; Claude writes one from its
template (write) and one through its generator (generate), and leaves the rest to the company (cannot) with the reason; every
wrong answer is refused with its reason; finish writes built.json; the eCTD stage puts both documents in the three outputs at
their Egyptian Module 1 elements, ctd.zip and eBOX's copy no longer count them missing, the global check runs on the sequence,
and the worker's summary names what must be signed. Made-up product, made-up data."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
APP = HERE.parent
sys.path.insert(0, str(APP / 'engine'))
sys.path.insert(0, str(HERE))

from dossier_engine.combined.common import Work  # noqa: E402

import combined_fixture  # noqa: E402
from test_decide import NEED  # noqa: E402
from test_desk_worker import decisions_by_session, patch, wk  # noqa: E402

pytestmark = pytest.mark.skipif(bool(NEED), reason=f'tools missing: {NEED}')

COUNTRIES = {"sections": {"date": {"date": "2026-11-28"},
                          "to": "Egyptian Drug Authority — General Administration for Human Pharmaceuticals Registration",
                          "subject": "List of countries where Zentorix film-coated tablets are registered and marketed",
                          "countries": {"rows": [["[…]", "[…]", "[…]", "[…]", "[…]"]]},
                          "signature": {"signatory": "____________________", "signatory_title": "____________________",
                                        "company": "Example Pharma Ltd."}},
             "gaps": [{"what": "Countries of registration and marketing", "why": "not in the dossier's pages",
                       "ar": "دول التسجيل والتسويق غير مذكورة في صفحات الملف"}],
             "sources": {"subject": "pl-ar.pdf"}, "notes": ""}
S_OPTION = {"sections": {"options": {"rows": [["Zentorine", "Example Pharma Ltd., Example City", "3 — full details in Module 3.2.S",
                                                "Not applicable", "Not applicable"]]}}, "gaps": [], "sources": {"options": "3.2.S"}, "notes": ""}
COMPOSITION = {"trade_name": "Zentorix", "dosage_form": "film-coated tablet",
               "components": [{"name": "Zentorine", "function": "active", "qty_mg": 250, "standard": "In-house"},
                              {"name": "Microcrystalline cellulose", "function": "diluent", "qty_mg": 150, "standard": "Ph. Eur."}],
               "signatory": "____________________", "signatory_title": "____________________", "company": "Example Pharma Ltd."}


def made_up_image(path, kind):
    from PIL import Image, ImageDraw
    im = Image.new('RGB', (160, 90), 'white')
    dr = ImageDraw.Draw(im)
    if kind == 'stamp':
        dr.ellipse([10, 5, 150, 85], outline='darkblue', width=4)
        dr.text((30, 38), 'EXAMPLE PHARMA', fill='darkblue')
    else:
        dr.line([(8, 70), (40, 20), (75, 65), (110, 15), (150, 60)], fill='black', width=3)
    im.save(path, 'PNG')
    return path


def bt(w, *args):
    p = subprocess.run([sys.executable, '-m', 'dossier_engine.combined.build', str(w), *map(str, args)], cwd=str(APP / 'engine'),
                       capture_output=True, text=True, timeout=600)
    return p.returncode, p.stdout + p.stderr


@pytest.fixture(scope='module')
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp('desk-build')
    combined_fixture.build(root / 'received')
    w = Work(root / 'work')
    assert wk('start', w.root, 'session_test')[0] == 0
    for s in ('read', 'repeats', 'ocr', 'split', 'assemble', 'checks'):
        code, out = wk('stage', w.root, s, *([root / 'received'] if s == 'read' else []))
        assert code == 0, out
    decisions_by_session(w)
    assert wk('mark', w.root, 'decide', 'done', 'اتُّخذت القرارات الخمس.')[0] == 0
    for s in ('fix', 'build'):
        code, out = wk('stage', w.root, s)
        assert code == 0, out
    seen = {'listed': json.loads((w.root / 'build.json').read_text(encoding='utf-8'))}
    seen['list'] = bt(w.root, 'list')
    seen['brief_gen'] = bt(w.root, 'brief', 'M1-31')
    seen['brief_tpl'] = bt(w.root, 'brief', 'M1-15')
    (root / 'countries.json').write_text(json.dumps(COUNTRIES, ensure_ascii=False), encoding='utf-8')
    (root / 'composition.json').write_text(json.dumps(COMPOSITION, ensure_ascii=False), encoding='utf-8')
    (root / 'bad.json').write_text(json.dumps({'sections': {'nothing': 'x'}}), encoding='utf-8')
    (root / 'option.json').write_text(json.dumps(S_OPTION, ensure_ascii=False), encoding='utf-8')
    seen['refused'] = [bt(w.root, 'write', 'M1-31', '@' + str(root / 'countries.json')),      # a generator item: the letter's sections
                       bt(w.root, 'write', 'M1-15', '@' + str(root / 'bad.json')),            # a section the template has not
                       bt(w.root, 'cannot', 'M1-15', 'not written'),                           # a reason not in Arabic
                       bt(w.root, 'brief', 'S-01'),                                            # it has its document: not an open item
                       bt(w.root, 'finish')]                                                   # items still to do
    seen['generate'] = bt(w.root, 'generate', 'M1-31', '@' + str(root / 'composition.json'))      # before the seal: a draft
    stamp, sig = made_up_image(root / 'stamp.png', 'stamp'), made_up_image(root / 'signature.png', 'signature')
    yes = 'أوافق على أن يضع البرنامج هذا الختم وهذا التوقيع على مستندات الشركة التي يكتبها لهذا الملف.'
    seen['seal_refused'] = [bt(w.root, 'seal', root / 'countries.json', sig, 'A. Example', 'Manager', yes),     # not an image
                            bt(w.root, 'seal', stamp, sig, 'A. Example', 'Manager', 'yes')]                    # not his words
    seen['seal'] = bt(w.root, 'seal', stamp, sig, 'A. Example', 'Regulatory Affairs Manager', yes)
    seen['write'] = bt(w.root, 'write', 'M1-15', '@' + str(root / 'countries.json'))
    rec = json.loads((w.root / 'build.json').read_text(encoding='utf-8'))
    n = next(i for i, x in enumerate(rec['items'], 1) if x['req'] == 'S-15')
    seen['option'] = bt(w.root, 'write', f'#{n}', '@' + str(root / 'option.json'))          # at the head of 3.2.S, the substance's own
    seen['later'] = bt(w.root, 'later', 'P-13', 'يُجمع من صفحات المواصفات؛ يُكتب في تشغيل لاحق.')
    seen['sign_built'] = bt(w.root, 'sign-built')                                                 # the seal on what was written before it
    rec = json.loads((w.root / 'build.json').read_text(encoding='utf-8'))
    for n, x in enumerate(rec['items'], 1):
        if x['state'] == 'to do':
            code, out = bt(w.root, 'cannot', f'#{n}', 'لا تذكر صفحات الملف ما يلزم لكتابته؛ تقدّمه الشركة.')
            assert code == 0, out
    seen['finish'] = bt(w.root, 'finish')
    draft = json.loads((w.root / 'built.json').read_text(encoding='utf-8'))
    scan = root / 'scan-of-the-signed-draft.pdf'                                   # made up: the draft's own pages stand for the scan
    scan.write_bytes(Path(next(x['pdf'] for x in draft if x['req'] == 'M1-15')).read_bytes())
    seen['signed_refused'] = [bt(w.root, 'signed', 'M1-15', root / 'countries.json'),               # not a PDF
                              bt(w.root, 'signed', 'M1-31', scan)]                                  # signed already, with the seal
    seen['signed'] = bt(w.root, 'signed', 'M1-15', scan)
    for s in ('ectd', 'report'):
        code, out = wk('stage', w.root, s)
        assert code == 0, out
    code, out = wk('summary', w.root)
    assert code == 0, out
    seen['handed'] = json.loads(out[out.index('{'):])
    seen['patch'] = patch(w.root)
    return w, seen


def test_the_open_items_the_company_issues_are_listed(built):
    w, seen = built
    items = seen['listed']['items']
    by = {x['req']: x for x in items}
    assert seen['listed']['others'] > 0 and len(items) >= 30                       # the other parties' stay in the request letters
    assert by['M1-43']['state'] == 'later'                                           # the cover letter: written at the eCTD stage
    assert 'M1-09' not in by or by['M1-09']['state'] == 'later'                      # the product information: the corrections stage's
    assert 'P-01' not in by                                                          # it has its document: open in eBOX's copy, not missing
    assert by['M5-04']['state'] == 'cannot' and by['R-01']['state'] == 'cannot'    # a study report, a batch record: never written
    assert by['M1-31']['generator'] == 'composition' and by['M1-15']['state'] == 'to do' and not by['M1-15']['generator']
    assert seen['list'][0] == 0 and '#1 ' in seen['list'][1] and 'to do' in seen['list'][1]
    assert 'GENERATOR «composition»' in seen['brief_gen'][1] and '"trade_name": "Zentorix"' in seen['brief_gen'][1]
    assert 'Never invent a number' in seen['brief_tpl'][1] and 'countries [table]' in seen['brief_tpl'][1]
    assert 'BASE DOCUMENTS' in seen['brief_tpl'][1]


def test_wrong_answers_are_refused_with_their_reason(built):
    _, seen = built
    gen, section, english, ambiguous, early = seen['refused']
    assert gen[0] == 2 and 'sections not in the template: date, to, countries' in gen[1]   # a generator item takes the letter's
    assert section[0] == 2 and 'sections not in the template: nothing' in section[1]
    assert english[0] == 2 and 'in formal Arabic' in english[1]
    assert ambiguous[0] == 2 and 'no open item «S-01»' in ambiguous[1]
    assert early[0] == 2 and 'still to do' in early[1]


def test_written_and_generated_then_placed_in_the_three_outputs(built):
    w, seen = built
    assert seen['write'][0] == 0 and 'to be signed by the company' in seen['write'][1] and 'gaps left in it (1)' in seen['write'][1]
    assert seen['generate'][0] == 0 and 'M1-31-composition.pdf' in seen['generate'][1] and 'to be signed by the company' in seen['generate'][1]
    assert seen['sign_built'][0] == 0 and seen['sign_built'][1].startswith('signed and stamped: 1') and 'M1-15' in seen['sign_built'][1]
    assert seen['option'][0] == 0 and 'signed and stamped' in seen['option'][1] and seen['later'][0] == 0
    assert seen['finish'][0] == 0 and seen['finish'][1].startswith('built: 3 ')
    b = json.loads((w.root / 'built.json').read_text(encoding='utf-8'))
    assert all(Path(x['pdf']).exists() for x in b)
    assert {x['req']: (x['sign'], x['signed']) for x in b} == {'M1-15': (False, True), 'M1-31': (False, True), 'S-15': (False, True)}
    not_pdf, not_a_draft = seen['signed_refused']
    assert not_pdf[0] == 2 and 'the signed copy is a PDF' in not_pdf[1]
    assert not_a_draft[0] == 2 and 'not a draft waiting' in not_a_draft[1]
    assert seen['signed'][0] == 0 and next(x for x in b if x['req'] == 'M1-15')['pdf'].endswith('-signed.pdf')
    index = (w.root / 'ectd' / 'out' / '0000' / 'index.xml').read_text(encoding='utf-8')
    assert 'statement-of-s-part-option' in index and index.count('<m3-2-s-drug-substance ') == index.count('<m3-2-s-drug-substance')
    assert not (w.root / 'build' / 'store').exists()                                # eBOX's copy is made again at the eCTD stage
    reg = (w.root / 'ectd' / 'out' / '0000' / 'm1' / 'eg' / 'eg-regional.xml').read_text(encoding='utf-8')
    assert '<m1-2-8-1-compositcert>' in reg and '<m1-2-4-10-countries>' in reg
    assert (w.root / 'ectd' / 'out' / '0000' / 'm1' / 'eg' / '12-form' / '128-composit' / '1281-compositcert' / 'composition-certificate.pdf').exists()
    e = json.loads((w.root / 'ectd.json').read_text(encoding='utf-8'))
    # the substance's item names its own maker now (29/11: it named the product's)
    assert sorted(e['built']) == ['M1-15', 'M1-31', 'S-15@Zentorine (EX)|Example Actives Ltd., Example Town'] and e['built_out'] == []
    assert e['validation']['pf_fail'] == 1                                          # the tracking number, as before: the XML stays valid
    e4 = json.loads((w.root / 'ectd40.json').read_text(encoding='utf-8'))
    assert e4['left_out'] == [] and e4['validation']['fail'] == 0
    cz = json.loads((w.root / 'ctdzip.json').read_text(encoding='utf-8'))
    assert len(cz['required_missing']) == 53 and cz['unplaced'] == []                # 56 before the build stage: these three are there
    eb = json.loads((w.root / 'ebox.json').read_text(encoding='utf-8'))
    assert eb['missing_required'] == 53 and not eb['unplaced']


def test_no_second_copy_of_the_documents_is_kept(built):
    """Once an output is written, the copies it was made from are not kept: ctd.zip without the folder it was zipped from; for
    Egypt, no working copy from eBOX's full program (Egypt's three outputs are the eCTD stage's own) and, after the review,
    no eBOX store (a copy of every document). The delivery and the review are whole."""
    w, _ = built
    assert [p.name for p in (w.root / 'ctdzip').iterdir()] == ['ctd.zip']
    eb = json.loads((w.root / 'ebox.json').read_text(encoding='utf-8'))
    assert eb['files'] == {} and eb['working_copy'] is False and eb['store'] is None and not (w.root / 'ebox').exists()
    rep = json.loads((w.root / 'report.json').read_text(encoding='utf-8'))['deliver']
    assert all(Path(rep[k]).exists() for k in ('zip', 'ectd40_zip', 'ctd_zip', 'review'))
    rv = json.loads((w.root / 'review.json').read_text(encoding='utf-8'))
    assert rv['desks'] and all(Path(f).exists() for d in rv['desks'] for f in d['files'].values())


def test_the_company_seal_signs_what_is_written_whole(built):
    from docx import Document
    from dossier_engine.generate.docx_kit import DRAFT
    w, seen = built
    bad_image, english = seen['seal_refused']
    assert bad_image[0] == 2 and 'PNG or JPEG' in bad_image[1]
    assert english[0] == 2 and "the owner's words" in english[1]
    assert seen['seal'][0] == 0 and json.loads((w.root / 'seal.json').read_text(encoding='utf-8'))['name'] == 'A. Example'
    b = {x['req']: x for x in json.loads((w.root / 'built.json').read_text(encoding='utf-8'))}
    for req in ('M1-31', 'S-15'):                                                   # written whole: signed and stamped
        d = Document(b[req]['docx'])
        assert len(d.inline_shapes) == 2, req                                        # the signature and the stamp
        assert not any(DRAFT in q.text for sec in d.sections for q in sec.header.paragraphs), req
        assert not any(q.text.startswith('Print on company letterhead') for q in d.paragraphs), req
    letter = Document(b['M1-31']['docx'])
    text = '\n'.join(q.text for q in letter.paragraphs) + '\n'.join(c.text for t in letter.tables for r in t.rows for c in r.cells)
    assert 'A. Example' in text and 'Date: 20' in text and '____' not in text   # the signatory, the day it is signed
    assert '250' in text and 'E+' not in text                                    # 250 mg, never 2.5E+2
    d = Document(b['M1-15']['docx'])                                                 # a gap left in it: a draft to sign
    assert len(d.inline_shapes) == 0 and any(DRAFT in q.text for sec in d.sections for q in sec.header.paragraphs)


def test_the_global_check_and_what_the_page_says(built):
    w, seen = built
    g = json.loads((w.root / 'ectd.json').read_text(encoding='utf-8'))['global']
    assert g['region'] == 'eg' and list(g['layers'])[0].startswith('1 · ICH') and g['layers'][list(g['layers'])[0]]['fail'] == 0
    assert (w.root / 'global.json').exists() and g['note']['ar']
    s = seen['patch']['summary']
    assert s['built'] == 3 and s['built_to_sign'] == 0 and s['built_signed'] == 3 and s['left_to_company'] >= 25 and s['global_failed_rules'] == 1
    assert s['ctd_required_missing'] == 53
    found = json.loads((w.root / 'desk' / 'state.json').read_text(encoding='utf-8'))['needs_found']      # all of them; the page shows the first
    assert any('لم يُكتب في هذا التشغيل' in n and 'P-13' in n for n in found)
    needs = seen['patch']['needs']
    assert not any('توقيع الشركة وختمها على' in n for n in needs)                         # signed: by the seal, or by hand
    assert not any('بيانات ناقصة في' in n and 'M1-15' in n for n in needs)               # the company's signed copy is its final one
    assert all(v == 'done' for v in seen['patch']['stages'].values())
    files = seen['handed']['outputs']
    assert any(k.startswith('built:M1-31') for k in files) and any(k.endswith('.docx') for k in files if k.startswith('built:M1-15'))
    rep = (w.root / 'report.json').read_text(encoding='utf-8')
    assert rep


def rs(w, *args):
    p = subprocess.run([sys.executable, '-m', 'dossier_engine.combined.respond', str(w), *map(str, args)], cwd=str(APP / 'engine'),
                       capture_output=True, text=True, timeout=600)
    return p.returncode, p.stdout + p.stderr


def test_a_company_document_not_valid_as_it_is_is_written_again(built, tmp_path):
    """His dossier of 29/11: the registration form was there but not valid as it is (the old composition, without the stamp EDA
    asked for), and nothing wrote it again — the build listed only what had no document. `build redo` puts such a company
    document on the list; written, it takes the received one's place in eBOX's copy and in the eCTD. Another party's document is
    refused (only its issuer gives a valid one). Made-up documents, on a copy of the test dossier."""
    import shutil
    from dossier_engine.generate import draft
    w0, _ = built
    w = Work(tmp_path / 'work')
    shutil.copytree(w0.root, w.root, dirs_exist_ok=True)
    code, out = wk('stage', w.root, 'build')
    assert code == 0, out
    why = 'الوصف والتركيب لا يطابقان التركيب المعتمد.'
    assert bt(w.root, 'redo', 'P-01', 'not valid')[0] == 2                          # the reason in formal Arabic
    assert bt(w.root, 'redo', 'X-99', why)[0] == 2                                  # no such item
    code, out = bt(w.root, 'redo', 'M1-04', why)
    assert code == 2 and 'only its issuer' in out                                   # the authority's document: never written here
    code, out = bt(w.root, 'redo', 'P-01', why)
    assert code == 0 and 'to write again: P-01' in out
    assert bt(w.root, 'redo', 'P-01', why)[0] == 2                                  # on the list already
    ids = [x['id'] for x in draft.template('P-01')['sections']]
    answers = tmp_path / 'p01.json'
    answers.write_text(json.dumps({'sections': {i: 'نص مصطنع للاختبار من صفحات الملف.' for i in ids}, 'gaps': [], 'sources': []},
                                  ensure_ascii=False), encoding='utf-8')
    code, out = bt(w.root, 'write', 'P-01', '@' + str(answers))
    assert code == 0, out
    rec = json.loads((w.root / 'build.json').read_text(encoding='utf-8'))
    for n, x in enumerate(rec['items'], 1):
        if x['state'] == 'to do':
            assert bt(w.root, 'cannot', f'#{n}', 'لا تذكر صفحات الملف ما يلزم لكتابته؛ تقدّمه الشركة.')[0] == 0
    code, out = bt(w.root, 'finish')
    assert code == 0, out
    p01 = next(x for x in json.loads((w.root / 'built.json').read_text(encoding='utf-8')) if x['req'] == 'P-01')
    assert p01['redo'] == why
    code, out = wk('stage', w.root, 'ectd')
    assert code == 0, out
    e = json.loads((w.root / 'ectd.json').read_text(encoding='utf-8'))
    leaves = [l for l in e['leaves'] if l['code'] == '3.2.P.1']
    assert len(leaves) == 1 and leaves[0]['source'] == p01['pdf']                   # the new one, alone at its heading
    assert [why_ for why_ in e['left_out'].values() if why_.startswith('written again by the program')]
    eb = json.loads((w.root / 'ebox.json').read_text(encoding='utf-8'))
    assert [x for x in eb['replaced'] if x['item'] == 'P-01']                     # and in eBOX's copy, so in the review


def test_a_document_of_his_supplied_for_an_item_on_the_build_list_takes_it_off_the_list(built, tmp_path):
    """His vaccine dossier (7/12): a company item the build stage listed was in the dossier after all («موجود في الملف»), and the
    worker supplied it before writing (desk/WORKER.md) — but it stayed «to do» on the list and `finish` refused. His file placed,
    the item leaves the list, with the question asked of him on it, and finish no longer waits on it; an item the program wrote
    stays. Made-up documents, on a copy of the test dossier."""
    import shutil
    from fixtures_pdf import make_pdf
    w0, _ = built
    w = Work(tmp_path / 'work')
    shutil.copytree(w0.root, w.root, dirs_exist_ok=True)
    code, out = wk('stage', w.root, 'build')                                    # the build open again: its list, nothing written
    assert code == 0, out
    rec = json.loads((w.root / 'build.json').read_text(encoding='utf-8'))
    todo = [x['item'] for x in rec['items'] if x['state'] == 'to do' and not x.get('generator')]
    assert len(todo) >= 2 and 'M1-31' in [x['item'] for x in rec['items']]
    one, two = todo[:2]
    code, out = bt(w.root, 'ask', two, 'أيّ الخيارين يُكتب به هذا البند؟', 'الخيار الأول', 'الخيار الثاني')
    assert code == 0, out
    (tmp_path / 'composition.json').write_text(json.dumps(COMPOSITION, ensure_ascii=False), encoding='utf-8')
    assert bt(w.root, 'generate', 'M1-31', '@' + str(tmp_path / 'composition.json'))[0] == 0
    pdf = tmp_path / 'found.pdf'
    make_pdf(pdf, 'A made-up company document found in the dossier')
    seen = 'مستند مصطنع من الشركة وُجد في الملف، مؤرخ 01/10/2026 (made-up)'
    sup = lambda: json.loads((w.root / 'supplied.json').read_text(encoding='utf-8')) if (w.root / 'supplied.json').exists() else []   # noqa: E731
    was = sup()
    code, out = bt(w.root, 'supply', one, pdf, '--seen', seen, '--at', 'yesterday')         # a time the program does not write
    assert code == 2 and '--at' in out and sup() == was, out
    first = '2026-12-01T09:00:00Z'                                              # a document given before: dated then (a dossier made again)
    for x in (one, two, 'M1-31'):
        code, out = bt(w.root, 'supply', x, pdf, '--seen', seen, *(('--at', first) if x == one else ()))
        assert code == 0, out
        assert ('off the build list' in out) == (x != 'M1-31')
    at = {x['item']: x['at'] for x in sup()}
    assert at[one] == first and at[two] > first and at['M1-31'] > first
    rec = json.loads((w.root / 'build.json').read_text(encoding='utf-8'))
    left = {x['item']: x['state'] for x in rec['items']}
    assert one not in left and two not in left and left['M1-31'] == 'built'     # the program's own stays
    assert rec['supplied'] == {one: 'found.pdf', two: 'found.pdf'}
    assert two not in json.loads((w.root / 'build_asks.json').read_text(encoding='utf-8'))
    assert 'still to do' in bt(w.root, 'finish')[1]                             # the others still wait on Claude
    for n, x in enumerate(rec['items'], 1):
        if x['state'] == 'to do':
            assert bt(w.root, 'cannot', f'#{n}', 'لا تذكر صفحات الملف ما يلزم لكتابته؛ تقدّمه الشركة.')[0] == 0
    code, out = bt(w.root, 'finish')
    assert code == 0, out
    assert {one, two}.isdisjoint(x['item'] for x in json.loads((w.root / 'built.json').read_text(encoding='utf-8')))


def test_a_supplied_copy_has_its_items_title_in_its_properties(built, tmp_path):
    """A document of his supplied for an item has the item's title in its properties, as a written one has (a real dossier, 16/12:
    a maker's stability data supplied from his Drive had none, so the review asked for one, while the step had said «title set»).
    With no title known, the step does not say it wrote one. Made-up documents, on a copy of the test dossier."""
    import shutil
    import pikepdf
    from fixtures_pdf import make_pdf
    from dossier_engine.checks.pdf import check
    from dossier_engine.combined import supplied
    w0, _ = built
    w = Work(tmp_path / 'work')
    shutil.copytree(w0.root, w.root, dirs_exist_ok=True)
    code, out = wk('stage', w.root, 'build')
    assert code == 0, out
    rec = json.loads((w.root / 'build.json').read_text(encoding='utf-8'))
    one = next(x['item'] for x in rec['items'] if x['state'] == 'to do' and not x.get('generator'))
    pdf = tmp_path / 'found.pdf'
    make_pdf(pdf, 'A made-up company document found in the dossier')
    with pikepdf.open(pdf) as p:
        assert not p.docinfo.get('/Title')
    code, out = bt(w.root, 'supply', one, pdf, '--seen', 'مستند مصطنع من الشركة وُجد في الملف، مؤرخ 01/10/2026 (made-up)')
    assert code == 0, out
    got = next(x for x in json.loads((w.root / 'supplied.json').read_text(encoding='utf-8')) if x['item'] == one)
    with pikepdf.open(got['pdf']) as p:
        assert str(p.docinfo.get('/Title')) == ' — '.join(x for x in (got['title'], got.get('substance')) if x) and got['title']
        assert str(p.docinfo.get('/Subject')).endswith(got['title'])                       # the step says «title and subject»
    assert 'PDF-INFO' not in {f.rule for f in check(got['pdf'], doc_class='company_technical').findings}
    bare = supplied.prepare(w, pdf, tmp_path / 'bare.pdf', 'company_technical')          # no title given
    assert not any('العنوان' in x for x in bare['done'])
    assert 'PDF-INFO' in {f.rule for f in check(str(tmp_path / 'bare.pdf'), doc_class='company_technical').findings}


def test_two_makers_certificates_supplied_under_one_title_stay_two_documents(built, tmp_path):
    """A real dossier (13/12): he supplied the supplier's certificate of analysis for two makers. Both items carry one title
    at one Module 1 heading, so both documents took one file name: the second file took the first's place on disk, the
    backbone named one file twice (the first leaf's checksum no longer its file's), the first maker's item read as missing —
    and ctd.zip placed neither, since the sequence names no substance on a Module 1 document. Now each says whose it is, in
    its title and in its file's name, and goes to its own maker's item; a document alone under its title keeps its name.
    Made-up makers and documents, on a copy of the test dossier with a second maker of its substance."""
    import hashlib
    import shutil
    from dossier_engine.combined.common import pdftext
    from fixtures_pdf import make_pdf
    w0, _ = built
    w = Work(tmp_path / 'work')
    shutil.copytree(w0.root, w.root, dirs_exist_ok=True)
    dec = json.loads((w.root / 'dossier.json').read_text(encoding='utf-8'))
    dec['ectd']['substances']['Zentorine (Beta)'] = {'folder': 'zentorine-beta', 'substance': 'zentorine',
                                                     'manufacturer': 'Beta Chemicals Co., Beta Town'}
    (w.root / 'dossier.json').write_text(json.dumps(dec, ensure_ascii=False), encoding='utf-8')
    code, out = wk('stage', w.root, 'ectd')                                     # the list of open items now has both makers'
    assert code == 0, out
    rv = json.loads((w.root / 'review.json').read_text(encoding='utf-8'))
    coa = {i['substance']: i for p in rv['parties'] for i in p['items'] if i['slot'].startswith('M1-35@')}
    assert set(coa) == {'Zentorine (EX)', 'Zentorine (Beta)'}
    assert len({i['node'] for i in coa.values()}) == 1 and len({i['en'] for i in coa.values()}) == 1     # one heading, one title
    batch = {'Zentorine (EX)': 'EX-001', 'Zentorine (Beta)': 'BT-777'}
    for sub, i in coa.items():
        pdf = tmp_path / f'coa-{batch[sub]}.pdf'
        make_pdf(pdf, f'Certificate of analysis, batch {batch[sub]} (made-up)')
        code, out = bt(w.root, 'supply', i['slot'], pdf, '--seen', f'شهادة تحليل مصطنعة من مصنّع المادة، تشغيلة {batch[sub]} (made-up)')
        assert code == 0, out
    code, out = wk('stage', w.root, 'ectd')
    assert code == 0, out
    e = json.loads((w.root / 'ectd.json').read_text(encoding='utf-8'))
    slot_of = {i['slot']: sub for sub, i in coa.items()}
    mine = {slot_of[s]: next(x for x in e['m1'] if x[2] == h) for h, s in e['m1_slots'].items() if s in slot_of}
    assert set(mine) == set(coa)                                                # each one a leaf of its own
    seq = Path(e['sequence']) / 'm1' / 'eg'
    for sub, x in mine.items():
        f = seq / x[2]
        assert x[3] == f"{coa[sub]['en']} - {sub}" and len(f.name) <= 64, (x[2], x[3])
        assert hashlib.md5(f.read_bytes()).hexdigest() == x[4]                 # the leaf's checksum is its own file's
        assert batch[sub] in pdftext(f)[0]                                      # and the file is that maker's certificate
    assert len({x[2] for x in mine.values()}) == 2 and len({x[4] for x in mine.values()}) == 2
    assert len({x[2] for x in e['m1']}) == len(e['m1'])                         # no two leaves of Module 1 at one file
    alone = next(x for x in e['m1'] if e['m1_slots'].get(x[2]) == 'M1-15')      # a document alone under its title: as before
    assert alone[2].endswith('/list-of-countries-where-registered-marketed.pdf') and ' - ' not in alone[3]
    cz = json.loads((w.root / 'ctdzip.json').read_text(encoding='utf-8'))
    assert not {x['id'] for x in cz['required_missing']} & set(slot_of)         # ctd.zip: each maker's item has its certificate
    assert all(len(cz['placed'][s]) == 1 for s in slot_of) and not [u for u in cz['unplaced'] if u['node'] == coa['Zentorine (EX)']['node']]
    four = [p for p in (w.root / 'ectd40').rglob('*.pdf') if p.name in {Path(x[2]).name for x in mine.values()}]
    assert len(four) == 2 and len({p.read_bytes() for p in four}) == 2          # eCTD 4.0: two files, each its own


def test_the_structure_drawing_is_cropped_from_a_page_of_the_dossier(built, tmp_path):
    """3.2.S.1.2 asks for the structural formula; the template's «image» field was text only, so a section written from the
    substance's monograph in the dossier had a gap where the drawing goes. `build view <page>` draws a page, and the field given as
    {"page", "box"} is cropped from it into the document. Made-up dossier, on a copy of the test dossier."""
    import shutil
    from docx import Document
    from PIL import Image
    w0, _ = built
    w = Work(tmp_path / 'work')
    shutil.copytree(w0.root, w.root, dirs_exist_ok=True)
    code, out = wk('stage', w.root, 'build')
    assert code == 0, out
    rec = json.loads((w.root / 'build.json').read_text(encoding='utf-8'))
    if not any(x['req'] == 'S-02' for x in rec['items']):
        code, out = bt(w.root, 'redo', 'S-02', 'الصيغة البنائية غير مرسومة في الجزء الوارد.')
        assert code == 0, out
    code, out = bt(w.root, 'brief', 'S-02')
    assert code == 0 and 'structure.image takes a picture' in out and '"box"' in out
    code, out = bt(w.root, 'view', '1')
    png = Path(out.split(' — ')[0])
    assert code == 0 and png.is_file() and Image.open(png).size[0] > 100
    assert bt(w.root, 'view', '99999')[0] == 2                                      # no such page
    fields = {'formula': 'C10H12N2O', 'mw': '176.2', 'stereo': 'none'}
    bad = tmp_path / 'bad.json'
    bad.write_text(json.dumps({'sections': {'structure': {**fields, 'image': {'page': 1, 'box': [0.6, 0.1, 0.2, 0.5]}}}}), encoding='utf-8')
    code, out = bt(w.root, 'write', 'S-02', '@' + str(bad))
    assert code == 2 and 'left < right' in out                                    # a region that is not one
    good = tmp_path / 'good.json'
    good.write_text(json.dumps({'sections': {'structure': {**fields, 'image': {'page': 1, 'box': [0.1, 0.1, 0.6, 0.5],
                                                                             'caption': 'As drawn on page 1 of the dossier'}}},
                                'gaps': [], 'sources': {'structure': 'page 1'}}), encoding='utf-8')
    code, out = bt(w.root, 'write', 'S-02', '@' + str(good))
    assert code == 0 and 'picture(s) drawn from the pages' in out, out
    it = next(x for x in json.loads((w.root / 'build.json').read_text(encoding='utf-8'))['items'] if x['req'] == 'S-02')
    doc = Document(it['docx'])
    assert len(doc.inline_shapes) == 1                                              # the drawing, in the document
    pic = Path(out.split('look at each: ')[1].split(',')[0].strip())
    full = Image.open(w.root / 'built' / 'pictures' / pic.name)
    page = Image.open(png)
    assert abs(full.size[0] / full.size[1] - (0.5 * page.size[0]) / (0.4 * page.size[1])) < 0.05    # the region asked, not the page
    assert any('As drawn on page 1' in c.text for t in doc.tables for r in t.rows for c in r.cells)


def test_the_application_form_is_briefed_and_generated_in_the_build_stage(built, tmp_path):
    """His dossier of 29/11: the registration form written again (build redo M1-01) stopped at its brief — «KeyError annex1» in the
    prefill, Annex I's fields being in its own template, not in the generators' table — so the session could not write it. Its brief
    now gives Annex I's fields (and one box per drug substance), and generate takes the boxes with the form. Made-up values, on a
    copy of the test dossier."""
    import shutil
    from dossier_engine.generate import letters
    from dossier_engine.yamlfast import load as yload
    w0, _ = built
    w = Work(tmp_path / 'work')
    shutil.copytree(w0.root, w.root, dirs_exist_ok=True)
    code, out = wk('stage', w.root, 'build')
    assert code == 0, out
    rec = json.loads((w.root / 'build.json').read_text(encoding='utf-8'))
    if not any(x['req'] == 'M1-01' for x in rec['items']):
        code, out = bt(w.root, 'redo', 'M1-01', 'النموذج الوارد يذكر التركيب القديم وليس عليه ختم الشركة.')
        assert code == 0, out
    code, out = bt(w.root, 'brief', 'M1-01')
    assert code == 0 and 'GENERATOR «annex1»' in out and '"portal_username"' in out and '"apis"' in out, out[:600]
    t = yload(open(letters.TPL / 'annex1.yaml', encoding='utf-8').read())
    data = {f['key']: 'Made-up value' for sec in t['sections'] for f in sec['fields']}
    data.update({f['key']: 'Made-up contact' for f in t['contact']}, signatory='A. Example', signatory_title='Regulatory Affairs Manager',
                company='Example Pharm Co.', distributors='Example Distribution Co.')
    part = tmp_path / 'part.json'
    part.write_text(json.dumps({k: v for k, v in data.items() if k != 'portal_username'}), encoding='utf-8')
    code, out = bt(w.root, 'generate', 'M1-01', '@' + str(part))
    assert code == 2 and 'portal_username' in out, out                              # what is missing, said
    data['apis'] = [{'option': 'Full details in the PD', 'name_form_specs': 'Zentorine, powder, BP', 'manufacturer_gmp_address':
                     'Example Actives Ltd., Example Town', 'studies': 'Stability 25 °C/60 % RH, 3 batches'}]
    full = tmp_path / 'full.json'
    full.write_text(json.dumps(data), encoding='utf-8')
    code, out = bt(w.root, 'generate', 'M1-01', '@' + str(full))
    assert code == 0 and 'generated:' in out, out
    it = next(x for x in json.loads((w.root / 'build.json').read_text(encoding='utf-8'))['items'] if x['req'] == 'M1-01')
    assert it['state'] == 'built' and Path(it['pdf']).is_file() and it['ctx']['apis'][0]['studies'].startswith('Stability')


def test_what_the_program_writes_is_not_judged_by_the_kind_rule_and_has_a_title(built, tmp_path):
    """His dossier of 29/11: the substance sections written from the BP monographs were each «deficient — Critical» in the
    assessor's technical file — the kind rule read «monograph» in them as a method of analysis and sent them to another item, and
    their PDFs had no title. A document the build stage wrote for an item is that item's (the kind rule does not judge it), and its
    PDF carries its title. Made-up dossier, on a copy of the test dossier."""
    import shutil
    import pikepdf
    from dossier_engine.combined import ebox
    w0, _ = built
    w = Work(tmp_path / 'work')
    shutil.copytree(w0.root, w.root, dirs_exist_ok=True)
    code, out = wk('stage', w.root, 'build')
    assert code == 0, out
    rec = json.loads((w.root / 'build.json').read_text(encoding='utf-8'))
    if not any(x['req'] == 'S-02' for x in rec['items']):
        assert bt(w.root, 'redo', 'S-02', 'الصيغة البنائية غير مرسومة في الجزء الوارد.')[0] == 0
    answers = tmp_path / 's02.json'
    answers.write_text(json.dumps({'sections': {'structure': {
        'formula': 'C10H12N2O, as given in the BP 2022 monograph', 'mw': '176.2 (monograph)', 'stereo': 'none: the monograph names no centre'}},
        'gaps': [], 'sources': {'structure': 'BP 2022 monograph, page 3'}}), encoding='utf-8')
    code, out = bt(w.root, 'write', 'S-02', '@' + str(answers))
    assert code == 0, out
    assert 'to be signed' not in out                                                 # a CTD section: signed by no one
    rec = json.loads((w.root / 'build.json').read_text(encoding='utf-8'))
    for n, x in enumerate(rec['items'], 1):
        if x['state'] == 'to do':
            assert bt(w.root, 'cannot', f'#{n}', 'لا تذكر صفحات الملف ما يلزم لكتابته؛ تقدّمه الشركة.')[0] == 0
    code, out = bt(w.root, 'finish')
    assert code == 0, out
    s02 = next(x for x in json.loads((w.root / 'built.json').read_text(encoding='utf-8')) if x['req'] == 'S-02')
    # his vaccine's 3.2.S.4.5, written by the program, went into the sequence with «DRAFT — unsigned» on every page (7/12): the
    # mark is only on what waits for the company's signature
    from docx import Document
    from dossier_engine.generate.docx_kit import DRAFT
    head = [q.text for sec in Document(s02['docx']).sections for q in sec.header.paragraphs]
    assert not s02['sign'] and not any(DRAFT in t for t in head), head
    assert DRAFT not in subprocess.run(['pdftotext', s02['pdf'], '-'], capture_output=True, text=True).stdout
    with pikepdf.open(s02['pdf']) as pdf:
        assert str(pdf.docinfo.get('/Title', '')).startswith('Structure')                       # its title, in its properties
    m = ebox.make(w)
    docs = [d for d in m['st'].documents(m['did']) if (d.get('meta') or {}).get('built') and d['slot_id'].startswith('S-02')]
    assert docs and not [f for d in docs for f in d['findings'] if f.get('rule') == 'DOC-KIND'], [d['findings'] for d in docs]
    assert not [f for d in docs for f in d['findings'] if f.get('rule') == 'PDF-INFO']


def test_a_choice_of_his_is_asked_with_one_tap_and_written_with_his_answer(built, tmp_path):
    """His dossier of 29/11: the S-part option of each substance's maker (DMF, CEP or full details) is his choice, yet it went
    to his list as a missing document («cannot»). `build ask` puts it to him in the page as a question with its choices; the
    item waits, does not stop the build's finish, shows in the missing list as «قرار منك»; once he answers, the build stage
    run again gives it «to do» with his choice. Made-up dossier, on a copy of the test dossier."""
    import hashlib
    import shutil
    w0, _ = built
    w = Work(tmp_path / 'work')
    shutil.copytree(w0.root, w.root, dirs_exist_ok=True)
    code, out = wk('stage', w.root, 'build')
    assert code == 0, out
    rec = json.loads((w.root / 'build.json').read_text(encoding='utf-8'))
    review = json.loads((w.root / 'review.json').read_text(encoding='utf-8'))
    open_slots = {i['slot'] for g in review['parties'] if g.get('kind') == 'company' for i in g.get('items') or []}
    it = next(x for x in rec['items'] if x['state'] == 'to do' and x['item'] in open_slots)
    q = 'ما طريقة تقديم هذه البيانات لهذا المصنّع؟'
    assert bt(w.root, 'ask', it['item'], 'which way?', 'DMF', 'CEP')[0] == 2                     # in formal Arabic
    assert bt(w.root, 'ask', it['item'], q, 'DMF', ' ')[0] == 2                                  # two choices at least
    code, out = bt(w.root, 'ask', it['item'], q, 'DMF', 'CEP', 'كاملة في 3.2.S')
    assert code == 0 and 'asked:' in out, out
    code, out = bt(w.root, 'list')
    assert 'asked of him' in out and ' ask ' in out
    rec = json.loads((w.root / 'build.json').read_text(encoding='utf-8'))
    for n, x in enumerate(rec['items'], 1):
        if x['state'] == 'to do':
            assert bt(w.root, 'cannot', f'#{n}', 'لا تذكر صفحات الملف ما يلزم لكتابته؛ تقدّمه الشركة.')[0] == 0
    code, out = bt(w.root, 'finish')
    assert code == 0, out                                                                        # a question does not stop it
    assert wk('status', w.root, 'needs')[0] == 0
    p = patch(w.root)
    qid = 'q' + hashlib.sha1(('build:' + it['item']).encode('utf-8')).hexdigest()[:8]
    asked = next(x for x in p['questions'] if x['id'] == qid)
    assert asked['item'] == q and [o['value'] for o in asked['options']] == ['DMF', 'CEP', 'كاملة في 3.2.S'] and asked['state'] == 'open'
    row = next(i for g in p['todo']['parties'] for i in g['items'] if i['id'] == it['item'])
    assert row['state'] == 'decide' and q in row['note'] and row['q'] == qid                     # «اختر» opens its question
    assert wk('answer', w.root, qid, 'CEP')[0] == 0
    p = patch(w.root)
    row = next(i for g in p['todo']['parties'] for i in g['items'] if i['id'] == it['item'])
    assert row['state'] == 'missing' and '«CEP»' in row['note']                                   # he chose: Claude writes it
    code, out = wk('stage', w.root, 'build')
    assert code == 0, out
    again = next(x for x in json.loads((w.root / 'build.json').read_text(encoding='utf-8'))['items'] if x['item'] == it['item'])
    assert again['state'] == 'to do' and again['choice'] == 'CEP' and 'اختيار المالك: CEP' in again['note']


def test_every_font_of_the_pdfs_the_program_writes_is_embedded(built):
    """His dossier of 6/12: the sequence's check (best practice EG-BP-E23) named the program's own cover letter and tracking
    table among the PDFs with a font not embedded — reportlab starts every page in Helvetica, which it never embeds, though no
    word was written in it. The pages start in the program's own font now. The PDFs the program writes for the sequence: the
    cover letter, the tracking table and what the build stage wrote. Made-up dossier."""
    w, _ = built
    files = [w.root / 'ectd' / 'generated' / n for n in ('cover.pdf', 'tracking.pdf')]
    files += [Path(x['pdf']) for x in json.loads((w.root / 'built.json').read_text(encoding='utf-8'))]
    for f in files:
        rows = subprocess.run(['pdffonts', str(f)], capture_output=True, text=True).stdout.splitlines()[2:]
        assert rows and all(r.split()[-5] == 'yes' for r in rows), (f.name, rows)


def test_an_item_that_waits_on_his_choice_is_briefed_and_written_with_it(built, tmp_path):
    """His dossier of 6/12: once he answered the step-8 questions, `brief` on each asked item gave only «State: ask» and no
    template, though the runbook says brief then write, where it stands. Until he answers, brief says the item waits for him;
    after, it gives the item's template with his choice at its head, and the item is written with it. Made-up dossier and
    question, on a copy of the test dossier."""
    import hashlib
    import shutil
    w0, _ = built
    w = Work(tmp_path / 'work')
    shutil.copytree(w0.root, w.root, dirs_exist_ok=True)
    code, out = wk('stage', w.root, 'build')
    assert code == 0, out
    q = 'بأيّ قائمة من قوائم الدول يُكتب هذا البيان؟'
    code, out = bt(w.root, 'ask', 'M1-15', q, 'دول التسجيل والتسويق', 'دول التسجيل وحدها')
    assert code == 0, out
    code, out = bt(w.root, 'brief', 'M1-15')
    assert code == 0 and 'His answer has not come yet' in out and 'HOW TO ANSWER' not in out, out
    qid = 'q' + hashlib.sha1('build:M1-15'.encode('utf-8')).hexdigest()[:8]
    assert wk('status', w.root, 'needs')[0] == 0
    assert wk('answer', w.root, qid, 'دول التسجيل وحدها')[0] == 0
    code, out = bt(w.root, 'brief', 'M1-15')
    assert code == 0, out
    assert 'HIS CHOICE (asked in the page): «دول التسجيل وحدها»' in out and 'HOW TO ANSWER' in out and 'countries [table]' in out
    (tmp_path / 'countries.json').write_text(json.dumps(COUNTRIES, ensure_ascii=False), encoding='utf-8')
    code, out = bt(w.root, 'write', 'M1-15', '@' + str(tmp_path / 'countries.json'))
    assert code == 0 and 'written:' in out, out
    it = next(x for x in json.loads((w.root / 'build.json').read_text(encoding='utf-8'))['items'] if x['item'] == 'M1-15')
    assert it['state'] == 'built' and Path(it['pdf']).is_file()
    code, out = bt(w.root, 'brief', 'M1-15')                         # written: the template again, to write it anew if need be
    assert code == 0 and 'State: built' in out and 'HOW TO ANSWER' in out


def test_an_item_he_says_does_not_apply_is_not_missing_anywhere(built, tmp_path):
    """His dossier of 6/12: three items he said do not apply on the first assessment («غير منطبق», with his reason) were still
    on the build's list as the company's to give, counted missing in ctd.zip (92 instead of 89) and marked deficient by the
    review — only the desk's own list said them exempt. His word now reaches eBOX's copy of the dossier (ebox.make → the store's
    `waived`) and ctd.zip: the build does not list them, nothing counts them missing or asks for them, the review does not mark
    them, the report and the list say them with his reason. An item that holds a document of the dossier (S-01) is there: his
    word does not take it off anywhere. Made-up dossier and reasons, on a copy of the test dossier."""
    import shutil
    from docx import Document
    w0, _ = built
    w = Work(tmp_path / 'work')
    shutil.copytree(w0.root, w.root, dirs_exist_ok=True)
    before = json.loads((w.root / 'review.json').read_text(encoding='utf-8'))
    other = next(i['slot'] for g in before['parties'] if g['kind'] != 'company' for i in g['items'] if '@' not in i['slot'])
    assert 'M5-04' in {i['slot'] for g in before['parties'] for i in g['items']}           # a study report: open before his word
    why = 'سبب مصطنع للاختبار: لا ينطبق على هذا المستحضر.'
    for slot in ('M5-04', other):
        code, out = wk('choice', w.root, slot, 'na', why)
        assert code == 0, out
    held = 'سبب آخر مصطنع: بند عليه مستنده.'
    s01 = next(r['slot'] for r in json.loads((w.root / 'model.json').read_text(encoding='utf-8'))['requirements']
               if r['slot'].startswith('S-01@') and r.get('documents'))                     # the substance's item, by its whole name
    code, out = wk('choice', w.root, s01, 'na', held)                                       # an item that holds its document
    assert code == 0, out
    code, out = wk('stage', w.root, 'build')
    assert code == 0, out
    assert 'غير منطبقة بقرار صاحب الملف: 2' in out
    rec = json.loads((w.root / 'build.json').read_text(encoding='utf-8'))
    assert 'M5-04' not in {x['item'] for x in rec['items']} and rec['waived'] == {'M5-04': why, other: why}
    for n, x in enumerate(rec['items'], 1):
        if x['state'] == 'to do':
            assert bt(w.root, 'cannot', f'#{n}', 'لا تذكر صفحات الملف ما يلزم لكتابته؛ تقدّمه الشركة.')[0] == 0
    code, out = bt(w.root, 'finish')
    assert code == 0, out
    for s in ('ectd', 'report'):
        code, out = wk('stage', w.root, s)
        assert code == 0, out
    cz = json.loads((w.root / 'ctdzip.json').read_text(encoding='utf-8'))
    assert not {'M5-04', other} & {x['id'] for x in cz['required_missing']}
    assert {x['id'] for x in cz['waived']} == {'M5-04', other}                                  # S-01 holds its document: there
    review = json.loads((w.root / 'review.json').read_text(encoding='utf-8'))
    assert not {'M5-04', other} & {i['slot'] for g in review['parties'] for i in g['items']}          # nobody is asked for them
    assert not {'MISSING-M5-04', 'MISSING-' + other} & {f['question'] for f in review['findings']}    # the review does not mark them
    assert {'MISSING-M5-04', 'MISSING-' + other} & {f['question'] for f in before['findings']}
    assert review['points']['open'] == sum(len(g['items']) for g in review['parties'])
    rep = json.loads((w.root / 'report.json').read_text(encoding='utf-8'))
    d = Document(rep['ctd']['docx'])
    text = '\n'.join([q.text for q in d.paragraphs] + [c.text for t in d.tables for r in t.rows for c in r.cells])
    assert 'بنود غير منطبقة بقرار صاحب الملف' in text and why in text and held not in text
    assert wk('model', w.root)[0] == 0
    m = json.loads((w.root / 'model-page.json').read_text(encoding='utf-8'))
    item = next(i for mod in m['modules'] for i in mod['items'] if i.get('slot') == 'M5-04')
    assert item['tri'] == 'exempt' and item['tnote'] == 'غير منطبق بقرارك: ' + why                    # his words first, as before
    assert not [x for x in m['assessment']['exempt'] if x['slot'] == 'M5-04' and not x['why'].startswith('غير منطبق بقرارك')]


def test_a_response_to_the_authority_is_the_next_sequence(built, tmp_path):
    # after submission: the authority's letter answered in sequence 0001 — the response (EG «Responses to Questions»), a document
    # that replaces the one the authority has (operation replace, modified-file to its leaf), one new document; made-up letter
    from fixtures_pdf import make_pdf_lines
    w, _ = built
    letter = make_pdf_lines(tmp_path / 'letter.pdf', ['Egyptian Drug Authority', 'Request for supplementary information',
                                                     '1. Provide the updated finished product specification.'], 'Letter')
    spec = make_pdf_lines(tmp_path / 'spec.pdf', ['Updated specification', 'Assay 95.0-105.0 per cent; dissolution Q = 80 % in 30 min.'], 'Spec')
    extra = make_pdf_lines(tmp_path / 'extra.pdf', ['Supportive batch data', 'Three batches, all within the specification.'], 'Data')
    assert rs(w.root, 'answer', '{}')[1].startswith('REFUSED: no response under way')
    code, out = rs(w.root, 'start', letter, 'Response to the request for supplementary information')
    assert code == 0 and 'sequence 0001 begun, after 0000' in out, out
    assert 'supplementary information' in rs(w.root, 'letter-text')[1]
    leaves = [l.split() for l in rs(w.root, 'leaves')[1].splitlines() if l.strip()]
    target = next(l for l in leaves if l[1] == '0000' and l[2].startswith('3.2.P'))
    assert rs(w.root, 'replace', 'no-such-leaf', spec)[1].startswith('REFUSED: no leaf')
    assert rs(w.root, 'add', '3.2.S.4.4', extra, 'Batch analyses')[1].startswith('REFUSED: a drug substance')
    assert rs(w.root, 'replace', target[0], spec, 'Specification (updated)')[0] == 0
    assert rs(w.root, 'add', '3.2.P.5.4', extra, 'Batch analyses (supportive)')[0] == 0
    assert rs(w.root, 'answer', '{"sections": {"answers": {"rows": []}}}')[1].startswith('REFUSED: the response is one JSON object')
    answers = {'sections': {'addressee': 'Egyptian Drug Authority', 'subject': 'Response — Zentorix film-coated tablets',
                            'reference': "The authority's request for supplementary information",
                            'answers': {'rows': [['1', 'Provide the updated specification.', 'The updated specification is provided.',
                                                  '3.2.P.5.1 Specification (updated)']]},
                            'signature': {'signatory': 'A. Example', 'signatory_title': 'Regulatory Affairs Manager',
                                          'applicant': 'Example Pharma Ltd.', 'date': '2026-11-28'}}, 'gaps': [], 'notes': ''}
    (tmp_path / 'answers.json').write_text(json.dumps(answers), encoding='utf-8')
    code, out = rs(w.root, 'answer', '@' + str(tmp_path / 'answers.json'))
    assert code == 0 and 'signed and stamped' in out, out                          # the company's seal of this dossier signs it
    code, out = rs(w.root, 'write')
    assert code == 0, out
    rec = json.loads((w.root / 'respond-0001.json').read_text(encoding='utf-8'))
    seq = Path(rec['sequence'])
    index = (seq / 'index.xml').read_text(encoding='utf-8')
    regional = (seq / 'm1' / 'eg' / 'eg-regional.xml').read_text(encoding='utf-8')
    assert 'operation="replace"' in index and f'modified-file="../0000/index.xml#{target[0]}"' in index
    assert '<m1-responses>' in regional and (seq / 'm1' / 'eg' / 'responses' / 'responses.pdf').exists()
    assert 'response' in regional and '0000' in regional                            # submission unit, related sequence
    assert rec['validation']['failed'] == ['EG-PF-E06'], rec['validation']           # only the tracking number EDA gives
    assert all(v['ok'] for k, v in rec['global_check'].items() if k.startswith('1 · ICH')), rec['global_check']
    assert Path(rec['zip']).exists() and (w.root / 'lifecycle' / '0000' / 'index.xml').exists()
    assert rs(w.root, 'leaves')[1].startswith('REFUSED: no response under way')       # written: the next letter starts 0002
