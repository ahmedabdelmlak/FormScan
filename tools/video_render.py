"""Explainer video, part 2: the pictures of tools/video_capture.py -> an MP4 (1920x1080, 30 fps, no sound: the owner adds
his voice). A mouse pointer glides to each button and clicks; soft fades; a title card per mode; a timed script to read.
python tools/video_render.py <shots dir> <out.mp4> [--no-text]
   writes also <out>_script.md (what happens at each second, to record the voice) and <out>.srt
"""
import json
import math
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
SHOTS, OUT = Path(sys.argv[1]), Path(sys.argv[2])
TEXT = "--no-text" not in sys.argv
FPS, W, H = 30, 1920, 1080
F = "C:/Windows/Fonts/"
NAVY, BLUE, TEAL = (14, 52, 82), (27, 95, 209), (23, 184, 168)
PHONE = "+216 24 652 131"
data = json.loads((SHOTS / "steps.json").read_text(encoding="utf-8"))
SW, SH = data["size"]
# the app picture: big, with a band under it for the titles
AW = 1664
AH = int(AW * SH / SW)
AX, AY = (W - AW) // 2, 18
SCALE = AW / SW


def font(name, size):
    return ImageFont.truetype(F + name, size)


def gradient(c1=(11, 61, 92), c2=(23, 120, 170)):
    g = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(g)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(c1, c2)))
    return g


BG = gradient()
LOGO = Image.open(ROOT / "logo.png").convert("RGBA")


def frame_base(img_path, chapter, caption):
    im = Image.open(SHOTS / img_path).convert("RGB").resize((AW, AH), Image.LANCZOS)
    f = BG.copy()
    sh = Image.new("RGBA", (AW + 40, AH + 40), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([20, 24, AW + 20, AH + 24], 18, fill=(0, 0, 0, 110))
    f.paste(sh.filter(ImageFilter.GaussianBlur(12)), (AX - 20, AY - 20), sh.filter(ImageFilter.GaussianBlur(12)))
    mask = Image.new("L", (AW, AH), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, AW - 1, AH - 1], 14, fill=255)
    f.paste(im, (AX, AY), mask)
    d = ImageDraw.Draw(f)
    by = AY + AH + 14
    if TEXT:
        chip_f = font("segoeuib.ttf", 26)
        cw = d.textlength(chapter, font=chip_f) + 36
        d.rounded_rectangle([AX, by + 18, AX + cw, by + 66], 24, fill=(255, 255, 255))
        d.text((AX + 18, by + 42), chapter, font=chip_f, fill=NAVY, anchor="lm")
        cap_f = font("segoeuib.ttf", 34)
        text = caption
        while d.textlength(text, font=cap_f) > AX + AW - (AX + cw + 30) and len(text) > 10:
            cap_f = font("segoeuib.ttf", cap_f.size - 2)
        d.text((AX + cw + 28, by + 42), text, font=cap_f, fill=(255, 255, 255), anchor="lm")
    return f


