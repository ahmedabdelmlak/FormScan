"""100 fictional invoices of ONE supplier (ALPHA BUREAU, same drawing as make_samples.py), like a real customer batch:
clean PNG, scans (grey, tilted, noisy, JPG), phone-like photos and a few PDFs. Truth (number, totals) in truth.json.
python demo/make_batch100.py   -> demo/batch100/
"""
import json
import random
from pathlib import Path

from PIL import Image, ImageFilter

HERE = Path(__file__).parent
src = (HERE / "make_samples.py").read_text(encoding="utf-8").split("\nout = HERE")[0]  # only the drawing code
ns = {"__file__": str(HERE / "make_samples.py")}
exec(src, ns)
draw = ns["draw"]

rng = random.Random(100)
CLIENTS = [("MAGASIN NOUR", "Avenue des Fleurs, Sousse"), ("LIBRAIRIE ENNAJAH", "Rue du Marché, Nabeul"),
           ("CABINET EL AMEL", "Rue de la Paix, Sfax"), ("ÉCOLE AL MANAR", "Cité Olympique, Tunis"),
           ("PHARMACIE CENTRALE", "Avenue Habib Bourguiba, Monastir"), ("SOCIÉTÉ BEN SALAH", "Route de Gabès, Sfax"),
           ("CLINIQUE LES OLIVIERS", "Rue Ibn Khaldoun, Bizerte"), ("AGENCE VOYAGES SAFIR", "Rue de Marseille, Tunis")]
ITEMS = [("PAP-A4", "Ramette papier A4 80g", 12.500), ("STY-BL", "Stylo bille bleu (boîte de 50)", 18.900),
         ("CLA-L8", "Classeur levier dos 8 cm", 4.750), ("AGR-24", "Agrafeuse 24/6", 9.800),
         ("ENC-HP", "Cartouche encre noire", 64.000), ("CAH-96", "Cahier 96 pages", 1.350),
         ("CRA-HB", "Crayon HB (boîte de 12)", 4.500), ("GOM-BL", "Gomme blanche", 0.450),
         ("ENV-C4", "Enveloppe kraft C4 (x250)", 31.500), ("SUR-JA", "Surligneur jaune (x10)", 7.200),
         ("POC-PL", "Pochette plastique (x100)", 5.900), ("CLE-32", "Clé USB 32 Go", 19.000),
         ("TAB-BL", "Tableau blanc 90x60", 89.000), ("PAP-A3", "Ramette papier A3 80g", 24.000)]


def scan(im, k):
    im = im.convert("L").rotate(rng.uniform(-1.6, 1.6), expand=False, fillcolor=255, resample=Image.BICUBIC)
    im = im.resize((im.width * 2 // 3, im.height * 2 // 3)).filter(ImageFilter.GaussianBlur(0.6))
    px = im.load()
    for _ in range(4000 * k):
        x, y = rng.randrange(im.width), rng.randrange(im.height)
        px[x, y] = rng.randrange(60, 200)
    return im.convert("RGB")


def photo(im):
    w, h = im.size
    bg = Image.new("RGB", (int(w * 1.15), int(h * 1.12)), (rng.randrange(90, 140),) * 3)
    page = im.rotate(rng.uniform(-3, 3), expand=True, fillcolor=(235, 232, 225))
    page = Image.eval(page, lambda v: int(v * 0.92 + 12))  # yellowish light
    bg.paste(page, ((bg.width - page.width) // 2, (bg.height - page.height) // 2))
    return bg.resize((bg.width * 3 // 5, bg.height * 3 // 5)).filter(ImageFilter.GaussianBlur(0.8))


def main():
    out = HERE / "batch100"
    out.mkdir(exist_ok=True)
    for p in out.iterdir():
        p.unlink()
    truth = {}
    for i in range(100):
        num = f"F-2026/{1000 + i}"
        date = f"{rng.randint(1, 28):02d}/{rng.randint(1, 11):02d}/2026"
        client, addr = rng.choice(CLIENTS)
        mf = f"{rng.randint(1000000, 1999999)}{rng.choice('ABKNR')}/A/M/000"
        lines = [(ref, des, rng.choice([1, 2, 3, 5, 6, 10, 12, 20, 24, 50]), pu)
                 for ref, des, pu in rng.sample(ITEMS, rng.randint(1, 12))]
        im = draw(num, date, client, addr, mf, lines)
        ht = round(sum(q * pu for _, _, q, pu in lines), 3)
        tva = round(ht * 0.19, 3)
        kind = rng.choices(["png", "scan", "photo", "pdf"], [40, 35, 15, 10])[0]
        name = f"facture_{1000 + i}"
        if kind == "png":
            im.save(out / f"{name}.png")
        elif kind == "scan":
            scan(im, rng.randint(1, 3)).save(out / f"{name}_scan.jpg", quality=80)
        elif kind == "photo":
            photo(im).save(out / f"{name}_photo.jpg", quality=78)
        else:
            im.save(out / f"{name}.pdf", resolution=200)
        truth[name] = {"numero": num, "date": date, "client": client, "lines": len(lines), "total_ht": ht, "tva": tva,
                       "total_ttc": round(ht + tva + 1.0, 3), "kind": kind}
    (out / "truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1), encoding="utf-8")
    kinds = {k: sum(1 for t in truth.values() if t["kind"] == k) for k in ("png", "scan", "photo", "pdf")}
    print("ok 100 invoices", kinds)


if __name__ == "__main__":
    main()
