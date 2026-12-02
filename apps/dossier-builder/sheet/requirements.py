"""Step 3 of the new way (his words of 2/12: «٣ ديه انت تعملها و تقول لليوزر جهز دول او اديني الملفات افحصها و ابلغك بجاهزيه
المستندات»): the authority's list for the case written in his product sheet (sheet/index.html, sheets/<id>), from the program's
own rules — the same resolver and packs the whole program uses. Each item says who prepares it: Claude writes it (a company
document the program has a template or a generator for), it is to be provided and by whom (the company, a drug substance's maker,
the authority, another party), it is not required in this case and why, or it is optional.

    python3 sheet/requirements.py SHEET.json [--company COMPANY.json] [--keep LIST.json] [--out LIST.json]

SHEET.json and COMPANY.json are the documents as the page saves them (an ArtifactData read, with or without its {id, data}
wrapping). The list is written for the page's `lists/<sheet id>` document; the page shows it in its third tab. Made again after
a sheet changed (--keep, the list as it stands), it keeps what Claude found on the items that are still in it, and what he read."""
import argparse
import datetime
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parent
sys.path.insert(0, str(APP / 'engine'))
sys.path.insert(0, str(APP / 'desk'))

from dossier_engine import packs  # noqa: E402
from dossier_engine.profile import API_OPTIONS, Api, Profile, ProfileError  # noqa: E402
from dossier_engine.resolver import resolve  # noqa: E402

import model as M  # noqa: E402   desk/model.py: who issues an item, whether the program writes it (one rule for the whole program)

ACTIVITY = {'new': 'new', 'renewal': 're_registration', 'sample': 'new', 'variation': 'variation'}   # the sheet's words → the rules' words
LICENCE = {'local': 'own', 'toll': 'toll', 'imported': 'imported'}
WORD_AR = {'make': 'يكتبه Claude', 'provide': 'يلزم أن يُوفَّر', 'exempt': 'غير مطلوب في هذه الحالة', 'optional': 'اختياري'}


def unwrap(doc):
    """A sheet as the page saved it, with or without the reader's {id, data} wrapping."""
    if isinstance(doc, dict) and isinstance(doc.get('data'), dict):
        return {**doc['data'], 'id': doc.get('id')}
    return doc


COLUMN_AR = {'G_LOC': 'للمستحضر المثيل المحلي', 'G_IMP': 'للمستحضر المثيل المستورد', 'I': 'للمستحضر المبتكر'}
LEVEL_AR = {'R': 'مطلوب', 'O': 'اختياري', 'NR': 'غير مطلوب', 'NA': 'لا ينطبق'}


def plain_reason(t):
    """The resolver's matrix line («مصفوفة NP.CAPP.065 العمود G_LOC: O») in words he reads."""
    return re.sub(r'مصفوفة (\S+) العمود (\w+): (\w+)',
                  lambda m: f'جدول الهيئة ({m.group(1)}) {COLUMN_AR.get(m.group(2), m.group(2))}: {LEVEL_AR.get(m.group(3), m.group(3))}.', t).strip()


AR_JOINED = ('وبال', 'وال', 'بال', 'فال', 'كال', 'لل', 'ال', 'و', 'ب', 'ل', 'ف', 'ك')      # prefixes written joined to an Arabic word


def words_of(text):
    """The words of a dosage form as written, lower case; an Arabic word without its marks, with one alef, and also without a
    prefix joined to it (للعين → عين), since «لبوس» starts with one of them and is a word all the same."""
    t = re.sub('[ً-ْـ]', '', (text or '').lower())
    t = re.sub('[أإآ]', 'ا', t).replace('ى', 'ي')
    out = set()
    for w in re.findall(r'[a-z]+|[ء-ي]+', t):
        out.add(w)
        if 'ء' <= w[0] <= 'ي':
            out.update(w[len(p):] for p in AR_JOINED if w.startswith(p) and len(w) - len(p) >= 2)
    return out


