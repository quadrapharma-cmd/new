"""His dossier of 29/11 came as PDFs with Word files and a photo beside them: validation protocols and two letters sent only as
Word, and a certificate photographed. The read stage set every Word file aside when PDFs came with it (it compared them with the
PDFs, taking each for a second copy) and did not read the photo at all: the work session converted them by hand before reading.
Now a Word file whose words the PDFs do not hold, and a photo (upright by its EXIF), are read as pages in their place among the
files; a Word file the PDFs hold stays aside as before. Made-up files."""
import json
import shutil
import sys
from pathlib import Path

import pikepdf
import pytest
from fixtures_pdf import make_pdf_lines
from PIL import Image, ImageDraw

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / 'engine'))

from dossier_engine.combined import read  # noqa: E402
from dossier_engine.combined.common import Work  # noqa: E402

pytestmark = pytest.mark.skipif(not shutil.which('soffice') and not shutil.which('libreoffice'), reason='LibreOffice is missing')
sys.path.insert(0, str(APP / 'steps'))
import driver  # noqa: E402 — what the files tab and step 1 say of each file

HELD = ['Module 1 administrative information for the example product',
        'Each tablet contains examplol five hundred milligrams as the active substance',
        'The carton holds thirty tablets in two blisters of fifteen tablets each']


def rtf(lines):
    return '{\\rtf1\\ansi\\deff0{\\fonttbl{\\f0 Arial;}}\\f0\\fs22 ' + '\\par '.join(lines) + '\\par}'


def test_a_word_file_the_pdfs_lack_and_a_photo_are_read_as_pages(tmp_path):
    src = tmp_path / 'received'
    src.mkdir()
    make_pdf_lines(src / '1 dossier.pdf', HELD + ['Module 3 quality: the specification of the example product follows'], 'Dossier')
    (src / '2 the same module 1.doc').write_text(rtf(HELD), encoding='ascii')              # an RTF named «.doc», in the PDF
    (src / '3 validation protocol.rtf').write_text(rtf(['Validation protocol of the assay of the example substance',
                                                        'Linearity is shown over five levels from fifty to one hundred fifty percent',
                                                        'Accuracy is shown by recovery at three levels in triplicate']), encoding='ascii')
    im = Image.new('RGB', (400, 200), 'white')                                               # a phone photo held sideways
    ImageDraw.Draw(im).text((20, 90), 'CERTIFICATE OF ANALYSIS', fill='black')
    exif = Image.Exif()
    exif[0x0112] = 6                                                                         # «rotate 90° to show upright»
    im.save(src / '4 certificate photo.jpg', exif=exif)
    w = Work(tmp_path / 'work')
    out = read.run(src, w)
    files = {f['name']: f for f in json.loads((w.root / 'read' / 'files.json').read_text(encoding='utf-8'))}
    held, word, photo = files['2 the same module 1.doc'], files['3 validation protocol.rtf'], files['4 certificate photo.jpg']
    assert held['kind'] == 'rtf' and held['aside'] is True and 'pages' not in held                      # a second copy: aside
    assert word['kind'] == 'pdf' and word['received_as'] == 'word' and word['pages'] >= 1 and word['source'].endswith('.rtf')
    assert photo['kind'] == 'pdf' and photo['received_as'] == 'image' and photo['pages'] == 1
    assert files['1 dossier.pdf']['from'] == 1 < word['from'] < photo['from']                            # in their place
    assert out['pages'] == files['1 dossier.pdf']['pages'] + word['pages'] + photo['pages']
    text = (w.root / 'read' / 'text.txt').read_text(encoding='utf-8').split('\f')
    assert 'Linearity is shown' in text[word['from'] - 1]                                                 # its words, readable
    with pikepdf.open(photo['path']) as pdf:                                                              # upright: taller than wide
        box = pdf.pages[0].mediabox
        assert float(box[3]) - float(box[1]) > float(box[2]) - float(box[0])
    from dossier_engine.combined.report import received_row                                               # section 2 says it
    assert received_row(word)[1] == 'Word، حُوِّل إلى PDF' and 'في موضعه' in received_row(word)[4]
    assert received_row(photo)[1] == 'صورة، حُوِّلت إلى PDF' and 'صورة مستند' in received_row(photo)[4]
    assert received_row(held)[4].startswith('حُفظ جانبًا باسم')


def test_a_word_file_that_crashes_libreoffice_does_not_stop_the_next(tmp_path, monkeypatch):
    """His Wouncure files of 13/12: LibreOffice crashed on one Word file (signal 6), its copy stayed in the one folder every
    conversion shared, and all 38 Word files after it were said «could not be made PDF» («Directory not empty») though
    LibreOffice had made each. Now the crash is said of that file alone, and nothing of it is left behind. Made-up files."""
    src = tmp_path / 'received'
    src.mkdir()
    make_pdf_lines(src / '1 dossier.pdf', HELD, 'Dossier')
    (src / '2 crashes.rtf').write_text(rtf(['A guideline LibreOffice cannot open in this made-up test']), encoding='ascii')
    (src / '3 next.rtf').write_text(rtf(['Process validation report of the example product, three consecutive batches',
                                         'Every result met its acceptance criterion at each sampling point']), encoding='ascii')
    real = read.soffice_pdf

    def crashing(f, outdir, timeout=600):
        if Path(f).stem == '2 crashes':                   # what the real crash leaves where LibreOffice writes, then the error
            (Path(outdir) / f'.~lock.{Path(f).stem}.pdf#').write_text('lock', encoding='ascii')
            (Path(outdir) / 'lu12345abc.tmp').write_bytes(b'\0' * 10)
            raise read.subprocess.CalledProcessError(134, ['soffice'])
        return real(f, outdir, timeout=timeout)
    monkeypatch.setattr(read, 'soffice_pdf', crashing)
    w = Work(tmp_path / 'work')
    read.run(src, w)
    files = {f['name']: f for f in json.loads((w.root / 'read' / 'files.json').read_text(encoding='utf-8'))}
    crashed, nxt = files['2 crashes.rtf'], files['3 next.rtf']
    assert '134' in crashed['convert_error'] and 'pages' not in crashed
    assert nxt['received_as'] == 'word' and nxt['pages'] >= 1 and 'convert_error' not in nxt                # read, as it should
    text = (w.root / 'read' / 'text.txt').read_text(encoding='utf-8').split('\f')
    assert 'three consecutive batches' in text[nxt['from'] - 1]
    left = sorted(p.relative_to(w.root / 'read' / 'word').as_posix() for p in (w.root / 'read' / 'word').rglob('*') if p.is_file())
    assert left == [Path(nxt['path']).relative_to(w.root / 'read' / 'word').as_posix()]                      # no copy, lock or temp
    assert driver.read_state(crashed, True) == {'state': 'unread', 'note': 'تعذّر تحويله إلى PDF: قدّمه بصيغة PDF.'}


