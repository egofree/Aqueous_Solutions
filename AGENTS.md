# Agent and contributor rules

These rules apply to anyone changing the model, human or automated. They
complement [CONTRIBUTING.md](CONTRIBUTING.md). Follow the plan file. Do not keep
a second list of exceptions.

## Repository roles

- `flow_graph/plant_flow_graph.json` is the sole topology authority.
  `flow_graph/param/drivers.json` holds every input parameter. Registered
  references (`flow_graph/param/refs.py`) and A-M assumptions
  (`docs-authority/assumptions_manual.json`) back both.
- **Generated artifacts are never hand-edited**: duties (`docs-authority/duties/`),
  sizing (`docs-authority/sizing/`), views (`flow_graph/views/`), registers,
  `docs-authority/MODEL_WORKBOOK.xlsx`, P&IDs (`docs-authority/pid/`) and the task
  plan. They regenerate with `python3 -m flow_graph.param.regen`.
- Use paths relative to the repository root in code and documents. Do not commit
  machine-specific paths, credentials, personal data, or tool and session scratch
  files.

## Verification

After any graph, drivers or transfer-function change, run `scripts/check_all.sh` (tests including the 1 % misfit gate, staleness
gates, authority contract, citation check, documentation style check). Before
pushing, run `scripts/check_all.sh --full`, which adds a full regeneration of
the committed tree that must change nothing. The project uses no hosted CI; do
not add workflow files.

All of them must pass before a commit. Each change carries a dated change record in
`notes/` or `docs-authority/notes/`; the task plan's evidence pass reads them.

## Parametric documentation

Documents never hard-code current counts or other over-specific facts that go
stale on the next change: numbers of files, units, sectors, documents, tests,
stale files or commits, repository or LFS sizes, or the current value of a
driver. Name the authority instead (the graph, `drivers.json`, a generated
register, or the command that reports the figure). Generated outputs may state
their own counts, because they regenerate with the model.

Structure stays parametric and scalable. A list that must agree with the graph
(sectors, units, document numbers, ids) is generated from it or checked against
it by a test; it is never kept in step by prose. Enforce an invariant with a
check in `pytest flow_graph/` or the pipeline, not with a sentence. Do not add
fixed limits or fixed numbers to these rules; they would bind later work to
values that are no longer true.

Identifiers are allocated, not chosen. A new page states `Document number:` in
its first lines, taking the next free number from
`python3 docs-authority/_doc_register.py --next AQS-SERIES`; a renumbered page
keeps its old number on a `Former number:` line. `DOC_REGISTER.md` is generated
from those lines. Task, assumption, open-question, unit and stream ids take the
next unused id in their sequence. `flow_graph/test_doc_numbers.py` fails on a
duplicate or a missing number.

## Commit identity

Commit under a real identity. For the project owner's clones this is
`Mike Matthews <4124269+egofree@users.noreply.github.com>`, set in the clone's
own `.git/config` (`git config user.name` and `git config user.email`), not
taken from a machine-wide setting. That identity is pinned, once, in
`scripts/commit_identity`. `scripts/check_all.sh` sources
`scripts/check_identity.sh`, which fails unless the effective author and
committer identities (`git var`, so environment overrides count) equal it
and every commit in the whole history of HEAD carries it, exactly, as author
and committer. Replace objects and grafts are ignored and a shallow clone is
refused. The pre-push hook that `scripts/install_pre_push_hook.sh` installs
runs the same check on every pushed commit, then `scripts/check_all.sh`, then
`git lfs pre-push`. A merge made in the GitHub web interface fails the check;
merge locally. Commits made under earlier placeholder identities were
rewritten to the owner's identity on 2026-11-29.

## Writing style

Write every published page, generator text template, docstring, commit message
and pull request description to `docs-authority/DOC_STYLE.md` (AQS-DOC-002),
distilled from NASA KSC-DF-107 Rev F and the IET guide to technical report
writing. Write for an outside engineer: plain words, the answer first, every
abbreviation defined in `docs-authority/GLOSSARY.md`. Do not put working
jargon from agent sessions, chats or task tracking into published text, and do
not record who asked for a change; state the decision, its reason and its
source. Agent-only instructions stay in this file and `docs-authority/internal/`.

## Environment

- STLs and FreeCAD files are stored with Git LFS. Run `git lfs pull` before CAD
  work.
- Python dependencies are in `requirements.txt`. CadQuery and FreeCAD are only
  needed for the CAD builders; set the `CADQUERY_PYTHON` environment variable if
  CadQuery lives in a separate interpreter.
- `docs-authority/_*.py` are the study calculators and generators (keep the
  naming). Some one-shot historical studies pin a frozen graph by git ref and are
  not part of the regeneration pipeline.

## Concurrency

- When more than one process may write the model at the same time, serialise
  every write to the graph, `drivers.json` or `refs.py` with a lock, for example
  `flock "${AQS_LOCK:-.aqs-design.lock}" <command>`. Writers that skip the lock
  corrupt each other's staged JSON. The lock file is ignored by git.
