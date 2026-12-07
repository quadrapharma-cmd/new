#!/usr/bin/env python3
"""«المطلوب منك تجهيزه» at the start of a file (his words of 6/12: «في اول التبويب لازم تذكر اليوزر ما عليه ان يجهزه من مستندات و
ما هي مواصفاتها او يعطيك مستندات خام انت تصنع منها المطلوب»; and on a new file, the same day: «ليه الملف في الاول مدانيش اي
مستندات مطلوبة بمواصفاتها زي ما اتفقنا»). Once his product sheet is saved, the steps page shows what he must prepare for this
product, by who issues it, each with what its document must show — before any file of his is read, at once, and with no request
to Claude. The page picks it from a table this script makes from the program's own rules: for every case a product sheet can say,
the list sheet/requirements.py makes for it (the same resolver and packs the whole program uses), and for every item the
specifications the review gives it (driver.spec_lines). The page reads the case from the sheet as sheet/requirements.py reads it
(the authority by the country and the product's class, the column by where it is made, the request, the route and the facts of
equivalence by the dosage form, each drug substance by its name and maker); tests/test_steps_needs.py holds the two to the same
list on many sheets.

    python3 steps/needs.py write     the table into steps/index.html, between its two markers
    python3 steps/needs.py check     exit 1 when the page's table is not the one the rules give now (the packs changed)

The table, per pack: `t` the items, in the pack's order — [key, ctd, module, title, kind, specs]; a key is the requirement's id,
and for an item asked of each drug substance its id with «@T» (a substance the authority's list does not call atypical) or «@A»
(one it does). `c` the cases, by «class|licence|activity|substances» (class h human, v vaccine, b other biological; substances
'' none, t typical only, a atypical only, ta both): for each route of `routes` (in that order) the index in `pool` of its codes,
or one index for all of them; each code says, item by item, what the list does with it (CODES). `n`: the notes the list says
for that case (the sheet does not satisfy one of the authority's own checks)."""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parent
sys.path.insert(0, str(APP / 'sheet'))
sys.path.insert(0, str(HERE))

import requirements as RQ  # noqa: E402   sheet/requirements.py (it puts engine/ and desk/ on the path)
import driver  # noqa: E402
from dossier_engine import materials, packs  # noqa: E402

M = RQ.M                                   # desk/model.py: who issues an item, whether the program writes it, its conditions
PAGE = HERE / 'index.html'
OPEN, CLOSE = '<script type="application/json" id="needs-table">', '</script><!-- needs-table -->'
# what the list does with an item: (its word in sheet/requirements.py, the title it gives it) → one letter
CODES = {('make', ''): 'm', ('make', 'waiver'): 'w', ('make', 'local'): 'n', ('provide', ''): 'p', ('provide', 'waiver'): 'q',
         ('provide', 'local'): 'l', ('optional', ''): 'o', ('optional', 'waiver'): 'r', ('optional', 'local'): 's', ('exempt', ''): 'e',
         ('exempt', 'waiver'): 'e', ('exempt', 'local'): 'e'}
ABSENT = '-'                               # an item asked of each substance, with no substance of that kind in the sheet
LOCAL_ROUTES = ('topical', 'ophthalmic', 'otic', 'nasal', 'rectal_vaginal')
ROUTES = [(r, s, lo) for r in ['oral'] + [x for x, _ in RQ.ROUTES] for s in (False, True)
          for lo in ((False, True) if r in LOCAL_ROUTES else (False,))]           # every (route, solution, locally acting) the reading gives
CLASSES = {'h': 'human', 'v': 'vaccine', 'b': 'biological'}
LICENCES = {'own': 'local', 'toll': 'toll', 'imported': 'imported'}              # the rules' licence → the sheet's «التصنيع»
ACTIVITIES = {'new': 'new', 're_registration': 'renewal'}                        # the rules' request → the sheet's «نوع الطلب»
TYPICAL, MAKER_T, MAKER_A = 'Zentorine', 'Maker T', 'Maker A'                    # made-up names: a case's substances, not a product's


def variant(title):
    t = title or ''
    return 'waiver' if t.startswith('مبرر الإعفاء من الدراسة') else 'local' if t.startswith('إثبات تكافؤ المستحضر الموضعي') else ''


def atypical_names(pack):
    """The names the authority's list calls atypical, as the page matches a substance's name to them (materials.words)."""
    K = materials.knowledge(pack)
    if not K or not K.get('atypical_api'):
        return []
    exact, _ = materials._lists(K)
    return sorted(' '.join(w) for w in exact if w)


def country_map():
    """{country code: [its pack, its biological products pack or null]}; '' is the general one, for a country no pack names."""
    codes = {''}
    for m in packs.available():
        codes |= {c for c in (m.get('authority') or {}).get('countries') or [] if c != '*'}
    out = {}
    for c in sorted(codes):
        h, b = packs.for_country(c), packs.for_country(c, biological=True)
        out[c] = [h['id'] if h else None, b['id'] if b and b.get('biological') else None]
    return out


def specs_of(pk, req):
    r = pk.by_id.get(req) or {}
    return driver.spec_lines({'acceptance_ar': r.get('acceptance_text_ar'), 'conditions': M.item_conditions(pk, req)})


