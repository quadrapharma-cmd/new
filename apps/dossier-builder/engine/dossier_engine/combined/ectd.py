"""Stage 8 — the eCTD v3.2.2 sequence (Egypt's provisional regional profile v0) and its validation.

From the plan's documents: Modules 2–5 as leaves of index.xml (ICH App. 4 folders and names; the element chain read from the
ICH DTD; the attributes a heading needs — substance, manufacturer, product, dosage form, excipient, indication), Module 1 as
eg-regional.xml (the envelope; the cover letter and tracking table written here; the product information from the corrections
stage; mock-ups, specimens, experts, GMO and clinical-trial pages taken from a Module 1 received in the EU layout, without its
heading-only pages). Left out, as Egypt's draft asks (EG-BP-E24): the tables of contents (the XML is the table of contents) and
the documents that only say «not applicable», «none» or «----». A document shared by several drug substances is stored once and
referenced from each. A Quality Overall Summary that reproduces Module 3 pages (five or more in a row) gets one cross-reference
page in their place. Every PDF is written linearised at PDF 1.4 or later; util/ is the profile's own; MD5 checksums.
What the dossier decides (the envelope, the names, the attributes, a title or a file name, a document left out or kept) is in
dossier.json → ectd. Then validate.py checks the sequence; ectd.json and validation.json are written."""
import csv
import datetime
import json
import re
import shutil
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

import pikepdf

from ..xmltext import xml_safe
from . import validate
from .common import APP4, FONTS, PROFILE_EG, Work, md5_file, pages_print, parse_ranges, say, sha256_file

EG_PDF = '1.4'
SWAPPED = 'his own document, supplied for its item, takes its place'     # build.py supply --replace (the report and the page say it)
SWAP_NOTE = 'supplied by the owner in the place of the received document (desk page)'
REMOVED = 'taken out of its item by the owner in the review'          # page_edits.json: a document he took out («احذف المستند»)
EXTRA_NOTE = {'moved': 'pages the owner moved here from another document (review)',
              'added': "added by the owner beside the item's documents (review)"}
ANGLES = (90, 180, 270)                                              # a page turned by a quarter, half or three quarters
S_FILES = {
    '3.2.S.1.1': ('32s1-gen-info', 'nomenclature'), '3.2.S.1.2': ('32s1-gen-info', 'structure'), '3.2.S.1.3': ('32s1-gen-info', 'general-properties'),
    '3.2.S.2.1': ('32s2-manuf', 'manufacturer'), '3.2.S.2.2': ('32s2-manuf', 'manuf-process-and-controls'),
    '3.2.S.2.3': ('32s2-manuf', 'control-of-materials'), '3.2.S.2.4': ('32s2-manuf', 'control-critical-steps'),
    '3.2.S.2.5': ('32s2-manuf', 'process-validation'), '3.2.S.2.6': ('32s2-manuf', 'manuf-process-development'),
    '3.2.S.3.1': ('32s3-charac', 'elucidation-of-structure'), '3.2.S.3.2': ('32s3-charac', 'impurities'),
    '3.2.S.4.1': ('32s4-contr-drug-sub/32s41-spec', 'specification'), '3.2.S.4.2': ('32s4-contr-drug-sub/32s42-analyt-proc', 'analytical-procedures'),
    '3.2.S.4.3': ('32s4-contr-drug-sub/32s43-val-analyt-proc', 'validation-analyt-procedures'),
    '3.2.S.4.4': ('32s4-contr-drug-sub/32s44-batch-analys', 'batch-analyses'), '3.2.S.4.5': ('32s4-contr-drug-sub/32s45-justif-spec', 'justification-of-specification'),
    '3.2.S.5': ('32s5-ref-stand', 'reference-standards'), '3.2.S.6': ('32s6-cont-closure-sys', 'container-closure-system'),
    '3.2.S.7.1': ('32s7-stab', 'stability-summary'), '3.2.S.7.2': ('32s7-stab', 'postapproval-stability'), '3.2.S.7.3': ('32s7-stab', 'stability-data'),
}
P_FILES = {
    '3.2.P.1': ('32p1-desc-comp', 'description-and-composition'),
    '3.2.P.2.1': ('32p2-pharm-dev', 'pharm-dev-components'), '3.2.P.2.2': ('32p2-pharm-dev', 'pharm-dev-drug-product'),
    '3.2.P.2.3': ('32p2-pharm-dev', 'pharm-dev-manuf-process'), '3.2.P.2.4': ('32p2-pharm-dev', 'pharm-dev-container-closure'),
    '3.2.P.2.5': ('32p2-pharm-dev', 'pharm-dev-microbiological'), '3.2.P.2.6': ('32p2-pharm-dev', 'pharm-dev-compatibility'),
    '3.2.P.3.1': ('32p3-manuf', 'manufacturers'), '3.2.P.3.2': ('32p3-manuf', 'batch-formula'), '3.2.P.3.3': ('32p3-manuf', 'manuf-process-and-controls'),
    '3.2.P.3.4': ('32p3-manuf', 'control-critical-steps'), '3.2.P.3.5': ('32p3-manuf', 'process-validation'),
    '3.2.P.4.1': ('32p4-contr-excip/excipients', 'specifications'), '3.2.P.4.2': ('32p4-contr-excip/excipients', 'analytical-procedures'),
    '3.2.P.4.3': ('32p4-contr-excip/excipients', 'validation-analyt-procedures'), '3.2.P.4.4': ('32p4-contr-excip/excipients', 'justification-of-specifications'),
    '3.2.P.4.5': ('32p4-contr-excip', 'excipients-human-animal'), '3.2.P.4.6': ('32p4-contr-excip', 'novel-excipients'),
    '3.2.P.5.1': ('32p5-contr-drug-prod/32p51-spec', 'specifications'), '3.2.P.5.2': ('32p5-contr-drug-prod/32p52-analyt-proc', 'analytical-procedures'),
    '3.2.P.5.3': ('32p5-contr-drug-prod/32p53-val-analyt-proc', 'validation-analytical-procedures'),
    '3.2.P.5.4': ('32p5-contr-drug-prod/32p54-batch-analys', 'batch-analyses'), '3.2.P.5.5': ('32p5-contr-drug-prod/32p55-charac-imp', 'characterisation-impurities'),
    '3.2.P.5.6': ('32p5-contr-drug-prod/32p56-justif-spec', 'justification-of-specifications'),
    '3.2.P.6': ('32p6-ref-stand', 'reference-standards'), '3.2.P.7': ('32p7-cont-closure-sys', 'container-closure-system'),
    '3.2.P.8.1': ('32p8-stab', 'stability-summary'), '3.2.P.8.2': ('32p8-stab', 'postapproval-stability'), '3.2.P.8.3': ('32p8-stab', 'stability-data'),
}
M2_FILES = {'2.2': ('m2/22-intro', 'introduction', '2.2 Introduction'), '2.3': ('m2/23-qos', 'introduction', '2.3 Introduction'),
            '2.3.P': ('m2/23-qos', 'drug-product', '2.3.P Drug product'), '2.4': ('m2/24-nonclin-over', 'nonclinical-overview', '2.4 Nonclinical overview'),
            '2.5': ('m2/25-clin-over', 'clinical-overview', '2.5 Clinical overview'),
            '2.6': ('m2/26-nonclin-sum', 'nonclinical-summaries', '2.6 Nonclinical written and tabulated summaries'),
            '2.7': ('m2/27-clin-sum', 'clinical-summary', '2.7 Clinical summary')}
# a Module 1 received in the EU layout → Egypt's elements (the EG draft follows the EU Module 1)
EU_TO_EG = {'1.3.2': ('m1-3-2-mockup', '13-pi/132-mockup/mockup.pdf'), '1.3.3': ('m1-3-3-specimen', '13-pi/133-specimen/specimen.pdf'),
            '1.4.1': ('m1-4-1-quality', '14-expert/141-quality/quality.pdf'),
            '1.4.2': ('m1-4-2-non-clinical', '14-expert/142-nonclinical/nonclinical.pdf'),
            '1.4.3': ('m1-4-3-clinical', '14-expert/143-clinical/clinical.pdf'),
            '1.6': ('m1-6-2-gmo', '16-environrisk/162-gmo/gmo.pdf'), '1.9': ('m1-9-clinical-trials', '19-clinical-trials/clinicaltrials.pdf')}
NA = re.compile(r'not\s+applicable|\bno\s+(?:\w+\s+){0,3}(?:studies|study)\s+(?:(?:have|has)\s+been|are|is|were|was)\s+'
                r'(?:performed|conducted|done|carried\s+out|available)(?:\s+so\s+far)?|\bno\s+novel\s+excipients?\b|\bnone\s+(?:performed|available)\b', re.I)


def eda_m1(E):
    """EDA's own Module 1 numbers (NP.CAPP.065's 1.1.1…, or the biological pack's I.1…) → [(requirement, its EG eCTD nodes)], from
    the authority's pack: how a Module 1 received in Egypt's own layout finds its EG elements. A range («1.2.2.1–4») is each of
    its numbers."""
    from .. import packs
    from .ctdzip import pack_of
    out = {}
    for r in packs.load(pack_of(E)).requirements:
        if str(r.get('module')) != '1':
            continue
        code = next(iter((r.get('ctd') or {}).values()), None)
        nodes = (r.get('ectd') or {}).get('nodes') or []
        for one in (packs.numbers(code) if code and nodes else []):
            out.setdefault(one, []).append((r['id'], list(nodes)))
    return out


def best_node(nodes, title, rows):
    """Of an EDA item's EG elements (1.1.4: name approval, registration licence, preliminary approval), the one whose title shares
    most words with the document's; the first on a tie."""
    words = lambda t: set(re.findall(r'[a-z]{4,}', (t or '').lower().replace('licence', 'license')))   # noqa: E731
    mine = words(title)
    scored = [(len(mine & words(rows[n].get('title'))), -i, n) for i, n in enumerate(nodes) if n in rows]
    return max(scored)[2] if scored else None


def eda_hit(items, code, title, rows):
    """Where a document received in Egypt's own layout under EDA's number `code` goes: (the EDA item, its EG element) — of the items
    numbered so (eda_m1), the first with an element in the EG Module 1 (`rows`), at the one whose title fits the document best
    (best_node); None when no item has that number. The sequence places such a document here, and the review puts it in this item."""
    return next(((req, node) for req, nodes in items.get(eda_number(code), [])
                 for node in [best_node(nodes, title, rows)] if node), None)


