# 2. Architecture : processus, fichiers, flux

## 2.1 Vue d'ensemble

```mermaid
flowchart LR
  subgraph systemd
    S[santa-station.service<br/>utilisateur pi]
    A[santa-admin.service<br/>root, tty1]
    P[santa-portal.service<br/>root]
  end
  S --> ST[station.py<br/>boucle OLED]
  ST -.thread.-> F[Fetcher<br/>mises à jour réseau]
  A --> W[admin/hdmi_watch.py]
  W -- écran HDMI branché --> AD[admin/admin.py<br/>pygame]
  AD -- touche F5 --> SH[bash -l root<br/>dans un pty]
  P --> WP[wifi_portal.py<br/>HTTP :80 + boucle]
  ST <--> D[(fichiers de données<br/>config.json, cache.json...)]
  AD <--> D
  WP <--> D
  ST -- I2C --> OLED[[écran OLED]]
  AD -- KMS/DRM --> HDMI[[écran HDMI]]
  WP -- nmcli --> NM[NetworkManager]
  AD -- nmcli, systemctl --> NM
  F -- HTTPS --> NET((yomoni.fr (note Trustpilot)<br/>Yahoo Finance, flux RSS))
```

Les trois services ne se parlent **que par des fichiers** du dossier de données : pas de socket, pas de bus. On peut donc arrêter ou auditer chacun séparément.

## 2.2 Processus

