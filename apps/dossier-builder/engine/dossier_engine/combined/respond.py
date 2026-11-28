"""After submission: the authority's questions answered in the next sequence of the same application (0001, 0002 …).

The work session reads the authority's letter and decides, question by question, what answers it: a document that takes the
place of one the authority already has (its leaf in an earlier sequence: operation «replace», modified-file to that leaf), a
document new to the dossier («new» at its heading), and the response itself — Egypt's Module 1 «Responses to Questions»
(m1-responses, written here as heading «1.R»: the provisional profile gives it no number). The new sequence is written with
eBOX's own 3.2.2 writer (writers/ectd32.py: the lifecycle, the related sequence, submission unit «response»), with its own
cover letter and tracking table, then checked with the earlier sequences given: the check for any country
(validators/global_ectd.py), whose second layer is eBOX's own validator of Egypt's criteria with their lifecycle rules (the
desk's combined/validate.py knows a first sequence only). The earlier sequences sit beside it (lifecycle/), linked, never
copied twice; the eCTD stage never touches them.

  python -m dossier_engine.combined.respond <work> start <the authority's letter (PDF)> ['<what it answers, one line>']
  python -m dossier_engine.combined.respond <work> letter-text                 the letter as read (a scan: read the PDF itself)
  python -m dossier_engine.combined.respond <work> leaves                      the documents the authority has: leaf id, sequence, heading, title
  python -m dossier_engine.combined.respond <work> replace <leaf id> <pdf> ['<title>']
  python -m dossier_engine.combined.respond <work> add <heading> <pdf> '<title>' ['<substance>']
  python -m dossier_engine.combined.respond <work> answer @<answers.json>      the response document (its JSON: `answer` prints the form)
  python -m dossier_engine.combined.respond <work> write                       the new sequence, checked, and its zip
"""
import datetime
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from .common import Work, say
from .build import Refused, apply_seal, seal_of

LIFE = 'lifecycle'
STATE = 'respond.json'
ANSWER_FORM = ('{"sections": {"addressee": "…", "subject": "…", "reference": "the authority\'s letter: its number and date", '
               '"answers": {"rows": [["1", "the question, in short", "the response", "the documents that answer it"], …]}, '
               '"signature": {"signatory": "…", "signatory_title": "…", "applicant": "…", "date": "…"}}, '
               '"gaps": [{"what": "…", "why": "…", "ar": "…"}], "notes": "…"}')


def _T(en, ar):
    return {'en': en, 'ar': ar}


ENTRY = {'id': 'M1-R', 'lang': 'en', 'kind': 'letter', 'draft': 'full', 'letterhead': True, 'sections': [
    {'id': 'addressee', 'title': _T('Addressed to', 'موجَّه إلى'), 'kind': 'para'},
    {'id': 'subject', 'title': _T('Subject', 'الموضوع'), 'kind': 'para'},
    {'id': 'reference', 'title': _T("The authority's letter", 'خطاب الجهة'), 'kind': 'para'},
    {'id': 'answers', 'title': _T('Questions and responses', 'الأسئلة والردود'), 'kind': 'table',
     'columns': ['No.', 'Question', 'Response', 'Documents']},
    {'id': 'signature', 'title': _T('Signature', 'التوقيع'), 'kind': 'fields', 'fields': [
        {'key': 'signatory', 'label': _T('Name', 'الاسم')}, {'key': 'signatory_title', 'label': _T('Position', 'الوظيفة')},
        {'key': 'applicant', 'label': _T('Company', 'الشركة')}, {'key': 'date', 'label': _T('Date', 'التاريخ')}]}]}


def _first(w):
    e = w.load('ectd.json') or {}
    if not e.get('sequence') or not Path(e['sequence']).is_dir():
        raise Refused('no first sequence here: the eCTD stage makes it (`worker.py stage <work> ectd`).')
    return Path(e['sequence']), e


def _life(w):
    from .report import link_tree
    first, _ = _first(w)
    life = w.root / LIFE
    life.mkdir(exist_ok=True)
    if not (life / first.name).exists():                      # the first sequence beside the next ones, linked, never copied twice
        link_tree(first, life / first.name)
    return life


def _sequences(life):
    return sorted(p.name for p in life.iterdir() if p.is_dir() and re.fullmatch(r'\d{4}', p.name))


def _rec(w):
    rec = w.load(STATE)
    if not rec or rec.get('written'):
        raise Refused('no response under way: `start <the authority\'s letter>` first.')
    return rec


