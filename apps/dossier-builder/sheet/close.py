"""Items of the list closed from the papers read (his words of 2/12: «زود النتايج اللي تقفل بيها نقاط و تعمل منها مستندات»): a rule per
item says which papers answer it and what makes them enough — the right kind, from the right party, for the right substance and maker,
final, valid on the day, signed, and saying what the state says — so an item's state is the same every time and names its paper and
pages. An item no rule covers is left to Claude's own look, never guessed. The findings are round.py's: `round.py apply` puts them in
the list.

    python3 sheet/close.py READINGS.json LIST.json FINDINGS.json [--answers ANSWERS.json] [--today YYYY-MM-DD] [--submission renewal]

States: ready (the paper is there and enough; for an item Claude writes: the data to write it are there), partial (there, but not enough
as it is — the reason said), not_ready (no such paper among those read)."""
import argparse
import datetime
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import compare as CMP  # noqa: E402
import facts as F  # noqa: E402
import readings as RD  # noqa: E402
import requirements as RQ  # noqa: E402

KIND_AR = {'cpp': 'شهادة المستحضر الصيدلاني (CPP) أو شهادة حرية البيع', 'authority_query': 'خطاب الهيئة بعد التقديم', 'registration_licence': 'إخطار التسجيل', 'variation': 'موافقة تغيير', 'price_approval': 'موافقة التسعير', 'fee_receipt': 'إيصال رسوم',
           'pv_approval': 'موافقة اليقظة الدوائية', 'inspection_report': 'تقرير التفتيش', 'manufacturing_licence': 'رخصة المصنع',
           'commercial_register': 'السجل التجاري', 'toll_licence': 'رخصة التصنيع لدى الغير', 'contract': 'عقد التصنيع',
           'gmp_certificate': 'شهادة GMP للمصنع', 'reference': 'المرجع العلمي', 'api_coa': 'شهادة تحليل المادة الفعالة',
           'api_gmp': 'شهادة GMP لمصنِّع المادة الفعالة', 'import_approval': 'موافقة الاستيراد', 'manufacturing_method': 'طريقة التصنيع',
           'batch_record': 'سجل تشغيلة', 'stability_data': 'بيانات الثبات', 'product_coa': 'شهادة تحليل المستحضر', 'method': 'طرق التحليل',
           'validation': 'تقرير التحقق من الطريقة', 'product_spec': 'مواصفات المستحضر', 'smpc': 'ملخص خصائص المستحضر', 'leaflet': 'النشرة',
           'artwork': 'التصميم', 'composition': 'بيان التركيب', 'stability_decision': 'قرار الثبات', 'cep': 'شهادة CEP', 'dmf': 'ملف DMF',
           'api_spec': 'مواصفة المادة الفعالة', 'api_process': 'وصف عملية تصنيع المادة الفعالة', 'packaging_spec': 'مواصفات مواد التعبئة',
           'power_of_attorney': 'توكيل ممثل الشركة', 'letter': 'خطاب من الهيئة', 'chromatograms': 'مطبوعات الحقن', 'other': 'ورقة أخرى',
           'development': 'تقرير التطوير الصيدلي', 'api_stability': 'بيانات ثبات المادة الفعالة', 'other_report': 'تقرير آخر'}
FOR_AR = {'renewal': 'إعادة التسجيل', 'new': 'التسجيل', 'variation': 'طلب التغيير', 'site_transfer': 'نقل التصنيع', 'source_added': 'إضافة مصدر',
          'composition_change': 'تغيير التركيب', 'source_renamed': 'تغيير اسم مصدر'}


class Context:
    def __init__(self, readings, answers=None, today=None, submission=None, company=None, variation=None, case=None):
        self.company = RD.unwrap(company) if company else {}
        self.today = today or datetime.date.today().isoformat()
        self.docs = list(RD.docs(readings))
        self.S = F.state(readings, answers, self.today)
        self.compared = CMP.compare(readings)                     # what two papers that should agree say otherwise
        self.submission = submission
        self.variation = variation or {}                          # a variation request: its class and the changes it files
        self.filing = {c.get('kind') for c in self.variation.get('changes') or [] if c.get('kind')}
        self.named = (case or {}).get('manufacturer')               # the sheet's manufacturer, when no paper names one
        self.apis = []                                              # (substance, maker) of the list's own items (close sets them)

    def dates_of(self, sources):
        """The dates of the papers a finding names (by file and pages)."""
        out = []
        for s in sources or []:
            out += [d.get('date') for f, d in self.docs if f.get('name') == s.get('name') and (d.get('pages') or '') == (s.get('pages') or '')]
        return [x for x in out if x]

    def of(self, *types, pred=None):
        return [(f, d) for f, d in self.docs if d.get('type') in types and (pred is None or pred(d.get('facts') or {}, d))]

    def maker(self):
        return (self.S['manufacturer'] or {}).get('name') or self.named

    def transfer(self):
        return next((p for p in self.S['pending'] if p['kind'] == 'site_transfer'), None)


def src(f, d=None):
    """Where a finding was read: a (file, document) pair, or a fact's reference."""
    if d is None:
        r = f
        return {'name': r.get('file'), 'pages': r.get('pages') or (f"الوثيقة {r['part']}" if r.get('part') else '')}
    return {'name': f.get('name'), 'pages': d.get('pages') or (f"الوثيقة {d['part']}" if d.get('part') else '')}


def found(state, why, fds):
    out = []
    for x in fds:
        s = src(*x) if isinstance(x, tuple) else src(x) if isinstance(x, dict) and not x.get('his_word') and not x.get('filed') else None
        if s and s not in out:
            out.append(s)
    return {'state': state, 'why': why, 'sources': out}


def safe_name(s):
    return re.sub(r'[^A-Za-z0-9]+', '-', str(s or '')).strip('-').lower() or 'x'


def compendial(std):
    return bool(re.search(r'(?<![a-z])(bp|usp|nf|ph\.?\s?eur|ep|jp)(?![a-z])', str(std or '').lower()))      # «BP2022», «USP 42»


