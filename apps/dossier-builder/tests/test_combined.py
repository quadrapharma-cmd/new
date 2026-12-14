"""The combined-file program (dossier_engine.combined) on a made-up dossier (tests/combined_fixture.py: «Zentorix», «Example
Pharma Ltd.» — rule 7): every stage from the received files to the eCTD sequence and the reports."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pikepdf
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'engine'))
sys.path.insert(0, str(HERE))

from dossier_engine.combined import assemble, assess, checks, ctdzip, ebox, ectd, ectd40, fix, ocr, read, repeats, report, split, validate  # noqa: E402
from dossier_engine.combined.common import PROFILE_EG, Work, parse_ranges, ranges  # noqa: E402
from dossier_engine.combined.pdfedit import edit_page  # noqa: E402

import combined_fixture  # noqa: E402

NEED = [t for t in ('ocrmypdf', 'tesseract', 'pdftoppm', 'pdftotext', 'soffice') if not shutil.which(t)]
pytestmark = pytest.mark.skipif(bool(NEED), reason=f'tools missing: {NEED}')


@pytest.fixture(scope='module')
def work(tmp_path_factory):
    root = tmp_path_factory.mktemp('combined')
    combined_fixture.build(root / 'received')
    w = Work(root / 'work')
    read.run(root / 'received', w)
    repeats.run(w)
    ocr.run(w)
    return w


def test_ranges():
    assert ranges([1, 2, 3, 7, 9, 10]) == '1–3, 7, 9–10'
    assert parse_ranges('1-3, 7') == [1, 2, 3, 7]
    assert parse_ranges('4–5') == [4, 5]


def test_read(work):
    files = work.load('read/files.json')
    pdf = next(f for f in files if f['kind'] == 'pdf')
    assert pdf['pages'] == 47
    word = next(f for f in files if f['kind'] == 'rtf')
    assert word['keep_as'] == 'MODULE - I ZENTORIX.rtf' and word['aside']
    assert word['matches']['block'] == 'MODULE I'
    top = [o for o in work.load('read/outline.json') if o['level'] == 0]
    assert [o['page'] for o in top] == [1, 13, 20, 30, 40, 45]
    assert len(list((work.read / 'thumbs').glob('p*.png'))) == 47


def test_repeated_block(work):
    rep = work.load('repeats.json')
    assert [(d['from'], d['to'], d['same_as']) for d in rep['dropped']] == [(30, 39, [20, 29])]
    assert rep['kept'] == [[1, 29], [40, 47]]


def test_ocr_reads_the_pictures(work):
    parts = work.load('parts.json')
    assert [(p['from'], p['to']) for p in parts] == [(1, 29), (40, 47)]
    assert all(not p['still_without_text'] for p in parts)
    # the copy before the OCR is not kept: its pages are the received file's own, where the page check finds them
    assert all(not Path(p['raw']).exists() and Path(p['source']).name == 'Combined dossier.pdf' and p['offset'] == 1 for p in parts)
    text = work.pages_text('read/ocr.txt')
    assert 'Reactor R-101' in text[7] and 'Certificate 3' in text[21]
    assert text[33] == ''                                            # a page of the repeated block: never read


def test_split_proposal(work):
    docs, removed = split.run(work)
    by = {d['ctd']: d for d in docs}
    out = {r['page']: r['why'] for r in removed}
    assert 1 in out and 2 in out                                      # the drug substance's table of contents
    assert by['3.2.S.1.1']['pages'] == [3]
    assert 5 in out and '3.2.S.2' in out[5]                           # the group's separator
    assert by['3.2.S.2.2']['pages'] == [7, 8]                         # the picture page joins the document before it
    assert by['3.2.P.1']['pages'] == [14]                             # printed «3.2.P.2.1», its title is 3.2.P.1's
    assert 'printed heading «3.2.P.2.1»' in by['3.2.P.1']['note']
    assert 40 in out and 45 in out                                    # the modules' covers
    assert by['2.2']['pages'] == [41] and by['2.5']['pages'] == [44]
    annex = next(d for d in docs if d['title'].startswith('Annexure 1'))
    assert annex['pages'] == list(range(20, 30)) and annex['path'].startswith('Module 3/Annexures to be placed/')
    assert all(p not in out and p not in [x for d in docs for x in d['pages']] for p in range(30, 40))
    assert not work.load('plan.json')['missing']


def test_decisions_and_record(work):
    plan = work.load('plan.json')
    wanted = [dict(d) for d in plan['proposal']['docs']]
    for d in wanted:
        if d['title'].startswith('Annexure 1'):
            d.update({'path': 'Module 3/3.2.S Zentorine/3.2.S.2 Manufacture/3.2.S.2.3 Control of materials.pdf', 'ctd': '3.2.S.2.3',
                      'title': '3.2.S.2.3 Control of materials (Zentorine)'})
    edits, notes = split.record(plan['proposal']['docs'], plan['proposal']['removed'], wanted, plan['proposal']['removed'])
    assert len(edits) == 1 and edits[0]['ctd'] == '3.2.S.2.3' and edits[0]['pages'] == '20-29'
    (work.root / 'dossier.json').write_text(json.dumps({'plan': edits, 'names': {'product': 'Zentorix tablets'}}), encoding='utf-8')
    docs, _ = split.run(work)
    got = next(d for d in docs if d['ctd'] == '3.2.S.2.3')
    assert got['pages'] == list(range(20, 30)) and got['by'] == 'decision'
    same, renamed, other = split.compare(docs, [d for d in wanted])
    assert len(other) == 0


def test_assemble_checks_every_page(work):
    res = assemble.run(work)
    assert res['wrong'] == [] and res['pages_checked'] == sum(len(d['pages']) for d in work.load('plan.json')['docs'])
    assert res['worst_look_change'] < 0.01
    folder = Path(res['folder'])
    assert (folder / 'Not for submission' / 'Word files received' / 'MODULE - I ZENTORIX.rtf').exists()
    one = next(folder.rglob('3.2.S.1.1 Nomenclature.pdf'))
    with pikepdf.open(one) as pdf:
        assert len(pdf.pages) == 1 and str(pdf.Root.PageMode) == '/UseOutlines'


def test_findings(work):
    found = checks.run(work)
    rules = {f['rule'] for f in found}
    assert 'units' in rules and 'heading_number' in rules
    units = next(f for f in found if f['rule'] == 'units')
    assert units['severity'] == 'critical' and '41' in units['where'] and '14' in units['where']


def test_correction_inside_a_pdf(work, tmp_path):
    folder = Path(work.load('assembled.json')['folder'])
    src = folder / 'Module 2' / '2.2 CTD introduction.pdf'
    with pikepdf.open(src) as pdf:
        assert edit_page(pdf, 0, [('1.25 mcg', '1.25 mg')]) == [('1.25 mcg', '1.25 mg')]
        pdf.save(tmp_path / 'fixed.pdf')
    text = subprocess.run(['pdftotext', str(tmp_path / 'fixed.pdf'), '-'], capture_output=True, text=True).stdout
    assert '1.25 mg' in text and 'mcg' not in text
    with pikepdf.open(src) as pdf, pytest.raises(ValueError):
        edit_page(pdf, 0, [('1.25 mcg', '1.25 mcgx')])                  # adding is refused: deletions only


def test_qos_file_names_the_substance_without_its_manufacturer():
    assert ectd.without_maker('zentorine-ep', 'example pharma ltd., some city') == 'zentorine'          # initials
    assert ectd.without_maker('zentorine-example', 'Example Pharma Ltd.') == 'zentorine'               # first word
    assert ectd.without_maker('zentorine-exp', '', 'Zentorine (EXP)') == 'zentorine'                   # the dossier's short name
    assert ectd.without_maker('zentorine-ex', 'example pharma ltd.') == 'zentorine-ex'                 # not the manufacturer's
    assert ectd.without_maker('ep', 'example pharma ltd.') == 'ep'                                     # nothing left: kept
    assert ectd.without_maker('zentorine-whole-cell', '', 'Zentorine (whole cell)') == 'zentorine-whole-cell'


def test_translation_check_and_rtl_page():
    en = [{'t': 'PACKAGE LEAFLET'}, {'p': 'Each tablet contains 10 mg.'}, {'rows': [['Zentorine', '10 mg']]}]
    ar = [{'t': 'النشرة الداخلية'}, {'p': 'يحتوي كل قرص على 10 mg.'}, {'rows': [['زنتورين', '10 mg']]}]
    assert fix.check_translation(en, ar) == []
    bad = [{'t': 'النشرة الداخلية'}, {'p': 'يحتوي كل قرص على 20 mg.'}, {'rows': [['زنتورين', '10 mg']]}]
    assert fix.check_translation(en, bad)
    html = fix.html_rtl(ar, 'Leaflet')
    assert '<span dir="ltr">10\u00a0mg</span>' in html            # the number and its unit kept together, left to right


def test_every_kind_of_block_reaches_the_leaflet_files(tmp_path):
    """Each kind of block the decisions store accepts, the sub-heading \u00abs\u00bb among them, is written into the Arabic leaflet's
    Word file and page and into the English Word file: none is left out without a word. The two Arabic writers once had no
    \u00abs\u00bb branch, and every sub-heading of the Arabic leaflet was lost from its Word file and its PDF."""
    import html as markup
    import re
    from docx import Document
    from dossier_engine.combined.decide.store import KINDS
    ar = {'t': '\u0627\u0644\u0646\u0634\u0631\u0629 \u0627\u0644\u062f\u0627\u062e\u0644\u064a\u0629: \u0645\u0639\u0644\u0648\u0645\u0627\u062a \u0644\u0644\u0645\u0631\u064a\u0636', 'h': '1. \u0645\u0627 \u0647\u0648 \u0632\u0646\u062a\u0648\u0631\u064a\u0643\u0633 \u0648\u0645\u0627 \u062f\u0648\u0627\u0639\u064a \u0627\u0633\u062a\u0639\u0645\u0627\u0644\u0647',
          's': '\u0645\u0627\u0630\u0627 \u062a\u062d\u062a\u0648\u064a \u0647\u0630\u0647 \u0627\u0644\u0646\u0634\u0631\u0629\u061f', 'p': '\u064a\u062d\u062a\u0648\u064a \u0643\u0644 \u0642\u0631\u0635 \u0639\u0644\u0649 10 mg \u0645\u0646 zentorine\u060c \u0648\u062a\u064f\u0633\u062a\u0639\u0645\u0644 1\u20132 \u0642\u0631\u0635 \u064a\u0648\u0645\u064a\u064b\u0627.',
          'b': '\u0625\u0630\u0627 \u0643\u0627\u0646\u062a \u0644\u062f\u064a\u0643 \u062d\u0633\u0627\u0633\u064a\u0629 \u0644\u0644\u0645\u0627\u062f\u0629 \u0627\u0644\u0641\u0639\u0627\u0644\u0629.', 'rows': [['\u0632\u0646\u062a\u0648\u0631\u064a\u0646', '10 mg'], ['\u0644\u0627\u0643\u062a\u0648\u0632', '50 mg']]}
    en = {'t': 'PACKAGE LEAFLET: INFORMATION FOR THE PATIENT', 'h': '1. What Zentorix is and what it is used for',
          's': 'What is in this leaflet', 'p': 'Each tablet contains 10 mg of zentorine.', 'b': 'If you are allergic to zentorine.',
          'rows': [['Zentorine', '10 mg'], ['Lactose', '50 mg']]}
    assert set(ar) == set(en) == set(KINDS)          # a kind added to the store is added here, and to the three writers
    blocks_ar, blocks_en = [{k: v} for k, v in ar.items()], [{k: v} for k, v in en.items()]

    def plain(s):
        return re.sub('[\u200e\u200b\u2060]', '', s).replace('\u00a0', ' ')

    def texts(b):
        return [c for r in b['rows'] for c in r] if 'rows' in b else [b[next(iter(b))]]

    def word(p):
        d = Document(str(p))
        return plain('\n'.join([x.text for x in d.paragraphs] + [c.text for t in d.tables for r in t.rows for c in r.cells]))
    fix.word_rtl(tmp_path / 'pl-ar.docx', '\u0627\u0644\u0646\u0634\u0631\u0629 \u0627\u0644\u062f\u0627\u062e\u0644\u064a\u0629', blocks_ar, 'Example Pharma Ltd.')
    fix.word_en(tmp_path / 'pl-en.docx', 'Package leaflet', blocks_en, 'Zentorix 10 mg', 'Example Pharma Ltd.')
    page = fix.html_rtl(blocks_ar, '\u0627\u0644\u0646\u0634\u0631\u0629 \u0627\u0644\u062f\u0627\u062e\u0644\u064a\u0629')
    body = plain(markup.unescape(re.sub(r'<[^>]+>', '', page.split('<body>', 1)[1])))
    got_ar, got_en = word(tmp_path / 'pl-ar.docx'), word(tmp_path / 'pl-en.docx')
    for b in blocks_ar:
        for t in texts(b):
            assert t in got_ar, ('Arabic Word file', next(iter(b)), t)
            assert t in body, ('Arabic page', next(iter(b)), t)
    for b in blocks_en:
        for t in texts(b):
            assert t in got_en, ('English Word file', next(iter(b)), t)
    assert f'<h3>{ar["s"]}</h3>' in page                     # the sub-heading is a heading of its own, not running text
    bold = [r for x in Document(str(tmp_path / 'pl-ar.docx')).paragraphs if plain(x.text) == ar['s'] for r in x.runs if r.text.strip()]
    assert bold and all(r.bold for r in bold)                 # and in the Word file it is bold, like the English one


def test_ectd_sequence_and_validation(work):
    dec = json.loads((work.root / 'dossier.json').read_text(encoding='utf-8'))
    dec['fixes'] = [{'doc': 'Module 2/2.2 CTD introduction.pdf', 'page': 1, 'edits': [['1.25 mcg', '1.25 mg']], 'note': 'unit corrected'}]
    dec['ectd'] = {'today': '2026-11-17', 'envelope': {
        'identifier': '0a7c1c1e-5b8a-4d6e-9f10-3c2b1a0d9e8f', 'submission_type': 'maa', 'tracking': 'EDA-TEST-1', 'unit': 'initial',
        'applicant': 'Example Pharma Ltd.', 'invented_name': 'Zentorix', 'registration': 'imported-finished', 'marketing': 'local',
        'inn': ['zentorine'], 'description': 'A made-up product for the tests'},
        'manufacturer': 'example pharma ltd.', 'product': {'product-name': 'zentorix', 'dosageform': 'film-coated tablet', 'manufacturer': 'example pharma ltd.'},
        'indication': 'example indication', 'substances': {'Zentorine': {'folder': 'zentorine-ex', 'substance': 'zentorine'}}}
    (work.root / 'dossier.json').write_text(json.dumps(dec), encoding='utf-8')
    rec = fix.run(work)
    assert rec['docs']['Module 2/2.2 CTD introduction.pdf']['changed_pixels'] < 0.01
    e = ectd.run(work)
    val = {r['rule']: r for r in work.load('validation.json')}
    assert val['EG-PF-7.4']['ok'] and val['EG-PF-9.4']['ok']          # both XML files valid against their DTDs
    assert val['EG-PF-11.2']['ok'] and val['EG-PF-15.8']['ok']        # checksums right, nothing unreferenced
    assert val['EG-PF-16.1']['ok']                                    # no PDF older than 1.4
    assert e['validation']['pf_fail'] == 0, [r for r in val.values() if not r['ok'] and r['kind'] == 'P/F']
    seq = Path(e['sequence'])
    index = (seq / 'index.xml').read_text(encoding='utf-8')
    assert 'm2/22-intro/introduction.pdf' in index
    fixed = next(l for l in e['leaves'] if l['code'] == '2.2')
    assert fixed['source'].endswith('.fixed.pdf')


def gbk_font_pdf(path):
    """A made-up one-page PDF whose font is named with bytes that are not UTF-8: «宋体» (SimSun) in GBK, CB CE CC E5, as the
    certificates of analysis of Chinese suppliers carry it. The font is not embedded."""
    text = b'BT /F1 14 Tf 72 720 Td (Certificate of analysis - made-up batch T-0001, assay 99.8 percent) Tj ET'
    objs = [b'<< /Type /Catalog /Pages 2 0 R >>',
            b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
            b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
            b'<< /Type /Font /Subtype /Type1 /BaseFont /ABCDEE+#CB#CE#CC#E5 /Encoding /WinAnsiEncoding >>',
            b'<< /Length %d >>\nstream\n' % len(text) + text + b'\nendstream']
    out, offs = bytearray(b'%PDF-1.7\n%\xe2\xe3\xcf\xd3\n'), []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b'%d 0 obj\n' % i + o + b'\nendobj\n'
    xref = len(out)
    out += b'xref\n0 %d\n0000000000 65535 f \n' % (len(objs) + 1) + b''.join(b'%010d 00000 n \n' % x for x in offs)
    out += b'trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (len(objs) + 1, xref)
    Path(path).write_bytes(bytes(out))


def test_the_sequence_check_reads_a_font_name_that_is_not_utf8(work, tmp_path):
    """Wouncure (13/12): two suppliers' certificates of analysis name their font in GBK. pdffonts prints a font's name as its raw
    bytes, and the sequence check stopped on them (UnicodeDecodeError) before the sequence was made. It reads past such a name
    now, and still sees what pdffonts says of the font (not embedded) and that the page has text."""
    seq = tmp_path / '0000'
    shutil.copytree(work.load('ectd.json')['sequence'], seq)

    def checked():
        return {r['rule']: r for r in validate.validate(seq, PROFILE_EG)}
    before = int(checked()['EG-BP-E23 (fonts)']['detail'].split()[0])
    gbk_font_pdf(seq / 'm1' / 'eg' / '0000-of-analysis-made-up.pdf')
    after = checked()
    fonts, text = after['EG-BP-E23 (fonts)'], after['EG-BP-E23 (text)']
    assert int(fonts['detail'].split()[0]) == before + 1 and '0000-of-analysis-made-up.pdf' in fonts['detail'], fonts
    assert '0000-of-analysis-made-up.pdf' not in text['detail'], text


def test_ectd40_and_ctd_zip_carry_the_same_documents(work):
    e = work.load('ectd.json')
    r4 = ectd40.run(work)
    assert r4['validation']['fail'] == 0, [x for x in r4['results'] if x['status'] == 'fail']
    assert r4['number'] == 1 and r4['documents'] + len(r4['left_out']) == len(e['leaves']) + len(e['m1'])
    seq4 = Path(r4['sequence'])
    assert seq4.parent.name == e['envelope']['identifier'].lower() and (seq4 / 'submissionunit.xml').exists()
    if any(l['code'] == '2.3.intro' for l in e['leaves']):       # 2.3's introduction: its own heading in 4.0 (a real dossier, 28/11)
        assert 'ich_2.3.i"' in (seq4 / 'submissionunit.xml').read_text(encoding='utf-8')
    md5s = {l['md5'] for l in e['leaves']}                       # the same bytes as the 3.2.2 sequence's
    import hashlib
    pdfs4 = [p for p in seq4.rglob('*.pdf')]
    assert pdfs4 and all(hashlib.md5(p.read_bytes()).hexdigest() in md5s | {m[4] for m in e['m1']} for p in pdfs4)
    cz = ctdzip.run(work)
    assert cz['unplaced'] == [] and cz['documents'] == r4['documents']
    import zipfile
    names = zipfile.ZipFile(cz['zip']).namelist()
    assert any(n.endswith('00-navigator.html') for n in names) and any(n.endswith('00-checklist.csv') for n in names)
    assert any('/3.2.S Zentorine - ' in n and '3.2.S.7 Stability' in n for n in names)        # 3.2.S.7.1 → EDA's 3.2.S.7 item
    assert not any('3.2.S.1.1 3.2.S.1.1' in n for n in names)                                # the number once in a name
    # each item's documents by their names in the zip (the review room opens one from the package the page keeps): every
    # document of the zip under its item, once
    placed = [p for paths in cz['placed'].values() for p in paths]
    assert sorted(placed) == sorted(n for n in names if n.endswith('.pdf')) and len(placed) == cz['documents']
    assert all(isinstance(s, str) and s for s in cz['placed'])


def test_a_run_again_with_nothing_changed_writes_the_same_files_byte_for_byte(work):
    """His vaccine dossier (7/12): steps 9 and 10 run again with nothing changed gave every PDF of the CTD copy new bytes — a new
    /ID, and the program's own pages a new date — so each «راجعتُه» mark (it keeps each document's CRC-32 and size) would read
    «changed». The same pages now make the same file: each leaf's /ID drawn from its bytes; the cover letter, the tracking table
    and the cross-references dated by the day they carry. Made-up dossier."""
    import hashlib
    import time
    import zipfile

    def sums(r):
        seq = Path(r['sequence'])
        return {p.relative_to(seq).as_posix(): hashlib.md5(p.read_bytes()).hexdigest() for p in seq.rglob('*.pdf')}

    def crcs(z):
        with zipfile.ZipFile(z) as f:
            return {i.filename: (i.CRC, i.file_size) for i in f.infolist() if i.filename.endswith('.pdf')}
    first = sums(ectd.run(work)), crcs(ctdzip.run(work)['zip'])
    time.sleep(1.1)                                                        # a second later: a time stamp would differ
    again = sums(ectd.run(work)), crcs(ctdzip.run(work)['zip'])
    assert [k for k in first[0] if first[0][k] != again[0].get(k)] == [] and [k for k in first[1] if first[1][k] != again[1].get(k)] == []
    assert first[0] and any(k.startswith('m1/') for k in first[0]) and first == again
    cover = next(Path(work.load('ectd.json')['sequence']) / k for k in first[0] if k.endswith('cover.pdf'))
    with pikepdf.open(cover) as pdf:
        assert str(pdf.docinfo['/CreationDate']).startswith('D:20261117')   # the day the letter carries (its «today»)


@pytest.mark.parametrize('country, outputs, check', [('SA', {'ctd-working', 'ectd32-working'}, 'eCTD 3.2.2 (GCC M1 1.5)'),
                                                     ('DE', {'ctd-working', 'ectd32-working'}, 'eCTD 3.2.2 (EU M1 3.1.1)'),
                                                     ('US', {'ctd-working'}, None)])
def test_another_country_through_the_full_program(work, country, outputs, check):
    r = ebox.run(work, country)
    assert r['country'] == country and set(r['files']) == outputs and all(Path(f).exists() for f in r['files'].values())
    assert r['placed'] >= 18
    if check:
        assert r['validation'][check]['ok'], r['validation'][check]
    kept = ebox.release(work)                                  # after the review: the working copies kept, eBOX's store removed
    assert set(kept['files']) == outputs and all(Path(f).exists() and Path(f).parent.name == 'ebox-out' for f in kept['files'].values())
    assert kept['store'] is None and not Path(r['store']).exists() and (kept['report'] is None) == (check is None)


def test_the_assessors_review_and_one_request_per_party(work):
    eg = ebox.run(work, 'EG')                                    # Egypt: its outputs are the eCTD stage's own, no working copy
    assert eg['files'] == {} and eg['working_copy'] is False and eg['missing_required'] > 0 and not (work.root / 'ebox-out').exists()
    r = assess.run(work)
    assert r['verdict'] in ('ready', 'ready_with_risks', 'not_ready') and r['counts']['total'] > 50
    screening = next(d for d in r['desks'] if d['dept'] == 'screening')
    assert screening['name'] == 'الفحص الأولي' and Path(screening['files']['report_pdf']).exists()
    asked = [p for p in r['parties'] if p['kind'] != 'company']
    assert asked and all(p.get('letter') and Path(p['letter']).exists() for p in asked)
    assert all(':' not in Path(p['letter']).name for p in asked)                 # a name every computer can keep
    text = subprocess.run(['pdftotext', asked[0]['letter'], '-'], capture_output=True, text=True).stdout
    assert 'Request for documents' in text and 'Zentorix' in text


def test_reports(work):
    out = report.run(work)
    for kind in ('ctd', 'ectd'):
        assert Path(out[kind]['pdf']).stat().st_size > 5000 and Path(out[kind]['docx']).exists()
    text = subprocess.run(['pdftotext', out['ctd']['pdf'], '-'], capture_output=True, text=True).stdout
    assert 'الخلاصة' in text and 'الملاحظات' in text
    assert Path(out['deliver']['ctd_zip']).exists() and Path(out['deliver']['ectd40_zip']).exists()
    etext = subprocess.run(['pdftotext', out['ectd']['pdf'], '-'], capture_output=True, text=True).stdout
    assert 'الصيغتان الأخريان' in etext
    ctext = subprocess.run(['pdftotext', out['ctd']['pdf'], '-'], capture_output=True, text=True).stdout
    assert 'مراجعة المق' in ctext and Path(out['deliver']['review']).exists()


def test_the_delivered_sequence_opens_in_the_full_program(work, tmp_path):
    """The desk's eCTD zip imported into eBOX's full program («import earlier sequences»): every document of Modules 3 finds its
    item — a sub-section's (3.2.S.7.1) in EDA's whole-section item (3.2.S.7)."""
    import dataclasses
    import zipfile
    from dossier_engine.app.store import Store
    from dossier_engine.profile import Api, Profile
    rep = work.load('report.json')
    st = Store(tmp_path / 'ebox')
    did = st.create_dossier('Zentorix', dataclasses.asdict(Profile(origin='imported', licence='imported', apis=[Api('Zentorine', 'example pharma ltd.')])),
                            {'name': 'Zentorix', 'dosageform': 'film-coated tablet', 'manufacturer': 'example pharma ltd.'}, {'applicant': 'Example Pharma Ltd.'})
    z = zipfile.ZipFile(rep['deliver']['zip'])
    r = st.import_ectd(did, [(n, z.read(n)) for n in z.namelist() if not n.endswith('/')])
    assert not [u for u in r['unplaced'] if u['href'].startswith('m3/')], r['unplaced']
    assert [h['seq'] for h in st.history(did, 'ectd32')] == ['0000']


def test_every_product_information_type_of_the_322_profile_is_taken_by_the_40_profile():
    # 28/11/2026: a real dossier's separate immediate-label text («impack», a 3.2.2 type) stopped its eCTD 4.0 sequence
    import yaml
    from dossier_engine.writers.ectd40 import Profile40
    v0 = Path(ectd40.__file__).resolve().parents[5] / 'docs/ctd/ectd/EG-PROVISIONAL-PROFILE-v0/vocab/pi-doc-type.yaml'
    t322 = {v['value'] for v in yaml.safe_load(v0.read_text(encoding='utf-8'))['values']}
    spec = Profile40().cou('1.3.1')[2]
    allowed = next(a for name, _c, _cs, a in spec if name == 'eg document type (product information)')
    assert 'impack' in t322 and t322 <= set(allowed)


def test_a_scanned_heading_whose_s_was_read_as_an_eight_is_its_heading():
    """A scanned page of a real dossier (7/12) began «3.2.8.4.5 —: Justification of Specification :»: the OCR read the S of 3.2.S
    as an 8, no heading was found, and the page went into 3.2.S.4.4 before it. A 3.2.<digit> line is read as 3.2.S when its title,
    on the line or alone on the next one, is that heading's own; a document's own numbering stays as it is. Made-up pages."""
    assert split.headings('3.2.8.4.5 —: Justification of Specification :\nThe limits are set from the batches.', '3')[0][0] == '3.2.S.4.5'
    assert split.headings('3.2.5.4.5 Justification of Specifications\nText.', '3')[0][0] == '3.2.S.4.5'
    assert split.headings('3.2.8.4.5. Justification of Specification\nText.', '3')[0][0] == '3.2.S.4.5'
    assert split.first_key('3.2.8.4.5\nJustification of Specification\nText.', '3')[0] == '3.2.S.4.5'
    assert split.headings('3.2.8.2.5 Process Validation and/or Evaluation\nText.', '3')[0][0] == '3.2.S.2.5'
    assert split.headings('3.2.8.6 Container Closure System\nText.', '3')[0][0] == '3.2.S.6'
    for own in ('3.2.5.1 Linearity\nfive levels', '3.2.8.4.5 Robustness\nText.', '3.2.8.2 Results\nText.', '3.2.8.4.4\nText.'):
        assert not any(k.startswith('3.2.S') for k, _ in split.headings(own, '3')), own
    assert split.ctd_numbers('3.2.8.4.5 Justification of Specification', '3') == {'3.2.S.4.5'}


def test_a_heading_says_its_ctd_title_or_another():
    """His dossiers of 3/12 and 13/12: the split took a document's own section numbers for CTD headings — a leaflet's «5.2
    Pharmacokinetic properties» became 5.2 Tabular listing of all clinical studies, a validation protocol's «5.3.1.» / «Method
    precision» Module 5, a test method's «2.3 Harvest the culture» the quality overall summary, a flavour's «1.1 Lemon Flavor» the
    Module 1 table of contents. A heading's words are now read against its number's CTD title. Made-up headings."""
    from dossier_engine.combined.ctdnames import title_fits
    for key, said in (('5.2', '5.2 Pharmacokinetic properties'), ('5.2', 'Pharmakokinetische Eigenschaften'), ('3.1', 'Composition'),
                      ('3.3', 'σ'), ('2.3', 'Harvest the culture and prepare a diluted suspension'),
                      ('5.3.1', 'Method precision (Repeatability):'), ('1.1', 'Lemon Flavor'), ('4.2.3', 'Change in mobile phase')):
        assert title_fits(key, said) is False, (key, said)
    for key, said in (('2.5', 'Clinical Overview'), ('5.3.1', 'Reports of Biopharmaceutic Studies'), ('3.2.P.5.1', 'Specification(s)'),
                      ('3.3', 'LITERATURE REFERENCES'), ('2.3', '2.3 QUALITY OVERALL SUMMARY (QOS)'), ('2.3.S', 'Drug substance'),
                      ('1.2', 'Application form'), ('3.2.S.4.5', 'Justification of Specification'),
                      ('2.6', 'Nonclinical Written and Tabulated Summaries')):
        assert title_fits(key, said) is True, (key, said)
    for key, said in (('5.3.1', '5.3.1.'), ('5.4.2', 'Change in flow rate'), ('1.3.1', 'Summary of Product Characteristics'),
                      ('2.5', 'نظرة عامة سريرية')):
        assert title_fits(key, said) is None, (key, said)       # a number alone, one with no title, words it cannot judge
    page = '5.3.\n5.3.1.\nMethod precision (Repeatability):\nSix made-up preparations.'
    assert split.headings_at(page, '5') == [('5.3', '5.3.', '5.3.1.'), ('5.3.1', '5.3.1.', 'Method precision (Repeatability):')]
    assert split.headings(page, '5') == [('5.3', '5.3.'), ('5.3.1', '5.3.1.')]


def test_a_file_that_numbers_its_own_sections_is_no_ctd_module_and_keeps_all_its_pages(tmp_path):
    """His dossier of 13/12 (and Dramrin's of 3/12): files with no CTD title and their own numbering — a leaflet, a validation
    protocol, a test method, a flavour's specification — were taken for Modules 5, 2 and 1: their pages went into false items and
    the pages before their first «heading» were left out of the dossier. Such a file is now one the program cannot place: kept
    whole, for him to place. A file whose headings are the CTD's own is placed as before. Made-up files."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    text = ['Made-up text written for this test only, about the made-up zentorine.'] * 5
    files = {'Leaflet.pdf': [['Zentorine 10 mg tablets', 'Summary of product characteristics'] + text,
                             ['5.1 Pharmacodynamic properties'] + text, ['5.2 Pharmacokinetic properties'] + text],
             'Validation protocol.pdf': [['Validation protocol of a made-up assay'] + text, ['5.3.', '5.3.1.',
                                         'Method precision (Repeatability):'] + text, ['5.4.2.', 'Change in flow rate:'] + text],
             'Test method.pdf': [['A made-up microbial assay'] + text, ['2.3 Harvest the culture and prepare a suspension'] + text,
                                 ['1.3.4', 'Inoculate the made-up medium.'] + text],
             'Flavour.pdf': [['Made-up flavour data sheet'] + text, ['1.1 Lemon Flavor'] + text],
             'Summaries.pdf': [['2.5 Clinical Overview'] + text, ['2.6 Nonclinical Written and Tabulated Summaries'] + text]}
    (tmp_path / 'received').mkdir()
    for name, pages in files.items():
        c = canvas.Canvas(str(tmp_path / 'received' / name), pagesize=A4)
        for lines in pages:
            combined_fixture.text_page(c, lines, header=False)
        c.save()
    w = Work(tmp_path / 'work')
    read.run(tmp_path / 'received', w)
    repeats.run(w)
    ocr.run(w)
    pl = split.Planner(w)
    kinds = {b['title']: pl.kind(b) for b in pl.blocks}
    assert kinds == {'Leaflet.pdf': '?', 'Validation protocol.pdf': '?', 'Test method.pdf': '?', 'Flavour.pdf': '?',
                     'Summaries.pdf': '2'}, kinds
    docs, removed = split.run(w)
    assert removed == []                                                       # no page left out
    unplaced = sorted(len(d['pages']) for d in docs if not d['ctd'])
    assert unplaced == [2, 3, 3, 3]                                            # each file whole, for him to place
    by = {d['ctd']: d for d in docs if d['ctd']}
    assert sorted(by) == ['2.5', '2.6']

def test_a_scanned_pages_heading_is_read_from_its_ocr_only_when_it_is_a_documents_with_its_own_title(tmp_path):
    """His vaccine dossier (7/12): the first page of 3.2.S.4.5 was a scan. The split read a page's heading from its own text only,
    and the OCR had «3.2.8.4.5 —: Justification of Specification :», so the page went into 3.2.S.4.4 before it. A scanned page's
    heading is now read from its OCR — a heading that is a document's, with that heading's own title on the page; an OCR number
    with another title, or one that is no document's, joins the run before it as before, and no page is left out. Made-up dossier."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    body = ['Made-up text of the zentorine dossier, written for this test only.'] * 4
    c = canvas.Canvas(str(tmp_path / 's.pdf'), pagesize=A4)
    combined_fixture.text_page(c, ['3.2.S.4.4 Batch Analyses'] + body)
    for _ in range(4):
        combined_fixture.picture_page(c, ['A made-up scanned page'])
    combined_fixture.text_page(c, ['3.2.S.5 Reference Standards or Materials'] + body)
    c.save()
    pdf = pikepdf.open(tmp_path / 's.pdf', allow_overwriting_input=True)
    with pdf.open_outline() as ol:
        ol.root.append(pikepdf.OutlineItem('Drug Substance (Zentorine, Example Pharma Ltd.)', 0))
    (tmp_path / 'received').mkdir()
    pdf.save(tmp_path / 'received' / 'Combined dossier.pdf')
    w = Work(tmp_path / 'work')
    read.run(tmp_path / 'received', w)
    repeats.run(w)
    ocr.run(w)
    text = w.pages_text('read/ocr.txt')
    assert len(text) == 6 and not w.pages_text('read/text.txt')[1].strip()
    text[1:5] = ['3.2.8.4.5 —: Justification of Specification :\nThe limits are set from the made-up batches.',     # the S read as an 8
                 'Table 2 Limits of the made-up batches\nAssay 95.0-105.0 %',                                      # no heading
                 '3.2.8.4.4 Results of the made-up study\nText.',                                                  # a number, another title
                 '3.2.8.4.8 Limits\nText.']                                                                        # no document's number
    (w.read / 'ocr.txt').write_text('\f'.join(text), encoding='utf-8')
    docs, removed = split.run(w)
    by = {d['ctd']: d['pages'] for d in docs}
    assert by['3.2.S.4.4'] == [1] and by['3.2.S.4.5'] == [2, 3, 4, 5] and by['3.2.S.5'] == [6]
    assert not removed
    (w.read / 'ocr.txt').write_text('\f'.join([text[0], 'Table 1\nAssay', *text[2:]]), encoding='utf-8')
    docs, _ = split.run(w)                                                    # its first page with no heading: all in 3.2.S.4.4
    assert {d['ctd']: d['pages'] for d in docs}['3.2.S.4.4'] == [1, 2, 3, 4, 5]


def test_the_introduction_of_23_is_its_own_heading_in_both_writers():
    # 28/11/2026: the desk's 3.2.2 stage files 2.3's introduction as «2.3.intro»; the 4.0 writer knew no ICH element for it
    from dossier_engine.writers import ectd32
    from dossier_engine.writers.ectd40 import Profile40
    p = Profile40()
    assert ectd40.CODES['2.3.intro'] == '2.3.I' and p.cou('2.3.I')[0] == 'ich_2.3.i'
    d = ectd32.Doc(node='2.3.I', file='x.pdf', title='Introduction')
    assert ectd32.rel_path(d, ectd32.Product(name='P', dosageform='tablet', manufacturer='M'), p.v32) == 'm2/23-qos/introduction.pdf'


def test_a_sequence_with_the_introduction_of_23_is_written_and_validated_in_40(work):
    import copy
    e = copy.deepcopy(work.load('ectd.json'))
    two = next(l for l in e['leaves'] if l['code'] == '2.2')
    e['leaves'].append(dict(two, code='2.3.intro', title='2.3 Introduction', id='leaf-23-intro'))
    r4 = ectd40.run(work, rec=e)
    assert r4['validation']['fail'] == 0, [x for x in r4['results'] if x['status'] == 'fail']
    su = (Path(r4['sequence']) / 'submissionunit.xml').read_text(encoding='utf-8')
    assert 'code="ich_2.3.i"' in su and any(p.as_posix().endswith('m2/23-qos/introduction.pdf') for p in Path(r4['sequence']).rglob('*.pdf'))
    ectd40.run(work)                                             # the work folder's own 4.0 sequence again, for what follows



def test_a_document_at_a_heading_40_takes_none_at_is_left_out_by_name_not_the_stage(work):
    # a dossier may file the nonclinical summaries at 2.6 itself, which ICH eCTD 3.2.2 allows and 4.0 does not
    import copy
    e = copy.deepcopy(work.load('ectd.json'))
    two = next(l for l in e['leaves'] if l['code'] == '2.2')
    e['leaves'].append(dict(two, code='2.6', title='2.6 Nonclinical written and tabulated summaries', id='leaf-26'))
    r4 = ectd40.run(work, rec=e)
    assert [x['node'] for x in r4['left_out']] == ['2.6'] and r4['left_out'][0]['why']['ar']
    assert r4['validation']['fail'] == 0 and r4['documents'] == len(e['leaves']) + len(e['m1']) - 1
    ectd40.run(work)                                             # the work folder's own 4.0 sequence again, for what follows


def test_a_failing_40_or_ctd_zip_is_said_and_the_stage_goes_on(work, monkeypatch, capsys):
    # a failing new output must never stop the whole eCTD stage (and its review and report)
    from dossier_engine.combined import __main__ as cli, ectd40 as m40
    def boom(*a, **k):
        raise ValueError('made-up fault')
    monkeypatch.setattr(m40, 'run', boom)
    assert cli.main(['ectd', str(work.root)]) == 0
    assert work.load('outputs-failed.json') == {'ectd40': 'ValueError: made-up fault'}
    assert not (work.root / 'ectd40.json').exists() and work.load('ctdzip.json')     # the other one is made all the same
    out = report.run(work)
    text = subprocess.run(['pdftotext', out['ectd']['pdf'], '-'], capture_output=True, text=True).stdout
    assert 'made-up fault' in text and 'ectd40_zip' not in out['deliver']
    monkeypatch.undo()
    assert cli.main(['ectd', str(work.root)]) == 0 and work.load('outputs-failed.json') == {}
    report.run(work)


def test_a_file_whose_40_path_is_too_long_gets_a_shorter_name(work):
    # a file under a long substance-manufacturer folder can make a path over 180 characters; ICH eCTD 4.0 allows 180
    # (eCTD4-067), and sets no file names (made-up names)
    import copy
    e = copy.deepcopy(work.load('ectd.json'))
    s = next(l for l in e['leaves'] if l['code'].startswith('3.2.S.4'))
    long = dict(s, code='3.2.S.4.2', title='3.2.S.4.2 Analytical procedures examplomycin bulk', id='leaf-long', href=s['href'])
    long['attrs'] = {k: dict(v, substance='examplomycin adsorbed purified bulk', manufacturer='example biologicals private company limited')
                     for k, v in (s.get('attrs') or {}).items()}
    e['leaves'].append(long)
    from dossier_engine.writers import ectd32
    from dossier_engine.writers.ectd40 import Profile40
    d = ectd32.Doc(node='3.2.S.4.2', file='x.pdf', title=long['title'], substance='examplomycin adsorbed purified bulk',
                   manufacturer='example biologicals private company limited')
    assert len(ectd32.rel_path(d, ectd32.Product(name='P', dosageform='t', manufacturer='M'), Profile40().v32)) + 39 > 180   # too long as named
    r4 = ectd40.run(work, rec=e)
    assert r4['validation']['fail'] == 0
    paths = [p.relative_to(Path(r4['sequence']).parent.parent).as_posix() for p in Path(r4['sequence']).rglob('*.pdf')]
    assert paths and max(len(p) for p in paths) <= 180 and any('example-biologicals' in p for p in paths)
    ectd40.run(work)                                             # the work folder's own 4.0 sequence again, for what follows


def test_study_reports_carry_their_study_and_type_and_what_cannot_be_known_is_said(work):
    # a 4.2.3.1 report stopped 4.0 (required «study id_study title»): the study is the report's own title
    # and its type a whole report; species and route of a toxicity study are not in 3.2.2 and are never guessed
    import copy
    e = copy.deepcopy(work.load('ectd.json'))
    two = next(l for l in e['leaves'] if l['code'] == '2.2')
    e['leaves'] += [dict(two, code='4.2.1.1', title='4.2.1.1 Primary pharmacodynamics study PD-01', id='leaf-pd', attrs={}),
                    dict(two, code='5.3.1.2', title='5.3.1.2 Bioequivalence study BE-07', id='leaf-be', attrs={}),
                    dict(two, code='4.2.3.1', title='4.2.3.1 Single-dose toxicity in rats', id='leaf-tox', attrs={})]
    r4 = ectd40.run(work, rec=e)
    assert r4['validation']['fail'] == 0, [x for x in r4['results'] if x['status'] == 'fail']
    out = {x['node']: x for x in r4['left_out']}
    assert '4.2.3.1' in out and 'species' in out['4.2.3.1']['why']['en'] and 'نوع الحيوان' in out['4.2.3.1']['why']['ar']
    su = (Path(r4['sequence']) / 'submissionunit.xml').read_text(encoding='utf-8')
    assert 'ich_4.2.1.1' in su and 'ich_5.3.1.2' in su and 'BE-07' in su and 'ich_document_type_2' in su and 'ich_document_type_1' in su
    ectd40.run(work)                                             # the work folder's own 4.0 sequence again, for what follows


def test_a_group_page_with_its_own_text_opens_the_groups_first_document(tmp_path):
    """His dossier of 30/11: the split stage stopped — a page with a Module 4 group's heading («4.2.3 Toxicology», no item of its
    own) and text enough not to be a separator reached the document naming with no item. It now opens the group's first document
    (nothing of it left out), and the next item's page goes on as before. Made-up dossier."""
    import io
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(tmp_path / 'm4.pdf'), pagesize=A4)
    combined_fixture.text_page(c, ['MODULE 4', 'NONCLINICAL STUDY REPORTS'], header=False)
    combined_fixture.text_page(c, ['4.2.1 Pharmacology', 'Primary pharmacodynamics of zentorine in two made-up models.'])
    combined_fixture.text_page(c, ['4.2.3 Toxicology'] + ['No new toxicology studies were carried out for this made-up', 'product: the known substance is described in the literature.'] * 6)
    combined_fixture.text_page(c, ['4.2.3.2 Repeat-dose toxicity', 'A made-up 28-day study in rats.'])
    c.save()
    pdf = pikepdf.open(tmp_path / 'm4.pdf', allow_overwriting_input=True)
    with pdf.open_outline() as ol:
        ol.root.append(pikepdf.OutlineItem('MODULE IV', 0))
    (tmp_path / 'received').mkdir()
    pdf.save(tmp_path / 'received' / 'Combined dossier.pdf')
    w = Work(tmp_path / 'work')
    read.run(tmp_path / 'received', w)
    repeats.run(w)
    ocr.run(w)
    docs, removed = split.run(w)
    by = {d['ctd']: d for d in docs}
    assert by['4.2.1']['pages'] == [2]
    assert by['4.2.3.1']['pages'] == [3] and '4.2.3' in by['4.2.3.1']['note']       # the group's own page, in its first document
    assert by['4.2.3.2']['pages'] == [4]
    assert 3 not in {r['page'] for r in removed}


