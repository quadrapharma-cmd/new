"""A validation report's numbers checked against its raw printouts: every page of an Agilent ChemStation report (area percent, with
performance) or a Waters Empower report read into its injection and peaks; then the report's values — as Claude read them — checked for a
value no injection gave, a value copied over another injection, one data set used for two experiments, and a mean or RSD that does not
follow from the numbers. Made-up printouts only, written in the layouts those programs print."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'sheet'))

import chroma as CH  # noqa: E402


def chemstation(n, sample, when, area, rt=2.70, inj=1):
    return f"""Data File C:\\CHEM32\\1\\DATA\\MADEUP\\RUN 2025-01-01 09-00-00\\{n:03d}-0101.D
Sample Name: {sample}
    =====================================================================
    Acq. Operator   : SYSTEM                         Seq. Line :   {n}
    Acq. Instrument : Made-up LC                      Location : Vial {n}
    Injection Date : {when}                   Inj :   {inj}
                                                    Inj Volume : 20.000 µl
    Sample Info     : Made-up validation
    =====================================================================
                             Area Percent Report
    =====================================================================
    Peak RetTime Type    Width     Area      Area    Name
      #   [min]          [min]   [mAU*s]       %
    ----|-------|------|-------|----------|--------|---------------------
       1   {rt:.3f} BB      0.0571 {area:.5f} 100.0000 analyte x
    Totals :                               {area:.5f}
"""


def performance_pages(sample, when, area):
    first = f"""Data File C:\\CHEM32\\1\\DATA\\MADEUP\\PERF\\009-0101.D
Sample Name: {sample}
    Injection Date : {when}                 Inj :   1
                                                    Inj Volume : 10.000 µl
                    Area Percent Report with Performance
    Signal 1: DAD1 A, Sig=254,4 Ref=360,100
"""
    second = f"""Data File C:\\CHEM32\\1\\DATA\\MADEUP\\PERF\\009-0101.D
Sample Name: {sample}
    RetTime    k'     Area      Height   Symm. Width    Plates Resol Select
     [min]          [mAU*s]     [mAU]           [min]          ution ivity
    -------|------|----------|----------|-----|-------|-------|-----|------
      4.725    -    {area:.5f}   40.32329 0.97 0.1400      6318   -      -
"""
    return [first, second]


def empower(sample, inj, area):
    return f"""                                     SA MP LE                I NFORMATION
     Sample Name:         {sample}                  Acquired By:                                     System
     Sample Type:         Unknown                                  Sample Set Name:                                 made up
     Injection #:         {inj}                                        Processing Method:                               Made up
     Injection Volume:    100.00 ul                                Channel Name:                                    DAD.0.0
     Date Acquired:       1/17/2025 2:57:01 PM EET
                         Peak Name          RT     Area   Height   Symmetry Factor    USP Plate Count % Area
                  1 Analyte Y 3.833 {area} 500731          1.301114e+00           9.229958e+03                    100.00
