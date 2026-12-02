"""Two papers of one product that should agree, compared (a specification of ±3 % beside the approved one of ±5 %, a limit kept in one
and loosened in the other, one method on another column and flow than its twin). Specifications are compared test by test — a test in one and not in the other, a limit that differs —; methods analyte by
analyte, parameter by parameter (column, flow, wavelength, injection, temperature, mobile phase, technique). Names are matched whatever
their spelling (Mass uniformity / Uniformity of mass; picosulphate / picosulfate; «(KF)» or «(HPLC)» after a name). The differences
are said with the papers' names; which one is right is his and the reviewer's word.

    python3 sheet/compare.py READINGS.json"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import readings as RD  # noqa: E402

PARAMS = {'technique': 'الطريقة', 'column': 'العمود', 'flow': 'معدل التدفق', 'wavelength': 'الطول الموجي', 'injection': 'حجم الحقن',
          'temperature': 'الحرارة', 'mobile_phase': 'الطور المتحرك'}
SKIP = {'of', 'the', 'and', 'by', 'for', 'in', 'a'}


def key(name):
    """A test's or an analyte's name as matched: words without what is in brackets, spelling and order."""
    t = re.sub(r'\([^)]*\)', ' ', str(name or '').lower()).replace('sulph', 'sulf').replace('—', ' ').replace('-', ' ')
    return ' '.join(sorted(w for w in re.findall(r'[a-z0-9ء-ي]+', t) if w not in SKIP))


def norm(v):
    """A limit or a parameter as compared: case, spaces and the ways of writing a unit or a dash aside."""
    t = str(v or '').lower().replace('–', '-').replace('−', '-').replace('not more than', 'nmt').replace('not less than', 'nlt')
    t = re.sub(r'\bgm\b', 'g', t).replace('μ', 'µ')
    t = re.sub(r'\([^)]*\)', '', t)                                       # what is in brackets restates the limit (13.949–16.211 g; L1)
    t = re.sub(r'(\d+\.\d*?)0+\b', r'\1', t).replace('.%', '%')          # 2.0 % is 2 %
    t = re.sub(r'(\d)\.(?=\D|$)', r'\1', t)
    return re.sub(r'\s+', '', t)


def title(f, d):
    return f"«{d.get('title') or d.get('type')}» ({f.get('name')}، ص{d.get('pages') or d.get('part') or '؟'})"


def specs(rd):
    out = []
    for f, d in RD.docs(rd, 'product_spec'):
        tests = {key(t['test']): t for t in (d.get('facts') or {}).get('tests') or [] if isinstance(t, dict) and t.get('test')}
        if tests:
            out.append((f, d, tests))
    return out


def compare_specs(rd):
    """[{'what': 'spec', 'ar'}] for every pair of specifications read with their tests."""
    S, out = specs(rd), []
    for a in range(len(S)):
        for b in range(a + 1, len(S)):
            (fa, da, ta), (fb, db, tb) = S[a], S[b]
            for k in sorted(set(ta) | set(tb)):
                if k in ta and k in tb:
                    if norm(ta[k].get('limit')) != norm(tb[k].get('limit')):
                        out.append({'what': 'spec', 'test': ta[k]['test'],
                                    'ar': f"«{ta[k]['test']}»: «{ta[k].get('limit')}» في {title(fa, da)}، و«{tb[k].get('limit')}» في {title(fb, db)}."})
                else:
                    t, (f1, d1), (f2, d2) = (ta[k], (fa, da), (fb, db)) if k in ta else (tb[k], (fb, db), (fa, da))
                    out.append({'what': 'spec', 'test': t['test'], 'ar': f"«{t['test']}» في {title(f1, d1)} وليس في {title(f2, d2)}."})
    return out


def compare_methods(rd):
    """[{'what': 'method', 'ar'}]: the same analyte's parameters in two methods read with them."""
    M = [(f, d, {key(a): (a, p) for a, p in ((d.get('facts') or {}).get('params') or {}).items()})
         for f, d in RD.docs(rd, 'method') if (d.get('facts') or {}).get('params')]
    out = []
    for x in range(len(M)):
        for y in range(x + 1, len(M)):
            (fa, da, pa), (fb, db, pb) = M[x], M[y]
            for k in sorted(set(pa) & set(pb)):
                (name, A), (_, B) = pa[k], pb[k]
                diff = [f"{PARAMS.get(p, p)}: «{A.get(p)}» مقابل «{B.get(p)}»" for p in PARAMS
                        if A.get(p) not in (None, '') and B.get(p) not in (None, '') and norm(A[p]) != norm(B[p])]
                if diff:
                    out.append({'what': 'method', 'analyte': name, 'ar': f"طريقة «{name}» في {title(fa, da)} وفي {title(fb, db)}: " + '؛ '.join(diff) + '.'})
    return out


def compare(rd):
    return compare_specs(rd) + compare_methods(rd)


def main(argv=None):
    a = argv if argv is not None else sys.argv[1:]
    if len(a) != 1:
        print(__doc__)
        return 2
    found = compare(json.loads(Path(a[0]).read_text(encoding='utf-8')))
    for x in found:
        print('-', x['ar'])
    print(f'الفروق بين الأوراق: {len(found)}.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
