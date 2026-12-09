"""Generators for the documents the tool rebuilds (checklist «Yes — rebuild»).

Every function: (data, out_path) -> Path of the .docx. Missing required data
raises MissingData(fields) — the UI turns it into a request_data list; nothing
is guessed. Arithmetic is computed here and printed with its formula.
Company letters carry the «DRAFT — unsigned» header until a signed scan is
uploaded (02-LOGIC §8)."""
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
import yaml
from dossier_engine.yamlfast import load as yload
from .. import expr
from .docx_kit import new_doc, para, table, require, MissingData

TPL = Path(__file__).resolve().parents[3] / 'rulepacks' / 'eda.ctd.nta065.v5' / 'templates'


def _d(x):
    return Decimal(str(x))


def _fmt(x, places='0.001'):
    return format(_d(x).quantize(Decimal(places), rounding=ROUND_HALF_UP).normalize(), 'f')      # 250, never 2.5E+2


# ---------------------------------------------------------------- Annex I
def annex1(data, ctx, out, letterhead=None):
    """data: Annex I field values; ctx: profile env + apis/variations/distributors/signatory."""
    t = yload(open(TPL / 'annex1.yaml', encoding='utf-8'))
    req = [f['key'] for s in t['sections'] for f in s['fields'] if f.get('required')]
    req += [f['key'] for f in t['contact'] if f.get('required')]
    req += ['signatory', 'signatory_title', 'company', 'distributors']
    miss = [k for k in req if data.get(k) in (None, '', [])]
    for i, a in enumerate(ctx.get('apis', [])):
        miss += [f'apis[{i}].{f["key"]}' for f in t['api_box'] if f.get('required') and not a.get(f['key'])]
    if not ctx.get('apis'):
        miss.append('apis')
    if ctx.get('activity') == 're_registration' and not data.get('rereg_studies_api_source'):
        miss.append('rereg_studies_api_source')
    if miss:
        raise MissingData(miss)
    d = new_doc(letterhead=letterhead)
    para(d, 'Annex I — Application form', bold=True, size=13, align='center')
    for line in t['salutation_ar']:
        para(d, line, ar=True)
    for sec in t['sections']:
        if sec['title']:
            para(d, sec['title'], bold=True)
        table(d, ['Field', 'Value'], [(f['label'], data.get(f['key']) or ('N/A' if not f.get('required') else ''))
                                     for f in sec['fields']], widths=[7, 10])
    for i, a in enumerate(ctx['apis'], 1):
        para(d, f'API {i}', bold=True)
        rows = []
        for f in t['api_box']:
            v = a.get(f['key'])
            if f['key'] == 'option':
                v = '  '.join(('☒ ' if c == v else '☐ ') + c for c in f['choices'])
            rows.append((f['label'], v or 'N/A'))
        table(d, ['Field', 'Value'], rows, widths=[7, 10])
    table(d, ['Contact', ''], [(f['label'], data[f['key']]) for f in t['contact']], widths=[7, 10])
    para(d, '')
    fill = dict(data)
    fill.setdefault('pending_studies_api_source', '')
    vars_ = ctx.get('variations') or []
    fill['variations_statement'] = t['variations_statement_ar']['with' if vars_ else 'none']
    para(d, t['undertaking_intro_ar'].format(**fill), ar=True, bold=True)
    env = dict(ctx)
    env.setdefault('decree_case', 'other')
    env['pending_studies_api_source'] = bool(data.get('pending_studies_api_source'))
    for cl in t['undertaking_ar']:
        if 'when' in cl and not expr.evaluate(cl['when'], env):
            continue
        para(d, cl['text'].format(**fill), ar=True, bullet=True)
    if vars_:
        table(d, t['variations_table'], [(v['type'], v['from'], v['to'], v['status']) for v in vars_])
    para(d, '')
    for line in t['signature_ar']:
        para(d, line, ar=True)
    out = Path(out)
    d.save(out)
    return out


# ---------------------------------------------------------------- composition + salt
def salt_equivalence(api):
    """api: label_claim_mg (as base), mw_salt, mw_base, mw_ref; optional assay_pct (as-is),
    water_pct. Returns dict with the quantities and the formulas used."""
    require(api, ['name_base', 'name_salt', 'label_claim_mg', 'mw_salt', 'mw_base', 'mw_ref'])
    factor = _d(api['mw_salt']) / _d(api['mw_base'])
    salt = _d(api['label_claim_mg']) * factor
    out = {'factor': factor, 'salt_mg': salt,
           'formula': f"{api['label_claim_mg']} mg × {api['mw_salt']} / {api['mw_base']} = {_fmt(salt)} mg"}
    if api.get('assay_pct'):
        adj = salt * 100 / _d(api['assay_pct'])
        out['adjusted_mg'] = adj
        out['formula_assay'] = f"{_fmt(salt)} mg × 100 / {api['assay_pct']} % = {_fmt(adj)} mg (assay as-is)"
    return out


def salt_calc_letter(data, out, letterhead=None):
    require(data, ['trade_name', 'apis', 'signatory', 'signatory_title'])
    d = new_doc(letterhead=letterhead)
    para(d, 'Equivalence (salt) calculation', bold=True, size=13, align='center')
    para(d, f"Product: {data['trade_name']}")
    rows = []
    for a in data['apis']:
        r = salt_equivalence(a)
        rows.append((a['name_salt'], a['name_base'], f"{a['label_claim_mg']} mg", f"{a['mw_salt']} / {a['mw_base']}",
                     _fmt(r['factor'], '0.0001'), r['formula'] + ('\n' + r['formula_assay'] if 'formula_assay' in r else ''),
                     a['mw_ref']))
    table(d, ['Salt / hydrate', 'Base', 'Label claim (base)', 'MW salt / base', 'Factor', 'Calculation', 'MW reference'], rows)
    _sign(d, data)
    d.save(out)
    return Path(out)


