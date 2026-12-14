# 1. Installation, de la carte SD vierge à la station qui tourne

Ce document décrit **chaque** modification faite au système. Tout ce que fait `install.sh` est listé ici, et `uninstall.sh` l'annule. Pour vérifier l'état réel d'un Pi : `bash audit.sh`.

## 1.1 Système d'exploitation

| Élément | Valeur | Pourquoi |
| --- | --- | --- |
| Image | Raspberry Pi OS **Lite (32-bit)**, Debian 13 « trixie » | Seule image officielle encore compatible ARMv6 (Pi 1). Pas de bureau : RAM de 256/512 Mo |
| Outil | [Raspberry Pi Imager](https://www.raspberrypi.com/software/) | Écrit l'image et pré-configure le système |
| Carte | 4 Go minimum | L'image occupe 2,7 Go, les paquets de la station environ 250 Mo |

Personnalisation dans Imager (écran « Modifier les réglages ») :

| Réglage | Valeur attendue | Utilisé par |
| --- | --- | --- |
| Nom d'hôte | `station` | `station.local` (mDNS) |
| Utilisateur | `gauthier` (le destinataire ; `pi` dans les exemples génériques) | `santa-station.service` tourne sous cet utilisateur : `install.sh` remplace `User=pi` par l'utilisateur qui le lance. Le mot de passe initial est remis sur papier avec le livret ; le changer avec `passwd` à la première connexion |
| Wifi | SSID + mot de passe + pays `FR` | Premier accès réseau. Le pays est obligatoire pour le mode point d'accès |
| Fuseau / clavier | `Europe/Paris` / `fr` | Heure de l'OLED ; disposition AZERTY dans l'interface HDMI et le terminal |
| SSH | Activé. Une clé publique est préférable à un mot de passe (voir [sécurité](05-securite.md)) | Installation et maintenance à distance |

Si le paquet `rpi-imager` de la distribution du PC ne se lance pas (par exemple `version 'Qt_6.12' not found` sur une distribution en mise à jour continue qui n'est pas à jour), utiliser l'AppImage officielle, qui embarque ses bibliothèques :

```bash
curl -L -o ~/rpi-imager.AppImage https://downloads.raspberrypi.com/imager/imager_latest_amd64.AppImage
chmod +x ~/rpi-imager.AppImage && ~/rpi-imager.AppImage
```

Premier démarrage : 5 à 10 minutes sur un Pi 1 (agrandissement de la partition, génération des clés SSH). Une fois la station installée, un démarrage ordinaire affiche « Démarrage » sur l'OLED au bout d'une bonne minute, les widgets vers 2 minutes ; le réseau arrive vers 4 à 5 minutes (voir [architecture](02-architecture.md), 2.5).

### Retrouver le Pi sur le réseau

Le Pi 1 n'a pas de wifi intégré : le dongle doit être branché dès le premier démarrage. La LED verte ACT clignote irrégulièrement quand le système lit la carte.

| Symptôme | Cause | Solution |
| --- | --- | --- |
| `station.local` ne répond pas, alors que le Pi est allumé | Le PC ne résout pas les noms mDNS (sous Linux : service `avahi-daemon` arrêté) | `sudo systemctl enable --now avahi-daemon`, ou utiliser l'adresse IP |
| Adresse IP inconnue | - | La lire dans la liste des appareils de la box, ou chercher sur le réseau la machine qui répond en SSH avec une bannière `Debian` |
| Nom d'hôte ou utilisateur différents de `station` / `pi` | Autres valeurs saisies dans Imager | Remplacer partout : `ssh <utilisateur>@<nom d'hôte>.local`. `install.sh` s'adapte à l'utilisateur |
| `REMOTE HOST IDENTIFICATION HAS CHANGED` à la connexion SSH | L'adresse IP a déjà servi à une autre machine, connue du PC | Vérifier que l'adresse est bien celle du Pi, puis `ssh-keygen -R <adresse IP>` |
| Le Pi n'apparaît jamais | Wifi mal saisi dans Imager, pays `FR` manquant, dongle non reconnu | Brancher un écran HDMI et un clavier (`nmcli device`), ou un câble Ethernet le temps de corriger |

## 1.2 Récupérer le code

```bash
# Depuis le PC (archive ou clone du dépôt), vers le Pi :
scp -r station-secret-santa pi@station.local:~
# ou, sur le Pi, avec un jeton GitHub (dépôt privé) :
git clone https://github.com/dschonfeld/station-secret-santa.git
```

`scp -r` copie tout le dossier, y compris `.git` et les fichiers non suivis. Pour n'envoyer que le code : `rsync -a --exclude .git --exclude __pycache__ station-secret-santa/ pi@station.local:station-secret-santa/`, après avoir vérifié avec `git status` qu'aucun fichier personnel ne traîne dans le dossier.

Le code s'exécute **depuis ce dossier** (`/home/pi/station-secret-santa`). Rien n'est copié ailleurs, sauf les 3 fichiers de service systemd.

## 1.3 Ce que fait `install.sh`, étape par étape

Lancement : `cd ~/station-secret-santa && bash install.sh` (en tant que `pi`, `sudo` est demandé quand nécessaire).

Si `sudo` demande un mot de passe sur le Pi, lancer le script depuis un terminal interactif, par exemple depuis le PC :

```bash
ssh -t pi@station.local 'cd ~/station-secret-santa && bash install.sh'
```

Le mot de passe est demandé au début, et peut l'être une seconde fois après l'étape 1 : l'autorisation `sudo` expire au bout de 15 minutes, et l'installation des paquets dure plus longtemps sur un Pi 1. Le script attend alors la saisie ; ne pas fermer le terminal avant « Installation terminée ».

### Étape 1 : paquets apt

Aucun `pip`, aucun téléchargement hors des dépôts officiels Raspberry Pi OS / Debian. Option `--no-install-recommends`, puis `apt-get clean`.

| Paquet | Utilisé par | Rôle |
| --- | --- | --- |
| `python3-pil` | OLED, aperçus | Dessin des écrans 128x64 |
| `python3-requests` | widgets Trustpilot, bourse et actualités | Requêtes HTTPS |
| `python3-smbus`, `i2c-tools` | OLED | Bus I2C ; `i2cdetect` pour le diagnostic |
| `fonts-dejavu-core` | OLED, HDMI | Polices |
| `python3-pygame` | interface HDMI | Affichage plein écran sans bureau (SDL2, pilote `kmsdrm`) |
| `python3-pyte` | terminal F5 | Émulation VT100 |
| `libgbm1 libegl1 libgles2 libgl1-mesa-dri` | interface HDMI | Requis par SDL2 `kmsdrm` (GPU VideoCore IV via le pilote `vc4`) |
| `dnsmasq-base` | point d'accès | DHCP/DNS du point d'accès (lancé par NetworkManager) |
| `iw` | point d'accès | Vérifier que le dongle sait faire point d'accès |

### Étape 2 : I2C (écran OLED)

| Fichier | Modification | Annulation |
| --- | --- | --- |
| `/boot/firmware/config.txt` | `dtparam=i2c_arm=on` (ajouté par `raspi-config nonint do_i2c 0`) | `raspi-config nonint do_i2c 1` |
| `/etc/modules` | `i2c-dev` (ajouté par `raspi-config`) | idem |
| `/boot/firmware/config.txt` | `dtparam=i2c_arm_baudrate=400000` (rafraîchissement OLED plus rapide) | `uninstall.sh` |

### Étape 3 : résolution HDMI

| Fichier | Modification | Pourquoi |
| --- | --- | --- |
| `/boot/firmware/cmdline.txt` | ajout de `video=HDMI-A-1:1280x720@60` en fin de ligne | En 1080p, le rendu logiciel est trop lent sur un Pi 1 |

### Étape 4 : services et portail captif

| Fichier / action | Contenu |
| --- | --- |
| `/etc/NetworkManager/dnsmasq-shared.d/santa-captive.conf` | `address=/#/10.42.0.1`. Ne s'applique qu'aux connexions NetworkManager « partagées », c'est-à-dire au point d'accès : tout nom de domaine y pointe vers la station, ce qui ouvre la page sur les téléphones |
| `/etc/systemd/system/santa-splash.service` | copie de `santa-splash.service` (chemin et utilisateur adaptés) : écran de démarrage, lancé dès que le bus I2C existe |
| `/etc/systemd/system/santa-station.service` | copie de `santa-station.service` (chemin et utilisateur adaptés) |
| `/etc/systemd/system/santa-admin.service` | copie de `santa-admin.service` |
| `/etc/systemd/system/santa-portal.service` | copie de `santa-portal.service` |
| `systemctl disable getty@tty1` | La console texte n°1 est réservée à l'interface HDMI. La console de secours reste sur Ctrl+Alt+F2 |
| `systemctl enable` des 4 services | Démarrage automatique |
| `splash.bin` (`python3 boot_splash.py --build`) | Image de l'écran de démarrage, préparée d'avance : 1 octet d'adresse I2C puis 1024 octets. Refaite à chaque `install.sh` ; à refaire aussi si l'adresse I2C change |
| `config.json` créé vide s'il n'existe pas, puis `chmod 600` | Le fichier contient le code d'accès. Il n'est pas dans le dépôt : une mise à jour du code ne peut pas l'écraser |

### Étape 5 : vérification

`python3 station.py --test` (une récupération de chaque source), espace libre, support du mode point d'accès par le dongle.

## 1.4 Modifications faites plus tard, à l'exécution

| Quand | Par | Modification |
| --- | --- | --- |
| Premier démarrage du portail | `wifi_portal.py` | Génère le code d'accès (8 caractères) dans `config.json` |
| Ouverture du point d'accès | `wifi_portal.py` | Crée la connexion NetworkManager `SantaHotspot` (autoconnect désactivé) |
| Choix d'un wifi (HDMI ou page web) | `nmcli` | Crée une connexion NetworkManager classique, enregistrée dans `/etc/NetworkManager/system-connections/` |
| Enregistrement des réglages | HDMI, page web | Réécrit `config.json` (600, propriétaire `pi`) |

## 1.5 Mise à jour, désinstallation

```bash
cd ~/station-secret-santa && git pull          # ou recopier le dossier
sudo systemctl restart santa-station santa-admin santa-portal
bash uninstall.sh                         # annule 1.3 (sauf les paquets, dont la liste est affichée)
```
