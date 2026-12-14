"""Outils de dessin pour l'ecran OLED 128x64 monochrome + pilote SSD1306 (I2C)."""
import glob
import math
import os
import random

from PIL import Image, ImageDraw, ImageFont

W, H = 128, 64
FONT_DIR = "/usr/share/fonts/truetype/dejavu"


def font(size, bold=True):
    try:
        return ImageFont.truetype(os.path.join(FONT_DIR, "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"), size)
    except Exception:
        return ImageFont.load_default()


F_TITLE, F_BIG, F_HUGE, F_SMALL, F_MSG = font(11), font(26), font(30), font(10, False), font(12)
F_TINY = font(8, False)   # légendes (dates sous une courbe)


def new():
    img = Image.new("1", (W, H), 0)
    return img, ImageDraw.Draw(img)


def star_points(cx, cy, r_out, r_in=None):
    r_in = r_in or r_out * 0.45
    return [(cx + (r_out if i % 2 == 0 else r_in) * math.cos(-math.pi / 2 + i * math.pi / 5),
             cy + (r_out if i % 2 == 0 else r_in) * math.sin(-math.pi / 2 + i * math.pi / 5)) for i in range(10)]


def draw_stars(img, x, y, rating, size=11, gap=1, boxed=False, n=5):
    d = ImageDraw.Draw(img)
    for i in range(n):
        x0 = x + i * (size + gap)
        fill = max(0.0, min(1.0, rating - i))
        if boxed:  # style Trustpilot : carre plein, etoile en creux
            d.rectangle([x0, y, x0 + size - 1, y + size - 1], outline=1)
            if fill > 0:
                d.rectangle([x0, y, x0 + int(round(size * fill)) - 1, y + size - 1], fill=1)
            star = Image.new("1", (size, size), 0)
            ImageDraw.Draw(star).polygon(star_points(size / 2, size / 2 + 0.5, size / 2 - 1), fill=1)
            for sx in range(size):
                for sy in range(size):
                    if star.getpixel((sx, sy)) and 0 <= x0 + sx < W:
                        img.putpixel((x0 + sx, y + sy), 0 if img.getpixel((x0 + sx, y + sy)) else 1)
        else:
            pts = star_points(x0 + size / 2, y + size / 2, size / 2)
            d.polygon(pts, outline=1)
            if fill > 0:
                mask = Image.new("1", img.size, 0)
                ImageDraw.Draw(mask).polygon(pts, fill=1)
                clip = Image.new("1", img.size, 0)
                ImageDraw.Draw(clip).rectangle([x0, y, x0 + size * fill, y + size], fill=1)
                img.paste(1, (0, 0), Image.composite(mask, Image.new("1", img.size, 0), clip))


# ------------------------------------------------------------------ petites icones 12x12
def icon(d, name, x, y):
    if name == "star":
        d.polygon(star_points(x + 6, y + 6.5, 6), fill=1)
    elif name == "tree":
        d.polygon([(x + 6, y), (x, y + 7), (x + 12, y + 7)], fill=1)
        d.polygon([(x + 6, y + 3), (x - 1, y + 11), (x + 13, y + 11)], fill=1)
    elif name == "cake":
        d.rectangle([x, y + 6, x + 12, y + 12], fill=1)
        d.line([x + 3, y + 1, x + 3, y + 5], fill=1)
        d.line([x + 9, y + 1, x + 9, y + 5], fill=1)
    elif name == "clock":
        d.ellipse([x, y, x + 12, y + 12], outline=1)
        d.line([x + 6, y + 6, x + 6, y + 2], fill=1)
        d.line([x + 6, y + 6, x + 9, y + 6], fill=1)
    elif name == "coin":
        d.ellipse([x, y, x + 12, y + 12], outline=1)
        d.text((x + 3, y), "€", font=F_SMALL, fill=1)
    elif name == "fish":
        d.ellipse([x, y + 3, x + 9, y + 9], fill=1)
        d.polygon([(x + 8, y + 6), (x + 13, y + 2), (x + 13, y + 10)], fill=1)
    elif name == "smile":
        d.ellipse([x, y, x + 12, y + 12], outline=1)
        d.point([(x + 4, y + 4), (x + 8, y + 4)], fill=1)
        d.arc([x + 3, y + 4, x + 9, y + 10], 20, 160, fill=1)
    elif name == "gift":
        d.rectangle([x, y + 4, x + 12, y + 12], outline=1)
        d.line([x + 6, y + 4, x + 6, y + 12], fill=1)
        d.arc([x + 1, y, x + 6, y + 5], 180, 360, fill=1)
        d.arc([x + 6, y, x + 11, y + 5], 180, 360, fill=1)


