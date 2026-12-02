"""The requirements path decided from what the papers say (his words of 2/12: «حط نقطة مهمة في دا تقييم الملف بعد قرايته لبيان موقفه
من مسار المتطلبات يعني ايه اللي محتاج dmf و ايه الي مش محتاج التكافؤ الحيوي مسار الطلبات هيتحدد من معرفة البيانات»). Once the papers
are read, the case is set from them (facts.py): the licence type and the manufacturer; each drug substance and what the authority asks
of it — a typical substance its full file (DMF) from each maker, or the maker's CEP; an atypical one on the authority's list the shortened
path; and equivalence — a study, its waiver, or a local proof. The decisions are the program's own rules (requirements.py → the engine),
not sentences written here. What waits on an approval not yet read, or on a fact only he knows (a maker's CEP), is a branch: the list is
made both ways and what changes between them is said item by item. Each change not yet approved finally is also set against the
authority's own variation items (variations.py): its class, its conditions and what it asks.

    python3 sheet/path.py READINGS.json SHEET.json [--answers ANSWERS.json] [--today YYYY-MM-DD] [--json OUT.json]"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import facts as F  # noqa: E402
import requirements as RQ  # noqa: E402
import variations as VA  # noqa: E402
from dossier_engine import materials  # noqa: E402
from dossier_engine.profile import ProfileError  # noqa: E402
from dossier_engine.resolver import resolve  # noqa: E402

WORD_AR = {'make': 'يكتبه Claude', 'provide': 'يُوفَّر', 'exempt': 'غير مطلوب', 'optional': 'اختياري'}
ACTIVITY_AR = {'new': 'تسجيل جديد', 'renewal': 'إعادة تسجيل (تجديد)', 'sample': 'ملف عينة أو استيفاء ملاحظات',
               'variation': 'طلب تغيير على مستحضر مسجّل (Variation)'}
OPTION_AR = {'CEP': 'شهادة CEP', 'DMF': 'ملف DMF', 'PQ': 'اعتماد WHO PQ', 'FULL': 'بيانات كاملة'}


def norm(slot):
    """An item's key that a hydrate or a spelling of the maker does not change: «M1-35@Citric acid anhydrous|Southfield …» and
    «M1-35@Citric acid monohydrate|SHANDONG …» are one item."""
    if '@' not in slot:
        return slot
    req, rest = slot.split('@', 1)
    sub, _, mk = rest.partition('|')
    return f"{req}@{' '.join(materials.words(sub))}|{' '.join(F.maker_words(mk)[:1])}"


def slots(sheet):
    prof, pack, meta, notes = RQ.case_of(sheet)
    try:
        return prof, pack, resolve(prof, pack)
    except ProfileError:
        return prof, pack, resolve(prof, pack, validate=False)


def apis(sheet, S, answers):
    """Each drug substance: its class by the authority's list, its makers with how each is filed, what its items ask, and the questions
    that would change them."""
    prof, pack, sl = slots(sheet)
    per = {}
    for s in sl:
        x = s.to_dict()
        it = x.get('item') or {}
        if not it.get('name'):
            continue
        a = per.setdefault(materials.words(it['name']), {'name': it['name'], 'atypical': bool(it.get('atypical')), 'first': it.get('manufacturer'),
                                                         'basis': it.get('atypical_basis') or '', 'makers': {}, 'asks': [], 'levels': Counter()})
        a['makers'].setdefault(it.get('manufacturer'), it.get('option') or 'FULL')
        if it.get('manufacturer') == a['first']:            # the items one maker of the substance brings
            a['levels'][x['level']] += 1
        for r in x['reasons']:
            t = r.get('ar') or r.get('en') or ''
            if 'atypical' in str(r.get('rule') or '') and t:
                t = f"{x['ctd']}: {t.split('): ', 1)[-1]}"      # what the case asks of this item, under its number
                if t not in a['asks']:
                    a['asks'].append(t)
    out, questions = [], []
    for k, a in per.items():
        c = materials.classify_api({'name': a['name']}, pack)
        st = next((s for s in S['substances'] if F.same_substance(s['name'], a['name'])), {'makers': []})
        makers = []
        for name, option in a['makers'].items():
            m = next((m for m in st['makers'] if F.same_maker(m['name'], name)), {})
            makers.append({'name': name, 'option': option, 'state': m.get('state', 'approved'), 'from': m.get('from'),
                           'option_from': m.get('option_from')})
            if not a['atypical'] and option == 'FULL' and name != RQ.UNKNOWN_MAKER and F.cep_id(a['name'], name) not in answers:
                questions.append({'id': F.cep_id(a['name'], name), 'choices': {'yes': 'لديه CEP', 'no': 'لا، يُقدَّم ملف DMF'},
                                  'ar': f"هل لدى «{name}» شهادة CEP سارية لمادة «{a['name']}»؟ إن كانت لديه قُدّمت مكان ملف DMF الكامل، "
                                        'وتغيّر بها المطلوب من بنود المادة؛ وإن كانت فارفعها.'})
        if a['atypical']:
            need = 'shortened'
            ar = f"مادة فعالة غير نمطية — {c.get('ar') or 'قبلتها الهيئة غير نمطية'}: لا يلزم لها ملف DMF كامل، ويُطلب منها في المسار المختصر:"
        elif c.get('basis') in ('to_confirm', 'candidate'):
            need = 'full_until_confirmed'
            ar = f"تُعامل مادة نمطية حتى تؤكد الهيئة غير ذلك: {c.get('ar')} ويلزم حتى ذلك ملفها الكامل (DMF) من كل مصنِّع، أو شهادة CEP."
        else:
            need = 'full'
            ar = 'مادة فعالة نمطية (ليست في قائمة المواد غير النمطية): يلزم ملفها الكامل (DMF) من كل مصنِّع، أو شهادة CEP إن كانت لدى المصنِّع.'
        for m in st['makers']:                              # a maker whose approval is preliminary: in the file only once final
            if m['state'] != 'approved' and not any(F.same_maker(m['name'], x['name']) for x in makers):
                makers.append({'name': m['name'], 'option': m.get('option') or 'FULL', 'state': m['state'], 'from': m.get('from'),
                               'option_from': m.get('option_from')})
        out.append({'name': a['name'], 'class': 'atypical' if a['atypical'] else 'typical', 'basis': c.get('basis'), 'asks': a['asks'],
                    'listed_as': c.get('listed_as'), 'need': need, 'ar': ar, 'makers': makers, 'levels': dict(a['levels'])})
    return out, questions


def equivalence(sheet, S, items):
    """A study, its waiver, or a local proof — by the dosage form as read, the engine's own rule (GL.CAPP.024)."""
    form = sheet.get('dosage_form') or ''
    prof = RQ.case_of(sheet)[0]
    basis = prof.biowaiver()
    be = [i for i in items if str(i.get('ctd') or '').startswith('5.3.1.2')]
    at = '، '.join(sorted({i['ctd'] for i in be})) or '5.3.1.2'
    src = F.where((S['product'].get('dosage_form') or {}).get('from'))
    src = f' ({src})' if src else ''
    if be and all(i['word'] == 'exempt' for i in be):
        return {'basis': 'not_asked', 'ar': f'لا يطلب هذا الطلب بيانات التكافؤ ({be[0].get("note") or "قواعد الهيئة"}).'}
    if basis == 'aqueous_solution':
        return {'basis': basis, 'ar': f'لا تُطلب دراسة تكافؤ حيوي: الشكل الصيدلي «{form}»{src} محلول مائي عند استعماله، فيُعفى منها '
                                      f'(GL.CAPP.024 §2.2)، ويُكتب مبرر الإعفاء في البند {at} مكان تقرير الدراسة، ويُذكر فيه المستحضر المرجعي.'}
    if basis == 'bcs':
        return {'basis': basis, 'ar': f'إعفاء من دراسة التكافؤ بنظام التصنيف الحيوي (GL.CAPP.024 §4.5.1): يُكتب مبرره في البند {at}.'}
    if prof.local_action:
        return {'basis': 'local', 'ar': f'المستحضر «{form}»{src} موضعي التأثير وليس محلولًا: يُثبَت تكافؤه بغير دراسة البلازما — دراسة '
                                         f'إكلينيكية أو ديناميكية أو معملية مقارنة (GL.CAPP.024 §3.13) — في البند {at}.'}
    return {'basis': 'study', 'ar': f'يلزم إثبات التكافؤ الحيوي بدراسة مقارنة بالمستحضر المرجعي (GL.CAPP.024)، في البند {at}؛ '
                                    f'الشكل الصيدلي «{form}»{src} لا يُعفى منها.'}