def match(it):
    return lambda x, d: F.same_substance(x.get('substance'), it.get('name')) and F.same_maker(x.get('maker'), it.get('manufacturer'))


def standard_of(C, name):
    """The standard a substance is made to, as a composition paper or its certificate of analysis says."""
    for f, d in C.docs:
        x = d.get('facts') or {}
        for r in F.table_rows(x.get('components')) + F.table_rows(x.get('old')) + F.table_rows(x.get('new')) + F.table_rows(x.get('composition')):
            if F.same_substance(r.get('name'), name) and r.get('standard'):
                return r['standard'], (f, d)
        if d.get('type') == 'api_coa' and F.same_substance(x.get('substance'), name) and x.get('standard'):
            return x['standard'], (f, d)
    return None, None


def missing(kind, extra=''):
    return {'state': 'not_ready', 'why': f'لا {KIND_AR.get(kind, kind)} بين الأوراق المقروءة' + (f'؛ {extra}' if extra else '') + '.', 'sources': []}


def title(d):
    return d.get('title') or KIND_AR.get(d.get('type'), d.get('type'))


def at(d):
    return F.when(d.get('date')) if d.get('date') else 'بلا تاريخ مقروء'


def for_maker(C, kind):
    """A paper of the product's manufacturer (its licence, GMP, contract): of the approved one, and said for the one a transfer names."""
    m, t = C.maker(), C.transfer()
    fds = C.of(kind, pred=lambda x, d: F.same_maker(x.get('manufacturer') or x.get('party') or '', m)) if m else C.of(kind)
    tail = f"وإن صدرت موافقة نقل التصنيع فلـ«{t['change']['facts']['manufacturer']}»" if t else ''
    if not fds:
        return missing(kind, (f'المطلوب لمصنِّع المستحضر «{m}»' if m else 'ولم يُعرف مصنِّع المستحضر من الأوراق ولا من ورقة المستحضر')
                       + (f'، {tail}' if tail else ''))
    f, d = fds[-1]
    who = m or (d.get('facts') or {}).get('manufacturer')
    return found('partial' if t else 'ready', f"{title(d)} ({at(d)})" + (f" لـ«{who}»" if who else '') + (f'؛ {tail}' if tail else '') + '.', fds)


def r_licence(i, C):
    fds = C.of('registration_licence', pred=lambda x, d: d.get('stage') == 'final')
    if not fds:
        return missing('registration_licence')
    f, d = sorted(fds, key=lambda fd: str(fd[1].get('date') or ''))[-1]
    x = d['facts']
    late = x.get('valid_to') and F.before(str(x['valid_to']), C.today)
    return found('partial' if late else 'ready', f"إخطار التسجيل النهائي {x.get('reg_no') or d.get('ref') or ''} صادر {at(d)}، "
                 f"ساري حتى {F.when(x.get('valid_to'))}" + ('، وقد انتهى' if late else '') +
                 (f"، نوع الترخيص {F.LICENCE_AR.get(x.get('licence'), x.get('licence'))}" if x.get('licence') else '') + '.', [(f, d)])


def r_price(i, C):
    fds = C.of('price_approval')
    if not fds:
        return missing('price_approval')
    f, d = sorted(fds, key=lambda fd: str(fd[1].get('date') or ''))[-1]
    p = C.S['price'] or {}
    return found('partial' if p.get('expired') else 'ready', f"{title(d)}: {p.get('value')} {p.get('currency') or ''}".rstrip() +
                 (f"، سارية حتى {F.when(p['valid_to'])}" if p.get('valid_to') else '') + ('، وقد انتهت' if p.get('expired') else '') + '.', [(f, d)])


def r_letters(i, C):
    fds = [(f, d) for f, d in C.docs if d.get('issuer') == 'authority' and d.get('type') in ('variation', 'stability_decision', 'letter', 'price_approval')]
    if not fds:
        return missing('letter')
    gaps = [f"«{title(d)}» يشير إلى {d['facts']['refers_to']}، وليست بين الأوراق" for f, d in fds if (d.get('facts') or {}).get('refers_to')]
    t = C.transfer()
    if t and t['stage'] == 'inferred':
        gaps.append(f"تنقص موافقة {t['what']}")
    names = '، '.join(f"{title(d)} ({at(d)})" for f, d in fds)
    return found('partial' if gaps else 'ready', f'موجود: {names}.' + (' ينقص: ' + '؛ '.join(gaps) + '.' if gaps else ''), fds)


def r_variations(i, C):
    fds = C.of('variation')
    if C.variation:                                          # a variation request: the preliminary approval of what it files
        pre = [(f, d) for f, d in fds if d.get('stage') == 'preliminary']
        if not pre:
            return {'state': 'not_ready', 'why': 'لا موافقة مبدئية مقروءة على التغيير المقدَّم.', 'sources': []}
        return found('ready', 'الموافقة المبدئية: ' + '؛ '.join(f"{F.what_of(d.get('facts') or {})} ({at(d)})" for f, d in pre) + '.', pre)
    if not fds and not C.S['pending']:
        return {'state': 'ready', 'why': 'لم تُقرأ تغييرات بعد إخطار التسجيل.', 'sources': []}
    final = [f"{F.what_of(d['facts'])} ({at(d)})" for f, d in fds if d.get('stage') == 'final']
    waiting = [f"{p['what']} ({F.when(p['since'])})" for p in C.S['pending']]
    return found('partial' if waiting else 'ready', ('نهائية: ' + '؛ '.join(final) + '. ' if final else '') +
                 ('بلا موافقة نهائية مقروءة: ' + '؛ '.join(waiting) + '.' if waiting else ''), fds)


