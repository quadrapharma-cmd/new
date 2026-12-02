"""Documents Claude writes for the list's items from the papers read (his words of 2/12: «زود النتايج اللي تقفل بيها نقاط و تعمل منها
مستندات»): each through the engine's own generator (dossier_engine/generate), from the state facts.py makes and the company's sheet — the
composition certificate on the approved composition (and on the new one too while its final approval is pending: he chooses), and the
justification of the equivalence waiver when the dosage form is an aqueous solution at use. What a generator needs and neither the papers
nor the company's sheet give (the signatory before the company's sheet is saved, the reference product) is left as a line to fill and
said, never guessed; every document is a draft until it is signed. The items written become «written» in round.py's findings.

    python3 sheet/docs.py READINGS.json LIST.json OUTDIR [--company COMPANY.json] [--letterhead LETTERHEAD.docx] [--answers A.json]
                          [--today YYYY-MM-DD] [--findings FINDINGS.json]"""
import argparse
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import close as CL  # noqa: E402
import marks as MK  # noqa: E402
import topdf  # noqa: E402
import facts as F  # noqa: E402
import readings as RD  # noqa: E402
import requirements as RQ  # noqa: E402
from dossier_engine.generate import letters, m3tables  # noqa: E402

BLANK = '……………………'
TO_MG = {'mg': Decimal(1), 'g': Decimal(1000), 'gm': Decimal(1000), 'kg': Decimal(1000000), 'mcg': Decimal('0.001'), 'µg': Decimal('0.001'),
         'ug': Decimal('0.001')}


def mg(row):
    """A component's quantity in mg (the certificate's unit), or None when its unit is not one of weight."""
    unit = str(row.get('unit') or 'mg').strip().lower()
    if row.get('qty') in (None, '') or unit not in TO_MG:
        return None
    return Decimal(str(row['qty'])) * TO_MG[unit]


def amount(r):
    return ' '.join(str(x) for x in (r.get('name'), r.get('qty'), r.get('unit')) if x not in (None, ''))


def total_mg(total):
    """«20.5 g» → 20500 (mg); None when the total is not a weight read."""
    m = re.match(r'\s*(\d+(?:\.\d+)?)\s*([a-zµ]+)?', str(total or '').lower())
    if not m:
        return None
    unit = m.group(2) or 'mg'
    return Decimal(m.group(1)) * TO_MG[unit] if unit in TO_MG else None


def signer(company):
    """(company, signatory, title, blanks): from the company's sheet, or lines to fill while it is not saved."""
    c = RD.unwrap(company) if company else {}
    s = c.get('signer') or {}
    out = (c.get('name_en') or c.get('name_ar') or BLANK, s.get('name_en') or s.get('name_ar') or BLANK, s.get('title_en') or s.get('title_ar') or BLANK)
    blanks = [w for w, v in zip(('اسم الشركة', 'اسم المفوَّض بالتوقيع', 'وظيفته'), out) if v == BLANK]
    return out + (blanks,)


def composition_data(C, rows, total):
    P = C.S['product']
    comps, bad = [], []
    for r in rows:
        q = mg(r)
        if q is None:
            bad.append(r.get('name'))
            continue
        comps.append({'name': r.get('name'), 'function': r.get('function') or BLANK, 'qty_mg': q, 'standard': r.get('standard') or BLANK})
    return {'trade_name': (P.get('name') or {}).get('value'), 'dosage_form': (P.get('dosage_form') or {}).get('value'), 'components': comps}, bad


