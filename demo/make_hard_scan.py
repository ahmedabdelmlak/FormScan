"""Very hard fictional documents (no real person or company) that look SCANNED, to compare reading models.
Each page records the true value AND the true place (box) of every header information, so we can also check whether
a model finds WHERE things are (al.locate), not only what they say.
python demo/make_hard_scan.py -> demo/hard_scan/<name>.png (scanned look) + _clean/<name>.png + truth.json

Hard on purpose: dense 2-column headers, client in a box on the right, 16-18 line tables with multi-line designations,
two TVA rates, remise globale, FODEC, timbre, amount in words, stamp + signature ON the totals, blue handwriting on
the page, no-grid tables, 3 tables on one page, tick boxes, handwritten form values, small 9-10 pt print, then:
grey paper, 0.8-1.6 degree tilt, scanner shadow, blur, noise, speckles, coffee stain, JPEG 35-45, ~140-160 dpi.
"""
import json
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).parent
OUT = HERE / "hard_scan"
W, H = 1654, 2339  # A4 at 200 dpi
F = "C:/Windows/Fonts/"
INK, GREY, LINE, BLUE = (20, 24, 32), (95, 100, 110), (50, 55, 65), (25, 50, 150)
rnd = random.Random(2611)


def font(name, size):
    return ImageFont.truetype(F + name, size)


def money(v):
    return f"{v:,.3f}".replace(",", " ").replace(".", ",")


class Page:
    def __init__(self):
        self.img = Image.new("RGB", (W, H), "white")
        self.d = ImageDraw.Draw(self.img)
        self.boxes = {}  # value -> [x1, y1, x2, y2] pixels on the clean page

    def text(self, xy, s, f, fill=INK, anchor="la", keep=None):
        self.d.text(xy, s, font=f, fill=fill, anchor=anchor)
        b = self.d.textbbox(xy, s, font=f, anchor=anchor)
        if keep:
            self.boxes[keep] = list(b)
        return b

    def label_value(self, x, y, label, value, fl, fv, gap=12, fill=INK):
        b = self.text((x, y), label, fl, GREY)
        self.text((b[2] + gap, y), value, fv, fill, keep=value)
        return b

    def table(self, x0, y0, widths, head, rows, fh, fr, row_h=46, grid=True, align=None, head_h=None):
        """rows: list of lists of str (a cell may hold '\n' for 2 lines). Returns y after the table."""
        align = align or ["l"] * len(widths)
        head_h = head_h or row_h + 6
        xs = [x0]
        for w in widths:
            xs.append(xs[-1] + w)
        if grid:
            self.d.rectangle([x0, y0, xs[-1], y0 + head_h], fill=(232, 236, 242))
        else:
            self.d.line([x0, y0 + head_h, xs[-1], y0 + head_h], fill=LINE, width=2)
        for i, h in enumerate(head):
            self.text(((xs[i] + xs[i + 1]) / 2, y0 + head_h / 2), h, fh, anchor="mm")
        y = y0 + head_h
        for r in rows:
            lines = max(c.count("\n") + 1 for c in r)
            rh = row_h + (lines - 1) * (fr.size + 6)
            for i, c in enumerate(r):
                for j, part in enumerate(c.split("\n")):
                    yy = y + 10 + j * (fr.size + 6)
                    if align[i] == "r":
                        self.text((xs[i + 1] - 12, yy), part, fr, anchor="ra")
                    elif align[i] == "c":
                        self.text(((xs[i] + xs[i + 1]) / 2, yy), part, fr, anchor="ma")
                    else:
                        self.text((xs[i] + 12, yy), part, fr)
            y += rh
            if grid:
                self.d.line([x0, y, xs[-1], y], fill=(170, 175, 185), width=1)
        if grid:
            self.d.rectangle([x0, y0, xs[-1], y], outline=LINE, width=2)
            for x in xs[1:-1]:
                self.d.line([x, y0, x, y], fill=LINE, width=2)
        return y

    def tick(self, x, y, label, on, f, size=30, round_=False):
        box = [x, y, x + size, y + size]
        (self.d.ellipse if round_ else self.d.rectangle)(box, outline=LINE, width=3)
        if on:  # a pen cross, slightly off-centre like a real one
            self.d.line([x + 4, y + 6, x + size - 3, y + size - 5], fill=BLUE, width=5)
            self.d.line([x + size - 5, y + 3, x + 5, y + size - 2], fill=BLUE, width=5)
        b = self.text((x + size + 12, y + size / 2), label, f, anchor="lm")
        return b[2] + 40


