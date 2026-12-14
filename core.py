"""Coeur de la station Secret Santa : configuration, widgets, decks, cache et historique.

Un widget = un fichier Python dans widgets/ qui definit une classe heritant de Widget.
Il apparait automatiquement sur l'ecran OLED et dans les reglages de l'interface HDMI.
Voir widgets/_exemple.py.
"""
import glob
import importlib.util
import json
import os
import re
import sys
import time
import traceback
from datetime import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
WIDGETS_DIR = os.path.join(ROOT, "widgets")
# Donnees : par defaut a cote du code ; SANTA_DATA_DIR permet de les mettre ailleurs (tests, audit)
DATA = os.environ.get("SANTA_DATA_DIR", ROOT)
CONFIG_PATH = os.path.join(DATA, "config.json")      # reglages (contient le code d'acces) : 600
CACHE_PATH = os.path.join(DATA, "cache.json")        # dernieres donnees de chaque widget
HISTORY_PATH = os.path.join(DATA, "history.csv")     # historique des notes
REFRESH_FLAG = os.path.join(DATA, "refresh.now")     # drapeau : forcer une mise a jour
EASTER_FLAG = os.path.join(DATA, "surprise.now")     # drapeau : surprise (code secret)
HOTSPOT_STATUS = os.path.join(DATA, "hotspot.json")  # etat du point d'acces (ecrit par wifi_portal.py) : 600
HOTSPOT_ON = os.path.join(DATA, "hotspot.on")        # drapeau : ouvrir le point d'acces
HOTSPOT_OFF = os.path.join(DATA, "hotspot.off")      # drapeau : fermer le point d'acces


def log(*a):
    print(datetime.now().strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)


class Setting:
    """Un reglage affiche dans l'interface HDMI.

    type : text | password | int | float | bool | hours ("22-7") | date ("JJ/MM") | list (elements separes par ';')
    """

    def __init__(self, key, label, type="text", default=None, help=""):
        self.key, self.label, self.type, self.default, self.help = key, label, type, default, help


class Widget:
    id = ""                 # identifiant unique (nom du fichier conseille)
    title = ""              # nom affiche
    description = ""        # une phrase pour l'interface
    order = 50              # ordre d'affichage (petit = en premier)
    refresh_hours = 0       # > 0 : fetch() est appele periodiquement (donnees internet)
    enabled_by_default = True   # False : absent du premier deck (a ajouter a la main dans un deck)
    color = (0, 190, 140)   # couleur de la carte sur le tableau de bord HDMI
    history_key = None      # cle numerique de data a historiser (ex: "rating") -> courbe sur le tableau de bord
                            # et tendance ; plusieurs cles possibles : ("rating", "count"), la premiere trace la courbe
    settings = []

    def fetch(self, cfg, prev):
        """Recupere les donnees (appele en arriere-plan). Renvoie un dict, ou leve une exception."""
        return {}

    def screens(self, cfg, data):
        """Ecrans OLED : liste d'images PIL 128x64, de tuples (image, secondes) ou d'ecrans animes oledlib.Anim."""
        return []

    def card(self, cfg, data):
        """Carte du tableau de bord HDMI : dict avec title, big, rating, stars ("round"/"boxed"),
        sub, lines (liste de textes). None = pas de carte."""
        return None


GENERAL = [
    Setting("seconds_per_screen", "Durée d'un écran OLED (secondes)", "int", 8),
    Setting("night_off", "Écran éteint la nuit", "hours", "22-7", "ex : 22-7 ; vide = jamais"),
    Setting("contrast", "Luminosité OLED (0-255)", "int", 120, "plus bas = l'OLED vieillit moins vite"),
    Setting("i2c_address", "Adresse I2C de l'écran", "int", 60, "60 = 0x3C, 61 = 0x3D"),
    Setting("web_code", "Code d'accès de la page web", "text", "",
            "4 caractères au moins ; vide = mot de passe du point d'accès"),
    Setting("web_screen", "Afficher l'adresse de la page web sur l'OLED", "bool", True, "avec le code d'accès"),
]


