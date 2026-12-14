import json
import unittest
from datetime import datetime

import _env  # noqa: F401
import core
import oledlib


def widgets():
    return {m.id: m for m in core.load_widgets()[0]}


class TestTrustpilot(unittest.TestCase):
    def test_parse_next_data(self):
        widgets()
        tp = __import__("station_widget_trustpilot")
        nd = {"props": {"pageProps": {"businessUnit": {"trustScore": 4.9, "numberOfReviews": 5198}}}}
        html = '<script id="__NEXT_DATA__" type="application/json">%s</script>' % json.dumps(nd)
        self.assertEqual(tp.parse(html)["rating"], 4.9)
        self.assertEqual(tp.parse(html)["count"], 5198)

    def test_parse_schema_org(self):
        widgets()
        tp = __import__("station_widget_trustpilot")
        self.assertEqual(tp.parse('{"ratingValue":"4,8","reviewCount":"12"}')["rating"], 4.8)

    def test_parse_yomoni_home_page(self):
        widgets()
        tp = __import__("station_widget_trustpilot")
        html = ('<script type="application/ld+json">{"@type":"Organization","aggregateRating":{"@type":'
                '"AggregateRating","ratingValue":"4.9","reviewCount":"5438","bestRating":"5","worstRating":"1"}}</script>')
        self.assertEqual(tp.parse(html), {"rating": 4.9, "count": 5438})
        self.assertEqual(widgets()["trustpilot"].settings[0].default, "https://www.yomoni.fr/")
        self.assertEqual(tp.source({"url": "https://fr.trustpilot.com/review/yomoni.fr"}), "https://www.yomoni.fr/")
        self.assertEqual(tp.source({"url": ""}), "https://www.yomoni.fr/")
        self.assertEqual(tp.source({"url": "exemple.fr/avis"}), "https://exemple.fr/avis")

    def test_parse_failure(self):
        widgets()
        tp = __import__("station_widget_trustpilot")
        with self.assertRaises(ValueError):
            tp.parse("<html></html>")


class TestTrendOnScreens(unittest.TestCase):
    def test_rating_screens_with_trend(self):
        m = widgets()
        cfg = core.load_config(list(m.values()))
        base = {"data": {"rating": 4.9, "count": 5438}, "at": __import__("time").time()}
        for trend in (None, {"rating": {"delta": 0.1, "days": 12}, "count": {"delta": 38, "days": 12}},
                      {"rating": {"delta": -0.2, "days": 30}, "count": {"delta": 0, "days": 30}},
                      {"rating": {"delta": 0, "days": 3}, "count": None}):
            data = dict(base, trend=trend)
            for mid in ("trustpilot",):
                img = oledlib.still(m[mid].screens(cfg["widgets"][mid], data)[0])
                self.assertEqual(img.size, (128, 64))
                m[mid].card(cfg["widgets"][mid], data)
        plain = oledlib.rating_screen("Trustpilot", "star", 4.9, 5438, boxed=True)
        up = oledlib.rating_screen("Trustpilot", "star", 4.9, 5438, boxed=True,
                                   trend={"rating": {"delta": 0.1, "days": 12}, "count": {"delta": 38, "days": 12}})
        self.assertNotEqual(plain.tobytes(), up.tobytes())


class TestCalendrier(unittest.TestCase):
    def setUp(self):
        self.cal = widgets()["calendrier"]
        self.cfg = {"nom": "Gauthier", "anniversaire": "14/12", "dates": "20/12 Pot de Noël", "surprises": True}

    def test_events(self):
        ev = self.cal.events(self.cfg, datetime(2026, 12, 8, 10))
        labels = [e[1] for e in ev]
        self.assertIn("Anniversaire de Gauthier dans 6 jours", labels)
        self.assertIn("Noël dans 17 jours", labels)
        self.assertNotIn("Pot de Noël dans 12 jours", labels)  # au-delà de 7 jours
        ev = self.cal.events(self.cfg, datetime(2026, 12, 14, 10))
        self.assertEqual(ev[0], (0, "Joyeux anniversaire Gauthier !", "cake"))

    def test_screens_render(self):
        for s in self.cal.screens(self.cfg, {}):
            img = s[0] if isinstance(s, tuple) else s
            self.assertEqual(img.size, (128, 64))

    def test_surprises_dates(self):
        self.assertTrue(self.cal.surprises(self.cfg, datetime(2027, 4, 1, 10), "G"))   # poisson d'avril
        self.assertTrue(self.cal.surprises(self.cfg, datetime(2027, 3, 14, 10), "G"))  # jour de Pi