ROUTES = (                                         # first that fits («حقنة شرجية» is rectal before it is an injection)
    ('rectal_vaginal', ('suppositor*', 'rectal', 'intrarectal', 'vaginal', 'intravaginal', 'pessar*', 'enema*', 'لبوس*', 'تحميل*', 'تحاميل*', 'مهبل*', 'شرج*')),
    ('parenteral', ('inject*', 'infusion*', 'parenteral', 'implant*', 'intravenous', 'intramuscular', 'subcutaneous', 'intradermal',
                    'حقن*', 'تسريب*', 'وريد*', 'عضل*', 'غرس*')),
    ('ophthalmic', ('eye', 'eyes', 'ophthalm*', 'ocular', 'intraocular', 'عين', 'عيون', 'عيني*')),
    ('otic', ('ear', 'ears', 'otic', 'auricular', 'اذن', 'اذني*', 'اذان')),
    ('nasal', ('nasal', 'intranasal', 'nose', 'انف', 'انفي*')),
    ('inhalation', ('inhal*', 'nebul*', 'استنشاق*')),
    ('topical', ('cream*', 'ointment*', 'gel', 'gels', 'jelly', 'emulgel', 'lotion*', 'cutaneous', 'dermal', 'transdermal', 'topical*', 'paste',
                 'foam', 'shampoo*', 'liniment*', 'plaster*', 'patch*', 'mouthwash*', 'gargle*', 'oromucosal',
                 'كريم*', 'مرهم*', 'جل', 'جيل', 'دهان*', 'موضعي*', 'غسول*', 'خارجي*', 'جلدي*', 'لاصق*', 'مضمض*', 'غرغر*')),
)


def route_of(form):
    """The route and the facts the equivalence rules turn on (EDA GL.CAPP.024 §2.2, §3.13), from the dosage form as written: an
    aqueous solution — and a powder for a solution — is exempt from an equivalence study; a locally acting product that is not a
    solution is not. A word is matched whole, or by its start where the word given ends in «*» (inject* → injection, injectable):
    «gel» is not «gelatin» nor «softgel», and «ear» is not «year». {admin_route, aqueous_solution, local_action}."""
    ws = words_of(form)
    has = lambda *ns: any(w.startswith(n[:-1]) if n.endswith('*') else w == n for n in ns for w in ws)     # noqa: E731
    route = next((r for r, ns in ROUTES if has(*ns)), 'oral')
    solution = ((has('solution*', 'elixir*', 'mouthwash*', 'gargle*', 'محلول*', 'مضمض*', 'غرغر*')
                 or has('syrup*', 'شراب*') and not has('dry', 'جاف*'))                    # a «dry syrup» is a powder for a suspension
                and not has('suspension*', 'emulsion*', 'oil', 'oils', 'oily', 'liposom*', 'معلق*', 'مستحلب*', 'زيت*'))
    systemic = has('transdermal') or has('patch*', 'لاصق*') and not has('cutaneous', 'medicated')      # a patch acts through the skin
    local = route in ('topical', 'ophthalmic', 'otic', 'nasal', 'rectal_vaginal') and not systemic
    return {'admin_route': route, 'aqueous_solution': solution, 'local_action': local}


def read_of(form, r):
    """What the list assumed from the dosage form, said to him where it changes the equivalence item, so that he can correct it."""
    if not (form or '').strip():
        return 'لم يُكتب الشكل الصيدلي في الورقة؛ بُنيت القائمة على مستحضر يؤخذ بالفم وليس محلولًا. اكتبه ثم قل لـ Claude: «أعدّ القائمة».'
    if r['aqueous_solution']:
        return (f'قُرئ الشكل الصيدلي «{form.strip()}» محلولًا مائيًا (أو مسحوقًا يُحضَّر محلولًا)؛ فلا تُطلب دراسة تكافؤ، ويُكتب مكانها مبرر الإعفاء '
                '(GL.CAPP.024 §2.2). إن لم يكن كذلك فصحّح الورقة ثم قل لـ Claude: «أعدّ القائمة».')
    if r['local_action']:
        return (f'قُرئ الشكل الصيدلي «{form.strip()}» مستحضرًا موضعيَّ التأثير؛ فيُثبَت تكافؤه بغير دراسة البلازما: دراسة إكلينيكية أو ديناميكية '
                'أو معملية مقارنة (GL.CAPP.024 §3.13). إن كان يُمتص ليؤثر في الجسم كله فالمطلوب في البند نفسه دراسة التكافؤ المعتادة؛ أخبر Claude بذلك.')
    return None


