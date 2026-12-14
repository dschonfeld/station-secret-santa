"""Prépare un dossier de données temporaire AVANT d'importer le code (aucun fichier du dépôt n'est modifié)."""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = tempfile.mkdtemp(prefix="santa-test-")
os.environ["SANTA_DATA_DIR"] = DATA
os.environ["SANTA_FAKE"] = "1"
for p in (ROOT, os.path.join(ROOT, "admin")):
    if p not in sys.path:
        sys.path.insert(0, p)
