import os
os.environ["SDL_HINT_ORIENTATIONS"] = "LandscapeLeft LandscapeRight"
import os, sys, importlib, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import levels, engine3d
importlib.reload(levels)
importlib.reload(engine3d)
import math
import pygame
pygame.init()
pygame.display.gl_set_attribute(pygame.GL_CONTEXT_PROFILE_MASK, pygame.GL_CONTEXT_PROFILE_ES)
pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MAJOR_VERSION, 2)
pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MINOR_VERSION, 0)
gl_win = pygame.display.set_mode((0, 0), pygame.FULLSCREEN | pygame.OPENGL | pygame.DOUBLEBUF)
WIN_W, WIN_H = gl_win.get_size()
scale = min(1.0, 1600.0 / max(WIN_W, WIN_H))
W, H = int(WIN_W * scale), int(WIN_H * scale)
screen = pygame.Surface((W, H), pygame.SRCALPHA)
from ui import GameUI
from engine3d import BoxCollider, PlayerPhysics, Renderer3D
from player_model import build_character_boxes, update_body_yaw
from net import NetManager
net = NetManager()
net_timer = 0.0
my_body_yaw = 0.0
peer_body_yaws = {}

clock = pygame.time.Clock()
font = pygame.font.SysFont("sans", max(24, int(H * 0.018)))

ui = GameUI(W, H, base_fov=min(W, H) * 0.85, base_sens=5.0)
ui.nick_text = net.nickname
SETTINGS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "settings.txt")


def load_settings():
    try:
        with open(SETTINGS_FILE, "r") as f:
            vals = {}
            for line in f:
                if "=" in line:
                    k, v = line.strip().split("=", 1)
                    vals[k] = v
            if "fov" in vals:
                ui.fov_slider.val = float(vals["fov"])
            if "sens" in vals:
                ui.sens_slider.val = float(vals["sens"])
            if "quality" in vals:
                ui.quality_idx = max(0, min(3, int(vals["quality"])))
            if "time_flow" in vals:
                ui.time_flow = (vals["time_flow"] == "1")
            if "time_val" in vals:
                ui.time_slider.val = float(vals["time_val"])
    except Exception:
        pass


def save_settings():
    try:
        with open(SETTINGS_FILE, "w") as f:
            f.write(f"fov={ui.fov_slider.val}\n")
            f.write(f"sens={ui.sens_slider.val}\n")
            f.write(f"quality={ui.quality_idx}\n")
            f.write(f"time_flow={1 if ui.time_flow else 0}\n")
            f.write(f"time_val={ui.time_slider.val:.2f}\n")
    except Exception:
        pass


load_settings()

player = PlayerPhysics(x=0.0, y=0.0, z=-5.0)
renderer = Renderer3D(W, H, WIN_W, WIN_H)

# Сцена: центральный куб (высота 1.2 — можно запрыгнуть!) и башня рядом (высота 2.4 — запрыгнуть можно только со ступеньки)
boxes = [
    BoxCollider(-1.0, -1.0, -1.0, 1.0, 0.2, 1.0, tint=(0, 220, 180)),      # первый куб (ступенька)
    BoxCollider(1.2, -1.0, -0.5, 3.0, 1.4, 1.3, tint=(240, 170, 50)),     # второй куб повыше
]

yaw = 0.0
pitch = 0.0

OUTER_R = int(min(W, H) * 0.13)
KNOB_R = int(OUTER_R * 0.42)
MAX_DIST = OUTER_R - KNOB_R * 0.5
L_BASE = (OUTER_R + int(W * 0.04), H - OUTER_R - int(H * 0.05))

move_stick = {"finger": None, "nx": 0.0, "ny": 0.0}
look_touch = {"finger": None, "last_x": 0.0, "last_y": 0.0}


def update_move_stick(px, py):
    bx, by = L_BASE
    dx, dy = px - bx, py - by
    dist = math.hypot(dx, dy)
    if dist > MAX_DIST and dist > 0:
        dx = dx / dist * MAX_DIST
        dy = dy / dist * MAX_DIST
    move_stick["nx"] = dx / MAX_DIST
    move_stick["ny"] = -dy / MAX_DIST