class TestBlague(unittest.TestCase):
    def test_same_joke_all_day(self):
        b = widgets()["blague"]
        self.assertEqual(b.today({}), b.today({}))
        mod = __import__("station_widget_blague")
        q = next(j for j in mod.BLAGUES if "?" in j)
        two = b.screens({"reveal": True, "extra": ""}, {}) if "?" in b.today({}) else None
        if two is not None:
            self.assertEqual(len(two), 2)                                   # question, puis chute
        self.assertEqual(len(b.screens({"reveal": False}, {})), 1)
        self.assertIsInstance(oledlib.ticker(q), oledlib.Anim)             # texte long : il défile en gros

    def test_ticker(self):
        short = oledlib.ticker("Oui.")
        self.assertEqual(short.size, (128, 64))                             # texte court : image fixe
        a = oledlib.ticker("Stocks Fall as Fed Hikes and Signals More to Come: Markets Wrap",
                           lambda d: oledlib.header(d, "Bloomberg"))
        self.assertGreaterEqual(oledlib.TICKER_SIZE, 20)                    # au moins deux fois la petite police (10)
        self.assertTrue(8 < a.seconds < 40)
        first, mid, last = a.frame(0), a.frame(a.seconds / 2), a.frame(a.seconds)
        self.assertEqual(first.crop((0, 0, 128, 16)).tobytes(), last.crop((0, 0, 128, 16)).tobytes())   # bandeau fixe
        self.assertNotEqual(first.tobytes(), mid.tobytes())
        self.assertTrue(last.crop((0, 16, 128, 64)).getbbox())              # la fin du texte reste lisible


class TestAllWidgetsRender(unittest.TestCase):
    def test_every_widget_screens_and_card(self):
        m = widgets()
        cfg = core.load_config(list(m.values()))
        data = {"data": {"rating": 4.6, "count": 812}, "at": 0}
        for mid, widget in m.items():
            for s in widget.screens(cfg["widgets"][mid], data):
                self.assertEqual(oledlib.still(s).size, (128, 64), mid)
            widget.card(cfg["widgets"][mid], data)


YAHOO = {"chart": {"result": [{
    "meta": {"regularMarketPrice": 8380.53, "regularMarketChangePercent": 0.843, "chartPreviousClose": 8310.46,
             "regularMarketTime": 1796802300},
    "timestamp": [1796799600, 1796800500, 1796801400, 1796802300],   # un point par quart d'heure
    "indicators": {"quote": [{"close": [8200.0, None, 8310.46, 8380.53]}]}}]}}