def r_fees(i, C):
    fds = C.of('fee_receipt')
    wanted = {C.submission} | C.filing                       # a variation's fees may be paid for the change itself (a site transfer)
    mine = [(f, d) for f, d in fds if (d.get('facts') or {}).get('for') in wanted]
    if mine:
        return found('ready', '؛ '.join(f"إيصال {d['facts'].get('no')} لرسوم {FOR_AR.get(d['facts'].get('for'), d['facts'].get('for'))}" for f, d in mine) + '.', mine)
    other = '؛ '.join(f"إيصال {d['facts'].get('no')} ({FOR_AR.get(d['facts'].get('for'), d['facts'].get('for') or 'غرض غير مقروء')})" for f, d in fds)
    return {'state': 'not_ready', 'why': f"لا إيصال لرسوم {FOR_AR.get(C.submission, 'هذا الطلب')}" + (f'؛ المقروء: {other}' if other else '') + '.',
            'sources': [src(f, d) for f, d in fds]}


def texts(kinds):
    def rule(i, C):
        fds = C.of(*kinds)
        if not fds:
            return missing(kinds[0])
        diffs = []
        for f, d in fds:
            diffs += [f"«{title(d)}»: {x}" for x in F.differences(C.S, d)]
            diffs += [f"«{title(d)}»: {n}" for n in d.get('notes') or []]
        head = '، '.join(f"{title(d)} ({at(d)})" for f, d in fds)
        if diffs:
            return found('partial', f"المعتمد موجود ({head}) ويخالف الحال: " + '؛ '.join(dict.fromkeys(diffs)) + '؛ يُكتب محدَّثًا.', fds)
        return found('ready', f"المعتمد موجود ({head}) ويوافق الحال.", fds)
    return rule


def paper(kind, extra=''):
    def rule(i, C):
        fds = C.of(kind)
        if not fds:
            return missing(kind, extra)
        f, d = fds[-1]
        return found('ready', f"{title(d)} ({at(d)}).", fds)
    return rule


def composition(C):
    """The full composition the state stands on: the approved change's, or the composition paper whose total is the state's."""
    comp = C.S['composition'] or {}
    rows = comp.get('components') or []
    if len([r for r in rows if not str(r.get('function') or 'active').lower().startswith('activ')]):
        return rows, comp.get('total'), [comp['from']] if comp.get('from') else []
    for f, d in C.of('composition'):
        x = d.get('facts') or {}
        for rows2, total in ((F.table_rows(x.get('components')), x.get('composition_total') or x.get('total')), (F.table_rows(x.get('old')), x.get('old_total')),
                             (F.table_rows(x.get('new')), x.get('new_total'))):
            if rows2 and total and F.number(total) == F.number(comp.get('total')):
                return rows2, total, [(f, d)]
    return rows, comp.get('total'), []


def r_composition(i, C):
    rows, total, fds = composition(C)
    excip = [r for r in rows if not str(r.get('function') or 'active').lower().startswith('activ')]
    if not rows:
        return missing('composition')
    pend = next((p for p in C.S['pending'] if p['kind'] == 'composition_change'), None)
    tail = f"؛ وإن صدرت الموافقة النهائية على تغيير التركيب فعلى الجديد ({pend['change']['facts'].get('total')})" if pend else ''
    srcs = [fd for fd in fds if isinstance(fd, tuple)]
    if not excip:
        return found('partial', f'المواد الفعالة وحدها مقروءة (الوزن الكلي {total})؛ ينقص بيان السواغات' + tail + '.', srcs)
    return found('ready', f'البيانات كافية ليكتبه Claude: {len(rows)} مكوّنًا، الوزن الكلي {total}' + tail + '.', srcs)


def latest_spec(C):
    fds = sorted(C.of('product_spec'), key=lambda fd: str(fd[1].get('date') or ''))
    signed = [fd for fd in fds if fd[1].get('signed')]
    return (signed or fds)[-1:] if fds else []


def r_spec(i, C):
    fds = latest_spec(C)
    if not fds:
        return missing('product_spec')
    f, d = fds[0]
    diffs = [x['ar'] for x in C.compared if x['what'] == 'spec']
    state = 'ready' if d.get('signed') and not diffs else 'partial'
    return found(state, f"{title(d)} ({at(d)})" + ('' if d.get('signed') else '، غير موقعة') + '.'
                 + (f" وتختلف المواصفات المقروءة في {len(diffs)} موضعًا: " + ' '.join(diffs[:6]) + (' …' if len(diffs) > 6 else '') if diffs else ''), fds)


def r_description(i, C):
    a, b = r_composition(i, C), r_spec(i, C)
    state = 'ready' if a['state'] == b['state'] == 'ready' else ('not_ready' if 'not_ready' in (a['state'], b['state']) else 'partial')
    return {'state': state, 'why': f"التركيب: {a['why']} المواصفات: {b['why']}", 'sources': a['sources'] + b['sources']}


def r_manufacturers(i, C):
    t, m = C.transfer(), C.maker()
    if not m:
        return missing('registration_licence', 'لم يُقرأ مصنِّع المستحضر')
    if t:
        return {'state': 'partial', 'why': f"المصنِّع المعتمد «{m}»، وفي الأوراق {t['what']} بلا موافقة مقروءة.", 'sources': []}
    if C.S['manufacturer']:
        return {'state': 'ready', 'why': f"المصنِّع «{m}» ({F.where(C.S['manufacturer']['from'])}).", 'sources': []}
    named = C.of('gmp_certificate', 'manufacturing_licence', pred=lambda x, d: F.same_maker(x.get('manufacturer') or '', m))
    if named:                                                # a new registration: the sheet's maker, as its own papers name it
        return found('ready', f"المصنِّع «{m}» كما في ورقة المستحضر، وتسمّيه {title(named[-1][1])} ({at(named[-1][1])}).", named)
    return {'state': 'partial', 'why': f"المصنِّع «{m}» من ورقة المستحضر وحدها؛ لم تُقرأ ورقة تسمّيه (رخصة المصنع أو شهادة GMP).", 'sources': []}


def r_making(i, C):
    fds = C.of('manufacturing_method', 'batch_record')
    if not fds:
        return {'state': 'not_ready', 'why': 'لا طريقة تصنيع ولا سجلات تشغيلات بين الأوراق المقروءة.', 'sources': []}
    return found('ready', '؛ '.join(f"{title(d)} ({at(d)})" for f, d in fds) + '.', fds)


