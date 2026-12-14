# -*- coding: utf-8 -*-
"""Terminal embarque pour l'app d'administration (pygame, Raspberry Pi 1).

Un shell root tourne sur un pty ; la sortie est interpretee par pyte et
dessinee dans une surface interne (seules les lignes modifiees sont
re-rendues).

API : TerminalView(rect, font, colors=None, shell=None)
      .start() .handle_event(ev) .update() .draw(surface) .stop() .alive
"""
import errno
import fcntl
import os
import select
import signal
import struct
import termios
import time

import pygame
import pyte

# Mode prive DECCKM (touches curseur en mode application). pyte 0.8 ne
# definit pas la constante mais stocke le mode (numero << 5) dans screen.mode.
_DECCKM = 1 << 5

_MAX_READ = 65536
_CHUNK = 16384
_GLYPH_CACHE_MAX = 4000
_HISTORY = 1000

_MSG_FIN = "[shell termine — Entree pour relancer]"

# Palette ANSI (proche de xterm / VGA adoucie)
_NAMED = {
    "black": (0, 0, 0), "red": (205, 49, 49), "green": (13, 188, 121),
    "brown": (229, 229, 16), "yellow": (229, 229, 16),
    "blue": (36, 114, 200), "magenta": (188, 63, 188), "cyan": (17, 168, 205),
    "white": (229, 229, 229),
    "brightblack": (102, 102, 102), "brightred": (241, 76, 76),
    "brightgreen": (35, 209, 139), "brightbrown": (245, 245, 67),
    "brightyellow": (245, 245, 67), "brightblue": (59, 142, 234),
    "brightmagenta": (214, 112, 214), "brightcyan": (41, 184, 219),
    "brightwhite": (255, 255, 255),
}
_BRIGHT_OF = {
    "black": "brightblack", "red": "brightred", "green": "brightgreen",
    "brown": "brightbrown", "yellow": "brightyellow", "blue": "brightblue",
    "magenta": "brightmagenta", "cyan": "brightcyan", "white": "brightwhite",
}

# touches speciales : (sans application, avec application)
_CURSEURS = {
    pygame.K_UP: "A", pygame.K_DOWN: "B", pygame.K_RIGHT: "C",
    pygame.K_LEFT: "D",
}
_FIXES = {
    pygame.K_HOME: "\x1b[1~", pygame.K_END: "\x1b[4~",
    pygame.K_INSERT: "\x1b[2~", pygame.K_DELETE: "\x1b[3~",
    pygame.K_PAGEUP: "\x1b[5~", pygame.K_PAGEDOWN: "\x1b[6~",
    pygame.K_F6: "\x1b[17~", pygame.K_F7: "\x1b[18~", pygame.K_F8: "\x1b[19~",
    pygame.K_F9: "\x1b[20~", pygame.K_F10: "\x1b[21~",
    pygame.K_F11: "\x1b[23~", pygame.K_F12: "\x1b[24~",
}
_CTRL_SPECIAUX = {
    pygame.K_SPACE: "\x00", pygame.K_AT: "\x00", pygame.K_2: "\x00",
    pygame.K_LEFTBRACKET: "\x1b", pygame.K_BACKSLASH: "\x1c",
    pygame.K_RIGHTBRACKET: "\x1d", pygame.K_CARET: "\x1e",
    pygame.K_6: "\x1e", pygame.K_UNDERSCORE: "\x1f", pygame.K_MINUS: "\x1f",
    pygame.K_SLASH: "\x1f",
}


class _Screen(pyte.HistoryScreen):
    """HistoryScreen qui repond aux requetes du terminal (DA, DSR)."""

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self.reponse = None

    def write_process_input(self, data):
        if self.reponse is not None:
            try:
                self.reponse(data.encode("utf-8"))
            except Exception:
                pass


def _hex_rgb(s):
    try:
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    except Exception:
        return None