# ------------------------------------------------------------------ scanned look
def stamp(img, cx, cy, r, lines, color=(40, 70, 170), angle=-14):
    lay = Image.new("RGBA", (r * 2 + 20, r * 2 + 20), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    c = r + 10
    d.ellipse([10, 10, 2 * r + 10, 2 * r + 10], outline=color + (170,), width=6)
    d.ellipse([28, 28, 2 * r - 8, 2 * r - 8], outline=color + (150,), width=3)
    f = font("arialbd.ttf", int(r / 5.2))
    for i, s in enumerate(lines):
        d.text((c, c + (i - (len(lines) - 1) / 2) * r / 4), s, font=f, fill=color + (165,), anchor="mm")
    lay = lay.rotate(angle, resample=Image.BICUBIC)
    img.paste(lay, (cx - c, cy - c), lay)


def signature(img, x, y, w=260, color=(20, 30, 110)):
    d = ImageDraw.Draw(img)
    pts = []
    for i in range(60):
        t = i / 59
        pts.append((x + t * w, y + math.sin(t * 11) * 28 * (1 - t * 0.5) + rnd.uniform(-4, 4)))
    d.line(pts, fill=color, width=4, joint="curve")
    d.line([(x + w * 0.1, y + 40), (x + w * 1.05, y + 22)], fill=color, width=3)


def stain(img, cx, cy, r):
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(150, 110, 60, 90), width=14)
    d.ellipse([cx - r + 10, cy - r + 10, cx + r - 10, cy + r - 10], fill=(170, 130, 80, 28))
    lay = lay.filter(ImageFilter.GaussianBlur(6))
    img.paste(lay, (0, 0), lay)


def scan(img, boxes, angle, scale, jpeg, noise=9, seed=0):
    """Grey paper, tilt, shadow, blur, noise, speckles, low resolution, JPEG. Boxes follow the tilt and scale."""
    import numpy as np

    r = random.Random(seed)
    a = np.asarray(img.convert("RGB")).astype(np.float32)
    paper = np.array([238, 234, 222], np.float32)
    a = a / 255.0 * paper  # white -> grey-beige paper, ink stays dark
    img = Image.fromarray(a.clip(0, 255).astype("uint8"))
    img = img.rotate(angle, resample=Image.BICUBIC, fillcolor=(205, 203, 196))
    a = np.asarray(img).astype(np.float32)
    h, w = a.shape[:2]
    shade = np.linspace(0.72, 1.0, 140)  # scanner lid shadow on the left edge
    a[:, :140] *= shade[None, :, None]
    a += np.random.default_rng(seed).normal(0, noise, a.shape)
    img = Image.fromarray(a.clip(0, 255).astype("uint8"))
    d = ImageDraw.Draw(img)
    for _ in range(900):  # dust and toner speckles
        x, y = r.randrange(w), r.randrange(h)
        s = r.choice((1, 1, 2, 3))
        d.ellipse([x, y, x + s, y + s], fill=(r.randint(30, 90),) * 3)
    img = img.filter(ImageFilter.GaussianBlur(0.9))
    img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
    import io

    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=jpeg)
    img = Image.open(buf).convert("RGB")
    # boxes: rotate the 4 corners around the centre like PIL (counter-clockwise for a positive angle)
    cx, cy, t = W / 2, H / 2, math.radians(angle)
    out = {}
    for k, (x1, y1, x2, y2) in boxes.items():
        pts = []
        for x, y in ((x1, y1), (x2, y1), (x1, y2), (x2, y2)):
            dx, dy = x - cx, y - cy
            pts.append((cx + dx * math.cos(t) + dy * math.sin(t), cy - dx * math.sin(t) + dy * math.cos(t)))
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        out[k] = [round(min(xs) / W, 4), round(min(ys) / H, 4), round(max(xs) / W, 4), round(max(ys) / H, 4)]
    return img, out


# ------------------------------------------------------------------ documents
PRODUCTS = [("Ramette papier A4 80 g\nboîte de 5", 62.5), ("Toner laser noir\nréf. TN-2420", 89.0), ("Clé USB 64 Go", 24.9),
            ("Souris sans fil\nergonomique", 18.5), ("Câble HDMI 2 m", 9.8), ("Classeur à levier\ndos 75 mm", 4.75),
            ("Calculatrice\nimprimante", 127.0), ("Agenda 2027", 15.6), ("Lampe de bureau LED", 39.9), ("Casque audio\navec micro", 56.0),
            ("Rallonge 5 prises\nparafoudre", 21.4), ("Tapis de souris", 6.3), ("Stylo bille bleu\n(boîte de 50)", 17.25),
            ("Chemise cartonnée\n(paquet de 100)", 22.8), ("Disque dur externe\n1 To", 189.0), ("Webcam HD", 74.5),
            ("Onduleur 650 VA", 245.0), ("Multiprise USB", 33.9)]


