"""Date, heure et jours spéciaux : compte à rebours avant Noël, anniversaire, fêtes...

Contient aussi quelques surprises cachées (voir le code si tu veux te gâcher la surprise).
"""
import os
import random
import time
from datetime import date, datetime

from core import EASTER_FLAG, Widget, Setting, parse_list
import oledlib

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
        "octobre", "novembre", "décembre"]
FETES = {
    (1, 1): "Bonne année ! Que vos rendements soient composés.",
    (6, 1): "Galette des rois : la fève est un actif rare.",
    (2, 2): "Chandeleur : une crêpe, un compte bien rempli.",
    (14, 2): "Saint-Valentin : aimez vos clients, ils vous le rendent en avis 5 étoiles.",
    (1, 5): "Fête du travail : même le Raspberry se repose (non).",
    (21, 6): "Fête de la musique : la Bourse aussi a ses hauts et ses bas.",
    (14, 7): "Fête nationale : feu d'artifice sur les marchés ?",
    (31, 10): "Halloween : la seule chose qui fait peur ici, ce sont les frais cachés.",
    (25, 12): "Joyeux Noël ! Ho ho ho !",
    (31, 12): "Dernier jour de l'année : pensez à vos versements !",
}
COMPLIMENTS = [
    "Psst {nom} : les clients t'aiment. Les étoiles ne mentent pas.",
    "{nom}, ton taux de génie est supérieur au taux du livret A.",
    "Ce message ne s'affiche qu'une fois sur 60. Bravo {nom}, tu l'as vu.",
]


def parse_ddmm(s):
    try:
        d, m = [int(x) for x in str(s).strip().split("/")[:2]]
        return d, m
    except Exception:
        return None


def days_until(d, m, today):
    try:
        t = date(today.year, m, d)
        if t < today:
            t = date(today.year + 1, m, d)
        return (t - today).days
    except ValueError:  # 29/02...
        return None


def jours(n):
    return "demain" if n == 1 else "dans %d jours" % n


