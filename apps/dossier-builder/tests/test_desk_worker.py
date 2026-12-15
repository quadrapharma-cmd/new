"""The desk's worker helper (desk/worker.py) on the made-up dossier, as a desk session uses it (desk/WORKER.md): the stages run
one by one and recorded, Claude's decisions taken through the decide tool, the numbers and what is needed for the page, the
patch the session sends; a failed stage said plainly; Claude's decisions kept and restored into a new work folder; the page's
workspace — each stage's time and the time left, the questions with their choices and his answers, every item still missing
under its party with one count and each party's letter, the program's faults apart from his needs — and a document he supplies
for an item, in its place in the outputs and counted there."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
APP = HERE.parent
sys.path.insert(0, str(APP / 'engine'))
sys.path.insert(0, str(HERE))

from dossier_engine.combined import decide  # noqa: E402
from dossier_engine.combined.common import Work  # noqa: E402

import combined_fixture  # noqa: E402
from test_decide import NEED, SCRIPT  # noqa: E402
from test_decide_tool import cli, refusal  # noqa: E402

pytestmark = pytest.mark.skipif(bool(NEED), reason=f'tools missing: {NEED}')
WORKER = APP / 'desk' / 'worker.py'
FIELDS = {'status', 'headline', 'stages', 'notes', 'log', 'summary', 'needs', 'results', 'session', 'kept', 'updated',
          'progress', 'questions', 'todo', 'errors', 'contents', 'events', 'now', 'requests', 'package', 'program', 'product', 'company',
          'substances', 'model', 'assessment'}


def wk(*args):
    p = subprocess.run([sys.executable, str(WORKER), *map(str, args)], capture_output=True, text=True, timeout=900)
    return p.returncode, p.stdout + p.stderr


def patch(w):
    return json.loads((Path(w) / 'desk' / 'record.json').read_text(encoding='utf-8'))      # patch.json once merged


def decisions_by_session(w):
    """Claude's five tasks through the decide tool, as tests/test_decide_tool.py sends them."""
    for task in decide.TASKS:
        assert cli(w, 'brief', task)[0] == 0
        for turn in SCRIPT[task]:
            for name, inp in turn:
                if name == 'finish':
                    code, out = cli(w, 'finish', task, inp['summary'])
                    if code and refusal(out).startswith('Not finished:'):
                        code, out = cli(w, 'finish', task, inp['summary'])
                    assert code == 0, out
                else:
                    cli(w, 'call', task, name, json.dumps(inp, ensure_ascii=False))


@pytest.fixture(scope='module')
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp('desk-worker')
    combined_fixture.build(root / 'received')
    w = Work(root / 'work')
    seen = {}
    code, out = wk('start', w.root, 'session_test')
    assert code == 0, out
    seen['start'] = patch(w.root)
    for s in ('read', 'repeats', 'ocr', 'split', 'assemble', 'checks'):
        code, out = wk('stage', w.root, s, *([root / 'received'] if s == 'read' else []))
        assert code == 0, out
        seen[s] = patch(w.root)
    decisions_by_session(w)
    assert wk('mark', w.root, 'decide', 'done', 'اتُّخذت القرارات الخمس.')[0] == 0
    seen['decide'] = patch(w.root)
    for s in ('fix', 'build', 'ectd', 'report'):
        code, out = wk('stage', w.root, s)
        assert code == 0, out
    code, out = wk('summary', w.root)
    assert code == 0, out
    handed = json.loads(out[out.index('{'):])
    seen['summary'] = patch(w.root)
    return root, w, seen, handed


def test_the_stages_one_by_one(run):
    root, w, seen, _ = run
    first = seen['start']
    assert set(first) <= FIELDS and first['status'] == 'running' and first['session'] == 'session_test'
    assert first['stages']['read'] == 'running' and all(first['stages'][s] == 'waiting' for s in ('repeats', 'report'))
    assert seen['read']['stages']['read'] == 'done' and seen['read']['stages']['repeats'] == 'running' and seen['read']['notes']['read']
    assert seen['checks']['stages']['decide'] == 'running'                       # the session's own stage comes next
    assert seen['decide']['stages']['fix'] == 'running' and seen['decide']['notes']['decide'] == 'اتُّخذت القرارات الخمس.'
    last = seen['summary']
    assert all(v == 'done' for v in last['stages'].values()) and len(last['log']) <= 40
    for p in seen.values():                                                      # no machine's paths in what the page shows
        assert str(w.root) not in json.dumps(p, ensure_ascii=False) and str(root) not in json.dumps(p, ensure_ascii=False)
    assert (w.root / 'desk' / 'ocr.log').read_text(encoding='utf-8').strip()      # the whole output kept for the session


def test_the_numbers_and_what_is_needed(run):
    _, _, seen, handed = run
    last = seen['summary']
    assert last['summary'] == {'pages': 47, 'documents': 21, 'left_out': 6, 'findings': 5, 'leaves': 23, 'failed_rules': 1,
                               'ectd40_failed_rules': 0, 'ectd40_left_out': 0, 'outputs_failed': [], 'ctd_required_missing': 56, 'ctd_unplaced': 0,
                               # 3.3 «Literature references» is a required EG-CV item (NP.CAPP.065 v5) the fixture provides none of → MISSING-R-04 (major)
                               'review_critical': 26, 'review_major': 68, 'parties_asked': 3, 'review_verdict': 'not_ready',
                               'review_why': 'لن يجتاز الملف الفحص الأولي: ملاحظة حرجة في Module 1 توقف الملف قبل أن تراه الإدارات الفنية.',
                               'built': 0, 'built_to_sign': 0, 'built_signed': 0, 'left_to_company': 7, 'global_failed_rules': 1}
    # the value to confirm is a question now, and 1.1.1 and the study reports are items of the list by party (todo)
    assert last['needs'] == ['رقم التتبع الذي تعطيه الهيئة: يُكتب في التسلسل حين يصل.',
                             'شهادة GMP — من الشركة المصنعة، لـ Module 1، البند 1.2.4',
                             'مستندات ناقصة تُصدرها الشركة لم تُكتب بعد: 28 (مرحلة «بناء المستندات الناقصة»).']
    assert [r['title'] for r in handed['reports']] == ['تقرير الملف (CTD)', 'تقرير تسلسل eCTD 0000', 'نموذج الملف']   # the one model's
    assert all(Path(r['file']).stat().st_size == r['bytes'] > 5000 and r['fits_page'] for r in handed['reports'])
    assert handed['zip'] and Path(handed['zip']['file']).exists() and handed['zip']['bytes'] > 10000


def test_what_is_uploaded_is_a_real_copy(run):
    # the reports, the review's PDFs and what the build stage wrote go to the page as assets: never a hard link (its upload asks)
    import os
    _, _, _, handed = run
    files = [r['file'] for r in handed['reports']] + [o['file'] for k, o in handed['outputs'].items() if k.startswith(('review:', 'built:'))]
    assert any('review and requests' in f for f in files)
    assert all(os.stat(f).st_nlink == 1 for f in files), [f for f in files if os.stat(f).st_nlink != 1]