class TestBourse(unittest.TestCase):
    def setUp(self):
        self.b = widgets()["bourse"]
        self.mod = __import__("station_widget_bourse")

    def test_parse(self):
        d = self.mod.parse(YAHOO)
        self.assertEqual((d["price"], d["pct"]), (8380.53, 0.84))
        self.assertEqual(d["closes"], [8200.0, 8310.5, 8380.5])  # les séances sans cours sont retirées
        self.assertEqual((d["start"], d["end"], d["prev"]), (1796799600, 1796802300, 8310.46))
        import time
        hm = time.strftime("%H:%M", time.localtime(d["end"]))
        self.assertEqual(self.mod.fmt_hour(d["end"], now=d["end"] + 60), hm)                  # aujourd'hui : l'heure seule
        other = self.mod.fmt_hour(d["end"], now=d["end"] + 3 * 86400)                         # un autre jour : jour + heure
        self.assertTrue(other.endswith(" " + hm) and other.split()[0] in self.mod.JOURS)
        self.assertEqual(self.mod.fmt_hour(None), "")

    def test_hours_under_the_curve(self):
        ix = dict(self.mod.parse(YAHOO), label="CAC 40", symbol="^FCHI")
        with_dates = self.b.panel(ix, 3).tobytes()
        self.assertNotEqual(with_dates, self.b.panel(dict(ix, start=None, end=None), 3).tobytes())
        self.assertTrue(any(l.startswith("séance : de ") for l in self.b.card({}, {"data": {"indices": [ix]}})["lines"]))

    def test_parse_computes_change_when_missing(self):
        js = json.loads(json.dumps(YAHOO))
        del js["chart"]["result"][0]["meta"]["regularMarketChangePercent"]
        self.assertAlmostEqual(self.mod.parse(js)["pct"], 0.84)

    def test_parse_failure(self):
        with self.assertRaises(ValueError):
            self.mod.parse({"chart": {"result": None}})

    def test_wanted_rejects_bad_symbols(self):
        w = self.mod.wanted({"indices": "^FCHI CAC 40; ../etc/passwd Pirate; ^DJI"})
        self.assertEqual(w, [("^FCHI", "CAC 40"), ("^DJI", "DJI")])

    def test_format(self):
        self.assertEqual(self.mod.fmt(24057.06), "24 057")
        self.assertEqual(self.mod.fmt(5.127), "5,13")
        self.assertEqual(self.mod.fmt_pct(-1.25), "-1,25 %")

    def test_animation_every_frame(self):
        ix = dict(self.mod.parse(YAHOO), label="CAC 40", symbol="^FCHI")
        data = {"data": {"indices": [ix, dict(ix, label="Dow Jones", pct=None, closes=[])]}}
        anim = self.b.screens({"secondes": 3}, data)[0]
        self.assertEqual(anim.seconds, 6)
        for k in range(61):
            self.assertEqual(anim.frame(k / 10).size, (128, 64))
        self.assertEqual(self.b.card({}, data)["big"], "8 381")

    def test_fetch_keeps_last_quote_when_one_index_fails(self):
        class Resp:
            def __init__(self, code):
                self.status_code = code

            def raise_for_status(self):
                if self.status_code != 200:
                    raise self.mod.requests.HTTPError(response=self)

            def json(self):
                return YAHOO

        Resp.mod = self.mod
        real, calls = self.mod.requests.get, []

        def fake_get(url, **kw):
            calls.append(url)
            return Resp(200 if url.endswith("%5EFCHI") else 404)

        self.mod.requests.get = fake_get
        try:
            prev = {"indices": [{"symbol": "^DJI", "label": "Dow Jones", "price": 1.0, "pct": 0.0, "closes": []}]}
            d = self.b.fetch({"indices": "^FCHI CAC 40; ^DJI Dow Jones"}, prev)
            self.assertEqual([(i["symbol"], i["price"]) for i in d["indices"]], [("^FCHI", 8380.53), ("^DJI", 1.0)])
            self.assertEqual(d["value"], 8380.53)
            with self.assertRaises(ValueError):
                self.b.fetch({"indices": "^DJI Dow Jones"}, {})
        finally:
            self.mod.requests.get = real
        self.assertEqual(len(calls), 3)  # une requête par indice, jamais plus

    def test_waiting_screen_without_data(self):
        self.assertEqual(oledlib.still(self.b.screens({}, {})[0]).size, (128, 64))


class TestAnimations(unittest.TestCase):
    def test_noel_only_in_december(self):
        n = widgets()["noel"]
        self.assertEqual(n.screens({"toujours": False}, {}, datetime(2026, 7, 1)), [])
        self.assertEqual(len(n.screens({"toujours": True}, {}, datetime(2026, 7, 1))), 1)
        anim = n.screens({"toujours": False, "texte": "Joyeux Noël Gauthier !"}, {}, datetime(2026, 12, 9))[0]
        for k in range(int(anim.seconds * 5) + 1):  # toutes les scènes, y compris le rideau de neige
            self.assertEqual(anim.frame(k / 5).size, (128, 64))

    def test_chat_every_frame(self):
        anim = widgets()["chat"].screens({"texte": "Miaou"}, {})[0]
        for k in range(int(anim.seconds * 5) + 1):
            self.assertEqual(anim.frame(k / 5).size, (128, 64))
        self.assertTrue(anim.frame(4).getbbox())  # le chat est à l'écran au milieu de l'animation