def eda_number(code):
    """«1.0 (eCTD)» and «1.0» alike: the number without its note."""
    return re.sub(r'\s*\(.*?\)\s*$', '', str(code or '')).strip()


def slug(s, n=60):
    s = re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')
    return s[:n].strip('-') or 'document'


def numbered(stem, n):
    """The file name `stem` takes with «-n» when another document holds `stem`: within EG's 64 letters (EG-PF-15.4) — a
    60-letter stem with «-2.pdf» made 66 (a real dossier, 13/12)."""
    return f"{stem[:60 - len(str(n)) - 1].rstrip('-')}-{n}.pdf"


def bare_title(t, code=''):
    """A document's title without its leading number («1.1.4 Registration licence» → «Registration licence»). A title carries
    one or not: taking off its first word cut the first word of every title without one (a real dossier, 13/12: «Specialised
    committee approval» became «committee approval», in 243 of its 250 Module 1 leaves)."""
    t, code = (t or '').strip(), eda_number(code)
    if code and t.startswith(code + ' '):
        return t[len(code):].strip(' -–') or t
    return re.sub(r'^\d+(?:\.\d+)+\s+(?:[-–]\s+)?', '', t) or t


def m1_place_refused(profile, node):
    """Why the EG Module 1 node `node` cannot hold a received Module 1 document that Claude places there (set_m1_leaf node),
    or None: a place that holds documents, not the program's own cover letter or product information."""
    row = profile.m1.get(node)
    if not row or not row.get('directory', '').startswith('m1/eg/'):
        return f'{node} is not a node of the EG Module 1.'
    if node == '1.0':
        return '1.0 holds the cover letter and the tracking table the program writes.'
    if node == '1.3.1' or node.startswith('1.3.1.'):
        return '1.3.1 holds the product information the program writes (the SmPC, the leaflet and the labelling texts).'
    if profile.eg_children.get(row['element']) != ['leaf-node']:
        kids = [n for n, r in profile.m1.items() if r.get('parent_element') == row['element']]
        return f"{node} ({row['title']}) holds sections, not documents: one of {', '.join(kids)}."
    return None



COMPANY_WORDS = {'of', 'the', 'and', 'ltd', 'limited', 'inc', 'co', 'company', 'corp', 'corporation', 'gmbh', 'ag', 'sa', 'llc',
                 'plc', 'pvt', 'private', 'kg', 'bv', 'nv', 'spa', 'srl', 'sas'}


def without_maker(stem, maker, name=''):
    """A drug substance's folder is «substance-manufacturer» (ICH M2, Appendix 4); its 2.3.S file names the substance only. The
    manufacturer's part is dropped when the folder ends with it: the short name the dossier writes after the substance
    («Zentorine (EP)»), or the manufacturer's name before its address, its first word or its initials («example pharma ltd.,
    some city» gives «example-pharma», «example» and «ep»)."""
    marks = []
    short = re.search(r'\(([A-Z][A-Za-z]{1,7})\)\s*$', name or '')
    if short:
        marks.append(short.group(1).lower())
    words = [w for w in re.findall(r'[a-z0-9]+', (maker or '').split(',')[0].lower()) if w not in COMPANY_WORDS]
    if words:
        marks += ['-'.join(words), words[0], ''.join(w[0] for w in words)]
    for mark in marks:
        if len(mark) >= 2 and stem.endswith('-' + mark) and len(stem) > len(mark) + 1:
            return stem[:-len(mark) - 1]
    return stem

class Dtd:
    def __init__(self, profile):
        text = (profile / 'util' / 'dtd' / 'ich-ectd-3-2.dtd').read_text(encoding='utf-8')
        elems = re.findall(r'<!ELEMENT\s+([\w:-]+)\s+(.*?)>', text, re.S)
        self.names = [n for n, _ in elems]
        self.model = {n: re.findall(r'[\w:-]+', m) for n, m in elems}
        self.attlist = {}
        for name, body in re.findall(r'<!ATTLIST\s+([\w:-]+)\s+(.*?)>', text, re.S):
            self.attlist[name] = set(re.findall(r'^\s*([\w:-]+)\s+CDATA', body, re.M))
        eg = (profile / 'util' / 'dtd' / 'eg-regional.dtd').read_text(encoding='utf-8')
        self.eg_model = {n: re.findall(r'[\w:-]+', m) for n, m in re.findall(r'<!ELEMENT\s+([\w:-]+)\s+(.*?)>', eg, re.S)}

    def elem(self, code):
        """CTD number → ICH element name (3.2.S.4.4 → m3-2-s-4-4-batch-analyses)."""
        special = {'2': 'm2-common-technical-document-summaries', '3': 'm3-quality', '4': 'm4-nonclinical-study-reports',
                   '5': 'm5-clinical-study-reports', '2.3.intro': 'm2-3-introduction', '2.3': 'm2-3-quality-overall-summary',
                   '3.2': 'm3-2-body-of-data', '4.2': 'm4-2-study-reports', '5.3': 'm5-3-clinical-study-reports'}
        if code in special:
            return special[code]
        pre = 'm' + code.lower().replace('.', '-') + '-'
        c = [n for n in self.names if n.startswith(pre) and not n[len(pre)].isdigit() and not re.match(r'[a-z]-', n[len(pre):])]
        if len(c) != 1:
            raise ValueError(f'CTD {code}: {c}')
        return c[0]

    @staticmethod
    def chain(code):
        if code == '2.3.intro':
            return ['2', '2.3', '2.3.intro']
        parts = code.split('.')
        return ['.'.join(parts[:i]) for i in range(1, len(parts) + 1)]


def app4():
    folders, files = {}, {}
    if APP4.exists():
        for r in csv.DictReader(open(APP4, encoding='utf-8')):
            if r['kind'] == 'D' and r['ctd']:
                folders.setdefault(r['ctd'], r['path'])
            elif r['kind'] == 'F' and r['ctd']:
                files.setdefault(r['ctd'], r['path'])
    return folders, files


# ------------------------------------------------------------------ PDFs written here (reportlab, fonts embedded)
def fonts():
    """Liberation Sans registered for reportlab, once: the program's own copies (vendor/fonts: the same files as Debian's
    fonts-liberation), so that a Mac writes the same PDFs."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    if 'LS' not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont('LS', str(FONTS / 'LiberationSans-Regular.ttf')))
        pdfmetrics.registerFont(TTFont('LSB', str(FONTS / 'LiberationSans-Bold.ttf')))


def styles():
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    fonts()
    return {
        'n': ParagraphStyle('n', fontName='LS', fontSize=10.5, leading=14.5, spaceAfter=6),
        's': ParagraphStyle('s', fontName='LS', fontSize=8.5, leading=11, textColor=colors.HexColor('#555555'), spaceAfter=4),
        'h': ParagraphStyle('h', fontName='LSB', fontSize=13, leading=17, spaceAfter=10),
        'b': ParagraphStyle('b', fontName='LSB', fontSize=10.5, leading=14.5, spaceAfter=6),
        't': ParagraphStyle('t', fontName='LS', fontSize=9, leading=11.5),
        'tb': ParagraphStyle('tb', fontName='LSB', fontSize=9, leading=11.5)}


def make_pdf(path, story, title, author, creator, day=None):
    """A page the program writes (a cover letter, a tracking table, a cross-reference), dated `day`, the day it carries (else
    today). The same pages make the same file, byte for byte: dated by that day, not the moment written, and its /ID drawn from its
    bytes — else every run again gave every file new bytes, and each «راجعتُه» mark of his (it keeps each document's CRC-32 and
    size) would read «changed» (his dossier, 7/12)."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate
    path.parent.mkdir(parents=True, exist_ok=True)
    fonts()
    # every page starts in the program's own font: reportlab's default first font (Helvetica) is never embedded, and the
    # authority's check of the sequence (EG-BP-E23) asks every font of every PDF embedded
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=22 * mm, rightMargin=22 * mm, topMargin=20 * mm, bottomMargin=20 * mm,
                            title=title, author=author, creator=creator, initialFontName='LS', initialFontSize=10.5, initialLeading=14.5)
    doc.build(story)
    with pikepdf.open(path, allow_overwriting_input=True) as pdf:
        pdf.docinfo['/CreationDate'] = pdf.docinfo['/ModDate'] = f"D:{day or datetime.date.today():%Y%m%d}000000+00'00'"
        if '/ID' in pdf.trailer:                    # reportlab's own is random, and a deterministic /ID keeps the first half it finds
            del pdf.trailer['/ID']
        pdf.save(path, deterministic_id=True)


def table(rows, widths, S, head=True):
    from reportlab.lib import colors
    from reportlab.platypus import Paragraph, Table, TableStyle
    t = Table([[Paragraph(escape(str(c)), S['tb'] if (head and i == 0) else S['t']) for c in r] for i, r in enumerate(rows)], colWidths=widths)
    t.setStyle(TableStyle([('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#9aa5b1')), ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                           ('FONTNAME', (0, 0), (-1, -1), 'LS'),      # a cell's own font (Helvetica by default) is set though its
                                                                       # paragraph has its own: never embedded (EG-BP-E23)
                           ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#e3e8ef') if head else colors.white),
                           ('LEFTPADDING', (0, 0), (-1, -1), 4), ('RIGHTPADDING', (0, 0), (-1, -1), 4)]))
    return t


def to_pages_kept(pdf):
    """After pages are taken out of a PDF (or some pages copied into a new one): a bookmark to a page taken out points to its
    first child that stays, or goes; a link on a page that stays to a page taken out goes. A bookmark or link of another kind (a named destination, another file) stays."""
    alive = {p.obj.objgen for p in pdf.pages}

    def page_of(dest):
        if isinstance(dest, pikepdf.Array) and len(dest) and isinstance(dest[0], pikepdf.Dictionary):
            return dest[0].objgen
        if isinstance(dest, pikepdf.Array) and len(dest) and dest[0] is None:
            return (-1, -1)                  # a page not copied with the pages it was linked from (qpdf leaves it null): gone
        return None

    def target(item):
        d = item.destination
        if d is None and item.action is not None and item.action.get('/S') == '/GoTo':
            d = item.action.get('/D')
        return page_of(d)

    def walk(items):
        out = []
        for it in items:
            it.children[:] = walk(list(it.children))
            t = target(it)
            if t is None or t in alive:
                out.append(it)
            elif it.children:
                it.destination, it.action = it.children[0].destination, it.children[0].action
                out.append(it)
        return out
    with pdf.open_outline() as ol:
        ol.root[:] = walk(list(ol.root))
    for p in pdf.pages:
        annots = p.obj.get('/Annots')
        if not isinstance(annots, pikepdf.Array):
            continue
        keep = []
        for a in annots:
            d = a.get('/Dest') if a.get('/Subtype') == '/Link' else None
            if d is None and a.get('/Subtype') == '/Link' and isinstance(a.get('/A'), pikepdf.Dictionary) and a.A.get('/S') == '/GoTo':
                d = a.A.get('/D')
            t = page_of(d)
            if t is None or t in alive:
                keep.append(a)
        if len(keep) != len(annots):
            p.obj.Annots = pikepdf.Array(keep)


