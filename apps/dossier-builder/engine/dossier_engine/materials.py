"""The product's materials classified, and what each class asks for — from the authority's own texts, kept in its pack
(rulepacks/<pack>/materials.yaml; Egypt: NP.CAPP.066 v3 for atypical APIs, the CTD Quality Module guideline v2 for excipients). A
pack without that file classifies nothing.

An API is atypical when its name is on the authority's list (Egypt: the last list NP.CAPP.066 itself carried, v2 Annex I) or when
the dossier says the authority accepted it (`Api.atypical == 'eda'`). A member of a family the list names (a cellulose derivative,
a named silicone) is a candidate to confirm on the current list, and a substance the company proposes (`'candidate'`) is a
candidate too: until the authority accepts it, the full DMF stays. The resolver gives an atypical API's items the levels of the
item cases «atypical» in requirements.yaml.

An excipient (`Profile.excipients`: name, standard, and where the dossier says them, novel and origin) is compendial or not by its
standard, novel when the dossier says so, of human or animal origin when its origin or its name says so, or of an origin to confirm
(a stearate, a polysorbate: vegetable, synthetic or animal). A novel excipient or one of human or animal origin sets the profile's
facts the matrix asks (novel_excipient, biological_origin_materials); every excipient's class is said on the authority's
excipients item."""
import re

from .yamlfast import load as yload

_CACHE = {}
STRIP = {'bp', 'usp', 'nf', 'ep', 'jp', 'ph', 'eur', 'egy', 'int', 'anhydrous', 'monohydrate', 'dihydrate', 'trihydrate',
         'tetrahydrate', 'pentahydrate', 'hexahydrate', 'heptahydrate', 'hydrate', 'hydrous', 'micronized', 'micronised', 'powder',
         'powdered', 'granular', 'granules', 'fine', 'grade', 'pharmaceutical', 'pharma', 'pure', 'purified', 'extra', 'for',
         'injection', 'injections', 'oral', 'use', 'l', 'd', 'dl', 'crystalline', 'crystals', 'solution', 'and',
         'heavy', 'light', 'precipitated', 'dried', 'exsiccated'}      # the pharmacopoeias' grades of one substance (Magnesium Oxide, Heavy)
ORIGIN_NOT_ANIMAL = {'vegetable', 'plant', 'synthetic', 'mineral', 'microbial', 'fermentation', 'non-animal'}


def knowledge(pack):
    """The pack's materials.yaml, or None."""
    path = getattr(pack, 'path', None)
    if path is None:
        return None
    f = path / 'materials.yaml'
    key = str(f)
    if key not in _CACHE:
        _CACHE[key] = yload(f.read_text(encoding='utf-8')) if f.exists() else None
    return _CACHE[key]


def words(name):
    """The words a name is matched on: lower case, without grades, hydrates and pharmacopoeia words."""
    w = re.findall(r'[a-z0-9]+', (name or '').lower().replace('sulph', 'sulf'))
    return tuple(x for x in w if x not in STRIP and not x.isdigit())       # a grade number (Macrogol 4000) is not the name


def _lists(K):
    """{words: listed name} and [(family word, listed family)] — built once per pack."""
    if '_index' not in K:
        exact, family = {}, []
        for names in ((K.get('atypical_api') or {}).get('list') or {}).get('substances') or []:
            for n in names:
                exact[words(n)] = names[0]
        for word, listed in ((K.get('atypical_api') or {}).get('list') or {}).get('to_confirm') or []:
            family.append((word.lower(), listed))
        K['_index'] = (exact, family)
    return K['_index']


def classify_api(api, pack):
    """{'class': 'atypical' | 'typical', 'basis': 'list' | 'eda' | 'candidate' | 'to_confirm' | '', 'listed_as', 'en', 'ar'} for one
    API (an Api, or a dict with its name and `atypical`)."""
    K = knowledge(pack)
    get = api.get if isinstance(api, dict) else (lambda k, d=None: getattr(api, k, d))
    name, said = get('name') or '', get('atypical') or ''
    names = [words(name)] + ([words(get('substance'))] if get('substance') else [])
    if not K or not K.get('atypical_api'):
        return {'class': 'typical', 'basis': '', 'listed_as': None, 'en': '', 'ar': ''}
    A = K['atypical_api']
    exact, family = _lists(K)
    basis = A.get('basis') or {}
    hit = next((exact[w] for w in names if w in exact), None)
    if said == 'eda':
        b = basis.get('eda') or {}
        return {'class': 'atypical', 'basis': 'eda', 'listed_as': None, 'en': b.get('en', ''), 'ar': b.get('ar', '')}
    if hit:
        b = basis.get('list') or {}
        return {'class': 'atypical', 'basis': 'list', 'listed_as': hit,
                'en': f"{b.get('en', '')} («{hit}», {A['list']['source']})", 'ar': f"{b.get('ar', '')} («{hit}»)"}
    if said == 'candidate':
        b = basis.get('candidate') or {}
        return {'class': 'typical', 'basis': 'candidate', 'listed_as': None, 'en': b.get('en', ''), 'ar': b.get('ar', '')}
    for word, listed in family:
        if any(word in w for w in names):
            return {'class': 'typical', 'basis': 'to_confirm', 'listed_as': listed,
                    'en': f"The list names «{listed}»: confirm on the current list (or by EDA's letter) before the shortened DMF applies.",
                    'ar': f"تذكر القائمة «{listed}»: يُتحقق من القائمة الحالية (أو من خطاب الهيئة) قبل تطبيق الملف المختصر."}
    return {'class': 'typical', 'basis': '', 'listed_as': None, 'en': '', 'ar': ''}


def _has(text, word):
    return re.search(rf'(?<![a-z]){re.escape(word)}(?![a-z])', text) is not None


