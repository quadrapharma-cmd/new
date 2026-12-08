"""The route of administration, and the facts the rules turn on, read from the dosage form as written: one reading for the whole
program — the product sheet's list at the start of a new file, and the case of a dossier the desk builds (its board and its review).
Without it the case kept the profile's defaults, an oral tablet: a vaccine for injection was asked for its dissolution,
disintegration, friability and water content (a real dossier, 7/12)."""
import re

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


def specifics_of(form, solvent=False):
    """What the dosage form says of the product that the rules turn on (Profile.dosage_specifics): a product for injection or
    infusion is sterile; a powder for injection given with its solvent is said so; a ready suspension is a suspension — a powder,
    granules or a dry syrup made up into one are solid until then. `solvent`: the dossier says a solvent comes with it."""
    ws = words_of(form)
    has = lambda *ns: any(w.startswith(n[:-1]) if n.endswith('*') else w == n for n in ns for w in ws)     # noqa: E731
    out = []
    if route_of(form)['admin_route'] == 'parenteral':
        out.append('sterile')
        if has('powder*', 'lyophil*', 'lyophyl*', 'مسحوق*', 'بودر*') and (solvent or has('solvent*', 'diluent*', 'مذيب*')):
            out.append('powder_inj_with_solvent')
    if has('suspension*', 'معلق*') and not has('powder*', 'granul*', 'dry', 'مسحوق*', 'بودر*', 'حبيب*', 'جاف*'):
        out.append('suspension')
    return out
