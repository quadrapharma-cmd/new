#!/bin/bash
# What the program's work needs on a cloud machine beyond the environment's setup script (desk/setup.sh): the unpackers for RAR
# and 7z, the Python packages, the reading models, and PdfCraft — taken from the pack this repository carries
# (tools/pdfcraft/install.sh), never fetched from its repository and never built here. A work session runs this before its
# first dossier work and again after its machine was replaced (steps/STEPS.md §1). Every part is skipped when it is already
# there, so a second run only checks. The last line says what the machine has; exit 1 while something the work needs is
# missing (that line names it). Nothing here stops at the first failure: each part is tried and the end says what is left.
#   desk/equip.sh           what the dossier work needs
#   desk/equip.sh --tests   that, and what only the whole test suite needs (the browser runtime, the RAR samples, pdf.js)
set -u
APP="$(cd "$(dirname "$0")/.." && pwd)"
export DEBIAN_FRONTEND=noninteractive
PIP="python3 -m pip install -q --disable-pip-version-check"
left=""

# 1. System programs (command:package). LibreOffice comes with the machine: checked, not installed here.
need=""
for pair in bsdtar:libarchive-tools 7z:p7zip-full unrar:unrar xmllint:libxml2-utils pdftoppm:poppler-utils gs:ghostscript \
            tesseract:tesseract-ocr; do
  command -v "${pair%%:*}" >/dev/null 2>&1 || need="$need ${pair##*:}"
done
langs="$(tesseract --list-langs 2>&1 || true)"
echo "$langs" | grep -qx ara || need="$need tesseract-ocr-ara"
echo "$langs" | grep -qx eng || need="$need tesseract-ocr-eng"
if [ -n "$need" ]; then
  echo "installing:$need"
  if command -v apt-get >/dev/null 2>&1 && [ "$(id -u)" = 0 ]; then
    log="$(mktemp)"
    # shellcheck disable=SC2086
    { apt-get update -q && apt-get install -y -q $need; } >"$log" 2>&1 || tail -5 "$log"
    rm -f "$log"
  else
    echo "no apt-get as root on this machine"
  fi
fi
for c in bsdtar 7z unrar xmllint pdftoppm gs tesseract soffice; do
  command -v "$c" >/dev/null 2>&1 || left="$left $c"
done

# 2. Python packages: the pinned list when one of its packages is not installed (a fresh machine); then the full program's
#    interface (the review at step 9) and the second reader's runtime.
if ! python3 - "$APP/mac/requirements.txt" <<'EOF'
import re, sys
from importlib import metadata as md
missing = []
for line in open(sys.argv[1], encoding='utf-8'):
    name = re.split(r'[=<>~!\[ ]', line.split('#')[0].strip())[0]
    if name:
        try:
            md.version(name)
        except md.PackageNotFoundError:
            missing.append(name)
sys.exit(1 if missing else 0)
EOF
then
  echo "installing the Python packages of mac/requirements.txt"
  # --ignore-installed: PyYAML and packaging came with the machine from Debian, and pip cannot uninstall them otherwise
  $PIP --ignore-installed -r "$APP/mac/requirements.txt" || left="$left python-packages"
fi
python3 -c "import fastapi, httpx, multipart" 2>/dev/null || $PIP fastapi httpx python-multipart || true
python3 -c "import fastapi, httpx, multipart" 2>/dev/null || left="$left fastapi/httpx/python-multipart"
python3 -c "import numpy, onnxruntime" 2>/dev/null || $PIP onnxruntime || true
python3 -c "import numpy, onnxruntime" 2>/dev/null || left="$left onnxruntime"
command -v ocrmypdf >/dev/null 2>&1 || left="$left ocrmypdf"

# 3. The reading models (pinned releases, each checked against its SHA-256; files in place are kept)
python3 "$APP/tools/ocr/fetch.py" >/dev/null || left="$left reading-models(tools/ocr/fetch.py)"

# 4. PdfCraft, from the pack in this repository
bash "$APP/tools/pdfcraft/install.sh" >/dev/null || left="$left PdfCraft(tools/pdfcraft/install.sh)"

# 4b. With --tests only (the whole test suite on a new machine; no dossier work needs these): the browser edition's runtime with
#     the public RAR samples of the archive tests (web/vendor.sh), and pdf.js for the tests of the pages that show a PDF.
if [ "${1:-}" = "--tests" ]; then
  V="$APP/web/vendor"
  if ! { [ -f "$V/pyodide/pyodide.asm.wasm" ] && [ "$(ls "$V/wheels" 2>/dev/null | wc -l)" -ge 9 ] \
         && [ "$(ls "$V/arch/test" 2>/dev/null | wc -l)" -ge 35 ]; }; then
    echo "fetching the browser runtime and the RAR samples (web/vendor.sh)"
    bash "$APP/web/vendor.sh" >/dev/null 2>&1 || left="$left tests:web/vendor.sh"
  fi
  python3 "$APP/tools/pdfjs/fetch.py" >/dev/null || left="$left tests:pdf.js(tools/pdfjs/fetch.py)"
fi

# 5. What the program itself sees
cd "$APP/engine" || exit 1
EBOX_LEFT="$left" python3 - <<'EOF'
import os, subprocess, sys
left = os.environ.get('EBOX_LEFT', '').split()
try:
    from dossier_engine import archives, paddle_rec, pdfcraft
    exe = pdfcraft.binary()
    ver = subprocess.run([exe, '--version'], capture_output=True, text=True, timeout=60).stdout.split('\n')[0].strip() if exe else None
    info = pdfcraft.ocr_info() or {}
    tools = [name for name, _ in archives.tools()]
    second = paddle_rec.available()
except Exception as e:                                   # a package the engine imports is not there
    print(f'eBOX machine: NOT READY — the engine does not load ({type(e).__name__}: {e})')
    sys.exit(1)
if not exe:
    left.append('PdfCraft')
if info.get('language') != 'ar+en':
    left.append('reading-in-Arabic-and-English')
elif info.get('models') != 'best 4.1.0':
    left.append('the-accurate-reading-models(vendor/tessdata)')
if not second:
    left.append('second-reader')
left += [t for t in ('bsdtar', '7z', 'unrar') if t not in tools and t not in left]
seen = []
left = [x for x in left if not (x in seen or seen.append(x))]
print('eBOX machine: ' + ' · '.join([
    ver or 'no PdfCraft',
    f"reading {info.get('language') or 'none'} ({info.get('version') or 'no tesseract'}, models {info.get('models') or 'none'})",
    'second reader ' + ('yes' if second else 'no'),
    'unpackers ' + (', '.join(tools) or 'none'),
    'ready' if not left else 'NOT READY — missing: ' + ', '.join(left)]))
sys.exit(1 if left else 0)
EOF
