"""The product's state as the papers Claude read say it (his words of 2/12: «الهدف مش الملف الهدف اننا نحط كود صح ... زود النتايج
اللي تقفل بيها نقاط و تعمل منها مستندات»): the final registration licence first, then every approval after it in the order of its
date. A final approval changes the state; a preliminary one stays pending — with its conditions, its deadline and what the later papers
show of it — until its final approval is read or he says it was obtained. A later paper of the authority that names a manufacturer other
than the approved one is a transfer to ask about. Every fact keeps where it was read (file, pages, document, date); what the papers
leave open is a question with its choices, and his answer (ANSWERS.json) decides it.

    python3 sheet/facts.py state READINGS.json [--answers ANSWERS.json] [--today YYYY-MM-DD]
    python3 sheet/facts.py fill READINGS.json SHEET.json OUT.json [--answers ANSWERS.json]   # blanks filled, differences said

The facts a document carries (readings.py keeps the documents): a licence {name, dosage_form, reg_no, valid_to, licence: local | toll |
imported, marketing, holder, manufacturer, composition: [{name, qty, unit, function}], total, sources: [{substance, maker, country}],
shelf_life_months, pack, price}; a variation {kind, …}: source_added {substance, maker, country}, source_renamed {substance, old_maker,
maker, country}, composition_change {composition, total, renames: [{from, to}]}, site_transfer {manufacturer, old_manufacturer}, with
its conditions {final_within_months, final_counts_from: first_batch, lapses_unless_produced_within_months}; a price approval {price, currency, valid_to}; a fee receipt
{no, for: a variation's kind, to}; a product CoA {batch, mfg, exp, composition: new | old, signed}; any paper of the authority may say
{manufacturer}; product information, a leaflet or an artwork say what they print {says: {manufacturer, total, shelf_life_months,
price}}. A document of a combined file whose pages are not yet known says its place as {part}. ANSWERS.json: {question id: final | pending |
dropped} for an approval, {cep id: yes | no} for a maker's CEP."""
import argparse
import datetime
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'engine'))
sys.path.insert(0, str(HERE))

from dossier_engine import materials  # noqa: E402

import readings as RD  # noqa: E402

CHOICES = {'final': 'صدرت الموافقة النهائية', 'pending': 'لم تصدر بعد', 'dropped': 'عدلت الشركة عنه'}
KIND_AR = {'source_added': 'إضافة مصدر للمادة الفعالة', 'source_renamed': 'تغيير اسم مصدر المادة الفعالة',
           'composition_change': 'تغيير بيان التركيب', 'site_transfer': 'نقل التصنيع'}
LICENCE_AR = {'local': 'تصنيع محلي', 'toll': 'تصنيع لدى الغير (Toll)', 'imported': 'مستورد'}
GENERIC = {'pharma', 'pharm', 'pharmaceutical', 'pharmaceuticals', 'co', 'company', 'corp', 'corporation', 'ltd', 'limited', 'pvt',
           'private', 'inc', 'llc', 'plc', 'gmbh', 'sae', 'industry', 'industries', 'industrial', 'international', 'for', 'and', 'the',
           'group', 'laboratories', 'labs', 'specialities', 'specialties', 'products', 'egypt', 'india', 'china'}


def maker_words(name):
    return [w for w in re.findall(r'[a-z0-9ء-ي]+', (name or '').lower()) if len(w) > 2 and w not in GENERIC]


def tail(name):
    """What follows a maker's first distinctive word, its words run together (a word written in two parts is one word)."""
    ws = [w for w in re.findall(r'[a-z0-9ء-ي]+', (name or '').lower()) if w not in GENERIC]
    first = maker_words(name)[:1]
    return ''.join(ws[ws.index(first[0]) + 1:]) if first and first[0] in ws else ''