def r_methods(i, C):
    meth, val = C.of('method'), C.of('validation')
    if not meth:
        return missing('method')
    analytes = list(dict.fromkeys(a for f, d in meth for a in (d.get('facts') or {}).get('analytes') or []))
    done = {(d.get('facts') or {}).get('analyte', '').lower() for f, d in val}
    gaps = [a for a in analytes if a.lower() not in done and not any(F.same_substance(a, v) for v in done if v)]
    unsigned = [f"«{title(d)}»" for f, d in val + meth if d.get('signed') is False]
    twins = {}
    for f, d in meth:
        if d.get('ref'):
            twins.setdefault(d['ref'], []).append(f.get('name'))
    why = [f"الطرق: {len(meth)}، والتحقق: {len(val)}"]
    if gaps:
        why.append('لا تحقق مقروء لطريقة: ' + '، '.join(gaps))
    if unsigned:
        why.append('غير موقع: ' + '، '.join(unsigned))
    why += [f"نسختان مختلفتان برقم واحد {r}" for r, xs in twins.items() if len(set(xs)) > 1]
    why += [f"«{title(d)}»: {n}" for f, d in meth + val for n in d.get('notes') or []]
    why += [x['ar'] for x in C.compared if x['what'] == 'method']
    return found('partial' if len(why) > 1 else 'ready', '؛ '.join(why) + '.', meth + val)


def r_batches(i, C):
    fds = C.of('product_coa')
    more = [(f, d) for f, d in C.of('chromatograms') if (d.get('facts') or {}).get('batch')]
    if not fds:
        return missing('product_coa')
    bits = [f"{d['facts'].get('batch')} (إنتاج {F.when(d['facts'].get('mfg'))}" + ('، غير موقعة' if d.get('signed') is False else '') + ')' for f, d in fds]
    bits += [f"ومطبوعات {title(d)}" for f, d in more]
    return found('partial' if any(d.get('signed') is False for f, d in fds) else 'ready', 'شهادات تحليل التشغيلات: ' + '؛ '.join(bits) + '.', fds + more)


def r_authority_certs(i, C):
    """1.2.2: the authority's own certificates the file carries — an analysis by its central laboratories (CADC), a stability
    approval, an equivalence or a technical approval."""
    cadc = C.of('product_coa', pred=lambda x, d: d.get('issuer') == 'authority')
    fds = C.of('stability_decision') + cadc
    if not cadc and any('cadc' in a.lower() for a in i.get('asks') or []):     # a variation asks the laboratories' own analysis
        return {'state': 'partial' if fds else 'not_ready', 'sources': [src(f, d) for f, d in fds],
                'why': ('؛ '.join(f"{title(d)} ({at(d)})" for f, d in fds) + '، ولا ' if fds else 'لا ') +
                       'شهادة تحليل من المعامل المركزية (CADC) للتشغيلات التي يطلبها التغيير بين الأوراق المقروءة.'}
    if not fds:
        return {'state': 'not_ready', 'why': 'لا شهادة تحليل من المعامل المركزية (CADC) ولا موافقة ثبات أو تكافؤ من الهيئة بين الأوراق المقروءة.',
                'sources': []}
    return found('ready', '؛ '.join(f"{title(d)} ({at(d)})" for f, d in fds) + '.', fds)


def r_coas(i, C):
    """Certificates of analysis as another authority's Module 1 asks them in one item: of each drug substance from each approved
    maker, of the product, or both, as the item's title says."""
    t = (i.get('title_en') or '').lower()
    api = bool(re.search(r'active|substance', t)) or 'finished' not in t
    fpp = 'finished' in t or not re.search(r'active|substance', t)
    have, lack, fds = [], [], []
    if api:
        pairs = C.apis or [(s['name'], m['name']) for s in C.S['substances'] for m in s['makers'] if m.get('state') == 'approved']
        for name, maker in pairs:
            got = C.of('api_coa', pred=lambda x, d, n=name, k=maker: F.same_substance(x.get('substance'), n) and (not k or F.same_maker(x.get('maker'), k)))
            (have if got else lack).append(f"«{name}»" + (f" من «{maker}»" if maker else ''))
            fds += got
    if fpp:
        got = C.of('product_coa')
        (have if got else lack).append('المستحضر')
        fds += got
    if not have:
        return {'state': 'not_ready', 'why': 'لا شهادة تحليل بين الأوراق المقروءة لـ: ' + '، '.join(lack) + '.', 'sources': []}
    return found('partial' if lack else 'ready', 'شهادات تحليل: ' + '، '.join(have) + '.' + (f" وتنقص: {'، '.join(lack)}." if lack else ''), fds)


def r_written(what):
    """An item the program writes itself, as another authority asks it (its writer gives the finding once it has written it)."""
    return lambda i, C: {'state': 'partial', 'why': f'يكتب Claude {what} من الأوراق وورقة الشركة.', 'sources': []}


def r_stability(i, C):
    data, dec = C.of('stability_data'), C.of('stability_decision')
    if data:
        return found('ready', '؛ '.join(f"{title(d)} ({at(d)})" for f, d in data) + '.', data + dec)
    if dec:
        refs = [d['facts']['refers_to'] for f, d in dec if (d.get('facts') or {}).get('refers_to')]
        return found('partial', '؛ '.join(f"{title(d)} ({at(d)})" for f, d in dec) + ' بلا بروتوكول ولا نتائج ثبات' +
                     (f"، ويشير إلى {'، '.join(refs)} وليست بين الأوراق" if refs else '') + '.', dec)
    return missing('stability_data')


