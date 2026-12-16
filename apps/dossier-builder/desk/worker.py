#!/usr/bin/env python3
"""The eBOX desk's worker helper: one dossier's progress kept beside its work folder, and the patch a desk session sends to
the dossier's document in the desk page (apps/dossier-builder/desk/WORKER.md says when).

  python3 desk/worker.py start   <work> <session id> [--private]   the session took the dossier (--private: see below)
  python3 desk/worker.py stage   <work> <stage> [<source folder>]  one stage of the program run and recorded (read: the source)
  python3 desk/worker.py mark    <work> <stage> <state> [<note>]   a stage's state set by the session (the decide stage, a stop)
  python3 desk/worker.py status  <work> <status> [<headline>]
  python3 desk/worker.py need    <work> <text>                     what the owner must give or decide
  python3 desk/worker.py drop    <work> '<first words>'            a need or a fault of the session's own, settled since, taken off
  python3 desk/worker.py result  <work> <title> <note> [--asset <id> | --url <link>] [--group <group>]
  python3 desk/worker.py results <work> <file.json>                 several at once: [{title, note, asset|url, group}]
  python3 desk/worker.py summary <work>                            the numbers, what is needed, and the files to hand over
  python3 desk/worker.py keep    <work>                            Claude's decisions in one JSON file, to keep
  python3 desk/worker.py kept    <work> <asset id>                 where that file was kept
  python3 desk/worker.py restore <work> <decisions file>           Claude's decisions back into a new work folder
  python3 desk/worker.py country <work> <code>                     the country the dossier is for (EG, SA, DE …; Egypt's outputs always)
  python3 desk/worker.py private <work> on|off                      the page shows the work's progress only, or everything
  python3 desk/worker.py intake  <work> '<json>'                    what the owner said of the case when he started it (dossiers/<id>.intake)
  python3 desk/worker.py answer  <work> <question id> '<value>'     his choice for one of the questions (dossiers/<id>.answers)
  python3 desk/worker.py applied <work> <question id> ['<note>']    that choice is now in the dossier's documents
  python3 desk/worker.py letter  <work> <party key> <asset id>      the request letter to one party, uploaded to the page
  python3 desk/worker.py error   <work> '<what failed>' [<stage>]   a fault of the program: shown apart, never as his need
  python3 desk/worker.py say     <work> '<what Claude is doing now>'   one line of Claude's own work, in the page as it happens
  python3 desk/worker.py pulse   <work>                            while a stage runs in the background: what it has said so far
  python3 desk/worker.py took    <work> <request id> '<kind>'      his request (the page's «الطلب: <id>») reached the session
  python3 desk/worker.py done    <work> <request id> '<outcome>'   that request carried out, with what came of it
  python3 desk/worker.py notice  <work> ['<dossier name>']          the line for his phone at a run's end (PushNotification)
  python3 desk/worker.py package <work> [<free bytes>]              the submission package cut into parts the page carries
  python3 desk/worker.py packaged <work> <ids.json>                 the parts uploaded: the page's «حزمة التقديم»
  python3 desk/worker.py updated <work>                             the dossier is up to date with the program (desk/program.json)
  python3 desk/worker.py model   <work> [<stage>]                   the one model made again now (it is, by itself, after checks,
                                                                    Claude's decisions and the reports): the page's dossier screen
  python3 desk/worker.py choice  <work> <item> write|request|na|have ['<reason>' [<at>]]   his choice for an item still to come
                                                                    (na: his reason; have: it is in the file — where he says it
                                                                    is; <at>: when he gave it, for a dossier made again; else now)
  python3 desk/worker.py assess  <work>                     the first assessment ready: the work waits for his review
  python3 desk/worker.py assessed <work> ['<note>']         he reviewed it and let the work go on
  python3 desk/worker.py case    <work> ok|wrong ['<what is wrong>']            his word on the case
  python3 desk/worker.py sent    <work> <party key> [<YYYY-MM-DD>]               he sent that party its request (that day)
  python3 desk/worker.py submit  <work> go|wait ['<note>']                      his word at the last gate («نقدّم؟»)
  python3 desk/worker.py tracking <work> <number>                               the authority's tracking number, into the envelope
  python3 desk/worker.py points  <work> @<letter.json>      the authority's letter after submission: its points, each an open item
  python3 desk/worker.py answered <work> @<answers.json>    the response's answers: the points they answer closed
  python3 desk/worker.py learn   <work>                     the letters' points as records of the desk's shared `learned`
  python3 desk/worker.py learned <work> @<records.json>     the shared `learned` records into this dossier (anticipated questions)

Each command rewrites <work>/desk/patch.json: the progress fields of dossiers/<id> (status, headline, stages, notes, log,
summary, needs, results, session, kept, updated, progress, questions, todo, errors, contents), whole; the session sends it with ArtifactData (action update, file_path,
if_version). The texts it writes are the program's, in formal Arabic. Nothing here reaches the network or the page.
Private (until the owner says yes to a real dossier's numbers and reports in the page): the patch carries the stages and
their states, the worker's own lines and the session's own needs, without the program's notes, log lines and numbers.

The page's workspace (desk/index.html): `progress` (each stage's start and end, the time left at this dossier's own pace),
`questions` (the values Claude recorded for the owner to confirm, each with the choices the dossier gives and his answer),
`todo` (every required item still open, under the party that issues it — the review's list, one count with the page —
with the drafts to sign and the documents he supplied) and `errors` (the program's own faults, apart from his needs).
«Everything that happens» (his words of 29/11: an open relationship with the program, an interface that shows all that happens):
`events` — every line the program says with its own time (as it runs: a long stage in the background is read by `pulse`), the
stages' starts and ends, Claude's own work (`say`), his requests taken and done (`took`, `done`; `requests` keeps each one's
times for the page), results, needs, questions and faults — and `now`: what runs and since when, or the state and its time."""
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parent / 'engine'
STAGES = ('read', 'repeats', 'ocr', 'split', 'assemble', 'checks', 'decide', 'fix', 'build', 'ectd', 'report')
NAMES = {'read': 'قراءة الملفات الواردة صفحةً صفحة', 'repeats': 'الكتل المكررة', 'ocr': 'التعرف الضوئي على الصفحات الممسوحة',
         'split': 'تقسيم الملف إلى مستندات CTD', 'assemble': 'بناء مجلد CTD ومطابقة كل صفحة بأصلها', 'checks': 'الفحوص',
         'decide': 'قرارات Claude', 'fix': 'التصحيحات ومعلومات المستحضر', 'build': 'بناء المستندات الناقصة', 'ectd': 'تسلسل eCTD والتحقق منه',
         'report': 'التقريران والتسليم'}                                     # as the page names them (desk/index.html)
STATUSES = ('requested', 'queued', 'running', 'needs', 'finished', 'stopped', 'failed')
PARTY_AR = {'company': 'الشركة', 'authority': 'الجهة الرقابية', 'api': 'مصنّع المادة الفعالة', 'other': 'جهات أخرى'}   # a party without
#   a name of its own in the review (combined/assess.py KIND_AR, the missing list's «جهات أخرى»)
STATES = ('done', 'running', 'waiting', 'failed', 'skipped', 'needs')
FIELDS = ('status', 'headline', 'stages', 'notes', 'log', 'summary', 'needs', 'results', 'session', 'kept', 'updated', 'progress',
          'questions', 'todo', 'errors', 'contents', 'events', 'now', 'requests', 'package', 'program', 'product', 'company',
          'substances', 'model', 'assessment')
MODEL_AFTER = ('checks', 'ectd', 'report')  # the one model (desk/model.py) made again after these stages, and after Claude's decisions
# (after 'ectd': the program's own check of what it made, before the report — steps/driver.py `room <dir> own`)
CHOICES = {'write': 'نكتبه', 'request': 'نطلبه', 'na': 'غير منطبق', 'have': 'موجود في الملف'}   # his choice for an item still to come
ASSESS_NEED = 'راجع التقييم الأولي واعتمده: بعده يكتب البرنامج ما ينقص ويطلب ما يلزم من الجهات.'
GROUPS = ('reports', 'outputs', 'country', 'written', 'pi', 'review')      # the page's sections of results, in its order
# The share of a dossier's time each stage takes (his dossier of 29/11, 907 pages: 41 minutes, about half of it Claude's own
# reading and writing): the time left is what this dossier's own pace in the stages already timed gives for those still to run.
WEIGHT = {'read': 8, 'repeats': 2, 'ocr': 15, 'split': 3, 'assemble': 8, 'checks': 4, 'decide': 30, 'fix': 5, 'build': 15, 'ectd': 8,
          'report': 2}
OUTPUT_AR = {'ectd40': 'صيغة eCTD 4.0', 'ctdzip': 'ملف CTD للتقديم (ctd.zip)',
             'review': 'مراجعة المقيّم وقائمة النواقص حسب الجهة وخطابات الطلب'}
INTAKE_KEYS = {'submission': ('new', 'renewal', 'sample'), 'product_class': ('human', 'biological', 'vaccine'),
               'registration': ('local', 'imported', 'toll'), 'manufacturer': None}
CTD_NO = re.compile(r'\b\d(?:\.\d+){1,5}\b')
LOG_MOST = 40                                                               # the page keeps the last 40 lines
EVENTS_MOST = 160                                                           # «كل ما يحدث»: the last 160 events
NEEDS_MOST = 12
TIME = re.compile(r'^\d\d:\d\d:\d\d ')
RULE_NEEDS = {'EG-PF-E06': 'رقم التتبع الذي تعطيه الهيئة: يُكتب في التسلسل حين يصل.'}
ASSET_MOST = 20 * 1048576                                                   # the page's asset store takes files up to 20 MiB
# The program's number (his words of 29/11: «تحديث البرنامج يوصل للملفات لوحده»): raised with each change that reaches dossiers,
# with the stage to run again from (`from`: a stage, `results` — the numbers, the results and the package again — or `none`) and
# what changed. The desk's config says it to the page (config/desk.program); a dossier says the number it is up to date with
# (`program`); an older one is sent «تحديث» by the page once (WORKER.md §3).
PROGRAM = HERE / 'program.json'
# The submission package, in the order he submits it (his words of 29/11: «حزمة التقديم الأول»): what the authority receives today
# first. Each zip is over the asset store's 20 MiB and a zip is not a type it takes, so each goes to the page in parts, each part a
# PDF that carries it as an attachment (the store keeps a PDF byte for byte); the page puts them together and saves the zip.
PACKAGE = (('ctd_zip', 'ملف CTD للتقديم (ctd.zip)', 'CTD One Submission كما تستلمه الهيئة اليوم'),
           ('zip', 'تسلسل eCTD 3.2.2', 'كما تستلمه الهيئة بصيغة eCTD 3.2.2، بعد التحقق منه'),
           ('ectd40_zip', 'تسلسل eCTD 4.0', 'الصيغة 4.0 من التسلسل نفسه'))
PART_MOST = int(os.environ.get('EBOX_PART_MOST') or 19 * 1048576)          # a part's own bytes; its PDF stays under 20 MiB
ROOM_KEEP = 64 * 1048576                                                    # left free in the asset store after a package


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def where(work):
    d = Path(work).resolve() / 'desk'
    d.mkdir(parents=True, exist_ok=True)
    return d