def cmd_start(w, letter, description=''):
    src = Path(letter)
    if not src.is_file() or src.read_bytes()[:5] != b'%PDF-':
        raise Refused(f"{src.name}: the authority's letter is a PDF.")
    life = _life(w)
    seqs = _sequences(life)
    nxt = f'{int(seqs[-1]) + 1:04d}'
    work = life / '_work' / nxt
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    shutil.copyfile(src, work / 'letter.pdf')
    p = subprocess.run(['pdftotext', '-layout', str(work / 'letter.pdf'), '-'], capture_output=True, text=True)
    (work / 'letter.txt').write_text(p.stdout or '', encoding='utf-8')
    rec = {'seq': nxt, 'previous': seqs, 'letter': str(work / 'letter.pdf'), 'description': description or "Response to the authority's letter",
           'changes': [], 'answer': None, 'started': datetime.datetime.now().isoformat(timespec='seconds')}
    w.save(STATE, rec)
    return f"sequence {nxt} begun, after {', '.join(seqs)}: read the letter (`letter-text`), then `leaves`"


def cmd_letter_text(w):
    rec = _rec(w)
    t = Path(rec['letter']).with_name('letter.txt').read_text(encoding='utf-8')
    return t if t.strip() else f"the letter has no text layer (a scan): read the PDF itself, {rec['letter']}"


def _leaves(w, rec):
    """Every leaf the authority has, the latest of each: a leaf an earlier response replaced is shown no more."""
    from ..importer import Maps, read_sequence
    life = w.root / LIFE
    maps, out, gone = Maps(), [], set()
    for s in rec['previous']:
        for lf in read_sequence(life / s, maps)['leaves']:
            if lf.get('modified'):
                gone.add(lf['modified'].split('#')[-1])
            out.append({**lf, 'seq': s})
    return [x for x in out if x['leaf_id'] not in gone and x['op'] != 'delete']


def cmd_leaves(w):
    rec = _rec(w)
    rows = [f"{x['leaf_id']:16} {x['seq']}  {(x['node'] or '?'):12} {x['title'][:70]}" + (f"  [{x['substance']}]" if x.get('substance') else '')
            for x in _leaves(w, rec)]
    return '\n'.join(rows)


def _keep(rec, w, pdf, name):
    src = Path(pdf)
    if not src.is_file() or src.read_bytes()[:5] != b'%PDF-':
        raise Refused(f'{src.name}: a document of the sequence is a PDF.')
    dst = w.root / LIFE / '_work' / rec['seq'] / f'{len(rec["changes"]) + 1:02d}-{re.sub(r"[^A-Za-z0-9._-]+", "-", name)[:60]}'
    dst = dst.with_suffix('.pdf')
    shutil.copyfile(src, dst)
    return str(dst)


def cmd_replace(w, leaf_id, pdf, title=None):
    rec = _rec(w)
    lf = next((x for x in _leaves(w, rec) if x['leaf_id'] == leaf_id), None)
    if not lf:
        raise Refused(f'no leaf «{leaf_id}» the authority has now: `leaves` names them.')
    if not lf.get('node'):
        raise Refused(f'«{leaf_id}» has no heading the writer knows; `add` the new document at its heading instead.')
    rec['changes'].append({'op': 'replace', 'node': lf['node'], 'file': _keep(rec, w, pdf, Path(pdf).stem), 'title': title or lf['title'],
                           'modified': f"{lf['seq']}#{leaf_id}", 'substance': lf.get('substance'), 'manufacturer': lf.get('manufacturer'),
                           'pi_type': lf.get('pi_type'), 'lang': lf.get('lang'), 'name': Path(lf['href']).stem})
    w.save(STATE, rec)
    return f"{lf['node']}: «{title or lf['title']}» replaces leaf {leaf_id} of {lf['seq']}"


def cmd_add(w, node, pdf, title, substance=None):
    rec = _rec(w)
    if not re.fullmatch(r'[1-5](\.[0-9A-Za-z]+)*', node or ''):
        raise Refused(f'«{node}» is not a CTD heading (3.2.P.5.1, 1.2.4.9 …).')
    if node.startswith(('3.2.S', '2.3.S')) and not substance:
        raise Refused('a drug substance\'s document needs its substance, as `leaves` names it.')
    manuf = None
    if substance:
        same = [x for x in _leaves(w, rec) if x.get('substance') == substance]
        if not same:
            raise Refused(f'no substance «{substance}» in the earlier sequences: `leaves` names them.')
        manuf = same[0].get('manufacturer')
    rec['changes'].append({'op': 'new', 'node': node, 'file': _keep(rec, w, pdf, title), 'title': title, 'substance': substance,
                           'manufacturer': manuf})
    w.save(STATE, rec)
    return f'{node}: «{title}» new in sequence {rec["seq"]}'


