import math
import pygame
from levels import build_world
from physics import BoxCollider, PlayerPhysics
from shadows import draw_projected_shadows
from raytracer import GPURaytracer


class Renderer3D:
    NEAR_Z = 0.25

    def __init__(self, W, H, win_w=None, win_h=None):
        self.gpu = GPURaytracer(W, H, win_w or W, win_h or H)
        self.W, self.H = W, H
        self.label_font = pygame.font.SysFont("sans", max(20, int(H * 0.022)), bold=True)
        self.floors, self.world_boxes, self.point_lights = build_world(BoxCollider)
        self._init = False

    def get_sun_state(self, time_hour):
        ang = ((time_hour - 6.0) / 24.0) * (2.0 * math.pi)
        sy = math.sin(ang)
        sx, sz = math.cos(ang) * 0.92, 0.38
        sun_visible = sy > 0.04
        if sun_visible:
            inv_y = 1.0 / max(0.22, sy)
            sun_dx, sun_dz = max(-4.2, min(4.2, -sx * inv_y)), max(-4.2, min(4.2, -sz * inv_y))
        else:
            sun_dx, sun_dz = 0.0, 0.0
        day = max(0.0, min(1.0, (sy + 0.15) / 1.15))
        sunset = max(0.0, 1.0 - abs(sy) * 3.5)
        sky = (int(15 + day * 60 + sunset * 85), int(18 + day * 110 + sunset * 35), int(28 + day * 165))
        return sx, sy, sz, sun_dx, sun_dz, sun_visible, sky

    def to_camera_space(self, x, y, z, player, yaw, pitch):
        dx, dy, dz = x - player.x, y - player.y, z - player.z
        cy, sy = math.cos(yaw), math.sin(yaw)
        rx, rz = dx * cy - dz * sy, dx * sy + dz * cy
        cp, sp = math.cos(pitch), math.sin(pitch)
        return rx, dy * cp - rz * sp, dy * sp + rz * cp

    def project_cam_point(self, rx, ry, rz, fov):
        if rz < self.NEAR_Z - 1e-4:
            return None
        return int(self.W / 2 + (rx / rz) * fov), int(self.H / 2 - (ry / rz) * fov)

    def _clip_near(self, poly):
        out = []
        for i in range(len(poly)):
            c, p = poly[i], poly[i - 1]
            ci, pi = c[2] >= self.NEAR_Z, p[2] >= self.NEAR_Z
            if ci != pi:
                t = (self.NEAR_Z - p[2]) / (c[2] - p[2])
                out.append((p[0] + t * (c[0] - p[0]), p[1] + t * (c[1] - p[1]), self.NEAR_Z))
            if ci:
                out.append(c)
        return out

    def _shade_color(self, box, idxs, normal, shade, dist_z, quality, day_k, player=None, look_dir=None, flash_on=False):
        sun_k = 0.35 + 0.65 * day_k
        base = [box.tint[k] * (shade[k] / 250) * (1.0 if box.teleport_to else sun_k) for k in range(3)]
        pts_check = [box.vertices[i] for i in idxs] + [tuple(sum(box.vertices[i][k] for i in idxs) * 0.25 for k in range(3))]

        if quality == 2 and not box.teleport_to:
            lit = [0.22 * base[k] for k in range(3)]
            for lx, ly, lz, lcol, lrad in self.point_lights:
                best_att = 0.0
                for px, py, pz in pts_check:
                    vx, vy, vz = lx - px, ly - py, lz - pz
                    d2 = vx * vx + vy * vy + vz * vz
                    if d2 < lrad * lrad:
                        d = math.sqrt(d2) + 0.1
                        ndotl = max(0.15, (normal[0] * vx + normal[1] * vy + normal[2] * vz) / d)
                        att = (max(0.0, 1.0 - d / lrad) ** 1.5) * (0.4 + 0.75 * ndotl)
                        if att > best_att:
                            best_att = att
                if best_att > 0.0:
                    for k in range(3):
                        lit[k] += (box.tint[k] * 0.55 + 35) * (lcol[k] / 255.0) * best_att * 0.85
            fog_t = min(0.70, max(0.0, (dist_z - 6.0) / 38.0))
            base = [lit[k] * (1.0 - fog_t) + (20, 24, 38)[k] * fog_t for k in range(3)]

        if flash_on and player is not None and look_dir is not None and not box.teleport_to:
            best_spot = 0.0
            for px, py, pz in pts_check:
                vx, vy, vz = px - player.x, py - player.y, pz - player.z
                d = math.hypot(vx, math.hypot(vy, vz)) + 0.01
                if d < 24.0:
                    cos_ang = (vx * look_dir[0] + vy * look_dir[1] + vz * look_dir[2]) / d
                    if cos_ang > 0.80:
                        spot = (((cos_ang - 0.80) / 0.20) ** 1.4) * (max(0.0, 1.0 - d / 24.0) ** 1.2)
                        if spot > best_spot:
                            best_spot = spot
            if best_spot > 0.0:
                for k, tint_k in enumerate((255, 245, 205)):
                    base[k] += (box.tint[k] * 0.7 + 60) * (tint_k / 255.0) * best_spot * 1.15

        return tuple(max(0, min(255, int(c))) for c in base)

    def _collect_faces(self, box, player, yaw, pitch, fov, out, quality, day_k, look_dir=None, flash_on=False):
        cx, cz = (box.min_x + box.max_x) * 0.5, (box.min_z + box.max_z) * 0.5
        if not box.is_floor and math.hypot(cx - player.x, cz - player.z) > 45.0:
            return
        cam_v = [self.to_camera_space(*v, player, yaw, pitch) for v in box.vertices]
        for idxs, n, shade in box.FACES:
            v0 = box.vertices[idxs[0]]
            if n[0] * (player.x - v0[0]) + n[1] * (player.y - v0[1]) + n[2] * (player.z - v0[2]) <= 0:
                continue
            clipped = self._clip_near([cam_v[i] for i in idxs])
            if len(clipped) < 3:
                continue
            pts = [self.project_cam_point(*pt, fov) for pt in clipped]
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            if max(xs) < 0 or min(xs) > self.W or max(ys) < 0 or min(ys) > self.H:
                continue
            avg_z = sum(pt[2] for pt in clipped) / len(clipped)
            col = self._shade_color(box, idxs, n, shade, avg_z, quality, day_k, player, look_dir, flash_on)
            out.append((avg_z, pts, col, box.teleport_to is not None))

    def _draw_labels(self, screen, boxes, player, yaw, pitch, fov):
        for b in boxes:
            if b.label:
                lx, ly, lz = (b.min_x + b.max_x) * 0.5, b.max_y + 0.75, (b.min_z + b.max_z) * 0.5
                if math.hypot(lx - player.x, lz - player.z) < 25.0:
                    sp = self.project_cam_point(*self.to_camera_space(lx, ly, lz, player, yaw, pitch), fov)
                    if sp and 0 <= sp[0] <= self.W and 0 <= sp[1] <= self.H:
                        txt = self.label_font.render(b.label, True, b.tint)
                        bg = pygame.Rect(sp[0] - txt.get_width() // 2 - 10, sp[1] - txt.get_height() // 2 - 4, txt.get_width() + 20, txt.get_height() + 8)
                        pygame.draw.rect(screen, (18, 22, 32), bg, border_radius=8)
                        pygame.draw.rect(screen, b.tint, bg, 2, border_radius=8)
                        screen.blit(txt, (sp[0] - txt.get_width() // 2, sp[1] - txt.get_height() // 2))

    def render_boxes(self, screen, boxes, player, yaw, pitch, fov, quality=0, time_hour=14.0, flash_on=False):
        if not self._init:
            boxes.clear()
            boxes.extend(self.world_boxes)
            self._init = True

        cp = math.cos(pitch)
        look_dir = (math.sin(yaw) * cp, math.sin(pitch), math.cos(yaw) * cp)
        sx, sy, sz, sun_dx, sun_dz, sun_vis, sky = self.get_sun_state(time_hour)
        day_k = max(0.0, min(1.0, (sy + 0.15) / 1.15))

        if quality == 3:
            screen.fill((0, 0, 0, 0))
            self._draw_labels(screen, boxes, player, yaw, pitch, fov)
            return len(boxes)

        screen.fill(sky)
        if sy > -0.15:
            cam_p = self.to_camera_space(player.x + sx * 120.0, player.y + sy * 120.0, player.z + sz * 120.0, player, yaw, pitch)
            sp = self.project_cam_point(*cam_p, fov)
            if sp and cam_p[2] > 1.0:
                r = max(18, int(fov * 0.042))
                pygame.draw.circle(screen, (255, 220, 110), sp, int(r * 1.45), 4)
                pygame.draw.circle(screen, (255, 245, 190), sp, r)

        for fl in self.floors:
            plat = []
            self._collect_faces(fl, player, yaw, pitch, fov, plat, quality, day_k, look_dir, flash_on)
            for _, pts, col, _ in plat:
                pygame.draw.polygon(screen, col, pts)
                pygame.draw.polygon(screen, (185, 195, 210), pts, 2)

        if quality >= 1:
            draw_projected_shadows(self, screen, boxes, player, yaw, pitch, fov, quality, sun_dx, sun_dz, sun_vis, True, day_k)

        vis = []
        for b in boxes:
            if not b.is_floor:
                self._collect_faces(b, player, yaw, pitch, fov, vis, quality, day_k, look_dir, flash_on)
        vis.sort(key=lambda item: item[0], reverse=True)

        for _, pts, col, is_tp in vis:
            pygame.draw.polygon(screen, col, pts)
            pygame.draw.polygon(screen, (255, 255, 255) if is_tp else (15, 22, 28), pts, 2)

        if quality >= 1:
            draw_projected_shadows(self, screen, boxes, player, yaw, pitch, fov, quality, sun_dx, sun_dz, sun_vis, False, day_k)

        if quality == 2:
            for lx, ly, lz, lcol, _ in self.point_lights:
                if math.hypot(lx - player.x, lz - player.z) <= 32.0:
                    cam_p = self.to_camera_space(lx, ly, lz, player, yaw, pitch)
                    sp = self.project_cam_point(*cam_p, fov)
                    if sp and cam_p[2] > 0.3 and -150 <= sp[0] <= self.W + 150 and -150 <= sp[1] <= self.H + 150:
                        r = max(12, min(120, int((fov / cam_p[2]) * 0.75)))
                        pygame.draw.circle(screen, lcol, sp, r, 4)
                        pygame.draw.circle(screen, lcol, sp, max(6, int(r * 0.55)))
                        pygame.draw.circle(screen, (255, 255, 255), sp, max(4, int(r * 0.3)))

        self._draw_labels(screen, boxes, player, yaw, pitch, fov)
        return len(vis)
