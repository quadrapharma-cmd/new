"""Documents Claude writes for the list's items from the papers read (his words of 2/12: «زود النتايج اللي تقفل بيها نقاط و تعمل منها
مستندات»): each through the engine's own generator (dossier_engine/generate), from the state facts.py makes and the company's sheet — the
composition certificate on the approved composition (and on the new one too while its final approval is pending: he chooses), and the
justification of the equivalence waiver when the dosage form is an aqueous solution at use. What a generator needs and neither the papers
nor the company's sheet give (the signatory before the company's sheet is saved, the reference product) is left as a line to fill and
said, never guessed; every document is a draft until it is signed. The items written become «written» in round.py's findings.

    python3 sheet/docs.py READINGS.json LIST.json OUTDIR [--company COMPANY.json] [--letterhead LETTERHEAD.docx] [--answers A.json]
                          [--today YYYY-MM-DD] [--findings FINDINGS.json]"""
import argparse
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import close as CL  # noqa: E402
import marks as MK  # noqa: E402
import topdf  # noqa: E402
import facts as F  # noqa: E402
import readings as RD  # noqa: E402
import requirements as RQ  # noqa: E402
from dossier_engine.generate import letters  # noqa: E402

BLANK = '……………………'
TO_MG = {'mg': Decimal(1), 'g': Decimal(1000), 'gm': Decimal(1000), 'kg': Decimal(1000000), 'mcg': Decimal('0.001'), 'µg': Decimal('0.001'),
         'ug': Decimal('0.001')}


def mg(row):
    """A component's quantity in mg (the certificate's unit), or None when its unit is not one of weight."""
    unit = str(row.get('unit') or 'mg').strip().lower()
    if row.get('qty') in (None, '') or unit not in TO_MG:
        return None
    return Decimal(str(row['qty'])) * TO_MG[unit]


def amount(r):
    return ' '.join(str(x) for x in (r.get('name'), r.get('qty'), r.get('unit')) if x not in (None, ''))


def total_mg(total):
    """«15.08 g» → 15080 (mg); None when the total is not a weight read."""
    m = re.match(r'\s*(\d+(?:\.\d+)?)\s*([a-zµ]+)?', str(total or '').lower())
    if not m:
        return None
    unit = m.group(2) or 'mg'
    return Decimal(m.group(1)) * TO_MG[unit] if unit in TO_MG else None


def signer(company):
    """(company, signatory, title, blanks): from the company's sheet, or lines to fill while it is not saved."""
    c = RD.unwrap(company) if company else {}
    s = c.get('signer') or {}
    out = (c.get('name_en') or c.get('name_ar') or BLANK, s.get('name_en') or s.get('name_ar') or BLANK, s.get('title_en') or s.get('title_ar') or BLANK)
    blanks = [w for w, v in zip(('اسم الشركة', 'اسم المفوَّض بالتوقيع', 'وظيفته'), out) if v == BLANK]
    return out + (blanks,)


def composition_data(C, rows, total):
    P = C.S['product']
    comps, bad = [], []
    for r in rows:
        q = mg(r)
        if q is None:
            bad.append(r.get('name'))
            continue
        comps.append({'name': r.get('name'), 'function': r.get('function') or BLANK, 'qty_mg': q, 'standard': r.get('standard') or BLANK})
    return {'trade_name': (P.get('name') or {}).get('value'), 'dosage_form': (P.get('dosage_form') or {}).get('value'), 'components': comps}, bad


def write_composition(i, C, out, company, letterhead):
    """The composition certificate on the composition the state stands on; and, while a change of composition waits for its final
    approval, on the new one too, named so."""
    firm, who, title, blanks = signer(company)
    variants = []
    rows, total, fds = CL.composition(C)
    variants.append(('approved', rows, total, fds))
    pend = next((p for p in C.S['pending'] if p['kind'] == 'composition_change'), None)
    if pend:
        x = pend['change']['facts']
        variants.append(('new', x.get('composition') or [], x.get('total'), [pend['from']]))
    files, notes, srcs = [], [], []
    for which, rows, total, fds in variants:
        if not [r for r in rows if not str(r.get('function') or 'active').lower().startswith('activ')]:
            notes.append(f"لم يُكتب على {'التركيب المعتمد' if which == 'approved' else 'التركيب الجديد'}: لم يُقرأ بيان سواغاته.")
            continue
        data, bad = composition_data(C, rows, total)
        if bad:
            notes.append('وحدة كمية غير وزنية لـ: ' + '، '.join(bad) + '؛ لم تُكتب في الشهادة.')
        data.update(signatory=who, signatory_title=title, company=firm)
        path = Path(out) / f"composition-certificate-{which}.docx"
        _, grand = letters.composition_certificate(data, path, letterhead)
        said = total_mg(total)
        if said is not None and grand != said:
            notes.append(f"مجموع المكونات {grand} mg لا يساوي الوزن الكلي المقروء {total}: تُراجع الكميات.")
        files.append(str(path))
        srcs += fds
    if not files:
        return None
    why = ('كُتبت شهادة التركيب على التركيب المعتمد' + (' وعلى الجديد (يُختار منهما حين تُعرف الموافقة النهائية على تغيير التركيب)' if len(files) > 1 else '')
           + '؛ مسودة حتى توقَّع' + (f"، وتُكمل فيها: {'، '.join(blanks)} من ورقة الشركة" if blanks else '') + '.' + (' ' + ' '.join(notes) if notes else ''))
    return {**CL.found('written', why, srcs), 'files': files}