def composition_certificate(data, out, letterhead=None):
    """components: [{name, function, qty_mg, standard, part: core|coat|body|cap|fill}]; overage_pct optional."""
    require(data, ['trade_name', 'dosage_form', 'components', 'signatory', 'signatory_title'])
    for i, c in enumerate(data['components']):
        require({**c, '_': 1}, ['name', 'function', 'qty_mg', 'standard'])
    d = new_doc(letterhead=letterhead)
    para(d, 'Composition certificate', bold=True, size=13, align='center')
    para(d, f"Trade name: {data['trade_name']}")
    para(d, f"Dosage form: {data['dosage_form']}")
    parts = []
    for c in data['components']:
        p = c.get('part', 'core')
        if p not in parts:
            parts.append(p)
    grand = Decimal(0)
    for p in parts:
        comps = [c for c in data['components'] if c.get('part', 'core') == p]
        sub = sum(_d(c['qty_mg']) for c in comps)
        grand += sub
        para(d, {'core': 'Core', 'coat': 'Coating', 'body': 'Capsule body', 'cap': 'Capsule cap',
                 'fill': 'Capsule fill'}.get(p, p.title()), bold=True)
        rows = [(c['name'], c['function'], _fmt(c['qty_mg']), _fmt(_d(c['qty_mg']) * 100 / sub, '0.01'), c['standard'])
                for c in comps]
        rows.append(('Total', '', _fmt(sub), '100', ''))
        table(d, ['Component', 'Function', 'mg / unit', '% w/w', 'Standard'], rows)
    para(d, f"Total unit weight: {_fmt(grand)} mg" + (f" (capsule size {data['capsule_size']})" if data.get('capsule_size') else ''),
         bold=True)
    if data.get('overage_pct'):
        para(d, f"Overage: {data['overage_pct']} % ({data.get('overage_reason', 'justified in 3.2.P.2')}).")
    _sign(d, data)
    d.save(out)
    return Path(out), grand


# ---------------------------------------------------------------- letters
def cep_commitment(data, out, letterhead=None):
    require(data, ['api', 'cep_number', 'cep_holder', 'trade_name', 'signatory', 'signatory_title', 'company'])
    d = new_doc(letterhead=letterhead)
    para(d, 'To: Egyptian Drug Authority — General Administration for Human Pharmaceuticals Registration')
    para(d, f"Subject: Commitment regarding Certificate of Suitability {data['cep_number']} — {data['api']}", bold=True)
    para(d, f"We, {data['company']}, applicant for {data['trade_name']}, hereby commit to inform the Egyptian Drug "
            f"Authority without delay of any revision, renewal, suspension or withdrawal of Certificate of Suitability "
            f"{data['cep_number']} held by {data['cep_holder']} for {data['api']}.")
    para(d, 'We acknowledge that if the CEP is suspended or withdrawn, full data for section 3.2.S of the CTD will be '
            'required (CTD Quality Module guideline v2/2023, CEP option).')
    _sign(d, data)
    d.save(out)
    return Path(out)


def translation_declaration(data, out, letterhead=None):
    require(data, ['trade_name', 'leaflet_version', 'source_language', 'translator', 'signatory', 'signatory_title', 'company'])
    d = new_doc(letterhead=letterhead)
    para(d, 'Declaration — leaflet translation', bold=True, size=13, align='center')
    para(d, f"We, {data['company']}, declare that the {data['source_language']} leaflet of {data['trade_name']} "
            f"(version {data['leaflet_version']}) has been translated by an authorised medical translator "
            f"({data['translator']}), and that the translation is faithful and complete.")
    para(d, f"نقر نحن {data['company']} بأن نشرة المستحضر {data['trade_name']} (الإصدار {data['leaflet_version']}) "
            f"تمت ترجمتها بواسطة مترجم طبي معتمد ({data['translator']}) وأن الترجمة مطابقة وكاملة.", ar=True)
    _sign(d, data)
    d.save(out)
    return Path(out)


def cover_letter(data, out, letterhead=None):
    require(data, ['trade_name', 'sequence', 'submission_type', 'unit', 'tracking', 'description', 'company',
                   'signatory', 'signatory_title'])
    d = new_doc(letterhead=letterhead)
    para(d, data.get('date') or date.today().isoformat())
    para(d, 'To: Egyptian Drug Authority — General Administration for Human Pharmaceuticals Registration')
    para(d, f"Subject: {data['trade_name']} — sequence {data['sequence']} ({data['submission_type']}, {data['unit']})", bold=True)
    table(d, ['Item', 'Value'], [('Procedure tracking number', data['tracking']), ('Sequence', data['sequence']),
                                 ('Submission type / unit', f"{data['submission_type']} / {data['unit']}"),
                                 ('Description', data['description'])], widths=[6, 11])
    if data.get('baseline'):
        para(d, 'This is a baseline (reformatted) sequence: the content is unchanged from the approved dossier.')
    para(d, 'We confirm that the submission is true, complete and correct, and that the electronic submission has been '
            'checked with up-to-date virus-checking software.')
    _sign(d, data)
    d.save(out)
    return Path(out)


def tracking_table(data, out):
    require(data, ['trade_name', 'sequences'])
    d = new_doc(landscape=True, draft=False)
    para(d, f"Tracking table — {data['trade_name']}", bold=True, size=13, align='center')
    table(d, ['Sequence', 'Related sequence', 'Description', 'Submission type', 'Submission unit', 'Date submitted',
              'Tracking number', 'Status'],
          [(s['sequence'], s.get('related', ''), s['description'], s['type'], s['unit'], s.get('date', ''),
            s.get('tracking', ''), s.get('status', '')) for s in data['sequences']])
    d.save(out)
    return Path(out)


def _sign(d, data):
    para(d, '')
    para(d, f"Name: {data['signatory']}")
    para(d, f"Title: {data['signatory_title']}")
    para(d, 'Signature: ______________________     Company stamp:')
    para(d, f"Date: {data.get('date') or '____/____/________'}")


