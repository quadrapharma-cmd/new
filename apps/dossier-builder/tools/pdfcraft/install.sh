#!/usr/bin/env bash
# Puts PdfCraft's command-line program — the program's PDF engine — where the engine finds it (vendor/pdfcraft/, not in git)
# WITHOUT building it: from the pack this repository carries for this kind of machine (prebuilt/, made by pack.sh from
# build.sh's result at the pinned commit, with our patches, its licences and notices). Nothing is fetched.
# Already in place at the pinned commit with today's patches: nothing is done. No pack for this machine or this pin, or the
# packed program does not run here: it says so and leaves what was there — then tools/pdfcraft/build.sh.
#   PDFCRAFT_OUT   where the program goes (default vendor/pdfcraft)
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
app="$(cd "$here/../.." && pwd)"
pin="$(tr -d '[:space:]' < "$here/PIN")"
out="${PDFCRAFT_OUT:-$app/vendor/pdfcraft}"
kind="$(uname -s | tr '[:upper:]' '[:lower:]')-$(uname -m)"
pack="$here/prebuilt/pdfcraft-${pin:0:12}-$kind.tar.xz"

in_place() {
  [ -x "$out/pdfcraft-cli" ] || return 1
  [ "$(tr -d '[:space:]' < "$out/PIN" 2>/dev/null)" = "$pin" ] || return 1
  local p
  for p in "$here"/patches/*.patch; do
    [ -e "$p" ] || continue
    cmp -s "$p" "$out/$(basename "$p")" || return 1
  done
  "$out/pdfcraft-cli" --version >/dev/null 2>&1
}
if in_place; then
  echo "PdfCraft $pin: in place ($out/pdfcraft-cli)"
  exit 0
fi

[ -f "$pack" ] || { echo "no packed PdfCraft for $kind at $pin (tools/pdfcraft/prebuilt/): build it with tools/pdfcraft/build.sh" >&2; exit 1; }
[ -f "$pack.sha256" ] || { echo "$(basename "$pack") has no SHA-256 beside it — not used" >&2; exit 1; }
want="$(cut -d' ' -f1 < "$pack.sha256")"
got="$(sha256sum "$pack" | cut -d' ' -f1)"
[ "$got" = "$want" ] || { echo "$(basename "$pack"): SHA-256 $got is not the recorded $want — not used" >&2; exit 1; }

mkdir -p "$(dirname "$out")"
tmp="$(mktemp -d "$(dirname "$out")/.pdfcraft-install-XXXXXX")"
trap 'rm -rf "$tmp"' EXIT
tar -xJf "$pack" -C "$tmp"
[ "$(tr -d '[:space:]' < "$tmp/pdfcraft/PIN")" = "$pin" ] || { echo "$(basename "$pack") does not hold the pinned commit $pin — not used" >&2; exit 1; }
"$tmp/pdfcraft/pdfcraft-cli" --version >/dev/null 2>&1 \
  || { echo "the packed PdfCraft does not run on this machine ($kind): build it with tools/pdfcraft/build.sh" >&2; exit 1; }
if [ -e "$out" ]; then mv "$out" "$tmp/before"; fi         # what was there leaves with the temporary folder, once the new one stands
mv "$tmp/pdfcraft" "$out"
"$out/pdfcraft-cli" --version
echo "PdfCraft $pin → $out/pdfcraft-cli (from the pack, nothing built)"
