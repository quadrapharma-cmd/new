"""The page and the product's folder kept in step (his words of 2/12: «ازاي اللي انت عملته ده يبقي أوامر جوا الكود تتنفذ مع كل ملف»).
Before a run, what the page holds — his product sheet, his company's sheet, the record of his files, words and answers (inputs), the list
as it stands with what Claude found on it — is put in the product's folder (`pull`); after the run, what it made — the list with its
findings, the requirements path with its questions, the reading register, the documents written and the numbers checked — becomes the
page's documents, written in one batch (`push` gives the batch's `writes` for the ArtifactData tool, one file per document). The database
tool reads and writes the page; this code only keeps the documents exact and the same every time.

    python3 sheet/sync.py pull DUMP_DIR SHEET_ID FOLDER
    python3 sheet/sync.py push FOLDER SHEET_ID [--versions lists=3,paths=1]

DUMP_DIR is where ArtifactData saved its reads (`out_dir`): DUMP_DIR/<collection>/<doc_id>.json, each the document's own fields. A
document that already exists in the page is written only pinned to the version last read (`--versions`, or FOLDER/versions.json)."""
import argparse
import datetime
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import readings as RD  # noqa: E402

COLLECTIONS = ('lists', 'paths', 'registers', 'outputs')


def load(p):
    p = Path(p)
    return json.loads(p.read_text(encoding='utf-8')) if p.exists() else None


def save(p, x):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(json.dumps(x, ensure_ascii=False, indent=1, default=str), encoding='utf-8')


def plain(doc):
    """A document as the page holds it: its own fields (a dump may also wrap them as {id, version, data})."""
    return RD.unwrap(doc) if isinstance(doc, dict) and isinstance(doc.get('data'), dict) else (doc or {})


def pull(dump, sheet_id, folder):
    """The page's documents for one product put in its folder; {what: path} of what was written."""
    dump, folder = Path(dump), Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    out = {}
    sheet = plain(load(dump / 'sheets' / f'{sheet_id}.json'))
    if not sheet:
        raise SystemExit(f'the product sheet {sheet_id} is not in {dump}/sheets')
    save(folder / 'sheet.json', {**sheet, 'id': sheet_id})
    out['sheet'] = str(folder / 'sheet.json')
    inputs = plain(load(dump / 'inputs' / f'{sheet_id}.json'))
    if inputs:
        save(folder / 'inputs.json', inputs)
        out['inputs'] = str(folder / 'inputs.json')
    answers = load(folder / 'answers.json') or {}                # what he said in the chat, then what he chose in the page
    for q, a in ((inputs or {}).get('answers') or {}).items():
        if isinstance(a, dict) and a.get('choice'):
            answers[q] = a['choice']
    if answers:
        save(folder / 'answers.json', answers)
        out['answers'] = str(folder / 'answers.json')
    lst = plain(load(dump / 'lists' / f'{sheet_id}.json'))
    if lst:
        save(folder / 'list.json', lst)
        out['list'] = str(folder / 'list.json')
    companies = {p.stem: plain(load(p)) for p in sorted((dump / 'companies').glob('*.json'))} if (dump / 'companies').exists() else {}
    cid = (lst or {}).get('company')
    company = companies.get(cid) if cid in companies else (max(companies.values(), key=lambda c: str(c.get('updated') or ''))
                                                          if companies else None)
    if company:
        save(folder / 'company.json', company)
        out['company'] = str(folder / 'company.json')
        need = {k: {'id': v['id'], 'name': v.get('name'), 'type': v.get('type')} for k in ('letterhead', 'stamp', 'signature')
                for v in [company.get(k)] if isinstance(v, dict) and v.get('id')
                and not list((folder / 'company').glob(f"{v['id']}.*"))}
        if need:                                          # the page's files to fetch into FOLDER/company, named by their asset id
            save(folder / 'company_files.json', need)
            out['company_files'] = str(folder / 'company_files.json')
    return out


def register(rd, made_at):
    files = []
    for c, f in zip(RD.coverage(rd), RD.unwrap(rd).get('files') or []):
        files.append({**{k: c[k] for k in ('file', 'pages', 'read', 'missing', 'how', 'pending', 'complete')}, 'docs': len(f.get('docs') or [])})
    return {'made_at': made_at, 'files': files}