def header(d, title, icon_name=None):
    """Bandeau du haut (16 px), séparé du reste de l'écran."""
    x = 2
    if icon_name:
        icon(d, icon_name, 2, 2)
        x = 18
    d.text((x, 1), title, font=F_TITLE, fill=1)


def wrap(d, text, fnt, width):
    lines = []
    for para in str(text).split("\n"):
        cur = ""
        for w in para.split():
            t = (cur + " " + w).strip()
            if d.textlength(t, font=fnt) <= width:
                cur = t
            else:
                if cur:
                    lines.append(cur)
                cur = w
        lines.append(cur)
    return lines


def text_screens(title, text, icon_name=None, fnt=None, center=False):
    """Un texte long reparti sur plusieurs ecrans (4 lignes par ecran)."""
    fnt = fnt or F_SMALL
    _, d = new()
    lines = wrap(d, text, fnt, W - 4)
    lh = fnt.size + 2 if hasattr(fnt, "size") else 12
    per = max(1, (H - 18) // lh)
    out = []
    for i in range(0, max(1, len(lines)), per):
        img, d = new()
        header(d, title, icon_name)
        for j, line in enumerate(lines[i:i + per]):
            x = (W - d.textlength(line, font=fnt)) / 2 if center else 2
            d.text((x, 17 + j * lh), line, font=fnt, fill=1)
        out.append(img)
    return out


def trend_mark(d, x_right, y, t, decimals=1):
    """Tendance alignée à droite : triangle vers le haut ou le bas et écart, ou « = » si stable."""
    if not t:
        return
    delta = round(t["delta"], decimals)
    s = "=" if delta == 0 else ("%+.*f" % (decimals, delta)).replace(".", ",")
    x = x_right - d.textlength(s, font=F_SMALL)
    d.text((x, y), s, font=F_SMALL, fill=1)
    if delta > 0:
        d.polygon([(x - 10, y + 9), (x - 3, y + 9), (x - 6.5, y + 2)], fill=1)
    elif delta < 0:
        d.polygon([(x - 10, y + 2), (x - 3, y + 2), (x - 6.5, y + 9)], fill=1)


def rating_screen(title, icon_name, rating, count=None, boxed=False, stale=False, max_rating=5, trend=None):
    """trend : {"rating": {"delta", "days"}, "count": {...}} (voir core.trend), affiché dans le bandeau et en bas."""
    img, d = new()
    header(d, title, icon_name)
    trend = trend or {}
    if rating is not None:
        trend_mark(d, W - 2, 2, trend.get("rating"))
    if rating is None:
        d.text((4, 30), "en attente...", font=F_MSG, fill=1)
        return img
    d.text((2, 18), ("%.1f" % rating).replace(".", ","), font=F_BIG, fill=1)
    d.text((48, 30), "/%d" % max_rating, font=F_SMALL, fill=1)
    draw_stars(img, 66, 24, rating, boxed=boxed)
    if count is not None:
        d.text((2, 52), "{:,}".format(int(count)).replace(",", " ") + " avis", font=F_SMALL, fill=1)
    if stale:
        d.text((118, 52), "!", font=F_SMALL, fill=1)
    elif count is not None and trend.get("count") and trend["count"]["delta"]:
        s = "%+d en %d j" % (trend["count"]["delta"], trend["count"]["days"])
        d.text((W - 2 - d.textlength(s, font=F_SMALL), 52), s, font=F_SMALL, fill=1)
    return img


def big_text_screen(title, big, small="", icon_name=None):
    img, d = new()
    header(d, title, icon_name)
    f = F_HUGE if d.textlength(big, font=F_HUGE) <= W - 4 else F_BIG
    if d.textlength(big, font=f) > W - 4:
        f = F_MSG
    d.text(((W - d.textlength(big, font=f)) / 2, 17), big, font=f, fill=1)
    if small:
        d.text(((W - d.textlength(small, font=F_SMALL)) / 2, 52), small, font=F_SMALL, fill=1)
    return img

# ------------------------------------------------------------------ animations
class Anim:
    """Écran animé. draw(t) renvoie l'image 128x64 à l'instant t (secondes depuis le début).

    L'animation est décrite en fonction du temps, pas d'un numéro d'image : sur un Pi 1 lent,
    des images sautent mais la durée reste la même. poster = instant utilisé pour les aperçus fixes."""

    def __init__(self, draw, seconds=8, fps=10, poster=None):
        self.draw, self.seconds, self.fps = draw, seconds, fps
        self.poster = seconds / 2 if poster is None else poster

    def frame(self, t):
        return self.draw(max(0.0, min(float(self.seconds), t)))


def still(screen):
    """Un élément renvoyé par Widget.screens() (image, (image, secondes) ou Anim) -> image fixe."""
    if isinstance(screen, tuple):
        screen = screen[0]
    return screen.frame(screen.poster) if isinstance(screen, Anim) else screen


def sprite(rows):
    """Dessin en pixels : liste de chaînes, '#' = pixel allumé. À coller avec paste_sprite."""
    img = Image.new("1", (max(len(r) for r in rows), len(rows)), 0)
    img.putdata([1 if c == "#" else 0 for r in rows for c in r.ljust(img.width)])
    return img


def paste_sprite(img, spr, x, y, fill=1):
    img.paste(fill, (int(x), int(y)), spr)


def snow(d, t, n=22, seed=7, top=0, bottom=H):
    """Flocons qui tombent en se balançant (positions calculées à partir de t, sans état)."""
    rnd = random.Random(seed)
    for _ in range(n):
        x0, y0, v, ph = rnd.uniform(0, W), rnd.uniform(0, H), rnd.uniform(5, 13), rnd.uniform(0, 6.3)
        y = top + (y0 + v * t) % (bottom - top)
        d.point((int(x0 + 2.5 * math.sin(t * 1.3 + ph)) % W, int(y)), fill=1)


# ------------------------------------------------------------------ typographie animée
_FONTS, _TEXTS = {}, {}


def font_cached(size, bold=True):
    """Police DejaVu à cette taille, chargée une seule fois (les animations en changent souvent)."""
    if (size, bold) not in _FONTS:
        _FONTS[(size, bold)] = font(size, bold)
    return _FONTS[(size, bold)]


def fit_size(text, max_w=W - 4, max_h=H - 4, sizes=(46, 40, 34, 30, 26, 22, 18, 15, 12, 10)):
    """La plus grande taille de police (gras) pour que le texte tienne dans max_w x max_h."""
    for size in sizes:
        l, t, r, b = font_cached(size).getbbox(text)
        if r - l <= max_w and b - t <= max_h:
            return size
    return sizes[-1]


def text_image(text, size, bold=True):
    """Le texte dessiné une fois pour toutes, rogné au plus juste : à coller avec paste_sprite (rapide sur Pi 1)."""
    key = (text, size, bold)
    if key not in _TEXTS:
        if len(_TEXTS) > 150:   # mémoire bornée : les textes viennent des réglages
            _TEXTS.clear()
        fnt = font_cached(size, bold)
        l, t, r, b = fnt.getbbox(text)
        img = Image.new("1", (max(1, r - l), max(1, b - t)), 0)
        ImageDraw.Draw(img).text((-l, -t), text, font=fnt, fill=1)
        _TEXTS[key] = img
    return _TEXTS[key]


def bounce(p):
    """Chute avec rebonds : 0 = en l'air, 1 = posé. Les impacts ont lieu à p = 0,36, 0,73, 0,91 et 1."""
    p = min(1.0, max(0.0, p))
    if p < 1 / 2.75:
        return 7.5625 * p * p
    if p < 2 / 2.75:
        p -= 1.5 / 2.75
        return 7.5625 * p * p + .75
    if p < 2.5 / 2.75:
        p -= 2.25 / 2.75
        return 7.5625 * p * p + .9375
    p -= 2.625 / 2.75
    return 7.5625 * p * p + .984375


def ease_out(p):
    """Arrivée en douceur (0 à 1)."""
    p = min(1.0, max(0.0, p))
    return 1 - (1 - p) ** 3


TICKER_SIZE, TICKER_SPEED = 24, 55     # taille de police et vitesse (pixels par seconde) des textes défilants


def ticker(text, head=None, size=TICKER_SIZE, speed=TICKER_SPEED, pause=0.7):
    """Texte en gros qui défile lentement de droite à gauche sous le bandeau, comme les titres d'une chaîne d'info.

    head(d) dessine le bandeau du haut (16 px). Un texte assez court pour tenir à l'écran reste fixe, centré.
    Renvoie un écran pour Widget.screens() : une image, ou un écran animé dont la durée dépend de la longueur."""
    text = " ".join(str(text).split())
    base, d = new()
    if head:
        head(d)
    glyph = text_image(text or " ", size)
    gw, gh = glyph.size
    y = 16 + max(0, (H - 16 - gh) // 2)
    if gw <= W - 4:
        paste_sprite(base, glyph, (W - gw) // 2, y)
        return base
    start, stop = W - 34, 44 - gw           # départ : le début du texte déjà visible ; fin : les derniers mots lus
    seconds = pause + (start - stop) / speed + pause

    def draw(t):
        img = base.copy()
        x = start - speed * max(0.0, t - pause)
        paste_sprite(img, glyph, int(max(stop, x)), y)
        return img
    return Anim(draw, seconds=seconds, fps=15, poster=pause + 0.3)


def _smooth(p):
    """Départ et arrivée en douceur (0 à 1)."""
    p = min(1.0, max(0.0, p))
    return p * p * (3 - 2 * p)


def tr_push(a, b, p, dx=0, dy=-1, ease=_smooth):
    """L'image b pousse l'image a hors de l'écran. (dx, dy) = sens du mouvement : (0, -1) vers le haut,
    (0, 1) vers le bas, (-1, 0) vers la gauche, (1, 0) vers la droite."""
    if p <= 0:
        return a
    if p >= 1:
        return b
    k = ease(p)
    ox, oy = int(round(W * k)) * dx, int(round(H * k)) * dy
    img = Image.new("1", (W, H), 0)
    img.paste(a, (ox, oy))
    img.paste(b, (ox - W * dx, oy - H * dy))
    return img


def tr_up(a, b, p):
    """L'image b pousse l'image a vers le haut (utilisé à l'intérieur d'un écran animé)."""
    return tr_push(a, b, p, 0, -1, ease=lambda q: 1 - (1 - min(1.0, max(0.0, q))) ** 3)


_BAYER = None


def tr_fade(a, b, p):
    """Fondu : l'écran n'a que deux couleurs, donc les points de b apparaissent peu à peu, en trame régulière."""
    global _BAYER
    if p <= 0:
        return a
    if p >= 1:
        return b
    if _BAYER is None:  # matrice de Bayer 8x8 répétée sur tout l'écran : seuils de 0 à 252, calculés une fois
        m = _bayer_base(8)
        _BAYER = Image.new("L", (W, H))
        _BAYER.putdata([m[y % 8][x % 8] * 4 for y in range(H) for x in range(W)])
    level = int(_smooth(p) * 256)
    return Image.composite(b, a, _BAYER.point(lambda v: 255 if v < level else 0, "1"))


def _bayer_base(n):
    """Matrice de Bayer n x n (n = 1, 2, 4...), valeurs de 0 à n*n-1."""
    if n == 1:
        return [[0]]
    h = _bayer_base(n // 2)
    return [[4 * v for v in r] + [4 * v + 2 for v in r] for r in h] + [[4 * v + 3 for v in r] + [4 * v + 1 for v in r] for r in h]


def tr_tv(a, b, p):
    """Télé qu'on éteint : l'image s'écrase en une ligne, la ligne se réduit à un point qui s'éteint ;
    puis l'écran suivant s'allume à l'envers (point, ligne, image)."""
    if p <= 0:
        return a
    if p >= 1:
        return b
    src, q = (a, p * 2) if p < .5 else (b, (1 - p) * 2)   # q : 0 = image entière, 1 = écran noir
    img = Image.new("1", (W, H), 0)
    d = ImageDraw.Draw(img)
    if q < .5:                                   # l'image s'écrase vers la ligne du milieu
        h = max(2, int(round(H * (1 - _smooth(q / .5)))))
        img.paste(src.resize((W, h)), (0, (H - h) // 2))
    elif q < .85:                                # la ligne se réduit vers le centre
        w = max(2, int(round(W * (1 - _smooth((q - .5) / .35)))))
        d.rectangle(((W - w) // 2, H // 2 - 1, (W + w) // 2 - 1, H // 2), fill=1)
    elif q < .95:                                # il reste un point
        d.rectangle((W // 2 - 1, H // 2 - 1, W // 2, H // 2), fill=1)
    return img


_FLAKES = None
_TREE = ["...#...", "..###..", ".#####.", "..###..", ".#####.", "#######", "..###..", "#######", "...#..."]
_GIFT = [".##.##.", "..###..", "#######", "#..#..#", "#######", "#..#..#", "#######"]


def tr_snow(a, b, p):
    """Transition de Noël : une chute de neige traverse l'écran de haut en bas et découvre l'écran suivant.

    a = image avant, b = image après, p = avancement de 0 à 1. Le front de neige ondule ; des flocons,
    des petits sapins et des cadeaux le précèdent sur l'ancien écran, quelques retardataires le suivent."""
    global _FLAKES
    if p <= 0:
        return a
    if p >= 1:
        return b
    if _FLAKES is None:  # (x, avance sur le front en pixels, phase, dessin) : tirés une fois pour toutes
        rnd = random.Random(24)
        tree, gift = sprite(_TREE), sprite(_GIFT)
        kinds = [tree, gift] * 5 + ["gros"] * 12 + ["petit"] * 16
        _FLAKES = [(rnd.randrange(4, W - 4), rnd.uniform(-34, 46), rnd.uniform(0, 6.3), k) for k in kinds]
    band = 9
    base = -50 + (H + 50 + 40) * p                    # hauteur du front ; il part au-dessus et finit en dessous
    front = [(x, base + 3.5 * math.sin(x / 11.0 + p * 5)) for x in range(0, W + 8, 8)]
    mask = Image.new("1", (W, H), 0)
    md = ImageDraw.Draw(mask)
    md.polygon([(0, -60)] + [(x, y - band) for x, y in front] + [(W, -60)], fill=1)
    img = Image.composite(b, a, mask)                 # au-dessus du front : le nouvel écran
    d = ImageDraw.Draw(img)
    d.polygon([(x, y - band) for x, y in front] + [(x, y) for x, y in reversed(front)], fill=0)  # bande de nuit
    rnd = random.Random(int(p * 30))
    for _ in range(46):                               # poudreuse dans la bande
        x = rnd.randrange(W)
        d.point((x, base + 3.5 * math.sin(x / 11.0 + p * 5) - rnd.uniform(0, band)), fill=1)
    for x, ahead, ph, kind in _FLAKES:                # flocons, sapins et cadeaux qui se balancent en tombant
        fx, fy = int(x + 3 * math.sin(p * 9 + ph)), int(base + ahead)
        if not -10 <= fy < H + 10:
            continue
        if kind == "gros":
            d.rectangle([fx - 2, fy - 2, fx + 2, fy + 2], fill=0)
            d.line([fx - 2, fy, fx + 2, fy], fill=1)
            d.line([fx, fy - 2, fx, fy + 2], fill=1)
        elif kind == "petit":
            d.rectangle([fx - 1, fy - 1, fx + 2, fy + 2], fill=0)
            d.rectangle([fx, fy, fx + 1, fy + 1], fill=1)
        else:                                         # sapin ou cadeau, sur un fond noir pour rester lisible
            w, h = kind.size
            d.rectangle([fx - w // 2 - 1, fy - h // 2 - 1, fx - w // 2 + w, fy - h // 2 + h], fill=0)
            img.paste(1, (fx - w // 2, fy - h // 2), kind)
    return img


# Transitions entre deux écrans : identifiant -> (fonction(a, b, p), durée en secondes).
# Les identifiants et leurs noms affichés sont dans core.TRANSITIONS.
TRANSITIONS = {
    "neige": (tr_snow, 2.0),
    "haut": (lambda a, b, p: tr_push(a, b, p, 0, -1), 0.7),
    "bas": (lambda a, b, p: tr_push(a, b, p, 0, 1), 0.7),
    "gauche": (lambda a, b, p: tr_push(a, b, p, -1, 0), 0.7),
    "droite": (lambda a, b, p: tr_push(a, b, p, 1, 0), 0.7),
    "fondu": (tr_fade, 1.0),
    "tele": (tr_tv, 1.2),
}


_REV = bytes(int("{:08b}".format(i)[::-1], 2) for i in range(256))


def pack(img):
    """Image 128x64 -> 1024 octets au format SSD1306 (8 pages de 128 colonnes, bit 0 en haut).

    Tout se fait dans PIL (transposition puis tobytes) : pas de boucle Python pixel par pixel,
    indispensable pour animer sur un Pi 1."""
    if img.mode != "1":
        img = img.convert("1")
    cols = img.transpose(Image.TRANSPOSE).tobytes()  # 8 octets par colonne, bit de poids fort en haut
    return b"".join(cols[p::8] for p in range(8)).translate(_REV)


class SSD1306:
    """Pilote minimal SSD1306 128x64 en I2C (sans librairie externe)."""

    def __init__(self, address=0x3C, bus=None):
        import smbus
        if bus is None:
            buses = sorted(int(p.split("-")[-1]) for p in glob.glob("/dev/i2c-*"))
            if not buses:
                raise RuntimeError("aucun /dev/i2c-* : I2C n'est pas active (raspi-config)")
            bus = 1 if 1 in buses else buses[0]
        self.bus, self.addr = smbus.SMBus(bus), address
        for c in (0xAE, 0xD5, 0x80, 0xA8, 0x3F, 0xD3, 0x00, 0x40, 0x8D, 0x14, 0x20, 0x00,
                  0xA1, 0xC8, 0xDA, 0x12, 0x81, 0x7F, 0xD9, 0xF1, 0xDB, 0x40, 0xA4, 0xA6, 0xAF):
            self.cmd(c)
        self.on = True

    def cmd(self, *c):
        self.bus.write_i2c_block_data(self.addr, 0x00, list(c))

    def contrast(self, v):
        self.cmd(0x81, max(0, min(255, int(v))))

    def power(self, on):
        if on != self.on:
            self.cmd(0xAF if on else 0xAE)
            self.on = on

    def show(self, img):
        """Envoie l'image. Seules les bandes de 8 lignes (pages) qui ont changé partent sur le bus."""
        buf = pack(img)
        last = getattr(self, "last", None)
        pages = [p for p in range(8) if last is None or buf[p * W:(p + 1) * W] != last[p * W:(p + 1) * W]]
        if not pages:
            return
        self.cmd(0x21, 0, W - 1, 0x22, pages[0], pages[-1])
        data = list(buf[pages[0] * W:(pages[-1] + 1) * W])
        for i in range(0, len(data), 32):  # 32 octets : maximum d'un bloc SMBus
            self.bus.write_i2c_block_data(self.addr, 0x40, data[i:i + 32])
        self.last = buf