def stability_commitment(data, out, letterhead=None):
    """Post-approval stability commitment (ICH Q1A(R2) §2.2.7; WHO TRS 953 Annex 2 — KB §10.3):
    continue the primary batches, place ≥3 production batches per strength/container on study,
    and one production batch per year per strength/container in the ongoing programme."""
    require(data, ['trade_name', 'strengths', 'containers', 'long_term_condition', 'shelf_life', 'company',
                   'signatory', 'signatory_title'])
    d = new_doc(letterhead=letterhead)
    para(d, 'To: Egyptian Drug Authority — General Administration for Human Pharmaceuticals Registration')
    para(d, f"Subject: Stability commitment — {data['trade_name']}", bold=True)
    para(d, f"We, {data['company']}, commit for {data['trade_name']} ({data['strengths']}; {data['containers']}) to:")
    for line in (f"continue the long-term stability studies on the primary batches until the end of the proposed "
                 f"shelf life of {data['shelf_life']} at {data['long_term_condition']};",
                 'place at least three production batches of each strength in each container-closure system on '
                 'long-term and accelerated stability studies (commitment batches), using the approved protocol;',
                 'place at least one production batch per year of each strength in each container-closure system in '
                 'the ongoing stability programme;',
                 'report any confirmed out-of-specification result or significant change to the Egyptian Drug '
                 'Authority without delay.'):
        para(d, line, bullet=True)
    _sign(d, data)
    d.save(out)
    return Path(out)


def justification(data, out, letterhead=None):
    """Justification for an item that is not provided or differs from the requirement
    (02-LOGIC §7 action «waive_with_justification»)."""
    require(data, ['trade_name', 'section', 'item', 'justification', 'company', 'signatory', 'signatory_title'])
    d = new_doc(letterhead=letterhead)
    para(d, 'To: Egyptian Drug Authority — General Administration for Human Pharmaceuticals Registration')
    para(d, f"Subject: {data['trade_name']} — justification for section {data['section']}", bold=True)
    para(d, f"Item: {data['item']}")
    para(d, data['justification'])
    if data.get('references'):
        para(d, 'References:', bold=True)
        for r in str(data['references']).split('\n'):
            if r.strip():
                para(d, r.strip(), bullet=True)
    _sign(d, data)
    d.save(out)
    return Path(out)


# ---------------------------------------------------------------- schemas for the UI
_SIGN = [('company', 'Company (legal name)', 'الشركة (الاسم القانوني)'), ('signatory', 'Signatory name', 'اسم الموقّع'),
         ('signatory_title', 'Signatory title', 'صفة الموقّع')]


def _f(key, en, ar, kind='text', **kw):
    return {'key': key, 'en': en, 'ar': ar, 'type': kind, **kw}


def annex1_schema():
    """Annex I's fields in the shape of SCHEMAS (it is drawn from its own template, templates/annex1.yaml, not from SCHEMAS): the
    form's fields and its contact, who signs, the distributors, and one box per drug substance (`apis`, passed with the form)."""
    t = yload(open(TPL / 'annex1.yaml', encoding='utf-8'))
    fields = [_f(f['key'], f['label'], f['label'], required=bool(f.get('required'))) for sec in t['sections'] for f in sec['fields']]
    fields += [_f(f['key'], f['label'], f['label'], required=bool(f.get('required'))) for f in t['contact']]
    fields += [_f('signatory', 'Signatory', 'الموقِّع'), _f('signatory_title', 'Signatory title', 'صفة الموقِّع'),
               _f('company', 'Company', 'الشركة'), _f('distributors', 'Distributors', 'الموزعون')]
    box = [(_f(f['key'], f['label'], f['label'], 'choice', choices=f['choices']) if f.get('choices') else
            _f(f['key'], f['label'], f['label'], required=f.get('required') is not False)) for f in t['api_box']]
    fields += [_f('apis', 'One box per drug substance', 'خانة لكل مادة فعالة', 'list', item=box),
               _f('variations', 'Variations (type, from, to, status)', 'التغييرات', 'list', required=False)]
    return {'req': 'M1-01', 'title': {'en': 'Application form (Annex I)', 'ar': 'نموذج الطلب (الملحق الأول)'}, 'fields': fields}


