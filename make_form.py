"""Make a test form: printed French labels, values written in a handwriting font,
then made to look like a phone photo (tilt, blur, uneven light, noise).

This is only a stand-in: a real test needs photos of real handwritten forms.
"""
import json
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).parent
random.seed(7)

W, H = 1240, 1754  # A4 at 150 dpi
LABEL = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 30)
TITLE = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 44)
HAND = ImageFont.truetype("C:/Windows/Fonts/Inkfree.ttf", 46)

# The answers written on the form (what the reader must find).
VALUES = {
    "nom": "Ben Salah",
    "prenom": "Amira",
    "date_naissance": "14/03/1987",
    "adresse": "12 rue de l'Église, cité El Ghazela",
    "ville": "Ariana",
    "telephone": "22 415 873",
    "montant": "1 250,500 DT",
    "objet": "Réparation du véhicule",
}
LABELS = {
    "nom": "Nom :",
    "prenom": "Prénom :",
    "date_naissance": "Date de naissance :",
    "adresse": "Adresse :",
    "ville": "Ville :",
    "telephone": "Téléphone :",
    "montant": "Montant :",
    "objet": "Objet de la demande :",
}

page = Image.new("RGB", (W, H), (250, 248, 242))
d = ImageDraw.Draw(page)
d.text((W // 2, 120), "FICHE DE DEMANDE", font=TITLE, fill=(20, 20, 20), anchor="mm")
d.line((100, 170, W - 100, 170), fill=(40, 40, 40), width=3)

template = {"size": [W, H], "fields": {}}
y = 260
for key, label in LABELS.items():
    d.text((100, y), label, font=LABEL, fill=(25, 25, 25))
    lx = 100 + int(d.textlength(label, font=LABEL)) + 20
    d.line((lx, y + 48, W - 100, y + 48), fill=(120, 120, 120), width=2)
    # The value, written by "hand": blue ink, slightly tilted, off the line a bit.
    txt = VALUES[key]
    tw = int(d.textlength(txt, font=HAND)) + 40
    layer = Image.new("RGBA", (tw, 90), (0, 0, 0, 0))
    ImageDraw.Draw(layer).text((20, 10), txt, font=HAND, fill=(25, 45, 140, 255))
    layer = layer.rotate(random.uniform(-2.5, 2.5), resample=Image.BICUBIC, expand=True)
    page.paste(layer, (lx + random.randint(0, 30), y - 28 + random.randint(-6, 6)), layer)
    # The template: where this field sits on a clean, straight form.
    template["fields"][key] = {"label": label.rstrip(" :"), "box": [lx - 10, y - 40, W - 90, y + 70]}
    y += 150

page.save(HERE / "form_clean.png")
(HERE / "template.json").write_text(json.dumps(template, ensure_ascii=False, indent=2), encoding="utf-8")
(HERE / "truth.json").write_text(json.dumps(VALUES, ensure_ascii=False, indent=2), encoding="utf-8")

# "Phone photo": small tilt, light falling off to one side, soft blur, noise.
photo = page.rotate(1.6, resample=Image.BICUBIC, fillcolor=(90, 80, 70))
shade = Image.linear_gradient("L").resize((W, H)).rotate(90)
photo = Image.composite(photo, Image.new("RGB", (W, H), (185, 180, 170)), shade.point(lambda v: 150 + v // 3))
photo = photo.filter(ImageFilter.GaussianBlur(0.9))
noise = Image.effect_noise((W, H), 18).convert("RGB")
photo = Image.blend(photo, noise, 0.06)
photo.save(HERE / "form_photo.jpg", quality=80)
print("written: form_clean.png, form_photo.jpg, template.json, truth.json")