def same_maker(a, b):
    """One company under two spellings (Kappa Labs Pvt. Ltd. / KAPPA LABS PVT. LTD; DELTA PHARMA / Delta Pharma for Pharmaceutical
    Industries): the same first distinctive word and nothing after it that differs (two more words in common will do), or two
    distinctive words in common in another order. Northfield Ensign and Southfield Ensign are two; so are Rivertown Alba and Rivertown
    Albion Chemical (a city's name first, two companies), while Rivertown Al Ba Chemical is Rivertown Alba Chemical."""
    x, y = maker_words(a), maker_words(b)
    if not x or not y:
        return False
    if x[0] != y[0]:
        return len(set(x) & set(y)) >= 2
    s, t = tail(a), tail(b)
    return not s or not t or s.startswith(t) or t.startswith(s) or len(set(x[1:]) & set(y[1:])) >= 2


def same_substance(a, b):
    """One substance whatever its hydrate or grade (citric acid monohydrate / anhydrous; light magnesium oxide / magnesium oxide)."""
    return bool(materials.words(a)) and materials.words(a) == materials.words(b)


def table_rows(v):
    """A reading's table (a composition's components) as its rows; a value written as text (a reference's composition as the paper
    words it) has none."""
    return [r for r in v if isinstance(r, dict)] if isinstance(v, list) else []


def when(d):
    """«2023-06-01» → «1/6/2023»; «2023-06» → «6/2023»."""
    p = str(d or '').split('-')
    return '/'.join(str(int(x)) for x in reversed(p)) if d else 'تاريخ غير مقروء'


def add_months(d, n):
    p = [int(x) for x in str(d).split('-')]
    y, m = p[0], (p[1] if len(p) > 1 else 1) + int(n)
    y, m = y + (m - 1) // 12, (m - 1) % 12 + 1
    return f'{y:04d}-{m:02d}' + (f'-{p[2]:02d}' if len(p) > 2 else '')


def before(a, b):
    """a is earlier than b, comparing only what both say (a month against a day compares the months)."""
    n = min(len(str(a)), len(str(b)))
    return str(a)[:n] < str(b)[:n]


def ref(f, d):
    return {'file': f.get('name'), 'pages': d.get('pages'), 'part': d.get('part'), 'title': d.get('title'), 'date': d.get('date'),
            'ref': d.get('ref')}


def where(r):
    """Where a fact was read, in words: «الملف 2، ص1 (إخطار تسجيل نهائي، 15/12/2021)»."""
    if not r:
        return ''
    if r.get('his_word'):
        return 'بقولك'
    if r.get('filed'):
        return 'كما يطلبه طلب التغيير المقدَّم'
    bits = [b for b in (r.get('title'), when(r['date']) if r.get('date') else '') if b]
    at = f"ص{r['pages']}" if r.get('pages') else (f"الوثيقة {r['part']}" if r.get('part') else 'صفحاته لم تُحدَّد')
    return f"«{r.get('file')}»، {at}" + (f" ({'، '.join(bits)})" if bits else '')


def qid(v):
    x = v.get('facts') or {}
    k = x.get('kind')
    if k in ('source_added', 'source_renamed'):
        return f"{k}:{' '.join(materials.words(x.get('substance')))}|{' '.join(maker_words(x.get('maker'))[:2])}"
    if k == 'site_transfer':
        return f"site_transfer:{' '.join(maker_words(x.get('manufacturer'))[:2])}"
    return f"{k}:{v.get('date')}"


def cep_id(substance, maker):
    return f"cep:{' '.join(materials.words(substance))}|{' '.join(maker_words(maker)[:2])}"


def what_of(x):
    k = x.get('kind')
    if k == 'source_added':
        return f"{KIND_AR[k]}: «{x.get('maker') or 'مصدر لم يُقرأ اسمه'}» لمادة «{x.get('substance') or 'لم تُقرأ'}»"
    if k == 'source_renamed':
        return f"{KIND_AR[k]} «{x.get('substance')}»: «{x.get('old_maker')}» ← «{x.get('maker')}»"
    if k == 'composition_change':
        return KIND_AR[k] + (f" (الوزن الكلي {x['total']})" if x.get('total') else '')
    if k == 'site_transfer':
        return f"{KIND_AR[k]} إلى «{x.get('manufacturer')}»"
    return k or 'تغيير'


