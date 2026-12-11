import math
import pygame


class Slider:
    def __init__(self, label, min_val, max_val, val, fmt="{:.1f}"):
        self.label, self.min_val, self.max_val, self.val, self.fmt = label, min_val, max_val, val, fmt
        self.rect = pygame.Rect(0, 0, 10, 10)
        self.finger = None

    def set_rect(self, x, y, w, h):
        self.rect = pygame.Rect(x, y, w, h)

    def update_from_x(self, px):
        t = max(0.0, min(1.0, (px - self.rect.x) / max(1, self.rect.w)))
        self.val = self.min_val + t * (self.max_val - self.min_val)

    def draw(self, screen, font):
        txt = font.render(f"{self.label}: {self.fmt.format(self.val)}", True, (220, 225, 240))
        screen.blit(txt, (self.rect.x, self.rect.y - txt.get_height() - 6))
        cy = self.rect.centery
        pygame.draw.line(screen, (60, 70, 95), (self.rect.x, cy), (self.rect.right, cy), 7)
        t = (self.val - self.min_val) / (self.max_val - self.min_val)
        kx = int(self.rect.x + t * self.rect.w)
        pygame.draw.line(screen, (0, 255, 204), (self.rect.x, cy), (kx, cy), 7)
        pygame.draw.circle(screen, (0, 255, 204), (kx, cy), int(self.rect.h * 0.45))


