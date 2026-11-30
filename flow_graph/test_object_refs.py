# SPDX-License-Identifier: MIT
# Copyright 2026 Mike Matthews.
"""The object-reference check (flow_graph/check_object_refs.py) against the failure class
of the 2026-11-29 history rewrite: a revision written into code stopped naming an object
the repository holds, and the code path failed at run time (F-20261130-20,
F-20261130-21, F-20261130-22).

Every case but the last builds a throwaway repository with one real commit and code that
runs git on chosen revisions. The last case runs the check on this repository, which is
the leg check_all.sh runs. The wrong identities below are the neutral placeholders of the
gate tests, never a real address."""
import os
import subprocess

import pytest

from flow_graph import check_object_refs as OR

DEAD = 'deadbeef' * 5                                      # well-formed, names nothing


class Repo:
    """A throwaway repository: one commit (its id is the live reference) plus code files."""

    def __init__(self, path):
        self.path = str(path)
        os.makedirs(self.path, exist_ok=True)
        self.git('init', '-q', '-b', 'main')
        self.git('config', 'user.name', 'Test Writer')
        self.git('config', 'user.email', 'placeholder@local')
        open(os.path.join(self.path, 'seed.txt'), 'w').write('base\n')
        self.git('add', 'seed.txt')
        self.git('commit', '-q', '-m', 'base')
        self.live = self.git('rev-parse', 'HEAD')

    def git(self, *args):
        r = subprocess.run(['git', *args], cwd=self.path, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        return r.stdout.strip()

    def code(self, rel, text):
        with open(os.path.join(self.path, rel), 'w') as f:
            f.write(text)
        self.git('add', rel)


@pytest.fixture
def repo(tmp_path):
    return Repo(tmp_path / 'r')


def test_an_argument_list_literal_that_resolves_is_silent(repo):
    repo.code('run.py', "import subprocess\n"
                        "subprocess.run(['git', 'show', '" + repo.live + ":seed.txt'])\n")
    assert OR.scan(repo.path) == []


def test_a_dead_revision_in_an_argument_list_is_reported(repo):
    repo.code('run.py', "import subprocess\n"
                        "subprocess.run(['git', 'show', '" + DEAD + ":seed.txt'])\n")
    found = OR.scan(repo.path)
    assert len(found) == 1
    rel, line, literal, rev = found[0]
    assert (rel, literal, rev) == ('run.py', DEAD + ':seed.txt', DEAD)
    assert line == 2


def test_a_short_dead_prefix_is_reported(repo):
    dead = '1234567'
    repo.code('run.py', "import subprocess\n"
                        "subprocess.run(['git', 'show', '" + dead + ":seed.txt'])\n")
    assert [f[3] for f in OR.scan(repo.path)] == [dead]


def test_a_shell_string_is_read(repo):
    repo.code('run.py', "import os\n"
                        "os.system('git show " + DEAD + ":seed.txt')\n")
    assert [f[2] for f in OR.scan(repo.path)] == [DEAD + ':seed.txt']


def test_a_shell_script_line_is_read_and_a_comment_is_not(repo):
    repo.code('go.sh', 'git show ' + repo.live + '\n'
                       '# git show ' + DEAD + '\n')
    assert OR.scan(repo.path) == []
    repo.code('go.sh', 'git show ' + repo.live + '\n'
                       'git show ' + DEAD + '\n')
    assert [f[3] for f in OR.scan(repo.path)] == [DEAD]


def test_a_module_level_constant_the_command_builds_on_is_reported(repo):
    repo.code('study.py', 'import subprocess\n'
                          'BASE_REF = "' + DEAD + '"\n'
                          'txt = subprocess.check_output(["git", "show", f"{BASE_REF}:seed.txt"])\n')
    found = OR.scan(repo.path)
    assert len(found) == 1
    assert (found[0][1], found[0][3]) == (2, DEAD)


def test_a_constant_used_by_position_is_reported(repo):
    repo.code('study.py', 'import subprocess\n'
                          'BASE_REF = "' + DEAD + '"\n'
                          'txt = subprocess.check_output(["git", "-C", ".", "show", BASE_REF])\n')
    assert [f[3] for f in OR.scan(repo.path)] == [DEAD]


def test_hex_that_never_reaches_git_is_silent(repo):
    repo.code('fixture.py', "rows = [('docs-authority/LOAD_LIST.md', 'd160aa5', 'current')]\n"
                            "seed = 3141592653589793\n")
    assert OR.scan(repo.path) == []


def test_this_repository_holds_every_reference():
    assert OR.scan() == []
