"""The company's letterhead on the documents the steps' build tool writes (his question of 16/12: «فين الختم و الامضاء و
الليتر هيد؟» — the page took the letterhead in the company sheet, and no document carried it): the picture of the blank sheet
under every page, behind the text, the margins clear of its logo band and its footer band, a light pattern over the sheet kept
as paper; put once; a PDF letterhead gives its first page; a draft's «print on company letterhead» line then asks only for the
signature and the stamp; an English document is signed with the signatory's English name and title. And in the review, a draft
that lacks data is said as such, not as waiting for his signature. Made-up company, made-up pictures."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
APP = HERE.parent
sys.path.insert(0, str(APP / 'engine'))
sys.path.insert(0, str(APP / 'steps'))
sys.path.insert(0, str(APP / 'desk'))

from docx import Document  # noqa: E402
from docx.oxml.ns import qn  # noqa: E402
from docx.shared import Cm  # noqa: E402

from dossier_engine.combined import build as B  # noqa: E402
from dossier_engine.combined.common import Work  # noqa: E402
from dossier_engine.generate import docx_kit as K  # noqa: E402


def sheet(path, size=(1240, 1754), logo=True, footer=True, pattern=True):
    """A made-up blank sheet at 150 dpi: a light pattern over the page, a dark logo at the top right, a dark band at the foot."""
    from PIL import Image, ImageDraw
    w, h = size
    im = Image.new('RGB', size, (242, 246, 250))
    dr = ImageDraw.Draw(im)
    if pattern:
        for x in range(0, w, 60):
            dr.line([(x, 0), (x + 300, h)], fill=(214, 228, 240), width=6)        # light: paper, not a band
    if logo:
        dr.rectangle([w - 380, 70, w - 90, 190], fill=(40, 50, 120))              # rows 70–190 of 1754: 1.19–3.23 cm
        dr.text((w - 360, 200), 'EXAMPLE PHARMA (made up)', fill=(40, 50, 120))
    if footer:
        dr.rectangle([0, h - 230, w, h - 20], fill=(20, 60, 140))                 # the last 230 rows: 3.9 cm
    im.save(path)
    return path


def anchors(part):
    return [a for a in part._element.iter(qn('wp:anchor'))
            if any(e.get('name') == K.LETTERHEAD for e in a.iter(qn('wp:docPr')))]


def test_the_sheet_goes_under_the_page_once_and_the_text_keeps_off_its_bands(tmp_path):
    lh = sheet(tmp_path / 'sheet.png')
    top, bottom = K.letterhead_bands(lh)
    assert 0.10 < top < 0.14 and 0.12 < bottom < 0.15                  # the logo (and its line) and the footer band, not the pattern
    d = K.new_doc(draft=True)
    K.para(d, 'Declaration (made up).')
    assert K.put_letterhead(d, lh) is True
    s = d.sections[0]
    a = anchors(s.header)
    assert len(a) == 1 and a[0].get('behindDoc') == '1'
    assert a[0].find(qn('wp:positionH')).get('relativeFrom') == 'page' and a[0].find(qn('wp:positionV')).get('relativeFrom') == 'page'
    ext = a[0].find(qn('wp:extent'))
    assert int(ext.get('cx')) >= int(s.page_width) and int(ext.get('cy')) >= int(s.page_height)   # the whole sheet, the page covered
    assert s.top_margin.cm > top * 29.7 and s.bottom_margin.cm > bottom * 29.7                     # the text clear of both bands
    assert s.top_margin.cm < 29.7 * 0.31 and s.bottom_margin.cm < 29.7 * 0.31
    assert any(K.DRAFT in p.text for p in s.header.paragraphs)                                    # a draft stays a draft
    assert K.put_letterhead(d, lh) is False and len(anchors(s.header)) == 1                      # once


def test_a_strip_is_the_head_of_the_page_and_a_plain_pattern_takes_no_margin(tmp_path):
    d = K.new_doc(draft=False)
    assert K.put_letterhead(d, sheet(tmp_path / 'strip.png', (1240, 260), footer=False, pattern=False))
    s = d.sections[0]
    ext = anchors(s.header)[0].find(qn('wp:extent'))
    assert abs(int(ext.get('cx')) - int(s.page_width)) < 2 and int(ext.get('cy')) < int(s.page_height) / 3
    assert round(s.bottom_margin.cm, 2) == 1.8                                                   # no band at the foot
    plain = K.new_doc(draft=False)
    assert K.put_letterhead(plain, sheet(tmp_path / 'plain.png', logo=False, footer=False))
    assert round(plain.sections[0].top_margin.cm, 2) == 2.0 and round(plain.sections[0].bottom_margin.cm, 2) == 1.8


def seal_files(tmp_path):
    from PIL import Image, ImageDraw
    stamp, sig = tmp_path / 'stamp.png', tmp_path / 'signature.png'
    im = Image.new('RGB', (160, 160), 'white')
    ImageDraw.Draw(im).ellipse([8, 8, 152, 152], outline='darkblue', width=5)
    im.save(stamp)
    im = Image.new('RGB', (200, 70), 'white')
    ImageDraw.Draw(im).line([(5, 60), (60, 10), (120, 55), (195, 12)], fill='black', width=3)
    im.save(sig)
    return stamp, sig


def drafted(path, ar=False):
    d = K.new_doc(draft=True)
    for n in range(70):                                                     # long enough for a second page
        K.para(d, f'Line {n + 1} of a made-up declaration of Example Pharma.')
    K.para(d, 'Signature block')
    K.para(d, 'يُطبع على ورق الشركة، يُوقَّع من المفوَّض، يُختم ويُؤرَّخ، ثم يُمسح ويُرفع بدل هذه المسودة.' if ar else
           'Print on company letterhead, sign by the authorised person, stamp and date, then scan and upload in place of this draft.',
           ar=ar, size=9)
    d.save(str(path))
    return path


def test_the_build_tool_keeps_the_letterhead_and_a_draft_asks_only_for_its_signature(tmp_path):
    w = Work(tmp_path / 'work')
    bad = tmp_path / 'notes.txt'
    bad.write_text('not a sheet', encoding='utf-8')
    with pytest.raises(B.Refused):
        B.cmd_letterhead(w, bad)
    assert B.letterhead_of(w) is None
    lh = sheet(tmp_path / 'sheet.jpg')
    assert 'letterhead' in B.cmd_letterhead(w, lh)
    kept = json.loads((w.root / B.LETTERHEAD).read_text(encoding='utf-8'))
    import hashlib
    assert kept['sha256'] == hashlib.sha256(lh.read_bytes()).hexdigest() and Path(B.letterhead_of(w)).is_file()
    for ar, left in ((False, 'Sign by the authorised person, stamp and date'), (True, 'يُوقَّع من المفوَّض، يُختم ويُؤرَّخ')):
        doc = drafted(tmp_path / f'draft-{int(ar)}.docx', ar)
        assert B.apply_letterhead(doc, B.letterhead_of(w)) is True and B.apply_letterhead(doc, B.letterhead_of(w)) is False
        text = [p.text for p in Document(str(doc)).paragraphs]
        assert any(t.startswith(left) for t in text) and not any('ورق الشركة' in t or 'company letterhead' in t for t in text)


@pytest.mark.skipif(not (K.find_soffice() and shutil.which('pdfimages')), reason='LibreOffice and poppler make and read the PDF')
def test_the_signed_pdf_has_the_sheet_on_every_page_and_the_english_signatory(tmp_path):
    w = Work(tmp_path / 'work')
    stamp, sig = seal_files(tmp_path)
    B.cmd_seal(w, stamp, sig, 'أحمد مثال', 'العضو المنتدب', 'موافقة في ورقة بيانات الشركة بتاريخ 2026-12-01', 'Ahmed Example', 'Managing Director')
    B.cmd_letterhead(w, sheet(tmp_path / 'sheet.png'))
    seal = B.seal_of(w)
    assert seal['name_en'] == 'Ahmed Example' and seal['title_en'] == 'Managing Director'
    doc = drafted(tmp_path / 'declaration.docx')
    B.apply_letterhead(doc, B.letterhead_of(w))
    B.apply_seal(doc, seal, company='Example Pharma', lang='en')
    d = Document(str(doc))
    text = '\n'.join(p.text for p in d.paragraphs)
    assert 'Signed for Example Pharma by Ahmed Example, Managing Director' in text and 'أحمد مثال' not in text
    assert not any(t in text for t in ('Sign by the authorised person', 'company letterhead'))   # signed: nothing left to ask
    assert not any(K.DRAFT in p.text for p in d.sections[0].header.paragraphs) and len(anchors(d.sections[0].header)) == 1
    pdf = K.to_pdf(doc)
    pages = int(next(x for x in subprocess.run(['pdfinfo', str(pdf)], capture_output=True, text=True).stdout.splitlines()
                     if x.startswith('Pages:')).split()[1])
    rows = subprocess.run(['pdfimages', '-list', str(pdf)], capture_output=True, text=True).stdout.splitlines()[2:]
    big = {int(r.split()[0]) for r in rows if int(r.split()[3]) >= 1000}            # the sheet (1240 px wide), on each page
    assert pages >= 2 and big == set(range(1, pages + 1)), (pages, rows)
    ar = drafted(tmp_path / 'ar.docx', ar=True)                                       # an Arabic document: his Arabic name
    B.apply_seal(ar, seal, company='Example Pharma', lang='ar')
    assert 'أحمد مثال, العضو المنتدب' in '\n'.join(p.text for p in Document(str(ar)).paragraphs)


def test_the_driver_brings_the_letterhead_without_a_consent_and_the_english_signatory():
    import driver as DRV
    company = {'letterhead': {'id': 'c' * 32, 'name': 'sheet.jpg'}, 'stamp': {'id': 'a' * 32}, 'signature': {'id': 'b' * 32},
               'consent': {'given': False}, 'signer': {'name_ar': 'أحمد مثال', 'name_en': 'Ahmed Example', 'title_ar': 'العضو المنتدب',
                                                       'title_en': 'Managing Director'}}
    assert DRV.letterhead_of({'company': company}) == 'c' * 32 and DRV.seal_of({'company': company}) is None
    assert DRV.letterhead_of({'company': {'letterhead': {'id': '../x'}}}) is None and DRV.letterhead_of({}) is None
    seal = DRV.seal_of({'company': {**company, 'consent': {'given': True, 'at': '2026-12-01T10:00:00Z'}}})
    assert seal['name'] == 'أحمد مثال' and seal['name_en'] == 'Ahmed Example'
    assert DRV.seal_args(seal)[-3:] == ['--en', 'Ahmed Example', 'Managing Director']
    assert '--en' not in DRV.seal_args({**seal, 'name_en': None})


def test_a_draft_that_lacks_data_is_said_so_in_the_review_not_as_waiting_for_his_signature():
    import driver as DRV
    todo = {'notes': 0, 'write': 0, 'sign': set(), 'data': set(), 'later': 0, 'choose': 0, 'by': {}}
    r = {'slot': 'M1-25', 'issues': [{'kind': 'to_sign', 'severity': 'major', 'gaps': 2, 'doc': 'a.pdf', 'text': 'x'},
                                     {'kind': 'to_sign', 'severity': 'major', 'doc': 'b.pdf', 'text': 'y'}]}
    DRV.todo_add(todo, r, {'st': 'present'})
    assert todo['data'] == {'a.pdf'} and todo['sign'] == {'b.pdf'}


def test_the_desk_list_says_a_draft_that_lacks_data_needs_its_data_first(tmp_path):
    import worker as W
    (tmp_path / 'review.json').write_text(json.dumps({'points': {'required': 2}, 'parties': [
        {'key': 'company', 'kind': 'company', 'name': 'شركتك', 'items': []}]}), encoding='utf-8')
    (tmp_path / 'build.json').write_text(json.dumps({'items': [
        {'item': 'M1-25', 'req': 'Letter', 'state': 'built', 'sign': True, 'gaps': [{'en': 'x', 'ar': 'س'}, {'en': 'y', 'ar': 'ص'}]},
        {'item': 'M1-32', 'req': 'Declaration', 'state': 'built', 'sign': True, 'gaps': []}]}), encoding='utf-8')
    items = {i['id']: i for i in W.todo_of(tmp_path, {})['parties'][0]['items']}
    assert items['M1-25']['gaps'] == 2 and items['M1-25']['note'].startswith('كتبه البرنامج وتنقصه بيانات مذكورة في آخره')
    assert 'gaps' not in items['M1-32'] and items['M1-32']['note'] == 'كتبه البرنامج: اطبعه ووقّعه واختمه، ثم ارفع نسخته الموقّعة.'
