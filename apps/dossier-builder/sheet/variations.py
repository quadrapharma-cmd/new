"""The variations path (point 21 of the missing list): a change the papers show — a drug substance's source added or renamed, the
composition changed, the manufacture moved (facts.py) — set against the authority's own variation items (rulepacks/eda.variations.
gl026.v6: the EDA Variation Self-Guided Tool, GL.CAPP.026 v6): the item that fits it, its class, the conditions it must meet and what it
asks. A change approved finally is in the state already; one approved preliminarily waits on what its item asks; one the papers show
without an approval is still to be filed. The items he writes in the product sheet himself (sheet.variations: «H-42 H-45») are added.

When the sheet's request is a variation, the list is the variation's own (list_of): the administrative items of Module 1, each section
the change rewrites — made from the state after the change, by the program's own rules — and each thing the authority's item asks, in
the item of the list that holds it, with the date from which a paper counts for it. A group of changes is classed by its highest class
(GL.CAPP.026 v6), and that class is the eCTD submission type (var-pac-n … var-pac-ii, EG eCTD technical guidance, Annex 6).

    python3 sheet/variations.py READINGS.json SHEET.json [--answers ANSWERS.json] [--today YYYY-MM-DD]"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import facts as F  # noqa: E402
import requirements as RQ  # noqa: E402
from dossier_engine import packs  # noqa: E402
from dossier_engine.variations import Variations  # noqa: E402

VAR = Variations()
EG = packs.load('eda.ctd.nta065.v5')                      # the items a variation's asks are placed in, named as the authority names them
CLASS_AR = {'PAC-N': 'PAC-N: إخطار بتغيير أثره ضئيل', 'PAC-A': 'PAC-A: تغيير سنوي يُجمع خلال اثني عشر شهرًا من تطبيقه',
            'PAC-B': 'PAC-B: تغيير أثره بسيط', 'PAC-II': 'PAC-II: تغيير أثره كبير'}               # GL.CAPP.026 v6 §2.5.5
FAMILY_AR = {'biological': 'المنتجات الحيوية', 'innovative': 'المنتجات المبتكرة'}               # EG eCTD TG Annex 6 families
ADMIN = ('M1-02', 'M1-03', 'M1-04', 'M1-43', 'M1-44')    # every variation: the attorney, the fees, the licence it changes, cover, tracking
# a change of the papers → the authority's items for it (parts filed together; the choices within a part), and the sections it
# rewrites (for a drug substance's change, that substance's own items from that maker only)
KINDS = {
    'source_renamed': {'parts': [('', ('H-01',))], 'touch': ('S-04', 'M1-38'), 'api': True},
    'source_added': {'parts': [('', ('H-05',))], 'touch': ('S-', 'M1-13', 'M1-35', 'M1-38', 'M1-39', 'M1-40'), 'api': True},
    'composition_change': {'parts': [('', ('H-61', 'H-64', 'H-62'))], 'touch': ('M1-31', 'M1-09', 'M1-11', 'P-01', 'P-02', 'P-04')},
    'site_transfer': {'parts': [('making', ('H-42',)), ('primary', ('H-43',)), ('secondary', ('H-44',)), ('release', ('H-45',))],
                      'touch': ('M1-09', 'M1-11', 'M1-12', 'M1-18', 'M1-20', 'M1-24', 'M1-25', 'M1-37', 'P-03', 'P-05', 'P-07', 'R-02', 'A-01')},
}
ITEM_AR = {'H-61': 'تعديل كمي بسيط في السواغات (PAC-B)', 'H-64': 'إحلال سواغ محل آخر مماثل له في الوظيفة والكمية (PAC-B)',
           'H-62': 'تغيير في السواغات قد يؤثر في الأمان أو الجودة أو الفاعلية (PAC-II)'}
MOVES = {'all': 'ينتقل التصنيع كله: التصنيع والتعبئة الأولية والثانوية والإفراج عن التشغيلات',
         'making': 'ينتقل التصنيع وحده، وتبقى التعبئة والإفراج حيث هما'}
# what an item of the authority asks → the items of the list that hold it, first that fits (every text of the tool has one; «amendment
# of the relevant sections» is held by the sections the change touches)
PLACE = (
    (r'leaflet|mock ?-?up|smpc|\bpil\b|labell?ing|artwork', ('M1-09', 'M1-11')), (r'cadc', ('M1-34',)), (r'stability', ('P-16',)),
    (r'dissolution|bioequivalence', ('P-02',)), (r'process validation', ('P-07',)), (r'batch analys', ('P-11',)), (r'\bgmp\b', ('M1-37',)),
    (r'^pricing', ('M1-05',)), (r'amendment of the relevant section|^na$', ()))


def named(req):
    """An item of the authority's list as he reads it: its CTD number and its Arabic title."""
    r = EG.by_id.get(req) if isinstance(EG.by_id, dict) else None
    if not r:
        return req
    ctd = r.get('ctd') or {}
    return f"{next(iter(ctd.values())) if isinstance(ctd, dict) and ctd else ctd} {(r.get('title') or {}).get('ar') or (r.get('title') or {}).get('en') or ''}".strip()