SCHEMAS = {
    'cover': {'req': 'M1-43', 'title': {'en': 'Cover letter', 'ar': 'خطاب التغطية'}, 'fields': [
        _f('trade_name', 'Trade name', 'الاسم التجاري'), _f('sequence', 'Sequence', 'التسلسل'),
        _f('submission_type', 'Submission type', 'نوع التقديم'), _f('unit', 'Submission unit', 'وحدة التقديم'),
        _f('tracking', 'EDA tracking number', 'رقم التتبع'), _f('description', 'Description', 'الوصف')]
        + [_f(*x) for x in _SIGN]},
    'tracking': {'req': 'M1-44', 'title': {'en': 'Tracking table', 'ar': 'جدول التتبع'}, 'fields': [
        _f('trade_name', 'Trade name', 'الاسم التجاري'),
        _f('sequences', 'Sequences', 'التسلسلات', 'list', item=[
            _f('sequence', 'Sequence', 'التسلسل'), _f('description', 'Description', 'الوصف'),
            _f('type', 'Type', 'النوع'), _f('unit', 'Unit', 'الوحدة'), _f('date', 'Date', 'التاريخ', required=False),
            _f('tracking', 'Tracking no.', 'رقم التتبع', required=False), _f('status', 'Status', 'الحالة', required=False)])]},
    'composition': {'req': 'M1-31', 'title': {'en': 'Composition certificate', 'ar': 'شهادة التركيب'}, 'fields': [
        _f('trade_name', 'Trade name', 'الاسم التجاري'), _f('dosage_form', 'Dosage form', 'الشكل الصيدلي'),
        _f('components', 'Unit formula', 'التركيبة لكل وحدة', 'list', item=[
            _f('name', 'Component', 'المكوّن'), _f('function', 'Function', 'الوظيفة'), _f('qty_mg', 'mg / unit', 'مجم / وحدة', 'number'),
            _f('standard', 'Standard', 'المرجع'),
            _f('part', 'Part', 'الجزء', 'choice', choices=['core', 'coat', 'body', 'cap', 'fill'], required=False)]),
        _f('capsule_size', 'Capsule size', 'مقاس الكبسولة', required=False),
        _f('overage_pct', 'Overage %', 'الزيادة %', 'number', required=False)] + [_f(*x) for x in _SIGN[1:]]},
    'salt': {'req': 'M1-32', 'title': {'en': 'Salt equivalence calculation', 'ar': 'حساب الملح المكافئ'}, 'fields': [
        _f('trade_name', 'Trade name', 'الاسم التجاري'),
        _f('apis', 'Active substances', 'المواد الفعالة', 'list', item=[
            _f('name_salt', 'Salt / hydrate', 'الملح / الهيدرات'), _f('name_base', 'Base', 'القاعدة'),
            _f('label_claim_mg', 'Label claim (base) mg', 'التركيز (كقاعدة) مجم', 'number'),
            _f('mw_salt', 'MW salt', 'الوزن الجزيئي للملح', 'number'), _f('mw_base', 'MW base', 'الوزن الجزيئي للقاعدة', 'number'),
            _f('mw_ref', 'MW reference', 'مرجع الوزن الجزيئي'),
            _f('assay_pct', 'Assay % (as is)', 'المحتوى % ', 'number', required=False)])] + [_f(*x) for x in _SIGN[1:]]},
    'cep_commitment': {'req': 'M1-40', 'title': {'en': 'CEP commitment', 'ar': 'تعهد الـ CEP'}, 'fields': [
        _f('trade_name', 'Trade name', 'الاسم التجاري'), _f('api', 'API', 'المادة الفعالة'),
        _f('cep_number', 'CEP number', 'رقم الـ CEP'), _f('cep_holder', 'CEP holder', 'حامل الـ CEP')] + [_f(*x) for x in _SIGN]},
    'translation': {'req': 'M1-10', 'title': {'en': 'Leaflet translation declaration', 'ar': 'إقرار ترجمة النشرة'}, 'fields': [
        _f('trade_name', 'Trade name', 'الاسم التجاري'), _f('leaflet_version', 'Leaflet version', 'إصدار النشرة'),
        _f('source_language', 'Source language', 'لغة الأصل'), _f('translator', 'Authorised medical translator', 'المترجم الطبي المعتمد')]
        + [_f(*x) for x in _SIGN]},
    'stability_commitment': {'req': 'P-16', 'title': {'en': 'Stability commitment', 'ar': 'تعهد الثبات'}, 'fields': [
        _f('trade_name', 'Trade name', 'الاسم التجاري'), _f('strengths', 'Strength(s)', 'التركيزات'),
        _f('containers', 'Container-closure system(s)', 'نظام العبوة'), _f('long_term_condition', 'Long-term condition', 'ظرف التخزين طويل المدى'),
        _f('shelf_life', 'Proposed shelf life', 'الصلاحية المقترحة')] + [_f(*x) for x in _SIGN]},
    'p51': {'req': 'P-09', 'source': 'data', 'title': {'en': '3.2.P.5.1 specification table', 'ar': 'جدول المواصفات 3.2.P.5.1'}, 'fields': []},
    'p54': {'req': 'P-11', 'source': 'data', 'title': {'en': '3.2.P.5.4 batch analyses table', 'ar': 'جدول تحليل التشغيلات 3.2.P.5.4'}, 'fields': []},
    's41': {'req': 'S-08', 'source': 'data', 'title': {'en': '3.2.S.4.1 API specification table', 'ar': 'جدول مواصفات المادة 3.2.S.4.1'}, 'fields': []},
    's44': {'req': 'S-10', 'source': 'data', 'title': {'en': '3.2.S.4.4 API batch analyses table', 'ar': 'جدول تحليل تشغيلات المادة 3.2.S.4.4'}, 'fields': []},
    'justification': {'req': None, 'title': {'en': 'Justification letter', 'ar': 'خطاب تبرير'}, 'fields': [
        _f('trade_name', 'Trade name', 'الاسم التجاري'), _f('section', 'Section', 'القسم'), _f('item', 'Item', 'البند'),
        _f('justification', 'Justification', 'التبرير', 'textarea'), _f('references', 'References (one per line)', 'المراجع (سطر لكل مرجع)', 'textarea', required=False)]
        + [_f(*x) for x in _SIGN]},
}


def _reobtain_several(data, documents, out, letterhead=None):
    """One request to one party for several documents (eBOX stage 3, 16/11/2026: «one request per party»): each document with what
    the review found in the copy at hand, where there is one, and what it has to meet. documents: [{document, problems [str],
    acceptance (str)}]; data as reobtain_request, with `authority` (the authority the dossier is for, in the letter's language)."""
    require(data, ['issuer', 'trade_name', 'company', 'signatory', 'signatory_title'])
    ar = data.get('lang') == 'ar'
    d = new_doc(letterhead=letterhead)
    if ar:
        para(d, f"السادة/ {data['issuer']}", ar=True, bold=True)
        para(d, 'تحية طيبة وبعد،', ar=True)
        para(d, f"الموضوع: طلب مستندات لاستكمال ملف تسجيل المستحضر {data['trade_name']}", ar=True, bold=True)
        para(d, f"نتشرف نحن {data['company']} بطلب المستندات الآتية لاستكمال ملف التسجيل لدى {data.get('authority') or 'هيئة الدواء المصرية'}:", ar=True)
        for i, x in enumerate(documents, 1):
            para(d, f"{i}. {x['document']}", ar=True, bold=True)
            for p in [p for p in (x.get('problems') or []) if p]:
                para(d, p, ar=True, bullet=True)
            if x.get('acceptance'):
                para(d, f"المطلوب أن يستوفي المستند: {x['acceptance']}", ar=True)
        para(d, 'مع رجاء إرسال كل مستند بصيغة PDF غير محمية (بدون كلمة مرور أو قيود طباعة/نسخ)، وقابلة للبحث إن أمكن.', ar=True)
        para(d, 'وتفضلوا بقبول فائق الاحترام،', ar=True)
    else:
        para(d, f"To: {data['issuer']}", bold=True)
        para(d, f"Subject: Request for documents — registration dossier of {data['trade_name']}", bold=True)
        para(d, f"{data['company']} kindly requests the following documents for its registration dossier at "
                f"{data.get('authority') or 'the Egyptian Drug Authority'}:")
        for i, x in enumerate(documents, 1):
            para(d, f"{i}. {x['document']}", bold=True)
            for p in [p for p in (x.get('problems') or []) if p]:
                para(d, p, bullet=True)
            if x.get('acceptance'):
                para(d, f"The document must meet: {x['acceptance']}")
        para(d, 'Please send each as a PDF without passwords or printing/copying restrictions, text-searchable where possible. '
                'If a document is digitally signed, please keep printing and content copying allowed.')
        para(d, 'Yours faithfully,')
    _sign(d, data)
    d.save(out)
    return Path(out)