def test_results_status_and_needs(run, tmp_path):
    _, w, _, handed = run
    work = tmp_path / 'w'
    (work / 'desk').mkdir(parents=True)
    (work / 'desk' / 'state.json').write_text((w.root / 'desk' / 'state.json').read_text(encoding='utf-8'), encoding='utf-8')
    assert wk('result', work, 'تقرير الملف (CTD)', 'PDF', '--asset', 'a' * 32)[0] == 0
    assert wk('result', work, 'تقرير الملف (CTD)', 'PDF · نسخة ثانية', '--asset', 'b' * 32)[0] == 0   # one entry a title
    assert wk('result', work, 'مجلد التسليم', 'في Drive', '--url', 'https://drive.google.com/x')[0] == 0
    assert patch(work)['results'] == [{'title': 'تقرير الملف (CTD)', 'note': 'PDF · نسخة ثانية', 'asset': 'b' * 32},
                                      {'title': 'مجلد التسليم', 'note': 'في Drive', 'url': 'https://drive.google.com/x'}]
    for i in range(12):
        assert wk('need', work, f'بند {i}')[0] == 0
    n = patch(work)['needs']
    assert len(n) == 13 and n[0] == 'بند 0' and n[-1] == 'وبنود أخرى في تقرير الملف (العدد: 3).'
    assert wk('status', work, 'finished', 'اكتمل إعداد الملف.')[0] == 0
    p = patch(work)
    assert p['status'] == 'finished' and p['headline'] == 'اكتمل إعداد الملف.' and p['log'][-1] == 'اكتمل إعداد الملف.'
    assert wk('status', work, 'done')[0] == 1 and wk('mark', work, 'nothing', 'done')[0] == 1 and wk('result', work, 'x', 'y', '--asset')[0] == 1


def test_private_shows_the_progress_only(run, tmp_path):
    _, w, seen, _ = run
    work = tmp_path / 'w'
    (work / 'desk').mkdir(parents=True)
    (work / 'desk' / 'state.json').write_text((w.root / 'desk' / 'state.json').read_text(encoding='utf-8'), encoding='utf-8')
    assert wk('need', work, 'الوصول إلى مجلد Drive')[0] == 0
    assert wk('private', work, 'on')[0] == 0
    p = patch(work)
    assert p['stages'] == seen['summary']['stages'] and p['notes'] == {} and p['summary'] == {}
    assert p['needs'] == ['الوصول إلى مجلد Drive']                                # the session's own, not the dossier's
    assert p['company'] is None and p['substances'] is None                       # no company or active ingredient on a private file
    names = {'— ' + n for n in ('قراءة الملفات الواردة صفحةً صفحة', 'الكتل المكررة', 'التعرف الضوئي على الصفحات الممسوحة',
                                'تقسيم الملف إلى مستندات CTD', 'بناء مجلد CTD ومطابقة كل صفحة بأصلها', 'الفحوص',
                                'التصحيحات ومعلومات المستحضر', 'بناء المستندات الناقصة', 'تسلسل eCTD والتحقق منه', 'التقريران والتسليم')}
    assert set(p['log']) <= names | {'بدأ العمل على الملف.'} and len(p['log']) == 11
    assert not any(ch.isdigit() for line in p['log'] for ch in line)
    assert wk('private', work, 'off')[0] == 0
    p = patch(work)
    assert p['summary'] == seen['summary']['summary'] and p['notes'] == seen['summary']['notes']
    assert wk('start', tmp_path / 'x', 's', '--private')[0] == 0 and patch(tmp_path / 'x')['log'] == ['بدأ العمل على الملف.']
    assert wk('start', tmp_path / 'y', 's', '--open')[0] == 1 and wk('private', work, 'maybe')[0] == 1


def test_everything_that_happens_is_in_the_page_with_its_time(run, tmp_path):
    """His words of 29/11: «علاقة مفتوحة مع البرنامج و واجهة ديناميكية تعرض كل ما يحدث». Every line the program said, with its
    own time; each stage's start and end; what runs now and since when; Claude's own work as it goes; his request taken and done;
    a long stage read while it runs (pulse) and nothing said twice; a private dossier shows only what carries no data."""
    import datetime as dt
    root, w, seen, _ = run
    ev = seen['read']['events']
    kinds = [e['kind'] for e in ev]
    assert 'stage' in kinds and 'say' in kinds and all(dt.datetime.strptime(e['at'], '%Y-%m-%dT%H:%M:%SZ') for e in ev)
    says = [e for e in ev if e['kind'] == 'say']
    assert says and all(str(w.root) not in e['text'] for e in says)
    assert any('بدأت مرحلة «قراءة' in e['text'] for e in ev) and any('انتهت مرحلة «قراءة' in e['text'] for e in ev)
    now = seen['read']['now']
    assert now['state'] == 'running' and now['stage'] == 'repeats' and now['since'] and now['last'] == ev[-1]['at']
    assert seen['summary']['now']['state'] in ('needs', 'finished', 'running')
    work = tmp_path / 'w'
    (work / 'desk').mkdir(parents=True)
    (work / 'desk' / 'state.json').write_text((w.root / 'desk' / 'state.json').read_text(encoding='utf-8'), encoding='utf-8')
    assert wk('took', work, 'm-20261129-abc123', 'متابعة')[0] == 0
    assert wk('say', work, 'أقرأ صفحات المواصفات لأكتب تبرير المواصفات.')[0] == 0
    assert wk('done', work, 'm-20261129-abc123', 'كُتبت ثلاثة مستندات ووُضعت في الملف.')[0] == 0
    p = patch(work)
    r = p['requests']['m-20261129-abc123']
    assert r['took'] <= r['done'] and r['what'] == 'متابعة' and r['outcome'].startswith('كُتبت')
    last = p['events'][-3:]
    assert [e['kind'] for e in last] == ['request', 'claude', 'request'] and last[0]['ref'] == last[2]['ref'] == 'm-20261129-abc123'
    assert wk('took', work, 'bad id!', 'x')[0] == 1 and wk('say', work, '  ')[0] == 1
    # a stage in the background: what it has said so far, read while it runs; at its end, nothing twice
    st = json.loads((work / 'desk' / 'state.json').read_text(encoding='utf-8'))
    st['stages']['ocr'] = 'running'
    st.setdefault('live_seen', {})['ocr'] = 0
    (work / 'desk' / 'state.json').write_text(json.dumps(st, ensure_ascii=False), encoding='utf-8')
    (work / 'desk' / 'ocr.live').write_text('10:00:01 التعرف على الصفحة 1 من 3\n10:00:09 التعرف على الصفحة 2 من 3\n', encoding='utf-8')
    assert wk('pulse', work)[0] == 0
    assert [e['text'] for e in patch(work)['events'][-2:]] == ['التعرف على الصفحة 1 من 3', 'التعرف على الصفحة 2 من 3']
    assert wk('pulse', work)[0] == 0 and len(patch(work)['events']) == len(p['events']) + 2      # read once
    full = [e['text'] for e in seen['summary']['events'] if e['kind'] == 'say']
    assert len(full) == len(set((e['at'], e['text']) for e in seen['summary']['events'] if e['kind'] == 'say'))
    # private: only what carries no data
    assert wk('private', work, 'on')[0] == 0
    p = patch(work)
    texts = [e['text'] for e in p['events']]
    assert texts and not [t for t in texts if 'تبرير المواصفات' in t or 'ثلاثة مستندات' in t]
    assert 'Claude يعمل على الملف.' in texts and any(t.startswith('انتهى طلبك «متابعة»') for t in texts)


