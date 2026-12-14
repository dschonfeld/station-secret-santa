# 4. Widgets (sources de données et animations)

Un widget est un fichier `widgets/<nom>.py` qui contient une classe héritant de `core.Widget`. Les fichiers qui commencent par `_` sont ignorés : `_exemple.py` est le modèle. Au démarrage, `core.load_widgets()` importe chaque fichier. Si l'un d'eux plante à l'import, l'erreur est journalisée, affichée dans F4, et les autres widgets continuent.

## 4.1 Interface d'un widget

```python
from core import Widget, Setting
import oledlib

class MaSource(Widget):
    id = "ma_source"            # clé dans config.json et cache.json
    title = "Ma source"          # nom affiché (F3, tableau de bord)
    description = "Une phrase."
    order = 50                   # position dans les listes et dans le premier deck
    refresh_hours = 1            # 0 = pas de données à télécharger
    enabled_by_default = True    # False : absent du premier deck
    color = (0, 190, 140)        # couleur de la carte HDMI
    history_key = "value"        # clé numérique historisée (courbe + tendance), ou None ; ("rating", "count") pour plusieurs
    settings = [Setting("ville", "Ville", "text", "Paris", "aide affichée à droite")]

    def fetch(self, cfg, prev):  # thread du Fetcher, utilisateur pi ; lever une exception en cas d'échec
        return {"value": 42}
    def screens(self, cfg, data):  # data = {"data": <retour de fetch>, "at": horodatage, "error": ...}
        return [oledlib.big_text_screen("Titre", "42", "sous-titre", "coin")]
    def card(self, cfg, data):     # carte du tableau de bord, ou None
        return {"title": "Ma source", "big": "42", "sub": "texte", "lines": ["ligne"]}
```

| Méthode | Appelée par | Quand | Doit |
| --- | --- | --- | --- |
| `fetch(cfg, prev)` | `station.py` (thread), F3 « Tester » | Toutes les `refresh_hours` heures, 5 min après un échec, à la demande | Renvoyer un dict JSON-sérialisable ; lever une exception claire en cas d'erreur |
| `screens(cfg, data)` | `station.py`, aperçus HDMI | À chaque écran OLED | Renvoyer des images PIL 128x64, des tuples `(image, secondes)` ou des écrans animés `oledlib.Anim` (voir 4.5). Rester rapide (Pi 1) |
| `card(cfg, data)` | tableau de bord HDMI | Chaque seconde environ | Renvoyer un dict (`title`, `big`, `rating`, `stars`, `sub`, `lines`, `text`) ou `None` |

`cfg` contient les réglages **de ce widget**. Un widget n'est affiché et téléchargé que s'il figure dans le deck affiché (page web, onglet Decks) ; `order` ne sert qu'à l'ordre des listes et du premier deck.

## 4.2 Types de réglages (`Setting`)

