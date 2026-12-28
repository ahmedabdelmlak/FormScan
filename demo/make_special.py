"""Special test documents asked by the owner (2026-11-19), all fictional:
- French invoices WITHOUT header (the page starts with the table) and WITHOUT totals at the end (table only),
- Arabic invoices (right-to-left, Arabic labels, Western digits as in Tunisia), one bilingual French/Arabic,
- a special form in French and in Arabic: name, numbers (CIN, phone, amount), a table, tick-box choices.
Each in a clean copy and a scanned copy (demo/make_hard_scan.scan).
python demo/make_special.py -> demo/special/<name>.png, <name>_scan.png, truth.json
"""
import json
import random
import sys
from pathlib import Path

import arabic_reshaper
from bidi.algorithm import get_display

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from make_hard_scan import BLUE, GREY, INK, Page, font, money, scan, signature, stamp  # noqa: E402

OUT = HERE / "special"
rnd = random.Random(1911)
W = 1654
AR = "C:/Windows/Fonts/NotoNaskhArabic-Regular.ttf"
ARB = "C:/Windows/Fonts/NotoNaskhArabic-Bold.ttf"


def ar(s):
    return get_display(arabic_reshaper.reshape(s))


def arfont(size, bold=False):
    from PIL import ImageFont
    return ImageFont.truetype(ARB if bold else AR, size)


PRODUCTS = [("Ramette papier A4", 12.5), ("Toner laser noir", 89.0), ("Clé USB 64 Go", 24.9), ("Souris sans fil", 18.5),
            ("Câble HDMI 2 m", 9.8), ("Classeur à levier", 4.75), ("Calculatrice", 27.0), ("Agenda 2027", 15.6)]
AR_PRODUCTS = [("ورق طباعة A4", 12.5), ("حبر طابعة أسود", 89.0), ("مفتاح USB سعة 64", 24.9), ("فأرة لاسلكية", 18.5),
               ("كابل HDMI طول 2 م", 9.8), ("ملف بلاستيكي", 4.75), ("آلة حاسبة", 27.0), ("مفكرة 2027", 15.6)]


def rows_of(products, n):
    out = []
    for name, pu in rnd.sample(products, n):
        q = rnd.randint(2, 30)
        out.append((name, q, pu, round(q * pu, 3)))
    return out


def fr_table(p, y, rows, grid=True):
    body = [[name, str(q), money(pu), money(t)] for name, q, pu, t in rows]
    return p.table(90, y, [760, 160, 260, 294], ["Désignation", "Qté", "P.U. HT", "Montant HT"], body,
                   font("arialbd.ttf", 26), font("arial.ttf", 25), row_h=50, grid=grid, align=["l", "r", "r", "r"])


def truth_rows(rows):
    return [{"designation": n, "quantite": q, "pu": pu, "total": t} for n, q, pu, t in rows]


# ------------------------------------------------------------------ French invoices without header / without totals
def fr_no_header():
    """Page 2 of an invoice, or a copy cut at the top: no supplier, no number, no client: the table first."""
    p = Page()
    rows = rows_of(PRODUCTS, 7)
    y = fr_table(p, 120, rows)
    ht = round(sum(r[3] for r in rows), 3)
    tva, ttc = round(ht * 0.19, 3), round(ht * 1.19 + 1, 3)
    p.table(1004, y + 40, [300, 260], ["Récapitulatif", "Montant"],
            [["Total HT", money(ht)], ["TVA 19 %", money(tva)], ["Timbre", "1,000"], ["Total TTC", money(ttc)]],
            font("arialbd.ttf", 24), font("arial.ttf", 24), row_h=44, align=["l", "r"])
    return p, {"kind": "invoice", "langue": "fr", "header": {}, "rows": truth_rows(rows),
               "totals": {"ht": ht, "tva": tva, "ttc": ttc}}


def fr_no_header_no_grid():
    p = Page()
    rows = rows_of(PRODUCTS, 8)
    p.text((90, 90), "Suite des articles", font("ariali.ttf", 24), GREY)
    y = fr_table(p, 150, rows, grid=False)
    ht = round(sum(r[3] for r in rows), 3)
    tva, ttc = round(ht * 0.19, 3), round(ht * 1.19 + 1, 3)
    for i, (a, b) in enumerate([("Total HT", ht), ("TVA 19 %", tva), ("Timbre", 1.0), ("Net à payer", ttc)]):
        p.text((1100, y + 50 + i * 44), a, font("arial.ttf", 25))
        p.text((W - 90, y + 50 + i * 44), money(b), font("arial.ttf", 25), anchor="ra")
    return p, {"kind": "invoice", "langue": "fr", "header": {}, "rows": truth_rows(rows),
               "totals": {"ht": ht, "tva": tva, "ttc": ttc}}


