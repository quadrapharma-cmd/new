"""The numbers of a validation report checked against its raw printouts (his words of 2/12: «زود النتايج اللي تقفل بيها نقاط و تعمل منها
مستندات»; a validation report can carry an injection copied twice, one data set used for three experiments, and RSDs that do not follow
from their numbers). Every page of a chromatography printout is read — the injection it belongs to (data file, sample,
date, operator) and its peaks (retention time, area, and height, symmetry and plates where the report prints them) — from an Agilent
ChemStation report (area percent, or with performance), a Waters Empower report, a Thermo Chromeleon «Integration Results» or a
Shimadzu LabSolutions «Peak Table» (these two read by their table's own header line, whatever order its columns were set up in; a table
whose header names no number, retention time and area reads no peak, and that is said by its count); pages without text are listed
apart, to be looked at as pictures.
Then the numbers the report states, as Claude read them (CLAIMS.json), are checked: a value no injection has (with the nearest raw value
and its page), values copied the same where the raw ones differ, one set of results used for two experiments, and a mean or an RSD that
does not follow from the numbers given.

    python3 sheet/chroma.py read PRINTOUTS.pdf OUT.json
    python3 sheet/chroma.py check OUT.json CLAIMS.json

CLAIMS.json: [{"name": "system suitability", "of": "area" | "result", "values": [...], "mean": optional, "rsd": optional (%),
"injections": its injections (pages or a sample-name pattern), "day": 1 | 2 …, "analyst": 1 | 2 …}] — two groups of other days
injected on one day, or of other analysts printed under one operator, are said. A group of
results may say how they are computed from the injections (an external standard): "compute": {"std": pages or a sample-name pattern,
"test": the same, "std_weight", "test_weight", "purity" (% of the standard, 100 if not said), "factor" (every other constant of the
formula: dilutions, the label claim, the mean weight)} — each result = test area ÷ mean standard area × std weight ÷ test weight ×
purity ÷ 100 × factor × 100, and each value the report gives is compared with it."""
import argparse
import json
import re
import statistics
import subprocess
import sys
from pathlib import Path

NUM = r'\d+(?:\.\d+)?(?:e[+-]?\d+)?'
EMPOWER = re.compile(rf'^\s*(\d+)\s+(.+?)\s+(\d+\.\d+)\s+({NUM})\s+({NUM})\s+({NUM})\s+({NUM})\s+(\d+(?:\.\d+)?)\s*$', re.I)
AREA_PCT = re.compile(rf'^\s*(\d+)\s+(\d+\.\d+)\s+([A-Z]{{1,4}})\s+(\d+\.\d+)\s+({NUM})\s+(\d+\.\d+)\s*(.*?)\s*$', re.I)
DEC, NUMBER = re.compile(r'\d+\.\d+'), re.compile(NUM, re.I)
KINDS = (('no', r'no\.?|peak ?#|peak no\.?|#'), ('name', r'(?:peak )?name|component(?: name)?'),
         ('rt', r'(?:ret(?:ention|\.)? ?\.? ?time|r\.? ?t\.?)(?: ?\[?min\]?)?'),
         ('area', r'area(?: ?\[[^\]]*\])?'), ('height', r'height(?: ?\[[^\]]*\])?'))
PERFORMANCE = re.compile(rf'^\s*(\d+\.\d+)\s+(\S+)\s+({NUM})\s+({NUM})\s+(\d+\.\d+)\s+(\d+\.\d+)\s+(\d+)\s+(\S+)\s+(\S+)\s*$', re.I)


def field(t, label):
    m = re.search(label + r'\s*:?\s*(.+?)(?:\s{2,}|$)', t, re.M)
    return m.group(1).strip() if m else None


def header(t):
    """The injection a page names: ChemStation's «Data File … Sample Name … Injection Date … Inj», or Empower's «Sample Name … Injection #
    … Date Acquired»; None when the page names none (a continuation page)."""
    df = re.search(r'Data File(?i:\s*name)?\s*:?\s+(.+)', t)
    sample = field(t, r'Sample Name') or field(t, r'Injection Name')
    if not df and not sample:
        return None
    inj = re.search(r'\bInj(?:ection)?\s*#?\s*:\s*(\d+)', t)       # «Inj :   1», «Injection #: 3» — not «Injection Date», «Inj Volume»
    return {'file': re.split(r'[\\/]', df.group(1).strip())[-1] if df else None, 'sample': sample,
            'injected': (field(t, r'Injection Date/Time') or field(t, r'Injection Date(?!/)') or field(t, r'Date Acquired')
                         or field(t, r'(?<!Date )Acquired(?=\s*:)')), 'inj': inj.group(1) if inj else None,
            'operator': field(t, r'Acq\. Operator') or field(t, r'(?i:Acquired By)') or field(t, r'(?<!\. )Operator(?=\s*:)')}


