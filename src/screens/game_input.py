"""Hand input for the game screen: cursor movement, hover and fist-click."""

from src.gameplay.board_layout import BACKSPACE


def clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


class InputFSM:
    def __init__(self):
        self.mode = "move"   # move | freeze | clicked
        self.fist_frames = 0
        self.open_frames = 0
        self.locked_key = None


class GameInputMixin:
    """Translates tracked hands into cursor movement and key clicks."""

    def _map_interaction_zone(self, nx, ny):
        """Map normalized hand coords to a larger effective zone.

        With pad>0, the usable area becomes larger: you don't need to move your
        hand all the way to the camera edge to reach the screen edge.
        """
        p = self.zone_pad
        nx2 = (nx - p) / max(1e-6, (1.0 - 2.0 * p))
        ny2 = (ny - p) / max(1e-6, (1.0 - 2.0 * p))
        return clamp(nx2, 0.0, 1.0), clamp(ny2, 0.0, 1.0)

    def _map_to_cropped_view(self, nx: float, ny: float, frame_w: int, frame_h: int, target_w: int, target_h: int):
        """Match hand coords to the same center-crop used when rendering the camera.

        Camera feed is rendered via _fit_crop (center-crop to target aspect). If we
        use raw MediaPipe normalized coords (0..1) without applying the same crop,
        cursor vs. camera will feel "misaligned" near edges.
        """
        if frame_w <= 0 or frame_h <= 0 or target_w <= 0 or target_h <= 0:
            return clamp(nx, 0.0, 1.0), clamp(ny, 0.0, 1.0)

        src_ar = frame_w / float(frame_h)
        target_ar = target_w / float(target_h)

        # Mirror the exact logic in cam_view._fit_crop
        if src_ar > target_ar:
            new_w = int(frame_h * target_ar)
            x0 = max(0, (frame_w - new_w) // 2)
            x0n = x0 / float(frame_w)
            wn = new_w / float(frame_w)
            nx = (nx - x0n) / max(1e-6, wn)
        else:
            new_h = int(frame_w / target_ar)
            y0 = max(0, (frame_h - new_h) // 2)
            y0n = y0 / float(frame_h)
            hn = new_h / float(frame_h)
            ny = (ny - y0n) / max(1e-6, hn)

        return clamp(nx, 0.0, 1.0), clamp(ny, 0.0, 1.0)

    def _camera_crop_map(self, pid: int, nx: float, ny: float):
        """Apply crop compensation based on the actual camera frame & the area we render.

        - 1P: target area is full screen (w x h)
        - 2P: each camera is rendered into half screen (half_w x h)
        """
        if self.players == 1:
            trk = self.session.tracker_left
            frame = trk.get_frame() if trk else None
            if frame is None:
                return clamp(nx, 0.0, 1.0), clamp(ny, 0.0, 1.0)
            fh, fw = frame.shape[:2]
            return self._map_to_cropped_view(nx, ny, fw, fh, self.w, self.h)

        # 2 players
        if pid == 0:
            trk = self.session.tracker_left
            frame = trk.get_frame() if trk else None
        else:
            trk = self.session.tracker_right
            frame = trk.get_frame() if trk else None

        if frame is None:
            return clamp(nx, 0.0, 1.0), clamp(ny, 0.0, 1.0)

        fh, fw = frame.shape[:2]
        return self._map_to_cropped_view(nx, ny, fw, fh, self.half_w, self.h)

    def _hovered_key(self, pid, pos):
        x, y = pos

        # Home button (per-player in 2P, single in 1P)
        if pid < len(self.home_btn_rects):
            if self.home_btn_rects[pid].collidepoint((x, y)):
                return "__HOME__"

        # Restart button (per-player in 2P, single in 1P)
        if pid < len(self.restart_btn_rects):
            if self.restart_btn_rects[pid].collidepoint((x, y)):
                return "__RESTART__"

        for key, rect in self.keys[pid]:
            if rect.collidepoint((x, y)):
                return key
        return None

    def _next_char(self, pid: int):
        """Next correct character needed for this player (or None)."""
        pl = self.game.p[pid]
        if len(pl.typed) >= len(self.game.target):
            return None
        return self.game.target[len(pl.typed)]

    def _rect_for_char(self, pid: int, ch: str):
        if not ch:
            return None
        for k, r in self.keys[pid]:
            if k == ch:
                return r
        return None

    def _update_hover_sound(self, pid, dt):
        self.hover_cd[pid] = max(0.0, self.hover_cd[pid] - dt)
        key = self._hovered_key(pid, self.cursor[pid])
        if key != self.last_hover[pid]:
            self.last_hover[pid] = key
            if key is not None and self.hover_cd[pid] <= 0.0 and self.session.audio:
                self.session.audio.sfx("hover")
                self.arcade_fx.on_hover(pid)
                self.hover_cd[pid] = 0.06

    def _pick_hand_any(self, hands, pid=0):
        if not hands:
            return None
        cx, cy = self.cursor[pid]
        best, best_d = None, 1e18
        for h in hands:
            if not h.present:
                continue
            # Use the derived pointer position if available (reacts to rotation).
            hx = getattr(h, "px", h.cx)
            hy = getattr(h, "py", h.cy)
            px, py = hx * self.w, hy * self.h
            d = (px - cx) ** 2 + (py - cy) ** 2
            if d < best_d:
                best_d = d
                best = h
        return best

    def _move_cursor(self, pid, nx, ny, dt):
        cx, cy = self.filters[pid].filter(nx, ny, dt)
        self.cursor[pid] = (cx, cy)

    def _click_key(self, pid, key):
        if key is None:
            return

        if key == "__HOME__":
            # End current round and go straight to home.
            self._go_home()
            return

        if key == "__RESTART__":
            self._restart_round()
            return

        if key == BACKSPACE:
            deleted = self.game.backspace(pid)
            if deleted and self.session.audio:
                self.session.audio.sfx("backspace")
            self.arcade_fx.on_click(pid, self.cursor[pid])
            return

        # Normal character
        pl = self.game.p[pid]
        was_done = pl.done
        before = pl.typed
        completed = self.game.try_add_char(pid, key)
        after = pl.typed

        # Word feedback (UI only)
        if (not was_done) and (after != before):
            if self.game.target.startswith(after):
                self.word_pulse[pid] = 1.0
            else:
                self.word_shake[pid] = 1.0

        if self.session.audio and (not was_done):
            # play typing only if it actually changed input (try_add_char increments mistakes too,
            # but we want the UX to feel responsive)
            self.session.audio.sfx("type")
        self.arcade_fx.on_click(pid, self.cursor[pid])

        if completed and self.session.audio:
            self.session.audio.sfx("word_complete")
            self.arcade_fx.on_success(self.cursor[pid])
            self.word_wave[pid] = 1.0

    def _apply_fsm(self, pid, hand):
        f = self.fsm[pid]

        if hand is None:
            f.mode = "move"
            f.fist_frames = 0
            f.open_frames = 0
            f.locked_key = None
            return

        if f.mode == "move":
            if hand.state != "open":
                f.mode = "freeze"
                f.locked_key = self._hovered_key(pid, self.cursor[pid])
                f.fist_frames = 0
                f.open_frames = 0

        elif f.mode == "freeze":
            if hand.state == "fist":
                f.fist_frames += 1
                if f.fist_frames >= self.FIST_HOLD_FRAMES:
                    if self.session.audio:
                        self.session.audio.sfx("select")
                    self.arcade_fx.on_click(pid, self.cursor[pid])
                    self._click_key(pid, f.locked_key)
                    f.mode = "clicked"
                    f.locked_key = None
            elif hand.state == "open":
                f.open_frames += 1
                if f.open_frames >= self.OPEN_RESET_FRAMES:
                    f.mode = "move"
                    f.locked_key = None
                    f.fist_frames = 0
                    f.open_frames = 0
            else:
                f.open_frames = 0

        elif f.mode == "clicked":
            if hand.state == "open":
                f.open_frames += 1
                if f.open_frames >= self.OPEN_RESET_FRAMES:
                    f.mode = "move"
                    f.fist_frames = 0
                    f.open_frames = 0
            else:
                f.open_frames = 0

    def _update_cursor_relative(self, pid, hand, dt, x_lo, x_hi, allow_move=True):
        """Mouse-like control: cursor += (hand_delta * gain). Large hand jumps are treated as re-centering."""
        if hand is None:
            self.hand_prev[pid] = None
            return

        hx = getattr(hand, "px", hand.cx)
        hy = getattr(hand, "py", hand.cy)

        # Camera crop compensation: map MediaPipe normalized coords to the *cropped* image
        # that we actually display on-screen (same logic as _fit_crop in cam_view).
        hx, hy = self._camera_crop_map(pid, hx, hy)

        # Hand-space smoothing (pre-delta) to reduce micro jitter.
        hx, hy = self.hand_filters[pid].filter(hx, hy, dt)

        # map to expanded interaction zone to reduce required physical reach
        hx, hy = self._map_interaction_zone(hx, hy)

        prev = self.hand_prev[pid]
        self.hand_prev[pid] = (hx, hy)

        # First sample: just latch, no movement.
        if prev is None:
            return

        if not allow_move:
            return

        dx = hx - prev[0]
        dy = hy - prev[1]

        # Deadzone for tiny tremor
        if abs(dx) < self.HAND_DEADZONE:
            dx = 0.0
        if abs(dy) < self.HAND_DEADZONE:
            dy = 0.0

        # If the hand was re-positioned abruptly inside the camera frame,
        # treat it as a re-center action: do not move the cursor.
        if abs(dx) > self.RECENTER_JUMP or abs(dy) > self.RECENTER_JUMP:
            return

        # Apply deltas to current cursor position (integrator).
        cx, cy = self.cursor[pid]
        span_w = max(1.0, float(x_hi - x_lo))
        nx = cx + dx * span_w * self.REL_GAIN
        ny = cy + dy * self.h * self.REL_GAIN

        # Soft magnet (Learning Mode): gently pull toward the next correct key
        # when the cursor is already close. This is NOT auto-aim; just a tiny assist.
        if self.mode == "learning":
            nch = self._next_char(pid)
            rr = self._rect_for_char(pid, nch) if nch else None
            if rr is not None:
                kx, ky = rr.centerx, rr.centery
                ddx = kx - nx
                ddy = ky - ny
                dist = (ddx * ddx + ddy * ddy) ** 0.5
                if dist < self.MAGNET_RADIUS:
                    s = self.MAGNET_STRENGTH * (1.0 - dist / self.MAGNET_RADIUS)
                    nx += ddx * s
                    ny += ddy * s

        nx = clamp(nx, x_lo, x_hi)
        ny = clamp(ny, 0, self.h - 1)

        self._move_cursor(pid, nx, ny, dt)