def test_a_stop_leaves_no_stage_running(tmp_path):
    w = tmp_path / 'w'
    assert wk('start', w, 'session_x')[0] == 0
    assert wk('status', w, 'stopped', 'توقّف بطلبك.')[0] == 0
    p = patch(w)
    assert p['status'] == 'stopped' and 'running' not in p['stages'].values()
    assert wk('start', w, 'session_y')[0] == 0                                    # resumed in another session
    p = patch(w)
    assert p['session'] == 'session_y' and p['headline'] == 'استُؤنف إعداد الملف.'


def test_a_settled_need_or_fault_taken_off(tmp_path):
    """His run of 29/11: a fault recorded as a need («the review was not made») stayed in the page after the program was fixed.
    The session takes off what it recorded and has settled since; the program's own needs are counted again, never dropped."""
    w = tmp_path / 'w'
    assert wk('start', w, 'session_x')[0] == 0
    assert wk('need', w, 'مراجعة المقيّم وخطابات الطلب لم تُنتج: نص مستندين يحوي محرف تحكم.')[0] == 0
    assert wk('need', w, 'رقم التتبع الذي تعطيه الهيئة: يُكتب في التسلسل حين يصل.')[0] == 0
    assert wk('error', w, 'تعذّر تحويل ملف Word المرفق؛ يُصلَح في البرنامج.', 'read')[0] == 0
    assert wk('drop', w, 'مراجعة')[0] == 1                                       # too few words to say which
    assert wk('drop', w, 'شيء لم يُسجَّل قط')[0] == 1                             # nothing of the session starts so
    code, out = wk('drop', w, 'مراجعة المقيّم وخطابات الطلب')
    assert code == 0 and 'dropped 1' in out
    assert wk('drop', w, 'تعذّر تحويل ملف Word')[0] == 0
    p = patch(w)
    assert p['needs'] == ['رقم التتبع الذي تعطيه الهيئة: يُكتب في التسلسل حين يصل.'] and not p['errors']


