"""A character XML cannot hold, in a document's text, never stops a report (his run of 29/11: two documents converted from Word
carried \\x02, a Word footnote mark; python-docx refused it and the assessor's review and the request letters were not made).
dossier_engine/xmltext.py removes such characters where a document's text is read for the review and where text is written into
a Word file or an eCTD title. Made-up documents."""
import io
import json

from docx import Document
from fastapi.testclient import TestClient
from fixtures_pdf import make_pdf_lines

from dossier_engine import pdfcraft
from dossier_engine.app.api import create_app
from dossier_engine.xmltext import xml_safe

PROFILE = dict(dossier_kind='generic', origin='local', licence='own', activity='new', pharmacopoeial=True, dosage_specifics=['coated'],
               apis=[dict(name='Paracetamol', manufacturer='Example API Co.', option='CEP')])
PRODUCT = dict(name='Examplol 500 mg', dosageform='film-coated tablet', manufacturer='Example Pharma', indication='pain-and-fever')
ENV = dict(tracking='P-MAA-0001', applicant='Example Pharma S.A.E.', invented_name='Examplol 500 mg film-coated tablets', inn=['paracetamol'],
           description='Initial MAA', portal_id='EXAMPLE-0001')


def test_only_what_xml_cannot_hold_is_removed():
    assert xml_safe('Appeal\x02 letter\x00\x0b\x0c\x1f￾￿\ud800') == 'Appeal letter'
    kept = 'سطر\tمع\nفاصل\r — 500 mg ≤ 0.2% 😀 «»'
    assert xml_safe(kept) == kept and xml_safe(None) is None and xml_safe(3) == 3


def test_the_word_writers_take_such_a_character(tmp_path):
    from dossier_engine.combined.report import Doc
    from dossier_engine.generate.docx_kit import new_doc, para, table
    d = new_doc()
    para(d, 'Undertaking\x02 of the company')
    table(d, ['Item', 'Text'], [['1.1.2', 'Power of attorney\x02']])
    d.save(tmp_path / 'kit.docx')
    text = '\n'.join(p.text for p in Document(tmp_path / 'kit.docx').paragraphs)
    assert 'Undertaking of the company' in text and '\x02' not in text
    doc = Doc('تقرير')
    doc.h1('عنوان\x02')
    doc.p('نص من مستند\x02 محوّل من Word')
    doc.table(['البند', 'النص'], [['1.1.2', 'توكيل\x02']])
    doc.docx(tmp_path / 'report.docx')
    assert '\x02' not in '\n'.join(p.text for p in Document(tmp_path / 'report.docx').paragraphs)


def test_the_assessors_report_of_a_document_with_a_word_footnote_mark(tmp_path, monkeypatch):
    """The review reads the document's text with pypdf (the work machine without PdfCraft), which keeps \\x02; the assessment
    report quotes it as evidence. Before: 500 (ValueError from lxml). Now: the report is made, without the character."""
    monkeypatch.setattr(pdfcraft, 'page_texts', lambda data, max_pages=None, password=None: None)
    c = TestClient(create_app(tmp_path / 'ws'))
    did = c.post('/api/dossiers', json=dict(name='Examplol 500 mg FCT', profile=PROFILE, product=PRODUCT, envelope=ENV)).json()['id']
    pdf = make_pdf_lines(tmp_path / 'cover.pdf', ['Cover letter', 'We confirm\x02 that the submitted data are true, complete and correct.'],
                         'Cover letter')
    from pypdf import PdfReader
    assert '\x02' in PdfReader(io.BytesIO(pdf.read_bytes())).pages[0].extract_text()          # the case is real: pypdf keeps it
    r = c.post(f'/api/dossiers/{did}/slots/M1-43/documents', files={'file': ('cover.pdf', io.BytesIO(pdf.read_bytes()), 'application/pdf')},
               data={'meta': json.dumps({})})
    assert r.status_code == 201, r.text
    r = c.post(f'/api/dossiers/{did}/review', json={})
    assert r.status_code == 201, r.text
    run, fs = r.json()['run'], r.json()['findings']
    cover = next(f for f in fs if f['question_id'] == 'SC-COVER-01')
    assert cover['verdict'] == 'adequate' and '\x02' not in json.dumps(cover['payload'])
    for dept in run['dept_verdicts']:
        assert c.post(f"/api/dossiers/{did}/review/{run['id']}/reports/{dept}").status_code == 201, dept
        got = c.get(f"/api/dossiers/{did}/review/{run['id']}/reports/{dept}/file?fmt=docx")
        assert got.status_code == 200
        body = Document(io.BytesIO(got.content))
        cells = [cell.text for t in body.tables for row in t.rows for cell in row.cells]
        assert not any('\x02' in x for x in cells + [p.text for p in body.paragraphs])