def one_case(country, cls, licence, activity, subs, route):
    """sheet/requirements.py's list for one case, the dosage form read as `route`: (items, notes)."""
    sheet = {'country': country, 'product_class': CLASSES[cls], 'submission': ACTIVITIES[activity], 'registration': LICENCES[licence],
             'manufacturers': [{'role': 'finished', 'name': 'Maker F'}], 'substances': subs}
    was = RQ.route_of, RQ.read_of
    RQ.route_of = lambda form: {'admin_route': route[0], 'aqueous_solution': route[1], 'local_action': route[2]}     # noqa: E731
    RQ.read_of = lambda form, r: None                                                                              # noqa: E731
    try:
        items, meta, _, notes = RQ.items_of(sheet)
    finally:
        RQ.route_of, RQ.read_of = was
    return items, notes, meta['id']


def pack_table(pid, country):
    pk = packs.load(pid)
    au = pk.authority.get('name') if isinstance(pk.authority.get('name'), dict) else {}
    atyp = atypical_names(pk)
    odd = next((names[0] for names in (((materials.knowledge(pk) or {}).get('atypical_api') or {}).get('list') or {}).get('substances') or []
                if names and ' '.join(materials.words(names[0])) in atyp), None)
    keys, t = [], []
    for r in pk.requirements:                              # the items, in the pack's order: one, or one for each kind of substance
        per = bool(r.get('per'))                           # (and the item itself when the case does not ask it: one, for no substance)
        title = r['title'] if isinstance(r['title'], dict) else {'en': str(r['title'])}
        row = [number_of(pk, r), r['module'], title.get('ar') or title.get('en') or '']
        for k in ((r['id'], r['id'] + '@T') + ((r['id'] + '@A',) if odd else ()) if per else (r['id'],)):
            kind = M.issuer_of({'doc_class': r['doc_class'], 'item': {'manufacturer': MAKER_T, 'name': TYPICAL} if '@' in k else None})['kind']
            keys.append(k)
            t.append([k] + row + [kind, specs_of(pk, r['id'])])
    index = {k: i for i, k in enumerate(keys)}
    bio = bool(pk.meta.get('biological'))
    classes = ['v', 'b'] if bio else ['h'] + (['v', 'b'] if not packs.for_country(country if country != 'XX' else '', biological=True)
                                               or not packs.for_country(country if country != 'XX' else '', biological=True).get('biological')
                                               else [])     # a biological product where the authority has no biological products pack
    licences = list(LICENCES) if pk.egypt else ['own']
    sets = {'': [], 't': [{'name': TYPICAL, 'maker': MAKER_T}]}
    if odd:
        sets.update({'a': [{'name': odd, 'maker': MAKER_A}], 'ta': [{'name': TYPICAL, 'maker': MAKER_T}, {'name': odd, 'maker': MAKER_A}]})
    pool, at, cases, notes = [], {}, {}, {}
    for cls in classes:
        for lic in licences:
            for act in ACTIVITIES:
                for sk, subs in sets.items():
                    per_route, said = [], None
                    for route in ROUTES:
                        items, ns, got = one_case(country, cls, lic, act, subs, route)
                        assert got == pid, (pid, got, country, cls)
                        code = [ABSENT] * len(keys)
                        for it in items:
                            k = it['req'] + (('@A' if it['item'].get('atypical') else '@T') if it.get('item') else '')
                            code[index[k]] = CODES[(it['word'], variant(it['title_ar']))]
                        s = ''.join(code)
                        if s not in at:
                            at[s] = len(pool)
                            pool.append(s)
                        per_route.append(at[s])
                        said = ns if said is None else said
                    key = f'{cls}|{lic}|{act}|{sk}'
                    cases[key] = per_route[0] if len(set(per_route)) == 1 else per_route
                    if said:
                        notes[key] = said
    return {'au': au.get('ar') or au.get('en') or '', 'egypt': bool(pk.egypt), 'bio': bio, 'atyp': atyp, 't': t, 'pool': pool,
            'c': cases, 'n': notes}


def number_of(pk, r):
    return packs.number(r) or ''


def build():
    cmap = country_map()
    ids = sorted({p for pair in cmap.values() for p in pair if p})
    rep = {}                                               # a country each pack is the one for
    for c, (h, b) in cmap.items():
        for p in (h, b):
            if p and p not in rep:
                rep[p] = c or 'XX'
    return {'v': 1, 'routes': [[r, int(s), int(lo)] for r, s, lo in ROUTES], 'rw': [[r, list(ns)] for r, ns in RQ.ROUTES],
            'strip': sorted(materials.STRIP), 'codes': {c: list(k) for k, c in CODES.items() if k[1] == '' or k[0] != 'exempt'},
            'countries': cmap, 'packs': {p: pack_table(p, rep[p]) for p in ids}}


def text(table):
    return json.dumps(table, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')


def in_page(html):
    i, j = html.find(OPEN), html.find(CLOSE)
    if i < 0 or j < i:
        raise SystemExit('the page has no table markers')
    return i + len(OPEN), j


def main(argv):
    cmd = argv[0] if argv else ''
    if cmd not in ('write', 'check'):
        print(__doc__)
        return 1
    html = PAGE.read_text(encoding='utf-8')
    a, b = in_page(html)
    now = text(build())
    if cmd == 'check':
        same = html[a:b] == now
        print(json.dumps({'current': same, 'bytes': len(now.encode('utf-8'))}))
        return 0 if same else 1
    PAGE.write_text(html[:a] + now + html[b:], encoding='utf-8')
    print(json.dumps({'written': str(PAGE), 'bytes': len(now.encode('utf-8'))}))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
