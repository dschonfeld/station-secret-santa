"""Note Trustpilot, lue sur la page d'accueil de yomoni.fr (pas de clé nécessaire).

La page fr.trustpilot.com est derrière une protection anti-robot (elle répond 403) : on lit donc la note
que Yomoni publie elle-même sur son site, dans les données schema.org (aggregateRating)."""
import json
import re
import time

import requests

import core
from core import Widget, Setting
import oledlib

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36")


def _find(obj, key):
    if isinstance(obj, dict):
        if obj.get(key) is not None:
            return obj[key]
        obj = list(obj.values())
    if isinstance(obj, list):
        for v in obj:
            r = _find(v, key)
            if r is not None:
                return r
    return None


def parse(html):
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if m:
        data = json.loads(m.group(1))
        bu = _find(data, "businessUnit") or data
        score, count = _find(bu, "trustScore"), _find(bu, "numberOfReviews")
        if isinstance(count, dict):
            count = count.get("total")
        name = _find(bu, "displayName")
        if score is not None:
            return {"rating": float(score), "count": int(count) if count is not None else None, "name": name}
    m = re.search(r'"ratingValue"\s*:\s*"?([\d.,]+)', html)
    if m:
        c = re.search(r'"reviewCount"\s*:\s*"?(\d+)', html)
        return {"rating": float(m.group(1).replace(",", ".")), "count": int(c.group(1)) if c else None}
    raise ValueError("note introuvable dans la page (format Trustpilot changé ?)")


DEFAULT_URL = "https://www.yomoni.fr/"


def source(cfg):
    """Adresse à lire. Une ancienne adresse trustpilot.com (toujours refusée : 403) est remplacée par la page
    d'accueil de Yomoni, pour qu'un vieux réglage ou un formulaire resté ouvert ne casse pas le widget."""
    url = (cfg.get("url") or "").strip() or DEFAULT_URL
    if not url.startswith("http"):
        url = "https://" + url
    return DEFAULT_URL if "trustpilot.com" in url.lower() else url


class Trustpilot(Widget):
    id = "trustpilot"
    title = "Trustpilot"
    description = "Note et nombre d'avis Trustpilot, lus sur la page qui les publie (réglable)."
    order = 10
    refresh_hours = 6
    color = (0, 182, 122)
    history_key = ("rating", "count")   # courbe de la note ; tendance de la note et du nombre d'avis
    settings = [
        Setting("url", "Page où lire la note Trustpilot", "text", DEFAULT_URL,
                "une page qui publie la note (schema.org)"),
    ]

    def fetch(self, cfg, prev):
        r = requests.get(source(cfg), timeout=30, headers={"User-Agent": UA, "Accept-Language": "fr-FR,fr;q=0.9"})
        r.raise_for_status()
        return parse(r.text)

    def screens(self, cfg, data):
        d = data.get("data") or {}
        stale = time.time() - data.get("at", time.time()) > 86400
        return [oledlib.rating_screen("Trustpilot", "star", d.get("rating"), d.get("count"), boxed=True, stale=stale,
                                      trend=data.get("trend"))]

    def card(self, cfg, data):
        d = data.get("data") or {}
        return {"title": "Trustpilot", "big": d.get("rating"), "rating": d.get("rating"), "stars": "boxed",
                "sub": ("%s avis" % "{:,}".format(d["count"]).replace(",", " ")) if d.get("count") else "",
                "lines": core.trend_lines(data)}