def per_api(kind, recent_years=None):
    def rule(i, C):
        it = i.get('item') or {}
        fds = C.of(kind, pred=lambda x, d: F.same_substance(x.get('substance'), it.get('name')) and F.same_maker(x.get('maker'), it.get('manufacturer')))
        if not fds:
            return missing(kind, f"لـ«{it.get('name')}» من «{it.get('manufacturer')}»")
        f, d = sorted(fds, key=lambda fd: str((fd[1].get('facts') or {}).get('mfg') or fd[1].get('date') or ''))[-1]
        x = d.get('facts') or {}
        why = f"{title(d)}" + (f" للتشغيلة {x['batch']}" if x.get('batch') else '') + (f"، إنتاج {F.when(x['mfg'])}" if x.get('mfg') else '') + \
              (f"، انتهاء {F.when(x['exp'])}" if x.get('exp') else '')
        en = f"The copy at hand is for batch {x.get('batch') or '?'}" + (f" (made {x['mfg']}, expiry {x.get('exp') or '?'})" if x.get('mfg') else '')
        if x.get('exp') and F.before(str(x['exp']), C.today):
            return {**found('partial', why + '؛ انتهت صلاحية التشغيلة، فتلزم شهادة تشغيلة حديثة.', fds),
                    'why_en': en + ', which has expired: please send the certificate of a recent batch.'}
        if recent_years and x.get('mfg') and F.before(str(x['mfg']), F.add_months(C.today[:7], -12 * recent_years)):
            return {**found('partial', why + '؛ أُنتجت التشغيلة قبل أكثر من سنتين، فتُطلب شهادة تشغيلة حديثة.', fds),
                    'why_en': en + ', made more than two years ago: please send the certificate of a recent batch.'}
        if x.get('valid_to') and F.before(str(x['valid_to']), C.today):
            return found('partial', why + '؛ منتهية.', fds)
        return found('ready', why + '.', fds)
    return rule


def r_monograph(i, C):
    it = i.get('item') or {}
    std, fd = standard_of(C, it.get('name'))
    if not std:
        return {'state': 'not_ready', 'why': f"لم يُقرأ معيار «{it.get('name')}» (دستور أو مواصفة داخلية).", 'sources': []}
    if compendial(std):
        return found('ready', f"مادة دستورية ({std}): يكتب Claude البند من دستورها.", [fd])
    return found('partial', f"معيار «{it.get('name')}» «{std}» ليس دستوريًا: يُكتب البند من بيانات المصنِّع.", [fd])


def r_api_maker(i, C):
    it = i.get('item') or {}
    s = next((s for s in C.S['substances'] if F.same_substance(s['name'], it.get('name'))), None)
    m = next((m for m in (s or {}).get('makers') or [] if F.same_maker(m['name'], it.get('manufacturer'))), None)
    if m is None:
        return {'state': 'not_ready', 'why': f"«{it.get('manufacturer')}» ليس بين مصادر «{it.get('name')}» في الأوراق المقروءة.", 'sources': []}
    refs = [r for r in (m.get('from'), m.get('from_rename'), m.get('site_from')) if r]
    why = f"«{m['name']}»" + (f"، {m['country']}" if m.get('country') else '') + (f"، الموقع: {m['site']}" if m.get('site') else '')
    if m['state'] != 'approved':
        return found('partial', why + f"؛ موافقته مبدئية ({F.where(m['from'])}).", refs)
    if not m.get('site'):
        return {**found('partial', why + '؛ ينقص عنوان موقع التصنيع.', refs), 'why_en': 'Please state the full address of the manufacturing site.'}
    return found('ready', why + '.', refs)


def r_api_file(i, C):
    it = i.get('item') or {}
    fds = C.of('dmf', 'api_process', 'cep', pred=match(it))
    if fds:
        return found('ready', '؛ '.join(f"{title(d)} ({at(d)})" for f, d in fds) + '.', fds)
    if it.get('atypical'):
        return {'state': 'not_ready', 'why': f"لا وصف موجز لعملية التصنيع ومخططها والمواد المستخدمة، ولا إقرار الخلو من TSE/BSE، من "
                                             f"«{it.get('manufacturer')}» بين الأوراق المقروءة.", 'sources': []}
    return {'state': 'not_ready', 'why': f"لا ملف DMF من «{it.get('manufacturer')}» لمادة «{it.get('name')}» بين الأوراق المقروءة؛ يُطلب من المصنِّع.",
            'sources': []}


def r_api_spec(i, C):
    it = i.get('item') or {}
    spec = C.of('api_spec', pred=match(it))
    if spec:
        return found('ready', '؛ '.join(f"{title(d)} ({at(d)})" for f, d in spec) + '.', spec)
    coa = C.of('api_coa', pred=match(it))
    if coa:
        return {**found('partial', f"حدود مواصفات المصنِّع مقروءة من شهادة تحليله ({title(coa[-1][1])})؛ تنقص مواصفة مصنِّع المستحضر للمادة الخام.", coa),
                'why_en': 'Only the certificate of analysis is at hand: please send your full specification of the substance.'}
    return missing('api_spec', f"لـ«{it.get('name')}» من «{it.get('manufacturer')}»")


def r_api_how(i, C):
    it = i.get('item') or {}
    how = ('المسار المختصر للمادة غير النمطية (NP.CAPP.066)' if it.get('atypical') else
           {'CEP': 'شهادة CEP', 'DMF': 'ملف DMF', 'PQ': 'اعتماد WHO PQ'}.get(it.get('option'), 'بيانات كاملة (ملف DMF من المصنِّع)'))
    return {'state': 'ready', 'why': f"يكتبه Claude: «{it.get('name')}» من «{it.get('manufacturer')}» يُقدَّم بـ{how}.", 'sources': []}


def r_excipients(i, C):
    rows, total, fds = composition(C)
    ex = [r for r in rows if not str(r.get('function') or 'active').lower().startswith('activ')]
    if not ex:
        return missing('composition', 'لم يُقرأ بيان السواغات')
    said = '، '.join(f"{r.get('name')} ({r.get('standard') or 'بلا معيار مقروء'})" for r in ex)
    own = [r.get('name') for r in ex if not compendial(r.get('standard'))]
    if own:
        return found('partial', f"معايير السواغات من بيان التركيب: {said}؛ ولـ{('، '.join(own))} مواصفة داخلية أو غير مقروءة، فتُرفق مواصفتها وشهادة تحليلها.", fds)
    return found('ready', f"السواغات كلها دستورية ({said}): يكتب Claude البند.", fds)