def diff(a, b):
    """Items that come in, go out, or change their level or word between two lists — by the item, not its spelling."""
    A, B = {norm(i['slot']): i for i in a}, {norm(i['slot']): i for i in b}
    added = [k for k in B if k not in A]
    gone = [k for k in A if k not in B]
    changed = [(A[k], B[k]) for k in A if k in B and (A[k]['level'], A[k]['word']) != (B[k]['level'], B[k]['word'])]
    for x, y, flip in ((added, gone, False), (gone, added, True)):      # one item for the case («M1-39», not asked) that becomes one
        for k in list(x):                                               # per substance and maker («M1-39@…») is the same item changing
            req = k.split('@')[0]
            if '@' in k and req in y:
                changed.append((B[k], A[req]) if flip else (A[req], B[k]))
                x.remove(k)
        for k in list(y):
            if '@' not in k and any(z.split('@')[0] == k for z in [c[1]['slot'] if not flip else c[0]['slot'] for c in changed]):
                y.remove(k)
    return [B[k] for k in added], [A[k] for k in gone], changed


def count(n, one='بند', two='بندان', few='بنود', many='بندًا'):
    """An Arabic count: «بند واحد»، «بندان»، «3 بنود»، «18 بندًا»."""
    return f'{one} واحد' if n == 1 else two if n == 2 else f'{n} {few}' if 3 <= n <= 10 else f'{n} {many}'