"""


def test_the_three_layouts_are_read_into_injections_and_peaks():
    texts = [chemstation(1, 'Std', '01/01/2025 09:00:01', 600.12345), chemstation(2, 'Std', '01/01/2025 09:05:01', 601.5),
             '', *performance_pages('Std', '10/16/2024 4:20:43 PM', 384.46552), empower('STD Analyte Y', 3, 3144151),
             chemstation(3, 'placebo', '01/01/2025 09:10:01', 0).replace('       1   2.700 BB      0.0571 0.00000 100.0000 analyte x\n', '')]
    p = CH.read_pages(texts)
    assert p['blank'] == [3]
    inj = p['injections']
    assert [x['sample'] for x in inj] == ['Std', 'Std', 'Std', 'STD Analyte Y', 'placebo']
    assert inj[0]['injected'] == '01/01/2025 09:00:01' and inj[0]['inj'] == '1' and inj[0]['peaks'][0]['area'] == 600.12345
    perf = inj[2]
    assert perf['pages'] == [4, 5] and perf['injected'] == '10/16/2024 4:20:43 PM'          # the next page keeps the report's date
    assert perf['peaks'][0]['plates'] == 6318 and perf['peaks'][0]['symmetry'] == 0.97
    emp = inj[3]
    assert emp['inj'] == '3' and emp['injected'].startswith('1/17/2025') and emp['peaks'][0] == {
        'name': 'Analyte Y', 'rt': 3.833, 'area': 3144151.0, 'height': 500731.0, 'symmetry': 1.301114, 'plates': 9229.958}
    assert inj[4]['peaks'] == []                                                              # a placebo without a peak is kept


def raw(*areas):
    return CH.read_pages([chemstation(i + 1, f'S{i + 1}', f'01/01/2025 09:{i:02d}:00', a) for i, a in enumerate(areas)])


def test_a_value_no_injection_gave_is_said_with_the_nearest():
    found = CH.check(raw(276.06123, 274.06, 276.67), [{'name': 'linearity 50%', 'of': 'area', 'values': [276.06, 284.06, 286.67]}])
    assert [f['value'] for f in found] == [284.06, 286.67]
    assert 'أقرب قيمة 276.67' in found[1]['ar'] and 'ص3' in found[1]['ar']


def test_a_value_copied_over_another_injection_is_said():
    found = CH.check(raw(606.36432, 606.04236, 607.88757), [{'name': 'system suitability', 'of': 'area', 'values': [606.36432, 606.36432, 607.89]}])
    assert [f['kind'] for f in found] == ['copied'] and 'مرتين' in found[0]['ar'] and 'مرة واحدة' in found[0]['ar']
    assert CH.check(raw(600.1, 600.1), [{'name': 'twins', 'of': 'area', 'values': [600.1, 600.1]}]) == []     # two injections that did give it


def test_a_mean_or_rsd_that_does_not_follow_and_a_data_set_used_twice():
    claims = [{'name': 'column 2', 'of': 'result', 'values': [102.91, 103.29, 103.64, 104.07, 104.70, 107.37], 'mean': 103.72, 'rsd': 0.67},
              {'name': 'accuracy', 'of': 'result', 'values': [98.62, 98.49, 100.39], 'mean': 99.16},             # a rounding, not a fault
              {'name': 'repeatability', 'of': 'result', 'values': [98.00, 99.01, 98.57, 96.41, 99.04, 98.69], 'mean': 98.29, 'rsd': 1.01},
              {'name': 'analyst 1', 'of': 'result', 'values': [100.28, 99.82, 99.72]},
              {'name': 'day 1', 'of': 'result', 'values': [100.28, 99.82, 99.72]}]
    found = CH.check({'injections': []}, claims)
    assert [(f['name'], f['kind']) for f in found] == [('column 2', 'mean'), ('column 2', 'rsd'), ('day 1', 'reused')]
    assert '104.33' in found[0]['ar'] and '1.55%' in found[1]['ar'] and '3 قيم' in found[2]['ar']


def test_the_command_line_reads_a_pdf_and_checks(tmp_path, capsys):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    pdf = tmp_path / 'printouts.pdf'
    c = canvas.Canvas(str(pdf), pagesize=A4)
    for i, a in enumerate((500.12345, 501.5)):
        y = 800
        for line in chemstation(i + 1, 'Std', f'01/01/2025 09:0{i}:00', a).splitlines():
            c.setFont('Courier', 7)
            c.drawString(20, y, line)
            y -= 10
        c.showPage()
    c.save()
    if subprocess.run(['pdftotext', '-v'], capture_output=True).returncode not in (0, 99):
        pytest.skip('poppler is not installed here')
    assert CH.main(['read', str(pdf), str(tmp_path / 'p.json')]) == 0
    assert 'حقن: 2' in capsys.readouterr().out
    (tmp_path / 'c.json').write_text(json.dumps([{'name': 'std', 'values': [500.12, 501.55]}]), encoding='utf-8')
    assert CH.main(['check', str(tmp_path / 'p.json'), str(tmp_path / 'c.json')]) == 0
    out = capsys.readouterr().out
    assert '501.55' in out and 'ملاحظات الأرقام: 1' in out


def test_results_computed_again_from_the_injections_and_the_weights():
    p = CH.read_pages([chemstation(1, 'Std 1', '01/01/2025 09:00:00', 100.0), chemstation(2, 'Std 2', '01/01/2025 09:05:00', 101.0),
                       chemstation(3, 'Std 3', '01/01/2025 09:10:00', 99.0), chemstation(4, 'Test 1', '01/01/2025 09:15:00', 98.0),
                       chemstation(5, 'Test 2', '01/01/2025 09:20:00', 102.0)])
    how = {'std': '^Std', 'test': [4, 5], 'std_weight': 10.0, 'test_weight': 10.0, 'purity': 99.5, 'factor': 1}
    assert [round(x, 2) for x in CH.computed(p, how)] == [97.51, 101.49]
    assert CH.check(p, [{'name': 'assay', 'of': 'result', 'values': [97.5, 101.5], 'compute': how}]) == []
    bad = CH.check(p, [{'name': 'assay', 'of': 'result', 'values': [97.5, 103.0], 'compute': how}])
    assert [f['kind'] for f in bad] == ['computed'] and '103.0' in bad[0]['ar'] and '101.49' in bad[0]['ar']
    lost = CH.check(p, [{'name': 'assay', 'of': 'result', 'values': [97.5], 'compute': {**how, 'test': 'no such sample'}}])
    assert lost[0]['kind'] == 'compute' and 'لم تُوجد الحقن' in lost[0]['ar']


def test_a_second_day_injected_on_the_first_day_and_two_analysts_under_one_operator_are_said():
    pages = [chemstation(1, 'Day1 A', '14/06/2025 09:00:00', 600.0), chemstation(2, 'Day1 B', '14/06/2025 09:05:00', 601.0),
             chemstation(3, '2nd Day A', '14/06/2025 17:30:00', 602.0), chemstation(4, '2nd Day B', '15/06/2025 09:00:00', 603.0)]
    p = CH.read_pages(pages)
    assert p['injections'][0]['operator'] == 'SYSTEM'
    claims = [{'name': 'day 1', 'of': 'result', 'values': [100.1, 100.2], 'injections': [1, 2], 'day': 1, 'analyst': 1},
              {'name': 'day 2', 'of': 'result', 'values': [100.3, 100.4], 'injections': '^2nd Day', 'day': 2, 'analyst': 2}]
    found = CH.check(p, claims)
    kinds = [f['kind'] for f in found]
    assert kinds == ['same_day', 'same_operator'] and '14/06/2025' in found[0]['ar'] and 'SYSTEM' in found[1]['ar']
    p2 = CH.read_pages(pages[:2] + [pages[3]])
    assert [f['kind'] for f in CH.check(p2, [claims[0], {**claims[1], 'analyst': 1}])] == []       # another day, one analyst: nothing to say


CHROMELEON = """Injection Details
Injection Name:        {name}                     Run Time (min):      10.00
Vial Number:           RA1                        Injection Volume:    10.00
Injection Type:        Standard                   Channel:             UV_VIS_1
Injection Date/Time:   {when}                     Sample Weight:       1.0000
Operator:              lab user 1