| Type | Champ HDMI / web | Valeur stockée |
| --- | --- | --- |
| `text` | texte | chaîne |
| `password` | masqué (Ctrl+V pour l'afficher) | chaîne |
| `int`, `float` | chiffres (`4,7` accepté) | nombre ou `null` |
| `bool` | interrupteur / case à cocher | `true` / `false` |
| `hours` | texte `22-7` | chaîne |
| `date` | texte `JJ/MM` | chaîne |
| `list` | texte séparé par `;` | chaîne (lire avec `core.parse_list`) |

Un réglage déclaré apparaît automatiquement dans F3 (HDMI) **et** sur la page web.

## 4.3 Widgets fournis

| Widget | Réseau | Réglages | Détails |
| --- | --- | --- | --- |
| `trustpilot` | `GET https://www.yomoni.fr/` (adresse réglable), toutes les 6 h | `url` | Lit la note que Yomoni publie sur sa page d'accueil (données schema.org `aggregateRating` : `ratingValue`, `reviewCount`). La page `fr.trustpilot.com` n'est plus utilisable : elle répond 403 (protection anti-robot). Une adresse `trustpilot.com` restée dans les réglages est remplacée d'office par la page d'accueil de Yomoni (`trustpilot.source`) |
| `bourse` | `GET query1.finance.yahoo.com/v8/finance/chart/<symbole>`, une requête par indice, toutes les heures | `indices` (symbole Yahoo puis nom, séparés par `;`, 8 au plus), `secondes` | Adresse publique **non officielle**, sans clé : elle peut changer ou limiter les appels (erreur 429). Dans ce cas le dernier cours connu reste affiché et l'erreur apparaît dans F3. Ne pas descendre sous 1 h |
| `actus` | `GET` du flux RSS réglé (par défaut `https://feeds.bloomberg.com/markets/news.rss`, redirigé vers `www.bloomberg.com`), toutes les heures | `url`, `nombre`, `source` | Flux RSS 2.0 ou Atom, lu avec `xml.etree` ; 400 Ko au plus, flux refusé s'il déclare des entités ; `enabled_by_default = False` |
| `noel` | aucun | `texte`, `toujours` | Intro animée, en décembre seulement par défaut |
| `chat` | aucun | `texte` | Chat volant animé |
| `calendrier` | aucun | `nom`, `anniversaire`, `message`, `dates`, `horloge`, `surprises` | Fêtes françaises fixes, ouverture de la Bourse de Paris (9 h à 17 h 30 en semaine) |
| `motamot`, `machine`, `panneau`, `vague`, `rebours` | aucun | textes, date | Typographie animée (voir 4.5) ; `enabled_by_default = False` |
| `plasma`, `tunnel`, `hyperespace`, `egaliseur` | aucun | `bandes`, `vitesse`, `bpm` | Animations du deck Dancefloor ; `enabled_by_default = False`. Plasma et tunnel précalculent leurs cartes une fois (environ 0,1 s), puis chaque image n'est que découpe, `point` et `ImageChops` (code C de PIL) : aucune boucle Python sur les pixels |
| `signature` | aucun | `auteur`, `pour` | « Made with ♥ by David for Gauthier's Secret Santa », prénom du destinataire en très gros ; cœur et Père Noël dessinés en pixels ; `enabled_by_default = False` |
| `compteur` | aucun (lit les données de `trustpilot` dans `cache.json` avec `core.load_cache`) | `nombre`, `libelle` | Seul widget qui lit les données d'un autre ; rien à afficher tant que Trustpilot n'a pas répondu |
| `blague` | aucun | `extra`, `reveal` | 35 blagues ; même blague toute la journée (tirage selon la date) ; texte en gros qui défile (`oledlib.ticker`) |

## 4.4 Ajouter un widget : procédure

1. `cp widgets/_exemple.py widgets/ma_source.py`, puis modifier la classe.
2. Tester sans matériel : `python3 station.py --preview` (images dans `preview/`) et `python3 -m unittest discover -s tests`. `TestAllWidgetsRender` vérifie que chaque widget produit des écrans 128x64.
3. Sur le Pi : F3 > Recharger les widgets, puis F4 > Redémarrer la station OLED (ou `sudo systemctl restart santa-station santa-admin santa-portal`).
4. Mettre à jour [la sécurité](05-securite.md) si le widget contacte un nouveau site.

**Avec Claude Code.** Sur un PC, cloner le dépôt (<https://github.com/dschonfeld/station-secret-santa>), lancer `claude` dans le dossier et décrire le widget voulu (« Ajoute un widget météo qui affiche la température de Paris »). `CLAUDE.md` lui donne les contraintes du projet (paquets permis, écran 128x64, textes en français, documentation à tenir à jour) et `widgets/_exemple.py` sert de modèle. Vérifier avec `python3 station.py --preview` et les tests, puis copier le fichier dans `widgets/` sur le Pi (`scp`) et reprendre à l'étape 3.

## 4.5 Écrans animés

`screens()` peut renvoyer un `oledlib.Anim(draw, seconds, fps, poster)` à la place d'une image :

```python
def screens(self, cfg, data):
    def draw(t):                      # t = secondes écoulées depuis le début de l'écran
        img, d = oledlib.new()
        d.ellipse([t * 20, 30, t * 20 + 8, 38], fill=1)
        oledlib.snow(d, t)            # flocons
        return img
    return [oledlib.Anim(draw, seconds=6, fps=10, poster=3)]
```

- `draw(t)` doit dépendre **du temps `t`**, pas d'un compteur d'images : sur un Pi 1 chargé, des images sautent.
- `draw` est appelée 10 fois par seconde : pas de réseau, pas de fichier, pas de boucle sur tous les pixels. Dessiner avec `ImageDraw` ; préparer les dessins fixes une fois (`oledlib.sprite([...])`, puis `oledlib.paste_sprite`).
- Texte long : `oledlib.ticker(texte, head)` l'affiche en gros et le fait défiler lentement sous le bandeau (55 pixels par seconde).
- Texte animé : `oledlib.text_image(texte, taille)` dessine le texte une seule fois (à coller avec `paste_sprite`), `oledlib.fit_size(texte)` donne la plus grande taille qui tient, `oledlib.bounce(p)` et `oledlib.ease_out(p)` donnent les mouvements (chute avec rebonds, arrivée en douceur). Exemples : `widgets/motamot.py`, `widgets/vague.py`.
- `poster` est l'instant utilisé pour les aperçus fixes (interface HDMI, `--preview`).
- `python3 station.py --preview` enregistre aussi chaque écran animé en GIF dans `preview/`.
- L'écran est monochrome (blanc sur noir). Le bandeau du haut (16 lignes) sert de titre : y placer ce qui doit ressortir.