class Builder:
    specs, extra, extra_out, edits_out = {}, [], [], {}  # his edits in the review (page_edits): none unless page_edits() reads some
    pe_in, docs_map = None, {}

    def __init__(self, w):
        self.w = w
        self.dec = w.decisions()
        self.E = self.dec.get('ectd') or {}
        self.plan = w.load('plan.json')
        self.docs = self.plan['docs']
        self.by_path = {d['path']: d for d in self.docs}
        self.folder = w.ctd / (self.dec.get('ctd_folder') or 'CTD')
        self.fixed = (w.load('fixed.json', {}) or {}).get('docs', {})
        self.pi = (w.load('fixed.json', {}) or {}).get('pi', [])
        self.built = w.load('built.json', []) or []          # what the build stage wrote for a missing item (build.py)
        self.given(w.load('supplied.json', []) or [])          # and what the owner supplied (build.py supply)
        self.page_edits(w.load('page_edits.json', {}) or {})   # and his own edits in the review: a document's pages, documents beside
        self.built_out = []
        self.gen = w.ectd / 'generated'
        self.out_root = w.ectd / 'out'
        self.seq_dir = self.out_root / self._env()['sequence']
        self.dtd = Dtd(PROFILE_EG)
        self.folders, self.files = app4()
        self.text = w.pages_text('read/text.txt')
        ocr = w.pages_text('read/ocr.txt')
        self.ocr = ocr if len(ocr) == len(self.text) else self.text
        self.header = set(self.E.get('running_header') or self._header())
        self.leaves, self.left_out, self.m1 = [], {}, []
        today = self.E.get('today')
        self.today = datetime.date.fromisoformat(today) if today else datetime.date.today()
        self.S = styles()
        self.gaps = []

    def _env(self):
        e = dict(self.E.get('envelope') or {})
        e.setdefault('sequence', '0000')
        e.setdefault('related', e['sequence'])
        return e

    def _header(self):
        from collections import Counter
        c = Counter()
        for t in self.text:
            for l in set(x.strip() for x in t.splitlines()[:6] if x.strip()):
                c[' '.join(l.split())] += 1
        n = max(1, len(self.text))
        return [l for l, k in c.items() if k >= 0.05 * n and len(l) > 3 and not re.match(r'^\(?\s*\d\.\d', l)]

    # -- what a document says
    def body(self, pages):
        out = []
        for p in pages:
            t = self.text[p - 1] if len(self.text[p - 1].strip()) >= 30 else self.ocr[p - 1]
            lines = [' '.join(l.split()) for l in t.splitlines() if l.strip()]
            out += [l for l in lines if l not in self.header]
        return ' '.join(out)

    HEADING = re.compile(r'^\(?\s*(?:Module\s*)?\d(?:\.\s?\d+|\.\s?[SPAR])+\.?(?:\s*[-–:]?\s*[A-Z(][A-Za-z ,&/()\-–]{0,90}:?)?$')

    def content_lines(self, pages, title=''):
        """A document's lines without the running header, its CTD headings (a number, with or without its title), its title
        repeated, page numbers and rules («____»)."""
        tw = {w.lower() for w in re.findall(r'[A-Za-z]{2,}', title)}
        out = []
        for p in pages:
            t = self.text[p - 1] if len(self.text[p - 1].strip()) >= 30 else self.ocr[p - 1]
            for l in t.splitlines():
                l = ' '.join(l.split())
                if not l or l in self.header or re.fullmatch(r'[_\\]{1,}|_{3,}', l) or re.fullmatch(r'\d{1,3}', l):
                    continue
                if self.HEADING.match(l):
                    continue                                                # «4.2.3.7.1 Antigenicity», «3.2.A.3 – Excipients:», «4.3»
                words = {w.lower() for w in re.findall(r'[A-Za-z]{2,}', l)}
                if words and words <= tw and len(words) <= 8:
                    continue                                                # the title again («Literature References»)
                out.append(l)
        return out

    def statement_only(self, d):
        """A document that only says «not applicable», «no studies are available» or «----», with no justification after it
        (EG-BP-E24). A document that points to another section is a cross-reference, and is kept."""
        if len(d['pages']) > 2:
            return None
        rest = ' '.join(self.content_lines(d['pages'], d.get('title', '')))
        if len(rest) > 700:
            return None
        if re.fullmatch(r'[\s\-–—_]*', rest) and re.search(r'-{3,}', rest):
            return 'empty («----»)'
        if not rest.strip():
            if any(not self.text[p - 1].strip() for p in d['pages']):
                return None                                                 # a picture nothing was read on (a scanned receipt): content
            return 'a heading only'
        m = NA.search(rest)
        if m and len(re.findall(r'[A-Za-z]{2,}', rest[m.end():])) < 15:
            said = m.group(0)
            return f'«{said[0].upper() + said[1:]}» only'
        return None                                                         # a pointer to another section is a cross-reference: kept

    def heading_only(self, p, key='', title=''):
        """A typed page of a Module 1 document that holds only its heading, a «not applicable», or one sentence saying that
        something «is enclosed in the following pages»: left out when the document goes into Egypt's Module 1."""
        if len(self.text[p - 1].strip()) < 1:
            return False                                                    # a picture (a mock-up, a scanned page): content
        lines = self.content_lines([p], title)
        if not lines:
            return True
        rest = ' '.join(lines)
        if NA.fullmatch(rest.strip(' .')):
            return True
        return len(lines) <= 2 and bool(re.fullmatch(r'[^.]{0,120}\benclosed in the following pages?\.?', rest, re.I))

    def title_of(self, d):
        t = d['title']
        for name in (self.dec.get('names') or {}).get('substances', {}).values():
            t = t.replace(f' ({name})', '')
        return t.replace('–', '-')

    # -- the leaves of Modules 2–5
    def add(self, code, folder, file, title, source, attrs=None, pages=None, note='', doc=None):
        title = xml_safe(title)                           # a title from a bookmark or a document's text: what XML can hold
        file = self.free_file(folder, file, str(source))  # an eCTD leaf is one file: a different document never overwrites one here
        self.leaves.append({'code': code, 'folder': folder, 'file': file, 'title': title, 'source': str(source), 'attrs': attrs or {},
                            'pages': pages, 'note': note, 'doc': doc, 'key': self.key_of(doc, source)})

    def free_file(self, folder, file, source):
        """The leaf file name to use at `folder`: `file` when free or already this same document's (a shared document placed again
        under its pinned folder keeps its name), else `file` with «-2», «-3»… so two different documents of one heading (a
        specification and its annex, both 3.2.S.4.1) never write to one name — the second would overwrite the first."""
        taken = {}
        for l in self.leaves:
            taken.setdefault((l['folder'], l['file']), l['source'])
        if taken.get((folder, file), source) == source:
            return file
        stem = file[:-4] if file.lower().endswith('.pdf') else file
        n = 2
        while taken.get((folder, numbered(stem, n)), source) != source:
            n += 1
        return numbered(stem, n)

    def source_of(self, d):
        f = self.fixed.get(d['path'])
        if f:
            return Path(f['pdf']), f.get('note', '')
        return self.folder / d['path'], ''

    def given(self, rows):
        """What the owner supplied for an item (build.py supply), placed as what the build stage writes: by its node. A file of his
        in the place of its item's received documents (supply --replace): each of them → his file (Modules 2–5: at the place of
        the first of them, its heading, folder and name — build_leaves; Module 1: by its node, as a missing item's — build_m1)."""
        rows = [x for x in rows if x.get('node') and x.get('state', 'ready') == 'ready']
        self.built += [{'item': x['item'], 'node': x['node'], 'title': x['title'], 'pdf': x['pdf'], 'substance': x.get('substance'),
                        'note': 'supplied by the owner for an open item (desk page)', 'given': True} for x in rows]
        self.swap_of = {p: x for x in rows for p in reversed(x.get('replace') or [])}
        self.swapped, self.swap_at = set(self.swap_of), set()   # swap_at: the items whose file took a received document's place

    def out(self, d):
        """Not a leaf: left out — but for a received document his file takes the place of (its leaf is his file: build_leaves)."""
        return d['path'] in self.left_out and self.left_out[d['path']] != SWAPPED

    def swap_for(self, x, name):
        """Whether his file (a supplied row) is this substance's: the substance's own documents it replaces are in this substance's
        folder, or, if it replaces shared ones only, its substance is this one (or it names none)."""
        own = [p for p in x.get('replace') or [] if p.startswith('Module 3/3.2.S ') and '/3.2.S Common to the ' not in p]
        if own:
            return any(p.startswith(f'Module 3/3.2.S {name}/') for p in own)
        return (x.get('substance') or '').strip().lower() in ('', name.strip().lower())

    def swap_leaf(self, x, code, folder, file, attrs):
        """His file at the place of a received document it replaces (once for his item)."""
        if x['item'] not in self.swap_at:
            self.swap_at.add(x['item'])
            self.add(code, folder, file, x.get('title') or code, Path(x['pdf']), attrs, [], SWAP_NOTE, None)

    # -- his own edits in the review (page_edits.json)
    def page_edits(self, pe):
        """His own edits in the review, as the steps' driver writes them from what he chose in the page: `specs` — a document's
        pages as he left them, {key: {sha, n, keep, rot}}: the key its plan path (a document of the CTD folder) or its file's path
        in the work folder; `sha` its file (or `pfp`, what its pages show: the same pages made again on another machine are the
        document he edited) and `n` the pages the sequence places of it, as they were when he edited it; `keep` the
        places among those pages that stay, from 0, in their order (none: the document is taken out of its item); `rot` {place:
        90 | 180 | 270}, a page turned clockwise — and `extra`, documents placed at an item's heading beside its own (pages he
        moved there from another document, or a file he added there: its `pdf`, with its `sha` or `pfp`), each as a missing
        item's document is placed. Pages he
        moved name the document they come from (`from`: its key, with its `sha`, `n` and the places he moved, `keep`, each turned
        as he left it, `rot`): their document is made from it here (work/edits/<id>.pdf), once the sequence placed it — so the
        edits are his choices alone, made again on any machine that has his dossier."""
        self.pe_in = pe                                     # as he left them: ectd.json `page_edits_in` (the driver's next edits start from it)
        self.specs = {k: v for k, v in (pe.get('specs') or {}).items() if isinstance(k, str) and isinstance(v, dict)}
        self.edits_out, self.extra, self.extra_out = {}, [], []     # edits_out: key → {state applied | refused, why, hrefs, removed}
        for x in pe.get('extra') or []:
            if not isinstance(x, dict) or not all(isinstance(x.get(k), str) and x[k].strip() for k in ('node', 'title', 'item')):
                continue
            xid = re.sub(r'[^A-Za-z0-9_-]', '', str(x.get('id') or ''))[:60]
            if isinstance(x.get('from'), str) and x['from'].strip():
                if not xid:
                    self.extra_out.append({'item': x['item'], 'node': x['node'], 'title': x['title'], 'why': 'pages moved with no id'})
                    continue
                self.extra.append({'item': x['item'], 'node': x['node'], 'title': x['title'].strip(), 'substance': x.get('substance'),
                                   'pdf': str(Path(self.w.root) / 'edits' / f'{xid}.pdf'), 'note': EXTRA_NOTE['moved'], 'extra': 'moved',
                                   'id': xid, 'from': {k: x.get(k) for k in ('sha', 'pfp', 'n', 'keep', 'rot')} | {'key': x['from']}})
                continue
            if not isinstance(x.get('pdf'), str) or not x['pdf'].strip():
                continue
            pdf = Path(x['pdf']) if Path(x['pdf']).is_absolute() else Path(self.w.root) / x['pdf']
            why = ('its file is not there' if not pdf.is_file() else       # his own file, or the same pages made again (a Word file of his made PDF anew)
                   'its file is not the one he chose' if x.get('sha') and x['sha'] != sha256_file(pdf)
                   and not (isinstance(x.get('pfp'), str) and x['pfp'] and x['pfp'] == pages_print(pdf)) else None)
            if why:
                self.extra_out.append({'item': x['item'], 'node': x['node'], 'title': x['title'], 'why': why})
                continue
            self.extra.append({'item': x['item'], 'node': x['node'], 'title': x['title'].strip(), 'pdf': str(pdf), 'substance': x.get('substance'),
                               'note': EXTRA_NOTE.get(x.get('why'), EXTRA_NOTE['added']), 'extra': x.get('why') or 'added', 'id': xid or None})

    def key_of(self, doc, src):
        """A document's key in his edits: its plan path (a document of the CTD folder), else its file's path in the work folder."""
        if doc:
            return doc
        try:
            return Path(src).resolve().relative_to(Path(self.w.root).resolve()).as_posix()
        except ValueError:
            return str(src)

    def count(self, src):
        """A PDF's pages (each file opened once)."""
        seen = self.__dict__.setdefault('_counted', {})
        if str(src) not in seen:
            with pikepdf.open(src) as pdf:
                seen[str(src)] = len(pdf.pages)
        return seen[str(src)]

    def bad(self, src, sha, n_then, n, keep, rot, moved=False, pfp=None):
        """Why his edit is not one of this document as it is — its file (sha), or the same pages written again (pfp: what its pages
        show, as common.pages_print says it — a document made again on another machine, or after a restore, is the one he edited),
        and the pages the sequence places of it (n) as they were when he made it, the places he kept (or moved), each once and in
        their order, each turned by a quarter turn — or None."""
        whole = isinstance(keep, list) and all(isinstance(i, int) and not isinstance(i, bool) for i in keep)
        if not Path(src).is_file() or (sha != self.sha_of(src) and not (isinstance(pfp, str) and pfp and pfp == self.pfp_of(src))):
            return 'its file is not the one he edited'
        if n_then != n:
            return f"its pages are not the ones he edited ({n} now, {n_then} then)"
        if not whole or keep != sorted(set(keep)) or (keep and (keep[0] < 0 or keep[-1] >= n)) or (moved and not keep):
            return 'the pages he moved are not pages of it' if moved else 'the pages he kept are not pages of it'
        if not isinstance(rot, dict) or any(not str(k).isdigit() or int(k) >= n or a not in ANGLES for k, a in rot.items()):
            return 'a page he turned is not a page of it, or not by a quarter turn'
        return None

    def sha_of(self, src):
        seen = self.__dict__.setdefault('_shas', {})
        if str(src) not in seen:
            seen[str(src)] = sha256_file(src)
        return seen[str(src)]

    def pfp_of(self, src):
        seen = self.__dict__.setdefault('_pfps', {})
        if str(src) not in seen:
            seen[str(src)] = pages_print(src)
        return seen[str(src)]

    def spec_of(self, key, src, n):
        """His edit of this document's pages, if it was made on this very document — its file as it is (sha) and the pages the
        sequence places of it (n) — else none, and why it is refused (ectd.json `page_edits`). A document placed twice is judged once."""
        s = self.specs.get(key)
        if s is None:
            return None
        judged = self.__dict__.setdefault('edits_out', {})    # this stage's own (never the class's empty default)
        if key not in judged:
            why = self.bad(src, s.get('sha'), s.get('n'), n, s.get('keep'), s.get('rot') or {}, pfp=s.get('pfp'))
            judged[key] = {'state': 'refused' if why else 'applied', 'why': why, 'hrefs': [], 'removed': not why and not s.get('keep')}
        return s if judged[key]['state'] == 'applied' else None

    def take_out(self, m1=False):
        """A document he took out of its item in the review (his edit keeps none of its pages): out of the sequence, so of ctd.zip
        and eCTD 4.0 too — a document of the CTD folder said in left_out, any other in ectd.json `page_edits`. Modules 2–5 before
        Module 1 is made (its cover letter names the modules that hold documents), Module 1 after. First, the documents of the
        stage are known by their keys (`index`), and the pages he moved from them to another item are made into their document."""
        idx = self.__dict__.setdefault('index', {})
        for x in (self.m1 if m1 else self.leaves):
            k, src, base = (self.key_of(x[6], x[4]), x[4], self.m1_base(x)) if m1 else (x['key'], x['source'], None)
            idx.setdefault(k, (src, base))
        self.make_moved(last=m1)
        if not self.specs:
            return
        if not m1:
            self.leaves = [l for l in self.leaves if not self.gone(l['key'], l['source'], None, l['doc'])]
            return
        self.m1 = [x for x in self.m1 if not self.gone(self.key_of(x[6], x[4]), x[4], x[5], x[6])]

    def m1_base(self, x):
        """A Module 1 document's pages as the sequence places them: of its file, those of its EG element (None: all of them)."""
        if x[5] is None or not x[6] or x[6] not in self.by_path:
            return None
        d = self.by_path[x[6]]
        return [d['pages'].index(p) for p in x[5]]

    def make_moved(self, last=False):
        """Pages he moved to another item: their document, made from the one he took them from as the sequence places it — its
        file and pages as they were when he moved them (sha, n), each page turned as he left it — once that document is known
        (Modules 2–5, then Module 1); or refused, and out of the sequence, with why (ectd.json `extra_out`)."""
        idx = self.__dict__.get('index', {})
        for b in [x for x in self.extra if x.get('from') and not x.get('made') and not x.get('refused')]:
            f, dst = b['from'], Path(b['pdf'])
            if f['key'] not in idx and not last:
                continue
            src, base = idx.get(f['key'], (None, None))
            keep, rot = f.get('keep'), {str(k): a for k, a in (f.get('rot') or {}).items()} if isinstance(f.get('rot') or {}, dict) else f.get('rot')
            if src is None:
                why = 'the document he moved them from is not in the sequence'
            else:
                n = len(base) if base is not None else (self.count(src) if Path(src).is_file() else None)
                why = self.bad(src, f.get('sha'), f.get('n'), n, keep, rot, moved=True, pfp=f.get('pfp'))
            if why:
                b['refused'] = True
                self.extra_out.append({'item': b['item'], 'node': b['node'], 'title': b['title'], 'why': why, 'id': b.get('id')})
                self.leaves = [l for l in self.leaves if l['source'] != str(dst)]
                if isinstance(self.__dict__.get('m1'), list):          # Module 1 made already (else: never placed there, refused)
                    self.m1 = [x for x in self.m1 if str(x[4]) != str(dst)]
                dst.unlink(missing_ok=True)
                continue
            pages = [(base if base is not None else range(n))[i] for i in keep]
            dst.parent.mkdir(parents=True, exist_ok=True)
            with pikepdf.open(src) as pdf_in:
                out = pikepdf.new()
                for p in pages:
                    out.pages.append(pdf_in.pages[p])
                for j, i in enumerate(keep):
                    if str(i) in rot:
                        out.pages[j].rotate(rot[str(i)], relative=True)
                to_pages_kept(out)                         # a link to a page he did not move goes, never a copy of that page
                out.save(dst, deterministic_id=True)
            b['made'] = True

    def gone(self, key, src, keep, doc):
        if key not in self.specs or not Path(src).is_file():
            return False
        s = self.spec_of(key, src, len(keep) if keep is not None else self.count(src))
        if s is None or s['keep']:
            return False
        if doc:
            self.left_out[doc] = REMOVED
        return True

    def decide_left_out(self):
        keep = set(self.E.get('keep_in') or [])
        for d in self.docs:
            if d['path'].startswith('Module 1') or d['path'] in keep:
                continue
            if d['ctd'] in ('2.1', '3.1', '4.1', '5.1'):
                self.left_out[d['path']] = 'table of contents: the eCTD XML replaces it'
                continue
            why = self.statement_only(d)
            if why:
                self.left_out[d['path']] = why
        for path, why in (self.E.get('left_out') or {}).items():
            self.left_out[path] = why
        # a company document written again (build redo) takes the received one's place at its heading (Module 1: eg_received)
        for b in (x for x in self.built if x.get('redo') and not str(x.get('node', '')).startswith('1.')):
            mine = f"Module 3/3.2.S {b['substance']}/" if b.get('substance') else ''
            for d in self.docs:
                if d['ctd'] == b['node'] and d['path'] not in self.left_out and (not mine or d['path'].startswith(mine)):
                    self.left_out[d['path']] = 'written again by the program: the received one is not valid as it is'
        # a file of the owner's given in the place of the received documents of its item (build.py supply --replace): those
        # documents, by their paths (a Module 1 received in Egypt's own layout says it in eg_received; a document shared by the
        # substances gives way under the one whose item it is only, and stays under the others: build_leaves)
        for path in sorted(self.swapped):
            if path not in self.by_path or path.startswith('Module 1 - EG layout') or '/3.2.S Common to the ' in path:
                continue
            if not str(self.left_out.get(path, '')).startswith(('table of contents', 'written again by the program')):
                self.left_out[path] = SWAPPED     # his file is the item's document: in its place, also of a received one left out

    def build_leaves(self):
        E = self.E
        manuf = E.get('manufacturer', '')
        maker = lambda s: (s.get('manufacturer') or manuf).lower()      # noqa: E731 — the substance's own (his run of 29/11)
        product = E.get('product') or {}
        subst = E.get('substances') or {}
        names = (self.dec.get('names') or {})
        order = list(subst) or list((names.get('substances') or {}).values())
        over = E.get('leaves') or {}
        common = [d for d in self.docs if '/3.2.S Common to the ' in d['path']]

        def leaf(d, code, folder, file, title, attrs, note=''):
            """The received document at its place (True), or his file that replaces it (supply --replace: False)."""
            o = over.get(d['path'], {})
            if d['path'] in self.swap_of:
                self.swap_leaf(self.swap_of[d['path']], o.get('code', code), o.get('folder', folder), o.get('file', file), attrs)
                return False
            src, fnote = self.source_of(d)
            if o.get('source'):
                src = self.w.root / o['source']
            self.add(o.get('code', code), o.get('folder', folder), o.get('file', file), o.get('title', title), src, attrs,
                     d['pages'], (o.get('note') or fnote or note), d['path'])
            return True
        # Module 2
        qos = self.make_qos() if E.get('qos_xref', True) else {}
        for d in sorted((d for d in self.docs if d['path'].startswith('Module 2/')), key=lambda d: d['pages'][0]):
            if self.out(d):
                continue
            c = d['ctd']
            if c == '2.3.S':
                name = next((n for n in order if d['path'].endswith(f'2.3.S {n}.pdf')), None)
                s = subst.get(name, {})
                stem = s.get('folder', slug(name or 'substance'))
                attrs = {'2.3.S': {'substance': s.get('substance', (name or '').lower()), 'manufacturer': maker(s)}}
                src = qos.get(d['path'])
                if leaf(d, '2.3.S', 'm2/23-qos', f"drug-substance-{without_maker(stem, s.get('manufacturer') or manuf, name or '')}.pdf",
                        f"2.3.S Drug substance - {attrs['2.3.S']['substance']}", attrs) and src:
                    self.leaves[-1]['source'] = str(src)
                continue
            code = '2.3.intro' if c == '2.3' else c
            folder, file, title = M2_FILES.get(c, (f'm2/{slug(c)}', slug(d['title']), d['title']))
            attrs = {'2.3.P': product} if c == '2.3.P' else {}
            if leaf(d, code, folder, file + '.pdf', title, attrs) and d['path'] in qos:
                self.leaves[-1]['source'] = str(qos[d['path']])
        # Module 3: the drug substances in their order, each with the shared documents after its own of the same number
        first_folder = {}
        for name in order:
            s = subst.get(name, {})
            base = f"m3/32-body-data/32s-drug-sub/{s.get('folder', slug(name))}"
            attrs = {'3.2.S': {'substance': s.get('substance', name.lower()), 'manufacturer': maker(s)}}
            mine = sorted([d for d in self.docs if d['path'].startswith(f'Module 3/3.2.S {name}/')], key=lambda d: d['pages'][0])
            for d in mine:
                if self.out(d):
                    continue
                sub, fname = S_FILES[d['ctd']]
                leaf(d, d['ctd'], f'{base}/{sub}', f'{fname}.pdf', self.title_of(d), attrs)
                for c in [c for c in common if c['ctd'] == d['ctd']]:
                    o = over.get(c['path'], {})
                    x = self.swap_of.get(c['path'])
                    if x and self.swap_for(x, name):          # a shared document his file (this substance's item) replaces: here only
                        self.swap_leaf(x, c['ctd'], f'{base}/{sub}', o.get('file', self.shared_file(c, fname)), attrs)
                        continue
                    where = first_folder.setdefault(c['path'], o.get('folder', f'{base}/{sub}'))
                    src, fnote = self.source_of(c)
                    self.add(c['ctd'], where, o.get('file', self.shared_file(c, fname)), o.get('title', self.title_of(c)), src, attrs,
                             c['pages'], o.get('note', 'shared file'), c['path'])
        pslug = E.get('product_folder', slug(names.get('product') or 'product'))
        for d in sorted((d for d in self.docs if d['path'].startswith('Module 3/3.2.P ')), key=lambda d: d['pages'][0]):
            if self.out(d) or d['path'] in [c['path'] for c in common]:
                continue
            code = '3.2.P.2' if d['ctd'].startswith('3.2.P.2.') else d['ctd']
            sub, fname = P_FILES[d['ctd']]
            attrs = {'3.2.P': product}
            if code.startswith('3.2.P.4'):
                attrs['3.2.P.4'] = {'excipient': E.get('excipient', 'all excipients')}
            leaf(d, code, f'm3/32-body-data/32p-drug-prod/{pslug}/{sub}', f'{fname}.pdf', self.title_of(d), attrs)
        for d in sorted((d for d in self.docs if d['path'].startswith('Module 3/') and d['ctd'] in ('3.2.A.1', '3.2.A.2', '3.2.A.3', '3.2.R', '3.3')),
                        key=lambda d: d['pages'][0]):
            if self.out(d):
                continue
            c = d['ctd']
            if c == '3.2.A.1':
                leaf(d, c, 'm3/32-body-data/32a-app/32a1-fac-equip', 'facilities-and-equipment.pdf', self.title_of(d), {'3.2.A.1': {'manufacturer': manuf}})
            elif c == '3.2.A.2':
                leaf(d, c, 'm3/32-body-data/32a-app/32a2-advent-agent', 'adventitious-agents.pdf', self.title_of(d),
                     {'3.2.A.2': {'product-name': product.get('product-name', ''), 'dosageform': product.get('dosageform', ''), 'manufacturer': manuf}})
            elif c == '3.2.A.3':
                leaf(d, c, 'm3/32-body-data/32a-app/32a3-excip', 'novel-excipients.pdf', self.title_of(d), {'3.2.A.3': {'excipient': E.get('excipient', 'all excipients')}})
            elif c == '3.2.R':
                leaf(d, c, 'm3/32-body-data/32r-reg-info', 'regional-information.pdf', self.title_of(d), {})
            else:
                leaf(d, c, 'm3/33-lit-ref', slug(re.sub(r'^\d(?:\.\d+)*\s+', '', d['title'])) + '.pdf', self.title_of(d), {})
        # Modules 4 and 5
        ind = E.get('indication', '')
        islug = E.get('indication_folder', slug(ind, 30) if ind else 'indication-1')
        from .ctdnames import order as ctd_order                            # Module 4 before Module 5, each in its CTD order
        for d in sorted((d for d in self.docs if d['path'].startswith(('Module 4/', 'Module 5/'))),
                        key=lambda d: (ctd_order(d['ctd']), d['pages'][0])):
            if self.out(d):
                continue
            c = d['ctd']
            folder = self.folders.get(c, f'm{c[0]}/{slug(c)}').replace('indication-1', islug)
            fname = Path(self.files[c]).name if c in self.files else slug(re.sub(r'^\d(?:\.\d+)*\s+', '', d['title'])) + '.pdf'
            attrs = {'5.3.5': {'indication': ind}} if c.startswith('5.3.5') else {}
            if c.startswith('5.3.5.') and c not in ('5.3.5.3',):
                folder += '/' + slug(re.sub(r'^\d(?:\.\d+)*\s+', '', d['title']), 30)        # one folder a study
                fname = slug(re.sub(r'^\d(?:\.\d+)*\s+', '', d['title']), 40) + '.pdf'
            leaf(d, c, folder, fname, self.title_of(d), attrs)
        # what the build stage wrote for a missing item of Modules 2–5 (build.py), at its heading — and the documents he placed
        # beside an item's own in the review (page_edits.json `extra`), the same way
        for b in (x for x in self.built + self.extra if not x['node'].startswith('1.') and not x.get('refused')):
            if b.get('given') and b['item'] in self.swap_at:      # his file took a received document's place (leaf): there it is
                continue
            c = b['node']
            folder = self.folders.get(c)
            if not folder and c in S_FILES:                # a heading within a substance's section (3.2.S.1.1…): where its received documents go
                folder = f'm3/32-body-data/32s-drug-sub/substance-1-manufacturer-1/{S_FILES[c][0]}'
            elif not folder and c in P_FILES:              # within the product's (3.2.P.3.1…): the same, as its received documents are
                folder, c = f'm3/32-body-data/32p-drug-prod/product-1/{P_FILES[c][0]}', '3.2.P.2' if c.startswith('3.2.P.2.') else c
            if not folder:
                (self.extra_out if b.get('extra') else self.built_out).append({'item': b['item'], 'node': c, 'why': 'no eCTD folder for this heading'})
                continue
            attrs = {}
            if c.startswith('3.2.S'):                    # a substance's own: in its folder, with its substance and manufacturer
                name = b.get('substance') or (order[0] if order else None)
                s = subst.get(name, {}) if name else {}
                own = f"m3/32-body-data/32s-drug-sub/{s.get('folder', slug(name or 'substance'))}"
                folder = own if c == '3.2.S' else folder.replace('m3/32-body-data/32s-drug-sub/substance-1-manufacturer-1', own)
                attrs = {'3.2.S': {'substance': s.get('substance', (name or '').lower()), 'manufacturer': maker(s)}}
            elif '/32p-drug-prod/' in folder:
                folder = folder.replace('product-1', pslug)
                attrs = {'3.2.P': product, **({'3.2.P.4': {'excipient': E.get('excipient', 'all excipients')}} if c.startswith('3.2.P.4') else {})}
            elif c == '2.3.P':
                attrs = {'2.3.P': product}
            folder, used = folder.replace('indication-1', islug), {(l['folder'], l['file']) for l in self.leaves}
            file, n = slug(b['title']) + '.pdf', 2
            while (folder, file) in used:                 # never two leaves at one place: the one there keeps its name
                file, n = numbered(slug(b['title']), n), n + 1
            self.add(c, folder, file, b['title'], Path(b['pdf']), attrs, [],
                     b.get('note') or 'written by the program for a missing item (build stage)', None)

    def shared_file(self, c, fname):
        m = re.search(r'Annexure\s+(\d+)(?:\s*\(part\s+(\d+)\s+of\s+\d+\))?', c['title'], re.I)
        if m:
            return f"{fname}-annex{m.group(1)}" + (f"-part{m.group(2)}" if m.group(2) else '') + '.pdf'
        return f'{fname}-{slug(c["title"], 30)}.pdf'

    # -- the Quality Overall Summary: pages copied from Module 3 replaced by a cross-reference
    def make_qos(self):
        from reportlab.platypus import Paragraph, Spacer
        groups = (self.w.load('repeats.json') or {}).get('identical_groups', [])
        where = {}
        for d in self.docs:
            for i, p in enumerate(d['pages']):
                where[p] = (d, i + 1)
        twin = {}
        for g in groups:
            m3 = sorted(p for p in g if p in where and where[p][0]['ctd'].startswith('3.'))
            for p in g:
                if m3 and p in where and where[p][0]['ctd'].startswith('2.3'):
                    twin[p] = m3[0]
        out = {}
        self.qos_runs = {}
        for d in self.docs:
            if not d['ctd'].startswith('2.3') or d['path'] in self.left_out:
                continue
            runs, cur = [], None
            for p in d['pages']:
                t = twin.get(p)
                if t is not None and cur and p == cur['q2'] + 1 and t == cur['m2'] + 1 and where[t][0]['path'] == where[cur['m1']][0]['path']:
                    cur['q2'], cur['m2'] = p, t
                    continue
                cur = {'q1': p, 'q2': p, 'm1': t, 'm2': t} if t is not None else None
                if cur:
                    runs.append(cur)
            runs = [r for r in runs if r['q2'] - r['q1'] + 1 >= 5]
            if not runs:
                continue
            self.qos_runs[d['path']] = runs
            src_path, _ = self.source_of(d)
            src = pikepdf.open(src_path)
            new = pikepdf.new()
            xref = {}
            a = d['pages'][0]
            name = re.sub(r'\s*\([^()]*\)$', '', Path(d['path']).stem)                # «2.3.S Zentorine bulk»
            for r in runs:
                md, i1 = where[r['m1']]
                i2 = where[r['m2']][1]
                tmp = self.gen / f"xref-{r['q1']}.pdf"
                at = self.planned_place(md)
                make_pdf(tmp, [Paragraph(f'{escape(name)} - cross-reference to Module 3', self.S['h']),
                               Paragraph(f"Pages {d['pages'].index(r['q1']) + 1} to {d['pages'].index(r['q2']) + 1} of the summary as first written reproduced "
                                         f"{r['q2'] - r['q1'] + 1} pages of Module 3, {escape(md['ctd'])} «{escape(self.title_of(md))}». They are not repeated here: "
                                         'the Quality Overall Summary summarises Module 3 and does not duplicate it (ICH M4Q).', self.S['n']),
                               Paragraph(f"See Module 3, {escape(md['ctd'])}: file {escape(at)}, pages {i1} to {i2}.", self.S['n']),
                               Spacer(1, 12), Paragraph('Page placed by the applicant in place of the reproduced pages.', self.S['s'])],
                         'Cross-reference', self._env().get('applicant', ''), 'eCTD publishing', day=self.today)
                xref[r['q1']] = (r, pikepdf.open(tmp))
            i = 0
            pages = d['pages']
            while i < len(pages):
                p = pages[i]
                if p in xref:
                    r, x = xref[p]
                    new.pages.extend(x.pages)
                    i = pages.index(r['q2']) + 1
                    continue
                new.pages.append(src.pages[i])
                i += 1
            with new.open_outline() as ol:
                ol.root.append(pikepdf.OutlineItem(name, 0))
            new.Root.PageMode = pikepdf.Name.UseOutlines
            dst = self.gen / ('qos-' + slug(Path(d['path']).stem) + '.pdf')
            new.save(dst)
            out[d['path']] = dst
        return out

    def planned_place(self, md):
        """Where a Module 3 document will sit in the sequence (its folder and file), for a cross-reference page."""
        subst = self.E.get('substances') or {}
        for name, s in subst.items():
            if md['path'].startswith(f'Module 3/3.2.S {name}/') and md['ctd'] in S_FILES:
                sub, fname = S_FILES[md['ctd']]
                return f"m3/32-body-data/32s-drug-sub/{s.get('folder', slug(name))}/{sub}/{fname}.pdf"
        if md['ctd'] in P_FILES:
            sub, fname = P_FILES[md['ctd']]
            pslug = self.E.get('product_folder', slug((self.dec.get('names') or {}).get('product') or 'product'))
            return f'm3/32-body-data/32p-drug-prod/{pslug}/{sub}/{fname}.pdf'
        return md['path']

    # -- Module 1 (EG)
    def build_m1(self):
        E = self.E
        env = self._env()
        self.make_tracking(env)
        self.m1.append(('m1-0-cover', None, '10-cover/cover.pdf', 'Cover letter for sequence ' + env['sequence'], self.gen / 'cover.pdf', None, None))
        self.m1.append(('m1-0-cover', None, '10-cover/tracking.pdf', 'Tracking table', self.gen / 'tracking.pdf', None, None))
        for p in self.pi:
            self.m1.append(('m1-3-1-spc-label-pl', {'xml:lang': p['lang'], 'type': p['type'], 'country': 'eg'},
                            f"13-pi/131-spclabelpl/{p['lang']}/{p['type']}.pdf", p['title'], Path(p['pdf']), None, None))
        over = {x['from']: x for x in (E.get('m1') or []) if x.get('from')}
        for d in sorted((d for d in self.docs if d['path'].startswith('Module 1')), key=lambda d: d['pages'][0]):
            if d['ctd'] not in EU_TO_EG:
                continue
            o = over.get(d['path'], {})
            if o.get('skip') or d['path'] in self.swapped:
                continue
            keep = parse_ranges(o['keep']) if o.get('keep') else [p for p in d['pages'] if not self.heading_only(p, d['ctd'], d['title'])]
            if not keep or self.statement_only({'pages': keep, 'ctd': d['ctd']}):
                continue
            el, href = EU_TO_EG[d['ctd']]
            self.m1.append((o.get('element', el), None, o.get('href', href), o.get('title', bare_title(self.title_of(d), d['ctd'])),
                            self.folder / d['path'], keep, d['path']))
        from ..writers.ectd32 import Profile32
        profile = Profile32(PROFILE_EG)
        rows = profile.m1
        self.eg_received(over, rows, profile)
        own = [x for x in self.built + self.extra if x['node'].startswith('1.') and not x.get('refused')]
        # several documents written or supplied under one title for one node (an item of each substance, or of each of its
        # makers): each says whose it is, in its title and in its file's name. One name left one file for all of them — the
        # last one's — and the others out of the sequence, their items missing (a real dossier, 13/12: the certificates of
        # analysis he supplied for two makers)
        same = {}
        for x in own:
            if not x.get('extra'):
                same[(x['node'], slug(x['title']))] = same.get((x['node'], slug(x['title'])), 0) + 1
        self.m1_slots = {}                                # a written or supplied document's place → its item (ctdzip.place)
        for b in own:
            row = rows.get(b['node'])
            if not row or not row.get('directory', '').startswith('m1/eg/'):
                (self.extra_out if b.get('extra') else self.built_out).append({'item': b['item'], 'node': b['node'], 'why': 'no EG Module 1 element for this node'})
                continue
            title, stem, whose = b['title'], slug(b['title']), (b.get('substance') or '').strip()
            if not b.get('extra') and same[(b['node'], stem)] > 1 and whose:
                title, stem = f'{title} - {whose}', slug(f'{whose} {title}')
            folder, n, used = row['directory'][len('m1/eg/'):], 2, {x[2] for x in self.m1}
            href = f'{folder}/{stem}.pdf'
            while href in used:                           # never at a place another document holds (the name within 64 letters)
                href, n = f'{folder}/{numbered(stem, n)}', n + 1
            if not b.get('extra'):
                self.m1_slots[href] = b['item']
            self.m1.append((row['element'], None, href, title, Path(b['pdf']), None, None))
        content = E.get('cover', {}).get('content') or self.default_content()
        self.make_cover(env, content)

    def eg_received(self, over, rows, profile=None):
        """A Module 1 received in Egypt's own layout («Module 1 - EG layout as received»): each document at the EG element of its
        EDA item (his dossier of 29/11: 29 documents were kept for reference only, so outside the eCTD and ctd.zip). What takes a
        document's place: what the build stage wrote or the owner supplied for the same requirement (a substance's own item only
        for itself), the cover letter and the product information the program writes, and Claude's «skip» (set_m1_leaf).
        A document Claude places at an EG node of its own (set_m1_leaf node) goes there, whatever its number says: EDA's
        leaflet item (1.1.9) holds the proposed leaflets the program writes again, and also the leaflets approved before, the
        reference product's and their translation, and the sources of their data — none of them the program's to replace (a
        real dossier, 13/12: nine such documents were left out of the sequence)."""
        eg = sorted((d for d in self.docs if d['path'].startswith('Module 1 - EG layout')), key=lambda d: d['pages'][0])
        self.eg_m1 = {'placed': [], 'out': []}
        if not eg:
            return
        if profile is None:
            from ..writers.ectd32 import Profile32
            profile = Profile32(PROFILE_EG)
        items = eda_m1(self.E)
        newer = {x.get('req') or str(x.get('item', '')).split('@')[0] for x in self.built if '@' not in str(x.get('item', ''))}
        used = {x[2] for x in self.m1}
        for d in eg:
            o = over.get(d['path'], {})
            why, place = None, (o.get('node') or '').strip()
            hit = eda_hit(items, d['ctd'], d['title'], rows)
            if o.get('skip'):
                why = 'left out by decision'
            elif d['path'] in self.swapped:
                why = SWAPPED
            elif place:
                why = m1_place_refused(profile, place)
            elif not hit:
                why = f"no EDA Module 1 item numbered {d['ctd']}"
            elif hit[0] in newer:
                why = f'{hit[0]}: the document written or supplied for it takes its place'
            elif hit[1] == '1.0':
                why = 'the cover letter the program writes takes its place'
            elif hit[1].startswith('1.3.1') and self.pi:
                why = 'the product information the program writes takes its place'
            keep = (parse_ranges(o['keep']) if o.get('keep') else
                    [p for p in d['pages'] if not self.heading_only(p, d['ctd'], d['title'])]) if not why else []
            if not why and (not keep or self.statement_only({'pages': keep, 'ctd': d['ctd']})):
                why = 'a heading or a statement only'
            if why:
                self.eg_m1['out'].append({'path': d['path'], 'ctd': d['ctd'], 'why': why})
                continue
            node = place or hit[1]
            row = rows[node]
            title = o.get('title') or bare_title(self.title_of(d), d['ctd']) or d['title']
            folder, stem = row['directory'][len('m1/eg/'):], slug(title)
            href, n = f'{folder}/{stem}.pdf', 2
            while href in used:                           # never at a place another document holds (the name within 64 letters)
                href, n = f'{folder}/{numbered(stem, n)}', n + 1
            used.add(href)
            self.m1.append((row['element'] if place else o.get('element', row['element']), None, href, title,
                            self.source_of(d)[0], keep, d['path']))
            self.eg_m1['placed'].append({'path': d['path'], 'ctd': d['ctd'], 'req': hit[0] if hit else None, 'node': node,
                                         **({'by': 'decision'} if place else {})})

    def default_content(self):
        mods = {}
        for l in self.leaves:
            mods.setdefault(l['code'][0], []).append(l['title'])
        out = ['Module 1 (EG): cover letter, tracking table' + (', proposed product information' if self.pi else '')]
        names = {'2': 'Module 2: summaries', '3': 'Module 3: quality data', '4': 'Module 4: nonclinical study reports', '5': 'Module 5: clinical study reports'}
        out += [names[m] for m in sorted(mods) if m in names]
        return out

    def make_tracking(self, env):
        from reportlab.lib.units import mm
        from reportlab.platypus import Paragraph, Spacer
        S = self.S
        rows = [['Sequence', 'Related sequence', 'Submission type', 'Submission unit', 'Description', 'Date', 'EDA tracking number'],
                [env['sequence'], env['related'], {'maa': 'maa - Marketing Authorisation Application', 'renewal': 'renewal - Renewal'}.get(env.get('submission_type'), env.get('submission_type', '')),
                 env.get('unit', ''), env.get('description', ''), self.today.strftime('%d/%m/%Y') + ' (prepared)', env.get('tracking') or 'to be given by EDA']]
        make_pdf(self.gen / 'tracking.pdf', [Paragraph('Tracking table', S['h']),
                                             Paragraph(escape(env.get('invented_name', '')) + ' - ' + escape(env.get('applicant', '')), S['n']), Spacer(1, 6),
                                             table(rows, [16 * mm, 16 * mm, 28 * mm, 16 * mm, 52 * mm, 20 * mm, 18 * mm], S)],
                 'Tracking table', env.get('applicant', ''), 'eCTD publishing', day=self.today)

    def make_cover(self, env, content):
        from reportlab.lib.units import mm
        from reportlab.platypus import Paragraph, Spacer
        S = self.S
        c = self.E.get('cover') or {}
        story = [Paragraph(self.today.strftime('%d %B %Y'), S['n']), Spacer(1, 4),
                 Paragraph('To: ' + escape(c.get('to', 'Egyptian Drug Authority (EDA)')), S['n']), Spacer(1, 4),
                 Paragraph('Subject: ' + c.get('subject_html', escape(c.get('subject', f"eCTD sequence {env['sequence']} - {env.get('description', '')}"))), S['n']),
                 Spacer(1, 6), Paragraph('Dear Sir / Madam,', S['n']),
                 Paragraph(escape(c.get('opening', f"Please find enclosed eCTD sequence {env['sequence']}. The sequence follows the ICH eCTD specification v3.2.2 and "
                                    'the EG Module 1 eCTD Specification (draft v1.0/2026, pending EDA final).'))
                           + " The application's universally unique identifier (UUID), the same in every sequence, is " + env.get('identifier', '') + '.', S['n'])]
        if c.get('product'):
            story += [Paragraph('Product', S['b']), table(c['product'], [55 * mm, 111 * mm], S, head=False)]
        story += [Spacer(1, 6), Paragraph('Content of this sequence', S['b'])]
        story += [Paragraph('• ' + escape(x), S['n']) for x in content]
        story += [Spacer(1, 10), Paragraph('Yours faithfully,', S['n']), Spacer(1, 26),
                  Paragraph('Name, title and signature of the authorised person of the applicant', S['s']),
                  Paragraph(escape(env.get('applicant', '')), S['n'])]
        make_pdf(self.gen / 'cover.pdf', story, 'Cover letter for sequence ' + env['sequence'], env.get('applicant', ''), 'eCTD publishing',
                 day=self.today)

    # -- writing
    def edit_for(self, key, src, n, href, pages=None):
        """His edit of the pages of a document about to be written (n: the pages placed of it, when not all), where it went, and
        (pages: those pages in the file received) which of them stay."""
        if key not in self.specs or not Path(src).is_file():
            return None
        s = self.spec_of(key, src, n if n is not None else self.count(src))
        if s is not None:
            self.edits_out[key]['hrefs'].append(href)
            if pages and len(pages) == (n if n is not None else self.count(src)):
                self.edits_out[key]['pages'] = [pages[i] for i in s['keep']]
        return s

    def put_pdf(self, src, dst, keep_pages=None, title=None, edit=None):
        dst.parent.mkdir(parents=True, exist_ok=True)
        pdf_in = pikepdf.open(src)
        turn = {}
        if edit is not None:      # his edit in the review: the pages he kept of those placed, in their order, each turned as he turned it
            base = list(keep_pages) if keep_pages is not None else list(range(len(pdf_in.pages)))
            kept = [base[i] for i in edit['keep']]
            turn = {base[int(k)]: a for k, a in (edit.get('rot') or {}).items()}
            if keep_pages is not None:
                keep_pages = kept
            else:
                gone = sorted(set(base) - set(kept), reverse=True)
                for i in gone:
                    del pdf_in.pages[i]
                if gone:
                    to_pages_kept(pdf_in)
                turn = {kept.index(i): a for i, a in turn.items() if i in kept}
        if keep_pages is not None:
            out = pikepdf.new()
            out.pages.extend(pdf_in.pages[i] for i in keep_pages)
            with out.open_outline() as ol:
                ol.root.append(pikepdf.OutlineItem(title or 'Document', 0))
            out.Root.PageMode = pikepdf.Name.UseOutlines
            turn = {keep_pages.index(i): a for i, a in turn.items() if i in keep_pages}
            pdf_in = out
        for i, a in turn.items():
            pdf_in.pages[i].rotate(a, relative=True)
        if title:
            pdf_in.docinfo['/Title'] = title
        with pdf_in.open_outline() as ol:
            has = len(ol.root) > 0
        if has:
            pdf_in.Root.PageMode = pikepdf.Name.UseOutlines
        elif '/PageMode' in pdf_in.Root:
            del pdf_in.Root['/PageMode']
        pdf_in.save(dst, linearize=True, min_version=EG_PDF, deterministic_id=True)     # the same pages, the same file (make_pdf)

    def rel(self, src):
        try:
            return Path(src).resolve().relative_to(Path(self.w.root).resolve()).as_posix()
        except ValueError:
            return str(src)

    def write(self):
        if self.out_root.exists():
            shutil.rmtree(self.out_root)
        if self.specs:                                    # a document of pages moved out of Module 1 that he took out whole: known
            self.leaves = [l for l in self.leaves if not self.gone(l['key'], l['source'], None, l['doc'])]      # only now
            self.m1 = [x for x in self.m1 if not self.gone(self.key_of(x[6], x[4]), x[4], x[5], x[6])]
        # each document written, by its place in the sequence: its key in his edits, its file and the pages placed of it before
        # any edit of his (ectd.json `docs`): what the driver reads a page he chose in the review against
        self.docs_map = {}
        m1_leaves = []
        for n, (el, pidoc, href, title, src, keep, path) in enumerate(self.m1, 1):
            title = xml_safe(title)
            dst = self.seq_dir / 'm1' / 'eg' / href
            idx = None
            if keep is not None:
                d = self.by_path[path]
                idx = [d['pages'].index(p) for p in keep]
            key = self.key_of(path, src)
            self.put_pdf(src, dst, idx, title, self.edit_for(key, src, len(idx) if idx is not None else None, 'm1/eg/' + href, keep))
            self.docs_map['m1/eg/' + href] = {'key': key, 'src': self.rel(src), 'n': len(idx) if idx is not None else self.count(src)}
            m1_leaves.append((el, pidoc, href, title, md5_file(dst), f'eg-m1-{n:02d}', str(src), keep))
        written = {}
        for n, l in enumerate(self.leaves, 1):
            rel = f"{l['folder']}/{l['file']}"
            if rel not in written:
                self.put_pdf(Path(l['source']), self.seq_dir / rel, title=l['title'],
                             edit=self.edit_for(l['key'], l['source'], None, rel, l['pages']))
                written[rel] = md5_file(self.seq_dir / rel)
                self.docs_map[rel] = {'key': l['key'], 'src': self.rel(l['source']), 'n': self.count(l['source'])}
            l['href'], l['md5'], l['id'] = rel, written[rel], f'ectd-{n:03d}'
        for sub in ('dtd', 'style'):
            (self.seq_dir / 'util' / sub).mkdir(parents=True, exist_ok=True)
            for f in (PROFILE_EG / 'util' / sub).iterdir():
                shutil.copyfile(f, self.seq_dir / 'util' / sub / f.name)
        self.write_regional(m1_leaves)
        self.write_index()
        return m1_leaves, written

    def write_regional(self, m1_leaves):
        e = self._env()
        x = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<!DOCTYPE eg-backbone SYSTEM "../../util/dtd/eg-regional.dtd">',
             '<?xml-stylesheet type="text/xsl" href="../../util/style/eg-regional.xsl"?>',
             '<eg-backbone xmlns:xlink="http://www.w3c.org/1999/xlink">',
             '  <eg-envelope>', '    <envelope country="eg">',
             f'      <identifier>{e.get("identifier", "")}</identifier>',
             f'      <submission type="{e.get("submission_type", "")}">', '        <procedure-tracking>',
             f'          <number>{escape(e.get("tracking", ""))}</number>', '        </procedure-tracking>', '      </submission>',
             f'      <submission-unit type="{e.get("unit", "")}"/>', f'      <applicant>{escape(e.get("applicant", ""))}</applicant>', '      <agency code="EG-EDA"/>',
             f'      <invented-name>{escape(e.get("invented_name", ""))}</invented-name>', f'      <registration type="{e.get("registration", "")}"/>',
             f'      <marketing type="{e.get("marketing", "")}"/>']
        x += [f'      <inn>{escape(i)}</inn>' for i in e.get('inn', [])]
        x += [f'      <sequence>{e["sequence"]}</sequence>', f'      <related-sequence>{e["related"]}</related-sequence>',
              f'      <submission-description>{escape(e.get("description", ""))}</submission-description>', '    </envelope>', '  </eg-envelope>', '  <m1-eg>']
        parents = {}
        for name, model in self.dtd.eg_model.items():
            for child in model:
                parents.setdefault(child, name)
        tree = {}
        for (el, pidoc, href, title, digest, lid, src, keep) in m1_leaves:
            path = [el]
            while parents.get(path[0]) and parents[path[0]] != 'm1-eg':
                path.insert(0, parents[path[0]])
            node = tree
            for p in path:
                node = node.setdefault(p, {})
            node.setdefault('__leaves__', []).append((pidoc, href, title, digest, lid))
        eg_model = self.dtd.eg_model

        def emit(name, node, ind):
            out = [f'{ind}<{name}>']
            pis = {}
            for (pidoc, href, title, digest, lid) in node.get('__leaves__', []):
                leaf = (f'{ind}  <leaf ID="{lid}" operation="new" checksum="{digest}" checksum-type="md5" xlink:href="{href}">\n'
                        f'{ind}    <title>{escape(title)}</title>\n{ind}  </leaf>')
                if pidoc:
                    pis.setdefault((pidoc['xml:lang'], pidoc['type']), []).append(
                        leaf.replace('\n' + ind, '\n' + ind + '  ').replace(ind + '  <leaf', ind + '    <leaf', 1))
                else:
                    out.append(leaf)
            for (lang, typ), ls in pis.items():
                out.append(f'{ind}  <pi-doc xml:lang="{lang}" type="{typ}" country="eg">')
                out += ls
                out.append(f'{ind}  </pi-doc>')
            order = eg_model.get(name, [])
            for child in sorted([k for k in node if k != '__leaves__'], key=lambda c: order.index(c) if c in order else 999):
                out += emit(child, node[child], ind + '  ')
            out.append(f'{ind}</{name}>')
            return out
        order = eg_model['m1-eg']
        for child in sorted(tree, key=lambda c: order.index(c)):
            x += emit(child, tree[child], '    ')
        x += ['  </m1-eg>', '</eg-backbone>']
        p = self.seq_dir / 'm1' / 'eg' / 'eg-regional.xml'
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text('\n'.join(x) + '\n', encoding='utf-8')

    def write_index(self):
        dtd = self.dtd
        root = {}
        for l in self.leaves:
            node = root
            for c in dtd.chain(l['code']):
                el = dtd.elem(c)
                attrs = {k: v for k, v in l['attrs'].get(c, {}).items() if k in dtd.attlist.get(el, set())}
                key = (el, tuple(sorted(attrs.items())))
                node = node.setdefault(key, {})
            node.setdefault('__leaves__', []).append(l)

        def emit(key, node, ind):
            el, attrs = key
            a = ''.join(f' {k}={quoteattr(v)}' for k, v in attrs)
            out = [f'{ind}<{el}{a}>']
            for l in node.get('__leaves__', []):
                out.append(f'{ind}  <leaf ID="{l["id"]}" operation="new" checksum="{l["md5"]}" checksum-type="md5" xlink:href="{l["href"]}">')
                out.append(f'{ind}    <title>{escape(l["title"])}</title>')
                out.append(f'{ind}  </leaf>')
            order = dtd.model.get(el, [])
            kids = [k for k in node if k != '__leaves__']
            kids.sort(key=lambda k: order.index(k[0]) if k[0] in order else 999)
            for k in kids:
                out += emit(k, node[k], ind + '  ')
            out.append(f'{ind}</{el}>')
            return out
        reg = self.seq_dir / 'm1' / 'eg' / 'eg-regional.xml'
        x = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<?xml-stylesheet type="text/xsl" href="util/style/ectd-2-0.xsl"?>',
             '<!DOCTYPE ectd:ectd SYSTEM "util/dtd/ich-ectd-3-2.dtd">',
             '<ectd:ectd xmlns:ectd="http://www.ich.org/ectd" xmlns:xlink="http://www.w3c.org/1999/xlink">',
             '  <m1-administrative-information-and-prescribing-information>',
             f'    <leaf ID="eg-regional" operation="new" checksum="{md5_file(reg)}" checksum-type="md5" xlink:href="m1/eg/eg-regional.xml">',
             '      <title>EG Module 1</title>', '    </leaf>', '  </m1-administrative-information-and-prescribing-information>']
        order = dtd.model['ectd:ectd']
        for k in sorted(root, key=lambda k: order.index(k[0])):
            x += emit(k, root[k], '  ')
        x.append('</ectd:ectd>')
        p = self.seq_dir / 'index.xml'
        p.write_text('\n'.join(x) + '\n', encoding='utf-8')
        (self.seq_dir / 'index-md5.txt').write_text(md5_file(p), encoding='ascii')