# ------------------------------------------------------------------ widgets
def load_widgets():
    """Charge tous les widgets de widgets/*.py (sauf ceux qui commencent par _).

    Renvoie (widgets tries, erreurs). Un widget en erreur n'empeche pas les autres de marcher."""
    widgets, errors = [], []
    for path in sorted(glob.glob(os.path.join(WIDGETS_DIR, "*.py"))):
        name = os.path.splitext(os.path.basename(path))[0]
        if name.startswith("_"):
            continue
        try:
            spec = importlib.util.spec_from_file_location("station_widget_" + name, path)
            m = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = m   # importable ensuite sous station_widget_<nom> (tests, debogage)
            spec.loader.exec_module(m)
            for obj in vars(m).values():
                if isinstance(obj, type) and issubclass(obj, Widget) and obj is not Widget:
                    inst = obj()
                    inst.id = inst.id or name
                    widgets.append(inst)
        except Exception:
            errors.append((name, traceback.format_exc(limit=3)))
            log("widget %s en erreur :\n%s" % (name, errors[-1][1]))
    widgets.sort(key=lambda m: (m.order, m.title))
    return widgets, errors


# ------------------------------------------------------------------ configuration
def load_config(widgets=()):
    raw = {}
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, encoding="utf-8") as f:
            raw = json.load(f)
    saved = raw.get("widgets") or raw.get("modules") or {}   # "modules" : nom de la cle avant le renommage
    cfg = {"general": {s.key: s.default for s in GENERAL}, "widgets": {}}
    # decks : sans deck enregistre, un deck "Principal" avec tous les widgets (sauf ceux desactives a l'ancienne)
    # ancien reglage general "transitions" (case a cocher) : decoche, les decks sans choix n'ont pas de transition
    old = DEFAULT_TRANSITION if (raw.get("general") or {}).get("transitions", True) else "aucune"
    decks, active = clean_decks(raw.get("decks"), raw.get("active_deck"), default_transition=old)
    if not decks:
        items = [m.id for m in widgets if saved.get(m.id, {}).get("enabled", m.enabled_by_default)]
        decks, active = [{"id": "principal", "name": "Principal", "items": items, "transition": old}], "principal"
    # decks fournis avec la station : ajoutés une seule fois (un deck supprimé à la main ne revient pas)
    seeded = [s for s in raw.get("seeded_decks") or [] if isinstance(s, str)]
    for d in SEED_DECKS:
        if d["id"] not in seeded and d["id"] not in {x["id"] for x in decks} and len(decks) < MAX_DECKS:
            decks.append(dict(d, items=list(d["items"])))
    cfg["decks"], cfg["active_deck"] = decks, active
    cfg["seeded_decks"] = sorted(set(seeded) | {d["id"] for d in SEED_DECKS})
    cfg["general"].update(raw.get("general", {}))
    cfg["general"].pop("transitions", None)
    for m in widgets:
        mc = {s.key: s.default for s in m.settings}
        mc.update(saved.get(m.id, {}))
        mc.pop("enabled", None)   # ancien interrupteur par widget : remplace par la composition des decks
        cfg["widgets"][m.id] = mc
    # on garde les reglages des widgets absents (fichier supprime temporairement...)
    for k, v in saved.items():
        cfg["widgets"].setdefault(k, v)
    return cfg


MAX_DECKS, MAX_DECK_ITEMS = 12, 40
# Transitions entre les ecrans d'un deck : (identifiant, nom affiche). Les dessins sont dans oledlib.TRANSITIONS.
TRANSITIONS = [("neige", "Chute de neige"), ("haut", "Translation vers le haut"), ("bas", "Translation vers le bas"),
               ("gauche", "Translation vers la gauche"), ("droite", "Translation vers la droite"),
               ("fondu", "Fondu"), ("tele", "Télé qu'on éteint"), ("hasard", "Au hasard"), ("aucune", "Aucune")]
DEFAULT_TRANSITION = "neige"
# Decks prêts à l'emploi, ajoutés au premier démarrage et à la mise à jour qui les apporte (voir load_config)
SEED_DECKS = [{"id": "dancefloor", "name": "Dancefloor", "items": ["plasma", "tunnel", "hyperespace", "egaliseur"],
               "transition": "aucune"}]


