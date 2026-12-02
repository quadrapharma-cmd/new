"""One command for a product, run again after every file read (his words of 2/12: «ازاي اللي انت عملته ده يبقي أوامر جوا الكود تتنفذ
مع كل ملف»). Claude reads a new paper page by page and adds its reading to the product's register (`readings.py add`); then this runs every
step, in its order, on the whole product: the register checked (a broken one stops here), the state the approvals make, the requirements
path, the list made again (what was found on items that did not change is kept), the items closed by the rules, the documents written,
the validation numbers checked against their printouts, the findings put in the list — and one report in formal Arabic. Nothing in it is
done by hand, and the same papers give the same results.

    python3 sheet/run.py PRODUCT_DIR [--today YYYY-MM-DD] [--letterhead LETTERHEAD.docx]

PRODUCT_DIR holds readings.json (the register) and sheet.json (the product's sheet), and when there are: company.json (the company's sheet),
answers.json (his answers to the questions), list.json (the list as it stands, with Claude's findings). A validation report's reading may
carry {claims: its numbers as read, printouts: its printout files, relative to PRODUCT_DIR}. Results in PRODUCT_DIR/out: report.txt,
run.json, path.json, sheet.json (blanks filled from the papers), list.json (with the findings), findings.json, numbers.json, docs/."""
import argparse
import datetime
import json
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import chroma as CH  # noqa: E402
import close as CL  # noqa: E402
import docs as DC  # noqa: E402
import facts as F  # noqa: E402
import path as PA  # noqa: E402
import place as PL  # noqa: E402
import asks as RQS  # noqa: E402
import readings as RD  # noqa: E402
import requirements as RQ  # noqa: E402
import reply as RP  # noqa: E402
import round as RO  # noqa: E402
import variations as VA  # noqa: E402

STATE_AR = {'ready': 'جاهز', 'partial': 'ناقص جزئيًا', 'not_ready': 'غير موجود', 'written': 'كتبه البرنامج', 'checking': 'قيد الفحص'}
METHODS = ('P-10', 'R-03')                                  # the items the validation numbers belong to


def numbers(folder, rd):
    """Each validation report read with its numbers (claims) checked against its printouts: [{file, pages, title, findings, missing}]."""
    out, cache = [], {}
    for f, d in RD.docs(rd, 'validation'):
        x = d.get('facts') or {}
        if not x.get('claims'):
            continue
        parsed, missing = {'injections': []}, []
        for p in x.get('printouts') or []:
            path = Path(p) if Path(p).is_absolute() else Path(folder) / p
            if not path.exists():
                missing.append(str(p))
                continue
            if str(path) not in cache:
                cache[str(path)] = CH.read_pdf(path)
            parsed['injections'] += cache[str(path)]['injections']
        out.append({'file': f.get('name'), 'pages': d.get('pages'), 'title': d.get('title'), 'findings': CH.check(parsed, x['claims']),
                    'missing': missing, 'injections': len(parsed['injections'])})
    return out


def company_files(folder, company):
    """The company's letterhead, stamp and signature as local files: each saved by its asset id in PRODUCT_DIR/company (sync.py pull lists
    what to fetch in company_files.json)."""
    out = {}
    for k in ('letterhead', 'stamp', 'signature'):
        v = (company or {}).get(k)
        if isinstance(v, dict) and v.get('id'):
            hit = sorted((Path(folder) / 'company').glob(f"{v['id']}.*"))
            if hit:
                out[k] = str(hit[0])
    return out