def write_composition(i, C, out, company, letterhead):
    """The composition certificate on the composition the state stands on; and, while a change of composition waits for its final
    approval, on the new one too, named so."""
    firm, who, title, blanks = signer(company)
    variants = []
    rows, total, fds = CL.composition(C)
    variants.append(('approved', rows, total, fds))
    pend = next((p for p in C.S['pending'] if p['kind'] == 'composition_change'), None)
    if pend:
        x = pend['change']['facts']
        variants.append(('new', F.table_rows(x.get('composition')), x.get('total'), [pend['from']]))
    files, notes, srcs = [], [], []
    for which, rows, total, fds in variants:
        if not [r for r in rows if not str(r.get('function') or 'active').lower().startswith('activ')]:
            notes.append(f"لم يُكتب على {'التركيب المعتمد' if which == 'approved' else 'التركيب الجديد'}: لم يُقرأ بيان سواغاته.")
            continue
        data, bad = composition_data(C, rows, total)
        if bad:
            notes.append('وحدة كمية غير وزنية لـ: ' + '، '.join(bad) + '؛ لم تُكتب في الشهادة.')
        data.update(signatory=who, signatory_title=title, company=firm)
        path = Path(out) / f"composition-certificate-{which}.docx"
        _, grand = letters.composition_certificate(data, path, letterhead)
        said = total_mg(total)
        if said is not None and grand != said:
            notes.append(f"مجموع المكونات {grand} mg لا يساوي الوزن الكلي المقروء {total}: تُراجع الكميات.")
        files.append(str(path))
        srcs += fds
    if not files:
        return None
    why = ('كُتبت شهادة التركيب على التركيب المعتمد' + (' وعلى الجديد (يُختار منهما حين تُعرف الموافقة النهائية على تغيير التركيب)' if len(files) > 1 else '')
           + '؛ مسودة حتى توقَّع' + (f"، وتُكمل فيها: {'، '.join(blanks)} من ورقة الشركة" if blanks else '') + '.' + (' ' + ' '.join(notes) if notes else ''))
    return {**CL.found('written', why, srcs), 'files': files}


def write_waiver(i, C, out, company, letterhead):
    """The justification of the equivalence waiver for a product that is an aqueous solution when taken (EDA GL.CAPP.024 §2.2)."""
    if not str(i.get('title_ar') or '').startswith('مبرر الإعفاء'):
        return None
    P = C.S['product']
    form = (P.get('dosage_form') or {}).get('value')
    if not form or not RQ.route_of(form)['aqueous_solution']:
        return None
    firm, who, title, blanks = signer(company)
    rows, total, fds = CL.composition(C)
    act = [r for r in rows if str(r.get('function') or 'active').lower().startswith('activ')] or \
          [{'name': s['name'], 'qty': s.get('strength'), 'unit': ''} for s in C.S['substances']]
    exc = [r.get('name') for r in rows if not str(r.get('function') or 'active').lower().startswith('activ')]
    name = (P.get('name') or {}).get('value')
    text = (f"{name} is a {form.lower()}: it is dissolved in water before use and taken as an oral solution. The Egyptian Drug Authority's "
            'guideline on bioequivalence (GL.CAPP.024, §2.2) lists aqueous oral solutions and powders for reconstitution as a solution '
            'among the products for which bioequivalence data are not required, so no bioequivalence study is submitted. '
            f"Each unit contains: {'; '.join(amount(r) for r in act)}"
            + (f"; excipients: {', '.join(exc)}." if exc else '.') + f" Reference product: {BLANK} (to be named).")
    data = {'trade_name': name, 'section': i.get('ctd') or '5.3.1.2', 'item': 'Bioequivalence study report — waiver', 'justification': text,
            'references': 'EDA GL.CAPP.024 (bioequivalence), §2.2', 'company': firm, 'signatory': who, 'signatory_title': title}
    path = Path(out) / 'be-waiver-justification.docx'
    letters.justification(data, path, letterhead)
    why = ('كُتب مبرر الإعفاء من دراسة التكافؤ (GL.CAPP.024 §2.2)؛ مسودة حتى توقَّع، ويُسمّى فيه المستحضر المرجعي'
           + (f"، وتُكمل: {'، '.join(blanks)} من ورقة الشركة" if blanks else '') + '.')
    return {**CL.found('written', why, [(P.get('dosage_form') or {}).get('from')] + list(fds)), 'files': [str(path)]}


ZONE_IVA = '30 °C ± 2 °C / 65 % RH ± 5 % (climatic zone IVa, EDA stability guidelines)'
SUBMISSION_EN = {'renewal': 'Re-registration', 'new': 'New registration', 'sample': 'Sample / response to laboratory remarks', 'variation': 'Variation'}