def clean_decks(decks, active, known_ids=None, default_transition=DEFAULT_TRANSITION):
    """Valide des decks venus d'un fichier ou de la page web. Renvoie (decks, identifiant du deck affiche).

    Un deck = {"id", "name", "items": [identifiants de widgets, dans l'ordre, repetitions permises],
    "transition": identifiant de TRANSITIONS, joue entre deux ecrans}.
    Tout ce qui est mal forme est ecarte et les tailles sont bornees. known_ids (page web) : les widgets
    inconnus sont refuses ; sans known_ids (fichier), ils sont gardes : un widget dont le fichier manque
    un moment retrouve sa place quand il revient (deck_widgets l'ignore en attendant)."""
    ident = re.compile(r"^[a-z0-9_-]{1,24}$")
    raw = [d for d in (decks if isinstance(decks, list) else []) if isinstance(d, dict)][:MAX_DECKS]
    taken = {str(d.get("id")) for d in raw}
    out, seen = [], set()
    for d in raw:
        did = str(d.get("id") or "")
        if not ident.match(did) or did in seen:
            did = next("deck%d" % i for i in range(1, 200) if "deck%d" % i not in taken | seen)
        seen.add(did)
        name = " ".join(str(d.get("name") or "").split())[:30] or "Deck"
        items = [i for i in (d.get("items") if isinstance(d.get("items"), list) else [])
                 if isinstance(i, str) and ident.match(i) and (known_ids is None or i in known_ids)]
        tr = d.get("transition")
        out.append({"id": did, "name": name, "items": items[:MAX_DECK_ITEMS],
                    "transition": tr if tr in dict(TRANSITIONS) else default_transition})
    if out and active not in seen:
        active = out[0]["id"]
    return out, (active if out else None)


def active_deck(cfg):
    """Le deck affiche sur l'ecran OLED."""
    for d in cfg.get("decks") or []:
        if d["id"] == cfg.get("active_deck"):
            return d
    return (cfg.get("decks") or [{"id": "", "name": "", "items": [], "transition": DEFAULT_TRANSITION}])[0]


def deck_widgets(cfg, widgets, unique=False):
    """Les widgets du deck affiche, dans l'ordre du deck (un widget peut y figurer plusieurs fois)."""
    by_id = {w.id: w for w in widgets}
    out = [by_id[i] for i in active_deck(cfg)["items"] if i in by_id]
    return list(dict.fromkeys(out)) if unique else out


def save_config(cfg):
    tmp = CONFIG_PATH + ".tmp"
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
    os.replace(tmp, CONFIG_PATH)
    _give_back(CONFIG_PATH, secret=True)


def _give_back(path, secret=False):
    """Les services root (interface HDMI, portail) rendent le fichier a l'utilisateur proprietaire du dossier
    de donnees (pi). Les fichiers secrets (cle API, code d'acces) sont en 600 : lisibles par pi et root seulement."""
    try:
        if secret:
            os.chmod(path, 0o600)
        st = os.stat(DATA)
        os.chown(path, st.st_uid, st.st_gid)
    except Exception:
        pass


def touch(path):
    open(path, "w").close()
    _give_back(path)


def convert(setting, raw):
    """Texte saisi (page web, formulaire) -> valeur typee. Leve ValueError si invalide."""
    t = setting.type
    if t == "bool":
        return raw not in (None, "", "0", "off", "false", False)
    raw = "" if raw is None else str(raw).strip()
    if t == "int":
        return int(raw) if raw else None
    if t == "float":
        return float(raw.replace(",", ".")) if raw else None
    return raw


def access_code(general):
    """Code demande par la page web sur le reseau local : le reglage web_code s'il fait au moins 4 caracteres,
    sinon le mot de passe du point d'acces (qui, lui, ne change pas : le WPA2 exige 8 caracteres)."""
    code = str(general.get("web_code") or "").strip()
    return code if len(code) >= 4 else general.get("hotspot_password")


def hotspot_status():
    try:
        with open(HOTSPOT_STATUS) as f:
            return json.load(f)
    except Exception:
        return {}


def parse_hours(v):
    try:
        a, b = str(v).replace("h", "").split("-")
        return int(a), int(b)
    except Exception:
        return None


def parse_list(v):
    return [x.strip() for x in str(v or "").split(";") if x.strip()]


def is_night(general, now=None):
    n = parse_hours(general.get("night_off"))
    if not n:
        return False
    h, (start, end) = (now or datetime.now()).hour, n
    return (h >= start or h < end) if start > end else (start <= h < end)


