#!/usr/bin/env python3
"""The one model of a dossier — step 1 of the new design (apps/dossier-builder-v2/docs/redesign-2026-12.md §3, §5, §11).

One record that every screen and every output will read, made from what the engine wrote in the dossier's work folder. The
engine and its work folder are not changed: this layer calls the engine's own functions as they are and reads its files.

- the case: country, authority, application, product — each value with where it comes from;
- the requirements: the authority's list for this case as the engine resolves it (its rule pack and conditions: the one
  knowledge source), each with its level and condition, its reference in the library (the guideline, its version and the date
  it took effect), the documents the engine places in it, and its state — present and sound, present with a problem, missing,
  optional and not given, made at the export, not applicable;
- the documents: every document of the dossier (received, corrected, written by the program, the product information, the
  ones he supplied), its pages in what was received, its reading (kind, number, issuer, dates, language) and its technical check;
- every page received: in which document, or left out and why, or the same as other pages;
- the facts: one value (shelf life, re-test period, storage, the quantity of each component) with every place that states it;
  two places that disagree become a question;
- the decisions: what was decided, by whom (the program's rules, Claude, or him), and on what;
- the parties: who issues what is missing, and the letter to each;
- readiness on three levels: technically sound (the eCTD check), administratively complete (the authority's list),
  scientifically sound (the review as the authority's assessor reads it).

Writes model.json in the work folder and the report report/model-report.{html,pdf,docx}, in formal Arabic.

  python3 desk/model.py <work> [--country XX] [--no-report]
"""
import argparse
import contextlib
import datetime
import hashlib
import io
import json
import re
import shutil
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parent
ENGINE = APP / 'engine'
KNOWLEDGE = APP.parent / 'dossier-builder-v2' / 'knowledge'
PROGRAM = HERE / 'program.json'
LEAD = HERE / 'lead-times.yaml'                 # how long each kind of document takes to come: estimates, his to correct
sys.path.insert(0, str(ENGINE))
sys.path.insert(0, str(HERE))

from dossier_engine import arabic, conditions, extract, vocab, yamlfast  # noqa: E402
from dossier_engine.combined import common, ebox  # noqa: E402
from dossier_engine.combined.checks import MASS, QTY, STOP, Checker  # noqa: E402
from dossier_engine.combined.build import LATER, NOT_WRITTEN, _gen_kind  # noqa: E402
from dossier_engine.combined.common import Work, parse_ranges, pdftext, ranges  # noqa: E402
from dossier_engine.generate import draft  # noqa: E402
from dossier_engine.resolver import OWNER  # noqa: E402

import changes as CH  # noqa: E402   desk/changes.py: what changed since the last whole model

VERSION = 1

STATES = ('present', 'issue', 'missing', 'optional', 'auto', 'not_applicable')
STATE_AR = {'present': 'موجود سليم', 'issue': 'موجود وفيه مشكلة', 'missing': 'ناقص', 'optional': 'اختياري لم يُقدَّم',
            'auto': 'يُبنى عند التصدير', 'not_applicable': 'لا ينطبق'}
LEVEL_AR = {'R': 'مطلوب', 'O': 'اختياري', 'NR': 'غير مطلوب في هذه الحالة', 'NA': 'لا ينطبق'}
SEV = ('critical', 'major', 'minor', 'note')
SEV_AR = {'critical': 'حرجة', 'major': 'مهمة', 'minor': 'شكلية', 'note': 'ملاحظة'}
ORIGIN_AR = {'received': 'وارد', 'corrected': 'وارد، وصُحِّحت نسخته', 'product_information': 'معلومات المستحضر، كتبها البرنامج',
             'written': 'كتبه البرنامج', 'supplied': 'قدّمتَه أنت', 'moved': 'صفحات نقلتَها إليه من مستند آخر',
             'added': 'أضفتَه أنت بجانب مستنداته'}
OWNER_AR = {'program': 'البرنامج بقواعده', 'claude': 'Claude', 'you': 'أنت'}
REG_AR = {'local': 'تصنيع محلي', 'toll': 'تصنيع لدى الغير', 'f-toll': 'تصنيع لدى الغير (f-toll)', 'under-license': 'تصنيع بترخيص',
          'imported-finished': 'مستورد تام الصنع', 'imported-bulk': 'مستورد سائب'}
SUBMISSION_AR = {'maa': 'طلب تسجيل جديد', 'renewal': 'طلب إعادة تسجيل (تجديد التسجيل)'}
MARKETING_AR = {'local': 'السوق المحلية', 'export': 'التصدير'}
TASK_AR = {'documents': 'المستندات والتقسيم', 'product': 'بيانات المنتج والطلب', 'pi': 'معلومات المستحضر', 'review': 'المراجعة',
           'sequence': 'تسلسل eCTD'}
KIND_AR = {'company': 'الشركة', 'authority': 'الجهة الرقابية', 'api': 'مصنّع المادة الفعالة', 'other': 'جهات أخرى'}
VERDICT_AR = {'ready': 'جاهز', 'ready_with_risks': 'جاهز مع مخاطر (جولة استيفاء متوقعة)', 'not_ready': 'غير جاهز'}
BUILD_AR = {'to do': 'يكتبه البرنامج', 'built': 'كتبه البرنامج', 'cannot': 'لا يكتبه البرنامج: يُطلب من مُصدره', 'later': 'يُكتب لاحقًا'}
# the first assessment of each item (his words of 1/12: «هتقول عندي، لو معندكش هتقول أنا هعمله أو لازم توفره»), in the program's words
TRI = ('have', 'make', 'provide', 'exempt', 'optional')
TRI_AR = {'have': 'موجود في الملف', 'make': 'يُعِدّه البرنامج', 'provide': 'يلزم أن توفّره', 'exempt': 'مُعفى منه في هذه الحالة',
          'optional': 'اختياري'}
CLASS_AR = {'human': 'مستحضر بشري غير حيوي', 'biological': 'مستحضر حيوي'}
BIO_AR = {'vaccine': 'لقاح', 'plasma_derived': 'مشتق من البلازما', 'recombinant': 'تقنية حيوية', 'biosimilar': 'مثيل حيوي',
          'other': 'منتج حيوي آخر'}
TYPE_KEYS = ('country', 'submission_type', 'product_class', 'registration', 'marketing', 'dosage_form')   # what decides the list
for _noun, _forms in (('شهر', ('شهر', 'شهران', 'أشهر', 'شهرًا')), ('بند', ('بند', 'بندان', 'بنود', 'بندًا')),
                      ('حقيقة', ('حقيقة', 'حقيقتان', 'حقائق', 'حقيقةً')), ('تعارض', ('تعارض', 'تعارضان', 'تعارضات', 'تعارضًا')),
                      ('جهة', ('جهة', 'جهتان', 'جهات', 'جهةً')), ('سؤال', ('سؤال', 'سؤالان', 'أسئلة', 'سؤالًا')),
                      ('يوم', ('يوم', 'يومان', 'أيام', 'يومًا'))):
    common.NOUNS.setdefault(_noun, _forms)       # the engine's counting in formal Arabic, for the nouns this report counts too
count = common.count

SPLIT_VERB = re.compile(r'(?<![ء-ي])([يت])\s+(?=(?:حفظ|خزن))')     # «ي حفظ»: a verb poppler cut after its first letter
PAGE_REF = re.compile(r'ص\s*(\d+(?:\s*[–-]\s*\d+)?(?:\s*[,،]\s*\d+(?:\s*[–-]\s*\d+)?)*)')
AR_LETTER = re.compile(r'[ء-ي]')
LATIN = re.compile(r'[A-Za-z]')

# ---- the facts read from the pages: (key, name, patterns, CTD sections read (None: all), sections left out)
YEARS_AR = {'سنة': 1, 'سنة واحدة': 1, 'سنتان': 2, 'سنتين': 2, 'عامان': 2, 'عامين': 2, 'ثلاث سنوات': 3, 'ثلاثة أعوام': 3,
            'أربع سنوات': 4, 'خمس سنوات': 5}
PERIOD_EN = r'(\d{1,3})\s*(months?|years?)\b'
PERIOD_AR = r'(\d{1,3})\s*(شهر[اًا]?|شهور|أشهر|سنة|سنوات|عام|أعوام)'
WORDS_AR = '(' + '|'.join(sorted(YEARS_AR, key=len, reverse=True)) + ')'
FACTS = (
    ('shelf_life', 'مدة صلاحية المستحضر',
     (re.compile(r'shelf[\s-]*life\b(?!\s*spec)[^.;]{0,60}?\b' + PERIOD_EN, re.I),
      re.compile(r'\b' + PERIOD_EN + r'\s+from\s+(?:the\s+)?date\s+of\s+manufactur', re.I),
      re.compile(r'(?:مدة\s+)?(?:ال)?صلاحية[^.؛]{0,40}?' + PERIOD_AR),
      re.compile(r'(?:مدة\s+)?(?:ال)?صلاحية[^.؛\d]{0,40}?' + WORDS_AR)),
     None, ('3.2.S', '2.3.S', '3.2.P.2', '3.2.P.5', '3.2.P.8.2', '3.2.P.8.3')),
    ('retest_period', 'فترة إعادة الفحص للمادة الفعالة',
     (re.compile(r're[\s-]*test\s+(?:period|date|interval)\b[^.;]{0,60}?\b' + PERIOD_EN, re.I),
      re.compile(r'(?:فترة|مدة)\s+إعادة\s+(?:الفحص|الاختبار)[^.؛]{0,40}?' + PERIOD_AR)),
     None, ('3.2.P', '2.3.P')),
    ('storage', 'أعلى درجة حرارة لتخزين المستحضر',
     (re.compile(r'(?:store|storage|stored|keep)\b[^.;]{0,60}?(?:below|not\s+(?:exceeding|above)|at\s+or\s+below|up\s+to|under|≤|<)\s*'
                 r'(\d{1,2})\s*(?:°|º|o)?\s*C\b', re.I),
      re.compile(r'do\s+not\s+store\s+above\s*(\d{1,2})\s*(?:°|º|o)?\s*C\b', re.I),
      re.compile(r'(?:يحفظ|تحفظ|يخزن|تخزن)[^.؛]{0,60}?(?:أقل\s+من|لا\s+تزيد\s+عن|لا\s+تزيد\s+على|لا\s+تتجاوز|دون|تحت)\s*[.,]?\s*(\d{1,2})')),
     None, ('3.2.S', '2.3.S')),
)
# Whose shelf life or storage a sentence states: a material of the process (a saline, a buffer, a medium, an intermediate, the bulk
# …) or the product. His vaccine (7/12): «Although 0.02 % Thiomersal saline solution was found to be stable till the end of 8th
# month, the shelf life of 4 month shall be assigned…» (3.2.P.3.5 and 2.3.P) was read as the vaccine's shelf life, against its
# 24 months: a conflict that is not one, on the product information the program wrote. The subject is the material or the
# product named last before the period in the sentence (in it, too), else the first one named after it.
MATERIAL = re.compile(r'\b(?:(?:intermediate|bulk)\s+products?|bulk\s+(?:[A-Za-z-]+\s+){0,2}vaccines?|final\s+bulk|'
                      r'saline|buffers?|media|medium|reagents?|intermediates?|bulks?|concentrates?|(?:master|working)\s+seed|'
                      r'seed\s+lots?|harvests?|cultures?|stock\s+solutions?|standard\s+solutions?|reference\s+(?:standards?|solutions?)|'
                      r'working\s+standards?|mobile\s+phases?|diluents?|adjuvants?|toxoids?|antigens?|cell\s+banks?|resins?|columns?|'
                      r'excipients?|raw\s+materials?|starting\s+materials?|drug\s+substances?|active\s+substances?)\b'
                      r'|المحلول\s+الملحي|محلول\s+ملحي|المادة\s+الوسيطة|المنتج\s+السائب|المادة\s+الخام|المادة\s+الفعالة', re.I)
PRODUCT_WORD = re.compile(r'\b(?:vaccines?|products?|finished|formulations?|tablets?|capsules?|injections?|suspensions?|syrups?|'
                          r'vials?|ampou?les?|creams?|ointments?|drops|powders?|emulsions?|sachets?|infusions?|solutions?\s+for)\b'
                          r'|المستحضر|اللقاح|المنتج\s+النهائي|الدواء', re.I)
SENTENCE_END = re.compile(r'(?<!\d)[.;!?؛]|[.;!?](?!\d)')       # «0.02 %» is a number, not the end of a sentence


def of_a_material(t, m):
    """A shelf life or a storage condition read at match `m` of text `t` that a material of the process has, not the product."""
    start = max((e.end() for e in SENTENCE_END.finditer(t, max(0, m.start() - 400), m.start())), default=max(0, m.start() - 400))
    nxt = SENTENCE_END.search(t, m.end())
    end = min(nxt.start() if nxt else len(t), m.end() + 200)
    named = [(x.start(), bool(MATERIAL.fullmatch(x.group(0)))) for x in re.finditer(f'{MATERIAL.pattern}|{PRODUCT_WORD.pattern}',
                                                                                     t[start:m.end()], re.I)]
    if named:
        return named[-1][1]
    after = re.search(f'{MATERIAL.pattern}|{PRODUCT_WORD.pattern}', t[m.end():end], re.I)
    return bool(after and MATERIAL.fullmatch(after.group(0)))


# the documents that state the composition of the unit: the quantity of each component is read in them and compared with 3.2.P.1
IDENTITY = ('1.3', '1.2.1', '1.2.8', '2.2', '2.3', '3.2.P.1')
READ_PAGES = 12                 # a document is read for its kind, number, issuer and dates on its first pages, as extract.read_text does
DATED = {'gmp', 'cpp', 'cep', 'licence', 'pricing', 'import', 'factory', 'commercial', 'poa', 'loa', 'contract', 'variation'}
#        the kinds of document whose «valid until» is the document's own (a certificate of analysis gives its batch's)


def rel(w, p):
    """A path in the work folder as the model keeps it: from the folder, never the machine's own path."""
    if not p:
        return None
    p = Path(p)
    try:
        return str(p.resolve().relative_to(w.root))
    except ValueError:
        return p.name


def norm(t):
    """A page's text as the facts are read in it: the engine's Arabic preparation (bidi marks and diacritics out, digits in ASCII),
    a verb poppler cut after its first letter mended, one space between words."""
    return ' '.join(SPLIT_VERB.sub(r'\1', arabic.prepare(t or '')).split())


def owner_of(by):
    return 'claude' if by in ('session', 'claude', 'api', None, '') else 'you' if by in ('owner', 'you', 'person') else str(by)


