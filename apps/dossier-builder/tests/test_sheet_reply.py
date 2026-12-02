"""After submission (point 23): the authority's letter on a dossier it received — each point on the items its CTD section is in, open
until it is answered (by the company's reply read, or by his word), the date to reply by and the days left, and the reply drafted point by
point from what the file now holds after the letter, or a blank and what is still missing. A made-up product, made-up companies and
made-up papers only."""
import json
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'sheet'))

import close as CL  # noqa: E402
import reply as RP  # noqa: E402
import run as RUN  # noqa: E402
import sync as SY  # noqa: E402
from test_sheet_close import made_up, the_list  # noqa: E402
from test_sheet_path import TODAY, sheet  # noqa: E402

LETTER = {'pages': '8', 'type': 'authority_query', 'title': 'خطاب الهيئة بالملاحظات', 'issuer': 'authority', 'date': '2026-11-01', 'ref': 'Q-123',
          'facts': {'within_days': 60, 'lang': 'ar', 'points': [
              {'no': 1, 'text': 'تُقدَّم مواصفات المستحضر المعتمدة موقعة.', 'ctd': '3.2.P.5.1'},
              {'no': 2, 'text': 'تُقدَّم نتائج الثبات طويل المدى للتشغيلات الثلاث.', 'ctd': '3.2.P.8'},
              {'no': 3, 'text': 'يُوضَّح أساس حساب الجرعة.', 'ctd': None},
              {'no': 4, 'text': 'نقطة أُجيب عنها من قبل.', 'ctd': '3.2.P.1', 'state': 'answered'}]}}
STABILITY = {'pages': '9', 'type': 'stability_data', 'title': 'نتائج الثبات طويل المدى', 'issuer': 'company', 'date': '2026-11-20', 'facts': {}}


def key_of(lst, req):
    return next(i['key'] for i in lst['items'] if i['req'] == req)


def test_a_letters_points_go_on_their_items_with_the_date_to_reply_by():
    rd = made_up(LETTER, STABILITY)
    lst = the_list(rd)
    [L] = RP.letters_of(rd, lst, {}, TODAY)
    assert (L['ref'], L['due'], L['days_left'], L['overdue'], L['open']) == ('Q-123', '2026-12-31', 29, False, 3)
    pts = {p['no']: p for p in L['points']}
    assert key_of(lst, 'P-09') in pts[1]['keys'] and key_of(lst, 'P-16') in pts[2]['keys']
    assert pts[3]['keys'] == [] and pts[4]['state'] == 'answered'
    before = CL.close(rd, lst, today=TODAY)['status']
    status = RP.apply(before, [L])
    p09, p16 = status[key_of(lst, 'P-09')], status[key_of(lst, 'P-16')]
    assert p09['state'] == 'not_ready' and 'سؤال الهيئة (خطاب Q-123' in p09['why'] and 'النقطة 1' in p09['why']   # still missing, and asked
    assert before[key_of(lst, 'P-16')]['state'] == 'ready' and p16['state'] == 'partial' and 'النقطة 2' in p16['why']  # ready, till answered
    assert RP.letters_of(rd, lst, {'reply:Q-123:1': 'answered'}, TODAY)[0]['open'] == 2        # answered by his word
    late = RP.letters_of(rd, lst, {}, '2027-01-05')
    assert late[0]['overdue'] and 'وقد انقضت المهلة' in RP.report(late)
    assert RP.items_for(lst, '3.2.P.5') and all(i['ctd'].startswith('3.2.P.5') for i in RP.items_for(lst, '3.2.P.5'))   # a section holds its items
    assert [i['ctd'] for i in RP.items_for(lst, '1.1.1')] == ['1.1.1']                       # not 1.1.10 … 1.1.19
    assert [i['req'] for i in RP.items_for(lst, '3.2.P.5.1.2')] == ['P-09']                   # deeper than the list: its item
    assert {i['req'] for i in RP.items_for(lst, '1.0')} == {'M1-43', 'M1-44'}                 # «1.0 (eCTD)»


def test_the_reply_is_drafted_point_by_point_from_what_the_file_now_holds(tmp_path):
    rd = made_up(LETTER, STABILITY)
    lst = the_list(rd)
    letters = RP.letters_of(rd, lst, {}, TODAY)
    status = RP.apply(CL.close(rd, lst, today=TODAY)['status'], letters)
    made = RP.write(letters, lst, status, rd, tmp_path)
    xml = zipfile.ZipFile(made['Q-123']['file']).read('word/document.xml').decode('utf-8')
    assert 'الرد على خطاب سيادتكم رقم Q-123' in xml and 'تُقدَّم مواصفات المستحضر المعتمدة موقعة.' in xml
    assert 'يُرفق في: 3.2.P.8: «made-up papers.pdf» ص9.' in xml                  # a paper dated after the letter answers it
    assert RP.BLANK in xml and 'ينقص: 3.2.P.5.1' in xml and 'أُجيب عنه.' in xml
    done = dict(LETTER, facts=dict(LETTER['facts'], points=[dict(p, state='answered') for p in LETTER['facts']['points']]))
    rd2 = made_up(done)
    assert RP.write(RP.letters_of(rd2, lst, {}, TODAY), lst, status, rd2, tmp_path / 'none') == {}     # nothing open: no draft


def test_one_command_carries_the_letter_to_its_items_the_report_and_a_reply_draft(tmp_path, capsys):
    folder = tmp_path / 'fictorin'
    folder.mkdir()
    rd = made_up(LETTER)
    (folder / 'readings.json').write_text(json.dumps(rd, ensure_ascii=False), encoding='utf-8')
    (folder / 'sheet.json').write_text(json.dumps(sheet(), ensure_ascii=False), encoding='utf-8')
    s = RUN.run(folder, TODAY)
    assert s['letters'] == {'letters': 1, 'open': 3, 'drafts': 1}
    lst = json.loads((folder / 'out' / 'list.json').read_text(encoding='utf-8'))
    assert 'سؤال الهيئة (خطاب Q-123' in lst['status'][key_of(lst, 'P-09')]['why']
    report = (folder / 'out' / 'report.txt').read_text(encoding='utf-8')
    assert '■ ما بعد التقديم: خطابات الهيئة' in report and 'يلزم الرد حتى 31/12/2026 (بقي 29 يومًا)' in report
    assert (folder / 'out' / 'replies' / 'reply-q-123.docx').exists()
    docs, _ = SY.push(folder, 's-made-up')                                        # and the page gets the letter with its draft's name
    [x] = docs['outputs']['letters']
    assert (x['ref'], x['open'], x['draft'], x['days_left']) == ('Q-123', 3, 'reply-q-123.docx', 29) and len(x['points']) == 4
    (folder / 'list.json').write_text((folder / 'out' / 'list.json').read_text(encoding='utf-8'), encoding='utf-8')
    assert RP.main([str(folder / 'readings.json'), str(folder / 'out' / 'list.json'), '--today', TODAY]) == 0
    assert 'خطاب الهيئة Q-123' in capsys.readouterr().out
