#!/usr/bin/env python3
"""eBOX step by step: his Drive files fetched by their shared link, for the reading (STEPS.md §4).

  python3 steps/drive_link.py <dir> [--for <sheet id>]

The driver (`inputs <dir> plan`) says which of his Drive files are not on this machine yet. A file on Google Drive that is
shared «أي شخص لديه الرابط» is given by its link to anyone who has it, whatever its size, and nothing of it passes through the
conversation: so the link is tried first for every file. A file that is not shared answers with Google's sign-in page: it is
left for his own connector (`inputs <dir> take`, up to 10 MB a file), or said to him in the files tab (share it by link, or
upload it from his computer there).

Each file lands as <dir>/fetch/<file id>.bin only when the transfer ended whole and what came is a file, not a web page; one
that did not come leaves <file id>.nolink, so that `plan` sends it to the connector. Prints one line a file — its id, its size,
what happened — and never a file's name or content. The driver itself reaches no network: this is the one place that does, and
only this host (the environment must allow it; a refusal is said, never gone around)."""
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import driver  # noqa: E402

URL = os.environ.get('EBOX_DRIVE_LINK') or 'https://drive.usercontent.google.com/download?id={id}&export=download&confirm=t'
MOST_SECONDS = 1800


def fetch_one(e, fetch):
    """One file by its link: (True, its size) or (False, why)."""
    part, out, no = fetch / (e['id'] + '.part'), fetch / (e['id'] + '.bin'), fetch / (e['id'] + '.nolink')
    part.unlink(missing_ok=True)
    try:
        p = subprocess.run(['curl', '-sS', '-L', '--fail', '--retry', '3', '--retry-delay', '2', '--max-time', str(MOST_SECONDS), '-o', str(part),
                            URL.format(id=e['id'])], capture_output=True, text=True, timeout=MOST_SECONDS + 60)
        code, said = p.returncode, (p.stderr or '').strip().splitlines()[-1:] or ['']
    except (OSError, subprocess.TimeoutExpired) as err:
        code, said = 1, [type(err).__name__]
    why = None
    if code or not part.is_file():
        why = f'not given by the link (curl {code}: {said[0][:160]})'
    elif driver.looks_html(part, e['name']):
        why = 'not shared by link (a web page came instead of the file)'
    elif not part.stat().st_size and e['size']:
        why = 'empty'
    if why:
        part.unlink(missing_ok=True)
        no.write_text(why + '\n', encoding='utf-8')
        return False, why
    os.replace(part, out)
    no.unlink(missing_ok=True)
    return True, out.stat().st_size


def main(argv):
    words = [a for a in argv if a != '--for']
    sid = argv[argv.index('--for') + 1] if '--for' in argv and argv.index('--for') + 1 < len(argv) else None
    if sid in words:
        words.remove(sid)
    if len(words) != 1:
        print(__doc__)
        return 1
    d = Path(words[0]).resolve()
    run, why = driver.run_for(d, sid)
    if why:
        print(why)
        return 2
    fetch = d / 'fetch'
    fetch.mkdir(parents=True, exist_ok=True)
    todo = [e for e in driver.source_of(run, fetch)[1] if e['via'] == 'drive' and not e.get('refused') and driver.in_fetch(fetch, e)]
    came = 0
    for e in todo:
        ok, what = fetch_one(e, fetch)
        came += ok
        print(e['id'], e['size'], f'arrived: {what} bytes' + ('' if e['size'] in (None, what) else ' (its size changed since it was listed)') if ok else what)
    print(json.dumps({'tried': len(todo), 'arrived': came, 'left': len(todo) - came}))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
