#!/usr/bin/env python3
import argparse
import getpass
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from escpos.printer import File


def run(cmd):
    print("[RUN]", " ".join(cmd))
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if result.returncode != 0:
        if result.stdout:
            print(result.stdout)
        if result.stderr:
            print(result.stderr, file=sys.stderr)
        raise RuntimeError(f"Command failed: {' '.join(cmd)}")
    return result


def check_dependency(name):
    if shutil.which(name) is None:
        raise RuntimeError(f"Missing required command: {name}")


def build_pdf(html_file: Path, pdf_file: Path, page_width_mm: int, page_height_mm: int):
    run([
        "wkhtmltopdf",
        "--encoding", "utf-8",
        "--page-width", f"{page_width_mm}mm",
        "--page-height", f"{page_height_mm}mm",
        "--margin-top", "0",
        "--margin-bottom", "0",
        "--margin-left", "1",
        "--margin-right", "1",
        str(html_file),
        str(pdf_file),
    ])


def pdf_to_png(pdf_file: Path, png_prefix: Path):
    run([
        "pdftoppm",
        "-png",
        str(pdf_file),
        str(png_prefix),
    ])


def trim_and_resize(input_png: Path, output_png: Path, target_width_px: int, extra_bottom_px: int, side_padding_px: int):
    run([
        "convert",
        str(input_png),
        "-trim",
        "+repage",
        "-bordercolor", "white",
        "-border", f"{side_padding_px}x{extra_bottom_px}",
        "-resize", f"{target_width_px}x",
        str(output_png),
    ])


def build_escpos_image(print_png: Path, escpos_bin: Path):
    printer = File(str(escpos_bin))
    printer.image(str(print_png))
    printer.cut()
    printer.close()


def send_to_windows_printer(escpos_bin: Path, host: str, share: str, username: str, password: str):
    smb_target = f"//{host}/{share}"
    cmd = [
        "smbclient",
        smb_target,
        "-U", f"{username}%{password}",
        "-c", f"print {escpos_bin}",
    ]
    run(cmd)


def main():
    parser = argparse.ArgumentParser(description="Print HTML receipt to a Windows-shared thermal printer.")
    parser.add_argument("html_file", help="Path to HTML file")
    parser.add_argument("--host", default="192.168.1.151", help="Windows host or IP")
    parser.add_argument("--share", default="SLK-TL320", help="Shared printer name")
    parser.add_argument("--user", default="emad", help="Windows username")
    parser.add_argument("--password", default=None, help="Windows password")
    parser.add_argument("--page-width-mm", type=int, default=80, help="Receipt width in mm")
    parser.add_argument("--page-height-mm", type=int, default=200, help="Temporary PDF page height in mm")
    parser.add_argument("--printer-width-px", type=int, default=512, help="Printable width in pixels")
    parser.add_argument("--extra-bottom-px", type=int, default=24, help="Extra white space at bottom")
    parser.add_argument("--side-padding-px", type=int, default=12, help="Extra white space on left and right")
    parser.add_argument("--keep-files", action="store_true", help="Keep temp files for debugging")
    args = parser.parse_args()

    html_file = Path(args.html_file).resolve()
    if not html_file.exists():
        raise FileNotFoundError(f"Input file not found: {html_file}")

    if args.password is None:
        args.password = getpass.getpass("Windows password: ")

    check_dependency("wkhtmltopdf")
    check_dependency("pdftoppm")
    check_dependency("convert")
    check_dependency("smbclient")

    with tempfile.TemporaryDirectory(prefix="receipt_print_") as tmpdir:
        workdir = Path(tmpdir)
        pdf_file = workdir / "receipt.pdf"
        png_prefix = workdir / "receipt"
        raw_png = workdir / "receipt-1.png"
        final_png = workdir / "receipt-final.png"
        escpos_bin = workdir / "receipt-print.bin"

        print(f"[INFO] Working directory: {workdir}")
        print(f"[INFO] Input HTML: {html_file}")

        build_pdf(html_file, pdf_file, args.page_width_mm, args.page_height_mm)
        pdf_to_png(pdf_file, png_prefix)

        if not raw_png.exists():
            raise RuntimeError(f"Expected PNG not found: {raw_png}")

        trim_and_resize(
            raw_png,
            final_png,
            args.printer_width_px,
            args.extra_bottom_px,
            args.side_padding_px,
        )

        build_escpos_image(final_png, escpos_bin)
        send_to_windows_printer(escpos_bin, args.host, args.share, args.user, args.password)

        print("[OK] Receipt sent to printer.")
        print(f"[INFO] Final PNG: {final_png}")

        if args.keep_files:
            saved_dir = html_file.parent / f"{html_file.stem}_print_debug"
            if saved_dir.exists():
                shutil.rmtree(saved_dir)
            shutil.copytree(workdir, saved_dir)
            print(f"[INFO] Debug files saved to: {saved_dir}")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        sys.exit(1)