def run(folder, today=None, letterhead=None, build=False):
    """Every step on the product in PRODUCT_DIR; the summary (run.json) returned and every result written to PRODUCT_DIR/out."""
    folder = Path(folder)
    out = folder / 'out'
    out.mkdir(parents=True, exist_ok=True)

    def load(name):
        p = folder / name
        return json.loads(p.read_text(encoding='utf-8')) if p.exists() else None

    def save(name, x):
        (out / name).write_text(x if isinstance(x, str) else json.dumps(x, ensure_ascii=False, indent=1, default=str), encoding='utf-8')

    rd, sheet = load('readings.json'), load('sheet.json')
    if rd is None or sheet is None:
        raise SystemExit(f'readings.json and sheet.json are needed in {folder}')
    company, answers, old = load('company.json'), load('answers.json') or {}, load('list.json')
    now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    at = (today + 'T00:00:00Z') if today else now          # a given day (a test, a rerun) is the run's time; else the moment it ran
    today = today or now[:10]
    steps, t0 = [], time.perf_counter()

    def step(name):
        nonlocal t0
        steps.append({'step': name, 'seconds': round(time.perf_counter() - t0, 2)})
        t0 = time.perf_counter()

    bad = RD.problems(rd)
    if bad:                                                 # a register that is wrong about itself is put right before anything is decided
        summary = {'today': today, 'stopped': 'register', 'problems': bad}
        save('report.txt', 'توقّف التشغيل: سجل القراءة فيه ما يلزم تصحيحه قبل أي خطوة:\n' + '\n'.join('- ' + p for p in bad))
        save('run.json', summary)
        return summary
    cover = RD.coverage(rd)
    step('السجل')
    S = F.state(rd, answers, today)
    filled, diffs = F.fill(sheet, S)                         # his word kept where he wrote one; the difference said
    step('الحال')
    P = PA.assess(rd, sheet, answers, today)
    step('المسار')
    work, case = answers, filled                              # the answers and the sheet the list, the closing and the documents see
    if filled.get('submission') == 'variation':               # a variation: its own list, made from the state after the change it files
        work = {**answers, **{i: 'filed' for i in VA.to_file(P['variations'])}}
        case, _ = F.fill(sheet, F.state(rd, work, today), prefer='papers')
        lst = RQ.make_list(case, company, at=at, keep=old, variation=VA.list_of(case, P['variations']))
    else:
        lst = RQ.make_list(filled, company, at=at, keep=old)
    step('القائمة')
    closed = CL.close(rd, lst, work, today, company=company)
    step('قفل البنود')
    written = DC.write(rd, lst, out / 'docs', company, letterhead, work, today, company_files(folder, company), load('inputs.json'))
    step('المستندات')
    nums = numbers(folder, rd)
    step('أرقام التحقق')
    status = dict(closed['status'])
    for k, w in written.items():                              # a document written beside an item's papers keeps the item's state
        status[k] = ({**status[k], 'why': status[k]['why'] + ' ' + w['why'], **{x: w[x] for x in ('files', 'pdfs') if w.get(x)}}
                     if w.get('keep_state') and k in status else w)
    notes = [f"«{n['title']}»: {len(n['findings'])} ملاحظة في الأرقام" for n in nums if n['findings']]
    for i in lst['items']:
        if i.get('req') in METHODS and i['key'] in status and notes:
            s = status[i['key']]
            status[i['key']] = {**s, 'state': 'partial' if s['state'] == 'ready' else s['state'], 'why': s['why'] + ' ' + '؛ '.join(notes) + '.'}
    mine = {k for k, v in (lst.get('status') or {}).items() if (v or {}).get('by') == 'claude'}   # Claude's own look on an item (by: claude)
    status = {k: v for k, v in status.items() if k not in mine}                                    # stays over the rule's, till he lifts it
    letters = RP.letters_of(rd, lst, answers, today)          # after submission: each open point of the authority's letters on its items
    status = RP.apply(status, letters)
    lst['status'] = {k: v for k, v in (lst.get('status') or {}).items() if k not in status}       # a rule's finding replaces the old one
    final = RO.apply(lst, {'read': [], 'status': status, 'note': 'تشغيل run.py'}, at=at)            # (its papers too)
    step('القائمة بالنتائج')
    save('list.json', final)
    save('findings.json', {'read': [], 'status': status, 'note': 'تشغيل run.py'})
    placement = PL.place(folder)                              # each paper cut into its item, each written document as PDF
    step('التسكين')
    asks = RQS.write(folder, company, company_files(folder, company))     # one request per party for what it still has to give
    step('طلبات الأوراق')
    drafts = {}
    if letters:                                               # the reply to each letter with an open point, drafted point by point
        drafts = RP.write(letters, final, final['status'], rd, out / 'replies', company,
                          {**company_files(folder, company), **({'letterhead': letterhead} if letterhead else {})})
        step('خطابات الهيئة')
    save('letters.json', [{**x, 'draft': Path((drafts.get(x['ref']) or {}).get('file') or '').name or None} for x in letters])   # [] too
    record = None
    if build:                                                 # the working copy of the dossier: CTD, eCTD and their checks
        import dossier as DO
        record = DO.build(case, final, placement['placed'], out / 'dossier', at=at, inputs=load('inputs.json'))
        step('بناء نسخة العمل')

    states = Counter(v['state'] for v in final['status'].values() if v)
    need = [i for i in final['items'] if i['word'] not in ('exempt', 'optional')]
    open_items = [i for i in need if (final['status'].get(i['key']) or {}).get('state') in (None, 'not_ready', 'partial')]
    by_party = {}
    for i in open_items:
        if (final['status'].get(i['key']) or {}).get('state') == 'not_ready':
            who = ('البيانات التي يكتب منها Claude (من شركتك أو المصنِّع)' if i['word'] == 'make'
                   else (i.get('from') or {}).get('name') or 'جهة لم تُحدَّد')
            by_party.setdefault(who, []).append(i)
    summary = {'today': today, 'made_at': at, 'files': len(cover), 'files_read': sum(1 for c in cover if c['complete']),
               'items': len(need), 'states': dict(states), 'no_state': sum(1 for i in need if not final['status'].get(i['key'])),
               'documents': sum(len(v.get('files') or []) for v in written.values()), 'numbers': sum(len(n['findings']) for n in nums),
               'questions': len(P['questions']), 'requests': len(asks['letters']), 'placed': len(placement['placed']), 'unplaced': len(placement['unplaced']),
               'letters': ({'letters': len(letters), 'open': sum(x['open'] for x in letters), 'drafts': len(drafts)} if letters else None),
               'dossier': ({'missing': len(record['missing']), 'refused': len(record['refused']), 'outputs': sorted(record['outputs']),
                            'validation': record['validation']} if record else None), 'steps': steps}

    L = [f"تقرير المنتج «{P['product']}» — {F.when(today)}", '',
         '■ القراءة',
         f"- الملفات: {len(cover)}، المقروء منها كاملًا: {summary['files_read']}."]
    for c in cover:
        if not c['complete']:
            L.append(f"- «{c['file']}»: " + (c['pending'] if c['pending'] else f"صفحات لم تُحسب: {c['missing']}"))
    L += ['', '■ الحال', F.report(S), '', '■ ' + PA.report(P), '', '■ البنود',
          f"- البنود المطلوب النظر فيها: {len(need)}؛ " + '، '.join(f"{STATE_AR.get(k, k)}: {n}" for k, n in states.most_common())
          + f"؛ بلا حكم بعد: {summary['no_state']}."]
    loose = [i for i in need if not final['status'].get(i['key'])]
    if loose:                                                  # no rule of the program judges them yet: Claude looks at them himself
        L.append('- بلا حكم بعد، إذ لا قاعدة لها في البرنامج، فيحكم فيها Claude بنفسه من الأوراق: '
                 + '، '.join(f"{i['ctd']} {i['title_ar']}" for i in loose) + '.')
    for who, xs in sorted(by_party.items(), key=lambda kv: -len(kv[1])):
        L.append((f"- تنقص {who}: " if who.startswith('البيانات') else f"- غير موجود، ويُطلب من {who}: ")
                 + '، '.join(sorted({f"{i['ctd']} {i['title_ar']}" for i in xs})))
    if any(v.get('files') for v in written.values()):
        L += ['', '■ المستندات التي كتبها البرنامج'] + [f"- {', '.join(Path(f).name for f in v['files'])}: {v['why']}" for v in written.values() if v.get('files')]
    if nums:
        L += ['', '■ أرقام التحقق مقابل مطبوعات الحقن']
        for n in nums:
            L.append(f"- «{n['title']}» («{n['file']}»، ص{n['pages']}): حُقن مقروءة {n['injections']}؛ ملاحظات {len(n['findings'])}"
                     + (f"؛ مطبوعات لم توجد: {', '.join(n['missing'])}" if n['missing'] else '') + '.')
            L += ['  • ' + x['ar'] for x in n['findings']]
    diffs = CL.CMP.compare(rd)
    if diffs:
        L += ['', f'■ ما تختلف فيه الأوراق التي يلزم أن تتفق ({len(diffs)})'] + ['- ' + x['ar'] for x in diffs]
    L += ['', '■ طلبات الأوراق من الجهات (خطاب لكل جهة، في out/requests)']
    L += [f"- {x['party']} ({'بالعربية' if x['lang'] == 'ar' else 'بالإنجليزية'}): " + '، '.join(x['items']) for x in asks['letters']]
    if asks['own']:
        L.append('- تعطيها شركتك، أو لم تُحدَّد جهتها: ' + '، '.join(asks['own']))
    if letters:
        L += ['', '■ ما بعد التقديم: خطابات الهيئة', RP.report(letters)]
        L += [f"- مسودة الرد على الخطاب {ref} (out/replies): {Path(d['file']).name}" for ref, d in drafts.items()]
    L += ['', '■ التسكين في البنود', f"- سُكّن {len(placement['placed'])} بندًا في ملفاتها (out/placed)؛ لم يُسكَّن {len(placement['unplaced'])}."]
    L += [f"  • {u['ctd']} {u['title']}: {u['why']}" for u in placement['unplaced']]
    if record:
        L += ['', '■ نسخة العمل من الملف (ليست للتقديم)', f"- البنود المطلوبة الناقصة: {len(record['missing'])}؛ الملفات المرفوضة: {len(record['refused'])}؛ "
              f"المخرجات: {', '.join(sorted(record['outputs'])) or 'لا شيء'}."]
        L += [f"  • فحص {k}: " + ('سليم' if v['ok'] else f"{v['fail']} خطأ") + (f"، {v['warn']} تنبيه" if v['warn'] else '') for k, v in record['validation'].items()]
    L += ['', '■ خطوات التشغيل: ' + '، '.join(f"{s['step']} ({s['seconds']} ث)" for s in steps)]

    save('report.txt', '\n'.join(L))
    save('path.json', {k: v for k, v in P.items() if k != 'state'})
    save('sheet.json', filled)
    save('numbers.json', nums)
    save('run.json', summary)
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('folder')
    ap.add_argument('--today')
    ap.add_argument('--letterhead')
    ap.add_argument('--build', action='store_true', help='also build the working copy of the dossier (CTD, eCTD, their checks)')
    a = ap.parse_args(argv)
    s = run(a.folder, a.today, a.letterhead, a.build)
    if s.get('stopped'):
        print('توقّف: سجل القراءة فيه ما يلزم تصحيحه:', *s['problems'], sep='\n- ')
        return 2
    print(f"الملفات {s['files']} (المقروء كاملًا {s['files_read']})؛ البنود {s['items']}: "
          + '، '.join(f"{STATE_AR.get(k, k)} {n}" for k, n in s['states'].items()) + f"، بلا حكم {s['no_state']}؛ "
          f"مستندات {s['documents']}؛ ملاحظات أرقام {s['numbers']}؛ أسئلة {s['questions']}. التقرير: {Path(a.folder) / 'out' / 'report.txt'}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
