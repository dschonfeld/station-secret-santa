#!/usr/bin/env python3
"""Interface d'administration HDMI de la station Secret Santa (pygame, plein écran, clavier).

Lancée automatiquement quand un écran HDMI est branché (voir hdmi_watch.py).
Test sur PC : SANTA_FAKE=1 SANTA_WINDOW=1280x720 python3 admin.py
"""
import os
import queue
import sys
import threading
import time
import traceback

import pygame

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # dossier station-secret-santa : core, oledlib, widgets

import core
import montage  # noqa: E402
import oledlib  # noqa: E402
import sysinfo  # noqa: E402
import ui  # noqa: E402
from ui import C, F, Button, ListBox, Page, TextInput, Toggle, panel, text  # noqa: E402

KONAMI = [pygame.K_UP, pygame.K_UP, pygame.K_DOWN, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT,
          pygame.K_LEFT, pygame.K_RIGHT, pygame.K_b, pygame.K_a]


def oled_surface(img, scale=2):
    """Image OLED (PIL, 1 bit) -> surface pygame, en blanc sur noir comme l'écran."""
    from PIL import Image
    rgb = Image.new("RGB", img.size, (0, 0, 0))
    rgb.paste((236, 240, 245), (0, 0), img.convert("1"))
    surf = pygame.image.fromstring(rgb.tobytes(), rgb.size, "RGB")
    return pygame.transform.scale(surf, (img.size[0] * scale, img.size[1] * scale))