def kind_of(C, name, form):
    """The request as the cover letter and the tracking table name it: (submission type, description). A variation says its class
    and the authority's items it files."""
    V = C.variation or {}
    if C.submission == 'variation' and V.get('class'):
        ids = [i for c in V.get('changes') or [] for i in c.get('items') or []]
        return f"Variation {V['class']}", f"Variation ({V['class']}) of {name} ({form}): EDA variation item(s) {', '.join(ids)}"
    kind = SUBMISSION_EN.get(C.submission, C.submission)
    return kind, f"{kind} dossier of {name} ({form})"


def blanks(data, keys):
    """(the data with a line to fill for every needed key the papers do not give, [those keys])."""
    left = [k for k in keys if data.get(k) in (None, '', [])]
    return {**data, **{k: BLANK for k in left}}, left


def said(left, labels=None):
    return ('؛ وتُملأ فيه الخانات: ' + '، '.join((labels or {}).get(k, k) for k in left)) if left else ''


def facts_of(C, company):
    firm, who, title, signer_blanks = signer(company)
    P = C.S['product']
    return firm, who, title, signer_blanks, (RD.unwrap(company) if company else {}), (lambda k: (P.get(k) or {}).get('value'))


def profile_env(C):
    """The case's facts the authority's undertaking clauses turn on (licence, origin, activity…): the engine's profile for the product
    as the papers give it, with the list's case."""
    case = C.case or {}
    sheet = {'country': case.get('country') or 'EG', 'product_class': case.get('product_class') or 'human', 'submission': C.submission or 'new',
             'registration': (C.S['product'].get('licence') or {}).get('value') or case.get('registration') or 'local',
             'dosage_form': (C.S['product'].get('dosage_form') or {}).get('value') or '', 'substances': F.rows(C.S),
             'manufacturers': [{'role': 'finished', 'name': C.maker() or ''}]}
    prof, pack, _, _ = RQ.case_of(sheet)
    return prof.env(pack)


def variations_of(C):
    rows = [{'type': a['what'], 'from': '', 'to': '', 'status': 'final'} for a in C.S['applied']]
    rows += [{'type': p['what'], 'from': '', 'to': '', 'status': 'preliminary' if p['stage'] == 'preliminary' else 'not read'} for p in C.S['pending']]
    return rows


def write_annex1(i, C, out, company, letterhead):
    """The application form (Annex I) and the Arabic undertaking, from the papers, the company's sheet and the state."""
    t = letters.yload(open(letters.TPL / 'annex1.yaml', encoding='utf-8'))
    labels = {f['key']: f['label'] for s in t['sections'] for f in s['fields']} | {f['key']: f['label'] for f in t['contact']}
    firm, who, title, _, c, v = facts_of(C, company)
    form = v('dosage_form')
    price = C.S['price'] or {}
    batches = [d['facts'].get('batch') for f, d in C.of('product_coa') if (d.get('facts') or {}).get('batch')]
    data = {'trade_name': v('name'), 'registration_number': v('reg_no'), 'dosage_form': form,
            'actives_strengths': '; '.join(f"{s['name']} {s.get('strength') or ''}".strip() for s in C.S['substances']),
            'route': RQ.route_of(form)['admin_route'] if form else None,
            'shelf_life': f"{v('shelf_life_months')} months" if v('shelf_life_months') else None, 'price_pack': v('pack'),
            'price': f"{price.get('value')} {price.get('currency') or ''}".strip() if price.get('value') is not None else None,
            'applicant': c.get('name_en') or v('holder'), 'mah': v('holder'), 'manufacturer': C.maker(), 'packager': C.maker(),
            'batch_releaser': C.maker(), 'storage_site': C.maker(), 'registration_type': SUBMISSION_EN.get(C.submission, C.submission),
            'batch_numbers': ', '.join(batches), 'telephone': c.get('phone'), 'email': c.get('email'),
            'contact_person': who if who != BLANK else None, 'signatory': who, 'signatory_title': title, 'company': firm}
    need = [f['key'] for s in t['sections'] for f in s['fields'] if f.get('required')] + [f['key'] for f in t['contact'] if f.get('required')]
    need += ['distributors'] + (['rereg_studies_api_source'] if C.submission == 'renewal' else [])
    data, left = blanks(data, need)
    apis = []
    for s in C.S['substances']:
        std, _ = CL.standard_of(C, s['name'])
        for m in s['makers']:
            if m['state'] == 'approved':
                a, _ = blanks({'option': m.get('option') or 'FULL', 'name_form_specs': f"{s['name']}" + (f" ({std})" if std else ''),
                               'manufacturer_gmp_address': f"{m['name']}, {m.get('site') or m.get('country') or ''}".rstrip(', ')}, ['studies'])
                apis.append(a)
    path = Path(out) / 'application-form-annex1.docx'
    letters.annex1(data, {**profile_env(C), 'apis': apis, 'variations': variations_of(C)}, path)
    return {**CL.found('written', 'كُتب نموذج الطلب والتعهد من الأوراق وورقة الشركة' + said(left, labels) + '.', [C.S['licence_ref']] if C.S['licence_ref'] else []),
            'files': [str(path)], 'blanks': left}


