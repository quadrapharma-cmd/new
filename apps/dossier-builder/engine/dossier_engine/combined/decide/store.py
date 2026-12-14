"""Claude's decisions written into the dossier's decisions file (dossier.json), the same file a person's decisions go to: each
one checked before it is written, the file saved after each, so a stop keeps what was decided. What cannot be applied as given
is a ToolError: its message goes back to Claude, which corrects it."""
import copy
import re
import uuid

import pikepdf

from ..common import ranges
from ..fix import check_translation
from ..pdfedit import drawn_text, edit_page
from .brain import ToolError

CTD = re.compile(r'^[1-5](\.[0-9A-Z]+)*$')
SEVERITY = ('critical', 'major', 'minor')
KINDS = ('t', 'h', 's', 'p', 'b', 'rows')
PI_KEYS = {'SPC': ('spc', 'en'), 'PIL': ('pl', 'en'), 'OUTER': ('outer', 'en'), 'IMPACK': ('impack', 'en'), 'PIL_AR': ('pl', 'ar')}
REGISTRATION = ('local', 'toll', 'f-toll', 'under-license', 'imported-finished', 'imported-bulk')      # the EG envelope's DTD
MARKETING = ('local', 'tender', 'export', 'hospital')
PI_FILE = 'decisions/pi-content.json'
LEAF_FILE = re.compile(r'^[a-z0-9][a-z0-9-]{0,60}\.pdf$')


def glossary(x):
    """The program's glossary in its Arabic texts: a CTD module is «Module N» in Latin letters, never «الوحدة N»."""
    if isinstance(x, str):
        return re.sub(r'الوحدة ([1-5])(?![0-9])', r'Module \1', x).strip()
    if isinstance(x, list):
        return [glossary(v) for v in x]
    if isinstance(x, dict):
        return {k: glossary(v) for k, v in x.items()}
    return x


def text(a, key, most=4000, need=True):
    v = a.get(key)
    if v is None or (isinstance(v, str) and not v.strip()):
        if need:
            raise ToolError(f'«{key}» is missing.')
        return ''
    if not isinstance(v, str):
        raise ToolError(f'«{key}» must be text.')
    if len(v) > most:
        raise ToolError(f'«{key}» is longer than {most} characters.')
    return v.strip()


def rows_of(a, key, width, most=60):
    rows = a.get(key)
    if not isinstance(rows, list) or not rows:
        raise ToolError(f'«{key}» must be a list of rows.')
    if len(rows) > most:
        raise ToolError(f'At most {most} rows.')
    def cell(c):
        return isinstance(c, str) or (isinstance(c, list) and c and all(isinstance(x, str) for x in c))
    for r in rows:
        if not isinstance(r, list) or len(r) != width or not all(cell(c) for c in r):
            raise ToolError(f'Each row of «{key}» is a list of {width} cells, each a text or a list of lines; this one is not: {r!r}'[:400])
    return [[c.strip() if isinstance(c, str) else [x.strip() for x in c] for c in r] for r in rows]


def path_of(p):
    p = (p or '').strip().strip('/')
    if not p or '..' in p.split('/') or '\\' in p or re.search(r'[:*?"<>|\x00-\x1f]', p):
        raise ToolError(f'«{p}» is not a usable path in the CTD folder.')
    if not re.match(r'^Module [1-5]\b', p):
        raise ToolError('A path starts with its module folder, e.g. «Module 3/3.2.P …/…pdf» (see the paths of the documents).')
    if not p.lower().endswith('.pdf'):
        p += '.pdf'
    if len(p) > 230:
        raise ToolError('The path is longer than 230 characters: shorten the title in it.')
    return p


BIO_TYPES = {'vaccine', 'plasma_derived', 'recombinant', 'biosimilar', 'other'}
BIO_PATHWAYS = {'normal', 'fast_track', 'reliance_1', 'reliance_2'}