def global_check(w, seq_dir):
    """The check for any country (validators/global_ectd.py) on this sequence: ICH's layer, then the region's own criteria; the
    whole result in global.json, its counts in ectd.json. A failure of the check itself is said, never fatal to the sequence."""
    try:
        from ..validators import global_ectd
        res = global_ectd.validate(seq_dir)
    except Exception as ex:                                   # the sequence stands: the check's own fault is said, kept and shown
        say(f'تعذّر الفحص العالمي للتسلسل: {type(ex).__name__}: {ex}')
        return {'ok': None, 'error': f'{type(ex).__name__}: {ex}'}
    w.save('global.json', res)
    counts = {}
    for name, layer in (res.get('layers') or {}).items():
        c = layer.get('counts') or {}
        counts[name] = {'ok': layer.get('ok'), 'pass': c.get('pass', 0), 'fail': c.get('fail', 0), 'warn': c.get('warn', 0)}
    en, ar = global_ectd.note(res)
    say(f"الفحص العالمي ({res.get('authority')}): " + ' · '.join(f"{k}: {'مطابق' if v['ok'] else 'غير مطابق'} ({v['fail']} راسبة)"
                                                            for k, v in counts.items()))
    return {'ok': res.get('ok'), 'region': res.get('region'), 'authority': res.get('authority'), 'criteria': res.get('criteria'),
            'layers': counts, 'note': {'en': en, 'ar': ar}}


