"""MODELE DE WIDGET - copie ce fichier pour creer ta propre source.

1. Copie : cp widgets/_exemple.py widgets/ma_source.py   (un nom qui ne commence pas par _)
2. Change id, title, et ce que fait fetch() / screens() / card().
3. Redemarre : sudo systemctl restart santa-station  (ou bouton "Recharger" dans l'interface HDMI)
Le widget apparait tout seul dans les reglages (F3, page web) ; pour l'afficher, l'ajouter a un deck
(page web, onglet Decks).
Si ton widget plante, les autres continuent de marcher et l'erreur est visible dans Systeme (F4).
"""
import requests

from core import Widget, Setting
import oledlib


class Exemple(Widget):
    id = "exemple"
    title = "Exemple : cours du Bitcoin"
    description = "Montre comment recuperer une valeur sur internet et l'afficher."
    order = 90
    refresh_hours = 1             # 0 si le widget n'a rien a telecharger
    enabled_by_default = False
    history_key = "value"         # trace une courbe sur le tableau de bord HDMI
    settings = [
        Setting("devise", "Devise", "text", "eur", "eur, usd..."),
    ]

    def fetch(self, cfg, prev):
        # cfg = les reglages de CE widget ; prev = les donnees precedentes
        dev = cfg["devise"].lower()
        r = requests.get("https://api.coingecko.com/api/v3/simple/price",
                         params={"ids": "bitcoin", "vs_currencies": dev}, timeout=20)
        r.raise_for_status()
        return {"value": r.json()["bitcoin"][dev]}

    def screens(self, cfg, data):
        v = (data.get("data") or {}).get("value")
        big = "{:,.0f}".format(v).replace(",", " ") if v else "..."
        return [oledlib.big_text_screen("Bitcoin", big, cfg["devise"].upper(), "coin")]

    def card(self, cfg, data):
        v = (data.get("data") or {}).get("value")
        return {"title": "Bitcoin", "big": "{:,.0f}".format(v).replace(",", " ") if v else None,
                "sub": cfg["devise"].upper()}
