"""The packed PdfCraft the repository carries for the cloud machines (tools/pdfcraft/prebuilt/, made by pack.sh, put in place
by install.sh). A work session's machine may not fetch PdfCraft's repository and should not build it, so the pack must be the
program of today's pin with today's patches — a pin or a patch changed without a new pack fails here, not in his dossier."""
import hashlib
import os
import platform
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[1]
TOOL = APP / 'tools' / 'pdfcraft'
PIN = (TOOL / 'PIN').read_text(encoding='utf-8').strip()
PACKS = sorted((TOOL / 'prebuilt').glob('pdfcraft-*.tar.xz'))
CLOUD = TOOL / 'prebuilt' / f'pdfcraft-{PIN[:12]}-linux-x86_64.tar.xz'
HERE = platform.system() == 'Linux' and platform.machine() == 'x86_64'


def members(pack):
    with tarfile.open(pack, 'r:xz') as tar:
        return {m.name: (tar.extractfile(m).read() if m.isfile() else None) for m in tar.getmembers()}


def test_the_cloud_machines_pack_is_there_for_todays_pin():
    assert CLOUD.is_file(), f'no pack for the pinned commit {PIN}: tools/pdfcraft/build.sh, then tools/pdfcraft/pack.sh'
    assert [p.name for p in PACKS if PIN[:12] not in p.name] == []                    # no pack of an earlier pin is left beside it


@pytest.mark.parametrize('pack', PACKS, ids=lambda p: p.name)
def test_a_pack_is_the_pinned_program_with_todays_patches_and_its_licences(pack):
    want = Path(str(pack) + '.sha256').read_text(encoding='utf-8').split()
    assert want[1] == pack.name
    assert hashlib.sha256(pack.read_bytes()).hexdigest() == want[0]
    got = members(pack)
    assert got['pdfcraft/PIN'].decode().strip() == PIN
    ours = {p.name: p.read_bytes() for p in (TOOL / 'patches').glob('*.patch')}
    assert {n.split('/')[-1]: b for n, b in got.items() if n.endswith('.patch')} == ours        # built with these changes, no other
    for name in ('LICENSE-MIT', 'LICENSE-APACHE', 'NOTICE', 'ATTRIBUTION.md', 'THIRD-PARTY-LICENSES.txt'):
        assert got.get('pdfcraft/' + name), name                                               # its licences travel with it
    assert any(n.startswith('pdfcraft/licenses/') and b for n, b in got.items())
    assert got['pdfcraft/pdfcraft-cli'][:4] in (b'\x7fELF', b'MZ\x90\x00', b'\xcf\xfa\xed\xfe')
    assert all(n == 'pdfcraft' or n.startswith('pdfcraft/') for n in got)                      # nothing lands outside its folder
    with tarfile.open(pack, 'r:xz') as tar:
        assert all(m.isfile() or m.isdir() for m in tar.getmembers())                          # no link of any kind


def run(script, out, tool=TOOL):
    env = dict(os.environ, PDFCRAFT_OUT=str(out))
    return subprocess.run(['bash', str(tool / script)], capture_output=True, text=True, env=env, timeout=300)


@pytest.mark.skipif(not HERE, reason='the pack is for the cloud machines (Linux, x86_64)')
def test_install_puts_the_program_in_place_without_building_and_once(tmp_path):
    out = tmp_path / 'vendor' / 'pdfcraft'
    r = run('install.sh', out)
    assert r.returncode == 0, r.stderr
    assert 'from the pack, nothing built' in r.stdout
    v = subprocess.run([str(out / 'pdfcraft-cli'), '--version'], capture_output=True, text=True, timeout=60)
    assert v.returncode == 0 and v.stdout.startswith('pdfcraft-cli ')
    assert (out / 'PIN').read_text(encoding='utf-8').strip() == PIN and (out / 'LICENSE-APACHE').is_file()
    assert [p.name for p in out.parent.iterdir()] == ['pdfcraft']                              # the temporary folder is gone
    before = (out / 'pdfcraft-cli').stat().st_mtime_ns
    r = run('install.sh', out)
    assert r.returncode == 0 and 'in place' in r.stdout
    assert (out / 'pdfcraft-cli').stat().st_mtime_ns == before                                 # a second run touches nothing