class GameUI:
    QUALITY_NAMES = ["Низкий", "Средний", "Высокий", "Ray Tracing"]

    def __init__(self, W, H, base_fov, base_sens):
        self.W, self.H = W, H
        self.title_font = pygame.font.SysFont("sans", max(54, int(H * 0.085)), bold=True)
        self.font = pygame.font.SysFont("sans", max(20, int(H * 0.016)))
        self.font_bold = pygame.font.SysFont("sans", max(22, int(H * 0.019)), bold=True)
        self.state = "title"
        self.quality_idx = 1
        self.time_flow = True

        bw, bh = int(W * 0.28), int(H * 0.085)
        self.play_btn = pygame.Rect(W // 2 - bw // 2, int(H * 0.50), bw, bh)
        self.mp_btn = pygame.Rect(W // 2 - bw // 2, int(H * 0.61), bw, bh)

        pw, ph = int(W * 0.64), int(H * 0.52)
        self.rooms_panel = pygame.Rect(W // 2 - pw // 2, int(H * 0.23), pw, ph)
        btn_w = int((pw - 32) / 3)
        btn_y = self.rooms_panel.bottom + 18
        self.mp_host_btn = pygame.Rect(self.rooms_panel.x, btn_y, btn_w, bh)
        self.nick_btn = pygame.Rect(self.rooms_panel.x, int(H * 0.145), int(pw * 0.42), int(bh * 0.68))
        self.nick_text = "Player"
        self.nick_edit = False
        self.kb_rows = ["1234567890_", "QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"]
        self.kb_keys = []  # [(pygame.Rect, char), ...]
        self.mp_refresh_btn = pygame.Rect(self.rooms_panel.x + btn_w + 16, btn_y, btn_w, bh)
        self.mp_back_btn = pygame.Rect(self.rooms_panel.x + (btn_w + 16) * 2, btn_y, btn_w, bh)

        self.mp_rooms = []
        self.mp_room_rects = []
        self.mp_action = None

        self.font = pygame.font.SysFont("sans", max(20, int(H * 0.016)))
        self.font_bold = pygame.font.SysFont("sans", max(22, int(H * 0.019)), bold=True)


        btn_size = int(min(W, H) * 0.065)
        margin = int(W * 0.025)
        self.menu_btn = pygame.Rect(W - btn_size - margin, margin, btn_size, btn_size)
        self.fly_mode = False

        self.jump_r = int(min(W, H) * 0.085)
        self.jump_center = (W - self.jump_r - int(W * 0.055), H - self.jump_r - int(H * 0.07))
        self.jump_finger = None
        self.jump_triggered = False
                # Кнопка фонарика (LIGHT) над кнопкой JUMP
        self.flash_r = int(min(W, H) * 0.062)
        self.flash_center = (self.jump_center[0], self.jump_center[1] - self.jump_r - self.flash_r - int(H * 0.035))
        self.flashlight_on = False

        
        panel_w, panel_h = int(W * 0.28), int(H * 0.24)
        self.panel_rect = pygame.Rect(W - panel_w - margin, self.menu_btn.bottom + 16, panel_w, panel_h)
        btn_h, pad = int(panel_h * 0.34), int(panel_w * 0.08)
        self.settings_btn = pygame.Rect(self.panel_rect.x + pad, self.panel_rect.y + pad, panel_w - pad * 2, btn_h)
        self.quit_btn = pygame.Rect(self.panel_rect.x + pad, self.settings_btn.bottom + pad, panel_w - pad * 2, btn_h)
        set_w, set_h = int(W * 0.46), int(H * 0.72)
        self.settings_rect = pygame.Rect(W - set_w - margin, self.menu_btn.bottom + 16, set_w, set_h)
        s_pad = int(set_w * 0.06)
        s_w = set_w - s_pad * 2
        s_h = int(H * 0.036)

        self.fov_slider = Slider("FOV", base_fov * 0.4, base_fov * 1.8, base_fov, "{:.0f}")
        self.fov_slider.set_rect(self.settings_rect.x + s_pad, self.settings_rect.y + int(set_h * 0.13), s_w, s_h)

        self.sens_slider = Slider("Sensitivity", 1.0, 12.0, base_sens, "{:.1f}")
        self.sens_slider.set_rect(self.settings_rect.x + s_pad, self.settings_rect.y + int(set_h * 0.29), s_w, s_h)

        qb_gap = 8
        qb_w = (s_w - qb_gap * 3) // 4
        qb_y = self.settings_rect.y + int(set_h * 0.40)
        qb_h = int(set_h * 0.11)
        self.quality_btns = [pygame.Rect(self.settings_rect.x + s_pad + i * (qb_w + qb_gap), qb_y, qb_w, qb_h) for i in range(4)]

        self.time_chk_rect = pygame.Rect(self.settings_rect.x + s_pad, self.settings_rect.y + int(set_h * 0.55), s_w, int(set_h * 0.09))

        self.time_slider = Slider("Время суток (ч)", 0.0, 24.0, 14.0, "{:.1f}")
        self.time_slider.set_rect(self.settings_rect.x + s_pad, self.settings_rect.y + int(set_h * 0.74), s_w, s_h)

        self.back_btn = pygame.Rect(self.settings_rect.x + s_pad, self.settings_rect.bottom - int(set_h * 0.14), s_w, int(set_h * 0.10))

    def handle_finger_down(self, fid, px, py):
        if self.state == "title":
            if self.play_btn.collidepoint(px, py):
                self.state = "closed"
                return True
            if self.mp_btn.collidepoint(px, py):
                self.state = "multiplayer"
                return True
            return True

        if self.state == "multiplayer":
            if self.nick_btn.collidepoint(px, py):
                self.nick_edit = True
                pygame.key.start_text_input()
                return True
            if self.nick_edit:
                self.nick_edit = False
                pygame.key.stop_text_input()
            for r_rect, room in self.mp_room_rects:
                if r_rect.collidepoint(px, py):
                    self.mp_action = ("join", room["id"])
                    self.state = "closed"
                    return True
            if self.mp_host_btn.collidepoint(px, py):
                self.mp_action = "host"
                self.state = "closed"
                return True
            if self.mp_refresh_btn.collidepoint(px, py):
                self.mp_action = "refresh"
                return True
            if self.mp_back_btn.collidepoint(px, py):
                self.state = "title"
                return True
            return True

        if self.menu_btn.collidepoint(px, py):
            self.state = "menu" if self.state == "closed" else "closed"
            return True

        if self.state == "menu":
            if self.settings_btn.collidepoint(px, py):
                self.state = "settings"
                return True
            if self.quit_btn.collidepoint(px, py):
                pygame.event.post(pygame.event.Event(pygame.QUIT))
                return True
            if not self.panel_rect.collidepoint(px, py):
                self.state = "closed"
            return True

        if self.state == "settings":
            for slider in (self.fov_slider, self.sens_slider, self.time_slider):
                if slider.rect.inflate(40, 42).collidepoint(px, py):
                    slider.finger = fid
                    slider.update_from_x(px)
                    return True

            for i, btn in enumerate(self.quality_btns):
                if btn.collidepoint(px, py):
                    self.quality_idx = i
                    return True

            if self.time_chk_rect.collidepoint(px, py):
                self.time_flow = not self.time_flow
                return True
            if self.back_btn.collidepoint(px, py):
                self.state = "menu"
                return True
            if not self.settings_rect.collidepoint(px, py):
                self.state = "closed"
            return True

        if math.hypot(px - self.jump_center[0], py - self.jump_center[1]) <= self.jump_r * 1.25:
            self.jump_finger = fid
            self.jump_triggered = True
            return True
                    # Переключение фонарика по нажатию на кнопку LIGHT
        if math.hypot(px - self.flash_center[0], py - self.flash_center[1]) <= self.flash_r * 1.25:
            self.flashlight_on = not self.flashlight_on
            return True

        return False

    def handle_finger_motion(self, fid, px):
        for slider in (self.fov_slider, self.sens_slider, self.time_slider):
            if slider.finger == fid:
                slider.update_from_x(px)
                return True
        return False

    def handle_finger_up(self, fid):
        for slider in (self.fov_slider, self.sens_slider, self.time_slider):
            if slider.finger == fid:
                slider.finger = None
        if self.jump_finger == fid:
            self.jump_finger = None
            
    def handle_key(self, event):
     if not self.nick_edit: return False
     if event.type == pygame.KEYDOWN:
         if event.key == pygame.K_BACKSPACE: self.nick_text = self.nick_text[:-1]
         elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
             self.nick_edit = False
             pygame.key.stop_text_input()
         return True
     elif event.type == pygame.TEXTINPUT:
         for ch in event.text:
             if ch.isprintable() and len(self.nick_text) < 16: self.nick_text += ch
         return True
     return False

    def draw(self, screen):
        if self.state == "title":
            overlay = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
            overlay.fill((12, 16, 26, 135))
    def draw(self, screen):
        if self.state == "title":
            overlay = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
            overlay.fill((12, 16, 26, 135))
            screen.blit(overlay, (0, 0))
            title_surf = self.title_font.render("CubeLeap", True, (0, 255, 204))
            screen.blit(title_surf, (self.W // 2 - title_surf.get_width() // 2, int(self.H * 0.28)))
            pygame.draw.rect(screen, (0, 255, 204), self.play_btn, border_radius=20)
            pygame.draw.rect(screen, (255, 255, 255), self.play_btn, 3, border_radius=20)
            pt = self.font_bold.render("ИГРАТЬ", True, (15, 22, 30))
            screen.blit(pt, (self.play_btn.centerx - pt.get_width() // 2, self.play_btn.centery - pt.get_height() // 2))

            pygame.draw.rect(screen, (25, 115, 210), self.mp_btn, border_radius=20)
            pygame.draw.rect(screen, (90, 185, 255), self.mp_btn, 2, border_radius=20)
            mt = self.font_bold.render("МУЛЬТИПЛЕЕР", True, (255, 255, 255))
            screen.blit(mt, (self.mp_btn.centerx - mt.get_width() // 2, self.mp_btn.centery - mt.get_height() // 2))

            ver_surf = self.font.render("v0.87.1242pre-release", True, (190, 200, 220))
            screen.blit(ver_surf, (int(self.W * 0.025), self.H - ver_surf.get_height() - int(self.H * 0.025)))
            return

        if self.state == "multiplayer":
            overlay = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
            overlay.fill((12, 16, 26, 175))
            screen.blit(overlay, (0, 0))

            t = self.title_font.render("КОМНАТЫ (Онлайн)", True, (240, 246, 255))
            screen.blit(t, (self.W // 2 - t.get_width() // 2, int(self.H * 0.04)))

            pygame.draw.rect(screen, (20, 26, 38), self.rooms_panel, border_radius=18)
            pygame.draw.rect(screen, (65, 85, 118), self.rooms_panel, 2, border_radius=18)
            pygame.draw.rect(screen, (30, 40, 58), self.nick_btn, border_radius=12)
            pygame.draw.rect(screen, (0, 255, 204) if self.nick_edit else (80, 110, 150), self.nick_btn, 2, border_radius=12)
            nt = self.font_bold.render(f"Ник: {self.nick_text}{'|' if self.nick_edit else ''}", True, (240, 248, 255))
            screen.blit(nt, (self.nick_btn.x + 14, self.nick_btn.centery - nt.get_height() // 2))

            hdr = pygame.Rect(self.rooms_panel.x, self.rooms_panel.y, self.rooms_panel.w, 46)
            pygame.draw.rect(screen, (30, 39, 56), hdr, border_top_left_radius=18, border_top_right_radius=18)
            screen.blit(self.font_bold.render("НАЗВАНИЕ КОМНАТЫ", True, (165, 185, 215)), (hdr.x + 22, hdr.centery - 12))
            screen.blit(self.font_bold.render("ИГРОКИ", True, (165, 185, 215)), (hdr.right - 260, hdr.centery - 12))

            self.mp_room_rects = []
            if not self.mp_rooms:
                dots = "." * (int(pygame.time.get_ticks() / 450) % 4)
                empty_t = self.font_bold.render(f"Поиск созданных комнат{dots}", True, (140, 155, 180))
                screen.blit(empty_t, (self.rooms_panel.centerx - empty_t.get_width() // 2, self.rooms_panel.centery - empty_t.get_height() // 2))
            else:
                row_h = 64
                for idx, room in enumerate(self.mp_rooms[:5]):
                    ry = hdr.bottom + 12 + idx * (row_h + 10)
                    row_rect = pygame.Rect(self.rooms_panel.x + 14, ry, self.rooms_panel.w - 28, row_h)
                    pygame.draw.rect(screen, (32, 42, 60), row_rect, border_radius=14)
                    pygame.draw.rect(screen, (75, 105, 150), row_rect, 1, border_radius=14)

                    name_t = self.font_bold.render(room["name"], True, (240, 246, 255))
                    screen.blit(name_t, (row_rect.x + 18, row_rect.centery - name_t.get_height() // 2))

                    cnt_t = self.font_bold.render(f"{room['players']}/{room['max_players']}", True, (0, 255, 204))
                    screen.blit(cnt_t, (row_rect.right - 235, row_rect.centery - cnt_t.get_height() // 2))

                    join_badge = pygame.Rect(row_rect.right - 135, row_rect.y + 10, 120, row_h - 20)
                    pygame.draw.rect(screen, (35, 165, 95), join_badge, border_radius=10)
                    jt = self.font_bold.render("ВОЙТИ", True, (255, 255, 255))
                    screen.blit(jt, (join_badge.centerx - jt.get_width() // 2, join_badge.centery - jt.get_height() // 2))

                    self.mp_room_rects.append((row_rect, room))

            for rect, col, brd, label in (
                (self.mp_host_btn, (35, 165, 95), (90, 240, 155), "СОЗДАТЬ КОМНАТУ"),
                (self.mp_refresh_btn, (25, 115, 210), (90, 185, 255), "ОБНОВИТЬ"),
                (self.mp_back_btn, (55, 62, 78), (130, 140, 165), "НАЗАД"),
            ):
                pygame.draw.rect(screen, col, rect, border_radius=16)
                pygame.draw.rect(screen, brd, rect, 2, border_radius=16)
                lt = self.font_bold.render(label, True, (255, 255, 255))
                screen.blit(lt, (rect.centerx - lt.get_width() // 2, rect.centery - lt.get_height() // 2))
            return

        j_active = self.jump_finger is not None
        j_color = (0, 255, 204) if j_active else (75, 88, 122)

        pygame.draw.circle(screen, j_color, self.jump_center, self.jump_r, 4)
        jt = self.font_bold.render("JUMP", True, (0, 255, 204) if j_active else (220, 225, 240))
        screen.blit(jt, (self.jump_center[0] - jt.get_width() // 2, self.jump_center[1] - jt.get_height() // 2))

        # Отрисовка кнопки фонарика LIGHT (светится золотым, когда включён)
        f_col = (255, 225, 90) if self.flashlight_on else (75, 88, 122)
        pygame.draw.circle(screen, (48, 44, 24) if self.flashlight_on else (28, 33, 46), self.flash_center, self.flash_r)
        pygame.draw.circle(screen, f_col, self.flash_center, self.flash_r, 4)
        ft = self.font.render("LIGHT", True, f_col)
        screen.blit(ft, (self.flash_center[0] - ft.get_width() // 2, self.flash_center[1] - ft.get_height() // 2))

        pygame.draw.rect(screen, (30, 35, 48), self.menu_btn, border_radius=14)
        pygame.draw.rect(screen, (0, 255, 204) if self.state != "closed" else (80, 92, 125), self.menu_btn, 3, border_radius=14)
        cx, cy = self.menu_btn.center
        bar_w = int(self.menu_btn.w * 0.48)
        for dy in (-14, 0, 14):
            pygame.draw.line(screen, (230, 235, 245), (cx - bar_w // 2, cy + dy), (cx + bar_w // 2, cy + dy), 4)

        if self.state == "menu":
            pygame.draw.rect(screen, (25, 29, 40), self.panel_rect, border_radius=18)
            pygame.draw.rect(screen, (70, 82, 112), self.panel_rect, 3, border_radius=18)
            pygame.draw.rect(screen, (40, 48, 68), self.settings_btn, border_radius=12)
            t1 = self.font_bold.render("Настройки", True, (235, 240, 250))
            screen.blit(t1, (self.settings_btn.centerx - t1.get_width() // 2, self.settings_btn.centery - t1.get_height() // 2))
            pygame.draw.rect(screen, (135, 42, 52), self.quit_btn, border_radius=12)
            t2 = self.font_bold.render("Закрыть игру", True, (255, 235, 235))
            screen.blit(t2, (self.quit_btn.centerx - t2.get_width() // 2, self.quit_btn.centery - t2.get_height() // 2))
        elif self.state == "settings":
            pygame.draw.rect(screen, (25, 29, 40), self.settings_rect, border_radius=18)
            pygame.draw.rect(screen, (0, 255, 204), self.settings_rect, 3, border_radius=18)

            self.fov_slider.draw(screen, self.font)
            self.sens_slider.draw(screen, self.font)

            q_colors = [(55, 65, 85), (45, 110, 140), (130, 65, 175), (255, 255, 255)]
            for i, btn in enumerate(self.quality_btns):
                active = (i == self.quality_idx)
                if i == 3:
                    bg = (255, 255, 255) if active else (12, 14, 18)
                    txt_col = (12, 14, 18) if active else (255, 255, 255)
                else:
                    bg = q_colors[i] if active else (35, 42, 56)
                    txt_col = (255, 255, 255) if active else (175, 185, 205)
                pygame.draw.rect(screen, bg, btn, border_radius=10)
                if active or i == 3:
                    border_col = (118, 255, 3) if i == 3 else (0, 255, 204)
                    pygame.draw.rect(screen, border_col, btn, 2 if active else 1, border_radius=10)
                tq = self.font.render(self.QUALITY_NAMES[i], True, txt_col)
                screen.blit(tq, (btn.centerx - tq.get_width() // 2, btn.centery - tq.get_height() // 2))

            q_colors = [(55, 65, 85), (45, 110, 140), (130, 65, 175), (30, 175, 75)]
            for i, btn in enumerate(self.quality_btns):
                active = (i == self.quality_idx)
                bg = q_colors[i] if active else (35, 42, 56)
                pygame.draw.rect(screen, bg, btn, border_radius=10)
                if active or i == 3:
                    border_col = (118, 255, 3) if i == 3 else (0, 255, 204)
                    pygame.draw.rect(screen, border_col, btn, 2 if active else 1, border_radius=10)
                tq = self.font.render(self.QUALITY_NAMES[i], True, (255, 255, 255) if active else (175, 185, 205))
                screen.blit(tq, (btn.centerx - tq.get_width() // 2, btn.centery - tq.get_height() // 2))

            self.fov_slider.draw(screen, self.font)
            self.sens_slider.draw(screen, self.font)

            q_colors = [(55, 65, 85), (45, 110, 140), (130, 65, 175), (30, 175, 75)]
            for i, btn in enumerate(self.quality_btns):
                active = (i == self.quality_idx)
                bg = q_colors[i] if active else (35, 42, 56)
                pygame.draw.rect(screen, bg, btn, border_radius=10)
                if active or i == 3:
                    border_col = (118, 255, 3) if i == 3 else (0, 255, 204)
                    pygame.draw.rect(screen, border_col, btn, 2 if active else 1, border_radius=10)
                tq = self.font.render(self.QUALITY_NAMES[i], True, (255, 255, 255) if active else (175, 185, 205))
                screen.blit(tq, (btn.centerx - tq.get_width() // 2, btn.centery - tq.get_height() // 2))

            box_sz = int(self.time_chk_rect.h * 0.72)
            chk_box = pygame.Rect(self.time_chk_rect.x, self.time_chk_rect.centery - box_sz // 2, box_sz, box_sz)
            pygame.draw.rect(screen, (0, 255, 204) if self.time_flow else (45, 54, 76), chk_box, border_radius=8)
            pygame.draw.rect(screen, (0, 255, 204), chk_box, 3, border_radius=8)
            if self.time_flow:
                pygame.draw.line(screen, (15, 22, 30), (chk_box.x + 8, chk_box.centery), (chk_box.centerx - 2, chk_box.bottom - 9), 5)
                pygame.draw.line(screen, (15, 22, 30), (chk_box.centerx - 2, chk_box.bottom - 9), (chk_box.right - 7, chk_box.y + 8), 5)
            tc = self.font_bold.render("Течение времени", True, (230, 235, 245))
            screen.blit(tc, (chk_box.right + 16, self.time_chk_rect.centery - tc.get_height() // 2))

            self.time_slider.draw(screen, self.font)

            pygame.draw.rect(screen, (45, 54, 76), self.back_btn, border_radius=10)
            tb = self.font.render("Назад", True, (220, 225, 240))
            screen.blit(tb, (self.back_btn.centerx - tb.get_width() // 2, self.back_btn.centery - tb.get_height() // 2))
