#!/usr/bin/env python3
"""Surveille la prise HDMI : lance l'interface d'admin quand un écran est branché, l'arrête sinon."""
import glob
import os
import subprocess
import sys
import time

APP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "admin.py")


def hdmi_connected():
    files = glob.glob("/sys/class/drm/card*-HDMI-A-*/status")
    if not files:  # pas de pilote KMS : on tente quand même
        return os.path.exists("/dev/fb0")
    for f in files:
        try:
            with open(f) as fh:
                if fh.read().strip() == "connected":
                    return True
        except OSError:
            pass
    return False


def main():
    proc, quit_by_user, fails, started = None, False, 0, 0
    while True:
        con = hdmi_connected()
        if proc and proc.poll() is not None:
            rc, proc = proc.returncode, None
            if rc == 0:
                quit_by_user = True      # "Quitter l'interface" : on attend un débranchement
            else:
                fails = 0 if time.time() - started > 120 else fails + 1
                print("interface arrêtée (code %s), relance dans %d s" % (rc, min(60, 5 * fails)), flush=True)
                time.sleep(min(60, 5 * fails))
        if con and proc is None and not quit_by_user:
            print("écran HDMI détecté : lancement de l'interface", flush=True)
            started = time.time()
            proc = subprocess.Popen([sys.executable, APP])
        if not con:
            quit_by_user = False
            if proc:
                print("écran HDMI débranché : arrêt de l'interface", flush=True)
                proc.terminate()
                try:
                    proc.wait(5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                proc = None
        time.sleep(2)


if __name__ == "__main__":
    main()
