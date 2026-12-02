"""Step 3 of the new way (his words of 2/12: «٣ ديه انت تعملها و تقول لليوزر جهز دول او اديني الملفات افحصها و ابلغك بجاهزيه
المستندات»): the authority's list for the case written in his product sheet (sheet/index.html, sheets/<id>), from the program's
own rules — the same resolver and packs the whole program uses. Each item says who prepares it: Claude writes it (a company
document the program has a template or a generator for), it is to be provided and by whom (the company, a drug substance's maker,
the authority, another party), it is not required in this case and why, or it is optional.

    python3 sheet/requirements.py SHEET.json [--company COMPANY.json] [--out LIST.json]

SHEET.json and COMPANY.json are the documents as the page saves them (an ArtifactData read, with or without its {id, data}
wrapping). The list is written for the page's `lists/<sheet id>` document; the page shows it in its third tab."""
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
from dossier_engine.profile import Api, Profile, ProfileError  # noqa: E402
from dossier_engine.resolver import resolve  # noqa: E402

import model as M  # noqa: E402   desk/model.py: who issues an item, whether the program writes it (one rule for the whole program)

ACTIVITY = {'new': 'new', 'renewal': 're_registration', 'sample': 'new'}        # the sheet's words → the authority's rules' words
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


def route_of(form):
    """The route and the facts the equivalence rules turn on (EDA GL.CAPP.024 §2.2, §3.13), from the dosage form as written: an
    aqueous solution — and a powder for a solution — is exempt from an equivalence study; a locally acting product that is not a
    solution is not. {admin_route, aqueous_solution, local_action}."""
    f = (form or '').lower()
    has = lambda *ws: any(w in f for w in ws)         # noqa: E731
    route = ('parenteral' if has('inject', 'infusion', 'parenteral', 'حقن') else 'ophthalmic' if has('eye', 'ophthalm', 'عين')
             else 'otic' if has('ear ', 'ear,', 'otic', 'أذن') else 'nasal' if has('nasal', 'أنف') else 'inhalation' if has('inhal', 'nebul', 'استنشاق')
             else 'rectal_vaginal' if has('suppositor', 'rectal', 'vaginal', 'لبوس', 'مهبل') else
             'topical' if has('cream', 'ointment', 'gel', 'lotion', 'cutaneous', 'topical', 'كريم', 'مرهم', 'جل') else 'oral')
    solution = has('solution', 'syrup', 'محلول', 'شراب') and not has('suspension', 'emulsion', 'معلق', 'مستحلب')
    local = route in ('topical', 'ophthalmic', 'otic', 'nasal', 'rectal_vaginal') and not has('transdermal', 'لاصق')
    return {'admin_route': route, 'aqueous_solution': solution, 'local_action': local}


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
    apis = [Api(name=s['name'].strip(), manufacturer=(s.get('maker') or '').strip() or finished or 'غير مذكور')
            for s in sheet.get('substances') or [] if (s.get('name') or '').strip()]
    extra = {}
    if bio:
        extra = {'bio_type': 'vaccine' if cls == 'vaccine' else 'other', 'bio_pathway': 'normal'}
    licence = LICENCE.get(reg, 'own')
    if not pack.egypt:
        licence = 'own'
    prof = Profile(licence=licence, origin='imported' if licence.startswith('imported') else 'local', activity=ACTIVITY.get(sub, 'new'),
                   biological=bio, apis=apis, extra=extra, **route_of(sheet.get('dosage_form')))
    return prof, pack, meta, notes