def write_cover(i, C, out, company, letterhead):
    firm, who, title, _, c, v = facts_of(C, company)
    kind, desc = kind_of(C, v('name'), v('dosage_form'))
    data, left = blanks({'trade_name': v('name'), 'sequence': '0000', 'submission_type': kind, 'unit': 'initial', 'tracking': None,
                         'description': desc, 'company': firm, 'signatory': who,
                         'signatory_title': title}, ['trade_name', 'tracking', 'submission_type'])
    path = Path(out) / 'cover-letter.docx'
    letters.cover_letter(data, path)
    return {**CL.found('written', 'كُتب خطاب التغطية للتسلسل 0000' + said(left, {'tracking': 'رقم التتبع'}) + '.', []), 'files': [str(path)], 'blanks': left}


def write_tracking(i, C, out, company, letterhead):
    _, _, _, _, _, v = facts_of(C, company)
    kind, desc = kind_of(C, v('name'), v('dosage_form'))
    path = Path(out) / 'tracking-table.docx'
    letters.tracking_table({'trade_name': v('name') or BLANK, 'sequences': [{'sequence': '0000', 'related': '', 'type': kind or BLANK, 'unit': 'initial',
                                                                              'description': desc, 'date': '', 'tracking': BLANK,
                                                                              'status': 'to be submitted'}]}, path)
    return {**CL.found('written', 'كُتب جدول التتبع بالتسلسل 0000؛ ويُملأ رقم التتبع وتاريخ التقديم.', []), 'files': [str(path)], 'blanks': ['tracking']}


def write_salt(i, C, out, company, letterhead):
    rows, total, fds = CL.composition(C)
    act = [r for r in rows if str(r.get('function') or 'active').lower().startswith('activ')]
    told = [r for r in act if r.get('salt_of') and r.get('mw') and r.get('mw_base')]
    if not act or len(told) != len(act):
        return None
    firm, who, title, blanks_, _, v = facts_of(C, company)
    apis = []
    for r in told:
        q = mg(r)
        claim = q if r.get('claim_as') == 'base' else q * Decimal(str(r['mw_base'])) / Decimal(str(r['mw']))
        apis.append({'name_salt': r['name'], 'name_base': r['salt_of'], 'label_claim_mg': claim.quantize(Decimal('0.001')),
                     'mw_salt': r['mw'], 'mw_base': r['mw_base'], 'mw_ref': r['mw_base']})
    path = Path(out) / 'salt-calculation.docx'
    letters.salt_calc_letter({'trade_name': v('name'), 'apis': apis, 'signatory': who, 'signatory_title': title}, path)
    return {**CL.found('written', 'كُتب حساب المكافئ لكل مادة على صورتها وقاعدتها' + said(blanks_) + '.', fds), 'files': [str(path)]}


def write_stability(i, C, out, company, letterhead):
    """The post-approval stability commitment, beside what the stability item already holds (its state stays the rule's)."""
    firm, who, title, _, c, v = facts_of(C, company)
    data, left = blanks({'trade_name': v('name'), 'strengths': '; '.join(f"{s['name']} {s.get('strength') or ''}".strip() for s in C.S['substances']),
                         'containers': v('pack'), 'long_term_condition': ZONE_IVA,
                         'shelf_life': f"{v('shelf_life_months')} months" if v('shelf_life_months') else None, 'company': firm, 'signatory': who,
                         'signatory_title': title}, ['trade_name', 'strengths', 'containers', 'shelf_life'])
    path = Path(out) / 'stability-commitment.docx'
    letters.stability_commitment(data, path)
    return {'why': 'وكُتب تعهد الثبات بعد الموافقة (المنطقة المناخية IVa)' + said(left) + '.', 'files': [str(path)], 'keep_state': True, 'sources': []}