def kind(head):
    """What a column's header names: the peak's number, its name, retention time, area or height; None for any other column (relative
    area, amount, type…), which is passed over."""
    h = re.sub(r'\s+', ' ', head.strip().lower())
    return next((k for k, rx in KINDS if re.fullmatch(rx, h)), None)


def columns(line):
    """The kinds of a table's header line, split where two spaces or more stand — None unless it starts with the peak's number and
    names a retention time and an area, each once (a header read wrongly is a table not read, never one read into the wrong columns)."""
    kinds = [kind(h) for h in re.split(r'\s{2,}', line.strip()) if h]
    named = [k for k in kinds if k]
    return kinds if kinds and kinds[0] == 'no' and 'rt' in named and 'area' in named and len(set(named)) == len(named) else None


def by_columns(t):
    """The peaks of a Chromeleon or LabSolutions table, read by the table's own header line (its columns come in whatever order the
    report was set up with; a later header line, another detector's table, takes over). A row is a line that starts with the peak's
    number; a name of several words runs up to the first decimal number after it; a row reads only when its retention time is a decimal
    and its area (and its height, where printed) are numbers — a row out of line is passed over, never read into the wrong columns."""
    out, kinds = [], None
    for line in t.splitlines():
        k = columns(line)
        if k:
            kinds = k
            continue
        tokens = line.split()
        if not kinds or not tokens or not tokens[0].isdigit():
            continue
        if 'name' in kinds:
            b = kinds.index('name')
            j = next((i for i in range(b, len(tokens)) if DEC.fullmatch(tokens[i])), len(tokens))
            tokens = tokens[:b] + [' '.join(tokens[b:j])] + tokens[j:]
        row = {k2: v for k2, v in zip(kinds, tokens) if k2}
        rt, area, height = row.get('rt'), row.get('area'), row.get('height')
        if not (rt and DEC.fullmatch(rt) and area and NUMBER.fullmatch(area) and (height is None or NUMBER.fullmatch(height))):
            continue
        pk = {'rt': float(rt), 'area': float(area)}
        if height is not None:
            pk['height'] = float(height)
        if row.get('name') and row['name'].lower() not in ('n.a.', 'n.a', '-', '--'):
            pk['name'] = row['name']
        out.append(pk)
    return out


def peaks(t):
    """The peak rows of a page: Empower, Chromeleon («Integration Results»), LabSolutions («Peak Table»), ChemStation (area percent,
    performance) — a layout's rows read only on its own page, so one program's numbers are never taken for another's."""
    if 'Integration Results' in t or re.search(r'Peak\s*Table|Peak#', t):
        return by_columns(t)
    out = []
    for line in t.splitlines():
        m = EMPOWER.match(line)
        if m and 'e' in (m.group(6) + m.group(7)).lower():
            out.append({'name': m.group(2), 'rt': float(m.group(3)), 'area': float(m.group(4)), 'height': float(m.group(5)),
                        'symmetry': float(m.group(6)), 'plates': float(m.group(7))})
            continue
        m = AREA_PCT.match(line)
        if m:
            out.append({'name': m.group(7) or None, 'rt': float(m.group(2)), 'area': float(m.group(5)), 'width': float(m.group(4))})
            continue
        m = PERFORMANCE.match(line)
        if m:
            out.append({'rt': float(m.group(1)), 'area': float(m.group(3)), 'height': float(m.group(4)), 'symmetry': float(m.group(5)),
                        'width': float(m.group(6)), 'plates': float(m.group(7))})
    return out


def read_pages(texts):
    """{'pages': [{page, file, sample, injected, inj, peaks}], 'blank': [pages without text], 'injections': [...]} from the pages' texts."""
    pages, blank, cur = [], [], {}
    for n, t in enumerate(texts, 1):
        if len(re.sub(r'\s', '', t or '')) < 30:
            blank.append(n)
            continue
        h = header(t)
        if h:                                               # the same data file over the next page keeps what that page does not repeat
            same = h.get('file') and h.get('file') == cur.get('file') and h.get('sample') == cur.get('sample')
            cur = {**cur, **{k: v for k, v in h.items() if v}} if same else h
        pages.append({'page': n, **cur, 'peaks': peaks(t)})
    inj = {}
    for p in pages:                                         # one injection may run over pages (area percent, then performance)
        k = (p.get('file'), p.get('sample'), p.get('injected'), p.get('inj'))
        x = inj.setdefault(k, {'file': p.get('file'), 'sample': p.get('sample'), 'injected': p.get('injected'), 'inj': p.get('inj'),
                               'operator': p.get('operator'), 'pages': [], 'peaks': []})
        x['pages'].append(p['page'])
        for pk in p['peaks']:
            same = next((q for q in x['peaks'] if abs(q['rt'] - pk['rt']) < 1e-9 and abs(q['area'] - pk['area']) < 1e-9), None)
            if same is None:
                x['peaks'].append(dict(pk))
            else:
                same.update({k2: v for k2, v in pk.items() if v is not None})
    return {'pages': pages, 'blank': blank, 'injections': list(inj.values())}         # an injection without a peak is kept (a blank, a placebo)


