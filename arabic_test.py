"""Arabic test of Qwen3.5-2B Q8 (2026-11-14), CPU, no GPU.

Three questions:
  A. free reading of Arabic words (names, places, streets) in several fonts + mess
  B. same crops, but the model is given a list of possible words (list contains the truth)
  C. same, but the written word is NOT in the list (does the list force a wrong answer?)
Fonts are not real handwriting: they are calligraphic/naskh/kufi fonts with tilt, size jitter,
noise, blur, JPEG. Real Arabic handwriting is harder than this, so these numbers are an upper bound.
"""
import io
import json
import random
import sys
import time
from pathlib import Path

import arabic_reshaper
from bidi.algorithm import get_display
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.stdout.reconfigure(encoding="utf-8")
HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from engine import LlamaReader, cer  # noqa: E402

random.seed(7)
FONTS = {
    "amiri": "C:/Windows/Fonts/Amiri-Italic.ttf",
    "naskh": "C:/Windows/Fonts/NotoNaskhArabic-Regular.ttf",
    "kufi": "C:/Windows/Fonts/NotoKufiArabic-Regular.ttf",
    "tahoma": "C:/Windows/Fonts/tahoma.ttf",
}
NAMES = ["محمد", "أحمد", "علي", "فاطمة", "مريم", "يوسف", "سارة", "عبد الله", "خالد", "نور الدين",
         "الهادي", "منية", "سامي", "حسين", "ريم"]
SURNAMES = ["بن علي", "الطرابلسي", "العياري", "بن سالم", "المنصوري", "الجبالي", "بوزيد", "الزغلامي"]
PLACES = ["تونس", "صفاقس", "سوسة", "قابس", "القيروان", "بنزرت", "نابل", "المنستير", "قفصة", "تطاوين"]
STREETS = ["شارع الحبيب بورقيبة", "نهج الجمهورية", "شارع فلسطين", "نهج ابن خلدون", "شارع الحرية"]
WORDS = NAMES + SURNAMES + PLACES + STREETS  # 38 words

# candidate list for B and C: a bigger list of Tunisian words (the truth is in it for B)
EXTRA = ["رضا", "وليد", "هيفاء", "إيمان", "نجلاء", "كمال", "منير", "زهرة", "بن عمر", "الدريدي",
         "بالحاج", "التومي", "الشابي", "قرقنة", "المهدية", "بن عروس", "أريانة", "منوبة", "جندوبة", "باجة"]


def render(word: str, font_key: str) -> Image.Image:
    shaped = get_display(arabic_reshaper.reshape(word))
    size = random.randint(46, 62)
    font = ImageFont.truetype(FONTS[font_key], size)
    w, h = 760, 130
    paper = Image.new("RGB", (w, h), (random.randint(238, 252),) * 3)
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    bb = d.textbbox((0, 0), shaped, font=font)
    x = w - (bb[2] - bb[0]) - random.randint(30, 80)
    y = (h - (bb[3] - bb[1])) // 2 - bb[1] + random.randint(-8, 8)
    ink = (random.randint(10, 40), random.randint(10, 40), random.randint(60, 120), 255)
    d.text((x, y), shaped, font=font, fill=ink, stroke_width=random.choice([0, 0, 1]), stroke_fill=ink)
    layer = layer.rotate(random.uniform(-4, 4), resample=Image.BICUBIC, center=(w // 2, h // 2))
    paper.paste(layer, (0, 0), layer)
    # a few pen scratches near the word, like a real form box
    d2 = ImageDraw.Draw(paper)
    for _ in range(random.randint(0, 2)):
        x0 = random.randint(0, w); y0 = random.randint(0, h)
        d2.line([(x0, y0), (x0 + random.randint(-40, 40), y0 + random.randint(-6, 6))], fill=(120, 120, 130), width=1)
    paper = paper.filter(ImageFilter.GaussianBlur(random.uniform(0.4, 1.1)))
    noise = Image.effect_noise((w, h), 18).convert("RGB")
    paper = Image.blend(paper, noise, 0.06)
    buf = io.BytesIO()
    paper.save(buf, "JPEG", quality=random.randint(55, 85))
    return Image.open(io.BytesIO(buf.getvalue()))


def norm(s: str) -> str:
    """Compare without alef/hamza variants and spaces, so only real letter errors count."""
    for a, b in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ى", "ي"), ("ة", "ه")):
        s = s.replace(a, b)
    return "".join(ch for ch in s if "\u0621" <= ch <= "\u064a")


def main():
    items = []
    for i, word in enumerate(WORDS):
        fk = list(FONTS)[i % len(FONTS)]
        items.append((word, fk, render(word, fk)))
    out = HERE / "arabic_samples"
    out.mkdir(exist_ok=True)
    for i, (word, fk, img) in enumerate(items[:8]):
        img.save(out / f"{i}_{fk}.jpg")

    rd = LlamaReader("qwen35")
    ask_free = ("Ce morceau de formulaire contient le champ « {label} », écrit à la main en arabe. "
                "Recopie exactement le texte arabe écrit. Réponds seulement avec ce texte.")
    ask_list = ("Ce morceau de formulaire contient le champ « {label} », écrit à la main en arabe. "
                "Voici des mots possibles : {cands}. Si l'un d'eux est écrit, réponds exactement par ce mot. "
                "Sinon, recopie le texte arabe écrit. Réponds seulement avec le texte.")
    label = "Nom / Ville / Adresse"
    res = {"A": [], "B": [], "C": []}
    t0 = time.perf_counter()
    rng = random.Random(1)
    pool = WORDS + EXTRA
    for i, (word, fk, img) in enumerate(items):
        a = rd._ask(img, ask_free.format(label=label), 24, 900)
        cands = rng.sample([w for w in pool if w != word], 29) + [word]
        rng.shuffle(cands)
        b = rd._ask(img, ask_list.format(label=label, cands="، ".join(cands)), 24, 900)
        # C: the written word is removed from the list
        cands_c = [w for w in cands if w != word]
        c = rd._ask(img, ask_list.format(label=label, cands="، ".join(cands_c)), 24, 900)
        for key, v in (("A", a), ("B", b), ("C", c)):
            res[key].append({"truth": word, "font": fk, "got": v, "cer": round(cer(norm(v), norm(word)), 3),
                             "exact": norm(v) == norm(word), "in_list": v in cands_c if key == "C" else v in cands})
        print(i, fk, word, "|", a, "|", b, "|", c, flush=True)
    rd.close()

    def stats(rows):
        n = len(rows)
        return {"exact": sum(r["exact"] for r in rows) / n, "chars_right": 1 - sum(r["cer"] for r in rows) / n}

    summary = {k: stats(v) for k, v in res.items()}
    summary["C_forced_wrong_from_list"] = sum(r["in_list"] for r in res["C"]) / len(res["C"])
    summary["B_by_font"] = {fk: stats([r for r in res["B"] if r["font"] == fk]) for fk in FONTS}
    summary["A_by_font"] = {fk: stats([r for r in res["A"] if r["font"] == fk]) for fk in FONTS}
    summary["seconds_total"] = round(time.perf_counter() - t0, 1)
    (HERE / "arabic_result.json").write_text(json.dumps({"summary": summary, "rows": res}, ensure_ascii=False, indent=1),
                                             encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