def test_two_word_files_of_one_name_in_two_folders_are_both_read(tmp_path):
    """His Wouncure folders held «Glycine.docx» twice, different files in two folders: both were made «Glycine.pdf» in one
    folder, so the second took the first's place and one was never read. Now each is made PDF in a folder of its own. Made-up."""
    src = tmp_path / 'received'
    (src / 'A supplier').mkdir(parents=True)
    (src / 'B supplier').mkdir()
    make_pdf_lines(src / '1 dossier.pdf', HELD, 'Dossier')
    (src / 'A supplier' / 'Glycine.rtf').write_text(rtf(['Certificate of analysis of glycine from the first made-up supplier',
                                                          'Assay ninety nine point eight percent on the dried basis']), encoding='ascii')
    (src / 'B supplier' / 'Glycine.rtf').write_text(rtf(['Specification of glycine from the second made-up supplier',
                                                          'Loss on drying not more than zero point two percent']), encoding='ascii')
    w = Work(tmp_path / 'work')
    read.run(src, w)
    files = json.loads((w.root / 'read' / 'files.json').read_text(encoding='utf-8'))
    a, b = [f for f in files if f['name'] == 'Glycine.rtf']
    assert a['received_as'] == b['received_as'] == 'word' and a['path'] != b['path']
    assert Path(a['source']).parent.name == 'A supplier' and Path(b['source']).parent.name == 'B supplier'
    text = (w.root / 'read' / 'text.txt').read_text(encoding='utf-8').split('\f')
    assert 'first made-up supplier' in text[a['from'] - 1] and 'second made-up supplier' in text[b['from'] - 1]


def test_the_files_a_computer_leaves_in_folders_are_set_aside_unread(tmp_path, monkeypatch):
    """His Wouncure folders held 29 Thumbs.db: an OLE file like an old Word file, so each was taken for one, sent to LibreOffice
    and said «could not be made PDF: give it as PDF» or «a Word copy of a part of the PDF». A Mac's .DS_Store, an Office lock
    «~$…», a desktop.ini: the same. Now each is set aside as the computer's own file, never converted nor asked for. Made-up."""
    src = tmp_path / 'received'
    (src / 'Module 3' / '__MACOSX').mkdir(parents=True)
    make_pdf_lines(src / '1 dossier.pdf', HELD, 'Dossier')
    (src / 'Module 3' / 'Thumbs.db').write_bytes(bytes.fromhex('D0CF11E0A1B11AE1') + b'\0' * 1528)          # an OLE header
    (src / '.DS_Store').write_bytes(b'\0\0\0\1Bud1' + b'\0' * 100)
    (src / '~$draft letter.docx').write_bytes(b'\x08Made-up' + b'\0' * 150)
    (src / 'Module 3' / 'desktop.ini').write_text('[.ShellClassInfo]\r\n', encoding='ascii')
    (src / 'Module 3' / '__MACOSX' / '._1 dossier.pdf').write_bytes(b'\0\5\26\7' + b'\0' * 60)
    sent = []
    real = read.soffice_pdf
    monkeypatch.setattr(read, 'soffice_pdf', lambda f, outdir, timeout=600: sent.append(Path(f).name) or real(f, outdir, timeout))
    w = Work(tmp_path / 'work')
    out = read.run(src, w)
    files = {f['name']: f for f in json.loads((w.root / 'read' / 'files.json').read_text(encoding='utf-8'))}
    names = ['Thumbs.db', '.DS_Store', '~$draft letter.docx', 'desktop.ini', '._1 dossier.pdf']
    assert sent == [] and out['pages'] == files['1 dossier.pdf']['pages']
    for n in names:
        f = files[n]
        assert f['system'] is True and f['kind'] == 'other' and 'pages' not in f and 'convert_error' not in f and 'aside' not in f
    st = driver.read_state(files['Thumbs.db'], True)
    assert st['state'] == 'aside' and st['note'].startswith('ملف نظام يُنشئه الحاسوب')
    v = driver.v_read(w.root)
    assert not [a for a in v['alerts'] if a['tone'] == 'warn']                                             # nothing asked of him
    rows = {r[0]: r for r in v['tables'][0]['rows']}
    assert all(rows[n][1] == 'ملف نظام' and rows[n][5].startswith('ملف نظام') for n in names)
    from dossier_engine.combined.report import received_row
    assert received_row(files['Thumbs.db'])[1] == 'ملف نظام' and received_row(files['Thumbs.db'])[4].endswith('ولم يُقرأ')