def empty():
    return {'product': {}, 'manufacturer': None, 'substances': [], 'composition': None, 'price': None, 'licence_ref': None,
            'applied': [], 'pending': [], 'questions': [], 'notes': []}


def substance(S, name, from_=None):
    s = next((s for s in S['substances'] if same_substance(s['name'], name)), None)
    if s is None:
        s = {'name': name, 'strength': None, 'makers': [], 'from': from_}
        S['substances'].append(s)
    return s


def add_maker(S, name, maker, country, r, state='approved'):
    s = substance(S, name, r)
    m = next((m for m in s['makers'] if same_maker(m['name'], maker)), None)
    if m is None:
        s['makers'].append({'name': maker, 'country': country, 'state': state, 'from': r})
    elif state == 'approved':
        m.update(state='approved', **({'country': country} if country else {}))


def strengths(S):
    for c in (S['composition'] or {}).get('components') or []:
        s = next((s for s in S['substances'] if same_substance(s['name'], c.get('name'))), None)
        if s is not None:
            s['strength'] = ' '.join(str(x) for x in (c.get('qty'), c.get('unit')) if x not in (None, ''))


def apply(S, v, r):
    """A final approval changes the state."""
    x = v.get('facts') or {}
    k = x.get('kind')
    if k == 'source_added':
        add_maker(S, x.get('substance'), x.get('maker'), x.get('country'), r)
    elif k == 'source_renamed':
        s = next((s for s in S['substances'] if same_substance(s['name'], x.get('substance'))), None)
        m = next((m for m in (s or {}).get('makers') or [] if same_maker(m['name'], x.get('old_maker'))), None)
        if m is None:
            S['notes'].append(f"{what_of(x)} ({where(r)}): لم يُقرأ المصدر القديم بين مصادر المادة المعتمدة؛ أُضيف الاسم الجديد مصدرًا.")
            add_maker(S, x.get('substance'), x.get('maker'), x.get('country'), r)
        else:
            m.update(name=x.get('maker'), was=m['name'], state='approved', from_rename=r, **({'country': x['country']} if x.get('country') else {}))
    elif k == 'composition_change':
        S['composition'] = {'components': table_rows(x.get('composition')), 'total': x.get('total'), 'from': r}
        for rn in x.get('renames') or []:
            s = next((s for s in S['substances'] if same_substance(s['name'], rn.get('from'))), None)
            if s is not None:
                s.update(name=rn.get('to'), was=s['name'])
        strengths(S)
    elif k == 'site_transfer':
        S['manufacturer'] = {'name': x.get('manufacturer'), 'from': r, 'was': (S['manufacturer'] or {}).get('name')}
    S['applied'].append({'what': what_of(x), 'from': r})


def from_licence(S, f, d):
    r = ref(f, d)
    x = d.get('facts') or {}
    S['licence_ref'] = r
    for k in ('name', 'dosage_form', 'reg_no', 'valid_to', 'licence', 'marketing', 'holder', 'shelf_life_months', 'pack'):
        if x.get(k) not in (None, ''):
            S['product'][k] = {'value': x[k], 'from': r}
    if x.get('manufacturer'):
        S['manufacturer'] = {'name': x['manufacturer'], 'from': r}
    comps = table_rows(x.get('composition'))
    if comps:
        S['composition'] = {'components': comps, 'total': x.get('total'), 'from': r}
    for c in comps:
        if (c.get('function') or 'active').lower().startswith('activ'):
            substance(S, c.get('name'), r)
    for src in x.get('sources') or []:
        add_maker(S, src.get('substance'), src.get('maker'), src.get('country'), r)
    strengths(S)
    if x.get('price') not in (None, ''):
        S['price'] = {'value': x['price'], 'currency': x.get('currency'), 'valid_to': None, 'from': r}


