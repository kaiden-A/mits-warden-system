"""Create a print-sized copy of the school logo for the PDF archive.

jsPDF embeds the source bitmap at full resolution for every page, so the
876x1080 master logo turns a two-page report into a ~3.8 MB PDF. At the 16 mm
header size, 160 px is over 250 DPI; the archive copy keeps the same look and
makes each PDF roughly 80 KB instead.

Usage:
    uv run --with pillow python scripts/make_archive_logo.py
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _archive_common import archive_out, enable_utf8_stdout  # noqa: E402

SOURCE = Path(__file__).resolve().parents[2] / "client" / "public" / "logo_mits.png"
MAX_SIZE = (160, 200)


def main() -> None:
    enable_utf8_stdout()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    from PIL import Image

    out = archive_out(args.out) / "data"
    out.mkdir(parents=True, exist_ok=True)
    target = out / "logo_mits_small.png"

    image = Image.open(SOURCE).convert("RGBA")
    original = image.size
    image.thumbnail(MAX_SIZE, Image.LANCZOS)
    image.save(target, format="PNG", optimize=True)

    print(f"source: {SOURCE.name} {original[0]}x{original[1]} ({SOURCE.stat().st_size:,} bytes)")
    print(f"archive: {target.name} {image.size[0]}x{image.size[1]} ({target.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
