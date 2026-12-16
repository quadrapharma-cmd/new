"""Stage «build» — what the dossier lacks and the company itself issues, written; after the corrections, before the eCTD.

eBOX's full program makes this dossier's own copy (ebox.make, in build/store, without anything this stage wrote) and its matrix
says which required items are still open, and who issues each one's document (api.py `/missing`); an item that has its document
(open for another reason: not prepared in eBOX's copy, not signed) is not missing and is left alone. The company's own — a letter, a
declaration, an undertaking, a commitment, a certificate, a table, a section or a summary — are written here. A document of
another party (a certificate, a licence, the substance manufacturer's analysis) is never written: it stays in that party's
request letter at the eCTD stage, as before. A study report or a batch record is never written either: its template says so
(generate/draft.py, «none»), and it stays the company's to give.

Who writes: Claude, in the desk's work session (desk/WORKER.md), from the dossier's own pages — never a fact that is not in
them. The program gives Claude each item's template (eBOX's «make it for me» templates) or its generator (generate/letters.py),
with what the dossier already knows and the texts of its documents; Claude writes the sections (write) or the generator's data
(generate), or says why the item cannot be written from these pages (cannot) — then it is the company's to give. A document the
company must sign is written ready to sign, and named in the needs. finish writes built.json: the eCTD stage puts every built
document in the three outputs (ectd.py: Module 1 at its EG element, Modules 2–5 at their headings) and in eBOX's copy
(ebox.documents), so the review counts it as there.

  python -m dossier_engine.combined.build <work> list                  the open items the company issues, and the state of each
  python -m dossier_engine.combined.build <work> docs                  the dossier's documents: CTD heading, title, pages
  python -m dossier_engine.combined.build <work> brief <item>          the item's template or generator, its data, the documents' texts
  python -m dossier_engine.combined.build <work> pages <ranges>        the dossier's pages as read (e.g. 12-15,40)
  python -m dossier_engine.combined.build <work> view <page>           one page drawn as a picture (a PNG to look at): a field of a
                                                                       template that takes a picture (a substance's structure
                                                                       drawing) is given as {"page": <n>, "box": [left, top, right,
                                                                       bottom]}, fractions of that page, and drawn from it
  python -m dossier_engine.combined.build <work> write <item> @<answers.json>       a template's sections (the brief says the form)
  python -m dossier_engine.combined.build <work> generate <item> @<data.json>       a generator's data
  python -m dossier_engine.combined.build <work> cannot <item> '<why, formal Arabic>'    the pages do not give it: the company's
  python -m dossier_engine.combined.build <work> later <item> '<why, formal Arabic>'     the pages give it, this run does not write it
  python -m dossier_engine.combined.build <work> redo <item> '<why, formal Arabic>'      a company document the dossier has, not valid
                                                                       as it is: on the list to be written again, in its place
  python -m dossier_engine.combined.build <work> ask <item> '<question, formal Arabic>' '<choice>' '<choice>' …
                                                                       a choice that is his (not a fact of the pages, not a
                                                                       document to bring): asked in the page with one tap; the
                                                                       item is written with his choice when he answers
  python -m dossier_engine.combined.build <work> seal <stamp image> <signature image> '<name>' '<title>' '<the owner's words>'
                                                    [--en '<name>' '<title>']
                                                                       the company's stamp and its signatory's signature (his
                                                                       English name and title sign an English document)
  python -m dossier_engine.combined.build <work> letterhead <picture or PDF>
                                                                       the company's blank sheet: every company document written
                                                                       from now on is on its paper
  python -m dossier_engine.combined.build <work> sign-built            a seal given later: what was written whole, signed now
  python -m dossier_engine.combined.build <work> signed <item> <pdf>   the company's hand-signed copy in place of its draft
  python -m dossier_engine.combined.build <work> supply <item> <file> --seen '<what it is, read on its pages>' [--pages 1-3]
                                                                       the owner's own document for an open item (the desk page's
                                                                       «ارفع»), taken through the steps before it is placed
  python -m dossier_engine.combined.build <work> finish                built.json, for the eCTD stage

What the owner supplies (supply): any required item still open — the review's list by party (review.json, the item by its
slot), whoever issues it — takes the file he uploaded for it, never as it came (combined/supplied.py): made a PDF (a photo, a
Word file; only the pages asked for), made searchable (OCR), its form checked and fixed under the guard, checked again, and what
Claude read on its pages (what it is, who issued it, its date and validity: --seen) kept with it. A document something still
stops is recorded as not placed, with why (the page says it on the item's line). A ready one goes to supplied.json, beside
built.json, which the eCTD stage puts in the three outputs at the item's place and eBOX's copy at the item itself (so the next
review counts it as there); this stage does not write a draft for an item supplied. Kept across runs; the eCTD stage and the
reports then run again. `--at 2026-12-01T09:00:00Z`: a document given before, given again (a dossier made again on another
machine), keeps the time it was first given — the review reads that time against the time the package was built.

The seal (optional, a dossier at a time): the company uploads its stamp and its authorised signatory's signature as images, with
the signatory's name and title, and the owner says yes to their use on this dossier. Then a company document the program writes
whole — no gap left in it — is signed and stamped (the images in its signature block, the draft mark taken off) and needs no
printing or scanning; one with a gap stays a draft to sign. Never on another party's document: the program writes none.
The letterhead (optional, needs no consent: it is the company's own paper): every company document the program writes — a draft
to sign as much as one signed — is on it, the whole sheet under each page and the text clear of its logo and its footer.
"""
import datetime
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from .common import Work, say

# written elsewhere, or not a document of this dossier
LATER = {'M1-43': 'يُكتب خطاب التغطية في مرحلة تسلسل eCTD.', 'M1-44': 'يُكتب جدول التتبع في مرحلة تسلسل eCTD.',
         'M1-09': 'معلومات المستحضر تكتبها مهمة Claude الثالثة (معلومات المستحضر)، لا هذه المرحلة.',
         'M5-01': 'جدول محتويات Module 5: يقوم مقامه ملف XML في تسلسل eCTD.',
         'B1-01': 'يُكتب خطاب التغطية في مرحلة تسلسل eCTD.',                           # the biological products pack
         'B1-04': 'معلومات المستحضر تكتبها مهمة Claude الثالثة (معلومات المستحضر)، لا هذه المرحلة.',
         'B1-05': 'معلومات المستحضر تكتبها مهمة Claude الثالثة (معلومات المستحضر)، لا هذه المرحلة.',
         'B1-06': 'معلومات المستحضر تكتبها مهمة Claude الثالثة (معلومات المستحضر)، لا هذه المرحلة.'}
NOT_WRITTEN = 'تقرير دراسة أو سجل تشغيلة: لا يُكتب من صفحات الملف، ويقدّمه صاحبه.'
STATES = ('to do', 'built', 'cannot', 'later')


def _client(root):
    from fastapi.testclient import TestClient
    from ..app.api import create_app
    return TestClient(create_app(root, auth_enabled=False))


def _title(t):
    return t if isinstance(t, dict) else {'en': t or '', 'ar': ''}


def _gen_kind(req):
    from ..app.api import GEN
    return next((k for k, (_fn, r) in GEN.items() if r == req), None)


def _slug(s):
    return re.sub(r'[^a-z0-9]+', '-', (s or '').lower()).strip('-')[:60] or 'document'