class TestTypographie(unittest.TestCase):
    """Les six widgets de typographie animée."""
    IDS = ["motamot", "compteur", "machine", "panneau", "vague", "rebours", "signature",
           "plasma", "tunnel", "hyperespace", "egaliseur"]

    def setUp(self):
        self.w = widgets()
        self.cfg = core.load_config(list(self.w.values()))["widgets"]

    def anim(self, wid, **over):
        cfg = dict(self.cfg[wid], **over)
        screens = self.w[wid].screens(cfg, {})
        return screens[0] if screens else None

    def test_every_frame_draws(self):
        core.save_cache({"trustpilot": {"data": {"rating": 4.9, "count": 5444}}})
        try:
            for wid in self.IDS:
                a = self.anim(wid)
                self.assertIsInstance(a, oledlib.Anim, wid)
                self.assertLessEqual(a.seconds, 12, wid)
                t, lit = 0.0, 0
                while t <= a.seconds:
                    f = a.frame(t)
                    self.assertEqual((f.size, f.mode), ((128, 64), "1"), wid)
                    lit += 1 if f.getbbox() else 0
                    t += 0.1
                self.assertGreater(lit, 20, wid)
                self.assertFalse(self.w[wid].enabled_by_default)
                self.assertTrue(self.w[wid].card(self.cfg[wid], {}))
        finally:
            core.save_cache({})

    def test_empty_or_long_settings(self):
        for wid, key in (("motamot", "texte"), ("machine", "textes"), ("panneau", "messages"), ("vague", "texte")):
            self.assertEqual(self.w[wid].screens(dict(self.cfg[wid], **{key: "  "}), {}), [], wid)
            a = self.anim(wid, **{key: "Anticonstitutionnellement <b> " * 30})
            for t in (0, a.seconds / 2, a.seconds):
                self.assertEqual(a.frame(t).size, (128, 64), wid)

    def test_motamot_groups(self):
        m = __import__("station_widget_motamot")
        self.assertEqual(m.groups("Joyeux Noël à toute l'équipe Yomoni !"), ["Joyeux", "Noël", "à toute", "l'équipe", "Yomoni !"])
        self.assertEqual(len(m.groups("mot " * 50)), m.MAX_WORDS)

    def test_compteur_reads_trustpilot_or_setting(self):
        m = __import__("station_widget_compteur")
        core.save_cache({})
        self.assertEqual(self.w["compteur"].screens(self.cfg["compteur"], {}), [])        # pas encore de nombre
        self.assertEqual(m.source({"nombre": 1234})[0], 1234)
        core.save_cache({"trustpilot": {"data": {"rating": 4.9, "count": 5444}}})
        try:
            self.assertEqual(m.source({"nombre": None}), (5444, 4.9))
            a = self.anim("compteur")
            end = a.frame(a.seconds)
            self.assertEqual(end.tobytes(), a.frame(a.seconds - 0.5).tobytes())               # compteur arrêté à la fin
        finally:
            core.save_cache({})

    def test_panneau_board(self):
        m = __import__("station_widget_panneau")
        rows = m.board("JOYEUX NOEL GAUTHIER")
        self.assertEqual([len(r) for r in rows], [10, 10, 10])
        self.assertEqual([r.strip() for r in rows], ["JOYEUX", "NOEL", "GAUTHIER"])
        self.assertEqual([r.strip() for r in m.board("VOL")], ["", "VOL", ""])
        a = oledlib.Anim(lambda t: m.frame(t, rows), seconds=9)
        self.assertEqual(a.frame(8).tobytes(), a.frame(9).tobytes())                          # figé sur le message

    def test_rebours_days(self):
        from datetime import date
        m = __import__("station_widget_rebours")
        r = self.w["rebours"]
        self.assertEqual(r.count({"date": "25/12"}, date(2026, 12, 9)), 16)
        self.assertEqual(r.count({"date": "25/12"}, date(2026, 12, 25)), 0)
        self.assertEqual(r.count({"date": "01/01"}, date(2026, 12, 31)), 1)
        self.assertEqual(r.count({"date": "29/02"}, date(2026, 12, 9)), (date(2028, 2, 29) - date(2026, 12, 9)).days)
        self.assertIsNone(r.count({"date": "32/13"}))
        self.assertEqual(r.screens({"date": "n'importe quoi"}, {}), [])
        self.assertEqual(m.shake(0.0), (0, 0))
        self.assertNotEqual(m.shake(m.IMPACTS[0] + 0.01), (0, 0))
        for today in (date(2026, 12, 25), date(2026, 12, 24), date(2026, 9, 1)):               # jour J, J-1, J-115
            a = r.screens({"date": "25/12", "nom": "Noël"}, {}, today)[0]
            self.assertTrue(a.frame(3).getbbox())

    def test_signature(self):
        s = self.w["signature"]
        self.assertEqual(s.card({}, {})["text"], "Made with ♥ by David for Secret Santa 🎅")   # prénom vide
        self.assertEqual(next(x.default for x in s.settings if x.key == "pour"), "Gauthier")
        self.assertEqual(s.card({"auteur": "Léa", "pour": "Tom"}, {})["text"], "Made with ♥ by Léa for Tom's Secret Santa")
        for cfg in ({}, {"auteur": "Un prénom vraiment très long", "pour": "Quelqu'un d'autre"}):
            a = s.screens(cfg, {})[0]
            self.assertTrue(a.frame(a.seconds).getbbox())

    def test_text_helpers(self):
        self.assertEqual((oledlib.bounce(0), oledlib.bounce(1), oledlib.ease_out(0), oledlib.ease_out(1)), (0, 1, 0, 1))
        self.assertLessEqual(oledlib.text_image("Yomoni", oledlib.fit_size("Yomoni")).size[0], 124)
        self.assertEqual(oledlib.fit_size("W" * 60), 10)