def write_waiver(i, C, out, company, letterhead):
    """The justification of the equivalence waiver for a product that is an aqueous solution when taken (EDA GL.CAPP.024 §2.2)."""
    if not str(i.get('title_ar') or '').startswith('مبرر الإعفاء'):
        return None
    P = C.S['product']
    form = (P.get('dosage_form') or {}).get('value')
    if not form or not RQ.route_of(form)['aqueous_solution']:
        return None
    firm, who, title, blanks = signer(company)
    rows, total, fds = CL.composition(C)
    act = [r for r in rows if str(r.get('function') or 'active').lower().startswith('activ')] or \
          [{'name': s['name'], 'qty': s.get('strength'), 'unit': ''} for s in C.S['substances']]
    exc = [r.get('name') for r in rows if not str(r.get('function') or 'active').lower().startswith('activ')]
    name = (P.get('name') or {}).get('value')
    text = (f"{name} is a {form.lower()}: it is dissolved in water before use and taken as an oral solution. The Egyptian Drug Authority's "
            'guideline on bioequivalence (GL.CAPP.024, §2.2) lists aqueous oral solutions and powders for reconstitution as a solution '
            'among the products for which bioequivalence data are not required, so no bioequivalence study is submitted. '
            f"Each unit contains: {'; '.join(amount(r) for r in act)}"
            + (f"; excipients: {', '.join(exc)}." if exc else '.') + f" Reference product: {BLANK} (to be named).")
    data = {'trade_name': name, 'section': i.get('ctd') or '5.3.1.2', 'item': 'Bioequivalence study report — waiver', 'justification': text,
            'references': 'EDA GL.CAPP.024 (bioequivalence), §2.2', 'company': firm, 'signatory': who, 'signatory_title': title}
    path = Path(out) / 'be-waiver-justification.docx'
    letters.justification(data, path, letterhead)
    why = ('كُتب مبرر الإعفاء من دراسة التكافؤ (GL.CAPP.024 §2.2)؛ مسودة حتى توقَّع، ويُسمّى فيه المستحضر المرجعي'
           + (f"، وتُكمل: {'، '.join(blanks)} من ورقة الشركة" if blanks else '') + '.')
    return {**CL.found('written', why, [(P.get('dosage_form') or {}).get('from')] + list(fds)), 'files': [str(path)]}


WRITERS = {'M1-31': write_composition, 'M5-04': write_waiver}


def write(readings, lst, out, company=None, letterhead=None, answers=None, today=None, files=None):
    """{item key: finding with its files} for the items a writer covers and the papers allow. `files`: the company's letterhead, stamp
    and signature as local files ({letterhead, stamp, signature}); `letterhead` a file that stands for the company's."""
    files = {**(files or {}), **({'letterhead': letterhead} if letterhead else {})}
    consent = bool(((RD.unwrap(company) if company else {}).get('consent') or {}).get('given'))
    lst = RD.unwrap(lst)
    Path(out).mkdir(parents=True, exist_ok=True)
    C = CL.Context(readings, answers, today, (lst.get('case') or {}).get('submission'))
    done = {}
    for i in lst.get('items') or []:
        w = WRITERS.get(i.get('req'))
        if w is None or i.get('word') == 'exempt':
            continue
        r = w(i, C, out, company, None)                  # the engine's letterhead is a line of text; the company's paper goes on after
        if r:
            said = []
            for f in r['files']:
                said = MK.apply(f, files.get('letterhead'), files.get('stamp'), files.get('signature'), consent) or said
            if said:
                r = {**r, 'why': r['why'] + ' ' + '؛ '.join(said) + '.'}
            done[i['key']] = {**r, **pdfs_of(r['files'], Path(out) / 'pdf'), 'at': C.today + 'T00:00:00Z'}
    return done


def pdfs_of(files, out):
    """{'pdfs': [the PDF of each document written]} — what the dossier takes and what he opens anywhere; {'pdf_error'} when it
    cannot be made here (no LibreOffice), and the Word files stay."""
    if not topdf.office():
        return {'pdf_error': 'LibreOffice غير موجود هنا؛ يبقى المستند Word ويُحوَّل عند التسكين.'}
    pdfs = []
    for f in files:
        try:
            pdfs.append(str(topdf.convert(f, out)))
        except (RuntimeError, OSError) as ex:
            return {'pdfs': pdfs, 'pdf_error': f'{Path(f).name}: {ex}'}
    return {'pdfs': pdfs}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('readings')
    ap.add_argument('list')
    ap.add_argument('out')
    ap.add_argument('--company')
    ap.add_argument('--letterhead')
    ap.add_argument('--answers')
    ap.add_argument('--today')
    ap.add_argument('--findings', help='a findings file of close.py to add the written items to')
    a = ap.parse_args(argv)
    load = lambda p: json.loads(Path(p).read_text(encoding='utf-8')) if p else None      # noqa: E731
    done = write(load(a.readings), load(a.list), a.out, load(a.company), a.letterhead, load(a.answers) or {}, a.today)
    if a.findings:
        fp = Path(a.findings)
        fnd = load(a.findings) if fp.exists() else {'read': [], 'status': {}}
        fnd['status'].update(done)
        fp.write_text(json.dumps(fnd, ensure_ascii=False, indent=1), encoding='utf-8')
    for k, v in done.items():
        print('كُتب:', ' ، '.join(Path(x).name for x in v['files']), '—', v['why'])
    print(f'مستندات كُتبت: {sum(len(v["files"]) for v in done.values())} لـ{len(done)} من البنود.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
