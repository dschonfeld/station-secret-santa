# 3. Les trois interfaces

| Interface | Pour qui | Accès | Peut modifier |
| --- | --- | --- | --- |
| Écran OLED | Tout le monde | Aucun : affichage seul | Rien |
| Interface HDMI | Quelqu'un qui a le Pi en main (écran + clavier) | Physique, sans mot de passe | Tout, y compris un terminal root |
| Page web | Un téléphone ou un ordinateur | Point d'accès de la station (mot de passe WPA2), ou réseau local + code d'accès (celui du point d'accès, ou `general.web_code` s'il est réglé) | Wifi, réglages généraux, réglages des widgets et decks uniquement |

## 3.1 Écran OLED (0,96", SSD1306, 128x64, I2C 0x3C)

Code : `station.py`, `oledlib.py` et la méthode `screens()` de chaque widget.

L'écran affiche en boucle les widgets du **deck** affiché, dans l'ordre du deck (un widget peut y figurer plusieurs fois) : un écran toutes les 8 s, les écrans animés ayant leur propre durée. Les decks se composent sur la page web (onglet Decks) ; un deck vide affiche « deck vide ». Seuls les widgets du deck affiché sont téléchargés.

Widgets fournis (la colonne « Ordre » est leur rang dans les listes et dans le premier deck) :