RSS = """<?xml version="1.0" encoding="UTF-8"?><rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>
<title><![CDATA[Bloomberg Markets]]></title><atom:link href="https://exemple.test/feed"/>
<item><title><![CDATA[Stocks Fall as Fed Hikes]]></title><pubDate>Tue, 08 Dec 2026 22:08:46 GMT</pubDate></item>
<item><title>  Dollar   Gains &lt;b&gt; as Fed Hikes </title><pubDate>Wed, 09 Dec 2026 19:48:37 GMT</pubDate></item>
<item><title></title><pubDate>Wed, 09 Dec 2026 20:00:00 GMT</pubDate></item>
</channel></rss>"""
ATOM = """<feed xmlns="http://www.w3.org/2005/Atom"><title>Un blog</title>
<entry><title>Premier billet</title><updated>2026-12-09T19:48:37Z</updated></entry></feed>"""


class TestActus(unittest.TestCase):
    def setUp(self):
        self.a = widgets()["actus"]
        self.mod = __import__("station_widget_actus")

    def test_parse_rss_sorted_by_date(self):
        d = self.mod.parse(RSS)
        self.assertEqual(d["source"], "Bloomberg Markets")
        self.assertEqual([i["title"] for i in d["items"]], ["Dollar Gains <b> as Fed Hikes", "Stocks Fall as Fed Hikes"])
        self.assertEqual(d["items"][0]["at"], 1796845717.0)
        json.dumps(d)

    def test_parse_atom(self):
        d = self.mod.parse(ATOM)
        self.assertEqual((d["source"], d["items"][0]["title"], d["items"][0]["at"]), ("Un blog", "Premier billet", 1796845717.0))

    def test_parse_refuses_bad_feeds(self):
        for bad in ("<html><body>403</body></html>", "pas du xml", "<rss><channel><title>x</title></channel></rss>",
                    '<!DOCTYPE x [<!ENTITY a "aaaa">]><rss><channel><item><title>&a;</title></item></channel></rss>',
                    "<rss>" + "x" * (self.mod.MAX_BYTES + 1) + "</rss>"):
            with self.assertRaises(ValueError):
                self.mod.parse(bad)
        many = "<rss><channel>%s</channel></rss>" % "".join("<item><title>t%d %s</title></item>" % (i, "x" * 500) for i in range(50))
        d = self.mod.parse(many)
        self.assertEqual((len(d["items"]), len(d["items"][0]["title"])), (self.mod.KEEP, 160))

    def test_fetch_refuses_other_schemes(self):
        with self.assertRaises(ValueError):
            self.a.fetch({"url": "file:///etc/passwd"}, {})

    def test_screens_and_card(self):
        data = {"data": self.mod.parse(RSS)}
        self.assertEqual(self.a.screens({}, {}), [])                       # pas encore de données
        self.assertEqual(len(self.a.screens({"nombre": 1}, data)), 1)
        self.assertEqual(len(self.a.screens({"nombre": 99}, data)), 2)
        self.assertEqual(len(self.a.screens({"nombre": "n'importe quoi"}, data)), 2)
        long = {"data": {"source": "Une source au nom vraiment très long", "items": [{"title": "mot " * 60, "at": None}]}}
        for s in self.a.screens({}, data) + self.a.screens({}, long):
            self.assertEqual(oledlib.still(s).size, (128, 64))
        self.assertIsInstance(self.a.screens({}, long)[0], oledlib.Anim)   # titre long : il défile
        self.assertIn("Dollar Gains", self.a.card({}, data)["lines"][0])
        self.assertEqual(self.a.card({"source": "Bloomberg"}, data)["title"], "Bloomberg")
        self.assertFalse(self.a.enabled_by_default)

    def test_when(self):
        import time
        now = 1796845717.0
        hm = time.strftime("%H:%M", time.localtime(now))
        self.assertEqual(self.mod.fmt_when(now, now + 60), hm)
        self.assertTrue(self.mod.fmt_when(now, now + 3 * 86400).endswith(" " + hm))
        self.assertEqual(self.mod.fmt_when(None), "")


if __name__ == "__main__":
    unittest.main()