def read_pdf(path):
    info = subprocess.run(['pdfinfo', str(path)], capture_output=True, text=True, check=True).stdout
    n = int(re.search(r'Pages:\s+(\d+)', info).group(1))
    return read_pages([subprocess.run(['pdftotext', '-f', str(p), '-l', str(p), '-layout', str(path), '-'], capture_output=True, text=True).stdout
                       for p in range(1, n + 1)])


def main_peak(x):
    return max(x['peaks'], key=lambda p: p['area'])


def stats(values):
    v = [float(x) for x in values]
    mean = statistics.fmean(v)
    sd = statistics.stdev(v) if len(v) > 1 else 0.0
    return {'n': len(v), 'mean': mean, 'sd': sd, 'rsd': 100 * sd / mean if mean else None}


def times(n):
    return 'مرة واحدة' if n == 1 else 'مرتين' if n == 2 else f'{n} مرات' if n <= 10 else f'{n} مرة'


def values_ar(n):
    return 'قيمة واحدة' if n == 1 else 'قيمتان' if n == 2 else f'{n} قيم' if n <= 10 else f'{n} قيمة'


def places(x):
    s = repr(float(x))
    return len(s.split('.')[1].rstrip('0')) if '.' in s and 'e' not in s else 0


def pick(parsed, sel):
    """The injections a selection names: a list of pages, or a pattern of the sample's name."""
    inj = [x for x in parsed.get('injections') or [] if x['peaks']]
    if isinstance(sel, (list, tuple)):
        want = {int(p) for p in sel}
        return [x for x in inj if want & set(x['pages'])]
    rx = re.compile(str(sel or ''), re.I)
    return [x for x in inj if rx.search(x.get('sample') or '')]


def computed(parsed, how):
    """[each test injection's result, %] by the external-standard formula, or [] when the injections named are not found."""
    std, test = pick(parsed, how.get('std')), pick(parsed, how.get('test'))
    if not std or not test:
        return []
    s = statistics.fmean(main_peak(x)['area'] for x in std)
    k = float(how.get('std_weight') or 1) / float(how.get('test_weight') or 1) * float(how.get('purity') or 100) / 100 * float(how.get('factor') or 1)
    return [main_peak(x)['area'] / s * k * 100 for x in test]


def day_of(x):
    return str(x.get('injected') or '').split(' ')[0]


def when_and_who(parsed, claims):
    """A «second day» injected on the same day as the first, and two analysts' injections printed under one operator."""
    out, groups = [], [(c, pick(parsed, c.get('injections'))) for c in claims if c.get('injections') and (c.get('day') or c.get('analyst'))]
    for a in range(len(groups)):
        for b in range(a + 1, len(groups)):
            (ca, ia), (cb, ib) = groups[a], groups[b]
            if ca.get('day') and cb.get('day') and ca['day'] != cb['day']:
                same = sorted({day_of(x) for x in ia} & {day_of(x) for x in ib} - {''})
                if same:
                    out.append({'name': cb['name'], 'kind': 'same_day',
                                'ar': f"«{ca['name']}» (اليوم {ca['day']}) و«{cb['name']}» (اليوم {cb['day']}) حُقنتا في يوم واحد: {'، '.join(same)}."})
            if ca.get('analyst') and cb.get('analyst') and ca['analyst'] != cb['analyst']:
                oa, ob = {x.get('operator') for x in ia} - {None, ''}, {x.get('operator') for x in ib} - {None, ''}
                if oa and oa == ob:
                    out.append({'name': cb['name'], 'kind': 'same_operator',
                                'ar': f"طُبعت حقن «{ca['name']}» و«{cb['name']}» باسم مشغّل واحد («{'، '.join(sorted(oa))}»)؛ "
                                      'يُتحقق من أن محللَين اثنين أجرياها.'})
    return out


