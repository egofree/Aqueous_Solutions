# SPDX-License-Identifier: CERN-OHL-S-2.0
# Copyright 2026 Mike Matthews.
"""The commit-identity gate (scripts/check_identity.sh) against the bypasses of F-20261129-01 and F-20261129-16.

Each case builds a throwaway repository, commits under chosen identities and runs check_identity in it.
The gate reads the project identity from scripts/commit_identity, as the tests do; no identity is written here.
The gate checks the whole history of the commit it is given, so no local ref (origin/main, a symref, a tag),
replace object or graft can shrink what it reads."""
import os, re, subprocess
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
GATE = os.path.join(HERE, 'check_identity.sh')
WANT = next(l.strip() for l in open(os.path.join(HERE, 'commit_identity'))
            if l.strip() and not l.lstrip().startswith('#'))
NAME, EMAIL = re.fullmatch(r'(.*) <(.*)>', WANT).groups()
BAD = dict(name='Placeholder Dev', email='placeholder@local')     # a neutral wrong identity


def env_for(name=NAME, email=EMAIL, cname=None, cemail=None, home=None):
    e = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    e.update(HOME=home or '/nonexistent', GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
             GIT_AUTHOR_NAME=name, GIT_AUTHOR_EMAIL=email,
             GIT_COMMITTER_NAME=cname if cname is not None else name,
             GIT_COMMITTER_EMAIL=cemail if cemail is not None else email)
    return e


class Repo:
    def __init__(self, path, init=True):
        self.path = str(path)
        os.makedirs(self.path, exist_ok=True)
        if init:
            self.git('init', '-q', '-b', 'main')
        self.git('config', 'user.name', NAME)            # the clone's own identity, as in a real clone
        self.git('config', 'user.email', EMAIL)

    def git(self, *a, env=None):
        return subprocess.run(['git', *a], cwd=self.path, env=env or env_for(), check=True,
                              capture_output=True, text=True).stdout.strip()

    def commit(self, msg, **ident):
        self.git('commit', '-q', '--allow-empty', '-m', msg, env=env_for(**ident))
        return self.git('rev-parse', 'HEAD')

    def publish(self, rev='HEAD'):
        self.git('update-ref', 'refs/remotes/origin/main', rev)

    def gate(self, *args, **ident):
        return subprocess.run(['bash', '-c', '. "$0"; check_identity "$@"', GATE, *args], cwd=self.path,
                              env=env_for(**ident), capture_output=True, text=True)


@pytest.fixture
def repo(tmp_path):
    r = Repo(tmp_path / 'r')
    r.commit('base')
    return r


def passes(r, *args, **ident):
    p = r.gate(*args, **ident)
    return p.returncode == 0, p.stdout + p.stderr


def test_clean_history_without_origin_main(repo):
    repo.commit('work')
    ok, out = passes(repo)
    assert ok, out


def test_clean_history_with_origin_main(repo):
    repo.publish()
    repo.commit('work')
    ok, out = passes(repo)
    assert ok, out


def test_bad_commit_already_on_origin_main_fails(repo):
    # inverted (F-20261129-16): a published commit is still in the history being checked
    repo.commit('old', **BAD)
    repo.publish()
    repo.commit('work')
    ok, out = passes(repo)
    assert not ok, out


@pytest.mark.parametrize('name,email,cname,cemail', [
    # a '|' in the name used to inject fields into a '|'-separated parse
    ('Z|1+z@users.noreply.github.com|Z|1+z@users.noreply.github.com', 'placeholder@local',
     'Z|1+z@users.noreply.github.com|Z|1+z@users.noreply.github.com', 'placeholder@local'),
    ('Placeholder Dev', '1+placeholder@users.noreply.github.com', None, None),   # another account's noreply address
    (NAME, '1+someone@users.noreply.github.com', None, None),         # the owner's name, another address
    ('Someone Else', EMAIL, None, None),                               # the owner's address, another name
    (NAME, EMAIL.split('+', 1)[1], None, None),                        # the old noreply form without the id
    ('Placeholder Dev', 'placeholder@local', None, None),              # a placeholder
    (NAME, EMAIL, 'Placeholder Dev', 'placeholder@local'),             # good author, bad committer
    (NAME, EMAIL, NAME, '1+someone@users.noreply.github.com'),         # committer address only
])
def test_bad_identity_in_history_fails(repo, name, email, cname, cemail):
    repo.publish()
    repo.commit('bad', name=name, email=email, cname=cname, cemail=cemail)
    repo.commit('work')
    ok, out = passes(repo)
    assert not ok, out


def test_bad_commit_in_history_without_origin_main_fails(repo):
    repo.commit('bad', **BAD)
    repo.commit('work')
    ok, out = passes(repo)
    assert not ok, out


def test_bad_commit_behind_a_clean_merge_fails(repo):
    repo.publish()
    base = repo.git('rev-parse', 'HEAD')
    repo.git('checkout', '-q', '-b', 'side')
    repo.commit('bad', **BAD)
    repo.git('checkout', '-q', 'main')
    repo.commit('work')
    repo.git('merge', '-q', '--no-ff', '-m', 'merge', 'side', env=env_for())
    assert repo.git('merge-base', 'HEAD', 'refs/remotes/origin/main') == base
    ok, out = passes(repo)
    assert not ok, out