def show(items, n=6):
    xs = sorted({f"{i['ctd']} {i['title_ar']}" for i in items})
    return '، '.join(xs[:n]) + ('…' if len(xs) > n else '')


def branch_ar(p, S, S2, added, gone, changed):
    bits = []
    if p['kind'] == 'site_transfer':
        bits.append(f"يتغير مصنِّع المستحضر في الملف من «{(S['manufacturer'] or {}).get('name')}» إلى «{(S2['manufacturer'] or {}).get('name')}»، "
                    'فتصدر باسمه مستندات المصنِّع (ترخيص المصنع وشهادة GMP والعقد وتقرير التفتيش) وتُكتب باسمه بنود التصنيع')
    if p['kind'] == 'composition_change':
        old, new = (S['composition'] or {}).get('total'), (S2['composition'] or {}).get('total')
        renames = [f"{s.get('was')} ← {s['name']}" for s in S2['substances'] if s.get('was')]
        bits.append(f'يُقدَّم التركيب الجديد (الوزن الكلي {new} بدل {old}' + ('؛ ' + '، '.join(renames) if renames else '') + ')، '
                    'وعليه تُكتب شهادة التركيب ووصف المستحضر وتركيبه (3.2.P.1)')
    if added:
        bits.append(f'يُضاف {count(len(added))}: {show(added)}')
    if gone:
        bits.append(f'يخرج {count(len(gone))}: {show(gone)}')
    if changed:
        bits.append(f'يتغير المطلوب في {count(len(changed))}: ' + '، '.join(sorted({f"{b['ctd']} {b['title_ar']} ({WORD_AR.get(a['word'], a['word'])} ← {WORD_AR.get(b['word'], b['word'])})" for a, b in changed})[:6]))
    return '؛ '.join(bits) or 'لا يتغير به شيء في القائمة'


def assess(readings, sheet, answers=None, today=None):
    """{'case', 'apis', 'equivalence', 'branches', 'differences', 'questions', 'state'} — the path the papers set, with what waits on him."""
    answers = answers or {}
    S = F.state(readings, answers, today)
    sheet = RQ.unwrap(sheet)
    base, diffs = F.fill(sheet, S, prefer='papers')
    items = RQ.items_of(base)[0]
    A, cep_q = apis(base, S, answers)
    P = S['product']
    lic = (P.get('licence') or {})
    case = {'submission': sheet.get('submission'), 'licence': lic.get('value'), 'licence_from': lic.get('from'),
            'manufacturer': S['manufacturer'], 'ar': []}
    case['ar'].append(f"نوع الطلب: {ACTIVITY_AR.get(sheet.get('submission'), sheet.get('submission') or 'لم يُكتب')} (من الورقة).")
    if lic:
        case['ar'].append(f"نوع الترخيص: {F.LICENCE_AR.get(lic['value'], lic['value'])} ({F.where(lic['from'])}).")
    if S['manufacturer']:
        m = S['manufacturer']
        case['ar'].append(f"مصنِّع المستحضر المعتمد في الأوراق: {m['name']} ({F.where(m['from'])})" + (f"، بدلًا من {m['was']}" if m.get('was') else '') + '.')
    branches = []
    for p in S['pending']:
        S2 = F.with_final(readings, answers, [p['id']], today)
        sh2, _ = F.fill(sheet, S2, prefer='papers')
        added, gone, changed = diff(items, RQ.items_of(sh2)[0])
        head = f"{p['what']} ({F.where(p['from'])})"
        why = []
        if p.get('deadline'):
            why.append(f"مهلة الموافقة النهائية حتى {F.when(p['deadline'])}" + ('، وقد انقضت ولم تُقرأ الموافقة' if p['overdue'] else ''))
        if p.get('lapse'):
            why.append(p['lapse']['ar'].rstrip('.'))
        why += [f"وفي الأوراق: {e['what']} ({F.where(e['from'])})" for e in p['evidence']]
        branches.append({'id': p['id'], 'what': p['what'], 'kind': p['kind'], 'stage': p['stage'], 'if_final': branch_ar(p, S, S2, added, gone, changed),
                         'added': [i['slot'] for i in added], 'gone': [i['slot'] for i in gone], 'notes': why,
                         'ar': f"{head}: إن صدرت الموافقة النهائية {branch_ar(p, S, S2, added, gone, changed)}؛ وإلا قُدّم الملف على المعتمد."})
    for q in cep_q:
        x = {**answers, q['id']: 'yes'}
        S2 = F.state(readings, x, today)
        sh2, _ = F.fill(sheet, S2, prefer='papers')
        added, gone, changed = diff(items, RQ.items_of(sh2)[0])
        q['effect'] = branch_ar({'kind': 'cep'}, S, S2, added, gone, changed)
    V = VA.proposal(S, answers, sheet)
    questions = S['questions'] + cep_q + V['questions']
    return {'product': (P.get('name') or {}).get('value') or sheet.get('name'), 'case': case, 'apis': A,
            'equivalence': equivalence(base, S, items), 'branches': branches, 'variations': V, 'differences': diffs, 'questions': questions,
            'notes': S['notes'], 'state': S, 'sheet': base, 'counts': Counter(i['word'] for i in items)}


