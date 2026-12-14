"""Actualités : les derniers titres d'un flux RSS public (par défaut Bloomberg Markets, en anglais).

Un écran par titre : la source et l'heure de publication dans le bandeau ; dessous, le titre en gros,
qui défile lentement comme sur le bandeau d'une chaîne d'info.
Le flux est lu toutes les heures, sans compte ni clé.
"""
import time
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

import requests

from core import Widget, Setting
import oledlib

W, H = oledlib.W, oledlib.H
DEFAULT_URL = "https://feeds.bloomberg.com/markets/news.rss"
UA = "Mozilla/5.0"
MAX_BYTES = 400000           # un flux RSS fait quelques dizaines de Ko : au-delà, on refuse
KEEP = 8                     # titres gardés en mémoire
JOURS = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."]


def local(tag):
    """Nom d'une balise sans son espace de noms : '{http://www.w3.org/2005/Atom}entry' -> 'entry'."""
    return tag.rsplit("}", 1)[-1].lower()


def stamp(text):
    """Date RSS (« Wed, 09 Dec 2026 19:48:37 GMT ») ou Atom (« 2026-12-09T19:48:37Z ») -> horodatage, ou None."""
    text = (text or "").strip()
    if not text:
        return None
    try:
        return parsedate_to_datetime(text).timestamp()
    except (TypeError, ValueError, IndexError):
        pass
    try:
        from datetime import datetime, timezone
        d = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).timestamp()
    except ValueError:
        return None


def parse(xml):
    """Flux RSS 2.0 ou Atom (octets ou texte) -> {"source", "items": [{"title", "at"}]}, du plus récent au plus ancien."""
    if isinstance(xml, str):
        xml = xml.encode("utf-8")
    if len(xml) > MAX_BYTES:
        raise ValueError("flux trop gros")
    if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:   # pas d'entités déclarées par le flux (XML piégé)
        raise ValueError("flux refusé : il déclare des entités")
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        raise ValueError("ce n'est pas un flux RSS lisible")
    source, items = "", []
    for el in root.iter():
        name = local(el.tag)
        if name in ("item", "entry"):
            f = {local(c.tag): (c.text or "") for c in el}
            title = " ".join(f.get("title", "").split())[:160]
            if title:
                items.append({"title": title, "at": stamp(f.get("pubdate") or f.get("updated") or f.get("published")
                                                           or f.get("date"))})
        elif name in ("channel", "feed") and not source:
            for c in el:
                if local(c.tag) == "title":
                    source = " ".join((c.text or "").split())[:40]
                    break
    if not items:
        raise ValueError("aucun titre dans le flux")
    if all(i["at"] for i in items):
        items.sort(key=lambda i: -i["at"])
    return {"source": source or "Actualités", "items": items[:KEEP]}


def fmt_when(ts, now=None):
    """« 20:48 » pour aujourd'hui, « mar. 22:08 » sinon."""
    if not ts:
        return ""
    t, today = time.localtime(ts), time.localtime(now or time.time())
    hm = time.strftime("%H:%M", t)
    return hm if (t.tm_year, t.tm_yday) == (today.tm_year, today.tm_yday) else "%s %s" % (JOURS[t.tm_wday], hm)


def screen(source, item, now=None):
    """Un titre : écran animé (texte défilant), ou image fixe si le titre tient à l'écran."""
    when = fmt_when(item.get("at"), now)
    return oledlib.ticker(item["title"], lambda d: head(d, source, when))


def head(d, source, when):
    ww = d.textlength(when, font=oledlib.F_SMALL)
    name = source
    while d.textlength(name, font=oledlib.F_TITLE) > W - ww - 8:   # la source laisse la place à l'heure
        name = name.rsplit(" ", 1)[0] if " " in name else name[:-1]   # on retire des mots entiers d'abord
        if not name:
            break
    d.text((2, 1), name, font=oledlib.F_TITLE, fill=1)
    d.text((W - ww - 1, 3), when, font=oledlib.F_SMALL, fill=1)


class Actus(Widget):
    id = "actus"
    title = "Actualités"
    description = "Les derniers titres d'un flux RSS public (par défaut Bloomberg Markets, en anglais)."
    order = 27
    refresh_hours = 1
    enabled_by_default = False
    color = (120, 120, 255)
    settings = [
        Setting("url", "Adresse du flux RSS", "text", DEFAULT_URL, "RSS ou Atom, en https"),
        Setting("nombre", "Nombre de titres affichés", "int", 3, "1 à %d ; un écran par titre, qui défile" % KEEP),
        Setting("source", "Nom affiché", "text", "", "vide = le nom donné par le flux"),
    ]

    def fetch(self, cfg, prev):
        url = (cfg.get("url") or DEFAULT_URL).strip()
        if not url.lower().startswith(("https://", "http://")):
            raise ValueError("l'adresse du flux doit commencer par https://")
        r = requests.get(url, timeout=30, stream=True, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/xml"})
        r.raise_for_status()
        body = r.raw.read(MAX_BYTES + 1, decode_content=True)   # lecture bornée
        return parse(body)

    def count(self, cfg):
        try:
            return max(1, min(KEEP, int(cfg.get("nombre") or 3)))
        except (TypeError, ValueError):
            return 3

    def screens(self, cfg, data):
        d = data.get("data") or {}
        source = (cfg.get("source") or "").strip()[:24] or d.get("source") or "Actualités"
        return [screen(source, item) for item in (d.get("items") or [])[:self.count(cfg)]]

    def card(self, cfg, data):
        d = data.get("data") or {}
        items = d.get("items") or []
        if not items:
            return {"title": "Actualités", "text": "En attente du flux."}
        return {"title": (cfg.get("source") or "").strip() or d.get("source") or "Actualités",
                "lines": [("%s  %s" % (fmt_when(i.get("at")), i["title"])).strip()[:90] for i in items[:self.count(cfg)]]}
