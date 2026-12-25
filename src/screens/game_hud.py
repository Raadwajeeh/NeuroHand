"""Drawing code for the game screen: camera view, nav bars, keyboard and cursor."""

import math

import pygame

from src.gameplay.board_layout import BACKSPACE
from src.ui.i18n import t
from src.ui.theme import TEXT, MUTED, ACCENT, GOOD, DIVIDER, DANGER
from src.ui.widgets import draw_label
from .cam_view import (
    render_single_camera_raw,
    render_two_cameras_raw,
    render_single_camera,
    render_two_cameras,
)


class GameHudMixin:
    """Draws the game screen. Contains no game logic."""

    def _draw_hud_panel(self, x, y, w, h, pid, color):
        panel = pygame.Surface((w, h), pygame.SRCALPHA)
        panel.fill((10, 12, 18, 150))
        pygame.draw.rect(panel, (255, 255, 255, 60), pygame.Rect(0, 0, w, h), width=2, border_radius=16)
        self.screen.blit(panel, (x, y))

        pl = self.game.p[pid]
        acc = int(self.game.accuracy(pid) * 100)
        score = self.game.score(pid)
        elapsed = self.game.elapsed

        draw_label(self.screen, f"P{pid+1}", self.h2, color, (x + 14, y + 10))
        draw_label(self.screen, f"{t(self.session.lang,'target')}: {self.game.target}", self.body, TEXT, (x + 14, y + 44))
        draw_label(self.screen, f"{t(self.session.lang,'typed')}: {pl.typed}", self.body, TEXT, (x + 14, y + 72))
        draw_label(self.screen, f"{t(self.session.lang,'time')}: {elapsed:.1f}s", self.body, MUTED, (x + 14, y + 100))
        draw_label(self.screen, f"{t(self.session.lang,'chars')}: {len(pl.typed)}/{len(self.game.target)}", self.body, MUTED, (x + 14, y + 128))
        draw_label(self.screen, f"{t(self.session.lang,'deletes')}: {pl.deletes}", self.body, MUTED, (x + 14, y + 156))
        draw_label(self.screen, f"{t(self.session.lang,'accuracy')}: {acc}%", self.body, MUTED, (x + 14, y + 184))
        draw_label(self.screen, f"{t(self.session.lang,'score')}: {score:.1f}", self.body, MUTED, (x + 14, y + 212))

    def _measure_word_banner(self, word: str, typed: str, font_big: pygame.font.Font):
        """Compute ArcadeFX word banner size so we can center it inside a Nav Bar."""
        if not word:
            return 0, 0
        padx, pady = 18, 14
        text_w = 0
        text_h = 0
        for i, ch in enumerate(word):
            # Render per-letter like ArcadeFX does (width can vary per glyph).
            col = (255, 255, 255)
            if i < len(typed):
                col = (124, 255, 170) if word.startswith(typed[: i + 1]) else (255, 153, 88)
            rs = font_big.render(ch, True, col)
            text_w += rs.get_width()
            text_h = max(text_h, rs.get_height())
        bw = text_w + padx * 2
        bh = text_h + pady * 2
        return bw, bh

    def _draw_home_button(self, pid: int, hovered_key):
        if pid >= len(self.home_btn_rects):
            return
        rect = self.home_btn_rects[pid]

        is_h = (hovered_key == "__HOME__")
        btn = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
        btn.fill((18, 22, 34, 175 if not is_h else 230))
        pygame.draw.rect(btn, (255, 255, 255, 90), btn.get_rect(), width=2, border_radius=14)
        self.screen.blit(btn, rect.topleft)

        label = self.small.render(t(self.session.lang, "home"), True, TEXT)
        self.screen.blit(label, label.get_rect(center=rect.center))

    def _draw_restart_button(self, pid: int, hovered_key):
        if pid >= len(self.restart_btn_rects):
            return
        rect = self.restart_btn_rects[pid]

        is_h = (hovered_key == "__RESTART__")
        btn = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
        # slightly less prominent than HOME but still clearly clickable
        btn.fill((18, 22, 34, 160 if not is_h else 220))
        pygame.draw.rect(btn, (255, 255, 255, 80), btn.get_rect(), width=2, border_radius=14)
        self.screen.blit(btn, rect.topleft)

        label = self.small.render(t(self.session.lang, "restart"), True, TEXT)
        self.screen.blit(label, label.get_rect(center=rect.center))

    def _draw_nav_bar(self, pid: int, rect: pygame.Rect, color):
        """Per-player top Nav Bar. Word is centered with ArcadeFX animations per player."""
        bar = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
        a = 120 if self.focus_mode else 170
        b = 40 if self.focus_mode else 70
        bar.fill((10, 12, 18, a))
        pygame.draw.rect(bar, (255, 255, 255, b), bar.get_rect(), width=2 if not self.focus_mode else 1, border_radius=18)
        self.screen.blit(bar, rect.topleft)

        pl = self.game.p[pid]
        acc = int(self.game.accuracy(pid) * 100)
        score = self.game.score(pid)
        progress = f"{len(pl.typed)}/{len(self.game.target)}"

        # Left block
        lx = rect.x + 16
        ly = rect.y + 10
        draw_label(self.screen, f"P{pid+1}", self.h2, color, (lx, ly))
        draw_label(self.screen, f"{t(self.session.lang,'score')} {score:.1f}", self.small, TEXT, (lx, ly + 34))

        # Challenge: show time left
        if self.mode == "challenge" and self.game.time_limit is not None:
            left = max(0.0, float(self.game.time_limit) - float(self.game.elapsed))
            tl = f"{t(self.session.lang,'time_left')} {left:.0f}s"
            draw_label(self.screen, tl, self.small, MUTED, (lx, ly + 60))

        # Right block
        rx = rect.right - 16
        acc_lbl = f"{t(self.session.lang,'acc')} {acc}%"
        chars_lbl = f"{t(self.session.lang,'chars')} {progress}"
        draw_label(self.screen, acc_lbl, self.small, TEXT, (rx - self.small.size(acc_lbl)[0], ly))
        draw_label(self.screen, chars_lbl, self.small, MUTED, (rx - self.small.size(chars_lbl)[0], ly + 34))

        # Center word banner (animated, per player)
        word = self.game.target
        typed = pl.typed
        bw, bh = self._measure_word_banner(word, typed, self.big_word)
        if bw > 0 and bh > 0:
            bx = rect.x + (rect.width - bw) // 2
            by = rect.y + (rect.height - bh) // 2

            # Feedback transforms (pulse/shake/wave)
            if self.word_shake[pid] > 0:
                amp = 6 * self.word_shake[pid]
                bx += int(math.sin(self.arcade_fx.t * 40) * amp)
                by += int(math.cos(self.arcade_fx.t * 44) * amp)
            if self.word_pulse[pid] > 0:
                by -= int(6 * self.word_pulse[pid])

            self.arcade_fx.draw_word_banner(self.screen, word, typed, bx, by, self.big_word)

            # Completion wave: subtle translucent sweep over the banner
            if self.word_wave[pid] > 0:
                wv = self.word_wave[pid]
                sweep = int((1.0 - wv) * (bw + 80)) - 40
                wave = pygame.Surface((bw, bh), pygame.SRCALPHA)
                pygame.draw.rect(wave, (255, 255, 255, int(90 * wv)), pygame.Rect(sweep, 0, 60, bh), border_radius=18)
                self.screen.blit(wave, (bx, by), special_flags=pygame.BLEND_RGBA_ADD)

            # Progress dots (●●●○○) under the banner
            total = max(1, len(word))
            done = min(len(typed), total)
            dot_r = 5
            gap = 10
            row_w = total * (dot_r * 2) + (total - 1) * gap
            dx0 = rect.x + (rect.width - row_w) // 2
            dy0 = rect.bottom - 16
            for i in range(total):
                cx = dx0 + i * (dot_r * 2 + gap) + dot_r
                if i < done:
                    pygame.draw.circle(self.screen, TEXT, (cx, dy0), dot_r)
                else:
                    pygame.draw.circle(self.screen, TEXT, (cx, dy0), dot_r, width=2)

    def draw(self):
        # Background = camera only (landscape)
        if self.players == 1:
            trk = self.session.tracker_left
            frame = trk.get_frame() if trk else None
            if self.debug_mode:
                hands = trk.get_hands() if trk else []
                render_single_camera(self.screen, frame, hands, (0, 0, self.w, self.h))
            else:
                render_single_camera_raw(self.screen, frame, (0, 0, self.w, self.h), rotate_portrait=False)
        else:
            tL = self.session.tracker_left
            tR = self.session.tracker_right
            frameL = tL.get_frame() if tL else None
            frameR = tR.get_frame() if tR else None
            if self.debug_mode:
                handsL = tL.get_hands() if tL else []
                handsR = tR.get_hands() if tR else []
                render_two_cameras(self.screen, frameL, handsL, frameR, handsR, (0, 0, self.w, self.h))
            else:
                render_two_cameras_raw(self.screen, frameL, frameR, (0, 0, self.w, self.h), rotate_portrait=False)
            pygame.draw.line(self.screen, DIVIDER, (self.half_w, 0), (self.half_w, self.h), 3)

        # Visual overlay: keep it very light in Focus Mode
        if not self.focus_mode:
            self.arcade_fx.draw_background_overlay(self.screen)
        else:
            # subtle vignette only (no stripes)
            v = pygame.Surface((self.w, self.h), pygame.SRCALPHA)
            v.fill((0, 0, 0, 30))
            self.screen.blit(v, (0, 0))
        self.arcade_fx.draw_particles(self.screen)

        # Top Nav Bars (balanced per player)
        if self.players == 1:
            self._draw_nav_bar(0, pygame.Rect(12, 10, self.w - 24, self.nav_h), ACCENT)
        else:
            self._draw_nav_bar(0, pygame.Rect(12, 10, self.half_w - 24, self.nav_h), ACCENT)
            self._draw_nav_bar(1, pygame.Rect(self.half_w + 12, 10, self.half_w - 24, self.nav_h), GOOD)

        # Keyboard overlay + Home buttons
        for pid in (0,) if self.players == 1 else (0, 1):
            hovered = self._hovered_key(pid, self.cursor[pid])

            # Learning hint: next correct key
            hint_ch = self._next_char(pid) if self.mode == "learning" else None

            # Home button sits above gameplay UI and is clickable via the same fist-click.
            self._draw_home_button(pid, hovered)

            # Restart button (same interaction as keys/buttons)
            self._draw_restart_button(pid, hovered)

            for key, rect in self.keys[pid]:
                is_h = (hovered == key)
                is_hint = (hint_ch is not None and key == hint_ch)
                ksurf = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
                base_a = 120 if self.focus_mode else 170
                hover_a = 200 if self.focus_mode else 210
                hint_a = 175 if self.focus_mode else 190
                a = hover_a if is_h else (hint_a if is_hint else base_a)
                ksurf.fill((18, 22, 34, a))
                # minimal borders in Focus Mode (less clutter)
                br_a = 55 if (is_h or is_hint) else (35 if self.focus_mode else 80)
                pygame.draw.rect(ksurf, (255, 255, 255, br_a), pygame.Rect(0, 0, rect.width, rect.height), width=1 if self.focus_mode else 2, border_radius=14)
                # glow for hint key
                if is_hint:
                    pygame.draw.rect(ksurf, (124, 255, 170, 70), pygame.Rect(2, 2, rect.width - 4, rect.height - 4), width=0, border_radius=12)
                self.screen.blit(ksurf, rect.topleft)

                # Backspace label: show a real word instead of a glyph that may not exist in the font.
                disp = t(self.session.lang, "delete_key") if key == BACKSPACE else key
                label = self.mono.render(disp, True, TEXT)
                self.screen.blit(label, label.get_rect(center=rect.center))

            # Cursor (Arcade Hero) - visual only
            x, y = self.cursor[pid]
            color = ACCENT if pid == 0 else GOOD
            self.arcade_fx.draw_cursor(self.screen, pid, (x, y), color)

        # Camera errors
        errL = (self.session.tracker_left.get_error() if self.session.tracker_left else None)
        errR = (self.session.tracker_right.get_error() if self.session.tracker_right else None)
        if errL:
            draw_label(self.screen, f"Left camera error: {errL}", self.small, DANGER, (20, self.h - 30))
        if self.players == 2 and errR:
            draw_label(self.screen, f"Right camera error: {errR}", self.small, DANGER, (self.half_w + 20, self.h - 30))
