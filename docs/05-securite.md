# 5. Sécurité et audit

Ce document inventorie tout ce qui touche à la sécurité, pour qu'un relecteur puisse vérifier le code point par point. Pour vérifier un Pi réel : `bash audit.sh` (lecture seule).

## 5.1 Inventaire

### Code exécuté en root

| Composant | Fichier | Pourquoi root | Commandes lancées |
| --- | --- | --- | --- |
| Surveillance HDMI | `admin/hdmi_watch.py` | Lancer l'interface sur la console | `python3 admin/admin.py` |
| Interface HDMI | `admin/admin.py`, `ui.py`, `terminal.py` | Affichage DRM et clavier evdev sans bureau, terminal root | voir `sysinfo.py`, `bash -l` |
| Appels système | `admin/sysinfo.py` | `nmcli`, `systemctl` | `nmcli` (device, connection, wifi), `systemctl is-active/restart/reboot/poweroff`, `journalctl -u santa-station`, `iw list`, `hostname -I` |
| Portail | `wifi_portal.py` | Port 80, `nmcli` | les fonctions de `sysinfo.py` pour le wifi et le point d'accès |

Toutes les commandes sont lancées **sans shell** (`subprocess.run([...])`, arguments en liste) : aucune injection n'est possible par un nom de réseau ou un réglage.

L'écran de démarrage (`boot_splash.py`, service `santa-splash`) tourne sous `pi`, pas en root : il n'écrit que sur le bus I2C.

Le code des **widgets** (`widgets/*.py`) s'exécute dans **3 processus** : `station.py` (`pi`), mais aussi `admin.py` et `wifi_portal.py` (root), qui les importent pour générer les formulaires et les aperçus. Ajouter un widget revient donc à ajouter du code exécuté en root : à relire comme tel.

### Ports ouverts

| Port | Service | Exposition |
| --- | --- | --- |
| 22/tcp | SSH (système) | Réseau local et point d'accès |
| 80/tcp | `wifi_portal.py` | Toutes les interfaces. Page protégée par code, sauf pour les clients du point d'accès (`10.42.0.x`) |
| 5353/udp | avahi (système) | `station.local` |
| 53, 67/udp | dnsmasq (NetworkManager) | **Seulement** pendant le point d'accès |

### Sites contactés

