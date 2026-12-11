import math
import pygame


def convex_hull_2d(points):
    pts = sorted(set((round(p[0], 4), round(p[1], 4)) for p in points))
    if len(pts) <= 2:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)

    upper = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)

    return lower[:-1] + upper[:-1]


def clip_poly_rect_xz(poly, min_x, min_z, max_x, max_z):
    edges = [
        (lambda p: p[0] >= min_x, lambda p1, p2: (min_x, p1[1] + (p2[1] - p1[1]) * (min_x - p1[0]) / (p2[0] - p1[0]))),
        (lambda p: p[0] <= max_x, lambda p1, p2: (max_x, p1[1] + (p2[1] - p1[1]) * (max_x - p1[0]) / (p2[0] - p1[0]))),
        (lambda p: p[1] >= min_z, lambda p1, p2: (p1[0] + (p2[0] - p1[0]) * (min_z - p1[1]) / (p2[1] - p1[1]), min_z)),
        (lambda p: p[1] <= max_z, lambda p1, p2: (p1[0] + (p2[0] - p1[0]) * (max_z - p1[1]) / (p2[1] - p1[1]), max_z)),
    ]
    pts = list(poly)
    for inside, intersect in edges:
        if not pts:
            return []
        res = []
        for i in range(len(pts)):
            curr, prev = pts[i], pts[i - 1]
            ci, pi = inside(curr), inside(prev)
            if ci != pi:
                res.append(intersect(prev, curr))
            if ci:
                res.append(curr)
        pts = res
    return pts


def draw_projected_shadows(renderer, screen, boxes, player, yaw, pitch, fov, quality, sun_dx, sun_dz, sun_visible, floors_only=None, day_k=1.0):
    if not sun_visible or day_k <= 0.18:
        return  # на закате/в сумерках тени исчезают заранее, без светлых полос

    receivers, casters = [], []
    for b in boxes:
        if b.teleport_to or b.min_y > 4.2:
            continue
        cx, cz = (b.min_x + b.max_x) * 0.5, (b.min_z + b.max_z) * 0.5
        if not b.is_floor and math.hypot(cx - player.x, cz - player.z) > 32.0:
            continue
        if not b.is_floor and b.min_y < 8.0:
            casters.append(b)
        if floors_only is True and not b.is_floor:
            continue
        if floors_only is False and b.is_floor:
            continue
        if player.y > b.max_y + 0.02:
            receivers.append(b)

    def draw_poly(poly_xz, surf):
        rx0, rz0, rx1, rz1 = surf.min_x, surf.min_z, surf.max_x, surf.max_z
        if surf.is_floor and surf.max_z > -15.0:
            rx0, rz0, rx1, rz1 = -10.0, -10.0, 10.0, 10.0
        clipped_xz = clip_poly_rect_xz(poly_xz, rx0, rz0, rx1, rz1)
        clipped_xz = clip_poly_rect_xz(poly_xz, surf.min_x, surf.min_z, surf.max_x, surf.max_z)
        if len(clipped_xz) < 3:
            return
        sy = surf.max_y + 0.001
        cam_poly = [renderer.to_camera_space(px, sy, pz, player, yaw, pitch) for px, pz in clipped_xz]
        near_poly = renderer._clip_near(cam_poly)
        if len(near_poly) >= 3:
            pts = [renderer.project_cam_point(*pt, fov) for pt in near_poly]
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            if not (max(xs) < 0 or min(xs) > renderer.W or max(ys) < 0 or min(ys) > renderer.H):
                # Согласуем яркость тени с реальной яркостью освещённой поверхности (всегда темнее пола!)
                sun_k = 0.35 + 0.65 * day_k
                if quality == 2:
                    surf_lit = 0.22 * sun_k
                    sh_k = surf_lit * 0.52
                else:
                    sh_k = sun_k * 0.56
                col = tuple(max(8, int(surf.tint[k] * sh_k)) for k in range(3))
                pygame.draw.polygon(screen, col, pts)

    for caster in casters:
        for surf in receivers:
            if surf is caster or surf.max_y >= caster.max_y - 0.02 or (caster.min_y - surf.max_y) > 4.0:
                continue

            dh_top = caster.max_y - surf.max_y
            dh_bot = max(0.0, caster.min_y - surf.max_y)
            if dh_top > 16.0:
                continue
            ox0, oz0 = sun_dx * dh_bot, sun_dz * dh_bot
            ox1, oz1 = sun_dx * dh_top, sun_dz * dh_top
            x0, z0, x1, z1 = caster.min_x, caster.min_z, caster.max_x, caster.max_z
            bot_pts = [(x0 + ox0, z0 + oz0), (x1 + ox0, z0 + oz0), (x1 + ox0, z1 + oz0), (x0 + ox0, z1 + oz0)]
            top_pts = [(x0 + ox1, z0 + oz1), (x1 + ox1, z0 + oz1), (x1 + ox1, z1 + oz1), (x0 + ox1, z1 + oz1)]
            draw_poly(convex_hull_2d(bot_pts + top_pts), surf)

    foot_y = player.y - player.eye_height
    head_y = player.y + 0.55
    for surf in receivers:
        if surf.max_y <= foot_y + 0.05 and (foot_y - surf.max_y) < 1.8:
            dh_foot = max(0.0, foot_y - surf.max_y)
            dh_head = max(0.2, head_y - surf.max_y)
            r_foot, r_head = 0.34, 0.24
            fx, fz = player.x + sun_dx * dh_foot, player.z + sun_dz * dh_foot
            hx, hz = player.x + sun_dx * dh_head, player.z + sun_dz * dh_head
            pts = []
            for i in range(8):
                a = i * math.pi / 4
                pts.append((fx + math.cos(a) * r_foot, fz + math.sin(a) * r_foot))
                pts.append((hx + math.cos(a) * r_head, hz + math.sin(a) * r_head))
            draw_poly(convex_hull_2d(pts), surf)