def r_pack(i, C):
    fds = C.of('packaging_spec')
    if fds:
        return found('ready', '؛ '.join(f"{title(d)} ({at(d)})" for f, d in fds) + '.', fds)
    pack = C.S['product'].get('pack')
    if pack:
        return found('partial', f"العبوة من الإخطار: {pack['value']}؛ تنقص مواصفات مواد التعبئة وشهادات تحليلها.", [pack['from']])
    return missing('packaging_spec')


def r_waiver(i, C):
    if not str(i.get('title_ar') or '').startswith('مبرر الإعفاء'):
        return None
    form = C.S['product'].get('dosage_form')
    if not form:
        return missing('registration_licence', 'لم يُقرأ الشكل الصيدلي')
    if RQ.route_of(form['value'])['aqueous_solution']:
        return found('ready', f"الشكل الصيدلي «{form['value']}» محلول مائي عند استعماله: البيانات كافية ليكتب Claude مبرر الإعفاء "
                              '(GL.CAPP.024 §2.2)، ويُسمّى فيه المستحضر المرجعي.', [form['from']])
    return found('partial', f"الشكل الصيدلي «{form['value']}» لا يُقرأ محلولًا مائيًا: يُراجع وجه الإعفاء.", [form['from']])


def company_ok(C):
    """What the company's sheet lacks for a document in its name: [Arabic words]."""
    c, s = C.company, (C.company.get('signer') or {})
    miss = [] if (c.get('name_en') or c.get('name_ar')) else ['اسم الشركة']
    miss += [] if (s.get('name_en') or s.get('name_ar')) else ['المفوَّض بالتوقيع']
    return miss if c else ['ورقة الشركة كلها (لم تُحفظ)']


def r_form(i, C):
    P = C.S['product']
    miss = [w for k, w in (('name', 'الاسم التجاري'), ('dosage_form', 'الشكل الصيدلي'), ('holder', 'صاحب الترخيص')) if not P.get(k)]
    miss += [] if C.maker() else ['مصنِّع المستحضر']
    miss += [] if C.S['substances'] else ['المواد الفعالة']
    miss += company_ok(C)
    if miss:
        return {'state': 'partial', 'why': 'ينقص لكتابة نموذج الطلب والتعهد: ' + '، '.join(miss) + '.', 'sources': []}
    return found('ready', 'البيانات كافية ليكتب Claude نموذج الطلب والتعهد من الأوراق وورقة الشركة.', [C.S['licence_ref']] if C.S['licence_ref'] else [])


def r_company_doc(what):
    def rule(i, C):
        miss = company_ok(C)
        if miss:
            return {'state': 'partial' if C.company else 'not_ready', 'why': f'ينقص لكتابة {what}: ' + '، '.join(miss) + '.', 'sources': []}
        return {'state': 'ready', 'why': f'البيانات كافية ليكتب Claude {what} باسم الشركة.', 'sources': []}
    return rule


def r_salt(i, C):
    rows, total, fds = composition(C)
    act = [r for r in rows if str(r.get('function') or 'active').lower().startswith('activ')]
    told = [r for r in act if r.get('salt_of') and r.get('mw') and r.get('mw_base')]
    if act and len(told) == len(act):
        return found('ready', 'البيانات كافية لحساب المكافئ: ' + '، '.join(f"{r['name']} ← {r['salt_of']}" for r in told) + '.', fds)
    return {'state': 'partial', 'why': 'يُذكر لكل مادة فعالة: أقوتها على صورة الملح (أو الهيدرات) أم على القاعدة، ووزناهما الجزيئيان؛ '
                                       'فيحسب Claude المكافئ ويكتبه.', 'sources': []}


def r_sequence(what):
    def rule(i, C):
        P = C.S['product']
        miss = [] if P.get('name') else ['الاسم التجاري']
        miss += [] if C.submission else ['نوع الطلب']
        if miss:
            return {'state': 'partial', 'why': f'ينقص لكتابة {what}: ' + '، '.join(miss) + '.', 'sources': []}
        return {'state': 'partial', 'why': f'يكتب Claude {what} عند بناء التسلسل؛ ينقص رقم التتبع حتى تعطيه الهيئة (يُترك خانة تُملأ).', 'sources': []}
    return rule


def api_doc(*types):
    def get(i, C):
        it = i.get('item') or {}
        return it, C.of(*types, pred=match(it))
    return get


def r_api_from_file(what, compendial_ok=False):
    """An item of the drug substance that comes from the maker's file (DMF or CEP), or — where the case allows — from its pharmacopoeia."""
    def rule(i, C):
        it, fds = api_doc('dmf', 'cep')(i, C)
        if fds:
            return found('ready', f"{what} من {title(fds[0][1])} ({at(fds[0][1])}).", fds)
        std, fd = standard_of(C, it.get('name'))
        if std and compendial(std):
            if compendial_ok or it.get('atypical'):
                return found('ready', f"مادة دستورية ({std}): يكتب Claude {what} من دستورها.", [fd])
            return found('partial', f"مادة دستورية ({std}): يُكتب {what} من دستورها، ويلزم معه ما في ملف المصنِّع (DMF) أو شهادة CEP.", [fd])
        return {'state': 'not_ready', 'why': f"لا ملف DMF ولا شهادة CEP من «{it.get('manufacturer')}» يُكتب منه {what}.", 'sources': []}
    return rule


def r_api_pack(i, C):
    it, fds = api_doc('dmf', 'api_spec', 'api_coa')(i, C)
    has = [(f, d) for f, d in fds if (d.get('facts') or {}).get('packing') or d.get('type') == 'dmf']
    if has:
        f, d = has[-1]
        return found('ready', f"عبوة المادة: {(d.get('facts') or {}).get('packing') or 'من ملف DMF'} ({title(d)}).", has)
    return {'state': 'not_ready', 'why': f"لا وصف لعبوة المادة من «{it.get('manufacturer')}» (يُطلب مع شهادة التحليل أو ملف DMF).", 'sources': []}


