# SPDX-License-Identifier: CERN-OHL-S-2.0
# Copyright 2026 Mike Matthews.
"""The pre-push hook that scripts/install_pre_push_hook.sh installs (F-20261129-17, F-20261129-18).

A throwaway repository gets copies of the installer and the identity gate, a stub check_all.sh and a stub
git-lfs that records what it was handed; the installed hook then runs on chosen ref lines."""
import os, shutil, subprocess
import pytest
from test_check_identity import Repo, BAD, env_for

HERE = os.path.dirname(os.path.abspath(__file__))
ZERO = '0' * 40


@pytest.fixture
def setup(tmp_path):
    r = Repo(tmp_path / 'r')
    os.makedirs(os.path.join(r.path, 'scripts'))
    for f in ('install_pre_push_hook.sh', 'check_identity.sh', 'commit_identity'):
        shutil.copy(os.path.join(HERE, f), os.path.join(r.path, 'scripts', f))
    stub = os.path.join(r.path, 'scripts', 'check_all.sh')
    with open(stub, 'w') as f:
        f.write('#!/usr/bin/env bash\necho check_all >>"$AQS_HOOK_LOG"\nexit "${AQS_CHECK_ALL_RC:-0}"\n')
    os.chmod(stub, 0o755)
    good = r.commit('good')
    r.git('checkout', '-q', '-b', 'side')
    bad = r.commit('bad', **BAD)
    r.git('checkout', '-q', 'main')
    bindir = tmp_path / 'bin'
    bindir.mkdir()
    lfs = bindir / 'git-lfs'
    lfs.write_text('#!/usr/bin/env bash\n{ echo "lfs $*"; cat; } >>"$AQS_HOOK_LOG"\n')
    lfs.chmod(0o755)
    subprocess.run(['bash', os.path.join(r.path, 'scripts', 'install_pre_push_hook.sh')], cwd=r.path,
                   env=env_for(), check=True, capture_output=True)
    return r, good, bad, str(bindir), str(tmp_path / 'hook.log')


def run_hook(r, bindir, log, lines, check_all_rc=0):
    e = env_for()
    e.update(PATH=bindir + os.pathsep + e['PATH'], AQS_HOOK_LOG=log, AQS_CHECK_ALL_RC=str(check_all_rc))
    open(log, 'w').close()
    hook = os.path.join(r.path, r.git('rev-parse', '--git-path', 'hooks'), 'pre-push')
    p = subprocess.run([hook, 'origin', 'https://example.invalid/repo.git'], cwd=r.path, env=e,
                       input=''.join(lines), capture_output=True, text=True)
    return p, open(log).read()


def test_clean_push_runs_check_all_then_lfs_with_the_same_lines(setup):
    r, good, bad, bindir, log = setup
    lines = [f'refs/heads/main {good} refs/heads/main {ZERO}\n']
    p, seen = run_hook(r, bindir, log, lines)
    assert p.returncode == 0, p.stdout + p.stderr
    assert seen == 'check_all\nlfs pre-push origin https://example.invalid/repo.git\n' + ''.join(lines)


def test_pushed_commit_with_a_bad_identity_stops_the_push(setup):
    r, good, bad, bindir, log = setup              # HEAD (main) is clean; only the pushed side commit is not
    p, seen = run_hook(r, bindir, log, [f'refs/heads/main {good} refs/heads/main {ZERO}\n',
                                        f'refs/heads/side {bad} refs/heads/side {ZERO}\n'])
    assert p.returncode != 0
    assert 'lfs' not in seen and 'check_all' not in seen


def test_deletion_is_skipped(setup):
    r, good, bad, bindir, log = setup
    p, seen = run_hook(r, bindir, log, [f'(delete) {ZERO} refs/heads/side {bad}\n'])
    assert p.returncode == 0, p.stdout + p.stderr
    assert seen.startswith('check_all\nlfs pre-push')


def test_failing_check_all_stops_the_push_before_lfs(setup):
    r, good, bad, bindir, log = setup
    p, seen = run_hook(r, bindir, log, [f'refs/heads/main {good} refs/heads/main {ZERO}\n'], check_all_rc=1)
    assert p.returncode != 0
    assert 'lfs' not in seen