def run(work):
    """The open items the company issues, from eBOX's own copy of this dossier; nothing is written yet (that is Claude's)."""
    from ..generate import draft
    w = work if isinstance(work, Work) else Work(work)
    for name in ('built', 'build'):
        if (w.root / name).exists():
            shutil.rmtree(w.root / name)
    for name in ('built.json', 'build.json'):
        if (w.root / name).exists():
            (w.root / name).unlink()
    (w.root / 'built').mkdir()
    from . import ebox
    m = ebox.make(w, root=w.root / 'build' / 'store', built=False)
    st, did = m['st'], m['did']
    c = _client(m['root'])
    miss = c.get(f'/api/dossiers/{did}/missing').json()
    slots = {s.slot_id: s for s in st.slots(did)}
    items, others = [], 0
    for g in miss.get('parties') or []:
        if g['kind'] != 'company':
            others += sum(1 for i in g['items'] if not i.get('documents'))
            continue
        for i in g['items']:
            if i.get('documents'):                    # it has its document: open for another reason (not prepared, unsigned) — not missing
                continue
            s = slots.get(i['slot_id'])
            req = i['req_id']
            entry = draft.template(req) or {}
            nodes = list(getattr(s, 'ectd', None) or []) if s else []
            kind = _gen_kind(req)
            it = {'item': i['slot_id'], 'req': req, 'ctd': i.get('ctd'), 'node': nodes[0] if nodes else (i.get('ctd') or ''),
                  'title': _title(i.get('title')), 'substance': (i.get('item') or {}).get('name') if isinstance(i.get('item'), dict) else None,
                  'why_open': i.get('why') or [], 'how_ar': i.get('how_ar'), 'template': entry.get('draft'), 'kind': entry.get('kind'),
                  'generator': kind if entry.get('draft') == 'generator' else None, 'state': 'to do', 'note': ''}
            if req in LATER:
                it.update(state='later', note=LATER[req])
            elif entry.get('draft') == 'none' or not entry:
                it.update(state='cannot', by='program', note=NOT_WRITTEN if entry.get('draft') == 'none' else 'لا قالب لهذا البند في البرنامج.')
            elif entry.get('draft') == 'generator' and not kind:
                it.update(state='cannot', by='program', note='لا مولّد لهذا البند في البرنامج.')
            items.append(it)
    asks = w.load(ASKS, {}) or {}
    for it in items:                                      # his choice asked here: waited for, or written with
        q = asks.get(it['item'])
        if not q or it['state'] == 'later':
            continue
        v = answer_of(w, it['item'])
        if v:
            it.update(state='to do', note=f'اختيار المالك: {v} — اكتبه به.', choice=v)
        else:
            it.update(state='ask', note='سؤال للمالك: ' + q['question'])
    rec = {'at': datetime.datetime.now().isoformat(timespec='seconds'), 'country': m['country'], 'pack': m['meta']['id'],
           'dossier': did, 'store': str(m['root']), 'items': items, 'others': others, 'finished': False,
           'waived': m.get('waived') or {}}                # his «غير منطبق»: eBOX's copy does not ask for them (ebox.make)
    w.save('build.json', rec)
    todo = sum(1 for x in items if x['state'] == 'to do')
    say(f'البنود الناقصة التي تُصدرها الشركة: {len(items)} · تُكتب من صفحات الملف: {todo} · '
        f'تقرير أو سجل يقدّمه صاحبه: {sum(1 for x in items if x["state"] == "cannot")} · '
        f'تُكتب في مرحلة أخرى: {sum(1 for x in items if x["state"] == "later")} · بنود جهات أخرى (خطابات الطلب): {others}'
        + (f' · غير منطبقة بقرار صاحب الملف: {len(rec["waived"])}' if rec['waived'] else ''))
    return rec


# ------------------------------------------------------------------ Claude's part
class Refused(Exception):
    pass


def _rec(w):
    rec = w.load('build.json')
    if not rec:
        raise Refused('the build stage has not run here: `python3 -m dossier_engine.combined build <work>` first.')
    return rec


ASKS = 'build_asks.json'                                # his choices asked by the build stage: kept across its runs


def ask_id(slot):
    """The page's id for the question on this item (desk/worker.py `qid` of «build:<item>»)."""
    return 'q' + hashlib.sha1(('build:' + slot).encode('utf-8')).hexdigest()[:8]


def answer_of(w, slot):
    """His choice for the build stage's question on this item, as the desk recorded it (desk/state.json), or None."""
    st = w.load('desk/state.json', {}) or {}
    return ((st.get('answers') or {}).get(ask_id(slot)) or {}).get('value')


def _item(rec, item):
    """An item by its id as `list` prints it, by its requirement (S-01) where only one item has it, or by its number in the list (#3)."""
    items = rec['items']
    it = next((x for x in items if x['item'] == item), None)
    if not it and item.startswith('#') and item[1:].isdigit() and 1 <= int(item[1:]) <= len(items):
        it = items[int(item[1:]) - 1]
    if not it:
        same = [x for x in items if x['req'] == item]
        if len(same) > 1:
            raise Refused(f'«{item}» is {len(same)} items (one a substance): name one as `list` prints it, or by its number (#n).')
        it = same[0] if same else None
    if not it:
        raise Refused(f'no open item «{item}»: `list` names them.')
    return it


def _open(rec):
    from ..app.store import Store
    st = Store(Path(rec['store']))
    slot = {s.slot_id: s for s in st.slots(rec['dossier'])}
    return st, slot


def cmd_list(w):
    rec = _rec(w)
    lines = []
    for n, x in enumerate(rec['items'], 1):
        how = 'generate' if x.get('generator') else 'write' if x['state'] == 'to do' else ''
        lines.append(f"#{n:<3} {x['item']:22} {x['state']:7} {how:9} {x['node'] or x['ctd'] or '':12} {x['title'].get('en', '')[:70]}"
                     + (f"  — {x['note']}" if x['note'] else ''))
    asked = sum(1 for x in rec['items'] if x['state'] == 'ask')
    return '\n'.join(lines) + (f"\n\n{sum(1 for x in rec['items'] if x['state'] == 'to do')} to do"
                               + (f" · {asked} asked of him (written when he answers)" if asked else '')
                               + f". Items of other parties (request letters): {rec['others']}.")


def cmd_docs(w):
    plan = w.load('plan.json') or {}
    rows = []
    for d in plan.get('docs') or []:
        p = d.get('pages') or []
        rows.append(f"{d['ctd']:14} pages {p[0] if p else ''}-{p[-1] if p else ''}  {d['title'][:90]}")
    return '\n'.join(rows)


def cmd_pages(w, spec):
    text = w.pages_text('read/text.txt')
    ocr = w.pages_text('read/ocr.txt')
    ocr = ocr if len(ocr) == len(text) else text
    out = []
    for part in spec.split(','):
        a, _, b = part.strip().partition('-')
        if not a.isdigit() or (b and not b.isdigit()):
            raise Refused(f'pages: «{part}» is not a page or a range (12-15).')
        for p in range(int(a), int(b or a) + 1):
            if 1 <= p <= len(text):
                t = text[p - 1] if len(text[p - 1].strip()) >= 30 else ocr[p - 1]
                out.append(f'===== page {p}\n{t.strip()}')
    return '\n\n'.join(out) or 'no such page.'