| Destination | Par | Données envoyées |
| --- | --- | --- |
| `www.yomoni.fr` (ou l'adresse réglée) | widget `trustpilot`, toutes les 6 h | Requête GET avec un User-Agent de navigateur, sans cookie |
| `query1.finance.yahoo.com` | widget `bourse`, une requête par indice et par heure | GET avec le symbole de l'indice (ex. `^FCHI`) et un User-Agent générique, sans cookie ni clé. Les symboles sont filtrés (`bourse.SYMBOL`) avant d'être placés dans l'adresse |
| `feeds.bloomberg.com`, puis `www.bloomberg.com` (redirection), ou le flux réglé | widget `actus`, une requête par heure, seulement s'il est dans le deck affiché | GET du flux RSS public avec un User-Agent générique, sans cookie ni clé. Seuls les titres et leurs dates sont gardés. Réponse bornée à 400 Ko ; un flux qui déclare des entités XML (`<!DOCTYPE`, `<!ENTITY`) est refusé |
| Dépôts apt Raspberry Pi OS / Debian | `install.sh` | Standard apt |

Aucune télémétrie, aucune autre destination. `station.py` ouvre une socket UDP vers `8.8.8.8` pour connaître l'IP locale, **sans envoyer de paquet** (`connect` sur UDP).

### Secrets

| Secret | Où | Protection |
| --- | --- | --- |
| Code d'accès = mot de passe du point d'accès | `config.json` (`general.hotspot_password`), `hotspot.json` | 600. 8 caractères tirés avec `secrets` parmi 31 symboles (environ 40 bits). Affiché sur l'OLED (écran « Réglages », désactivable) et dans F4 |
| Code d'accès personnalisé (facultatif) | `config.json` (`general.web_code`) | 600. S'il fait au moins 4 caractères, il **remplace** le code ci-dessus pour la page web sur le réseau local (`core.access_code`). Le mot de passe WPA2 du point d'accès ne change pas. Modifiable depuis F3 et depuis la page web elle-même |
| Mots de passe wifi | NetworkManager (`/etc/NetworkManager/system-connections/`, root 600) | Jamais écrits par la station |
| Cookie de session web | navigateur | `sha256("santa:" + code)[:32]`, `HttpOnly`, `SameSite=Lax`, 30 jours. Changer le code invalide tous les cookies |

`config.json` n'est pas dans le dépôt (`.gitignore`) : `install.sh` le crée vide sur le Pi. Ne jamais le committer ni le copier d'une machine à l'autre.

## 5.2 Modèle de menace

| Qui | Peut | Ne peut pas |
| --- | --- | --- |
| Passant devant la station | Lire l'OLED, y compris le code d'accès si l'écran « Réglages » est actif | Rien d'autre sans réseau |
| Personne sur le même réseau, sans code | Voir la page de connexion, tenter 10 codes toutes les 5 min, tenter SSH | Lire ou modifier les réglages |
| Personne avec le code | Changer le wifi, les réglages, les decks et les réglages des widgets (et donc les adresses contactées par la station) | Terminal, redémarrage, lecture de fichiers |
| Personne avec le Pi en main (écran + clavier) | **Tout** (terminal root, par conception) | - |

## 5.3 Limites connues (choix assumés)

1. **HTTP sans chiffrement** sur le réseau local : le code et les réglages circulent en clair. Un certificat auto-signé ferait apparaître un avertissement sur les téléphones.
2. **Mots de passe wifi dans la ligne de commande** de `nmcli` (`device wifi connect ... password ...`) : brièvement visibles dans `ps` par les autres utilisateurs du Pi. Le Pi n'a qu'un utilisateur.
3. **Terminal root sans mot de passe** sur l'interface HDMI : demandé explicitement. L'accès physique suffit.
4. **Adresses réglables** : une personne qui a le code peut faire contacter par la station n'importe quelle adresse (champ `url` de Trustpilot ou d'Actualités, en `http(s)` seulement). Seuls une note ou des titres sont extraits ; les titres s'affichent sur l'OLED et le tableau de bord, échappés sur la page web.
5. **Lecture de la note Trustpilot sur la page d'accueil de yomoni.fr** : c'est la note que le site affiche, elle peut avoir un peu de retard sur Trustpilot, et la lecture peut casser si le site change ses données schema.org. Le widget garde alors la dernière note et affiche l'erreur.
6. **Recherche wifi déclenchée depuis la page** (`POST /scan`) : réservée aux personnes authentifiées, limitée à une recherche toutes les 10 s, lancée sans argument venant de la requête (`nmcli device wifi list --rescan yes`). Les noms de réseaux, choisis par des tiers, sont échappés avant affichage (`esc()`).
7. **Decks envoyés par la page** (`POST /decks`) : réservé aux personnes authentifiées, corps borné comme les autres requêtes, contenu validé par `core.clean_decks` (identifiants en `[a-z0-9_-]`, widgets connus seulement, 12 decks de 40 widgets au plus, noms de 30 caractères). Les noms de decks sont affichés avec `textContent` et le JSON inséré dans la page est échappé (`<` devient `\u003c`).
8. **Démos des widgets** (`GET /demo/<widget>.gif`) : réservées aux personnes authentifiées ; seul l'identifiant d'un widget chargé est accepté (aucun chemin de fichier) ; le calcul est borné (110 images, une démo à la fois) pour ne pas saturer le Pi 1, et le résultat est gardé en mémoire (une image par widget).
9. **Photos du making-of** (`GET /montage/<n>.jpg`) : réservées aux personnes authentifiées ; seul un numéro d'étape est accepté, jamais un chemin. Les photos ont été ré-encodées : elles ne portent plus de métadonnées (lieu, appareil).
10. **SSH par mot de passe** si choisi dans Imager : préférer une clé.
11. **Code d'accès personnalisé court** (`general.web_code`, par exemple `0000`) : la limite de 10 essais par 5 minutes laisse environ 2 900 essais par jour, donc un code à 4 chiffres se devine en quelques jours depuis le réseau local, et il donne accès aux réglages (dont le choix du wifi). À réserver à un réseau de confiance ; vider le réglage pour revenir au code à 8 caractères.
12. **Carte SD non chiffrée** : qui retire la carte et la lit sur un autre ordinateur a tout, quels que soient les droits des fichiers (`config.json`, `hotspot.json`, mots de passe wifi enregistrés par NetworkManager, clés SSH). Le chiffrer coûterait trop cher à un Pi 1 qui doit démarrer seul. Conséquence : la station ne doit contenir **aucun jeton d'accès personnel** (clé d'API d'un compte, mot de passe de messagerie ou d'agenda) ; les widgets n'affichent que des données publiques. Le guide utilisateur le rappelle (« Sécurisée, pas inviolable »).

## 5.4 Liste de contrôle pour un audit

- [ ] `bash audit.sh` : services, processus, ports, fichiers modifiés, droits en 600, version du code
- [ ] `git status` sur le Pi : aucun fichier de code modifié localement
- [ ] Relire `install.sh` avec [l'installation](01-installation-os.md) : chaque ligne y est expliquée
- [ ] Relire `admin/sysinfo.py` : seul fichier qui lance des commandes système
- [ ] Relire `wifi_portal.py`, `Handler` : seul code exposé au réseau
- [ ] Relire chaque fichier de `widgets/` : exécuté y compris en root
- [ ] `python3 -m unittest discover -s tests` : tests de la page web (code obligatoire, échappement HTML), des widgets et de la configuration (droits 600)