def header_block(p, num, date, client):
    p.text((90, 70), "ÉLECTRO SAHEL SARL", font("arialbd.ttf", 44), (20, 60, 120))
    p.text((90, 130), "Route de Tunis km 4, Sousse — MF 1122334/A/M/000", font("arial.ttf", 22), GREY)
    p.text((90, 230), "FACTURE N° " + num, font("arialbd.ttf", 40))
    p.label_value(90, 300, "Date :", date, font("arial.ttf", 26), font("arialbd.ttf", 26))
    p.label_value(980, 230, "Client :", client, font("arial.ttf", 26), font("arialbd.ttf", 26))


def fr_no_totals():
    """Page 1 of a long invoice: header + table that goes on, no totals (they are on the next page)."""
    p = Page()
    header_block(p, "ES-4471", "02/11/2026", "Pharmacie El Amel")
    rows = rows_of(PRODUCTS, 8)
    y = fr_table(p, 420, rows)
    p.text((W - 90, y + 30), "à reporter page suivante…", font("ariali.ttf", 24), GREY, anchor="ra")
    return p, {"kind": "invoice", "langue": "fr", "header": {"numero": "ES-4471", "date": "02/11/2026",
                                                              "client": "Pharmacie El Amel"},
               "rows": truth_rows(rows), "totals": {}, "no_totals": True}


def fr_no_totals_short():
    """A delivery note: quantities only, no prices, no totals at all."""
    p = Page()
    header_block(p, "BL-0915", "15/11/2026", "Café Ennour")
    rows = [(n, rnd.randint(1, 40)) for n, _ in rnd.sample(PRODUCTS, 6)]
    y = p.table(90, 420, [1100, 374], ["Article", "Quantité livrée"], [[n, str(q)] for n, q in rows],
                font("arialbd.ttf", 26), font("arial.ttf", 25), row_h=50, align=["l", "r"])
    p.text((90, y + 80), "Signature du client :", font("arial.ttf", 24), GREY)
    signature(p.img, 380, y + 100)
    return p, {"kind": "invoice", "langue": "fr", "header": {"numero": "BL-0915", "date": "15/11/2026", "client": "Café Ennour"},
               "rows": [{"designation": n, "quantite": q} for n, q in rows], "totals": {}, "no_totals": True}


# ------------------------------------------------------------------ Arabic invoices
def ar_table(p, y, rows, titles=("المبلغ", "سعر الوحدة", "الكمية", "البيان")):
    """Right-to-left table: the description column is on the right."""
    widths = [300, 260, 180, 734]
    xs = [90]
    for w in widths:
        xs.append(xs[-1] + w)
    fb, fr_ = arfont(28, True), arfont(27)
    p.d.rectangle([90, y, xs[-1], y + 60], fill=(232, 236, 242))
    for i, t in enumerate(titles):
        p.text(((xs[i] + xs[i + 1]) / 2, y + 30), ar(t), fb, anchor="mm")
    yy = y + 60
    for name, q, pu, tot in rows:
        p.text((xs[1] - 14, yy + 10), money(tot), font("arial.ttf", 25), anchor="ra")
        p.text((xs[2] - 14, yy + 10), money(pu), font("arial.ttf", 25), anchor="ra")
        p.text((xs[3] - 14, yy + 10), str(q), font("arial.ttf", 25), anchor="ra")
        p.text((xs[4] - 14, yy + 2), ar(name), fr_, anchor="ra")
        yy += 52
        p.d.line([90, yy, xs[-1], yy], fill=(170, 175, 185), width=1)
    p.d.rectangle([90, y, xs[-1], yy], outline=(50, 55, 65), width=2)
    for x in xs[1:-1]:
        p.d.line([x, y, x, yy], fill=(50, 55, 65), width=2)
    return yy


