"""After submission (point 23 of the missing list): the authority's letter on a dossier it received — a query, a deficiency letter, a
laboratory's remarks (readings type «authority_query») — set against the list. Each of its points is put on the items its CTD section
is in, and stays open until the company's reply answers it; the date to reply by is the letter's own, or its days counted from its date,
with the days left; and the reply is drafted point by point — what the file now holds for the point, from a paper dated after the
letter, or a blank to fill with what is still missing — as a Word draft on the company's paper, for him to complete and sign.

A letter as Claude reads it: {"type": "authority_query", "date", "ref": its number, "facts": {"due": "YYYY-MM-DD" | null,
"within_days": n | null, "lang": "ar" | "en", "points": [{"no", "text": as the letter writes it, "ctd": the section it names or null,
"state": "open" | "answered"}]}} — a point is answered when Claude reads the company's reply that answers it (its state «answered» in
the letter's reading), or when he says so (the answer «reply:<letter ref>:<point no>» = answered).

    python3 sheet/reply.py READINGS.json LIST.json [--answers ANSWERS.json] [--today YYYY-MM-DD]"""
import argparse
import datetime
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'engine'))

import facts as F  # noqa: E402
import readings as RD  # noqa: E402

BLANK = '……………………'


def qid(ref, no):
    return f"reply:{ref}:{no}"


def norm(ctd):
    return re.sub(r'\s+', '', str(ctd or '')).upper().rstrip('.')


def under(n, c):
    """Section n is c or lies under it: «3.2.P.5.1» under «3.2.P.5», but «1.1.10» not under «1.1.1»."""
    return n == c or (n.startswith(c) and not n[len(c)].isdigit())


def items_for(lst, ctd):
    """The list's items a point's CTD section is in: the section itself, or the items under it («3.2.P.5» holds 3.2.P.5.1 …)."""
    c = norm(ctd)
    if not c:
        return []
    live = [i for i in lst.get('items') or [] if i.get('word') != 'exempt' and norm(i.get('ctd'))]
    out = [i for i in live if under(norm(i['ctd']), c)]
    if not out:                                                  # a section deeper than the list's own («3.2.P.5.1.2» in 3.2.P.5.1)
        out = [i for i in live if under(c, re.split(r'[–(]', norm(i['ctd']))[0])]
    return out


def due_of(d):
    x = d.get('facts') or {}
    if x.get('due'):
        return str(x['due'])
    if x.get('within_days') and d.get('date') and len(str(d['date'])) == 10:
        return (datetime.date.fromisoformat(str(d['date'])) + datetime.timedelta(days=int(x['within_days']))).isoformat()
    return None


def letters_of(readings, lst, answers=None, today=None):
    """[{ref, date, from, due, days_left, overdue, lang, points: [{no, text, ctd, state, keys, items}], open}] for each letter of the
    authority read, oldest first."""
    answers = answers or {}
    today = today or datetime.date.today().isoformat()
    out = []
    docs = sorted(((f, d) for f, d in RD.docs(readings) if d.get('type') == 'authority_query'), key=lambda fd: str(fd[1].get('date') or ''))
    for f, d in docs:
        x = d.get('facts') or {}
        ref = d.get('ref') or d.get('date') or f.get('name')
        pts = []
        for n, p in enumerate(x.get('points') or [], 1):
            no = p.get('no') or n
            state = 'answered' if p.get('state') == 'answered' or answers.get(qid(ref, no)) == 'answered' else 'open'
            its = items_for(lst, p.get('ctd'))
            pts.append({'no': no, 'text': p.get('text') or '', 'ctd': p.get('ctd'), 'state': state, 'keys': [i['key'] for i in its],
                        'items': [f"{i['ctd']} {i['title_ar']}" for i in its]})
        due = due_of(d)
        left = (datetime.date.fromisoformat(due) - datetime.date.fromisoformat(today)).days if due and len(due) == 10 else None
        out.append({'ref': ref, 'date': d.get('date'), 'title': d.get('title'), 'from': F.ref(f, d), 'due': due, 'days_left': left,
                    'overdue': left is not None and left < 0, 'lang': x.get('lang') or 'ar', 'points': pts,
                    'open': sum(1 for p in pts if p['state'] == 'open')})
    return out