def evidence_for(docs, v, x):
    """What the papers after a pending approval show of it, said, never applied."""
    out = []
    for f, d in docs:
        if d is v or (v.get('date') and d.get('date') and not before(v['date'], d['date'])):
            continue                                       # only what came after it (a paper without a legible date is kept)
        y = d.get('facts') or {}
        if x.get('kind') == 'composition_change' and (y.get('composition') == 'new' or (x.get('total') and y.get('total') == x['total'])):
            out.append({'what': f"«{d.get('title') or d.get('type')}» على التركيب الجديد", 'from': ref(f, d)})
        if x.get('kind') == 'site_transfer':
            if y.get('manufacturer') and same_maker(y['manufacturer'], x.get('manufacturer')) and d.get('issuer') == 'authority':
                out.append({'what': f"«{d.get('title') or d.get('type')}» يذكر المصنِّع «{y['manufacturer']}»", 'from': ref(f, d)})
            if d.get('type') == 'fee_receipt' and y.get('for') == 'site_transfer' and same_maker(y.get('to'), x.get('manufacturer')):
                out.append({'what': f"إيصال رسوم نقل التصنيع رقم {y.get('no')}", 'from': ref(f, d)})
    return out


def lapse_of(docs, v, x, today):
    """A preliminary approval that is void unless the product is made within some months: the batch that was, or the date it lapsed."""
    n = (v.get('facts') or {}).get('lapses_unless_produced_within_months')
    if not n or not v.get('date'):
        return None
    by = add_months(v['date'], n)
    made = [(f, d) for f, d in docs if d.get('type') == 'product_coa' and (d.get('facts') or {}).get('mfg')
            and ((d['facts'].get('composition') == 'new') or (x.get('total') and d['facts'].get('total') == x['total']))]
    made = [(f, d) for f, d in made if not before(by, d['facts']['mfg']) and not before(d['facts']['mfg'], v['date'][:7])]
    if made:
        f, d = made[0]
        return {'by': by, 'ok': True, 'mfg': d['facts']['mfg'],
                'ar': f"لم تسقط بشرط الإنتاج: أُنتجت التشغيلة {d['facts'].get('batch')} في {when(d['facts']['mfg'])} "
                                              f"قبل {when(by)} ({where(ref(f, d))})."}
    late = before(by, today)
    return {'by': by, 'ok': not late, 'ar': (f"تسقط إن لم تُنتج تشغيلة بالتركيب الجديد حتى {when(by)}، ولم تُقرأ شهادة تشغيلة كهذه؛ "
                                             'أكّد هل أُنتجت.') if late else f"يلزم إنتاج تشغيلة بها حتى {when(by)}."}