def check(parsed, claims):
    """[{'name', 'kind', 'ar'}]: what in the report's numbers does not follow from the raw printouts or from themselves."""
    raw = [(pk['area'], x) for x in parsed.get('injections') or [] for pk in x['peaks']]     # every peak: a report of several signals prints several
    out = []
    for c in claims:
        vals = [float(v) for v in c.get('values') or []]
        if c.get('of', 'area') == 'area' and raw:
            for v in vals:
                d = max(places(v), 0)
                if not any(round(a, d) == round(v, d) for a, _ in raw):
                    a, x = min(raw, key=lambda r: abs(r[0] - v))
                    out.append({'name': c['name'], 'kind': 'not_raw', 'value': v,
                                'ar': f"«{c['name']}»: القيمة {v} ليست في أي حقنة خام؛ أقرب قيمة {round(a, max(d, 2))} "
                                      f"(ص{','.join(map(str, x['pages']))}، {x.get('sample') or 'بلا اسم عينة'})."})
            for v in sorted({v for v in vals if vals.count(v) > 1}):          # written more often than any injection gave it
                d = places(v)
                n = sum(1 for a, _ in raw if round(a, d) == round(v, d))
                if 0 < n < vals.count(v):
                    out.append({'name': c['name'], 'kind': 'copied', 'value': v,
                                'ar': f"«{c['name']}»: القيمة {v} مكتوبة {times(vals.count(v))}، ولم تعطها الحقن الخام إلا {times(n)}؛ "
                                      'نُسخت قيمة حقنة مكان أخرى.'})
        if c.get('compute'):                              # the results computed again from the injections, and compared one by one
            got = computed(parsed, c['compute'])
            if not got:
                out.append({'name': c['name'], 'kind': 'compute', 'ar': f"«{c['name']}»: لم تُوجد الحقن المسمّاة لحساب النتائج؛ يُراجع الاختيار."})
            for n, (v, g) in enumerate(zip(vals, got), 1):
                if abs(v - g) > max(0.5, 0.51 * 10 ** -places(v)):
                    out.append({'name': c['name'], 'kind': 'computed', 'value': v,
                                'ar': f"«{c['name']}»: النتيجة {n} مكتوبة {v}%، ومحسوبة من الحقن والأوزان {g:.2f}%."})
            if got and len(got) != len(vals):
                out.append({'name': c['name'], 'kind': 'compute', 'ar': f"«{c['name']}»: {values_ar(len(vals))} مكتوبة و{len(got)} حقنة للعينة."})
        if len(vals) > 1:
            s = stats(vals)
            if c.get('mean') is not None:
                slack = 0.51 * 10 ** -places(c['mean']) + 0.5 * 10 ** -min(places(v) for v in vals)      # both roundings
                if abs(s['mean'] - float(c['mean'])) > slack:
                    out.append({'name': c['name'], 'kind': 'mean', 'ar': f"«{c['name']}»: المتوسط المكتوب {c['mean']}، ومتوسط القيم نفسها "
                                                                         f"{round(s['mean'], max(2, min(places(c['mean']), 4)))}."})
            if c.get('rsd') is not None and abs(s['rsd'] - float(c['rsd'])) > max(0.05, 10 ** -places(c['rsd']) * 0.51):
                out.append({'name': c['name'], 'kind': 'rsd', 'ar': f"«{c['name']}»: الانحراف المعياري النسبي المكتوب {c['rsd']}%، "
                                                                     f"ومن القيم نفسها {s['rsd']:.2f}%."})
    out += when_and_who(parsed, claims)
    seen = {}
    for c in claims:                                       # one set of results written for two experiments
        vals = tuple(round(float(v), 6) for v in c.get('values') or [])
        if len(vals) >= 3:
            if vals in seen:
                out.append({'name': c['name'], 'kind': 'reused', 'ar': f"«{c['name']}» و«{seen[vals]}»: القيم نفسها مكتوبة لتجربتين ({values_ar(len(vals))})."})
            else:
                seen[vals] = c['name']
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    r = sub.add_parser('read')
    r.add_argument('pdf')
    r.add_argument('out')
    c = sub.add_parser('check')
    c.add_argument('parsed')
    c.add_argument('claims')
    a = ap.parse_args(argv)
    if a.cmd == 'read':
        p = read_pdf(a.pdf)
        Path(a.out).write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding='utf-8')
        none = [x['pages'][0] for x in p['injections'] if not x['peaks']]
        print(f"صفحات بنص: {len(p['pages'])}؛ حقن: {len(p['injections'])}" + (f" (بلا قمة: ص{', '.join(map(str, none))})" if none else '') +
              f"؛ صفحات بلا نص (تُقرأ صورًا): {p['blank'] or 'لا شيء'}.")
        return 0
    found = check(json.loads(Path(a.parsed).read_text(encoding='utf-8')), json.loads(Path(a.claims).read_text(encoding='utf-8')))
    for f in found:
        print('-', f['ar'])
    print(f'ملاحظات الأرقام: {len(found)}.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
