"""Cours de bourse : CAC 40, S&P 500, Nasdaq, Dow Jones (ou tout autre symbole Yahoo Finance).

Source : l'adresse publique des graphiques de Yahoo Finance (sans clé, non officielle : si elle
change ou refuse de répondre, le widget affiche une erreur et les autres continuent).
Une requête par indice et par heure, pas plus : ne pas baisser refresh_hours.
"""
import re
import time
from urllib.parse import quote

import requests

from core import Widget, Setting, parse_list
import oledlib

URL = "https://query1.finance.yahoo.com/v8/finance/chart/"
UA = "Mozilla/5.0"
SYMBOL = re.compile(r"^[\^A-Za-z0-9.=\-]{1,15}$")
DEFAULT = "^FCHI CAC 40; ^GSPC S&P 500; ^IXIC Nasdaq; ^DJI Dow Jones"
MAX_INDICES = 8


def parse(js):
    """Réponse JSON de Yahoo (séance du jour, un point par quart d'heure) -> dict :
    price = dernier cours, pct = variation de la séance en %, prev = clôture précédente,
    closes = la courbe de la séance, start / end = horodatages de l'ouverture et du dernier cours."""
    try:
        r = js["chart"]["result"][0]
        meta = r["meta"]
        raw = r["indicators"]["quote"][0]["close"]
        stamps = r.get("timestamp") or []
        pts = [(stamps[i] if i < len(stamps) else None, c) for i, c in enumerate(raw) if c is not None][-60:]
        closes = [c for _, c in pts]
    except (KeyError, IndexError, TypeError):
        raise ValueError("réponse Yahoo illisible")
    price = meta.get("regularMarketPrice") or (closes[-1] if closes else None)
    if price is None:
        raise ValueError("pas de cours dans la réponse Yahoo")
    prev = meta.get("chartPreviousClose") or meta.get("previousClose")
    pct = meta.get("regularMarketChangePercent")
    if pct is None and prev:
        pct = (price / prev - 1) * 100
    return {"price": round(float(price), 2), "pct": None if pct is None else round(float(pct), 2),
            "prev": None if prev is None else round(float(prev), 2),
            "closes": [round(c, 1) for c in closes],
            "start": pts[0][0] if pts else None,
            "end": meta.get("regularMarketTime") or (pts[-1][0] if pts else None)}


def wanted(cfg):
    """Réglage « indices » -> liste de (symbole, nom)."""
    out = []
    for item in parse_list(cfg.get("indices") or DEFAULT)[:MAX_INDICES]:
        sym, _, label = item.partition(" ")
        if SYMBOL.match(sym):
            out.append((sym, label.strip() or sym.lstrip("^")))
    return out


def fmt(v):
    """8380.53 -> "8 381" ; 5.127 -> "5,13"."""
    if v is None:
        return "..."
    if abs(v) >= 1000:
        return "{:,.0f}".format(v).replace(",", " ")
    return ("%.2f" % v).replace(".", ",")


JOURS = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."]


def fmt_hour(ts, now=None):
    """Horodatage -> "17:35" ; précédé du jour si ce n'est pas aujourd'hui : "ven. 22:00"."""
    if not ts:
        return ""
    t, today = time.localtime(ts), time.localtime(now or time.time())
    hm = time.strftime("%H:%M", t)
    return hm if (t.tm_year, t.tm_yday) == (today.tm_year, today.tm_yday) else "%s %s" % (JOURS[t.tm_wday], hm)


def fmt_pct(p):
    return "" if p is None else ("%+.2f %%" % p).replace(".", ",")