def program_now():
    try:
        return json.loads(PROGRAM.read_text(encoding='utf-8')).get('n')
    except (OSError, ValueError):
        return None


def worst(sevs):
    s = [x for x in sevs if x in SEV]
    return min(s, key=SEV.index) if s else None


# ---------------------------------------------------------------------------------------------------------- the knowledge source
class Library:
    """The library of the knowledge (apps/dossier-builder-v2/knowledge): each requirement's record — the rule pack's item by
    its library id — with its citations, and each cited source with its code, version, dates and status."""

    def __init__(self, root=KNOWLEDGE):
        self.records, self.sources, self.ok = {}, {}, root.exists()
        if not self.ok:
            return
        for f in sorted((root / 'requirements').glob('*.yaml')):
            for r in yamlfast.load(f.read_text(encoding='utf-8')) or []:
                self.records[r['id']] = r
        for s in yamlfast.load((root / 'sources.yaml').read_text(encoding='utf-8')) or []:
            self.sources[s['id']] = s

    def reference(self, lid):
        """[{code, version, title, at, issued, effective, status, url, checked}] for the record's citations."""
        r = self.records.get(lid) or {}
        out = []
        for c in r.get('cite') or []:
            s = self.sources.get(c.get('src')) or {}
            out.append({'source': c.get('src'), 'code': s.get('code'), 'version': s.get('version'),
                        'title': (s.get('title') or {}).get('ar') or (s.get('title') or {}).get('en'), 'at': c.get('at'),
                        'issued': s.get('issued'), 'effective': s.get('effective'), 'status': c.get('status') or s.get('status'),
                        'url': s.get('url'), 'checked': ((s.get('latest') or {}).get('on') or (s.get('checked') or {}).get('on'))})
        return out

    def record_status(self, lid):
        return (self.records.get(lid) or {}).get('status')


# ------------------------------------------------------------------------------------------------------------------- the case
def country_of(w, given=None):
    E = w.decisions().get('ectd') or {}
    if given:
        return given.upper(), 'you'
    if E.get('country'):
        return E['country'].upper(), 'claude'
    if (w.load('country.json', {}) or {}).get('code'):
        return w.load('country.json')['code'].upper(), 'you'
    return 'EG', 'program'


def case_of(w, made, country, chose):
    dec = w.decisions()
    E = dec.get('ectd') or {}
    env = E.get('envelope') or {}
    prod = E.get('product') or {}
    tasks = (w.load('decide.json', {}) or {}).get('tasks') or {}
    by = owner_of((tasks.get('product') or {}).get('by'))
    decided = {'kind': 'decision', 'by': by, 'task': 'product'}
    pk = made['pk']
    name = pk.authority.get('name') if isinstance(pk.authority.get('name'), dict) else {}
    values = []

    def add(key, label, value, source, code=None):
        if value not in (None, '', []):
            values.append({'key': key, 'label': label, 'value': value, 'code': code, 'source': source})

    named = next((c.get('ar') for c in vocab.countries() if c.get('code') == country), None)
    add('country', 'الدولة', f'{named} ({country})' if named else country, {'kind': 'choice', 'by': chose})
    add('authority', 'الجهة الرقابية', name.get('ar') or name.get('en') or made['meta']['id'], {'kind': 'pack', 'by': 'program'})
    add('pack', 'قواعد الجهة (حزمة القواعد)', made['meta']['id'], {'kind': 'pack', 'by': 'program'})
    st = env.get('submission_type')
    add('submission_type', 'نوع الطلب', SUBMISSION_AR.get(st, st), decided, st)
    pc = E.get('product_class') or {}
    if pc.get('class'):
        add('product_class', 'نوع المستحضر', CLASS_AR.get(pc['class'], pc['class'])
            + (f" — {BIO_AR.get(pc.get('bio_type'), pc.get('bio_type'))}" if pc.get('bio_type') else ''), decided)
    add('registration', 'نوع التسجيل', REG_AR.get(env.get('registration'), env.get('registration')), decided, env.get('registration'))
    add('marketing', 'التسويق', MARKETING_AR.get(env.get('marketing'), env.get('marketing')), decided, env.get('marketing'))
    add('applicant', 'المتقدم', env.get('applicant'), decided)
    add('invented_name', 'الاسم التجاري', env.get('invented_name') or prod.get('product-name'), decided)
    add('product', 'المنتج', (dec.get('names') or {}).get('product'), decided)
    add('inn', 'المادة الفعالة (الاسم الدولي)', '، '.join(env.get('inn') or []), decided)
    add('dosage_form', 'الشكل الصيدلي', prod.get('dosageform'), decided)
    add('manufacturer', 'مصنّع المستحضر', prod.get('manufacturer') or E.get('manufacturer'), decided)
    for s, v in (E.get('substances') or {}).items():
        add(f'substance:{s}', f'مصنّع المادة الفعالة «{s}»', (v or {}).get('manufacturer') if isinstance(v, dict) else None, decided)
    add('indication', 'دواعي الاستعمال', E.get('indication'), decided)
    add('sequence', 'التسلسل', env.get('sequence'), decided)
    formats = ['CTD'] + (['eCTD 3.2.2', 'eCTD 4.0'] if country == 'EG' else [])
    add('formats', 'المخرجات', '، '.join(formats), {'kind': 'pack', 'by': 'program'})
    return {'country': country, 'authority': {'id': made['meta']['id'], 'name': name}, 'pack': made['meta']['id'],
            'product': (dec.get('names') or {}).get('product') or env.get('invented_name'), 'values': values}


# ------------------------------------------------------------------------------------------------------------------ the pages
def pages_of(w):
    """Every received page: in which document, left out and why, or the same as other pages; none without a place."""
    plan = w.load('plan.json', {}) or {}
    total = len(w.load('read/pages.json', []) or []) or len(w.pages_text())
    where = {}
    for d in plan.get('docs') or []:
        for p in d['pages']:
            where.setdefault(p, ('document', d['path']))
    for r in plan.get('removed') or []:
        where.setdefault(r['page'], ('left_out', r.get('why') or ''))
    blocks = []
    for b in (w.load('repeats.json', {}) or {}).get('dropped') or []:
        same = b.get('same_as') or []
        blocks.append({'pages': ranges(range(b['from'], b['to'] + 1)), 'same_as': ranges(range(same[0], same[1] + 1)) if len(same) == 2 else '',
                       'title': b.get('title'), 'same_as_title': b.get('same_as_title')})
        for p in range(b['from'], b['to'] + 1):
            where.setdefault(p, ('repeated', ranges(range(same[0], same[1] + 1)) if len(same) == 2 else ''))
    titled = {d['path']: d['title'] for d in plan.get('docs') or []}
    runs = []
    for p in range(1, total + 1):
        k = where.get(p, ('none', ''))
        if runs and runs[-1]['key'] == k and runs[-1]['to'] == p - 1:
            runs[-1]['to'] = p
        else:
            runs.append({'key': k, 'from': p, 'to': p})
    kinds = defaultdict(int)
    for p in range(1, total + 1):
        kinds[where.get(p, ('none',))[0]] += 1
    return {'total': total, 'in_documents': kinds['document'], 'left_out': kinds['left_out'], 'repeated': kinds['repeated'],
            'without_place': [p for p in range(1, total + 1) if p not in where],
            'map': [{'pages': ranges(range(r['from'], r['to'] + 1)), 'kind': r['key'][0],
                     'what': titled.get(r['key'][1], r['key'][1]) if r['key'][0] == 'document' else r['key'][1]} for r in runs],
            'repeated_blocks': blocks,
            'files': [{'name': f.get('keep_as') or f.get('name'), 'kind': f.get('kind'), 'bytes': f.get('size'), 'pages': f.get('pages'),
                       'from': f.get('from'), 'to': f.get('to')} for f in w.load('read/files.json', []) or []]}


# -------------------------------------------------------------------------------------------------------------- the documents
def language(text):
    a, l = len(AR_LETTER.findall(text or '')), len(LATIN.findall(text or ''))
    if not a and not l:
        return None
    return 'ar' if a > 2 * l else 'en' if l > 2 * a else 'ar+en'


def reading(name, text):
    """The engine's rules' reading of the document (extract.py): its kind, number, issuer and dates."""
    if not (text or '').strip():
        return {}
    kind = extract.content_kind(text)
    f = extract.fields_for(kind, name, text)
    d = f.get('document') or {}
    out = {k: d.get(k) for k in ('kind', 'number', 'issuer', 'issued', 'valid_until') if d.get(k)}
    out['language'] = language(text)
    return out


# What the submitted file holds, once step 9 has made it: a document outside it — the received Module 1 in the EU layout kept for
# reference beside Egypt's (split.py), a table of contents the XML replaces, a page that says only «Not applicable» (EG-BP-E24), a
# received document the program wrote again or his file took the place of, Claude's word at step 7 — is not what the authority
# reads, and its notes are not its item's (his order of 7/12: the review shows the real notes). A document given since is not in it yet.
PACKAGE_FROM = ('plan.json', 'fixed.json', 'built.json')   # what the electronic file is made from: written since, it is not this file's
REFERENCE = 'Module 1 - EU layout as received (for reference)/'      # split.py: the folder of the EU layout's Module 1, as received
OUT_ONLY = 'في مستندات خارج الملف المقدَّم وحدها.'           # a conflict no document of the submitted file holds
GENERATED = 'Tool (generated)'                             # the library's word for an item the program makes at export (produced_by)
OUT_AR = (
    (r'^table of contents: the eCTD XML replaces it$', 'فهرس: يحل محله ملف XML في الملف الإلكتروني'),
    (r'^«(.+)» only$', r'لا يضم إلا «\1»، فلا يُقدَّم في الملف الإلكتروني (دليل الهيئة EG-BP-E24)'),
    (r'^empty \(«-+»\)$', 'فارغ («----»)، فلا يُقدَّم في الملف الإلكتروني (دليل الهيئة EG-BP-E24)'),
    (r'^a heading only$', 'عنوان فقط بلا محتوى'),
    (r'^written again by the program: the received one is not valid as it is$', 'كتبه البرنامج من جديد: الوارد لا يصلح كما هو'),
    (r'^his own document, supplied for its item, takes its place$', 'حلّ محله ملف قدّمتَه لبنده'),
    (r'^taken out of its item by the owner in the review$', 'أخرجتَه من بنده في المراجعة'),
)


def package_of(w, at):
    """The keys of the documents the submitted file holds (ectd.json `docs`), why each other one was left out, and when the file was
    made — after step 9 only, and only while nothing it is made from was written since; else None: every document is the dossier's."""
    if at not in ('ectd', 'report'):
        return None
    p, e = Path(w.root) / 'ectd.json', w.load('ectd.json')
    if not p.is_file() or not isinstance(e, dict) or not isinstance(e.get('docs'), dict):
        return None
    t = p.stat().st_mtime
    if any((Path(w.root) / n).is_file() and (Path(w.root) / n).stat().st_mtime > t for n in PACKAGE_FROM):
        return None
    return {v.get('key') for v in e['docs'].values() if isinstance(v, dict)}, e.get('left_out') or {}, t


def held(w, path, keys):
    """A file that is not a CTD-folder document is in the submitted file by its key, its path in the work folder. A work folder copied
    elsewhere keeps, in its records, the paths of the folder it was copied from: such a path is read by the key it ends with, where
    the copy holds that file with the same bytes."""
    key = ebox.key_in(w, path)
    if key in keys:
        return True
    p = Path(path)
    if not p.is_absolute() or key != str(path) or not p.is_file():
        return False
    for i in range(1, len(p.parts)):
        k = '/'.join(p.parts[i:])
        if k in keys:
            f = Path(w.root) / k
            return f.is_file() and f.stat().st_size == p.stat().st_size and CH.sha_of(f) == CH.sha_of(p)
    return False


def out_words(why, path):
    """Why a document is outside the submitted file, in Arabic: the engine's reason, Claude's own words, or the folder it is kept in."""
    t = str(why or '').strip()
    if not t:
        return ('محفوظ للمرجع: Module 1 كما ورد على نموذج الاتحاد الأوروبي، والملف المقدَّم على نموذج الهيئة'
                if str(path).startswith(REFERENCE) else 'لم يدخل الملف المقدَّم')
    for pat, rep in OUT_AR:
        if re.match(pat, t):
            return re.sub(pat, rep, t)
    return t if AR_LETTER.search(t) else 'لم يدخل الملف المقدَّم'


def out_note(r):
    """An item whose documents are all outside the submitted file, in a sentence: why each is."""
    return 'مستنده خارج الملف المقدَّم: ' + '؛ '.join(dict.fromkeys(x['why'].rstrip('.') for x in r.get('out') or [] if x.get('why'))) + '.'