def ar_invoice(bilingual=False):
    p = Page()
    fb, fn = arfont(46, True), arfont(28)
    p.text((W - 90, 60), ar("شركة النور للتجهيزات"), fb, (20, 60, 120), anchor="ra")
    p.text((W - 90, 135), ar("نهج الحبيب بورقيبة، صفاقس — المعرف الجبائي 1478523/K/A/M/000"), arfont(24), GREY, anchor="ra")
    num, date, client = ("2026/318", "21/11/2026", "مصحة الأمل") if not bilingual else ("F-2026-077", "08/12/2026", "مقهى الياسمين")
    title = "فاتورة عدد" if not bilingual else "فاتورة عدد  FACTURE N°"
    b = p.text((W - 90, 230), ar(title), arfont(40, True), anchor="ra")
    p.text((b[0] - 20, 236), num, font("arialbd.ttf", 38), anchor="ra", keep=num)
    b = p.text((W - 90, 310), ar("التاريخ :") + (" Date :" if bilingual else ""), fn, GREY, anchor="ra")
    p.text((b[0] - 16, 314), date, font("arial.ttf", 28), anchor="ra", keep=date)
    b = p.text((W - 90, 370), ar("الحريف :") + (" Client :" if bilingual else ""), fn, GREY, anchor="ra")
    p.text((b[0] - 16, 366), ar(client), arfont(30, True), anchor="ra")
    rows = rows_of(AR_PRODUCTS, 6)
    y = ar_table(p, 460, rows)
    ht = round(sum(r[3] for r in rows), 3)
    tva, ttc = round(ht * 0.19, 3), round(ht * 1.19 + 1, 3)
    labels = [("المجموع دون اعتبار الأداءات", ht), ("الأداء على القيمة المضافة 19 %", tva), ("الطابع الجبائي", 1.0),
              ("المبلغ الجملي", ttc)]
    if bilingual:
        labels = [(a + " / " + f, v) for (a, v), f in zip(labels, ("Total HT", "TVA 19 %", "Timbre", "Total TTC"))]
    yy = y + 50
    for a, v in labels:
        p.text((W - 90, yy), ar(a), arfont(27, a.startswith("المبلغ")), anchor="ra")
        p.text((480, yy + 4), money(v), font("arialbd.ttf" if a.startswith("المبلغ") else "arial.ttf", 27), anchor="ra")
        yy += 50
    stamp(p.img, 300, yy + 120, 110, ["AL NOUR", "SFAX", "1478523/K"], angle=-18)
    return p, {"kind": "invoice", "langue": "ar", "header": {"numero": num, "date": date, "client": client},
               "rows": [{"designation": n, "quantite": q, "pu": pu, "total": t} for n, q, pu, t in rows],
               "totals": {"ht": ht, "tva": tva, "ttc": ttc}}


# ------------------------------------------------------------------ the special form (French / Arabic)
def special_form_fr():
    p = Page()
    fl, fv = font("arial.ttf", 26), font("Inkfree.ttf", 40)
    p.text((W / 2, 70), "FICHE D'INSCRIPTION — CLUB SPORTIF (exemple fictif)", font("arialbd.ttf", 34), anchor="ma")
    vals = {"Nom et prénom": "Yassine Ben Romdhane", "N° CIN": "08 451 237", "Date de naissance": "14/03/1992",
            "Téléphone": "98 765 432", "Montant payé (DT)": "120,500", "Adresse": "12 rue de Carthage, Bizerte"}
    y = 170
    for lab, v in vals.items():
        b = p.text((90, y), lab + " :", fl)
        p.d.line([(b[2] + 12, y + 32), (W - 90, y + 32)], fill=(160, 160, 160), width=2)
        p.text((b[2] + 40, y - 14), v, fv, BLUE)
        y += 80
    y += 10
    p.text((90, y), "Discipline :", font("arialbd.ttf", 26))
    x = 330
    for lab, on in (("Football", False), ("Natation", True), ("Tennis", False), ("Judo", True)):
        x = p.tick(x, y - 4, lab, on, fl)
    y += 70
    p.text((90, y), "Niveau :", font("arialbd.ttf", 26))
    x = 330
    for lab, on in (("Débutant", False), ("Moyen", True), ("Avancé", False)):
        x = p.tick(x, y - 4, lab, on, fl, round_=True)
    y += 100
    p.text((90, y), "Séances choisies", font("arialbd.ttf", 26))
    seances = [("Lundi", "18:00", "2"), ("Mercredi", "19:30", "1"), ("Samedi", "10:00", "3")]
    y = p.table(90, y + 45, [600, 400, 474], ["Jour", "Heure", "Nombre de séances"], [list(s) for s in seances],
                font("arialbd.ttf", 26), font("Inkfree.ttf", 36), row_h=58, align=["l", "c", "c"])
    p.text((90, y + 60), "Signature :", fl)
    signature(p.img, 260, y + 80)
    return p, {"kind": "form", "langue": "fr", "header": vals,
               "tables": {"Séances": [{"j": a, "h": b, "n": c} for a, b, c in seances]},
               "ticks": {"Discipline": ["Natation", "Judo"], "Niveau": ["Moyen"]}}