def clean(text):
    """A text of the tool as it reads: without the invisible direction marks it carries, one space between words."""
    return re.sub(r'\s+', ' ', str(text or '').replace('\u200e', '').replace('\u200f', '')).strip()


def place_of(text):
    """The list's items that hold one thing the authority's item asks; None when no rule knows it."""
    return next((reqs for rx, reqs in PLACE if re.search(rx, (text or '').strip(), re.I)), None)


def ids_of(sheet):
    """The authority's items he wrote in the sheet: «H-42 H-45», «h42», or a list."""
    v = (sheet or {}).get('variations') or []
    text = ' '.join(v) if isinstance(v, list) else str(v)
    return list(dict.fromkeys(f"H-{int(n):02d}" for n in re.findall(r'\bH\s*-?\s*(\d{1,3})\b', text, re.I)))


def top_class(ids):
    return max((VAR.by_id[i]['pac'] for i in ids), key=VAR.order.index) if ids else None


def item_view(i, part=''):
    v = VAR.by_id[i]
    asks = [{'text': clean(r), 'place': list(place_of(r) or ()), 'known': place_of(r) is not None} for r in v['requirements']]
    return {'id': i, 'part': part, 'request': clean(v['request']), 'pac': v['pac'], 'class_ar': CLASS_AR[v['pac']],
            'conditions': [clean(c) for c in v['conditions']],
            'asks': asks, 'source': f"{v['source']['doc']}، السطر {v['source']['row']}"}


def subject(p):
    """What a change is about: the substance and its makers, or the manufacturer, as the change's paper says them."""
    x = (p.get('change') or {}).get('facts') or {}
    return {k: x[k] for k in ('substance', 'maker', 'old_maker', 'manufacturer', 'old_manufacturer', 'total') if x.get(k)}


def chosen(p, answers):
    """The authority's items for one change, how they were chosen, and what to ask him: ([(part, id)], notes, questions)."""
    K, out, notes, qs = KINDS[p['kind']], [], [], []
    parts = K['parts']
    if p['kind'] == 'site_transfer':
        q = f"var:{p['id']}:moves"
        word = answers.get(q)
        if word not in MOVES:
            qs.append({'id': q, 'ar': f"{p['what']}: ما الذي ينتقل إلى المصنِّع الجديد؟", 'choices': MOVES})
            notes.append('افتُرض أن التصنيع ينتقل كله (التصنيع والتعبئة الأولية والثانوية والإفراج) حتى تجيب.')
        elif word == 'making':
            parts = parts[:1]
    for part, ids in parts:
        if len(ids) == 1:
            out.append((part, ids[0]))
            continue
        q = f"var:{p['id']}:item"
        word = answers.get(q)
        if word in ids:
            out.append((part, word))
            continue
        top = max(ids, key=lambda i: VAR.order.index(VAR.by_id[i]['pac']))
        qs.append({'id': q, 'ar': f"{p['what']}: أيّ بنود أداة الهيئة للتغييرات يصفه؟", 'choices': {i: f"{i}: {ITEM_AR.get(i, VAR.by_id[i]['request'])}" for i in ids}})
        notes.append(f"حتى تختار: يُعدّ بالبند الأشمل {top} ({VAR.by_id[top]['pac']})، فلا يفوت شيء مما قد تطلبه الهيئة.")
        out.append((part, top))
    conds = list(dict.fromkeys(clean(c) for _, i in out for c in VAR.by_id[i]['conditions']))    # each once, though items repeat them
    if conds:
        q = f"var:{p['id']}:conditions"
        word = answers.get(q)
        if word == 'no':
            notes.append('قلتَ إن بعض شروط هذا التصنيف لا يتحقق، فلا يصح به: يُختار له بند آخر من أداة الهيئة، أو يُسأل عنه الهيئة.')
        elif word != 'yes':
            qs.append({'id': q, 'ar': f"{p['what']}: هل تتحقق شروط تصنيفه كلها؟ " + ' '.join(f'({n}) {c}' for n, c in enumerate(conds, 1)),
                       'choices': {'yes': 'تتحقق كلها', 'no': 'لا يتحقق بعضها'}})
    return out, notes, qs