| Ordre | Widget | Écrans |
| --- | --- | --- |
| 1 | Intro de Noël | **Animé, 11 s.** Le traîneau traverse la nuit et lâche un cadeau dans la cheminée, puis le sapin pousse, son étoile s'allume (dans le bandeau du haut) et le message s'écrit. En décembre seulement (réglage `toujours` pour toute l'année). À placer en tête de deck |
| 10 | Trustpilot | Note, étoiles carrées, nombre d'avis, **tendance** (voir ci-dessous). « ! » si la donnée a plus de 24 h |
| 25 | Bourse | **Animé, 4 s par indice.** Nom et variation du jour (▲ ou ▼) dans le bandeau, cours en grand, courbe de la séance du jour qui se trace (un point par quart d'heure), avec l'heure d'ouverture à gauche et l'heure du dernier cours à droite (précédée du jour si la séance n'est pas celle d'aujourd'hui : « ven. 22:00 »). « en attente... » tant qu'aucun cours n'est arrivé |
| 27 | Actualités | Un écran par titre (3 par défaut, 8 au plus) : la source et l'heure de publication dans le bandeau (« Bloomberg 20:48 », ou « mar. 22:08 » si ce n'est pas aujourd'hui), le titre en gros (police de 24), qui défile lentement de droite à gauche comme sur le bandeau d'une chaîne d'info (un titre court reste fixe). Titres en anglais avec le flux par défaut. Hors du premier deck : à ajouter dans l'onglet Decks |
| 30 | Calendrier | Horloge et ligne contextuelle ; J-x avant Noël (du 1er au 24 décembre) ; anniversaire (à 30 jours ou moins) ; dates perso (à 7 jours ou moins) ; fêtes du jour ; message libre ; surprises |
| 35 | Chat volant | **Animé, 9 s.** Un chat souriant, dont le corps est le logo Yomoni (le « y » rayé du favicon), traverse l'écran avec sa traînée, sur fond d'étoiles filantes ; message défilant dans le bandeau ; bonnet en décembre |
| 40 | Blague | **Animé.** Question, puis chute, en gros (police de 24), qui défilent lentement de droite à gauche |
| 41 | Mot à mot | **Animé.** Une phrase affichée un mot à la fois, en très gros ; les entrées alternent (zoom, glissement, chute avec rebond, claquement) ; le dernier mot en négatif. 16 mots au plus |
| 42 | Compteur d'avis | **Animé, 8 s.** Le nombre d'avis Trustpilot défile comme un compteur mécanique (les colonnes s'arrêtent de gauche à droite), le libellé monte, puis les étoiles tombent une à une. Rien tant que le nombre n'est pas connu |
| 43 | Machine à écrire | **Animé.** Un texte se tape lettre par lettre avec un curseur, reste 2,4 s, puis s'efface. Plusieurs textes : un par passage. 4 lignes au plus |
| 44 | Panneau d'aéroport | **Animé.** 3 lignes de 10 palettes : les lettres tournent, puis se figent de gauche à droite sur le message (majuscules, 30 caractères au plus). Plusieurs messages : un par passage |
| 45 | Vague | **Animé, 7 s.** Les lettres d'un mot tombent une à une, ondulent comme une vague, puis s'alignent |
| 46 | Compte à rebours | **Animé, 6,5 s.** « J-16 » : le nombre tombe, rebondit, et chaque impact fait trembler le texte autour. Date (JJ/MM) et nom réglables ; le jour J : « C'est Noël ! » sous la neige |
| 50 | Plasma | **Animé, 10 s.** Des bandes noires et blanches qui ondulent et se mélangent (deux champs de sinus précalculés, additionnés et seuillés). Réglage : largeur des bandes |
| 51 | Tunnel | **Animé, 10 s.** Un damier qui file vers le fond en tournant ; le bout du tunnel se déplace. Réglage : vitesse (1 à 5) |
| 52 | Hyperespace | **Animé, 10 s.** 110 étoiles foncent vers l'écran ; les plus proches laissent une traînée ; coup d'accélérateur à chaque temps. Réglage : tempo (BPM) |
| 53 | Égaliseur | **Animé, 10 s.** 16 barres en segments, avec plafonds qui retombent : basses sur chaque temps, aigus entre les temps. Pas de micro : la musique est simulée au tempo réglé (BPM) |
| 90 | Signature | **Animé, 7 s.** « Made with ♥ by David / for Gauthier / Secret Santa » : le cœur bat, le prénom du destinataire tombe en très gros, rebondit et se souligne, « Secret Santa » et le Père Noël (dessiné en pixels) arrivent par la droite. Prénoms réglables (prénom vide : « for you ») |
| fin | Système | « Réglages » : adresse de la page web et code d'accès (désactivable : `general.web_screen`) |

Les widgets Actualités, Signature et de typographie animée (41 à 46) ne font pas partie du premier deck : ils s'ajoutent dans l'onglet Decks de la page web. Les widgets 50 à 53 forment le deck **Dancefloor**, fourni avec la station (sans transition, pour un enchaînement continu).

**Tendance des notes.** Dans le bandeau, à droite : ▲ ou ▼ et l'écart de la note sur les 30 derniers jours au plus (« = » si elle n'a pas bougé). En bas à droite : les avis gagnés sur la même période (« +38 en 12 j »). Rien ne s'affiche tant que l'historique couvre moins d'un jour. La carte HDMI affiche les mêmes tendances en clair, sous la courbe.

**Transitions.** Chaque deck a sa transition, jouée entre deux écrans (page web, onglet Decks, ou bouton « Transition » de F3) :

| Transition | Durée | Effet |
| --- | --- | --- |
| Chute de neige (par défaut) | 2 s | Un front de neige descend et découvre l'écran suivant, avec flocons, sapins et cadeaux |
| Translation vers le haut, le bas, la gauche ou la droite | 0,7 s | L'écran suivant pousse le précédent hors de l'écran |
| Fondu | 1 s | Les points de l'écran suivant apparaissent peu à peu, en trame (l'OLED n'a que deux couleurs) |
| Télé qu'on éteint | 1,2 s | L'image s'écrase en une ligne, puis en un point qui s'éteint ; l'écran suivant s'allume à l'envers |
| Au hasard | - | Une des transitions ci-dessus, tirée au sort à chaque écran |
| Aucune | 0 s | Changement d'écran direct |

**Fluidité.** Les animations visent 10 à 15 images par seconde. Elles sont calculées à partir du temps réel : si le Pi 1 ne suit pas, des images sautent mais la durée ne change pas. `oledlib.SSD1306.show` n'envoie que les bandes de 8 lignes qui ont changé.

Écrans système prioritaires :

- **Démarrage** (« Je me réveille ») : image fixe envoyée par `boot_splash.py` avant le lancement de la station ; elle reste jusqu'au premier écran de la station.
- **Démarrage** (« Je cherche le wifi ») : ajouté en tête de boucle tant qu'il n'y a pas de réseau, pendant les 240 premières secondes après la mise sous tension.
- **Pas de réseau** : ajouté en tête de boucle, passé ce délai.
- **Point d'accès actif** : **remplace** tout le deck par les instructions (nom du réseau, mot de passe, adresse `http://10.42.0.1`).
- **Widget en erreur d'affichage** : un écran « Erreur » à la place des siens. Les autres widgets continuent.

L'écran s'éteint la nuit (`general.night_off`, `22-7` par défaut). Contraste : `general.contrast` (120/255 pour ménager l'OLED).

## 3.2 Interface HDMI (pygame, 1280x720, clavier)

Code : `admin/`. Elle démarre quand un écran est branché, s'arrête quand on le débranche, et redémarre seule si elle plante.

| Touche | Page | Contenu | Actions |
| --- | --- | --- | --- |
| F1 | Tableau de bord | Une carte par widget du deck affiché (note, étoiles, courbe d'historique, dernière erreur), wifi, IP, température, RAM, état de la station, aperçu OLED en direct | R : actualiser les données |
| F2 | Wifi | Connexion actuelle, réseaux enregistrés, recherche | Se connecter (réseau caché compris), oublier un réseau, ouvrir ou fermer le point d'accès |
| F3 | Réglages | Une section « Général » + une par widget, formulaire généré depuis les `settings` du widget, aperçu OLED du widget | Enregistrer (Ctrl+S), Tester maintenant (appelle `fetch()`), Recharger les widgets. Section Général : boutons « Deck affiché » (Entrée : deck suivant) et « Transition » (Entrée : transition suivante du deck affiché). Un ✓ marque les widgets du deck affiché. Les decks se composent sur la page web |
| F4 | Système | Modèle, OS, noyau, température, RAM, carte SD, adresse de la page web et code d'accès, journal de la station, widgets en erreur | Actualiser, redémarrer la station, redémarrer ou éteindre le Pi (deux appuis), quitter |
| F5 | Terminal | Shell root `bash -l` (TERM=linux, couleurs, historique Maj+PgPréc) | Tout |
| F6 | Making-of | Le montage de la station en 6 étapes : photo dans un cadre penché (`montage/*.jpg`, 840x630, préparée une fois puis gardée en mémoire), date, titre, récit, frise des étapes. ← → pour changer d'étape, Début/Fin, Espace pour le diaporama (7 s par étape) | Rien |

Le pied de page affiche l'aide de la page à gauche et, à droite, la signature « Made with ♥ by David for Gauthier's Secret Santa » suivie d'un Père Noël dessiné, avec les prénoms réglés dans le widget Signature (le prénom du destinataire est plus gros et plus clair). Si les onglets ne tiennent pas entre le titre et l'heure, leurs marges se réduisent.

La page web se termine par la même signature « Made with ♥ by David for Gauthier's Secret Santa », prénom en gras.

Navigation : Tab ou flèches pour changer de champ, Entrée pour valider, Ctrl+V pour afficher un mot de passe, Ctrl+U pour vider un champ. Les touches F1 à F5 sont toujours réservées à la navigation, même dans le terminal. La souris fonctionne aussi (le Pi 1 n'a que 2 ports USB, il faut un hub).

Console de secours : Ctrl+Alt+F2.

## 3.3 Page web (téléphone)

Code : `wifi_portal.py`. Un seul serveur HTTP, sur le port 80 de toutes les interfaces, avec deux modes d'accès :

| Mode | Quand | Accès | Comportement |
| --- | --- | --- | --- |
| Point d'accès | Aucun wifi depuis 2 min, ou ouvert depuis F2 | Réseau `Station-Santa` (WPA2, mot de passe sur l'OLED) ; client en `10.42.0.x` | Pas de code demandé. Toute adresse est redirigée vers `http://10.42.0.1/` (portail captif, la page s'ouvre seule) |
| Réseau local | La station est connectée | `http://<IP affichée sur l'OLED>/` | Code d'accès demandé une fois (cookie de 30 jours) |

Points d'entrée :

| Méthode et chemin | Authentification | Effet |
| --- | --- | --- |
| `GET /` | oui | Page à quatre onglets (voir ci-dessous) |
| `POST /login` (`code`) | non | Vérifie le code ; pose le cookie `santa`. 10 échecs en 5 min bloquent l'accès, 1 s d'attente par échec |
| `POST /logout` | non | Efface le cookie |
| `GET /nets` | oui | JSON `{"scanning": bool, "html": "..."}` : la liste des réseaux wifi détectés, pour actualiser la page sans la recharger |
| `GET /demo/<widget>.gif` | oui | Démo d'un widget : GIF animé 128x64 de ses écrans OLED (blanc sur noir, comme l'écran), avec ses réglages enregistrés et ses dernières données. 14 s et 110 images au plus, 8 images par seconde ; calculé à la demande, une démo à la fois, puis gardé en mémoire tant que rien ne change. 404 pour un widget inconnu |
| `GET /montage/<n>.jpg` | oui | Photo de l'étape n du making-of (`montage/`), n de 1 au nombre d'étapes ; 404 sinon |
| `POST /scan` | oui | Relance la recherche des réseaux en arrière-plan (`Portal.rescan`), au plus une toutes les 10 s. Sans effet quand le point d'accès est ouvert (antenne occupée) |
| `POST /settings` | oui | Enregistre les champs envoyés (`section::clé`) dans `config.json` ; le champ `tab` rouvre la page sur le bon onglet |
| `POST /decks` (`data`) | oui | Enregistre tous les decks et le deck affiché : `data` est un JSON `{"decks": [...], "active": "id"}`, validé par `core.clean_decks` (widgets inconnus refusés, tailles bornées, au moins un deck). Réponse JSON `{"ok": true, "decks", "active"}` ou `{"ok": false, "error"}` (400) |
| `POST /wifi` (`ssid` ou `ssid_other`, `password`) | oui | Coupe le point d'accès et tente la connexion. En cas d'échec depuis le point d'accès, celui-ci revient |
| toute autre adresse | - | Redirection vers `/` |

Onglets de la page (adresses `#reglages`, `#widgets`, `#decks`) :

| Onglet | Contenu |
| --- | --- |
| Réglages | Choix du wifi dans la liste des réseaux détectés, puis réglages généraux |
| Widgets | Pour chaque widget : une pastille « dans le deck affiché » ou « hors du deck », une **démo animée** de ce qu'il affiche sur l'écran (chargée quand on déplie le widget, mise à jour après un enregistrement), puis ses réglages |
| Decks | Liste des decks (point vert = deck affiché), nouveau, renommer, dupliquer, supprimer (deux appuis), « Afficher ce deck », choix de la transition entre les écrans. Boucle du deck : glisser les lignes par leur poignée (souris ou doigt) ou boutons ↑ ↓ ✕ ; widgets disponibles : les glisser dans la boucle ou toucher +. Chaque changement est enregistré tout de suite |
| Making-of | Le montage de la station : pour chaque étape (module `montage.py`), la date, le titre, la photo dans un cadre penché et le récit. Aucun réglage |

Sans JavaScript, les trois parties s'affichent l'une sous l'autre ; seule la composition des decks en a besoin.

**Choix du wifi.** La page liste les réseaux détectés (barres de signal, cadenas et type de sécurité, badge « connectée » sur le réseau actuel) : on touche un réseau, on tape son mot de passe (champ masqué pour un réseau ouvert, bouton « Voir »), on valide. « Mon réseau n'est pas dans la liste » permet de taper le nom d'un réseau caché. Sur le réseau local, la liste est relevée à l'ouverture de la page (si elle a plus de 60 s) et avec le bouton « Actualiser ». En point d'accès, c'est la liste relevée juste avant son ouverture. Sans JavaScript, la page fonctionne aussi (« Actualiser » la recharge).

La page web ne donne accès **ni** au terminal, **ni** au redémarrage, **ni** aux fichiers. Toutes les valeurs affichées sont échappées (HTML).

<details>
<summary>Surprises cachées (spoiler)</summary>

Code : `widgets/calendrier.py` (`surprises()`) et `admin/admin.py` (`KONAMI`). Désactivables : réglage « Surprises cachées » du widget calendrier.

- 1er avril : un faux écran Trustpilot à 6,0/5, puis « Poisson d'avril ».
- 14 mars : « Rendement du jour : 3,14 % ».
- Vendredi 13 : conseil de diversification.
- 24 décembre après 20 h : message du Père Noël.
- 13:37, 11:11 et 22:22 : ligne spéciale sous l'horloge.
- 1 chance sur 60 à chaque tour : un compliment pour l'heureux élu (réglage « Prénom »).
- Code Konami (↑ ↑ ↓ ↓ ← → ← → B A) sur le tableau de bord HDMI : étoiles à l'écran et « mode taureau » sur l'OLED pendant 2 min.

</details>
