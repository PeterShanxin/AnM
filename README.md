# Annotate and Merge PDFs

AnM is a Windows-first desktop PDF toolkit. The primary GUI is an HTML/CSS/JS SPA hosted in a `pywebview` window (Edge WebView2 on Windows); a legacy Tkinter hub stays reachable via `anm --tk` as a fallback. Backed by a testable PyMuPDF pipeline, drag-and-drop workflow, safer output handling, and a reproducible local/CI build.

## What it does

- Drag and drop PDF files or folders into the app.
- Keep a visible merge queue with include or exclude controls.
- Merge included files in the queue's top-to-bottom order; `Move Up` and `Move Down` change that order.
- Add a filename-based annotation to every page.
- Adjust annotation template, position, font size, margin, and box opacity.
- Leave annotation text empty to merge without adding text or a box.
- Preview the current overlay on the first selected PDF.
- Write merged output to `output/annotated-merged.pdf` by default, or choose another output folder.
- Optionally keep intermediate annotated PDFs under `output/annotated/`.
- If input names match, AnM adds a number to each conflicting intermediate
  filename. The merged PDF keeps all pages in queue order.
- Open the output folder automatically after a successful run.

## Safety defaults

- Folder scans skip `annotated-merged.pdf`, `annotatedMerged.pdf` and names that start
  with `annotated_`. The `merge-dir` command also skips its selected output path.
  Keep other custom outputs outside the source folder.
- Temporary working files are created under `output/.tmp/` and removed automatically when intermediate files are not being kept.
- If the merged output already exists, the app asks before overwriting it.
- The GUI output folder defaults to the first included PDF's `output` folder unless you choose another folder.

## Requirements

- Python 3.11+
- Windows is the primary supported desktop target
- Edge WebView2 runtime (ships with Windows 11; auto-installed by recent Windows Updates on 10)
- Tkinter (only needed for the `--tk` fallback hub)

Runtime dependencies:

- `PyMuPDF`
- `pywebview`
- `tkinterdnd2` (legacy hub only)

## Install for development

```powershell
python -m pip install -e ".[dev]"
```

## Run the desktop app

```powershell
.venv\Scripts\anm
```

This opens the pywebview SPA. Alternative entry points (legacy `--tk` hub, `python -m anm`, the `annotate_and_merge.py` shim) are documented in `docs/superpowers/specs/2026-05-23-pdf-toolkit-design.md` under **CLI Summary**.

## CLI for power users and agents

`anm` with no arguments opens the GUI. Add a command to run the CLI:

```powershell
anm --help
anm help merge
anm --version
```

Merge explicit PDFs in the order provided:

```powershell
anm merge .\a.pdf .\b.pdf --output .\output\merged.pdf
anm merge .\east\report.pdf .\west\report.pdf --keep-intermediate
```

Merge all source PDFs in a folder using the same generated-output filtering and natural
sort order as the GUI:

```powershell
anm merge-dir .\pdfs --output .\output\merged.pdf --overwrite
```

If you save the output in the source folder, use the same output path on each
run. Check the input list before you overwrite the previous result:

```powershell
anm merge-dir .\pdfs --output .\pdfs\bundle.pdf --dry-run --overwrite
anm merge-dir .\pdfs --output .\pdfs\bundle.pdf --overwrite
```

Merge without adding an annotation:

```powershell
anm merge .\a.pdf .\b.pdf --template "" --output .\output\merged.pdf
```

Preview the annotation on the first page:

```powershell
anm preview .\a.pdf --output .\preview.png
```

Inspect PDFs or verify the local runtime:

```powershell
anm info .\a.pdf --json
anm doctor
```

Useful merge options:

- `--template`, `--position`, `--font-size`, `--margin`, `--opacity`
- `--overwrite`, `--keep-intermediate`, `--open-folder`
- `--dry-run` to show inputs, output path, and overwrite status without writing files
- `--json` for stable machine-readable output

## Local checks

```powershell
python -m ruff check .
python -m pytest
```

## Build a Windows executable

```powershell
pwsh ./scripts/build_windows.ps1
```

This creates a PyInstaller build under `dist/AnM/`. The build checks that the
bundled HTML, CSS and JavaScript match the source files. To check an existing
build, run `pwsh ./scripts/check_ui_bundle.ps1` from the repository root.

## Project layout

- `src/anm/pipeline.py`: PDF discovery, annotation, merge, preview, cleanup.
- `src/anm/tools/`: pure-function tool backends (split, rotate, reorder, delete, extract, …).
- `src/anm/gui_web/`: primary GUI — pywebview window + HTML/CSS/JS SPA in `assets/`.
- `src/anm/gui/`: legacy Tkinter hub, reachable via `anm --tk`.
- `src/anm/cli.py`: argparse CLI for power users, scripts, and AI agents.
- `src/anm/app_state.py`: queue ordering and generated-file filtering helpers.
- `tests/`: unit, integration, and GUI smoke coverage.

## Screenshots

- Add fresh screenshots or a short GIF here once the upgraded UI is visually finalized.

## Maintenance note

If workflow, build, release, or developer setup behavior changes, update `AGENTS.md`, this README, and the corresponding config or CI files together.

## Writing clarity

Human contributors and agents follow the project-wide
[STE-inspired clarity standard](docs/WRITING_GUIDE.md) for new or changed README,
documentation, help, error and UI text, comments, and delivery notes.