def special_form_ar():
    p = Page()
    fl, fv = arfont(28), arfont(34, True)
    p.text((W / 2, 60), ar("استمارة ترسيم — نادي رياضي (مثال وهمي)"), arfont(38, True), anchor="ma")
    vals = [("الاسم واللقب", "ياسين بن رمضان", True), ("رقم بطاقة التعريف", "08451237", False),
            ("تاريخ الولادة", "14/03/1992", False), ("الهاتف", "98765432", False), ("المبلغ المدفوع (د)", "120,500", False),
            ("العنوان", "12 نهج قرطاج، بنزرت", True)]
    y = 170
    for lab, v, arabic in vals:
        b = p.text((W - 90, y), ar(lab + " :"), fl, anchor="ra")
        p.d.line([(90, y + 44), (b[0] - 12, y + 44)], fill=(160, 160, 160), width=2)
        if arabic:
            p.text((b[0] - 40, y - 4), ar(v), fv, BLUE, anchor="ra")
        else:
            p.text((b[0] - 40, y - 4), v, font("Inkfree.ttf", 40), BLUE, anchor="ra")
        y += 84
    y += 10

    def ticks_rtl(y, question, opts):
        b = p.text((W - 90, y), ar(question), arfont(28, True), anchor="ra")
        x = b[0] - 60
        for lab, on in opts:  # right to left: box on the right of its label
            box = [x - 30, y + 4, x, y + 34]
            p.d.rectangle(box, outline=(50, 55, 65), width=3)
            if on:
                p.d.line([box[0] + 4, box[1] + 6, box[2] - 3, box[3] - 5], fill=BLUE, width=5)
                p.d.line([box[2] - 5, box[1] + 3, box[0] + 5, box[3] - 2], fill=BLUE, width=5)
            lb = p.text((box[0] - 12, y), ar(lab), fl, anchor="ra")
            x = lb[0] - 50
    ticks_rtl(y, "الاختصاص :", [("كرة القدم", False), ("السباحة", True), ("التنس", False), ("الجيدو", True)])
    y += 80
    ticks_rtl(y, "المستوى :", [("مبتدئ", False), ("متوسط", True), ("متقدم", False)])
    y += 110
    p.text((W - 90, y), ar("الحصص المختارة"), arfont(28, True), anchor="ra")
    seances = [("الاثنين", "18:00", "2"), ("الأربعاء", "19:30", "1"), ("السبت", "10:00", "3")]
    y0 = y + 50
    widths = [474, 400, 600]
    xs = [90]
    for w in widths:
        xs.append(xs[-1] + w)
    p.d.rectangle([90, y0, xs[-1], y0 + 60], fill=(232, 236, 242))
    for i, t in enumerate(("عدد الحصص", "الساعة", "اليوم")):
        p.text(((xs[i] + xs[i + 1]) / 2, y0 + 30), ar(t), arfont(28, True), anchor="mm")
    yy = y0 + 60
    for day, hour, n in seances:
        p.text(((xs[0] + xs[1]) / 2, yy + 8), n, font("Inkfree.ttf", 36), BLUE, anchor="ma")
        p.text(((xs[1] + xs[2]) / 2, yy + 8), hour, font("Inkfree.ttf", 36), BLUE, anchor="ma")
        p.text((xs[3] - 16, yy + 2), ar(day), arfont(32, True), BLUE, anchor="ra")
        yy += 60
        p.d.line([90, yy, xs[-1], yy], fill=(170, 175, 185), width=1)
    p.d.rectangle([90, y0, xs[-1], yy], outline=(50, 55, 65), width=2)
    for x in xs[1:-1]:
        p.d.line([x, y0, x, yy], fill=(50, 55, 65), width=2)
    p.text((W - 90, yy + 60), ar("الإمضاء :"), fl, anchor="ra")
    signature(p.img, 1100, yy + 90)
    return p, {"kind": "form", "langue": "ar", "header": {lab: v for lab, v, _ in vals},
               "tables": {"الحصص": [{"j": a, "h": b, "n": c} for a, b, c in seances]},
               "ticks": {"الاختصاص": ["السباحة", "الجيدو"], "المستوى": ["متوسط"]}}


DOCS = {"fr_sans_entete": fr_no_header, "fr_sans_entete_sans_grille": fr_no_header_no_grid,
        "fr_sans_totaux": fr_no_totals, "fr_bon_livraison_sans_totaux": fr_no_totals_short,
        "ar_facture": lambda: ar_invoice(False), "ar_fr_facture_bilingue": lambda: ar_invoice(True),
        "formulaire_special_fr": special_form_fr, "formulaire_special_ar": special_form_ar}

if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    allt = {}
    for i, (name, make) in enumerate(DOCS.items()):
        p, t = make()
        p.img.save(OUT / f"{name}.png")
        s, _ = scan(p.img, {}, angle=(1.2, -0.8, 1.4, -1.1, 0.9, -1.3, 1.0, -0.9)[i], scale=0.72, jpeg=40, seed=60 + i)
        s.save(OUT / f"{name}_scan.png")
        allt[name] = t
        allt[f"{name}_scan"] = t
        print(name, t["langue"], t["kind"])
    (OUT / "truth.json").write_text(json.dumps(allt, ensure_ascii=False, indent=1), encoding="utf-8")