def apply(status, letters):
    """Each open point a problem of its items: a ready item is partial again, and the point's words go into what the item says (and so
    into the request letters). → the new status."""
    status = dict(status)
    for L in letters:
        for p in L['points']:
            if p['state'] != 'open':
                continue
            said = f"سؤال الهيئة (خطاب {L['ref']}، {F.when(L['date']) if L.get('date') else 'بلا تاريخ'}، النقطة {p['no']}): {p['text']}"
            for k in p['keys']:
                s = status.get(k) or {'state': 'partial', 'why': '', 'sources': []}
                status[k] = {**s, 'state': 'partial' if s.get('state') in ('ready', 'written', None) else s['state'],
                             'why': (s.get('why') + ' ' if s.get('why') else '') + said[:600]}
    return status


def answer_of(p, L, lst, status, readings):
    """What the reply says for one point: what the file holds for it from a paper dated on or after the letter, or a blank and what is
    still missing."""
    if p['state'] == 'answered':
        return 'أُجيب عنه.' if L['lang'] == 'ar' else 'Answered.'
    if not p['keys']:
        return BLANK
    by = {i['key']: i for i in lst.get('items') or []}
    dates = {}
    for f, d in RD.docs(readings):
        dates.setdefault((f.get('name'), d.get('pages') or ''), []).append(d.get('date'))
    have, lack = [], []
    for k in p['keys']:
        s, i = status.get(k) or {}, by.get(k) or {}
        new = [s2 for s2 in s.get('sources') or [] if any(x and L.get('date') and not F.before(x, L['date'])
                                                           for x in dates.get((s2.get('name'), s2.get('pages') or ''), []))]
        if new:
            have.append(f"{i.get('ctd')}: " + '، '.join(f"«{s2['name']}» ص{s2['pages']}" if s2.get('pages') else f"«{s2['name']}»" for s2 in new))
        else:
            lack.append(f"{i.get('ctd')} {i.get('title_ar')}")
    if have and not lack:
        return 'يُرفق في: ' + '؛ '.join(have) + '.'
    return BLANK + (' (يُرفق في: ' + '؛ '.join(have) + '؛' if have else ' (') + ' ينقص: ' + '، '.join(lack) + ')'