def proposal(S, answers=None, sheet=None):
    """{'changes', 'class', 'class_ar', 'submission_type', 'mode', 'questions', 'notes'}: each change the papers show that is not final
    (and that he did not drop) with the authority's items for it, and the items he wrote in the sheet that no such change holds."""
    answers = answers or {}
    changes, questions, notes = [], [], []
    for p in S['pending']:
        if p['kind'] not in KINDS:
            notes.append(f"{p['what']}: لا يعرف البرنامج بند أداة الهيئة لهذا التغيير؛ اكتب رقم البند في ورقة المستحضر.")
            continue
        pairs, ns, qs = chosen(p, answers)
        questions += qs
        ids = [i for _, i in pairs]
        changes.append({'id': p['id'], 'kind': p['kind'], 'what': p['what'], 'stage': p['stage'], 'since': p.get('since'),
                        'deadline': p.get('deadline'), 'overdue': bool(p.get('overdue')), 'subject': subject(p), 'from': p.get('from'),
                        'items': [item_view(i, part) for part, i in pairs], 'class': top_class(ids), 'notes': ns})
    mine = ids_of(sheet)
    held = {x['id'] for c in changes for x in c['items']}
    own = [i for i in mine if i in VAR.by_id and i not in held]
    if own:
        changes.append({'id': 'sheet', 'kind': None, 'what': 'بنود كتبتها في ورقة المستحضر', 'stage': 'sheet', 'since': None, 'deadline': None,
                        'overdue': False, 'subject': {}, 'from': None, 'items': [item_view(i) for i in own], 'class': top_class(own), 'notes': []})
    unknown = [i for i in mine if i not in VAR.by_id]
    if unknown:
        notes.append('في ورقة المستحضر بنود ليست في أداة الهيئة للتغييرات: ' + '، '.join(unknown) + '.')
    ids = [x['id'] for c in changes for x in c['items']]
    cls = top_class(ids)
    pc, dk = (sheet or {}).get('product_class'), (sheet or {}).get('dossier_kind')
    fam, domain = VAR.family(pc, dk), VAR.domain_of(ids)
    if fam != 'pharmaceutical' and ids:
        notes.append(f"نوع التقديم في eCTD من عائلة {FAMILY_AR.get(fam, fam)} وفق الدليل الفني للتقديم الإلكتروني (Annex 6)؛ "
                     "أمّا درجة التغيير (PAC) فمن دليل التغييرات GL.CAPP.026 الطبعة السادسة.")
    return {'changes': changes, 'class': cls, 'class_ar': CLASS_AR.get(cls), 'mode': ('single' if len(ids) == 1 else 'grouping') if ids else None,
            'family': fam, 'domain': domain if ids else None,
            'submission_type': VAR.submission_type(cls, pc, dk, domain) if cls else None, 'rule': VAR.meta['grouping_rule']['en'],
            'questions': questions, 'notes': notes}


def to_file(V):
    """The changes of the papers that a variation request files: the ids whose approval its list takes as given (facts.py's
    answer «filed», said as such wherever it shows)."""
    return [c['id'] for c in V['changes'] if c['stage'] in ('preliminary', 'inferred')]


def touches(req, touch):
    return any(req == t or (t.endswith('-') and req.startswith(t)) for t in touch)


