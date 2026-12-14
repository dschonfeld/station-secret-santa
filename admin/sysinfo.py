"""Infos systeme et wifi (NetworkManager / nmcli) pour l'interface HDMI.

SANTA_FAKE=1 renvoie des donnees de demonstration (pour tester sur un PC).
"""
import os
import re
import shutil
import subprocess
import time

FAKE = os.environ.get("SANTA_FAKE") == "1"
HOTSPOT_CON = "SantaHotspot"


def run(cmd, timeout=20):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).strip()
    except FileNotFoundError:
        return 127, "commande introuvable : %s" % cmd[0]
    except subprocess.TimeoutExpired:
        return 124, "delai depasse"


def _split(line):
    """Decoupe une ligne nmcli -t (les ':' dans les valeurs sont echappes en '\\:')."""
    return [p.replace("\\:", ":").replace("\\\\", "\\") for p in re.split(r"(?<!\\):", line)]


def _read(path, default=""):
    try:
        with open(path) as f:
            return f.read().strip().strip("\x00")
    except OSError:
        return default


# ------------------------------------------------------------------ wifi
def wifi_status():
    if FAKE:
        return {"ssid": "Freebox-Maison", "signal": 72, "ip": "192.168.1.42", "state": "connecte", "device": "wlan0"}
    st = {"ssid": None, "signal": None, "ip": None, "state": "deconnecte", "device": None}
    rc, out = run(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device"])
    for line in out.splitlines():
        f = _split(line)
        if len(f) >= 4 and f[1] == "wifi":
            st["device"], st["state"] = f[0], f[2]
            if f[2] == "connected":
                st["state"], st["ssid"] = "connecte", f[3]
                if f[3] == HOTSPOT_CON:
                    st["state"], st["ssid"] = "point d'acces", "Point d'acces de la station"
            break
    rc, out = run(["nmcli", "-t", "-f", "IN-USE,SIGNAL", "device", "wifi", "list", "--rescan", "no"])
    for line in out.splitlines():
        f = _split(line)
        if f and f[0] == "*":
            st["signal"] = int(f[1]) if f[1].isdigit() else None
    st["ip"] = local_ip()
    return st


def wifi_scan():
    if FAKE:
        time.sleep(1)
        return [{"ssid": "Freebox-Maison", "signal": 72, "security": "WPA2", "in_use": True},
                {"ssid": "Wifi-Bureau", "signal": 64, "security": "WPA2 802.1X", "in_use": False},
                {"ssid": "Livebox-A1B2", "signal": 40, "security": "WPA2 WPA3", "in_use": False},
                {"ssid": "FreeWifi_secure", "signal": 22, "security": "", "in_use": False}]
    rc, out = run(["nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "device", "wifi", "list", "--rescan", "yes"], 40)
    if rc != 0:
        raise RuntimeError(out or "scan impossible")
    nets = {}
    for line in out.splitlines():
        f = _split(line)
        if len(f) < 4 or not f[1]:
            continue
        sig = int(f[2]) if f[2].isdigit() else 0
        n = {"ssid": f[1], "signal": sig, "security": f[3], "in_use": f[0] == "*"}
        if f[1] not in nets or nets[f[1]]["signal"] < sig:
            nets[f[1]] = n
    return sorted(nets.values(), key=lambda n: (-n["in_use"], -n["signal"]))


def wifi_connect(ssid, password):
    if FAKE:
        time.sleep(2)
        return True, "Connecte a %s" % ssid
    cmd = ["nmcli", "device", "wifi", "connect", ssid]
    if password:
        cmd += ["password", password]
    rc, out = run(cmd, 60)
    if rc != 0 and not password:  # reseau cache ?
        rc, out = run(cmd + ["hidden", "yes"], 60)
    return rc == 0, out.splitlines()[-1] if out else ("OK" if rc == 0 else "echec")


def saved_networks():
    if FAKE:
        return ["Freebox-Maison", "preconfigured"]
    rc, out = run(["nmcli", "-t", "-f", "NAME,TYPE", "connection", "show"])
    return [_split(l)[0] for l in out.splitlines()
            if l.endswith(":802-11-wireless") and _split(l)[0] != HOTSPOT_CON]


def forget_network(name):
    if FAKE:
        return True, "Supprime : %s" % name
    rc, out = run(["nmcli", "connection", "delete", "id", name])
    return rc == 0, out


# ------------------------------------------------------------------ point d'acces
def net_state():
    """{'wifi': nom de connexion wifi client ou None, 'hotspot': bool, 'eth': bool}"""
    st = {"wifi": None, "hotspot": False, "eth": False}
    if FAKE:
        return {"wifi": None, "hotspot": False, "eth": False}
    rc, out = run(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device"])
    for line in out.splitlines():
        f = _split(line)
        if len(f) < 4 or f[2] != "connected":
            continue
        if f[1] == "wifi":
            if f[3] == HOTSPOT_CON:
                st["hotspot"] = True
            else:
                st["wifi"] = f[3]
        elif f[1] == "ethernet":
            st["eth"] = True
    return st


def wifi_device():
    rc, out = run(["nmcli", "-t", "-f", "DEVICE,TYPE", "device"])
    for line in out.splitlines():
        f = _split(line)
        if len(f) >= 2 and f[1] == "wifi":
            return f[0]
    return "wlan0"


def ap_supported():
    """Le dongle sait-il faire point d'acces ? (None = inconnu)"""
    rc, out = run(["iw", "list"])
    if rc != 0:
        return None
    m = re.search(r"Supported interface modes:(.*?)(?:\n\t\S|\Z)", out, re.S)
    return bool(m and re.search(r"\*\s+AP\s*$", m.group(1), re.M))


def hotspot_start(ssid, password):
    if FAKE:
        return True, "(demo) point d'acces actif"
    run(["nmcli", "connection", "delete", "id", HOTSPOT_CON])
    rc, out = run(["nmcli", "device", "wifi", "hotspot", "ifname", wifi_device(), "con-name", HOTSPOT_CON,
                   "ssid", ssid, "password", password], 60)
    if rc == 0:
        run(["nmcli", "connection", "modify", HOTSPOT_CON, "connection.autoconnect", "no"])
    return rc == 0, out


def hotspot_stop():
    if FAKE:
        return True, "(demo) arrete"
    rc, out = run(["nmcli", "connection", "down", "id", HOTSPOT_CON], 30)
    return rc == 0, out


# ------------------------------------------------------------------ systeme
def local_ip():
    if FAKE:
        return "192.168.1.42"
    rc, out = run(["hostname", "-I"], 5)
    ips = [i for i in out.split() if "." in i]
    return ips[0] if ips else None


def snapshot():
    s = {"wifi": wifi_status(), "time": time.time()}
    s["hostname"] = _read("/etc/hostname", "station")
    t = _read("/sys/class/thermal/thermal_zone0/temp")
    s["temp"] = int(t) / 1000 if t.isdigit() else None
    up = _read("/proc/uptime", "0").split()[0]
    s["uptime"] = float(up)
    mem = {}
    for line in _read("/proc/meminfo").splitlines():
        k, _, v = line.partition(":")
        mem[k] = int(v.split()[0]) if v.split() else 0
    if mem.get("MemTotal"):
        s["ram_total"] = mem["MemTotal"] // 1024
        s["ram_used"] = (mem["MemTotal"] - mem.get("MemAvailable", 0)) // 1024
    du = shutil.disk_usage("/")
    s["disk_total"], s["disk_free"] = du.total / 1e9, du.free / 1e9
    s["load"] = _read("/proc/loadavg", "0 0 0").split()[0]
    s["model"] = _read("/proc/device-tree/model", "Raspberry Pi")
    os_rel = dict(l.split("=", 1) for l in _read("/etc/os-release").splitlines() if "=" in l)
    s["os"] = os_rel.get("PRETTY_NAME", "Linux").strip('"')
    s["kernel"] = os.uname().release
    if FAKE:
        s.update(temp=47.2, model="Raspberry Pi Model B Rev 2", hostname="station", station="active")
    else:
        s["station"] = run(["systemctl", "is-active", "santa-station"], 5)[1] or "?"
    return s


def station_logs(n=40):
    if FAKE:
        return ["2026-12-08 15:00:01 trustpilot : 4.9 (5198 avis)",
                "2026-12-08 15:00:02 bourse : OK", "2026-12-08 18:12:40 configuration rechargee"]
    return run(["journalctl", "-u", "santa-station", "-n", str(n), "--no-pager", "-o", "cat"], 15)[1].splitlines()


def action(name):
    cmds = {"restart_station": ["systemctl", "restart", "santa-station"],
            "reboot": ["systemctl", "reboot"], "poweroff": ["systemctl", "poweroff"]}
    if FAKE:
        return True, "(demo) %s" % name
    rc, out = run(cmds[name], 30)
    return rc == 0, out or "OK"
