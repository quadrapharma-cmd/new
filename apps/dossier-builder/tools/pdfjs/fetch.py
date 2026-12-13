"""pdf.js for the tests of the pages that show a PDF (steps/ and sheet/): the two files the script hosts serve to the published
page, kept in web/vendor/pdfjs/ (not in git) so that the tests answer for those hosts without the network. Taken from npm's
pdfjs-dist at the version the pages name, each file checked against its SHA-256 (files already in place are kept). Apache-2.0:
its licence is put beside them.

Usage: python tools/pdfjs/fetch.py [--out FOLDER]
"""
import argparse
import hashlib
import io
import sys
import tarfile
import urllib.request
from pathlib import Path

APP = Path(__file__).resolve().parents[2]
VERSION = '4.10.38'
TARBALL = f'https://registry.npmjs.org/pdfjs-dist/-/pdfjs-dist-{VERSION}.tgz'
FILES = {                                           # name in web/vendor/pdfjs: (member of the package, SHA-256)
    'pdf.min.mjs': ('package/build/pdf.min.mjs', '27fc2a057a00f92a4334ad06e17dbd7259912954e9fb7f76400bcca5fd190a9c'),
    'pdf.worker.min.mjs': ('package/build/pdf.worker.min.mjs', '1baa1844c89c80a5b2797c916e75ab29254be46d8e9cb53cb6364d7aad84be36'),
    'LICENSE.pdf.js.txt': ('package/LICENSE', '0d542e0c8804e39aa7f37eb00da5a762149dc682d7829451287e11b938e94594'),
}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def fetch(out):
    out = Path(out)
    todo = {name for name, (_, want) in FILES.items() if not ((out / name).is_file() and sha256((out / name).read_bytes()) == want)}
    for name in FILES:
        if name not in todo:
            print(f'pdfjs/{name}: in place')
    if not todo:
        return
    with urllib.request.urlopen(TARBALL, timeout=300) as r:
        pack = r.read()
    got = {}
    with tarfile.open(fileobj=io.BytesIO(pack), mode='r:gz') as tar:
        for name in sorted(todo):
            member, want = FILES[name]
            data = tar.extractfile(member).read()
            if sha256(data) != want:
                sys.exit(f'pdfjs/{name}: SHA-256 {sha256(data)} is not the pinned {want} — not used')
            got[name] = data
    out.mkdir(parents=True, exist_ok=True)
    for name, data in got.items():
        (out / name).write_bytes(data)
        print(f'pdfjs/{name}: fetched and checked')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--out', default=str(APP / 'web' / 'vendor' / 'pdfjs'))
    fetch(ap.parse_args().out)