def write(letters, lst, status, readings, out, company=None, files=None):
    """A reply draft per letter with an open point: reply-<ref>.docx in out (and its PDF in out/pdf), on the company's paper with its
    stamp and signature where he consented (marks.py), as every document the program writes. → {letter ref: {'file', 'pdf'?}}."""
    import docs as DC                                            # the documents step's own signer, PDF and marks
    import marks as MK
    from dossier_engine.generate.docx_kit import new_doc, para, table
    out = Path(out)
    made = {}
    company = RD.unwrap(company) if company else {}
    c = company.get('signer') or {}
    firm = company.get('name_ar') or company.get('name_en') or BLANK
    who = c.get('name_ar') or c.get('name_en') or BLANK
    firm_en, who_en, _, _ = DC.signer(company)
    name = ((lst.get('case') or {}).get('name')) or BLANK
    for L in letters:
        if not L['open']:
            continue
        out.mkdir(parents=True, exist_ok=True)
        ar = L['lang'] == 'ar'
        d = new_doc(draft=True)
        if ar:
            para(d, 'السادة/ هيئة الدواء المصرية', ar=True)
            para(d, f"الموضوع: الرد على خطاب سيادتكم رقم {L['ref']} بتاريخ {F.when(L['date']) if L.get('date') else BLANK} بشأن المستحضر «{name}»", ar=True, bold=True)
            para(d, 'تحية طيبة، وبعد،', ar=True)
            para(d, 'نتشرف بأن نرفق لسيادتكم الرد على ما ورد في الخطاب المشار إليه، نقطة نقطة، على النحو الآتي:', ar=True)
            rows = [[str(p['no']), p['text'], answer_of(p, L, lst, status, readings), '، '.join(p['items']) or BLANK] for p in L['points']]
            table(d, ['النقطة', 'ملاحظة الهيئة', 'الرد', 'مكانه في الملف'], rows, ar=True)
            para(d, 'وتفضلوا بقبول فائق الاحترام،', ar=True)
            para(d, f"الشركة: {firm}", ar=True)
            para(d, f"المفوَّض بالتوقيع: {who}", ar=True)
            para(d, 'Signature:', ar=False)
        else:
            para(d, 'To: Egyptian Drug Authority')
            para(d, f"Subject: {name} — reply to your letter {L['ref']} dated {L.get('date') or BLANK}", bold=True)
            para(d, 'We are pleased to reply to the points of the above letter as follows:')
            rows = [[str(p['no']), p['text'], answer_of(p, L, lst, status, readings), ', '.join(p['items']) or BLANK] for p in L['points']]
            table(d, ['Point', "The Authority's remark", 'Reply', 'Place in the dossier'], rows)
            para(d, f"Company: {firm_en}")
            para(d, f"Authorised signatory: {who_en}")
            para(d, 'Signature:')
        path = out / f"reply-{re.sub(r'[^A-Za-z0-9]+', '-', str(L['ref'])).strip('-').lower() or 'letter'}.docx"
        d.save(path)
        files = files or {}
        if files.get('letterhead') or files.get('stamp') or files.get('signature'):
            MK.apply(path, files.get('letterhead'), files.get('stamp'), files.get('signature'), bool((company.get('consent') or {}).get('given')))
        pdf = DC.pdfs_of([path], out / 'pdf')
        made[L['ref']] = {'file': str(path), **({'pdf': pdf['pdfs'][0]} if pdf.get('pdfs') else {})}
    return made


def days(n):
    """A count of days as formal Arabic says it."""
    return 'يوم واحد' if n == 1 else 'يومان' if n == 2 else f'{n} أيام' if 3 <= n <= 10 else f'{n} يومًا'


def due_ar(x):
    if not x['due']:
        return 'لم يذكر الخطاب موعدًا للرد'
    left = x['days_left']
    return f"يلزم الرد حتى {F.when(x['due'])}" + ('، وقد انقضت المهلة' if x['overdue'] else ' (ينتهي الموعد اليوم)' if left == 0
                                                  else f" (بقي {days(left)})" if left is not None else '')


def report(letters):
    """The authority's letters after submission, in formal Arabic."""
    L = []
    for x in letters:
        L.append(f"- خطاب الهيئة {x['ref']} ({F.where(x['from'])}): عدد نقاطه {len(x['points'])}، المفتوح منها {x['open']}؛ {due_ar(x)}.")
        for p in x['points']:
            L.append(f"  • النقطة {p['no']} ({'أُجيب عنها' if p['state'] == 'answered' else 'مفتوحة'}): {p['text']}"
                     + (f" ← {'، '.join(p['items'])}" if p['items'] else ' ← لم يذكر الخطاب قسمًا من الملف'))
    return '\n'.join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('readings')
    ap.add_argument('list')
    ap.add_argument('--answers')
    ap.add_argument('--today')
    a = ap.parse_args(argv)
    rd = json.loads(Path(a.readings).read_text(encoding='utf-8'))
    lst = RD.unwrap(json.loads(Path(a.list).read_text(encoding='utf-8')))
    answers = json.loads(Path(a.answers).read_text(encoding='utf-8')) if a.answers else {}
    print(report(letters_of(rd, lst, answers, a.today)) or 'لا خطابات من الهيئة بين الأوراق المقروءة.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