def documents_of(w, made, page, pkg=None):
    """Every document as the engine hands it to the authority's list (ebox.documents: the received ones or their corrected copies,
    the product information it wrote, what the build stage wrote, what he supplied), each with its item as the engine placed it —
    and, once the submitted file is made (`pkg`, package_of), whether it is in it (`in_package`) or why not (`out_why`)."""
    st, did = made['st'], made['did']
    keys, left, made_at = pkg or (None, {}, None)
    plan = {d['path']: d for d in (w.load('plan.json', {}) or {}).get('docs') or []}
    fixed = (w.load('fixed.json', {}) or {}).get('docs') or {}
    built = {str(Path(b['pdf'])): b for b in w.load('built.json', []) or []}
    stored = [x for x in st.documents(did)]
    taken = set()
    off = {}
    for kind in ('not_asked', 'unplaced', 'replaced'):
        for x in made.get(kind) or []:
            off.setdefault((x['node'], x['title']), []).append((kind, x))
    out, texts = [], {}
    for i, d in enumerate(ebox.documents(w, built=True), 1):
        rec = {'id': f'D{i:03d}', 'title': d['title'], 'ctd': d['node'], 'substance': d.get('substance'), 'file': rel(w, d['file']),
               'bytes': Path(d['file']).stat().st_size if Path(d['file']).exists() else None,
               'sha': CH.sha_of(d['file']) if Path(d['file']).exists() else None}
        meta = d.get('meta') or {}
        p = plan.get(d['path'])
        if meta.get('edited'):                                   # his edit of its pages in the review: the edited copy, and what stays
            rec['edited'] = True
        if p:
            rec.update(origin='corrected' if d['path'] in fixed else 'received', pages=meta.get('pages') or p['pages'], cut_by=p.get('by'),
                       note=p.get('note') or None, searchable=p.get('searchable'), no_text=p.get('no_text') or [])
            if d['path'] in fixed:
                f = fixed[d['path']]
                rec['correction'] = {'note': f.get('note') or None, 'page': f.get('page'),
                                     'edits': [[str(e[0]), str(e[1])] for e in f.get('edits') or [] if len(e) == 2]}
            text = '\f'.join(page(n) for n in rec['pages'])
        else:
            rec['origin'] = ('product_information' if meta.get('pi_type') else 'written' if meta.get('built') else
                             'supplied' if meta.get('supplied') else 'moved' if meta.get('moved') else 'added' if meta.get('added') else 'received')
            if meta.get('built'):
                b = built.get(str(Path(d['path']))) or built.get(str(Path(d['file']))) or {}     # (an edited one: its copy's file)
                rec['written'] = {'how': meta.get('built'), 'to_sign': bool(meta.get('draft_unsigned')), 'signed': bool(b.get('signed')),
                                  'redo': bool(meta.get('redo')), **({'gaps': len(b['gaps'])} if b.get('gaps') else {})}
            if meta.get('supplied'):
                rec['supplied_as'] = meta['supplied']
            if meta.get('pi_type'):
                rec['pi'] = {'type': meta.get('pi_type'), 'lang': meta.get('lang')}
            try:
                text = '\f'.join(pdftext(d['file'])) if str(d['file']).lower().endswith('.pdf') else ''
            except Exception:                                    # a file poppler cannot read: no reading, said in the reading
                text = ''
        if keys is not None:                                     # the file is made: in it, given since (not yet), or left out and why
            if (d['path'] in keys) if p else held(w, d['path'], keys):
                rec['in_package'] = True
            elif Path(d['file']).is_file() and Path(d['file']).stat().st_mtime > made_at:
                rec['in_package'] = None
            else:
                rec['in_package'], rec['out_why'] = False, out_words(left.get(d['path']), d['path'])
        texts[rec['id']] = text
        rec['reading'] = reading(Path(d['file']).name, '\n'.join(text.split('\f')[:READ_PAGES]))
        name = Path(d['file']).name
        hit = next((s for s in stored if s['id'] not in taken and s['filename'] == name and (s['title'] or '') == (d['title'] or '')), None)
        if hit:
            taken.add(hit['id'])
            rec['slot'] = hit['slot_id']
            rec['check'] = {'status': hit['check_status'],
                            'findings': [{'severity': f.get('severity'), 'rule': f.get('rule') or f.get('code'), 'ar': f.get('ar'),
                                          'en': f.get('en')} for f in hit.get('findings') or []]}
        else:
            k = off.get((d['node'], d['title'])) or []
            if k:
                kind, x = k.pop(0)
                rec['not_placed'] = {'why': kind, 'item': x.get('item'), 'level': x.get('level'), 'refused': x.get('refused'),
                                     **({'by': x['by']} if x.get('by') else {})}      # replaced: by his file (supply --replace)
            else:
                rec['not_placed'] = {'why': 'unknown'}
        out.append(rec)
    return out, texts


# ---------------------------------------------------------------------------------------------------------------- the facts
def months(n, unit):
    unit = unit.lower()
    return int(n) * (12 if unit.startswith(('year', 'سن', 'عام', 'أعوام')) else 1)


def month_words(m):
    y = m // 12
    return count(m, 'شهر') if m % 12 or y < 3 else f"{m} شهرًا ({y} {'سنوات' if y <= 10 else 'سنة'})"


def api_nodes_of(slots):
    """The numbers — the authority's and the eCTD's — that only an active substance's own items carry (an item per API,
    `req@api`): a document filed under one is that substance's, though it sits in no item (a Module 1 received in the
    authority's own layout: its 1.2.3.1 CoAs, its 1.1.12 import approvals)."""
    per, rest = set(), set()
    for s in slots:
        (per if '@' in (s.slot_id or '') else rest).update(n for n in (s.ctd, *(s.ectd or [])) if n)
    return frozenset(per - rest)


def of_an_api(d, api_nodes):
    """Whether document `d` is an active substance's own (its CoA, its maker's letter, its import approval): by its item when it
    has one (an item per API, or the substance it was given for), else by the number it is filed under."""
    if d.get('substance') or '@' in (d.get('slot') or ''):
        return True
    return not d.get('slot') and (d.get('ctd') or '') in api_nodes


def facts_of(w, docs, page, texts, api_nodes=frozenset()):
    """Each fact with every place it is stated: {key, name, kind, values: [{value, shown, sources: [{doc, page, in}]}], conflict}.
    The product's shelf life and storage are not read in an active substance's own documents (`api_nodes`, api_nodes_of): a
    maker's letter giving its API «Duration of shelf life 6 years», an API supplier's «Shelf life: 36 months», was read as the
    product's (a real dossier, 16/12: a conflict that is not one)."""
    by_id = {d['id']: d for d in docs}
    found = defaultdict(lambda: defaultdict(list))         # key -> normalised value -> sources

    def doc_pages(d):
        """(page in the document, page received or None, text) for each page of a document."""
        if d.get('pages'):
            return [(i, n, page(n)) for i, n in enumerate(d['pages'], 1)]
        return [(i, None, ' '.join(t.split())) for i, t in enumerate((texts.get(d['id']) or '').split('\f'), 1)] if '\f' in (texts.get(d['id']) or '') \
            else [(1, None, ' '.join((texts.get(d['id']) or '').split()))]

    shown = {}
    for d in docs:
        sec = d.get('ctd') or ''
        an_api = of_an_api(d, api_nodes)
        for key, _name, pats, only, never in FACTS:
            if (only and not sec.startswith(only)) or (never and sec.startswith(never)):
                continue
            if an_api and key in ('shelf_life', 'storage'):
                continue                                                     # the substance's, not the product's
            for pn, inn, t in doc_pages(d):
                t = norm(t)
                for rx in pats:
                    for m in rx.finditer(t):
                        if key in ('shelf_life', 'storage') and of_a_material(t, m):
                            continue                                         # a saline's, a bulk's: not the product's
                        if key == 'storage':
                            v = int(m.group(1))
                            shown[(key, v)] = f'لا تزيد على {v}° م'
                        elif m.lastindex == 1:                                       # Arabic words for the years
                            v = YEARS_AR.get(m.group(1), 0) * 12
                            if not v:
                                continue
                            shown[(key, v)] = month_words(v)
                        else:
                            v = months(m.group(1), m.group(2))
                            shown[(key, v)] = month_words(v)
                        src = {'doc': d['id'], 'page': pn, 'in': inn}
                        if src not in found[key][v]:
                            found[key][v].append(src)
    facts = []
    for key, name, *_ in FACTS:
        if found.get(key):
            vals = [{'value': v, 'shown': shown[(key, v)], 'sources': s} for v, s in sorted(found[key].items())]
            facts.append({'key': key, 'name': name, 'kind': 'read', 'values': vals, 'conflict': len(vals) > 1})
    facts += composition_of(w, docs, page, texts, doc_pages)
    rep = w.decisions().get('report') or {}
    for row in rep.get('product_card') or []:                # the product card as Claude read it, each value with its page
        if len(row) >= 2:
            pg = [int(x) for x in re.findall(r'\d+', str(row[2]))] if len(row) > 2 else []
            src = [{'doc': next((d['id'] for d in docs if n in (d.get('pages') or [])), None), 'page': None, 'in': n} for n in pg]
            facts.append({'key': f'card:{row[0]}', 'name': f'بطاقة المنتج: {row[0]}', 'kind': 'card',
                          'values': [{'value': row[1], 'shown': str(row[1]), 'sources': src, 'by': 'claude'}], 'conflict': False})
    for f in facts:
        for v in f['values']:
            for s in v['sources']:
                d = by_id.get(s['doc']) or {}
                s['title'] = d.get('title')
                s['ctd'] = d.get('ctd')
    return facts


def composition_of(w, docs, page, texts, doc_pages):
    """The quantity of each component in the unit, as 3.2.P.1 states it (the reference, as the checks stage takes it), and as
    every document that states the composition states it: another mass (another number or another unit) is a conflict."""
    ref, names = defaultdict(set), {}
    raw = w.pages_text()
    dec = w.decisions()
    env = (dec.get('ectd') or {}).get('envelope') or {}
    product = {x.lower() for x in re.findall(r'[A-Za-z][A-Za-z\-]{2,}', ' '.join(filter(None, [env.get('invented_name'),
                                                                                             (dec.get('names') or {}).get('product')])))}
    product -= {'tablets', 'tablet', 'capsules', 'capsule', 'film', 'coated', 'film-coated'}
    for d in docs:
        if not (d.get('ctd') or '').startswith('3.2.P.1') or not d.get('pages'):
            continue
        for n in d['pages']:
            for m in QTY.finditer(norm(page(n))):
                label, unit = re.sub(r'\s+', '', m.group(1)).lower(), m.group(4).lower().replace('μ', 'µ')
                if unit not in MASS or label in STOP or label in product or (len(label) < 3 and '+' not in label):
                    continue                                    # the product's own name with its strength is no component
                ref[label].add(round(float(m.group(3)) * MASS[unit], 12))
                if label not in names:
                    names[label] = display_name(raw[n - 1] if n - 1 < len(raw) else '', m.group(1), m.group(3)) or label.capitalize()
    found = defaultdict(lambda: defaultdict(list))
    shown = {}
    for d in docs:
        if not (d.get('ctd') or '').startswith(IDENTITY):
            continue
        for pn, inn, t in doc_pages(d):
            for m in QTY.finditer(norm(t)):
                label, unit = re.sub(r'\s+', '', m.group(1)).lower(), m.group(4).lower().replace('μ', 'µ')
                if label not in ref or unit not in MASS:
                    continue
                mass = round(float(m.group(3)) * MASS[unit], 12)
                shown[(label, mass)] = f"{m.group(2) or ''}{m.group(3)} {unit}".strip()
                src = {'doc': d['id'], 'page': pn, 'in': inn}
                if src not in found[label][mass]:
                    found[label][mass].append(src)
    out = []
    for label in sorted(found, key=lambda x: names.get(x, x).lower()):
        vals = [{'value': v, 'shown': shown[(label, v)], 'sources': s, 'reference': v in ref[label]} for v, s in sorted(found[label].items())]
        out.append({'key': f'qty:{label}', 'name': f'كمية «{names.get(label, label)}» في الوحدة', 'kind': 'composition', 'values': vals,
                    'conflict': any(not v['reference'] for v in vals)})
    return out


def display_name(text, word, number):
    """The component's name as its line in 3.2.P.1 writes it: the words before its quantity («Magnesium stearate»)."""
    for line in (text or '').splitlines():
        i = line.find(number)
        if i > 0 and word.strip().lower() in line[:i].lower():
            name = re.sub(r'^[\s\-•*·\d.)]+', '', line[:i]).strip(' :=\t')
            name = re.sub(r'^(?:each\s+\w+\s+contains|contains)\s+', '', name, flags=re.I)
            return name[:60] or None
    return None


# -------------------------------------------------------------------------------------------------------- findings and issues
def findings_of(w, docs):
    """The findings of the checks stage (the program's rules and the reviewer's, findings.json), each with the documents its pages
    are in."""
    at = {}
    for d in docs:
        for p in d.get('pages') or []:
            at.setdefault(p, []).append(d['id'])
    out = []
    for f in w.load('findings.json', []) or []:
        pages = []
        for m in PAGE_REF.finditer(str(f.get('where') or '')):
            try:
                pages += parse_ranges(m.group(1).replace('،', ','))
            except ValueError:
                pass
        ids = sorted({i for p in pages for i in at.get(p, [])})
        out.append({'rule': f.get('rule'), 'severity': f.get('severity'), 'text': f.get('text'), 'where': f.get('where'),
                    'action': f.get('action'), 'by': 'claude' if f.get('by') == 'decision' else 'program', 'pages': sorted(set(pages)),
                    'documents': ids})
    return out


def items_of(slots, ctd):
    """The items a CTD section is in, as the engine places a document of it (ebox.slot_for); a drug substance's section: the item
    of each substance."""
    if not ctd:
        return []
    got = [ebox.slot_for(slots, {'node': ctd, 'substance': None})]
    if not got[0]:
        got = [ebox.slot_for(slots, {'node': ctd, 'substance': a}) for a in sorted({s.item['name'] for s in slots if s.item and s.item.get('name')})]
    out = []
    for x in got:
        if x and x.slot_id not in out:
            out.append(x.slot_id)
    return out


def after_submission(w, reqs, slots, made_at):
    """The authority's letters after submission (design §4 stage 7; the worker's `points` and `answered`): each point with the item
    its CTD section is in and its state; an open point is a problem of its item until it is answered."""
    today = datetime.date.fromisoformat(made_at[:10])
    by = {r['slot']: r for r in reqs}
    out = []
    for L in w.load('authority-letters.json', []) or []:
        pts = []
        for q in L.get('points') or []:
            items = items_of(slots, q.get('ctd'))
            pts.append({**q, 'items': items})
            if q.get('state') == 'open':
                for slot in items:
                    r = by.get(slot)
                    if r and r['state'] != 'not_applicable':
                        r['issues'].append({'kind': 'authority', 'severity': 'major',
                                            'text': f"سؤال الهيئة (خطاب {L['date']}، النقطة {q['no']}): {q['text']}"[:500]})
                        if r['state'] == 'present':
                            r['state'] = 'issue'
                        r['worst'] = worst(i['severity'] for i in r['issues'] if open_issue(i))
        due = L.get('due')
        out.append({'date': L['date'], 'number': L.get('number'), 'due': due, 'points': pts,
                    'open': sum(1 for q in pts if q.get('state') == 'open'),
                    'days_left': (datetime.date.fromisoformat(due) - today).days if due else None})
    return out


def anticipated_of(w, reqs, slots, country):
    """What the authority asked in earlier dossiers (the desk's shared `learned`, the worker's `learned`) for the same country:
    each an anticipated question on the item its CTD section is in, here."""
    by = {r['slot']: r for r in reqs}
    out, seen = [], set()
    for x in w.load('learned.json', []) or []:
        if (x.get('country') or '').upper() != country:
            continue
        for slot in items_of(slots, x.get('ctd')):
            r = by.get(slot)
            if not r or r['state'] == 'not_applicable' or (slot, x['text']) in seen:
                continue
            seen.add((slot, x['text']))
            r.setdefault('expect', []).append(x['text'])
            out.append({'slot': slot, 'ctd': x.get('ctd'), 'text': x['text'], 'letter_date': x.get('letter_date')})
    return out