def fmt_age(ts):
    if not ts:
        return "jamais"
    m = int((time.time() - ts) / 60)
    if m < 1:
        return "à l'instant"
    if m < 60:
        return "il y a %d min" % m
    if m < 48 * 60:
        return "il y a %d h" % (m // 60)
    return "il y a %d jours" % (m // 1440)


def fmt_dur(s):
    s = int(s)
    d, h, m = s // 86400, s % 86400 // 3600, s % 3600 // 60
    return ("%d j " % d if d else "") + "%d h %02d" % (h, m)


# ====================================================================== tableau de bord
class Dashboard(Page):
    title = "Tableau de bord"
    hint = "R : actualiser les données    F1 à F6 : changer de page"

    def __init__(self, app):
        super().__init__(app)
        self.btn = Button("Actualiser (R)", self.refresh, "primary")
        self.controls = [self.btn]
        self.preview_i = 0
        self.preview_t = 0
        self.preview = []

    def refresh(self):
        core.touch(core.REFRESH_FLAG)
        self.say("Actualisation demandée à la station...", "accent")
        self.app.later(8, self.app.reload_cache)

    def handle_event(self, ev):
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_r:
            self.refresh()
            return
        super().handle_event(ev)

    def update(self):
        if time.time() - self.preview_t > 4:
            self.preview_t = time.time()
            try:
                shots = []
                for m in core.deck_widgets(self.app.cfg, self.app.widgets):
                    mc = self.app.cfg["widgets"].get(m.id, {})
                    for s in m.screens(mc, self.app.cache.get(m.id, {})):
                        shots.append(oledlib.still(s))
                if shots:
                    self.preview_i = (self.preview_i + 1) % len(shots)
                    self.preview = [oled_surface(shots[self.preview_i], 1)]
            except Exception:
                self.preview = []
            return True
        return False

    def draw_content(self, surf):
        b = F["base"]
        r = self.rect
        cards = []
        for m in core.deck_widgets(self.app.cfg, self.app.widgets, unique=True):   # widgets du deck affiché
            mc = self.app.cfg["widgets"].get(m.id, {})
            try:
                c = m.card(mc, self.app.cache.get(m.id, {}))
            except Exception as e:
                c = {"title": m.title, "lines": ["Erreur : %s" % e]}
            if c:
                cards.append((m, c))
        strip_h = int(b * 5.2)
        grid = pygame.Rect(r.x, r.y, r.w, r.h - strip_h - b)
        cols = 2 if len(cards) > 1 else 1
        rows = max(1, (len(cards) + cols - 1) // cols)
        gap = b
        cw, ch = (grid.w - gap * (cols - 1)) // cols, (grid.h - gap * (rows - 1)) // rows
        for i, (m, c) in enumerate(cards):
            cr = pygame.Rect(grid.x + (i % cols) * (cw + gap), grid.y + (i // cols) * (ch + gap), cw, ch)
            self.draw_card(surf, cr, m, c)
        # bandeau système
        s = self.app.sys
        wifi = s.get("wifi", {})
        sr = pygame.Rect(r.x, r.bottom - strip_h, r.w, strip_h)
        tiles = [
            ("Wifi", wifi.get("ssid") or "non connecté",
             ("signal %s %%" % wifi["signal"]) if wifi.get("signal") is not None else wifi.get("state", "")),
            ("Adresse", wifi.get("ip") or "-", s.get("hostname", "") + ".local"),
            ("Raspberry Pi", ("%.0f °C" % s["temp"]) if s.get("temp") else "-",
             "RAM %s/%s Mo" % (s.get("ram_used", "?"), s.get("ram_total", "?"))),
            ("Station OLED", s.get("station", "?"), "allumé depuis " + fmt_dur(s.get("uptime", 0))),
        ]
        pw = 128 + b
        bw = int(b * 13)
        tw = (sr.w - pw - bw - gap * 5) // 4
        for i, (t, v, sub) in enumerate(tiles):
            tr = pygame.Rect(sr.x + i * (tw + gap), sr.y, tw, sr.h)
            panel(surf, tr)
            text(surf, t, (tr.x + b // 2, tr.y + b // 3), "small", "muted")
            color = "red" if (t == "Station OLED" and v != "active") or v == "non connecté" else "text"
            text(surf, v, (tr.x + b // 2, tr.y + int(b * 1.5)), "bold", color, maxw=tr.w - b)
            text(surf, sub, (tr.x + b // 2, tr.y + int(b * 3.2)), "small", "muted", maxw=tr.w - b)
        orr = pygame.Rect(sr.x + 4 * (tw + gap), sr.y, pw, sr.h)
        panel(surf, orr, (0, 0, 0))
        if self.preview:
            surf.blit(self.preview[0], self.preview[0].get_rect(center=orr.center))
        self.btn.rect = pygame.Rect(orr.right + gap, sr.y + (sr.h - int(b * 2.4)) // 2, bw, int(b * 2.4))
        if self.msg[0]:
            text(surf, self.msg[0], (self.btn.rect.centerx, self.btn.rect.bottom + 4), "small", self.msg[1],
                 "midtop", bw + 60)

    def draw_card(self, surf, cr, m, c):
        b = F["base"]
        panel(surf, cr)
        pygame.draw.rect(surf, m.color, (cr.x, cr.y + 10, 5, cr.h - 20), border_radius=3)
        x, y = cr.x + b + 6, cr.y + int(b * .7)
        text(surf, c.get("title", m.title), (x, y), "title", "text", maxw=cr.w - 2 * b)
        entry = self.app.cache.get(m.id, {})
        err = entry.get("error")
        if m.refresh_hours:
            text(surf, "mis à jour " + fmt_age(entry.get("at")), (cr.right - b, y + 4), "small", "muted", "topright")
        y += int(b * 2)
        if "text" in c:
            for i, line in enumerate(ui.wrap(c["text"], "normal", cr.w - 2 * b - 6)[:int((cr.bottom - y) / (b * 1.4))]):
                text(surf, line, (x, y + i * int(b * 1.4)), "normal")
            return
        big = c.get("big")
        if isinstance(big, float):
            big = ("%.1f" % big).replace(".", ",")
        bigr = text(surf, big if big not in (None, "") else "…", (x, y - b // 3), "big", "text")
        bx = bigr.right + b
        if c.get("rating") is not None:
            text(surf, "/5", (bigr.right + 2, bigr.bottom - int(b * 1.6)), "normal", "muted")
            bx += int(b * 1.5)
            ui.stars(surf, bx, y + int(b * .6), int(b * 1.8), c["rating"],
                     C["tp"] if c.get("stars") == "boxed" else C["gold"], boxed=c.get("stars") == "boxed")
        if c.get("sub"):
            text(surf, c["sub"], (bx, y + int(b * 2.9)), "normal", "muted", maxw=cr.right - bx - b)
        ly = bigr.bottom + b // 2
        for i, line in enumerate(c.get("lines", [])[:3]):
            text(surf, "• " + line, (x, ly + i * int(b * 1.35)), "normal", "text", maxw=cr.w - 2 * b)
        bottom = cr.bottom - b // 2
        if err:
            text(surf, "Dernière erreur : " + err, (x, cr.bottom - int(b * 1.4)), "small", "red", maxw=cr.w - 2 * b)
            bottom -= int(b * 1.4)
        if m.history_key:
            hr = pygame.Rect(x, ly, cr.w - 2 * b - 6, bottom - ly)
            if hr.h > b * 2:
                ui.sparkline(surf, hr, core.read_history(m.id), m.color)


# ====================================================================== wifi
class WifiPage(Page):
    title = "Wifi"

    def __init__(self, app):
        super().__init__(app)
        self.saved = ListBox(5, empty="aucun réseau enregistré")
        self.forget = Button("Oublier ce réseau", self.do_forget, "danger")
        self.scan_btn = Button("Rechercher les réseaux", self.do_scan, "primary")
        self.nets = ListBox(7, on_activate=self.pick, empty="lance une recherche", on_change=self.pick_soft)
        self.ssid = TextInput("Nom du réseau (SSID)", help="rempli en choisissant dans la liste")
        self.pw = TextInput("Mot de passe", kind="password", help="Ctrl+V pour l'afficher")
        self.connect = Button("Se connecter", self.do_connect, "primary")
        self.hotspot_btn = Button("Point d'accès téléphone", self.toggle_hotspot)
        self.controls = [self.scan_btn, self.nets, self.ssid, self.pw, self.connect, self.saved, self.forget,
                        self.hotspot_btn]
        self.busy = False

    def layout(self, rect):
        super().layout(rect)
        b = F["base"]
        lw = int(rect.w * .40)
        self.left = pygame.Rect(rect.x, rect.y, lw, rect.h)
        self.right = pygame.Rect(rect.x + lw + b, rect.y, rect.w - lw - b, rect.h)
        y = self.left.y + int(b * 7.5)
        self.saved.rect = pygame.Rect(self.left.x + b, y + int(b * 1.5), lw - 2 * b, self.saved.rows * ListBox.row_h() + 6)
        self.forget.rect = pygame.Rect(self.left.x + b, self.saved.rect.bottom + b, lw - 2 * b, int(b * 2.3))
        self.hotspot_btn.rect = pygame.Rect(self.left.x + b, self.forget.rect.bottom + int(b * 2.6), lw - 2 * b,
                                            int(b * 2.3))
        x, w = self.right.x + b, self.right.w - 2 * b
        self.scan_btn.rect = pygame.Rect(x, self.right.y + b, int(b * 17), int(b * 2.3))
        self.nets.rect = pygame.Rect(x, self.scan_btn.rect.bottom + b, w, self.nets.rows * ListBox.row_h() + 6)
        y = self.nets.rect.bottom + b
        self.ssid.rect = pygame.Rect(x, y, w // 2 - b // 2, TextInput.height())
        self.pw.rect = pygame.Rect(x + w // 2 + b // 2, y, w // 2 - b // 2, TextInput.height())
        self.connect.rect = pygame.Rect(x, self.pw.rect.bottom + b // 2, int(b * 14), int(b * 2.3))

    def on_show(self):
        self.load_saved()

    def load_saved(self):
        self.app.bg(sysinfo.saved_networks, lambda r: self.saved.set_items([(n, "", n) for n in r]))

    def do_scan(self):
        if self.busy:
            return
        self.busy = True
        self.say("Recherche des réseaux... (10 à 20 s sur un Pi 1)", "accent")

        def done(r):
            self.busy = False
            if isinstance(r, Exception):
                self.say("Échec de la recherche : %s" % r, "red")
                return
            bars = lambda s: "▂▄▆█"[:max(1, min(4, s // 25 + 1))]
            self.nets.set_items([(("● " if n["in_use"] else "") + n["ssid"],
                                  "%s %d%%  %s" % (bars(n["signal"]), n["signal"], n["security"] or "ouvert"), n)
                                 for n in r])
            self.say("%d réseaux trouvés. Choisis-en un puis Entrée." % len(r))
        self.app.bg(sysinfo.wifi_scan, done)

    def toggle_hotspot(self):
        if core.hotspot_status().get("active"):
            core.touch(core.HOTSPOT_OFF)
            self.say("Fermeture du point d'accès demandée.", "accent")
        else:
            core.touch(core.HOTSPOT_ON)
            self.say("Ouverture du point d'accès (15 min). Le wifi actuel va se couper : "
                     "suis les instructions sur l'écran OLED.", "accent")

    def pick_soft(self, item):
        self.ssid.value = item[2]["ssid"]

    def pick(self, item):
        self.ssid.value = item[2]["ssid"]
        self.focus_on(self.pw if item[2]["security"] else self.connect)

    def do_connect(self):
        ssid = self.ssid.value.strip()
        if not ssid or self.busy:
            self.say("Choisis un réseau ou tape son nom.", "red")
            return
        self.busy = True
        self.say("Connexion à %s..." % ssid, "accent")

        def done(r):
            self.busy = False
            if isinstance(r, Exception):
                self.say(str(r), "red")
                return
            ok, msg = r
            self.say(("Connecté ! " if ok else "Échec : ") + msg, "accent" if ok else "red")
            if ok:
                self.pw.value = ""
                self.load_saved()
                self.app.poll_now()
        self.app.bg(lambda: sysinfo.wifi_connect(ssid, self.pw.value), done)

    def do_forget(self):
        it = self.saved.selected()
        if not it:
            return
        self.app.bg(lambda: sysinfo.forget_network(it[2]),
                    lambda r: (self.say(r[1] if not isinstance(r, Exception) else str(r)), self.load_saved()))

    def draw_content(self, surf):
        b = F["base"]
        panel(surf, self.left)
        panel(surf, self.right)
        w = self.app.sys.get("wifi", {})
        x, y = self.left.x + b, self.left.y + b
        text(surf, "Connexion actuelle", (x, y), "title")
        ok = w.get("state") == "connecte"
        text(surf, w.get("ssid") or "Non connecté", (x, y + int(b * 2.2)), "bold", "accent" if ok else "red")
        text(surf, "Adresse IP : %s" % (w.get("ip") or "-"), (x, y + int(b * 3.7)), "normal", "muted")
        if w.get("signal") is not None:
            text(surf, "Signal : %d %%" % w["signal"], (x, y + int(b * 5.0)), "normal", "muted")
        text(surf, "Réseaux enregistrés", (x, self.saved.rect.y - int(b * 1.5)), "small", "muted")
        if self.msg[0]:
            for i, line in enumerate(ui.wrap(self.msg[0], "normal", self.right.w - 2 * b)[:3]):
                text(surf, line, (self.right.x + b, self.connect.rect.bottom + b + i * int(b * 1.4)), "normal",
                     self.msg[1])
        hs = core.hotspot_status()
        self.hotspot_btn.label = "Fermer le point d'accès" if hs.get("active") else "Ouvrir le point d'accès (téléphone)"
        ytxt = self.hotspot_btn.rect.y - int(b * 1.4)
        if hs.get("active"):
            text(surf, "Point d'accès %s  ·  mot de passe %s" % (hs.get("ssid"), hs.get("password")),
                 (self.left.x + b, ytxt), "small", "gold", maxw=self.left.w - 2 * b)
        elif hs.get("error"):
            text(surf, "Point d'accès : " + hs["error"], (self.left.x + b, ytxt), "small", "red", maxw=self.left.w - 2 * b)
        else:
            text(surf, "Sans wifi connu, il s'ouvre seul après 2 min.", (self.left.x + b, ytxt), "small", "muted")
        tip = "Astuce : ajoute ici le wifi du bureau. Le Pi se connecte tout seul au réseau enregistré disponible."
        for i, line in enumerate(reversed(ui.wrap(tip, "small", self.left.w - 2 * b))):
            text(surf, line, (self.left.x + b, self.left.bottom - b - i * int(b * 1.1)), "small", "muted", "bottomleft")


# ====================================================================== réglages / widgets
class SettingsPage(Page):
    title = "Réglages"
    hint = "Choisis une section à gauche    Tab : champ suivant    Ctrl+S : enregistrer"

    def __init__(self, app):
        super().__init__(app)
        self.sections = ListBox(9, on_change=self.select, on_activate=lambda it: self.move_focus(1))
        self.save_btn = Button("Enregistrer (Ctrl+S)", self.save, "primary")
        self.test_btn = Button("Tester maintenant", self.test)
        self.reload_btn = Button("Recharger les widgets", self.reload_widgets)
        self.deck_btn = Button("Deck affiché", self.next_deck)   # section Général : passe au deck suivant
        self.tr_btn = Button("Transition", self.next_transition)  # section Général : transition du deck affiché
        self.fields = []
        self.drafts = {}      # section -> {clé: valeur} non enregistrées
        self.current = None
        self.preview, self.preview_i, self.preview_t = [], 0, 0
        self.test_data = {}
        self.fill_sections()

    def fill_sections(self):
        items = [("Général", "écran OLED", None)]
        in_deck = core.active_deck(self.app.cfg)["items"]
        for m in self.app.widgets:
            on = m.id in in_deck   # ✓ : le widget est dans le deck affiché
            items.append((("✓ " if on else "✗ ") + m.title, "", m))
        sel = self.sections.sel
        self.sections.set_items(items)
        self.sections.sel = min(sel, len(items) - 1)
        self.select(items[self.sections.sel])

    def section_id(self, m):
        return "general" if m is None else m.id

    def values_for(self, m):
        sid = self.section_id(m)
        base = self.app.cfg["general"] if m is None else self.app.cfg["widgets"].get(m.id, {})
        v = dict(base)
        v.update(self.drafts.get(sid, {}))
        return v

    def stash(self):
        """Garde les valeurs tapées quand on change de section."""
        if self.current is None and not self.fields:
            return
        sid = self.section_id(self.current)
        saved = self.app.cfg["general"] if self.current is None else self.app.cfg["widgets"].get(sid, {})
        for k, w, s in self.fields:
            try:
                v = self.read(w, s)
            except ValueError:
                continue
            if v != saved.get(k, s.default) and not (v in ("", None) and saved.get(k) in ("", None)):
                self.drafts.setdefault(sid, {})[k] = v
            elif k in self.drafts.get(sid, {}):
                del self.drafts[sid][k]
        if sid in self.drafts and not self.drafts[sid]:
            del self.drafts[sid]

    @staticmethod
    def read(w, s):
        if isinstance(w, Toggle):
            return w.value
        v = w.value.strip()
        if s.type == "int":
            return int(v) if v else None
        if s.type == "float":
            return float(v.replace(",", ".")) if v else None
        return v

    def select(self, item):
        if self.fields:
            self.stash()
        m = item[2]
        self.current = m
        vals = self.values_for(m)
        settings = core.GENERAL if m is None else list(m.settings)
        self.fields = []
        for s in settings:
            v = vals.get(s.key, s.default)
            if s.type == "bool":
                w = Toggle(s.label, v, s.help)
            else:
                if s.type == "float" and v is not None:
                    v = str(v).replace(".", ",")
                kind = s.type if s.type in ("int", "float", "password") else "text"
                w = TextInput(s.label, "" if v is None else v, kind, s.help)
            self.fields.append((s.key, w, s))
        self.test_data = {}
        self.preview_t = 0
        self.controls = [self.sections] + [w for _, w, _ in self.fields] + [self.save_btn, self.test_btn, self.deck_btn, self.tr_btn,
                                                                           self.reload_btn]
        self.test_btn.visible = m is not None
        self.deck_btn.visible = self.tr_btn.visible = m is None
        self.tr_btn.label = "Transition : %s" % dict(core.TRANSITIONS).get(core.active_deck(self.app.cfg).get("transition"), "?")
        self.deck_btn.label = "Deck affiché : %s" % core.active_deck(self.app.cfg)["name"]
        self.focus = 0
        self.layout(self.rect)

    def layout(self, rect):
        super().layout(rect)
        if not rect.w:
            return
        b = F["base"]
        lw = int(rect.w * .27)
        self.left = pygame.Rect(rect.x, rect.y, lw, rect.h)
        self.right = pygame.Rect(rect.x + lw + b, rect.y, rect.w - lw - b, rect.h)
        self.sections.rect = pygame.Rect(self.left.x + b // 2, self.left.y + int(b * 2.4), lw - b,
                                         self.sections.rows * ListBox.row_h() + 6)
        self.reload_btn.rect = pygame.Rect(self.left.x + b // 2, self.left.bottom - int(b * 3), lw - b, int(b * 2.3))
        fx, fy = self.right.x + b, self.right.y + int(b * 4.6)
        fw = int(self.right.w * .58)
        for _, w, _ in self.fields:
            h = w.height()
            w.rect = pygame.Rect(fx, fy, fw, h)
            fy += h + b // 3
        by = self.right.bottom - int(b * 3)
        self.save_btn.rect = pygame.Rect(fx, by, int(b * 15), int(b * 2.3))
        self.test_btn.rect = pygame.Rect(self.save_btn.rect.right + b, by, int(b * 14), int(b * 2.3))
        dy = by - int(b * 3)   # deck et transition : une ligne au-dessus du bouton Enregistrer
        self.deck_btn.rect = pygame.Rect(fx, dy, int(b * 22), int(b * 2.3))
        self.tr_btn.rect = pygame.Rect(self.deck_btn.rect.right + b, dy, int(b * 22), int(b * 2.3))
        self.preview_rect = pygame.Rect(fx + fw + b * 2, self.right.y + int(b * 6), 256, 128)

    def handle_event(self, ev):
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_s and ev.mod & pygame.KMOD_CTRL:
            self.save()
            return
        super().handle_event(ev)

    def next_transition(self):
        """Passe à la transition suivante pour le deck affiché (même choix que sur la page web, onglet Decks)."""
        cfg = core.load_config(self.app.widgets)
        d, ids = core.active_deck(cfg), [t for t, _ in core.TRANSITIONS]
        d["transition"] = ids[(ids.index(d["transition"]) + 1) % len(ids)] if d.get("transition") in ids else ids[0]
        try:
            core.save_config(cfg)
            self.app.cfg = cfg
            self.say("Transition du deck « %s » : %s" % (d["name"], dict(core.TRANSITIONS)[d["transition"]]), "accent")
            self.fill_sections()
        except Exception as e:
            self.say("Impossible d'enregistrer : %s" % e, "red")

    def next_deck(self):
        """Passe au deck suivant (les decks se composent sur la page web, onglet Decks)."""
        cfg = core.load_config(self.app.widgets)   # relu : la page web a pu changer les decks
        ids = [d["id"] for d in cfg["decks"]]
        cfg["active_deck"] = ids[(ids.index(cfg["active_deck"]) + 1) % len(ids)] if cfg["active_deck"] in ids else ids[0]
        try:
            core.save_config(cfg)
            self.app.cfg = cfg
            self.say("Deck affiché : %s" % core.active_deck(cfg)["name"], "accent")
            self.fill_sections()
        except Exception as e:
            self.say("Impossible d'enregistrer : %s" % e, "red")

    def save(self):
        self.stash()
        cfg = core.load_config(self.app.widgets)   # relu : ne pas écraser ce que la page web a changé entre-temps
        self.app.cfg = cfg
        for sid, vals in self.drafts.items():
            if sid == "general":
                cfg["general"].update(vals)
            else:
                cfg["widgets"].setdefault(sid, {}).update(vals)
        try:
            core.save_config(cfg)
            self.drafts = {}
            self.say("Enregistré. La station applique les réglages tout de suite.", "accent")
            self.fill_sections()
        except Exception as e:
            self.say("Impossible d'enregistrer : %s" % e, "red")

    def test(self):
        m = self.current
        if m is None:
            return
        self.stash()
        mc = self.values_for(m)
        if not m.refresh_hours:
            self.say("Ce widget n'a rien à télécharger : regarde l'aperçu à droite.", "muted")
            self.preview_t = 0
            return
        self.say("Test de %s en cours..." % m.title, "accent")
        prev = (self.app.cache.get(m.id) or {}).get("data") or {}

        def done(r):
            if isinstance(r, Exception):
                self.say("Échec : %s" % r, "red")
                return
            self.test_data = {"data": r, "at": time.time()}
            short = ", ".join("%s = %s" % (k, v) for k, v in r.items() if not isinstance(v, (dict, list)) and k != "source")
            self.say("OK : " + short, "accent")
            self.preview_t = 0
        self.app.bg(lambda: m.fetch(mc, prev), done)

    def reload_widgets(self):
        self.app.load_widgets()
        self.fill_sections()
        n_err = len(self.app.mod_errors)
        self.say("%d widgets chargés%s. Pense à redémarrer la station (F4) pour l'écran OLED."
                 % (len(self.app.widgets), (", %d en erreur (voir F4)" % n_err) if n_err else ""),
                 "red" if n_err else "accent")

    def update(self):
        if time.time() - self.preview_t < 3:
            return False
        self.preview_t = time.time()
        m = self.current
        self.preview = []
        if m is not None:
            try:
                mc = self.values_for(m)
                data = self.test_data or self.app.cache.get(m.id, {})
                shots = [oledlib.still(s) for s in m.screens(mc, data)]
                if shots:
                    self.preview_i = (self.preview_i + 1) % len(shots)
                    self.preview = [oled_surface(shots[self.preview_i]), self.preview_i, len(shots)]
            except Exception as e:
                self.preview = [None, str(e)]
        return True

    def draw_content(self, surf):
        b = F["base"]
        panel(surf, self.left)
        panel(surf, self.right)
        text(surf, "Sections", (self.left.x + b, self.left.y + b // 2), "title")
        m = self.current
        title = "Général" if m is None else m.title
        desc = "Réglages de l'écran OLED, deck affiché et transition." if m is None else m.description
        text(surf, title, (self.right.x + b, self.right.y + b // 2), "title", maxw=self.right.w - 2 * b)
        text(surf, desc, (self.right.x + b, self.right.y + int(b * 2.2)), "normal", "muted", maxw=self.right.w - 2 * b)
        if self.drafts:
            text(surf, "● modifications non enregistrées", (self.right.right - b, self.right.y + b // 2 + 4),
                 "small", "gold", "topright")
        pr = self.preview_rect
        if m is not None:
            text(surf, "Aperçu OLED", (pr.x, pr.y - int(b * 1.3)), "small", "muted")
            panel(surf, pr.inflate(12, 12), (0, 0, 0), 8, "border")
            if self.preview and self.preview[0] is not None:
                surf.blit(self.preview[0], pr)
                text(surf, "écran %d/%d" % (self.preview[1] + 1, self.preview[2]), (pr.right, pr.bottom + 10),
                     "small", "muted", "topright")
            elif self.preview:
                text(surf, "Erreur : " + self.preview[1], (pr.x, pr.bottom + 10), "small", "red", maxw=pr.w)
        if self.msg[0]:
            y = pr.bottom + int(b * 2.4)
            for i, line in enumerate(ui.wrap(self.msg[0], "normal", self.right.right - pr.x - b)[:6]):
                text(surf, line, (pr.x, y + i * int(b * 1.35)), "normal", self.msg[1])
        tip = "Nouvelle source : copier widgets/_exemple.py, puis Recharger."
        for i, line in enumerate(reversed(ui.wrap(tip, "small", self.left.w - b))):
            text(surf, line, (self.left.x + b // 2, self.reload_btn.rect.y - 6 - i * int(b * 1.1)), "small", "muted",
                 "bottomleft")


# ====================================================================== système
class SystemPage(Page):
    title = "Système"

    def __init__(self, app):
        super().__init__(app)
        self.logs = []
        mk = lambda label, act, kind="normal": Button(label, lambda: self.act(act), kind)
        self.controls = [
            Button("Actualiser les données", lambda: (core.touch(core.REFRESH_FLAG), self.say("Demandé.", "accent")), "primary"),
            mk("Redémarrer la station OLED", "restart_station"),
            Button("Rafraîchir le journal", self.load_logs),
            mk("Redémarrer le Raspberry Pi", "reboot", "danger"),
            mk("Éteindre le Raspberry Pi", "poweroff", "danger"),
            Button("Quitter l'interface", self.app.quit),
        ]

    def on_show(self):
        self.load_logs()

    def load_logs(self):
        self.app.bg(lambda: sysinfo.station_logs(60), lambda r: setattr(self, "logs", [] if isinstance(r, Exception) else r))

    def act(self, name):
        self.say("En cours...", "accent")
        self.app.bg(lambda: sysinfo.action(name),
                    lambda r: self.say(str(r) if isinstance(r, Exception) else r[1], "accent"))

    def layout(self, rect):
        super().layout(rect)
        b = F["base"]
        self.left = pygame.Rect(rect.x, rect.y, int(rect.w * .36), rect.h)
        self.right = pygame.Rect(self.left.right + b, rect.y, rect.w - self.left.w - b, rect.h)
        y = self.left.y + int(b * 13)
        for w in self.controls:
            w.rect = pygame.Rect(self.left.x + b, y, self.left.w - 2 * b, int(b * 2.2))
            y += int(b * 2.6)

    def draw_content(self, surf):
        b = F["base"]
        panel(surf, self.left)
        panel(surf, self.right)
        s = self.app.sys
        rows = [("Modèle", s.get("model", "?")), ("Système", s.get("os", "?")), ("Noyau", s.get("kernel", "?")),
                ("Nom", "%s.local" % s.get("hostname", "?")), ("Allumé depuis", fmt_dur(s.get("uptime", 0))),
                ("Température", ("%.1f °C" % s["temp"]) if s.get("temp") else "-"),
                ("Mémoire", "%s / %s Mo" % (s.get("ram_used", "?"), s.get("ram_total", "?"))),
                ("Carte SD", "%.1f Go libres sur %.1f" % (s.get("disk_free", 0), s.get("disk_total", 0))),
                ("Charge", s.get("load", "?")),
                ("Page web", "http://%s  code %s" % ((s.get("wifi") or {}).get("ip") or "?",
                                                   core.access_code(self.app.cfg["general"]) or "?"))]
        for i, (k, v) in enumerate(rows):
            y = self.left.y + b + i * int(b * 1.3)
            text(surf, k, (self.left.x + b, y), "small", "muted")
            text(surf, v, (self.left.x + int(b * 8), y), "small", "text", maxw=self.left.w - int(b * 9))
        if self.msg[0]:
            text(surf, self.msg[0], (self.left.x + b, self.left.bottom - b), "small", self.msg[1], "bottomleft",
                 self.left.w - 2 * b)
        x, y = self.right.x + b, self.right.y + b
        text(surf, "Journal de la station OLED", (x, y), "title")
        y += int(b * 2)
        lines = []
        for n, err in self.app.mod_errors:
            lines.append(("Widget %s en erreur : %s" % (n, err.strip().splitlines()[-1]), "red"))
        lines += [(l, "muted") for l in self.logs]
        lh = F["mono"].get_linesize()
        n = (self.right.bottom - y - b) // lh
        for i, (l, c) in enumerate(lines[-n:]):
            text(surf, l, (x, y + i * lh), "mono", c, maxw=self.right.w - 2 * b)


# ====================================================================== terminal
class TerminalPage(Page):
    title = "Terminal"
    hint = "Terminal root : prudence !    Maj+PgPréc/PgSuiv : défiler    F1 à F6 : changer de page"

    def __init__(self, app):
        super().__init__(app)
        self.term = None

    def layout(self, rect):
        super().layout(rect)

    def on_show(self):
        if self.term is None:
            from terminal import TerminalView
            self.term = TerminalView(self.rect, F["mono"])
            self.term.start()

    def handle_event(self, ev):
        if self.term:
            self.term.handle_event(ev)

    def update(self):
        return bool(self.term and self.term.update())

    def draw(self, surf):
        if self.term:
            self.term.draw(surf)


# ====================================================================== making-of
MONTAGE_DIR, MONTAGE = montage.DIR, montage.STEPS
SLIDE_SECONDS = 7


def draw_santa(surf, x, cy, h):
    """Petit Père Noël (bonnet rouge, barbe blanche) de hauteur h, dessiné à partir de x ; renvoie sa largeur."""
    w = int(h * .9)
    top, red, white = cy - h // 2, (225, 60, 70), (240, 240, 240)
    pygame.draw.polygon(surf, red, [(x + w // 8, top + h * 4 // 10), (x + w * 7 // 8, top + h * 4 // 10), (x + w * 5 // 8, top)])
    pygame.draw.circle(surf, white, (x + w * 5 // 8 + 1, top + 2), max(2, h // 8))
    pygame.draw.rect(surf, white, (x, top + h * 4 // 10 - 1, w, max(2, h // 7)), border_radius=2)
    pygame.draw.circle(surf, (245, 200, 170), (x + w // 2, top + h * 6 // 10), h // 5)
    pygame.draw.ellipse(surf, white, (x + w // 8, top + h * 6 // 10, w * 3 // 4, h * 4 // 10))
    return w


class MakingOfPage(Page):
    title = "Making-of"
    hint = "← → : étape précédente / suivante    Espace : diaporama    F1 à F6 : changer de page"

    def __init__(self, app):
        super().__init__(app)
        self.i = 0
        self.auto = 0          # heure du prochain changement en mode diaporama, 0 = arrêté
        self.photos = {}       # index -> image prête (cadre de photo instantanée, légèrement penchée)

    def go(self, i):
        self.i = i % len(MONTAGE)
        if self.auto:
            self.auto = time.time() + SLIDE_SECONDS

    def handle_event(self, ev):
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            return self.go(self.i + 1)
        if ev.type != pygame.KEYDOWN:
            return
        if ev.key in (pygame.K_RIGHT, pygame.K_DOWN, pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_TAB, pygame.K_PAGEDOWN):
            self.go(self.i + 1)
        elif ev.key in (pygame.K_LEFT, pygame.K_UP, pygame.K_PAGEUP):
            self.go(self.i - 1)
        elif ev.key == pygame.K_HOME:
            self.go(0)
        elif ev.key == pygame.K_END:
            self.go(len(MONTAGE) - 1)
        elif ev.key == pygame.K_SPACE:
            self.auto = 0 if self.auto else time.time() + SLIDE_SECONDS

    def update(self):
        if self.auto and time.time() >= self.auto:
            self.go(self.i + 1)
            return True
        return False

    def photo(self, i, w):
        """La photo i dans son cadre blanc, penchée d'un côté puis de l'autre. Préparée une fois, puis gardée."""
        if i not in self.photos:
            h, m = w * 3 // 4, max(8, w // 40)
            card = pygame.Surface((w + 2 * m, h + m + m * 4), pygame.SRCALPHA)
            card.fill((246, 243, 236))
            try:
                img = pygame.image.load(os.path.join(MONTAGE_DIR, MONTAGE[i][0])).convert()
                card.blit(pygame.transform.smoothscale(img, (w, h)), (m, m))
            except Exception:   # photo absente ou illisible : le cadre reste, avec un mot d'excuse
                pygame.draw.rect(card, C["panel2"], (m, m, w, h))
                text(card, "Photo égarée dans l'atelier", (m + w // 2, m + h // 2), "normal", "muted", "center")
            lab = F["bold"].render("%d / %d   %s" % (i + 1, len(MONTAGE), MONTAGE[i][1]), True, (60, 66, 76))
            card.blit(lab, lab.get_rect(center=(card.get_width() // 2, h + m + m * 2)))
            tilted = pygame.transform.rotozoom(card, (2.2, -1.8, 1.4, -2.4, 1.9, -1.2)[i % 6], 1)
            b = F["base"]
            flat = pygame.Surface((tilted.get_width(), tilted.get_height() + b))   # aplatie sur le fond : affichage rapide
            flat.fill(C["bg"])
            flat.blit(tilted, (0, b))
            tape = pygame.Surface((b * 5, int(b * 1.2)), pygame.SRCALPHA)        # un bout de ruban adhésif doré
            tape.fill((251, 188, 4, 150))
            tape = pygame.transform.rotate(tape, -4 if i % 2 else 5)
            flat.blit(tape, tape.get_rect(midtop=(flat.get_width() // 2, b // 2)))
            self.photos[i] = flat.convert()
        return self.photos[i]

    def draw_content(self, surf):
        b, r = F["base"], self.rect
        tl_h = b * 4                                   # frise du bas
        area = pygame.Rect(r.x, r.y, r.w, r.h - tl_h)
        pw = min(int(area.w * .46), int((area.h - b * 5) * 4 / 3))
        img = self.photo(self.i, pw)
        pr = img.get_rect(center=(area.x + int(area.w * .27), area.centery))
        surf.blit(img, pr)
        # le récit, à droite
        x, w = area.x + int(area.w * .56), int(area.w * .44) - b
        date, title, story = MONTAGE[self.i][1:]
        lines = ui.wrap(story, "normal", w)
        lh = int(b * 1.55)
        y = area.centery - (b * 7 + len(lines) * lh) // 2
        text(surf, "ÉTAPE %d SUR %d" % (self.i + 1, len(MONTAGE)), (x, y), "bold", "gold")
        text(surf, date, (x + w, y), "normal", "muted", "topright")
        y += int(b * 2)
        for part in ui.wrap(title, "title", w):
            text(surf, part, (x, y), "title", "text")
            y += int(b * 1.7)
        pygame.draw.rect(surf, C["accent"], (x, y + b // 3, b * 3, 3))
        y += int(b * 1.4)
        for line in lines:
            text(surf, line, (x, y), "normal", "text")
            y += lh
        if self.auto:
            text(surf, "Diaporama en cours (Espace pour arrêter)", (x, y + b), "small", "accent")
        # la frise : un point par étape
        ty = r.bottom - int(b * 2.4)
        x0, x1 = r.x + b * 4, r.right - b * 4
        pygame.draw.line(surf, C["border"], (x0, ty), (x1, ty), 3)
        step = (x1 - x0) / (len(MONTAGE) - 1)
        pygame.draw.line(surf, C["accent"], (x0, ty), (int(x0 + step * self.i), ty), 3)
        for k, m in enumerate(MONTAGE):
            cx = int(x0 + step * k)
            if k == self.i:
                pygame.draw.circle(surf, C["gold"], (cx, ty), b // 2 + 3)
                pygame.draw.circle(surf, C["bg"], (cx, ty), b // 4)
            else:
                pygame.draw.circle(surf, C["accent"] if k < self.i else C["border"], (cx, ty), b // 3)
            text(surf, m[2], (cx, ty + b), "small", "text" if k == self.i else "muted", "midtop", maxw=int(step) - b)


# ====================================================================== application
class App:
    def __init__(self):
        pygame.display.init()  # pas pygame.init() : inutile d'ouvrir le son
        pygame.font.init()
        win = os.environ.get("SANTA_WINDOW")
        if win:
            self.screen = pygame.display.set_mode(tuple(int(x) for x in win.split("x")))
        else:
            self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        pygame.display.set_caption("Station Secret Santa")
        pygame.key.set_repeat(400, 40)
        pygame.key.start_text_input()
        self.W, self.H = self.screen.get_size()
        ui.init_fonts(self.H)
        self.q = queue.Queue()
        self.timers = []
        self.running = True
        self.keys = []
        self.party = 0
        self.sys = {}
        self._poll = threading.Event()
        self.load_widgets()
        self.reload_cache()
        self.pages = [Dashboard(self), WifiPage(self), SettingsPage(self), SystemPage(self), TerminalPage(self), MakingOfPage(self)]
        b = F["base"]
        self.header_h, self.footer_h = int(b * 2.8), int(b * 1.8)
        content = pygame.Rect(b, self.header_h + b, self.W - 2 * b, self.H - self.header_h - self.footer_h - 2 * b)
        for p in self.pages:
            p.layout(content)
        self.cur = 0
        self.tabs = []
        threading.Thread(target=self.poller, daemon=True).start()

    # -------------------------------------------------------------- données
    def load_widgets(self):
        self.widgets, self.mod_errors = core.load_widgets()
        self.cfg = core.load_config(self.widgets)

    def reload_cache(self):
        self.cache = core.load_cache()
        try:  # réglages ou decks modifiés depuis la page web : on les relit (les saisies en cours sont à part)
            mt = os.path.getmtime(core.CONFIG_PATH)
            if mt != getattr(self, "cfg_mtime", None):
                self.cfg_mtime = mt
                self.cfg = core.load_config(self.widgets)
        except Exception:
            pass

    def poller(self):
        while self.running:
            try:
                snap = sysinfo.snapshot()
                self.q.put((lambda s: setattr(self, "sys", s), snap))
                self.q.put((lambda _: self.reload_cache(), None))
            except Exception:
                traceback.print_exc()
            self._poll.wait(5)
            self._poll.clear()

    def poll_now(self):
        self._poll.set()

    def bg(self, fn, done):
        """Lance fn en arrière-plan ; done(résultat ou exception) est appelé dans la boucle principale."""
        def run():
            try:
                r = fn()
            except Exception as e:
                r = e
            self.q.put((done, r))
        threading.Thread(target=run, daemon=True).start()

    def later(self, secs, fn):
        self.timers.append((time.time() + secs, fn))

    def quit(self):
        self.running = False

    # -------------------------------------------------------------- boucle
    def switch(self, i):
        if 0 <= i < len(self.pages) and i != self.cur:
            self.cur = i
            self.pages[i].on_show()

    def secret(self, ev):
        if ev.type != pygame.KEYDOWN:
            return
        self.keys = (self.keys + [ev.key])[-len(KONAMI):]
        if self.keys == KONAMI:
            self.keys = []
            core.touch(core.EASTER_FLAG)
            core.touch(core.REFRESH_FLAG)
            self.party = time.time() + 4

    def draw_chrome(self):
        b = F["base"]
        s = self.screen
        pygame.draw.rect(s, C["panel"], (0, 0, self.W, self.header_h))
        r = text(s, "Station Secret Santa", (b, self.header_h // 2), "title", "accent", "midleft")
        labels = ["F%d %s" % (i + 1, p.title) for i, p in enumerate(self.pages)]
        room = self.W - b * 2 - F["title"].size("00:00")[0] - r.right       # place entre le titre et l'heure
        pad = b * 2                                                         # marge des onglets, réduite s'ils débordent
        while pad > b // 2 and sum(F["bold"].size(t)[0] + pad + b // 2 for t in labels) + pad > room:
            pad -= 2
        x = r.right + pad
        self.tabs = []
        for i, p in enumerate(self.pages):
            label = labels[i]
            w = F["bold"].size(label)[0] + pad
            tr = pygame.Rect(x, b // 2, w, self.header_h - b)
            if i == self.cur:
                panel(s, tr, "panel2", 8, "accent")
            text(s, label, tr.center, "bold", "text" if i == self.cur else "muted", "center")
            self.tabs.append(tr)
            x += w + b // 2
        text(s, time.strftime("%H:%M"), (self.W - b, self.header_h // 2), "title", "text", "midright")
        pygame.draw.rect(s, C["panel"], (0, self.H - self.footer_h, self.W, self.footer_h))
        # signature, à droite du pied de page : « Made with ♥ by David for Gauthier's Secret Santa », suivi du Père Noël
        fy = self.H - self.footer_h // 2
        sig = self.cfg.get("widgets", {}).get("signature", {})
        x = self.W - b - draw_santa(s, self.W - b - int(b * .95), fy, int(b * 1.05))
        who = str(sig.get("pour") or "").strip()[:12]
        x = text(s, "'s Secret Santa" if who else "Secret Santa", (x - b // 3, fy), "small", "muted", "midright").left
        if who:
            x = text(s, who, (x, fy), "normal", "text", "midright").left   # le prénom du destinataire, en avant
        x = text(s, "by %s for " % (str(sig.get("auteur") or "David").strip()[:14]), (x - b // 4, fy), "small", "muted", "midright").left
        x = text(s, "♥", (x - b // 4, fy), "normal", (235, 70, 95), "midright").left
        x = text(s, "Made with", (x - b // 4, fy), "small", "muted", "midright").left
        text(s, self.pages[self.cur].hint, (b, fy), "small", "muted", "midleft", maxw=x - b * 3)
        if time.time() < self.party:
            import random
            rnd = random.Random(int(time.time() * 8))
            for _ in range(60):
                ui.stars(s, rnd.randrange(self.W), rnd.randrange(self.H), 18, 1, C["gold"])
            text(s, "Code secret accepté : regarde l'écran OLED !", (self.W // 2, self.H // 2), "title", "gold", "center")

    def run(self):
        clock = pygame.time.Clock()
        last, dirty = 0, True
        while self.running:
            for ev in pygame.event.get():
                dirty = True
                if ev.type == pygame.QUIT:
                    self.running = False
                elif ev.type == pygame.KEYDOWN and pygame.K_F1 <= ev.key <= pygame.K_F6:
                    self.switch(ev.key - pygame.K_F1)
                elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and ev.pos[1] < self.header_h:
                    for i, tr in enumerate(self.tabs):
                        if tr.collidepoint(ev.pos):
                            self.switch(i)
                else:
                    if self.cur == 0:
                        self.secret(ev)
                    self.pages[self.cur].handle_event(ev)
            while not self.q.empty():
                fn, arg = self.q.get()
                try:
                    fn(arg)
                except Exception:
                    traceback.print_exc()
                dirty = True
            for t in [t for t in self.timers if t[0] <= time.time()]:
                self.timers.remove(t)
                t[1]()
            if self.pages[self.cur].update():
                dirty = True
            now = time.time()
            if dirty or now - last > 1 or now < self.party:
                self.screen.fill(C["bg"])
                self.pages[self.cur].draw(self.screen)
                self.draw_chrome()
                pygame.display.flip()
                last, dirty = now, False
            clock.tick(30)
        for p in self.pages:
            if isinstance(p, TerminalPage) and p.term:
                p.term.stop()
        pygame.quit()


if __name__ == "__main__":
    App().run()
