"""Pilote et animations OLED sans matériel : faux bus I2C, faux écran."""
import json
import os
import unittest

import _env  # noqa: F401
import core
import oledlib
import station


def slow_pack(img):
    """Ancienne conversion pixel par pixel : sert de référence à oledlib.pack."""
    px, buf = img.convert("1").load(), []
    for page in range(8):
        for x in range(oledlib.W):
            b = 0
            for bit in range(8):
                if px[x, page * 8 + bit]:
                    b |= 1 << bit
            buf.append(b)
    return bytes(buf)


class FakeBus:
    def __init__(self):
        self.cmds, self.data = [], []

    def write_i2c_block_data(self, addr, reg, values):
        self.assert_block(values)
        (self.cmds if reg == 0x00 else self.data).append(list(values))

    def assert_block(self, values):
        assert len(values) <= 32, "bloc SMBus trop long"


class FakeOled:
    def __init__(self):
        self.shown = []

    def show(self, img):
        self.shown.append(img)


def fake_ssd1306():
    o = oledlib.SSD1306.__new__(oledlib.SSD1306)  # sans ouvrir /dev/i2c
    o.bus, o.addr, o.on = FakeBus(), 0x3C, True
    return o


class TestPack(unittest.TestCase):
    def test_same_bytes_as_pixel_loop(self):
        a = oledlib.rating_screen("Trustpilot", "star", 4.9, 5198, boxed=True)
        b = oledlib.big_text_screen("Avant Noël", "J-16", "Noël dans 16 jours", "tree")
        for img in (a, b, oledlib.tr_up(a, b, 0.3)):
            self.assertEqual(oledlib.pack(img), slow_pack(img))

    def test_show_sends_only_changed_pages(self):
        o = fake_ssd1306()
        img, d = oledlib.new()
        o.show(img)
        self.assertEqual(sum(len(b) for b in o.bus.data), 1024)  # première image : tout l'écran
        o.bus.cmds, o.bus.data = [], []
        o.show(img)
        self.assertEqual(o.bus.data, [])  # image identique : rien sur le bus
        d.point((5, 20), fill=1)  # un pixel dans la page 2
        o.show(img)
        self.assertEqual(o.bus.cmds, [[0x21, 0, 127, 0x22, 2, 2]])
        self.assertEqual(sum(len(b) for b in o.bus.data), 128)


class TestTransitions(unittest.TestCase):
    def test_snow_starts_on_previous_and_ends_on_next_image(self):
        a = oledlib.rating_screen("Trustpilot", "star", 4.9, 5198, boxed=True)
        b = oledlib.big_text_screen("Avant Noël", "J-16", "Noël dans 16 jours", "tree")
        self.assertEqual(oledlib.tr_snow(a, b, 0.0).tobytes(), a.tobytes())
        self.assertEqual(oledlib.tr_snow(a, b, 1.0).tobytes(), b.tobytes())
        frames = [oledlib.tr_snow(a, b, k / 20) for k in range(1, 20)]
        for f in frames:
            self.assertEqual(f.size, (128, 64))
        self.assertEqual(frames[1].crop((0, 40, 128, 64)).tobytes(), a.crop((0, 40, 128, 64)).tobytes())   # début : le bas est encore l'ancien écran
        self.assertEqual(frames[-2].crop((0, 0, 128, 12)).tobytes(), b.crop((0, 0, 128, 12)).tobytes())    # fin : le haut est déjà le nouveau

    def test_every_transition_starts_on_previous_and_ends_on_next_image(self):
        a = oledlib.rating_screen("Trustpilot", "star", 4.9, 5198, boxed=True)
        b = oledlib.big_text_screen("Avant Noël", "J-16", "Noël dans 16 jours", "tree")
        self.assertEqual(set(oledlib.TRANSITIONS) | {"hasard", "aucune"}, {t for t, _ in core.TRANSITIONS})
        for name, (draw, seconds) in oledlib.TRANSITIONS.items():
            self.assertEqual(draw(a, b, 0.0).tobytes(), a.tobytes(), name)
            self.assertEqual(draw(a, b, 1.0).tobytes(), b.tobytes(), name)
            frames = [draw(a, b, k / 20) for k in range(1, 20)]
            self.assertTrue(all(f.size == (128, 64) and f.mode == "1" for f in frames), name)
            self.assertTrue(any(f.tobytes() not in (a.tobytes(), b.tobytes()) for f in frames), name)
            self.assertLessEqual(seconds, 2.0)

    def test_push_directions(self):
        a, b = oledlib.big_text_screen("A", "1"), oledlib.big_text_screen("B", "2")
        left = oledlib.tr_push(a, b, 0.5, -1, 0, ease=lambda p: p)       # a part à gauche, b arrive par la droite
        self.assertEqual(left.crop((0, 0, 64, 64)).tobytes(), a.crop((64, 0, 128, 64)).tobytes())
        self.assertEqual(left.crop((64, 0, 128, 64)).tobytes(), b.crop((0, 0, 64, 64)).tobytes())
        down = oledlib.tr_push(a, b, 0.5, 0, 1, ease=lambda p: p)        # a descend, b arrive par le haut
        self.assertEqual(down.crop((0, 0, 128, 32)).tobytes(), b.crop((0, 32, 128, 64)).tobytes())
        self.assertEqual(down.crop((0, 32, 128, 64)).tobytes(), a.crop((0, 0, 128, 32)).tobytes())

    def test_fade_is_progressive_and_tv_goes_dark(self):
        a, b = oledlib.new()[0], oledlib.new()[0].point(lambda v: 255)   # tout noir -> tout blanc
        lit = [sum(1 for v in oledlib.tr_fade(a, b, k / 10).getdata() if v) for k in range(11)]
        self.assertEqual(lit, sorted(lit))
        self.assertEqual((lit[0], lit[-1]), (0, 128 * 64))
        self.assertLess(sum(1 for v in oledlib.tr_tv(b, b, 0.5).getdata() if v), 5)   # au milieu : écran éteint

    def test_transition_ends_on_next_image(self):
        a, b = oledlib.new()[0], oledlib.big_text_screen("Yomoni", ":)")
        for effect in list(oledlib.TRANSITIONS) + ["hasard"]:
            oled = FakeOled()
            station.transition(oled, a, b, effect, seconds=0.05)
            self.assertIs(oled.shown[-1], b)
        oled = FakeOled()
        station.transition(oled, a, b, "aucune")
        station.transition(oled, a, b, "inconnue")
        self.assertEqual(oled.shown, [])