def classify_excipient(c, pack):
    """{'name', 'classes': [...], 'en': [...], 'ar': [...]} for one excipient: {'name', 'standard', 'novel', 'origin'}."""
    K = (knowledge(pack) or {}).get('excipients')
    name = (c.get('name') or '').strip()
    out = {'name': name, 'classes': [], 'en': [], 'ar': []}
    if not K or not name:
        return out
    std = (c.get('standard') or '').lower()
    low = ' '.join(words(name)) or name.lower()
    origin = (c.get('origin') or '').lower()
    if std and any(_has(std, x) for x in K.get('in_house_words') or []):
        out['classes'].append('non_compendial')
    elif std and any(_has(std, x) for x in K.get('compendial_words') or []):
        out['classes'].append('compendial')
    elif std:
        out['classes'].append('non_compendial')
    if c.get('novel') is True:
        out['classes'].append('novel')
    animal = origin in ('animal', 'human') or (origin not in ORIGIN_NOT_ANIMAL and any(_has(low, x) for x in K.get('animal_or_human') or []))
    if animal:
        out['classes'].append('human_animal')
    elif origin not in ORIGIN_NOT_ANIMAL and any(_has(low, x) for x in K.get('may_be_animal') or []):
        out['classes'].append('origin_to_confirm')
    for k in out['classes']:
        t = (K.get('classes') or {}).get(k) or {}
        out['en'].append(t.get('en', k))
        out['ar'].append(t.get('ar', k))
    return out


ACTIVE = re.compile(r'\b(active|api|drug substance)\b|مادة فعالة', re.I)


def excipients_from(data, apis=()):
    """[{name, standard}] for the composition's components that are not active (the dossier's data, `composition`): neither said
    active nor named as one of the APIs."""
    out, actives = [], {words(getattr(a, 'name', '') or '') for a in apis} | {words(getattr(a, 'substance', '') or '') for a in apis}
    for c in (data or {}).get('composition') or []:
        if not isinstance(c, dict) or not (c.get('name') or '').strip():
            continue
        if ACTIVE.search(str(c.get('function') or c.get('role') or '')) or words(c['name']) in actives:
            continue
        out.append({'name': c['name'].strip(), 'standard': (c.get('standard') or '').strip()})
    return out


def classify_excipients(excipients, pack):
    return [classify_excipient(c, pack) for c in excipients or [] if (c.get('name') or '').strip()]


def facts(profile, pack):
    """The profile's facts its excipients set: {'novel_excipient': bool, 'biological_origin_materials': bool} (only those true)."""
    ex = classify_excipients(getattr(profile, 'excipients', None), pack)
    out = {}
    if any('novel' in e['classes'] for e in ex):
        out['novel_excipient'] = True
    if any('human_animal' in e['classes'] for e in ex):
        out['biological_origin_materials'] = True
    return out


def annotate(slots, profile, pack):
    """Said on the slots: each excipient's class on the excipients item (materials.yaml `excipients.item`), and an API's class on its
    statement item (`atypical_api.item`) — the basis, or what to do for a candidate."""
    K = knowledge(pack)
    if not K:
        return slots
    ex = (K.get('excipients') or {})
    src_ex = ' '.join(str((ex.get('source') or {}).get(k, '')) for k in ('code', 'version', 'issued')).strip()
    item = ex.get('item')
    if item:
        for e in classify_excipients(getattr(profile, 'excipients', None), pack):
            for s in slots:
                if s.req_id == item and s.active and e['classes']:
                    s.reasons.append({'en': f"«{e['name']}»: " + ' '.join(e['en']), 'ar': f"«{e['name']}»: " + ' '.join(e['ar']),
                                      'source': src_ex, 'note': True})
    A = K.get('atypical_api') or {}
    src_a = ' '.join(str((A.get('source') or {}).get(k, '')) for k in ('code', 'version', 'issued')).strip()
    item = A.get('item')
    if item:
        req = (A.get('request') or {})
        for s in slots:
            if s.req_id != item or not s.item or not s.active:
                continue
            said = s.item.get('atypical_basis') if s.item.get('atypical_basis') in ('eda', 'candidate') else ''
            c = classify_api({'name': s.item['name'], 'substance': s.item.get('substance'), 'atypical': said}, pack)
            if c['class'] == 'atypical':
                s.reasons.append({'en': f"Atypical API — {c['en']}. {A['rule']['en']}", 'ar': f"مادة فعالة غير نمطية — {c['ar']}. {A['rule']['ar']}",
                                  'source': src_a, 'note': True})
            elif c['basis'] in ('candidate', 'to_confirm'):
                s.reasons.append({'en': f"{c['en'].rstrip('.')}. {req.get('en', '')}".strip(), 'ar': f"{c['ar'].rstrip('.')}. {req.get('ar', '')}".strip(),
                                  'source': src_a, 'note': True})
    return slots


def summary(profile, pack):
    """What the program classified, for the reports: {'apis': [{name, manufacturer, class, basis, listed_as, en, ar}],
    'excipients': [...], 'rule': {en, ar}, 'source', 'request'}."""
    K = knowledge(pack)
    if not K:
        return {'apis': [], 'excipients': []}
    A = K.get('atypical_api') or {}
    apis = []
    for a in getattr(profile, 'apis', None) or []:
        c = classify_api(a, pack)
        apis.append({'name': a.name, 'manufacturer': a.manufacturer, **c})
    return {'apis': apis, 'excipients': classify_excipients(getattr(profile, 'excipients', None), pack),
            'rule': A.get('rule'), 'source': A.get('source'), 'request': A.get('request'), 'list': (A.get('list') or {}).get('where_now'),
            'excipients_source': (K.get('excipients') or {}).get('source')}