Integration Results
 No.  Peak Name        Retention Time  Area       Height   Relative Area  Relative Height  Amount
                       min             mAU*min    mAU      %              %                n.a.
   1  Analyte Z        4.725           {area}     40.323   100.00         100.00           n.a.
Total:                                 {area}     40.323   100.00         100.00
"""

LABSOLUTIONS = """Sample Name    : {name}
Sample ID      : made-up
Data Filename  : {name}.lcd
Acquired       : {when}
Operator       : analyst A

<Peak Table>
Detector A 214nm
Peak#  Ret. Time   Area      Height   Area%
1      2.686       {area}    45678    100.000
Total              {area}    45678
"""


def test_chromeleon_and_labsolutions_printouts_are_read_too():
    p = CH.read_pages([CHROMELEON.format(name='Std 1', when='16/Oct/25 16:20', area='12.345'),
                       CHROMELEON.format(name='Test 1', when='16/Oct/25 16:40', area='12.111'),
                       LABSOLUTIONS.format(name='Std A', when='6/14/2025 9:51:52 AM', area='606042'),
                       LABSOLUTIONS.format(name='Test A', when='6/14/2025 10:01:52 AM', area='604100')])
    inj = p['injections']
    assert [(x['sample'], x['peaks'][0]['area']) for x in inj] == [('Std 1', 12.345), ('Test 1', 12.111), ('Std A', 606042.0), ('Test A', 604100.0)]
    assert inj[0]['injected'] == '16/Oct/25 16:20' and inj[0]['operator'] == 'lab user 1' and inj[0]['peaks'][0]['rt'] == 4.725
    assert inj[2]['file'] == 'Std A.lcd' and inj[2]['injected'] == '6/14/2025 9:51:52 AM' and inj[2]['operator'] == 'analyst A'
    assert CH.check(p, [{'name': 'areas', 'of': 'area', 'values': [12.345, 606042]}]) == []
    assert not CH.peaks('Total: 12.345 40.323 100.00 100.00') and not CH.peaks('1      2.686       606042    45678    100.000')   # out of their layout


def test_a_table_is_read_by_its_own_header_and_a_row_out_of_line_is_passed_over():
    old = """Sample Name:  Std 2      Injection Date/Time:  17/Oct/25 09:05