| Processus | Utilisateur | Lancé par | Rôle | Fils / threads |
| --- | --- | --- | --- | --- |
| `python3 -S -E boot_splash.py` | `pi` | `santa-splash.service` (une fois, au tout début du démarrage) | Envoie `splash.bin` à l'OLED puis s'arrête. Bibliothèque standard seule, pour partir en une ou deux secondes | aucun |
| `python3 station.py` | `pi` | `santa-station.service` | Affiche en boucle sur l'OLED les écrans des widgets du **deck** affiché (`core.deck_widgets`) | Thread `Fetcher` : appelle `fetch()` des widgets réseau |
| `python3 admin/hdmi_watch.py` | root | `santa-admin.service` | Lit `/sys/class/drm/card*-HDMI-A-*/status` toutes les 2 s | Lance ou arrête `admin.py` |
| `python3 admin/admin.py` | root | `hdmi_watch.py`, seulement si un écran est branché | Interface HDMI | Thread de relevé système (toutes les 5 s), threads ponctuels (scan wifi, test d'un widget) |
| `bash -l` | root | `admin.py`, à la première ouverture de F5 | Terminal intégré | aucun |
| `python3 wifi_portal.py` | root | `santa-portal.service` | Point d'accès de secours + page web | Thread serveur HTTP (port 80), une requête = un thread |

Pourquoi root :

- `admin.py` : accès direct à l'affichage (DRM) et au clavier (evdev) sans bureau, `nmcli`/`systemctl`, et le terminal root demandé.
- `wifi_portal.py` : port 80, création du point d'accès et des connexions wifi via `nmcli`.
- `station.py` n'en a pas besoin : il tourne sous `pi` (membre du groupe `i2c`).

## 2.3 Fichiers de données

Emplacement : le dossier du code, ou `$SANTA_DATA_DIR` s'il est défini (c'est ce qu'utilisent les tests).

| Fichier | Droits | Écrit par | Lu par | Contenu |
| --- | --- | --- | --- | --- |
| `config.json` | 600 `pi` | HDMI (F3), page web, portail (code) | tous | Réglages généraux (`general`), réglages de chaque widget (`widgets`), decks (`decks` : liste de `{"id", "name", "items"}`, avec en plus `transition` (identifiant de `core.TRANSITIONS`), `items` étant la suite ordonnée des identifiants de widgets, répétitions permises ; 12 decks et 40 widgets par deck au plus) et deck affiché (`active_deck`). Sans deck enregistré, un deck « Principal » contient tous les widgets. Les decks fournis (`core.SEED_DECKS` : « Dancefloor ») sont ajoutés une seule fois, y compris à une station déjà réglée ; leurs identifiants sont notés dans `seeded_decks`, pour qu'un deck supprimé à la main ne revienne pas. Validation : `core.clean_decks`. **Secrets** : `general.hotspot_password`, `general.web_code` |
| `splash.bin` | 644 `pi` | `boot_splash.py --build` (`install.sh`) | `boot_splash.py` | Image de l'écran de démarrage et adresse I2C. Non suivi par git |
| `cache.json` | 644 `pi` | station | HDMI, OLED | Dernières données de chaque widget, date, dernière erreur |
| `history.csv` | 644 `pi` | station | HDMI (courbes), station (tendances) | `horodatage,widget,valeur`, environ 5 000 lignes au maximum. `widget` vaut l'identifiant du widget pour sa première clé historisée (la note), `widget.clé` pour les suivantes (`trustpilot.count`) |
| `hotspot.json` | 600 `pi` | portail | station (écran OLED), HDMI | État du point d'accès, nom, **mot de passe** |
| `refresh.now` | drapeau | HDMI, page | station | Forcer la mise à jour des données des widgets |
| `surprise.now` | drapeau | HDMI (code secret) | widget calendrier | Surprise sur l'OLED |
| `hotspot.on` / `hotspot.off` | drapeau | HDMI (F2) | portail | Ouvrir (15 min) ou fermer le point d'accès |

Écritures atomiques (fichier `.tmp` puis `os.replace`). Les fichiers écrits par root sont rendus à `pi` (`core._give_back`).

## 2.4 Délais et boucles

| Paramètre | Valeur | Où |
| --- | --- | --- |
| Durée d'un écran OLED | 8 s (réglable) | `general.seconds_per_screen` |
| Durée d'un écran animé | fixée par le widget (`Anim.seconds`) : 11 s intro de Noël, 9 s chat, 4 s par indice de bourse ; les textes défilants (actualités, blague) durent selon leur longueur | `widgets/*.py` |
| Cadence d'une animation | 10 à 15 images/s au plus (`Anim.fps`), moins si le Pi ne suit pas | `station.play` |
| Transition entre deux écrans | 0,7 à 2 s selon la transition du deck (« Aucune » : 0 s) | `station.transition`, `oledlib.TRANSITIONS`, clé `transition` du deck |
| Rechargement de la config | à chaque écran, si la date du fichier change | `station.py` |
| Mise à jour d'un widget réseau | `refresh_hours` du widget (6 h pour Trustpilot, 1 h pour la bourse et les actualités), seulement pour les widgets du deck affiché | `Fetcher.due` |
| Nouvel essai après une erreur | 5 min | `Fetcher.due` |
| Extinction de nuit | 22 h à 7 h (réglable) | `general.night_off` |
| Recherche des réseaux wifi (page web) | en arrière-plan, au plus une toutes les 10 s ; automatique si la liste a plus de 60 s | `Portal.rescan` |
| Fenêtre de la tendance des notes | 30 jours au plus, 1 jour au moins ; recalculée à chaque relevé réussi et rangée dans `cache.json` (`trend`) | `core.trend`, `core.run_fetch` |
| Détection HDMI | toutes les 2 s | `hdmi_watch.py` |
| Ouverture auto du point d'accès | après 120 s sans wifi ni Ethernet | `wifi_portal.GRACE` |
| Nouvel essai des wifis connus | toutes les 10 min, si personne n'utilise la page | `wifi_portal.RETRY` |
| Point d'accès forcé depuis F2 | 15 min | `wifi_portal.FORCED_FOR` |

## 2.5 Démarrage

1. `santa-splash`, dès que les modules du noyau sont chargés, sans attendre le montage des autres systèmes de fichiers ni le réseau (qui prend près de 2 minutes sur un Pi 1) : l'OLED affiche « Démarrage ». Le script attend au plus 60 s que `/dev/i2c-*` existe et soit accessible.
2. `santa-station`, sans attendre le réseau : l'OLED affiche les widgets du deck avec les données en cache. Tant qu'il n'y a pas de réseau, un écran « Démarrage : je cherche le wifi » ouvre la boucle pendant les 240 premières secondes (`station.BOOT_GRACE`), puis « Pas de réseau ». Le `Fetcher` attend le réseau sans noter d'échec, puis met à jour. Exception : si le deck affiché ne contient aucun widget réseau (`refresh_hours` nul partout, comme « Dancefloor »), il est joué tel quel, sans écran « Démarrage » ni « Pas de réseau », et sans les instructions du point d'accès (qui reste ouvert et joignable) : c'est le mode collier de soirée, sur batterie USB.
3. Réseau (NetworkManager).
4. `santa-portal` : génère le code si besoin et surveille le réseau.
5. `santa-admin` : prend la console tty1 et attend un écran HDMI.

Mesuré sur un Pi 1 (512 Mo, Debian 13, première version du service, qui attendait encore `local-fs.target`) : écran « Démarrage » à 1 min 20, station à l'écran à 2 min 05, réseau en ligne à 4 min 26. Avant ce service, rien ne s'affichait avant 4 minutes environ.

Sans horloge matérielle, l'heure est celle du dernier arrêt jusqu'à la synchronisation par le réseau : l'horloge et le calendrier peuvent être faux pendant les premières minutes.

## 2.6 Arborescence du code

| Chemin | Rôle |
| --- | --- |
| `station.py` | Programme OLED (service), options `--test` et `--preview` |
| `boot_splash.py` | Écran de démarrage (service `santa-splash`), option `--build` qui prépare `splash.bin` |
| `core.py` | Classe `Widget`, chargement des widgets, configuration, decks, cache, historique, drapeaux |
| `oledlib.py` | Dessin 128x64 (étoiles, icônes, textes multi-écrans), écrans animés (`Anim`), textes animés et défilants, transitions entre écrans, et pilote SSD1306 I2C (aucune bibliothèque externe) |
| `widgets/` | Widgets (sources de données et animations) : voir [widgets](04-widgets.md) |
| `admin/admin.py` | Interface HDMI (5 pages) |
| `admin/ui.py` | Composants clavier : boutons, champs, listes, interrupteurs |
| `admin/sysinfo.py` | Seul endroit qui appelle `nmcli`, `systemctl`, `journalctl`, `iw` (mode démo `SANTA_FAKE=1`) |
| `admin/terminal.py` | Terminal (pty + pyte) |
| `admin/hdmi_watch.py` | Lance l'interface quand un écran est branché |
| `wifi_portal.py` | Point d'accès + serveur web |
| `install.sh`, `uninstall.sh`, `audit.sh` | Installation, désinstallation, audit en lecture seule |
| `tests/` | Tests automatiques (`python3 -m unittest discover -s tests`) |
