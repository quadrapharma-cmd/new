"""Document generation (02-LOGIC §8): .docx from data, PDF via LibreOffice.
Missing required data never becomes a guess: it is returned as request_data."""
from pathlib import Path


def company_document(kind, data, out):
    """Produce a company-level document of the 33-month registration-completion track (TCDC decision 17/09/2026) — the
    Corrective Action Plan (`cap`) or the aggregated product-cancellation letter (`cancellation`). These belong to no CTD
    slot, so they are made here rather than through the dossier-slot generate endpoint. Writes a .docx and returns its
    Path (always .docx; the caller converts to PDF with docx_kit.to_pdf when LibreOffice is present). Missing required
    fields raise MissingData, exactly as the dossier generators do — nothing is guessed."""
    from . import letters
    fn = letters.COMPANY_GEN.get(kind)
    if not fn:
        raise ValueError(f'unknown company document {kind!r} (expected one of {", ".join(sorted(letters.COMPANY_GEN))})')
    out = Path(out)
    docx = out if out.suffix == '.docx' else out.with_suffix('.docx')
    getattr(letters, fn)(data, docx)
    return docx
