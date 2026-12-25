import pygame

from src.gameplay.board_layout import KEY_ROWS, BACKSPACE
from src.gameplay.word_game import WordGame
from src.hand.filters import OneEuroFilter2D, OneEuroParams
from src.ui.arcade_fx import ArcadeFX
from src.ui.font import get_fonts
from .base import ScreenBase
from .game_hud import GameHudMixin
from .game_input import GameInputMixin, InputFSM


class GameScreen(GameInputMixin, GameHudMixin, ScreenBase):
    """Main game screen: owns the round state, rules and screen flow."""

    def __init__(self, router):
        super().__init__(router)
        self.title, self.h2, self.body, self.small, self.mono = get_fonts()
        self.big_word = pygame.font.SysFont("Segoe UI", 64, bold=True)
        self.w, self.h = self.screen.get_width(), self.screen.get_height()
        self.half_w = self.w // 2
        self.players = self.session.player_count

        # audio: switch to game music
        if self.session.audio:
            self.session.audio.play_music("game")

        # Game feel mode
        self.mode = getattr(self.session, "game_mode", "learning")
        # Challenge feels stricter: timer + stronger mistake penalty
        time_limit = 35.0 if self.mode == "challenge" else None
        mistake_w = 1.0 if self.mode == "challenge" else 0.5
        # Word list depends on current language (en/nl)
        self.game = WordGame(lang=self.session.lang, mistake_weight=mistake_w, time_limit=time_limit)

        # Cursor start position:
        # Put it in a neutral, comfortable area (not on top of the keyboard)
        # to prevent accidental selection at round start.
        start_y = self.h * 0.45
        if self.players == 1:
            self.cursor = [(self.w * 0.5, start_y), (0, 0)]
        else:
            self.cursor = [(self.half_w * 0.5, start_y), (self.half_w * 1.5, start_y)]

        # Cursor smoothing (post-integrator) + hand smoothing (pre-delta)
        # Goal: smooth movement without jitter, especially during slow motion.
        # Filters tuned for "fast but stable" gameplay:
        # - slightly higher min_cutoff reduces lag
        # - higher beta keeps it responsive during quick moves
        cursor_params = OneEuroParams(min_cutoff=1.6, beta=0.030, d_cutoff=1.0)
        hand_params = OneEuroParams(min_cutoff=1.2, beta=0.030, d_cutoff=1.0)
        self.filters = [OneEuroFilter2D(cursor_params), OneEuroFilter2D(cursor_params)]
        self.hand_filters = [OneEuroFilter2D(hand_params), OneEuroFilter2D(hand_params)]

        # Micro deadzone (normalized) to kill tiny tremor.
        self.HAND_DEADZONE = 0.0018

        # Faster selection: fewer frames required to confirm fist/open.
        self.FIST_HOLD_FRAMES = 2
        self.OPEN_RESET_FRAMES = 1
        self.fsm = [InputFSM(), InputFSM()]

        self.keys = [[], []]
        self._build_keyboards()

        self._ended = False

        # Debug / visual aid mode (toggle with D): shows landmarks & connections.
        self.debug_mode = False

        # Interaction-zone expansion: lets players reach screen edges without
        # physically stretching their arm too far.
        self.zone_pad = 0.12


        # Relative cursor control (mouse-like): we integrate hand deltas instead of mapping absolute hand position.
        self.hand_prev = [None, None]  # per player: (hx, hy) in normalized interaction-zone space
        self.REL_GAIN = 2.2            # sensitivity multiplier (tune feel)
        self.RECENTER_JUMP = 0.18      # normalized jump threshold to treat as re-center (no cursor move)
        # Arcade visuals (Kids Mode) - visual only
        self.arcade_fx = ArcadeFX(self.w, self.h)

        # Focus UI (reduces clutter over camera)
        self.focus_mode = True

        # Word feedback animations (per player)
        self.word_pulse = [0.0, 0.0]  # correct letter pop
        self.word_shake = [0.0, 0.0]  # wrong letter shake
        self.word_wave  = [0.0, 0.0]  # completion wave

        # Soft-magnet tuning (learning mode)
        self.MAGNET_RADIUS = 150.0
        self.MAGNET_STRENGTH = 0.18

        # hover sound tracking
        self.last_hover = [None, None]
        self.hover_cd = [0.0, 0.0]

        # Top UI (Nav Bars + Home buttons)
        # UI/layout only. We keep hand tracking + cursor math untouched.
        self.nav_h = int(self.h * 0.11)
        self.home_btn_rects = []  # per player (or single)
        self.restart_btn_rects = []
        self._rebuild_top_ui()

    def _rebuild_top_ui(self):
        """Build top UI rects (Home/Restart buttons)."""
        btn_w = 126
        btn_h = 42
        margin = 14
        self.home_btn_rects = []
        self.restart_btn_rects = []
        if self.players == 1:
            self.home_btn_rects.append(pygame.Rect(margin, margin, btn_w, btn_h))
            self.restart_btn_rects.append(pygame.Rect(self.w - margin - btn_w, margin, btn_w, btn_h))
        else:
            # One button inside each half so both players can click it.
            self.home_btn_rects.append(pygame.Rect(margin, margin, btn_w, btn_h))
            self.home_btn_rects.append(pygame.Rect(self.half_w + margin, margin, btn_w, btn_h))

            self.restart_btn_rects.append(pygame.Rect(self.half_w - margin - btn_w, margin, btn_w, btn_h))
            self.restart_btn_rects.append(pygame.Rect(self.w - margin - btn_w, margin, btn_w, btn_h))

    def _restart_round(self):
        """Restart current round without leaving the game screen."""
        self.game.restart_round(keep_word=True)
        self._ended = False

        # Reset interaction state
        self.hand_prev = [None, None]
        for f in self.filters:
            f.reset()
        for hf in self.hand_filters:
            hf.reset()
        self.fsm = [InputFSM(), InputFSM()]
        self.last_hover = [None, None]
        self.hover_cd = [0.0, 0.0]

        # Reset visuals (purely cosmetic)
        if hasattr(self.arcade_fx, "reset"):
            self.arcade_fx.reset()

        # Re-center cursor(s) in a neutral zone (not on the keyboard)
        start_y = self.h * 0.45
        if self.players == 1:
            self.cursor[0] = (self.w * 0.5, start_y)
        else:
            self.cursor[0] = (self.half_w * 0.5, start_y)
            self.cursor[1] = (self.half_w * 1.5, start_y)

        if self.session.audio:
            self.session.audio.sfx("select")

    def _go_home(self):
        from .welcome import WelcomeScreen
        if self.session.audio:
            self.session.audio.play_music("welcome")
        self.router.go(WelcomeScreen(self.router))

    def _build_keyboards(self):
        self.keys = [[], []]
        top = int(self.h * 0.62)
        key_w, key_h = 62, 54
        gap = 10

        if self.players == 1:
            for row_i, row in enumerate(KEY_ROWS):
                row_w = len(row) * key_w + (len(row) - 1) * gap
                x = (self.w - row_w) // 2
                y = top + row_i * (key_h + gap)
                for col_i, ch in enumerate(row):
                    self.keys[0].append((ch, pygame.Rect(x + col_i * (key_w + gap), y, key_w, key_h)))
            self.keys[0].append((BACKSPACE, pygame.Rect((self.w - 220) // 2, top + 3 * (key_h + gap), 220, key_h)))
        else:
            for pid in (0, 1):
                base_x = pid * self.half_w
                for row_i, row in enumerate(KEY_ROWS):
                    row_w = len(row) * key_w + (len(row) - 1) * gap
                    x = base_x + (self.half_w - row_w) // 2
                    y = top + row_i * (key_h + gap)
                    for col_i, ch in enumerate(row):
                        self.keys[pid].append((ch, pygame.Rect(x + col_i * (key_w + gap), y, key_w, key_h)))
                self.keys[pid].append((BACKSPACE, pygame.Rect(base_x + (self.half_w - 220) // 2, top + 3 * (key_h + gap), 220, key_h)))

    def handle_event(self, event):
        if event.type == pygame.KEYDOWN and event.key == pygame.K_d:
            self.debug_mode = not self.debug_mode
            return

        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            # Quick exit to home (also available via the on-screen Home button).
            self._go_home()

    def update(self, dt):
        self.game.step_time(dt)
        self.arcade_fx.update(dt)

        # decay word feedback animations
        for i in (0, 1):
            self.word_pulse[i] = max(0.0, self.word_pulse[i] - dt * 6.0)
            self.word_shake[i] = max(0.0, self.word_shake[i] - dt * 5.0)
            self.word_wave[i] = max(0.0, self.word_wave[i] - dt * 2.0)
        if self.players == 1:
            trk = self.session.tracker_left
            hands = trk.get_hands() if trk else []
            h = self._pick_hand_any(hands, pid=0)

            # Relative (delta-based) cursor control: no absolute jumps when the hand re-centers.
            if h is not None and h.state == "open" and self.fsm[0].mode == "move":
                self._update_cursor_relative(0, h, dt, 0, self.w - 1, allow_move=True)
            else:
                # Latch position without moving cursor (supports re-centering).
                self._update_cursor_relative(0, h, dt, 0, self.w - 1, allow_move=False)

            self._update_hover_sound(0, dt)
            self._apply_fsm(0, h)

        else:
            tL = self.session.tracker_left
            tR = self.session.tracker_right
            handsL = tL.get_hands() if tL else []
            handsR = tR.get_hands() if tR else []

            h0 = self._pick_hand_any(handsL, pid=0)
            h1 = self._pick_hand_any(handsR, pid=1)

            # Player 1: relative cursor control within left half.
            if h0 is not None and h0.state == "open" and self.fsm[0].mode == "move":
                self._update_cursor_relative(0, h0, dt, 0, self.half_w - 1, allow_move=True)
            else:
                self._update_cursor_relative(0, h0, dt, 0, self.half_w - 1, allow_move=False)

            # Player 2: relative cursor control within right half.
            if h1 is not None and h1.state == "open" and self.fsm[1].mode == "move":
                self._update_cursor_relative(1, h1, dt, self.half_w, self.w - 1, allow_move=True)
            else:
                self._update_cursor_relative(1, h1, dt, self.half_w, self.w - 1, allow_move=False)

            self._update_hover_sound(0, dt)
            self._update_hover_sound(1, dt)
            self._apply_fsm(0, h0)
            self._apply_fsm(1, h1)

        # Challenge mode can also end by time
        if self.mode == "challenge" and (not self._ended) and self.game.is_time_up():
            self._ended = True
            # winner by score (ties -> None)
            s0 = self.game.score(0)
            s1 = self.game.score(1) if self.players == 2 else -1e9
            winner = None
            if self.players == 1:
                winner = 0 if s0 > 0 else None
            else:
                if abs(s0 - s1) < 1e-6:
                    winner = None
                else:
                    winner = 0 if s0 > s1 else 1

            if self.session.audio:
                self.session.audio.sfx("win")

            self.session.last_result = {
                "mode": self.players,
                "target": self.game.target,
                "p1": self.game.p[0],
                "p2": self.game.p[1] if self.players == 2 else None,
                "winner": winner,
                "time": self.game.elapsed,
            }
            from .results import ResultsScreen
            self.router.go(ResultsScreen(self.router))
            return

        if self.game.is_round_over() and not self._ended:
            self._ended = True
            winner = self.game.winner()

            if self.session.audio:
                self.session.audio.sfx("win")
                if winner is not None:
                    self.session.audio.announce_winner(winner)

            self.session.last_result = {
                "mode": self.players,
                "target": self.game.target,
                "p1": self.game.p[0],
                "p2": self.game.p[1] if self.players == 2 else None,
                "winner": winner,
                "time": self.game.elapsed,
                            }
            from .results import ResultsScreen
            self.router.go(ResultsScreen(self.router))

    def _draw_target_word_big(self):
        """Big target word: upper-right, clear, no overlap with keyboard."""
        word = self.game.target
        if not word:
            return

        text = self.big_word.render(word, True, (255, 255, 255))
        pad_x, pad_y = 18, 10
        bg = pygame.Surface((text.get_width() + pad_x * 2, text.get_height() + pad_y * 2), pygame.SRCALPHA)
        bg.fill((10, 12, 18, 160))
        pygame.draw.rect(bg, (255, 255, 255, 70), bg.get_rect(), width=2, border_radius=18)

        # Top-right placement (visually centered within the upper-right area)
        margin = 24
        bx = self.w - margin - bg.get_width()
        by = margin
        self.screen.blit(bg, (bx, by))
        self.screen.blit(text, (bx + pad_x, by + pad_y))
