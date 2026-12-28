"""Same form, but written fast and badly: every letter wobbles, leans, changes size,
letters crowd into each other, the line drifts, ink pressure changes, one word is crossed out.
Uses the same template.json and truth.json as make_form.py.
"""
import json
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).parent
random.seed(11)
W, H = 1240, 1754
LABEL = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 30)
TITLE = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 44)
HANDS = ["C:/Windows/Fonts/segoepr.ttf", "C:/Windows/Fonts/segoesc.ttf", "C:/Windows/Fonts/Inkfree.ttf"]

truth = json.loads((HERE / "truth.json").read_text(encoding="utf-8"))
template = json.loads((HERE / "template.json").read_text(encoding="utf-8"))


def scrawl(text: str, ink) -> Image.Image:
    """Write text letter by letter with fast-hand mistakes."""
    font_path = random.choice(HANDS)
    base = random.randint(40, 50)
    layer = Image.new("RGBA", (len(text) * base + 200, 200), (0, 0, 0, 0))
    x, drift = 30, 0.0
    for ch in text:
        size = int(base * random.uniform(0.82, 1.18))
        f = ImageFont.truetype(font_path, size)
        g = Image.new("RGBA", (size * 2, size * 2), (0, 0, 0, 0))
        ImageDraw.Draw(g).text((size // 2, size // 3), ch, font=f, fill=ink,
                               stroke_width=random.choice([0, 0, 1]), stroke_fill=ink)
        g = g.rotate(random.uniform(-12, 12), resample=Image.BICUBIC)
        drift += random.uniform(-2.2, 2.2)          # the line wanders up and down
        y = 50 + int(drift) + random.randint(-5, 5)
        layer.alpha_composite(g, (int(x) - size // 2, y))
        adv = ImageDraw.Draw(g).textlength(ch, font=f)
        x += adv * random.uniform(0.70, 0.95)       # letters squeeze into each other
    layer = layer.crop(layer.getbbox())
    slant = random.uniform(0.18, 0.35)                 # fast writing leans right
    w, h = layer.size
    return layer.transform((w + int(h * slant), h), Image.AFFINE, (1, slant, -h * slant, 0, 1, 0), Image.BICUBIC)


page = Image.new("RGB", (W, H), (250, 248, 242))
d = ImageDraw.Draw(page)
d.text((W // 2, 120), "FICHE DE DEMANDE", font=TITLE, fill=(20, 20, 20), anchor="mm")
d.line((100, 170, W - 100, 170), fill=(40, 40, 40), width=3)

for key, f in template["fields"].items():
    x0, y0, x1, y1 = f["box"]
    y = y0 + 40
    label = f["label"] + " :"
    d.text((100, y), label, font=LABEL, fill=(25, 25, 25))
    d.line((x0 + 10, y + 48, W - 100, y + 48), fill=(120, 120, 120), width=2)
    ink = random.choice([(25, 45, 140, 255), (20, 20, 30, 255), (30, 60, 160, 235)])
    x = x0 + 15 + random.randint(0, 25)
    if key == "ville":  # a wrong word crossed out, then the right one
        wrong = scrawl("Arina", ink)
        page.paste(wrong, (x, y - 30), wrong)
        ImageDraw.Draw(page).line((x - 5, y + 2, x + wrong.width + 5, y - 6), fill=ink[:3], width=4)
        x += wrong.width + 25
    img = scrawl(truth[key], ink)
    img = img.rotate(random.uniform(-3, 3), resample=Image.BICUBIC, expand=True)
    page.paste(img, (x, y - 35 + random.randint(-8, 8)), img)

photo = page.rotate(-2.3, resample=Image.BICUBIC, fillcolor=(90, 80, 70))
grad = Image.linear_gradient("L").resize((W, H)).point(lambda v: 170 + v // 3)
photo = Image.composite(photo, Image.new("RGB", (W, H), (175, 170, 160)), grad)
photo = photo.filter(ImageFilter.GaussianBlur(1.2))
photo = Image.blend(photo, Image.effect_noise((W, H), 22).convert("RGB"), 0.07)
photo.save(HERE / "form_messy.jpg", quality=72)
print("written: form_messy.jpg")