FILE_NAMED = re.compile(r'«([^«»]+\.pdf)»', re.I)          # a technical question names the file it asks of (assess.py: TECH-<item>)


def review_of(w, slots):
    """The review as the authority's assessor reads it (review.json): each open deficiency with the item its CTD section is in —
    a «missing» question is the item's own state, not a second problem."""
    rv = w.load('review.json', {}) or {}
    out = []
    for f in rv.get('findings') or []:
        items = []
        for ctd in re.split(r'\s*·\s*', f.get('ctd') or ''):
            for slot in items_of(slots, ctd):
                if slot not in items:
                    items.append(slot)
        named = FILE_NAMED.search(str(f.get('en') or '')) if str(f.get('question') or '').startswith('TECH-') else None
        out.append({'question': f.get('question'), 'dept': f.get('dept'), 'ctd': f.get('ctd'), 'severity': f.get('severity'),
                    'text': f.get('deficiency') or f.get('ar') or f.get('en'), 'missing': str(f.get('question') or '').startswith('MISSING-'),
                    'items': items, **({'file': named.group(1)} if named else {})})
    return rv, out


# ------------------------------------------------------------------------------------------------------------------- the model
def open_issue(i, out=False):
    """A note still open: not settled, and (unless `out`) not of a document outside the submitted file."""
    return i['severity'] in ('critical', 'major', 'minor') and not i.get('resolved') and (out or not i.get('out'))


# His order of 7/12: «لو فيه ملاحظات … ادام انت اللي عامل المستند بناءا علي القواعد عدلها». The documents the program makes — its
# product information, its corrected copies, what step 8 wrote — are checked by the same rules and reviewer before the report, and
# each note left on their items is settled: corrected for real, handed to whoever holds the data, or asked of him (steps/driver.py
# `room <dir> own | settle`, dossier.json `settled`). A note of the rules on the program's own document goes only when the rule no
# longer finds it: Claude cannot settle it as corrected.
OWN = ('product_information', 'corrected', 'written')
HOW = ('corrected', 'not_carried', 'handed', 'asked')
HOW_AR = {'corrected': 'صُحِّحت في نسخة البرنامج', 'not_carried': 'لا تنتقل إلى نسخة البرنامج',
          'handed': 'طُلب استكمالها ممن يصدر بياناتها', 'asked': 'سؤال لك في الصفحة'}
RULED = ('technical', 'conflict', 'expired', 'review')         # the notes of the rules and of the reviewer, not Claude's own


def note_key(i, ours):
    """A note's key, the same in every model of the dossier: its kind, its rule or question, its words, and whether it is on what the
    program made — the same words on an original and on the program's copy are two notes."""
    raw = '|'.join(str(i.get(k) or '') for k in ('kind', 'rule', 'question', 'text')) + f'|{int(bool(ours))}'
    return hashlib.sha1(raw.encode('utf-8')).hexdigest()[:10]


def settled_as(i, settled, ours):
    """Claude's word on this note, if it is one this note may take; else None."""
    s = (settled or {}).get(i.get('key'))
    return s if isinstance(s, dict) and s.get('how') in may_settle(i, ours) else None


def settle(i, settled, ours):
    """A note Claude settled in its own check: what became of it, in place of the note."""
    s = settled_as(i, settled, ours)
    if s and not i.get('resolved'):
        i['settled'] = {k: s[k] for k in ('how', 'why', 'at') if s.get(k)}
        i['resolved'] = f"{HOW_AR[s['how']]}: {s.get('why') or ''}".rstrip(': ')


def may_settle(i, ours):
    """How a note may be settled. On the program's own document a note of the rules is handed or asked (else the document is
    corrected until the rule no longer finds it); Claude's own note may also say what it corrected; a note on an original beside it
    may also not pass into the program's version."""
    if not ours:
        return HOW
    if i.get('kind') in RULED or (i.get('kind') == 'finding' and i.get('by') != 'claude'):
        return ('handed', 'asked')
    return ('corrected', 'handed', 'asked')


def own_notes(m, settled=None, every=False):
    """The open notes of every item that holds a document the program made — on that document, on the originals beside it, the
    reviewer's question on the item — once each (by key), those on the program's own documents first, then by severity.
    `every`: the open notes of every item of the review (his «صحّح ملاحظات المراجعة», 8/12). On an item that holds nothing the
    program made, a note goes only when the item is written anew and the rule no longer finds it — or it is handed to whoever
    holds its data, or asked of him: no word of Claude's says it was corrected."""
    docs = {d['id']: d for d in m.get('documents') or [] if isinstance(d, dict) and d.get('id')}
    settled = settled if isinstance(settled, dict) else {}
    out = {}
    for r in m.get('requirements') or []:
        mine = [docs[x] for x in r.get('documents') or [] if x in docs]
        has = any(d.get('origin') in OWN for d in mine)
        if not has and not every:
            continue
        for i in r.get('issues') or []:
            d = docs.get(i.get('doc')) if i.get('doc') else None
            ours = d.get('origin') in OWN if d else has        # the reviewer's question on an item: as its key reads it (requirements_of)
            # a received document outside the file beside what the program made from it: is its note carried into ours? (on an item
            # without the program's document, an original kept outside the file is not what the authority reads: no note of it)
            if i.get('kind') == 'to_sign' or not i.get('key') or not open_issue(i, out=has) or settled_as(i, settled, ours):
                continue
            x = out.get(i['key'])
            if not x:
                x = out[i['key']] = {'key': i['key'], 'kind': i['kind'], 'severity': i['severity'], 'ours': ours,
                                     'may': list(may_settle(i, ours) if has else ('handed', 'asked')), 'text': i.get('text'),
                                     **{k: i[k] for k in ('rule', 'question', 'by', 'action', 'fact', 'value') if i.get(k)},
                                     'items': [], 'documents': []}
            if r['slot'] not in x['items']:
                x['items'].append(r['slot'])
            if d and d['id'] not in x['documents']:
                x['documents'].append(d['id'])
    return sorted(out.values(), key=lambda x: (not x['ours'], SEV.index(x['severity'])))       # else in the list's order


def document_issues(docs, findings, facts, settled=None):
    """Each document's own problems — a draft to sign, its technical check, an end of validity passed, the findings on its pages,
    a value another document states otherwise — and which of them a correction of the copy handed in has settled. A document
    outside the authority's list carries its problems too."""
    today = datetime.date.today().isoformat()
    wrong = defaultdict(list)                  # document -> [(fact, value)] where a value is not the reference (or no reference)
    for f in facts:
        if not f['conflict']:
            continue
        ref = [v for v in f['values'] if v.get('reference')]
        for v in f['values']:
            if ref and v.get('reference'):
                continue
            for s in v['sources']:
                wrong[s['doc']].append((f, v, ref[0] if ref else None))
    for fd in findings:                        # a unit or a limit sign: on the pages with the value that is not 3.2.P.1's
        if fd['rule'] in ('units', 'limit_sign'):
            on = sorted({s['doc'] for f in facts if f['conflict'] and f['kind'] == 'composition' for v in f['values']
                         if not v.get('reference') for s in v['sources'] if s.get('in') in fd['pages']})
            if on:
                fd['documents'] = on
    for d in docs:
        iss = []
        if (d.get('written') or {}).get('to_sign'):
            gaps = (d.get('written') or {}).get('gaps')       # data its pages do not give, named at its end: they come first
            iss.append({'kind': 'to_sign', 'severity': 'major', **({'gaps': gaps} if gaps else {}),
                        'text': 'مسودة كتبها البرنامج تنقصها بيانات مذكورة في آخرها، وتُوقَّع وتُختم حين تكتمل.' if gaps else
                                'مسودة كتبها البرنامج، تنتظر التوقيع والختم.'})
        for f in (d.get('check') or {}).get('findings') or []:
            if f.get('severity') in ('block', 'warn'):
                iss.append({'kind': 'technical', 'severity': 'major' if f['severity'] == 'block' else 'minor',
                            'text': f.get('ar') or f.get('en'), 'rule': f.get('rule')})
        until = (d.get('reading') or {}).get('valid_until')
        if until and (d.get('reading') or {}).get('kind') in DATED and str(until) < today:
            iss.append({'kind': 'expired', 'severity': 'critical', 'text': f'انتهت صلاحيته في {until} (قراءة آلية تُراجَع).'})
        for f in findings:
            if d['id'] in f['documents']:
                iss.append({'kind': 'finding', 'severity': f['severity'], 'text': f['text'], 'action': f['action'], 'rule': f['rule'],
                            'by': f['by']})
        seen = set()
        for f, v, ref in wrong.get(d['id'], []):
            if (f['key'], v['shown']) in seen:
                continue
            seen.add((f['key'], v['shown']))
            iss.append({'kind': 'conflict', 'severity': 'major', 'fact': f['key'], 'value': v['shown'],
                        'text': (f"{f['name']}: «{v['shown']}» هنا، و«{ref['shown']}» في 3.2.P.1." if ref else
                                 f"{f['name']}: «{v['shown']}» هنا، وتذكر مستندات أخرى قيمة غيرها.")})
        for i in iss:                                          # what a correction of this document's copy settled
            for old, new in (d.get('correction') or {}).get('edits') or []:
                if old and (old == i.get('value') or old in (i.get('text') or '')):
                    i['resolved'] = f'صُحِّح «{old}» إلى «{new}» في النسخة المقدَّمة.'
                    break
        for i in iss:                                          # and what Claude's own check settled
            i['key'] = note_key(i, d.get('origin') in OWN)
            settle(i, settled, d.get('origin') in OWN)
            if d.get('in_package') is False:                   # not what the authority reads: not its item's problem
                i['out'] = True
        d['issues'] = iss
        d['worst'] = worst(i['severity'] for i in iss if open_issue(i))


def issuer_of(x, authority=None):
    """Who issues an item's document, by the engine's own rule (app/api.py, the missing list by party): the authority, one drug
    substance's manufacturer, another party, or the company itself."""
    cls = x.get('doc_class')
    if cls == 'eda_document':
        return {'kind': 'authority', 'key': 'authority', 'name': authority or KIND_AR['authority']}
    if cls == 'third_party_certificate':
        it = x.get('item') or {}
        if it.get('manufacturer'):
            nm = f"{it['manufacturer']} — {it.get('name') or ''}".rstrip(' —')
            return {'kind': 'api', 'key': 'api:' + it['manufacturer'].strip().lower(), 'name': nm}
        return {'kind': 'other', 'key': 'other', 'name': 'جهات أخرى'}
    return {'kind': 'company', 'key': 'company', 'name': 'شركتك'}


def program_writes(req):
    """Whether the program writes a company item that is missing, as its build stage decides (combined/build.py): elsewhere (the
    cover letter, the product information), from a template or a generator — or not at all (a study report, a batch record, an item
    with no template), and then the company gives it. → (True/False, why)."""
    if req in LATER:
        return True, LATER[req]
    entry = draft.template(req) or {}
    if not entry or entry.get('draft') == 'none':
        return False, NOT_WRITTEN if entry.get('draft') == 'none' else 'لا قالب لهذا البند في البرنامج.'
    if entry.get('draft') == 'generator' and not _gen_kind(req):
        return False, 'لا مولّد لهذا البند في البرنامج.'
    return True, None


def requirements_of(board, docs, review, lib, rv, bd, authority=None, settled=None):
    by_slot = defaultdict(list)
    for d in docs:
        if d.get('slot'):
            by_slot[d['slot']].append(d)
    party_of = {}
    for p in rv.get('parties') or []:
        for i in p.get('items') or []:
            party_of[i['slot']] = p['key']
    build_of = {}
    for x in bd.get('items') or []:
        build_of.setdefault(x['item'], x)
        build_of.setdefault(x['req'], x)
    out = []
    for x in board['slots']:
        mine = by_slot.get(x['slot_id'], [])
        inside = [d for d in mine if d.get('in_package') is not False]     # what of it the submitted file holds (all, before it)
        gone = [d for d in mine if d.get('in_package') is False]
        issues = [{**i, 'doc': d['id']} for d in mine for i in d['issues']]
        if mine:
            ours = any(d.get('origin') in OWN for d in mine)
            for f in review:
                if not f['missing'] and x['slot_id'] in f['items']:
                    i = {'kind': 'review', 'severity': f['severity'], 'text': f['text'], 'question': f['question'], 'dept': f['dept']}
                    i['key'] = note_key(i, ours)
                    settle(i, settled, ours)
                    named = [d for d in mine if Path(d.get('file') or '').name == f.get('file')] if f.get('file') else []
                    if (named and all(d.get('in_package') is False for d in named)) or (gone and not inside):
                        i['out'] = True                    # it asks of what the authority does not read
                    issues.append(i)
        made = x.get('produced_by') == GENERATED          # the program makes it at export (the cover letter, the tables of contents)
        if x['level'] in ('NA', 'NR'):
            state = 'not_applicable'
        elif not inside and (x.get('status') == 'auto' or (gone and made)):
            state = 'issue' if any(open_issue(i) for i in issues) else 'auto'
        elif not inside:
            state = 'missing' if x['level'] == 'R' else 'optional'
        else:
            state = 'issue' if any(open_issue(i) for i in issues) else 'present'
        b = build_of.get(x['slot_id']) or build_of.get(x['req_id']) or {}
        out.append({
            'slot': x['slot_id'], 'req': x['req_id'], 'ctd': x['ctd'], 'nodes': list(x.get('ectd') or []), 'module': x['module'],
            'group': x.get('group'), 'title': x['title'], 'level': x['level'], 'substance': (x.get('item') or {}).get('name'),
            'state': state, 'worst': worst(i['severity'] for i in issues if open_issue(i)),
            'why': [{k: r.get(k) for k in ('ar', 'en', 'source', 'rule') if r.get(k)} for r in x.get('reasons') or []],
            'flags': list(x.get('flags') or []), 'acceptance': x.get('acceptance'), 'acceptance_ar': x.get('acceptance_ar'),
            'produced_by': x.get('produced_by'),
            'how': x.get('how_ar') or x.get('how'), 'how_en': x.get('how'), 'documents': [d['id'] for d in mine], 'issues': issues,
            'out': [{'doc': d['id'], 'why': d.get('out_why')} for d in gone] or None,     # its documents outside the submitted file
            'party': party_of.get(x['slot_id']), 'issuer': issuer_of(x, authority), 'doc_class': x.get('doc_class'),
            'obtain': ({'state': b['state'], 'by': b.get('by'), 'note': b.get('note') or None}
                                                            if b and not inside else None),
            'library': x.get('library'), 'record_status': lib.record_status(x.get('library')),
            'reference': lib.reference(x.get('library')), 'pack_sources': list(x.get('sources') or []), 'provenance': x.get('provenance'),
        })
    return out


