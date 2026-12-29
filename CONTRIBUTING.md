# Contributing to ResistaMet GUI

Thanks for your interest in improving ResistaMet GUI. This is a small academic/lab software project, so the contribution process is light — but here's what to expect.

## Reporting bugs and requesting features

Open an issue at https://github.com/PEEKPerformer/ResistaMet-GUI/issues. Please use the issue templates if a relevant one exists. For bug reports, the most useful thing you can include is:

- The version, from **Settings ▸ About**
- Operating system
- Keithley model and connection type (GPIB, USB, Prologix)
- The newest log; **Settings ▸ About** says where the logs are
- The exact steps to reproduce, including any settings used

## Asking questions / getting help

For usage questions or clarification, open a GitHub issue tagged as `question`. There is no separate forum or chat — issues are the venue for everything.

## Setting up

```bash
git clone https://github.com/PEEKPerformer/ResistaMet-GUI.git
cd ResistaMet-GUI
python -m venv .venv                      # Python 3.10 to 3.12
.venv/bin/pip install -e ".[dev]"         # on Windows: .venv\Scripts\pip
.venv/bin/pytest tests/                   # no instrument needed
.venv/bin/resistamet-api --simulate --config config.json --no-watchdog   # the backend alone
```

| Folder | What is in it |
|---|---|
| `resistamet_gui/` | The measurement backend (Python): `schema/` settings, `session/` the runs, `api/` HTTP and WebSocket on localhost, `mcp/` for AI agents, `testdefs/` the tests a user can run |
| `desktop/` | The window (Tauri, React). [`desktop/README.md`](desktop/README.md) says how to run and test it |
| `contracts/` | JSON Schemas between the two |
| `tests/` | pytest. `tests/fixtures/` has recordings of real instruments; never change them |
| `docs/` | The documentation |

## Submitting a pull request

1. Fork the repo and create a topic branch off `main`: `git checkout -b fix/whatever-it-is`
2. Make your changes. Keep PRs focused — one logical change per PR is easier to review.
3. Run the test suite locally before pushing:
   ```bash
   pytest tests/ -v                 # the backend
   cd desktop && npm test && npm run e2e    # the window, if you changed it
   ```
4. If you change instrument behavior (SCPI commands, sweep logic, calculations), please test against real hardware if possible. Note in the PR which instrument and firmware you used.
5. If a user will notice the change, say so in `CHANGELOG.md` and in the page of `docs/` that describes it. If a screen looks different, take the pictures again (`npm run docs:pictures` in `desktop/`).
6. Open the PR. CI will run the test suite on Linux and Windows across Python 3.10 to 3.12.

## Code style

- Follow existing patterns in the file you're editing.
- Pure functions for math (see `resistamet_gui/calculations.py`).
- No result is calculated in the window. It shows what the backend reports.
- Add new constants to `resistamet_gui/constants.py`, not inline.
- New tests for new behavior. The bar is "the test would have caught the bug if you'd had it before."
- An expected number needs a source outside the code: a printed table and page, a limit, or arithmetic shown in the test. Copy a table whole.
- After changing a formula, an accuracy table or a configure step, run `python tools/mutation_gate.py`. It plants known mistakes in a copy and fails if the tests miss one; add a row for a new formula.

## Hardware notes

- Many SCPI commands behave differently across Keithley 2400 series variants. If you find a model-specific quirk, document it in `instrument.py` near the relevant call.
- Compliance detection uses the magic number `9.9e37` from Keithley firmware (see `KEITHLEY_COMPLIANCE_MAGIC_NUMBER` in constants).

## Claude Code automation (optional)

If you happen to use [Claude Code](https://docs.claude.com/en/docs/claude-code) when working in this repo, two project-level hooks ship in `.claude/settings.json` and will activate automatically:

- **PreToolUse**: refuses Write/Edit on bench-captured SCPI traces (`tests/fixtures/scpi_traces*`), `_archive/` directories, HDF5 files, and measurement CSVs. Those are immutable artifacts — copy to a new file if you need to evolve them.
- **PostToolUse**: after any edit to `resistamet_gui/*.py`, runs the fast unit-test bundle (`test_calculations`, `test_buffers`, `test_config`, `test_accuracy`, `test_combined_uncertainty`) so regressions surface in the same turn as the edit.

To disable both temporarily, create `.claude/settings.local.json` (already gitignored) with `{"disableAllHooks": true}`. Contributors who don't use Claude Code can ignore this section entirely — the hooks have no effect outside that environment.

## Code of Conduct

This project follows the [Contributor Covenant](CODE_OF_CONDUCT.md). By participating, you agree to abide by it.

## License

Contributions are accepted under the project's existing MIT License. By submitting a PR, you agree your contribution is licensed under the same terms.
