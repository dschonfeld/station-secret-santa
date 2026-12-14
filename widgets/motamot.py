"""Mot à mot : une phrase affichée un mot à la fois, en très gros, chaque mot avec une entrée différente.

Aucune donnée, que de la typographie animée. Le dernier mot s'affiche en négatif.
"""
from PIL import Image

from core import Widget, Setting
import oledlib

W, H = oledlib.W, oledlib.H
MAX_WORDS = 16
LAST = 1.7          # secondes pour le dernier mot


def groups(text):
    """Découpe la phrase en mots ; un mot d'une ou deux lettres reste collé au suivant (« à toute »)."""
    out, keep = [], ""
    for w in str(text or "").split():
        if out and not keep and not any(c.isalnum() for c in w):   # ponctuation seule (« ! ») : avec le mot d'avant
            out[-1] = (out[-1] + " " + w)[:14]
            continue
        w = (keep + " " + w).strip()
        if len(w) <= 2:
            keep = w
            continue
        keep = ""
        out.append(w[:14])
    if keep:
        out.append(keep)
    return out[:MAX_WORDS]


def timing(words):
    """Durée de chaque mot : les mots longs restent un peu plus longtemps."""
    return [LAST if i == len(words) - 1 else 0.42 + 0.035 * len(w) for i, w in enumerate(words)]


def frame(t, words, durs):
    img, d = oledlib.new()
    i = 0
    while i < len(words) - 1 and t >= durs[i]:
        t -= durs[i]
        i += 1
    word = words[i]
    glyph = oledlib.text_image(word, oledlib.fit_size(word, W - 8, H - 10))
    gw, gh = glyph.size
    cx, cy = (W - gw) // 2, (H - gh) // 2
    k = min(1.0, t / 0.22)                      # avancement de l'entrée
    if i == len(words) - 1:                      # dernier mot : un bandeau blanc s'ouvre, le mot en noir
        half = int((W // 2) * oledlib.ease_out(t / 0.25))
        d.rectangle([W // 2 - half, 4, W // 2 + half - 1, H - 5], fill=1)
        if t > 0.12:
            hop = int(4 * abs(1 - oledlib.bounce((t - 0.12) / 0.5)))
            oledlib.paste_sprite(img, glyph, cx, cy - hop, fill=0)
        return img
    effect = i % 4
    if effect == 0:                              # zoom : le mot grossit jusqu'à sa taille
        s = 0.35 + 0.65 * oledlib.ease_out(k)
        g = glyph if s > 0.97 else glyph.resize((max(1, int(gw * s)), max(1, int(gh * s))))
        oledlib.paste_sprite(img, g, (W - g.size[0]) // 2, (H - g.size[1]) // 2)
    elif effect == 1:                            # glissement depuis la gauche
        oledlib.paste_sprite(img, glyph, int(-gw + (cx + gw) * oledlib.ease_out(k)), cy)
    elif effect == 2:                            # chute avec rebond
        oledlib.paste_sprite(img, glyph, cx, int(-gh + (cy + gh) * oledlib.bounce(t / 0.4)))
    else:                                        # claquement : un flash en négatif, puis le mot
        if t < 0.09:
            d.rectangle([0, 0, W, H], fill=1)
            oledlib.paste_sprite(img, glyph, cx, cy, fill=0)
        else:
            oledlib.paste_sprite(img, glyph, cx, cy)
    return img


class MotAMot(Widget):
    id = "motamot"
    title = "Mot à mot"
    description = "Une phrase affichée un mot à la fois, en très gros. Typographie animée."
    order = 41
    enabled_by_default = False
    color = (255, 200, 60)
    settings = [
        Setting("texte", "Phrase", "text", "Joyeux Noël et bonne année à toute l'équipe Yomoni !",
                "%d mots au plus ; le dernier mot s'affiche en négatif" % MAX_WORDS),
    ]

    def screens(self, cfg, data):
        words = groups(cfg.get("texte"))
        if not words:
            return []
        durs = timing(words)
        return [oledlib.Anim(lambda t: frame(t, words, durs), seconds=sum(durs), fps=15, poster=sum(durs) - 0.5)]

    def card(self, cfg, data):
        return {"title": "Mot à mot", "text": " · ".join(groups(cfg.get("texte"))) or "Pas de phrase."}
