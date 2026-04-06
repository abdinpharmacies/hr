#!/usr/bin/env python3
import os
import sys
import tempfile
from pathlib import Path

import imgkit
from escpos.printer import Network

PRINTER_IP = "192.168.1.50"
PRINTER_PORT = 9100  # change if needed
PAPER_WIDTH_PX = 576  # 80mm printer; use 384 for 58mm printers

HTML_TEMPLATE = """\
<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
  <meta charset="UTF-8">
  <style>
    body {{
      width: {paper_width}px;
      margin: 0;
      padding: 12px;
      font-family: "Noto Naskh Arabic", "DejaVu Sans", sans-serif;
      font-size: 24px;
      direction: rtl;
      text-align: right;
      color: #000;
      background: #fff;
    }}
    .center {{
      text-align: center;
    }}
    .line {{
      border-top: 1px dashed #000;
      margin: 10px 0;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      table-layout: fixed;
    }}
    th, td {{
      padding: 4px 0;
      vertical-align: top;
      word-wrap: break-word;
    }}
    .qty, .price, .total {{
      text-align: center;
      width: 18%;
    }}
    .name {{
      width: 46%;
      text-align: right;
    }}
  </style>
</head>
<body>
  <div class="center">صيدلية الشفاء</div>
  <div class="center">فاتورة مبيعات</div>
  <div class="line"></div>

  <div>التاريخ: 2026-03-06 19:33</div>
  <div>الموظف: أحمد</div>
  <div>المتجر: الفرع الرئيسي</div>

  <div class="line"></div>

  <table>
    <thead>
      <tr>
        <th class="name">الصنف</th>
        <th class="qty">الكمية</th>
        <th class="price">السعر</th>
        <th class="total">الإجمالي</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td class="name">فيبوريك 120 مج</td>
        <td class="qty">2</td>
        <td class="price">73</td>
        <td class="total">146</td>
      </tr>
    </tbody>
  </table>

  <div class="line"></div>
  <div>عدد الأصناف: 1</div>
  <div>الإجمالي: 146</div>
  <div class="line"></div>
  <div class="center">شكراً لزيارتكم</div>
</body>
</html>
"""


def ensure_wkhtmltoimage() -> str:
    """Return wkhtmltoimage path or raise a helpful error."""
    wkhtml = "/usr/bin/wkhtmltoimage"
    if os.path.exists(wkhtml):
        return wkhtml
    raise FileNotFoundError(
        "wkhtmltoimage was not found at /usr/bin/wkhtmltoimage. "
        "Install it first, e.g. sudo apt install wkhtmltopdf"
    )


def build_png_from_html(html_text: str, png_path: str) -> None:
    """Render receipt HTML to PNG using wkhtmltoimage via imgkit."""
    wkhtmltoimage_path = ensure_wkhtmltoimage()

    options = {
        "format": "png",
        "encoding": "UTF-8",
        "width": PAPER_WIDTH_PX,
        "disable-smart-width": "",
        "margin-top": "0",
        "margin-right": "0",
        "margin-bottom": "0",
        "margin-left": "0",
        "quiet": "",
    }

    config = imgkit.config(wkhtmltoimage=wkhtmltoimage_path)
    imgkit.from_string(html_text, png_path, options=options, config=config)


def print_png(png_path: str) -> None:
    """Send the PNG bitmap to the ESC/POS printer."""
    printer = Network(PRINTER_IP, port=PRINTER_PORT, timeout=10)
    try:
        printer.image(png_path)
        printer.cut()
    finally:
        try:
            printer.close()
        except Exception:
            pass


def main() -> int:
    try:
        html = HTML_TEMPLATE.format(paper_width=PAPER_WIDTH_PX)

        with tempfile.TemporaryDirectory() as tmpdir:
            png_path = str(Path(tmpdir) / "receipt.png")
            build_png_from_html(html, png_path)
            print_png(png_path)

        print("Receipt printed successfully.")
        return 0

    except Exception as exc:
        print(f"Printing failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