def write_cep(i, C, out, company, letterhead):
    it = i.get('item') or {}
    firm, who, title, _, _, v = facts_of(C, company)
    ceps = C.of('cep', pred=CL.match(it))
    num = (ceps[-1][1].get('facts') or {}).get('number') if ceps else None
    data, left = blanks({'api': it.get('name'), 'cep_number': num, 'cep_holder': it.get('manufacturer'), 'trade_name': v('name'), 'company': firm,
                         'signatory': who, 'signatory_title': title}, ['cep_number'])
    path = Path(out) / f"cep-commitment-{CL.safe_name(it.get('manufacturer'))}.docx"
    letters.cep_commitment(data, path)
    return {**CL.found('written', f"كُتب تعهد الـ CEP لـ«{it.get('manufacturer')}»" + said(left, {'cep_number': 'رقم الشهادة'}) + '.', ceps),
            'files': [str(path)], 'blanks': left}


def write_translation(i, C, out, company, letterhead):
    firm, who, title, _, _, v = facts_of(C, company)
    leaf = C.of('leaflet')
    data, left = blanks({'trade_name': v('name'), 'leaflet_version': (leaf[-1][1].get('facts') or {}).get('version') if leaf else None,
                         'source_language': 'English', 'translator': None, 'company': firm, 'signatory': who, 'signatory_title': title},
                        ['leaflet_version', 'translator'])
    path = Path(out) / 'translation-declaration.docx'
    letters.translation_declaration(data, path)
    return {**CL.found('written', 'كُتب إقرار ترجمة النشرة' + said(left, {'leaflet_version': 'إصدار النشرة', 'translator': 'المترجم'}) + '.', leaf),
            'files': [str(path)], 'blanks': left}


def tests_of(facts):
    """[{test, limit, method}] a specification (or a certificate printing its limits) reads as."""
    return [t for t in (facts or {}).get('tests') or [] if isinstance(t, dict) and t.get('test')]


def results_of(facts):
    """{test: result} a certificate of analysis gives: from `results` ({test: value} or [{test, result}]) or its tests' `result`."""
    r = (facts or {}).get('results')
    if isinstance(r, dict):
        return {str(k): v for k, v in r.items()}
    out = {x.get('test'): x.get('result') for x in r or [] if isinstance(x, dict) and x.get('test')}
    out.update({t['test']: t['result'] for t in tests_of(facts) if t.get('result') not in (None, '')})
    return out


def table_done(path, why, fds):
    return {'why': why, 'files': [str(path)], 'keep_state': True, 'sources': [CL.src(*fd) for fd in fds]}


def write_spec_table(i, C, out, company, letterhead):
    """3.2.P.5.1 as a table, from the specification read with its tests (the approved one first)."""
    fds = [fd for fd in CL.latest_spec(C) if tests_of(fd[1].get('facts'))] or \
          [fd for fd in sorted(C.of('product_spec'), key=lambda fd: str(fd[1].get('date') or '')) if tests_of(fd[1].get('facts'))][-1:]
    if not fds:
        return None
    f, d = fds[0]
    path = Path(out) / 'P.5.1-specification-table.docx'
    m3tables.spec_table('Specification(s)', '3.2.P.5.1', tests_of(d['facts']), path, (C.S['product'].get('name') or {}).get('value'))
    return table_done(path, f"وكُتب جدول المواصفات من «{CL.title(d)}» ({len(tests_of(d['facts']))} اختبارًا).", fds)