class Calendrier(Widget):
    id = "calendrier"
    title = "Date, heure et jours spéciaux"
    description = "Horloge, compte à rebours avant Noël, anniversaire, dates perso et surprises."
    order = 30
    color = (80, 160, 255)
    settings = [
        Setting("nom", "Prénom de l'heureux élu", "text", "Gauthier"),
        Setting("anniversaire", "Son anniversaire", "date", "", "JJ/MM"),
        Setting("message", "Message libre", "text", "Joyeux Noël Gauthier !", "vide = pas d'écran message"),
        Setting("dates", "Dates spéciales", "list", "", "ex : 15/06 Séminaire ; 03/09 Rentrée"),
        Setting("horloge", "Afficher l'horloge", "bool", True),
        Setting("surprises", "Surprises cachées", "bool", True, "chut..."),
    ]

    def __init__(self):
        self.party_until = 0

    # -------------------------------------------------------------- événements du jour
    def events(self, cfg, now=None):
        """Liste de (jours_restants, texte, icône), les plus proches d'abord."""
        now = now or datetime.now()
        today, nom = now.date(), cfg.get("nom") or "Gauthier"
        ev = []
        if now.month == 12 and now.day < 25:
            n = 25 - now.day
            ev.append((n, "Noël " + ("ce soir !" if n == 1 else jours(n)), "tree"))
        f = FETES.get((now.day, now.month))
        if f:
            ev.append((0, f, "gift"))
        b = parse_ddmm(cfg.get("anniversaire"))
        if b:
            n = days_until(b[0], b[1], today)
            if n == 0:
                ev.append((0, "Joyeux anniversaire %s !" % nom, "cake"))
            elif n is not None and n <= 30:
                ev.append((n, "Anniversaire de %s %s" % (nom, jours(n)), "cake"))
        for item in parse_list(cfg.get("dates")):
            dm, _, label = item.partition(" ")
            p = parse_ddmm(dm)
            if p:
                n = days_until(p[0], p[1], today)
                if n == 0:
                    ev.append((0, label or "Jour J !", "gift"))
                elif n is not None and n <= 7:
                    ev.append((n, "%s %s" % (label or "Événement", jours(n)), "gift"))
        ev.sort(key=lambda e: e[0])
        return ev

    def market_line(self, now):
        if now.weekday() >= 5:
            return "Marchés fermés, profite !"
        mins = now.hour * 60 + now.minute
        return "Bourse de Paris ouverte" if 540 <= mins < 1050 else "Bourse de Paris fermée"

    def clock_line(self, cfg, now, ev):
        hm = now.strftime("%H:%M")
        if cfg.get("surprises", True):
            if hm == "13:37":
                return "leet o'clock"
            if hm in ("11:11", "22:22"):
                return "Fais un voeu (de rendement)"
        if ev and ev[0][0] == 0:
            return ev[0][1]
        return self.market_line(now)

    # -------------------------------------------------------------- écrans OLED
    def screens(self, cfg, data):
        now = datetime.now()
        nom = cfg.get("nom") or "Gauthier"
        ev = self.events(cfg, now)
        out = []
        if cfg.get("horloge", True):
            title = "%s %d %s" % (JOURS[now.weekday()], now.day, MOIS[now.month - 1])
            if oledlib.F_TITLE.getlength(title) > oledlib.W - 4:   # « mercredi 9 décembre » déborde : jour abrégé
                title = "%s. %d %s" % (JOURS[now.weekday()][:3], now.day, MOIS[now.month - 1])
            out.append(oledlib.big_text_screen(title, now.strftime("%H:%M"), self.clock_line(cfg, now, ev)[:24]))
        for n, label, ic in ev:
            if n == 0:
                out += oledlib.text_screens("Aujourd'hui", label, ic, oledlib.F_MSG, center=True)
            elif "Noël" in label and n <= 24:
                out.append(oledlib.big_text_screen("Avant Noël", "J-%d" % n, label, "tree"))
            else:
                out.append(oledlib.big_text_screen("Bientôt", "J-%d" % n, label[:24], ic))
        if cfg.get("message"):
            out += oledlib.text_screens("Secret Santa", cfg["message"], "gift", oledlib.F_MSG, center=True)
        if cfg.get("surprises", True):
            out += self.surprises(cfg, now, nom)
        return out

    def surprises(self, cfg, now, nom):
        out = []
        if os.path.exists(EASTER_FLAG):  # déclenché depuis l'interface HDMI (code secret)
            try:
                os.remove(EASTER_FLAG)
            except OSError:
                pass
            self.party_until = time.time() + 120
        if time.time() < self.party_until:
            out.append(oledlib.big_text_screen("MODE TAUREAU", "+1000%", "(en rêve) +30 vies", "coin"))
            out.append(oledlib.text_screens("Code secret", "Bravo %s, tu as trouvé le code. Frais de gestion : 0 %% pendant 2 minutes."
                                            % nom, "star")[0])
        if (now.day, now.month) == (1, 4):  # poisson d'avril
            img = oledlib.rating_screen("Trustpilot", "fish", 6.0, 999999, boxed=True, max_rating=5)
            out.append(img)
            out += oledlib.text_screens("Hmm...", "6/5 ? Poisson d'avril !", "fish", oledlib.F_MSG, center=True)
        if (now.day, now.month) == (14, 3):
            out.append(oledlib.big_text_screen("Rendement du jour", "3,14 %", "Joyeux jour de Pi !", "coin"))
        if now.weekday() == 4 and now.day == 13:
            out += oledlib.text_screens("Vendredi 13", "Ne mise pas tout sur la chance : diversifie.", "star")
        if (now.day, now.month) == (24, 12) and now.hour >= 20:
            out += oledlib.text_screens("Ho ho ho", "Le Père Noël a choisi un profil prudent. Les rennes, eux, sont en 10/10.",
                                        "tree")
        if random.random() < 1 / 60:
            out += oledlib.text_screens("Psst", random.choice(COMPLIMENTS).format(nom=nom), "smile")
        return out

    # -------------------------------------------------------------- tableau de bord HDMI
    def card(self, cfg, data):
        now = datetime.now()
        ev = self.events(cfg, now)
        lines = [label for _, label, _ in ev[:3]] + [self.market_line(now)]
        return {"title": "%s %d %s" % (JOURS[now.weekday()].capitalize(), now.day, MOIS[now.month - 1]),
                "big": now.strftime("%H:%M"), "lines": lines}
