#!/usr/bin/env python3
"""Station Secret Santa - programme de l'écran OLED (tourne en permanence, service santa-station).

Les sources de données sont des widgets : voir widgets/ et widgets/_exemple.py.

Usage :
  python3 station.py              -> lance la station (écran OLED)
  python3 station.py --test       -> récupère toutes les sources une fois et affiche le résultat
  python3 station.py --preview    -> enregistre les écrans OLED en PNG dans preview/ (pas besoin d'écran) ;
                                     les écrans animés sont aussi enregistrés en GIF
"""
import os
import random
import socket
import sys
import threading
import time

import core
import oledlib


def local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))  # aucun paquet n'est envoyé
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return None


def online():
    return local_ip() is not None


def screen_web(ip, code):
    img, d = oledlib.new()
    oledlib.header(d, "Réglages", "gift")
    d.text((2, 17), "Sur ton téléphone :", font=oledlib.F_SMALL, fill=1)
    url = "http://" + ip
    if d.textlength(url, font=oledlib.F_MSG) > oledlib.W - 4:
        url = ip  # adresse longue : on retire http://
    d.text((2, 30), url, font=oledlib.F_MSG, fill=1)
    d.text((2, 47), "code : " + code, font=oledlib.F_MSG, fill=1)
    return img


BOOT_GRACE = 240   # secondes après la mise sous tension pendant lesquelles l'absence de réseau est normale


def uptime():
    try:
        with open("/proc/uptime") as f:
            return float(f.read().split()[0])
    except (OSError, ValueError):
        return 1e9


def screen_boot():
    img, d = oledlib.new()
    oledlib.header(d, "Démarrage", "gift")
    for i, line in enumerate(("Je cherche le wifi.", "Les widgets sans", "Internet commencent.")):
        d.text((2, 19 + i * 13), line, font=oledlib.F_SMALL, fill=1)
    return img


def screen_nowifi():
    img, d = oledlib.new()
    oledlib.header(d, "Pas de réseau")
    for i, line in enumerate(("Point d'accès wifi", "dans 2 minutes pour", "configurer avec un", "téléphone.")):
        d.text((2, 17 + i * 11), line, font=oledlib.F_SMALL, fill=1)
    return img


def screens_hotspot(st):
    """Point d'accès actif : nom du réseau, mot de passe et adresse de la page."""
    a, d = oledlib.new()
    oledlib.header(d, "Config wifi")
    d.text((2, 17), "1. Wifi du téléphone :", font=oledlib.F_SMALL, fill=1)
    d.text((2, 30), st.get("ssid", "Station-Santa"), font=oledlib.F_MSG, fill=1)
    d.text((2, 47), "Mdp : " + st.get("password", "?"), font=oledlib.F_MSG, fill=1)
    b, d = oledlib.new()
    oledlib.header(d, "Config wifi")
    d.text((2, 17), "2. La page s'ouvre", font=oledlib.F_SMALL, fill=1)
    d.text((2, 28), "seule. Sinon :", font=oledlib.F_SMALL, fill=1)
    d.text((2, 42), "http://" + st.get("ip", "10.42.0.1"), font=oledlib.F_MSG, fill=1)
    return [(a, 12), (b, 6)]


def screen_error(widget, err):
    return oledlib.text_screens(widget.title[:18], "Erreur : " + err, None)[0]


def build_screens(widgets, cfg, cache):
    # deck sans widget réseau (Dancefloor, collier de soirée) : il se joue tel quel, même sans wifi,
    # sans écran « Pas de réseau » ni instructions du point d'accès (qui reste joignable depuis un téléphone)
    deck = core.deck_widgets(cfg, widgets, unique=True)
    offline_ok = bool(deck) and not any(m.refresh_hours for m in deck)
    hs = core.hotspot_status()
    if hs.get("active") and not offline_ok:
        return screens_hotspot(hs)   # en mode configuration, on n'affiche que les instructions
    ip = local_ip()
    out = [] if ip or offline_ok else [(screen_boot() if uptime() < BOOT_GRACE else screen_nowifi(), None)]
    for m in core.deck_widgets(cfg, widgets):   # les widgets du deck affiché, dans son ordre
        mc = cfg["widgets"].get(m.id, {})
        try:
            for s in m.screens(mc, cache.get(m.id, {})) or []:
                out.append(s if isinstance(s, tuple) else (s, None))  # s : image ou oledlib.Anim
        except Exception as e:
            core.log("%s : erreur d'affichage %s" % (m.id, e))
            out.append((screen_error(m, str(e)), None))
    code = core.access_code(cfg["general"])
    if ip and code and cfg["general"].get("web_screen", True):
        out.append((screen_web(ip, code), None))
    return out


def interrupted():
    return os.path.exists(core.REFRESH_FLAG)


def play(oled, draw, seconds, fps=10, stop=interrupted):
    """Affiche draw(t) pendant `seconds` secondes, à `fps` images par seconde au plus.

    Renvoie la dernière image affichée. Le temps est réel : si le Pi ne suit pas, des images sautent."""
    start, img = time.time(), None
    while True:
        t0 = time.time()
        t = min(t0 - start, seconds)
        img = draw(t)
        oled.show(img)
        if t >= seconds or stop():
            return img
        time.sleep(max(0.01, 1.0 / fps - (time.time() - t0)))


def transition(oled, a, b, effect="neige", seconds=None):
    """Passe de l'image a à l'image b avec une transition d'oledlib.TRANSITIONS ("hasard" : une au sort)."""
    if effect == "hasard":
        effect = random.choice(list(oledlib.TRANSITIONS))
    if effect not in oledlib.TRANSITIONS:   # "aucune" ou inconnue
        return
    draw, default = oledlib.TRANSITIONS[effect]
    seconds = seconds or default
    play(oled, lambda t: draw(a, b, t / seconds), seconds, fps=15, stop=lambda: False)