def write_batch_table(i, C, out, company, letterhead):
    """3.2.P.5.4 as a table: each batch's results against the specification's tests."""
    specs = [fd for fd in CL.latest_spec(C) if tests_of(fd[1].get('facts'))]
    coas = [(f, d) for f, d in C.of('product_coa') if results_of(d.get('facts')) and (d.get('facts') or {}).get('batch')]
    if not specs or not coas:
        return None
    spec = tests_of(specs[0][1]['facts'])
    batches = [{'no': d['facts']['batch'], 'date': d['facts'].get('mfg') or '', 'site': d['facts'].get('site') or C.maker() or '',
                'use': d['facts'].get('use') or ''} for f, d in coas]
    results = {d['facts']['batch']: results_of(d['facts']) for f, d in coas}
    path = Path(out) / 'P.5.4-batch-analyses-table.docx'
    m3tables.batch_table('Batch analyses', '3.2.P.5.4', spec, batches, results, path, (C.S['product'].get('name') or {}).get('value'))
    return table_done(path, f"وكُتب جدول تحليل التشغيلات ({len(batches)} تشغيلة) مقابل المواصفات.", specs + coas)


def write_api_tables(kind):
    def w(i, C, out, company, letterhead):
        it = i.get('item') or {}
        docs_ = C.of('api_spec', 'api_coa', pred=CL.match(it))
        spec = next((tests_of(d['facts']) for f, d in reversed(docs_) if d.get('type') == 'api_spec' and tests_of(d.get('facts'))), None) or \
            next((tests_of(d['facts']) for f, d in reversed(docs_) if tests_of(d.get('facts'))), None)
        if not spec:
            return None
        name = f"{it.get('name')} — {it.get('manufacturer')}"
        if kind == 's41':
            path = Path(out) / f"S.4.1-specification-{CL.safe_name(it.get('name'))}-{CL.safe_name(it.get('manufacturer'))}.docx"
            m3tables.spec_table('Specification', '3.2.S.4.1', spec, path, name)
            return table_done(path, f'وكُتب جدول مواصفات المادة ({len(spec)} اختبارًا).', docs_)
        coas = [(f, d) for f, d in docs_ if d.get('type') == 'api_coa' and results_of(d.get('facts')) and (d.get('facts') or {}).get('batch')]
        if not coas:
            return None
        batches = [{'no': d['facts']['batch'], 'date': d['facts'].get('mfg') or '', 'site': it.get('manufacturer'), 'use': ''} for f, d in coas]
        path = Path(out) / f"S.4.4-batch-analyses-{CL.safe_name(it.get('name'))}-{CL.safe_name(it.get('manufacturer'))}.docx"
        m3tables.batch_table('Batch analyses', '3.2.S.4.4', spec, batches, {d['facts']['batch']: results_of(d['facts']) for f, d in coas}, path, name)
        return table_done(path, f'وكُتب جدول تحليل تشغيلات المادة ({len(batches)} تشغيلة).', coas)
    return w


WRITERS = {'M1-31': write_composition, 'M5-04': write_waiver, 'M1-01': write_annex1, 'M1-43': write_cover, 'M1-44': write_tracking,
           'M1-32': write_salt, 'P-16': write_stability, 'M1-40': write_cep, 'M1-10': write_translation,
           'P-09': write_spec_table, 'P-11': write_batch_table, 'S-08': write_api_tables('s41'), 'S-10': write_api_tables('s44')}


def by_title(i):
    """The writer for another authority's item (or Egypt's list for biologicals) that is the same document as one the program writes:
    the cover letter, the composition certificate (close.BY_TITLE says the same of its rule)."""
    if i.get('req') in WRITERS or i.get('req', '').startswith('M1-'):
        return None
    t = (i.get('title_en') or '').lower()
    if 'cover letter' in t and 'pharmacovigilance' not in t:
        return write_cover
    if 'composition certificate' in t:
        return write_composition
    return None


def write_exemption(i, C, out, company, reason):
    """The justification in the place of an item the authority's rules require and he exempted, from his own reason (his word on the
    item in the page); without a reason, nothing is written and the finding asks him for it."""
    if not (reason or '').strip():
        return {'state': 'partial', 'why': 'أعفيته من هذا البند والقواعد تطلبه، ولم تُكتب علة الإعفاء؛ اكتبها عند البند في الصفحة ليكتب Claude المبرر.',
                'sources': []}
    firm, who, title, signer_blanks, _, v = facts_of(C, company)
    data = {'trade_name': v('name') or BLANK, 'section': i.get('ctd'), 'item': i.get('title_en') or i.get('title_ar'),
            'justification': reason.strip(), 'company': firm, 'signatory': who, 'signatory_title': title}
    path = Path(out) / f"justification-{CL.safe_name(i.get('ctd'))}-{i['key']}.docx"
    letters.justification(data, path)
    return {'state': 'written', 'why': f"كُتب مبرر الإعفاء من البند بعلتك: «{reason.strip()}»" + said(signer_blanks) + '.', 'sources': [],
            'files': [str(path)]}


