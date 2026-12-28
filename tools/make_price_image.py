"""Price picture for Facebook / WhatsApp (owner 2026-11-19): two offers, NO invoice limit.
python tools/make_price_image.py <out.png>   (1080 x 1350, same look as formscan_offres_prix_v3.png)
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
F = "C:/Windows/Fonts/"
W, H = 1080, 1350
NAVY, BLUE, GREY, GREEN = (14, 52, 82), (27, 95, 209), (90, 104, 122), (14, 140, 110)


def font(name, size):
    return ImageFont.truetype(F + name, size)


def rounded(img, box, r, fill, outline=None, width=1, shadow=False):
    if shadow:
        sh = Image.new("RGBA", img.size, (20, 50, 90, 0))
        ImageDraw.Draw(sh).rounded_rectangle([box[0], box[1] + 10, box[2], box[3] + 10], r, fill=(20, 50, 90, 38))
        img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(14)))
    ImageDraw.Draw(img).rounded_rectangle(box, r, fill=fill, outline=outline, width=width)


def centre(d, x, y, text, f, fill):
    d.text((x, y), text, font=f, fill=fill, anchor="mm")


def card(img, x0, y0, x1, y1, line1, line2, price, note, best=False):
    rounded(img, (x0, y0, x1, y1), 34, (255, 255, 255), outline=BLUE if best else (226, 233, 242), width=5 if best else 2,
            shadow=True)
    d = ImageDraw.Draw(img)
    cx = (x0 + x1) // 2
    if line1:
        centre(d, cx, y0 + 62, line1, font("segoeuib.ttf", 34), NAVY)
        centre(d, cx, y0 + 112, line2, font("segoeuib.ttf", 40), NAVY)
    else:  # no "Standard" any more (owner 2026-11-19): the duration alone, bigger
        centre(d, cx, y0 + 90, line2, font("segoeuib.ttf", 48), NAVY)
    pf, uf = font("segoeuib.ttf", 150 if best else 140), font("segoeuib.ttf", 46)
    pw = d.textlength(price, font=pf)
    uw = d.textlength("DT", font=uf)
    px = cx - (pw + 12 + uw) / 2
    d.text((px, y0 + 270), price, font=pf, fill=BLUE if best else NAVY, anchor="ls")
    d.text((px + pw + 12, y0 + 262), "DT", font=uf, fill=BLUE if best else NAVY, anchor="ls")
    rounded(img, (x0 + 30, y0 + 312, x1 - 30, y0 + 432), 22, (238, 244, 252))
    centre(d, cx, y0 + 362, "∞", font("segoeuib.ttf", 64), NAVY)
    centre(d, cx, y0 + 408, "factures illimitées", font("segoeui.ttf", 28), GREY)
    if best:
        rounded(img, (x0 + 30, y0 + 452, x1 - 30, y0 + 522), 18, (226, 246, 240))
        centre(d, cx, y0 + 487, note, font("segoeuib.ttf", 24), GREEN)
    else:
        centre(d, cx, y0 + 487, note, font("segoeui.ttf", 28), (40, 48, 60))


def main(out: Path):
    img = Image.new("RGBA", (W, H), (240, 245, 251, 255))
    top = Image.new("RGBA", (W, H), (250, 252, 255, 0))  # same colour, transparent: no dark fringe when blurred
    ImageDraw.Draw(top).ellipse([-300, -500, W + 300, 520], fill=(250, 252, 255, 255))
    img.alpha_composite(top.filter(ImageFilter.GaussianBlur(60)))
    d = ImageDraw.Draw(img)
    logo = Image.open(ROOT / "logo.png").convert("RGBA")
    logo.thumbnail((86, 86))
    tw = d.textlength("FormScan", font=font("segoeuib.ttf", 40))
    lx = int(W / 2 - (logo.width + 10 + tw) / 2)
    img.alpha_composite(logo, (lx, 60))
    d.text((lx + logo.width + 10, 60 + logo.height / 2), "FormScan", font=font("segoeuib.ttf", 40), fill=NAVY, anchor="lm")
    centre(d, W / 2, 222, "Choisissez votre offre", font("segoeuib.ttf", 64), NAVY)
    centre(d, W / 2, 290, "Vos factures papier dans Excel, sans saisie à la main", font("segoeui.ttf", 30), GREY)
    card(img, 90, 360, 520, 920, "", "6 mois", "60", "Pour commencer")
    card(img, 560, 346, 990, 934, "", "1 an", "100", "20 DT d'économie sur l'année", best=True)
    # what every licence includes
    chips = [["✓ Factures illimitées", "✓ Essai gratuit avant de payer"], ["✓ Sans Internet", "✓ Vos données restent sur votre PC"]]
    y = 1000
    for row in chips:
        cf = font("segoeui.ttf", 28)
        widths = [d.textlength(c, font=cf) + 56 for c in row]
        x = (W - sum(widths) - 24 * (len(row) - 1)) / 2
        for c, w in zip(row, widths):
            rounded(img, (int(x), y, int(x + w), y + 60), 30, (255, 255, 255), outline=(220, 229, 240), width=2)
            d = ImageDraw.Draw(img)
            d.text((x + 28, y + 30), c[0], font=font("seguisym.ttf", 28), fill=(20, 170, 140), anchor="lm")  # ✓ glyph
            d.text((x + 28 + d.textlength("✓ ", font=cf), y + 30), c[2:], font=cf, fill=NAVY, anchor="lm")
            x += w + 24
        y += 78
    d.rectangle([0, H - 92, W, H], fill=(10, 60, 92))
    left, right = "Une licence = un PC  ·  ", "Lisez autant de factures que vous voulez"
    lf, rf = font("segoeui.ttf", 30), font("segoeuib.ttf", 30)
    tw = d.textlength(left, font=lf) + d.textlength(right, font=rf)
    x = (W - tw) / 2
    d.text((x, H - 46), left, font=lf, fill=(255, 255, 255), anchor="lm")
    d.text((x + d.textlength(left, font=lf), H - 46), right, font=rf, fill=(110, 230, 205), anchor="lm")
    img.convert("RGB").save(out)
    print("ok", out)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
