"""Company-level 33-month-track documents (TCDC decision 17/09/2026): the Corrective Action Plan and the aggregated
cancellation letter. Only what the decision states is asserted; the panel's richer «Annex 1»/fee/signature template is
emitted under the «source pending» banner, not as an EDA requirement (research register scratchpad refs/eda_decisions.md).
No guessing (MissingData), deterministic milestone dates, Arabic + English, DRAFT header, standalone dispatch + CLI."""
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest
from docx import Document

from dossier_engine import generate
from dossier_engine.generate import letters
from dossier_engine.generate.docx_kit import MissingData, to_pdf

SOFFICE = shutil.which('soffice')

CAP = dict(company='شركة إكزامبل فارما', signatory='أحمد مثال', signatory_title='العضو المنتدب',
           continue_products=[dict(name='Examplol 500 mg', strength='500 mg', application_number='REG-2021-111',
                                   milestones=[dict(month=6, actions='تصنيع تشغيلتين إضافيتين وبدء الثبات'),
                                               dict(month=12, actions='استكمال الثبات المعجَّل ودراسة التكافؤ'),
                                               dict(month=33, actions='تقديم الملف الكامل بصيغة CTD')])],
           cancel_products=[dict(name='Oldril 250 mg', strength='250 mg', application_number='REG-2019-222')])
CANCEL = dict(company='شركة إكزامبل فارما', signatory='أحمد مثال', signatory_title='العضو المنتدب',
              products=[dict(name='Oldril 250 mg', strength='250 mg', application_number='REG-2019-222'),
                        dict(name='Oldril 500 mg', strength='500 mg')])


def body(docx):
    d = Document(docx)
    return '\n'.join(p.text for p in d.paragraphs) + '\n' + '\n'.join(
        c.text for t in d.tables for r in t.rows for c in r.cells)


def header(docx):
    return '\n'.join(p.text for p in Document(docx).sections[0].header.paragraphs)


# ---------------------------------------------------------------- the verified schedule
def test_cap_schedule_is_the_verified_dates():
    assert letters.cap_schedule() == [(6, date(2027, 3, 17)), (12, date(2027, 9, 17)), (18, date(2028, 3, 17)),
                                       (24, date(2028, 9, 17)), (30, date(2029, 3, 17)), (33, date(2029, 6, 17))]


# ---------------------------------------------------------------- CAP
def test_cap_needs_company_and_at_least_one_list(tmp_path):
    with pytest.raises(MissingData) as e:
        letters.corrective_action_plan({'continue_products': [dict(name='X')]}, tmp_path / 'a.docx')
    assert {'company', 'signatory', 'signatory_title'} <= set(e.value.fields)
    with pytest.raises(MissingData) as e2:                                   # a CAP with neither list is meaningless
        letters.corrective_action_plan({**CAP, 'continue_products': [], 'cancel_products': []}, tmp_path / 'a.docx')
    assert set(e2.value.fields) == {'continue_products', 'cancel_products'}


def test_cap_verified_content_and_dates(tmp_path):
    t = body(letters.corrective_action_plan(CAP, tmp_path / 'cap.docx'))
    # commencement, CAP deadline (3 months → 17/12/2026) and 33-month completion (17/06/2029)
    assert '17/09/2026' in t and '17/12/2026' in t and '17/06/2029' in t
    for dt in ('17/03/2027', '17/09/2027', '17/03/2028', '17/09/2028', '17/03/2029'):   # the six-monthly milestones
        assert dt in t
    assert 'Examplol 500 mg' in t and 'تصنيع تشغيلتين إضافيتين' in t         # a continuing product with its steps
    assert 'Oldril 250 mg' in t                                              # a product to cancel
    assert 'صندوق المثائل' in t and '450 لسنة 2023' in t                     # Box position retained + Decree 450/2023
    assert 'كل ستة أشهر' in t                                               # 6-monthly progress reports
    assert 'أكثر من محطتين' in t                                            # cancellation when > 2 milestones missed
    assert 'GL.CAPP.027' in t and 'NP.CAPP.065' in t                        # the verified EDREX citations


