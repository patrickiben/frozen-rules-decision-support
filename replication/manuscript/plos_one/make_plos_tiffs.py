#!/usr/bin/env python3
"""Render the PLOS figure files from their vector PDFs: 300 dpi, RGB, LZW-compressed TIFF.

PLOS figure rules (journals.plos.org/plosone/s/figures, fetched 2026-11-10): TIFF or EPS; width 789 to 2250 pixels at 300 dpi;
height at most 2625 pixels; under 10 MB; files named Fig1.tif, Fig2.tif, and so on."""
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
PAIRS = [("figures_plos/learning_path_plos.pdf", "submission_bundle/Fig1.tif"),
         ("figures_plos/gate_power_plos.pdf", "submission_bundle/Fig2.tif")]


def main():
    for src, dst in PAIRS:
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(["pdftoppm", "-r", "300", "-singlefile", "-png", str(HERE / src), str(Path(d) / "x")], check=True)
            im = Image.open(Path(d) / "x.png").convert("RGB")
            im.save(HERE / dst, format="TIFF", compression="tiff_lzw", dpi=(300, 300))
        w, h = im.size
        size = (HERE / dst).stat().st_size
        assert 789 <= w <= 2250 and h <= 2625 and size < 10 * 2**20, (dst, w, h, size)
        print(f"wrote {dst}: {w} x {h} px at 300 dpi, {size / 2**20:.2f} MB")


if __name__ == "__main__":
    main()