def items_of(sheet):
    prof, pack, meta, notes = case_of(sheet)
    try:
        slots = resolve(prof, pack)
    except ProfileError as ex:                             # the case as written does not fit the authority's own checks: the list
        notes.append('بيانات الورقة لا تكفي لبعض قواعد الهيئة (' + '؛ '.join(p['ar'] for p in ex.problems) + ')؛ القائمة مبنية بلا هذا الفحص.')
        slots = resolve(prof, pack, validate=False)       # all the same, and the reason said
    au = pack.authority.get('name') if isinstance(pack.authority.get('name'), dict) else {}
    authority = au.get('ar') or au.get('en')
    out = []
    for s in slots:
        x = s.to_dict()
        issuer = M.issuer_of({'doc_class': x['doc_class'], 'item': x.get('item')}, authority)
        whys = [plain_reason(r.get('ar') or r.get('en') or '') for r in x['reasons']]
        whys = [w for w in whys if w]
        waiver = next((w for w in whys if 'مبرر الإعفاء' in w), None)
        why = waiver or ' '.join(whys)
        if x['level'] in ('NA', 'NR'):
            word, note = 'exempt', why or 'لا تطلبه قواعد الهيئة في هذه الحالة.'
        elif x['level'] == 'O':
            word, note = 'optional', why or None
        elif waiver:                                           # exempt from a study: the item holds the exemption's justification,
            word, note = 'make', why                           # which Claude writes from the dossier's own data
        elif issuer['kind'] == 'company':
            ok, how = M.program_writes(x['req_id'])
            word, note = ('make', how) if ok else ('provide', ' '.join(t for t in (why, how) if t) or None)
        else:
            word, note = 'provide', why or None
        title = x['title'] if isinstance(x['title'], dict) else {'en': str(x['title'])}
        if waiver and x['level'] not in ('NA', 'NR'):
            title = {**title, 'ar': 'مبرر الإعفاء من الدراسة (في مكان: ' + (title.get('ar') or title.get('en') or '') + ')'}
        out.append({'slot': x['slot_id'], 'req': x['req_id'], 'ctd': x['ctd'], 'module': x['module'], 'level': x['level'],
                    'title_ar': title.get('ar') or title.get('en') or '', 'title_en': title.get('en') or '',
                    'word': word, 'from': issuer if word == 'provide' else None, 'note': note, 'item': x.get('item'),
                    'key': hashlib.sha1(x['slot_id'].encode('utf-8')).hexdigest()[:10]})    # the page's uploads and Claude's checks name the item by it
    return out, meta, authority, notes


def plain(name):
    return set(w for w in re.sub(r'[^a-z0-9\u0621-\u064a ]+', ' ', (name or '').lower()).split()
               if len(w) > 2 and w not in {'pharm', 'pharma', 'pharmaceutical', 'pharmaceuticals', 'company', 'international', 'for', 'and', 'the',
                                            'ltd', 'llc', 'egypt', 'sae', 'شركة', 'للأدوية', 'الدوائية'})


def checks_of(sheet):
    """What the sheet itself says against itself, before any document: said to him with the list."""
    out = []
    makers = [m for m in sheet.get('manufacturers') or [] if (m.get('name') or '').strip()]
    finished = next((m['name'] for m in makers if m.get('role') == 'finished'), makers[0]['name'] if makers else '')
    owners = plain(sheet.get('applicant')) | plain(sheet.get('holder'))
    if sheet.get('registration') == 'local' and finished and owners and not (plain(finished) & owners):
        out.append(f'الورقة تقول «تصنيع محلي»، ومصنِّع المستحضر «{finished}» غير مقدِّم الطلب «{sheet.get("applicant") or sheet.get("holder")}». '
                   'إن كان يُصنع لحساب مقدِّم الطلب فهو «تصنيع لدى الغير (Toll)»، وتتغير بذلك بنود في القائمة: صحّح الورقة ثم أخبر Claude.')
    if not any((s.get('maker') or '').strip() for s in sheet.get('substances') or []):
        out.append('لم يُكتب مصنِّع أي مادة فعالة في الورقة؛ تُطلب شهادات المادة الفعالة من «مصنِّع المستحضر» حتى يُكتب مصنِّعها.')
    return out


def make_list(sheet, company=None, at=None):
    sheet = unwrap(sheet)
    company = unwrap(company) if company else None
    items, meta, authority, notes = items_of(sheet)
    notes = checks_of(sheet) + notes
    counts = {w: sum(1 for i in items if i['word'] == w) for w in WORD_AR}
    if not company:
        notes.append('ورقة الشركة لم تُحفظ بعد: تُكتب مستندات الشركة حين تُحفظ، على ورقها الرسمي وباسم المفوَّض بالتوقيع.')
    return {'sheet': sheet.get('id'), 'company': (company or {}).get('id'), 'made_at': at or datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
            'case': {'country': (sheet.get('country') or 'EG').upper(), 'authority': authority, 'pack': meta['id'], 'name': sheet.get('name'),
                     'product_class': sheet.get('product_class'), 'submission': sheet.get('submission'), 'registration': sheet.get('registration')},
            'counts': counts, 'notes': notes, 'items': items, 'status': {}}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('sheet')
    ap.add_argument('--company')
    ap.add_argument('--out')
    a = ap.parse_args(argv)
    sheet = json.loads(Path(a.sheet).read_text(encoding='utf-8'))
    company = json.loads(Path(a.company).read_text(encoding='utf-8')) if a.company else None
    lst = make_list(sheet, company)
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
