"""The rule «no GMP certificate, no CPP» of the findings (dossier_engine.combined.checks, stage 6) on made-up pages (rule 7:
«Example Biologicals Ltd.», the «Ruritania Medicines Agency»). His vaccine (8/12): the dossier's only GMP certificate is a scanned
page, the third of its document in 1.3.5, read badly by the OCR and expired years ago; the rule looked only at the first two pages
of each document for the words «GMP certificate», so it said the dossier has none — a note that is not true. A page that
certifies, names good manufacturing practice and an authority or its inspection is a GMP certificate wherever it sits, unless it
is another certificate (an analysis, a batch release, the CPP); one with no year in the last three is old, and the note names it
with its page."""
import datetime
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'engine'))

from dossier_engine.combined import checks  # noqa: E402

LICENCE = 'FORM 28-D Licence to manufacture for sale biological products. Licence No. EX/123 granted to Example Biologicals Ltd.'
PRODUCTS = 'List of products approved under the licence: Example Vaccine Adsorbed, 10 dose vial and 20 dose vial.'
# the title read as «CERTIFICATE 0F GOOD …» (a zero), so the words «certificate of good manufacturing» are not there
OLD_GMP = ('RURlTANlA MEDICINES AGENCY ~ Drugs Contro1 Adrninistration | No. RMA/GMP/77 CERTIFICATE 0F GOOD MANUFACTURING '
           'PRACTICES Th1s is to certify that M/s Example Biologicals Ltd., Plot 4, Example Estate, has been inspected and complies '
           'with the requirements of Good Manufacturing Practices. Date of issue: 12.03.2006 Valid upto: 11.03.2009 Licensing Authority')
NEW_GMP = OLD_GMP.replace('12.03.2006', '14.05.2025').replace('11.03.2009', '13.05.2028')
SAID = ('We, Example Biologicals Ltd., declare that Example Vaccine Adsorbed is manufactured complying with prevailing WHO GMP '
        'conditions at our site. Signed on 03.02.2024 by the Head of Quality.')
COA = ('CERTIFICATE OF ANALYSIS Example Vaccine Adsorbed Batch No. EV-0425 Manufactured under GMP by Example Biologicals Ltd. '
       'Appearance: complies. Visual inspection of filled containers: complies. Potency: complies. Released by the National '
       'Regulatory Authority of Ruritania. Date of release: 02.06.2025')
CPP = ('CERTIFICATE OF A PHARMACEUTICAL PRODUCT This certificate conforms to the format recommended by the World Health '
       'Organization. Exporting (certifying) country: Ruritania. Ministry of Health. 3.4 Do the facilities and operations conform to '
       'GMP as recommended by the World Health Organization? Yes. Date: 05.01.2026')
STABILITY = 'Real time stability of Example Vaccine Adsorbed at 2-8 C: potency, pH and sterility comply at every time point.'


def checker(*docs):
    """A checker on made-up documents: each (ctd, [page text, ...]), the pages numbered from 1 in order."""
    c = checks.Checker.__new__(checks.Checker)
    c.docs, c.text, p = [], [], 0
    for ctd, pages in docs:
        c.docs.append({'ctd': ctd, 'title': ctd, 'path': f'Module {ctd[0]}/{ctd}.pdf', 'pages': list(range(p + 1, p + 1 + len(pages)))})
        c.text += pages
        p += len(pages)
    c.ocr, c.where, c.found, c._pages = c.text, {q: d for d in c.docs for q in d['pages']}, [], {}
    c.today = datetime.date(2026, 12, 8)
    c.certificates()
    return [(f['severity'], f['text'], f['where']) for f in c.found]


def test_an_old_gmp_certificate_inside_a_document_is_named_not_said_missing():
    assert checker(('1.3.5', [LICENCE, PRODUCTS, OLD_GMP]), ('3.2.P.5.4', [COA]), ('1.2', [SAID]), ('3.2.P.8', [STABILITY])) == [(
        'major', 'لا توجد في الملف شهادة GMP سارية ولا شهادة المستحضر الصيدلاني (CPP): شهادة GMP الوحيدة فيه (ص 3) قديمة، لا تاريخ '
        'فيها في السنوات الثلاث الأخيرة، ويوجد نص يقول إن التصنيع «complying with prevailing WHO GMP conditions».', 'ص 3, 5')]
    # two old ones, no statement of the manufacturer
    assert checker(('1.3.5', [LICENCE, PRODUCTS, OLD_GMP]), ('1.3.6', [OLD_GMP])) == [(
        'major', 'لا توجد في الملف شهادة GMP سارية ولا شهادة المستحضر الصيدلاني (CPP): شهادات GMP التي فيه (ص 3–4) قديمة، لا تاريخ '
        'في أيٍّ منها في السنوات الثلاث الأخيرة.', 'ص 3–4')]


def test_a_valid_gmp_certificate_anywhere_in_a_document_counts():
    assert checker(('1.3.5', [LICENCE, PRODUCTS, NEW_GMP]), ('1.2', [SAID])) == [
        ('major', 'لا توجد في الملف شهادة المستحضر الصيدلاني (CPP).', '—')]
    # the old one beside a valid one is not a gap
    assert checker(('1.3.5', [LICENCE, OLD_GMP, NEW_GMP]), ('1.3.6', [CPP])) == []
    # titled so on one of a document's first two pages, as before
    assert checker(('1.3.5', ['GMP Certificate No. RMA/77 issued to Example Biologicals Ltd. on 14.05.2025.']), ('1.3.6', [CPP])) == []
    assert checker(('1.3.5', ['GMP Certificate No. RMA/77 issued to Example Biologicals Ltd. on 14.05.2019.']), ('1.3.6', [CPP])) == [(
        'major', 'لا توجد في الملف شهادة GMP سارية: شهادة GMP الوحيدة فيه (ص 1) قديمة، لا تاريخ فيها في السنوات الثلاث الأخيرة.',
        'ص 1')]


def test_other_certificates_and_the_manufacturers_own_words_are_not_a_gmp_certificate():
    # a certificate of analysis «manufactured under GMP», released by the authority, and a CPP that answers on GMP
    assert checker(('3.2.P.5.4', [COA]), ('1.3.6', [CPP]), ('3.2.P.8', [STABILITY])) == [('major', 'لا توجد في الملف شهادة GMP.', '—')]
    assert checker(('3.2.P.5.4', [COA]), ('1.2', [SAID])) == [(
        'major', 'لا توجد في الملف شهادة GMP ولا شهادة المستحضر الصيدلاني (CPP)؛ يوجد فقط نص يقول إن التصنيع «complying with prevailing '
        'WHO GMP conditions».', 'ص 2')]