Integration Results
 No.  Ret.Time  Peak Name      Height   Area     Rel.Area  Amount  Type
      min                      mAU      mAU*min  %
   1  3.10      Impurity 1     0.812    0.201    1.60      n.a.    BMB
   2  4.73      Analyte Z      40.323   12.345   98.40     n.a.    BMB
   3  5.50      n.a.           0.050    0.010    0.08      n.a.    BMB
 Total:                        41.185   12.556   100.00
"""
    p = CH.peaks(old)                                       # the retention time before the name, the height before the area
    assert p == [{'rt': 3.10, 'area': 0.201, 'height': 0.812, 'name': 'Impurity 1'},
                 {'rt': 4.73, 'area': 12.345, 'height': 40.323, 'name': 'Analyte Z'}, {'rt': 5.50, 'area': 0.010, 'height': 0.050}]
    assert CH.header(old)['sample'] == 'Std 2' and CH.header(old)['injected'] == '17/Oct/25 09:05'
    shimadzu = """<Sample Information>
Sample Name             : Test B
Data File Name          : C:\\Data\\made-up\\Test B.lcd
Date Acquired           : 6/15/2025 8:01:02 AM
Acquired by             : analyst B
<Peak Table>
Detector A Ch1 254nm
Peak#  Ret. Time  Area     Height  Conc.   Unit  Mark  Name
1      2.686      606042   45678   99.876  %           Analyte
2      3.900      701      55      0.124   %     V
Total             606743   45733
"""
    h = CH.header(shimadzu)
    assert (h['file'], h['injected'], h['operator']) == ('Test B.lcd', '6/15/2025 8:01:02 AM', 'analyst B')
    assert CH.peaks(shimadzu) == [{'rt': 2.686, 'area': 606042.0, 'height': 45678.0}, {'rt': 3.9, 'area': 701.0, 'height': 55.0}]
    merged = "Integration Results\n No. Peak Name Retention Time  Area  Height\n   1  Analyte Z  4.725  12.345  40.323\n"
    assert CH.peaks(merged) == []                           # a header whose columns ran together: not read rather than misread
    out_of_line = "Integration Results\n No.  Peak Name  Retention Time  Area  Height\n   1  Analyte Z  4.725  n.a.  40.323\n"
    assert CH.peaks(out_of_line) == []
