"""Turn a photo into the ASCII portrait used at the top of the profile.

Usage:
    pip install rembg pillow numpy opencv-python
    python scripts/make_portrait.py photo.jpg [--cols 100] [--model isnet-general-use]

Only the person is drawn: the background is cut out with rembg and left blank.
Use --model isnet-anime for drawings, or pass a PNG that already has a
transparent background with --no-cutout.

Writes assets/portrait.txt (dark theme: bright = dense glyphs) and
assets/portrait-light.txt (light theme: inverted). The daily workflow turns
both into the animated SVGs.
"""
import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, ImageOps

# Sparse -> dense. Short ramp = clean, readable shapes.
RAMP = " `.:-=+*cs#%@"
# Cell shape used by the SVG renderer (8px wide, 15px line height).
CELL_ASPECT = 8 / 15

ROOT = Path(__file__).resolve().parent.parent


def cutout(img: Image.Image, model: str) -> Image.Image:
    from rembg import new_session, remove

    return remove(img, session=new_session(model), post_process_mask=True)


def head_and_shoulders(img: Image.Image) -> Image.Image:
    """Crop around the largest face so features are big enough to read."""
    try:
        import cv2
    except ImportError:
        return img
    gray = np.asarray(img.convert("L"))
    det = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    faces = det.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=6, minSize=(40, 40))
    if len(faces) == 0:
        print("no face found, using the whole subject")
        return img
    x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
    cx = x + w / 2
    left, right = cx - w * 1.6, cx + w * 1.6
    top, bottom = y - h * 0.75, y + h * 2.3
    return img.crop((max(0, int(left)), max(0, int(top)),
                     min(img.width, int(right)), min(img.height, int(bottom))))


def to_ascii(rgba: Image.Image, cols: int, gamma: float) -> tuple[list[str], list[str]]:
    # Crop to the subject so it fills the frame.
    alpha = rgba.getchannel("A")
    box = alpha.point(lambda a: 255 if a > 40 else 0).getbbox()
    if box:
        rgba = rgba.crop(box)

    rows = max(1, round(rgba.height / rgba.width * cols * CELL_ASPECT))
    small = rgba.resize((cols, rows), Image.LANCZOS)
    a = np.asarray(small.getchannel("A"), dtype=np.float32) / 255

    # Local contrast on the subject only, so faces keep their features.
    gray = rgba.convert("L")
    try:
        import cv2

        clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(6, 6))
        gray = Image.fromarray(clahe.apply(np.asarray(gray)))
    except ImportError:
        pass
    gray = gray.filter(ImageFilter.UnsharpMask(radius=4, percent=120, threshold=3))
    g = np.asarray(gray.resize((cols, rows), Image.BOX), dtype=np.float32)
    inside = a > 0.5
    if inside.any():
        lo, hi = np.percentile(g[inside], [8, 99])
        g = np.clip((g - lo) / max(hi - lo, 1), 0, 1)
    g = g ** gamma

    def render(values: np.ndarray) -> list[str]:
        last = len(RAMP) - 1
        out = []
        for y in range(rows):
            line = "".join(
                RAMP[round(values[y, x] * last)] if inside[y, x] else " "
                for x in range(cols)
            )
            out.append(line.rstrip())
        while out and not out[-1]:
            out.pop()
        while out and not out[0]:
            out.pop(0)
        return out

    # Dark card: light skin/clothes = dense glyphs. Light card: the reverse.
    return render(g), render(1 - g)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("photo")
    ap.add_argument("--cols", type=int, default=100)
    ap.add_argument("--model", default="isnet-general-use",
                    help="rembg model: isnet-general-use (photos), isnet-anime (drawings), u2net_human_seg")
    ap.add_argument("--no-cutout", action="store_true", help="photo already has a transparent background")
    ap.add_argument("--no-crop", action="store_true", help="keep the full frame instead of head-and-shoulders")
    ap.add_argument("--gamma", type=float, default=0.9, help="<1 brightens, >1 darkens")
    args = ap.parse_args()

    img = ImageOps.exif_transpose(Image.open(args.photo)).convert("RGBA")
    if not args.no_crop:
        img = head_and_shoulders(img)
    if not args.no_cutout:
        img = cutout(img, args.model)

    dark, light = to_ascii(img, args.cols, args.gamma)
    (ROOT / "assets" / "portrait.txt").write_text("\n".join(dark) + "\n", encoding="utf-8")
    (ROOT / "assets" / "portrait-light.txt").write_text("\n".join(light) + "\n", encoding="utf-8")
    print("\n".join(dark))
    print(f"\n{len(dark)} rows x {args.cols} cols -> assets/portrait.txt, assets/portrait-light.txt")


if __name__ == "__main__":
    main()
