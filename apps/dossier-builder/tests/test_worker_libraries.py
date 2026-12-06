"""A desk work session installs mac/requirements.txt and the runbook's own pip line (desk/WORKER.md §1), nothing else. 30/11: pypdf
was not in that list; a fresh session stopped at the build of a document he supplied («No module named 'pypdf'») and the full
program's review failed with it — while every test here passed, because this machine has every library. So the desk's own tests
run once more in a Python that cannot import a library outside that list (with what pip brings with it), in the test process
and in every process it starts: a start-up hook (usercustomize, found through PYTHONUSERBASE, which the stages' processes
inherit) refuses the import."""
import importlib.metadata as md
import os
import re
import site
import subprocess
import sys
from pathlib import Path

from packaging.requirements import Requirement

APP = Path(__file__).resolve().parents[1]

HOOK = '''import os, sys, importlib.abc
_real = os.environ.get('WORKER_REAL_USER_SITE')
if _real and _real not in sys.path:                    # this machine's own per-user libraries stay where they were
    _at = next((i for i, p in enumerate(sys.path) if p.endswith(('site-packages', 'dist-packages'))), len(sys.path))
    sys.path.insert(_at, _real)
_BLOCKED = frozenset(os.environ.get('WORKER_BLOCKED', '').split())
class _Block(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if name.split('.')[0] in _BLOCKED:
            raise ModuleNotFoundError(f'No module named {name!r} (a desk work session does not install it)', name=name)
        return None
sys.meta_path.insert(0, _Block())
'''


def norm(name):
    return re.sub(r'[-_.]+', '-', name).lower()


def worker_installs():
    """The distributions a work session has: the list, the runbook's pip line(s), and what each needs (pip installs those too)."""
    want = set()
    for line in (APP / 'mac' / 'requirements.txt').read_text(encoding='utf-8').splitlines():
        line = line.split('#')[0].strip()
        if line:
            want.add(norm(Requirement(line).name))
    runbook = (APP / 'desk' / 'WORKER.md').read_text(encoding='utf-8') + (APP / 'desk' / 'setup.sh').read_text(encoding='utf-8')
    for m in re.finditer(r'pip install ([^`\n]*)', runbook):                     # the runbook's lines and the environment's script
        toks, skip = m.group(1).split(), False
        for t in toks:
            if skip:
                skip = False
            elif t == '-r':
                skip = True
            elif not t.startswith('-') and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._\-\[\]=<>~!,]*', t):
                want.add(norm(Requirement(t).name))
    have, todo = set(), list(want)
    while todo:
        d = todo.pop()
        if d in have:
            continue
        have.add(d)
        try:
            reqs = md.requires(d) or []
        except md.PackageNotFoundError:
            continue
        for r in map(Requirement, reqs):
            if not r.marker or r.marker.evaluate({'extra': ''}):
                todo.append(norm(r.name))
    return want, have


def blocked():
    """The libraries installed here that a work session would not have (the program's own package aside)."""
    _, have = worker_installs()
    return sorted(m for m, ds in md.packages_distributions().items()
                  if not any(norm(d) in have for d in ds) and m not in sys.stdlib_module_names and not m.startswith('_')
                  and m.isidentifier()                  # one an import can name (not a compiled helper such as 08ae…__mypyc)
                  and m not in ('dossier_engine', 'pip', 'setuptools', 'pkg_resources', 'wheel'))   # pip's own: there wherever pip runs


def env_without(tmp_path, names):
    sp = tmp_path / 'ub' / 'lib' / f'python{sys.version_info[0]}.{sys.version_info[1]}' / 'site-packages'
    sp.mkdir(parents=True, exist_ok=True)
    (sp / 'usercustomize.py').write_text(HOOK, encoding='utf-8')
    return {**os.environ, 'PYTHONUSERBASE': str(tmp_path / 'ub'), 'WORKER_REAL_USER_SITE': site.getusersitepackages(),
            'WORKER_BLOCKED': ' '.join(names), 'PYTEST_DISABLE_PLUGIN_AUTOLOAD': '1'}


def test_the_list_and_the_runbook_name_what_the_stages_need():
    want, have = worker_installs()
    assert {'pypdf', 'pikepdf', 'python-docx', 'lxml', 'pillow', 'reportlab', 'fastapi', 'httpx', 'python-multipart'} <= want
    assert 'starlette' in have                                                    # fastapi's own, through pip


def test_the_hook_refuses_in_the_process_and_in_the_processes_it_starts(tmp_path):
    names = blocked()
    assert names, 'nothing installed here is outside the list: the check below would prove nothing'
    one = names[0]
    env = env_without(tmp_path, names)
    child = ('import subprocess, sys, os\n'
             f'try:\n    import {one}\n    print("PARENT-IMPORTED")\nexcept ModuleNotFoundError:\n    print("PARENT-REFUSED")\n'
             f'r = subprocess.run([sys.executable, "-c", "import {one}"], capture_output=True, text=True,\n'
             "                   env={**os.environ, 'PYTHONPATH': 'elsewhere'})\n"     # as the stages call it: their own PYTHONPATH
             'print("CHILD-REFUSED" if "a desk work session does not install it" in r.stderr else "CHILD-IMPORTED")\n'
             'import yaml, pikepdf\nprint("LIST-IMPORTED")\n')
    r = subprocess.run([sys.executable, '-c', child], capture_output=True, text=True, env=env, timeout=120)
    assert r.stdout.split() == ['PARENT-REFUSED', 'CHILD-REFUSED', 'LIST-IMPORTED'], r.stdout + r.stderr


def test_the_desk_runs_with_only_what_a_work_session_installs(tmp_path):
    """The desk's tests (a made-up dossier through every stage, the full program's review, a document he supplies, the package,
    the one model of the dossier) with only the session's libraries. Without pypdf in the list: «No module named 'pypdf'» — 7 failed, 14 errors (30/11)."""
    r = subprocess.run([sys.executable, '-m', 'pytest', '-q', '-x', '-p', 'no:cacheprovider', '--no-header', '-rf',
                        str(APP / 'tests' / 'test_desk_worker.py'), str(APP / 'tests' / 'test_desk_model.py')], cwd=str(APP), capture_output=True, text=True,
                       env=env_without(tmp_path, blocked()), timeout=1800)
    said = r.stdout[-3000:] + r.stderr[-2000:]
    missing = sorted(set(re.findall(r"No module named '([^']+)' \(a desk work session", r.stdout + r.stderr)))
    assert r.returncode == 0, (f'a work session lacks {missing}: add it to mac/requirements.txt (pinned, as here)\n' if missing else '') + said