def reobtain_request(data, out, letterhead=None):
    """Request to the issuer of a third-party/EDA document for a conforming copy (02-LOGIC §6 «re-obtain»).
    data: issuer, document, trade_name, problems [str], acceptance (str), company, signatory, signatory_title, lang en|ar."""
    several = [x for x in (data.get('documents') or []) if isinstance(x, dict) and x.get('document')]
    if len(several) > 1:
        return _reobtain_several(data, several, out, letterhead)
    require(data, ['issuer', 'document', 'trade_name', 'company', 'signatory', 'signatory_title'])
    ar = data.get('lang') == 'ar'
    d = new_doc(letterhead=letterhead)
    probs = [p for p in (data.get('problems') or []) if p]
    if ar:
        para(d, f"السادة/ {data['issuer']}", ar=True, bold=True)
        para(d, 'تحية طيبة وبعد،', ar=True)
        para(d, f"الموضوع: طلب نسخة مطابقة من «{data['document']}» — المستحضر {data['trade_name']}", ar=True, bold=True)
        para(d, f"نتشرف نحن {data['company']} بطلب نسخة محدثة/مطابقة من المستند المذكور لاستكمال ملف التسجيل لدى هيئة الدواء المصرية، "
                'حيث تبين بالفحص ما يلي:', ar=True)
        for p in probs:
            para(d, p, ar=True, bullet=True)
        if data.get('acceptance'):
            para(d, f"والمطلوب أن يستوفي المستند: {data['acceptance']}", ar=True)
        para(d, 'مع رجاء إرسال المستند بصيغة PDF غير محمية (بدون كلمة مرور أو قيود طباعة/نسخ)، وقابلة للبحث إن أمكن.', ar=True)
        para(d, 'وتفضلوا بقبول فائق الاحترام،', ar=True)
    else:
        para(d, f"To: {data['issuer']}", bold=True)
        para(d, f"Subject: Request for a conforming copy of «{data['document']}» — {data['trade_name']}", bold=True)
        para(d, f"{data['company']} kindly requests an updated/conforming copy of the above document for its registration "
                'dossier at the Egyptian Drug Authority. Our review found:')
        for p in probs:
            para(d, p, bullet=True)
        if data.get('acceptance'):
            para(d, f"The document must meet: {data['acceptance']}")
        para(d, 'Please send it as a PDF without passwords or printing/copying restrictions, text-searchable where possible. '
                'If the document is digitally signed, please keep printing and content copying allowed.')
        para(d, 'Yours faithfully,')
    _sign(d, data)
    d.save(out)
    return Path(out)


# ================================================================ 33-month registration-completion track (TCDC 17/09/2026)
# Two company-level documents — NOT tied to a product's CTD slot — for the track opened by the Technical Committee for Drug
# Control decision dated 17/09/2026 (amending the 02/04/2026 decision). Verified against the research register
# (scratchpad refs/eda_decisions.md, read from the live EDA sources on 09/12/2026): ONLY what the decision states is
# asserted here. Everything the 28/11/2026 panel added but no fetched EDA source carries — the «Annex 1» column template
# (Target Objective / Evidence), the per-product approval checklist and Box-ID column, the dedicated link, the "last two
# months" cadence, the chairman + bank signature verification, and the 1000-EGP fee — is rendered ONLY under PENDING_*,
# never as an EDA requirement, to be confirmed with CAPP before use.  (02-LOGIC §8; eda-regulatory non-negotiable.)
CAP_START = date(2026, 9, 17)          # commencement of the 33-month period (decision 17/09/2026), inclusive of prior grace
CAP_MONTHS = (6, 12, 18, 24, 30)       # the six-monthly milestones; registration to be completed within month 33
CAP_FINAL = 33                         # the completion horizon (≈ 17/06/2029)
CAP_SUBMIT_MONTHS = 3                  # the CAP itself is due within 3 months of 17/09/2026 → 17/12/2026
CAP_MAX_MISSED = 2                     # exceeding two six-monthly milestones (i.e. missing > 2) triggers cancellation

PENDING_AR = ('المصدر قيد التأكيد — هذا القسم غير وارد في نص قرار اللجنة الفنية لمراقبة الدواء المؤرَّخ 17/09/2026؛ '
              'يُراجَع مع الإدارة المركزية للمستحضرات الصيدلية (CAPP) قبل الاعتماد عليه.')
PENDING_EN = ('Source pending — this section is not stated in the Technical Committee for Drug Control decision dated '
              '17/09/2026; confirm with the EDA Central Administration of Pharmaceutical Products (CAPP) before relying on it.')
CITE_AR = ('استنادًا إلى قرار اللجنة الفنية لمراقبة الدواء المؤرَّخ 17/09/2026 (المعدِّل للقرار المؤرَّخ 02/04/2026)، '
           'وإلى قرار رئيس هيئة الدواء المصرية رقم 450 لسنة 2023 ودليله التنظيمي (EDREX: GL.CAPP.027، الإصدار 5/2025، '
           '30/10/2025)، ودليل تقديم الوثيقة التقنية الموحّدة CTD عبر نظام التقديم الموحّد (EDREX: NP.CAPP.065، الإصدار '
           '5/2025، 01/11/2025)، ومتطلبات منظمة الصحة العالمية.')
CITE_EN = ('Pursuant to the Technical Committee for Drug Control decision dated 17/09/2026 (amending the decision dated '
           '02/04/2026), EDA Chairman Decree 450/2023 and its Regulatory Guide (EDREX: GL.CAPP.027, Version 5/2025, '
           '30/10/2025), the Notice to Applicant — Submission Guidance for the CTD via One Submission (EDREX: '
           'NP.CAPP.065, Version 5/2025, 01/11/2025), and WHO requirements.')


def _add_months(d, n):
    import calendar
    m = d.month - 1 + n
    y, mo = d.year + m // 12, m % 12 + 1
    return date(y, mo, min(d.day, calendar.monthrange(y, mo)[1]))


