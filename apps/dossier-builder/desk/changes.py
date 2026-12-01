"""What changed since the dossier's last whole model (the new design, step 4: «تغيّر مستندًا فيتحدث ما يتأثر به فقط»).

The last model made after the reports is kept (model-full.json); a model made later is compared with it: the items whose state
changed (and why, in a word), the documents added, removed or changed (by their bytes), the facts whose values changed, the
decisions taken since, the readiness levels that moved, the coverage before and after. The worker adds which stages ran again
and how long each took. Nothing here reads the engine: two models in, one record out."""
import hashlib
from pathlib import Path

MOST = 40                                   # each list in the page: the first forty, and how many more


def sha_of(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def doc_key(d):
    return f"{d.get('ctd') or ''}|{d.get('title') or ''}|{d.get('substance') or ''}"


def title_of(r):
    t = r.get('title') or {}
    return (t.get('ar') or t.get('en') or r.get('slot') or '') + (f" — {r['substance']}" if r.get('substance') else '')


def compare(prev, new):
    """{since, items, documents: {added, removed, changed}, facts, decisions, readiness, coverage, count} — or None without a
    previous whole model."""
    if not prev:
        return None
    out = {'since': (prev.get('made') or {}).get('at'), 'items': [], 'documents': {'added': [], 'removed': [], 'changed': []},
           'facts': [], 'decisions': [], 'readiness': [],
           'coverage': [(prev.get('counts') or {}).get('coverage'), (new.get('counts') or {}).get('coverage')]}
    before = {r['slot']: r for r in prev.get('requirements') or []}
    now = {r['slot']: r for r in new.get('requirements') or []}
    for slot, r in now.items():
        p = before.get(slot)
        if not p or p.get('state') != r.get('state'):
            out['items'].append({'slot': slot, 'ctd': r.get('ctd'), 'title': title_of(r), 'before': (p or {}).get('state'), 'after': r.get('state')})
    for slot, p in before.items():
        if slot not in now:
            out['items'].append({'slot': slot, 'ctd': p.get('ctd'), 'title': title_of(p), 'before': p.get('state'), 'after': None})
    bd = {doc_key(d): d for d in prev.get('documents') or []}
    nd = {doc_key(d): d for d in new.get('documents') or []}
    for k, d in nd.items():
        p = bd.get(k)
        line = {'ctd': d.get('ctd'), 'title': d.get('title'), 'origin': d.get('origin')}
        if not p:
            out['documents']['added'].append(line)
        elif p.get('sha') and d.get('sha') and p['sha'] != d['sha']:
            out['documents']['changed'].append(line)
    for k, p in bd.items():
        if k not in nd:
            out['documents']['removed'].append({'ctd': p.get('ctd'), 'title': p.get('title'), 'origin': p.get('origin')})
    bf = {f['key']: f for f in prev.get('facts') or []}
    for f in new.get('facts') or []:
        p = bf.get(f['key'])
        was = sorted(v['shown'] for v in (p or {}).get('values') or [])
        is_ = sorted(v['shown'] for v in f.get('values') or [])
        if was != is_ or bool((p or {}).get('conflict')) != bool(f.get('conflict')):
            out['facts'].append({'name': f['name'], 'before': was, 'after': is_, 'conflict': bool(f.get('conflict'))})
    seen = {(d.get('what'), d.get('subject'), d.get('choice')) for d in prev.get('decisions') or []}
    out['decisions'] = [{k: d.get(k) for k in ('what', 'subject', 'choice', 'by')} for d in new.get('decisions') or []
                        if (d.get('what'), d.get('subject'), d.get('choice')) not in seen]
    pr, nr = prev.get('readiness') or {}, new.get('readiness') or {}
    for level in ('technical', 'administrative', 'scientific'):
        a, b = pr.get(level) or {}, nr.get(level) or {}
        if (a.get('ok'), a.get('verdict')) != (b.get('ok'), b.get('verdict')):
            out['readiness'].append({'level': level, 'before': a.get('verdict') or a.get('ok'), 'after': b.get('verdict') or b.get('ok')})
    out['count'] = (len(out['items']) + sum(len(v) for v in out['documents'].values()) + len(out['facts']) + len(out['decisions'])
                    + len(out['readiness']))
    return out


def trimmed(ch):
    """The record as the page carries it: each list cut to its first MOST, with how many more."""
    if not ch:
        return None
    out = dict(ch)
    for k in ('items', 'facts', 'decisions'):
        out[k], out[k + '_more'] = ch[k][:MOST], max(0, len(ch[k]) - MOST)
    out['documents'] = {k: v[:MOST] for k, v in ch['documents'].items()}
    return out


def kept(work):
    """The last whole model of the dossier in <work> (made after the reports), or None."""
    p = Path(work) / 'model-full.json'
    if not p.exists():
        return None
    import json
    return json.loads(p.read_text(encoding='utf-8'))
