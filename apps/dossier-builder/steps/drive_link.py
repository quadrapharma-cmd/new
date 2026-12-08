#!/usr/bin/env python3
"""eBOX step by step: his Drive files fetched by their shared link, for the reading (STEPS.md §4).

  python3 steps/drive_link.py <dir> [--for <sheet id>] [--reads <scratchpad>/reads] [--gaps]

The driver (`inputs <dir> plan`) says which of his Drive files are not on this machine yet. A file on Google Drive that is
shared «أي شخص لديه الرابط» is given by its link to anyone who has it, whatever its size, and nothing of it passes through the
conversation: so the link is tried first for every file. A file that is not shared answers with Google's sign-in page: it is
left for his own connector (`inputs <dir> take`, up to 10 MB a file), or said to him in the files tab (share it by link, or
upload it from his computer there).

Each file lands as <dir>/fetch/<file id>.bin only when the transfer ended whole and what came is a file, not a web page; one
that did not come leaves <file id>.nolink, so that `plan` sends it to the connector. Prints one line a file — its id, its size,
what happened — and never a file's name or content. The driver itself reaches no network: this is the one place that does, and
only this host (the environment must allow it; a refusal is said, never gone around).

`--reads`: a file a reading of his link already brought to this machine (STEPS.md §8, <reads>/<request id>/fetch/<file id>.bin —
his words of 7/12: «لازم اول قرايه بياناتها تتسجل عندك و تستخدمها طول الرحلة») is taken from there, not downloaded again: the same
Drive file (its id), of the size his Drive lists now, and a file, not a web page. Linked where the disk allows it, else copied.

`--gaps`: the files of the Drive links he gave in the review for what the file lacks (STEPS.md §4b; run document `gap_drive`),
those his last send carried and still to bring, into <dir>/gaps/fetch/<file id>.bin, where `gaps <dir> take` takes them from."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import driver  # noqa: E402

URL = os.environ.get('EBOX_DRIVE_LINK') or 'https://drive.usercontent.google.com/download?id={id}&export=download&confirm=t'
MOST_SECONDS = 1800


def from_reads(e, fetch, reads):
    """One file as a reading of the link brought it: (True, its size) or (False, None) when no reading has it as his Drive lists it."""
    out = fetch / (e['id'] + '.bin')
    for src in sorted(Path(reads).glob('rd-*/fetch/' + e['id'] + '.bin')):
        if not src.is_file() or (e['size'] is not None and src.stat().st_size != e['size']) or driver.looks_html(src, e['name']):
            continue
        part = fetch / (e['id'] + '.part')
        part.unlink(missing_ok=True)
        try:
            os.link(src, part)
        except OSError:
            shutil.copyfile(src, part)
        os.replace(part, out)
        (fetch / (e['id'] + '.nolink')).unlink(missing_ok=True)
        return True, out.stat().st_size
    return False, None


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
    opt = lambda k: argv[argv.index(k) + 1] if k in argv and argv.index(k) + 1 < len(argv) else None      # noqa: E731
    sid, reads, gaps = opt('--for'), opt('--reads'), '--gaps' in argv
    words = [a for i, a in enumerate(argv) if a not in ('--for', '--reads', '--gaps') and (i == 0 or argv[i - 1] not in ('--for', '--reads'))]
    if len(words) != 1 or (reads is not None and not Path(reads).is_dir()):
        print(__doc__)
        return 1
    d = Path(words[0]).resolve()
    run, why = driver.run_for(d, sid)
    if why:
        print(why)
        return 2
    fetch = d / 'gaps' / 'fetch' if gaps else d / 'fetch'
    fetch.mkdir(parents=True, exist_ok=True)
    if gaps:                                            # his send's files of his Drive links in the review, not answered yet
        g = driver.gaps_state(d)
        g['_dir'] = str(d)
        todo, again = [], False
        for e in driver.gap_entries(run).values():
            again = driver.gap_retry(g, e) or again
            if e['via'] == 'drive' and driver.gap_needs(g, e) and driver.in_fetch(fetch, e):
                todo.append(e)
        if again:                                       # listed again since it did not come: tried once for that listing
            driver.gaps_save(d, g)
    else:
        todo = [e for e in driver.source_of(run, fetch)[1] if e['via'] == 'drive' and not e.get('refused') and driver.in_fetch(fetch, e)]
    came = kept = 0
    for e in todo:
        ok, what = from_reads(e, fetch, reads) if reads else (False, None)
        if ok:
            kept += 1
            print(e['id'], e['size'], f'from the reading: {what} bytes')
            continue
        ok, what = fetch_one(e, fetch)
        came += ok
        print(e['id'], e['size'], f'arrived: {what} bytes' + ('' if e['size'] in (None, what) else ' (its size changed since it was listed)') if ok else what)
    print(json.dumps(dict({'tried': len(todo)}, **({'from_reads': kept} if reads else {}), arrived=came, left=len(todo) - came - kept)))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
