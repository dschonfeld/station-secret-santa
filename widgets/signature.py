"""Signature : « Made with ♥ by David for Gauthier · Secret Santa », le prénom du destinataire en vedette.

Aucune donnée. Les polices de l'écran n'ont ni cœur ni Père Noël : ce sont deux petits dessins.
"""
import math

from PIL import Image, ImageDraw

from core import Widget, Setting
import oledlib

W, H = oledlib.W, oledlib.H
SECONDS = 7.0
HEART = oledlib.sprite([".##...##.", "####.####", "#########", "#########", ".#######.", "..#####..", "...###...", "....#...."])
HEART_BIG = oledlib.sprite(["..##...##..", ".####.####.", "###########", "###########", "###########", ".#########.",
                            "..#######..", "...#####...", "....###....", ".....#....."])


def santa():
    """La tête du Père Noël (21 x 24) : bonnet à pompon, yeux, barbe."""
    img = Image.new("1", (21, 24), 0)
    d = ImageDraw.Draw(img)
    d.polygon([(3, 9), (17, 9), (13, 1)], fill=1)          # bonnet
    d.ellipse([12, 0, 16, 4], fill=1)                       # pompon
    d.rectangle([1, 9, 19, 11], fill=1)                     # bord du bonnet
    d.point([(7, 13), (13, 13)], fill=1)                    # yeux
    d.ellipse([2, 14, 18, 23], fill=1)                      # barbe
    d.line([8, 17, 12, 17], fill=0)                         # bouche
    d.point([(10, 15)], fill=0)                             # nez
    return img


SANTA = santa()


_LINE1 = {}


def _line1(author):
    """« Made with » et « by David », à la plus grande taille qui tient (un prénom trop long est raccourci)."""
    if author not in _LINE1:
        name = author
        while True:
            by = " by " + name + " "               # espaces : sinon les jambages des bords sont rognés
            for size in (12, 11, 10, 9):
                made, byimg = oledlib.text_image("Made with ", size), oledlib.text_image(by, size)
                if made.size[0] + 13 + byimg.size[0] <= W - 2:
                    break
            else:
                name = name[:-1].rstrip()
                continue
            break
        _LINE1.clear()
        _LINE1[author] = (made, byimg)
    return _LINE1[author]


def frame(t, author, target):
    img, d = oledlib.new()
    oledlib.snow(d, t, n=10, seed=5)
    # ligne 1, en petit : « Made with », le cœur qui bat, « by David »
    k1 = oledlib.ease_out(t / 0.5)
    made, byimg = _line1(author)
    beat = HEART_BIG if (t % 0.9) < 0.18 and t > 0.8 else HEART
    total = made.size[0] + 13 + byimg.size[0]
    x = (W - total) // 2
    y1 = int(-14 + 15 * k1)
    d.rectangle([x - 2, y1 - 1, x + total + 1, y1 + 12], fill=0)
    oledlib.paste_sprite(img, made, x, y1 + (12 - made.size[1]) // 2)
    oledlib.paste_sprite(img, beat, x + made.size[0] + 1 + (11 - beat.size[0]) // 2, y1 + 1 + (10 - beat.size[1]) // 2)
    oledlib.paste_sprite(img, byimg, x + made.size[0] + 13, y1 + (12 - byimg.size[1]) // 2)
    # ligne 2, la vedette : « for » en petit et le prénom en très gros, qui tombe et rebondit
    if t > 0.7:
        word = oledlib.text_image("for ", 11)
        name = target or "you"
        glyph = oledlib.text_image(name, oledlib.fit_size(name, W - 10 - word.size[0], 24, sizes=(24, 22, 20, 18, 15, 12)))
        total = word.size[0] + glyph.size[0]
        x = (W - total) // 2
        gy = int(-glyph.size[1] + (14 + (24 - glyph.size[1]) // 2 + glyph.size[1]) * oledlib.bounce((t - 0.7) / 0.7))
        d.rectangle([x - 2, gy - 1, x + total + 1, gy + glyph.size[1]], fill=0)
        oledlib.paste_sprite(img, word, x, gy + glyph.size[1] - word.size[1] - 2)
        oledlib.paste_sprite(img, glyph, x + word.size[0], gy)
        if t > 2.6:                                 # souligné qui se trace sous le prénom
            k = oledlib.ease_out((t - 2.6) / 0.5)
            d.line([x + word.size[0], 39, x + word.size[0] + int((glyph.size[0] - 1) * k), 39], fill=1)
    # ligne 3 : « Secret Santa » et le Père Noël, qui arrivent par la droite
    if t > 1.7:
        k3 = oledlib.ease_out((t - 1.7) / 0.5)
        word = oledlib.text_image("Secret Santa ", oledlib.fit_size("Secret Santa ", W - 6 - SANTA.size[0], 12, sizes=(12, 11, 10)))
        total = word.size[0] + 2 + SANTA.size[0]
        x = (W - total) // 2 + int((W // 2 + total) * (1 - k3))
        d.rectangle([x - 2, 41, x + total + 1, H - 1], fill=0)
        oledlib.paste_sprite(img, word, x, H - 1 - word.size[1] - 4)
        nod = int(round(math.sin(t * 4))) if t > 2.4 else 0   # le Père Noël hoche la tête
        oledlib.paste_sprite(img, SANTA, x + word.size[0] + 2, H - SANTA.size[1] + min(0, nod))
    return img


def text(author, target):
    """La signature en une ligne (pieds de page web et HDMI, carte du tableau de bord)."""
    target = (target or "").strip()[:12]
    return "Made with ♥ by %s for %s" % ((author or "David").strip()[:14], target + "'s Secret Santa" if target else "Secret Santa 🎅")


class Signature(Widget):
    id = "signature"
    title = "Signature"
    description = "« Made with ♥ by David for Gauthier's Secret Santa » : le mot de la fin, ton prénom en vedette."
    order = 90
    enabled_by_default = False
    color = (230, 60, 90)
    settings = [
        Setting("auteur", "Fait par", "text", "David"),
        Setting("pour", "Pour", "text", "Gauthier", "le prénom affiché en gros"),
    ]

    def screens(self, cfg, data):
        author = (cfg.get("auteur") or "David").strip()[:14]
        target = (cfg.get("pour") or "").strip()[:12]
        return [oledlib.Anim(lambda t: frame(t, author, target), seconds=SECONDS, fps=15, poster=4.0)]

    def card(self, cfg, data):
        return {"title": "Signature", "text": text(cfg.get("auteur"), cfg.get("pour"))}