def cap_schedule(start=CAP_START):
    """The verified six-monthly milestone dates plus the 33-month completion target, from the 17/09/2026 commencement.
    Returns [(months, date)]: (6, 17/03/2027) … (30, 17/03/2029), (33, 17/06/2029)."""
    return [(m, _add_months(start, m)) for m in CAP_MONTHS] + [(CAP_FINAL, _add_months(start, CAP_FINAL))]


def _dmy(d):
    return d.strftime('%d/%m/%Y')


def _co_ar(name):
    """«شركة <name>» — unless the legal name already opens with its entity word (so a name that is itself «شركة …» or
    «مصنع …» is not prefixed twice)."""
    n = (name or '').strip()
    return n if n.startswith(('شركة', 'شركه', 'مؤسسة', 'مصنع', 'معمل', 'معامل')) else 'شركة ' + n


def corrective_action_plan(data, out, letterhead=None):
    """Corrective Action Plan for the 33-month registration-completion track (TCDC decision 17/09/2026).
    data: company, signatory, signatory_title; continue_products [{name, strength?, application_number?, box_id?,
      milestones [{month (6/12/18/24/30/33), actions, objective?, evidence?}]}]; cancel_products [{name, strength?,
      application_number?}]; lang en|ar (ar by default — the committee is addressed in formal Arabic).
    Verified structure only (two lists; six-monthly milestones with steps/actions; 6-monthly progress reports; cancellation
    when more than two milestones are missed; Box-position retention + re-application under Decree 450/2023). The panel's
    richer «Annex 1» column template and submission checklist are emitted under PENDING_* as an advisory template."""
    require(data, ['company', 'signatory', 'signatory_title'])
    cont = [p for p in (data.get('continue_products') or []) if isinstance(p, dict) and (p.get('name') or '').strip()]
    canc = [p for p in (data.get('cancel_products') or []) if isinstance(p, dict) and (p.get('name') or '').strip()]
    if not cont and not canc:                              # a CAP lists products to continue and/or products to cancel
        raise MissingData(['continue_products', 'cancel_products'])
    ar = data.get('lang', 'ar') != 'en'
    sched = cap_schedule()
    due, final = _add_months(CAP_START, CAP_SUBMIT_MONTHS), sched[-1][1]
    d = new_doc(letterhead=letterhead)

    def label(months):
        if ar:
            return 'الإنجاز النهائي (اكتمال التسجيل)' if months == CAP_FINAL else f'المحطة بعد {months} شهرًا'
        return 'Completion (registration complete)' if months == CAP_FINAL else f'Milestone at {months} months'

    def ptable(p):
        by_month = {int(m['month']): m for m in (p.get('milestones') or []) if isinstance(m, dict) and str(m.get('month', '')).strip().isdigit()}
        rows = [(label(mo), _dmy(dt), (str((by_month.get(mo) or {}).get('actions') or '').strip() or '—')) for mo, dt in sched]
        head = ['المحطة', 'التاريخ المستهدف', 'الخطوات والإجراءات'] if ar else ['Milestone', 'Target date', 'Steps / actions']
        table(d, head, rows, ar=ar)

    if ar:
        para(d, 'السادة/ اللجنة الفنية لمراقبة الدواء — هيئة الدواء المصرية', ar=True, bold=True)
        para(d, 'الموضوع: الخطة التصحيحية لاستكمال التسجيل خلال مدة الثلاثة والثلاثين شهرًا', ar=True, bold=True)
        para(d, CITE_AR, ar=True)
        para(d, f"تتقدم {_co_ar(data['company'])} بالخطة التصحيحية الآتية لاستكمال إجراءات تسجيل مستحضراتها وتقديم الملف "
                f"بصيغة الوثيقة التقنية الموحّدة (CTD) عبر نظام التقديم الموحّد (One Submission) خلال مدةٍ أقصاها ثلاثة "
                f"وثلاثون شهرًا تبدأ من 17/09/2026 (شاملةً أيّ مهلةٍ سبق منحها)، على أن تُقدَّم هذه الخطة خلال ثلاثة أشهرٍ "
                f"على الأكثر من 17/09/2026 أي في موعدٍ أقصاه {_dmy(due)}، وأن يكتمل التسجيل في موعدٍ أقصاه {_dmy(final)}.",
                ar=True)
        para(d, 'أولًا: المستحضرات المطلوب استكمال تسجيلها، مع جدولها الزمني بمحطاتٍ كل ستة أشهر', ar=True, bold=True)
        if cont:
            for i, p in enumerate(cont, 1):
                head = p['name'] + (f" — {p['strength']}" if p.get('strength') else '')
                para(d, f"{i}. {head}" + (f" (رقم الطلب: {p['application_number']})" if p.get('application_number') else ''),
                     ar=True, bold=True)
                ptable(p)
        else:
            para(d, '— لا يوجد —', ar=True)
        para(d, 'ثانيًا: المستحضرات التي لا ترغب الشركة في استكمال تسجيلها (المطلوب إلغاؤها)', ar=True, bold=True)
        if canc:
            table(d, ['م', 'المستحضر', 'التركيز', 'رقم الطلب'],
                  [(i, p['name'], p.get('strength') or '—', p.get('application_number') or '—') for i, p in enumerate(canc, 1)], ar=True)
            para(d, 'وتحتفظ المستحضرات المُلغاة بمكانها في صندوق المثائل (Equivalence Product Box) وبما سبق إجراؤه من '
                    'دراساتٍ فنية، ويجوز للشركة التقدّم بطلبات تسجيلٍ جديدةٍ لها وفق قرار رئيس الهيئة رقم 450 لسنة 2023.', ar=True)
        else:
            para(d, '— لا يوجد —', ar=True)
        para(d, 'ثالثًا: تعهّدات الشركة', ar=True, bold=True)
        para(d, 'تلتزم الشركة بتقديم تقرير تقدّمٍ عن تنفيذ الخطة التصحيحية إلى اللجنة الفنية كل ستة أشهر؛', ar=True, bullet=True)
        para(d, 'وتُقرّ بأن الإخفاق في تقديم الخطة خلال ثلاثة أشهرٍ من 17/09/2026، أو عدم الالتزام بالجدول الزمني للخطة '
                'وإجراءاتها بما يشمل الإخفاق في تحقيق محطاتها وتجاوز محطتين (أي الإخفاق في أكثر من محطتين)، أو عدم الالتزام '
                'بمدة استكمال التسجيل المقرّرة، يترتّب عليه إلغاء إجراءات التسجيل — دون إخلالٍ بحقّ الشركة في التقدّم بطلب '
                'تسجيلٍ جديدٍ لاحقًا.', ar=True, bullet=True)
        _sign(d, data)
        para(d, '')
        para(d, '— نموذجٌ إرشادي (المصدر قيد التأكيد) —', ar=True, bold=True)
        para(d, PENDING_AR, ar=True)
        for line in ('عرض الجدول الزمني في «الملحق الأول» بعمودَي «الهدف» و«الدليل» لكل محطة؛',
                     'خطاب تغطيةٍ على ترويسة الشركة موقّعٌ ومختومٌ من رئيس مجلس الإدارة، يتضمّن لكل مستحضرٍ: الاسم العلمي، '
                     'والتركيز، ورقم الطلب، ورقم صندوق المثائل (Box ID)؛',
                     'مستندات كل مستحضر: موافقة السير في الإجراءات، وموافقة الاستعلام، وموافقة التسمية، وموافقة التيقّظ '
                     'الدوائي، وموافقة التسعير (أو ما يُثبت تقديم طلب التسعير)، وبيان حالة التسجيل؛',
                     'التقديم عبر رابطٍ مخصّص، كلّ مستحضرٍ على حدة، وتحديثٌ يُقدَّم في آخر شهرين قبل كل محطةٍ مرفقًا بأدلّةٍ '
                     'مستندية؛',
                     'أسباب الرفض: نقص الخطة، أو غياب الأدلة أو مستندات المستحضر.'):
            para(d, line, ar=True, bullet=True)
    else:
        para(d, 'To: Technical Committee for Drug Control — Egyptian Drug Authority', bold=True)
        para(d, 'Subject: Corrective Action Plan to complete registration within the 33-month period', bold=True)
        para(d, CITE_EN)
        para(d, f"{data['company']} submits the following Corrective Action Plan to complete the registration of its "
                f"products and to file the dossier in CTD format via One Submission within a maximum of thirty-three (33) "
                f"months commencing 17/09/2026 (inclusive of any grace previously granted). This plan is submitted within "
                f"a maximum of three months from 17/09/2026, i.e. no later than {_dmy(due)}, with registration to be "
                f"completed no later than {_dmy(final)}.")
        para(d, 'First — Products to be completed, with a six-monthly milestone timeline', bold=True)
        if cont:
            for i, p in enumerate(cont, 1):
                head = p['name'] + (f" — {p['strength']}" if p.get('strength') else '')
                para(d, f"{i}. {head}" + (f" (application no. {p['application_number']})" if p.get('application_number') else ''),
                     bold=True)
                ptable(p)
        else:
            para(d, '— none —')
        para(d, 'Second — Products the company will not complete (to be cancelled)', bold=True)
        if canc:
            table(d, ['#', 'Product', 'Strength', 'Application no.'],
                  [(i, p['name'], p.get('strength') or '—', p.get('application_number') or '—') for i, p in enumerate(canc, 1)])
            para(d, 'The cancelled products keep their position in the Equivalence Product Box and the benefit of '
                    'previously conducted technical studies; the company may file new registration applications for them '
                    'under EDA Chairman Decree 450/2023.')
        else:
            para(d, '— none —')
        para(d, 'Third — Undertakings', bold=True)
        para(d, 'The company will submit a progress report on the plan to the Committee every six months;', bullet=True)
        para(d, 'The company acknowledges that failing to submit the plan within three months of 17/09/2026, or failing '
                'to comply with the plan timeline and actions — including failing to achieve its milestones and exceeding '
                'two milestones (i.e. missing more than two milestones) — or failing to complete registration within the '
                'prescribed period, results in cancellation of the registration procedures, without prejudice to the '
                "company's right to file a new registration application later.", bullet=True)
        _sign(d, data)
        para(d, '')
        para(d, '— Advisory template (source pending) —', bold=True)
        para(d, PENDING_EN)
        for line in ('Present the timeline as «Annex 1» with a «Target Objective» and an «Evidence» column per milestone;',
                     'A cover letter on company letterhead signed and stamped by the chairman of the board, listing for '
                     'each product: Generic Name, Strength, Application Number and Box ID;',
                     'Per-product documents: proceed approval, Inquiry Approval, Naming Approval, Pharmacovigilance '
                     'Approval, Pricing Approval (or proof of a pricing submission), and registration status;',
                     'Submission via a dedicated link, each product separately, with an update in the last two months '
                     'before each milestone accompanied by documentary evidence;',
                     'Rejection reasons: an incomplete plan, or missing evidence or product documents.'):
            para(d, line, bullet=True)
    d.save(out)
    return Path(out)