def test_every_written_document_its_own_result(tmp_path):
    """His run of 29/11: the build stage wrote 3.2.S.2.1 for each of three drug substances under one title, and a result takes
    the place of another with its title — two of the twelve documents never reached the page. Each now says its substance,
    and two files never share a title."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('desk_worker', WORKER)
    worker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(worker)
    files = {}
    for n in ('a', 'b', 'c', 'd', 'e'):
        files[n] = tmp_path / f'{n}.pdf'
        files[n].write_bytes(b'%PDF-1.4 made-up')
    item = lambda f, sub=None: {'state': 'built', 'req': 'S-04', 'title': {'ar': 'المصنّعون', 'en': 'Manufacturers'},  # noqa: E731
                                'substance': sub, 'pdf': str(f)}
    bd = {'items': [item(files['a'], 'Examplol (Maker One)'), item(files['b'], 'Examplate (Maker Two)'),
                    item(files['c'], 'Examcid (Maker Three)'), item(files['d']), item(files['e'])]}
    w = Work(tmp_path / 'w')
    out = worker.to_upload(w, [], {}, bd, None)
    titles = [x['title'] for x in out]
    assert len(out) == 5 and len(set(titles)) == 5
    assert titles[:3] == ['المصنّعون — Examplol (Maker One) (S-04) — PDF', 'المصنّعون — Examplate (Maker Two) (S-04) — PDF',
                          'المصنّعون — Examcid (Maker Three) (S-04) — PDF']
    assert titles[3:] == ['المصنّعون (S-04) — PDF', 'المصنّعون (S-04) — PDF (2)']           # the same twice: kept apart all the same
    listed = tmp_path / 'results.json'
    listed.write_text(json.dumps([{'title': x['title'], 'note': x['note'], 'asset': f'{i:032x}', 'group': x['group']}
                                  for i, x in enumerate(out)], ensure_ascii=False), encoding='utf-8')
    assert wk('start', w.root, 'session_x')[0] == 0 and wk('results', w.root, listed)[0] == 0
    assert len(patch(w.root)['results']) == 5
    # his page of 29/11 kept the old title beside the new ones: a section given again is the new list's whole
    assert wk('result', w.root, 'الرد على خطاب الجهة — التسلسل 0001', 'PDF', '--asset', 'e' * 32)[0] == 0     # no section: stays
    assert wk('result', w.root, 'تقرير الملف (CTD)', 'PDF', '--asset', 'd' * 32, '--group', 'reports')[0] == 0  # another section
    again = [{'title': x['title'], 'note': x['note'], 'asset': f'{i:032x}', 'group': x['group']} for i, x in enumerate(out[:3])]
    listed.write_text(json.dumps(again, ensure_ascii=False), encoding='utf-8')
    assert wk('results', w.root, listed)[0] == 0
    got = [x['title'] for x in patch(w.root)['results']]
    assert sorted(got) == sorted(['الرد على خطاب الجهة — التسلسل 0001', 'تقرير الملف (CTD)'] + titles[:3])


def test_a_failed_stage_said_plainly(tmp_path):
    w = tmp_path / 'w'
    assert wk('start', w, 'session_x')[0] == 0
    code, out = wk('stage', w, 'read', tmp_path / 'nothing-here')                 # a download that brought nothing
    p = patch(w)
    assert code == 2 and 'FAILED: no file in' in out
    assert p['status'] == 'failed' and p['stages']['read'] == 'failed' and p['headline'] == 'تعذّرت مرحلة «قراءة الملفات الواردة صفحةً صفحة».'
    assert p['notes']['read'] == 'لا ملفات في المجلد الوارد، فلم يُقرأ شيء.'
    odd = tmp_path / 'odd'
    odd.mkdir()
    (odd / 'readme.txt').write_text('no pages here', encoding='utf-8')
    code, out = wk('stage', w, 'read', odd)                                       # files, but not one page
    assert code == 2 and patch(w)['notes']['read'] == 'لم تُقرأ أي صفحة من الملفات الواردة.'
    v = tmp_path / 'v'
    assert wk('start', v, 'session_x')[0] == 0
    code, out = wk('stage', v, 'repeats')                                         # the program itself stops
    p = patch(v)
    assert code == 2 and 'FAILED: exit' in out and (v / 'desk' / 'repeats.log').exists()
    assert p['stages']['repeats'] == 'failed' and p['notes']['repeats'] == 'تعذّرت هذه المرحلة؛ يشرح Claude السبب في المحادثة.'
    assert 'Traceback' not in json.dumps(p) and 'Error' not in json.dumps(p)
    assert wk('stage', w, 'decide')[0] == 1                                      # the session takes it, with the decide tool
    assert wk('stage', w, 'read')[0] == 1                                        # read needs its source


def test_the_decisions_kept_and_restored(run, tmp_path):
    _, w, _, _ = run
    code, out = wk('keep', w.root)
    kept = Path(out.split('decisions: ')[1].strip())
    assert code == 0 and kept.exists()
    assert wk('kept', w.root, 'c' * 32)[0] == 0 and patch(w.root)['kept']['asset'] == 'c' * 32
    new = tmp_path / 'again'
    new.mkdir()
    assert wk('restore', new, kept)[0] == 0
    for name in ('dossier.json', 'decide.json', 'decisions/pi-content.json'):
        assert json.loads((new / name).read_text(encoding='utf-8')) == json.loads((w.root / name).read_text(encoding='utf-8'))
    bad = tmp_path / 'bad.json'
    bad.write_text('{"kind": "other"}', encoding='utf-8')
    assert wk('restore', new, bad)[0] == 2


def test_the_workspace_the_page_shows(run):
    _, w, seen, handed = run
    last = seen['summary']
    assert set(last) <= FIELDS
    times = last['progress']['times']
    assert all(times[s].get('start') and times[s].get('end') for s in ('read', 'repeats', 'ocr', 'split', 'assemble', 'checks', 'decide',
                                                                        'fix', 'build', 'ectd', 'report'))
    assert seen['read']['progress']['eta_min'] is None                            # nothing said before a tenth of the work is timed
    assert any(isinstance(p['progress']['eta_min'], int) and p['progress']['eta_min'] >= 1 for p in seen.values())
    assert last['progress']['eta_min'] is None                                    # not running any more
    q = last['questions']
    assert [x['item'] for x in q] == ['المتقدم'] and q[0]['value'] == 'Example Pharma Ltd.' and q[0]['state'] == 'open'
    assert q[0]['options'] == [{'value': 'Example Pharma Ltd.', 'where': ''}] and q[0]['id'].startswith('q')
    assert not any('Example Pharma Ltd.' in n for n in last['needs'])             # a question, not a need again
    rv = json.loads((w.root / 'review.json').read_text(encoding='utf-8'))
    t = last['todo']
    assert t['points'] == rv['points'] and t['points']['required'] == t['points']['closed'] + t['points']['open']
    assert sum(len(g['items']) for g in t['parties']) == t['points']['open'] > 0  # the list and its count are the same
    assert t['parties'][0]['kind'] == 'company' and all(i['id'] and i['title'] and i['state'] in ('missing', 'asked')
                                                         for g in t['parties'] for i in g['items'])
    listed = {i['ctd'] for g in t['parties'] for i in g['items']}
    assert not any(c and f' {c}' in n for n in last['needs'] for c in listed)     # an item of the list is not a need again
    assert last['errors'] == []
    assert last['product'] and len(last['product']) <= 80                           # beside his name of the dossier in the page
    assert last['company'] == 'Example Pharma Ltd.'                                  # «مكتبك» groups the files by their company
    assert last['substances'] == ['zentorine']                                       # the active ingredient, for the search
    assert handed['letters'] and all(Path(x['file']).exists() and x['party'] for x in handed['letters'])
    assert {x['party'] for x in handed['letters']} <= {g['key'] for g in t['parties']}


def test_his_answers_letters_faults_and_what_he_said(run, tmp_path):
    _, w, seen, _ = run
    work = tmp_path / 'w'
    (work / 'desk').mkdir(parents=True)
    for name in ('desk/state.json', 'dossier.json', 'review.json', 'build.json'):
        if (w.root / name).exists():
            shutil.copyfile(w.root / name, work / name)
    qid = seen['summary']['questions'][0]['id']
    code, out = wk('answer', work, 'q00000000', 'x')
    assert code == 1 and qid in out                                               # only a question of this dossier
    assert wk('applied', work, qid)[0] == 1                                       # nothing answered yet
    assert wk('answer', work, qid, 'Example Agent Egypt S.A.E.')[0] == 0
    q = patch(work)['questions'][0]
    assert q['state'] == 'answered' and q['answer'] == 'Example Agent Egypt S.A.E.'
    assert wk('applied', work, qid, 'غُيّر المتقدم في الغلاف وفي الملف.')[0] == 0
    q = patch(work)['questions'][0]
    assert q['state'] == 'applied' and q['note'] == 'غُيّر المتقدم في الغلاف وفي الملف.'
    key = patch(work)['todo']['parties'][-1]['key']
    assert wk('letter', work, key, 'not-an-asset')[0] == 1
    assert wk('letter', work, key, 'c' * 32)[0] == 0
    party = next(g for g in patch(work)['todo']['parties'] if g['key'] == key)
    assert party['letter'] == 'c' * 32
    said = [e['text'] for e in patch(work)['events'] if e['kind'] == 'result'][-1]   # 30/11: «إلى authority», «إلى other»
    assert said == f"خطاب الطلب إلى {party['name']} في الصفحة." and party['name'] != key
    for k in ('authority', 'other'):                                              # a party by its key alone: its Arabic name
        assert wk('letter', work, k, 'd' * 32)[0] == 0
        said = [e['text'] for e in patch(work)['events'] if e['kind'] == 'result'][-1]
        assert k not in said and said.startswith('خطاب الطلب إلى ') and re.search('[\u0600-\u06FF]', said.split('إلى ', 1)[1])
    (work / 'outputs-failed.json').write_text(json.dumps({'review': 'ValueError: All strings must be XML compatible'}), encoding='utf-8')
    assert wk('error', work, 'تعذّرت قراءة ملف Word المرفق؛ يُصلَح في البرنامج.', 'read')[0] == 0
    p = patch(work)
    assert [e['stage'] for e in p['errors']] == ['read', 'ectd'] and 'مراجعة المقيّم' in p['errors'][1]['text']
    assert not any('تعذّر' in n or 'XML' in n for n in p['needs'])               # a fault is never his need
    assert wk('error', work, 'x', 'nowhere')[0] == 1
    assert wk('private', work, 'on')[0] == 0                                      # private: the faults said without their details
    p = patch(work)
    assert p['questions'] == [] and p['todo'] is None
    assert [e['text'] for e in p['errors']] == ['تعذّر جزء من العمل؛ التفاصيل في جلسة العمل.'] * 2
    said = '{"submission": "renewal", "product_class": "vaccine", "registration": "spaceship", "manufacturer": " Example Bio Co. "}'
    assert wk('intake', work, said)[0] == 0
    assert json.loads((work / 'intake.json').read_text(encoding='utf-8')) == {'submission': 'renewal', 'product_class': 'vaccine',
                                                                                'manufacturer': 'Example Bio Co.'}
    assert wk('intake', work, '[1, 2]')[0] == 1 and wk('intake', work, 'not json')[0] == 1


def test_what_he_said_reaches_claude_and_a_value_to_confirm_has_its_choices(run, tmp_path):
    _, w, _, _ = run
    (w.root / 'intake.json').write_text(json.dumps({'submission': 'renewal', 'registration': 'toll'}), encoding='utf-8')
    try:
        code, out = cli(w, 'brief', 'product')
        assert code == 0 and 'WHAT THE OWNER SAID' in out and '"registration": "toll"' in out
    finally:
        (w.root / 'intake.json').unlink()
    from dossier_engine.combined.decide.brain import ToolError
    from dossier_engine.combined.decide.store import Store
    v = Work(tmp_path / 'v')
    (v.root / 'dossier.json').write_text('{}', encoding='utf-8')
    st = Store(v, None)
    for bad in ({'options': 'x'}, {'options': [{'where': 'ص 1'}]}, {'options': [{'value': 'a'}] * 7}):
        with pytest.raises(ToolError):
            st.to_confirm({'item': 'مدة الصلاحية', 'value': '36 شهرًا', 'why': 'x', **bad})
    assert st.to_confirm({'item': 'مدة الصلاحية', 'value': '36 شهرًا', 'why': 'الترخيص والنشرة مختلفان',
                          'options': [{'value': '36 شهرًا', 'where': 'الترخيص ص 36'}, {'value': 'سنتان', 'where': 'النشرة ص 41'}]}) == 'Recorded.'
    rep = json.loads((v.root / 'dossier.json').read_text(encoding='utf-8'))['report']
    assert rep['to_confirm'] == [['مدة الصلاحية', '36 شهرًا', 'الترخيص والنشرة مختلفان']]
    assert rep['choices']['مدة الصلاحية'] == [{'value': '36 شهرًا', 'where': 'الترخيص ص 36'}, {'value': 'سنتان', 'where': 'النشرة ص 41'}]
    assert wk('start', v.root, 'session_x')[0] == 0                              # the worker makes it the page's question
    q = patch(v.root)['questions']
    assert [o['value'] for o in q[0]['options']] == ['36 شهرًا', 'سنتان'] and q[0]['options'][1]['where'] == 'النشرة ص 41'


def test_a_document_he_supplies_takes_its_item(run, tmp_path):
    # last: it changes the shared work folder (the eCTD stage runs again with what he supplied)
    root, w, _, _ = run
    from fixtures_pdf import make_pdf
    from PIL import Image
    rv = json.loads((w.root / 'review.json').read_text(encoding='utf-8'))
    party = next(p for p in rv['parties'] if p['kind'] == 'company' and p['items'])
    item = next(i for i in party['items'] if i['node'].startswith('1.'))          # one of the company's Module 1 items
    other = next(i for p in rv['parties'] if p['kind'] != 'company' for i in p['items'] if not i['node'].startswith('1.'))

    def B(*a):
        return subprocess.run([sys.executable, '-m', 'dossier_engine.combined.build', str(w.root), *map(str, a)], cwd=str(APP / 'engine'),
                              capture_output=True, text=True, env={**os.environ, 'PYTHONPATH': str(APP / 'engine')}, timeout=300)
    pdf = tmp_path / 'poa.pdf'
    make_pdf(pdf, 'Power of attorney (made-up)')
    seen = 'توكيل من الشركة المصطنعة لممثلها، مؤرخ 01/10/2026، ساري (made-up)'
    r = B('supply', 'NOT-AN-ITEM', pdf, '--seen', seen)
    assert r.returncode == 2 and 'not an open item' in r.stdout
    r = B('supply', item['slot'], pdf)                                            # not before Claude says what it is
    assert r.returncode == 2 and '--seen' in r.stdout
    txt = tmp_path / 'note.txt'
    txt.write_text('x', encoding='utf-8')
    r = B('supply', item['slot'], txt, '--seen', seen)
    assert r.returncode == 2 and 'PDF' in r.stdout
    r = B('supply', item['slot'], pdf, '--seen', seen)
    assert r.returncode == 0, r.stdout + r.stderr
    photo = tmp_path / 'certificate.jpg'                                          # another party's item, from a phone photo of a page
    im = Image.new('RGB', (1240, 1754), 'white')
    from PIL import ImageDraw, ImageFont
    font = ImageFont.load_default(size=44) if hasattr(ImageFont, 'load_default') else None
    ImageDraw.Draw(im).multiline_text((120, 200), 'CERTIFICATE OF ANALYSIS\nExample API Co.\nBatch EX-001\nAssay 99.8 percent\nMade-up for a test',
                                      fill='black', font=font, spacing=24)
    im.save(photo, 'JPEG', quality=92)
    r = B('supply', other['slot'], photo, '--seen', 'شهادة تحليل مصطنعة من مصنّع المادة الفعالة، تشغيلة EX-001')
    assert r.returncode == 0, r.stdout + r.stderr
    assert 'OCR' in r.stdout or 'التعرف الضوئي' in r.stdout                        # the photo had no text: it was read
    sup = {x['item']: x for x in json.loads((w.root / 'supplied.json').read_text(encoding='utf-8'))}
    assert set(sup) == {item['slot'], other['slot']} and sup[item['slot']]['party'] == party['key'] and sup[item['slot']]['node'] == item['node']
    assert all(x['state'] == 'ready' and x['seen'] for x in sup.values())
    photo_pdf = Path(sup[other['slot']]['pdf'])
    assert photo_pdf.read_bytes()[:5] == b'%PDF-' and sup[other['slot']]['searchable'] == sup[other['slot']]['pages'] == 1
    from dossier_engine.combined.common import pdftext
    assert 'CERTIFICATE' in pdftext(photo_pdf)[0].upper()                         # its text found by OCR, under the picture
    before = rv['points']
    code, out = wk('stage', w.root, 'ectd')
    assert code == 0, out
    rv2 = json.loads((w.root / 'review.json').read_text(encoding='utf-8'))
    assert rv2['points']['closed'] == before['closed'] + 2 and rv2['points']['open'] == before['open'] - 2
    assert not any(i['slot'] in sup for p in rv2['parties'] for i in p['items'])   # counted as there by the review
    e = json.loads((w.root / 'ectd.json').read_text(encoding='utf-8'))
    assert any(x[6] == sup[item['slot']]['pdf'] for x in e['m1'])                 # Module 1: at its EG element
    assert any(l['source'] == sup[other['slot']]['pdf'] for l in e['leaves'])      # Modules 2–5: at its heading
    t = patch(w.root)['todo']
    arrived = sorted(i['id'] for g in t['parties'] for i in g['items'] if i['state'] == 'arrived')
    assert arrived == sorted(sup) and t['points'] == rv2['points']
    line = next(i for g in t['parties'] for i in g['items'] if i['id'] == other['slot'])
    assert line['note'].startswith('تحقق Claude: شهادة تحليل') and any('التعرف الضوئي' in x for x in line['done'])
    c = patch(w.root)['contents']                                                 # what the dossier holds, where each came from
    assert c['count'] == sum(len(m['docs']) for m in c['modules']) and {'received', 'made', 'supplied'} <= {x['origin'] for m in c['modules'] for x in m['docs']}
    m1 = next(m['docs'] for m in c['modules'] if m['module'] == '1')            # his run of 29/11: Module 1 had no numbers
    assert m1 and all(x['node'].startswith('1.') for x in m1) and any(x['node'] == '1.0' for x in m1)
    assert all(isinstance(x['pages'], int) and x['pages'] >= 1 for m in c['modules'] for x in m['docs'])
    assert any(x['origin'] == 'supplied' and x['node'] == other['node'] for m in c['modules'] for x in m['docs'])
    # a document something still stops is not placed: an encrypted file of another party (only its issuer may lift that)
    import pikepdf
    locked = tmp_path / 'locked.pdf'
    with pikepdf.open(pdf) as src:
        src.save(locked, encryption=pikepdf.Encryption(owner='made-up-owner', user='', allow=pikepdf.Permissions(extract=False, modify_other=False)))
    third = next(i for p in rv2['parties'] if p['kind'] != 'company' for i in p['items'] if i['slot'] != other['slot'])
    r = B('supply', third['slot'], locked, '--seen', 'شهادة مصطنعة محمية')
    assert r.returncode == 2 and 'not placed' in r.stdout
    gone = {x['item']: x for x in json.loads((w.root / 'supplied.json').read_text(encoding='utf-8'))}[third['slot']]
    assert gone['state'] == 'refused' and gone['why'] and not Path(gone['pdf']).exists()
    assert wk('summary', w.root)[0] == 0
    row = next(i for g in patch(w.root)['todo']['parties'] for i in g['items'] if i['id'] == third['slot'])
    assert row['state'] == 'refused' and row['note'].startswith('لم يدخل الملف: ')
    pages = tmp_path / 'two.pdf'                                                  # one file, two documents: the pages asked for only
    from fixtures_pdf import make_pdf_lines
    make_pdf_lines(pages, ['Page one of a made-up file'], 'One')
    with pikepdf.open(pages, allow_overwriting_input=True) as pp:
        pp.pages.append(pp.pages[0])
        pp.save(pages)
    r = B('supply', third['slot'], pages, '--seen', 'الصفحة الأولى فقط', '--pages', '2')
    assert r.returncode == 0, r.stdout + r.stderr
    assert json.loads((w.root / 'supplied.json').read_text(encoding='utf-8'))[-1]['pages'] == 1


def test_a_line_for_his_phone_at_a_runs_end(run, tmp_path):
    """His words of 29/11: «تنبيه على موبايلك لما تشغيلة تخلص، أو لما يبقى فيه حاجة مستنياك». `notice` gives the one line the
    session sends to his phone (PushNotification): the dossier, how the run ended and what waits for him, counted as the page
    counts it — formal Arabic, one line, no markdown, under 200 characters."""
    _, w, _, _ = run
    work = tmp_path / 'w'
    shutil.copytree(w.root, work)
    ar = lambda n: str(n).translate(str.maketrans('0123456789', '٠١٢٣٤٥٦٧٨٩'))           # noqa: E731
    assert wk('status', work, 'needs')[0] == 0
    code, out = wk('notice', work, 'ملف التجربة 29/11')
    assert code == 0, out
    line = out.strip()
    p = patch(work)
    asks = sum(1 for q in p['questions'] if q['state'] == 'open')
    own = sum(1 for g in p['todo']['parties'] if g['kind'] == 'company' for i in g['items'] if i['state'] not in ('arrived', 'decide', 'draft'))
    others = sum(1 for g in p['todo']['parties'] if g['kind'] != 'company' for i in g['items'] if i['state'] != 'arrived')
    assert asks and own and others
    assert '\n' not in line and len(line) < 200 and not re.search(r'[*_#`\[\]<>]', line), line
    assert line == (f'ملف التجربة ٢٩/١١: انتهى التشغيل. أسئلة لك: {ar(asks)} — مستندات من شركتك: {ar(own)} — '
                    f'من جهات أخرى: {ar(others)}. التفاصيل في مكتب eBOX.'), line
    assert wk('mark', work, 'ectd', 'failed', 'تعذّر إعداد التسلسل.')[0] == 0 and wk('status', work, 'failed')[0] == 0
    line = wk('notice', work, 'x' * 90)[1].strip()
    assert line.startswith('x' * 39 + '…: تعذّر التشغيل في «تسلسل eCTD والتحقق منه». ') and len(line) < 200, line
    assert wk('notice', work)[1].startswith('ملفك: ')


def test_the_submission_package_in_parts(run, tmp_path):
    """His words of 29/11: «حزمة التقديم الأول». The three output zips — over the page's 20 MiB, and a zip is not a type its store
    takes — go to the page in parts, each a PDF that carries its part as an attachment; put together they are the zip byte for
    byte. Recorded, they are the page's «حزمة التقديم» in the order he submits (what the authority receives today first) with the
    review's readiness. Made again, an output of the same bytes keeps its parts in the page, and the earlier run's parts of the
    others are deleted before the upload, their room counted for the new ones (his vaccine's of 7/12: its earlier package left
    the new one no room); one that does not fit the store's room is left out and said — when none fits, that alone. The outputs
    are no longer among the results. Made-up dossier."""
    import zipfile
    from pypdf import PdfReader
    _, w, _, _ = run
    work = tmp_path / 'w'
    shutil.copytree(w.root, work)
    env = dict(os.environ, EBOX_PART_MOST='7000')
    rp = work / 'report.json'                                                       # this test makes its zips again: copies of its own
    rep = json.loads(rp.read_text(encoding='utf-8'))
    for k in ('ctd_zip', 'zip', 'ectd40_zip'):
        if rep['deliver'].get(k):
            own = tmp_path / 'outputs' / k / Path(rep['deliver'][k]).name
            own.parent.mkdir(parents=True)
            shutil.copy2(rep['deliver'][k], own)
            rep['deliver'][k] = str(own)
    rp.write_text(json.dumps(rep, ensure_ascii=False), encoding='utf-8')

    def pack(*more):
        p = subprocess.run([sys.executable, str(WORKER), 'package', str(work), *map(str, more)], capture_output=True, text=True,
                           timeout=900, env=env)
        assert p.returncode == 0, p.stdout + p.stderr
        return json.loads(p.stdout[p.stdout.index('{'):])                          # after `patch:` when the record changed

    def made_again(*keys):
        for k in keys:
            with zipfile.ZipFile(dl[k], 'a') as zf:
                zf.comment = f'made again {k} {zf.comment.decode()}'.encode()

    out = pack()
    plan = json.loads((work / 'desk' / 'package' / 'package.json').read_text(encoding='utf-8'))['outputs']
    dl = json.loads((work / 'report.json').read_text(encoding='utf-8'))['deliver']
    assert [o['key'] for o in plan] == [k for k in ('ctd_zip', 'zip', 'ectd40_zip') if dl.get(k)] and plan[0]['key'] == 'ctd_zip'
    assert len(plan) == 3 and any(len(o['parts']) > 1 for o in plan)
    for o in plan:
        whole = b''
        assert len(o['parts']) == -(-o['bytes'] // 7000)
        for x in o['parts']:
            f = work / 'desk' / 'package' / x['file']
            raw = f.read_bytes()[x['offset']:x['offset'] + x['length']]
            assert hashlib.sha256(raw).hexdigest() == x['sha256']
            assert list(PdfReader(str(f)).attachments.values())[0][0] == raw          # a PDF whose attachment is the part
            whole += raw
        assert whole == Path(dl[o['key']]).read_bytes() and hashlib.sha256(whole).hexdigest() == o['sha256']
    assert out['upload'] == [str(work / 'desk' / 'package' / x['file']) for o in plan for x in o['parts']]
    assert out['delete'] == [] and out['kept'] == [] and out['bytes'] == sum(o['bytes'] for o in plan)
    ids = {x['file']: hashlib.md5(x['file'].encode()).hexdigest() for o in plan for x in o['parts']}
    (tmp_path / 'ids.json').write_text(json.dumps(dict(list(ids.items())[:-1])), encoding='utf-8')
    code, msg = wk('packaged', work, tmp_path / 'ids.json')
    assert code == 1 and 'Not uploaded' in msg                                     # every part, or nothing recorded
    (tmp_path / 'ids.json').write_text(json.dumps(ids), encoding='utf-8')
    code, msg = wk('packaged', work, tmp_path / 'ids.json')
    assert code == 0, msg
    assert json.loads(msg[msg.index('{'):])['delete'] == []
    pk = patch(work)['package']
    rv = json.loads((work / 'review.json').read_text(encoding='utf-8'))
    assert pk['verdict'] == rv['verdict'] and pk['why'] == rv['why']['ar'] and [o['key'] for o in pk['outputs']] == [o['key'] for o in plan]
    assert all(x['asset'] == ids[y['file']] and (x['offset'], x['length'], x['sha256']) == (y['offset'], y['length'], y['sha256'])
               for o, q in zip(pk['outputs'], plan) for x, y in zip(o['parts'], q['parts']))
    assert not list((work / 'desk' / 'package').glob('*.pdf'))                     # the store has them now
    # the dossier run again, its sequence made anew: the CTD copy and eCTD 4.0, the same bytes, keep their parts in the page; the
    # earlier sequence's are an earlier run's — no longer the record's, to delete before the upload
    was = {o['key']: [x['asset'] for x in o['parts']] for o in pk['outputs']}
    made_again('zip')
    again = pack()
    assert again['kept'] == [o['title'] for o in plan if o['key'] != 'zip'] and sorted(again['delete']) == sorted(was['zip'])
    assert again['upload'] and all(Path(f).name.startswith('zip-') for f in again['upload'])
    assert again['bytes'] == Path(dl['zip']).stat().st_size
    assert [o['key'] for o in patch(work)['package']['outputs']] == ['ctd_zip', 'ectd40_zip']
    twice = pack()                                                                  # said once: never deleted or counted twice
    assert twice['delete'] == [] and twice['kept'] == again['kept'] and twice['upload'] == again['upload']
    (tmp_path / 'ids2.json').write_text(json.dumps({Path(f).name: hashlib.md5(('2' + f).encode()).hexdigest() for f in twice['upload']}),
                                        encoding='utf-8')
    code, msg = wk('packaged', work, tmp_path / 'ids2.json')
    assert code == 0 and json.loads(msg[msg.index('{'):])['delete'] == []
    pk2 = patch(work)['package']
    assert [o['key'] for o in pk2['outputs']] == [o['key'] for o in plan] and pk2['out_of_room'] == []
    for o in pk2['outputs']:
        got = [x['asset'] for x in o['parts']]
        assert got == was[o['key']] if o['key'] != 'zip' else not set(got) & set(was['zip'])
        assert o['sha256'] == hashlib.sha256(Path(dl[o['key']]).read_bytes()).hexdigest() and o['bytes'] == Path(dl[o['key']]).stat().st_size
    # all three made anew, and room for one: what the earlier parts hold is counted, as they are deleted first
    made_again('ctd_zip', 'zip', 'ectd40_zip')
    held = sum(x['length'] for o in pk2['outputs'] for x in o['parts'])
    tight = pack(64 * 1048576 + Path(dl['ctd_zip']).stat().st_size + 10 - held)    # with what they hold, room for the first only
    assert tight['out_of_room'] == ['تسلسل eCTD 3.2.2', 'تسلسل eCTD 4.0'] and tight['kept'] == []
    assert tight['upload'] and all(Path(f).name.startswith('ctd_zip-') for f in tight['upload'])
    assert sorted(tight['delete']) == sorted(x['asset'] for o in pk2['outputs'] for x in o['parts']) and patch(work)['package'] is None
    # no room for any: the record says so, and nothing else
    none_fit = pack(1)
    assert none_fit['upload'] == [] and none_fit['delete'] == [] and none_fit['out_of_room'] == [o['title'] for o in plan]
    (tmp_path / 'none.json').write_text('{}', encoding='utf-8')
    code, msg = wk('packaged', work, tmp_path / 'none.json')
    assert code == 0 and json.loads(msg[msg.index('{'):])['delete'] == []
    pk3 = patch(work)['package']
    assert pk3['outputs'] == [] and pk3['out_of_room'] == none_fit['out_of_room'] and pk3['verdict'] == rv['verdict']
    assert patch(work)['events'][-1]['text'] == 'لم تتسع مساحة الصفحة لشيء من حزمة التقديم: ' + '، '.join(none_fit['out_of_room']) + '.'
    code, out = wk('summary', work)
    handed = json.loads(out[out.index('{'):])
    assert not [x for x in handed['upload'] if x['group'] == 'outputs']             # in the package, not among the results
    assert handed['summary']['review_verdict'] == rv['verdict'] and handed['summary']['review_why'] == rv['why']['ar'][:300]
    # his word of 15/12 («شيلها و كمل الملف»): an output's room goes to another dossier's package — its parts are deleted though
    # they are these very bytes, the record says it did not fit, and the room it frees is never counted for this dossier
    full = pack()
    (tmp_path / 'ids3.json').write_text(json.dumps({Path(f).name: hashlib.md5(('3' + f).encode()).hexdigest() for f in full['upload']}),
                                        encoding='utf-8')
    assert wk('packaged', work, tmp_path / 'ids3.json')[0] == 0
    pk4 = patch(work)['package']
    assert [o['key'] for o in pk4['outputs']] == [o['key'] for o in plan] and pk4['out_of_room'] == []
    held = {o['key']: [x['asset'] for x in o['parts']] for o in pk4['outputs']}
    holds = {o['key']: sum(x['length'] for x in o['parts']) for o in pk4['outputs']}
    made_again('ctd_zip')
    # room for the CTD copy made anew only if the given-away sequence's room were counted: it is not, so that does not fit either
    gave = pack(64 * 1048576 + Path(dl['ctd_zip']).stat().st_size - holds['ctd_zip'] - 10, 'zip')
    assert gave['out_of_room'] == ['ملف CTD للتقديم (ctd.zip)', 'تسلسل eCTD 3.2.2'] and gave['kept'] == ['تسلسل eCTD 4.0']
    assert gave['upload'] == [] and sorted(gave['delete']) == sorted(held['ctd_zip'] + held['zip'])
    assert [o['key'] for o in patch(work)['package']['outputs']] == ['ectd40_zip']   # no longer named: never deleted twice
    (tmp_path / 'none2.json').write_text('{}', encoding='utf-8')
    code, msg = wk('packaged', work, tmp_path / 'none2.json')
    assert code == 0 and json.loads(msg[msg.index('{'):])['delete'] == []
    pk5 = patch(work)['package']
    assert [o['key'] for o in pk5['outputs']] == ['ectd40_zip'] and [x['asset'] for x in pk5['outputs'][0]['parts']] == held['ectd40_zip']
    assert pk5['out_of_room'] == gave['out_of_room']
    # every output given away: none is left in the page, and each is said
    every = pack(10 ** 12, 'ctd_zip,zip,ectd40_zip')
    assert every['upload'] == [] and every['kept'] == [] and every['delete'] == held['ectd40_zip']
    assert every['out_of_room'] == [o['title'] for o in plan] and patch(work)['package'] is None
    code, msg = wk('package', work, 1, 'nope')
    assert code == 1 and 'Not an output of the package: nope' in msg


def test_the_dossier_says_the_program_it_ran_with(run, tmp_path):
    """His words of 29/11: «تحديث البرنامج يوصل للملفات لوحده». A dossier says the program's number it is up to date with (the
    page compares it with config/desk.program and sends «تحديث» once): a new one the number at its start; one brought up to date,
    the number after `updated`."""
    _, w, seen, _ = run
    n = json.loads((APP / 'desk' / 'program.json').read_text(encoding='utf-8'))['n']
    assert isinstance(n, int) and n >= 1 and seen['start']['program'] == n
    work = tmp_path / 'w'
    shutil.copytree(w.root, work)
    state = json.loads((work / 'desk' / 'state.json').read_text(encoding='utf-8'))
    state['program'] = n - 1                                                         # a dossier from before this program
    (work / 'desk' / 'state.json').write_text(json.dumps(state, ensure_ascii=False), encoding='utf-8')
    assert wk('status', work, 'needs')[0] == 0 and patch(work)['program'] == n - 1
    assert wk('updated', work)[0] == 0 and patch(work)['program'] == n



def test_the_model_after_the_checks_the_decisions_and_the_reports(run):
    """The one model (desk/model.py) made again by the worker itself: a first list after the checks, the case's list after
    Claude's decisions, the whole after the reports — its view in the page («model»), never a machine's path."""
    root, w, seen, _ = run
    assert seen['assemble']['model'] is None and seen['checks']['model']['stage'] == 'checks'      # every field, null until it has one
    assert seen['decide']['model']['stage'] == 'decide' and seen['summary']['model']['stage'] == 'report'
    m = seen['summary']['model']
    assert m['stage_ar'] == 'بعد البناء والمراجعة' and m['counts']['required'] == 71 and m['readiness']['scientific']['ran']
    assert [g['module'] for g in m['modules']] == ['1', '3', '4', '5'] and m['case'][0]['value'] == 'مصر (EG)'
    assert not seen['checks']['model']['readiness']['scientific']['ran']                    # no review yet after the checks
    assert seen['checks']['model']['first'] and not seen['decide']['model']['first']        # a first list before the case is decided
    first = {i['slot'] for g in seen['checks']['model']['modules'] for i in g['items']}
    assert any(s.startswith('S-01@Zentorine|') for s in first)                               # for the substance the cut named
    assert not (w.root / 'desk' / 'model.log').exists() and not [x for x in patch(w.root)['errors'] if 'نموذج' in x['text']]
    assert any('نموذج الملف' in e.get('text', '') for e in seen['summary']['events'])


def test_the_record_handed_to_the_page_after_a_merge_is_the_record(tmp_path):
    """The page's database merges an update's nested objects (it never replaces one): each key gone since the last record goes
    marked for removal — «الآن» of a stage that ended, a count gone to nothing — and a work folder's first record empties the nested
    objects a run before it may have left (the last run's «الآن», results and package after «من البداية»). A record too large for
    one document of the database is cut, the longest lists first, and the dossier's state is not."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('worker_mod', WORKER)
    W = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(W)
    prev = {'now': {'state': 'running', 'stage': 'ocr', 'what': 'التعرف الضوئي', 'since': 'a', 'last': 'b'}, 'results': [{'title': 'x'}],
            'model': {'counts': {'by_state': {'issue': 12, 'missing': 3}}, 'case_check': {'ok': True}}}
    new = {'now': {'state': 'needs', 'since': 'c', 'last': 'd'}, 'results': None,
           'model': {'counts': {'by_state': {'missing': 2}}, 'case_check': None}}
    out = W.handed(prev, new)
    assert out['now'] == {'state': 'needs', 'since': 'c', 'last': 'd', 'stage': W.GONE, 'what': W.GONE}
    assert out['model'] == {'counts': {'by_state': {'missing': 2, 'issue': W.GONE}}, 'case_check': None} and out['results'] is None
    assert W.handed(None, new) == {'now': None, 'results': None, 'model': None}               # a work folder's first command
    known = W.union(W.union(None, prev), new)                                                # every key ever handed stays known
    assert known['now'] == {'state': True, 'stage': True, 'what': True, 'since': True, 'last': True}
    assert W.handed(known, {'now': {'state': 'x'}})['now'] == {'state': 'x', 'stage': W.GONE, 'what': W.GONE, 'since': W.GONE, 'last': W.GONE}
    items = [{'slot': f'S-{n}', 'ev': ['a' * 400, 'b' * 400], 'expect': ['q' * 300, 'r' * 300], 'more': 0} for n in range(200)]
    big = {'model': {'modules': [{'module': '3', 'items': items}], 'assessment': {'exempt': [{'why': 'w' * 200}] * 80, 'exempt_more': 0}},
           'events': [{'text': 'e' * 280}] * 160, 'log': ['l' * 200] * 60}
    kept = json.loads(json.dumps(big))
    cut = W.fit(big)
    assert len(json.dumps(big, ensure_ascii=False).encode('utf-8')) <= W.PATCH_MOST and 'model' in cut
    assert big['model']['assessment']['exempt_more'] == 50 and big['model']['modules'][0]['items'][0]['more'] == 1
    assert kept['model']['modules'][0]['items'][0]['ev'] == items[0]['ev']                    # the dossier's own state left whole
    w = tmp_path / 'work'
    (w / 'desk').mkdir(parents=True)
    assert wk('start', w, 'session_0WorkerTest9')[0] == 0
    first = patch_file(w)
    assert first['stages'] is None and first['now'] is None and first['status'] == 'running'   # nested objects start empty
    assert wk('status', w, 'needs', 'ينتظر')[0] == 0
    second = patch_file(w)
    assert isinstance(second['stages'], dict) and second['now']['state'] == 'needs' and patch(w)['now']['state'] == 'needs'


def patch_file(w):
    return json.loads((Path(w) / 'desk' / 'patch.json').read_text(encoding='utf-8'))
