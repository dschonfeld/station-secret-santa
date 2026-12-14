"""Le chat volant Yomoni (son corps est le logo) : il traverse l'écran en laissant une traînée, sur fond d'étoiles filantes.

Aucune donnée, que du dessin. En décembre, il porte un bonnet.
"""
import math
import random
from datetime import datetime

from PIL import Image, ImageDraw

from core import Widget, Setting
import oledlib

W, H = oledlib.W, oledlib.H
SECONDS = 9
_STARS = [(random.Random(i).uniform(0, W), random.Random(i * 7 + 1).randrange(18, H - 2),
           random.Random(i * 3 + 2).uniform(25, 70)) for i in range(14)]


def draw_trail(d, x_start, x_end, cy, t):
    """Traînée en trois bandes (pleine, pointillée, pleine) qui ondule par marches de 6 pixels."""
    for x0 in range(int(x_end) - 6, int(x_start) - 6, -6):
        step = 1 if (x0 // 6 + int(t * 5)) % 2 else -1
        d.rectangle([x0, cy - 6 + step, x0 + 5, cy - 4 + step], fill=1)
        d.line([x0, cy + step, x0 + 2, cy + step], fill=1)
        d.rectangle([x0, cy + 4 + step, x0 + 5, cy + 6 + step], fill=1)


def logo_body(w=24, h=20):
    """Le corps du chat : le logo Yomoni (un « y » fait de traits parallèles) sur un carré arrondi."""
    img = Image.new("1", (w, h), 0)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=4, fill=1)
    for y in range(3, h - 3):
        for i in range(3):                   # trois traits à 45 degrés, espacés de 3 pixels
            xr = w - 4 - 3 * i - (y - 3)     # branche droite : file jusqu'en bas à gauche (la jambe du y)
            if xr >= 2:
                img.putpixel((xr, y), 0)
            xl = 3 + 3 * i + (y - 3)         # branche gauche : s'arrête contre la branche droite
            if xl + y < w - 8:
                img.putpixel((xl, y), 0)
    return img


BODY = logo_body()


def draw_cat(img, d, x, y, t, hat=False):
    """Le chat : le logo Yomoni pour corps, une tête souriante, quatre pattes qui galopent, une queue."""
    x, y, run = int(x), int(y), int(t * 6) % 2
    bw, bh = BODY.size
    # queue
    d.line([x - 1, y + 10, x - 5, y + (6 if run else 12)], fill=1, width=2)
    # pattes
    for i, lx in enumerate((x + 2, x + 8, x + 15, x + 20)):
        dx = (1 if run else -1) * (1 if i % 2 else -1)
        d.rectangle([lx + dx, y + bh - 1, lx + dx + 2, y + bh + 2], fill=1)
    # corps : contour noir puis logo
    d.rounded_rectangle([x - 1, y - 1, x + bw, y + bh], radius=5, fill=0)
    img.paste(BODY, (x, y))
    # tête, à droite du corps
    hx, hy = x + bw - 3, y + 4 + (0 if run else 1)
    d.polygon([(hx, hy + 4), (hx + 1, hy - 3), (hx + 6, hy + 1)], fill=1, outline=0)
    d.polygon([(hx + 15, hy + 4), (hx + 14, hy - 3), (hx + 9, hy + 1)], fill=1, outline=0)
    d.ellipse([hx - 1, hy, hx + 16, hy + 13], fill=1, outline=0)
    if int(t * 10) % 25 < 2:  # clin d'yeux
        d.line([hx + 3, hy + 5, hx + 5, hy + 5], fill=0)
        d.line([hx + 10, hy + 5, hx + 12, hy + 5], fill=0)
    else:
        d.rectangle([hx + 3, hy + 3, hx + 4, hy + 5], fill=0)
        d.rectangle([hx + 11, hy + 3, hx + 12, hy + 5], fill=0)
    # museau et sourire en « w »
    d.point([(hx + 7, hy + 7), (hx + 8, hy + 7),
             (hx + 4, hy + 8), (hx + 11, hy + 8),
             (hx + 5, hy + 9), (hx + 6, hy + 9), (hx + 7, hy + 8), (hx + 8, hy + 8), (hx + 9, hy + 9),
             (hx + 10, hy + 9)], fill=0)
    if hat:  # bonnet de Noël
        d.polygon([(hx + 2, hy - 1), (hx + 14, hy - 1), (hx + 4, hy - 9)], fill=1, outline=0)
        d.rectangle([hx + 1, hy - 2, hx + 15, hy], fill=1, outline=0)
        d.ellipse([hx + 1, hy - 12, hx + 5, hy - 8], fill=1, outline=0)


def frame(t, text="", hat=False):
    img, d = oledlib.new()
    for x0, y, v in _STARS:  # étoiles filantes, plus ou moins rapides
        x = int((x0 - v * t) % (W + 8)) - 4
        if int(t * 4 + x0) % 3:
            d.line([x - 2, y, x + 2, y], fill=1)
            d.line([x, y - 2, x, y + 2], fill=1)
        else:
            d.point((x, y), fill=1)
    # entrée par la gauche, vol au centre, sortie par la droite
    tail = 0
    if t < 1.6:
        k = t / 1.6
        cx = -46 + (64 + 46) * (1 - (1 - k) ** 2)
    elif t > SECONDS - 1.3:
        k = (t - (SECONDS - 1.3)) / 1.3
        cx = 64 + (W + 20 - 64) * k * k
        tail = (W + 10) * k * k  # la traînée s'efface derrière lui
    else:
        cx = 64
    cy = 38 + 3 * math.sin(t * 4)
    draw_trail(d, tail, cx, cy, t)
    draw_cat(img, d, cx, cy - 10, t, hat)
    if text:  # message qui défile dans le bandeau du haut
        tw = d.textlength(text, font=oledlib.F_TITLE)
        d.rectangle([0, 0, W, 15], fill=0)
        d.text((W - (t * 45) % (tw + W + 20), 1), text, font=oledlib.F_TITLE, fill=1)
    return img


class Chat(Widget):
    id = "chat"
    title = "Chat volant"
    description = "Un chat traverse l'écran en laissant une traînée d'étoiles. Juste pour le plaisir."
    order = 35
    color = (255, 120, 190)
    settings = [
        Setting("texte", "Message qui défile", "text", "Chat alors ! Encore 5 étoiles pour Yomoni", "vide = pas de message"),
    ]

    def screens(self, cfg, data):
        text, hat = (cfg.get("texte") or "").strip()[:80], datetime.now().month == 12
        return [oledlib.Anim(lambda t: frame(t, text, hat), seconds=SECONDS, fps=12, poster=4)]

    def card(self, cfg, data):
        return {"title": "Chat volant", "text": "Il passe sur l'écran OLED entre deux notes. Miaou."}