def cancellation_letter(data, out, letterhead=None):
    """Aggregated product-cancellation cover letter for the 33-month track (TCDC decision 17/09/2026).
    data: company, signatory, signatory_title, products [{name, strength?, application_number?, box_id?}], lang en|ar
    (ar by default). Verified substance only: the products are cancelled under the 17/09/2026 decision, keep their place
    in the Equivalence Product Box and prior studies, and may be re-applied for under Decree 450/2023 (referred to the
    committee). The chairman + bank signature, the mandatory decision-citation wording, the 1000-EGP per product/strength
    fee, the per-product link and the rejection reasons are emitted under PENDING_* — not asserted as EDA requirements."""
    require(data, ['company', 'signatory', 'signatory_title', 'products'])
    prods = [p for p in (data.get('products') or []) if isinstance(p, dict) and (p.get('name') or '').strip()]
    if not prods:
        raise MissingData(['products'])
    ar = data.get('lang', 'ar') != 'en'
    d = new_doc(letterhead=letterhead)
    if ar:
        para(d, 'السادة/ اللجنة الفنية لمراقبة الدواء — هيئة الدواء المصرية', ar=True, bold=True)
        para(d, 'الموضوع: طلب إلغاء إجراءات تسجيل المستحضرات المبيَّنة أدناه', ar=True, bold=True)
        para(d, CITE_AR, ar=True)
        para(d, f"تتقدّم {_co_ar(data['company'])} — وفقًا لقرار اللجنة الفنية لمراقبة الدواء المؤرَّخ 17/09/2026 — بطلب "
                'إلغاء إجراءات تسجيل المستحضرات الآتية:', ar=True)
        table(d, ['م', 'المستحضر', 'التركيز', 'رقم الطلب'],
              [(i, p['name'], p.get('strength') or '—', p.get('application_number') or '—') for i, p in enumerate(prods, 1)], ar=True)
        para(d, 'وتُقرّ الشركة بأن هذه المستحضرات تحتفظ بمكانها في صندوق المثائل (Equivalence Product Box) وبما سبق '
                'إجراؤه من دراساتٍ فنية، وبأنه يجوز لها التقدّم بطلبات تسجيلٍ جديدةٍ لها وفق قرار رئيس هيئة الدواء المصرية '
                'رقم 450 لسنة 2023، على أن تُحال هذه الطلبات إلى اللجنة للنظر في حاجة السوق وجدّية الشركة وعدد مستحضراتها '
                'المسجّلة وتحت التسجيل.', ar=True)
        _sign(d, data)
        para(d, '')
        para(d, '— متطلّباتٌ إجرائية (المصدر قيد التأكيد) —', ar=True, bold=True)
        para(d, PENDING_AR, ar=True)
        for line in ('توقيع رئيس مجلس الإدارة مع اعتماد التوقيع من البنك؛',
                     'النصّ صراحةً على أن الطلب «وفقًا لقرار اللجنة الفنية بتاريخ 17 سبتمبر 2026»؛',
                     'رسمٌ قدره 1000 جنيه عن كل مستحضرٍ/تركيز؛',
                     'تقديم كل مستحضرٍ على حدة عبر الرابط المخصّص؛',
                     'أسباب الرفض: عدم النصّ على القرار، أو غياب اعتماد التوقيع من البنك، أو عدم توقيع مفوَّضٍ بالتوقيع.'):
            para(d, line, ar=True, bullet=True)
    else:
        para(d, 'To: Technical Committee for Drug Control — Egyptian Drug Authority', bold=True)
        para(d, 'Subject: Request to cancel the registration procedures of the products listed below', bold=True)
        para(d, CITE_EN)
        para(d, f"{data['company']}, pursuant to the Technical Committee for Drug Control decision dated 17/09/2026, "
                'requests the cancellation of the registration procedures of the following products:')
        table(d, ['#', 'Product', 'Strength', 'Application no.'],
              [(i, p['name'], p.get('strength') or '—', p.get('application_number') or '—') for i, p in enumerate(prods, 1)])
        para(d, 'The company acknowledges that these products keep their position in the Equivalence Product Box and the '
                'benefit of previously conducted technical studies, and that it may file new registration applications for '
                'them under EDA Chairman Decree 450/2023 — such applications being referred to the committee to consider '
                'market need, the company\'s commitment, and the number of its registered and under-registration products.')
        _sign(d, data)
        para(d, '')
        para(d, '— Procedural requirements (source pending) —', bold=True)
        para(d, PENDING_EN)
        for line in ('Chairman-of-the-board signature with bank signature verification;',
                     'An explicit statement that the request is «per the Technical Committee decision dated 17 September 2026»;',
                     'A fee of EGP 1000 per product/strength;',
                     'Each product submitted separately via the dedicated link;',
                     'Rejection reasons: not stating the decision, no bank signature verification, or signature by a '
                     'non-authorised signatory.'):
            para(d, line, bullet=True)
    d.save(out)
    return Path(out)