def test_cap_panel_extras_are_flagged_not_asserted(tmp_path):
    t = body(letters.corrective_action_plan(CAP, tmp_path / 'cap.docx'))
    assert letters.PENDING_AR in t                                          # the «source pending» banner is present
    # the panel-only items appear only AFTER the banner, never before it (not asserted as EDA requirements)
    cut = t.index(letters.PENDING_AR)
    for claim in ('الملحق الأول', 'Box ID', 'موافقة التيقّظ', 'آخر شهرين'):
        assert claim in t and t.index(claim) > cut


def test_cap_header_carries_draft(tmp_path):
    assert 'DRAFT' in header(letters.corrective_action_plan(CAP, tmp_path / 'cap.docx'))


def test_cap_english(tmp_path):
    t = body(letters.corrective_action_plan({**CAP, 'lang': 'en'}, tmp_path / 'cap_en.docx'))
    assert 'Technical Committee for Drug Control' in t and 'Equivalence Product Box' in t
    assert '450/2023' in t and '17/06/2029' in t and 'missing more than two milestones' in t
    assert letters.PENDING_EN in t and t.index('Annex 1') > t.index(letters.PENDING_EN)


# ---------------------------------------------------------------- cancellation letter
def test_cancellation_needs_products(tmp_path):
    with pytest.raises(MissingData) as e:
        letters.cancellation_letter({'company': 'C', 'signatory': 'S', 'signatory_title': 'T', 'products': []}, tmp_path / 'c.docx')
    assert e.value.fields == ['products']


def test_cancellation_verified_content(tmp_path):
    t = body(letters.cancellation_letter(CANCEL, tmp_path / 'c.docx'))
    assert '17/09/2026' in t and 'Oldril 250 mg' in t and 'Oldril 500 mg' in t
    assert 'صندوق المثائل' in t and '450 لسنة 2023' in t
    # the fee, the bank verification and the mandatory wording are flagged, not asserted
    assert letters.PENDING_AR in t
    cut = t.index(letters.PENDING_AR)
    for claim in ('1000 جنيه', 'اعتماد التوقيع من البنك', '17 سبتمبر 2026'):
        assert claim in t and t.index(claim) > cut
    assert 'DRAFT' in header(letters.cancellation_letter(CANCEL, tmp_path / 'c.docx'))


# ---------------------------------------------------------------- standalone dispatch + CLI (dossier-independent)
def test_company_document_dispatch(tmp_path):
    p = generate.company_document('cap', CAP, tmp_path / 'x.docx')
    assert p.exists() and p.suffix == '.docx'
    assert generate.company_document('cancellation', CANCEL, tmp_path / 'y.docx').exists()
    with pytest.raises(ValueError):
        generate.company_document('bogus', {}, tmp_path / 'z.docx')


def test_cli_writes_docx_and_reports_missing(tmp_path):
    import json
    import os
    import dossier_engine
    env = {**os.environ, 'PYTHONPATH': str(Path(dossier_engine.__file__).resolve().parents[1])}
    data = tmp_path / 'cap.json'
    data.write_text(json.dumps(CAP, ensure_ascii=False), encoding='utf-8')
    out = tmp_path / 'cap.docx'
    r = subprocess.run([sys.executable, '-m', 'dossier_engine.generate', 'cap', str(data), str(out)],
                       capture_output=True, text=True, env=env)
    assert r.returncode == 0 and out.exists(), r.stderr
    bad = tmp_path / 'bad.json'
    bad.write_text('{"company": "C"}', encoding='utf-8')
    r2 = subprocess.run([sys.executable, '-m', 'dossier_engine.generate', 'cap', str(bad), str(tmp_path / 'o.docx')],
                        capture_output=True, text=True, env=env)
    assert r2.returncode == 3 and 'missing data' in r2.stderr


@pytest.mark.skipif(not SOFFICE, reason='LibreOffice not installed')
def test_pdf_arabic_and_draft(tmp_path):
    pdf = to_pdf(letters.corrective_action_plan(CAP, tmp_path / 'cap.docx'))
    txt = subprocess.run(['pdftotext', '-raw', str(pdf), '-'], capture_output=True, text=True).stdout
    assert 'الخطة' in txt and 'DRAFT' in txt
