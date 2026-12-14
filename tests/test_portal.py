"""Page web : code d'accès obligatoire hors point d'accès, enregistrement des réglages."""
import http.client
import json
import threading
import unittest
import urllib.parse

import _env  # noqa: F401
import core
import wifi_portal
from http.server import ThreadingHTTPServer


class TestPortal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), wifi_portal.Handler)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.code = wifi_portal.PORTAL.password()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def req(self, method, path, body=None, cookie=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers = {"Content-Type": "application/x-www-form-urlencoded"}
        if cookie:
            headers["Cookie"] = cookie
        c.request(method, path, urllib.parse.urlencode(body) if body else None, headers)
        r = c.getresponse()
        return r, r.read().decode()

    def login(self):
        r, _ = self.req("POST", "/login", {"code": self.code})
        self.assertEqual(r.status, 302)
        return r.getheader("Set-Cookie").split(";")[0]

    def test_code_is_generated_and_secret(self):
        self.assertEqual(len(self.code), 8)
        self.assertNotIn(self.code, json.dumps(core.GENERAL.__repr__()))

    def test_page_requires_code(self):
        r, body = self.req("GET", "/")
        self.assertIn("Code d'accès", body)
        self.assertNotIn("Connecter la station", body)

    def test_settings_refused_without_code(self):
        before = core.load_config(wifi_portal.PORTAL.widgets)["general"]["contrast"]
        self.req("POST", "/settings", {"general::contrast": "1"})
        self.assertEqual(core.load_config(wifi_portal.PORTAL.widgets)["general"]["contrast"], before)

    def test_wrong_code(self):
        r, body = self.req("POST", "/login", {"code": "mauvais"})
        self.assertIn("Code incorrect", body)

    def test_login_and_save(self):
        ck = self.login()
        r, body = self.req("GET", "/", cookie=ck)
        self.assertIn("Connecter la station", body)
        r, body = self.req("POST", "/settings", {"general::contrast": "77", "calendrier::anniversaire": "14/12",
                                                 "calendrier::surprises::present": "1"}, cookie=ck)
        self.assertIn("Réglages enregistrés", body)
        cfg = core.load_config(wifi_portal.PORTAL.widgets)
        self.assertEqual(cfg["general"]["contrast"], 77)
        self.assertEqual(cfg["widgets"]["calendrier"]["anniversaire"], "14/12")
        self.assertFalse(cfg["widgets"]["calendrier"]["surprises"])  # case décochée

    def test_custom_web_code(self):
        widgets = wifi_portal.PORTAL.widgets
        cfg = core.load_config(widgets)
        try:
            cfg["general"]["web_code"] = "0000"
            core.save_config(cfg)
            old = self.req("POST", "/login", {"code": self.code})[1]
            self.assertIn("Code incorrect", old)                    # l'ancien code ne passe plus
            r, _ = self.req("POST", "/login", {"code": "0000"})
            self.assertEqual(r.status, 302)
            ck = r.getheader("Set-Cookie").split(";")[0]
            self.assertIn("Connecter la station", self.req("GET", "/", cookie=ck)[1])
            self.assertEqual(wifi_portal.PORTAL.password(), self.code)  # le point d'accès garde son mot de passe
            cfg["general"]["web_code"] = "00"                        # trop court : ignoré
            core.save_config(cfg)
            self.assertEqual(wifi_portal.PORTAL.code(), self.code)
            self.assertIn("Code d'accès", self.req("GET", "/", cookie=ck)[1])  # l'ancien cookie ne vaut plus rien
        finally:
            cfg["general"]["web_code"] = ""
            core.save_config(cfg)
            wifi_portal.LOGIN_FAILS[:] = []

    def wait_scan(self):
        import time
        end = time.time() + 10
        while wifi_portal.PORTAL.scanning and time.time() < end:
            time.sleep(0.1)

    def test_wifi_list_needs_code(self):
        r, body = self.req("GET", "/nets")
        self.assertIn("Code d'accès", body)
        self.assertNotIn("Freebox", body)
        self.wait_scan()   # une recherche lancée par un autre test peut être encore en cours
        wifi_portal.PORTAL.scan_at = 0
        self.req("POST", "/scan")
        self.assertFalse(wifi_portal.PORTAL.scanning)   # sans code, aucune recherche n'est lancée

    def test_wifi_scan_and_list(self):
        P = wifi_portal.PORTAL
        ck = self.login()
        self.wait_scan()
        P.nets, P.scan_at = [], 0
        r, _ = self.req("POST", "/scan", cookie=ck)
        self.assertEqual(r.status, 302)
        self.wait_scan()
        r, body = self.req("GET", "/nets", cookie=ck)
        d = json.loads(body)
        self.assertFalse(d["scanning"])
        self.assertIn("value='Freebox-Maison'", d["html"])   # réseaux fictifs de sysinfo (SANTA_FAKE=1)
        self.assertIn("connectée", d["html"])
        self.assertIn("data-open='1'", d["html"])            # FreeWifi_secure est un réseau ouvert
        r, body = self.req("GET", "/", cookie=ck)
        self.assertIn("Livebox-A1B2", body)
        self.assertIn("Mon réseau n'est pas dans la liste", body)

    def test_wifi_names_are_escaped(self):
        P = wifi_portal.PORTAL
        ck = self.login()
        self.wait_scan()
        old, P.nets, P.scan_at = P.nets, [{"ssid": "<img src=x onerror=1>'", "signal": 80, "security": "<b>", "in_use": False}], 1e12
        try:
            for path in ("/", "/nets"):
                body = self.req("GET", path, cookie=ck)[1]
                self.assertNotIn("<img src=x", body)
                self.assertNotIn("<b>", body.replace("<b>%s</b>", ""))
                self.assertIn("&lt;img src=x onerror=1&gt;&#x27;", body.replace("\\u0026", "&"))
        finally:
            P.nets, P.scan_at = old, 0

    def test_no_scan_while_hotspot_is_open(self):
        P = wifi_portal.PORTAL
        self.wait_scan()
        P.active, P.scan_at = True, 0
        try:
            self.assertFalse(P.rescan())
            self.assertIn("ne peut pas être actualisée", wifi_portal.nets_html() if P.nets else "ne peut pas être actualisée")
        finally:
            P.active = False

    def test_three_tabs_and_post_returns_to_the_tab(self):
        ck = self.login()
        body = self.req("GET", "/", cookie=ck)[1]
        for needle in ("data-tab=reglages", "data-tab=widgets", "data-tab=decks", "id=tab-decks", "id=deck-data",
                       "Réglages généraux", "Wifi de la station"):
            self.assertIn(needle, body)
        self.assertNotIn("Widget activé", body)
        r, body = self.req("POST", "/settings", {"tab": "widgets", "calendrier::nom": "Gauthier"}, cookie=ck)
        self.assertIn("data-start='widgets'", body)
        r, body = self.req("POST", "/settings", {"tab": "'><script>", "general::contrast": "120"}, cookie=ck)
        self.assertIn("data-start=''", body)

    def raw(self, path, cookie=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        c.request("GET", path, headers={"Cookie": cookie} if cookie else {})
        r = c.getresponse()
        return r, r.read()

    def test_making_of_tab_and_signature(self):
        import montage
        ck = self.login()
        body = self.req("GET", "/", cookie=ck)[1]
        for needle in ("data-tab=montage", "id=tab-montage", "Made with", "/montage/%d.jpg" % len(montage.STEPS),
                       montage.STEPS[0][2]):
            self.assertIn(needle, body)
        r, data = self.raw("/montage/1.jpg", ck)
        self.assertEqual((r.status, r.getheader("Content-Type"), data[:2]), (200, "image/jpeg", b"\xff\xd8"))
        for bad in ("/montage/0.jpg", "/montage/99.jpg", "/montage/..%2Fconfig.jpg", "/montage/1x.jpg"):
            self.assertEqual(self.raw(bad, ck)[0].status, 404, bad)
        self.assertNotEqual(self.raw("/montage/1.jpg")[1][:2], b"\xff\xd8")   # sans code : pas de photo

    def test_widget_demos(self):
        ck = self.login()
        body = self.req("GET", "/", cookie=ck)[1]
        for m in wifi_portal.PORTAL.widgets:
            self.assertIn("/demo/%s.gif?v=" % m.id, body)
        r, data = self.raw("/demo/signature.gif?v=1", ck)
        self.assertEqual((r.status, r.getheader("Content-Type"), data[:6]), (200, "image/gif", b"GIF89a"))
        from PIL import Image
        import io
        gif = Image.open(io.BytesIO(data))
        self.assertEqual(gif.size, (128, 64))
        self.assertTrue(1 < gif.n_frames <= wifi_portal.DEMO_FRAMES)
        self.assertIs(wifi_portal.demo_gif(wifi_portal.PORTAL.widgets[0]), wifi_portal.demo_gif(wifi_portal.PORTAL.widgets[0]))  # gardée en mémoire
        r, data = self.raw("/demo/compteur.gif", ck)                 # rien à afficher : une image quand même
        self.assertEqual((r.status, data[:3]), (200, b"GIF"))
        self.assertEqual(self.raw("/demo/..%2Fconfig.gif", ck)[0].status, 404)
        self.assertEqual(self.raw("/demo/pirate.gif", ck)[0].status, 404)
        r, data = self.raw("/demo/signature.gif")                     # sans code : la page de connexion, pas l'image
        self.assertNotEqual(data[:3], b"GIF")

    def post_decks(self, data, cookie):
        r, body = self.req("POST", "/decks", {"data": data if isinstance(data, str) else json.dumps(data)}, cookie=cookie)
        return r.status, (json.loads(body) if body.startswith("{") else body)

    def test_decks_crud(self):
        P = wifi_portal.PORTAL
        ck = self.login()
        before = core.load_config(P.widgets)
        try:
            # créer un deck, le composer (avec un doublon), le rendre actif
            state = {"decks": before["decks"] + [{"id": "soir", "name": "Soir", "items": ["chat", "blague", "chat"]}],
                     "active": "soir"}
            code, r = self.post_decks(state, ck)
            self.assertEqual((code, r["ok"], r["active"]), (200, True, "soir"))
            cfg = core.load_config(P.widgets)
            self.assertEqual(core.active_deck(cfg)["items"], ["chat", "blague", "chat"])
            n = len(before["decks"])                         # Principal et Dancefloor
            self.assertEqual(len(cfg["decks"]), n + 1)
            # renommer, réordonner ; un widget inconnu est refusé
            state["decks"][n].update(name="Soirée <b>", items=["blague", "chat", "pirate"])
            code, r = self.post_decks(state, ck)
            self.assertEqual(r["decks"][n], {"id": "soir", "name": "Soirée <b>", "items": ["blague", "chat"],
                                             "transition": "neige"})
            state["decks"][n]["transition"] = "tele"
            self.assertEqual(self.post_decks(state, ck)[1]["decks"][n]["transition"], "tele")
            self.assertEqual(core.load_config(P.widgets)["decks"][n]["transition"], "tele")
            body = self.req("GET", "/", cookie=ck)[1]
            self.assertNotIn("Soirée <b>", body)                 # nom échappé dans les données de la page
            self.assertIn("Soir\\u00e9e \\u003cb>", body)
            # supprimer le deck actif : le premier redevient actif
            code, r = self.post_decks({"decks": state["decks"][:1], "active": "soir"}, ck)
            self.assertEqual((len(r["decks"]), r["active"]), (1, before["decks"][0]["id"]))
            # refus : plus aucun deck, données illisibles
            self.assertEqual(self.post_decks({"decks": [], "active": None}, ck)[0], 400)
            self.assertEqual(self.post_decks("pas du json", ck)[0], 400)
            self.assertEqual(self.post_decks("[1, 2]", ck)[0], 400)
            self.assertEqual(len(core.load_config(P.widgets)["decks"]), 1)
            # les réglages des widgets ne sont pas touchés par l'enregistrement d'un deck
            self.assertEqual(core.load_config(P.widgets)["widgets"], before["widgets"])
        finally:
            core.save_config(before)

    def test_decks_need_code(self):
        P = wifi_portal.PORTAL
        before = core.load_config(P.widgets)["decks"]
        code, body = self.post_decks({"decks": [{"id": "x", "name": "Pirate", "items": []}], "active": "x"}, None)
        self.assertIn("Code d'accès", body)
        self.assertEqual(core.load_config(P.widgets)["decks"], before)

    def test_html_is_escaped(self):
        ck = self.login()
        self.req("POST", "/settings", {"calendrier::message": "<script>x</script>"}, cookie=ck)
        r, body = self.req("GET", "/", cookie=ck)
        self.assertNotIn("<script>x</script>", body)
        self.assertIn("&lt;script&gt;", body)


if __name__ == "__main__":
    unittest.main()
