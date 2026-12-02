"""One command for a product, run again after every file read (his words of 2/12: «ازاي اللي انت عملته ده يبقي أوامر جوا الكود تتنفذ
مع كل ملف»): the register checked, the state, the path, the list, the items closed, the documents written, the validation numbers checked,
one report — and a new file's reading added changes the items by the same command, keeping what Claude found on items no rule covers.
A made-up product, made-up companies and made-up papers only."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'sheet'))

import readings as RD  # noqa: E402
import run as RUN  # noqa: E402
from test_sheet_chroma import chemstation  # noqa: E402
from test_sheet_close import made_up  # noqa: E402
from test_sheet_path import TODAY, sheet  # noqa: E402


def printouts(path, areas):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path), pagesize=A4)
    for i, a in enumerate(areas):
        y = 800
        for line in chemstation(i + 1, f'Std {i + 1}', f'01/01/2025 09:{i:02d}:00', a).splitlines():
            c.setFont('Courier', 7)
            c.drawString(20, y, line)
            y -= 10
        c.showPage()
    c.save()


def product(tmp_path):
    folder = tmp_path / 'fictorin'
    folder.mkdir()
    (folder / 'printouts').mkdir()
    printouts(folder / 'printouts' / 'assay.pdf', (500.12345, 501.5, 499.9))
    rd = made_up()
    rd['files'].append({'name': 'validation.pdf', 'pages': 2, 'how': 'text', 'docs': [
        {'pages': '1', 'type': 'method', 'title': 'طريقة التقدير', 'issuer': 'lab', 'date': '2025-01-01', 'signed': True,
         'facts': {'analytes': ['Sodium picosulfate']}},
        {'pages': '2', 'type': 'validation', 'title': 'تقرير التحقق من طريقة التقدير', 'issuer': 'lab', 'date': '2025-01-02', 'signed': True,
         'facts': {'analyte': 'Sodium picosulfate', 'printouts': ['printouts/assay.pdf'],
                   'claims': [{'name': 'system suitability', 'of': 'area', 'values': [500.12, 500.12, 499.9]}]}}]})
    (folder / 'readings.json').write_text(json.dumps(rd, ensure_ascii=False), encoding='utf-8')
    (folder / 'sheet.json').write_text(json.dumps(sheet(), ensure_ascii=False), encoding='utf-8')
    return folder


def test_one_command_runs_every_step_and_writes_one_report(tmp_path):
    folder = product(tmp_path)
    s = RUN.run(folder, TODAY)
    out = folder / 'out'
    assert [x['step'] for x in s['steps']] == ['السجل', 'الحال', 'المسار', 'القائمة', 'قفل البنود', 'المستندات', 'أرقام التحقق', 'القائمة بالنتائج', 'التسكين', 'طلبات الأوراق']
    assert s['files'] == s['files_read'] == 2 and s['documents'] == 6 and s['numbers'] == 1 and s['questions'] >= 1
    assert s['states']['written'] == 5 and sum(s['states'].values()) + s['no_state'] == s['items']     # the stability item keeps its state
    for name in ('report.txt', 'run.json', 'path.json', 'sheet.json', 'list.json', 'findings.json', 'numbers.json'):
        assert (out / name).exists(), name
    made = ['application-form-annex1', 'be-waiver-justification', 'composition-certificate-approved', 'cover-letter', 'stability-commitment',
            'tracking-table']
    assert sorted(p.stem for p in (out / 'docs').glob('*.docx')) == made
    import topdf
    if topdf.office():                                        # and each has its PDF
        assert sorted(p.stem for p in (out / 'docs' / 'pdf').glob('*.pdf')) == made
    report = (out / 'report.txt').read_text(encoding='utf-8')
    for head in ('■ القراءة', '■ الحال', '■ مسار المتطلبات — Fictorin', '■ البنود', '■ المستندات التي كتبها البرنامج', '■ أرقام التحقق'):
        assert head in report, head
    assert 'نُسخت قيمة حقنة مكان أخرى' in report
    lst = json.loads((out / 'list.json').read_text(encoding='utf-8'))
    p10 = next(i for i in lst['items'] if i['req'] == 'P-10')
    assert lst['status'][p10['key']]['state'] == 'partial' and 'ملاحظة في الأرقام' in lst['status'][p10['key']]['why']   # was ready by its papers
    assert lst['reads'][-1]['note'] == 'تشغيل run.py'


def test_a_new_file_read_changes_the_items_by_the_same_command(tmp_path):
    folder = product(tmp_path)
    RUN.run(folder, TODAY)
    lst = json.loads((folder / 'out' / 'list.json').read_text(encoding='utf-8'))
    gmp = next(i for i in lst['items'] if i['req'] == 'M1-37')
    form = next(i for i in lst['items'] if i['req'] == 'M1-01')                  # an item Claude looked at himself (by: claude)
    assert lst['status'][gmp['key']]['state'] == 'not_ready' and lst['status'][form['key']]['state'] == 'written'
    lst['status'][form['key']] = {'state': 'checking', 'why': 'Claude ينظر فيه.', 'sources': [], 'at': TODAY, 'by': 'claude'}
    (folder / 'list.json').write_text(json.dumps(lst, ensure_ascii=False), encoding='utf-8')          # the list as it stands
    rd = json.loads((folder / 'readings.json').read_text(encoding='utf-8'))
    rd, replaced = RD.add(rd, {'name': 'gmp.pdf', 'pages': 1, 'how': 'pictures', 'docs': [
        {'pages': '1', 'type': 'gmp_certificate', 'title': 'شهادة GMP', 'issuer': 'authority', 'date': '2025-06-01', 'signed': True,
         'facts': {'manufacturer': 'GAMMA CONTRACT MANUFACTURING'}}]})
    assert not replaced
    (folder / 'readings.json').write_text(json.dumps(rd, ensure_ascii=False), encoding='utf-8')
    s = RUN.run(folder, TODAY)
    after = json.loads((folder / 'out' / 'list.json').read_text(encoding='utf-8'))
    assert after['status'][gmp['key']]['state'] == 'ready' and after['status'][gmp['key']]['sources'] == [{'name': 'gmp.pdf', 'pages': '1'}]
    assert after['status'][form['key']]['state'] == 'checking'                                        # what Claude found stays over the rule
    assert s['files'] == 3


def test_adding_one_file_puts_it_in_place_of_its_earlier_reading(tmp_path):
    r, replaced = RD.add({'files': [{'name': 'a.pdf', 'pages': 1, 'docs': []}]}, {'name': 'a.pdf', 'pages': 2, 'docs': []})
    assert replaced and r['files'] == [{'name': 'a.pdf', 'pages': 2, 'docs': []}]
    reg = tmp_path / 'readings.json'
    (tmp_path / 'one.json').write_text(json.dumps({'name': 'b.pdf', 'pages': 1, 'how': 'text', 'docs': [{'pages': '1', 'type': 'other'}]}), encoding='utf-8')
    assert RD.main(['add', str(reg), str(tmp_path / 'one.json')]) == 0 and json.loads(reg.read_text())['files'][0]['name'] == 'b.pdf'
    (tmp_path / 'bad.json').write_text(json.dumps({'name': 'c.pdf', 'pages': 1, 'docs': [{'pages': '1', 'type': 'nonsense'}]}), encoding='utf-8')
    assert RD.main(['add', str(reg), str(tmp_path / 'bad.json')]) == 2 and len(json.loads(reg.read_text())['files']) == 1


def test_a_broken_register_stops_before_anything_is_decided(tmp_path, capsys):
    folder = product(tmp_path)
    rd = json.loads((folder / 'readings.json').read_text(encoding='utf-8'))
    rd['files'][0]['docs'][0]['type'] = 'licence'
    (folder / 'readings.json').write_text(json.dumps(rd, ensure_ascii=False), encoding='utf-8')
    assert RUN.main([str(folder), '--today', TODAY]) == 2
    assert 'licence' in capsys.readouterr().out
    assert 'توقّف التشغيل' in (folder / 'out' / 'report.txt').read_text(encoding='utf-8')
    assert not (folder / 'out' / 'list.json').exists()