def case_of(sheet):
    """The engine's profile and the authority's pack for the sheet's case, and what was assumed to make it."""
    notes = []
    country = (sheet.get('country') or 'EG').upper()
    cls = sheet.get('product_class') or 'human'
    bio = cls in ('biological', 'vaccine')
    meta = packs.for_country(country if country != 'XX' else '', biological=bio)
    if not meta:
        raise SystemExit(f'no authority in the program for {country}')
    pack = packs.load(meta['id'])
    sub = sheet.get('submission') or 'new'
    if sub == 'sample':
        notes.append('ملف العينة أو استيفاء ملاحظات المعامل: تُعرض قائمة التسجيل الجديد، ويُقدَّم منها ما تطلبه الهيئة في خطابها.')
    reg = sheet.get('registration') or 'local'
    makers = [m for m in sheet.get('manufacturers') or [] if (m.get('name') or '').strip()]
    finished = next((m['name'] for m in makers if m.get('role') == 'finished'), makers[0]['name'] if makers else '')
    named = any((s.get('maker') or '').strip() for s in sheet.get('substances') or [])
    # no maker written for any substance: its papers are asked of the product's manufacturer (said with the list); one substance
    # unnamed among named ones: its maker is not known, and is never taken to be the product's manufacturer
    apis = [Api(name=s['name'].strip(), manufacturer=(s.get('maker') or '').strip() or (UNKNOWN_MAKER if named else finished) or UNKNOWN_MAKER,
                option=(s.get('option') or 'FULL').upper() if (s.get('option') or 'FULL').upper() in API_OPTIONS else 'FULL')
            for s in sheet.get('substances') or [] if (s.get('name') or '').strip()]       # option: a CEP or a DMF read for that maker
    extra = {}
    if bio:
        extra = {'bio_type': 'vaccine' if cls == 'vaccine' else 'other', 'bio_pathway': 'normal'}
    licence = LICENCE.get(reg, 'own')
    if not pack.egypt:
        licence = 'own'
    route = route_of(sheet.get('dosage_form'))
    said = read_of(sheet.get('dosage_form'), route)
    if said:
        notes.append(said)
    prof = Profile(licence=licence, origin='imported' if licence.startswith('imported') else 'local', activity=ACTIVITY.get(sub, 'new'),
                   biological=bio, apis=apis, extra=extra, **route)
    return prof, pack, meta, notes


def slots_of(sheet):
    """The authority's slots for the sheet's case: (slots as dicts, pack meta, the authority's name, notes)."""
    prof, pack, meta, notes = case_of(sheet)
    try:
        slots = resolve(prof, pack)
    except ProfileError as ex:                             # the case as written does not fit the authority's own checks: the list
        notes.append('بيانات الورقة لا تكفي لبعض قواعد الهيئة (' + '؛ '.join(p['ar'] for p in ex.problems) + ')؛ القائمة مبنية بلا هذا الفحص.')
        slots = resolve(prof, pack, validate=False)       # all the same, and the reason said
    au = pack.authority.get('name') if isinstance(pack.authority.get('name'), dict) else {}
    return [s.to_dict() for s in slots], meta, au.get('ar') or au.get('en'), notes


