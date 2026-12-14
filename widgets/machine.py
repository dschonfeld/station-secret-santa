"""Machine à écrire : un texte se tape lettre par lettre, avec un curseur, puis s'efface.

Plusieurs textes possibles : un texte par passage, à tour de rôle.
"""
import time

from core import Widget, Setting
import oledlib

W, H = oledlib.W, oledlib.H
FONT = oledlib.font(11, False)
LINES, PITCH = 4, 14
SPEED, HOLD, ERASE = 15.0, 2.4, 0.7      # caractères par seconde, pause, effacement (secondes)
DEFAULT = ("Cher Père Noël, j'ai été très sage : j'ai épargné tous les mois. ; "
           "Note à moi-même : ne pas regarder les marchés pendant le réveillon.")


def texts(cfg):
    return [t.strip()[:120] for t in str(cfg.get("textes") or "").split(";") if t.strip()]


def layout(text):
    """Le texte découpé en lignes une fois pour toutes : les mots ne sautent pas pendant la frappe."""
    _, d = oledlib.new()
    lines = oledlib.wrap(d, text, FONT, W - 10)
    if len(lines) > LINES:                       # texte trop long : coupé, avec des points de suspension
        lines = lines[:LINES]
        while lines[-1] and d.textlength(lines[-1] + "…", font=FONT) > W - 10:
            lines[-1] = lines[-1][:-1]
        lines[-1] += "…"
    return lines


def frame(t, lines, total):
    img, d = oledlib.new()
    typed = total / SPEED
    if t < typed:
        n = int(t * SPEED)
    elif t < typed + HOLD:
        n = total
    else:
        n = int(total * (1 - min(1.0, (t - typed - HOLD) / ERASE)))
    y = (H - len(lines) * PITCH) // 2
    cx, cy, left = 2, y, n
    for line in lines:
        shown = line[:max(0, left)]
        d.text((2, y), shown, font=FONT, fill=1)
        if left >= 0:
            cx, cy = 2 + int(d.textlength(shown, font=FONT)) + 1, y
        left -= len(line)
        y += PITCH
    if n < total or int(t * 3) % 2 == 0:     # curseur : plein pendant la frappe, clignotant ensuite
        d.rectangle([cx, cy + 2, cx + 5, cy + 11], fill=1)
    return img


class Machine(Widget):
    id = "machine"
    title = "Machine à écrire"
    description = "Un texte se tape lettre par lettre, puis s'efface. Typographie animée."
    order = 43
    enabled_by_default = False
    color = (200, 200, 210)
    settings = [
        Setting("textes", "Textes", "list", DEFAULT, "séparés par « ; » : un texte par passage, 4 lignes au plus"),
    ]

    def screens(self, cfg, data):
        all_texts = texts(cfg)
        if not all_texts:
            return []
        lines = layout(all_texts[int(time.time() // 50) % len(all_texts)])
        total = sum(len(l) for l in lines)
        if not total:
            return []
        seconds = total / SPEED + HOLD + ERASE + 0.3
        return [oledlib.Anim(lambda t: frame(t, lines, total), seconds=seconds, fps=15, poster=total / SPEED + 0.2)]

    def card(self, cfg, data):
        all_texts = texts(cfg)
        return {"title": "Machine à écrire", "text": all_texts[0] if all_texts else "Pas de texte."}
