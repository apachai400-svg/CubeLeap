import math
from physics import BoxCollider

MAX_HEAD_OFFSET = math.radians(35.0)

def _norm_angle(a):
    while a > math.pi:
        a -= 2.0 * math.pi
    while a < -math.pi:
        a += 2.0 * math.pi
    return a

def update_body_yaw(body_yaw, head_yaw):
    """Голова крутится свободно в пределах ±35°, при превышении 35° тело поворачивается за ней."""
    diff = _norm_angle(head_yaw - body_yaw)
    if diff > MAX_HEAD_OFFSET:
        body_yaw = _norm_angle(head_yaw - MAX_HEAD_OFFSET)
    elif diff < -MAX_HEAD_OFFSET:
        body_yaw = _norm_angle(head_yaw + MAX_HEAD_OFFSET)
    return body_yaw

def _rot_box(px, base_y, pz, yaw, x0, y0, z0, x1, y1, z1, tint):
    """Создаёт BoxCollider, повёрнутый на угол yaw вокруг (px, pz), с корректными 8 вершинами и AABB."""
    cy, sy = math.cos(yaw), math.sin(yaw)
    raw = [
        (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
        (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),
    ]
    verts = []
    xs, ys, zs = [], [], []
    for lx, ly, lz in raw:
        wx = px + lx * cy + lz * sy
        wy = base_y + ly
        wz = pz - lx * sy + lz * cy
        verts.append((wx, wy, wz))
        xs.append(wx)
        ys.append(wy)
        zs.append(wz)

    b = BoxCollider(min(xs), min(ys), min(zs), max(xs), max(ys), max(zs), tint=tint)
    b.vertices = verts
    return b

def build_character_boxes(x, y, z, head_yaw, body_yaw, shirt_color=(45, 110, 215), walk_phase=0.0, move_amt=0.0):
    """Низкополигональный персонаж с раздельными руками, ногами и поворотом головы."""
    base_y = y - 1.0
    swing = math.sin(walk_phase) * 0.14 * min(1.0, move_amt)

    c_skin = (242, 202, 162)
    c_sleeve = (225, 215, 195)
    c_pants = (48, 62, 88)
    c_boots = (42, 34, 30)
    c_helmet = (255, 140, 20)
    c_visor = (225, 110, 10)
    c_eyes = (25, 30, 40)

    parts = [
        # Левая нога + ботинок (с зазором от правой ноги)
        _rot_box(x, base_y, z, body_yaw, -0.18, 0.12, -0.08 + swing, -0.04, 0.66, 0.08 + swing, c_pants),
        _rot_box(x, base_y, z, body_yaw, -0.19, 0.00, -0.09 + swing, -0.03, 0.12, 0.13 + swing, c_boots),

        # Правая нога + ботинок
        _rot_box(x, base_y, z, body_yaw, 0.04, 0.12, -0.08 - swing, 0.18, 0.66, 0.08 - swing, c_pants),
        _rot_box(x, base_y, z, body_yaw, 0.03, 0.00, -0.09 - swing, 0.19, 0.12, 0.13 - swing, c_boots),

        # Торс (жилетка цвета игрока)
        _rot_box(x, base_y, z, body_yaw, -0.20, 0.67, -0.11, 0.20, 1.24, 0.11, shirt_color),

        # Левая рука + кисть (с зазором от торса, чтобы чётко отличалась)
        _rot_box(x, base_y, z, body_yaw, -0.34, 0.80, -0.07 - swing, -0.23, 1.22, 0.07 - swing, c_sleeve),
        _rot_box(x, base_y, z, body_yaw, -0.33, 0.66, -0.06 - swing, -0.24, 0.80, 0.06 - swing, c_skin),

        # Правая рука + кисть
        _rot_box(x, base_y, z, body_yaw, 0.23, 0.80, -0.07 + swing, 0.34, 1.22, 0.07 + swing, c_sleeve),
        _rot_box(x, base_y, z, body_yaw, 0.24, 0.66, -0.06 + swing, 0.33, 0.80, 0.06 + swing, c_skin),

        # Голова, глаза и каска с козырьком — поворачиваются строго по head_yaw!
        _rot_box(x, base_y, z, head_yaw, -0.15, 1.27, -0.15, 0.15, 1.54, 0.15, c_skin),
        _rot_box(x, base_y, z, head_yaw, -0.10, 1.40, 0.14, -0.04, 1.45, 0.16, c_eyes),
        _rot_box(x, base_y, z, head_yaw, 0.04, 1.40, 0.14, 0.10, 1.45, 0.16, c_eyes),
        _rot_box(x, base_y, z, head_yaw, -0.17, 1.51, -0.17, 0.17, 1.63, 0.17, c_helmet),
        _rot_box(x, base_y, z, head_yaw, -0.15, 1.50, 0.16, 0.15, 1.54, 0.24, c_visor),
    ]
    return parts