def r_api_stability(i, C):
    it, fds = api_doc('api_stability', 'dmf')(i, C)
    if fds:
        return found('ready', f"{title(fds[-1][1])} ({at(fds[-1][1])}).", fds)
    coa = [(f, d) for f, d in C.of('api_coa', pred=match(it)) if (d.get('facts') or {}).get('retest') or (d.get('facts') or {}).get('exp')]
    if coa:
        x = coa[-1][1]['facts']
        return {**found('partial', f"مدة إعادة الاختبار أو الصلاحية من شهادة التحليل ({x.get('retest') or x.get('exp')})؛ تنقص بيانات ثبات المادة من المصنِّع.", coa),
                'why_en': 'Only the retest or expiry date on the certificate is at hand: please send the stability data of the substance.'}
    return {'state': 'not_ready', 'why': f"لا بيانات ثبات للمادة من «{it.get('manufacturer')}».", 'sources': []}


def r_reference_standards(scope):
    def rule(i, C):
        meth = C.of('method')
        named = [(f, d) for f, d in meth if (d.get('facts') or {}).get('reference_standards')]
        if named:
            return found('ready', 'المواد المرجعية المستخدمة: ' + '، '.join(dict.fromkeys(x for f, d in named for x in d['facts']['reference_standards'])) + '.', named)
        if scope == 'api':
            std, fd = standard_of(C, (i.get('item') or {}).get('name'))
            if std and compendial(std):
                return found('partial', f'مادة دستورية ({std}): مادتها المرجعية الدستورية (CRS) تُذكر مع شهادتها.', [fd])
        if meth:
            return found('partial', 'طرق التحليل موجودة، ولم تُقرأ فيها المواد المرجعية وشهاداتها.', meth)
        return missing('method', 'ولا مواد مرجعية مقروءة')
    return rule


def r_development(i, C):
    fds = C.of('development')
    if fds:
        return found('ready', f"{title(fds[-1][1])} ({at(fds[-1][1])}).", fds)
    return {'state': 'not_ready', 'why': 'لا تقرير تطوير صيدلي ولا بيانات مقارنة بالمستحضر المرجعي بين الأوراق المقروءة.', 'sources': []}


def r_impurities(i, C):
    meth = C.of('method')
    imp = [(f, d) for f, d in meth if any('impur' in str(a).lower() or 'شوائب' in str(a) for a in (d.get('facts') or {}).get('analytes') or [])]
    if imp:
        return found('ready', 'اختبار الشوائب في طرق التحليل (' + '، '.join(title(d) for f, d in imp) + ')؛ يكتب Claude توصيفها.', imp)
    return found('partial', 'لم يُقرأ اختبار للشوائب في طرق التحليل.', meth) if meth else missing('method')


def r_spec_justified(i, C):
    specs = C.of('product_spec')
    if not specs:
        return missing('product_spec')
    dec = {d.get('date') for f, d in C.of('stability_decision') if d.get('issuer') == 'authority'}
    approved = [(f, d) for f, d in specs if d.get('signed') and (d.get('date') in dec or d.get('issuer') == 'authority')]
    if approved:
        f, d = approved[-1]
        return found('ready', f"المواصفات معتمدة من الهيئة ({title(d)}، {at(d)}): يكتب Claude تبريرها.", approved)
    return found('partial', 'المواصفات المقروءة غير معتمدة أو غير موقعة؛ يُكتب تبريرها حين تُعتمد.', specs)


def r_facilities(i, C):
    fds = for_maker(C, 'gmp_certificate')
    if fds['state'] != 'not_ready':
        return {**fds, 'state': 'partial', 'why': 'من وثائق المصنع: ' + fds['why'] + ' ويكتب Claude البند منها.'}
    who = f"«{C.maker()}»" if C.maker() else 'مصنِّع المستحضر'
    return {'state': 'not_ready', 'why': f'لا وثائق لمنشآت {who} ومعداتها (شهادة GMP أو ملف المصنع الرئيسي).', 'sources': []}


RULES = {'M1-03': r_fees, 'M1-04': r_licence, 'M1-05': r_price, 'M1-06': r_letters, 'M1-07': r_variations, 'M1-08': paper('pv_approval'),
         'M1-09': texts(('smpc', 'leaflet')), 'M1-11': texts(('artwork',)), 'M1-12': paper('inspection_report'),
         'M1-18': lambda i, C: for_maker(C, 'manufacturing_licence'), 'M1-19': paper('commercial_register'),
         'M1-20': paper('toll_licence'), 'M1-24': lambda i, C: for_maker(C, 'contract'), 'M1-31': r_composition, 'M1-36': r_spec,
         'M1-37': lambda i, C: for_maker(C, 'gmp_certificate'), 'M1-41': paper('reference'), 'M1-42': paper('reference'),
         'M1-13': per_api('import_approval'), 'M1-35': per_api('api_coa', recent_years=2), 'M1-38': per_api('api_gmp'),
         'M1-39': per_api('cep'), 'S-16': per_api('cep'),     # a maker filed by its CEP: the certificate itself, read or still missing
         'P-01': r_description, 'P-03': r_manufacturers, 'P-04': r_making, 'P-05': r_making, 'P-06': r_making, 'P-07': r_making,
         'R-01': r_making, 'R-02': r_making, 'P-09': r_spec, 'P-10': r_methods, 'P-11': r_batches, 'P-16': r_stability,
         'S-01': r_monograph, 'S-02': r_monograph, 'S-03': r_monograph, 'S-04': r_api_maker, 'S-05': r_api_file, 'S-08': r_api_spec,
         'S-10': per_api('api_coa', recent_years=2), 'S-15': r_api_how, 'P-08': r_excipients, 'P-15': r_pack, 'R-03': r_methods,
         'M1-02': paper('power_of_attorney'), 'R-04': paper('reference'), 'M5-11': paper('reference'), 'M5-04': r_waiver,
         'M1-01': r_form, 'M1-25': r_company_doc('إقرار منتجات شركة التصنيع لدى الغير'), 'M1-32': r_salt,
         'M1-43': r_sequence('خطاب التغطية'), 'M1-44': r_sequence('جدول التتبع'),
         'S-06': r_api_from_file('إثبات التركيب'), 'S-07': r_api_from_file('بيان الشوائب'), 'S-09': r_api_from_file('الطرق والتحقق'),
         'S-11': r_api_from_file('تبرير المواصفات', compendial_ok=True), 'S-12': r_reference_standards('api'), 'S-13': r_api_pack,
         'S-14': r_api_stability, 'P-02': r_development, 'P-12': r_impurities, 'P-13': r_spec_justified,
         'P-14': r_reference_standards('product'), 'A-01': r_facilities,
         'M5-01': lambda i, C: {'state': 'ready', 'why': 'يقوم مقامه ملف XML في تسلسل eCTD.', 'sources': []},
         'M5-09': paper('other_report'), 'M1-34': r_authority_certs, 'M1-14': paper('cpp')}