def invoice_dense():
    """Facture dense: 2-col header, client in a box, 17 lines with 2 TVA rates and discounts, long totals, stamp ON totals."""
    p = Page()
    fb, fn, fs, fsmall = font("arialbd.ttf", 46), font("arial.ttf", 24), font("arialbd.ttf", 24), font("arial.ttf", 20)
    p.text((90, 70), "MEDITEC FOURNITURES SARL", fb, (20, 60, 120))
    for i, s in enumerate(["Zone industrielle Poulina, lot 14 — 2033 Mégrine", "MF : 1478523/K/A/M/000 · RC : B0912352019",
                           "Tél : 71 425 880 · Fax : 71 425 881 · contact@meditec.tn"]):
        p.text((90, 135 + i * 30), s, fsmall, GREY)
    p.d.rectangle([980, 70, 1564, 290], outline=LINE, width=2)
    p.text((1000, 84), "CLIENT", fs, GREY)
    p.text((1000, 122), "Polyclinique Les Jasmins", fs, keep="Polyclinique Les Jasmins")
    p.text((1000, 160), "Avenue Taïeb Mhiri, 4000 Sousse", fn)
    p.label_value(1000, 198, "MF client :", "0987412/B/N/P/000", fn, fn)
    p.label_value(1000, 236, "Code client :", "CL-00417", fn, fn)
    p.text((90, 330), "FACTURE", font("arialbd.ttf", 54))
    y = 420
    infos = [("N° facture :", "FV26-01873"), ("Date :", "14/11/2026"), ("Échéance :", "14/12/2026"),
             ("Bon de commande :", "BC-5521/26"), ("Mode de règlement :", "Virement 30 jours"), ("Représentant :", "S. Mabrouk")]
    for i, (lab, val) in enumerate(infos):
        x = 90 if i % 2 == 0 else 860
        p.label_value(x, y + (i // 2) * 40, lab, val, fn, fs)
    rows, truth_rows = [], []
    for i, k in enumerate([0, 1, 2, 3, 5, 6, 7, 9, 10, 12, 13, 14, 15, 16, 17, 4, 11]):
        name, pu = PRODUCTS[k]
        q = rnd.randint(1, 24)
        rem = rnd.choice([0, 0, 5, 10, 15])
        tva = 7 if k in (0, 5, 7, 12, 13) else 19
        net = round(pu * (1 - rem / 100), 3)
        tot = round(net * q, 3)
        rows.append([f"A{100 + k:03d}", name, str(q), money(pu), f"{rem} %", f"{tva} %", money(tot)])
        truth_rows.append({"ref": f"A{100 + k:03d}", "designation": name.replace("\n", " "), "quantite": q, "pu": pu,
                           "remise": rem, "tva": tva, "total": tot})
    y = p.table(90, 560, [120, 560, 90, 170, 120, 100, 314], ["Réf.", "Désignation", "Qté", "P.U. HT", "Rem.", "TVA", "Montant HT"],
                rows, fs, fsmall, row_h=40, align=["l", "l", "r", "r", "r", "r", "r"])
    ht = round(sum(r["total"] for r in truth_rows), 3)
    rg = round(ht * 0.02, 3)
    net_ht = round(ht - rg, 3)
    fodec = round(net_ht * 0.01, 3)
    b7 = round(sum(r["total"] for r in truth_rows if r["tva"] == 7) * 0.98, 3)
    b19 = round(net_ht - b7, 3)
    t7, t19 = round(b7 * 0.07, 3), round((b19 + fodec) * 0.19, 3)
    ttc = round(net_ht + fodec + t7 + t19 + 1.0, 3)
    tots = [("Total HT", ht), ("Remise globale 2 %", rg), ("Net HT", net_ht), ("FODEC 1 %", fodec), ("TVA 7 %", t7),
            ("TVA 19 %", t19), ("Timbre fiscal", 1.0), ("Net à payer TTC", ttc)]
    ty = y + 40
    p.table(1004, ty, [300, 260], ["Récapitulatif", "Montant"], [[a, money(b)] for a, b in tots], fs, fn, row_h=40,
            align=["l", "r"])
    p.text((90, ty + 10), "Base TVA 7 % : " + money(b7), fsmall, GREY)
    p.text((90, ty + 40), "Base TVA 19 % : " + money(b19 + fodec), fsmall, GREY)
    p.text((90, ty + 100), "Arrêtée la présente facture à la somme de :", fsmall)
    p.text((90, ty + 130), "deux mille ... dinars (voir montant en chiffres)", font("ariali.ttf", 20))
    p.text((90, H - 140), "RIB : 08 006 0123456789012 34 — BIAT Mégrine · Pénalité de retard 1 % par mois", fsmall, GREY)
    stamp(p.img, 1260, ty + 250, 120, ["MEDITEC", "FOURNITURES", "MF 1478523/K"])
    signature(p.img, 1150, ty + 300)
    truth = {"kind": "invoice", "header": {"numero": "FV26-01873", "date": "14/11/2026", "client": "Polyclinique Les Jasmins",
                                           "echeance": "14/12/2026", "commande": "BC-5521/26", "mf_client": "0987412/B/N/P/000"},
             "rows": truth_rows, "totals": {"total_ht": ht, "remise": rg, "net_ht": net_ht, "fodec": fodec, "tva7": t7,
                                             "tva19": t19, "timbre": 1.0, "ttc": ttc}}
    return p, truth, dict(angle=1.3, scale=0.72, jpeg=40, seed=1)


def invoice_nogrid_handwritten():
    """No ruled table, client on the right, blue handwriting across the page, coffee stain over the table."""
    p = Page()
    fb, fn, fs = font("timesbd.ttf", 50), font("times.ttf", 27), font("timesbd.ttf", 27)
    p.text((W - 90, 80), "Atelier Ben Salah & Fils", fb, anchor="ra")
    p.text((W - 90, 145), "Menuiserie aluminium — 12 rue de Marseille, Tunis", fn, GREY, anchor="ra")
    p.text((W - 90, 180), "MF 0745123/M/A/000 — 98 120 457", fn, GREY, anchor="ra")
    p.text((90, 280), "Facture n°", fs)
    p.text((235, 280), "386/2026", fs, keep="386/2026")
    p.text((90, 325), "Tunis, le", fn)
    p.text((205, 325), "02/09/2026", fn, keep="02/09/2026")
    p.text((980, 280), "Doit :", fs)
    p.text((1060, 280), "Café Le Panorama", fs, keep="Café Le Panorama")
    p.text((1060, 320), "Route de la Marsa km 9", fn)
    p.text((1060, 360), "Gammarth", fn)
    items = [("Fenêtre coulissante\n120 x 100 cm", 2, 640.0), ("Porte-fenêtre 2 vantaux", 1, 1180.0),
             ("Moustiquaire enroulable", 3, 95.5), ("Pose et réglage\n(forfait)", 1, 350.0), ("Joint silicone (tube)", 6, 8.75),
             ("Volet roulant\nmotorisé", 2, 720.0), ("Déplacement", 1, 40.0)]
    rows, tr = [], []
    for name, q, pu in items:
        tot = round(q * pu, 3)
        rows.append([name, str(q), money(pu), money(tot)])
        tr.append({"designation": name.replace("\n", " "), "quantite": q, "pu": pu, "total": tot})
    y = p.table(90, 470, [760, 140, 280, 294], ["Désignation", "Quantité", "Prix unitaire", "Montant"], rows,
                fs, fn, row_h=52, grid=False, align=["l", "r", "r", "r"])
    ht = round(sum(r["total"] for r in tr), 3)
    tva = round(ht * 0.19, 3)
    ttc = round(ht + tva + 1, 3)
    y += 50
    for i, (a, b) in enumerate([("Total hors taxes", ht), ("T.V.A. 19 %", tva), ("Droit de timbre", 1.0), ("Total T.T.C.", ttc)]):
        p.text((1100, y + i * 46), a, fs if i == 3 else fn)
        p.text((W - 90, y + i * 46), money(b), fs if i == 3 else fn, anchor="ra")
    hand = font("Inkfree.ttf", 46)
    p.text((160, y + 40), "Payé par chèque n° 4471", hand, BLUE)
    p.text((160, y + 100), "le 05/09 — reste 0", hand, BLUE)
    p.d.line([(1080, y + 4 * 46 + 10), (W - 90, y + 4 * 46 + 14)], fill=BLUE, width=4)
    stain(p.img, 1180, 760, 150)
    signature(p.img, 250, y + 260)
    truth = {"kind": "invoice", "header": {"numero": "386/2026", "date": "02/09/2026", "client": "Café Le Panorama"},
             "rows": tr, "totals": {"total_ht": ht, "tva": tva, "timbre": 1.0, "ttc": ttc}}
    return p, truth, dict(angle=-1.6, scale=0.68, jpeg=38, seed=2)


def delivery_two_tables_ticks():
    """Bon de livraison: articles + emballages consignés + tick boxes + signature, small print."""
    p = Page()
    fb, fn, fs, fx = font("calibrib.ttf", 46), font("calibri.ttf", 25), font("calibrib.ttf", 25), font("calibri.ttf", 22)
    p.text((90, 70), "BON DE LIVRAISON", fb)
    p.text((90, 130), "Distribution Sahel Boissons — Sahloul, Sousse", fn, GREY)
    p.label_value(1000, 80, "BL N° :", "BL-260934", fn, fs)
    p.label_value(1000, 120, "Date :", "27/10/2026", fn, fs)
    p.label_value(1000, 160, "Chauffeur :", "Hatem Gharbi", fn, fs)
    p.label_value(1000, 200, "Véhicule :", "182 TU 4471", fn, fs)
    p.label_value(90, 230, "Livré à :", "Supérette Assalem", fn, fs)
    p.label_value(90, 270, "Adresse :", "Cité Erriadh, Monastir", fn, fn)
    arts = [("Eau minérale 1,5 L (pack 6)", 40, 3.6), ("Jus d'orange 1 L", 24, 2.85), ("Boisson gazeuse 33 cl (x24)", 15, 14.4),
            ("Lait UHT demi-écrémé 1 L", 60, 1.35), ("Yaourt nature (x12)", 18, 4.2), ("Eau gazeuse 1 L", 12, 1.95),
            ("Café moulu 250 g", 20, 6.75), ("Thé vert 100 g", 25, 3.1), ("Sucre 1 kg", 30, 1.4), ("Huile de tournesol 1 L", 16, 5.9)]
    rows, tr = [], []
    for name, q, pu in arts:
        tot = round(q * pu, 3)
        rows.append([name, str(q), money(pu), money(tot)])
        tr.append({"designation": name, "quantite": q, "pu": pu, "total": tot})
    y = p.table(90, 340, [700, 150, 260, 364], ["Article", "Qté livrée", "P.U.", "Montant"], rows, fs, fx, row_h=40,
                align=["l", "r", "r", "r"])
    ht = round(sum(r["total"] for r in tr), 3)
    p.text((1100, y + 20), "Total :", fs)
    p.text((W - 90, y + 20), money(ht), fs, anchor="ra")
    y += 100
    p.text((90, y), "Emballages consignés", fs)
    emb = [("Caisse plastique", "12", "2,500", "30,000"), ("Palette bois", "2", "12,000", "24,000"),
           ("Bouteille verre 1 L", "48", "0,300", "14,400"), ("Fût 30 L", "1", "45,000", "45,000")]
    y = p.table(90, y + 45, [600, 200, 300, 374], ["Emballage", "Nombre", "Consigne", "Montant"], [list(e) for e in emb],
                fs, fx, row_h=40, align=["l", "r", "r", "r"])
    y += 50
    p.text((90, y), "État de la livraison :", fs)
    x = 400
    for lab, on in (("Complète", False), ("Partielle", True), ("Refusée", False)):
        x = p.tick(x, y - 4, lab, on, fn)
    y += 70
    p.text((90, y), "Paiement :", fs)
    x = 400
    for lab, on in (("Espèces", True), ("Chèque", False), ("À crédit", False)):
        x = p.tick(x, y - 4, lab, on, fn)
    y += 90
    p.text((90, y), "Réserves du client :", fs)
    p.text((380, y - 8), "2 packs d'eau abîmés", font("segoepr.ttf", 32), BLUE)
    p.text((90, y + 120), "Signature du client", fn, GREY)
    p.text((1000, y + 120), "Signature du chauffeur", fn, GREY)
    signature(p.img, 110, y + 180)
    signature(p.img, 1020, y + 170, 220)
    truth = {"kind": "invoice", "header": {"numero": "BL-260934", "date": "27/10/2026", "client": "Supérette Assalem",
                                           "chauffeur": "Hatem Gharbi", "vehicule": "182 TU 4471"},
             "rows": tr, "totals": {"total": ht},
             "tables": {"Emballages consignés": [{"emballage": e[0], "nombre": e[1], "consigne": e[2], "montant": e[3]} for e in emb]},
             "ticks": {"État de la livraison": ["Partielle"], "Paiement": ["Espèces"]}}
    return p, truth, dict(angle=0.9, scale=0.70, jpeg=42, seed=3)


def form_handwritten():
    """Administrative form with dotted lines, handwritten values in 2 pen styles, tick boxes and a family table."""
    p = Page()
    fb, fn, fs = font("arialbd.ttf", 40), font("arial.ttf", 25), font("arialbd.ttf", 25)
    h1, h2 = font("Inkfree.ttf", 40), font("segoepr.ttf", 34)
    p.text((W / 2, 80), "RÉPUBLIQUE TUNISIENNE — MUNICIPALITÉ DE NABEUL", font("arialbd.ttf", 28), anchor="ma")
    p.text((W / 2, 140), "DEMANDE D'AUTORISATION DE TRAVAUX", fb, anchor="ma")
    p.text((W / 2, 200), "(à remplir lisiblement)", font("ariali.ttf", 22), GREY, anchor="ma")
    fields = [("Nom et prénom du demandeur", "Amira Khelifi", h1), ("N° CIN", "09 874 512", h2),
              ("Adresse", "15 rue des Orangers, Dar Chaabane", h1), ("Téléphone", "22 315 908", h2),
              ("Nature des travaux", "Extension étage + clôture", h1), ("Superficie (m²)", "86", h2),
              ("Date prévue de début", "01/12/2026", h2), ("Durée (mois)", "5", h1), ("Architecte", "Bureau Zarrouk", h1)]
    y, truth_f = 290, {}
    for lab, val, hf in fields:
        b = p.text((90, y), lab + " :", fn)
        p.d.line([(b[2] + 12, y + 30), (W - 90, y + 30)], fill=(150, 150, 150), width=2)
        for xx in range(b[2] + 12, W - 90, 14):
            p.d.point((xx, y + 30), fill="white")
        p.text((b[2] + 40, y - 18), val, hf, BLUE, keep=val)
        truth_f[lab] = val
        y += 78
    y += 20
    p.text((90, y), "Type de bâtiment :", fs)
    x = 420
    for lab, on in (("Habitation", True), ("Commerce", False), ("Industriel", False), ("Agricole", False)):
        x = p.tick(x, y - 4, lab, on, fn)
    y += 70
    p.text((90, y), "Pièces jointes :", fs)
    x = 420
    for lab, on in (("Plan", True), ("Titre foncier", True), ("Photos", False), ("Devis", True)):
        x = p.tick(x, y - 4, lab, on, fn)
    y += 100
    p.text((90, y), "Personnes résidant au logement", fs)
    fam = [("Khelifi Amira", "Demandeur", "1984"), ("Khelifi Sami", "Époux", "1980"), ("Khelifi Yasmine", "Fille", "2012"),
           ("Khelifi Adam", "Fils", "2016")]
    y = p.table(90, y + 45, [700, 400, 374], ["Nom et prénom", "Lien", "Année de naissance"], [list(f) for f in fam],
                fs, h2, row_h=56, align=["l", "l", "c"])
    p.text((90, y + 60), "Fait à Nabeul, le", fn)
    p.text((330, y + 42), "18/11/2026", h1, BLUE, keep="18/11/2026")
    p.text((1050, y + 60), "Signature :", fn)
    signature(p.img, 1220, y + 80)
    stamp(p.img, 1330, 360, 110, ["MUNICIPALITÉ", "DE NABEUL", "REÇU LE"], color=(170, 40, 50), angle=12)
    truth = {"kind": "form", "header": truth_f | {"Fait le": "18/11/2026"},
             "tables": {"Personnes": [{"nom": a, "lien": b, "annee": c} for a, b, c in fam]},
             "ticks": {"Type de bâtiment": ["Habitation"], "Pièces jointes": ["Plan", "Titre foncier", "Devis"]}}
    return p, truth, dict(angle=-1.1, scale=0.66, jpeg=36, seed=4)


def utility_three_tables():
    """Energy bill style: small print, 2-column layout, consumption + taxes + history tables, amount due box."""
    p = Page()
    fb, fn, fs, fx = font("arialbd.ttf", 36), font("arial.ttf", 22), font("arialbd.ttf", 22), font("arial.ttf", 19)
    p.d.rectangle([0, 0, W, 150], fill=(0, 92, 150))
    p.text((90, 50), "Société Nationale d'Énergie (fictive)", font("arialbd.ttf", 40), (255, 255, 255))
    p.text((90, 200), "FACTURE D'ÉLECTRICITÉ ET DE GAZ", fb)
    left = [("Référence client :", "25395 821 5"), ("N° facture :", "76231092"), ("Période :", "Sept. - Oct. 2026"),
            ("Date limite de paiement :", "05/12/2026")]
    for i, (a, b) in enumerate(left):
        p.label_value(90, 270 + i * 36, a, b, fn, fs)
    p.d.rectangle([900, 250, 1564, 420], outline=LINE, width=2)
    p.text((920, 262), "Abonné", fn, GREY)
    p.text((920, 296), "M. Walid Mansouri", fs, keep="M. Walid Mansouri")
    p.text((920, 330), "Résidence El Yasmine B12", fn)
    p.text((920, 362), "Menzah 6, Ariana", fn)
    p.d.rectangle([900, 440, 1564, 540], fill=(255, 240, 200), outline=LINE, width=2)
    p.text((920, 458), "MONTANT À PAYER", fs)
    p.text((1544, 490), "187,452 DT", font("arialbd.ttf", 40), anchor="ra", keep="187,452 DT")
    y = 580
    p.text((90, y), "Consommation électricité", fs)
    cons = [["Tranche 1 (0-200 kWh)", "200", "0,176", "35,200"], ["Tranche 2 (201-300 kWh)", "100", "0,218", "21,800"],
            ["Tranche 3 (> 300 kWh)", "147", "0,341", "50,127"]]
    y = p.table(90, y + 35, [600, 260, 300, 314], ["Tranche", "kWh", "Prix unitaire", "Montant"], cons, fs, fx, row_h=38,
                align=["l", "r", "r", "r"])
    y += 40
    p.text((90, y), "Consommation gaz", fs)
    gaz = [["Gaz naturel", "62", "0,412", "25,544"]]
    y = p.table(90, y + 35, [600, 260, 300, 314], ["Désignation", "m³", "Prix unitaire", "Montant"], gaz, fs, fx, row_h=38,
                align=["l", "r", "r", "r"])
    y += 40
    p.text((90, y), "Taxes et redevances", fs)
    tax = [["Redevance fixe", "", "", "6,400"], ["Contribution CL", "447", "0,005", "2,235"], ["Contribution RTT", "4", "0,800", "3,200"],
           ["FTE", "447", "0,005", "2,235"], ["TVA 13 %", "", "", "26,021"], ["Arrondi précédent", "", "", "-0,310"]]
    y = p.table(90, y + 35, [600, 260, 300, 314], ["Libellé", "Quantité", "Taux", "Montant"], tax, fs, fx, row_h=36,
                align=["l", "r", "r", "r"])
    y += 40
    p.text((90, y), "Historique de consommation (kWh)", fs)
    hist = [["Mai-Juin 2026", "398", "52"], ["Juil.-Août 2026", "612", "18"], ["Sept.-Oct. 2026", "447", "62"]]
    y = p.table(90, y + 35, [600, 400, 474], ["Période", "Électricité (kWh)", "Gaz (m³)"], hist, fs, fx, row_h=36,
                align=["l", "r", "r"])
    p.text((90, H - 120), "Payable en ligne, à la poste ou dans nos agences. Code de paiement : 0012 7623 1092 4471",
           fx, GREY)
    stain(p.img, 400, 1250, 120)
    truth = {"kind": "invoice", "header": {"numero": "76231092", "reference": "25395 821 5", "client": "M. Walid Mansouri",
                                           "date_limite": "05/12/2026", "montant": "187,452"},
             "rows": [{"designation": r[0], "quantite": int(r[1]), "pu": r[2], "total": r[3]} for r in cons],
             "totals": {"montant": 187.452},
             "tables": {"Consommation gaz": [{"d": g[0], "q": g[1], "pu": g[2], "m": g[3]} for g in gaz],
                        "Taxes et redevances": [{"l": t[0], "q": t[1], "pu": t[2], "m": t[3]} for t in tax],
                        "Historique": [{"p": h[0], "e": h[1], "g": h[2]} for h in hist]}}
    return p, truth, dict(angle=0.8, scale=0.74, jpeg=45, seed=5)


def invoice_tiny_print_landscape_cols():
    """Wide 9-column table in 9-pt print, credit note lines (negative), header split in 3 columns."""
    p = Page()
    fb, fn, fs, fx = font("arialbd.ttf", 38), font("arial.ttf", 21), font("arialbd.ttf", 19), font("arial.ttf", 17)
    p.text((90, 70), "GROUPE TEXTILE DU CAP BON", fb)
    p.text((90, 120), "Usine de Korba — MF 1203458/P/A/M/000", fn, GREY)
    cols3 = [("Facture N°", "GTC-2026-1147"), ("Date", "30/11/2026"), ("Client", "Boutique Elyssa Mode")]
    for i, (a, b) in enumerate(cols3):
        x = 90 + i * 500
        p.d.rectangle([x, 190, x + 470, 280], outline=LINE, width=2)
        p.text((x + 14, 200), a, fn, GREY)
        p.text((x + 14, 235), b, font("arialbd.ttf", 26), keep=b)
    rows, tr = [], []
    items = [("CHM-01", "Chemise lin blanc", "M", 24, 38.5, 0), ("CHM-02", "Chemise lin bleu", "L", 18, 38.5, 5),
             ("PNT-11", "Pantalon chino beige", "40", 30, 52.0, 10), ("PNT-12", "Pantalon chino noir", "42", 12, 52.0, 10),
             ("ROB-07", "Robe été fleurie", "S", 20, 64.9, 0), ("VST-03", "Veste légère", "M", 8, 119.0, 15),
             ("TSH-21", "T-shirt coton (lot 3)", "L", 40, 27.6, 0), ("JUP-05", "Jupe plissée", "38", 15, 45.0, 5),
             ("RET-09", "Retour : chemise défaut", "M", -3, 38.5, 0), ("ECH-01", "Échantillons gratuits", "—", 6, 0.0, 0),
             ("CRT-02", "Ceinture cuir", "U", 25, 22.4, 0), ("FUL-04", "Foulard soie", "U", 14, 31.9, 5),
             ("PYJ-02", "Pyjama coton", "M", 10, 48.0, 0), ("SHT-08", "Short lin", "40", 22, 33.5, 10)]
    for ref, name, size, q, pu, rem in items:
        net = round(pu * (1 - rem / 100), 3)
        tot = round(net * q, 3)
        rows.append([ref, name, size, str(q), money(pu), f"{rem}", money(net), "19", money(tot)])
        tr.append({"ref": ref, "designation": name, "quantite": q, "pu": pu, "remise": rem, "total": tot})
    y = p.table(90, 330, [120, 420, 80, 90, 150, 90, 150, 70, 304],
                ["Réf", "Article", "Taille", "Qté", "P.U.", "Rem%", "P.U. net", "TVA", "Total HT"], rows, fs, fx, row_h=34,
                align=["l", "l", "c", "r", "r", "r", "r", "r", "r"])
    ht = round(sum(r["total"] for r in tr), 3)
    tva = round(ht * 0.19, 3)
    ttc = round(ht + tva + 1, 3)
    y += 30
    for i, (a, b) in enumerate([("Total HT", ht), ("TVA 19 %", tva), ("Timbre", 1.0), ("Total TTC", ttc)]):
        p.text((1150, y + i * 36), a, fs)
        p.text((W - 90, y + i * 36), money(b), fx, anchor="ra")
    p.text((90, y + 10), "Conditions : paiement à 60 jours fin de mois.", fx, GREY)
    p.text((90, y + 40), "Les retours sont déduits de la présente facture.", fx, GREY)
    stamp(p.img, 1350, y + 90, 100, ["GTC", "KORBA", "COMPTABILITÉ"], angle=-25)
    truth = {"kind": "invoice", "header": {"numero": "GTC-2026-1147", "date": "30/11/2026", "client": "Boutique Elyssa Mode"},
             "rows": tr, "totals": {"total_ht": ht, "tva": tva, "timbre": 1.0, "ttc": ttc}}
    return p, truth, dict(angle=1.5, scale=0.78, jpeg=42, seed=6)


DOCS = {"facture_dense_tampon": invoice_dense, "facture_sans_grille_manuscrit": invoice_nogrid_handwritten,
        "bon_livraison_2_tableaux_cases": delivery_two_tables_ticks, "formulaire_manuscrit_mairie": form_handwritten,
        "releve_energie_3_tableaux": utility_three_tables, "facture_petite_police_9_colonnes": invoice_tiny_print_landscape_cols}

if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    (OUT / "_clean").mkdir(exist_ok=True)
    allt = {}
    for name, make in DOCS.items():
        p, truth, sc = make()
        p.img.save(OUT / "_clean" / f"{name}.png")
        keep = {v: b for v, b in p.boxes.items() if v in {str(x) for x in truth["header"].values()}}
        img, boxes = scan(p.img, keep, **sc)
        img.save(OUT / f"{name}.png")
        truth["boxes"] = boxes
        allt[name] = truth
        print(name, img.size, "boîtes:", len(boxes), "/", len(truth["header"]))
    (OUT / "truth.json").write_text(json.dumps(allt, ensure_ascii=False, indent=1), encoding="utf-8")
