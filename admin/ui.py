"""Petits composants d'interface pygame, utilisables entierement au clavier.

Le Pi 1 n'a que 2 ports USB (dongle wifi + clavier) : la souris est un bonus.
"""
import math
import os
import time

import pygame

C = {
    "bg": (12, 16, 22), "panel": (22, 28, 36), "panel2": (32, 40, 51), "border": (52, 61, 74),
    "text": (232, 236, 241), "muted": (140, 150, 163), "accent": (0, 190, 140), "blue": (80, 160, 255),
    "gold": (251, 188, 4), "tp": (0, 182, 122), "red": (240, 95, 95), "focus": (255, 255, 255),
}
FONT_DIR = "/usr/share/fonts/truetype/dejavu"
F = {}


def init_fonts(h):
    base = max(13, h // 40)  # 720p -> 18 px

    def f(name, size):
        p = os.path.join(FONT_DIR, name)
        return pygame.font.Font(p if os.path.exists(p) else None, size)
    F.update(small=f("DejaVuSans.ttf", int(base * .8)), normal=f("DejaVuSans.ttf", base),
             bold=f("DejaVuSans-Bold.ttf", base), title=f("DejaVuSans-Bold.ttf", int(base * 1.3)),
             big=f("DejaVuSans-Bold.ttf", int(base * 3.6)), mono=f("DejaVuSansMono.ttf", int(base * .8)))
    F["base"] = base
    return base


def col(c):
    return C[c] if isinstance(c, str) else c


def text(surf, s, pos, font="normal", color="text", anchor="topleft", maxw=None):
    fnt = F[font]
    s = str(s)
    if maxw and fnt.size(s)[0] > maxw:
        while len(s) > 1 and fnt.size(s + "…")[0] > maxw:
            s = s[:-1]
        s += "…"
    img = fnt.render(s, True, col(color))
    r = img.get_rect(**{anchor: pos})
    surf.blit(img, r)
    return r


def panel(surf, rect, color="panel", radius=10, border=None, width=2):
    pygame.draw.rect(surf, col(color), rect, border_radius=radius)
    if border:
        pygame.draw.rect(surf, col(border), rect, width, border_radius=radius)


def star_poly(cx, cy, r, inner=0.45):
    pts = []
    for i in range(10):
        rr = r if i % 2 == 0 else r * inner
        a = -math.pi / 2 + i * math.pi / 5
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    return pts


def stars(surf, x, y, size, rating, color, boxed=False):
    """5 etoiles remplies au prorata de la note (style Google, ou carres style Trustpilot)."""
    gap = max(2, size // 6)
    for i in range(5):
        fill = max(0.0, min(1.0, (rating or 0) - i))
        r = pygame.Rect(x + i * (size + gap), y, size, size)
        old = surf.get_clip()
        if boxed:
            pygame.draw.rect(surf, C["panel2"], r, border_radius=3)
            if fill > 0:
                surf.set_clip(pygame.Rect(r.x, r.y, int(size * fill), size).clip(old))
                pygame.draw.rect(surf, col(color), r, border_radius=3)
                surf.set_clip(old)
            pygame.draw.polygon(surf, (255, 255, 255), star_poly(r.centerx, r.centery + 1, size * .38))
        else:
            pts = star_poly(r.centerx, r.centery, size / 2)
            pygame.draw.polygon(surf, C["panel2"], pts)
            if fill > 0:
                surf.set_clip(pygame.Rect(r.x, r.y, int(size * fill), size).clip(old))
                pygame.draw.polygon(surf, col(color), pts)
                surf.set_clip(old)
    return 5 * (size + gap)


def sparkline(surf, rect, points, color, label_fmt="{:.1f}"):
    """points = [(timestamp, valeur)] ; trace la courbe avec min/max."""
    if len(points) < 2:
        text(surf, "Historique en cours de constitution", rect.center, "small", "muted", "center")
        return
    vals = [v for _, v in points]
    lo, hi = min(vals), max(vals)
    if hi - lo < 0.2:
        mid = (hi + lo) / 2
        lo, hi = mid - 0.1, mid + 0.1
    t0, t1 = points[0][0], points[-1][0]
    span = max(1, t1 - t0)
    pad = F["base"] * 3
    area = pygame.Rect(rect.x, rect.y + 4, rect.w - pad, rect.h - 8)

    def xy(t, v):
        return (area.x + (t - t0) / span * area.w, area.bottom - (v - lo) / (hi - lo) * area.h)
    pts = [xy(t, v) for t, v in points]
    pygame.draw.line(surf, C["border"], (area.x, area.bottom), (area.right, area.bottom))
    pygame.draw.lines(surf, col(color), False, pts, 2)
    pygame.draw.circle(surf, col(color), (int(pts[-1][0]), int(pts[-1][1])), 4)
    text(surf, label_fmt.format(hi).replace(".", ","), (rect.right, area.y), "small", "muted", "topright")
    text(surf, label_fmt.format(lo).replace(".", ","), (rect.right, area.bottom), "small", "muted", "bottomright")


# ------------------------------------------------------------------ controls
class Control:
    focusable = True

    def __init__(self):
        self.rect = pygame.Rect(0, 0, 0, 0)
        self.visible = True

    def draw(self, surf, focused):
        pass

    def key(self, ev):
        return False

    def click(self, pos):
        return False


class Button(Control):
    def __init__(self, label, cb, kind="normal"):
        super().__init__()
        self.label, self.cb, self.kind = label, cb, kind
        self.confirm_until = 0

    def fire(self):
        if self.kind == "danger" and time.time() > self.confirm_until:
            self.confirm_until = time.time() + 4  # 2e appui dans les 4 s pour confirmer
            return
        self.confirm_until = 0
        self.cb()

    def draw(self, surf, focused):
        color = {"primary": "accent", "danger": "red"}.get(self.kind, "panel2")
        panel(surf, self.rect, color, 8, "focus" if focused else None, 3)
        label = "Confirmer ? (appuyer encore)" if time.time() < self.confirm_until else self.label
        fg = (10, 14, 20) if self.kind in ("primary", "danger") else C["text"]
        text(surf, label, self.rect.center, "bold", fg, "center", self.rect.w - 16)

    def key(self, ev):
        if ev.type == pygame.KEYDOWN and ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            self.fire()
            return True
        return False

    def click(self, pos):
        self.fire()
        return True


class TextInput(Control):
    """Champ texte. kind = text | int | float | password."""

    def __init__(self, label, value="", kind="text", help=""):
        super().__init__()
        self.label, self.value, self.kind, self.help = label, "" if value is None else str(value), kind, help
        self.reveal = False

    @staticmethod
    def height():
        return int(F["base"] * 3.4)

    def draw(self, surf, focused):
        b = F["base"]
        text(surf, self.label, (self.rect.x, self.rect.y), "small", "muted")
        if self.help:
            lw = F["small"].size(self.label)[0]
            text(surf, self.help, (self.rect.right, self.rect.y), "small", (95, 105, 118), "topright",
                 self.rect.w - lw - 16)
        box = pygame.Rect(self.rect.x, self.rect.y + int(b * 1.2), self.rect.w, int(b * 1.9))
        panel(surf, box, "panel2", 6, "accent" if focused else "border", 2)
        shown = self.value
        if self.kind == "password" and not (focused and self.reveal):
            shown = "•" * min(len(self.value), 40)
        cur = "|" if focused and int(time.time() * 2) % 2 == 0 else ""
        text(surf, shown + cur, (box.x + 8, box.centery), "normal", "text", "midleft", box.w - 16)

    def key(self, ev):
        if ev.type == pygame.TEXTINPUT:
            ch = ev.text
            if self.kind == "int" and not ch.isdigit():
                return True
            if self.kind == "float" and not all(c in "0123456789.,-" for c in ch):
                return True
            self.value += ch
            return True
        if ev.type == pygame.KEYDOWN:
            if ev.key == pygame.K_BACKSPACE:
                self.value = self.value[:-1]
                return True
            if ev.key == pygame.K_u and ev.mod & pygame.KMOD_CTRL:
                self.value = ""
                return True
            if ev.key == pygame.K_v and ev.mod & pygame.KMOD_CTRL and self.kind == "password":
                self.reveal = not self.reveal
                return True
        return False


class Toggle(Control):
    def __init__(self, label, value=False, help=""):
        super().__init__()
        self.label, self.value, self.help = label, bool(value), help

    @staticmethod
    def height():
        return int(F["base"] * 2.2)

    def draw(self, surf, focused):
        b = F["base"]
        sw = pygame.Rect(self.rect.x, self.rect.y + 2, int(b * 2.6), int(b * 1.4))
        panel(surf, sw, "accent" if self.value else "panel2", sw.h // 2, "focus" if focused else "border", 2)
        knob = sw.h // 2 - 3
        cx = sw.right - knob - 4 if self.value else sw.x + knob + 4
        pygame.draw.circle(surf, C["text"], (cx, sw.centery), knob)
        r = text(surf, self.label, (sw.right + 12, sw.centery), "normal", "text", "midleft")
        if self.help:
            text(surf, self.help, (r.right + 12, sw.centery), "small", "muted", "midleft",
                 self.rect.right - r.right - 12)

    def key(self, ev):
        if ev.type == pygame.KEYDOWN and ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            self.value = not self.value
            return True
        return False

    def click(self, pos):
        self.value = not self.value
        return True


def wrap(s, font, width):
    lines = []
    for para in str(s).split("\n"):
        cur = ""
        for w in para.split():
            t = (cur + " " + w).strip()
            if F[font].size(t)[0] <= width:
                cur = t
            else:
                if cur:
                    lines.append(cur)
                cur = w
        lines.append(cur)
    return lines


class ListBox(Control):
    """Liste selectionnable. items = [(texte, texte_droite, donnee)]."""

    def __init__(self, rows=5, on_activate=None, empty="(vide)", on_change=None):
        super().__init__()
        self.rows, self.on_activate, self.empty, self.on_change = rows, on_activate, empty, on_change
        self.items, self.sel, self.top = [], 0, 0

    @staticmethod
    def row_h():
        return int(F["base"] * 1.8)

    def set_items(self, items):
        self.items = items
        self.sel = min(self.sel, max(0, len(items) - 1))
        self.top = 0

    def changed(self):
        if self.on_change and self.items:
            self.on_change(self.items[self.sel])

    def selected(self):
        return self.items[self.sel] if self.items else None

    def draw(self, surf, focused):
        panel(surf, self.rect, "panel2", 6, "accent" if focused else "border", 2)
        rh = self.row_h()
        if not self.items:
            text(surf, self.empty, (self.rect.x + 10, self.rect.y + rh // 2), "normal", "muted", "midleft")
            return
        if self.sel < self.top:
            self.top = self.sel
        if self.sel >= self.top + self.rows:
            self.top = self.sel - self.rows + 1
        for i in range(self.top, min(len(self.items), self.top + self.rows)):
            r = pygame.Rect(self.rect.x + 3, self.rect.y + 3 + (i - self.top) * rh, self.rect.w - 6, rh - 2)
            if i == self.sel:
                pygame.draw.rect(surf, C["blue"] if focused else C["border"], r, border_radius=5)
            label, right = self.items[i][0], self.items[i][1]
            rw = text(surf, right, (r.right - 8, r.centery), "small", "text" if i == self.sel else "muted",
                      "midright").w if right else 0
            text(surf, label, (r.x + 8, r.centery), "normal", "text", "midleft", r.w - rw - 24)
        if len(self.items) > self.rows:
            text(surf, "%d/%d" % (self.sel + 1, len(self.items)), (self.rect.right - 6, self.rect.bottom + 2),
                 "small", "muted", "topright")

    def key(self, ev):
        if ev.type != pygame.KEYDOWN or not self.items:
            return False
        if ev.key == pygame.K_DOWN and self.sel < len(self.items) - 1:
            self.sel += 1
            self.changed()
            return True
        if ev.key == pygame.K_UP and self.sel > 0:
            self.sel -= 1
            self.changed()
            return True
        if ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER) and self.on_activate:
            self.on_activate(self.items[self.sel])
            return True
        return False

    def click(self, pos):
        i = self.top + (pos[1] - self.rect.y - 3) // self.row_h()
        if 0 <= i < len(self.items):
            self.sel = i
            self.changed()
            if self.on_activate:
                self.on_activate(self.items[i])
        return True


class Page:
    title = ""
    hint = "Tab / flèches : se déplacer    Entrée : valider    F1 à F6 : changer de page"

    def __init__(self, app):
        self.app = app
        self.controls = []
        self.focus = 0
        self.msg = ("", "muted")
        self.rect = pygame.Rect(0, 0, 0, 0)

    def layout(self, rect):
        self.rect = rect

    def on_show(self):
        pass

    def update(self):
        return False

    def say(self, msg, color="muted"):
        self.msg = (msg, color)

    def _focusables(self):
        return [i for i, w in enumerate(self.controls) if w.focusable and w.visible]

    def move_focus(self, d):
        idx = self._focusables()
        if not idx:
            return
        pos = idx.index(self.focus) if self.focus in idx else 0
        self.focus = idx[(pos + d) % len(idx)]

    def focus_on(self, control):
        self.focus = self.controls.index(control)

    def handle_event(self, ev):
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            for i, w in enumerate(self.controls):
                if w.visible and w.focusable and w.rect.collidepoint(ev.pos):
                    self.focus = i
                    w.click(ev.pos)
                    return
            return
        w = self.controls[self.focus] if 0 <= self.focus < len(self.controls) else None
        if w and w.visible and w.key(ev):
            return
        if ev.type == pygame.KEYDOWN:
            back = ev.mod & pygame.KMOD_SHIFT
            if ev.key == pygame.K_TAB:
                self.move_focus(-1 if back else 1)
            elif ev.key in (pygame.K_DOWN, pygame.K_RETURN, pygame.K_KP_ENTER):
                self.move_focus(1)
            elif ev.key == pygame.K_UP:
                self.move_focus(-1)

    def draw_content(self, surf):
        pass

    def draw(self, surf):
        self.draw_content(surf)
        for i, w in enumerate(self.controls):
            if w.visible:
                w.draw(surf, i == self.focus)
