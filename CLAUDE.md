# CLAUDE.md

Consignes pour toute personne ou agent IA qui modifie ce dépôt. Lire d'abord `README.md` et `docs/02-architecture.md`.

## Le projet en une phrase

**station-secret-santa** : un petit écran de bureau offert en Secret Santa, qui affiche en boucle des widgets (note Trustpilot, cours de bourse, actualités, calendrier, blagues, animations) sur **Raspberry Pi 1** (ARMv6, 700 MHz, 256 à 512 Mo de RAM, Raspberry Pi OS Lite 32 bits = Debian 13 trixie), avec trois interfaces : écran OLED SSD1306 128x64, interface HDMI pygame au clavier, page web (point d'accès ou réseau local avec code).

## Contraintes non négociables

- **Aucune dépendance hors apt.** Seuls ces paquets sont permis : `python3` (3.13, bibliothèque standard), `python3-pil`, `python3-requests`, `python3-smbus`, `python3-pygame` (2.6), `python3-pyte` (**0.8.0** : aucune API plus récente), `fonts-dejavu-core`. Pas de `pip`, pas de venv, pas de framework web : `http.server` suffit. Un nouveau paquet doit être ajouté à `install.sh` **et** à `docs/01-installation-os.md`.
- **Performances Pi 1** : pas de calcul lourd dans les boucles d'affichage. HDMI : redessiner seulement quand quelque chose change. OLED : une animation est une fonction `draw(t)` légère (`oledlib.Anim`), appelée 10 à 15 fois par seconde. Réseau et `nmcli` : toujours en arrière-plan (`App.bg`, thread `Fetcher`), jamais dans la boucle principale.
- **Carte SD de 4 Go** : ne rien installer de gros ; les fichiers de données doivent rester bornés (voir `core.add_history`).
- **Commandes système** : uniquement dans `admin/sysinfo.py`, toujours en liste d'arguments (`subprocess.run([...])`), jamais `shell=True`.
- **Code root minimal** : `admin/` et `wifi_portal.py` tournent en root ; `station.py` sous `pi`. Ne pas élever les droits de la station.
- **Secrets** : écrire `config.json` et `hotspot.json` uniquement via `core.save_config` / `core._give_back(..., secret=True)` (droits 600). `config.json` n'est pas suivi par git (`.gitignore`) : ne jamais le committer, et ne jamais le copier vers un Pi lors d'un déploiement. La carte SD n'est pas chiffrée : un widget n'affiche que des **données publiques** et ne demande jamais de jeton d'accès personnel (clé d'API d'un compte, mot de passe de messagerie ou d'agenda).
- **Page web** : tout contenu affiché passe par `esc()`. Toute nouvelle route doit appeler `self.allowed()` (sauf `/login`, `/logout`). Taille des requêtes bornée.

## Conventions

- Textes affichés à l'utilisateur **en français, avec les accents**. L'OLED fait 128x64 : vérifier avec `python3 station.py --preview`.
- Interface HDMI **utilisable entièrement au clavier** (le Pi 1 n'a que 2 ports USB). F1 à F6 sont réservées à la navigation.
- Vocabulaire : un **widget** est une source d'affichage ; un **deck** est une boucle de widgets (`cfg["decks"]`, `core.deck_widgets`). Un seul deck est affiché à la fois. Ne pas réintroduire « module » ni d'interrupteur « activé » par widget.
- Une nouvelle source de données = un **widget** dans `widgets/` (voir `widgets/_exemple.py` et `docs/04-widgets.md`). Ne pas coder une source en dur dans `station.py`, `admin.py` ou `wifi_portal.py`.
- Les processus communiquent par **fichiers** dans le dossier de données (`core.DATA`) : drapeaux `*.now`, `hotspot.on/off`, JSON écrits de façon atomique. Pas de socket entre processus.
- Mode démo sans matériel : `SANTA_FAKE=1` (sysinfo renvoie des données fictives), `SANTA_WINDOW=1280x720`, `SANTA_DATA_DIR=/tmp/...`.

## Avant de proposer un changement

1. `python3 -m unittest discover -s tests` : tout doit passer (le test HDMI est sauté si pygame manque).
2. Changement visuel : `python3 station.py --preview` pour l'OLED, capture de l'interface HDMI avec `SDL_VIDEODRIVER=dummy` pour le HDMI.
3. **Mettre à jour la documentation dans la même PR** dès que le changement touche :
   - un paquet, un fichier système ou un service → `install.sh`, `uninstall.sh`, `audit.sh`, `docs/01-installation-os.md` ;
   - un processus, un fichier de données ou un délai → `docs/02-architecture.md` ;
   - un écran, une page, une touche ou une route web → `docs/03-interfaces.md` ;
   - un site contacté, un port, un secret, du code root → `docs/05-securite.md`.
   - un widget, une transition, un onglet ou un réglage visible → `docs/guide/index.html` (guide utilisateur) et ses captures `docs/guide/img/`, puis régénérer les PDF (A4, A5 et livret A5 imposé sur A4) avec `python3 docs/guide/make_pdf.py`, sur un PC : il faut un navigateur Chromium, et `pymupdf` pour le livret. Le guide tutoie le lecteur et montre l'écran OLED en blanc sur noir.
   - `README.md` ne mentionne ni l'entreprise ni le destinataire du cadeau : y rester générique.
4. Travailler sur une branche, ouvrir une PR vers `main`.

## Plan du code

| Fichier | Responsabilité |
| --- | --- |
| `core.py` | `Widget`, `Setting`, `load_widgets`, configuration, decks (`clean_decks`, `active_deck`, `deck_widgets`), cache, historique, chemins et drapeaux |
| `station.py` | Boucle OLED (`show_screen`, `play`, `transition`), `Fetcher`, écrans système (démarrage, pas de réseau, point d'accès, réglages) |
| `boot_splash.py` | Écran de démarrage, lancé très tôt par `santa-splash.service` : bibliothèque standard seule, image préparée dans `splash.bin` |
| `oledlib.py` | Dessin 128x64, écrans animés (`Anim`), textes animés et défilants (`text_image`, `ticker`), transitions (`TRANSITIONS`), pilote SSD1306 |
| `widgets/*.py` | Sources : `trustpilot`, `bourse`, `actus`, `calendrier`, `blague` ; animations : `noel`, `chat` ; typographie animée : `motamot`, `compteur`, `machine`, `panneau`, `vague`, `rebours`, `signature` ; dancefloor : `plasma`, `tunnel`, `hyperespace`, `egaliseur` ; modèle `_exemple` |
| `admin/admin.py` | Pages HDMI `Dashboard`, `WifiPage`, `SettingsPage`, `SystemPage`, `TerminalPage`, `MakingOfPage`, classe `App` |
| `admin/ui.py` | Composants clavier (`Button`, `TextInput`, `Toggle`, `ListBox`, `Page`) |
| `admin/sysinfo.py` | `nmcli`, `systemctl`, `journalctl`, `iw`, infos `/proc` |
| `admin/terminal.py` | `TerminalView` (pty + pyte) |
| `admin/hdmi_watch.py` | Démarre ou arrête l'interface selon l'état HDMI |
| `montage.py`, `montage/` | Le making-of : étapes du montage (date, titre, récit) et leurs photos, affichés par la page F6 et l'onglet web Making-of |
| `wifi_portal.py` | `Portal` (machine à états du point d'accès), `Handler` (HTTP) |
| `tests/` | `unittest`, données dans un dossier temporaire (`tests/_env.py`) |