@pytest.mark.skipif(not HERE, reason='the pack is for the cloud machines (Linux, x86_64)')
def test_a_program_of_another_pin_or_another_patch_is_replaced(tmp_path):
    out = tmp_path / 'vendor' / 'pdfcraft'
    assert run('install.sh', out).returncode == 0
    (out / 'PIN').write_text('0' * 40 + '\n', encoding='utf-8')
    r = run('install.sh', out)
    assert r.returncode == 0 and 'from the pack' in r.stdout
    assert (out / 'PIN').read_text(encoding='utf-8').strip() == PIN
    patch = sorted(out.glob('*.patch'))[0]
    patch.write_bytes(patch.read_bytes() + b'\n# another build\n')
    r = run('install.sh', out)
    assert r.returncode == 0 and 'from the pack' in r.stdout
    assert patch.read_bytes() == (TOOL / 'patches' / patch.name).read_bytes()


@pytest.mark.skipif(not HERE, reason='the pack is for the cloud machines (Linux, x86_64)')
def test_a_damaged_pack_is_refused_and_what_was_there_stays(tmp_path):
    tool = tmp_path / 'tools' / 'pdfcraft'
    shutil.copytree(TOOL, tool)
    pack = tool / 'prebuilt' / CLOUD.name
    raw = bytearray(pack.read_bytes())
    raw[len(raw) // 2] ^= 0xFF
    pack.write_bytes(bytes(raw))
    out = tmp_path / 'vendor' / 'pdfcraft'
    out.mkdir(parents=True)
    (out / 'kept.txt').write_text('what was there', encoding='utf-8')
    r = run('install.sh', out, tool)
    assert r.returncode != 0 and 'SHA-256' in r.stderr and 'not used' in r.stderr
    assert [p.name for p in out.iterdir()] == ['kept.txt']
    (tool / 'prebuilt' / (CLOUD.name + '.sha256')).unlink()
    r = run('install.sh', out, tool)
    assert r.returncode != 0 and 'no SHA-256' in r.stderr
    pack.unlink()
    r = run('install.sh', out, tool)
    assert r.returncode != 0 and 'build it with tools/pdfcraft/build.sh' in r.stderr
    assert [p.name for p in out.iterdir()] == ['kept.txt']


@pytest.mark.skipif(not HERE, reason='the pack is for the cloud machines (Linux, x86_64)')
def test_pack_refuses_a_build_that_is_not_todays(tmp_path):
    out = tmp_path / 'vendor' / 'pdfcraft'
    assert run('install.sh', out).returncode == 0
    tool = tmp_path / 'tools' / 'pdfcraft'
    shutil.copytree(TOOL, tool, ignore=shutil.ignore_patterns('prebuilt'))
    (tool / 'PIN').write_text('1' * 40 + '\n', encoding='utf-8')
    r = run('pack.sh', out, tool)
    assert r.returncode != 0 and 'not built from the pinned commit' in r.stderr
    assert not (tool / 'prebuilt').exists()
    (tool / 'PIN').write_text(PIN + '\n', encoding='utf-8')
    first = sorted((tool / 'patches').glob('*.patch'))[0]
    first.write_bytes(first.read_bytes() + b'\n# changed after the build\n')
    r = run('pack.sh', out, tool)
    assert r.returncode != 0 and 'built with another' in r.stderr
    assert not (tool / 'prebuilt').exists()


def code(path):
    """A script's lines without its comments."""
    return '\n'.join(line for line in path.read_text(encoding='utf-8').splitlines() if not line.lstrip().startswith('#'))


def test_a_work_sessions_machine_takes_the_program_from_the_pack_and_builds_nothing():
    equip = code(APP / 'desk' / 'equip.sh')
    assert 'tools/pdfcraft/install.sh' in equip and 'build.sh' not in equip
    for script in (equip, code(TOOL / 'install.sh')):
        assert not any(w in script for w in ('git ', 'curl', 'wget', 'cargo', 'http://', 'https://'))     # nothing fetched, nothing built
    guide = (APP / 'steps' / 'STEPS.md').read_text(encoding='utf-8')
    assert 'desk/equip.sh' in guide                                                                       # the guide sends a session to it
