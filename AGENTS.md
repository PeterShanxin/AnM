# AGENTS.md

Repo-local guidance for `D:\Repos\AnM`.

## Purpose

- Keep AnM as a small, testable Windows-first desktop app for annotating and merging PDFs.
- Prefer maintainable modules over growing one-off script logic.

## Working Rules

- Keep rerun safety intact. Exclude generated names and the selected `merge-dir` output from folder scans, including dry runs.
- Preserve entry points: installed `anm` (pywebview SPA, default), `anm --tk` (legacy Tk hub), `python -m anm`, and the `annotate_and_merge.py` shim. Full launch matrix lives in `docs/superpowers/specs/2026-05-23-pdf-toolkit-design.md`.
- When changing workflow, build, release, test, or developer setup behavior, actively update this file, `README.md`, and the relevant config or workflow files in the same change.
- When changing CLI behavior, update CLI tests and README examples in the same change.
- Prefer explicit tests for pipeline behavior before adding more UI complexity.
- Keep the PyInstaller GUI hook and the UI bundle check in both local and CI builds.
- Keep Windows packaging first-class, but source installs on non-Windows should fail gracefully rather than crash on startup.

## Implementation Notes

- Shared business logic belongs in `src/anm/pipeline.py`; keep Tk-specific code out of it.
- CLI and GUI must share `src/anm/pipeline.py` behavior instead of duplicating PDF processing logic.
- Keep intermediate names unique within a merge, including case-only filename differences.
- Keep file ordering behavior deterministic and reflected exactly in the GUI list.
- Use repo ignore rules for generated artifacts instead of relying on developers to clean them manually.
- Keep the default GUI output folder derived from included PDFs, while honoring explicit user-selected output folders.

## Writing clarity

Follow [STE-inspired clarity](docs/WRITING_GUIDE.md) for new or changed text and delivery
notes. This project-wide standard applies to human contributors and agents.
