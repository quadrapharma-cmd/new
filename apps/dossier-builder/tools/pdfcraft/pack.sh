#!/usr/bin/env bash
# Packs the PdfCraft program build.sh made (vendor/pdfcraft/: the program, its licences and notices, the pinned commit and our
# patches) into prebuilt/pdfcraft-<first 12 of the pin>-<system>-<processor>.tar.xz, with its SHA-256 beside it. That pack is
# committed: a cloud work session's machine takes the program from it (install.sh) and builds nothing — it may not fetch
# PdfCraft's repository, and a build there costs a Rust toolchain, 1.4 GB and its minutes on every new machine.
# Run after build.sh whenever PIN or a patch changes (tests/test_pdfcraft_prebuilt.py fails until the pack is theirs).
# The same folder packs to the same bytes: names sorted, one fixed date, no owner.
#   PDFCRAFT_OUT   the built folder (default vendor/pdfcraft)
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
app="$(cd "$here/../.." && pwd)"
pin="$(tr -d '[:space:]' < "$here/PIN")"
out="${PDFCRAFT_OUT:-$app/vendor/pdfcraft}"
kind="$(uname -s | tr '[:upper:]' '[:lower:]')-$(uname -m)"

test -x "$out/pdfcraft-cli" || { echo "no built PdfCraft in $out: tools/pdfcraft/build.sh first" >&2; exit 1; }
test "$(tr -d '[:space:]' < "$out/PIN")" = "$pin" || { echo "$out is not built from the pinned commit $pin: tools/pdfcraft/build.sh first" >&2; exit 1; }
for p in "$here"/patches/*.patch; do
  [ -e "$p" ] || continue
  cmp -s "$p" "$out/$(basename "$p")" || { echo "$out was built with another $(basename "$p"): tools/pdfcraft/build.sh first" >&2; exit 1; }
done
"$out/pdfcraft-cli" --version >/dev/null

mkdir -p "$here/prebuilt"
pack="$here/prebuilt/pdfcraft-${pin:0:12}-$kind.tar.xz"
tar --sort=name --mtime='2026-01-01 00:00:00Z' --owner=0 --group=0 --numeric-owner \
    -C "$(dirname "$out")" --transform "s,^$(basename "$out"),pdfcraft," -cf - "$(basename "$out")" | xz -9e -T1 > "$pack.part"
mv "$pack.part" "$pack"
(cd "$here/prebuilt" && sha256sum "$(basename "$pack")" > "$(basename "$pack").sha256")
echo "PdfCraft $pin ($kind) → $pack ($(wc -c < "$pack") bytes)"