def show_screen(oled, item, secs, general, prev=None, effect="aucune"):
    """Affiche un écran de la rotation (image fixe ou oledlib.Anim), précédé d'une transition.

    Renvoie la dernière image affichée (point de départ de la transition suivante)."""
    anim = item if isinstance(item, oledlib.Anim) else None
    first = anim.frame(0) if anim else item
    if prev is not None:
        try:
            transition(oled, prev, first, effect)
        except Exception as e:  # une transition ne doit jamais arrêter la station
            core.log("transition en erreur :", e)
    if anim:
        return play(oled, anim.frame, secs or anim.seconds, anim.fps)
    oled.show(first)
    end = time.time() + (secs or int(general.get("seconds_per_screen") or 8))
    while time.time() < end and not interrupted():
        time.sleep(0.5)
    return first


class Fetcher(threading.Thread):
    """Met à jour les widgets internet en arrière-plan, sans figer l'écran."""

    def __init__(self, widgets, get_cfg, cache):
        super().__init__(daemon=True)
        self.widgets, self.get_cfg, self.cache = widgets, get_cfg, cache
        self.force = threading.Event()

    def due(self, m, entry):
        if not m.refresh_hours:
            return False
        if entry.get("error") and time.time() - entry.get("tried", 0) > 300:
            return True  # échec : on réessaie dans 5 minutes
        return time.time() - entry.get("at", 0) > m.refresh_hours * 3600 and \
            time.time() - entry.get("tried", 0) > 300

    def run(self):
        while True:
            if not online():        # au démarrage, la station tourne avant le réseau : ne pas noter d'échec
                time.sleep(5)
                continue
            forced = self.force.is_set()
            self.force.clear()
            cfg = self.get_cfg()
            changed = False
            for m in core.deck_widgets(cfg, self.widgets, unique=True):   # seuls les widgets du deck affiché
                entry = self.cache.get(m.id, {})
                if (forced and m.refresh_hours) or self.due(m, entry):
                    core.run_fetch(m, cfg, self.cache)
                    changed = True
            if changed:
                core.save_cache(self.cache)
            self.force.wait(30)


def main():
    args = sys.argv[1:]
    widgets, errors = core.load_widgets()
    cfg = core.load_config(widgets)
    cache = core.load_cache()

    if args[:1] == ["--test"]:
        for m in core.deck_widgets(cfg, widgets, unique=True):
            if m.refresh_hours:
                e = core.run_fetch(m, cfg, cache)
                print("%-12s %s" % (m.id, e.get("error") or e.get("data")))
        core.save_cache(cache)
        return
    if args[:1] == ["--preview"]:
        out = os.path.join(core.DATA, "preview")
        os.makedirs(out, exist_ok=True)
        for i, (item, _) in enumerate(build_screens(widgets, cfg, cache)):
            p = os.path.join(out, "ecran_%02d.png" % i)
            oledlib.still(item).convert("L").resize((512, 256)).save(p)
            print("écrit", p)
            if isinstance(item, oledlib.Anim):
                n = int(item.seconds * item.fps)
                frames = [item.frame(k / item.fps).convert("L").resize((512, 256)) for k in range(n + 1)]
                p = p[:-4] + ".gif"
                frames[0].save(p, save_all=True, append_images=frames[1:], duration=int(1000 / item.fps), loop=0)
                print("écrit", p)
        return

    state = {"cfg": cfg, "mtime": os.path.getmtime(core.CONFIG_PATH) if os.path.exists(core.CONFIG_PATH) else 0}
    oled = oledlib.SSD1306(address=int(cfg["general"]["i2c_address"]))
    oled.contrast(cfg["general"]["contrast"])
    fetcher = Fetcher(widgets, lambda: state["cfg"], cache)
    fetcher.start()
    core.log("station démarrée, %d widgets : %s ; deck « %s »"
             % (len(widgets), ", ".join(m.id for m in widgets), core.active_deck(cfg)["name"]))
    i, prev = 0, None
    while True:
        # configuration modifiée (interface HDMI ou à la main) : rechargement à chaud
        mt = os.path.getmtime(core.CONFIG_PATH) if os.path.exists(core.CONFIG_PATH) else 0
        if mt != state["mtime"]:
            state["mtime"] = mt
            try:
                state["cfg"] = core.load_config(widgets)
                oled.contrast(state["cfg"]["general"]["contrast"])
                fetcher.force.set()
                core.log("configuration rechargée")
            except Exception as e:
                core.log("configuration invalide, ignorée :", e)
        if os.path.exists(core.REFRESH_FLAG):
            try:
                os.remove(core.REFRESH_FLAG)
            except OSError:
                pass
            fetcher.force.set()
        g = state["cfg"]["general"]
        if core.is_night(g):
            oled.power(False)
            prev = None
            time.sleep(30)
            continue
        oled.power(True)
        screens = build_screens(widgets, state["cfg"], cache)
        if not screens:
            screens = [(oledlib.big_text_screen("Station", ":)", "deck vide"), None)]
        item, secs = screens[i % len(screens)]
        i += 1
        try:
            prev = show_screen(oled, item, secs, g, prev, core.active_deck(state["cfg"]).get("transition"))
        except OSError:
            raise  # écran débranché : systemd relance le service
        except Exception as e:  # animation en erreur : on passe à l'écran suivant
            core.log("écran en erreur :", e)
            prev = None
            time.sleep(1)


if __name__ == "__main__":
    main()