def cmd_brief(w, item):
    from ..generate import draft, letters
    rec = _rec(w)
    it = _item(rec, item)
    head = (f"ITEM {it['item']} — {it['req']} {it['title'].get('en', '')} / {it['title'].get('ar', '')} (CTD {it['ctd']}, eCTD node "
            f"{it['node']}); why it is open: {'; '.join(map(str, it['why_open'])) or '-'}; how the authority wants it: {it.get('how_ar') or '-'}\n")
    if it['state'] == 'later' or it.get('template') in (None, 'none') or (it['state'] == 'cannot' and it.get('by') == 'program'):
        # not written by this stage: elsewhere, or no template or generator for it here
        return head + f"\nState: {it['state']} — {it['note']}\n(write, generate or cannot it again to change it.)"
    # an item that waits on a choice of his (ask) is written where it stands once he answers (steps/STEPS.md, step 8): the
    # template with his choice; until he answers, nothing to write
    choice = answer_of(w, it['item']) if it['state'] == 'ask' else it.get('choice')
    if it['state'] == 'ask' and not choice:
        return head + (f"\nState: ask — {it['note']}\nHis answer has not come yet (question {ask_id(it['item'])} in the page): "
                       f"write it once he answers, with his choice.")
    if it['state'] not in ('to do', 'ask'):
        head += f"State: {it['state']} — {it['note'] or '-'}; writing it again replaces what is there.\n"
    if choice:
        head += (f"HIS CHOICE (asked in the page): «{choice}» — write the document with it: it is his decision, not a fact to look "
                 f"for in the pages.\n")
    st, slots = _open(rec)
    slot = slots.get(it['item'])
    if not slot:
        raise Refused('the item is not in the copy of the dossier any more: run the build stage again.')
    seal = seal_of(w)
    rules = ('\nHOW TO ANSWER\n- Read the pages before you write: `docs` lists the dossier\'s documents with their pages, `pages 12-15` reads them.\n'
             '- Only facts found in these pages or in the data below. Never invent a number, a date, a name, a batch, a limit or a result.\n'
             '- If what the document needs is not in the pages: `cannot <item> \'<what is missing, formal Arabic>\'` — the company gives it.\n'
             + (f"- The company gave its stamp and the signature of {seal['name']}" + (f", {seal['title']}" if seal.get('title') else '') +
                ': write this signatory in the signature fields; the program signs and stamps a document written whole (no gap).\n'
                if seal else '- The signatory: who signs is named in the pages, or the lines are left blank (____) to be signed; never a made-up name.\n'))
    if it.get('generator'):
        kind = it['generator']
        schema = letters.SCHEMAS.get(kind) or (letters.annex1_schema() if kind == 'annex1' else {})
        pre = _client(Path(rec['store'])).get(f"/api/dossiers/{rec['dossier']}/generate/{kind}/prefill", params={'slot_id': it['item']}).json()
        return (head + f"\nGENERATOR «{kind}»: the program writes the document from the data you give.\n"
                f"FIELDS (JSON schema of the data): {json.dumps(schema.get('fields') or [], ensure_ascii=False)}\n"
                f"WHAT THE DOSSIER ALREADY KNOWS (prefill; correct it from the pages): {json.dumps(pre, ensure_ascii=False)}\n" + rules +
                f"- Answer: `generate {it['item']} @<file>` with ONE JSON object of the fields' values.\n"
                f"- If the generator does not fit this product (its fields cannot hold what the pages say, e.g. amounts per dose that are "
                f"not in mg): `write {it['item']} @<file>` with the general letter template instead — ONE JSON object "
                f"{{\"sections\": {{\"addressee\": \"…\", \"subject\": \"…\", \"body\": \"…\", \"table\": {{\"rows\": [[item, quantity or value, "
                f"function or detail, reference], …]}}, \"enclosures\": [\"…\"], \"signature\": {{\"signatory\": \"…\", \"signatory_title\": \"…\", "
                f"\"applicant\": \"…\", \"date\": \"…\"}}}}, \"gaps\": [{{\"what\": \"…\", \"why\": \"…\", \"ar\": \"…\"}}], \"sources\": {{\"<section>\": "
                f"\"<document>\"}}, \"notes\": \"…\"}}.")
    entry = draft.template(it['req'])
    ctx = draft.context(st, rec['dossier'], slot, with_texts=True)
    pic = [f"{sec['id']}.{f['key']}" for sec in entry.get('sections') or [] if sec.get('kind') == 'fields'
           for f in sec.get('fields') or [] if f['key'] == 'image']
    if pic:
        rules += (f"- {', '.join(pic)} takes a picture (the structure drawing): find it on a page of the dossier (the substance's "
                  f"monograph, its certificate or its manufacturer's pages), `view <page>` draws the page, and give the field as "
                  f'{{"page": <n>, "box": [left, top, right, bottom], "caption": "<where it is from>"}} (fractions of the page, 0–1); '
                  f"the program crops it from the page. No drawing in the pages: leave it a gap.\n")
    return head + rules + f"- Answer: `write {it['item']} @<file>` with the JSON object the prompt below asks for.\n\n" + draft.prompt(entry, ctx)


SEAL = 'seal.json'


def seal_of(w):
    """The dossier's seal, when the company gave both images, whose signature it is, and the owner's yes; else None."""
    s = w.load(SEAL)
    if not s or not s.get('name') or not s.get('said'):
        return None
    if not (Path(s.get('stamp') or '').is_file() and Path(s.get('signature') or '').is_file()):
        return None
    return s


def cmd_seal(w, stamp, signature, name, title, said, name_en='', title_en=''):
    from PIL import Image
    for f in (stamp, signature):
        q = Path(f)
        if not q.is_file():
            raise Refused(f'no such file: {f}')
        if q.suffix.lower() not in ('.png', '.jpg', '.jpeg'):
            raise Refused('the stamp and the signature are PNG or JPEG images.')
        try:
            with Image.open(q) as im:
                im.verify()
        except Exception:
            raise Refused(f'{q.name} is not an image that can be read.')
    if not (name or '').strip():
        raise Refused('whose signature it is: the signatory\'s name.')
    if not re.search(r'[\u0600-\u06FF]', said or ''):
        raise Refused("the owner's words that allow the stamp and the signature on this dossier's company documents, as he gave them.")
    d = w.root / 'seal'
    d.mkdir(parents=True, exist_ok=True)
    kept = {}
    for key, f in (('stamp', stamp), ('signature', signature)):
        dst = d / (key + Path(f).suffix.lower())
        shutil.copyfile(f, dst)
        kept[key] = str(dst)
    w.save(SEAL, {**kept, 'name': name.strip(), 'title': (title or '').strip(), 'said': said.strip(),
                  **({'name_en': name_en.strip(), 'title_en': (title_en or '').strip()} if (name_en or '').strip() else {}),
                  'at': datetime.datetime.now().isoformat(timespec='seconds')})
    return f"sealed: the company documents written whole are signed by {name.strip()} and stamped"


LETTERHEAD = 'letterhead.json'
PRINT_LINE = {'Print on company letterhead, sign by the authorised person': 'Sign by the authorised person',
              'يُطبع على ورق الشركة، يُوقَّع من المفوَّض': 'يُوقَّع من المفوَّض'}


def letterhead_of(w):
    """The company's letterhead for this dossier (the picture of its blank sheet), when it gave one; else None."""
    s = w.load(LETTERHEAD)
    return s['file'] if s and Path(s.get('file') or '').is_file() else None