def write(readings, lst, out, company=None, letterhead=None, answers=None, today=None, files=None, inputs=None):
    """{item key: finding with its files} for the items a writer covers and the papers allow. `files`: the company's letterhead, stamp
    and signature as local files ({letterhead, stamp, signature}); `letterhead` a file that stands for the company's."""
    files = {**(files or {}), **({'letterhead': letterhead} if letterhead else {})}
    consent = bool(((RD.unwrap(company) if company else {}).get('consent') or {}).get('given'))
    lst = RD.unwrap(lst)
    Path(out).mkdir(parents=True, exist_ok=True)
    C = CL.Context(readings, answers, today, (lst.get('case') or {}).get('submission'), variation=(lst.get('case') or {}).get('variation'),
                   case=lst.get('case'))
    C.case = lst.get('case') or {}
    done = {}
    choices = ((RD.unwrap(inputs) if inputs else {}) or {}).get('choices') or {}
    for i in lst.get('items') or []:
        mine = choices.get(i['key']) or {}
        if mine.get('choice') == 'exempt' and i.get('level') == 'R':   # his word: not here, though the rules require it
            w = lambda i_, C_, o_, c_, _l, why=mine.get('reason'): write_exemption(i_, C_, o_, c_, why)     # noqa: E731
        else:
            w = WRITERS.get(i.get('req')) or by_title(i)
        if w is None or i.get('word') == 'exempt':
            continue
        r = w(i, C, out, company, None)                  # the engine's letterhead is a line of text; the company's paper goes on after
        if r and not r.get('files'):                      # nothing written: the finding says what is needed
            done[i['key']] = {**r, 'at': C.today + 'T00:00:00Z'}
            continue
        if r:
            said = []
            for f in r['files']:
                said = MK.apply(f, files.get('letterhead'), files.get('stamp'), files.get('signature'), consent) or said
            if said:
                r = {**r, 'why': r['why'] + ' ' + '؛ '.join(said) + '.'}
            done[i['key']] = {**r, **pdfs_of(r['files'], Path(out) / 'pdf'), 'at': C.today + 'T00:00:00Z'}
    return done


def pdfs_of(files, out):
    """{'pdfs': [the PDF of each document written]} — what the dossier takes and what he opens anywhere; {'pdf_error'} when it
    cannot be made here (no LibreOffice), and the Word files stay."""
    if not topdf.office():
        return {'pdf_error': 'LibreOffice غير موجود هنا؛ يبقى المستند Word ويُحوَّل عند التسكين.'}
    pdfs = []
    for f in files:
        try:
            pdfs.append(str(topdf.convert(f, out)))
        except (RuntimeError, OSError) as ex:
            return {'pdfs': pdfs, 'pdf_error': f'{Path(f).name}: {ex}'}
    return {'pdfs': pdfs}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('readings')
    ap.add_argument('list')
    ap.add_argument('out')
    ap.add_argument('--company')
    ap.add_argument('--letterhead')
    ap.add_argument('--answers')
    ap.add_argument('--today')
    ap.add_argument('--findings', help='a findings file of close.py to add the written items to')
    a = ap.parse_args(argv)
    load = lambda p: json.loads(Path(p).read_text(encoding='utf-8')) if p else None      # noqa: E731
    done = write(load(a.readings), load(a.list), a.out, load(a.company), a.letterhead, load(a.answers) or {}, a.today)
    if a.findings:
        fp = Path(a.findings)
        fnd = load(a.findings) if fp.exists() else {'read': [], 'status': {}}
        fnd['status'].update(done)
        fp.write_text(json.dumps(fnd, ensure_ascii=False, indent=1), encoding='utf-8')
    for k, v in done.items():
        print('كُتب:', ' ، '.join(Path(x).name for x in v['files']), '—', v['why'])
    print(f'مستندات كُتبت: {sum(len(v["files"]) for v in done.values())} لـ{len(done)} من البنود.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