class TestShowScreen(unittest.TestCase):
    def test_anim_plays_to_the_end(self):
        seen = []

        def draw(t):
            seen.append(t)
            return oledlib.new()[0]

        oled = FakeOled()
        station.show_screen(oled, oledlib.Anim(draw, seconds=0.2, fps=50), None, {})
        self.assertEqual(seen[-1], 0.2)
        self.assertGreater(len(oled.shown), 2)

    def test_static_screen_with_and_without_transition(self):
        a, b = oledlib.new()[0], oledlib.big_text_screen("Yomoni", ":)")
        for effect in ("fondu", "aucune"):
            oled = FakeOled()
            core.touch(core.REFRESH_FLAG)  # drapeau présent : l'attente de l'écran fixe s'arrête tout de suite
            try:
                last = station.show_screen(oled, b, 1, {}, prev=a, effect=effect)
            finally:
                import os
                os.remove(core.REFRESH_FLAG)
            self.assertIs(last, b)
            self.assertEqual(len(oled.shown) > 1, effect != "aucune")

    def test_build_screens_follows_the_active_deck(self):
        widgets, _ = core.load_widgets()
        cfg = core.load_config(widgets)
        cfg["general"]["web_screen"] = False
        cfg["decks"], cfg["active_deck"] = [{"id": "a", "name": "A", "items": ["blague"]},
                                            {"id": "b", "name": "B", "items": ["chat", "chat"]}], "b"
        if station.local_ip():   # sans réseau, un écran « Pas de réseau » s'ajoute en tête
            kinds = [type(item).__name__ for item, _ in station.build_screens(widgets, cfg, {})]
            self.assertEqual(kinds, ["Anim", "Anim"])   # le chat, deux fois ; rien du deck A
        cfg["decks"][1]["items"] = []
        self.assertFalse([i for i, _ in station.build_screens(widgets, cfg, {}) if isinstance(i, oledlib.Anim)])

    def test_offline_deck_plays_without_network_screens(self):
        widgets, _ = core.load_widgets()
        cfg = core.load_config(widgets)
        cfg["general"]["web_screen"] = False
        cfg["active_deck"] = "dancefloor"
        with open(core.HOTSPOT_STATUS, "w") as f:      # point d'accès ouvert, comme en soirée sans wifi
            json.dump({"active": True, "ssid": "Station-Santa", "password": "x"}, f)
        try:
            kinds = [type(item).__name__ for item, _ in station.build_screens(widgets, cfg, {})]
            self.assertEqual(kinds, ["Anim"] * 4)        # les quatre animations, rien d'autre
            cfg["active_deck"] = "principal"             # deck avec Trustpilot : les instructions du point d'accès
            self.assertEqual(len(station.build_screens(widgets, cfg, {})), 2)
        finally:
            os.remove(core.HOTSPOT_STATUS)

    def test_build_screens_keeps_animations(self):
        widgets, _ = core.load_widgets()
        cfg = core.load_config(widgets)
        cfg["widgets"]["noel"]["toujours"] = True
        kinds = [type(item).__name__ for item, _ in station.build_screens(widgets, cfg, {})]
        self.assertIn("Anim", kinds)


class TestBoot(unittest.TestCase):
    def test_splash_file_is_address_then_packed_image(self):
        import os
        import tempfile
        import boot_splash
        with tempfile.TemporaryDirectory() as tmp:
            path = boot_splash.build(os.path.join(tmp, "splash.bin"))
            with open(path, "rb") as f:
                data = f.read()
        self.assertEqual(len(data), 1 + 1024)
        self.assertEqual(data[0], 0x3C)
        self.assertEqual(data[1:], oledlib.pack(boot_splash.image()))
        self.assertTrue(any(data[1:]))

    def test_splash_init_matches_the_driver(self):
        import inspect
        import boot_splash
        src = "".join(inspect.getsource(oledlib.SSD1306.__init__).split())
        self.assertIn(",".join("0x%02X" % c for c in boot_splash.INIT), src)

    def test_no_network_right_after_boot_is_not_an_alarm(self):
        from unittest import mock
        widgets, _ = core.load_widgets()
        cfg = core.load_config(widgets)
        with mock.patch.object(station, "local_ip", return_value=None), \
                mock.patch.object(station, "screen_boot", return_value="boot"), \
                mock.patch.object(station, "screen_nowifi", return_value="nowifi"):
            with mock.patch.object(station, "uptime", return_value=30):
                self.assertEqual(station.build_screens(widgets, cfg, {})[0][0], "boot")
            with mock.patch.object(station, "uptime", return_value=station.BOOT_GRACE + 1):
                self.assertEqual(station.build_screens(widgets, cfg, {})[0][0], "nowifi")
        self.assertEqual(station.screen_boot().size, (oledlib.W, oledlib.H))


if __name__ == "__main__":
    unittest.main()