# another authority's own Module 1 items, and Egypt's list for biologicals, by what the item is (its English title): the program's
# rule for the same paper, first that fits (a title the first line fits has no rule: a declaration, a comparison, a form of its own)
BY_TITLE = (
    (r'declaration|pledge|commitment|list of|pharmacovigilance|history|comprehension|foreign|promotional|comparison|comparative|'
     r'listed drug|investigational|reference (model|product)|innovator|fda form|excipient|solvent', None),
    (r'cover letter', r_written('خطاب التغطية')),
    (r'composition certificate', r_composition),
    (r'summary of product characteristics|\bsmpc\b|\bspc\b|labell?ing text|package insert|\binsert\b|leaflet', texts(('smpc', 'leaflet'))),
    (r'mock-?ups?|artwork|carton|container label|^labell?ing$|layout', texts(('artwork',))),
    (r'gmp certificate', lambda i, C: for_maker(C, 'gmp_certificate')),
    (r'manufacturing licen[cs]e', lambda i, C: for_maker(C, 'manufacturing_licence')),
    (r'certificates? of analysis', r_coas),
    (r'\bcpp\b|certificate of pharmaceutical product|free[- ]sales? certificate', paper('cpp')),
    (r'letter of attorney|power of attorney|authori[sz]ation letter|letter of authori[sz]ation|agency agreement', paper('power_of_attorney')),
    (r'commercial register', paper('commercial_register')),
    (r'pricing certificate', r_price),
    (r'inspection report', paper('inspection_report')),
    (r'proof of payment|fees? (payment )?receipt', r_fees),
    (r'manufacturing agreement', lambda i, C: for_maker(C, 'contract')),
    (r'variation approvals', r_variations),
    (r'stability summary', r_stability),
    (r'batch (manufacturing|record)|executed (batch|production)', paper('batch_record')),
    (r'standard operating procedures? .*analysis|analytical procedures?', paper('method')))


def rule_of(i):
    """The rule for an item: by its number in Egypt's list, else by what another authority's item is."""
    if i.get('req') in RULES:
        return RULES[i['req']]
    t = (i.get('title_en') or '').strip().lower()
    return next((r for rx, r in BY_TITLE if re.search(rx, t)), None) if t else None


def for_change(i, r, C):
    """A finding on an item that holds what a variation asks: «ready» only from a paper dated on or after the change; what is
    asked is said either way, so the request letters carry it."""
    since, asks = i.get('since'), '؛ '.join(i['asks'])
    if r['state'] == 'ready':
        if since and any(not F.before(d, since) for d in C.dates_of(r.get('sources'))):
            return r
        return {**r, 'state': 'partial', 'why': r['why'] + (f" والمقروء سابق للتغيير ({F.when(since)})؛" if since else ' ولا يُعرف أنه يخص التغيير؛')
                + f" ويلزم في طلب التغيير: {asks}."}
    return {**r, 'why': r['why'] + f" ويلزم في طلب التغيير: {asks}."}


def close(readings, lst, answers=None, today=None, submission=None, company=None):
    """{'status': {item key: finding}, 'covered': n, 'left': [items no rule covers]} for the list's items that are not exempt."""
    lst = RD.unwrap(lst)
    case = lst.get('case') or {}
    C = Context(readings, answers, today, submission or case.get('submission'), company, case.get('variation'), case)
    C.apis = list(dict.fromkeys((it['name'], it.get('manufacturer')) for it in ((i.get('item') or {}) for i in lst.get('items') or []) if it.get('name')))
    status, left, optional = {}, [], []
    for i in lst.get('items') or []:
        if i.get('word') == 'exempt':
            continue
        if i.get('word') == 'optional':                    # optional in this case: looked at only when he asks for it
            optional.append(i)
            continue
        rule = rule_of(i)
        r = rule(i, C) if rule else None
        if r is None:
            left.append(i)
            continue
        if i.get('asks'):                                    # what a variation asks here: a paper from before the change is not it
            r = for_change(i, r, C)
        status[i['key']] = {**r, 'at': C.today + 'T00:00:00Z'}
    return {'status': status, 'left': left, 'optional': optional, 'context': C}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('readings')
    ap.add_argument('list')
    ap.add_argument('out')
    ap.add_argument('--answers')
    ap.add_argument('--today')
    ap.add_argument('--submission')
    a = ap.parse_args(argv)
    rd = json.loads(Path(a.readings).read_text(encoding='utf-8'))
    lst = json.loads(Path(a.list).read_text(encoding='utf-8'))
    answers = json.loads(Path(a.answers).read_text(encoding='utf-8')) if a.answers else {}
    r = close(rd, lst, answers, a.today, a.submission)
    Path(a.out).write_text(json.dumps({'read': [], 'status': r['status'], 'note': 'قفل البنود من القراءة (close.py)'}, ensure_ascii=False, indent=1), encoding='utf-8')
    n = {s: sum(1 for v in r['status'].values() if v['state'] == s) for s in ('ready', 'partial', 'not_ready')}
    print(f"بنود قُفلت بالقواعد: {len(r['status'])} (جاهز {n['ready']}، ناقص جزئيًا {n['partial']}، غير موجود {n['not_ready']})؛ "
          f"بنود لا تغطيها قاعدة: {len(r['left'])}؛ بنود اختيارية: {len(r['optional'])}.")
    return 0


if __name__ == '__main__':
    sys.exit(main())
