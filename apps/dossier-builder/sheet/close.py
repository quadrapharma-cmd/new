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

import facts as F  # noqa: E402
import readings as RD  # noqa: E402
import requirements as RQ  # noqa: E402

KIND_AR = {'registration_licence': 'إخطار التسجيل', 'variation': 'موافقة تغيير', 'price_approval': 'موافقة التسعير', 'fee_receipt': 'إيصال رسوم',
           'pv_approval': 'موافقة اليقظة الدوائية', 'inspection_report': 'تقرير التفتيش', 'manufacturing_licence': 'رخصة المصنع',
           'commercial_register': 'السجل التجاري', 'toll_licence': 'رخصة التصنيع لدى الغير', 'contract': 'عقد التصنيع',
           'gmp_certificate': 'شهادة GMP للمصنع', 'reference': 'المرجع العلمي', 'api_coa': 'شهادة تحليل المادة الفعالة',
           'api_gmp': 'شهادة GMP لمصنِّع المادة الفعالة', 'import_approval': 'موافقة الاستيراد', 'manufacturing_method': 'طريقة التصنيع',
           'batch_record': 'سجل تشغيلة', 'stability_data': 'بيانات الثبات', 'product_coa': 'شهادة تحليل المستحضر', 'method': 'طرق التحليل',
           'validation': 'تقرير التحقق من الطريقة', 'product_spec': 'مواصفات المستحضر', 'smpc': 'ملخص خصائص المستحضر', 'leaflet': 'النشرة',
           'artwork': 'التصميم', 'composition': 'بيان التركيب', 'stability_decision': 'قرار الثبات', 'cep': 'شهادة CEP', 'dmf': 'ملف DMF',
           'api_spec': 'مواصفة المادة الفعالة', 'api_process': 'وصف عملية تصنيع المادة الفعالة', 'packaging_spec': 'مواصفات مواد التعبئة',
           'power_of_attorney': 'توكيل ممثل الشركة', 'letter': 'خطاب من الهيئة', 'chromatograms': 'مطبوعات الحقن', 'other': 'ورقة أخرى'}
FOR_AR = {'renewal': 'إعادة التسجيل', 'new': 'التسجيل', 'site_transfer': 'نقل التصنيع', 'source_added': 'إضافة مصدر',
          'composition_change': 'تغيير التركيب', 'source_renamed': 'تغيير اسم مصدر'}


class Context:
    def __init__(self, readings, answers=None, today=None, submission=None):
        self.today = today or datetime.date.today().isoformat()
        self.docs = list(RD.docs(readings))
        self.S = F.state(readings, answers, self.today)
        self.submission = submission

    def of(self, *types, pred=None):
        return [(f, d) for f, d in self.docs if d.get('type') in types and (pred is None or pred(d.get('facts') or {}, d))]

    def maker(self):
        return (self.S['manufacturer'] or {}).get('name')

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
        s = src(*x) if isinstance(x, tuple) else src(x) if isinstance(x, dict) and not x.get('his_word') else None
        if s and s not in out:
            out.append(s)
    return {'state': state, 'why': why, 'sources': out}


def compendial(std):
    return bool(re.search(r'(?<![a-z])(bp|usp|nf|ph\.?\s?eur|ep|jp)(?![a-z])', str(std or '').lower()))      # «BP2022», «USP 42»


def match(it):
    return lambda x, d: F.same_substance(x.get('substance'), it.get('name')) and F.same_maker(x.get('maker'), it.get('manufacturer'))


def standard_of(C, name):
    """The standard a substance is made to, as a composition paper or its certificate of analysis says."""
    for f, d in C.docs:
        x = d.get('facts') or {}
        for r in (x.get('components') or []) + (x.get('old') or []) + (x.get('new') or []) + (x.get('composition') or []):
            if isinstance(r, dict) and F.same_substance(r.get('name'), name) and r.get('standard'):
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
    fds = C.of(kind, pred=lambda x, d: F.same_maker(x.get('manufacturer') or x.get('party') or '', m or ''))
    tail = f"وإن صدرت موافقة نقل التصنيع فلـ«{t['change']['facts']['manufacturer']}»" if t else ''
    if not fds:
        return missing(kind, f'المطلوب لمصنِّع المستحضر «{m}»' + (f'، {tail}' if tail else ''))
    f, d = fds[-1]
    return found('partial' if t else 'ready', f"{title(d)} ({at(d)}) لـ«{m}»" + (f'؛ {tail}' if tail else '') + '.', fds)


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
    if not fds and not C.S['pending']:
        return {'state': 'ready', 'why': 'لم تُقرأ تغييرات بعد إخطار التسجيل.', 'sources': []}
    final = [f"{F.what_of(d['facts'])} ({at(d)})" for f, d in fds if d.get('stage') == 'final']
    waiting = [f"{p['what']} ({F.when(p['since'])})" for p in C.S['pending']]
    return found('partial' if waiting else 'ready', ('نهائية: ' + '؛ '.join(final) + '. ' if final else '') +
                 ('بلا موافقة نهائية مقروءة: ' + '؛ '.join(waiting) + '.' if waiting else ''), fds)