def path_doc(P, made_at):
    keep = lambda d, ks: {k: d.get(k) for k in ks}      # noqa: E731
    return {'made_at': made_at, 'product': P.get('product'), 'case': {'ar': (P.get('case') or {}).get('ar') or []},
            'apis': [{**keep(a, ('name', 'class', 'need', 'ar', 'asks', 'levels')),
                      'makers': [keep(m, ('name', 'state', 'option')) for m in a.get('makers') or []]} for a in P.get('apis') or []],
            'equivalence': keep(P.get('equivalence') or {}, ('basis', 'ar')),
            'branches': [keep(b, ('id', 'what', 'kind', 'ar', 'notes')) for b in P.get('branches') or []],
            'differences': [{'field': d.get('field'), 'ar': d.get('ar')} for d in P.get('differences') or []],
            'questions': [keep(q, ('id', 'ar', 'choices', 'effect')) for q in P.get('questions') or []],
            'variations': variations_doc(P.get('variations')), 'notes': P.get('notes') or []}


def variations_doc(V):
    """The variations path as the page shows it: each change with the authority's items for it, their class, conditions and asks."""
    if not V:
        return {}
    keep = lambda d, ks: {k: d.get(k) for k in ks}      # noqa: E731
    return {**keep(V, ('class', 'class_ar', 'submission_type', 'mode', 'notes')),
            'changes': [{**keep(c, ('id', 'kind', 'what', 'stage', 'deadline', 'overdue', 'class', 'notes')),
                         'items': [{**keep(v, ('id', 'pac', 'request', 'conditions')), 'asks': [keep(a, ('text', 'place')) for a in v.get('asks') or []]}
                                   for v in c.get('items') or []]} for c in V.get('changes') or []]}


def outputs_doc(lst, findings, numbers, summary, made_at, letters=None):
    by_key = {i['key']: i for i in lst.get('items') or []}
    docs = []
    for k, v in (findings.get('status') or {}).items():
        pdf = {Path(x).stem: Path(x).name for x in v.get('pdfs') or []}
        for f in v.get('files') or []:
            i = by_key.get(k) or {}
            docs.append({'name': Path(f).name, 'pdf': pdf.get(Path(f).stem), 'item': k, 'ctd': i.get('ctd'), 'title': i.get('title_ar'),
                         'why': v.get('why')})
    keep = lambda d, ks: {k: d.get(k) for k in ks}      # noqa: E731
    letters = [{**keep(x, ('ref', 'date', 'due', 'days_left', 'overdue', 'open', 'draft')),
                'points': [keep(p, ('no', 'text', 'ctd', 'state', 'items')) for p in x.get('points') or []]} for x in letters or []]
    return {'made_at': made_at, 'documents': docs, 'numbers': numbers or [], 'letters': letters,
            'counts': {k: summary.get(k) for k in ('items', 'states', 'no_state', 'documents', 'numbers', 'questions')}}


def push(folder, sheet_id, versions=None):
    """The page's four documents for the product, from its run, and the batch that writes them: [{op, collection, doc_id, file_path,
    if_version?}]. A document the page already holds is pinned to its last-read version."""
    folder = Path(folder)
    out = folder / 'out'
    summary = load(out / 'run.json')
    if not summary or summary.get('stopped'):
        raise SystemExit('no finished run in ' + str(out) + ': run sheet/run.py first' + (' (it stopped: ' + '; '.join(summary.get('problems') or []) + ')'
                                                                                          if summary and summary.get('stopped') else ''))
    made_at = summary.get('made_at') or datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    lst = load(out / 'list.json')
    docs = {'lists': {**lst, 'sheet': sheet_id},
            'paths': {**path_doc(load(out / 'path.json'), made_at), 'sheet': sheet_id},
            'registers': {**register(load(folder / 'readings.json'), made_at), 'sheet': sheet_id},
            'outputs': {**outputs_doc(lst, load(out / 'findings.json') or {}, load(out / 'numbers.json'), summary, made_at, load(out / 'letters.json')),
                        'sheet': sheet_id}}
    versions = {**(load(folder / 'versions.json') or {}), **(versions or {})}
    writes = []
    for c in COLLECTIONS:
        p = out / 'sync' / f'{c}.json'
        save(p, docs[c])
        w = {'op': 'set', 'collection': c, 'doc_id': sheet_id, 'file_path': str(p.resolve())}
        if versions.get(c):
            w['if_version'] = int(versions[c])
        writes.append(w)
    save(out / 'sync' / 'batch.json', writes)
    return docs, writes


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    a1 = sub.add_parser('pull')
    a1.add_argument('dump')
    a1.add_argument('sheet')
    a1.add_argument('folder')
    a2 = sub.add_parser('push')
    a2.add_argument('folder')
    a2.add_argument('sheet')
    a2.add_argument('--versions', default='')
    a = ap.parse_args(argv)
    if a.cmd == 'pull':
        for k, v in pull(a.dump, a.sheet, a.folder).items():
            print(f'{k}: {v}')
        return 0
    versions = dict(x.split('=', 1) for x in a.versions.split(',') if '=' in x)
    _, writes = push(a.folder, a.sheet, versions)
    print(json.dumps(writes, ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
