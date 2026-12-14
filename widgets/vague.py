"""Vague : les lettres d'un mot tombent une à une, ondulent comme une vague, puis s'alignent.

Aucune donnée, que de la typographie animée.
"""
import math

from core import Widget, Setting
import oledlib

W, H = oledlib.W, oledlib.H
SECONDS = 7.0
DROP, CALM = 0.11, 5.0       # écart entre deux lettres qui tombent ; instant où la vague commence à se calmer


def letters(text):
    """Position de chaque lettre : (image, x). La taille est la plus grande qui tient sur l'écran."""
    text = " ".join(str(text or "").split())[:14]
    if not text:
        return [], 0
    size = oledlib.fit_size(text, W - 6, 34, sizes=(34, 30, 26, 22, 18, 15, 12, 10))
    fnt = oledlib.font_cached(size)
    x, out = (W - fnt.getlength(text)) / 2, []
    for ch in text:
        if ch != " ":
            l, t, _, _ = fnt.getbbox(ch)
            out.append((oledlib.text_image(ch, size), int(x + l), t))
        x += fnt.getlength(ch)
    return out, size


def frame(t, items, size):
    img, d = oledlib.new()
    base = (H - size) // 2 - 2
    amp = 9 * (1 - oledlib.ease_out((t - CALM) / 1.2)) if t > CALM else 9 * min(1.0, max(0.0, (t - 0.9) / 0.6))
    for i, (glyph, x, top) in enumerate(items):
        ti = t - i * DROP
        if ti <= 0:
            continue
        y = base + top
        fall = oledlib.bounce(ti / 0.55)
        y = -glyph.size[1] + (y + glyph.size[1]) * fall if fall < 1 else y + amp * math.sin(t * 5.5 - i * 0.75)
        oledlib.paste_sprite(img, glyph, x, y)
    if t > CALM + 1.0:                              # une fois alignées : un trait qui s'ouvre sous le mot
        half = int((W // 2 - 10) * oledlib.ease_out((t - CALM - 1.0) / 0.4))
        d.line([W // 2 - half, H - 8, W // 2 + half, H - 8], fill=1)
    return img


class Vague(Widget):
    id = "vague"
    title = "Vague"
    description = "Les lettres d'un mot tombent, ondulent comme une vague, puis s'alignent. Typographie animée."
    order = 45
    enabled_by_default = False
    color = (90, 170, 255)
    settings = [
        Setting("texte", "Mot", "text", "YOMONI", "14 caractères au plus"),
    ]

    def screens(self, cfg, data):
        items, size = letters(cfg.get("texte"))
        if not items:
            return []
        return [oledlib.Anim(lambda t: frame(t, items, size), seconds=SECONDS, fps=15, poster=SECONDS - 0.5)]

    def card(self, cfg, data):
        return {"title": "Vague", "text": (cfg.get("texte") or "").strip() or "Pas de mot."}