def state(readings, answers=None, today=None):
    """{'product', 'manufacturer', 'substances': [{name, strength, makers: [{name, country, state, from}]}], 'composition', 'price',
    'applied', 'pending', 'questions', 'notes'} — the state the papers make, every value with where it was read."""
    answers = answers or {}
    today = today or datetime.date.today().isoformat()
    docs = list(RD.docs(readings))
    S = empty()
    lic = sorted(((f, d) for f, d in docs if d.get('type') == 'registration_licence' and d.get('stage') == 'final'),
                 key=lambda fd: str(fd[1].get('date') or ''))
    if not lic:
        S['notes'].append('لم يُقرأ إخطار تسجيل نهائي بين الأوراق؛ بُنيت الحال على الموافقات وحدها، ويلزم الإخطار لتثبيتها.')
    else:
        from_licence(S, *lic[-1])
    since = (lic[-1][1].get('date') or '') if lic else ''
    variations = sorted(((f, d) for f, d in docs if d.get('type') == 'variation'), key=lambda fd: str(fd[1].get('date') or ''))
    for f, v in variations:
        x, r, q = v.get('facts') or {}, ref(f, v), qid(v)
        if since and v.get('date') and not before(since, v['date']):
            S['notes'].append(f"{what_of(x)} ({where(r)}) سابقة لإخطار التسجيل، فهي فيه.")
            continue
        word = answers.get(q)
        if word == 'dropped':
            S['notes'].append(f"{what_of(x)} ({where(r)}): عدلت الشركة عنه، بقولك.")
            continue
        if v.get('stage') == 'final' or word in ('final', 'filed'):          # filed: the variation request takes it as given
            apply(S, v, r if v.get('stage') == 'final' else {**r, 'filed': True} if word == 'filed' else {**r, 'his_word': True})
            continue
        p = {'id': q, 'kind': x.get('kind'), 'what': what_of(x), 'from': r, 'since': v.get('date'), 'stage': 'preliminary',
             'change': v, 'evidence': evidence_for(docs, v, x), 'lapse': lapse_of(docs, v, x, today), 'deadline': None, 'overdue': False}
        if x.get('final_within_months') and v.get('date'):      # from the approval, or from the first batch made with it
            start = (p['lapse'] or {}).get('mfg') if x.get('final_counts_from') == 'first_batch' else None
            p['deadline'] = add_months(start or v['date'], x['final_within_months'])
            p['overdue'] = before(p['deadline'], today)
        if x.get('kind') == 'source_added':
            add_maker(S, x.get('substance'), x.get('maker'), x.get('country'), r, state='pending')
        S['pending'].append(p)
    for f, d in docs:                                    # a maker's site as a paper names it ({sites: [{maker, site}]})
        for x in (d.get('facts') or {}).get('sites') or []:
            for s in S['substances']:
                for m in s['makers']:
                    if same_maker(m['name'], x.get('maker')) and x.get('site'):
                        m.update(site=x['site'], site_from=ref(f, d))
    for f, d in docs:                                    # a CEP or a DMF of a maker read: how its substance is filed
        y = d.get('facts') or {}
        if d.get('type') in ('cep', 'dmf'):
            s = next((s for s in S['substances'] if same_substance(s['name'], y.get('substance'))), None)
            m = next((m for m in (s or {}).get('makers') or [] if same_maker(m['name'], y.get('maker'))), None)
            if m is not None:
                m.update(option=d['type'].upper(), option_from=ref(f, d))
    for s in S['substances']:                            # his word that a maker holds a CEP (path.py asks it of a typical substance)
        for m in s['makers']:
            if 'option' not in m and answers.get(cep_id(s['name'], m['name'])) == 'yes':
                m.update(option='CEP', option_from={'his_word': True})
    prices = sorted(((f, d) for f, d in docs if d.get('type') == 'price_approval'), key=lambda fd: str(fd[1].get('date') or ''))
    if prices:
        f, d = prices[-1]
        y = d.get('facts') or {}
        S['price'] = {'value': y.get('price'), 'currency': y.get('currency'), 'valid_to': y.get('valid_to'), 'from': ref(f, d),
                      'expired': bool(y.get('valid_to')) and before(str(y['valid_to']), today)}
    known = (S['manufacturer'] or {}).get('name')                 # a later paper of the authority naming another manufacturer
    for f, d in sorted(docs, key=lambda fd: str(fd[1].get('date') or '')):
        m = (d.get('facts') or {}).get('manufacturer')
        if (d.get('issuer') != 'authority' or not m or not known or same_maker(m, known) or d.get('type') == 'registration_licence'
                or (since and d.get('date') and not before(since, d['date']))):
            continue
        if any(p['kind'] == 'site_transfer' and same_maker(p['change']['facts'].get('manufacturer'), m) for p in S['pending']):
            continue
        v = {'type': 'variation', 'date': d.get('date'), 'stage': 'inferred',
             'facts': {'kind': 'site_transfer', 'manufacturer': m, 'old_manufacturer': known}}
        q = qid(v)
        if answers.get(q) in ('final', 'filed'):
            apply(S, v, {**ref(f, d), 'filed': True} if answers[q] == 'filed' else {**ref(f, d), 'his_word': True})
            known = m
            continue
        if answers.get(q) == 'dropped':
            continue
        S['pending'].append({'id': q, 'kind': 'site_transfer', 'what': what_of(v['facts']), 'from': ref(f, d), 'since': d.get('date'),
                             'stage': 'inferred', 'change': v, 'evidence': evidence_for(docs, {'date': ''}, v['facts']),
                             'lapse': None, 'deadline': None, 'overdue': False,
                             'why': f"الترخيص يذكر المصنِّع «{known}»، و«{d.get('title') or d.get('type')}» ({where(ref(f, d))}) يذكر «{m}»، "
                                    'ولم تُقرأ موافقة نقل التصنيع.'})
    for p in S['pending']:
        p['evidence'] = [e for e in p['evidence'] if e['from'] != p['from']]      # the paper that raised it is not its own evidence
        tail = ' ارفعها إن صدرت.' if p['stage'] == 'preliminary' else ' ارفعها، أو قل إن لم تصدر.'
        head = (f"صدرت الموافقة المبدئية على {p['what']} في {when(p['since'])}. هل صدرت الموافقة النهائية؟" if p['stage'] == 'preliminary'
                else f"{p['why']} هل صدرت موافقة {p['what']}؟")
        S['questions'].append({'id': p['id'], 'ar': head + tail, 'choices': CHOICES})
    return S