def r_fees(i, C):
    fds = C.of('fee_receipt')
    mine = [(f, d) for f, d in fds if (d.get('facts') or {}).get('for') == C.submission]
    if mine:
        return found('ready', '؛ '.join(f"إيصال {d['facts'].get('no')} لرسوم {FOR_AR.get(C.submission, C.submission)}" for f, d in mine) + '.', mine)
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
        for rows2, total in ((x.get('components'), x.get('composition_total') or x.get('total')), (x.get('old'), x.get('old_total')), (x.get('new'), x.get('new_total'))):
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
    return found('ready' if d.get('signed') else 'partial', f"{title(d)} ({at(d)})" + ('' if d.get('signed') else '، غير موقعة') + '.', fds)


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
    return {'state': 'ready', 'why': f"المصنِّع «{m}» ({F.where(C.S['manufacturer']['from'])}).", 'sources': []}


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
    return found('partial' if len(why) > 1 else 'ready', '؛ '.join(why) + '.', meth + val)


def r_batches(i, C):
    fds = C.of('product_coa')
    more = [(f, d) for f, d in C.of('chromatograms') if (d.get('facts') or {}).get('batch')]
    if not fds:
        return missing('product_coa')
    bits = [f"{d['facts'].get('batch')} (إنتاج {F.when(d['facts'].get('mfg'))}" + ('، غير موقعة' if d.get('signed') is False else '') + ')' for f, d in fds]
    bits += [f"ومطبوعات {title(d)}" for f, d in more]
    return found('partial' if any(d.get('signed') is False for f, d in fds) else 'ready', 'شهادات تحليل التشغيلات: ' + '؛ '.join(bits) + '.', fds + more)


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
        if x.get('exp') and F.before(str(x['exp']), C.today):
            return found('partial', why + '؛ انتهت صلاحية التشغيلة، فتلزم شهادة تشغيلة حديثة.', fds)
        if recent_years and x.get('mfg') and F.before(str(x['mfg']), F.add_months(C.today[:7], -12 * recent_years)):
            return found('partial', why + '؛ أُنتجت التشغيلة قبل أكثر من سنتين، فتُطلب شهادة تشغيلة حديثة.', fds)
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
        return found('partial', why + '؛ ينقص عنوان موقع التصنيع.', refs)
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
        return found('partial', f"حدود مواصفات المصنِّع مقروءة من شهادة تحليله ({title(coa[-1][1])})؛ تنقص مواصفة مصنِّع المستحضر للمادة الخام.", coa)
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


RULES = {'M1-03': r_fees, 'M1-04': r_licence, 'M1-05': r_price, 'M1-06': r_letters, 'M1-07': r_variations, 'M1-08': paper('pv_approval'),
         'M1-09': texts(('smpc', 'leaflet')), 'M1-11': texts(('artwork',)), 'M1-12': paper('inspection_report'),
         'M1-18': lambda i, C: for_maker(C, 'manufacturing_licence'), 'M1-19': paper('commercial_register'),
         'M1-20': paper('toll_licence'), 'M1-24': lambda i, C: for_maker(C, 'contract'), 'M1-31': r_composition, 'M1-36': r_spec,
         'M1-37': lambda i, C: for_maker(C, 'gmp_certificate'), 'M1-41': paper('reference'), 'M1-42': paper('reference'),
         'M1-13': per_api('import_approval'), 'M1-35': per_api('api_coa', recent_years=2), 'M1-38': per_api('api_gmp'),
         'P-01': r_description, 'P-03': r_manufacturers, 'P-04': r_making, 'P-05': r_making, 'P-06': r_making, 'P-07': r_making,
         'R-01': r_making, 'R-02': r_making, 'P-09': r_spec, 'P-10': r_methods, 'P-11': r_batches, 'P-16': r_stability,
         'S-01': r_monograph, 'S-02': r_monograph, 'S-03': r_monograph, 'S-04': r_api_maker, 'S-05': r_api_file, 'S-08': r_api_spec,
         'S-10': per_api('api_coa', recent_years=2), 'S-15': r_api_how, 'P-08': r_excipients, 'P-15': r_pack, 'R-03': r_methods,
         'M1-02': paper('power_of_attorney'), 'R-04': paper('reference'), 'M5-11': paper('reference'), 'M5-04': r_waiver}


def close(readings, lst, answers=None, today=None, submission=None):
    """{'status': {item key: finding}, 'covered': n, 'left': [items no rule covers]} for the list's items that are not exempt."""
    lst = RD.unwrap(lst)
    C = Context(readings, answers, today, submission or (lst.get('case') or {}).get('submission'))
    status, left, optional = {}, [], []
    for i in lst.get('items') or []:
        if i.get('word') == 'exempt':
            continue
        if i.get('word') == 'optional':                    # optional in this case: looked at only when he asks for it
            optional.append(i)
            continue
        rule = RULES.get(i.get('req'))
        r = rule(i, C) if rule else None
        if r is None:
            left.append(i)
            continue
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