class TerminalView:
    def __init__(self, rect, font, colors=None, shell=None):
        self.rect = pygame.Rect(rect)
        self.font = font
        self.cw, self.ch_ = font.size("M")
        self.lh = max(font.get_linesize(), 1)
        self.cw = max(self.cw, 1)
        colors = colors or {}
        self.bg = tuple(colors.get("bg", (12, 16, 22)))
        self.fg = tuple(colors.get("fg", (232, 236, 241)))
        self.shell = list(shell) if shell else None
        self.cols = max(self.rect.w // self.cw, 2)
        self.rows = max(self.rect.h // self.lh, 2)
        self._pad_x = 0
        self._pad_y = 0

        self.pid = None
        self.fd = None
        self._alive = False
        self._exited = False
        self._status = None

        self.screen = _Screen(self.cols, self.rows, history=_HISTORY,
                              ratio=0.5)
        self.stream = pyte.ByteStream(self.screen)
        self.screen.reponse = self._write_bytes

        self._surf = pygame.Surface((self.cols * self.cw, self.rows * self.lh))
        self._surf.fill(self.bg)
        self._cache = {}
        self._full_redraw = True
        self._changed = True
        self._last_cursor = None
        self._blink_t = time.time()

    # ------------------------------------------------------------ process
    @property
    def alive(self):
        return self._alive

    def _argv(self):
        if self.shell:
            return self.shell
        if os.path.exists("/bin/bash"):
            return ["/bin/bash", "-l"]
        return ["/bin/sh"]

    def start(self):
        if self._alive:
            return
        argv = self._argv()
        env = dict(os.environ)
        env["TERM"] = "linux"
        env.pop("COLORTERM", None)
        env.setdefault("LANG", "C.UTF-8")
        env["COLUMNS"] = str(self.cols)
        env["LINES"] = str(self.rows)
        home = env.get("HOME") or "/root"
        if not os.path.isdir(home):
            home = "/"
        env.setdefault("HOME", home)
        # Reinitialise l'ecran pour une nouvelle session
        self.stream.feed(b"\x1bc")
        self._exited = False
        pid, fd = os.forkpty()
        if pid == 0:  # enfant
            try:
                os.chdir(home)
                for s in (signal.SIGINT, signal.SIGQUIT, signal.SIGTSTP,
                          signal.SIGPIPE, signal.SIGCHLD):
                    signal.signal(s, signal.SIG_DFL)
                os.execvpe(argv[0], argv, env)
            except Exception:
                try:
                    os.execvpe("/bin/sh", ["/bin/sh"], env)
                except Exception:
                    pass
            os._exit(127)
        self.pid = pid
        self.fd = fd
        self._alive = True
        self._set_winsize()
        fl = fcntl.fcntl(fd, fcntl.F_GETFL)
        fcntl.fcntl(fd, fcntl.F_SETFL, fl | os.O_NONBLOCK)
        self._full_redraw = True
        self._changed = True

    def _set_winsize(self):
        if self.fd is None:
            return
        try:
            fcntl.ioctl(self.fd, termios.TIOCSWINSZ,
                        struct.pack("HHHH", self.rows, self.cols,
                                    self.rect.w, self.rect.h))
        except OSError:
            pass

    def _write_bytes(self, data):
        if not self._alive or self.fd is None or not data:
            return
        try:
            while data:
                n = os.write(self.fd, data)
                data = data[n:]
        except BlockingIOError:
            pass  # tampon plein : on abandonne le reste
        except OSError:
            pass

    def _reap(self):
        """Termine la session (fd ferme, enfant recolte)."""
        if self.fd is not None:
            try:
                os.close(self.fd)
            except OSError:
                pass
            self.fd = None
        if self.pid is not None:
            try:
                for _ in range(20):
                    r, st = os.waitpid(self.pid, os.WNOHANG)
                    if r:
                        self._status = st
                        break
                    time.sleep(0.01)
                else:
                    os.kill(self.pid, signal.SIGKILL)
                    os.waitpid(self.pid, 0)
            except (ChildProcessError, OSError):
                pass
            self.pid = None
        self._alive = False

    def stop(self):
        if self.pid is not None:
            try:
                os.kill(self.pid, signal.SIGHUP)
            except OSError:
                pass
        self._reap()

    def _on_exit(self):
        self._reap()
        self._exited = True
        self.stream.feed(("\r\n\x1b[33m" + _MSG_FIN + "\x1b[0m\r\n")
                         .encode("utf-8"))

    # --------------------------------------------------------------- IO
    def update(self):
        changed = False
        if self._alive and self.fd is not None:
            total = 0
            try:
                while total < _MAX_READ:
                    r, _, _ = select.select([self.fd], [], [], 0)
                    if not r:
                        break
                    try:
                        data = os.read(self.fd, _CHUNK)
                    except BlockingIOError:
                        break
                    except OSError as e:
                        if e.errno == errno.EINTR:
                            continue
                        data = b""  # EIO : fin du shell
                    if not data:
                        self._on_exit()
                        changed = True
                        break
                    total += len(data)
                    self.stream.feed(data)
                    changed = True
            except (ValueError, OSError):
                self._on_exit()
                changed = True
            if self._alive and self.pid is not None:
                try:
                    r, st = os.waitpid(self.pid, os.WNOHANG)
                    if r:
                        self._status = st
                        # vider ce qui reste puis finir
                        self._on_exit()
                        changed = True
                except ChildProcessError:
                    self._on_exit()
                    changed = True
        # Curseur clignotant
        cur = self._cursor_visible()
        if cur != self._last_cursor:
            self._last_cursor = cur
            changed = True
        if self._changed:
            changed = True
            self._changed = False
        return changed

    def _cursor_visible(self):
        if not self._alive:
            return False
        return int((time.time() - self._blink_t) * 2) % 2 == 0

    # ------------------------------------------------------------ events
    def _scrolled(self):
        h = self.screen.history
        return h.position < h.size

    def _to_bottom(self):
        n = 0
        while self._scrolled() and n < 5000:
            self.screen.next_page()
            n += 1
        self._full_redraw = True

    def _send(self, s):
        if self._scrolled():
            self._to_bottom()
        self._blink_t = time.time()
        self._write_bytes(s.encode("utf-8"))

    def handle_event(self, ev):
        if ev.type == pygame.TEXTINPUT:
            if not ev.text:
                return False
            if not self._alive:
                return True
            self._send(ev.text)
            return True
        if ev.type != pygame.KEYDOWN:
            return False
        key = ev.key
        widget = getattr(ev, "widget", 0)
        if not self._alive:
            if key in (pygame.K_RETURN, pygame.K_KP_ENTER) and self._exited:
                self.start()
            return True

        shift = bool(widget & pygame.KMOD_SHIFT)
        ctrl = bool(widget & pygame.KMOD_CTRL)
        altgr = bool(widget & (pygame.KMOD_RALT | pygame.KMOD_MODE))
        lalt = bool(widget & pygame.KMOD_LALT) and not altgr

        # Defilement de l'historique
        if shift and key in (pygame.K_PAGEUP, pygame.K_PAGEDOWN):
            if key == pygame.K_PAGEUP:
                self.screen.prev_page()
            else:
                self.screen.next_page()
            self._full_redraw = True
            self._changed = True
            return True

        out = None
        if key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            out = "\r"
        elif key == pygame.K_BACKSPACE:
            out = "\x7f"
        elif key == pygame.K_TAB:
            out = "\x1b[Z" if shift else "\t"
        elif key == pygame.K_ESCAPE:
            out = "\x1b"
        elif key in _CURSEURS:
            app = _DECCKM in self.screen.mode
            c = _CURSEURS[key]
            if ctrl:
                out = "\x1b[1;5" + c
            elif lalt:
                out = "\x1b[1;3" + c
            else:
                out = ("\x1bO" if app else "\x1b[") + c
        elif key in _FIXES:
            out = _FIXES[key]
        elif ctrl and not altgr:
            if key in _CTRL_SPECIAUX:
                out = _CTRL_SPECIAUX[key]
            elif pygame.K_a <= key <= pygame.K_z:
                out = chr(key - pygame.K_a + 1)
            if out is not None and lalt:
                out = "\x1b" + out
        elif lalt:
            # Alt gauche + caractere imprimable -> ESC + char
            ch = getattr(ev, "unicode", "") or ""
            if not ch and 32 <= key < 127:
                ch = chr(key)
            if ch and ch.isprintable():
                out = "\x1b" + ch
        if out is None:
            # Touche imprimable (texte via TEXTINPUT) ou inconnue
            return False
        self._send(out)
        return True

    # ---------------------------------------------------------- rendu
    def _color(self, name, default):
        if name == "default":
            return default
        c = _NAMED.get(name)
        if c is not None:
            return c
        if len(name) == 6:
            c = _hex_rgb(name)
            if c is not None:
                return c
        return default

    def _glyph(self, ch, fg, bg, bold, under):
        key = (ch, fg, bg, bold, under)
        g = self._cache.get(key)
        if g is None:
            if len(self._cache) > _GLYPH_CACHE_MAX:
                self._cache.clear()
            f = self.font
            try:
                g = f.render(ch, True, fg, bg).convert()
            except Exception:
                g = pygame.Surface((self.cw, self.lh))
                g.fill(bg)
            if g.get_width() != self.cw or g.get_height() != self.lh:
                s = pygame.Surface((self.cw, self.lh))
                s.fill(bg)
                s.blit(g, (0, 0))
                g = s
            if under:
                y = self.lh - 2
                pygame.draw.line(g, fg, (0, y), (self.cw - 1, y))
            self._cache[key] = g
        return g

    def _attrs(self, c):
        fgn, bgn = c.fg, c.bg
        bold = c.bold
        if bold and fgn in _BRIGHT_OF:
            fgn = _BRIGHT_OF[fgn]  # gras = couleur vive (pas de police grasse)
        fg = self._color(fgn, self.fg)
        bg = self._color(bgn, self.bg)
        if c.reverse:
            fg, bg = bg, fg
        return fg, bg, c.underscore

    def _render_line(self, y):
        scr = self.screen
        line = scr.buffer[y]
        cw, lh = self.cw, self.lh
        surf = self._surf
        py = y * lh
        blit = surf.blit
        fgd, bgd = self.fg, self.bg
        # fond de ligne
        surf.fill(bgd, (0, py, self.cols * cw, lh))
        for x in range(self.cols):
            c = line[x]
            d = c.data
            if (c.bg == "default" and not c.reverse and not c.underscore
                    and (d == " " or d == "")):
                continue
            fg, bg, under = self._attrs(c)
            if d == "":  # moitie droite d'un caractere large
                d = " "
            blit(self._glyph(d, fg, bg, False, under), (x * cw, py))

    def draw(self, surface):
        scr = self.screen
        if self._full_redraw:
            scr.dirty.update(range(self.rows))
            self._full_redraw = False
        if scr.dirty:
            dirty = sorted(scr.dirty)
            scr.dirty.clear()
            for y in dirty:
                if 0 <= y < self.rows:
                    self._render_line(y)
        surface.fill(self.bg, self.rect)
        clip = surface.get_clip()
        surface.set_clip(self.rect.clip(clip))
        surface.blit(self._surf, (self.rect.x + self._pad_x,
                                  self.rect.y + self._pad_y))
        # curseur (bloc inverse) dessine hors surface interne
        if (self._alive and self._last_cursor is not False
                and not scr.cursor.hidden and not self._scrolled()):
            cx, cy = scr.cursor.x, scr.cursor.y
            if 0 <= cx < self.cols and 0 <= cy < self.rows:
                c = scr.buffer[cy][cx]
                fg, bg, under = self._attrs(c)
                d = c.data if c.data else " "
                g = self._glyph(d, bg if bg != fg else self.bg,
                                fg if bg != fg else self.fg, False, False)
                surface.blit(g, (self.rect.x + self._pad_x + cx * self.cw,
                                 self.rect.y + self._pad_y + cy * self.lh))
        surface.set_clip(clip)