def with_final(readings, answers, ids, today=None):
    """The state as if these pending approvals were final — a branch of the path, never his sheet."""
    return state(readings, {**(answers or {}), **{i: 'final' for i in ids}}, today)


def value(S, k):
    if k == 'manufacturer':
        return (S['manufacturer'] or {}).get('name')
    if k == 'total':
        return (S['composition'] or {}).get('total')
    if k == 'price':
        return (S['price'] or {}).get('value')
    return (S['product'].get(k) or {}).get('value')


def number(t):
    m = re.search(r'\d+(?:\.\d+)?', str(t or ''))
    return float(m.group()) if m else None


def differences(S, doc):
    """What a paper prints otherwise than the state (product information, a leaflet, an artwork): [Arabic lines]."""
    out = []
    for k, said in ((doc.get('facts') or {}).get('says') or {}).items():
        now = value(S, k)
        if now in (None, '') or said in (None, ''):
            continue
        same = same_maker(said, now) if k == 'manufacturer' else (number(said) == number(now) if number(said) is not None else str(said) == str(now))
        if not same:
            name = {'manufacturer': 'المصنِّع', 'total': 'الوزن الكلي', 'shelf_life_months': 'مدة الصلاحية بالشهور', 'price': 'السعر'}.get(k, k)
            out.append(f'{name}: «{said}» والمعتمد «{now}»')
    return out


def rows(S, pending=False):
    """The sheet's rows of drug substances: one per substance and maker (approved, and pending ones when asked)."""
    out = []
    for s in S['substances']:
        for m in s['makers'] or [{'name': '', 'country': None, 'state': 'approved'}]:
            if m['state'] == 'approved' or pending:
                out.append({'name': s['name'], 'strength': s.get('strength') or '', 'maker': m['name'], 'maker_country': m.get('country') or '',
                            **({'option': m['option']} if m.get('option') else {})})
    return out


def first_page(r):
    try:
        return min(RD.pages_of(r.get('pages'))) if r and r.get('pages') else None
    except ValueError:
        return None


