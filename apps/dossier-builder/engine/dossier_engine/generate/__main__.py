"""Standalone generation of the company-level 33-month-track documents (TCDC decision 17/09/2026):

    python -m dossier_engine.generate cap          data.json out.docx
    python -m dossier_engine.generate cancellation data.json out.pdf     # PDF needs LibreOffice

`data.json` is the generator's data object (its fields are in letters.COMPANY_SCHEMAS). These documents belong to no CTD
slot, so they are produced here rather than through the dossier generate endpoint. Missing required fields are printed and
nothing is guessed (exit 3); an unknown kind exits 2."""
import json
import sys
from pathlib import Path

from . import company_document
from .docx_kit import MissingData, find_soffice, to_pdf


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 3:
        print('usage: python -m dossier_engine.generate <cap|cancellation> <data.json> <out.docx|out.pdf>', file=sys.stderr)
        return 2
    kind, data_path, out_path = argv
    try:
        data = json.loads(Path(data_path).read_text(encoding='utf-8'))
    except (OSError, ValueError) as e:
        print(f'could not read {data_path}: {e}', file=sys.stderr)
        return 2
    out = Path(out_path)
    try:
        docx = company_document(kind, data, out.with_suffix('.docx'))
    except MissingData as e:
        print('missing data: ' + ', '.join(e.fields), file=sys.stderr)
        return 3
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 2
    if out.suffix == '.pdf':
        if not find_soffice():
            print('PDF needs LibreOffice (soffice) on PATH; wrote the Word draft instead: ' + str(docx), file=sys.stderr)
            print(str(docx))
            return 0
        print(str(to_pdf(docx, out.parent)))
    else:
        print(str(docx))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
