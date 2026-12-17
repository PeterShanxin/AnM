from __future__ import annotations

import argparse
import importlib.metadata
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any, TextIO

from .app_state import collect_pdf_files
from .models import AnnotationOptions, RunOptions

POSITION_CHOICES = (
    "bottom-center",
    "bottom-left",
    "bottom-right",
    "top-center",
    "top-left",
    "top-right",
)


class CliError(RuntimeError):
    """Raised for user-facing CLI failures."""


class AnmArgumentParser(argparse.ArgumentParser):
    def __init__(
        self,
        *args: object,
        stdout: TextIO | None = None,
        stderr: TextIO | None = None,
        **kwargs: object,
    ) -> None:
        super().__init__(*args, **kwargs)
        self.stdout = stdout or sys.stdout
        self.stderr = stderr or sys.stderr

    def _print_message(self, message: str, file: TextIO | None = None) -> None:
        if message:
            if file is None or file is sys.stdout:
                target = self.stdout
            elif file is sys.stderr:
                target = self.stderr
            else:
                target = file
            target.write(message)


def get_version() -> str:
    try:
        return importlib.metadata.version("anm")
    except importlib.metadata.PackageNotFoundError:
        return "0.1.0"


def build_parser(stdout: TextIO | None = None, stderr: TextIO | None = None) -> AnmArgumentParser:
    parser = AnmArgumentParser(
        prog="anm",
        description="Annotate and merge PDFs from the desktop app pipeline.",
        epilog=(
            "Examples:\n"
            "  anm merge .\\a.pdf .\\b.pdf --output .\\output\\merged.pdf\n"
            "  anm merge-dir .\\pdfs --dry-run\n"
            "  anm preview .\\a.pdf --output .\\preview.png\n"
            "  anm info .\\a.pdf --json"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        stdout=stdout,
        stderr=stderr,
    )
    parser.add_argument("--version", action="version", version=f"anm {get_version()}")

    def subparser_factory(*args: object, **kwargs: object) -> AnmArgumentParser:
        return AnmArgumentParser(*args, stdout=stdout, stderr=stderr, **kwargs)

    subparsers = parser.add_subparsers(
        dest="command",
        metavar="command",
        parser_class=subparser_factory,
    )
    command_parsers: dict[str, argparse.ArgumentParser] = {}

    def add_command(name: str, **kwargs: object) -> argparse.ArgumentParser:
        subparser = subparsers.add_parser(
            name,
            formatter_class=argparse.RawDescriptionHelpFormatter,
            **kwargs,
        )
        command_parsers[name] = subparser
        return subparser

    gui = add_command(
        "gui",
        help="open the desktop app",
        description="Open the AnM desktop app.",
        epilog="Examples:\n  anm gui\n  anm",
    )
    gui.set_defaults(handler=handle_gui)

    merge = add_command(
        "merge",
        help="annotate and merge explicit PDFs",
        description="Annotate and merge explicit PDF files in the order provided.",
        epilog=(
            "Examples:\n"
            "  anm merge .\\a.pdf .\\b.pdf --output .\\output\\merged.pdf\n"
            "  anm merge .\\a.pdf --template \"{stem} p{page_number}\" --overwrite"
        ),
    )
    merge.add_argument("pdfs", nargs="+", type=Path, help="PDF files in merge order")
    add_merge_options(merge)
    merge.set_defaults(handler=handle_merge)

    merge_dir = add_command(
        "merge-dir",
        help="collect, annotate, and merge PDFs from a folder",
        description=(
            "Collect PDFs from a folder with natural sorting and generated-output filtering."
        ),
        epilog=(
            "Examples:\n"
            "  anm merge-dir .\\pdfs --output .\\output\\merged.pdf\n"
            "  anm merge-dir .\\pdfs --dry-run --json"
        ),
    )
    merge_dir.add_argument("folder", type=Path, help="Folder containing source PDFs")
    add_merge_options(merge_dir)
    merge_dir.set_defaults(handler=handle_merge_dir)

    preview = add_command(
        "preview",
        help="render first-page annotation preview",
        description="Render a PNG preview of the first page with the selected annotation settings.",
        epilog=(
            "Examples:\n"
            "  anm preview .\\a.pdf --output .\\preview.png\n"
            "  anm preview .\\a.pdf --position bottom-right --opacity 0.8"
        ),
    )
    preview.add_argument("pdf", type=Path, help="PDF to preview")
    preview.add_argument("--output", "-o", required=True, type=Path, help="PNG output path")
    add_annotation_options(preview)
    preview.add_argument("--json", action="store_true", help="print machine-readable JSON")
    preview.set_defaults(handler=handle_preview)

    info = add_command(
        "info",
        help="inspect PDFs",
        description="Show page count, first-page size, file size, and basic metadata.",
        epilog="Examples:\n  anm info .\\a.pdf .\\b.pdf\n  anm info .\\a.pdf --json",
    )
    info.add_argument("pdfs", nargs="+", type=Path, help="PDF files to inspect")
    info.add_argument("--json", action="store_true", help="print machine-readable JSON")
    info.set_defaults(handler=handle_info)

    doctor = add_command(
        "doctor",
        help="check runtime dependencies",
        description="Check Python, PyMuPDF, tkinterdnd2, GUI imports, and install paths.",
        epilog="Examples:\n  anm doctor\n  anm doctor --json",
    )
    doctor.add_argument("--json", action="store_true", help="print machine-readable JSON")
    doctor.set_defaults(handler=handle_doctor)

    split = add_command(
        "split",
        help="split a PDF into multiple files",
        description="Split a PDF by page ranges, every N pages, or each page.",
        epilog=(
            "Examples:\n"
            "  anm split .\\a.pdf --output .\\out\\\n"
            "  anm split .\\a.pdf --pages 1-3,5 --output .\\out\\"
        ),
    )
    split.add_argument("pdf", type=Path, help="PDF to split")
    _split_mode = split.add_mutually_exclusive_group()
    _split_mode.add_argument("--pages", default=None, help="page ranges (e.g. 1-3,5)")
    _split_mode.add_argument("--every", type=int, default=None, help="split every N pages")
    split.add_argument("--output", "-o", required=True, type=Path, help="output directory")
    split.add_argument("--json", action="store_true", help="print machine-readable JSON")
    split.set_defaults(handler=handle_split)

    rotate = add_command(
        "rotate",
        help="rotate pages in a PDF",
        description="Rotate selected pages by 90, 180, or 270 degrees.",
        epilog="Examples:\n  anm rotate .\\a.pdf --angle 90 --output .\\rotated.pdf",
    )
    rotate.add_argument("pdf", type=Path, help="PDF to rotate")
    rotate.add_argument("--angle", type=int, required=True, choices=[90, 180, 270])
    rotate.add_argument("--pages", default="all", help="page selection (default: all)")
    rotate.add_argument("--output", "-o", required=True, type=Path, help="output PDF path")
    rotate.add_argument("--json", action="store_true", help="print machine-readable JSON")
    rotate.set_defaults(handler=handle_rotate)

    reorder = add_command(
        "reorder",
        help="reorder pages in a PDF",
        description="Rearrange pages by specifying new order.",
        epilog="Examples:\n  anm reorder .\\a.pdf --order 3,1,2 --output .\\reordered.pdf",
    )
    reorder.add_argument("pdf", type=Path, help="PDF to reorder")
    reorder.add_argument("--order", required=True, help="comma-separated 1-based page order")
    reorder.add_argument("--output", "-o", required=True, type=Path, help="output PDF path")
    reorder.add_argument("--json", action="store_true", help="print machine-readable JSON")
    reorder.set_defaults(handler=handle_reorder)

    del_pages = add_command(
        "delete-pages",
        help="delete pages from a PDF",
        description="Remove selected pages from a PDF.",
        epilog="Examples:\n  anm delete-pages .\\a.pdf --pages 2,4-6 --output .\\trimmed.pdf",
    )
    del_pages.add_argument("pdf", type=Path, help="PDF to modify")
    del_pages.add_argument("--pages", required=True, help="pages to delete (e.g. 2,4-6)")
    del_pages.add_argument("--output", "-o", required=True, type=Path, help="output PDF path")
    del_pages.add_argument("--json", action="store_true", help="print machine-readable JSON")
    del_pages.set_defaults(handler=handle_delete_pages)

    extract = add_command(
        "extract",
        help="extract pages from a PDF",
        description="Extract selected pages into a new PDF.",
        epilog="Examples:\n  anm extract .\\a.pdf --pages 1,3,7-9 --output .\\extracted.pdf",
    )
    extract.add_argument("pdf", type=Path, help="PDF to extract from")
    extract.add_argument("--pages", required=True, help="pages to extract (e.g. 1,3,7-9)")
    extract.add_argument("--output", "-o", required=True, type=Path, help="output PDF path")
    extract.add_argument("--json", action="store_true", help="print machine-readable JSON")
    extract.set_defaults(handler=handle_extract)

    compress = add_command(
        "compress",
        help="compress a PDF",
        description="Reduce PDF file size via garbage collection and image recompression.",
        epilog="Examples:\n  anm compress .\\a.pdf --quality medium --output .\\compressed.pdf",
    )
    compress.add_argument("pdf", type=Path, help="PDF to compress")
    compress.add_argument("--quality", choices=["high", "medium", "low"], default="medium")
    compress.add_argument("--output", "-o", required=True, type=Path, help="output PDF path")
    compress.add_argument("--json", action="store_true", help="print machine-readable JSON")
    compress.set_defaults(handler=handle_compress)

    to_images = add_command(
        "to-images",
        help="export PDF pages as images",
        description="Convert PDF pages to PNG or JPG images.",
        epilog="Examples:\n  anm to-images .\\a.pdf --format png --dpi 300 --output .\\images\\",
    )
    to_images.add_argument("pdf", type=Path, help="PDF to convert")
    to_images.add_argument("--format", choices=["png", "jpeg"], default="png", help="image format")
    to_images.add_argument(
        "--dpi", type=int, choices=[72, 150, 300],
        default=150, help="resolution",
    )
    to_images.add_argument("--pages", default="all", help="page selection (default: all)")
    to_images.add_argument("--output", "-o", required=True, type=Path, help="output directory")
    to_images.add_argument("--json", action="store_true", help="print machine-readable JSON")
    to_images.set_defaults(handler=handle_to_images)

    from_images = add_command(
        "from-images",
        help="combine images into a PDF",
        description="Create a PDF from PNG, JPG, BMP, or TIFF images.",
        epilog=(
            "Examples:\n"
            "  anm from-images img1.jpg img2.png"
            " --page-size a4 --output .\\album.pdf"
        ),
    )
    from_images.add_argument("images", nargs="+", type=Path, help="image files in order")
    from_images.add_argument("--page-size", choices=["a4", "letter", "fit"], default="a4")
    from_images.add_argument(
        "--orientation", choices=["auto", "portrait", "landscape"],
        default="auto",
    )
    from_images.add_argument("--output", "-o", required=True, type=Path, help="output PDF path")
    from_images.add_argument("--json", action="store_true", help="print machine-readable JSON")
    from_images.set_defaults(handler=handle_from_images)

    watermark = add_command(
        "watermark",
        help="add a text watermark",
        description="Stamp text over PDF pages.",
        epilog=(
            "Examples:\n"
            '  anm watermark .\\a.pdf --text "CONFIDENTIAL"'
            " --opacity 0.3 --output .\\wm.pdf"
        ),
    )
    watermark.add_argument("pdf", type=Path, help="PDF to watermark")
    watermark.add_argument("--text", default="CONFIDENTIAL", help="watermark text")
    watermark.add_argument(
        "--mode", choices=["diagonal", "tiled", "header", "footer"],
        default="diagonal",
    )
    watermark.add_argument("--font-size", type=int, default=48)
    watermark.add_argument("--opacity", type=float, default=0.3)
    watermark.add_argument("--rotation", type=int, default=45)
    watermark.add_argument(
        "--color", choices=["gray", "red", "blue", "black"], default="gray",
        help="watermark text color (default: gray)",
    )
    watermark.add_argument("--pages", default="all", help="page selection (default: all)")
    watermark.add_argument("--output", "-o", required=True, type=Path, help="output PDF path")
    watermark.add_argument("--json", action="store_true", help="print machine-readable JSON")
    watermark.set_defaults(handler=handle_watermark)

    page_numbers = add_command(
        "page-numbers",
        help="add page numbers",
        description="Stamp page numbers on PDF pages.",
        epilog=(
            "Examples:\n"
            '  anm page-numbers .\\a.pdf --format "Page {page} of {total}"'
            " --output .\\numbered.pdf"
        ),
    )
    page_numbers.add_argument("pdf", type=Path, help="PDF to number")
    page_numbers.add_argument("--format", default="Page {page} of {total}", help="number format")
    page_numbers.add_argument("--position", choices=POSITION_CHOICES, default="bottom-center")
    page_numbers.add_argument("--start", type=int, default=1, help="starting page number")
    page_numbers.add_argument("--skip", type=int, default=0, help="skip first N pages")
    page_numbers.add_argument("--font-size", type=int, default=10)
    page_numbers.add_argument("--opacity", type=float, default=0.7)
    page_numbers.add_argument("--output", "-o", required=True, type=Path, help="output PDF path")
    page_numbers.add_argument("--json", action="store_true", help="print machine-readable JSON")
    page_numbers.set_defaults(handler=handle_page_numbers)

    metadata_cmd = add_command(
        "metadata",
        help="read or edit PDF metadata",
        description="Show or set title, author, subject, keywords, creator, producer.",
        epilog=(
            "Examples:\n"
            '  anm metadata .\\a.pdf --show\n'
            '  anm metadata .\\a.pdf --set title="My Doc"'
            ' --set author="Name" --output .\\updated.pdf'
        ),
    )
    metadata_cmd.add_argument(
        "pdf", type=Path, help="PDF to inspect or modify",
    )
    metadata_cmd.add_argument(
        "--show", action="store_true", help="show current metadata",
    )
    metadata_cmd.add_argument(
        "--set", action="append", metavar='KEY=VALUE',
        help="set a metadata field",
    )
    metadata_cmd.add_argument(
        "--output", "-o", type=Path,
        help="output PDF path (required for --set)",
    )
    metadata_cmd.add_argument("--json", action="store_true", help="print machine-readable JSON")
    metadata_cmd.set_defaults(handler=handle_metadata)

    parser.command_parsers = command_parsers  # type: ignore[attr-defined]
    return parser


def add_annotation_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--template", default="{filename}", help="annotation template")
    parser.add_argument("--position", choices=POSITION_CHOICES, default="top-center")
    parser.add_argument("--font-size", type=int, default=12)
    parser.add_argument("--margin", type=int, default=24)
    parser.add_argument("--opacity", type=float, default=0.5, help="annotation box opacity")


def add_merge_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--output", "-o", type=Path, help="merged PDF output path")
    add_annotation_options(parser)
    parser.add_argument("--overwrite", action="store_true", help="overwrite existing output")
    parser.add_argument(
        "--keep-intermediate",
        action="store_true",
        help="keep annotated PDFs under output/annotated",
    )
    parser.add_argument("--open-folder", action="store_true", help="open output folder on success")
    parser.add_argument("--dry-run", action="store_true", help="show plan without writing output")
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON")


def main(
    argv: list[str] | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
    gui_runner: Any | None = None,
) -> int:
    stdout = stdout or sys.stdout
    stderr = stderr or sys.stderr
    args = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser(stdout=stdout, stderr=stderr)

    if not args:
        parser.print_help(stdout)
        return 0

    if args[0] == "help":
        return print_help(parser, args[1:], stdout)

    try:
        namespace = parser.parse_args(args)
    except SystemExit as exc:
        return int(exc.code or 0)

    handler = getattr(namespace, "handler", None)
    if handler is None:
        parser.print_help(stdout)
        return 0

    try:
        return int(handler(namespace, stdout, stderr, gui_runner))
    except KeyboardInterrupt:
        return emit_error(namespace, stdout, stderr, KeyboardInterrupt("Interrupted."), code=130)
    except Exception as exc:
        return emit_error(namespace, stdout, stderr, exc, code=1)


def print_help(parser: AnmArgumentParser, args: list[str], stdout: TextIO) -> int:
    if not args:
        parser.print_help(stdout)
        return 0
    command = args[0]
    command_parsers = getattr(parser, "command_parsers", {})
    subparser = command_parsers.get(command)
    if subparser is None:
        stdout.write(f"Unknown command: {command}\n\n")
        parser.print_help(stdout)
        return 2
    subparser.print_help(stdout)
    return 0


def handle_gui(_args: argparse.Namespace, _stdout: TextIO, _stderr: TextIO, gui_runner: Any) -> int:
    if gui_runner is None:
        from .gui import PDFAnnotatorApp

        app = PDFAnnotatorApp()
        app.mainloop()
        return 0
    return int(gui_runner())


def handle_merge(args: argparse.Namespace, stdout: TextIO, stderr: TextIO, _gui_runner: Any) -> int:
    pdf_paths = validate_pdf_paths(args.pdfs)
    return run_merge_command("merge", pdf_paths, args, stdout, stderr)


def handle_merge_dir(
    args: argparse.Namespace,
    stdout: TextIO,
    stderr: TextIO,
    _gui_runner: Any,
) -> int:
    folder = args.folder.resolve()
    if not folder.is_dir():
        raise FileNotFoundError(f"Folder not found: {folder}")
    pdf_paths = collect_pdf_files(folder)
    if args.output is not None:
        destination = args.output.resolve()
        pdf_paths = [path for path in pdf_paths if path.resolve() != destination]
    if not pdf_paths:
        raise FileNotFoundError(f"No source PDFs found in: {folder}")
    return run_merge_command("merge-dir", pdf_paths, args, stdout, stderr)


def run_merge_command(
    command: str,
    pdf_paths: list[Path],
    args: argparse.Namespace,
    stdout: TextIO,
    stderr: TextIO,
) -> int:
    annotation_options = build_annotation_options(args)
    run_options = build_run_options(args, pdf_paths)
    output_path = resolve_cli_output_path(pdf_paths, args.output)
    warnings: list[str] = []

    if args.dry_run:
        exists = output_path.exists()
        payload = {
            "ok": True,
            "command": command,
            "dry_run": True,
            "inputs": stringify_paths(pdf_paths),
            "output": str(output_path),
            "would_overwrite": exists and args.overwrite,
            "output_exists": exists,
            "warnings": warnings,
        }
        if args.json:
            write_json(stdout, payload)
        else:
            stdout.write("Dry run: no files were written.\n")
            stdout.write(f"Output: {output_path}\n")
            stdout.write("Inputs:\n")
            for index, path in enumerate(pdf_paths, start=1):
                stdout.write(f"  {index}. {path}\n")
            if exists:
                stdout.write(
                    "Output exists and will be overwritten.\n"
                    if args.overwrite
                    else (
                        "Output exists; run without --dry-run would fail "
                        "unless --overwrite is set.\n"
                    )
                )
        return 0

    progress_callback = None if args.json else lambda payload: emit_progress(stderr, payload)
    from .pipeline import open_output_folder, process_pdfs

    result = process_pdfs(
        pdf_paths,
        annotation_options,
        run_options,
        progress_callback=progress_callback,
    )
    if args.open_folder:
        open_output_folder(result.output_dir or result.merged_pdf_path.parent)

    payload = {
        "ok": True,
        "command": command,
        "inputs": stringify_paths(pdf_paths),
        "output": str(result.merged_pdf_path),
        "output_dir": str(result.output_dir) if result.output_dir else None,
        "intermediate": stringify_paths(result.intermediate_paths),
        "warnings": warnings,
    }
    if args.json:
        write_json(stdout, payload)
    else:
        stdout.write(f"Created {result.merged_pdf_path}\n")
    return 0


def handle_preview(
    args: argparse.Namespace,
    stdout: TextIO,
    _stderr: TextIO,
    _gui_runner: Any,
) -> int:
    source = validate_pdf_paths([args.pdf])[0]
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    from .pipeline import render_preview_png

    png_bytes = render_preview_png(source, build_annotation_options(args), scale=1.0)
    output.write_bytes(png_bytes)

    payload = {
        "ok": True,
        "command": "preview",
        "inputs": [str(source)],
        "output": str(output),
        "warnings": [],
    }
    if args.json:
        write_json(stdout, payload)
    else:
        stdout.write(f"Created {output}\n")
    return 0


def handle_info(args: argparse.Namespace, stdout: TextIO, _stderr: TextIO, _gui_runner: Any) -> int:
    pdf_paths = validate_pdf_paths(args.pdfs)
    items = [inspect_pdf(path) for path in pdf_paths]
    payload = {
        "ok": True,
        "command": "info",
        "inputs": stringify_paths(pdf_paths),
        "output": None,
        "items": items,
        "warnings": [],
    }
    if args.json:
        write_json(stdout, payload)
    else:
        for item in items:
            stdout.write(f"{item['path']}\n")
            stdout.write(f"  pages: {item['page_count']}\n")
            stdout.write(f"  first_page: {item['first_page_size']}\n")
            stdout.write(f"  size_bytes: {item['size_bytes']}\n")
            title = item["metadata"].get("title")
            if title:
                stdout.write(f"  title: {title}\n")
    return 0


def handle_doctor(
    args: argparse.Namespace,
    stdout: TextIO,
    _stderr: TextIO,
    _gui_runner: Any,
) -> int:
    checks = doctor_checks()
    ok = all(check["ok"] for check in checks.values())
    payload = {
        "ok": ok,
        "command": "doctor",
        "inputs": [],
        "output": None,
        "checks": checks,
        "warnings": [],
    }
    if args.json:
        write_json(stdout, payload)
    else:
        stdout.write("AnM doctor\n")
        for name, check in checks.items():
            status = "ok" if check["ok"] else "missing"
            detail = check.get("detail") or check.get("version") or check.get("path") or ""
            stdout.write(f"  {name}: {status} {detail}\n")
    return 0 if ok else 1


def handle_split(
    args: argparse.Namespace, stdout: TextIO, stderr: TextIO, _gui_runner: Any
) -> int:
    source = validate_pdf_paths([args.pdf])[0]
    from .tools.split import SplitMode, SplitOptions, split_pdf

    if args.pages:
        options = SplitOptions(mode=SplitMode.RANGES, page_spec=args.pages)
    elif args.every is not None:
        options = SplitOptions(mode=SplitMode.EVERY_N, every_n=args.every)
    else:
        options = SplitOptions(mode=SplitMode.EACH_PAGE)

    result = split_pdf(source, options, output_dir=args.output)

    payload = {
        "ok": True,
        "command": "split",
        "inputs": [str(source)],
        "outputs": stringify_paths(result.output_paths),
        "warnings": [],
    }
    if args.json:
        write_json(stdout, payload)
    else:
        stdout.write(f"Split into {len(result.output_paths)} file(s) in {args.output}\n")
    return 0


def handle_rotate(
    args: argparse.Namespace, stdout: TextIO, stderr: TextIO, _gui_runner: Any
) -> int:
    source = validate_pdf_paths([args.pdf])[0]
    from .tools.rotate import RotateOptions, rotate_pdf

    result = rotate_pdf(
        source,
        RotateOptions(angle=args.angle, page_spec=args.pages),
        output_path=args.output,
    )

    payload = {
        "ok": True,
        "command": "rotate",
        "inputs": [str(source)],
        "output": str(result.output_path),
        "pages_rotated": result.pages_rotated,
        "warnings": [],
    }
    if args.json:
        write_json(stdout, payload)
    else:
        stdout.write(f"Rotated {result.pages_rotated} page(s) → {result.output_path}\n")
    return 0


def handle_reorder(
    args: argparse.Namespace, stdout: TextIO, stderr: TextIO, _gui_runner: Any
) -> int:
    source = validate_pdf_paths([args.pdf])[0]
    from .tools.reorder import ReorderOptions, reorder_pdf

    order = [int(x.strip()) for x in args.order.split(",")]
    result = reorder_pdf(source, ReorderOptions(order=order), output_path=args.output)

    payload = {
        "ok": True,
        "command": "reorder",
        "inputs": [str(source)],
        "output": str(result.output_path),
        "warnings": [],
    }
    if args.json:
        write_json(stdout, payload)
    else:
        stdout.write(f"Reordered → {result.output_path}\n")
    return 0


def handle_delete_pages(
    args: argparse.Namespace, stdout: TextIO, stderr: TextIO, _gui_runner: Any
) -> int:
    source = validate_pdf_paths([args.pdf])[0]
    from .tools.delete_pages import DeletePagesOptions, delete_pages

    result = delete_pages(source, DeletePagesOptions(page_spec=args.pages), output_path=args.output)

    payload = {
        "ok": True,
        "command": "delete-pages",
        "inputs": [str(source)],
        "output": str(result.output_path),
        "pages_removed": result.pages_removed,
        "warnings": [],
    }
    if args.json:
        write_json(stdout, payload)
    else:
        stdout.write(f"Removed {result.pages_removed} page(s) → {result.output_path}\n")
    return 0


def handle_extract(
    args: argparse.Namespace, stdout: TextIO, stderr: TextIO, _gui_runner: Any
) -> int:
    source = validate_pdf_paths([args.pdf])[0]
    from .tools.extract import ExtractOptions, extract_pages

    result = extract_pages(source, ExtractOptions(page_spec=args.pages), output_path=args.output)

    payload = {
        "ok": True,
        "command": "extract",
        "inputs": [str(source)],
        "output": str(result.output_path),
        "pages_extracted": result.pages_extracted,
        "warnings": [],
    }
    if args.json:
        write_json(stdout, payload)
    else:
        stdout.write(f"Extracted {result.pages_extracted} page(s) → {result.output_path}\n")
    return 0


def handle_compress(
    args: argparse.Namespace, stdout: TextIO, stderr: TextIO, _gui_runner: Any
) -> int:
    source = validate_pdf_paths([args.pdf])[0]
    from .tools.compress import CompressOptions, CompressQuality, compress_pdf

    result = compress_pdf(
        source,
        CompressOptions(quality=CompressQuality(args.quality)),
        output_path=args.output,
    )

    orig, comp = result.original_size, result.compressed_size
    if orig and comp < orig:
        pct = (orig - comp) / orig * 100
        delta = f"{pct:.0f}% smaller"
    elif orig and comp > orig:
        pct = (comp - orig) / orig * 100
        delta = f"{pct:.0f}% larger"
    else:
        delta = "same size"
    payload = {
        "ok": True,
        "command": "compress",
        "inputs": [str(source)],
        "output": str(result.output_path),
        "original_size": orig,
        "compressed_size": comp,
        "warnings": [],
    }
    if args.json:
        write_json(stdout, payload)
    else:
        stdout.write(
            f"Compressed → {result.output_path}\n"
            f"  {orig:,} → {comp:,} bytes ({delta})\n"
        )
    return 0


def handle_to_images(
    args: argparse.Namespace, stdout: TextIO, stderr: TextIO, _gui_runner: Any
) -> int:
    source = validate_pdf_paths([args.pdf])[0]
    from .tools.to_images import ImageFormat, ToImagesOptions, pdf_to_images

    result = pdf_to_images(
        source,
        ToImagesOptions(
            fmt=ImageFormat(args.format),
            dpi=args.dpi,
            page_spec=args.pages,
        ),
        output_dir=args.output,
    )

    payload = {
        "ok": True,
        "command": "to-images",
        "inputs": [str(source)],
        "outputs": stringify_paths(result.output_paths),
        "warnings": [],
    }
    if args.json:
        write_json(stdout, payload)
    else:
        stdout.write(f"Exported {len(result.output_paths)} image(s) to {args.output}\n")
    return 0


def handle_from_images(
    args: argparse.Namespace, stdout: TextIO, stderr: TextIO, _gui_runner: Any
) -> int:
    image_paths = [p.resolve() for p in args.images]
    for p in image_paths:
        if not p.is_file():
            raise FileNotFoundError(f"Image not found: {p}")
    from .tools.from_images import FromImagesOptions, Orientation, PageSize, images_to_pdf

    result = images_to_pdf(
        image_paths,
        FromImagesOptions(
            page_size=PageSize(args.page_size),
            orientation=Orientation(args.orientation),
        ),
        output_path=args.output,
    )

    payload = {
        "ok": True,
        "command": "from-images",
        "inputs": [str(p) for p in image_paths],
        "output": str(result.output_path),
        "page_count": result.page_count,
        "warnings": [],
    }
    if args.json:
        write_json(stdout, payload)
    else:
        stdout.write(f"Created {result.page_count}-page PDF → {result.output_path}\n")
    return 0


def handle_watermark(
    args: argparse.Namespace, stdout: TextIO, stderr: TextIO, _gui_runner: Any
) -> int:
    source = validate_pdf_paths([args.pdf])[0]
    from .tools.watermark import WatermarkMode, WatermarkOptions, watermark_pdf

    color_map = {
        "gray": (0.5, 0.5, 0.5),
        "red": (0.8, 0.1, 0.1),
        "blue": (0.1, 0.1, 0.8),
        "black": (0.0, 0.0, 0.0),
    }
    result = watermark_pdf(
        source,
        WatermarkOptions(
            text=args.text,
            font_size=args.font_size,
            opacity=args.opacity,
            rotation=args.rotation,
            mode=WatermarkMode(args.mode),
            color=color_map.get(args.color, (0.5, 0.5, 0.5)),
            page_spec=args.pages,
        ),
        output_path=args.output,
    )

    payload = {
        "ok": True,
        "command": "watermark",
        "inputs": [str(source)],
        "output": str(result.output_path),
        "pages_stamped": result.pages_stamped,
        "warnings": [],
    }
    if args.json:
        write_json(stdout, payload)
    else:
        stdout.write(f"Watermarked {result.pages_stamped} page(s) → {result.output_path}\n")
    return 0


def handle_page_numbers(
    args: argparse.Namespace, stdout: TextIO, stderr: TextIO, _gui_runner: Any
) -> int:
    source = validate_pdf_paths([args.pdf])[0]
    from .tools.page_numbers import PageNumbersOptions, add_page_numbers

    result = add_page_numbers(
        source,
        PageNumbersOptions(
            fmt=args.format,
            position=args.position,
            start_number=args.start,
            skip_first_n=args.skip,
            font_size=args.font_size,
            opacity=args.opacity,
        ),
        output_path=args.output,
    )

    payload = {
        "ok": True,
        "command": "page-numbers",
        "inputs": [str(source)],
        "output": str(result.output_path),
        "pages_numbered": result.pages_numbered,
        "warnings": [],
    }
    if args.json:
        write_json(stdout, payload)
    else:
        stdout.write(f"Numbered {result.pages_numbered} page(s) → {result.output_path}\n")
    return 0


def handle_metadata(
    args: argparse.Namespace, stdout: TextIO, stderr: TextIO, _gui_runner: Any
) -> int:
    source = validate_pdf_paths([args.pdf])[0]
    from .tools.metadata import MetadataOptions, read_metadata, write_metadata

    if args.show and args.set:
        raise CliError("Cannot use both --show and --set")

    if args.show or not args.set:
        meta = read_metadata(source)
        payload = {
            "ok": True,
            "command": "metadata",
            "inputs": [str(source)],
            "output": None,
            "metadata": meta,
            "warnings": [],
        }
        if args.json:
            write_json(stdout, payload)
        else:
            stdout.write(f"{source}\n")
            for k, v in meta.items():
                stdout.write(f"  {k}: {v}\n")
        return 0

    if not args.output:
        raise CliError("--output is required when using --set")
    fields: dict[str, str] = {}
    for pair in args.set:
        if "=" not in pair:
            raise CliError(f"Invalid --set format: '{pair}' (expected KEY=VALUE)")
        k, v = pair.split("=", 1)
        fields[k.strip()] = v.strip()

    result = write_metadata(source, MetadataOptions(fields=fields), output_path=args.output)

    payload = {
        "ok": True,
        "command": "metadata",
        "inputs": [str(source)],
        "output": str(result.output_path),
        "metadata": result.metadata,
        "warnings": [],
    }
    if args.json:
        write_json(stdout, payload)
    else:
        stdout.write(f"Updated metadata → {result.output_path}\n")
    return 0


def build_annotation_options(args: argparse.Namespace) -> AnnotationOptions:
    if args.font_size <= 0:
        raise CliError("--font-size must be greater than 0")
    if args.margin < 0:
        raise CliError("--margin must be 0 or greater")
    if not 0 <= args.opacity <= 1:
        raise CliError("--opacity must be between 0 and 1")
    return AnnotationOptions(
        text_template=args.template.strip(),
        position=args.position,
        font_size=args.font_size,
        margin=args.margin,
        box_opacity=args.opacity,
    )


def build_run_options(args: argparse.Namespace, pdf_paths: list[Path]) -> RunOptions:
    output_path = resolve_cli_output_path(pdf_paths, args.output)
    return RunOptions(
        output_dir=output_path.parent,
        output_filename=output_path.name,
        save_intermediate=args.keep_intermediate,
        open_folder=args.open_folder,
        overwrite=args.overwrite,
    )


def resolve_cli_output_path(pdf_paths: list[Path], output: Path | None) -> Path:
    if output is not None:
        return output.resolve()
    if not pdf_paths:
        return (Path.cwd() / "output" / "annotated-merged.pdf").resolve()
    return (pdf_paths[0].resolve().parent / "output" / "annotated-merged.pdf").resolve()


def validate_pdf_paths(paths: list[Path]) -> list[Path]:
    resolved_paths = [path.resolve() for path in paths]
    for path in resolved_paths:
        if not path.is_file():
            raise FileNotFoundError(f"PDF not found: {path}")
        if path.suffix.casefold() != ".pdf":
            raise CliError(f"Not a PDF file: {path}")
    return resolved_paths


def inspect_pdf(path: Path) -> dict[str, Any]:
    import fitz

    with fitz.open(path) as document:
        first_page_size = None
        if document.page_count:
            rect = document[0].rect
            first_page_size = {"width": round(rect.width, 2), "height": round(rect.height, 2)}
        return {
            "path": str(path.resolve()),
            "page_count": document.page_count,
            "first_page_size": first_page_size,
            "size_bytes": path.stat().st_size,
            "metadata": clean_metadata(document.metadata or {}),
        }


def clean_metadata(metadata: dict[str, Any]) -> dict[str, str]:
    return {key: str(value) for key, value in metadata.items() if value not in (None, "")}


def doctor_checks() -> dict[str, dict[str, object]]:
    checks: dict[str, dict[str, object]] = {
        "python": {
            "ok": True,
            "version": sys.version.split()[0],
            "path": sys.executable,
        },
    }
    try:
        import fitz

        checks["pymupdf"] = {
            "ok": True,
            "version": getattr(fitz, "VersionBind", "unknown"),
            "path": str(Path(fitz.__file__).resolve()) if getattr(fitz, "__file__", None) else None,
        }
    except ImportError as exc:
        checks["pymupdf"] = {"ok": False, "detail": str(exc)}
    checks["tkinterdnd2"] = dependency_check("tkinterdnd2")
    try:
        from .gui import PDFAnnotatorApp  # noqa: F401

        checks["gui_import"] = {"ok": True, "detail": "PDFAnnotatorApp import succeeded"}
    except Exception as exc:  # pragma: no cover - depends on local GUI stack
        checks["gui_import"] = {"ok": False, "detail": str(exc)}
    return checks


def dependency_check(module_name: str) -> dict[str, object]:
    spec = importlib.util.find_spec(module_name)
    if spec is None:
        return {"ok": False, "detail": f"{module_name} is not installed"}
    version = None
    try:
        version = importlib.metadata.version(module_name)
    except importlib.metadata.PackageNotFoundError:
        version = "unknown"
    return {"ok": True, "version": version, "path": spec.origin}


def emit_progress(stderr: TextIO, payload: dict[str, object]) -> None:
    message = payload.get("message")
    if message:
        stderr.write(f"{message}\n")


def emit_error(
    args: argparse.Namespace,
    stdout: TextIO,
    stderr: TextIO,
    exc: BaseException,
    code: int,
) -> int:
    if getattr(args, "json", False):
        write_json(
            stdout,
            {
                "ok": False,
                "error": str(exc),
                "type": type(exc).__name__,
            },
        )
    else:
        stderr.write(f"Error: {exc}\n")
    return code


def write_json(stdout: TextIO, payload: dict[str, Any]) -> None:
    stdout.write(json.dumps(payload, indent=2, sort_keys=True))
    stdout.write("\n")


def stringify_paths(paths: list[Path]) -> list[str]:
    return [str(path.resolve()) for path in paths]
