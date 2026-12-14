"""Compteur d'avis : le nombre d'avis Trustpilot défile comme un compteur mécanique, puis les étoiles tombent.

Pas de téléchargement : le nombre vient des données du widget Trustpilot (cache.json), ou du réglage « Nombre ».
"""
from PIL import Image, ImageDraw

import core
from core import Widget, Setting
import oledlib

W, H = oledlib.W, oledlib.H
SIZE, CH = 30, 30            # taille de police et hauteur d'une case de chiffre
ROLL = 3.2                   # secondes de défilement
SECONDS = 8.0
_DIGITS = {}


def digit(n):
    """Un chiffre dans sa case (toutes les cases ont la même taille)."""
    if n not in _DIGITS:
        fnt = oledlib.font_cached(SIZE)
        cw = max(int(fnt.getlength(str(i))) for i in range(10)) + 1
        img = Image.new("1", (cw, CH), 0)
        ImageDraw.Draw(img).text((cw // 2, CH // 2), str(n), font=fnt, fill=1, anchor="mm")
        _DIGITS[n] = img
    return _DIGITS[n]


def source(cfg):
    """(nombre, note) à afficher : le réglage « Nombre » s'il est rempli, sinon le widget Trustpilot."""
    tp = (core.load_cache().get("trustpilot") or {}).get("data") or {}
    n = cfg.get("nombre") or tp.get("count")
    try:
        n = min(int(n), 99999999)
    except (TypeError, ValueError):
        return None, None
    return (n, tp.get("rating") or 5) if n > 0 else (None, None)


def frame(t, number, stars, label):
    img, d = oledlib.new()
    digits = [int(c) for c in str(number)]
    n, cw, gap = len(digits), digit(0).size[0], 5
    total = n * cw + ((n - 1) // 3) * gap                  # un petit espace entre les milliers
    scale = 1.0 if total <= W - 4 else (W - 4) / total
    x, y0 = (W - total * scale) / 2, 17
    for i, target in enumerate(digits):
        # chaque colonne tourne vers son chiffre ; celle de gauche s'arrête la première
        stop = ROLL * (0.45 + 0.55 * (i + 1) / n)
        pos = (target + 10 * (2 + i)) * oledlib.ease_out(t / stop)
        d0, frac = int(pos) % 10, pos - int(pos)
        cell = Image.new("1", (cw, CH), 0)
        cell.paste(digit(d0), (0, -int(frac * CH)))
        if frac > 0.02:
            cell.paste(digit((d0 + 1) % 10), (0, CH - int(frac * CH)))
        if scale < 1:
            cell = cell.resize((max(1, int(cw * scale)), CH))
        img.paste(cell, (int(x), y0))
        x += cw * scale + (gap * scale if (n - 1 - i) % 3 == 0 and i < n - 1 else 0)
    if t > ROLL + 0.1:                                       # le libellé monte du bas
        k = oledlib.ease_out((t - ROLL - 0.1) / 0.3)
        tw = d.textlength(label, font=oledlib.F_SMALL)
        d.text(((W - tw) // 2, H - int(13 * k)), label, font=oledlib.F_SMALL, fill=1)
    for s in range(stars):                                   # les étoiles tombent une à une dans le bandeau
        ts = t - (ROLL + 0.5 + 0.22 * s)
        if ts > 0:
            sx = (W - (stars * 14 - 2)) // 2 + s * 14
            oledlib.draw_stars(img, sx, int(-13 + 15 * oledlib.bounce(ts / 0.45)), 1, size=12, n=1)
    return img


class Compteur(Widget):
    id = "compteur"
    title = "Compteur d'avis"
    description = "Le nombre d'avis Trustpilot défile comme un compteur, puis les étoiles tombent. Typographie animée."
    order = 42
    enabled_by_default = False
    color = (0, 182, 122)
    settings = [
        Setting("nombre", "Nombre à afficher", "int", None, "vide = le nombre d'avis du widget Trustpilot"),
        Setting("libelle", "Texte sous le nombre", "text", "avis Trustpilot"),
    ]

    def screens(self, cfg, data):
        number, rating = source(cfg)
        if not number:
            return []
        stars, label = max(1, min(5, int(round(float(rating))))), (cfg.get("libelle") or "").strip()[:24]
        return [oledlib.Anim(lambda t: frame(t, number, stars, label), seconds=SECONDS, fps=15, poster=SECONDS - 1)]

    def card(self, cfg, data):
        number, _ = source(cfg)
        if not number:
            return {"title": "Compteur d'avis", "text": "En attente du nombre d'avis Trustpilot."}
        return {"title": "Compteur d'avis", "big": "{:,}".format(number).replace(",", " "), "sub": cfg.get("libelle") or ""}
