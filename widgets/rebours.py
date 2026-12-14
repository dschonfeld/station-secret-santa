"""Compte à rebours : « J-16 » dont le nombre tombe, rebondit et fait trembler le texte autour.

Aucune donnée : une date (JJ/MM) et un nom dans les réglages.
"""
from datetime import date

from core import Widget, Setting
import oledlib

W, H = oledlib.W, oledlib.H
SECONDS = 6.5
FALL_AT, FALL = 0.5, 1.0                 # début et durée de la chute du nombre
HOP_AT = 3.6                              # petit saut de rappel
IMPACTS = [FALL_AT + FALL * p for p in (1 / 2.75, 2 / 2.75, 2.5 / 2.75)] + [HOP_AT + 0.45]


def parse_ddmm(s):
    try:
        d, m = str(s or "").strip().split("/")[:2]
        date(2024, int(m), int(d))       # 2024 : année bissextile, le 29/02 est accepté
        return int(d), int(m)
    except (ValueError, TypeError):
        return None


def days_until(d, m, today):
    for year in (today.year, today.year + 1, today.year + 2, today.year + 3, today.year + 4):
        try:
            target = date(year, m, d)
        except ValueError:               # 29/02 hors année bissextile
            continue
        if target >= today:
            return (target - today).days
    return None


def shake(t):
    """Décalage (dx, dy) du texte autour : une secousse brève après chaque impact, de plus en plus faible."""
    for k, at in enumerate(IMPACTS):
        if 0 <= t - at < 0.16:
            force = (3, 2, 1, 2)[k]
            flip = 1 if int(t * 40) % 2 else -1
            return flip * force, -flip * max(1, force - 1)
    return 0, 0


def frame(t, n, name):
    img, d = oledlib.new()
    dx, dy = shake(t)
    if n == 0:                            # le jour J : le message rebondit
        text = "C'est %s !" % name
        size = oledlib.fit_size(text, W - 6, 30)
        glyph = oledlib.text_image(text, size)
        y = -glyph.size[1] + ((H - glyph.size[1]) // 2 + glyph.size[1]) * oledlib.bounce((t - 0.3) / FALL) if t > 0.3 else -99
        oledlib.paste_sprite(img, glyph, (W - glyph.size[0]) // 2, y)
        oledlib.snow(d, t, n=14, seed=3)
        return img
    head = "%s dans" % name
    tw = d.textlength(head, font=oledlib.F_TITLE)
    d.text(((W - tw) // 2 + dx, 2 + dy), head, font=oledlib.F_TITLE, fill=1)
    num, prefix = str(n), oledlib.text_image("J-", 30)
    size = 34 if len(num) <= 2 else 30
    glyph = oledlib.text_image(num, size)
    total = prefix.size[0] + 3 + glyph.size[0]
    x, floor = (W - total) // 2, 47       # floor : la ligne sur laquelle le nombre retombe
    oledlib.paste_sprite(img, prefix, x - dx, floor - prefix.size[1] + dy)
    if t >= HOP_AT:                       # saut de rappel
        k = (t - HOP_AT) / 0.45
        lift = 14 * 4 * k * (1 - k) if k < 1 else 0
        gy = floor - glyph.size[1] - lift
    elif t >= FALL_AT:
        gy = -glyph.size[1] + floor * oledlib.bounce((t - FALL_AT) / FALL)
    else:
        gy = None
    if gy is not None:
        oledlib.paste_sprite(img, glyph, x + prefix.size[0] + 3, gy)
    d.line([x - 4 + dx, floor + 2, x + total + 4 + dx, floor + 2], fill=1)
    foot = "jour" if n == 1 else "jours"
    if t > FALL_AT + FALL:
        fw = d.textlength(foot, font=oledlib.F_SMALL)
        d.text(((W - fw) // 2 - dx, H - 12 - dy), foot, font=oledlib.F_SMALL, fill=1)
    return img


class Rebours(Widget):
    id = "rebours"
    title = "Compte à rebours"
    description = "« J-16 » : le nombre tombe, rebondit et fait trembler le texte. Typographie animée."
    order = 46
    enabled_by_default = False
    color = (230, 80, 80)
    settings = [
        Setting("date", "Date attendue", "date", "25/12", "JJ/MM"),
        Setting("nom", "Nom de l'événement", "text", "Noël", "ex : Noël, les vacances, le séminaire"),
    ]

    def count(self, cfg, today=None):
        p = parse_ddmm(cfg.get("date") or "25/12")
        return days_until(p[0], p[1], today or date.today()) if p else None

    def screens(self, cfg, data, today=None):
        n = self.count(cfg, today)
        if n is None:
            return []
        name = (cfg.get("nom") or "Noël").strip()[:12]
        return [oledlib.Anim(lambda t: frame(t, n, name), seconds=SECONDS, fps=15, poster=3.0)]

    def card(self, cfg, data):
        n = self.count(cfg)
        if n is None:
            return {"title": "Compte à rebours", "text": "Date invalide (JJ/MM)."}
        return {"title": "Compte à rebours", "big": "J-%d" % n if n else "Jour J", "sub": cfg.get("nom") or "Noël"}
