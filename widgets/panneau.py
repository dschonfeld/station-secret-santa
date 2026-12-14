"""Panneau d'aéroport : les lettres tournent comme sur un afficheur à palettes, puis se figent sur le message.

Plusieurs messages possibles : un message par passage, à tour de rôle.
"""
import time

from PIL import Image, ImageDraw

from core import Widget, Setting
import oledlib

W, H = oledlib.W, oledlib.H
COLS, ROWS = 10, 3
CW, CH = 12, 19              # taille d'une palette
X0, Y0, ROW_GAP = 4, 2, 2
FLIPS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
STEP, HOLD = 0.085, 3.5      # écart entre deux palettes qui se figent, pause finale (secondes)
DEFAULT = "JOYEUX NOEL GAUTHIER ; VOL YO2026 EMBARQUE ; PROCHAIN ARRET 2027"
_CELLS = {}


def cell(ch):
    """Une palette : le caractère centré, avec la marque de la fente du milieu sur les bords."""
    if ch not in _CELLS:
        if len(_CELLS) > 120:
            _CELLS.clear()
        img = Image.new("1", (CW, CH), 0)
        d = ImageDraw.Draw(img)
        if ch.strip():
            d.text((CW // 2, CH // 2), ch, font=oledlib.font_cached(13), fill=1, anchor="mm")
        d.point([(0, CH // 2), (CW - 1, CH // 2)], fill=1)   # la fente de la palette : un point de chaque côté
        _CELLS[ch] = img
    return _CELLS[ch]


def messages(cfg):
    return [" ".join(m.split()).upper()[:COLS * ROWS] for m in str(cfg.get("messages") or "").split(";") if m.strip()]


def board(message):
    """Le message réparti sur ROWS lignes de COLS palettes, centré. Renvoie une liste de lignes de COLS caractères."""
    rows, cur = [], ""
    for w in message.split():
        while len(w) > COLS:
            if cur:
                rows.append(cur)
                cur = ""
            rows.append(w[:COLS])
            w = w[COLS:]
        if len((cur + " " + w).strip()) <= COLS:
            cur = (cur + " " + w).strip()
        else:
            rows.append(cur)
            cur = w
    if cur:
        rows.append(cur)
    rows = [r.center(COLS) for r in rows[:ROWS]]
    while len(rows) < ROWS:                      # centrage vertical
        rows = ([" " * COLS] + rows) if len(rows) % 2 == ROWS % 2 else (rows + [" " * COLS])
    return rows[:ROWS]


def frame(t, rows):
    img, _ = oledlib.new()
    k = 0
    for r, row in enumerate(rows):
        for c, target in enumerate(row):
            if target != " ":
                k += 1
            settle = 0.5 + STEP * k if target != " " else 0.35 + 0.02 * (r * COLS + c)
            ch = target if t >= settle else FLIPS[(r * 7 + c * 13 + int(t * 14)) % len(FLIPS)]
            img.paste(cell(ch), (X0 + c * CW, Y0 + r * (CH + ROW_GAP)))
    return img


class Panneau(Widget):
    id = "panneau"
    title = "Panneau d'aéroport"
    description = "Les lettres tournent comme sur un afficheur à palettes, puis se figent. Typographie animée."
    order = 44
    enabled_by_default = False
    color = (250, 210, 80)
    settings = [
        Setting("messages", "Messages", "list", DEFAULT,
                "séparés par « ; » : un message par passage, %d caractères au plus, en majuscules" % (COLS * ROWS)),
    ]

    def screens(self, cfg, data):
        all_msgs = messages(cfg)
        if not all_msgs:
            return []
        rows = board(all_msgs[int(time.time() // 50) % len(all_msgs)])
        letters = sum(1 for row in rows for ch in row if ch != " ")
        settled = 0.5 + STEP * letters
        return [oledlib.Anim(lambda t: frame(t, rows), seconds=settled + HOLD, fps=15, poster=settled + 1)]

    def card(self, cfg, data):
        all_msgs = messages(cfg)
        return {"title": "Panneau d'aéroport", "text": all_msgs[0] if all_msgs else "Pas de message."}