@pytest.mark.parametrize('override', [
    dict(email='1+someone@users.noreply.github.com'),     # GIT_AUTHOR_EMAIL override at gate time
    dict(cemail='placeholder@local'),                     # GIT_COMMITTER_EMAIL override at gate time
    dict(name='Placeholder Dev'),                         # GIT_AUTHOR_NAME override
])
def test_effective_identity_override_fails(repo, override):
    repo.commit('work')
    ok, out = passes(repo, **override)
    assert not ok, out


def test_configured_placeholder_identity_fails(repo):
    repo.commit('work')
    repo.git('config', 'user.name', BAD['name'])
    repo.git('config', 'user.email', BAD['email'])
    e = env_for()
    for k in ('GIT_AUTHOR_NAME', 'GIT_AUTHOR_EMAIL', 'GIT_COMMITTER_NAME', 'GIT_COMMITTER_EMAIL'):
        e.pop(k)
    p = subprocess.run(['bash', '-c', '. "$0"; check_identity', GATE], cwd=repo.path, env=e,
                       capture_output=True, text=True)
    assert p.returncode != 0, p.stdout


def test_diverged_origin_main_clean_side_passes(repo):
    repo.git('checkout', '-q', '-b', 'other')
    repo.publish(repo.commit('cleanup on main'))
    repo.git('checkout', '-q', 'main')
    repo.commit('work')
    ok, out = passes(repo)
    assert ok, out


def test_diverged_origin_main_bad_commit_on_head_side_fails(repo):
    repo.git('checkout', '-q', '-b', 'other')
    repo.publish(repo.commit('cleanup on main'))
    repo.git('checkout', '-q', 'main')
    repo.commit('bad', **BAD)
    repo.commit('work')
    ok, out = passes(repo)
    assert not ok, out


# The four bypasses of F-20261129-16: each one hid the bad commit from a range-based gate.

def test_bypass_origin_main_set_to_head_fails(repo):
    repo.commit('bad', **BAD)
    repo.commit('work')
    repo.publish('HEAD')                                   # origin/main..HEAD would be empty
    ok, out = passes(repo)
    assert not ok, out


def test_bypass_origin_main_set_to_a_descendant_fails(repo):
    repo.commit('bad', **BAD)
    head = repo.commit('work')
    repo.git('checkout', '-q', '-b', 'ahead')
    repo.publish(repo.commit('later'))                     # origin/main descends from HEAD
    repo.git('checkout', '-q', 'main')
    assert repo.git('rev-parse', 'HEAD') == head
    ok, out = passes(repo)
    assert not ok, out


@pytest.mark.parametrize('kind', ['symref', 'annotated-tag'])
def test_bypass_origin_main_symref_or_tag_fails(repo, kind):
    repo.commit('bad', **BAD)
    repo.commit('work')
    if kind == 'symref':                                   # origin/main follows HEAD's own branch
        repo.git('symbolic-ref', 'refs/remotes/origin/main', 'refs/heads/main')
    else:                                                  # a tag that shadows the name origin/main
        repo.git('tag', '-a', '-m', 'shadow', 'origin/main', 'HEAD')
    ok, out = passes(repo)
    assert not ok, out


def test_bypass_replace_object_fails(repo):
    base = repo.git('rev-parse', 'HEAD')
    bad = repo.commit('bad', **BAD)
    repo.commit('work')
    stand_in = repo.git('commit-tree', '-p', base, '-m', 'stand-in', bad + '^{tree}')   # made by the clean identity
    repo.git('replace', bad, stand_in)
    assert 'placeholder@local' not in repo.git('log', '--format=%ae %ce', 'HEAD')    # the bypass works on plain git log
    ok, out = passes(repo)
    assert not ok, out


def test_bypass_graft_fails(repo):
    repo.commit('bad', **BAD)
    work = repo.commit('work')
    grafts = repo.git('rev-parse', '--git-path', 'info/grafts')
    path = os.path.join(repo.path, grafts)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f:
        f.write(work + '\n')                               # `work` becomes a root commit
    plain = subprocess.run(['git', 'log', '--format=%ae', 'HEAD'], cwd=repo.path, env=env_for(),
                           capture_output=True, text=True).stdout
    if 'placeholder@local' in plain:
        pytest.skip('this git no longer honours info/grafts')
    ok, out = passes(repo)
    assert not ok, out


# The argument, as the pre-push hook passes it: one pushed commit, never a range or an option.

def test_named_commit_history_is_checked(repo):
    repo.git('checkout', '-q', '-b', 'side')
    side = repo.commit('bad', **BAD)
    repo.git('checkout', '-q', 'main')
    repo.commit('work')
    assert passes(repo)[0]
    ok, out = passes(repo, side)
    assert not ok, out


@pytest.mark.parametrize('arg', ['HEAD~1..HEAD', '--since=1.second.ago', 'no-such-ref'])
def test_range_option_or_unknown_argument_fails(repo, arg):
    repo.commit('work')
    ok, out = passes(repo, arg)
    assert not ok, out


def test_shallow_repository_fails(repo, tmp_path):
    repo.commit('work')
    subprocess.run(['git', 'clone', '-q', '--depth', '1', 'file://' + repo.path, str(tmp_path / 's')],
                   env=env_for(), check=True, capture_output=True)
    ok, out = passes(Repo(tmp_path / 's', init=False))
    assert not ok, out