CHOICE_AR = {'write': 'نكتبه', 'request': 'نطلبه', 'na': 'غير منطبق', 'have': 'موجود في الملف'}


def apply_choices(reqs, st_desk):
    """His choice for an item still to come (the gate of the list, design §4 stage 2): «نكتبه» (the program writes it), «نطلبه» (it
    is asked of its issuer) or «غير منطبق» with his reason — then it is no longer missing, and the reason is said with it."""
    for r in reqs:
        c = (st_desk.get('choices') or {}).get(r['slot'])
        if not c or c.get('choice') not in CHOICE_AR:
            continue
        r['choice'] = {'choice': c['choice'], 'reason': c.get('reason') or None, 'at': c.get('at')}
        # eBOX's copy already leaves it out (ebox.make: its board says it with his reason, last): said here first, in his words
        if c['choice'] == 'na' and (r['state'] in ('missing', 'optional') or OWNER in (r.get('flags') or [])):
            r['state'] = 'not_applicable'
            r['why'] = [x for x in r['why'] if x.get('source') != 'owner']
            r['why'].insert(0, {'ar': 'غير منطبق بقرارك' + (f": {c['reason']}" if c.get('reason') else '.'), 'source': 'owner'})


MAKE_NOTE = 'من صفحات الملف، وما لا تذكره الصفحات يبقى فراغًا تكمله أنت.'


def triage(reqs):
    """The first assessment of each item (his words of 1/12: «هتقول عندي، لو معندكش هتقول أنا هعمله أو لازم توفره»): in the file;
    prepared by the program (from the dossier's own pages, a gap left for what they do not say); to be given — by him, or by its
    issuer, named; exempt in this case, and why; optional. His word on an item comes first: «نكتبه», «نطلبه», «غير منطبق», or
    «موجود في الملف» (Claude then looks for it in what was received and places it; until then it is still missing)."""
    for r in reqs:
        st, iss, c = r['state'], r['issuer'], r.get('choice') or {}
        ch = c.get('choice')
        if st in ('present', 'issue'):
            t = {'word': 'have'}
        elif st == 'not_applicable':
            w = (r['why'] or [{}])[0]
            t = {'word': 'exempt', 'note': w.get('ar') or w.get('en') or 'لا ينطبق على هذه الحالة بقواعد الجهة.'}
        elif st == 'optional':
            t = {'word': 'optional'}
        elif st == 'auto':
            t = {'word': 'make', 'note': 'يُولَّد عند التصدير.'}
        elif ch == 'have':
            t = {'word': 'have', 'claimed': True, 'note': 'قلتَ إنه موجود في الملف' + (f" ({c['reason']})" if c.get('reason') else '')
                 + '؛ يبحث عنه Claude فيما ورد ويضعه في مكانه.'}
        elif ch == 'write':
            t = {'word': 'make', 'note': 'بقرارك: ' + MAKE_NOTE}
        elif ch == 'request':
            t = {'word': 'provide', 'from': iss, 'note': 'بقرارك.'}
        elif r.get('out'):                                # its document was left out of the submitted file: why, and from whom it is
            t = {'word': 'provide', 'from': iss, 'note': out_note(r)}
        elif iss['kind'] == 'company':
            o = r.get('obtain') or {}                     # after the build stage, what it did is what is so; before it, what it will do
            if o.get('state') == 'cannot':
                t = {'word': 'provide', 'from': iss, 'note': o.get('note') or NOT_WRITTEN}
            elif o.get('state') == 'ask':
                t = {'word': 'make', 'note': 'ينتظر اختيارك في الأسئلة، ثم يكتبه البرنامج به.'}
            else:
                ok, why = program_writes(r['req'])
                t = {'word': 'make', 'note': why or MAKE_NOTE} if ok else {'word': 'provide', 'from': iss, 'note': why}
        else:
            t = {'word': 'provide', 'from': iss}
        r['tri'] = {'word': t['word'], 'from': t.get('from'), 'note': t.get('note'), 'claimed': bool(t.get('claimed'))}


def assessment_of(reqs, case, st_desk):
    """The first assessment as a whole (his words of 1/12: «في أول الموضوع يحصل تقييم للملف نوعه إيه، اللي يعفي منه، واللي لازم يوجد
    عندك»): the type of the dossier (the case's values the list turns on), the counts by word, who must give what, every exemption
    with its reason, and his review — waiting for it, or done and when (desk/state.json → assessment, the worker's assess/assessed)."""
    a = st_desk.get('assessment') or {}
    counts = {k: 0 for k in TRI}
    by, exempt = {}, []
    for r in reqs:
        t = r['tri']
        counts[t['word']] += 1
        if t['word'] == 'provide':
            f = t['from']
            by.setdefault(f['key'], {'key': f['key'], 'kind': f['kind'], 'name': f['name'], 'n': 0})['n'] += 1
        elif t['word'] == 'exempt':
            exempt.append({'slot': r['slot'], 'ctd': r['ctd'], 'title': r['title'].get('ar') or r['title'].get('en'),
                           'sub': r.get('substance'), 'why': t['note']})
    order = ('company', 'authority', 'api', 'other')
    return {'state': a.get('state'), 'at': a.get('at'), 'done_at': a.get('done_at'), 'note': a.get('note'),
            'type': [{'label': v['label'], 'value': str(v['value'])} for v in case['values'] if v['key'] in TYPE_KEYS],
            'counts': counts, 'claimed': sum(1 for r in reqs if r['tri']['claimed']),
            'provide_by': sorted(by.values(), key=lambda g: (order.index(g['kind']), g['key'])), 'exempt': exempt}


def decisions_of(w, docs, st_desk):
    dec = w.decisions()
    tasks = (w.load('decide.json', {}) or {}).get('tasks') or {}
    owner = lambda t: owner_of((tasks.get(t) or {}).get('by'))         # noqa: E731
    plan = w.load('plan.json', {}) or {}
    by_path = {d['path']: d for d in plan.get('docs') or []}
    ids = {}
    for d in docs:
        for p, x in by_path.items():
            if x.get('pages') and x['pages'] == d.get('pages'):
                ids[p] = d['id']
    out = []
    for e in plan.get('edits') or dec.get('plan') or []:
        out.append({'what': 'تقسيم', 'subject': e.get('title') or e.get('path'), 'choice': f"الصفحات {e.get('pages')} في {e.get('ctd')}",
                    'by': owner('documents'), 'evidence': (dec.get('notes') or {}).get(e.get('path')) or None, 'doc': ids.get(e.get('path'))})
    for f in dec.get('fixes') or []:
        out.append({'what': 'تصحيح', 'subject': f.get('doc'), 'choice': f"{len(f.get('edits') or [])} تعديل في الصفحة {f.get('page')}",
                    'by': owner('review') if 'review' in tasks else 'claude', 'evidence': f.get('note'), 'doc': ids.get(f.get('doc'))})
    for t, x in tasks.items():
        if x.get('finished'):
            out.append({'what': f'مهمة: {TASK_AR.get(t, t)}', 'subject': None, 'choice': x.get('summary'), 'by': owner_of(x.get('by')),
                        'evidence': None, 'at': x.get('at')})
    for q in st_desk.get('questions') or []:
        ans = q.get('answer')
        out.append({'what': 'قيمة تحتاج تأكيدك', 'subject': q.get('item'), 'choice': ans if ans is not None else q.get('value'),
                    'by': 'you' if ans is not None else owner('product'), 'evidence': q.get('why'),
                    'open': ans is None, 'question': q.get('id')})
    for slot, c in sorted((st_desk.get('choices') or {}).items()):
        if c.get('choice') in CHOICE_AR:
            out.append({'what': 'بند لم يكتمل', 'subject': slot.split('@')[0], 'choice': CHOICE_AR[c['choice']], 'by': 'you',
                        'evidence': c.get('reason') or None, 'at': c.get('at')})
    cc = st_desk.get('case_check')
    if cc:
        out.append({'what': 'الحالة', 'subject': None, 'choice': 'صحيحة' if cc.get('ok') else 'فيها خطأ', 'by': 'you',
                    'evidence': cc.get('note') or None, 'at': cc.get('at')})
    left = len(plan.get('removed') or [])
    rep = len((w.load('repeats.json', {}) or {}).get('dropped') or [])
    cut = sum(1 for d in plan.get('docs') or [] if d.get('by') == 'program')
    out.append({'what': 'قرارات القواعد', 'subject': None, 'by': 'program', 'evidence': 'انظر «الصفحات الواردة»',
                'choice': f'{count(cut, "مستند")} قُسِّمت بالقواعد، و{count(left, "صفحة")} استُبعدت بسببها، '
                          f'و{count(rep, "كتلة")} مكررة حُذفت'})
    for d in out:
        d.setdefault('confidence', None)                    # the engine does not record it yet (design §9): said, never guessed
    return out


def parties_of(rv, reqs):
    by = {r['slot']: r for r in reqs}
    out = []
    for p in rv.get('parties') or []:
        out.append({'key': p['key'], 'kind': p.get('kind'), 'name': p.get('name') or KIND_AR.get(p.get('kind')),
                    'items': [i['slot'] for i in p.get('items') or [] if i['slot'] in by], 'letter': bool(p.get('letter')),
                    'written_by_program': p.get('built') or 0})
    return out


def readiness_of(w, reqs, rv):
    val = w.load('validation.json', []) or []
    e4 = w.load('ectd40.json', {}) or {}
    g = w.load('global.json', {}) or {}
    pf = [r['rule'] for r in val if not r['ok'] and r.get('kind') == 'P/F']
    bp = [r['rule'] for r in val if not r['ok'] and r.get('kind') == 'BP']
    layers = {k: v.get('counts') for k, v in (g.get('layers') or {}).items()}
    tech_fail = len(pf) + ((e4.get('validation') or {}).get('fail') or 0) + sum((c or {}).get('fail', 0) for c in layers.values())
    required = [r for r in reqs if r['level'] == 'R' and r['state'] != 'not_applicable']      # his «غير منطبق» leaves the list
    missing = [r['slot'] for r in required if r['state'] == 'missing']
    issues = [r['slot'] for r in required if r['state'] == 'issue']
    cn = rv.get('counts') or {}
    return {
        'technical': {'ok': bool(val) and tech_fail == 0, 'ran': bool(val), 'ectd32_failed': pf, 'ectd32_best_practice_not_met': bp,
                      'ectd40': e4.get('validation'), 'global': layers, 'failed': tech_fail},
        'administrative': {'ok': not missing and not issues, 'required': len(required), 'missing': missing, 'with_issue': issues,
                           'covered': len(required) - len(missing)},
        'scientific': {'ok': rv.get('verdict') == 'ready', 'ran': bool(rv), 'verdict': rv.get('verdict'),
                       'why': (rv.get('why') or {}).get('ar'), 'critical': cn.get('critical', 0), 'major': cn.get('major', 0),
                       'minor': cn.get('minor', 0)},
    }


# ------------------------------------------------------------------------------------------------- parties, dates and validity
KIND_OF = {}                                     # an item's kind of document, by the engine's reader (extract.KIND_HOME)
for _kind, _items in extract.KIND_HOME.items():
    for _rid in _items:
        KIND_OF.setdefault(_rid, _kind)