def report(r):
    """The path in formal Arabic."""
    L = [f"مسار المتطلبات — {r['product']} (من الأوراق المقروءة)", '', 'أولًا: الطلب والترخيص'] + ['- ' + t for t in r['case']['ar']]
    L += ['', 'ثانيًا: المواد الفعالة — ما يلزمه ملف DMF وما لا يلزمه']
    for a in r['apis']:
        L.append(f"- {a['name']}: {a['ar']}")
        if a['class'] == 'atypical':
            L += [f'    ◦ {t}' for t in a['asks']]
        lv = a.get('levels') or {}
        parts = [f'{w}: {count(n)}' for w, n in (('المطلوب', lv.get('R', 0)), ('الاختياري', lv.get('O', 0)),
                                                  ('غير المطلوب', lv.get('NR', 0) + lv.get('NA', 0))) if n]
        L.append('  بنود كل مصنِّع في القائمة — ' + '؛ '.join(parts) + '.')
        for m in a['makers']:
            how = OPTION_AR.get(m['option'], m['option'])
            src = F.where(m.get('option_from')) if m.get('option_from') else ''
            state = ('' if m['state'] == 'approved' else
                     ' — موافقته مبدئية: يدخل الملف إن صدرت النهائية' + ('، ويلزم منه حينئذ ملف DMF كامل' if a['class'] == 'typical' else ''))
            L.append(f"  • {m['name']}{state}" + (f" — يُقدَّم بـ{how} ({src})" if m['option'] != 'FULL' else ''))
    L += ['', 'ثالثًا: التكافؤ الحيوي', '- ' + r['equivalence']['ar']]
    if r['branches']:
        L += ['', 'رابعًا: ما يتوقف على موافقات لم تُقرأ']
        for b in r['branches']:
            L.append('- ' + b['ar'])
            L += ['  • ' + t for t in b['notes']]
    if (r.get('variations') or {}).get('changes'):
        L += ['', 'خامسًا: مسار التغييرات (Variations) — بنود أداة الهيئة لكل تغيير لم تصدر موافقته النهائية', VA.report(r['variations'])]
    if r['differences']:
        L += ['', 'سادسًا: ما تقوله الورقة بخلاف الأوراق (بُني المسار على الأوراق)'] + ['- ' + d['ar'] for d in r['differences']]
    if r['questions']:
        L += ['', 'سابعًا: أسئلة يتحدد بها المسار']
        for q in r['questions']:
            L.append(f"- [{q['id']}] {q['ar']}" + (f" ({'إن كانت: ' + q['effect']})" if q.get('effect') else ''))
    if r['notes']:
        L += ['', 'ملاحظات'] + ['- ' + n for n in r['notes']]
    return '\n'.join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('readings')
    ap.add_argument('sheet')
    ap.add_argument('--answers')
    ap.add_argument('--today')
    ap.add_argument('--json')
    a = ap.parse_args(argv)
    rd = json.loads(Path(a.readings).read_text(encoding='utf-8'))
    sh = json.loads(Path(a.sheet).read_text(encoding='utf-8'))
    answers = json.loads(Path(a.answers).read_text(encoding='utf-8')) if a.answers else {}
    r = assess(rd, sh, answers, a.today)
    print(report(r))
    if a.json:
        Path(a.json).write_text(json.dumps({k: v for k, v in r.items() if k != 'state'}, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main())