def load(work):
    p = where(work) / 'state.json'
    if p.exists():
        return json.loads(p.read_text(encoding='utf-8'))
    return {'status': 'running', 'headline': '', 'stages': {s: 'waiting' for s in STAGES}, 'notes': {}, 'log': [], 'summary': {},
            'needs': [], 'needs_own': [], 'needs_found': [], 'results': [], 'times': {}, 'answers': {}, 'errors_own': [], 'letters': {}}


def write(p, obj):
    tmp = p.with_name(p.name + '.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(tmp, p)


def save(work, st):
    st['updated'] = now()
    st['log'] = st['log'][-LOG_MOST:]
    st['progress'] = progress(st)
    st['questions'] = questions(work, st)
    st['todo'] = todo_of(work, st)
    st['errors'] = errors(work, st)
    st['contents'] = contents_of(work)
    every = list(dict.fromkeys(st.get('needs_own', []) + st.get('needs_found', [])))
    st['needs'] = every[:NEEDS_MOST] + ([f'وبنود أخرى في تقرير الملف (العدد: {len(every) - NEEDS_MOST}).'] if len(every) > NEEDS_MOST else [])
    st['log_plain'] = st.setdefault('log_plain', [])[-LOG_MOST:]
    st['events'] = st.setdefault('events', [])[-EVENTS_MOST:]
    st['events_plain'] = st.setdefault('events_plain', [])[-EVENTS_MOST:]
    st['now'] = now_of(st)
    st.setdefault('requests', {})
    dj = read(Path(work) / 'dossier.json') or {}                 # the product's name, beside his name of the dossier in the page
    prod = ((dj.get('names') or {}).get('product') or ((dj.get('ectd') or {}).get('product') or {}).get('product-name') or '').strip()
    if prod:
        st['product'] = prod[:80]
    # The company and the active ingredients, so «مكتبك» groups the files by their company with its products under it and the search
    # finds a file by product, company or active ingredient (his words of 9/12). The company is the applicant of the eCTD envelope
    # (app/api.py reads it the same way); the active ingredients are the envelope's INN list, else the substance names the cut used.
    env = (dj.get('ectd') or {}).get('envelope') or {}
    company = (env.get('applicant') or '').strip()
    if company:
        st['company'] = company[:120]
    actives, low = [], set()
    cand = [s for s in (env.get('inn') or []) if isinstance(s, str) and s.strip()]
    cand = cand or [v for v in ((dj.get('names') or {}).get('substances') or {}).values() if isinstance(v, str) and v.strip()]
    cand = cand or [k for k in ((dj.get('ectd') or {}).get('substances') or {}) if isinstance(k, str) and k.strip()]
    for s in cand:
        s = s.strip()
        if s.lower() not in low:
            low.add(s.lower())
            actives.append(s[:80])
    if actives:
        st['substances'] = actives[:12]
    out = {k: st.get(k) for k in FIELDS}            # every field, null when it has nothing: a field left out keeps its old value
    if st.get('private'):
        own = list(dict.fromkeys(st.get('needs_own', [])))
        out.update({'notes': {}, 'summary': {}, 'log': st['log_plain'], 'needs': own[:NEEDS_MOST], 'questions': [], 'todo': None, 'package': None, 'product': None,
                    'company': None, 'substances': None,
                    'contents': None, 'events': st['events_plain'], 'model': None,
                    'errors': [{'stage': x.get('stage'), 'at': x.get('at'), 'text': 'تعذّر جزء من العمل؛ التفاصيل في جلسة العمل.'}
                               for x in st['errors']]})
    d = where(work)
    cut = fit(out)
    if cut and not st.get('cut'):
        st['cut'] = cut
        plain(st, 'اختُصرت بعض القوائم الطويلة في الصفحة ليبقى سجل الملف في حدود قاعدة البيانات؛ وهي كاملة في التقارير.')
    if str(d) not in BASE:                                 # what the page held when this command began (one command, one process)
        BASE[str(d)] = read(d / 'keys.json')
    base = BASE[str(d)]
    write(d / 'state.json', st)
    write(d / 'patch.json', handed(base, out))
    write(d / 'keys.json', union(base, out))
    write(d / 'record.json', out)                          # the page's record as it reads once merged (for reading here)
    print(f'patch: {d / "patch.json"}' + (' (private)' if st.get('private') else ''))


# The page's database merges an update's nested objects into what it holds (it never replaces one), so a key a record no longer has
# would keep its old value in the page — «الآن» of a stage that ended, a count gone to nothing, the last run's results after «من
# البداية». What is handed over therefore marks for removal each key of a nested object ever handed for this work folder
# (keys.json) and absent now, and a work folder's first command empties the nested objects a run before it may have left. The
# session sends patch.json once, after each command: every save of one command is handed against what the page held when the
# command began (BASE), so a later save never drops a mark an earlier one made.
GONE = {'__delete__': True}
PATCH_MOST = 170_000              # bytes of the page's record: the database takes 256 KB a document, and his own fields share it
BASE = {}


def gone(known, new):
    if not isinstance(known, dict) or not isinstance(new, dict):
        return new
    out = dict(new)
    for k, sub in known.items():
        if k not in new:
            out[k] = dict(GONE)
        elif isinstance(sub, dict) and isinstance(new[k], dict):
            out[k] = gone(sub, new[k])
    return out


def handed(known, out):
    """The record as it goes to the page (patch.json): `known`, every key of the nested objects handed before (keys.json), None
    for a work folder's first command."""
    if known is None:
        return {k: (None if isinstance(v, dict) else v) for k, v in out.items()}
    return {k: gone(known.get(k), v) for k, v in out.items()}


def union(known, out):
    """Every key of the nested objects handed so far, these included (a leaf as True)."""
    def merge(a, b):
        if not isinstance(b, dict):
            return a if isinstance(a, dict) else True
        o = dict(a) if isinstance(a, dict) else {}
        for k, v in b.items():
            o[k] = merge(o.get(k), v)
        return o
    return merge(known or {}, out)


def fit(out):
    """The page's record kept within the database's limit for one document (a very large dossier): the longest lists cut first —
    the exemptions and each item's second evidence and second expected question in the dossier screen, then the older events and
    log lines. The reports and the work session keep everything. → the parts cut (none when it fits)."""
    size = lambda: len(json.dumps(out, ensure_ascii=False).encode('utf-8'))      # noqa: E731
    cut = []
    if size() <= PATCH_MOST:
        return cut
    m = out.get('model')
    if isinstance(m, dict):
        m = out['model'] = json.loads(json.dumps(m))         # the page's copy is cut, not the dossier's state
        a = m.get('assessment') or {}
        if len(a.get('exempt') or []) > 30:
            a['exempt_more'], a['exempt'] = (a.get('exempt_more') or 0) + len(a['exempt']) - 30, a['exempt'][:30]
        for g in m.get('modules') or []:
            for i in g.get('items') or []:
                if len(i.get('ev') or []) > 1:
                    i['more'], i['ev'] = (i.get('more') or 0) + len(i['ev']) - 1, i['ev'][:1]
                i['expect'] = (i.get('expect') or [])[:1]
        cut.append('model')
    for k, most in (('events', 60), ('log', 20), ('events', 25)):
        if size() > PATCH_MOST and isinstance(out.get(k), list) and len(out[k]) > most:
            out[k] = out[k][-most:]
            cut.append(k)
    return cut


def plain(st, line, kind='step', said=None):
    """A line of the worker's own (no dossier data): shown even while private; an event too (`said`: its words there)."""
    st['log'].append(line)
    st.setdefault('log_plain', []).append(line)
    event(st, kind, said or line, plain=True)


def event(st, kind, text, at=None, ref=None, plain=False, plain_text=None):
    """One thing that happened, with its time (the page's «كل ما يحدث»). plain: no dossier data in it — shown while the dossier is
    private too; plain_text: what a private dossier shows of it instead."""
    e = {'at': at or now(), 'kind': kind, 'text': str(text).strip()[:300]}
    if ref:
        e['ref'] = ref
    st.setdefault('events', []).append(e)
    if plain or plain_text:
        st.setdefault('events_plain', []).append(e if plain else {**e, 'text': plain_text})


def now_of(st):
    """What the dossier is doing now: the stage that runs and since when, or its state and when it got there; `last`: the time of
    its last event (the page says «no activity since …» when a running dossier stays silent)."""
    ev = st.get('events') or []
    last = ev[-1]['at'] if ev else st.get('updated')
    cur = next((s for s in STAGES if (st.get('stages') or {}).get(s) == 'running'), None)
    if st.get('status') == 'running' and cur:
        return {'state': 'running', 'stage': cur, 'what': NAMES[cur], 'since': ((st.get('times') or {}).get(cur) or {}).get('start'),
                'last': last}
    return {'state': st.get('status') or 'requested', 'since': st.get('finished') if st.get('status') == 'finished' else last,
            'last': last}


def lines_of(text, w):
    """A stage's output as (time, words): each line the program said, its time read from the line («HH:MM:SS», this machine's
    clock) and given in UTC; the work folder's path left out."""
    out, today = [], datetime.datetime.now().astimezone()
    for l in text.splitlines():
        if not l.strip() or TIME.sub('', l).startswith('— المرحلة'):
            continue
        at = None
        m = TIME.match(l)
        if m:
            try:
                h, mi, se = (int(x) for x in l[:8].split(':'))
                t = today.replace(hour=h, minute=mi, second=se, microsecond=0)
                if t > today + datetime.timedelta(minutes=1):              # said before midnight
                    t -= datetime.timedelta(days=1)
                at = t.astimezone(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
            except ValueError:
                at = None
        out.append((at, TIME.sub('', l).replace(str(w), '…')))
    return out


def advance(st, stage):
    """The stage after this one shown as running, when it has not started; its clock starts now (the session starts it next)."""
    i = STAGES.index(stage)
    if i + 1 < len(STAGES) and st['stages'].get(STAGES[i + 1], 'waiting') == 'waiting':
        st['stages'][STAGES[i + 1]] = 'running'
        st.setdefault('times', {})[STAGES[i + 1]] = {'start': now()}


def read(path):
    p = Path(path)
    try:
        return json.loads(p.read_text(encoding='utf-8')) if p.exists() else None
    except (OSError, ValueError):
        return None


def minutes(a, b):
    try:
        t = lambda x: datetime.datetime.fromisoformat(x.replace('Z', '+00:00'))      # noqa: E731
        return (t(b) - t(a)).total_seconds() / 60
    except (AttributeError, ValueError):
        return None


def clock(st, name, end=False):
    """A stage's start (again when it runs again) or its end."""
    t = st.setdefault('times', {})
    if end:
        t.setdefault(name, {'start': now()})['end'] = now()
    elif not t.get(name) or t[name].get('end') or not t[name].get('start'):
        t[name] = {'start': now()}


def progress(st):
    """Where the work is: each stage's start and end, the whole time once finished, and while it runs the time left at this
    dossier's own pace (the stages timed so far against their share of a dossier's time; none before a tenth is timed)."""
    times = st.get('times') or {}
    out = {'times': times, 'eta_min': None, 'total_min': None}
    if st.get('status') == 'finished' and st.get('started') and st.get('finished'):
        took = sum(m for m in (minutes(v.get('start'), v.get('end')) for v in times.values() if v.get('end')) if m)
        out['total_min'] = round(took) if took else round(minutes(st['started'], st['finished']) or 0) or None
    states = st.get('stages') or {}
    timed = [s for s in STAGES if states.get(s) == 'done' and (times.get(s) or {}).get('end')]
    spent = sum(minutes(times[s]['start'], times[s]['end']) or 0 for s in timed)
    share = sum(WEIGHT[s] for s in timed)
    left = [s for s in STAGES if states.get(s) not in ('done', 'skipped')]
    if st.get('status') == 'running' and left and share >= 10 and spent > 0:
        cur = next((s for s in left if states.get(s) == 'running'), None)
        gone = (minutes((times.get(cur) or {}).get('start'), now()) or 0) if cur else 0
        eta = spent / share * sum(WEIGHT[s] for s in left) - gone
        eta = max(1, round(eta))
        out['eta_min'] = eta if eta <= 10 else 5 * round(eta / 5)
    return out


def qid(item):
    return 'q' + hashlib.sha1(item.encode('utf-8')).hexdigest()[:8]


def questions(work, st):
    """The values Claude recorded for him to confirm (the decide stage's add_to_confirm), each with the choices the dossier gives
    (its `options`: the values found and where), the one recorded first, and his answer."""
    rep = (read(Path(work) / 'dossier.json') or {}).get('report') or {}
    choices, answers, out = rep.get('choices') or {}, st.get('answers') or {}, []
    for item, value, why in (cells(x, 3) for x in rep.get('to_confirm') or []):
        opts = [{'value': str(o.get('value'))[:300], 'where': str(o.get('where') or '')[:200]}
                for o in choices.get(item) or [] if isinstance(o, dict) and str(o.get('value') or '').strip()]
        if value and not any(o['value'] == value for o in opts):
            opts.insert(0, {'value': value, 'where': ''})
        a = answers.get(qid(item)) or {}
        out.append({'id': qid(item), 'item': item, 'value': value, 'why': why, 'options': opts[:6],
                    'state': 'applied' if a.get('applied') else 'answered' if a.get('value') else 'open',
                    'answer': a.get('value'), 'note': a.get('note')})
    # a choice the build stage asked of him (combined/build.py `ask`): an item written with his choice once he answers
    for slot, q in (read(Path(work) / 'build_asks.json') or {}).items():
        key = qid('build:' + slot)
        a = answers.get(key) or {}
        t = q.get('title') or {}
        out.append({'id': key, 'item': q.get('question') or slot, 'value': '',
                    'why': 'يكتب Claude «' + ((t.get('ar') or t.get('en')) if isinstance(t, dict) else str(t)) + '»'
                           + (f" ({q['ctd']})" if q.get('ctd') else '') + ' باختيارك.',
                    'options': [{'value': str(o)[:300], 'where': ''} for o in q.get('options') or []][:6],
                    'state': 'applied' if a.get('applied') else 'answered' if a.get('value') else 'open',
                    'answer': a.get('value'), 'note': a.get('note')})
    return out


def todo_of(work, st):
    """Every required item still open, under the party that issues it (the review stage's list, counted as the page counts:
    required, closed, open), with the company's drafts waiting for its signature and the documents he supplied since.
    None before the review has made its list (then the needs say what is missing)."""
    w = Path(work)
    rv = read(w / 'review.json')
    if not rv or not isinstance(rv.get('parties'), list) or not isinstance(rv.get('points'), dict):
        return None
    bd, sup, letters = read(w / 'build.json') or {}, read(w / 'supplied.json') or [], st.get('letters') or {}
    asks, answers = read(w / 'build_asks.json') or {}, st.get('answers') or {}
    title = lambda t: (t.get('ar') or t.get('en')) if isinstance(t, dict) else t          # noqa: E731

    def decided(i):                                       # a choice of his, asked: not a document to bring
        q = asks.get(i['slot'])
        if not q:
            return None
        v = (answers.get(qid('build:' + i['slot'])) or {}).get('value')
        return {'state': 'missing', 'note': f'اخترت: «{v}» — يكتبه Claude.'} if v else \
            {'state': 'decide', 'note': 'قرار منك لا مستند: ' + q.get('question', '') + ' — اختر في الأسئلة أعلاه.',
             'q': qid('build:' + i['slot'])}                 # its question: «اختر» on the line opens it
    parties = []
    for p in rv['parties']:
        key = p.get('key') or p.get('kind') or 'other'
        items = [{'id': i['slot'], 'ctd': i.get('ctd'), 'title': i.get('title') or i.get('en') or i['slot'],
                  'state': 'asked' if i.get('asked') else 'missing', 'note': str(i.get('how') or '')[:300], **(decided(i) or {})}
                 for i in p.get('items') or [] if i.get('slot')]
        if p.get('kind') == 'company':
            items += [{'id': x['item'], 'ctd': x.get('ctd'), 'title': title(x.get('title')) or x['req'], 'state': 'draft',
                       # a draft that lacks data its pages do not give: the data first, then it is signed (16/12)
                       'note': 'كتبه البرنامج وتنقصه بيانات مذكورة في آخره: حين تصل يُكتب كاملًا، ثم يُوقَّع ويُختم.' if x.get('gaps') else
                               'كتبه البرنامج: اطبعه ووقّعه واختمه، ثم ارفع نسخته الموقّعة.', **({'gaps': len(x['gaps'])} if x.get('gaps') else {})}
                      for x in bd.get('items') or [] if x.get('state') == 'built' and x.get('sign')]
        parties.append({'key': key, 'kind': p.get('kind'), 'name': p.get('name') or key, 'letter': letters.get(key), 'items': items})
    by = {g['key']: g for g in parties}
    for x in sup:                                          # what he supplied: its item is closed now, said where he looks for it
        g = by.get(x.get('party') or 'other')
        if not g:
            g = by[x.get('party') or 'other'] = {'key': x.get('party') or 'other', 'kind': x.get('party_kind') or 'other',
                                                  'name': x.get('party_name') or 'جهات أخرى', 'letter': None, 'items': []}
            parties.append(g)
        ready = x.get('state', 'ready') == 'ready'
        note = (f"تحقق Claude: {x.get('seen')}" if x.get('seen') else f"رفعته: {x.get('name') or ''}") if ready else \
            'لم يدخل الملف: ' + ' · '.join(x.get('why') or []) + ' — ارفع نسخة أصلح.'
        g['items'] = [i for i in g['items'] if i['id'] != x['item']] + [{'id': x['item'], 'ctd': x.get('ctd'),
                                                                         'title': x.get('title_ar') or x.get('title') or x['item'],
                                                                         'state': 'arrived' if ready else 'refused', 'note': note[:400],
                                                                         'at': x.get('at'),
                                                                         'done': (x.get('done') or [])[:6] if ready else []}]
    return {'points': rv['points'], 'parties': parties}


def m1_node(element):
    """Egypt's Module 1 element as its number: «m1-2-3-4-reglic» is 1.2.3.4, «m1-0-cover» 1.0 (the regional profile's own names)."""
    m = re.match(r'm1-(\d+(?:-\d+)*)', str(element or ''))
    return '1.' + m.group(1).replace('-', '.') if m else ''


def pages_in(path):
    """A PDF's page count, or None when it cannot be read here."""
    try:
        import pikepdf
        with pikepdf.open(str(path)) as pdf:
            return len(pdf.pages)
    except Exception:                                    # noqa: BLE001 — a count the page can go without
        return None


def contents_of(work):
    """What the dossier holds, module by module, as the eCTD stage placed it: each document's CTD number, its title, how many of its
    pages, and where it came from — the received file (corrected or not), written by the program, made by the eCTD stage (the
    cover letter, the tracking table) or the product information it wrote, or supplied by the owner. None before that stage."""
    w = Path(work)
    e = read(w / 'ectd.json')
    if not e or not isinstance(e.get('leaves'), list):
        return None
    built = {b.get('pdf') for b in read(w / 'built.json') or []}
    given = {x.get('pdf') for x in read(w / 'supplied.json') or []}

    def origin(src, note=''):
        src, note = str(src or ''), str(note or '')
        if src in given or 'supplied by the owner' in note:
            return 'supplied'
        if src in built or 'written by the program' in note:
            return 'written'
        if '/ectd/generated/' in src or '/pi/' in src:
            return 'made'
        return 'received'
    mods = {}
    for x in e.get('m1') or []:                       # (element, attributes, href, title, md5, id, source, pages kept)
        src, keep = (x[6] if len(x) > 6 else ''), (x[7] if len(x) > 7 else None)
        mods.setdefault('1', []).append({'node': m1_node(x[0]), 'title': str(x[3])[:160], 'pages': len(keep) if keep else pages_in(src),
                                         'origin': origin(src)})
    for l in e['leaves']:
        note = str(l.get('note') or '')
        mods.setdefault(str(l.get('code') or '?')[:1], []).append(
            {'node': l.get('code'), 'title': str(l.get('title') or '')[:160], 'pages': len(l.get('pages') or []) or pages_in(l.get('source')),
             'origin': origin(l.get('source'), note), 'corrected': note[len('corrected: '):][:200] if note.startswith('corrected') else None})
    return {'count': sum(len(v) for v in mods.values()), 'modules': [{'module': m, 'docs': mods[m]} for m in sorted(mods)]}


def errors(work, st):
    """The program's own faults: an output that failed (outputs-failed.json, the eCTD stage) and what the session said
    (`error`)."""
    out = [dict(x) for x in st.get('errors_own') or []]
    for k, v in sorted((read(Path(work) / 'outputs-failed.json') or {}).items()):
        out.append({'stage': 'ectd', 'text': f'تعذّر إعداد {OUTPUT_AR.get(k, k)}: {str(v)[:240]}', 'at': None})
    return out


def program_now():
    return (read(PROGRAM) or {}).get('n')


def updated(work):
    """The dossier carries the program as it is now (after «تحديث», «متابعة» or «إعادة» ran with it)."""
    st = load(work)
    st['program'] = program_now()
    save(work, st)
    return 0


def start(work, session, private=None):
    if private not in (None, '--private'):
        print(__doc__)
        return 1
    st = load(work)
    st['private'] = private == '--private'
    st['program'] = program_now()                       # a new dossier runs with the program as it is now
    again = 'started' in st
    st.update({'status': 'running', 'session': session, 'headline': 'استُؤنف إعداد الملف.' if again else 'بدأ إعداد الملف.'})
    st.setdefault('started', now())
    nxt = next((s for s in STAGES if st['stages'].get(s) != 'done'), None)          # where the work goes on
    if nxt and 'running' not in st['stages'].values():
        st['stages'][nxt] = 'running'
    plain(st, 'استُؤنف العمل في جلسة جديدة.' if again else 'بدأ العمل على الملف.')
    save(work, st)
    return 0


def stage(work, name, source=None):
    if name == 'decide':
        print('The decide stage is taken by the session with the decide tool (WORKER.md, step 5), not run here.')
        return 1
    if name == 'read' and not source:
        print('read needs the folder of the received files: stage <work> read <source folder>')
        return 1
    w = Path(work).resolve()
    st = load(w)
    clock(st, name)
    st['stages'][name] = 'running'
    st.setdefault('live_seen', {})[name] = 0
    plain(st, f'— {NAMES[name]}', kind='stage', said=f'بدأت مرحلة «{NAMES[name]}».')
    if name == 'read' and not any(f.is_file() for f in Path(source).rglob('*')):
        return failed(w, st, name, 'لا ملفات في المجلد الوارد، فلم يُقرأ شيء.', [], f'no file in {source}')
    save(w, st)                                           # the page shows it running from now (sent by the session, or by pulse)
    args = [sys.executable, '-m', 'dossier_engine.combined', name] + ([str(Path(source).resolve())] if name == 'read' else []) + [str(w)]
    live = where(w) / f'{name}.live'
    with open(live, 'w', encoding='utf-8') as out:          # what it says, as it says it: `pulse` reads it while it runs
        p = subprocess.run(args, cwd=str(ENGINE), stdout=out, stderr=subprocess.PIPE, text=True,
                           env={**os.environ, 'PYTHONPATH': str(ENGINE), 'PYTHONUNBUFFERED': '1'})
    stdout = live.read_text(encoding='utf-8', errors='replace')
    (where(w) / f'{name}.log').write_text(stdout + ('\n--- stderr ---\n' + p.stderr if p.stderr.strip() else ''), encoding='utf-8')
    st = load(w)                                          # what pulse wrote meanwhile is kept
    got = lines_of(stdout, w)
    for at, text in got[st.setdefault('live_seen', {}).get(name, 0):]:
        event(st, 'say', text, at=at)
    st['live_seen'][name] = len(got)
    said = [text for _, text in got]
    if p.returncode:
        return failed(w, st, name, 'تعذّرت هذه المرحلة؛ يشرح Claude السبب في المحادثة.', said[-10:],
                      f'exit {p.returncode}; the whole output: {where(w) / (name + ".log")}\n' + '\n'.join(p.stderr.strip().splitlines()[-25:]))
    if name == 'read' and not json.loads((w / 'read' / 'pages.json').read_text(encoding='utf-8')):
        return failed(w, st, name, 'لم تُقرأ أي صفحة من الملفات الواردة.', said[-10:], 'the read stage found no page')
    st['stages'][name] = 'done'
    clock(st, name, end=True)
    st['errors_own'] = [x for x in st.get('errors_own') or [] if x.get('stage') != name]      # it ran: an earlier fault of it is gone
    st['notes'][name] = said[-1] if said else ''
    st['log'].extend(said)
    event(st, 'stage', f'انتهت مرحلة «{NAMES[name]}».', plain=True)
    advance(st, name)
    if name in MODEL_AFTER:
        refresh_model(w, st, name, report=name == 'report')
    save(w, st)
    print(f'done: {st["notes"][name]}')
    return 0


def failed(w, st, name, note, said, detail):
    """A stage that did not do its work: said plainly on the page, the reason for the session."""
    st['stages'][name] = 'failed'
    clock(st, name, end=True)
    st['notes'][name] = note
    st['status'] = 'failed'
    st['headline'] = f'تعذّرت مرحلة «{NAMES[name]}».'
    st['log'].extend(said)
    plain(st, f'تعذّرت مرحلة «{NAMES[name]}»: {note}', kind='error')
    save(w, st)
    print(f'FAILED: {detail}')
    return 2


def mark(work, name, state, note=None):
    if name not in STAGES or state not in STATES:
        print(f'A stage: {", ".join(STAGES)}; a state: {", ".join(STATES)}')
        return 1
    st = load(work)
    st['stages'][name] = state
    if state == 'running':
        clock(st, name)
    elif state in ('done', 'failed', 'skipped'):
        clock(st, name, end=True)
    words = {'running': 'بدأت', 'done': 'انتهت', 'failed': 'تعذّرت', 'skipped': 'تُجووزت', 'needs': 'تنتظرك'}.get(state)
    if words:
        event(st, 'stage' if state != 'failed' else 'error', f'{words} مرحلة «{NAMES[name]}».', plain=True)
    if note is not None:
        st['notes'][name] = note
        st['log'].append(note)
        event(st, 'claude', note)
    if state == 'done':
        advance(st, name)
        if name == 'decide':                                       # the case is decided: the list for it
            refresh_model(Path(work).resolve(), st, name)
    save(work, st)
    return 0


def refresh_model(w, st, at, report=False):
    """The one model of the dossier made again (desk/model.py, in its own process: a fault of it never stops the stage that ran) and
    its view put in the page (`model`); after the reports, its own report «نموذج الملف» too. A fault is the program's, said apart."""
    since = ((read(Path(w) / 'model-full.json') or {}).get('made') or {}).get('at')       # the last whole model, before this one
    p = subprocess.run([sys.executable, str(HERE / 'model.py'), str(w), '--at', at] + ([] if report else ['--no-report']),
                       capture_output=True, text=True)
    st['errors_own'] = [x for x in st.get('errors_own') or [] if x.get('what') != 'model']
    view = read(Path(w) / 'model-page.json') if not p.returncode else None
    if p.returncode or not view:
        why = (p.stderr.strip().splitlines() or p.stdout.strip().splitlines() or ['؟'])[-1][:200]
        st['errors_own'].append({'stage': None, 'what': 'model', 'at': now(),
                                 'text': f'تعذّر بناء نموذج الملف (قائمة المطلوب وحقائقه): {why}'})
        (where(w) / 'model.log').write_text(p.stdout + '\n--- stderr ---\n' + p.stderr, encoding='utf-8')
        return False
    if view.get('changes') and since:                         # the stages that ran again since, each with its minutes
        times = st.get('times') or {}
        view['changes']['ran'] = [{'stage': s, 'name': NAMES[s], 'minutes': round(minutes(times[s]['start'], times[s].get('end')) or 0, 1)}
                                  for s in STAGES if (times.get(s) or {}).get('start') and times[s]['start'] >= since]
    st['model'] = view
    c = view.get('counts') or {}
    event(st, 'result', f"نموذج الملف ({view.get('stage_ar') or at}): المطلوب {c.get('required')} بندًا، المغطّى {c.get('coverage')}٪"
          + (f"، والتعارضات {c.get('conflicts')}" if c.get('conflicts') else '') + '.', plain_text='تحدّث نموذج الملف.')
    return True


def model(work, at=None):
    """The model made again now (after his choice on an item or his word on the case, or any change): `model <work> [<stage>]`."""
    st = load(work)
    ok = refresh_model(Path(work).resolve(), st, at or next((s for s in ('report', 'ectd', 'decide', 'checks') if st['stages'].get(s) == 'done'), 'checks'),
                       report=st['stages'].get('report') == 'done')
    save(work, st)
    return 0 if ok else 2


def assess(work):
    """The first assessment is ready — the case decided (Claude's product task), every item in the file, prepared by the program, to be
    provided and by whom, or exempt and why — and the work waits for his review before anything is written or asked of anyone (his
    words of 1/12: «تدي اليوزر فرصه يراجعك»): the model again, the dossier «needs» him, the line in his needs."""
    st = load(work)
    st['assessment'] = {'state': 'waiting', 'at': now(), 'done_at': None, 'note': None}
    if st['stages'].get('decide') == 'running':
        st['stages']['decide'] = 'needs'
    st['status'] = 'needs'
    st['headline'] = 'التقييم الأولي جاهز، وينتظر مراجعتك قبل أن يكمل البرنامج.'
    plain(st, st['headline'], kind='status')
    if ASSESS_NEED not in st.setdefault('needs_own', []):
        st['needs_own'].append(ASSESS_NEED)
    event(st, 'need', 'التقييم الأولي جاهز: نوع الملف، وما هو موجود، وما يُعِدّه البرنامج، وما يلزم أن توفّره، وما أنت مُعفى منه.',
          plain_text='التقييم الأولي ينتظر مراجعتك.')
    save(work, st)                                         # the model reads the dossier's state from its file
    ok = refresh_model(Path(work).resolve(), st, 'decide')
    save(work, st)
    return 0 if ok else 2


def assessed(work, note=None):
    """He reviewed the first assessment and let the work go on («راجعتُ التقييم — تابِع»): his word on each item came before it, one
    by one (choice); the dossier runs again from where it waited."""
    st = load(work)
    st['assessment'] = {**(st.get('assessment') or {}), 'state': 'done', 'done_at': now(), 'note': (note or '').strip()[:400] or None}
    st['needs_own'] = [n for n in st.get('needs_own', []) if n != ASSESS_NEED]
    if st['stages'].get('decide') == 'needs':
        st['stages']['decide'] = 'running'
    if st.get('status') == 'needs':
        st['status'] = 'running'
    st['headline'] = 'اعتمدتَ التقييم الأولي، ويكمل البرنامج.'
    plain(st, st['headline'], kind='status')
    event(st, 'question', 'اعتمدتَ التقييم الأولي' + (f': {note.strip()}' if (note or '').strip() else '.'),
          plain_text='وصلت مراجعتك للتقييم الأولي.')
    save(work, st)
    ok = refresh_model(Path(work).resolve(), st, 'decide')
    save(work, st)
    return 0 if ok else 2


def choice(work, slot, value, reason=None, at=None):
    """His choice for an item still to come: write (the program writes it), request (asked of its issuer — of him, for his company's
    own), na (not applicable, with his reason), have (it is in what was received: Claude looks for it there and places it; where he
    says it is, in his words). Kept in the dossier's state; the model applies it. Dated now — or, for a dossier made again on
    another machine, `at`: when it was given first, so that a choice he made before a step ran is not taken for one made after."""
    if value not in CHOICES:
        print('A choice: ' + ', '.join(CHOICES))
        return 1
    if at is not None and not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z', at):
        print('<at>: when it was given, to the second (2026-12-05T22:33:34Z).')
        return 1
    if value == 'na' and not (reason or '').strip():
        print('«غير منطبق» needs his reason.')
        return 1
    st = load(work)
    st.setdefault('choices', {})[slot] = {'choice': value, 'reason': (reason or '').strip()[:300] or None, 'at': at or now()}
    event(st, 'question', f'اختيارك للبند {slot.split("@")[0]}: {CHOICES[value]}' + (f' — {reason.strip()}' if (reason or '').strip() else '.'),
          plain_text='وصل اختيارك لبند من القائمة.')
    save(work, st)
    return 0


def sent(work, party, day=None):
    """He sent a party its request (the page's «أرسلتُ الطلب»): its items' expected dates count from that day."""
    try:
        day = datetime.date.fromisoformat(day[:10]).isoformat() if day else datetime.date.today().isoformat()
    except ValueError:
        print('A date is YYYY-MM-DD.')
        return 1
    st = load(work)
    st.setdefault('sent', {})[party] = day
    p = next((x for x in (read(Path(work) / 'review.json') or {}).get('parties') or [] if x.get('key') == party), {})
    event(st, 'request', f"أُرسل الطلب إلى {p.get('name') or PARTY_AR.get(party.split(':', 1)[0]) or party} يوم {day}.",
          plain_text='أُرسل طلب إلى جهة.')
    save(work, st)
    return 0


def submit(work, value, note=None):
    """His word at the last gate (design §4 stage 5, «نقدّم؟»): go, or wait with what he waits for."""
    if value not in ('go', 'wait'):
        print('go or wait')
        return 1
    st = load(work)
    st['submit'] = {'go': value == 'go', 'note': (note or '').strip()[:400] or None, 'at': now()}
    event(st, 'question', 'قرّرتَ تقديم الملف.' if value == 'go' else 'قرّرتَ تأجيل التقديم' + (f': {note.strip()}' if (note or '').strip() else '.'),
          plain_text='وصل قرارك في التقديم.')
    save(work, st)
    return 0


def tracking(work, number):
    """The tracking number the authority gave on its portal, written into the dossier's envelope (the decisions file): the eCTD
    stage then puts it in the sequence (EG-PF-E06). Run `ectd` and `report` after it."""
    number = (number or '').strip()
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9/_.-]{1,39}', number):
        print('A tracking number: letters, digits, «/ _ . -», 2–40 characters.')
        return 1
    p = Path(work) / 'dossier.json'
    dj = read(p) or {}
    env = (dj.get('ectd') or {}).get('envelope')
    if env is None:
        print('No envelope yet: the case is decided first (decide, product task).')
        return 1
    env['tracking'] = number
    write(p, dj)
    st = load(work)
    st['tracking'] = {'number': number, 'at': now()}
    event(st, 'claude', f'كُتب رقم التتبع {number} في بيانات التسلسل.', plain_text='كُتب رقم التتبع في بيانات التسلسل.')
    save(work, st)
    return 0


LETTERS = 'authority-letters.json'          # the authority's letters after submission, each point with its state (the desk's own file)
LEARNED = 'learned.json'                     # the points earlier letters raised, from the desk's shared record (`learned` in the page's data)


def load_json_arg(arg):
    """A JSON argument: inline, or @<file>."""
    text = Path(arg[1:]).read_text(encoding='utf-8') if arg.startswith('@') else arg
    return json.loads(text)


def points(work, arg):
    """The authority's letter after submission as the session read it: {date, number, due (the date the letter gives for the
    response, or none), points: [{no, text, ctd}]} — each point an item with its state, open until it is answered."""
    try:
        x = load_json_arg(arg)
        pts = [{'no': str(q['no']).strip(), 'text': str(q['text']).strip()[:2000], 'ctd': (str(q.get('ctd') or '').strip() or None)}
               for q in x['points']]
        day = datetime.date.fromisoformat(str(x['date'])[:10]).isoformat()
        due = datetime.date.fromisoformat(str(x['due'])[:10]).isoformat() if x.get('due') else None
    except (KeyError, TypeError, ValueError, OSError) as ex:
        print(f'A letter is {{"date": "YYYY-MM-DD", "number": "…", "due": "YYYY-MM-DD" or null, "points": [{{"no", "text", "ctd"}}]}}: {ex}')
        return 1
    if not pts or len({q['no'] for q in pts}) != len(pts):
        print('Each point once, by its number.')
        return 1
    f = Path(work) / LETTERS
    letters = read(f) or []
    letters = [L for L in letters if not (L['date'] == day and L.get('number') == x.get('number'))]
    letters.append({'date': day, 'number': x.get('number'), 'due': due, 'at': now(), 'points': [{**q, 'state': 'open'} for q in pts]})
    write(f, letters)
    st = load(work)
    event(st, 'need', f'خطاب الهيئة ({day}): {len(pts)} نقطة' + (f'، والرد قبل {due}' if due else '') + '.', plain_text='وصل خطاب الهيئة ونقاطه.')
    save(work, st)
    return 0


def answered(work, arg):
    """The response written (the respond tool's answers: rows [no, question, response, documents]): each point it answers closed."""
    try:
        x = load_json_arg(arg)
        rows = x['sections']['answers']['rows'] if 'sections' in x else x['rows']
    except (KeyError, TypeError, ValueError, OSError) as ex:
        print(f'The response\'s answers (the respond tool\'s JSON, or {{"rows": [[no, question, response, documents]]}}): {ex}')
        return 1
    f = Path(work) / LETTERS
    letters = read(f) or []
    if not letters:
        print('No letter recorded: `points` first.')
        return 1
    last, done = letters[-1], 0
    by_no = {str(r[0]).strip(): r for r in rows if r}
    for q in last['points']:
        r = by_no.get(q['no'])
        if r and len(r) > 2 and str(r[2]).strip():
            q.update(state='answered', answer=str(r[2]).strip()[:1000], documents=str(r[3]).strip()[:300] if len(r) > 3 else None)
            done += 1
    write(f, letters)
    st = load(work)
    event(st, 'result', f'الرد على خطاب الهيئة يجيب عن {done} من {len(last["points"])} نقطة.', plain_text='كُتب الرد على خطاب الهيئة.')
    save(work, st)
    return 0


def learn(work):
    """Each point the authority raised, as one record of the desk's shared `learned` (the session writes them with ArtifactData,
    batch set): {country, authority, dosage form, CTD, the point, the letter's date} — no product, company or person.
    Prints the records; writes them to <work>/learn-out.json."""
    letters = read(Path(work) / LETTERS) or []
    dj = read(Path(work) / 'dossier.json') or {}
    E = dj.get('ectd') or {}
    country = (E.get('country') or (read(Path(work) / 'country.json') or {}).get('code') or 'EG').upper()
    form = (E.get('product') or {}).get('dosageform') or None
    out = []
    for L in letters:
        for q in L['points']:
            key = hashlib.sha256(f"{country}|{q.get('ctd') or ''}|{q['text']}".encode('utf-8')).hexdigest()[:24]
            out.append({'collection': 'learned', 'doc_id': key, 'data': {'country': country, 'ctd': q.get('ctd'), 'text': q['text'],
                                                                         'dosage_form': form, 'letter_date': L['date'], 'at': now()}})
    write(Path(work) / 'learn-out.json', out)
    print(json.dumps({'records': len(out), 'file': str(Path(work) / 'learn-out.json')}, ensure_ascii=False))
    return 0


def learned(work, arg):
    """The desk's shared `learned` records (read with ArtifactData) into this dossier: the model shows each as an anticipated
    question on the item its CTD section is in, for the same country."""
    try:
        x = load_json_arg(arg)
        rows = x if isinstance(x, list) else x.get('documents') or x.get('docs') or []
        recs = [dict(r.get('data') or r) for r in rows]
        recs = [{k: r.get(k) for k in ('country', 'ctd', 'text', 'dosage_form', 'letter_date')} for r in recs if r.get('text')]
    except (TypeError, ValueError, OSError, AttributeError) as ex:
        print(f'The learned records: a list of {{country, ctd, text, dosage_form, letter_date}} (or the listing): {ex}')
        return 1
    write(Path(work) / LEARNED, recs)
    print(f'{len(recs)} learned points kept.')
    return 0


def case(work, value, note=None):
    """His word on the case (the first gate): ok, or wrong with what is wrong."""
    if value not in ('ok', 'wrong'):
        print('ok or wrong')
        return 1
    st = load(work)
    st['case_check'] = {'ok': value == 'ok', 'note': (note or '').strip()[:400] or None, 'at': now()}
    event(st, 'question', 'أكّدتَ الحالة.' if value == 'ok' else f'قلتَ إن في الحالة خطأ: {(note or "").strip()}',
          plain_text='وصل رأيك في الحالة.')
    save(work, st)
    return 0


def status(work, value, headline=None):
    if value not in STATUSES:
        print('A status: ' + ', '.join(STATUSES))
        return 1
    st = load(work)
    st['status'] = value
    if value in ('stopped', 'failed'):
        st['stages'] = {k: ('waiting' if v == 'running' else v) for k, v in st['stages'].items()}
    if value == 'finished':
        st['finished'] = now()
    if headline is not None:
        st['headline'] = headline
        plain(st, headline, kind='status')
    save(work, st)
    return 0


def need(work, text):
    st = load(work)
    st.setdefault('needs_own', [])
    if text not in st['needs_own']:
        st['needs_own'].append(text)
        event(st, 'need', text, plain_text='ملاحظة جديدة تحتاج إليك.')
    save(work, st)
    return 0


def drop(work, words):
    """A need or a fault the session recorded and the work has settled since (a fault now fixed in the program, a document now
    supplied), taken off the page: each one that starts with these words — twelve characters at least, so that a word or
    two cannot take them all. The program's own needs (its reports) are counted again by `summary`, never dropped here."""
    words = (words or '').strip()
    if len(words) < 12:
        print('Give the first words of the need or the fault (twelve characters at least).')
        return 1
    st = load(work)
    needs = [n for n in st.get('needs_own', []) if not n.startswith(words)]
    faults = [e for e in st.get('errors_own', []) if not str(e.get('text', '')).startswith(words)]
    gone = len(st.get('needs_own', [])) - len(needs) + len(st.get('errors_own', [])) - len(faults)
    if not gone:
        print('No need or fault of the session starts with these words.')
        return 1
    st['needs_own'], st['errors_own'] = needs, faults
    save(work, st)
    print(f'dropped {gone}')
    return 0


def result(work, title, note, *opts):
    """One result in the page: a file of the page's asset store (--asset), a link (--url), or neither (where it is said in the
    note); --group puts it under its section (reports, outputs, country, written, pi, review)."""
    r = {'title': title, 'note': note}
    opts = list(opts)
    while opts:
        k = opts.pop(0)
        if k not in ('--asset', '--url', '--group') or not opts:
            print(__doc__)
            return 1
        r[k[2:]] = opts.pop(0)
    if r.get('group') not in (None,) + GROUPS:
        print('A group: ' + ', '.join(GROUPS))
        return 1
    st = load(work)
    st['results'] = [x for x in st['results'] if x.get('title') != title] + [r]
    event(st, 'result', f'نتيجة في الصفحة: {title}', plain_text='نتيجة جديدة في الصفحة.')
    save(work, st)
    return 0


def results(work, file):
    """Several results at once, from a JSON list [{title, note, asset | url, group}] (what `summary` printed under «upload»,
    with each uploaded file's asset id)."""
    try:
        got = json.loads(Path(file).read_text(encoding='utf-8'))
    except (OSError, ValueError) as e:
        print(f'{file}: not a JSON list ({e}).')
        return 1
    if not isinstance(got, list) or not all(isinstance(x, dict) and x.get('title') for x in got):
        print('results takes a JSON list of {title, note, asset | url, group}.')
        return 1
    st = load(work)
    given = {}
    for x in got:
        if x.get('group') not in (None,) + GROUPS:
            print(f"{x['title']}: a group is one of {', '.join(GROUPS)}")
            return 1
        given[x['title']] = {k: x[k] for k in ('title', 'note', 'asset', 'url', 'group') if x.get(k) is not None}
    # A section the list gives is the list's whole: an entry of it the list no longer has is gone (his run of 29/11: a title the
    # program had changed stayed beside its new one). A section it does not give, and an entry without one (a response to the
    # authority, a link), stay.
    groups = {x.get('group') for x in given.values() if x.get('group')}
    st['results'] = [x for x in st['results'] if x.get('group') not in groups and x['title'] not in given] + list(given.values())
    event(st, 'result', f'وُضعت النتائج في الصفحة: {len(given)} ملفًا.', plain=True)
    save(work, st)
    return 0


def cells(row, n):
    row = list(row) if isinstance(row, (list, tuple)) else [row]
    return [str(x) for x in (row + [''] * n)[:n]]


def summary(work):
    sys.path.insert(0, str(ENGINE))
    from dossier_engine.combined.common import Work
    w = Work(work)
    plan, e = w.load('plan.json', {}) or {}, w.load('ectd.json', {}) or {}
    val, fnd = w.load('validation.json', []) or [], w.load('findings.json', []) or []
    rec, rep = w.load('decide.json', {}) or {}, w.decisions().get('report') or {}
    s = {'pages': len(w.pages_text('read/ocr.txt')) or len(w.pages_text()), 'documents': len(plan.get('docs', [])),
         'left_out': len(plan.get('removed', [])), 'findings': len(fnd), 'leaves': len(e.get('leaves', [])) + len(e.get('m1', [])),
         'failed_rules': sum(1 for r in val if not r['ok'] and r.get('kind') == 'P/F')}
    if rec.get('model') not in (None, 'session') and rec.get('spent_usd_total') is not None:
        s['spent_usd'] = round(float(rec['spent_usd_total']), 2)             # Claude through the API; a session's decisions cost none
    found = [RULE_NEEDS.get(r['rule'], f'قاعدة راسبة في التحقق: {r["rule"]} (تفاصيلها في تقرير التسلسل).')
             for r in val if not r['ok'] and r.get('kind') == 'P/F']
    listed = todo_of(w.root, load(work))                       # the page's list of what is missing, by party (the review's)
    open_ctd = {i['ctd'] for g in (listed or {}).get('parties') or [] for i in g['items'] if i.get('ctd')}
    said_ctd = lambda t: bool(set(CTD_NO.findall(str(t))) & open_ctd)                   # noqa: E731
    # the values to confirm are the page's questions (`questions`), with their choices: not said again here
    for item, place, who in (cells(x, 3) for x in rep.get('company_gaps', [])):          # [what, where it is needed, who]
        if not (listed and said_ctd(place)):                                             # an item of the list already
            found.append(f'{item} — من {who}، لـ {place}')
    bd = w.load('build.json', {}) or {}                                                 # the build stage: what was written, what is left
    done_ctd = {x['ctd'] for x in bd.get('items') or [] if x['state'] == 'built' and x.get('ctd')}
    for item, state, who in (cells(x, 3) for x in rep.get('eg_m1_needs', [])):           # [Module 1 item, its state, who]
        if str(item).split(' ', 1)[0] not in done_ctd and not (listed and said_ctd(item)):   # written since, or in the list
            found.append(f'{item} ({state}) — من {who}')
    for x in bd.get('items') or []:
        name = (x.get('title') or {}).get('ar') or (x.get('title') or {}).get('en') or x['req']
        if x['state'] == 'built' and x.get('sign') and not listed:                       # the list shows it as a draft to sign
            found.append(f'توقيع الشركة وختمها على «{name}» ({x["req"]}): كتبه البرنامج جاهزًا للتوقيع.')
        if x['state'] == 'built' and x.get('gaps'):
            what = '؛ '.join(str((g.get('ar') or g.get('what')) if isinstance(g, dict) else g) for g in x['gaps'][:4])
            found.append(f'بيانات ناقصة في «{name}» ({x["req"]}) التي كتبها البرنامج: {what}')
        if x['state'] == 'cannot' and x.get('by') == 'claude' and not listed:            # in the list, under the company
            found.append(f'«{name}» ({x["req"]}) — من الشركة: {x.get("note")}')
        if x['state'] == 'later' and x.get('by') == 'claude':
            found.append(f'«{name}» ({x["req"]}) لم يُكتب في هذا التشغيل: {x.get("note")}')
    reports = sum(1 for x in bd.get('items') or [] if x['state'] == 'cannot' and x.get('by') == 'program')
    if reports and not listed:
        found.append(f'تقارير دراسات وسجلات تشغيلات مطلوبة يقدّمها أصحابها: {reports} (تفاصيلها في تقرير التسلسل).')
    todo = sum(1 for x in bd.get('items') or [] if x['state'] == 'to do')
    if todo:
        found.append(f'مستندات ناقصة تُصدرها الشركة لم تُكتب بعد: {todo} (مرحلة «بناء المستندات الناقصة»).')
    st = load(work)
    st['summary'] = s
    st['needs_found'] = found
    rj = w.load('report.json', {}) or {}
    seq = Path(e['sequence']).name if e.get('sequence') else '0000'
    files = []
    if rj.get('ctd'):
        files.append({'title': 'تقرير الملف (CTD)', 'note': 'PDF · ما فُعل في كل مستند، والملاحظات، وما يحتاج إلى تأكيد',
                      'file': rj['ctd']['pdf']})
    if rj.get('ectd'):
        files.append({'title': f'تقرير تسلسل eCTD {seq}', 'note': 'PDF · محتوى التسلسل، والتصحيحات، ونتيجة التحقق قاعدةً قاعدة',
                      'file': rj['ectd']['pdf']})
    if (w.report / 'model-report.pdf').exists() and (w.root / 'model.json').exists():      # the one model (desk/model.py), when it ran
        files.append({'title': 'نموذج الملف', 'note': 'PDF · كل متطلب بحالته ودليله ومرجعه، والحقائق ومواضعها، والتعارضات، والقرارات بأصحابها',
                      'file': str(w.report / 'model-report.pdf')})
    for f in files:
        f['bytes'] = Path(f['file']).stat().st_size
        f['fits_page'] = f['bytes'] <= ASSET_MOST
    dl = rj.get('deliver') or {}
    z = dl.get('zip')
    e4, cz = w.load('ectd40.json', {}) or {}, w.load('ctdzip.json', {}) or {}
    if e4:
        s['ectd40_failed_rules'] = e4['validation']['fail']
        s['ectd40_left_out'] = len(e4.get('left_out') or [])
    if w.load('outputs-failed.json') is not None:          # always written, empty too: a fault of an earlier run never stays on the desk
        s['outputs_failed'] = sorted(w.load('outputs-failed.json') or {})
    rv = w.load('review.json', {}) or {}
    if rv:
        s['review_verdict'] = rv.get('verdict')                              # ready, ready_with_risks, not_ready: «الآن» says it
        s['review_why'] = ((rv.get('why') or {}).get('ar') or '')[:300]
        s['review_critical'] = rv['counts'].get('critical', 0)
        s['review_major'] = rv['counts'].get('major', 0)
        s['parties_asked'] = sum(1 for p in rv.get('parties') or [] if p.get('letter'))
    if bd:
        s['built'] = sum(1 for x in bd.get('items') or [] if x['state'] == 'built')
        s['built_to_sign'] = sum(1 for x in bd.get('items') or [] if x['state'] == 'built' and x.get('sign'))
        s['built_signed'] = sum(1 for x in bd.get('items') or [] if x['state'] == 'built' and x.get('signed'))
        s['left_to_company'] = sum(1 for x in bd.get('items') or [] if x['state'] == 'cannot')
    g = e.get('global') or {}
    if g.get('layers'):
        s['global_failed_rules'] = sum(v.get('fail', 0) for v in g['layers'].values())
    if cz:
        s['ctd_required_missing'] = len(cz.get('required_missing', []))
        s['ctd_unplaced'] = len(cz.get('unplaced', []))
    st['summary'] = s
    save(work, st)
    outs = {k: {'file': dl[k], 'bytes': Path(dl[k]).stat().st_size} for k in ('zip', 'ectd40_zip', 'ctd_zip') if dl.get(k) and Path(dl[k]).exists()}
    for f in sorted(Path(dl['country_outputs']).iterdir()) if dl.get('country_outputs') else []:     # another country's (eBOX's full program)
        outs[f'country:{f.name}'] = {'file': str(f), 'bytes': f.stat().st_size}
    for x in bd.get('items') or [] if bd else []:                                       # what the build stage wrote: PDF and Word
        for k in ('pdf', 'docx'):
            if x['state'] == 'built' and x.get(k) and Path(x[k]).exists():
                outs[f'built:{Path(x[k]).name}'] = {'file': x[k], 'bytes': Path(x[k]).stat().st_size}
    for f in sorted(Path(dl['review']).iterdir()) if dl.get('review') else []:          # the assessor's reports and letters, the requests
        if f.suffix == '.pdf':
            outs[f'review:{f.name}'] = {'file': str(f), 'bytes': f.stat().st_size}
    letters = [{'party': p.get('key'), 'name': p.get('name'), 'file': p['letter']} for p in (rv.get('parties') or [])
               if p.get('letter') and Path(p['letter']).exists()]                    # one request letter a party: `letter` after upload
    print(json.dumps({'summary': s, 'needs': st['needs'], 'reports': files, 'zip': outs.get('zip'), 'outputs': outs, 'letters': letters,
                      'upload': to_upload(w, files, outs, bd, rv)}, ensure_ascii=False, indent=1))
    return 0


def to_upload(w, files, outs, bd, rv):
    """Every result the page shows, in its section: {group, title, note, file, bytes, fits} — `fits`: within the page's asset store
    (20 MiB a file); a file that does not fit is said where it is (Google Drive when the scheduled task has it, else this session)."""
    out = [{'group': 'reports', 'title': f['title'], 'note': f['note'], 'file': f['file']} for f in files]
    for k, o in outs.items():                          # the three outputs: the submission package (`package`), not results
        if k.startswith('country:'):
            out.append({'group': 'country', 'title': k.split(':', 1)[1], 'note': 'مخرجات الدولة الأخرى (نسخة عمل)', 'file': o['file']})
    for x in bd.get('items') or [] if bd else []:
        if x.get('state') != 'built':
            continue
        name = (x.get('title') or {}).get('ar') or (x.get('title') or {}).get('en') or x['req']
        of = f" — {x['substance']}" if x.get('substance') else ''          # one a drug substance: each its own line
        how = 'جاهز للتوقيع' if x.get('sign') else 'موقّع ومختوم' if x.get('signed') else 'كتبه البرنامج'
        for k, kind in (('pdf', 'PDF'), ('docx', 'Word')):
            if x.get(k) and Path(x[k]).exists():
                out.append({'group': 'written', 'title': f'{name}{of} ({x["req"]}) — {kind}', 'note': how, 'file': x[k]})
    for p in (w.load('fixed.json', {}) or {}).get('pi') or []:
        for k, kind in (('pdf', 'PDF'), ('docx', 'Word')):
            if p.get(k) and Path(p[k]).exists():
                out.append({'group': 'pi', 'title': f"{p.get('title') or p.get('type')} — {kind}", 'note': 'كتبها البرنامج على التركيب المعتمد',
                            'file': p[k]})
    dept = {d.get('dept'): d.get('name') for d in (rv or {}).get('desks') or []}
    for k, o in outs.items():
        if k.startswith('review:'):
            f = Path(o['file']).name
            kind, d = (f[:-4].split('-', 1) + [''])[:2]
            if kind in ('report', 'letter'):
                out.append({'group': 'review', 'title': ('تقرير المقيّم' if kind == 'report' else 'خطاب ملاحظات المقيّم') + f' — {dept.get(d) or d}',
                            'note': 'كما يراجع مقيّم الهيئة الملف', 'file': o['file']})
    seen = {}                       # a title is the page's key for a result: two files never share one (the later hid the earlier)
    for x in out:
        n = seen[x['title']] = seen.get(x['title'], 0) + 1
        if n > 1:
            x['title'] = f"{x['title']} ({n})"
        x['bytes'] = Path(x['file']).stat().st_size
        x['fits'] = x['bytes'] <= ASSET_MOST
    return out


def keep(work):
    w = Path(work).resolve()
    rd = lambda n: json.loads((w / n).read_text(encoding='utf-8')) if (w / n).exists() else None   # noqa: E731
    out = where(w) / 'decisions.json'
    write(out, {'kind': 'ebox-decisions', 'version': 1, 'kept': now(), 'dossier': rd('dossier.json'), 'decide': rd('decide.json'),
                'pi_content': rd('decisions/pi-content.json')})
    print(f'decisions: {out}')
    return 0


def kept(work, asset):
    st = load(work)
    st['kept'] = {'asset': asset, 'at': now()}
    save(work, st)
    return 0


def restore(work, file):
    d = json.loads(Path(file).read_text(encoding='utf-8'))
    if d.get('kind') != 'ebox-decisions':
        print('This is not a decisions file kept by the desk (keep).')
        return 2
    w = Path(work).resolve()
    for name, key in (('dossier.json', 'dossier'), ('decide.json', 'decide'), ('decisions/pi-content.json', 'pi_content')):
        if d.get(key) is not None:
            (w / name).parent.mkdir(parents=True, exist_ok=True)
            write(w / name, d[key])
    print(f'restored into {w}: the decisions of {d.get("kept")}')
    return 0


def private(work, value):
    if value not in ('on', 'off'):
        print(__doc__)
        return 1
    st = load(work)
    st['private'] = value == 'on'
    save(work, st)
    return 0


def intake(work, text):
    """What the owner said of the case when he started the dossier (the page's «عن الملف»): kept as intake.json, given to Claude
    in the decide stage as his word (not guessed, not asked again)."""
    try:
        got = json.loads(text) if text.strip() else {}
    except ValueError:
        print('intake takes a JSON object, as dossiers/<id>.intake gives it.')
        return 1
    if not isinstance(got, dict):
        print('intake takes a JSON object, as dossiers/<id>.intake gives it.')
        return 1
    out = {}
    for k, allowed in INTAKE_KEYS.items():
        v = str(got.get(k) or '').strip()[:160]
        if v and (allowed is None or v in allowed):
            out[k] = v
    w = Path(work).resolve()
    w.mkdir(parents=True, exist_ok=True)
    write(w / 'intake.json', out)
    print(f'intake: {json.dumps(out, ensure_ascii=False)}')
    return 0


def answer(work, q, value):
    st = load(work)
    known = {x['id'] for x in questions(work, st)}
    if q not in known:
        print(f'{q}: not a question of this dossier ({", ".join(sorted(known)) or "none"}).')
        return 1
    st.setdefault('answers', {})[q] = {'value': value.strip()[:300], 'at': now()}
    plain(st, 'وصل اختيار المالك لسؤال من أسئلة الملف.')
    save(work, st)
    return 0


def applied(work, q, note=None):
    st = load(work)
    a = (st.get('answers') or {}).get(q)
    if not a:
        print(f'{q}: no answer recorded (answer first).')
        return 1
    a.update(applied=True, note=(note or '').strip()[:300] or None, applied_at=now())
    event(st, 'question', 'طُبّق اختيارك' + (f': {note.strip()}' if (note or '').strip() else '.'), plain_text='طُبّق اختيارك في الملف.')
    save(work, st)
    return 0


def letter(work, key, asset):
    if not re.fullmatch(r'[0-9a-f]{32}', asset or ''):
        print('An asset id is 32 hexadecimal characters (the upload result).')
        return 1
    st = load(work)
    st.setdefault('letters', {})[key] = asset
    # the party by the name the missing list gives it (30/11: «إلى authority», «إلى other» — its key, in English)
    party = next((p for p in (read(Path(work) / 'review.json') or {}).get('parties') or [] if (p.get('key') or p.get('kind')) == key), {})
    name = party.get('name') or PARTY_AR.get(party.get('kind') or key.split(':', 1)[0]) or 'الجهة المعنية'
    event(st, 'result', f'خطاب الطلب إلى {name} في الصفحة.', plain_text='خطاب طلب جديد في الصفحة.')
    save(work, st)
    return 0


def error(work, text, stage_name=None):
    if stage_name is not None and stage_name not in STAGES:
        print(f'A stage: {", ".join(STAGES)}')
        return 1
    st = load(work)
    st.setdefault('errors_own', []).append({'stage': stage_name, 'text': text.strip()[:400], 'at': now()})
    event(st, 'error', text, plain_text='تعذّر جزء من العمل؛ التفاصيل في جلسة العمل.')
    save(work, st)
    return 0


def country(work, code):
    """The country the page asked for (dossiers/<id>.country): kept as country.json, read by the ectd stage's hand-over to eBOX's
    full program. Egypt's three outputs are made whatever it is."""
    code = (code or 'EG').strip().upper()
    if not re.fullmatch(r'[A-Z]{2}', code):
        print('A country is two letters, such as EG, SA or DE.')
        return 1
    w = Path(work).resolve()
    w.mkdir(parents=True, exist_ok=True)
    (w / 'country.json').write_text(json.dumps({'code': code}), encoding='utf-8')
    print(f'country {code}')
    return 0


def say(work, text):
    """One line of Claude's own work (reading pages, deciding, writing a document), shown in the page as it happens."""
    text = (text or '').strip()
    if not text:
        print('say takes one line of what you are doing now.')
        return 1
    st = load(work)
    event(st, 'claude', text, plain_text='Claude يعمل على الملف.')
    save(work, st)
    return 0


def pulse(work):
    """While a stage runs in the background: the lines it has said so far into «كل ما يحدث» (then send the patch)."""
    w = Path(work).resolve()
    st = load(w)
    cur = next((s for s in STAGES if st['stages'].get(s) == 'running'), None)
    live = where(w) / f'{cur}.live' if cur else None
    if live and live.exists():
        got = lines_of(live.read_text(encoding='utf-8', errors='replace'), w)
        seen = st.setdefault('live_seen', {}).get(cur, 0)
        for at, text in got[seen:]:
            event(st, 'say', text, at=at)
        st['live_seen'][cur] = len(got)
        print(f'{cur}: {len(got) - seen} new line(s)')
    save(w, st)
    return 0


REQ_ID = re.compile(r'[A-Za-z0-9_-]{4,80}')


def took(work, rid, what):
    """His request reached this session and its work begins: the page shows it on the request («وصل — بدأ العمل عليه»)."""
    if not REQ_ID.fullmatch(rid or ''):
        print('A request id is the page\'s «الطلب: <id>» line.')
        return 1
    st = load(work)
    st.setdefault('requests', {})[rid] = {'took': now(), 'what': (what or '').strip()[:80]}
    event(st, 'request', f'وصل طلبك «{(what or "").strip()[:80]}» وبدأ العمل عليه.', ref=rid, plain=True)
    save(work, st)
    return 0


def done(work, rid, outcome):
    """That request carried out: when, and what came of it (one line, formal Arabic)."""
    if not REQ_ID.fullmatch(rid or ''):
        print('A request id is the page\'s «الطلب: <id>» line.')
        return 1
    st = load(work)
    r = st.setdefault('requests', {}).setdefault(rid, {'took': now(), 'what': ''})
    r.update(done=now(), outcome=(outcome or '').strip()[:300])
    event(st, 'request', f'انتهى طلبك «{r.get("what") or ""}»: {r["outcome"]}', ref=rid, plain_text=f'انتهى طلبك «{r.get("what") or ""}».')
    save(work, st)
    return 0


AR_DIGITS = str.maketrans('0123456789', '٠١٢٣٤٥٦٧٨٩')
ENDED = {'finished': 'اكتمل الإعداد', 'needs': 'انتهى التشغيل', 'failed': 'تعذّر التشغيل', 'stopped': 'توقّف التشغيل',
         'running': 'يعمل الآن', 'queued': 'في الانتظار', 'requested': 'أُرسل الطلب'}


def waiting_of(work, st):
    """What waits for him, counted as the page counts it: the questions still open (his decisions among them), the drafts his
    company signs, his company's documents (a decision is not a document), the other parties' documents."""
    out = {'questions': sum(1 for q in questions(work, st) if q.get('state') == 'open'), 'drafts': 0, 'own': 0, 'others': 0}
    for g in (todo_of(work, st) or {}).get('parties') or []:
        for i in g.get('items') or []:
            s = i.get('state')
            if s in ('arrived', 'decide'):
                continue
            out['drafts' if s == 'draft' else 'own' if g.get('kind') == 'company' else 'others'] += 1
    return out


def notice(work, name=None):
    """His words of 29/11: «تنبيه على موبايلك لما تشغيلة تخلص، أو لما يبقى فيه حاجة مستنياك». The one line the session sends
    to his phone at a run's end (PushNotification, WORKER.md §4 step 9): the dossier, how the run ended, what waits for him —
    formal Arabic, one line, no markdown, under 200 characters."""
    st = load(work)
    name = re.sub(r'\s+', ' ', (name or '').strip()) or 'ملفك'
    name = name if len(name) <= 40 else name[:39] + '…'
    if (st.get('assessment') or {}).get('state') == 'waiting':      # not an end: the work waits for his review
        print(f'{name}: التقييم الأولي جاهز، ويقف العمل حتى تراجعه وتعتمده. التفاصيل في مكتب eBOX.'.translate(AR_DIGITS))
        return 0
    head = f"{name}: {ENDED.get(st.get('status'), 'انتهى التشغيل')}"
    bad = next((k for k in STAGES if (st.get('stages') or {}).get(k) == 'failed'), None)
    if st.get('status') == 'failed' and bad:
        head += f' في «{NAMES[bad]}»'
    w = waiting_of(work, st)
    bits = [f'{t}: {w[k]}' for k, t in (('questions', 'أسئلة لك'), ('drafts', 'مسودات للتوقيع'), ('own', 'مستندات من شركتك'),
                                          ('others', 'من جهات أخرى')) if w[k]]
    line = head + '. ' + (' — '.join(bits) + '.' if bits else 'لا شيء ينتظرك.')
    tail = ' التفاصيل في مكتب eBOX.'
    line = (line + tail if len(line + tail) < 200 else line[:199]).translate(AR_DIGITS)
    print(line)
    return 0


def pdf_part(raw, part_name, label):
    """A part of a large file inside a valid PDF: one page that says what it is, and the part as the PDF's attachment (an embedded
    file stream, stored as it is). Returns the PDF's bytes and where the part's own bytes begin in it."""
    nm = part_name.encode('ascii', 'replace')
    text = f'BT /F1 11 Tf 40 800 Td ({label}) Tj ET'.encode('latin-1', 'replace')
    objs = [b'<< /Type /Catalog /Pages 2 0 R /Names << /EmbeddedFiles << /Names [(' + nm + b') 5 0 R] >> >> /PageMode /UseAttachments >>',
            b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
            b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 6 0 R >> >> >>',
            b'<< /Length ' + str(len(text)).encode() + b' >>\nstream\n' + text + b'\nendstream',
            b'<< /Type /Filespec /F (' + nm + b') /UF (' + nm + b') /EF << /F 7 0 R >> >>',
            b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>']
    out, offsets = bytearray(b'%PDF-1.7\n%\xe2\xe3\xcf\xd3\n'), []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += f'{i} 0 obj\n'.encode() + body + b'\nendobj\n'
    offsets.append(len(out))
    out += (b'7 0 obj\n<< /Type /EmbeddedFile /Subtype /application#2Foctet-stream /Length ' + str(len(raw)).encode()
            + b' /Params << /Size ' + str(len(raw)).encode() + b' >> >>\nstream\n')
    at = len(out)
    out += raw + b'\nendstream\nendobj\n'
    xref = len(out)
    out += b'xref\n0 8\n0000000000 65535 f \n' + b''.join(f'{o:010d} 00000 n \n'.encode() for o in offsets)
    out += f'trailer\n<< /Size 8 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode()
    return bytes(out), at


def sha_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def is_asset(v):
    return bool(re.fullmatch(r'[0-9a-f]{32}', str(v or '')))


def package(work, room=None, leave=''):
    """The submission package for the page: each output zip cut into parts of PART_MOST bytes, each part a PDF (`pdf_part`) in
    desk/package/, with the zip's and each part's SHA-256 and where each part's bytes are in its PDF (package.json). An output
    the recorded package already holds with these very bytes keeps its parts in the store (`kept`: nothing to upload again).
    The recorded parts of every other output are an earlier run's: the record stops naming them at once (so they are never
    counted twice), and they are printed under `delete`, to delete before the upload — their room is the new package's (an
    earlier package left a large dossier no room for its new one: the vaccine's of 7/12). `room`: the asset store's free bytes —
    an output that would leave less than ROOM_KEEP is left out, and said. `leave`: outputs (their keys, comma-separated) whose
    room in the store goes to another dossier's package, at his word (15/12: «شيلها و كمل الملف» — one dossier's sequence made
    room for another's CTD copy): their parts are printed under `delete` even when they are these very bytes, the record says
    they did not fit, and the room they free is the other dossier's, never counted here. Prints the parts to upload, in order."""
    w = Path(work)
    out = [k.strip() for k in str(leave or '').split(',') if k.strip()]
    if [k for k in out if k not in {k for k, _, _ in PACKAGE}]:
        print('Not an output of the package: ' + ', '.join(k for k in out if k not in {k for k, _, _ in PACKAGE})
              + ' (the outputs: ' + ', '.join(k for k, _, _ in PACKAGE) + ').')
        return 1
    dl = (read(w / 'report.json') or {}).get('deliver') or {}
    d = w / 'desk' / 'package'
    for f in d.glob('*.pdf') if d.exists() else []:
        f.unlink()
    d.mkdir(parents=True, exist_ok=True)
    st = load(work)
    had = st.get('package') if isinstance(st.get('package'), dict) else {}
    was = [o for o in had.get('outputs') or [] if isinstance(o, dict)]
    files = {k: Path(dl[k]) for k, _, _ in PACKAGE if dl.get(k) and Path(dl[k]).is_file()}
    shas = {}
    same = {}
    for o in was:
        k, parts = o.get('key'), o.get('parts')
        if k in out:
            continue
        if k in files and isinstance(parts, list) and parts and all(isinstance(x, dict) and is_asset(x.get('asset')) for x in parts):
            if k not in shas:
                shas[k] = sha_file(files[k])
            if o.get('sha256') == shas[k]:
                same[k] = o
    gone = [x for o in was if same.get(o.get('key')) is not o for x in o.get('parts') or [] if isinstance(x, dict) and is_asset(x.get('asset'))]
    ours = [x for o in was if same.get(o.get('key')) is not o and o.get('key') not in out for x in o.get('parts') or []
            if isinstance(x, dict) and is_asset(x.get('asset'))]                     # the room a given-away output frees is not ours
    left = int(room) + sum(int(x.get('length') or 0) for x in ours) - ROOM_KEEP if room not in (None, '') else None
    plan, out_of_room = [], []
    for key, title, note in PACKAGE:
        f = files.get(key)
        if not f:
            continue
        size = f.stat().st_size
        if key in out:
            out_of_room.append(title)
            continue
        if key in same:
            o = same[key]
            plan.append({'key': key, 'title': title, 'note': note, 'filename': f.name, 'bytes': size, 'sha256': o['sha256'],
                         'parts': [{k: x.get(k) for k in ('asset', 'offset', 'length', 'sha256')} for x in o['parts']]})
            continue
        if left is not None and size > left:
            out_of_room.append(title)
            continue
        left = None if left is None else left - size
        n, h, parts = max(1, -(-size // PART_MOST)), hashlib.sha256(), []
        with open(f, 'rb') as fh:
            for i in range(n):
                raw = fh.read(PART_MOST)
                h.update(raw)
                name = f'{key}-{i + 1:02d}.pdf'
                pdf, at = pdf_part(raw, f'{f.name}.part{i + 1:02d}', f'eBOX - {f.name} - part {i + 1} of {n}')
                (d / name).write_bytes(pdf)
                parts.append({'file': name, 'offset': at, 'length': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()})
        plan.append({'key': key, 'title': title, 'note': note, 'filename': f.name, 'bytes': size, 'sha256': h.hexdigest(), 'parts': parts})
    write(d / 'package.json', {'outputs': plan, 'out_of_room': out_of_room})
    if gone:
        st['package'] = {**had, 'outputs': [o for o in was if same.get(o.get('key')) is o]} if same else None
        save(work, st)
    print(json.dumps({'upload': [str(d / x['file']) for o in plan for x in o['parts'] if x.get('file')],
                      'bytes': sum(o['bytes'] for o in plan if o['key'] not in same), 'out_of_room': out_of_room,
                      'kept': [o['title'] for o in plan if o['key'] in same], 'delete': [x['asset'] for x in gone]},
                     ensure_ascii=False, indent=1))
    return 0


def packaged(work, file):
    """The parts uploaded — `file`: a JSON object, each part's file name (as `package` printed it) → its asset id (`{}` when it
    printed none to upload) — recorded with the parts it kept as the page's «حزمة التقديم», with the review's readiness and what
    the store had no room for (when it had room for none, that alone). The part files are removed (the store has them); prints
    the previous package's assets that nothing points at any more, to delete."""
    w = Path(work)
    d = w / 'desk' / 'package'
    plan = read(d / 'package.json')
    if not plan or not (plan.get('outputs') or plan.get('out_of_room')):
        print('No package here: `package` first.')
        return 1
    ids = read(Path(file))
    ids = ids if isinstance(ids, dict) else {}
    lost = [str(x.get('file')) for o in plan['outputs'] for x in o['parts'] if not is_asset(x.get('asset')) and not is_asset(ids.get(x.get('file')))]
    if lost:
        print('Not uploaded (no asset id): ' + ', '.join(lost))
        return 1
    st = load(work)
    old = {x['asset'] for o in (st.get('package') or {}).get('outputs') or [] for x in o.get('parts') or [] if x.get('asset')}
    rv = read(w / 'review.json') or {}
    late = plan.get('out_of_room') or []
    st['package'] = {'at': now(), 'verdict': rv.get('verdict'), 'why': ((rv.get('why') or {}).get('ar') or '')[:300],
                     'out_of_room': late,
                     'outputs': [{**{k: o[k] for k in ('key', 'title', 'note', 'filename', 'bytes', 'sha256')},
                                  'parts': [{'asset': x['asset'] if is_asset(x.get('asset')) else ids[x['file']], 'offset': x['offset'],
                                             'length': x['length'], 'sha256': x['sha256']} for x in o['parts']]} for o in plan['outputs']]}
    if plan['outputs']:
        event(st, 'result', 'حزمة التقديم في الصفحة: ' + '، '.join(o['title'] for o in plan['outputs']) + '.',
              plain_text='حزمة التقديم في الصفحة.')
    else:
        event(st, 'result', 'لم تتسع مساحة الصفحة لشيء من حزمة التقديم: ' + '، '.join(late) + '.',
              plain_text='لم تتسع مساحة الصفحة لحزمة التقديم.')
    save(work, st)
    for o in plan['outputs']:
        for x in o['parts']:
            if x.get('file'):
                (d / x['file']).unlink(missing_ok=True)
    new = {x['asset'] for o in st['package']['outputs'] for x in o['parts']}
    print(json.dumps({'delete': sorted(old - new)}, indent=1))
    return 0


def main(argv):
    cmds = {'private': (private, 2, 2), 'start': (start, 2, 3), 'stage': (stage, 2, 3), 'mark': (mark, 3, 4), 'status': (status, 2, 3), 'need': (need, 2, 2), 'drop': (drop, 2, 2),
            'result': (result, 3, 7), 'results': (results, 2, 2), 'summary': (summary, 1, 1), 'keep': (keep, 1, 1), 'kept': (kept, 2, 2), 'restore': (restore, 2, 2),
            'country': (country, 2, 2), 'intake': (intake, 2, 2), 'answer': (answer, 3, 3), 'applied': (applied, 2, 3),
            'letter': (letter, 3, 3), 'error': (error, 2, 3), 'say': (say, 2, 2), 'pulse': (pulse, 1, 1), 'took': (took, 3, 3),
            'done': (done, 3, 3), 'notice': (notice, 1, 2), 'package': (package, 1, 3), 'packaged': (packaged, 2, 2),
            'updated': (updated, 1, 1), 'model': (model, 1, 2), 'choice': (choice, 3, 5), 'case': (case, 2, 3), 'sent': (sent, 2, 3),
            'submit': (submit, 2, 3), 'tracking': (tracking, 2, 2), 'points': (points, 2, 2), 'answered': (answered, 2, 2),
            'learn': (learn, 1, 1), 'learned': (learned, 2, 2), 'assess': (assess, 1, 1), 'assessed': (assessed, 1, 2)}
    if not argv or argv[0] not in cmds:
        print(__doc__)
        return 1
    fn, least, most = cmds[argv[0]]
    args = argv[1:]
    if not least <= len(args) <= most or (argv[0] == 'result' and len(args) % 2 == 0):
        print(__doc__)
        return 1
    return fn(*args)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