def cmd_answer(w, answers):
    from ..generate import draft
    from ..generate.docx_kit import to_pdf
    rec = _rec(w)
    if not isinstance(answers, dict) or not isinstance(answers.get('sections'), dict) or not (answers['sections'].get('answers') or {}).get('rows'):
        raise Refused('the response is one JSON object: ' + ANSWER_FORM)
    unknown = [k for k in answers['sections'] if k not in {s['id'] for s in ENTRY['sections']}]
    if unknown:
        raise Refused(f'sections not in the response: {", ".join(unknown)}; its form: ' + ANSWER_FORM)
    _, e = _first(w)
    env = e.get('envelope') or {}
    ctx = {'requirement': {'id': 'M1-R', 'title': _T('Responses to questions', 'الرد على الأسئلة'), 'ctd': 'Module 1 · Responses'},
           'date': datetime.date.today().isoformat(), 'product': {'trade_name': env.get('invented_name'), 'dosage_form': ''}}
    out = w.root / LIFE / '_work' / rec['seq'] / 'responses.docx'
    filled = {**answers, 'gaps': [g for g in answers.get('gaps') or [] if g]}
    draft.render(ENTRY, filled, ctx, out)
    seal = seal_of(w)
    signed = bool(seal and not filled['gaps'] and draft.GAP not in json.dumps(filled['sections'], ensure_ascii=False))
    if signed:
        apply_seal(out, seal, company=env.get('applicant') or '')
    pdf = to_pdf(out)
    rec['answer'] = {'pdf': str(pdf), 'docx': str(out), 'signed': signed, 'gaps': filled['gaps']}
    w.save(STATE, rec)
    return f"the response: {pdf.name}" + (' — signed and stamped' if signed else ' — to be signed by the company')


def _cover_and_tracking(w, rec, env, life):
    """The new sequence's own cover letter and tracking table (EG Module 1 1.0), as the eCTD stage writes the first one's."""
    from reportlab.platypus import Paragraph, Spacer
    from xml.sax.saxutils import escape
    from .ectd import make_pdf, styles
    S = styles()
    work = life / '_work' / rec['seq']
    seqs = rec['previous'] + [rec['seq']]
    rows = ''.join(f'<br/>{s}: ' + ('initial' if s == seqs[0] else 'response') for s in seqs)
    make_pdf(work / 'tracking.pdf', [Paragraph('Tracking table', S['h']),
                                     Paragraph(f"Application {escape(env.get('identifier', ''))} — the sequences of its lifecycle:{rows}", S['n'])],
             'Tracking table', env.get('applicant', ''), 'eCTD publishing')
    docs = [f"{c['node']} {escape(c['title'])} ({'replaces the document of ' + c['modified'].split('#')[0] if c['op'] == 'replace' else 'new'})"
            for c in rec['changes']]
    story = [Paragraph(f"Cover letter for sequence {rec['seq']}", S['h']),
             Paragraph(f"{escape(env.get('invented_name', ''))} — {escape(rec['description'])}. This sequence answers the authority's "
                       f"letter and is related to sequence {rec['previous'][-1]} of the same application.", S['n']),
             Paragraph('It holds the responses to the questions (Module 1, Responses to Questions)' +
                       (' and these documents: ' + '; '.join(docs) if docs else '') + '.', S['n']),
             Spacer(1, 12), Paragraph(escape(env.get('applicant', '')), S['n'])]
    make_pdf(work / 'cover.pdf', story, f"Cover letter for sequence {rec['seq']}", env.get('applicant', ''), 'eCTD publishing')
    return work / 'cover.pdf', work / 'tracking.pdf'