# ------------------------------------------------------------------ cache + historique
def load_cache():
    try:
        with open(CACHE_PATH) as f:
            return json.load(f)
    except Exception:
        return {}


def save_cache(cache):
    try:
        tmp = CACHE_PATH + ".tmp"
        with open(tmp, "w") as f:
            json.dump(cache, f)
        os.replace(tmp, CACHE_PATH)
    except Exception as e:
        log("cache non ecrit :", e)


def add_history(widget_id, value):
    try:
        with open(HISTORY_PATH, "a") as f:
            f.write("%d,%s,%.3f\n" % (time.time(), widget_id, float(value)))
        if os.path.getsize(HISTORY_PATH) > 200000:
            with open(HISTORY_PATH) as f:
                lines = f.readlines()
            with open(HISTORY_PATH, "w") as f:
                f.writelines(lines[-5000:])
    except Exception as e:
        log("historique non ecrit :", e)


def read_history(widget_id, days=120):
    pts, since = [], time.time() - days * 86400
    try:
        with open(HISTORY_PATH) as f:
            for line in f:
                p = line.strip().split(",")
                if len(p) >= 3 and p[1] == widget_id and float(p[0]) >= since:
                    pts.append((float(p[0]), float(p[2])))
    except Exception:
        pass
    return pts


def history_ids(widget):
    """[(cle de data, identifiant dans history.csv)] : la premiere cle garde l'identifiant du widget."""
    keys = widget.history_key or ()
    keys = (keys,) if isinstance(keys, str) else tuple(keys)
    return [(k, widget.id if i == 0 else "%s.%s" % (widget.id, k)) for i, k in enumerate(keys)]


def trend(points, days=30, now=None):
    """Tendance d'une serie [(horodatage, valeur)] : ecart entre la derniere valeur et la plus ancienne
    des `days` derniers jours. Renvoie {"delta", "days"} ou None s'il n'y a pas au moins un jour de recul."""
    now = now or time.time()
    pts = sorted(p for p in points if p[0] >= now - days * 86400)
    if len(pts) < 2:
        return None
    span = (pts[-1][0] - pts[0][0]) / 86400
    if span < 1:
        return None
    return {"delta": round(pts[-1][1] - pts[0][1], 3), "days": int(round(span))}


def fmt_trend(t, decimals=0):
    """{"delta": 37, "days": 12} -> "+37 en 12 j" ; ecart nul -> "stable sur 12 j" ; None -> ""."""
    if not t:
        return ""
    if round(t["delta"], decimals) == 0:
        return "stable sur %d j" % t["days"]
    return ("%+.*f en %d j" % (decimals, t["delta"], t["days"])).replace(".", ",")


def trend_lines(data):
    """Lignes « tendance » pour la carte HDMI d'un widget de notes (entree du cache -> liste de textes)."""
    t, out = data.get("trend") or {}, []
    if t.get("rating"):
        out.append("Note : " + fmt_trend(t["rating"], 1))
    if t.get("count"):
        out.append("Avis : " + fmt_trend(t["count"]))
    return out


def run_fetch(widget, cfg, cache):
    """Appelle widget.fetch et range le resultat (ou l'erreur) dans le cache."""
    entry = cache.setdefault(widget.id, {})
    try:
        data = widget.fetch(cfg["widgets"][widget.id], entry.get("data") or {})
        entry.update(data=data, at=time.time(), error=None)
        trends = {}
        for key, hid in history_ids(widget):
            if isinstance(data.get(key), (int, float)):
                add_history(hid, data[key])
                trends[key] = trend(read_history(hid, days=30))
        if trends:
            entry["trend"] = trends  # calcule ici (arriere-plan) : les ecrans ne relisent jamais history.csv
        log("%s : OK %s" % (widget.id, {k: v for k, v in data.items() if not isinstance(v, (dict, list))}))
    except Exception as e:
        msg = str(e)
        if type(e).__name__ in ("ConnectionError", "ProxyError", "Timeout", "ConnectTimeout", "ReadTimeout"):
            msg = "connexion impossible (wifi ? site injoignable ?)"
        entry.update(error=msg[:200], tried=time.time())
        log("%s : ERREUR %s" % (widget.id, e))
    return entry