def cmd_letterhead(w, file):
    """The company's letterhead: a picture (PNG, JPEG) or a PDF of its blank sheet, kept for this dossier. Every company document
    the program writes from now on is on it (the sheet under each page, the text clear of its logo and its footer); a PDF gives its
    first page. Its own paper, not a signature: it needs no consent."""
    from PIL import Image
    q = Path(file)
    if not q.is_file():
        raise Refused(f'no such file: {file}')
    ext = q.suffix.lower()
    if ext not in ('.png', '.jpg', '.jpeg', '.pdf'):
        raise Refused('the letterhead is a picture (PNG or JPEG) or a PDF of the company\'s blank sheet.')
    d = w.root / 'seal'
    d.mkdir(parents=True, exist_ok=True)
    dst = d / ('letterhead.png' if ext == '.pdf' else 'letterhead' + ext)
    if ext == '.pdf':
        r = subprocess.run(['pdftoppm', '-f', '1', '-l', '1', '-r', '200', '-png', '-singlefile', str(q), str(dst.with_suffix(''))],
                           capture_output=True)
        if r.returncode or not dst.is_file():
            raise Refused(f'{q.name}: its first page could not be drawn.')
    else:
        shutil.copyfile(q, dst)
    try:
        with Image.open(dst) as im:
            im.verify()
    except Exception:
        dst.unlink(missing_ok=True)
        raise Refused(f'{q.name} is not a picture that can be read.')
    w.save(LETTERHEAD, {'file': str(dst), 'name': q.name, 'sha256': hashlib.sha256(q.read_bytes()).hexdigest(),
                        'at': datetime.datetime.now().isoformat(timespec='seconds')})
    return 'letterhead: the company documents written from now on are on the company\'s letterhead'


def apply_letterhead(docx_path, letterhead):
    """The company's letterhead put under a written document; its «print on company letterhead» line then asks only for what is
    left (a draft's signature and stamp). True when it was put."""
    from docx import Document
    from ..generate.docx_kit import put_letterhead
    d = Document(str(docx_path))
    if not put_letterhead(d, letterhead):
        return False
    for q in d.paragraphs:
        for a, b in PRINT_LINE.items():
            if q.text.startswith(a) and q.runs:
                rest = q.text[len(a):]
                for r in q.runs[1:]:
                    r._element.getparent().remove(r._element)
                q.runs[0].text = b + rest
    d.save(str(docx_path))
    return True


def apply_seal(docx_path, seal, company='', lang='en'):
    """The signature and the stamp put in a written document: the draft mark and the «print, sign, scan» line taken off, the
    images in its signature line (a generated letter) or under its signature block (a template), the signatory's name and title
    where they were left blank — in the document's language (an English one with his English name and title, when the company
    sheet gives them)."""
    from docx import Document
    from docx.shared import Cm
    from ..generate.docx_kit import DRAFT
    if lang != 'ar' and seal.get('name_en'):
        seal = {**seal, 'name': seal['name_en'], 'title': seal.get('title_en') or seal.get('title')}
    d = Document(str(docx_path))
    for sec in d.sections:
        for q in list(sec.header.paragraphs):
            if DRAFT in q.text:
                q._element.getparent().remove(q._element)
    placed = False
    for q in list(d.paragraphs):
        t = q.text
        if t.startswith(('Print on company letterhead', 'يُطبع على ورق الشركة', *PRINT_LINE.values())):
            q._element.getparent().remove(q._element)
        elif t.startswith('Signature:') and 'stamp' in t.lower():
            for r in list(q.runs):
                r._element.getparent().remove(r._element)
            q.add_run('Signature: ')
            q.add_run().add_picture(seal['signature'], width=Cm(4))
            q.add_run('     Company stamp: ')
            q.add_run().add_picture(seal['stamp'], width=Cm(3.2))
            placed = True
        elif t.startswith('Name: ') and '__' in t:
            for r in q.runs[1:]:
                r._element.getparent().remove(r._element)
            q.runs[0].text = f"Name: {seal['name']}"
        elif t.startswith('Date: ') and '__' in t:
            for r in q.runs[1:]:
                r._element.getparent().remove(r._element)
            q.runs[0].text = f"Date: {datetime.date.today().isoformat()}"
        elif t.startswith('Title: ') and '__' in t and seal.get('title'):
            for r in q.runs[1:]:
                r._element.getparent().remove(r._element)
            q.runs[0].text = f"Title: {seal['title']}"
    blanks = {'name': seal['name'], 'signatory': seal['name'], 'الاسم': seal['name'], 'position': seal.get('title'),
              'title': seal.get('title'), 'signatory title': seal.get('title'), 'الوظيفة': seal.get('title'),
              'date': datetime.date.today().isoformat(), 'التاريخ': datetime.date.today().isoformat()}
    for tb in d.tables:
        for row in tb.rows:
            if len(row.cells) == 2:
                label, value = row.cells[0].text.strip().lower(), row.cells[1].text.strip()
                if label in blanks and blanks[label] and (not value or '__' in value or '[…]' in value):
                    row.cells[1].paragraphs[0].text = blanks[label]
    if not placed:
        q = d.add_paragraph()
        q.add_run(f"Signed for {company or 'the company'} by {seal['name']}" + (f", {seal['title']}" if seal.get('title') else '') +
                  f" — {datetime.date.today().isoformat()}").bold = True
        tb = d.add_table(rows=1, cols=2)
        tb.cell(0, 0).paragraphs[0].add_run().add_picture(seal['signature'], width=Cm(4))
        tb.cell(0, 1).paragraphs[0].add_run().add_picture(seal['stamp'], width=Cm(3.2))
    d.save(str(docx_path))
    return Path(docx_path)


def letter_entry(it):
    """The general template for an item whose generator does not fit this product (its fields cannot hold what the pages say,
    e.g. amounts per dose in units other than mg): a letter on the company's letterhead with one table."""
    T = lambda en, ar: {'en': en, 'ar': ar}                                                      # noqa: E731
    t = it['title']
    return {'id': it['req'], 'lang': 'en', 'kind': 'certificate', 'draft': 'full', 'letterhead': True, 'derived': True, 'sections': [
        {'id': 'addressee', 'title': T('Addressed to', 'موجَّه إلى'), 'kind': 'para'},
        {'id': 'subject', 'title': T('Subject', 'الموضوع'), 'kind': 'para'},
        {'id': 'body', 'title': T('Text', 'النص'), 'kind': 'para'},
        {'id': 'table', 'title': T(t.get('en') or it['req'], t.get('ar') or ''), 'kind': 'table',
         'columns': ['Item', 'Quantity / value', 'Function / detail', 'Reference']},
        {'id': 'enclosures', 'title': T('Enclosures', 'المرفقات'), 'kind': 'list'},
        {'id': 'signature', 'title': T('Signature', 'التوقيع'), 'kind': 'fields', 'fields': [
            {'key': 'signatory', 'label': T('Name', 'الاسم')}, {'key': 'signatory_title', 'label': T('Position', 'الوظيفة')},
            {'key': 'applicant', 'label': T('Company', 'الشركة')}, {'key': 'date', 'label': T('Date', 'التاريخ')}]}]}


def _built(rec, it, pdf, docx, how, gaps=None, sign=False, notes=None, signed=False):
    _titled(pdf, it)
    it.update(state='built', pdf=str(pdf), docx=str(docx) if docx else None, how=how, gaps=gaps or [], sign=sign, note='',
              reviewer_notes=notes or '', signed=signed)


