"""A Word file (or another office file: .doc, .docx, .odt, .rtf, .xls, .xlsx) as PDF, by LibreOffice without a screen — so a paper
that came as Word is counted and read by its pages like any other (readings.py new), cut into its items (place.py), and a document the
program wrote enters the dossier as PDF.

    python3 sheet/topdf.py FILE OUT_DIR"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

OFFICE = {'.doc', '.docx', '.odt', '.rtf', '.xls', '.xlsx', '.ods', '.ppt', '.pptx', '.odp'}


def office():
    return shutil.which('soffice') or shutil.which('libreoffice')


def convert(src, out_dir, timeout=240):
    """The PDF made from `src` in `out_dir` (made if missing); RuntimeError with the reason when it cannot be made."""
    src, out_dir = Path(src), Path(out_dir)
    exe = office()
    if not exe:
        raise RuntimeError('LibreOffice is not installed here, so a Word file cannot be made PDF')
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='lo-profile-') as prof:      # a profile of its own: two conversions never share a lock
        r = subprocess.run([exe, f'-env:UserInstallation=file://{prof}', '--headless', '--convert-to', 'pdf', '--outdir', str(out_dir), str(src)],
                           capture_output=True, text=True, timeout=timeout)
    pdf = out_dir / (src.stem + '.pdf')
    if not pdf.exists() or pdf.stat().st_size == 0:
        raise RuntimeError(f'LibreOffice did not make a PDF of {src.name}: {(r.stderr or r.stdout).strip()[:300]}')
    return pdf


if __name__ == '__main__':
    print(convert(sys.argv[1], sys.argv[2]))