def list_of(after, V):
    """The variation's list, made from the sheet as it is after the change (after): {'items', 'meta', 'authority', 'notes', 'case'}."""
    slots, meta, authority, notes = RQ.slots_of({**after, 'submission': 'variation'})
    want = {}                                                       # slot → {'why': [...], 'asks': [...], 'since': [...]}

    def add(x, why, ask=None, since=None):
        w = want.setdefault(x['slot_id'], {'why': [], 'asks': [], 'since': []})
        if why not in w['why']:
            w['why'].append(why)
        if ask and ask not in w['asks']:
            w['asks'].append(ask)
        if since:
            w['since'].append(since)

    prelim = any(c['stage'] == 'preliminary' for c in V['changes'])
    for x in slots:
        if x['req_id'] in ADMIN or (prelim and x['req_id'] == 'M1-07'):
            add(x, 'من البنود الإدارية لكل طلب تغيير' + ('، وموافقة التغيير المبدئية' if x['req_id'] == 'M1-07' else ''))
    for c in V['changes']:
        K, sub = KINDS.get(c['kind']) or {'touch': ()}, c['subject']
        for x in slots:
            it = x.get('item') or {}
            if not touches(x['req_id'], K['touch']):
                continue
            if K.get('api') and not (F.same_substance(it.get('name'), sub.get('substance')) and F.same_maker(it.get('manufacturer'), sub.get('maker'))):
                continue
            add(x, f"يُكتب كما يصير بعد التغيير: {c['what']}", since=c.get('since'))
        for v in c['items']:
            for a in v['asks']:
                for x in slots:
                    if x['req_id'] in a['place']:
                        add(x, f"يطلبه البند {v['id']} من أداة الهيئة", f"{v['id']}: {a['text']}", c.get('since'))
    items = []
    for x in slots:                                                  # in the authority's own order
        w = want.get(x['slot_id'])
        if not w:
            continue
        i = RQ.item_of(x, authority, required=True)
        i['note'] = '؛ '.join(w['why']) + '.' + (f" {i['note']}" if i.get('note') else '')
        if w['asks']:
            i['asks'] = w['asks']
        if w['since']:                                              # a paper counts for it from the latest change it holds
            i['since'] = max(w['since'])
        items.append(i)
    if not V['changes']:
        notes.append('لم يُعرف التغيير المطلوب: لا تغيير بلا موافقة نهائية في الأوراق، ولا بنود من أداة الهيئة في ورقة المستحضر؛ '
                     'اكتب أرقام البنود في الورقة (مثل H-42).')
    unknown = [f"{v['id']}: {a['text']}" for c in V['changes'] for v in c['items'] for a in v['asks'] if not a['known']]
    if unknown:
        notes.append('ما تطلبه بنود التغيير ولا يعرف البرنامج مكانه في الملف، فيُقدَّم مع الطلب: ' + '؛ '.join(unknown) + '.')
    case = {k: V[k] for k in ('class', 'class_ar', 'submission_type', 'mode')}
    case['changes'] = [{'id': c['id'], 'kind': c['kind'], 'what': c['what'], 'stage': c['stage'], 'since': c.get('since'),
                        'items': [v['id'] for v in c['items']]} for c in V['changes']]
    return {'items': items, 'meta': meta, 'authority': authority, 'notes': notes, 'case': case}


def report(V):
    """The variations path in formal Arabic (a section of the path's report)."""
    if not V['changes']:
        return ''
    L = []
    for c in V['changes']:
        head = c['what'] + (f" ({F.where(c['from'])})" if c.get('from') else '')
        state = {'preliminary': f"موافقته مبدئية منذ {F.when(c['since'])}" if c.get('since') else 'موافقته مبدئية',
                 'inferred': 'لم تُقرأ له موافقة: يُقدَّم طلب تغيير', 'sheet': 'من ورقة المستحضر'}.get(c['stage'], c['stage'])
        if c.get('deadline'):
            state += f"؛ مهلة الموافقة النهائية حتى {F.when(c['deadline'])}" + ('، وقد انقضت' if c['overdue'] else '')
        L.append(f"- {head}: {state}. الفئة: {CLASS_AR.get(c['class'], c['class'])}.")
        for v in c['items']:
            L.append(f"  • البند {v['id']} ({v['pac']}): {v['request']} — {v['source']}")
            L += [f"      شرط: {t}" for t in v['conditions']]
            L += [f"      يطلب: {a['text']}" + (f" ← في {'، '.join(named(r) for r in a['place'])}" if a['place'] else ' ← في الأقسام التي يغيّرها التغيير')
                  for a in v['asks']]
        L += [f"  • {n}" for n in c['notes']]
    L.append(f"- فئة الطلب كله: {V['class_ar']} (تُصنَّف مجموعة التغييرات بأعلى فئاتها)؛ نوع التقديم في eCTD: {V['submission_type']}.")
    L += ['- ' + n for n in V['notes']]
    return '\n'.join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('readings')
    ap.add_argument('sheet')
    ap.add_argument('--answers')
    ap.add_argument('--today')
    a = ap.parse_args(argv)
    rd = json.loads(Path(a.readings).read_text(encoding='utf-8'))
    sheet = RQ.unwrap(json.loads(Path(a.sheet).read_text(encoding='utf-8')))
    answers = json.loads(Path(a.answers).read_text(encoding='utf-8')) if a.answers else {}
    V = proposal(F.state(rd, answers, a.today), answers, sheet)
    print(report(V) or 'لا تغيير بلا موافقة نهائية في الأوراق، ولا بنود من أداة الهيئة في ورقة المستحضر.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