class Bourse(Widget):
    id = "bourse"
    title = "Cours de bourse"
    description = "CAC 40, S&P 500, Nasdaq et Dow Jones, avec la variation du jour et la courbe de la séance."
    order = 25
    refresh_hours = 1
    color = (255, 190, 60)
    history_key = "value"   # premier indice de la liste : courbe sur le tableau de bord HDMI
    settings = [
        Setting("indices", "Indices affichés", "list", DEFAULT, "symbole Yahoo puis nom, séparés par ;"),
        Setting("secondes", "Secondes par indice", "int", 4),
    ]

    def fetch(self, cfg, prev):
        todo = wanted(cfg)
        if not todo:
            raise ValueError("aucun indice valide dans les réglages")
        out, errors = [], []
        for sym, label in todo:
            try:
                r = requests.get(URL + quote(sym, safe=""), params={"range": "1d", "interval": "15m"},
                                 headers={"User-Agent": UA}, timeout=20)
                r.raise_for_status()
                d = parse(r.json())
                d.update(symbol=sym, label=label)
                out.append(d)
            except (requests.ConnectionError, requests.Timeout):
                raise  # pas de réseau : inutile d'essayer les autres, core affiche « connexion impossible »
            except requests.HTTPError as e:
                code = e.response.status_code if e.response is not None else 0
                if code == 429:  # Yahoo limite les appels : on s'arrête là, nouvel essai automatique plus tard
                    errors.append("Yahoo limite les requêtes (429), nouvel essai plus tard")
                    break
                errors.append("%s : erreur HTTP %d" % (label, code))
            except Exception as e:
                errors.append("%s : %s" % (label, e))
        if not out:
            raise ValueError(" ; ".join(errors)[:200])
        # indices non obtenus cette fois-ci : on garde leur dernier cours connu
        got = {d["symbol"]: d for d in out}
        old = {d.get("symbol"): d for d in (prev.get("indices") or []) if isinstance(d, dict)}
        out = [got.get(sym) or old.get(sym) for sym, _ in todo]
        out = [d for d in out if d]
        return {"indices": out, "value": out[0]["price"]}

    # -------------------------------------------------------------- écran OLED
    def panel(self, ix, t):
        """Un indice : nom et variation dans le bandeau, cours en grand, courbe de la séance qui se trace,
        et sous la courbe l'heure d'ouverture et l'heure du dernier cours."""
        img, d = oledlib.new()
        d.text((2, 1), ix["label"][:11], font=oledlib.F_TITLE, fill=1)
        pct = ix.get("pct")
        if pct is not None:
            s = fmt_pct(pct)
            x = oledlib.W - 2 - d.textlength(s, font=oledlib.F_SMALL)
            d.text((x, 2), s, font=oledlib.F_SMALL, fill=1)
            if pct >= 0:
                d.polygon([(x - 10, 11), (x - 3, 11), (x - 6.5, 4)], fill=1)
            else:
                d.polygon([(x - 10, 4), (x - 3, 4), (x - 6.5, 11)], fill=1)
        # le cours « roule » depuis la clôture précédente pendant la première seconde
        price, closes = ix["price"], ix.get("closes") or []
        start = ix.get("prev") or price
        k = min(1.0, t / 0.9)
        big = fmt(start + (price - start) * (1 - (1 - k) ** 3))
        f = oledlib.F_BIG if d.textlength(big, font=oledlib.F_BIG) <= oledlib.W - 4 else oledlib.F_MSG
        d.text(((oledlib.W - d.textlength(big, font=f)) / 2, 14), big, font=f, fill=1)
        if len(closes) >= 3:
            lo, hi = min(closes), max(closes)
            pts = [(2 + i * (oledlib.W - 6) / (len(closes) - 1),
                    53 - (c - lo) * 10 / ((hi - lo) or 1)) for i, c in enumerate(closes)]
            a, b = fmt_hour(ix.get("start")), fmt_hour(ix.get("end"))
            if a and b:
                d.text((1, 55), a, font=oledlib.F_TINY, fill=1)
                d.text((oledlib.W - 1 - d.textlength(b, font=oledlib.F_TINY), 55), b, font=oledlib.F_TINY, fill=1)
            n = max(2, int(len(pts) * min(1.0, t / 1.4)))
            d.line(pts[:n], fill=1)
            if n == len(pts) and int(t * 3) % 2 == 0:  # le dernier point clignote
                x, y = pts[-1]
                d.ellipse([x - 2, y - 2, x + 2, y + 2], fill=1)
        return img

    def screens(self, cfg, data):
        indices = (data.get("data") or {}).get("indices") or []
        if not indices:
            img, d = oledlib.new()
            oledlib.header(d, "Bourse", "coin")
            d.text((4, 30), "en attente...", font=oledlib.F_MSG, fill=1)
            return [img]
        per = max(2, int(cfg.get("secondes") or 4))

        def draw(t):
            i = min(len(indices) - 1, int(t // per))
            tl = t - i * per
            img = self.panel(indices[i], tl)
            if i and tl < 0.4:  # l'indice suivant pousse le précédent vers le haut
                img = oledlib.tr_up(self.panel(indices[i - 1], per), img, tl / 0.4)
            return img

        return [oledlib.Anim(draw, seconds=per * len(indices), fps=10, poster=per - 0.5)]

    # -------------------------------------------------------------- tableau de bord HDMI
    def card(self, cfg, data):
        indices = (data.get("data") or {}).get("indices") or []
        if not indices:
            return {"title": "Bourse", "big": None, "sub": "en attente..."}
        first = indices[0]
        lines = ["%s  %s  %s" % (ix["label"], fmt(ix["price"]), fmt_pct(ix.get("pct"))) for ix in indices[1:]]
        at = data.get("at")
        if at:
            lines.append("relevé à " + time.strftime("%H:%M", time.localtime(at)))
        if first.get("start") and first.get("end"):
            lines.append("séance : de %s à %s" % (fmt_hour(first["start"]), fmt_hour(first["end"])))
        return {"title": first["label"], "big": fmt(first["price"]), "sub": fmt_pct(first.get("pct")), "lines": lines}