def test_a_modules_table_of_contents_met_twice_is_one_document_and_nothing_is_written_over(tmp_path):
    """His dossier of 7/12: a table of contents of a module in the combined file and again in a table-of-contents
    template he sent beside it made two documents under one path, and the assembly wrote one over the other — the folder lost
    pages (the page check said so). Now the split makes them one document, and a plan made before that (two documents under one
    path) is joined by the assembly before anything is written. Made-up dossier."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(tmp_path / 'm5.pdf'), pagesize=A4)
    combined_fixture.text_page(c, ['5.1 Table of Contents of Module 5', '5.2 Tabular listing of all clinical studies ........ 2',
                                   '5.3 Clinical study reports ........ 3', '5.3.1 Reports of biopharmaceutic studies ........ 3',
                                   '5.4 Literature references ........ 4'])
    combined_fixture.text_page(c, ['5.2 Tabular listing of all clinical studies',
                                   'One made-up bioequivalence study of zentorine 10 mg tablets in 24 healthy volunteers.'])
    combined_fixture.text_page(c, ['Table of Contents - Module 5 (template)', '5.1 Table of contents of Module 5',
                                   '5.2 Tabular listing of all clinical studies', '5.3 Clinical study reports',
                                   '5.3.1 Reports of biopharmaceutic studies', '5.4 Literature references'])
    c.save()
    pdf = pikepdf.open(tmp_path / 'm5.pdf', allow_overwriting_input=True)
    with pdf.open_outline() as ol:
        ol.root.append(pikepdf.OutlineItem('MODULE V', 0))
        ol.root.append(pikepdf.OutlineItem('MODULE V', 2))
    (tmp_path / 'received').mkdir()
    pdf.save(tmp_path / 'received' / 'Combined dossier.pdf')
    w = Work(tmp_path / 'work')
    read.run(tmp_path / 'received', w)
    repeats.run(w)
    ocr.run(w)
    docs, _ = split.run(w)
    paths = [d['path'] for d in docs]
    assert len(paths) == len(set(paths))                                   # one document a path
    toc = [d for d in docs if d['ctd'] == '5.1']
    assert len(toc) == 1 and toc[0]['pages'] == [1, 3]
    # a plan made before the split kept one document a path: the same table of contents as two documents under one path
    plan = w.load('plan.json')
    one = next(d for d in plan['docs'] if d['ctd'] == '5.1')
    plan['docs'] = [d for d in plan['docs'] if d is not one] + [dict(one, pages=[1]), dict(one, pages=[3])]
    w.save('plan.json', plan)
    res = assemble.run(w)
    assert res['joined'] == [one['path']] and res['wrong'] == []
    with pikepdf.open(Path(res['folder']) / one['path']) as f:
        assert len(f.pages) == 2                                           # both pages, nothing written over
    after = w.load('plan.json')['docs']
    assert [d['pages'] for d in after if d['path'] == one['path']] == [[1, 3]]
    assert res['docs'] == len(after) == len(docs)


def test_a_picture_written_again_without_loss_is_the_same_picture():
    """His dossier of 7/12: 35 pages were said to differ from their source after the assembly while they looked the
    same — the OCR had written some small pictures again, compressed anew or compressed where they were not, without loss. The
    check now compares such pictures once their compression is undone; a changed picture, or a JPEG coded again, still differs."""
    import io
    import zlib
    from PIL import Image as PILImage
    pixels = bytes([10, 20, 30, 40, 50, 60])                               # two pixels, RGB

    held = []                                                              # each page's PDF stays open while it is compared

    def page(data, filt=None):
        pdf = pikepdf.new()
        held.append(pdf)
        pdf.add_blank_page(page_size=(100, 100))
        im = pikepdf.Stream(pdf, data)
        im.Type, im.Subtype, im.Width, im.Height = pikepdf.Name.XObject, pikepdf.Name.Image, 2, 1
        im.ColorSpace, im.BitsPerComponent = pikepdf.Name.DeviceRGB, 8
        if filt is not None:
            im.Filter = filt
        pdf.pages[0].Resources = pikepdf.Dictionary(XObject=pikepdf.Dictionary(Im0=im))
        return pdf.pages[0]
    flate_ = pikepdf.Name.FlateDecode
    raw = page(pixels)
    flate = page(zlib.compress(pixels, 9), flate_)
    flate1 = page(zlib.compress(pixels, 1), flate_)
    changed = page(zlib.compress(bytes([10, 20, 30, 40, 50, 61])), flate_)
    assert assemble.images(raw) != assemble.images(flate)                  # the bytes as stored differ …
    assert assemble.same_pictures(raw, flate) and assemble.same_pictures(flate, flate1)   # … the picture is the same
    assert not assemble.same_pictures(raw, changed)                        # a pixel changed: it differs

    def jpeg(q):
        buf = io.BytesIO()
        PILImage.new('RGB', (2, 1), (10, 20, 30)).save(buf, 'JPEG', quality=q)
        return buf.getvalue()
    j1, j2, j1b = (page(jpeg(q), pikepdf.Name.DCTDecode) for q in (95, 40, 95))
    assert assemble.same_pictures(j1, j1b) and not assemble.same_pictures(j1, j2)   # a JPEG coded again is never «the same»


def test_his_edits_in_the_review_reach_the_sequence_ctd_zip_and_ebox(work):
    """His own edits in the review (page_edits.json, «مراجعة الملف واستكماله»): a document's page taken out and another turned, a
    document taken out of its item, and pages moved beside another item's own — in the sequence (valid as before), in ctd.zip,
    and in eBOX's copy; the others as they were. Last in this file: it leaves the work folder as it found it."""
    import hashlib
    import io
    import zipfile
    sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()       # noqa: E731
    e0, cz0 = work.load('ectd.json'), work.load('ctdzip.json')
    two = next(l for l in e0['leaves'] if l['doc'] and len(l['pages'] or []) >= 2)
    out_ = next(l for l in e0['leaves'] if l['doc'] and l['doc'] != two['doc'] and l['code'].startswith('3.2.P'))
    with pikepdf.open(two['source']) as pdf:
        n = len(pdf.pages)
    with pikepdf.open(out_['source']) as pdf:
        n_out = len(pdf.pages)
    pe = {'specs': {two['doc']: {'sha': sha(two['source']), 'n': n, 'keep': list(range(n - 1)), 'rot': {'0': 90}},
                    out_['doc']: {'sha': sha(out_['source']), 'n': n_out, 'keep': [], 'rot': {}}},
          'extra': [{'id': 'e1', 'item': 'P-01', 'node': '3.2.P.1', 'title': 'Pages moved by the owner', 'from': two['doc'],   # his last page
                     'sha': sha(two['source']), 'n': n, 'keep': [n - 1], 'rot': {}, 'why': 'moved'}],                  # of it, moved
          'from': ['e1']}
    def look(p):            # a PDF as a deterministic save writes it: the same document whenever it was written (a save's /ID holds the time)
        buf = io.BytesIO()
        with pikepdf.open(p) as pdf:
            if '/ID' in pdf.trailer:
                del pdf.trailer['/ID']
            pdf.save(buf, deterministic_id=True)
        return hashlib.md5(buf.getvalue()).hexdigest()
    others = lambda r: {l['href']: look(Path(r['sequence']) / l['href']) for l in r['leaves']               # noqa: E731
                        if l['doc'] and l['doc'] not in (two['doc'], out_['doc'])}
    before = others(e0)
    try:
        work.save('page_edits.json', pe)
        e = ectd.run(work)
        assert e['validation']['pf_fail'] == 0
        assert e['page_edits'][two['doc']]['state'] == 'applied' and e['page_edits'][out_['doc']]['removed'] is True
        assert e['extra_out'] == [] and e['left_out'][out_['doc']] == ectd.REMOVED
        seq = Path(e['sequence'])
        now = next(l for l in e['leaves'] if l['doc'] == two['doc'])
        with pikepdf.open(seq / now['href']) as pdf:
            assert len(pdf.pages) == n - 1 and int(pdf.pages[0].obj.get('/Rotate', 0)) == 90
        assert not any(l['doc'] == out_['doc'] for l in e['leaves'])
        mine = [l for l in e['leaves'] if l['key'] == 'edits/e1.pdf']
        assert len(mine) == 1 and mine[0]['code'] == '3.2.P.1' and mine[0]['note'] == ectd.EXTRA_NOTE['moved']
        with pikepdf.open(seq / mine[0]['href']) as pdf:
            assert len(pdf.pages) == 1
        # each file of the sequence known by its key and its pages (what the driver reads a page he chose against), and his edits
        # as they were read
        written = {l['href'] for l in e['leaves']} | {'m1/eg/' + x[2] for x in e['m1']}
        assert set(e['docs']) == written and e['page_edits_in'] == pe
        assert e['docs'][now['href']] == {'key': two['doc'], 'src': Path(two['source']).resolve().relative_to(work.root.resolve()).as_posix()
                                          if Path(two['source']).resolve().is_relative_to(work.root.resolve()) else str(two['source']), 'n': n}
        assert e['docs'][mine[0]['href']]['key'] == 'edits/e1.pdf' and e['docs'][mine[0]['href']]['n'] == 1
        assert others(e) == before                                         # the others as they were
        cz = ctdzip.run(work)
        pdfs = [x for x in zipfile.ZipFile(cz['zip']).namelist() if x.endswith('.pdf')]
        assert cz['documents'] == cz0['documents'] and len(pdfs) == cz['documents'] and cz['unplaced'] == []   # one out, one in
        assert set(cz['from']) == set(pdfs) and set(cz['from'].values()) <= set(e['docs'])     # each, the sequence's file it copies
        with zipfile.ZipFile(cz['zip']) as z:
            name = next(k for k, v in cz['from'].items() if v == now['href'])
            assert hashlib.md5(z.read(name)).hexdigest() == now['md5']                      # byte for byte
        docs = ebox.documents(work)
        assert not any(d['path'] == out_['doc'] for d in docs)
        d2 = next(d for d in docs if d['path'] == two['doc'])
        assert d2['meta']['edited'] and d2['meta']['pages'] == two['pages'][:-1] and Path(d2['file']) == seq / now['href']
        x = next(d for d in docs if d['meta'].get('moved'))
        assert x['slot'] == 'P-01' and x['node'] == '3.2.P.1' and Path(x['file']) == work.root / 'edits' / 'e1.pdf'
    finally:
        (work.root / 'page_edits.json').unlink(missing_ok=True)
        (work.root / 'edits' / 'e1.pdf').unlink(missing_ok=True)
        ectd.run(work)
        ctdzip.run(work)