- If an interrupted session leaves partial work, inventory `git status` and
  finish the work from the script headers and assert messages, which carry the
  design intent. Do not restart the same objective from scratch without checking
  what is already on disk.

## Regenerator

- `flow_graph/param/regen_manifest.json` is the stage graph. `--quick` runs only
  the graph-writing stages (no documents, no receipt) for what-if passes. The
  design check (AQS-QA-002) refreshes on every full run.
- `balance --write` is the proven regime. If the graph hash cycles after a writer
  change, instrument signature hashes across full passes before reverting; a
  quantised threshold flip shows as a two-point cycle.
- Coverage gaps usually hide in a unit-list filter in a generator, not in missing
  data. Extend the generator and rerun it; never hand-edit its output.

## Loop

1. Read the plan. The master task list is `docs-authority/TASK_PLAN.md`
   (AQS-PLAN-007). Engineering limits and holds are in
   `docs-authority/PROJECT_PLAN.md`. The close-out record is
   `docs-authority/internal/MASTER_PLAN.md`. Tick a task only with a cited file, and rerun
   `docs-authority/_task_plan_gen.py`.
2. Read only the authority the active item needs.
3. Do that item. Stay inside what it asks.
4. Prove it. Run the check the plan states for that item. The check is on the
   files, not on the intention.
5. Write the proof back. In the same commit, update the status board and every
   page the change made untrue. A revision note moves with a revision. A drawing
   or derived file that still names an older revision is regenerated or marked.
6. Stop. The item is done when its check passes and the board matches the files.
   If the check cannot pass, record the missing fact on the board and stop.

## Assumptions

Every new assumption gets an entry in `docs-authority/assumptions_manual.json` in
the same commit (value, units, where used, basis, sensitivity, replacing test,
task). Run `docs-authority/_assumptions_register.py`; it regenerates AQS-REG-002
and fails on a bad entry.

## Sizing

Values the parametric model solves (AQS-PAR-001) come from
`flow_graph/param/solver.py` with drivers in `flow_graph/param/drivers.json` and
references in `refs.py`. `python3 -m flow_graph.param.write_graph` writes them to
the graph, and `pytest flow_graph/param/test_param_misfit.py` fails on a misfit
over 1 %. Nothing is fixed arbitrarily. Size every unit, rate and space for the
bounding case from actual need (AQS-ASSAY-001 envelope, AQS-ELEC-007 bounding
load). Constraints exist only to make the parts integrate. When a restriction
blocks a sized design, revise the restriction. Sizing-driven rate and layout
changes are approved by default; each is still documented, propagated to every
affected file, register-tracked, and committed with the checks passing.
Supplier quotations and vendor data are not a design basis.

## Regeneration

After any change to the graph, the drivers or a transfer function, run
`python3 -m flow_graph.param.regen` (AQS-PAR-001). The receipt it writes and the
staleness gates in `docs-authority/_rev_stamp.py` prove the tree is current.

## Self-sustaining plant

The plant produces commodities beyond its internal needs, so it sustains itself
in money as well as in material. Production, power and storage are sized for
internal demand plus a saleable surplus, and every surplus stream has a defined
outlet (product store, export meter). PV is sized at `pv_oversize_factor` (set in `drivers.json`)
times the nameplate that closes the daily balance.

## On-site production and recovery first

The plant makes what it uses on site. It imports nothing except waste and raw
ore; water and air are natural resources. For every element the plant needs,
recover it first from waste and byproduct streams anywhere on the graph; raw ore
at the dock only tops up the shortfall left after recovery, and the code sizes
that top-up. Each transfer function that takes an ore stamps a recovery record on
its unit, and `flow_graph/param/recovery.py` (A-M-423, AQS-PAR-001 section 7.2)
flags any dock ore input above the unrecovered shortfall, any recoverable loss
left unrecovered while ore is taken, and any waste outflow of an ore element that
no record recovers or declares. `pytest flow_graph/param/test_recovery_first.py`
fails on a flag.

## Redundancy

Build redundancy into every energy and life-support system wherever possible
(power, O2, water, CO2 removal, thermal, food, sanitation). A backup that looks
surplus to the daily balance is intentional; do not recommend removing it on
need alone. Size each backup by calculation for a defined outage of the primary
(N+1 or a diverse technology), with the duration from a cited reliability or code
basis (for example NFPA 110 / NFPA 111), and track it in the X-RED tasks.

## Owner decisions

Questions that need the project owner's decision go in
`docs-authority/OPEN_QUESTIONS.md` with the default the work proceeds on. Do not
decide them silently.

## Done

Housekeeping is part of the item, not a later pass. A commit that changes the
work and leaves the board or a contradicted page behind is not done. Do not
bypass hooks or checks, rewrite published history, or force-push.

The plan holds the engineering limits. Read them there when an item touches them.
Do not copy them into this file.
