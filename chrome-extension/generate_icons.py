"""
generate_icons.py – Creates the PNG icons required by the Chrome extension.
Run once before loading the extension:  python generate_icons.py

Requires Pillow:  pip install Pillow
If you don't have Pillow, the script falls back to writing minimal valid PNGs
using only the Python standard library.
"""
import os
import struct
import zlib

ICON_DIR = os.path.join(os.path.dirname(__file__), "icons")
os.makedirs(ICON_DIR, exist_ok=True)

# (size, filename, RGBA colour)
ICONS = [
    (16,  "icon16.png",  (124, 58, 237, 255)),   # purple
    (48,  "icon48.png",  (124, 58, 237, 255)),
    (128, "icon128.png", (124, 58, 237, 255)),
]


# ── Try Pillow first ──────────────────────────────────────────────────────────

def make_with_pillow(size, path, colour):
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    # Outer circle
    draw.ellipse([1, 1, size - 2, size - 2], fill=colour)
    # Inner highlight
    h = size // 4
    draw.ellipse([h, h // 2, size - h, size // 2 + h], fill=(255, 255, 255, 60))
    img.save(path, "PNG")


# ── Stdlib fallback: hand-craft a minimal valid PNG ──────────────────────────

def png_chunk(tag: bytes, data: bytes) -> bytes:
    c = struct.pack(">I", len(data)) + tag + data
    return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def make_minimal_png(size, path, colour):
    """Write a solid-colour square PNG without any dependencies."""
    r, g, b, a = colour
    # IHDR: width, height, bit depth 8, colour type 6 (RGBA)
    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)

    # Image data: each row is a filter byte (0) + RGBA * width
    row = bytes([0]) + bytes([r, g, b, a] * size)
    raw = row * size
    idat = zlib.compress(raw)

    data = (
        b"\x89PNG\r\n\x1a\n"           # PNG signature
        + png_chunk(b"IHDR", ihdr)
        + png_chunk(b"IDAT", idat)
        + png_chunk(b"IEND", b"")
    )
    with open(path, "wb") as f:
        f.write(data)


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    try:
        import PIL  # noqa: F401
        use_pillow = True
    except ImportError:
        use_pillow = False
        print("Pillow not found – generating solid-colour PNG fallbacks.")
        print("For nicer icons run:  pip install Pillow")

    for size, fname, colour in ICONS:
        path = os.path.join(ICON_DIR, fname)
        if use_pillow:
            make_with_pillow(size, path, colour)
        else:
            make_minimal_png(size, path, colour)
        print(f"  wrote {path}")

    print("\nDone! Now load chrome-extension/ as an unpacked extension.")


if __name__ == "__main__":
    main()
