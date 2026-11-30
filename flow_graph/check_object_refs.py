# SPDX-License-Identifier: MIT
# Copyright 2026 Mike Matthews.
"""Code that runs a git command must name objects this repository still holds.

A revision written into code is a live reference: when the object is gone, the
code path fails at run time (the o2_source regeneration stage, a test, the
study calculators; F-20261130-20, F-20261130-21, F-20261130-22). This scan
finds every such reference in the tracked Python and shell code and verifies
that each one names an object in this repository. A reference that does not
resolve is reported with its file, line and literal.

What the scan counts as a reference:

* a string argument of a git command: an element of an argument list that
  contains the word "git" (subprocess.run, subprocess.check_output and every
  other caller), a shell string that runs git, or a concatenation of those;
* a bare revision ("c4e1818") or a revision with a path
  ("c4e1818:flow_graph/plant_flow_graph.json");
* a name in that argument position that a module-level assignment defines as
  a bare revision (BASE_REF = "c4e1818"), reported at the assignment.

A hex-shaped literal that never reaches a git command - a file-content hash in
a test fixture, a date, a number - is not a reference and is not reported.
Existence is proven with `git cat-file -e`, not `git rev-parse --verify`:
rev-parse accepts a full-length hex id without checking that the object
exists, so it cannot gate this.

    python3 -m flow_graph.check_object_refs      # report dead references; exit 1 if any
"""
import ast
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CODE = ('.py', '.sh')                                   # the file types that can run a git command
HEX = re.compile(r'^[0-9a-f]{7,40}$')                   # a bare revision (a short prefix or a full id)
REV = re.compile(r'^([0-9a-f]{7,40})(?::.*)?$')         # a bare revision or a revision with a path
GIT_ARG = 'git'                                          # the list element that names the command
GIT_LINE = re.compile(r'(?<![\w./-])git\s+[a-z][\w-]*')  # a shell string that runs a git command
WORD = re.compile(r'(?<![\w-])([0-9a-f]{7,40}(?::\S*)?)(?![\w-])')   # a revision token inside a string
SH_COMMENT = re.compile(r'(^|\s)#.*$')                  # a comment in a shell script


def git(*args, cwd=None):
    return subprocess.run(['git', *args], cwd=cwd or ROOT, capture_output=True, text=True)


def tracked(root=None):
    root = root or ROOT
    return [f for f in git('ls-files', cwd=root).stdout.splitlines() if f.endswith(CODE)]


def _symbols(tree):
    """Module-level names a git command can interpolate: NAME = "c4e1818"."""
    out = {}
    for node in tree.body:
        targets, value = [], None
        if isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets, value = [node.target], node.value
        if isinstance(value, ast.Constant) and isinstance(value.value, str) and HEX.match(value.value):
            for t in targets:
                if isinstance(t, ast.Name):
                    out[t.id] = (value.lineno, value.value)
    return out


def _strings(node):
    """Every string constant in an expression, including f-string parts and concatenations."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        yield node.value
    elif isinstance(node, ast.JoinedStr):
        for v in node.values:
            if isinstance(v, ast.Constant):
                yield v.value
    elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        yield from _strings(node.left)
        yield from _strings(node.right)
    elif isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        for el in node.elts:
            yield from _strings(el)


def _runs_git(args):
    """True when an argument of the call names the git command (list element or shell string)."""
    strings = [s for a in args for s in _strings(a)]
    return any(s == GIT_ARG for s in strings) or any(GIT_LINE.search(s) for s in strings)


def _reference(node, symbols):
    """Yield (line, literal) for every revision literal in one argument expression."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        if REV.match(node.value):
            yield node.lineno, node.value
        elif GIT_LINE.search(node.value):
            for m in WORD.finditer(node.value):
                yield node.lineno, m.group(0)
    elif isinstance(node, ast.JoinedStr):
        for v in node.values:
            if isinstance(v, ast.FormattedValue) and isinstance(v.value, ast.Name):
                lit = symbols.get(v.value.id)
                if lit:
                    yield lit                     # report the literal where it is assigned
            else:
                yield from _reference(v, symbols)
    elif isinstance(node, ast.Name):
        lit = symbols.get(node.id)
        if lit:
            yield lit
    elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        yield from _reference(node.left, symbols)
        yield from _reference(node.right, symbols)
    elif isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        for el in node.elts:
            yield from _reference(el, symbols)


def _python_findings(rel, blob):
    try:
        tree = ast.parse(blob)
    except SyntaxError as e:
        return [(rel, e.lineno or 0, f'(the file does not parse: {e.msg})')]
    symbols = _symbols(tree)
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _runs_git(node.args):
            for arg in node.args:
                for line, literal in _reference(arg, symbols):
                    out.append((rel, line, literal))
    return out


def _shell_findings(rel, text):
    out = []
    for i, line in enumerate(text.splitlines(), 1):
        line = SH_COMMENT.sub('', line)
        if GIT_LINE.search(line):
            for m in WORD.finditer(line):
                out.append((rel, i, m.group(0)))
    return out


def scan(root=None):
    """Every dead git-object reference in the tracked code: [(file, line, literal, revision)]."""
    root = os.path.abspath(root or ROOT)
    findings = []
    for rel in tracked(root):
        path = os.path.join(root, rel)
        if not os.path.isfile(path):
            continue
        blob = open(path, 'rb').read()
        if b'git' not in blob:
            continue
        if rel.endswith('.py'):
            findings += _python_findings(rel, blob)
        else:
            findings += _shell_findings(rel, blob.decode('utf-8', 'replace'))
    live = {}
    out = []
    for rel, line, literal in findings:
        m = REV.match(literal)
        rev = m.group(1) if m else literal
        if rev not in live:
            live[rev] = git('cat-file', '-e', rev, cwd=root).returncode == 0
        if not live[rev]:
            out.append((rel, line, literal, rev))
    return sorted(set(out))


def main(argv=None):
    found = scan()
    for rel, line, literal, rev in found:
        print(f'{rel}:{line}: dead git object reference {literal!r} '
              f'({rev} names no object in this repository)')
    if found:
        print(f'object refs: {len(found)} dead reference(s); point them at ids this history holds')
        return 1
    print('object refs: every git revision the code runs on resolves in this repository')
    return 0


if __name__ == '__main__':
    sys.exit(main())