# Company-level generators (33-month track): dispatched standalone (generate.company_document / python -m dossier_engine.generate),
# NOT through the dossier-slot endpoint — they belong to no CTD requirement. Their schemas carry scope='company'.
COMPANY_GEN = {'cap': 'corrective_action_plan', 'cancellation': 'cancellation_letter'}

COMPANY_SCHEMAS = {
    'cap': {'req': None, 'scope': 'company', 'source': 'TCDC decision 17/09/2026',
            'title': {'en': 'Corrective Action Plan (33-month track)', 'ar': 'الخطة التصحيحية (مسار الـ33 شهرًا)'}, 'fields': [
        _f('company', 'Company', 'الشركة'),
        _f('continue_products', 'Products to continue', 'مستحضرات الاستكمال', 'list', required=False, item=[
            _f('name', 'Product', 'المستحضر'), _f('strength', 'Strength', 'التركيز', required=False),
            _f('application_number', 'Application number', 'رقم الطلب', required=False),
            _f('box_id', 'Box ID (provisional)', 'رقم صندوق المثائل (مبدئي)', required=False),
            _f('milestones', 'Six-monthly milestones', 'المحطات كل ستة أشهر', 'list', required=False, item=[
                _f('month', 'Month (6/12/18/24/30/33)', 'الشهر', 'number'),
                _f('actions', 'Steps / actions', 'الخطوات والإجراءات', 'textarea'),
                _f('objective', 'Target objective (provisional)', 'الهدف (مبدئي)', required=False),
                _f('evidence', 'Evidence (provisional)', 'الدليل (مبدئي)', required=False)])]),
        _f('cancel_products', 'Products to cancel', 'مستحضرات الإلغاء', 'list', required=False, item=[
            _f('name', 'Product', 'المستحضر'), _f('strength', 'Strength', 'التركيز', required=False),
            _f('application_number', 'Application number', 'رقم الطلب', required=False)])]
        + [_f(*x) for x in _SIGN[1:]]},
    'cancellation': {'req': None, 'scope': 'company', 'source': 'TCDC decision 17/09/2026',
                     'title': {'en': 'Product cancellation letter (aggregated)', 'ar': 'خطاب إلغاء المستحضرات (مجمَّع)'}, 'fields': [
        _f('company', 'Company', 'الشركة'),
        _f('products', 'Products to cancel', 'المستحضرات المطلوب إلغاؤها', 'list', item=[
            _f('name', 'Product', 'المستحضر'), _f('strength', 'Strength', 'التركيز', required=False),
            _f('application_number', 'Application number', 'رقم الطلب', required=False),
            _f('box_id', 'Box ID (provisional)', 'رقم صندوق المثائل (مبدئي)', required=False)])]
        + [_f(*x) for x in _SIGN[1:]]},
}