def fill(sheet, S, prefer='sheet'):
    """(the sheet, [differences]): what the papers say put in the sheet with where each was read. prefer='sheet' fills only blanks and
    keeps his word where it differs (the difference is said); prefer='papers' takes the papers' word where they speak (the path's case)."""
    sheet = RD.unwrap(sheet)
    out = {k: v for k, v in sheet.items() if k != 'id'}
    if sheet.get('id'):
        out['id'] = sheet['id']
    src = dict(out.get('from_paper') or {})
    diffs = []
    papers = {'name': S['product'].get('name'), 'dosage_form': S['product'].get('dosage_form'), 'holder': S['product'].get('holder'),
              'registration': S['product'].get('licence')}
    if S['manufacturer']:
        papers['manufacturers'] = {'value': [{'role': 'finished', 'name': S['manufacturer']['name']}], 'from': S['manufacturer']['from']}
    if S['substances']:
        papers['substances'] = {'value': rows(S), 'from': S['licence_ref'] or S['substances'][0].get('from')}
    for k, p in papers.items():
        if not p or p.get('value') in (None, '', []):
            continue
        mine = out.get(k)
        if mine not in (None, '', []) and not agree(k, mine, p['value']):
            diffs.append({'field': k, 'sheet': mine, 'papers': p['value'], 'from': p['from'], 'ar': say_diff(k, mine, p['value'], p['from'])})
            if prefer != 'papers':
                continue                                   # his word stays; the difference is said
        if mine in (None, '', []) or prefer == 'papers':
            out[k] = p['value']
        page = first_page(p['from'])
        src[k] = {'file': p['from'].get('file'), **({'page': page} if page else {})}
    # how a maker's substance is filed (a CEP or a DMF read, or his word that the maker holds a CEP) goes onto the rows he wrote too:
    # his rows are kept as he wrote them, and without this his «yes, a CEP» never reached the list (found on his papers, 2/12)
    filed = [r for r in rows(S, pending=True) if r.get('option')]
    if filed and isinstance(out.get('substances'), list):
        mine = []
        for r in out['substances']:
            o = next((x['option'] for x in filed if same_substance(r.get('name'), x['name']) and same_maker(r.get('maker'), x['maker'])), None) \
                if isinstance(r, dict) and not r.get('option') else None
            mine.append({**r, 'option': o} if o else r)
        out['substances'] = mine
    out['from_paper'] = src
    return out, diffs


def agree(k, mine, theirs):
    if k == 'manufacturers':
        a = next((m.get('name') for m in mine if m.get('role') == 'finished'), (mine[0] or {}).get('name') if mine else '')
        return same_maker(a, theirs[0]['name'])
    if k == 'substances':
        key = lambda r: (materials.words(r.get('name')), tuple(maker_words(r.get('maker'))[:1]))      # noqa: E731
        return {key(r) for r in mine} == {key(r) for r in theirs}
    if k in ('name', 'holder'):
        return same_maker(mine, theirs) if k == 'holder' else str(mine).strip().lower() == str(theirs).strip().lower()
    return str(mine).strip().lower() == str(theirs).strip().lower()


def say_diff(k, mine, theirs, r):
    name = {'name': 'الاسم التجاري', 'dosage_form': 'الشكل الصيدلي', 'holder': 'صاحب الترخيص', 'registration': 'نوع الترخيص',
            'manufacturers': 'مصنِّع المستحضر', 'substances': 'المواد الفعالة ومصنِّعوها'}[k]
    show = {'registration': lambda v: LICENCE_AR.get(v, v),
            'manufacturers': lambda v: next((m.get('name') for m in v if m.get('role') == 'finished'), v[0].get('name') if v else ''),
            'substances': lambda v: '، '.join(f"{x.get('name')} ({x.get('maker') or 'بلا مصنِّع'})" for x in v)}.get(k, str)
    return f'{name}: في الورقة «{show(mine)}»، وفي الأوراق «{show(theirs)}» ({where(r)}).'