def draw_move_stick():
    bx, by = L_BASE
    active = move_stick["finger"] is not None

    ring_color = (0, 255, 204) if active else (65, 75, 105)
    pygame.draw.circle(screen, ring_color, (bx, by), OUTER_R, 4)
    pygame.draw.line(screen, (40, 48, 68), (bx - int(OUTER_R * 0.6), by), (bx + int(OUTER_R * 0.6), by), 2)
    pygame.draw.line(screen, (40, 48, 68), (bx, by - int(OUTER_R * 0.6)), (bx, by + int(OUTER_R * 0.6)), 2)

    kx = int(bx + move_stick["nx"] * MAX_DIST)
    ky = int(by - move_stick["ny"] * MAX_DIST)

    if active:
        pygame.draw.line(screen, (0, 255, 204), (bx, by), (kx, ky), 4)

    knob_color = (0, 255, 204) if active else (140, 155, 190)
    pygame.draw.circle(screen, knob_color, (kx, ky), KNOB_R)

    txt = font.render("MOVE", True, (160, 175, 205))
    screen.blit(txt, (bx - txt.get_width() // 2, by - OUTER_R - txt.get_height() - 12))
    
debug_font = pygame.font.SysFont("sans", max(15, int(H * 0.0135)))
RECORD_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "endless_record.txt")
try:
    with open(RECORD_FILE, "r") as f:
        best_endless = int(f.read().strip())
except Exception:
    best_endless = 0
cpu_load = 0
gpu_load = 0
t_frame_start = time.perf_counter()


def read_gpu_busy():
    for path in (
        "/sys/class/kgsl/kgsl-3d0/gpubusy",
        "/sys/devices/platform/kgsl-3d0.0/kgsl/kgsl-3d0/gpubusy",
    ):
        try:
            with open(path, "r") as f:
                busy, total = map(int, f.read().split())
                if total > 0:
                    return min(100, int(busy * 100 / total))
        except Exception:
            pass
    return None

running = True
while running:
    t_cpu_start = time.perf_counter()
    dt = clock.tick(60) / 16.66
    nw, nh = gl_win.get_size()
    if (nw, nh) != (WIN_W, WIN_H):
        WIN_W, WIN_H = nw, nh
        scale = min(1.0, 1600.0 / max(WIN_W, WIN_H))
        W, H = int(WIN_W * scale), int(WIN_H * scale)
        screen = pygame.Surface((W, H), pygame.SRCALPHA)
        ui.W, ui.H = W, H
        if hasattr(ui, "recalc_layout"):
            ui.recalc_layout()
        L_BASE = (int(W * 0.12), int(H * 0.78))
        JUMP_CENTER = (int(W * 0.88), int(H * 0.80))
        LIGHT_CENTER = (int(W * 0.88), int(H * 0.62))
        renderer = Renderer3D(W, H, WIN_W, WIN_H)
        
    for event in pygame.event.get():
    	
        if ui.handle_key(event):
            if ui.nick_text.strip():
             net.nickname = ui.nick_text.strip()[:16]
             net.room_name = f"Комната {net.nickname}"
             open("nickname.txt", "w", encoding="utf-8").write(net.nickname)
             continue

        if event.type == pygame.QUIT:
            running = False

        elif event.type == pygame.FINGERDOWN:
            px, py = event.x * W, event.y * H
            fid = event.finger_id

            prev_state = ui.state
            if ui.handle_finger_down(fid, px, py):
                if prev_state != ui.state:
                    save_settings()
                if ui.jump_triggered:
                    player.jump()
                    ui.jump_triggered = False
                continue

            if move_stick["finger"] is None and math.hypot(px - L_BASE[0], py - L_BASE[1]) <= OUTER_R * 1.45:
                move_stick["finger"] = fid
                update_move_stick(px, py)
            elif look_touch["finger"] is None:
                look_touch["finger"] = fid
                look_touch["last_x"] = event.x
                look_touch["last_y"] = event.y

        elif event.type == pygame.FINGERMOTION:
            fid = event.finger_id
            px = event.x * W

            if ui.handle_finger_motion(fid, px):
                continue

            if move_stick["finger"] == fid:
                update_move_stick(px, event.y * H)
            elif look_touch["finger"] == fid:
                dx = event.x - look_touch["last_x"]
                dy = event.y - look_touch["last_y"]
                sens = ui.sens_slider.val
                yaw += dx * sens
                pitch = max(-1.4, min(1.4, pitch - dy * sens))
                look_touch["last_x"] = event.x
                look_touch["last_y"] = event.y

        elif event.type == pygame.FINGERUP:
            fid = event.finger_id
            ui.handle_finger_up(fid)

            if move_stick["finger"] == fid:
                move_stick["finger"] = None
                move_stick["nx"] = 0.0
                move_stick["ny"] = 0.0
            elif look_touch["finger"] == fid:
                look_touch["finger"] = None

    # Движение и физика коллизий + гравитация
    lx, ly = move_stick["nx"], move_stick["ny"]
    
    fx, fz = math.sin(yaw), math.cos(yaw)
    rx, rz = math.cos(yaw), -math.sin(yaw)
    move_speed = 0.14 * dt
    dx = (fx * ly + rx * lx) * move_speed
    dz = (fz * ly + rz * lx) * move_speed
    if ui.state == "title":
        yaw += 0.25 * dt
        pitch = -0.12
    else:
        if ui.fly_mode:
            speed_fly = 1.8
            move_mag = math.hypot(dx, dz)
            player.x += dx * speed_fly
            player.z += dz * speed_fly
            if move_mag > 0.001:
                player.y += math.sin(pitch) * move_mag * speed_fly
            player.vy = 0.0
        else:
            player.update(dx, dz, dt, boxes, floor_y=-1.0)

    # Отрисовка
    screen.fill((0, 0, 0, 0) if ui.quality_idx == 3 else (17, 19, 26))
    current_fov = ui.fov_slider.val

    # Сетка пола (y = -1.0)
    if ui.quality_idx != 3:
        for i in range(-6, 7):
            c1 = renderer.to_camera_space(i, -1, -6, player, yaw, pitch)
            c2 = renderer.to_camera_space(i, -1, 6, player, yaw, pitch)
            p1, p2 = renderer.project_cam_point(*c1, current_fov), renderer.project_cam_point(*c2, current_fov)
            if p1 and p2:
                pygame.draw.line(screen, (42, 49, 66), p1, p2, 2)

            c3 = renderer.to_camera_space(-6, -1, i, player, yaw, pitch)
            c4 = renderer.to_camera_space(6, -1, i, player, yaw, pitch)
            p3, p4 = renderer.project_cam_point(*c3, current_fov), renderer.project_cam_point(*c4, current_fov)
            if p3 and p4:
                pygame.draw.line(screen, (42, 49, 66), p3, p4, 2)

    # Отрисовка 3D-блоков с отсечением невидимых граней
    if ui.state == "multiplayer":
        net.start_room_scan()
        ui.mp_rooms = net.get_rooms_snapshot()
    else:
        net.stop_room_scan()

    if ui.mp_action == "host":
        net.start_host()
        ui.mp_action = None
    elif ui.mp_action == "refresh":
        net.stop_room_scan()
        net.start_room_scan()
        ui.mp_action = None
    elif isinstance(ui.mp_action, tuple) and ui.mp_action[0] == "join":
        net.join_room(ui.mp_action[1])
        ui.mp_action = None

    net_timer += dt
    if net.mode and net_timer >= 0.04:
        net.send_state(player, yaw)
        net_timer = 0.0

    my_body_yaw = update_body_yaw(my_body_yaw, yaw)

    peers = net.get_peers_snapshot()
    peer_boxes = []
    for p in peers:
        pid = p.get("nick", "p")
        h_yaw = p.get("yaw", 0.0)
        b_yaw = update_body_yaw(peer_body_yaws.get(pid, h_yaw), h_yaw)
        peer_body_yaws[pid] = b_yaw
        peer_boxes.extend(build_character_boxes(p["x"], p["y"], p["z"], h_yaw, b_yaw, shirt_color=p["color"]))

    if peer_boxes:
        boxes.extend(peer_boxes)
    current_fov = ui.fov_slider.val
    drawn_faces = 0 if ui.quality_idx == 3 else renderer.render_boxes(screen, boxes, player, yaw, pitch, current_fov, ui.quality_idx, ui.time_slider.val, ui.flashlight_on)
    if peer_boxes:
        del boxes[-len(peer_boxes):]

    cy_n, sy_n = math.cos(yaw), math.sin(yaw)
    cp_n, sp_n = math.cos(pitch), math.sin(pitch)
    focal = (W * 0.5) / max(0.01, math.tan(math.radians(current_fov * 0.5)))
    for p in peers:
        dx = p["x"] - player.x
        dy = (p["y"] + 0.85) - (player.y + player.eye_height)
        dz = p["z"] - player.z
        rx = dx * cy_n - dz * sy_n
        tz = dx * sy_n + dz * cy_n
        ry = dy * cp_n - tz * sp_n
        rz = dy * sp_n + tz * cp_n
        if rz > 0.35:
            sx_p = int(W * 0.5 + (rx / rz) * focal)
            sy_p = int(H * 0.5 - (ry / rz) * focal)
            if 0 <= sx_p <= W and 0 <= sy_p <= H:
                nt = debug_font.render(p["nick"], True, p["color"])
                bg = pygame.Surface((nt.get_width() + 10, nt.get_height() + 4), pygame.SRCALPHA)
                bg.fill((10, 14, 22, 165))
                screen.blit(bg, (sx_p - bg.get_width() // 2, sy_p - bg.get_height()))
                screen.blit(nt, (sx_p - nt.get_width() // 2, sy_p - nt.get_height() + 2))

    cx, cy = W // 2, H // 2
    pygame.draw.line(screen, (180, 190, 210), (cx - 14, cy), (cx + 14, cy), 2)
    pygame.draw.line(screen, (180, 190, 210), (cx, cy - 14), (cx, cy + 14), 2)

    draw_move_stick()
    ui.draw(screen)

    draw_move_stick()
    ui.draw(screen)

    if player.x > 55.0:
        cur_endless = max(0, int(player.z))
        if cur_endless > best_endless:
            best_endless = cur_endless
            try:
                with open(RECORD_FILE, "w") as f:
                    f.write(str(best_endless))
            except Exception:
                pass
                
    else:
        cur_endless = 0

    t_work_end = time.perf_counter()
    frame_ms = max(1.0, (t_work_end - t_frame_start) * 1000.0)
    work_ms = (t_work_end - t_cpu_start) * 1000.0
    t_frame_start = t_work_end

    cpu_load = min(100, max(1, int((work_ms / max(16.67, frame_ms)) * 100)))
    hw_gpu = read_gpu_busy()
    if hw_gpu is not None:
        gpu_load = hw_gpu
    elif ui.quality_idx == 3:
        gpu_load = min(99, max(65, int(frame_ms * 1.1)))
    else:
        gpu_load = min(95, max(8, int((work_ms / 16.67) * (35 + ui.quality_idx * 18))))

    lines = [
        f"FPS: {clock.get_fps():.0f} | Faces: {drawn_faces}/12",
        f"XYZ: {player.x:.1f}, {player.y:.1f}, {player.z:.1f}",
        f"CPU: {cpu_load}% | GPU: {gpu_load}%",
        f"Endless: {cur_endless}m (Best: {best_endless}m)",
        f"Net: {net.status}",
    ]

    lh = debug_font.get_height() + 3
    box_w = max(debug_font.size(ln)[0] for ln in lines) + 16
    box_h = lh * len(lines) + 10
    dbg_bg = pygame.Surface((box_w, box_h), pygame.SRCALPHA)
    dbg_bg.fill((12, 16, 24, 145))
    screen.blit(dbg_bg, (14, 14))
    for i, ln in enumerate(lines):
        col = (0, 255, 204) if i == 3 and (cur_endless > 0 or best_endless > 0) else (225, 232, 245)
        screen.blit(debug_font.render(ln, True, col), (22, 19 + i * lh))

    if ui.quality_idx == 3:
        sun_st = renderer.get_sun_state(ui.time_slider.val)
        renderer.gpu.render_rt_pass(
            boxes, renderer.point_lights, player, yaw, pitch, current_fov, sun_st, ui.flashlight_on
        )
        renderer.gpu.blit_surface_to_gl(screen, alpha_blend=True)
    else:
        renderer.gpu.blit_surface_to_gl(screen, alpha_blend=False)

    pygame.display.flip()

pygame.quit()
