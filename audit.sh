#!/bin/bash
# Audit de la station Secret Santa sur le Pi : ce qui est installé, ce qui tourne, ce qui écoute.
# Lecture seule : ce script ne modifie rien. Usage : bash audit.sh   (sudo recommandé pour voir les ports)
DIR="$(cd "$(dirname "$0")" && pwd)"
BOOT=/boot/firmware; [ -d "$BOOT" ] || BOOT=/boot
h() { echo; echo "=== $* ==="; }

h "Version du code"
if git -C "$DIR" rev-parse HEAD >/dev/null 2>&1; then
  git -C "$DIR" log -1 --format="commit %H (%cd)"
  git -C "$DIR" status --short | sed 's/^/  modifié localement : /'
else
  echo "pas un dépôt git : empreintes des fichiers de code"
  (cd "$DIR" && find . -name "*.py" -o -name "*.sh" -o -name "*.service" | sort | xargs sha256sum)
fi

h "Système"
cat /proc/device-tree/model 2>/dev/null | tr -d '\0'; echo
grep PRETTY_NAME /etc/os-release | cut -d= -f2
uname -r
df -h / | tail -1 | awk '{print "carte SD : " $3 " utilisés, " $4 " libres"}'

h "Services de la station (état / activé au démarrage)"
for s in santa-splash santa-station santa-admin santa-portal getty@tty1; do
  printf "%-16s %-10s %s\n" "$s" "$(systemctl is-active $s 2>/dev/null)" "$(systemctl is-enabled $s 2>/dev/null)"
done

h "Fichiers de service installés comparés au dépôt"
for s in santa-splash santa-station santa-admin santa-portal; do
  if [ -f /etc/systemd/system/$s.service ]; then
    diff <(sed "s#/home/pi/station-secret-santa#$DIR#g; s#^User=pi#User=$(stat -c %U "$DIR")#" "$DIR/$s.service") \
         /etc/systemd/system/$s.service >/dev/null && echo "$s : identique" || echo "$s : DIFFÉRENT du dépôt"
  else
    echo "$s : non installé"
  fi
done

h "Processus de la station"
ps -eo user,pid,ppid,rss,etime,args | awk 'NR==1 || /python3 .*(station|admin|hdmi_watch|wifi_portal)\.py/' | grep -v awk
echo "(le terminal F5 ajoute un « bash -l » root, enfant de admin.py, quand il a été ouvert)"

h "Ports en écoute (attendu : 22 ssh, 80 page web, 5353 mDNS)"
if command -v ss >/dev/null; then sudo -n ss -tulpn 2>/dev/null || ss -tuln; fi

h "Modifications système faites par install.sh"
grep -n "i2c_arm" "$BOOT/config.txt" 2>/dev/null || echo "I2C : non trouvé dans config.txt"
grep -o "video=HDMI-A-1[^ ]*" "$BOOT/cmdline.txt" 2>/dev/null || echo "résolution HDMI : non forcée"
cat /etc/NetworkManager/dnsmasq-shared.d/santa-captive.conf 2>/dev/null || echo "portail captif : non configuré"
nmcli -t -f NAME,TYPE,AUTOCONNECT connection show 2>/dev/null | sed 's/^/connexion NM : /'

h "Fichiers de données (config.json et hotspot.json doivent être en 600)"
for f in config.json hotspot.json cache.json history.csv; do
  [ -e "${SANTA_DATA_DIR:-$DIR}/$f" ] && stat -c "%A %U:%G %s o  %n" "${SANTA_DATA_DIR:-$DIR}/$f"
done

h "Sites contactés par les widgets actifs (sans les secrets)"
python3 - "$DIR" <<'PY'
import json, os, sys
p = os.path.join(os.environ.get("SANTA_DATA_DIR", sys.argv[1]), "config.json")
try:
    cfg = json.load(open(p))
except Exception as e:
    sys.exit("config illisible : %s (relancer avec sudo ?)" % e)
m = cfg.get("widgets") or cfg.get("modules") or {}
decks = cfg.get("decks") or []
shown = next((d for d in decks if d.get("id") == cfg.get("active_deck")), decks[0] if decks else None)
on = lambda k: k in shown.get("items", []) if shown else m.get(k, {}).get("enabled", True)   # widgets du deck affiché
if on("trustpilot"): print("trustpilot :", m.get("trustpilot", {}).get("url") or "www.yomoni.fr")
if on("bourse"): print("bourse     : query1.finance.yahoo.com")
if on("actus"): print("actus      :", m.get("actus", {}).get("url") or "feeds.bloomberg.com (redirigé vers www.bloomberg.com)")
print("les autres widgets : aucun appel réseau")
print("code d'accès présent :", "oui" if cfg.get("general", {}).get("hotspot_password") else "non")
PY

h "Paquets utilisés (versions)"
dpkg-query -W -f='${Package} ${Version}\n' python3 python3-pil python3-requests python3-smbus python3-pygame \
  python3-pyte i2c-tools fonts-dejavu-core dnsmasq-base iw network-manager 2>/dev/null

h "Dongle wifi"
lsusb 2>/dev/null | grep -iv "hub\|ethernet"
iw list 2>/dev/null | grep -A12 "Supported interface modes" | grep -q "\* AP" && echo "mode point d'accès : oui" || echo "mode point d'accès : non ou inconnu"