def bio_submission(pc):
    """EDA's eCTD submission type of a biological product's application (the EG submission types, TG pp.69–71), or None."""
    if not pc or pc.get('class') != 'biological':
        return None
    if pc.get('bio_type') == 'biosimilar':
        return 'maa-bios'
    return {'fast_track': 'maa-ft', 'reliance_1': 'maa-rl1', 'reliance_2': 'maa-rl2'}.get(pc.get('pathway'), 'maa-nt')


REQUESTS = ('new', 'renewal')


def submission_of(request, pc):
    """EDA's eCTD submission type (TG v1/2026 Annex 6, pp.59–65): «renewal» for the renewal of a registration (§4.3, p.37;
    pharmaceuticals p.61 and biologicals p.64 alike), else a marketing authorisation application, a biological's by its pathway."""
    return 'renewal' if request == 'renewal' else (bio_submission(pc) or 'maa')


class Store:
    def __init__(self, w, case):
        self.w = w
        self.case = case
        self.d = copy.deepcopy(w.decisions())
        for k, v in (('names', {}), ('plan', []), ('notes', {}), ('fixes', []), ('findings', []), ('report', {}), ('ectd', {})):
            self.d.setdefault(k, v)
        self.d.setdefault('claude', {'tasks': {}})

    def save(self):
        self.w.save('dossier.json', self.d)

    def add_row(self, where, key, row):
        """A row added to one of the report's lists once: a task made again (after a stop) does not add it twice."""
        rows = where.setdefault(key, [])
        if row in rows:
            return 'Already recorded.'
        rows.append(row)
        self.save()
        return 'Recorded.'

    def docs(self):
        return {d['path']: d for d in (self.w.load('plan.json', {}) or {}).get('docs', [])}

    def doc(self, path):
        d = self.docs().get((path or '').strip())
        if not d:
            raise ToolError(f'«{path}» is not a document of the plan; give its path exactly as the document list shows it.')
        return d

    def kept_pages(self, spec):
        pages = self.case.check_pages(spec, most=None)
        out = [p for p in pages if p not in self.case.kept]
        if out:
            raise ToolError(f'Pages {ranges(out)} are in a block received twice and were left out; they cannot be placed.')
        return pages

    # -- 1. the documents
    def place(self, a):
        pages = self.kept_pages(a.get('pages'))
        path = path_of(a.get('path'))
        ctd = text(a, 'ctd', 20)
        if not CTD.match(ctd):
            raise ToolError(f'«{ctd}» is not a CTD number (e.g. 3.2.S.2.3, 5.3.5.1, 1.3.2).')
        e = {'pages': ranges(pages).replace('–', '-'), 'path': path, 'ctd': ctd, 'title': text(a, 'title', 200)}
        self.d['plan'].append(e)
        if a.get('note'):
            self.d['notes'][path] = text(a, 'note', 500)
        self.save()
        return f"Recorded: pages {e['pages']} → «{path}» ({ctd})."

    def leave_out(self, a):
        pages = self.kept_pages(a.get('pages'))
        e = {'pages': ranges(pages).replace('–', '-'), 'drop': text(a, 'why', 300)}
        self.d['plan'].append(e)
        self.save()
        return f"Recorded: pages {e['pages']} left out ({e['drop']})."

    def note(self, a):
        path = path_of(a.get('path'))
        if path not in self.docs() and not any(e.get('path') == path for e in self.d['plan']):
            raise ToolError(f'«{path}» is not a document of the plan.')
        self.d['notes'][path] = text(a, 'note', 500)
        self.save()
        return 'Recorded.'

    def names(self, a):
        subst = a.get('substances') or {}
        if not isinstance(subst, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in subst.items()):
            raise ToolError('«substances» maps each drug substance block\'s bookmark title to its short name.')
        tops = {o['title'] for o in (self.w.load('read/outline.json', []) or []) if o['level'] == 0}
        bad = [k for k in subst if k not in tops]
        if bad:
            raise ToolError(f"Not top-level bookmarks: {bad}. They are: {sorted(tops)}")
        n = self.d['names']
        if subst:
            n['substances'] = {k: v.strip() for k, v in subst.items()}
        if a.get('product'):
            n['product'] = text(a, 'product', 120)
        self.save()
        folders = [f'«Module 3/3.2.S {v}/…»' for v in n.get('substances', {}).values()]
        if n.get('product'):
            folders.append(f"«Module 3/3.2.P {n['product']}/…»")
        return ('Recorded. When the cut is made again the documents go under ' + ', '.join(folders)
                + ': use these folders in the paths you give.')

    # -- 2. the product and Module 1
    def envelope(self, a):
        reg, mkt = text(a, 'registration', 40), text(a, 'marketing', 40)
        if reg not in REGISTRATION:
            raise ToolError(f'registration is one of {REGISTRATION}.')
        if mkt not in MARKETING:
            raise ToolError(f'marketing is one of {MARKETING}.')
        inn = a.get('inn')
        if not isinstance(inn, list) or not inn or not all(isinstance(x, str) and x.strip() for x in inn):
            raise ToolError('«inn» is the list of the active substances.')
        req = self.request(a)
        e = self.d['ectd'].setdefault('envelope', {})
        e.setdefault('identifier', str(uuid.uuid4()))
        e.update({'submission_type': submission_of(req, self.d['ectd'].get('product_class')), 'tracking': e.get('tracking', ''),
                  'unit': 'initial', 'sequence': '0000', 'related': '0000',
                  'applicant': text(a, 'applicant', 200), 'invented_name': text(a, 'invented_name', 200), 'registration': reg,
                  'marketing': mkt, 'inn': [x.strip() for x in inn], 'description': text(a, 'description', 400)})
        self.save()
        return 'Recorded.' + (' The submission is a renewal of the registration (submission type «renewal»).' if req == 'renewal' else '')

    def request(self, a):
        """The request: «new» (a registration) or «renewal» (the renewal of a registration). The owner's word when he said it
        (intake.json «submission», from his product sheet) and nothing said against it; else what the dossier shows; else new."""
        said = str((self.w.load('intake.json', {}) or {}).get('submission') or '').strip()
        said = said if said in REQUESTS else ''
        got = str(a.get('submission') or '').strip()
        if got and got not in REQUESTS:
            raise ToolError(f'«submission» is one of {REQUESTS}: «new» for a registration, «renewal» for the renewal of one.')
        if said and got and got != said:
            raise ToolError(f'The owner said the request is «{said}» (WHAT THE OWNER SAID): «submission» is his word, not «{got}».')
        return said or got or 'new'

    def product_class(self, a):
        """A human pharmaceutical, or a biological product with its kind, pathway and the facts its Module 1 turns on (EDREX.GL.Bioinn.004
        v5): dossier.json → ectd.product_class; a biological dossier is built on the biological products pack, and its eCTD submission
        type is EDA's for biologicals (maa-nt, maa-ft, maa-rl1, maa-rl2, maa-bios)."""
        E = self.d['ectd']
        cls = (a.get('class') or '').strip()
        if cls not in ('human', 'biological'):
            raise ToolError('«class» is «human» or «biological».')
        if cls == 'human':
            E['product_class'] = {'class': 'human'}
        else:
            kind, path = (a.get('bio_type') or '').strip(), (a.get('pathway') or 'normal').strip()
            if kind not in BIO_TYPES:
                raise ToolError(f'«bio_type» is one of {sorted(BIO_TYPES)}.')
            if path not in BIO_PATHWAYS:
                raise ToolError(f'«pathway» is one of {sorted(BIO_PATHWAYS)}.')
            facts = {}
            for k in ('solvent', 'albumin_stabilizer', 'plasma_supplier_approved', 'ar_insert_exempt'):
                if a.get(k) not in (None, True, False):
                    raise ToolError(f'«{k}» is true or false.')
                facts[k] = a.get(k)
            E['product_class'] = {'class': 'biological', 'bio_type': kind, 'pathway': path,
                                  'evidence': text(a, 'evidence', 400), **{k: v for k, v in facts.items() if v is not None}}
        env = E.get('envelope')
        if env:                                                 # the request stays as it was recorded: a renewal remains one
            env['submission_type'] = submission_of('renewal' if env.get('submission_type') == 'renewal' else 'new', E['product_class'])
        self.save()
        return 'Recorded.'

    def product(self, a):
        E = self.d['ectd']
        subst = a.get('substances')
        if not isinstance(subst, list) or not subst:
            raise ToolError('«substances»: one item for each drug substance: {name, folder, substance, manufacturer}.')
        sd = {}
        for s in subst:
            if not isinstance(s, dict):
                raise ToolError('Each substance is {name, folder, substance, manufacturer}.')
            name, folder = text(s, 'name', 120), text(s, 'folder', 60)
            if not re.fullmatch(r'[a-z0-9][a-z0-9-]*', folder):
                raise ToolError(f'A folder name is lower case letters, digits and hyphens: «{folder}».')
            if not (s.get('manufacturer') or '').strip():          # his run of 29/11: every substance took the product's maker
                raise ToolError(f'«{name}»: its «manufacturer» — the drug substance\'s own (name, city, country), as its certificate of '
                                'analysis, DMF, CEP or GMP certificate names it.')
            sd[name] = {'folder': folder, 'substance': text(s, 'substance', 120).lower(), 'manufacturer': text(s, 'manufacturer', 200)}
        names = set((self.d['names'].get('substances') or {}).values())
        if names and set(sd) != names:
            raise ToolError(f'The substances are named as in set_names: {sorted(names)}.')
        for k in ('product_folder', 'indication_folder'):
            if not re.fullmatch(r'[a-z0-9][a-z0-9-]*', text(a, k, 40)):
                raise ToolError(f'«{k}» is lower case letters, digits and hyphens.')
        manuf = text(a, 'manufacturer', 200).lower()
        E.update({'manufacturer': manuf, 'indication': text(a, 'indication', 200).lower(), 'substances': sd,
                  'product': {'product-name': text(a, 'product_name', 200).lower(), 'dosageform': text(a, 'dosage_form', 80).lower(),
                              'manufacturer': manuf},
                  'product_folder': a['product_folder'].strip(), 'indication_folder': a['indication_folder'].strip(),
                  'excipient': (a.get('excipient') or 'all excipients').strip()})
        self.save()
        return 'Recorded.'

    def materials(self, a):
        """The product's materials as the dossier gives them: {substances: {name: {atypical, evidence}}, excipients: [{name, standard,
        function, novel, origin, pages}]} in dossier.json → ectd.materials; the program classifies and applies the rules (materials.py)."""
        E = self.d['ectd']
        subst, ex = a.get('substances'), a.get('excipients')
        if not isinstance(subst, list) or not isinstance(ex, list):
            raise ToolError('«substances» and «excipients» are lists (an empty list when the dossier gives none).')
        names = set(E.get('substances') or {})
        sd = {}
        for s in subst:
            if not isinstance(s, dict):
                raise ToolError('Each substance is {name, atypical, evidence}.')
            name = text(s, 'name', 120)
            if names and name not in names:
                raise ToolError(f'«{name}» is not a substance of set_product: {sorted(names)}.')
            at = (s.get('atypical') or '').strip()
            if at not in ('', 'eda', 'candidate'):
                raise ToolError(f'«{name}»: atypical is «eda», «candidate» or «».')
            ev = text(s, 'evidence', 400, need=bool(at))
            sd[name] = {'atypical': at, 'evidence': ev}
        out = []
        for e in ex:
            if not isinstance(e, dict):
                raise ToolError('Each excipient is {name, standard, function, novel, origin, pages}.')
            origin = (e.get('origin') or '').strip().lower()
            if origin not in ('', 'animal', 'human', 'vegetable', 'synthetic', 'mineral', 'microbial'):
                raise ToolError(f'«{e.get("name")}»: origin is animal, human, vegetable, synthetic, mineral, microbial or «».')
            if e.get('novel') not in (None, True, False):
                raise ToolError(f'«{e.get("name")}»: novel is true or false.')
            out.append({'name': text(e, 'name', 120), 'standard': text(e, 'standard', 80, need=False), 'function': text(e, 'function', 80, need=False),
                        'novel': e.get('novel'), 'origin': origin, 'pages': text(e, 'pages', 80, need=False)})
        E['materials'] = {'substances': sd, 'excipients': out}
        self.save()
        return 'Recorded.'

    def cover(self, a):
        content = a.get('content')
        if not isinstance(content, list) or not all(isinstance(x, str) for x in content):
            raise ToolError('«content» is a list of lines, one for each module.')
        self.d['ectd']['cover'] = {'subject_html': text(a, 'subject_html', 600), 'opening': text(a, 'opening', 600),
                                   'product': rows_of(a, 'product', 2, 12), 'content': [x.strip() for x in content]}
        self.save()
        return 'Recorded.'

    def card(self, a):
        self.d['report']['product_card'] = glossary(rows_of(a, 'rows', 3, 30))
        self.save()
        return 'Recorded.'

    def eg_m1(self, a):
        self.d['report']['eg_m1_intro'] = glossary(text(a, 'intro', 600))
        self.d['report']['eg_m1_needs'] = glossary(rows_of(a, 'rows', 3, 40))
        self.save()
        return 'Recorded.'

    def titles(self, a):
        for k in ('title', 'subtitle', 'ectd_title', 'ectd_subtitle'):
            self.d['report'][k] = glossary(text(a, k, 200))
        self.save()
        return 'Recorded.'

    def to_confirm(self, a):
        row = glossary([text(a, 'item', 200), text(a, 'value', 400), text(a, 'why', 400)])
        opts = a.get('options')
        if opts is not None:                              # the values the dossier gives, each where: the owner's choices in the page
            if not isinstance(opts, list) or len(opts) > 6 or not all(isinstance(o, dict) and isinstance(o.get('value'), str) and o['value'].strip()
                                                                     for o in opts):
                raise ToolError('«options» is a list of at most 6 objects {value, where}, each value a text.')
            got = [{'value': glossary(o['value'].strip()[:300]), 'where': glossary(str(o.get('where') or '').strip()[:200])} for o in opts]
            if got:
                self.d['report'].setdefault('choices', {})[row[0]] = got
        rows = self.d['report'].setdefault('to_confirm', [])
        for i, r in enumerate(rows):                      # one row an item (the page's question is the item's): the owner's answer,
            if isinstance(r, list) and r and r[0] == row[0] and r != row:      # applied, takes the place of the value recorded first
                rows[i] = row
                self.save()
                return 'Recorded: it takes the place of the value recorded for this item before.'
        said = self.add_row(self.d['report'], 'to_confirm', row)
        if said == 'Already recorded.' and opts:
            self.save()                                   # the same value again, its choices given now
        return said

    def gap(self, a):
        return self.add_row(self.d['report'], 'company_gaps', glossary([text(a, 'item', 300), text(a, 'where', 300), text(a, 'who', 100)]))

    # -- 3. the product information
    def pi_content(self):
        return self.w.load(PI_FILE, {}) or {}

    def write_pi(self, a):
        key = text(a, 'key', 10)
        if key not in PI_KEYS:
            raise ToolError(f'«key» is one of {list(PI_KEYS)}.')
        blocks = a.get('blocks')
        if not isinstance(blocks, list) or not blocks:
            raise ToolError('«blocks» is the list of the document\'s blocks.')
        for i, b in enumerate(blocks):
            if not isinstance(b, dict) or len(b) != 1 or next(iter(b)) not in KINDS:
                raise ToolError(f'Block {i}: one key of {KINDS}: {b!r}'[:300])
            k, v = next(iter(b.items()))
            if k == 'rows':
                if not isinstance(v, list) or not all(isinstance(r, list) and len(r) == 2 and all(isinstance(c, str) for c in r) for r in v):
                    raise ToolError(f'Block {i}: «rows» is a list of [name, value] pairs.')
            elif not isinstance(v, str) or not v.strip():
                raise ToolError(f'Block {i}: its text is empty.')
        content = self.pi_content()
        typ, lang = PI_KEYS[key]
        note = ''
        if key == 'PIL_AR':
            if 'PIL' not in content:
                raise ToolError('Write the English leaflet (PIL) first: the Arabic one is checked against it.')
            bad = check_translation(content['PIL'], blocks)
            if bad:
                raise ToolError('The Arabic leaflet does not match the English one block by block:\n' + '\n'.join(bad[:15]))
        elif key == 'PIL' and 'PIL_AR' in content and check_translation(blocks, content['PIL_AR']):
            note = ' The Arabic leaflet no longer matches it: write PIL_AR again.'
        content[key] = blocks
        self.w.save(PI_FILE, content)
        pi = self.d.setdefault('pi', {'content': PI_FILE, 'documents': []})
        pi['content'] = PI_FILE
        pi['documents'] = [x for x in pi.get('documents', []) if x.get('blocks') != key]
        doc = {'type': typ, 'lang': lang, 'blocks': key, 'file': f'{typ}-{lang}', 'title': text(a, 'title', 200),
               'ectd_title': text(a, 'ectd_title', 200)}
        if key == 'PIL_AR':
            doc['check_against'] = 'PIL'
        pi['documents'].append(doc)
        order = list(PI_KEYS)
        pi['documents'].sort(key=lambda x: order.index(x['blocks']))
        for k in ('header', 'creator', 'creator_ar'):
            if a.get(k):
                pi[k] = text(a, k, 300)
        self.save()
        return f'Recorded: {key}, {len(blocks)} blocks.' + note

    def pi_change(self, a):
        row = [text(a, 'where', 200), text(a, 'old', 600), text(a, 'new', 600), text(a, 'source', 300)]
        rows = self.d['report'].setdefault('pi_changes', [])
        same = [i for i, r in enumerate(rows) if isinstance(r, list) and r[:2] == row[:2]]      # this text of the company's, at this place
        if row[1] == row[2]:                              # the company's text stands again (the owner's answer): the change is taken back
            if not same:
                raise ToolError('«old» and «new» are the same text, and no change of it is recorded at this place: nothing to take back.')
            for i in reversed(same):
                del rows[i]
            self.save()
            return 'Recorded: the change is taken back, the company\'s text stands.'
        if same and rows[same[0]] != row:                 # one change a text: written otherwise now, it takes the earlier one's place
            rows[same[0]] = row
            self.save()
            return 'Recorded: it takes the place of the change recorded for this text before.'
        return self.add_row(self.d['report'], 'pi_changes', row)

    def fix_in_pdf(self, a):
        d = self.doc(a.get('doc'))
        page = a.get('page')
        if not isinstance(page, int) or not 1 <= page <= len(d['pages']):
            raise ToolError(f"«page» is the page within the document: 1–{len(d['pages'])}.")
        old, new = text(a, 'old', 200), (a.get('new') or '')
        folder = self.w.ctd / (self.d.get('ctd_folder') or 'CTD')
        src = folder / d['path']
        if not src.exists():
            raise ToolError('The CTD folder is not built yet.')
        with pikepdf.open(src) as pdf:
            try:
                edit_page(pdf, page - 1, [(old, new)])
            except ValueError as e:
                drawn = drawn_text(pdf, page - 1)
                raise ToolError(f'{e}\nThe page\'s text as the PDF draws it (the phrase must be found in it exactly once):\n{drawn[:2500]}')
        for f in self.d['fixes']:
            if f['doc'] == d['path'] and f['page'] == page:
                if [old, new] in f['edits']:
                    return 'Already recorded.'
                f['edits'].append([old, new])
                break
        else:
            self.d['fixes'].append({'doc': d['path'], 'page': page, 'edits': [[old, new]], 'note': text(a, 'note', 300)})
        self.save()
        return 'Recorded: the correction applies (characters deleted only).'

    def translation_note(self, a):
        return self.add_row(self.d['report'], 'translation_notes', glossary(text(a, 'text', 600)))

    # -- 4. the reviewer's findings
    def finding(self, a):
        sev = text(a, 'severity', 10)
        if sev not in SEVERITY:
            raise ToolError(f'severity is one of {SEVERITY}.')
        t = glossary(text(a, 'text', 1500))
        for f in self.d['findings']:
            if f.get('text') == t:                        # the same finding again: what changed of it (its action, once the owner
                now = glossary({'severity': sev, 'where': text(a, 'where', 600), 'action': text(a, 'action', 800)})     # has decided)
                if f.get('rule') != 'reviewer' or all(f.get(k) == v for k, v in now.items()):
                    return 'Already recorded.'
                f.update(now)
                self.save()
                return 'Recorded: the finding stands with this severity, place and action now.'
        n = sum(1 for f in self.d['findings'] if f.get('rule') == 'reviewer')
        self.d['findings'].append(glossary({'rule': 'reviewer', 'order': 20 + 10 * n, 'severity': sev, 'text': t,
                                            'where': text(a, 'where', 600), 'action': text(a, 'action', 800)}))
        self.save()
        return 'Recorded.'

    # -- 5. the eCTD
    def leaf(self, a):
        d = self.doc(a.get('doc'))
        o = {}
        if a.get('file'):
            f = text(a, 'file', 70)
            if not LEAF_FILE.match(f):
                raise ToolError('A file name is lower case letters, digits and hyphens, ending in .pdf, at most 64 characters.')
            o['file'] = f
        if a.get('folder'):
            f = text(a, 'folder', 180).strip('/')
            if not re.fullmatch(r'm[1-5](/[a-z0-9][a-z0-9-]*)+', f):
                raise ToolError('A folder is the sequence\'s path, e.g. «m3/32-body-data/32s-drug-sub/name-maker/32s2-manuf».')
            o['folder'] = f
        if a.get('title'):
            o['title'] = text(a, 'title', 250)
        if not o:
            raise ToolError('Give a new file name, folder or title.')
        self.d['ectd'].setdefault('leaves', {}).setdefault(d['path'], {}).update(o)
        self.save()
        return 'Recorded.'

    def ectd_out(self, a):
        d = self.doc(a.get('doc'))
        self.d['ectd'].setdefault('left_out', {})[d['path']] = glossary(text(a, 'why', 400))
        keep = self.d['ectd'].setdefault('keep_in', [])
        if d['path'] in keep:
            keep.remove(d['path'])
        self.save()
        return 'Recorded.'

    def ectd_in(self, a):
        d = self.doc(a.get('doc'))
        keep = self.d['ectd'].setdefault('keep_in', [])
        if d['path'] not in keep:
            keep.append(d['path'])
        (self.d['ectd'].get('left_out') or {}).pop(d['path'], None)
        self.save()
        return 'Recorded.'

    def m1(self, a):
        d = self.doc(a.get('doc'))
        o = {'from': d['path']}
        if a.get('title'):
            o['title'] = text(a, 'title', 250)
        if a.get('pages'):
            pages = self.case.check_pages(a['pages'], most=None)
            out = [p for p in pages if p not in d['pages']]
            if out:
                raise ToolError(f"Pages {ranges(out)} are not in that document (its pages: {ranges(d['pages'])}).")
            o['keep'] = ','.join(map(str, pages))
        node = str(a.get('node') or '').strip()
        if node:                                         # its own EG node: a reference product's leaflet, one approved before…
            from ..ectd import PROFILE_EG, m1_place_refused
            from ...writers.ectd32 import Profile32
            if a.get('skip'):
                raise ToolError('Give a node or skip, not both.')
            if not d['path'].startswith('Module 1 - EG layout'):
                raise ToolError('A node is given to a document of a Module 1 received in Egypt\'s own layout.')
            why = m1_place_refused(Profile32(PROFILE_EG), node)
            if why:
                raise ToolError(why)
            o['node'], o['skip'] = node, False
        if 'skip' in a and not node:
            o['skip'] = bool(a['skip'])                  # false: back in the sequence (a skip given before is taken back)
        if len(o) == 1:
            raise ToolError('Give a title, the pages to keep, a node, or skip.')
        m1 = self.d['ectd'].setdefault('m1', [])
        for x in m1:
            if x.get('from') == d['path']:
                x.update(o)
                break
        else:
            m1.append(o)
        self.save()
        return 'Recorded.'
