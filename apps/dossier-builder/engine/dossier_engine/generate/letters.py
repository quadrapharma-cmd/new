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