def card(title, sub="", big=False):
    f = BG.copy()
    d = ImageDraw.Draw(f)
    lg = LOGO.copy()
    lg.thumbnail((150 if big else 110,) * 2)
    f.paste(lg, ((W - lg.width) // 2, 300 if big else 330), lg)
    y = (300 if big else 330) + lg.height + 50
    d.text((W / 2, y), title, font=font("segoeuib.ttf", 84 if big else 70), fill="white", anchor="mm")
    if sub:
        d.text((W / 2, y + 90), sub, font=font("segoeui.ttf", 40), fill=(200, 230, 245), anchor="mm")
    return f


def outro():
    f = card("Une question ? Contactez-nous", "", False)
    d = ImageDraw.Draw(f)
    d.rounded_rectangle([W / 2 - 330, 640, W / 2 + 330, 760], 60, fill=(37, 211, 102))
    d.text((W / 2, 700), PHONE, font=font("segoeuib.ttf", 60), fill="white", anchor="mm")
    d.text((W / 2, 820), "appel et WhatsApp  ·  FormScan 1.00", font=font("segoeui.ttf", 38), fill=(200, 230, 245), anchor="mm")
    return f


def pointer(f, x, y, press=0.0):
    """A white arrow with a dark outline; press 0..1 shrinks it a little (the click)."""
    s = 1.35 * (1 - 0.12 * press)
    pts = [(0, 0), (0, 34), (9, 26), (15, 40), (21, 37), (15, 24), (27, 24)]
    poly = [(x + px * s, y + py * s) for px, py in pts]
    d = ImageDraw.Draw(f)
    d.polygon([(px + 3, py + 4) for px, py in poly], fill=(0, 0, 0, 90))
    d.polygon(poly, fill=(255, 255, 255), outline=(20, 20, 20))
    d.line(poly + [poly[0]], fill=(20, 20, 20), width=2)


def ripple(f, x, y, t):
    """A ring that grows and fades at the click."""
    ov = Image.new("RGBA", f.size, (0, 0, 0, 0))
    r = 14 + 46 * t
    a = int(170 * (1 - t))
    ImageDraw.Draw(ov).ellipse([x - r, y - r, x + r, y + r], outline=(255, 196, 0, a), width=6)
    f.paste(ov, (0, 0), ov)


def ease(t):
    return 0.5 - 0.5 * math.cos(math.pi * min(1, max(0, t)))


proc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                         "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
                         "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(OUT)], stdin=subprocess.PIPE)
t_now = [0.0]
script, srt = [], []


def emit(img, n=1):
    b = img.convert("RGB").tobytes()
    for _ in range(n):
        proc.stdin.write(b)
    t_now[0] += n / FPS


def hold(img, secs):
    emit(img, max(1, int(secs * FPS)))


def fade(a, b, secs=0.35):
    n = int(secs * FPS)
    for i in range(1, n + 1):
        emit(Image.blend(a, b, i / n))


def ts(t):
    return f"{int(t // 60):d}:{t % 60:04.1f}"


def srt_ts(t):
    return f"{int(t // 3600):02d}:{int(t % 3600 // 60):02d}:{int(t % 60):02d},{int(t * 1000 % 1000):03d}"


# ------------------------------------------------------------------ the film
intro = card("FormScan", "Comment l'utiliser : tous les modes, pas à pas", big=True)
hold(intro, 3.5)
script.append((0.0, "Introduction", "FormScan : lisez vos factures et vos formulaires automatiquement, sur votre PC, sans Internet."))
prev = intro
cur = (W * 0.62, H * 0.75)
last_chapter = None
for st in data["steps"]:
    if st["chapter"] != last_chapter:
        last_chapter = st["chapter"]
        if st["chapter"] != "FormScan":
            c = card(st["chapter"])
            fade(prev, c, 0.4)
            hold(c, 1.6)
            script.append((t_now[0] - 1.6, st["chapter"], "(titre)"))
            prev = c
    base = frame_base(st["img"], st["chapter"], st["caption"])
    start = t_now[0]
    fade(prev, base, 0.35)
    tgt = st.get("target")
    if tgt:
        tx, ty = AX + tgt[0] * SCALE, AY + tgt[1] * SCALE
        n = int(0.75 * FPS)
        for i in range(1, n + 1):
            e = ease(i / n)
            f = base.copy()
            pointer(f, cur[0] + (tx - cur[0]) * e, cur[1] + (ty - cur[1]) * e)
            emit(f)
        cur = (tx, ty)
        if st.get("click"):
            n = int(0.4 * FPS)
            for i in range(1, n + 1):
                f = base.copy()
                ripple(f, tx, ty, i / n)
                pointer(f, tx, ty, press=math.sin(math.pi * i / n))
                emit(f)
    f = base.copy()
    pointer(f, *cur)
    hold(f, st["hold"])
    prev = f
    script.append((start, st["chapter"], st["caption"]))
    srt.append((start, t_now[0], st["caption"]))
end = outro()
fade(prev, end, 0.5)
script.append((t_now[0], "Fin", f"Une question ? Contactez-nous : {PHONE}, par appel ou sur WhatsApp."))
hold(end, 4.5)
proc.stdin.close()
proc.wait()

# ------------------------------------------------------------------ the script to read
lines = [f"# Script de la vidéo « {OUT.name} » ({ts(t_now[0])})", "",
         "Chaque ligne : le moment où l'image arrive, et ce qu'elle montre. Lisez votre voix sur ces moments.", "",
         "| Temps | Partie | À l'écran |", "|---|---|---|"]
lines += [f"| {ts(t)} | {ch} | {cap} |" for t, ch, cap in script]
OUT.with_name(OUT.stem + "_script.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
OUT.with_suffix(".srt").write_text("\n".join(f"{i + 1}\n{srt_ts(a)} --> {srt_ts(b)}\n{c}\n" for i, (a, b, c) in enumerate(srt)),
                                   encoding="utf-8")
print("ok", OUT, ts(t_now[0]), f"{OUT.stat().st_size / 1e6:.1f} MB")
