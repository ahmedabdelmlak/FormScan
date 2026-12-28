"""Test pages with the watermark of the free CamScanner app (owner 2026-11-19): « Scanned with CamScanner » (newer
versions) or « Scanned by CamScanner » (older), with the small square « CS » logo, at the bottom right of every page;
some versions also put it lighter, across the page. FormScan must never read it as an information, an article or a total.
python demo/make_camscanner.py   -> demo/camscanner/ (+ truth.json: the same values as the source invoices)
"""
import json
import shutil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).parent
F = "C:/Windows/Fonts/"
OUT = HERE / "camscanner"


def font(name, size):
    return ImageFont.truetype(F + name, size)


def logo(size):
    """The square app logo: a rounded teal-to-green square with white « CS »."""
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    g = Image.new("RGBA", (size, size))
    gd = ImageDraw.Draw(g)
    for y in range(size):  # vertical gradient
        t = y / max(1, size - 1)
        gd.line([(0, y), (size, y)], fill=(int(20 + 10 * t), int(170 + 40 * t), int(140 - 60 * t), 255))
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size - 1, size - 1], size // 5, fill=255)
    im.paste(g, (0, 0), mask)
    d = ImageDraw.Draw(im)
    d.text((size / 2, size / 2), "CS", font=font("arialbd.ttf", int(size * 0.5)), fill="white", anchor="mm")
    return im


def dark_logo(size):
    """The logo of the real 2026 watermark: a dark rounded square with white « CS »."""
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, size - 1, size - 1], size // 5, fill=(30, 34, 40, 255))
    d.text((size / 2, size / 2 + 1), "CS", font=font("arialbd.ttf", int(size * 0.55)), fill="white", anchor="mm")
    return im


def stamp_box(page: Image.Image, scale=1.0) -> Image.Image:
    """The real watermark seen on the owner's file (CamScanner 11-19-2026): a white box with a dotted grey border at the
    bottom right, « Scanned with » on top (small, grey), then the dark CS logo and « CamScanner™ » in bold."""
    page = page.convert("RGB")
    W, H = page.size
    bw, bh = int(W * 0.10 * scale), int(H * 0.028 * scale)
    x0, y0 = W - int(W * 0.022) - bw, H - int(H * 0.018) - bh
    d = ImageDraw.Draw(page)
    d.rectangle([x0, y0, x0 + bw, y0 + bh], fill="white")
    for x in range(x0, x0 + bw, 6):  # dotted border
        d.line([(x, y0), (x + 2, y0)], fill=(150, 150, 150))
        d.line([(x, y0 + bh), (x + 2, y0 + bh)], fill=(150, 150, 150))
    for y in range(y0, y0 + bh, 6):
        d.line([(x0, y), (x0, y + 2)], fill=(150, 150, 150))
        d.line([(x0 + bw, y), (x0 + bw, y + 2)], fill=(150, 150, 150))
    small = font("arial.ttf", int(bh * 0.28))
    d.text((x0 + bw / 2, y0 + bh * 0.27), "Scanned with", font=small, fill=(80, 80, 80), anchor="mm")
    s = int(bh * 0.36)
    big = font("arialbd.ttf", int(bh * 0.33))
    tw = d.textlength("CamScanner", font=big)
    lx = int(x0 + (bw - (s + 6 + tw)) / 2)
    page.paste(dark_logo(s), (lx, int(y0 + bh * 0.52)), dark_logo(s))
    d.text((lx + s + 6, y0 + bh * 0.52 + s / 2), "CamScanner", font=big, fill=(20, 20, 20), anchor="lm")
    d.text((lx + s + 6 + tw + 1, y0 + bh * 0.55), "™", font=font("arial.ttf", int(bh * 0.14)), fill=(20, 20, 20), anchor="lm")
    return page


def stamp(page: Image.Image, text="Scanned with CamScanner", scale=1.0, alpha=255, diagonal=False, box=False) -> Image.Image:
    if box:
        return stamp_box(page, scale)
    page = page.convert("RGBA")
    W, H = page.size
    layer = Image.new("RGBA", page.size, (0, 0, 0, 0))
    s = int(H * 0.022 * scale)  # logo side: about 2 % of the page height
    f = font("arial.ttf", int(s * 0.62))
    d = ImageDraw.Draw(layer)
    tw = d.textlength(text, font=f)
    x1, y1 = W - int(W * 0.025), H - int(H * 0.018)  # bottom right margin
    lg = logo(s)
    lx, ly = int(x1 - tw - s - s * 0.25), y1 - s
    layer.alpha_composite(lg, (lx, ly))
    d.text((x1, ly + s / 2), text, font=f, fill=(90, 90, 90, 255), anchor="rm")
    if alpha < 255:
        a = layer.getchannel("A").point(lambda v: v * alpha // 255)
        layer.putalpha(a)
    page.alpha_composite(layer)
    if diagonal:  # a big light copy across the page (some versions)
        big = Image.new("RGBA", (int(W * 1.2), int(H * 0.12)), (0, 0, 0, 0))
        bf = font("arialbd.ttf", int(H * 0.05))
        ImageDraw.Draw(big).text((big.width / 2, big.height / 2), "CamScanner", font=bf, fill=(120, 160, 150, 38), anchor="mm")
        big = big.rotate(35, expand=True)
        page.alpha_composite(big, ((W - big.width) // 2, (H - big.height) // 2))
    return page.convert("RGB")


def scanlike(im):
    im = im.convert("L").rotate(0.7, fillcolor=255, resample=Image.BICUBIC).filter(ImageFilter.GaussianBlur(0.5))
    return im.convert("RGB")


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir()
    truth_src = json.loads((HERE / "batch100" / "truth.json").read_text(encoding="utf-8"))
    truth = {}
    # mostly the real 2026 box (seen on the owner's file), plus the older one-line stamps
    variants = [dict(box=True), dict(box=True, scale=1.3), dict(text="Scanned by CamScanner"), dict(box=True, scale=0.8),
                dict(diagonal=True), dict(box=True, scale=1.6), dict(), dict(box=True)]
    # 8 invoices of one supplier (batch100, clean PNG) -> one model, every page watermarked
    src = sorted(p for p in (HERE / "batch100").glob("facture_10[0-9][0-9].png"))[:8]
    for k, (p, v) in enumerate(zip(src, variants)):
        im = stamp(Image.open(p), **v)
        if k % 3 == 2:
            im = scanlike(im)
        name = f"cs_{p.stem}"
        im.save(OUT / f"{name}.png")
        truth[name] = truth_src[p.stem] | {"variant": v}
    # a few other documents: a real French invoice, an Arabic invoice, a form
    for rel in ["real_fr/AzureInterior.png", "special/ar_facture.png", "special/formulaire_special_fr.png"]:
        p = HERE / rel
        if p.exists():
            stamp(Image.open(p), box=True).save(OUT / f"cs_{p.stem}.png")
    (OUT / "truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1), encoding="utf-8")
    print("ok", len(list(OUT.glob("*.png"))), "pages ->", OUT)


if __name__ == "__main__":
    main()
