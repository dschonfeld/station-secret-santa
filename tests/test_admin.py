"""Interface HDMI rendue sans écran (pilote SDL « dummy ») : chaque page doit se dessiner sans erreur."""
import os
import time
import unittest

import _env  # noqa: F401

try:
    import pygame
except ImportError:  # pygame absent (PC de test) : on saute
    pygame = None


@unittest.skipIf(pygame is None, "pygame non installé")
class TestAdmin(unittest.TestCase):
    def test_pages_render(self):
        os.environ.update(SDL_VIDEODRIVER="dummy", SANTA_WINDOW="1280x720")
        import admin
        app = admin.App()
        try:
            for i, page in enumerate(app.pages):
                if isinstance(page, admin.TerminalPage):   # lancerait un vrai shell
                    continue
                app.switch(i)
                end = time.time() + 0.3
                while time.time() < end:
                    while not app.q.empty():
                        fn, arg = app.q.get()
                        fn(arg)
                    page.update()
                app.screen.fill(admin.C["bg"])
                page.draw(app.screen)
                app.draw_chrome()
            mk = app.pages[5]                     # making-of : chaque étape a sa photo, et la frise boucle
            self.assertEqual(mk.title, "Making-of")
            for k, step in enumerate(admin.MONTAGE):
                self.assertTrue(os.path.exists(os.path.join(admin.MONTAGE_DIR, step[0])), step[0])
                mk.draw(app.screen)
                self.assertEqual(mk.i, k)
                mk.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RIGHT, mod=0))
            self.assertEqual(mk.i, 0)
        finally:
            app.running = False
            pygame.quit()


if __name__ == "__main__":
    unittest.main()