def item_of(x, authority, required=False):
    """One item of the list from one slot: who prepares it and why. required: the item is asked whatever its level in the
    authority's table (a variation asks the sections it changes, and its approvals, though a registration would not)."""
    issuer = M.issuer_of({'doc_class': x['doc_class'], 'item': x.get('item')}, authority)
    whys = [plain_reason(r.get('ar') or r.get('en') or '') for r in x['reasons']]
    whys = [w for w in whys if w]
    waiver = next((w for w in whys if 'مبرر الإعفاء' in w), None)
    local = not waiver and any('موضعي التأثير' in w for w in whys)          # GL.CAPP.024 §3.13: shown otherwise than in plasma
    why = waiver or ' '.join(whys)
    level = 'R' if required else x['level']
    if level in ('NA', 'NR'):
        word, note = 'exempt', why or 'لا تطلبه قواعد الهيئة في هذه الحالة.'
    elif level == 'O':
        word, note = 'optional', why or None
    elif waiver:                                           # exempt from a study: the item holds the exemption's justification,
        word, note = 'make', why                           # which Claude writes from the dossier's own data
    elif issuer['kind'] == 'company':
        ok, how = M.program_writes(x['req_id'])
        word, note = ('make', how) if ok else ('provide', ' '.join(t for t in (why, how) if t) or None)
    else:
        word, note = 'provide', why or None
    title = x['title'] if isinstance(x['title'], dict) else {'en': str(x['title'])}
    if waiver and level not in ('NA', 'NR'):
        title = {**title, 'ar': 'مبرر الإعفاء من الدراسة (في مكان: ' + (title.get('ar') or title.get('en') or '') + ')'}
    elif local and level not in ('NA', 'NR'):
        title = {**title, 'ar': 'إثبات تكافؤ المستحضر الموضعي (في مكان: ' + (title.get('ar') or title.get('en') or '') + ')'}
    return {'slot': x['slot_id'], 'req': x['req_id'], 'ctd': x['ctd'], 'module': x['module'], 'level': level,
            'title_ar': title.get('ar') or title.get('en') or '', 'title_en': title.get('en') or '',
            'word': word, 'from': issuer if word == 'provide' else None, 'note': note, 'item': x.get('item'),
            'key': hashlib.sha1(x['slot_id'].encode('utf-8')).hexdigest()[:10]}    # the page's uploads and Claude's checks name the item by it


def items_of(sheet):
    slots, meta, authority, notes = slots_of(sheet)
    return [item_of(x, authority) for x in slots], meta, authority, notes


def plain(name):
    return set(w for w in re.sub(r'[^a-z0-9\u0621-\u064a ]+', ' ', (name or '').lower()).split()
               if len(w) > 2 and w not in {'pharm', 'pharma', 'pharmaceutical', 'pharmaceuticals', 'company', 'international', 'for', 'and', 'the',
                                            'ltd', 'llc', 'egypt', 'sae', 'شركة', 'للأدوية', 'الدوائية'})


def finished_of(sheet):
    """The finished product's manufacturer the sheet names (the closing step's fallback when no paper names it: a new registration)."""
    makers = [m for m in sheet.get('manufacturers') or [] if (m.get('name') or '').strip()]
    return next((m['name'] for m in makers if m.get('role') == 'finished'), makers[0]['name'] if makers else '')


UNKNOWN_MAKER = 'مصنِّع غير مذكور'


def checks_of(sheet):
    """What the sheet itself says against itself, before any document: said to him with the list."""
    out = []
    makers = [m for m in sheet.get('manufacturers') or [] if (m.get('name') or '').strip()]
    finished = next((m['name'] for m in makers if m.get('role') == 'finished'), makers[0]['name'] if makers else '')
    owners = plain(sheet.get('applicant')) | plain(sheet.get('holder'))
    if sheet.get('registration') == 'local' and finished and owners and not (plain(finished) & owners):
        out.append(f'الورقة تقول «تصنيع محلي»، ومصنِّع المستحضر «{finished}» غير مقدِّم الطلب «{sheet.get("applicant") or sheet.get("holder")}». '
                   'إن كان يُصنع لحساب مقدِّم الطلب فهو «تصنيع لدى الغير (Toll)»، وتتغير بذلك بنود في القائمة: صحّح الورقة ثم أخبر Claude.')
    subs = [s for s in sheet.get('substances') or [] if (s.get('name') or '').strip()]
    if not any((s.get('maker') or '').strip() for s in subs):
        out.append('لم يُكتب مصنِّع أي مادة فعالة في الورقة؛ تُطلب شهادات المادة الفعالة من «مصنِّع المستحضر» حتى يُكتب مصنِّعها.')
    else:
        for s in subs:
            if not (s.get('maker') or '').strip():
                out.append(f'لم يُكتب مصنِّع «{s["name"].strip()}» في الورقة؛ تُطلب أوراق مصنِّعها حين يُكتب اسمه.')
    return out