def _titled(pdf, it):
    """A document the program wrote has its title in its properties (PDF-INFO: the authority's checks ask for one; Word's own
    conversion leaves it empty)."""
    import pikepdf
    title = ' — '.join(x for x in ((it.get('title') or {}).get('en') or it.get('req'), it.get('substance')) if x)
    try:
        with pikepdf.open(pdf, allow_overwriting_input=True) as doc:
            doc.docinfo['/Title'] = title
            with doc.open_metadata(set_pikepdf_as_editor=False) as meta:
                meta['dc:title'] = title
            doc.save(pdf)
    except Exception:                                     # noqa: BLE001 — the document stands without it; the check says so
        pass


def page_png(w, page, dpi=100, longest=1600, out=None):
    """A page of the dossier (its number across the received files, as `pages` reads it) drawn as a PNG: the path, and its size."""
    from PIL import Image
    from .common import tool
    pages = w.load('read/pages.json', []) or []
    files = w.load('read/files.json', []) or []
    if not isinstance(page, int) or not 1 <= page <= len(pages):
        raise Refused(f'page {page}: the dossier has pages 1–{len(pages)}.')
    info = pages[page - 1]
    f = files[info['file']]
    src = f.get('pdf') or f['path']
    out = Path(out or w.root / 'build' / 'view' / f'p{page:05d}.png')
    out.parent.mkdir(parents=True, exist_ok=True)
    stem = out.with_suffix('')
    subprocess.run([tool('pdftoppm'), '-r', str(dpi), '-png', '-f', str(info['index']), '-l', str(info['index']), '-singlefile',
                    str(src), str(stem)], check=True, capture_output=True)
    im = Image.open(out)
    if longest and max(im.size) > longest:
        im.thumbnail((longest, longest))
        im.save(out, 'PNG', optimize=True)
    return out, im.size


def cmd_view(w, page):
    if not str(page).isdigit():
        raise Refused(f'view: «{page}» is not a page number.')
    out, (x, y) = page_png(w, int(page))
    return (f'{out} — {x}×{y} px. Look at it (Read the PNG). A region of it, for a field that takes a picture: '
            f'{{"page": {int(page)}, "box": [left, top, right, bottom]}} — fractions of the page from its top-left corner (0–1).')


def _pictures(w, it, entry, answers):
    """A field of a template given as a page region ({"page": n, "box": [l, t, r, b]}: a substance's structure drawing from the
    monograph in the dossier) is drawn from that page and cropped: the value becomes the picture (generate/draft.render puts it
    in the field). Only a template's fields sections; a region that is not on the page is refused."""
    from PIL import Image
    secs = answers.get('sections') or {}
    for s in entry.get('sections') or []:
        if s.get('kind') != 'fields' or not isinstance(secs.get(s['id']), dict):
            continue
        for k, v in list(secs[s['id']].items()):
            if not (isinstance(v, dict) and 'page' in v):
                continue
            page, box = v.get('page'), v.get('box') or [0, 0, 1, 1]
            if not isinstance(page, int):
                raise Refused(f'{s["id"]}.{k}: "page" is the dossier\'s page number (an integer).')
            if (not isinstance(box, list) or len(box) != 4 or not all(isinstance(b, (int, float)) and 0 <= b <= 1 for b in box)
                    or box[2] - box[0] < 0.03 or box[3] - box[1] < 0.03):
                raise Refused(f'{s["id"]}.{k}: "box" is [left, top, right, bottom], fractions of the page (0–1), left < right and '
                              f'top < bottom ({box}).')
            name = re.sub(r'[^A-Za-z0-9]+', '-', f"{it['item']}-{k}-p{page}").strip('-')
            png, _ = page_png(w, page, dpi=200, longest=None, out=w.root / 'built' / 'pictures' / f'{name}.png')
            im = Image.open(png).convert('RGB')
            x, y = im.size
            im.crop((round(box[0] * x), round(box[1] * y), round(box[2] * x), round(box[3] * y))).save(png, 'PNG', optimize=True)
            secs[s['id']][k] = {'picture': str(png), 'caption': str(v.get('caption') or '')[:200], 'page': page, 'box': box}
    return answers


def cmd_write(w, item, answers):
    from ..generate import draft
    from ..generate.docx_kit import to_pdf
    rec = _rec(w)
    it = _item(rec, item)
    if it['state'] in ('later',) or it.get('template') in (None, 'none'):
        raise Refused(f'«{item}» is not written here: {it["note"]}')
    if not isinstance(answers, dict) or not isinstance(answers.get('sections'), dict) or not answers['sections']:
        raise Refused('the answer is one JSON object with "sections" (each section id of the template with its text), "gaps", "sources".')
    entry = letter_entry(it) if it.get('generator') else draft.template(it['req'])     # a generator item: the general letter
    ids = {s['id'] for s in entry.get('sections') or []}
    unknown = [k for k in answers['sections'] if k not in ids]
    if unknown:
        raise Refused(f'sections not in the template: {", ".join(unknown)} (the template\'s: {", ".join(sorted(ids))}).')
    answers = _pictures(w, it, entry, answers)
    st, slots = _open(rec)
    slot = slots[it['item']]
    if it.get('generator'):
        ctx = draft.context(st, rec['dossier'], slot, with_texts=False)
        filled = {**answers, 'gaps': [g for g in answers.get('gaps') or [] if g]}
    else:
        filled, how, ctx = draft.compute(st, rec['dossier'], slot, answers=answers, use_ai=False)
    name = f"{it['req']}-{_slug(it['title'].get('en'))}" + (f"-{_slug(it['substance'])}" if it.get('substance') else '')
    out = w.root / 'built' / f'{name}.docx'
    sign = entry.get('kind') in ('declaration', 'letter', 'statement', 'commitment', 'form', 'certificate') or bool(entry.get('letterhead'))
    # the draft mark only on what waits for the company's signature: a technical section (3.2.S.4.5 …) is signed by no one, and
    # went into his vaccine's sequence with «DRAFT — unsigned» on every page (7/12)
    draft.render(entry, filled, ctx, out, draft=sign)
    gaps = [g for g in filled.get('gaps') or [] if g]
    seal, signed, lh = seal_of(w), False, letterhead_of(w)
    if sign and lh:                                       # the company's own document, on its own paper
        apply_letterhead(out, lh)
    if sign and seal and not gaps and draft.GAP not in json.dumps(filled.get('sections') or {}, ensure_ascii=False):
        apply_seal(out, seal, company=(ctx.get('product') or {}).get('applicant') or '', lang=entry.get('lang') or 'en')
        sign, signed = False, True
    pdf = to_pdf(out)
    _built(rec, it, pdf, out, 'written', gaps, sign, filled.get('notes'), signed)
    w.save('build.json', rec)
    pics = [v['picture'] for sec in (filled.get('sections') or {}).values() if isinstance(sec, dict)
            for v in sec.values() if isinstance(v, dict) and v.get('picture')]
    return (f"written: {pdf.name}" + (' — to be signed by the company' if sign else '') + (' — signed and stamped' if signed else '') +
            (f" — picture(s) drawn from the pages, look at each: {', '.join(pics)}" if pics else '') +
            (f" — gaps left in it ({len(gaps)}): " + '; '.join(str(g.get('what') if isinstance(g, dict) else g) for g in gaps[:8]) if gaps else ''))


