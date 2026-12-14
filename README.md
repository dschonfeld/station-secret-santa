# station-secret-santa

Un Raspberry Pi 1 et un petit écran OLED, offerts en Secret Santa. La station affiche en boucle des **widgets** : note Trustpilot, cours de bourse, actualités, date et jours spéciaux, blague du jour, et des animations (intro de Noël, chat volant, typographie animée). Les widgets se rangent dans des **decks**, composés par glisser-déposer depuis un téléphone.

| Intro de Noël | Cours de bourse | Compteur d'avis |
| --- | --- | --- |
| ![Intro de Noël](docs/guide/img/oled-noel.gif) | ![Cours de bourse](docs/guide/img/oled-bourse.gif) | ![Compteur d'avis](docs/guide/img/oled-compteur.gif) |

**Pour l'utiliser** : le [guide utilisateur illustré](docs/guide/index.html) (à ouvrir dans un navigateur) présente la mise en route, la page de réglages, chaque widget et chaque transition. Il existe aussi en PDF : [A4](docs/guide/guide-station-secret-santa.pdf), [A5](docs/guide/guide-station-secret-santa-a5.pdf) et [livret A5 à imprimer sur des feuilles A4](docs/guide/guide-station-secret-santa-livret.pdf) (recto verso, retournement sur le bord court, plier et agrafer).

Le projet est conçu pour être **entièrement auditable** :

- uniquement des paquets officiels (apt), aucun `pip` ;
- chaque modification du système est documentée et réversible (`uninstall.sh`) ;
- un script d'audit en lecture seule (`audit.sh`) ;
- des tests automatiques.

## Vocabulaire

| Terme | Sens |
| --- | --- |
| Widget | Une chose que l'écran sait afficher (une source de données ou une animation). Un fichier `widgets/*.py` par widget |
| Deck | Une boucle de widgets, dans un ordre choisi. Un seul deck est affiché à la fois |
| Transition | L'effet joué entre deux écrans d'un deck : neige, translation, fondu, télé qu'on éteint |

## Les trois interfaces

| | Écran OLED | Interface HDMI | Page web |
| --- | --- | --- | --- |
| Usage | Affichage permanent | Administration complète, branchée à la demande | Wifi, réglages, widgets et decks depuis un téléphone |
| Accès | Aucun | Écran + clavier, sans mot de passe | Point d'accès `Station-Santa`, ou réseau local + code d'accès |
| Détails | [3.1](docs/03-interfaces.md#31-écran-oled-096-ssd1306-128x64-i2c-0x3c) | [3.2](docs/03-interfaces.md#32-interface-hdmi-pygame-1280x720-clavier) | [3.3](docs/03-interfaces.md#33-page-web-téléphone) |

| Tableau de bord HDMI | Réglages HDMI |
| --- | --- |
| ![Tableau de bord](docs/guide/img/hdmi-tableau-de-bord.png) | ![Réglages](docs/guide/img/hdmi-reglages.png) |

| Page web : réglages | Page web : decks |
| --- | --- |
| <img src="docs/guide/img/web-reglages.png" alt="Onglet Réglages" width="300"> | <img src="docs/guide/img/web-decks.png" alt="Onglet Decks" width="300"> |

## Architecture en bref

Quatre services systemd qui ne communiquent que par des fichiers :

| Service | Utilisateur | Programme | Rôle |
| --- | --- | --- | --- |
| `santa-splash` | `pi` | `boot_splash.py` | Écran « Démarrage », dès les premières secondes du système |
| `santa-station` | `pi` | `station.py` | Écran OLED, mise à jour des données |
| `santa-admin` | root | `admin/hdmi_watch.py` → `admin/admin.py` | Interface HDMI quand un écran est branché |
| `santa-portal` | root | `wifi_portal.py` | Point d'accès wifi de secours + page web (port 80) |

Chaque widget est un fichier `widgets/*.py`, chargé automatiquement dans les trois interfaces.

## Installation

Raspberry Pi OS Lite 32 bits (Debian 13), utilisateur `pi`, nom d'hôte `station`, clavier `fr`. Détail de chaque étape : [docs/01-installation-os.md](docs/01-installation-os.md).

```bash
cd ~/station-secret-santa && bash install.sh && sudo reboot
```

Matériel : Raspberry Pi 1 modèle B, OLED 0,96" SSD1306 I2C (broches 1, 3, 5, 9), dongle wifi USB (de préférence compatible avec le mode point d'accès), carte SD de 4 Go minimum.

## Ce rêve a un prix

Tous les composants sont réutilisés, achetés d'occasion.

| Poste | Montant |
| --- | ---: |
| Raspberry Pi | ~7 € |
| Écran OLED | ~2 € |
| Dongle wifi | ~2 € |
| Divers (SD, câbles, platoque) | 1 € |
| **Total** | **12 €** |

## Documentation

| Document | Contenu |
| --- | --- |
| [Guide utilisateur](docs/guide/index.html) | Mise en route, page web, widgets, decks, transitions, dépannage, avec captures |
| [01 Installation](docs/01-installation-os.md) | OS, Imager, et chaque modification faite par `install.sh` |
| [02 Architecture](docs/02-architecture.md) | Processus, utilisateurs, fichiers de données, délais, démarrage |
| [03 Interfaces](docs/03-interfaces.md) | OLED, HDMI (pages et touches), page web (onglets, points d'entrée) |
| [04 Widgets](docs/04-widgets.md) | Interface d'un widget, types de réglages, écrans animés, ajouter un widget |
| [05 Sécurité et audit](docs/05-securite.md) | Code root, ports, sites contactés, secrets, menaces, limites, liste de contrôle |
| [CLAUDE.md](CLAUDE.md) | Règles pour modifier le code (humains et agents IA) |

## Tester sans le matériel

```bash
python3 -m unittest discover -s tests                              # tests automatiques
python3 station.py --preview                                       # écrans OLED en PNG et GIF dans preview/
SANTA_FAKE=1 SANTA_WINDOW=1280x720 python3 admin/admin.py          # interface HDMI en fenêtre, données de démo
SANTA_FAKE=1 SANTA_PORTAL_PORT=8099 python3 wifi_portal.py         # page web sur http://localhost:8099
```

Dépendances sur PC : `python3-pil`, `python3-requests` ; `pygame` et `pyte` pour l'interface HDMI.

## Sur le Pi

```bash
bash audit.sh                                      # état complet, lecture seule
journalctl -u santa-station -f                     # journal de l'OLED (idem santa-admin, santa-portal)
sudo systemctl restart santa-station santa-admin santa-portal
bash uninstall.sh                                  # tout annuler
```
