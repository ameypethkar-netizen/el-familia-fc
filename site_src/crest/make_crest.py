"""Make the site's crest images from the club's original crest.

Removes the white background around the shield (flood fill from the edges, so white inside the
shield stays), trims it, and writes a site crest and browser-tab icons.
"""
import os
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
src = Image.open(os.path.join(HERE, "crest_original.webp")).convert("RGBA")
w, h = src.size
img = src.copy()
KEY = (255, 0, 255, 255)
for seed in [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1), (w // 2, 0), (w // 2, h - 1), (0, h // 2), (w - 1, h // 2)]:
    if img.getpixel(seed)[:3] != KEY[:3] and min(img.getpixel(seed)[:3]) > 200:
        ImageDraw.floodfill(img, seed, KEY, thresh=60)
px = img.load()
for y in range(h):
    for x in range(w):
        if px[x, y] == KEY:
            px[x, y] = (0, 0, 0, 0)
img = img.crop(img.getbbox())
img.thumbnail((640, 640), Image.LANCZOS)
img.save(os.path.join(HERE, "crest.png"), optimize=True)
img.save(os.path.join(HERE, "crest.webp"), quality=88, method=6)
for size, name in ((32, "favicon-32.png"), (180, "apple-touch-icon.png")):
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0) if size == 32 else (255, 255, 255, 255))
    c = img.copy(); c.thumbnail((size - (0 if size == 32 else 20), size - (0 if size == 32 else 20)), Image.LANCZOS)
    canvas.paste(c, ((size - c.width) // 2, (size - c.height) // 2), c)
    canvas.save(os.path.join(HERE, name), optimize=True)
print("crest", img.size)