def make_list(sheet, company=None, at=None, keep=None, variation=None):
    """The list for the sheet's case. variation: when the request is a variation, its own list as variations.list_of made it
    ({'items', 'meta', 'authority', 'notes', 'case'}), in place of the registration's."""
    sheet = unwrap(sheet)
    company = unwrap(company) if company else None
    if variation:
        items, meta, authority, notes = variation['items'], variation['meta'], variation['authority'], list(variation['notes'])
    else:
        items, meta, authority, notes = items_of(sheet)
    notes = checks_of(sheet) + notes
    counts = {w: sum(1 for i in items if i['word'] == w) for w in WORD_AR}
    if not company:
        notes.append('ورقة الشركة لم تُحفظ بعد: تُكتب مستندات الشركة حين تُحفظ، على ورقها الرسمي وباسم المفوَّض بالتوقيع.')
    kept = {'status': {}}
    if keep:                                               # made again: what was found on an item stays with it (its key is its slot's)
        old = unwrap(keep)
        now, was = {i['key']: i for i in items}, {i['key']: i for i in old.get('items') or []}
        changed = [k for k in now if k in was and (now[k]['word'], now[k]['title_ar']) != (was[k]['word'], was[k]['title_ar'])]
        kept = {'status': {k: v for k, v in (old.get('status') or {}).items() if k in now and k not in changed},     # a changed item is looked at anew
                'seen': old.get('seen') or {}, 'reads': old.get('reads') or []}
        added, gone = [i['ctd'] for k, i in now.items() if k not in was], [i['ctd'] for k, i in was.items() if k not in now]
        if added or gone or changed:
            show = lambda xs: '، '.join(xs[:8]) + ('…' if len(xs) > 8 else '')      # noqa: E731
            notes.append('تغيرت القائمة عن السابقة: ' + '؛ '.join(t for t in (
                f'أُضيف {len(added)} ({show(added)})' if added else '', f'خرج {len(gone)} ({show(gone)})' if gone else '',
                f'تغيّر المطلوب في {len(changed)} ({show([now[k]["ctd"] for k in changed])})، ويُفحص من جديد' if changed else '') if t) + '.')
    return {'sheet': sheet.get('id'), 'company': (company or {}).get('id'), 'made_at': at or datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
            'case': {'country': (sheet.get('country') or 'EG').upper(), 'authority': authority, 'pack': meta['id'], 'name': sheet.get('name'),
                     'product_class': sheet.get('product_class'), 'submission': sheet.get('submission'), 'registration': sheet.get('registration'),
                     'manufacturer': finished_of(sheet) or None, **({'variation': variation['case']} if variation else {})},
            'counts': counts, 'notes': notes, 'items': items, **kept}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('sheet')
    ap.add_argument('--company')
    ap.add_argument('--keep')
    ap.add_argument('--out')
    a = ap.parse_args(argv)
    sheet = json.loads(Path(a.sheet).read_text(encoding='utf-8'))
    company = json.loads(Path(a.company).read_text(encoding='utf-8')) if a.company else None
    keep = json.loads(Path(a.keep).read_text(encoding='utf-8')) if a.keep else None
    lst = make_list(sheet, company, keep=keep)
    text = json.dumps(lst, ensure_ascii=False, indent=1)
    if a.out:
        Path(a.out).write_text(text, encoding='utf-8')
    else:
        print(text)
    c = lst['counts']
    print(f"{len(lst['items'])} items: make {c['make']}, provide {c['provide']}, exempt {c['exempt']}, optional {c['optional']}", file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
