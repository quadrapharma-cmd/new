"""A round of «كمل» (his words of 2/12: «يبقي فيها اوبشن ان يتم رفع او لينك لمستندات جديد و اليوزر يقولك كمل و احنا نجمع معلومات عن نفس
البنود»): what he added since Claude last read (inputs/<sheet>: files on items, files in general, links, and — his words of 2/12: «حتي بعد ما
تقرا كل المستندات ... اليوزر يقدر يحط لينكات او ملفات يعدل في نتيجة شغلك للأفضل» — a link on an item, a note on its result, a recheck asked
after Claude's last look at it — and his word on who prepares an item («اعمله أنت»، «غير مطلوب»)), and Claude's findings
merged into the list (lists/<sheet>) — each item's state, why, and where its document was found — with what was read marked read and
the round written in the list's log. The reading and the judgement are Claude's; this keeps the bookkeeping exact.

    python3 sheet/round.py new LIST.json INPUTS.json
    python3 sheet/round.py apply LIST.json FINDINGS.json OUT.json

FINDINGS.json: {"read": [asset ids and urls read this round], "status": {item key: {state, why, sources: [{name, pages}]}},
"note": optional words for the log}. state: ready | partial | not_ready | written | checking."""
import argparse
import datetime
import json
import sys
from pathlib import Path

STATES = {'ready', 'partial', 'not_ready', 'written', 'checking'}
CHOICE_AR = {'make': 'اعمله أنت', 'provide': 'سأوفّره', 'exempt': 'غير مطلوب'}


def unwrap(doc):
    return {**doc['data'], 'id': doc.get('id')} if isinstance(doc, dict) and isinstance(doc.get('data'), dict) else (doc or {})


def new_inputs(lst, inputs):
    """What he gave that Claude has not read: [{kind: item|general|link, id, name, key?}]."""
    lst, inputs = unwrap(lst), unwrap(inputs)
    seen = lst.get('seen') or {}
    out = []
    for key, f in (inputs.get('files') or {}).items():
        if f and f.get('id') not in seen:
            out.append({'kind': 'item', 'id': f['id'], 'name': f.get('name'), 'key': key})
    for g in inputs.get('general') or []:
        if g.get('id') not in seen:
            out.append({'kind': 'general', 'id': g['id'], 'name': g.get('name')})
    links = list(inputs.get('links') or [])
    if inputs.get('drive') and not any(x.get('url') == inputs['drive'] for x in links):
        links.insert(0, {'url': inputs['drive']})
    for x in links:
        if x.get('url') not in seen:
            out.append({'kind': 'link', 'id': x['url'], 'name': x['url']})
    status = lst.get('status') or {}                                   # his word on Claude's result, given after Claude's last look

    def after(x, key):
        at = (status.get(key) or {}).get('at')
        return bool(x and x.get('at') and (not at or x['at'] > at))
    for key, ls in (inputs.get('item_links') or {}).items():
        for x in ls or []:
            if x.get('url') not in seen:
                out.append({'kind': 'item_link', 'key': key, 'id': x['url'], 'name': x['url']})
    for key, n in (inputs.get('notes') or {}).items():
        if after(n, key):
            out.append({'kind': 'note', 'key': key, 'id': f"note:{key}:{n['at']}", 'name': n.get('text')})
    for key, v in (inputs.get('verdicts') or {}).items():
        if v and v.get('state') == 'recheck' and after(v, key):
            out.append({'kind': 'recheck', 'key': key, 'id': f"recheck:{key}:{v['at']}", 'name': 'أعد فحصه'})
    for key, c in (inputs.get('choices') or {}).items():              # his word on who prepares an item: Claude acts on it once
        if c and c.get('at') and f"choice:{key}:{c['at']}" not in seen:
            out.append({'kind': 'choice', 'key': key, 'id': f"choice:{key}:{c['at']}", 'choice': c.get('choice'),
                        'name': CHOICE_AR.get(c.get('choice'), c.get('choice')) + (': ' + c['reason'] if c.get('reason') else '')})
    return out


def apply(lst, findings, at=None):
    """The list with this round's findings: statuses merged item by item, what was read marked, the round logged."""
    lst = unwrap(lst)
    at = at or datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    keys = {i['key'] for i in lst.get('items') or []}
    status = dict(lst.get('status') or {})
    bad = [k for k in findings.get('status') or {} if k not in keys]
    if bad:
        raise SystemExit(f'not items of this list: {bad}')
    for k, v in (findings.get('status') or {}).items():
        if v.get('state') not in STATES:
            raise SystemExit(f"{k}: state {v.get('state')!r} is not one of {sorted(STATES)}")
        old = status.get(k) or {}
        srcs = [s for s in (old.get('sources') or []) + (v.get('sources') or []) if s.get('name')]
        uniq = list({(s['name'], s.get('pages') or ''): s for s in srcs}.values())     # a document found again is not listed twice
        status[k] = {'state': v['state'], 'why': v.get('why') or '', 'sources': uniq, 'at': at,
                     **({'why_en': v['why_en']} if v.get('why_en') else {})}            # the reason in English, for a maker abroad
    seen = dict(lst.get('seen') or {})
    for r in findings.get('read') or []:
        seen[r] = at
    reads = list(lst.get('reads') or [])
    reads.append({'at': at, 'files': len(findings.get('read') or []), 'found': sum(1 for v in (findings.get('status') or {}).values()
                                                                                     if v.get('state') in ('ready', 'partial', 'written')),
                  'note': findings.get('note') or None})
    out = {k: v for k, v in lst.items() if k != 'id'}
    out.update(status=status, seen=seen, reads=reads[-50:])
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    n = sub.add_parser('new'); n.add_argument('list'); n.add_argument('inputs')
    a = sub.add_parser('apply'); a.add_argument('list'); a.add_argument('findings'); a.add_argument('out')
    x = ap.parse_args(argv)
    rd = lambda p: json.loads(Path(p).read_text(encoding='utf-8'))      # noqa: E731
    if x.cmd == 'new':
        print(json.dumps(new_inputs(rd(x.list), rd(x.inputs)), ensure_ascii=False, indent=1))
    else:
        Path(x.out).write_text(json.dumps(apply(rd(x.list), rd(x.findings)), ensure_ascii=False, indent=1), encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main())
