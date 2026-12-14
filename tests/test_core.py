import json
import os
import stat
import unittest
from datetime import datetime

import _env  # noqa: F401
import core


class TestCore(unittest.TestCase):
    def test_widgets_load_without_error(self):
        widgets, errors = core.load_widgets()
        self.assertEqual(errors, [])
        self.assertEqual([m.id for m in widgets], ["noel", "trustpilot", "bourse", "actus", "calendrier", "chat", "blague",
                                                       "motamot", "compteur", "machine", "panneau", "vague", "rebours",
                                                   "plasma", "tunnel", "hyperespace", "egaliseur", "signature"])

    def test_config_defaults_and_secret_permissions(self):
        widgets, _ = core.load_widgets()
        cfg = core.load_config(widgets)
        self.assertEqual(cfg["general"]["seconds_per_screen"], 8)
        self.assertNotIn("enabled", cfg["widgets"]["trustpilot"])   # remplacé par la composition des decks
        cfg["general"]["web_code"] = "secret"
        core.save_config(cfg)
        mode = stat.S_IMODE(os.stat(core.CONFIG_PATH).st_mode)
        self.assertEqual(mode, 0o600, "config.json contient des secrets : il doit être en 600")
        self.assertEqual(core.load_config(widgets)["general"]["web_code"], "secret")

    def test_trend(self):
        day, now = 86400, 1_800_000_000
        pts = [(now - 40 * day, 4.5), (now - 12 * day, 4.8), (now - 5 * day, 4.8), (now, 4.9)]
        t = core.trend(pts, days=30, now=now)
        self.assertEqual(t, {"delta": 0.1, "days": 12})            # le point d'il y a 40 jours est hors fenêtre
        self.assertEqual(core.fmt_trend(t, 1), "+0,1 en 12 j")
        self.assertEqual(core.fmt_trend({"delta": 0, "days": 7}), "stable sur 7 j")
        self.assertEqual(core.fmt_trend({"delta": -3, "days": 7}), "-3 en 7 j")
        self.assertIsNone(core.trend(pts[-1:], now=now))
        self.assertIsNone(core.trend([(now - 3600, 4.8), (now, 4.9)], now=now))  # moins d'un jour de recul

    def test_fetch_records_history_and_trend(self):
        import time

        class Notes(core.Widget):
            id = "notes_test"
            history_key = ("rating", "count")

            def fetch(self, cfg, prev):
                return {"rating": 4.9, "count": 5438, "name": "x"}

        with open(core.HISTORY_PATH, "a") as f:
            f.write("%d,notes_test,4.800\n%d,notes_test.count,5400.000\n" % ((time.time() - 10 * 86400,) * 2))
        cache = {}
        e = core.run_fetch(Notes(), {"widgets": {"notes_test": {}}}, cache)
        self.assertEqual(e["trend"]["rating"], {"delta": 0.1, "days": 10})
        self.assertEqual(e["trend"]["count"], {"delta": 38.0, "days": 10})
        self.assertEqual(len(core.read_history("notes_test")), 2)   # la courbe HDMI reste celle de la note
        self.assertEqual(core.trend_lines(e), ["Note : +0,1 en 10 j", "Avis : +38 en 10 j"])

    def test_config_written_before_the_rename_is_still_read(self):
        widgets, _ = core.load_widgets()
        with open(core.CONFIG_PATH, "w") as f:
            json.dump({"general": {"contrast": 55}, "modules": {"calendrier": {"nom": "Ancien"}}}, f)
        try:
            cfg = core.load_config(widgets)
            self.assertEqual(cfg["widgets"]["calendrier"]["nom"], "Ancien")
            self.assertEqual(cfg["general"]["contrast"], 55)
            self.assertNotIn("modules", cfg)
        finally:
            os.remove(core.CONFIG_PATH)

    def test_default_deck_and_legacy_enabled_flag(self):
        widgets, _ = core.load_widgets()
        cfg = core.load_config(widgets)
        first = [w.id for w in widgets if w.enabled_by_default]   # les widgets de typographie s'ajoutent à la main
        self.assertEqual(first, ["noel", "trustpilot", "bourse", "calendrier", "chat", "blague"])
        self.assertEqual(cfg["decks"], [{"id": "principal", "name": "Principal", "items": first,
                                         "transition": "neige"},
                                        {"id": "dancefloor", "name": "Dancefloor",
                                         "items": ["plasma", "tunnel", "hyperespace", "egaliseur"],
                                         "transition": "aucune"}])
        self.assertEqual(core.active_deck(cfg)["name"], "Principal")
        with open(core.CONFIG_PATH, "w") as f:   # ancien fichier : un widget désactivé n'entre pas dans le deck
            json.dump({"modules": {"blague": {"enabled": False}}, "general": {"transitions": False}}, f)
        try:
            cfg = core.load_config(widgets)
            self.assertNotIn("blague", cfg["decks"][0]["items"])
            self.assertIn("trustpilot", cfg["decks"][0]["items"])
            self.assertEqual(cfg["decks"][0]["transition"], "aucune")   # ancienne case « transitions » décochée
            self.assertNotIn("transitions", cfg["general"])
        finally:
            os.remove(core.CONFIG_PATH)

    def test_seed_deck_added_once(self):
        widgets, _ = core.load_widgets()
        with open(core.CONFIG_PATH, "w") as f:   # station déjà réglée, d'avant le deck Dancefloor
            json.dump({"decks": [{"id": "semaine", "name": "Semaine", "items": ["trustpilot"]}],
                       "active_deck": "semaine"}, f)
        try:
            cfg = core.load_config(widgets)
            self.assertEqual([d["id"] for d in cfg["decks"]], ["semaine", "dancefloor"])
            self.assertEqual(cfg["active_deck"], "semaine")
            cfg["decks"] = cfg["decks"][:1]          # supprimé à la main : il ne revient pas
            core.save_config(cfg)
            self.assertEqual([d["id"] for d in core.load_config(widgets)["decks"]], ["semaine"])
        finally:
            os.remove(core.CONFIG_PATH)

    def test_clean_decks(self):
        known = ["a", "b"]
        raw = [{"id": "soir", "name": "  Le   soir  ", "items": ["b", "a", "b", "inconnu", 3, "<x>"]},
               {"id": "soir", "name": "x" * 80, "items": "pas une liste"},
               {"id": "PAS VALIDE", "name": "", "items": []}, "n'importe quoi"]
        decks, active = core.clean_decks(raw, "absent", known)
        self.assertEqual(decks[0], {"id": "soir", "name": "Le soir", "items": ["b", "a", "b"], "transition": "neige"})
        ok = core.clean_decks([{"id": "x", "name": "X", "items": [], "transition": "tele"},
                               {"id": "y", "name": "Y", "items": [], "transition": "<script>"}], "x", known)[0]
        self.assertEqual([d["transition"] for d in ok], ["tele", "neige"])   # transition inconnue : celle par défaut
        self.assertEqual(len({d["id"] for d in decks}), 3)             # identifiants rendus uniques et valides
        self.assertEqual((len(decks[1]["name"]), decks[1]["items"], decks[2]["name"]), (30, [], "Deck"))
        self.assertEqual(active, "soir")                                # deck affiché inconnu : le premier
        self.assertEqual(core.clean_decks(raw, "x")[0][0]["items"], ["b", "a", "b", "inconnu"])  # fichier : inconnus gardés
        many = [{"id": "d%d" % i, "name": "d", "items": ["a"] * 100} for i in range(50)]
        decks, _ = core.clean_decks(many, "d3", known)
        self.assertEqual((len(decks), len(decks[0]["items"])), (core.MAX_DECKS, core.MAX_DECK_ITEMS))
        self.assertEqual(core.clean_decks(None, None, known), ([], None))

    def test_deck_widgets_order_and_repeats(self):
        widgets, _ = core.load_widgets()
        cfg = core.load_config(widgets)
        cfg["decks"] = [{"id": "a", "name": "A", "items": ["blague", "disparu", "bourse", "blague"]},
                        {"id": "b", "name": "B", "items": ["chat"]}]
        cfg["active_deck"] = "a"
        self.assertEqual([w.id for w in core.deck_widgets(cfg, widgets)], ["blague", "bourse", "blague"])
        self.assertEqual([w.id for w in core.deck_widgets(cfg, widgets, unique=True)], ["blague", "bourse"])
        cfg["active_deck"] = "b"
        self.assertEqual([w.id for w in core.deck_widgets(cfg, widgets)], ["chat"])

    def test_convert(self):
        S = core.Setting
        self.assertEqual(core.convert(S("a", "", "float"), "4,7"), 4.7)
        self.assertIsNone(core.convert(S("a", "", "int"), ""))
        self.assertTrue(core.convert(S("a", "", "bool"), "on"))
        self.assertFalse(core.convert(S("a", "", "bool"), ""))
        with self.assertRaises(ValueError):
            core.convert(S("a", "", "int"), "abc")

    def test_night(self):
        g = {"night_off": "22-7"}
        self.assertTrue(core.is_night(g, datetime(2026, 12, 8, 23)))
        self.assertTrue(core.is_night(g, datetime(2026, 12, 8, 6)))
        self.assertFalse(core.is_night(g, datetime(2026, 12, 8, 12)))
        self.assertFalse(core.is_night({"night_off": ""}, datetime(2026, 12, 8, 23)))

    def test_history(self):
        core.add_history("unit", 4.5)
        self.assertEqual(core.read_history("unit")[-1][1], 4.5)


if __name__ == "__main__":
    unittest.main()