def cmd_generate(w, item, data):
    rec = _rec(w)
    it = _item(rec, item)
    kind = it.get('generator')
    if not kind:
        raise Refused(f'«{item}» has no generator: `write {item} @<answers.json>` (its brief says the form).')
    if not isinstance(data, dict) or not data:
        raise Refused('the data is one JSON object of the generator\'s fields.')
    data = dict(data)
    ctx = {k: data.pop(k) for k in ('apis', 'variations') if kind == 'annex1' and k in data}   # Annex I's boxes go with the form
    c = _client(Path(rec['store']))
    r = c.post(f"/api/dossiers/{rec['dossier']}/generate/{kind}", json={'data': data, 'slot_id': it['item'], 'ctx': ctx})
    if r.status_code != 201:
        try:
            det = r.json().get('detail') or {}
        except ValueError:
            det = {'en': r.text[:300]}
        miss = det.get('request_data') if isinstance(det, dict) else None
        raise Refused((det.get('en') if isinstance(det, dict) else str(det)) +
                      (f' Read these from the pages, or `cannot {item} \'<what is missing>\'`: {", ".join(miss)}' if miss else ''))
    doc = r.json()
    from ..app.store import Store
    st = Store(Path(rec['store']))
    src = st.blob_path(doc['sha256'])
    name = f"{it['req']}-{kind}" + (f"-{_slug(it['substance'])}" if it.get('substance') else '')
    ext = Path(doc['filename']).suffix or '.pdf'
    dst = w.root / 'built' / f'{name}{ext}'
    shutil.copyfile(src, dst)
    if ext != '.pdf':
        raise Refused('the program could not make the PDF (LibreOffice is missing on this machine).')
    from ..app.store import SIGN_KINDS
    from ..app.api import GEN
    seal, signed, docx, lh = seal_of(w), False, None, letterhead_of(w)
    if kind in SIGN_KINDS and (seal or lh) and GEN[kind][0] != 'm3':   # the same letter again, on its paper, signed and stamped
        from ..generate import letters
        from ..generate.docx_kit import to_pdf
        docx = w.root / 'built' / f'{name}.docx'
        if kind == 'annex1':
            letters.annex1(data, {**(st.dossier(rec['dossier']).get('profile') or {}), **ctx}, docx)
        else:
            getattr(letters, GEN[kind][0])(data, docx)
        if lh:
            apply_letterhead(docx, lh)
        if seal:
            apply_seal(docx, seal, company=data.get('company') or data.get('applicant') or '')
            signed = True
        dst.unlink()
        dst = to_pdf(docx)
    _built(rec, it, dst, docx, 'generated', [], kind in SIGN_KINDS and not signed, signed=signed)
    it['data'] = data                                     # kept: a seal given later signs this letter again (sign-built)
    if ctx:
        it['ctx'] = ctx
    w.save('build.json', rec)
    return f"generated: {dst.name}" + (' — to be signed by the company' if kind in SIGN_KINDS and not signed else '') + (' — signed and stamped' if signed else '')


def cmd_cannot(w, item, why):
    rec = _rec(w)
    it = _item(rec, item)
    if not why or not re.search(r'[؀-ۿ]', why):
        raise Refused('say why, in formal Arabic: what is missing from the pages, and who gives it.')
    it.update(state='cannot', by='claude', note=why.strip(), pdf=None, docx=None)
    w.save('build.json', rec)
    return f'left to the company: {it["req"]}'


def cmd_later(w, item, why):
    """An item the pages could give but this run does not write (it needs more than this session can read now): said, with what
    it needs, and left for a later run — never counted as built, never as the company's."""
    rec = _rec(w)
    it = _item(rec, item)
    if not why or not re.search(r'[\u0600-\u06FF]', why):
        raise Refused('say why, in formal Arabic: what writing it needs.')
    it.update(state='later', by='claude', note=why.strip(), pdf=None, docx=None)
    w.save('build.json', rec)
    return f'left for a later run: {it["req"]}'


def cmd_sign_built(w):
    """A seal given after the documents were written: every one still to be signed and written whole is signed and stamped now
    (a template's Word file sealed; a generator's letter made again from its kept data and sealed); built.json follows."""
    from ..generate.docx_kit import to_pdf
    rec = _rec(w)
    seal = seal_of(w)
    if not seal:
        raise Refused('no seal here: `seal <stamp> <signature> <name> <title> <the owner\'s words>` first.')
    done, left = [], []
    for it in rec['items']:
        if it['state'] != 'built' or not it.get('sign'):
            continue
        if it.get('gaps'):
            left.append(it['req'])
            continue
        docx = Path(it['docx']) if it.get('docx') else None
        if it.get('generator') and it.get('data'):
            from ..generate import letters
            from ..app.api import GEN
            from ..app.store import Store
            fn = GEN[it['generator']][0]
            if fn == 'm3':
                left.append(it['req'])
                continue
            docx = Path(it['pdf']).with_suffix('.docx')
            if it['generator'] == 'annex1':
                letters.annex1(it['data'], {**(Store(Path(rec['store'])).dossier(rec['dossier']).get('profile') or {}), **(it.get('ctx') or {})},
                               docx)
            else:
                getattr(letters, fn)(it['data'], docx)
        if not docx or not docx.exists():
            left.append(it['req'])
            continue
        if letterhead_of(w):                              # (put once: a document that has it keeps it)
            apply_letterhead(docx, letterhead_of(w))
        lang = 'en' if it.get('generator') else (draft_template(it['req']) or {}).get('lang') or 'en'
        apply_seal(docx, seal, company=(it.get('data') or {}).get('company') or '', lang=lang)
        pdf = to_pdf(docx)
        it.update(pdf=str(pdf), docx=str(docx), sign=False, signed=True)
        done.append(it['req'])
    w.save('build.json', rec)
    if rec.get('finished'):
        built = w.load('built.json', []) or []
        by = {x['item']: x for x in rec['items']}
        for b in built:
            x = by.get(b['item']) or {}
            b.update(pdf=x.get('pdf', b['pdf']), docx=x.get('docx', b.get('docx')), sign=x.get('sign', b.get('sign')),
                     signed=x.get('signed', b.get('signed', False)))
        w.save('built.json', built)
    return f"signed and stamped: {len(done)}" + (f" · left drafts (a gap, or nothing to sign again from): {', '.join(left)}" if left else '')


def draft_template(req):
    from ..generate import draft
    try:
        return draft.template(req)
    except Exception:                                     # noqa: BLE001 — no template: an English letter
        return None


def cmd_signed(w, item, pdf):
    """The company's hand-signed copy of a draft it was given to sign: it takes the draft's place (built.json follows); the eCTD
    stage and the reports then run again. Only a PDF, only an item written here and waiting for its signature."""
    rec = _rec(w)
    it = _item(rec, item)
    src = Path(pdf)
    if it['state'] != 'built' or not it.get('sign'):
        raise Refused(f'«{it["req"]}» is not a draft waiting for the company\'s signature.')
    if not src.is_file() or src.read_bytes()[:5] != b'%PDF-':
        raise Refused(f'{src.name}: the signed copy is a PDF (a scan of the printed, signed and stamped draft).')
    dst = w.root / 'built' / f"{Path(it['pdf']).stem}-signed.pdf"
    shutil.copyfile(src, dst)
    it.update(pdf=str(dst), sign=False, signed=True, signed_by='hand', draft_pdf=it.get('pdf'), gaps=[])   # the company's own final copy
    w.save('build.json', rec)
    if rec.get('finished'):
        built = w.load('built.json', []) or []
        for b in built:
            if b['item'] == it['item']:
                b.update(pdf=str(dst), sign=False, signed=True, gaps=[])
        w.save('built.json', built)
    return f"the signed copy replaces the draft of {it['req']}: {dst.name}"