def cmd_write(w):
    from ..writers import ectd32
    rec = _rec(w)
    if not rec.get('answer'):
        raise Refused('the response document first: `answer @<answers.json>`.')
    first, e = _first(w)
    env = e.get('envelope') or {}
    life = w.root / LIFE
    dec = w.decisions()
    E = dec.get('ectd') or {}
    prod = E.get('product') or {}
    cover, tracking = _cover_and_tracking(w, rec, env, life)
    docs = [ectd32.Doc(node='1.0', file=str(cover), title=f"Cover letter for sequence {rec['seq']}", name='cover'),
            ectd32.Doc(node='1.0', file=str(tracking), title='Tracking table', name='tracking'),
            ectd32.Doc(node='1.R', file=rec['answer']['pdf'], title='Responses to questions', name='responses')]
    for c in rec['changes']:
        docs.append(ectd32.Doc(node=c['node'], file=c['file'], title=c['title'], substance=c.get('substance'),
                               manufacturer=c.get('manufacturer'), pi_type=c.get('pi_type'), lang=c.get('lang'),
                               operation=c['op'], modified_file=c.get('modified'), name=c.get('name')))
    tracking_no = env.get('tracking')
    envelope = ectd32.Envelope(identifier=env['identifier'], submission_type=env.get('submission_type', 'maa'),
                               tracking=[tracking_no] if isinstance(tracking_no, str) and tracking_no else (tracking_no or ['']),   # EDA gives it: empty until then
                               unit='response', applicant=env['applicant'], invented_name=env['invented_name'],
                               registration=env['registration'], marketing=env['marketing'], inn=env.get('inn') or [],
                               sequence=rec['seq'], related_sequence=[rec['previous'][-1]], description=rec['description'][:250],
                               mode=env.get('mode'))
    product = ectd32.Product(name=prod.get('product-name') or env['invented_name'], dosageform=prod.get('dosageform', ''),
                             manufacturer=prod.get('manufacturer') or E.get('manufacturer', ''), indication=E.get('indication'))
    try:
        rep = ectd32.write(life, envelope, product, docs)
    except ectd32.WriterError as ex:
        raise Refused(f'the writer refused: {ex}')
    seq_dir = life / rec['seq']
    from ..validators import global_ectd
    g = global_ectd.validate(seq_dir, previous=[life / s for s in rec['previous']])
    own = next((v for k, v in (g.get('layers') or {}).items() if k.startswith('2 ')), None) or {}
    zipf = life / f"{rec['seq']}.zip"
    if zipf.exists():
        zipf.unlink()
    subprocess.run(['zip', '-r', '-q', '-X', str(zipf), rec['seq']], cwd=life, check=True)
    rec.update(written=datetime.datetime.now().isoformat(timespec='seconds'), sequence=str(seq_dir), zip=str(zipf),
               validation={'pf_pass': (own.get('counts') or {}).get('pass', 0), 'pf_fail': (own.get('counts') or {}).get('fail', 0),
                           'failed': [r['rule'] for r in own.get('results') or [] if r.get('status') == 'fail']},
               global_check={k: {'ok': v.get('ok'), 'fail': (v.get('counts') or {}).get('fail', 0)} for k, v in (g.get('layers') or {}).items()})
    w.save(STATE, rec)
    w.save(f'respond-{rec["seq"]}.json', rec)
    say(f"التسلسل {rec['seq']} (رد على الجهة): {len(docs)} مستندًا · قواعد النجاح/الرسوب: {rec['validation']['pf_pass']} ناجحة و"
        f"{rec['validation']['pf_fail']} راسبة · الفحص العالمي: " +
        ' · '.join(f"{k}: {'مطابق' if v['ok'] else 'غير مطابق'}" for k, v in rec['global_check'].items()))
    return json.dumps({k: rec[k] for k in ('seq', 'zip', 'validation', 'global_check')}, ensure_ascii=False)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    w, cmd, args = Work(Path(argv[0])), argv[1], argv[2:]
    try:
        if cmd == 'start' and 1 <= len(args) <= 2:
            out = cmd_start(w, *args)
        elif cmd == 'letter-text':
            out = cmd_letter_text(w)
        elif cmd == 'leaves':
            out = cmd_leaves(w)
        elif cmd == 'replace' and 2 <= len(args) <= 3:
            out = cmd_replace(w, *args)
        elif cmd == 'add' and 3 <= len(args) <= 4:
            out = cmd_add(w, *args)
        elif cmd == 'answer' and len(args) == 1:
            raw = args[0]
            try:
                answers = json.loads(Path(raw[1:]).read_text(encoding='utf-8') if raw.startswith('@') else raw)
            except (OSError, json.JSONDecodeError) as ex:
                raise Refused(f'the response is not a JSON object that could be read ({ex}).')
            out = cmd_answer(w, answers)
        elif cmd == 'write':
            out = cmd_write(w)
        else:
            print(__doc__)
            return 1
    except Refused as ex:
        print('REFUSED: ' + str(ex))
        return 2
    print(out)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