def run(work):
    w = work if isinstance(work, Work) else Work(work)
    b = Builder(w)
    env = b._env()
    need = [k for k in ('identifier', 'submission_type', 'unit', 'applicant', 'invented_name', 'registration', 'marketing') if not env.get(k)]
    if need:
        raise SystemExit('بيانات الغلاف (envelope) ناقصة في dossier.json → ectd.envelope: ' + ', '.join(need))
    b.gen.mkdir(parents=True, exist_ok=True)
    say('المستندات المتروكة من التسلسل، ثم الأوراق في Modules 2–5')
    b.decide_left_out()
    b.build_leaves()
    b.take_out()                                         # a document he took out of its item in the review
    say('Module 1 المصرية')
    b.build_m1()
    b.take_out(m1=True)
    say(f'كتابة التسلسل {env["sequence"]}')
    m1_leaves, written = b.write()
    say('التحقق من التسلسل')
    results = validate.validate(b.seq_dir, PROFILE_EG, header=b.header)
    pf = [r for r in results if r['kind'] == 'P/F']
    bp = [r for r in results if r['kind'] == 'BP']
    rec = {'sequence': str(b.seq_dir), 'envelope': env, 'leaves': b.leaves, 'm1': m1_leaves, 'left_out': b.left_out,
           'qos_runs': getattr(b, 'qos_runs', {}), 'files': len(written) + len(m1_leaves),
           'bytes': sum(p.stat().st_size for p in b.seq_dir.rglob('*') if p.is_file()),
           'validation': {'pf_pass': sum(r['ok'] for r in pf), 'pf_fail': sum(not r['ok'] for r in pf),
                          'bp_met': sum(r['ok'] for r in bp), 'bp_not': sum(not r['ok'] for r in bp)}}
    out_items = {x['item'] for x in b.built_out}
    rec['built'] = [x['item'] for x in b.built if x['item'] not in out_items]
    rec['built_out'] = b.built_out
    rec['eg_m1'] = getattr(b, 'eg_m1', {'placed': [], 'out': []})
    rec['m1_slots'] = {h: i for h, i in getattr(b, 'm1_slots', {}).items() if any(x[2] == h for x in m1_leaves)}
    rec['page_edits'] = b.edits_out                      # his own edits in the review: each applied (where), or refused and why
    rec['extra_out'] = b.extra_out                       # a document he placed beside an item's own that could not be placed
    rec['docs'] = b.docs_map                             # each document by its place: its key in his edits, its file, its pages
    rec['page_edits_in'] = b.pe_in or None               # his edits as this sequence was made with them
    rec['global'] = global_check(w, b.seq_dir)
    w.save('ectd.json', rec)
    w.save('validation.json', results)
    v = rec['validation']
    say(f"{len(b.leaves)} ورقة في Modules 2–5 · {len(m1_leaves)} في Module 1 · {rec['files']} ملفًا · "
        f"قواعد النجاح/الرسوب: {v['pf_pass']} ناجحة و{v['pf_fail']} راسبة · أفضل الممارسات: {v['bp_met']} متحققة و{v['bp_not']} غير متحققة")
    return rec
