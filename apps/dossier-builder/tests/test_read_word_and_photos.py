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
