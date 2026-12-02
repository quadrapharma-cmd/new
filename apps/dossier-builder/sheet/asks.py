"""One request per party for what the list still needs from it (eBOX's rule of 16/11: «one request per party»; his words of 2/12: «زود
النتايج اللي تقفل بيها نقاط و تعمل منها مستندات»). After the run, the items found missing or not enough (not ready, partial) that a
party issues — the authority, each maker of a drug substance, the product's manufacturer — become one letter to that party listing each
document with what the reading found in the copy at hand: in Arabic to a party in Egypt, in English to a maker abroad; through the
engine's own generator, on the company's paper and with its PDF. A fee is paid, not requested; an item his company itself gives is
listed apart for him.

    python3 sheet/asks.py PRODUCT_DIR          # after run.py: PRODUCT_DIR/out/requests/*.docx (+ pdf/) and requests.json"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import docs as DC  # noqa: E402
import facts as F  # noqa: E402
import marks as MK  # noqa: E402
import requirements as RQ  # noqa: E402
from dossier_engine.generate import letters  # noqa: E402

ASK = ('not_ready', 'partial')
NOT_ASKED = {'M1-03'}                                      # the authority's fees are paid with the file
MAKER_ITEMS = {'M1-12', 'M1-18', 'M1-24', 'M1-37', 'R-01', 'A-01', 'P-04', 'P-05', 'P-06', 'P-07', 'R-02'}   # the product's manufacturer's
AUTHORITY = {'ar': 'هيئة الدواء المصرية', 'en': 'the Egyptian Drug Authority'}


def slug(s):
    return re.sub(r'[^A-Za-z0-9]+', '-', str(s or '')).strip('-').lower()[:60] or 'party'


def parties(lst, maker=None):
    """{party key: {'name', 'lang', 'items': [item]}} for the items to ask for, and [items his company gives] apart."""
    out, own = {}, []
    for i in lst.get('items') or []:
        st = (lst.get('status') or {}).get(i['key']) or {}
        if i.get('word') != 'provide' or st.get('state') not in ASK or i.get('req') in NOT_ASKED:
            continue
        fr = i.get('from') or {}
        if fr.get('kind') == 'company':
            own.append(i)
            continue
        if fr.get('kind') == 'api':
            name = str(fr.get('name') or '').split(' — ')[0]
            if name == RQ.UNKNOWN_MAKER:                   # a substance whose maker is not written: he says from whom
                own.append(i)
                continue
            key, lang = 'api:' + slug(name), 'en'
        elif fr.get('kind') == 'authority':
            name, key, lang = fr.get('name') or AUTHORITY['ar'], 'authority', 'ar'
        elif i.get('req') in MAKER_ITEMS and maker:
            name, key, lang = maker, 'maker:' + slug(maker), 'ar'
        else:
            own.append(i)                                  # no party named for it: he says from whom
            continue
        out.setdefault(key, {'name': name, 'lang': lang, 'items': []})['items'].append(i)
    return out, own


def write(folder, company=None, files=None):
    """{'letters': [{party, lang, file, pdf, items}], 'own': [items his company gives]} for the product's run in PRODUCT_DIR."""
    folder = Path(folder)
    out = folder / 'out'
    lst = json.loads((out / 'list.json').read_text(encoding='utf-8'))
    rd = json.loads((folder / 'readings.json').read_text(encoding='utf-8'))
    S = F.state(rd, json.loads((folder / 'answers.json').read_text(encoding='utf-8')) if (folder / 'answers.json').exists() else {})
    maker = (S['manufacturer'] or {}).get('name')
    name = (S['product'].get('name') or {}).get('value') or (lst.get('case') or {}).get('name')
    firm, who, title, _ = DC.signer(company)
    consent = bool(((company or {}).get('consent') or {}).get('given'))
    files = files or {}
    dest = out / 'requests'
    dest.mkdir(parents=True, exist_ok=True)
    for old in dest.glob('*.docx'):                          # the requests are made whole each run
        old.unlink()
    groups, own = parties(lst, maker)
    made = []
    for key, g in groups.items():
        ar = g['lang'] == 'ar'
        documents = []
        for i in g['items']:
            st = lst['status'].get(i['key']) or {}
            found = st.get('why') if ar else (st.get('why_en') or 'The copy at hand is not sufficient as it stands: please send a current, complete one.')
            documents.append({'document': f"{i['ctd']} — " + ((i.get('title_ar') if ar else i.get('title_en')) or i.get('title_ar')),
                              'problems': [found] if st.get('state') == 'partial' and found else []})
        data = {'issuer': g['name'], 'trade_name': name or DC.BLANK, 'company': firm, 'signatory': who, 'signatory_title': title,
                'lang': g['lang'], 'authority': AUTHORITY['ar' if ar else 'en']}
        path = dest / f"request-{slug(key)}.docx"
        letters._reobtain_several(data, documents, path)
        MK.apply(path, files.get('letterhead'), files.get('stamp'), files.get('signature'), consent)
        pdf = DC.pdfs_of([str(path)], dest / 'pdf')
        made.append({'party': g['name'], 'lang': g['lang'], 'file': str(path), 'pdf': (pdf.get('pdfs') or [None])[0],
                     'items': [f"{i['ctd']} {i['title_ar']}" for i in g['items']]})
    result = {'letters': made, 'own': [f"{i['ctd']} {i['title_ar']}" for i in own]}
    (out / 'requests.json').write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding='utf-8')
    return result


def main(argv=None):
    a = argv if argv is not None else sys.argv[1:]
    if len(a) != 1:
        print(__doc__)
        return 2
    folder = Path(a[0])
    company = json.loads((folder / 'company.json').read_text(encoding='utf-8')) if (folder / 'company.json').exists() else None
    r = write(folder, company)
    for x in r['letters']:
        print(f"{x['party']} ({x['lang']}): {len(x['items'])} — {Path(x['file']).name}")
    print(f"خطابات: {len(r['letters'])}؛ بنود تعطيها شركتك أو لم تُحدَّد جهتها: {len(r['own'])}.")
    return 0


if __name__ == '__main__':
    sys.exit(main())