MONTHS_AR = ('يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو', 'يوليو', 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر')
WHEN_AR = {'before': 'تنتهي صلاحيته قبل الموعد المتوقع للتقديم', 'during': 'تنتهي صلاحيته أثناء المراجعة المتوقعة'}


def date_ar(iso):
    d = datetime.date.fromisoformat(str(iso)[:10])
    return f'{d.day} {MONTHS_AR[d.month - 1]} {d.year}'


def item_conditions(pk, req_id):
    """What the authority asks of the item's document beyond being a searchable PDF (legalised, on letterhead, valid at submission,
    translated…), as the engine knows it (dossier_engine/conditions.py), each with its source."""
    r = pk.by_id.get(req_id)
    if not r:
        return []
    return [{k: c.get(k) for k in ('id', 'ar', 'en', 'source')} for c in conditions.for_requirement(r, pk) if c.get('id') not in ('pdf', 'source')]


ASKED = ('legalized', 'valid', 'coa', 'letterhead')      # the conditions a party is told in the request


def asked_words(c, lang):
    """A condition as the party reads it: the rule itself, without the program's own note in brackets."""
    t = (c.get(lang) or c.get('en') or '').strip()
    if 'program' in t or 'البرنامج' in t:
        t = t.split(' (')[0]
    return t.rstrip('.')


def email_of(lang, party, items, ctx, due):
    """One ready message to a party (design §12 decision 4): the subject, the text and what to attach — he sends it from his mail."""
    if lang == 'en':
        lines = [f"- {r['ctd']} {r['title'].get('en') or r['title'].get('ar')}"
                 + (f" ({'; '.join(asked_words(c, 'en') for c in r['conditions'] if c['id'] in ASKED)})"
                    if any(c['id'] in ASKED for c in r['conditions']) else '') for r in items]
        subject = f"Documents required for the registration of {ctx['product']} ({ctx['country_en']})"
        body = (f"Dear {party},\n\nWe are preparing the registration dossier of {ctx['product']} for submission to {ctx['authority_en']}. "
                f"Please send us the following documents by {datetime.date.fromisoformat(due):%d %B %Y}:\n\n" + '\n'.join(lines)
                + '\n\nThe attached request letter lists them on our letterhead. Please send each document as a searchable PDF.\n\n'
                + f"Kind regards,\n{ctx['sender']}")
    else:
        lines = [f"- {r['ctd']} {r['title'].get('ar') or r['title'].get('en')}"
                 + (f" ({'؛ '.join(asked_words(c, 'ar') for c in r['conditions'] if c['id'] in ASKED)})"
                    if any(c['id'] in ASKED for c in r['conditions']) else '') for r in items]
        subject = f"طلب مستندات لتسجيل {ctx['product']}"
        body = (f"السادة {party}،\n\nتحية طيبة، وبعد،\n\nنُعِدّ ملف تسجيل {ctx['product']} لتقديمه إلى {ctx['authority_ar']}، "
                f"ونرجو إرسال المستندات الآتية في موعد أقصاه {date_ar(due)}:\n\n" + '\n'.join(lines)
                + '\n\nومرفق خطاب الطلب على ورق الشركة. ونرجو أن يُرسَل كل مستند ملفَّ PDF قابلًا للبحث.\n\n'
                + f"وتفضلوا بقبول فائق الاحترام،\n{ctx['sender']}")
    return {'lang': lang, 'subject': subject, 'body': body, 'attach': 'خطاب الطلب لهذه الجهة (في الصفحة)'}


def schedule_of(w, made, reqs, docs, rv, st_desk, made_at):
    """The parties, the dates and the validity (design §6, step 3): each item still to come its issuer, the days it usually takes
    (an estimate, desk/lead-times.yaml; with an embassy's legalisation where the item must be legalised) from the day its request
    was sent (or today, not sent yet), so its expected date; one ready message to each party; the expected submission date — the
    latest of the required items' dates; and the documents whose validity ends before it, or during the review that follows."""
    lt = yamlfast.load(LEAD.read_text(encoding='utf-8')) if LEAD.exists() else {}
    pdays, legal, kinds = lt.get('party_days') or {}, int(lt.get('legalisation') or 0), lt.get('kinds') or {}
    today = datetime.date.fromisoformat(made_at[:10])
    sent = st_desk.get('sent') or {}
    pk = made['pk']
    for r in reqs:
        r['conditions'] = item_conditions(pk, r['req'])
    by_key = {p['key']: p for p in rv.get('parties') or []}
    grouped = defaultdict(list)
    for r in reqs:
        if r['state'] != 'missing' or not r.get('party'):
            continue
        kind_of_party = (by_key.get(r['party']) or {}).get('kind') or r['party'].split(':')[0]
        days = int(kinds.get(KIND_OF.get(r['req'])) or pdays.get(kind_of_party) or 30)
        if any(c['id'] == 'legalized' for c in r['conditions']):
            days += legal
        start = datetime.date.fromisoformat(sent[r['party']][:10]) if sent.get(r['party']) else today
        r['due'] = {'days': days, 'from': 'sent' if sent.get(r['party']) else 'today', 'date': (start + datetime.timedelta(days=days)).isoformat(),
                    'estimate': True}
        grouped[r['party']].append(r)
    dec = w.decisions()
    E = dec.get('ectd') or {}
    country = (E.get('country') or (w.load('country.json', {}) or {}).get('code') or made.get('country') or 'EG').upper()
    named = next((c for c in vocab.countries() if c.get('code') == country), {})
    auth = pk.authority.get('name') if isinstance(pk.authority.get('name'), dict) else {}
    sign = dec.get('signatory') or {}
    ctx = {'product': (dec.get('names') or {}).get('product') or (E.get('envelope') or {}).get('invented_name') or 'the product',
           'country_en': named.get('en') or country, 'authority_en': auth.get('en') or made['meta']['id'], 'authority_ar': auth.get('ar') or made['meta']['id'],
           'sender': ', '.join(x for x in (sign.get('name'), sign.get('title'), (E.get('envelope') or {}).get('applicant')) if x) or '—'}
    parties = []
    for key, items in grouped.items():
        p = by_key.get(key) or {'key': key, 'kind': key.split(':')[0]}
        due = max(r['due']['date'] for r in items)
        kind = p.get('kind')
        mail = email_of('en', p.get('name') or key, items, ctx, due) if kind in ('api', 'other') else None
        parties.append({'key': key, 'kind': kind, 'name': p.get('name') or KIND_AR.get(kind) or key, 'due': due, 'sent': sent.get(key),
                        'letter': bool(p.get('letter')), 'items': [r['slot'] for r in items], 'email': mail,
                        'how': None if mail else ('تُطلب من الهيئة عبر بوابتها أو مكاتبها.' if kind == 'authority' else
                                                  'مستندات شركتك: يكتبها البرنامج أو تُعِدّها أنت، ثم تُوقَّع وتُختم.')})
    required = [r for r in reqs if r.get('due') and r['level'] == 'R']
    slowest = max(required, key=lambda r: r['due']['date']) if required else None
    expected = slowest['due']['date'] if slowest else today.isoformat()
    months = (rv.get('clock') or {}).get('total_months')
    review_end = (datetime.date.fromisoformat(expected) + datetime.timedelta(days=int(30.44 * months))).isoformat() if months else None
    validity = []
    for d in docs:
        rd = d.get('reading') or {}
        until = rd.get('valid_until')
        if not until or rd.get('kind') not in DATED or str(until) < today.isoformat():   # an end passed is the document's own problem
            continue
        when = 'before' if str(until) < expected else 'during' if review_end and str(until) < review_end else None
        if when:
            validity.append({'doc': d['id'], 'title': d['title'], 'ctd': d.get('ctd'), 'until': str(until)[:10], 'when': when,
                             'must_be_valid': rd['kind'] in conditions.VALIDITY_KINDS})
    return {'expected': expected, 'from': 'sent' if any(r['due']['from'] == 'sent' for r in required) else 'today', 'estimate': True,
            'slowest': ({'slot': slowest['slot'], 'ctd': slowest['ctd'], 'title': slowest['title'].get('ar') or slowest['title'].get('en'),
                         'party': slowest.get('party'), 'days': slowest['due']['days']} if slowest else None),
            'review_months': months, 'review_end': review_end, 'parties': parties, 'validity': validity}


# ------------------------------------------------------------------------------------------------- submission (step 5)
PAPER = re.compile(r'hard\s*copy', re.I)          # the library's own words for a paper copy («Original …» there means the document itself)


def submission_of(w, reqs, case, st_desk, facts):
    """What the submission needs beside the readiness (design §4 stage 6): his word on «نقدّم؟», the authority's portal data
    ready to copy, the cover letter's item, and what the library says goes on paper (a hard copy or an original), each with its
    words. Samples are not in the library: never listed as if they were."""
    dec = w.decisions()
    E = dec.get('ectd') or {}
    env, prod = E.get('envelope') or {}, E.get('product') or {}
    actives = [f for f in facts if f['kind'] == 'composition' and any(v.get('reference') for v in f['values'])
               and any(n.lower() in f['key'] for n in env.get('inn') or [])]
    strength = '، '.join(f"{f['name'].split('«')[1].split('»')[0]} {next(v['shown'] for v in f['values'] if v.get('reference'))}" for f in actives)
    portal = [(label, value) for label, value in (
        ('رقم الطلب (UUID)', env.get('identifier')), ('الاسم التجاري', env.get('invented_name')),
        ('المادة الفعالة وتركيزها', strength or '، '.join(env.get('inn') or [])), ('الشكل الصيدلي', prod.get('dosageform')),
        ('المتقدم', env.get('applicant')), ('مصنّع المستحضر', prod.get('manufacturer') or E.get('manufacturer')),
        ('مصنّعو المواد الفعالة', '، '.join(f"{n}: {(v or {}).get('manufacturer')}" for n, v in (E.get('substances') or {}).items()
                                          if isinstance(v, dict) and v.get('manufacturer'))),
        ('نوع التسجيل', REG_AR.get(env.get('registration'), env.get('registration'))), ('نوع الطلب', SUBMISSION_AR.get(env.get('submission_type'), env.get('submission_type'))),
        ('التسلسل', env.get('sequence')), ('رقم التتبع', env.get('tracking') or None), ('دواعي الاستعمال', E.get('indication'))) if value]
    paper = []
    for r in reqs:
        if r['state'] == 'not_applicable':
            continue
        said = ' '.join(x for x in (r.get('acceptance'), r.get('how_en')) if x)
        hit = [t.strip(' ()') for t in re.split(r'(?<=[.;])\s+', said) if PAPER.search(t)]
        if hit:
            paper.append({'slot': r['slot'], 'ctd': r['ctd'], 'title': r['title'].get('ar') or r['title'].get('en'),
                          'words': '؛ '.join(h.rstrip('.) ') for h in hit)[:240], 'state': r['state']})
    cover = next((r for r in reqs if r['req'] == 'M1-43'), None)
    return {'decision': st_desk.get('submit'), 'tracking': env.get('tracking') or None, 'portal': [{'label': a, 'value': b} for a, b in portal],
            'paper': paper, 'cover': {'slot': cover['slot'], 'state': cover['state'], 'documents': cover['documents']} if cover else None}


def conflict_question(f, docs):
    """A value the documents state otherwise, asked: settled when every wrong copy in the submitted file is corrected — a wrong copy
    outside it (kept for reference, left out) is not the file's, and one held there only is settled."""
    ref = [v for v in f['values'] if v.get('reference')]
    held = [i for d in docs for i in d['issues'] if i['kind'] == 'conflict' and i.get('fact') == f['key']]
    inside = [i for i in held if not i.get('out')]
    settled = [i['resolved'] for i in inside if i.get('resolved')] or ([OUT_ONLY] if held and not inside else [])
    return {'kind': 'conflict', 'fact': f['key'], 'text': f"{f['name']}: {' أم '.join(v['shown'] for v in f['values'])}؟",
            'reference': ref[0]['shown'] if ref else None, 'open': not held or len(settled) < len(inside), 'settled': settled}


def provisional(w):
    """Before Claude's decisions the decisions file holds no case: the list is then made for the drug substances the cut named (its
    3.2.S folders), or one substance yet unnamed — a first list, said as such, made again once the case is decided. Nothing is
    written: the engine reads this view of the file in this process only."""
    dec = w.decisions()
    E = dec.get('ectd') or {}
    if E.get('substances'):
        return None
    names = sorted({m.group(1) for d in (w.load('plan.json', {}) or {}).get('docs') or []
                    for m in [re.search(r'/3\.2\.S ([^/]+)/', d['path'])] if m})
    return {**dec, 'ectd': {**E, 'substances': {n: {} for n in names or ['المادة الفعالة']}}}


def build(work, country=None, at=None):
    """The model of the dossier in <work>, saved as model.json; returned. `at`: the stage it follows; after the reports it is
    the dossier's whole model, kept (model-full.json) for the next one to say what changed since."""
    w = Work(work)
    if not w.load('plan.json'):
        raise SystemExit('لم يُقسَّم الملف بعد: النموذج يُبنى من نتائج المحرك بعد مرحلة التقسيم والتجميع.')
    first = provisional(w)
    if first:                                              # this Work, in this process, reads the first case in place of the file
        files = w.load
        w.load = lambda name, default=None: first if name == 'dossier.json' else files(name, default)
    code, chose = country_of(w, country)
    tmp = Path(tempfile.mkdtemp(prefix='model-', dir=w.tmp))
    kept_readings = extract.READ_DIR                       # the full program's store points the reader's cache at itself: restored
    try:
        with contextlib.redirect_stdout(io.StringIO()):            # the engine's own lines of its full program: not this report's
            made = ebox.make(w, code, root=tmp / 'ebox', built=True)
        st, did = made['st'], made['did']
        board = st.board(did)
        slots = st.slots(did)
        page = Checker(w).page
        docs, texts = documents_of(w, made, page, package_of(w, at))
        facts = facts_of(w, docs, page, texts, api_nodes_of(slots))
        findings = findings_of(w, docs)
        rv, review = review_of(w, slots)
        lib = Library()
        bd = w.load('build.json', {}) or {}
        settled = (w.load('dossier.json', {}) or {}).get('settled')
        document_issues(docs, findings, facts, settled)
        au = made['pk'].authority.get('name') if isinstance(made['pk'].authority.get('name'), dict) else {}
        reqs = requirements_of(board, docs, review, lib, rv, bd, au.get('ar') or au.get('en'), settled)
        st_desk = json.loads((w.root / 'desk' / 'state.json').read_text(encoding='utf-8')) if (w.root / 'desk' / 'state.json').exists() else {}
        apply_choices(reqs, st_desk)
        triage(reqs)
        made_at = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')      # as the worker writes its times
        letters = after_submission(w, reqs, slots, made_at)
        expected_q = anticipated_of(w, reqs, slots, code)
        case = case_of(w, made, code, chose)
        case['check'] = st_desk.get('case_check')
        case['first'] = bool(first)                        # a first list, before the case is decided
        assessment = assessment_of(reqs, case, st_desk)
    finally:
        extract.READ_DIR = kept_readings
        shutil.rmtree(tmp, ignore_errors=True)
    pages = pages_of(w)
    schedule = schedule_of(w, made, reqs, docs, rv, st_desk, made_at)
    submission = submission_of(w, reqs, case, st_desk, facts)
    questions = []
    for f in facts:
        if f['conflict']:
            questions.append(conflict_question(f, docs))
    for q in st_desk.get('questions') or []:
        if q.get('answer') is None:
            questions.append({'kind': 'confirm', 'question': q.get('id'), 'text': f"{q.get('item')}: {q.get('value')}؟", 'why': q.get('why'),
                              'options': [o.get('value') for o in q.get('options') or []], 'open': True})
    decisions = decisions_of(w, docs, st_desk)
    parties = parties_of(rv, reqs)
    ready = readiness_of(w, reqs, rv)
    st_count = defaultdict(int)
    for r in reqs:
        st_count[r['state']] += 1
    req_n = ready['administrative']['required']
    model = {
        'version': VERSION, 'made': {'at': made_at, 'program': program_now(), 'stage': at},
        'case': case, 'assessment': assessment, 'readiness': ready, 'schedule': schedule, 'submission': submission, 'letters': letters, 'anticipated': expected_q,
        'questions': questions, 'requirements': reqs, 'documents': docs, 'facts': facts,
        'findings': findings, 'review': [r for r in review if not r['missing'] and not r['items']],
        'decisions': decisions, 'parties': parties, 'pages': pages,
        'knowledge': {'library': lib.ok, 'records': sum(1 for r in reqs if r['reference']),
                      'sources': sorted({c['code'] + (f" v{c['version']}" if c.get('version') else '') for r in reqs for c in r['reference']
                                         if c.get('code')})},
        'counts': {'requirements': len(reqs), 'by_state': dict(st_count), 'required': req_n,
                   'coverage': round(100 * ready['administrative']['covered'] / req_n) if req_n else None,
                   'critical_open': sum(1 for r in reqs for i in r['issues'] if i['severity'] == 'critical' and open_issue(i))
                   + sum(1 for r in reqs if r['state'] == 'missing'),
                   'documents': len(docs), 'not_placed': sum(1 for d in docs if d.get('not_placed')),
                   'documents_with_problem': sum(1 for d in docs if d.get('worst')),
                   'facts': len(facts), 'conflicts': sum(1 for f in facts if f['conflict']),
                   'questions': sum(1 for q in questions if q['open']), 'decisions': len(decisions), 'pages': pages['total'],
                   'pages_without_place': len(pages['without_place'])},
    }
    model['changes'] = CH.compare(CH.kept(w.root), model)
    w.save('model.json', model)
    if at == 'report':
        w.save('model-full.json', model)
    return model


# ------------------------------------------------------------------------------------------------------------------- the report
def source_label(src):
    """Where a value of the case comes from, in words."""
    kind, by = src.get('kind'), src.get('by')
    if kind == 'pack':
        return 'قواعد الجهة'
    if kind == 'choice':
        return {'you': 'اختيارك', 'claude': 'اختيار Claude'}.get(by, 'الافتراضي: لم تُختر دولة')
    return {'you': 'قرارك', 'claude': 'قرار Claude', 'program': 'قواعد البرنامج'}.get(by, f'قرار {by}')


def source_words(docs, s):
    d = docs.get(s['doc']) or {}
    t = f"{d.get('ctd') or ''} {d.get('title') or ''}".strip() or 'مستند'
    return t + (f" (ص {s['in']} من الوارد)" if s.get('in') else f" (ص {s['page']})" if s.get('page') else '')


def ref_words(r):
    out = []
    for c in r['reference'][:2]:
        x = ' '.join(filter(None, [c.get('code'), f"v{c['version']}" if c.get('version') else None]))
        if c.get('at'):
            x += f'، {c["at"]}'
        if c.get('effective'):
            x += f' (سارٍ منذ {c["effective"]})'
        if c.get('status') == 'draft':
            x += ' — مسودة'
        out.append(x)
    return '؛ '.join(out) or '؛ '.join(r.get('pack_sources') or []) or '—'


def notes_said(r):
    """An item's notes as the report says them: its open notes as problems, the worst first (four, then counted); a note corrected or
    settled as done, with what was done, once (his order of 7/12); a note of a document outside the submitted file is not the item's."""
    order = lambda i: SEV.index(i['severity']) if i['severity'] in SEV else 9      # noqa: E731
    shown = sorted((i for i in r['issues'] if open_issue(i)), key=order)
    done = list(dict.fromkeys(f"{i['text']} — {i['resolved']}" for i in sorted(r['issues'], key=order) if i.get('resolved') and not i.get('out')))
    act = [f"{SEV_AR.get(i['severity'], i['severity'])}: {i['text']}" for i in shown[:4]]
    if len(shown) > 4:
        act.append(f"و{count(len(shown) - 4, 'ملاحظة')} أخرى في النموذج")
    act += [f"عولجت: {x}" for x in done[:4]] + ([f"و{count(len(done) - 4, 'ملاحظة')} أخرى عولجت"] if len(done) > 4 else [])
    return act or ['—']


def report(work, model=None):
    """The model as a report in formal Arabic: report/model-report.{html,pdf,docx}."""
    from dossier_engine.combined.report import Doc, write
    w = Work(work)
    m = model or w.load('model.json')
    docs = {d['id']: d for d in m['documents']}
    c, r3 = m['counts'], m['readiness']
    name = m['case'].get('product') or 'الملف'
    auth = (m['case']['authority'].get('name') or {}).get('ar') or m['case']['authority']['id']
    doc = Doc(f'نموذج الملف: {name}', f"{auth} · بُني من نتائج المحرك في {m['made']['at'][:10]}"
              + (f" · البرنامج رقم {m['made']['program']}" if m['made'].get('program') else ''))
    doc.h1('الخلاصة')
    by = c['by_state']
    doc.ul([f"المتطلبات المطلوبة لهذه الحالة: {count(c['required'], 'بند')}، المغطّى منها {c['coverage']}٪."
            if c['coverage'] is not None else None,
            f"موجود سليم: {by.get('present', 0)} · موجود وفيه مشكلة: {by.get('issue', 0)} · ناقص: {by.get('missing', 0)} · "
            f"اختياري لم يُقدَّم: {by.get('optional', 0)} · لا ينطبق: {by.get('not_applicable', 0)}.",
            f"التعارضات بين المستندات: {count(c['conflicts'], 'تعارض')}؛ والأسئلة التي تنتظر قرارك: {count(c['questions'], 'سؤال')}.",
            f"الصفحات الواردة: {count(c['pages'], 'صفحة')}، بلا مكان: {c['pages_without_place']}.",
            f"المستندات: {count(c['documents'], 'مستند')}، منها {c['not_placed']} خارج بنود الجهة (السبب في جدول المستندات)."])
    A = m.get('assessment')
    if A:
        doc.h1('التقييم الأولي')
        doc.p('نوع الملف: ' + ' · '.join(x['value'] for x in A['type']) + '.' if A['type'] else 'لم يُحدَّد نوع الملف بعد.')
        if A.get('state') == 'waiting':
            doc.p('ينتظر التقييم مراجعتك قبل أن يكتب البرنامج شيئًا أو يطلب شيئًا من أحد.')
        elif A.get('state') == 'done':
            doc.p('راجعتَ التقييم واعتمدته' + (f" يوم {date_ar(A['done_at'][:10])}" if A.get('done_at') else '') + (f": {A['note']}" if A.get('note') else '.'))
        k = A['counts']
        doc.table(['البنود', 'عددها', 'التفصيل'], [
            [TRI_AR['have'], k['have'], f"منها ما قلتَ إنه موجود ولم يوضع بعد: {A['claimed']}" if A['claimed'] else '—'],
            [TRI_AR['make'], k['make'], 'من صفحات الملف؛ وما لا تذكره الصفحات يبقى فراغًا تكمله أنت.'],
            [TRI_AR['provide'], k['provide'], '، '.join(f"{g['name']}: {g['n']}" for g in A['provide_by']) or '—'],
            [TRI_AR['exempt'], k['exempt'], 'أسبابها في «ما لا ينطبق على هذه الحالة».'],
            [TRI_AR['optional'], k['optional'], '—']])
        give = [r for r in m['requirements'] if r['tri']['word'] == 'provide']
        if give:
            doc.h2('ما يلزم أن توفّره، ومن يُصدره')
            doc.table(['البند', 'المتطلب', 'يُصدره', 'ملاحظة'], [[r['ctd'], (r['title'].get('ar') or r['title'].get('en'))
                                                                + (f" — {r['substance']}" if r.get('substance') else ''),
                                                                r['tri']['from']['name'], r['tri']['note'] or '—'] for r in give])
        make = [r for r in m['requirements'] if r['tri']['word'] == 'make']
        if make:
            doc.h2('ما يُعِدّه البرنامج')
            doc.table(['البند', 'المتطلب', 'كيف'], [[r['ctd'], (r['title'].get('ar') or r['title'].get('en'))
                                                    + (f" — {r['substance']}" if r.get('substance') else ''), r['tri']['note'] or '—'] for r in make])
    doc.h1('الجاهزية بثلاثة مستويات')
    t, a, s = r3['technical'], r3['administrative'], r3['scientific']
    doc.table(['المستوى', 'الحكم', 'التفاصيل'], [
        ['سليم تقنيًا (فحص eCTD)', 'سليم' if t['ok'] else 'غير سليم' if t['ran'] else 'لم يُفحص بعد',
         (f"قواعد راسبة: {t['failed']}" + (f" ({'، '.join(t['ectd32_failed'][:6])})" if t['ectd32_failed'] else '')) if t['ran'] else '—'],
        ['كامل إداريًا (قائمة الجهة)', 'كامل' if a['ok'] else 'غير كامل',
         f"ناقص: {len(a['missing'])} · موجود وفيه مشكلة: {len(a['with_issue'])} · من {a['required']}"],
        ['سليم علميًا (المراجعة كمقيّم الهيئة)', VERDICT_AR.get(s['verdict'], 'لم يُراجع بعد') if s['ran'] else 'لم يُراجع بعد',
         (f"حرجة {s['critical']} · مهمة {s['major']} · شكلية {s['minor']}" + (f" — {s['why'][:220]}" if s.get('why') else '')) if s['ran'] else '—'],
    ])
    doc.h1('الأسئلة التي تنتظر قرارك')
    rows, done = [], []
    for q in m['questions']:
        if q['kind'] == 'conflict':
            f = next(x for x in m['facts'] if x['key'] == q['fact'])
            where = [f"{v['shown']}: " + '، '.join(source_words(docs, s_) for s_ in v['sources'][:4]) for v in f['values']]
            ref = f"المرجع 3.2.P.1: {q['reference']}" if q.get('reference') else 'لا مرجع يُرجَّح به'
            (rows if q['open'] else done).append(['تعارض', q['text'], where, [ref] + list(q.get('settled') or [])])
        else:
            rows.append(['تأكيد', q['text'], q.get('why') or '—', 'الخيارات: ' + ('، '.join(map(str, q.get('options') or [])) or '—')])
    if rows:
        doc.table(['النوع', 'السؤال', 'المواضع أو السبب', 'ملاحظة'], rows)
    else:
        doc.p('لا توجد أسئلة مفتوحة.')
    if done:
        doc.h2('تعارضات حُسمت بتصحيح النسخة المقدَّمة')
        doc.table(['النوع', 'التعارض', 'المواضع', 'ما صُحِّح'], done)
    doc.h1('الحالة')
    doc.table(['البيان', 'القيمة', 'مصدرها'], [[v['label'], f"{v['value']}" + (f" ({v['code']})" if v.get('code') and v['code'] != v['value'] else ''),
                                             source_label(v['source'])] for v in m['case']['values']])
    doc.h1('قائمة المطلوب')
    doc.p('كل متطلب من قواعد الجهة لهذه الحالة، بحالته ودليله (المستند وصفحاته)، وما فيه من مشكلة أو كيف يُستكمل، ومرجعه في المكتبة.')
    for mod in sorted({r['module'] for r in m['requirements']}, key=lambda x: int(x) if str(x).isdigit() else 9):
        rows = []
        for r in m['requirements']:
            if r['module'] != mod or r['state'] == 'not_applicable':
                continue
            ev = [f"{docs[i]['title']}" + (f" (ص {ranges(docs[i]['pages'])} من الوارد)" if docs[i].get('pages') else
                                          f" ({ORIGIN_AR.get(docs[i]['origin'], '')})") for i in r['documents']]
            if r['state'] in ('missing', 'optional'):
                o = r.get('obtain') or {}
                todo = [BUILD_AR.get(o.get('state'), '') + (f": {o['note']}" if o.get('note') else '') if o else None,
                        out_note(r) if r.get('out') and not o else r.get('how') if not o else None]
                ev = ['—']
                act = [x for x in todo if x] or ['—']
            else:
                act = notes_said(r)
            title = (r['title'].get('ar') or r['title'].get('en')) + (f" — {r['substance']}" if r.get('substance') else '')
            rows.append([r['ctd'], title, STATE_AR[r['state']], ev, act, ref_words(r)])
        if rows:
            doc.h2(f'Module {mod}')
            doc.table(['البند', 'المتطلب', 'الحالة', 'الدليل', 'المشكلة أو التصرف', 'المرجع'], rows)
    na = [r for r in m['requirements'] if r['state'] == 'not_applicable']
    if na:
        doc.h2('ما لا ينطبق على هذه الحالة')
        doc.table(['البند', 'المتطلب', 'السبب'], [[r['ctd'], r['title'].get('ar') or r['title'].get('en'),
                                                  next((y.get('ar') for y in r['why'] if y.get('ar')), LEVEL_AR.get(r['level']))] for r in na])
    doc.h1('سجل الحقائق')
    doc.p('كل قيمة بكل موضع ذُكرت فيه. قيمتان مختلفتان للحقيقة نفسها تعارضٌ يصبح سؤالًا.')
    rows = []
    for f in m['facts']:
        for v in f['values']:
            settled = next((q for q in m['questions'] if q['kind'] == 'conflict' and q['fact'] == f['key'] and not q['open']), None)
            rows.append([f['name'], v['shown'] + (' (المرجع)' if v.get('reference') else ''), [source_words(docs, s_) for s_ in v['sources'][:6]],
                         ('تعارض حُسم بتصحيح' if settled else 'تعارض') if f['conflict'] else '—'])
    doc.table(['الحقيقة', 'القيمة', 'مواضعها', 'تعارض'], rows) if rows else doc.p('لم تُقرأ حقائق.')
    doc.h1('القرارات')
    doc.table(['القرار', 'الموضوع', 'الاختيار', 'صاحبه', 'الدليل'],
              [[d['what'], d.get('subject') or '—', d.get('choice') or '—', OWNER_AR.get(d['by'], d['by']) + (' (مفتوح)' if d.get('open') else ''),
                d.get('evidence') or '—'] for d in m['decisions']])
    sc = m.get('schedule') or {}
    if sc:
        doc.h1('المواعيد والصلاحيات')
        sl = sc.get('slowest')
        doc.p(f"الموعد المتوقع للتقديم: {date_ar(sc['expected'])} (تقدير)" + (f"، ويحدده أبطأ ناقص: {sl['ctd']} {sl['title']} ({count(sl['days'], 'يوم')} من "
              + ('إرسال طلبه' if sc.get('from') == 'sent' else 'اليوم، لم يُرسل طلبه بعد') + ')' if sl else '') + '.'
              + (f" وتنتهي المراجعة المتوقعة نحو {date_ar(sc['review_end'])} ({sc['review_months']} أشهر)." if sc.get('review_end') else ''))
        doc.p('المدد تقديرية من جدول البرنامج (desk/lead-times.yaml)، تُعدَّل إن اختلفت عن تجربتك؛ والشكل المطلوب لكل مستند من قواعد الهيئة.')
        if sc.get('validity'):
            doc.table(['المستند', 'صالح حتى', 'التنبيه'], [[f"{v.get('ctd') or ''} {v['title']}".strip(), date_ar(v['until']),
                                                          WHEN_AR[v['when']] + ('، وتطلب الهيئة سريانه يوم التقديم' if v.get('must_be_valid') else '')]
                                                         for v in sc['validity']])
        else:
            doc.p('لا مستند تُعرف صلاحيته ينتهي قبل التقديم أو أثناء المراجعة.')
    if m['parties']:
        doc.h1('الجهات والطلبات')
        by_slot = {r['slot']: r for r in m['requirements']}
        due_of = {p['key']: p for p in sc.get('parties') or []}
        doc.table(['الجهة', 'البنود المطلوبة منها', 'الموعد المتوقع', 'خطاب الطلب ورسالته'],
                  [[p['name'], [f"{by_slot[s_]['ctd']} {by_slot[s_]['title'].get('ar') or by_slot[s_]['title'].get('en')}" for s_ in p['items'][:12]]
                    + ([f"و{count(len(p['items']) - 12, 'بند')} أخرى"] if len(p['items']) > 12 else []),
                    date_ar(due_of[p['key']]['due']) + ' (تقدير)' if p['key'] in due_of else '—',
                    ('كُتب' if p['letter'] else ('لا يُكتب: مستندات الشركة تُكتب ولا تُطلب' if p['kind'] == 'company' else 'لم يُكتب'))
                    + (f"؛ الرسالة: «{due_of[p['key']]['email']['subject']}»" if (due_of.get(p['key']) or {}).get('email') else '')]
                   for p in m['parties']])
    doc.h1('المستندات')
    by_slot = {r['slot']: r for r in m['requirements']}
    rows = []
    for d in m['documents']:
        rd = d.get('reading') or {}
        read = '، '.join(x for x in [rd.get('kind') if rd.get('kind') not in (None, 'other') else None,
                                     f"رقم {rd['number']}" if rd.get('number') else None, rd.get('issuer'),
                                     f"صدر {rd['issued']}" if rd.get('issued') else None, f"صالح حتى {rd['valid_until']}" if rd.get('valid_until') else None,
                                     {'ar': 'عربي', 'en': 'إنجليزي', 'ar+en': 'عربي وإنجليزي'}.get(rd.get('language'))] if x) or '—'
        rq = by_slot.get(d.get('slot')) if d.get('slot') else None
        np_ = d.get('not_placed') or {}
        place = f"{rq['ctd']} {rq['title'].get('ar') or rq['title'].get('en')}" if rq else (d.get('slot') or '').split('@')[0] if d.get('slot') else {
            'not_asked': 'لا يطلبه جدول الجهة لهذه الحالة', 'unplaced': 'بلا بند عند الجهة',
            'replaced': 'حلّ محله ملف قدّمه صاحب الملف' if np_.get('by') == 'supplied' else 'حلّ محله ما كُتب من جديد'}.get(np_.get('why'), 'بلا بند')
        open_ = [i for i in d.get('issues') or [] if open_issue(i)]
        probs = ([f"خارج الملف المقدَّم: {d.get('out_why')}"] if d.get('in_package') is False else
                 [f"{SEV_AR.get(d['worst'], '')}: {count(len(open_), 'ملاحظة')}"] if open_ else ['—']) + list(dict.fromkeys(
            i['resolved'] for i in d.get('issues') or [] if i.get('resolved')))
        rows.append([f"{d.get('ctd') or ''} {d['title']}".strip(), ORIGIN_AR.get(d['origin'], d['origin']),
                     ranges(d['pages']) if d.get('pages') else '—', place, read, probs])
    doc.table(['المستند', 'أصله', 'صفحاته في الوارد', 'بنده', 'قراءته', 'ملاحظاته'], rows)
    loose = [f for f in m['findings'] if not f['documents']] + [r for r in m['review']]
    if loose:
        doc.h2('ملاحظات على الملف كله')
        doc.table(['الدرجة', 'الملاحظة', 'التصرف'], [[SEV_AR.get(x.get('severity'), x.get('severity') or '—'), x['text'], x.get('action') or '—']
                                                    for x in loose])
    doc.h1('الصفحات الواردة')
    pg = m['pages']
    doc.p(f"{count(pg['total'], 'صفحة')}: في المستندات {pg['in_documents']}، ومستبعدة {pg['left_out']}، ومكررة {pg['repeated']}، "
          f"وبلا مكان {len(pg['without_place'])}.")
    kind_ar = {'document': 'في مستند', 'left_out': 'مستبعدة', 'repeated': 'مكررة', 'none': 'بلا مكان'}
    doc.table(['الصفحات', 'مكانها', 'التفصيل'], [[x['pages'], kind_ar[x['kind']],
                                                  (f"نسخة من الصفحات {x['what']}" if x['kind'] == 'repeated' else x['what']) or '—']
                                                 for x in pg['map']])
    sb = m.get('submission') or {}
    if sb:
        doc.h1('التقديم')
        dcs = sb.get('decision') or {}
        doc.p(('قرّرتَ التقديم' if dcs.get('go') else 'قرّرتَ التأجيل') + (f": {dcs['note']}" if dcs.get('note') else '') + '.' if dcs else
              'لم تقرّر التقديم بعد: القرار لك بعد مستويات الجاهزية الثلاثة.')
        if sb.get('portal'):
            doc.table(['بيانات بوابة الهيئة', 'القيمة'], [[x['label'], x['value']] for x in sb['portal']])
        if sb.get('cover'):
            doc.p(f"خطاب التغطية ({sb['cover']['slot']}): {STATE_AR.get(sb['cover']['state'], sb['cover']['state'])}.")
        if sb.get('paper'):
            doc.table(['ما يُسلَّم ورقيًا', 'من نص المتطلب', 'حالته'], [[f"{x['ctd']} {x['title']}", x['words'], STATE_AR.get(x['state'], x['state'])]
                                                                       for x in sb['paper']])
        doc.p('العينات لا تذكرها مكتبة المعرفة بعد، فلا تُسرد هنا.')
    for L in m.get('letters') or []:
        doc.h1(f"خطاب الهيئة بتاريخ {date_ar(L['date'])}" + (f" (رقم {L['number']})" if L.get('number') else ''))
        doc.p((f"الرد مطلوب قبل {date_ar(L['due'])}" + (f"، والباقي {count(L['days_left'], 'يوم')}" if (L.get('days_left') or 0) > 0 else '') + '. ')
              if L.get('due') else 'لم يذكر الخطاب موعدًا للرد. ' + f"النقاط المفتوحة: {L['open']} من {len(L['points'])}.")
        doc.table(['النقطة', 'القسم', 'السؤال', 'حالتها'], [[q['no'], q.get('ctd') or '—', q['text'],
                                                           'أُجيب: ' + q['answer'] if q.get('state') == 'answered' else 'مفتوحة'] for q in L['points']])
    if m.get('anticipated'):
        doc.h1('أسئلة متوقعة من خطابات سابقة')
        doc.p('ما سألته الهيئة في ملفات سابقة لك للدولة نفسها، على البند الذي يقع فيه قسمه هنا: يُراجَع قبل التقديم.')
        doc.table(['البند', 'السؤال', 'تاريخ الخطاب'], [[x.get('ctd') or '—', x['text'], date_ar(x['letter_date']) if x.get('letter_date') else '—']
                                                     for x in m['anticipated']])
    ch = m.get('changes')
    if ch and ch.get('count'):
        doc.h1('ما تغيّر منذ آخر نموذج كامل')
        doc.p(f"منذ {ch['since'][:16].replace('T', ' ')}: المغطّى من المطلوب {ch['coverage'][0]}٪ ثم {ch['coverage'][1]}٪.")
        rows = [[x['ctd'], x['title'], STATE_AR.get(x['before'], 'لم يكن في القائمة'), STATE_AR.get(x['after'], 'خرج من القائمة')] for x in ch['items']]
        if rows:
            doc.table(['البند', 'المتطلب', 'كان', 'صار'], rows)
        dd = ch['documents']
        lines = ([f"مستند جديد: {x['ctd']} {x['title']}" for x in dd['added']] + [f"مستند تغيّر: {x['ctd']} {x['title']}" for x in dd['changed']]
                 + [f"مستند خرج: {x['ctd']} {x['title']}" for x in dd['removed']]
                 + [f"{x['name']}: {'، '.join(x['before']) or '—'} ← {'، '.join(x['after']) or '—'}" for x in ch['facts']]
                 + [f"قرار: {x['what']}{(' — ' + x['subject']) if x.get('subject') else ''}: {x.get('choice') or ''} ({OWNER_AR.get(x['by'], x['by'])})"
                    for x in ch['decisions']])
        if lines:
            doc.ul(lines)
    doc.h1('حدود هذه النسخة من النموذج')
    doc.ul(['درجة الثقة في كل قرار لا يسجّلها المحرك اليوم؛ فلا تُذكر، ولا تُخمَّن.',
            'المواقع (التصنيع والتعبئة والفحص والإفراج) كيانات مستقلة بشهاداتها لم تُبنَ بعد؛ تظهر شهاداتها اليوم مستنداتٍ في بنودها.',
            'مدد الحصول على المستندات تقديرية من جدول البرنامج، فالمواعيد المبنية عليها تقديرية كذلك.',
            'قراءة المستند (نوعه ورقمه ومُصدره وتاريخه) آلية بقواعد البرنامج؛ تُراجَع قبل الاعتماد عليها.',
            f"المرجع من مكتبة المعرفة: {count(m['knowledge']['records'], 'بند')} لها سجل بمصدره ونسخته وتاريخ سريانه."])
    out = write(doc, 'model-report', w)
    return out


# ------------------------------------------------------------------------------------------------------------- the page's view
AT_AR = {'checks': 'قائمة أولى قبل قرارات الحالة', 'decide': 'بعد قرارات الحالة', 'ectd': 'بعد الملف الإلكتروني ومراجعته، قبل التقرير',
         'report': 'بعد البناء والمراجعة'}


def page_view(m, at=None):
    """What the desk page shows of the model (dossiers/<id>.model): the case with each value's source and his word on it, readiness
    on three levels, the conflicts, and the list by CTD module — each item its state, its evidence, its first problem or how it is
    obtained, its party and his choice. Not applicable items are counted, not listed. No path, nothing of the machine."""
    docs = {d['id']: d for d in m['documents']}
    by_slot = {r['slot']: r for r in m['requirements']}
    mods = {}
    for r in m['requirements']:
        if r['state'] == 'not_applicable' and not r.get('choice'):
            continue
        open_ = sorted((i for i in r['issues'] if open_issue(i)), key=lambda i: SEV.index(i['severity']))
        ev = [docs[i]['title'] + (f" (ص {ranges(docs[i]['pages'])})" if docs[i].get('pages') else f" — {ORIGIN_AR.get(docs[i]['origin'], '')}")
              for i in r['documents'][:2] if i in docs]
        o = r.get('obtain') or {}
        act = (BUILD_AR.get(o.get('state'), '') + (f": {o['note']}" if o.get('note') else '')) if o else \
            out_note(r) if r.get('out') else (r.get('how') or '')
        mods.setdefault(str(r['module']), []).append({
            'slot': r['slot'], 'ctd': r['ctd'], 'title': r['title'].get('ar') or r['title'].get('en'), 'sub': r.get('substance'),
            'state': r['state'], 'level': r['level'], 'ev': ev, 'more': max(0, len(r['documents']) - 2),
            'issue': f"{SEV_AR[open_[0]['severity']]}: {open_[0]['text']}"[:400] if open_ else None, 'issues': len(open_),
            'act': act[:300] if r['state'] in ('missing', 'optional') else None, 'party': r.get('party'), 'choice': r.get('choice'),
            'due': (r.get('due') or {}).get('date'), 'expect': (r.get('expect') or [])[:2],
            'tri': r['tri']['word'], 'from': (r['tri'].get('from') or {}).get('name'), 'tnote': (r['tri'].get('note') or '')[:300] or None,
            'claimed': r['tri']['claimed'], 'party_kind': r['issuer']['kind']})
    c = m['counts']
    r3 = m['readiness']
    return {
        'at': m['made']['at'], 'stage': at, 'stage_ar': AT_AR.get(at), 'program': m['made'].get('program'),
        'case': [{'label': v['label'], 'value': str(v['value']) + (f" ({v['code']})" if v.get('code') and v['code'] != v['value'] else ''),
                  'source': source_label(v['source'])} for v in m['case']['values']],
        'case_check': m['case'].get('check'), 'first': bool(m['case'].get('first')),
        'assessment': {**m['assessment'], 'exempt': m['assessment']['exempt'][:120], 'exempt_more': max(0, len(m['assessment']['exempt']) - 120)},
        'readiness': {'technical': {k: r3['technical'][k] for k in ('ok', 'ran', 'failed')} | {'rules': r3['technical']['ectd32_failed'][:6]},
                      'administrative': {k: r3['administrative'][k] for k in ('ok', 'required', 'covered')}
                      | {'missing': len(r3['administrative']['missing']), 'with_issue': len(r3['administrative']['with_issue'])},
                      'scientific': {k: r3['scientific'][k] for k in ('ok', 'ran', 'verdict', 'critical', 'major')}
                      | {'verdict_ar': VERDICT_AR.get(r3['scientific']['verdict']), 'why': (r3['scientific'].get('why') or '')[:300] or None}},
        'counts': {k: c[k] for k in ('requirements', 'required', 'coverage', 'critical_open', 'documents', 'facts', 'conflicts', 'questions',
                                     'pages', 'pages_without_place')} | {'by_state': c['by_state']},
        'conflicts': [{'text': q['text'], 'open': q['open'], 'reference': q.get('reference'), 'settled': q.get('settled') or []}
                      for q in m['questions'] if q['kind'] == 'conflict'],
        'modules': [{'module': k, 'items': v} for k, v in sorted(mods.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 9)],
        'dates': {k: (m.get('schedule') or {}).get(k) for k in ('expected', 'from', 'estimate', 'slowest', 'review_months', 'review_end')},
        'parties': [{'key': p['key'], 'kind': p['kind'], 'name': p['name'], 'due': p['due'], 'sent': p['sent'], 'how': p['how'],
                     'email': p['email'], 'items': [{'slot': r['slot'], 'ctd': r['ctd'], 'title': r['title'].get('ar') or r['title'].get('en'),
                                                     'days': r['due']['days'], 'due': r['due']['date'],
                                                     'asked': [asked_words(c, 'ar') for c in r['conditions'] if c['id'] in ASKED]}
                                                    for r in (by_slot[x] for x in p['items'] if x in by_slot)]}
                    for p in (m.get('schedule') or {}).get('parties') or []],
        'validity': (m.get('schedule') or {}).get('validity') or [],
        'changes': CH.trimmed(m.get('changes')),
        'submission': m.get('submission'),
        'letters': [{**{k: L.get(k) for k in ('date', 'number', 'due', 'open', 'days_left')},
                     'points': [{k: q.get(k) for k in ('no', 'text', 'ctd', 'state', 'answer')} for q in L['points']]} for L in m.get('letters') or []],
        'anticipated': len(m.get('anticipated') or []),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description='The one model of a dossier, from the engine\'s results (step 1 of the new design).')
    ap.add_argument('work')
    ap.add_argument('--country')
    ap.add_argument('--no-report', action='store_true')
    ap.add_argument('--at', help='the stage the model follows (checks, decide, ectd, report): said with it in the page')
    a = ap.parse_args(argv)
    m = build(a.work, a.country, a.at)
    files = None if a.no_report else report(a.work, m)
    w = Work(a.work)
    w.save('model-page.json', page_view(m, a.at))
    print(json.dumps({'model': rel(w, w.root / 'model.json'), 'counts': m['counts'],
                      'report': {k: rel(w, v) for k, v in (files or {}).items()}}, ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