def end(t):
    """A sentence ended once: «… Ltd.» and «… (…).» take no second stop."""
    t = t.rstrip()
    return t if t.endswith(('.', '؟', '!')) else t + '.'


def report(S):
    """The state in formal Arabic, every value with where it was read."""
    P = S['product']
    L = ['الحال كما تقولها الأوراق المقروءة']
    if P:
        L.append(f"المستحضر: {(P.get('name') or {}).get('value')}، {(P.get('dosage_form') or {}).get('value')}؛ رقم التسجيل "
                 f"{(P.get('reg_no') or {}).get('value')} ساري حتى {when((P.get('valid_to') or {}).get('value'))}؛ "
                 f"نوع الترخيص {LICENCE_AR.get((P.get('licence') or {}).get('value'), (P.get('licence') or {}).get('value'))} "
                 f"({where(S['licence_ref'])}).")
    if S['manufacturer']:
        m = S['manufacturer']
        L.append(f"مصنِّع المستحضر المعتمد: {m['name']} ({where(m['from'])})" + (f"، بدلًا من {m['was']}" if m.get('was') else '') + '.')
    for s in S['substances']:
        ms = '؛ '.join(f"{m['name']}" + (f" ({m['country']})" if m.get('country') else '') + ('' if m['state'] == 'approved' else ' — مبدئي')
                       + (f"، كان اسمه {m['was']}" if m.get('was') else '') for m in s['makers']) or 'لم يُقرأ مصنِّعها'
        L.append(end(f"{s['name']}" + (f" {s['strength']}" if s.get('strength') else '') + f": {ms}"))
    if S['composition']:
        L.append(f"التركيب المعتمد: الوزن الكلي {S['composition'].get('total') or 'غير مقروء'} ({where(S['composition']['from'])}).")
    if S['price']:
        p = S['price']
        L.append(f"السعر: {p['value']} {p.get('currency') or ''}".rstrip() + (f"، ساري حتى {when(p['valid_to'])}" if p.get('valid_to') else '')
                 + ('، منتهٍ' if p.get('expired') else '') + f" ({where(p['from'])}).")
    for a in S['applied']:
        L.append(f"طُبّق: {a['what']} ({where(a['from'])}).")
    for p in S['pending']:
        bits = [f"معلّق: {p['what']} ({where(p['from'])})"]
        if p.get('deadline'):
            bits.append(f"مهلة الموافقة النهائية حتى {when(p['deadline'])}" + ('، وقد انقضت' if p['overdue'] else ''))
        if p.get('lapse'):
            bits.append(p['lapse']['ar'].rstrip('.'))
        for e in p['evidence']:
            bits.append(f"وفي الأوراق: {e['what']} ({where(e['from'])})")
        L.append(end('؛ '.join(bits)))
    L += S['notes']
    return '\n'.join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    a1 = sub.add_parser('state')
    a1.add_argument('readings')
    a2 = sub.add_parser('fill')
    a2.add_argument('readings')
    a2.add_argument('sheet')
    a2.add_argument('out')
    for p in (a1, a2):
        p.add_argument('--answers')
        p.add_argument('--today')
    a = ap.parse_args(argv)
    rd = json.loads(Path(a.readings).read_text(encoding='utf-8'))
    answers = json.loads(Path(a.answers).read_text(encoding='utf-8')) if a.answers else {}
    S = state(rd, answers, a.today)
    if a.cmd == 'state':
        print(report(S))
        for q in S['questions']:
            print(f"سؤال [{q['id']}]: {q['ar']}")
        return 0
    sheet, diffs = fill(json.loads(Path(a.sheet).read_text(encoding='utf-8')), S)
    Path(a.out).write_text(json.dumps(sheet, ensure_ascii=False, indent=1), encoding='utf-8')
    for d in diffs:
        print('فرق:', d['ar'])
    return 0


if __name__ == '__main__':
    sys.exit(main())
