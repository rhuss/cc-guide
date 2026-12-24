"""Compare two PDFs as specs/010-theme-packs FR-013 defines it: the same number of pages, and
every page renders to the same image. File metadata does not count.

  uv run --no-project --with pypdfium2 --with pillow python tests/adapters/pdfsame.py A.pdf B.pdf
  ... pdfsame.py --color A.pdf PAGE '#rrggbb'    share of the page's (or a PNG's) pixels in that color (0 to 1)

  ... pdfsame.py --band-text A.pdf '#rrggbb'     the text color in the title band of that color
  ... pdfsame.py --images A.png B.png            two screenshots

Exits 1 and names the first page that differs.
"""
import sys

import pypdfium2 as pdfium
from PIL import Image, ImageChops

SCALE = 1.5


def pages(path: str) -> list:
    pdf = pdfium.PdfDocument(path)
    return [pdf[i].render(scale=SCALE).to_pil().convert("RGB") for i in range(len(pdf))]


def color_share(path: str, page: int, color: str) -> float:
    image = (Image.open(path) if path.endswith(".png") else
             pdfium.PdfDocument(path)[page - 1].render(scale=SCALE).to_pil()).convert("RGB")
    want = tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))
    counts = image.getcolors(maxcolors=image.width * image.height)
    hits = sum(n for n, got in counts if all(abs(a - b) <= 2 for a, b in zip(got, want)))
    return hits / (image.width * image.height)


def band_text(path: str, color: str) -> str:
    """The most frequent color inside the band of the first page, after the band's own."""
    image = pdfium.PdfDocument(path)[0].render(scale=SCALE).to_pil().convert("RGB")
    want = tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))
    distance = ImageChops.difference(image, Image.new("RGB", image.size, want))
    red, green, blue = distance.split()
    mask = ImageChops.lighter(ImageChops.lighter(red, green), blue).point(lambda value: 255 * (value == 0))
    if not (box := mask.getbbox()):
        return "no band"
    counts = image.crop(box).getcolors(maxcolors=image.width * image.height)
    return "#%02x%02x%02x" % max((n, got) for n, got in counts if got != want)[1]


def main(argv: list[str]) -> int:
    if argv[0] == "--color":
        print(f"{color_share(argv[1], int(argv[2]), argv[3]):.4f}")
        return 0
    if argv[0] == "--band-text":
        print(band_text(argv[1], argv[2]))
        return 0
    if argv[0] == "--images":
        a, b = ([Image.open(path).convert("RGB")] for path in argv[1:])
    else:
        a, b = (pages(path) for path in argv)
    if len(a) != len(b):
        print(f"{len(a)} pages against {len(b)}")
        return 1
    for n, (left, right) in enumerate(zip(a, b), 1):
        box = (0, 0, 1, 1) if left.size != right.size else ImageChops.difference(left, right).getbbox()
        if box:
            print(f"page {n} differs in {box}")
            return 1
    print(f"{len(a)} pages, all identical")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