def cmd_supply(w, item, src, seen=None, pages=None, title=None, replace=False, at=None):
    """The owner's own document for a required item still open, through the steps (supplied.prepare) and recorded in supplied.json
    with the item's place (its eCTD node, its substance), its party, what Claude read on it, and whether it is placed.
    `replace` (his words of 6/12, «اي ملف يتم إضافته … ليطابق البند المطلوب»: «استبدل مستنده» in the review): an item that holds
    documents of the CTD folder takes his file in their place — they stay out of eBOX's copy and the three outputs (`replace`:
    their plan paths, as the eCTD stage recorded the item in ebox.json `held`) — and an item that holds a file of his takes the
    new one in its place.
    `at`: when it was first given. A dossier made again on another machine gives each document back with its own time: dated
    now, a document that is in the package would read as given after it."""
    from . import supplied
    if at is not None and not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z', str(at)):
        raise Refused('--at takes the time it was first given, as the program writes one: 2026-12-01T09:00:00Z.')
    if not (seen or '').strip():
        raise Refused('read its pages first, and say what it is, who issued it, its date and that it is valid: --seen \'…\'.')
    found, swap = None, []
    for p in (w.load('review.json', {}) or {}).get('parties') or []:
        for i in p.get('items') or []:
            if i.get('slot') == item:
                found = (p, i)
    for x in ((w.load('build.json', {}) or {}).get('items') or []) if not found else []:     # a company item the build stage lists
        if x.get('item') == item:
            if replace and x.get('state') == 'built':
                raise Refused(f'{item}: written by the program — a file does not take its place (its signed copy: `signed`).')
            found = ({'key': 'company', 'kind': 'company', 'name': 'شركتك'},
                     {'slot': x['item'], 'req': x.get('req'), 'ctd': x.get('ctd'), 'node': x.get('node') or x.get('ctd'),
                      'substance': x.get('substance'), 'en': (x.get('title') or {}).get('en'), 'title': (x.get('title') or {}).get('ar')})
    if not found and replace:                             # an item that holds a document: his file takes its place
        prev = next((x for x in w.load('supplied.json', []) or [] if x.get('item') == item and x.get('node')), None)
        held = ((w.load('ebox.json', {}) or {}).get('held') or {}).get(item)
        if prev:                                          # a file of his before: the new one takes its place, and what that one took
            found = ({'key': prev.get('party'), 'kind': prev.get('party_kind'), 'name': prev.get('party_name')},
                     {'slot': item, 'req': prev.get('req'), 'ctd': prev.get('ctd'), 'node': prev['node'], 'substance': prev.get('substance'),
                      'en': prev.get('title'), 'title': prev.get('title_ar'), 'doc_class': prev.get('doc_class')})
            swap = list(prev.get('replace') or [])
        elif held and held.get('paths'):
            found = ({}, {'slot': item, 'req': held.get('req'), 'ctd': held.get('ctd'), 'node': held.get('node') or held.get('ctd'),
                          'substance': held.get('substance'), 'en': held.get('en'), 'title': held.get('title'), 'doc_class': held.get('doc_class')})
            swap = list(held['paths'])
        else:
            raise Refused(f'{item}: no document of the CTD folder in this item to replace (ebox.json `held`, which the eCTD stage '
                          'writes: run it again first if the dossier was made before it), nor a file of the owner\'s.')
    if not found:
        raise Refused(f'{item}: not an open item of this dossier (review.json lists them by party, each by its slot; '
                      'the eCTD stage makes that list).')
    party, it = found
    path = Path(src)
    if not path.is_file():
        raise Refused(f'{path}: no such file.')
    dst = w.root / 'supplied' / f"{_slug(item)}.pdf"
    try:
        name = (title or it.get('en') or it.get('title') or item).strip()                         # its title, as a written one has
        got = supplied.prepare(w, path, dst, it.get('doc_class') or 'company_technical', pages,
                               title=' — '.join(x for x in (name, it.get('substance')) if x),
                               subject=' '.join(x for x in (it.get('ctd') or it.get('node'), name) if x))
    except supplied.Unfit as e:
        raise Refused(str(e))
    rec = [x for x in (w.load('supplied.json', []) or []) if x.get('item') != item]
    rec.append({'item': item, 'slot': item, 'req': it.get('req'), 'ctd': it.get('ctd'), 'node': it.get('node') or it.get('ctd') or '',
                'title': (title or it.get('en') or it.get('title') or item).strip(), 'title_ar': it.get('title'), 'substance': it.get('substance'),
                'pdf': str(dst), 'name': path.name, 'pages_taken': pages, 'party': party.get('key'), 'party_kind': party.get('kind'),
                'party_name': party.get('name'), 'seen': seen.strip()[:400], **got,
                **({'doc_class': it['doc_class'], 'replace': swap} if swap else {}),
                'at': at or datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')})
    w.save('supplied.json', rec)
    if got['state'] != 'ready':
        dst.unlink(missing_ok=True)
        raise Refused(f"{item}: not placed — " + ' · '.join(got['why']))
    done = ' · '.join(got['done']) or 'nothing to fix'
    off = _off_the_list(w, item, path.name)
    return (f"{item} ({it.get('ctd') or ''}) takes {path.name} ({got['pages']} page(s); {done})"
            + (f" in the place of {len(swap)} document(s) of the CTD folder" if swap else '')
            + (' · off the build list: finish no longer waits on it' if off else '') + ' — run the eCTD stage and the reports again')


def _off_the_list(w, item, name):
    """His file placed for an item the build stage lists, while the build is open: the item is no longer missing. It leaves the
    list — the build stage, run again, would not list it (it has its document) — with the question asked of him on it, which is no
    longer his to answer; `finish` no longer waits on it (a real dossier, 7/12: a company item found in the dossier and supplied
    stayed «to do», and finish refused). An item the program wrote stays on the list."""
    rec = w.load('build.json') or {}
    it = next((x for x in rec.get('items') or [] if x.get('item') == item), None)
    if rec.get('finished') or not it or it.get('state') == 'built':
        return False
    rec['items'] = [x for x in rec['items'] if x is not it]
    rec.setdefault('supplied', {})[item] = name
    w.save('build.json', rec)
    asks = w.load(ASKS, {}) or {}
    if asks.pop(item, None) is not None:
        w.save(ASKS, asks)
    return True


def cmd_ask(w, item, question, *options):
    """A choice that is his to make, not a fact the pages give nor a document to bring (his dossier of 29/11: the S-part option of
    each substance's maker — DMF, CEP or full details — went to his list as a missing document): asked in the page as a question
    with its choices, one tap; the item waits («ask») and is written with his choice once he answers (the build stage, run again,
    marks it «to do» with it)."""
    rec = _rec(w)
    if rec.get('finished'):
        raise Refused('the build is finished: ask while the build is open (after the build stage, before finish).')
    it = _item(rec, item)
    if it['state'] in ('built', 'later'):
        raise Refused(f'«{it["item"]}» is {it["state"]}: nothing to ask.')
    question = (question or '').strip()
    if not re.search(r'[\u0600-\u06FF]', question):
        raise Refused('the question in formal Arabic.')
    opts = list(dict.fromkeys(o.strip()[:120] for o in options if o and o.strip()))
    if len(opts) < 2:
        raise Refused('two choices at least, each as the dossier would write it.')
    asks = w.load(ASKS, {}) or {}
    asks[it['item']] = {'req': it['req'], 'question': question[:200], 'options': opts[:6],
                        'title': it['title'], 'ctd': it.get('ctd'), 'at': datetime.datetime.now().isoformat(timespec='seconds')}
    w.save(ASKS, asks)
    it.update(state='ask', note='سؤال للمالك: ' + question[:200])
    w.save('build.json', rec)
    return f'asked: {it["item"]} — he chooses in the page (question {ask_id(it["item"])}); when he answers, write it with his choice.'


def cmd_redo(w, item, why):
    """A company document the dossier HAS, but that is not valid as it is (his dossier of 29/11: the registration form still giving
    the old composition and without the company's stamp EDA asked for — it was neither written again nor counted as missing). It
    joins the list as an item to write like a missing one; the document written takes the received one's place in eBOX's copy and
    in the three outputs. Another party's document (the authority's, a certificate) is never written: only its issuer gives one."""
    from ..generate import draft
    rec = _rec(w)
    if rec.get('finished'):
        raise Refused('the build is finished: redo an item while the build is open (after the build stage, before finish).')
    if not why or not re.search(r'[\u0600-\u06FF]', why):
        raise Refused('say why, in formal Arabic: what in the received document is not valid as it is.')
    st, slots = _open(rec)
    cands = [s for s in slots.values() if item in (s.slot_id, s.req_id)]
    if not cands:
        raise Refused(f'no item «{item}» among this dossier\'s requirements.')
    if len(cands) > 1:
        raise Refused(f'«{item}» is {len(cands)} items (one a substance): name one: {", ".join(s.slot_id for s in cands)}.')
    s = cands[0]
    if any(x['item'] == s.slot_id for x in rec['items']):
        raise Refused(f'«{s.slot_id}» is on the list already (`list`): write it there.')
    if s.doc_class in ('eda_document', 'third_party_certificate'):
        raise Refused(f'«{s.slot_id}» is issued by another party (the authority, or the holder of a certificate): only its issuer '
                      'gives a valid one — it stays in that party\'s request.')
    entry = draft.template(s.req_id) or {}
    kind = _gen_kind(s.req_id)
    if entry.get('draft') == 'none' or not entry or (entry.get('draft') == 'generator' and not kind):
        raise Refused(f'«{s.slot_id}» has no template or generator here: the company gives a new one (say it in the needs).')
    rec['items'].append({'item': s.slot_id, 'req': s.req_id, 'ctd': s.ctd, 'node': (list(s.ectd or []) or [s.ctd or ''])[0],
                         'title': _title(s.title), 'substance': (s.item or {}).get('name') if isinstance(s.item, dict) else None,
                         'why_open': [], 'how_ar': None, 'template': entry.get('draft'), 'kind': entry.get('kind'),
                         'generator': kind if entry.get('draft') == 'generator' else None, 'state': 'to do', 'note': '',
                         'redo': why.strip()})
    w.save('build.json', rec)
    return f'to write again: {s.slot_id} — {why.strip()}'


def cmd_finish(w):
    rec = _rec(w)
    todo = [x['item'] for x in rec['items'] if x['state'] == 'to do']
    if todo:
        raise Refused(f'still to do: {", ".join(todo)} — write, generate, cannot or later each.')
    built = [{'item': x['item'], 'req': x['req'], 'node': x['node'], 'ctd': x['ctd'], 'title': x['title'].get('en') or x['req'],
              'title_ar': x['title'].get('ar'), 'substance': x.get('substance'), 'pdf': x['pdf'], 'docx': x.get('docx'),
              'how': x.get('how'), 'sign': x.get('sign'), 'signed': x.get('signed', False), 'gaps': x.get('gaps') or [],
              'redo': x.get('redo')}
             for x in rec['items'] if x['state'] == 'built']
    w.save('built.json', built)
    rec['finished'] = True
    w.save('build.json', rec)
    store = Path(rec['store'])
    if store.exists():                                    # the eCTD stage makes eBOX's copy again, with what was built
        shutil.rmtree(store)
    cannot = sum(1 for x in rec['items'] if x['state'] == 'cannot')
    return f'built: {len(built)} · left to the company: {cannot} · to be signed: {sum(1 for b in built if b["sign"])}'


def summary(w):
    """For the report and the worker: what was built, what is left to the company, what must be signed, the gaps left."""
    rec = w.load('build.json') or {}
    items = rec.get('items') or []
    return {'built': [x for x in items if x['state'] == 'built'], 'cannot': [x for x in items if x['state'] == 'cannot'],
            'later': [x for x in items if x['state'] == 'later'], 'todo': [x for x in items if x['state'] == 'to do'],
            'asked': [x for x in items if x['state'] == 'ask'],
            'finished': rec.get('finished', False), 'others': rec.get('others', 0)}


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    w, cmd, args = Work(Path(argv[0])), argv[1], argv[2:]

    def load(raw):
        try:
            if raw == '-':
                raw = sys.stdin.read()
            elif raw.startswith('@'):
                raw = Path(raw[1:]).read_text(encoding='utf-8')
            return json.loads(raw)
        except (OSError, json.JSONDecodeError) as e:
            raise Refused(f'the input is not a JSON object that could be read ({e}).')
    try:
        if cmd == 'list':
            out = cmd_list(w)
        elif cmd == 'docs':
            out = cmd_docs(w)
        elif cmd == 'pages' and args:
            out = cmd_pages(w, args[0])
        elif cmd == 'view' and args:
            out = cmd_view(w, args[0])
        elif cmd == 'brief' and args:
            out = cmd_brief(w, args[0])
        elif cmd == 'write' and len(args) == 2:
            out = cmd_write(w, args[0], load(args[1]))
        elif cmd == 'generate' and len(args) == 2:
            out = cmd_generate(w, args[0], load(args[1]))
        elif cmd == 'cannot' and len(args) == 2:
            out = cmd_cannot(w, args[0], args[1])
        elif cmd == 'later' and len(args) == 2:
            out = cmd_later(w, args[0], args[1])
        elif cmd == 'redo' and len(args) == 2:
            out = cmd_redo(w, args[0], args[1])
        elif cmd == 'ask' and len(args) >= 4:
            out = cmd_ask(w, *args)
        elif cmd == 'seal' and (len(args) == 5 or len(args) == 8 and args[5] == '--en'):
            out = cmd_seal(w, *args[:5], *args[6:8])
        elif cmd == 'letterhead' and len(args) == 1:
            out = cmd_letterhead(w, args[0])
        elif cmd == 'sign-built':
            out = cmd_sign_built(w)
        elif cmd == 'signed' and len(args) == 2:
            out = cmd_signed(w, args[0], args[1])
        elif cmd == 'supply' and len(args) >= 2:
            opts, rest = {}, list(args[2:])
            while rest:
                k = rest.pop(0)
                if k == '--replace':
                    opts['replace'] = True
                    continue
                if k not in ('--seen', '--pages', '--title', '--at') or not rest:
                    raise Refused(f'supply takes --seen \'…\', and may take --pages 1-3, --title \'…\', --at <when first given> and --replace ({k}?).')
                opts[k[2:]] = rest.pop(0)
            out = cmd_supply(w, args[0], args[1], **opts)
        elif cmd == 'finish':
            out = cmd_finish(w)
        else:
            print(__doc__)
            return 1
    except Refused as e:
        print('REFUSED: ' + str(e))
        return 2
    print(out)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
