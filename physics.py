class BoxCollider:
    FACES = [
        ((4, 5, 6, 7), (0, 0, 1),  (220, 220, 220)),
        ((1, 0, 3, 2), (0, 0, -1), (185, 185, 185)),
        ((1, 2, 6, 5), (1, 0, 0),  (205, 205, 205)),
        ((0, 4, 7, 3), (-1, 0, 0), (170, 170, 170)),
        ((3, 7, 6, 2), (0, 1, 0),  (250, 250, 250)),
        ((0, 1, 5, 4), (0, -1, 0), (140, 140, 140)),
    ]

    def __init__(self, min_x, min_y, min_z, max_x, max_y, max_z, tint=(0, 220, 180), teleport_to=None, label=None, is_floor=False, alpha=1.0):
        self.min_x, self.min_y, self.min_z = min_x, min_y, min_z
        self.max_x, self.max_y, self.max_z = max_x, max_y, max_z
        self.tint = tint
        self.teleport_to = teleport_to
        self.label = label
        self.is_floor = is_floor
        self.alpha = alpha
        self.vertices = [
            (min_x, min_y, min_z), (max_x, min_y, min_z),
            (max_x, max_y, min_z), (min_x, max_y, min_z),
            (min_x, min_y, max_z), (max_x, min_y, max_z),
            (max_x, max_y, max_z), (min_x, max_y, max_z),
        ]


class PlayerPhysics:
    LOBBY_SPAWN = (0.0, 1.5, -5.0)

    def __init__(self, x=0.0, y=1.5, z=-5.0):
        self.x, self.y, self.z = x, y, z
        self.vy = 0.0
        self.on_ground = False
        self.half_w, self.eye_height, self.head_clear = 0.35, 1.0, 0.2
        self.tp_cooldown = 0.0

    def get_aabb(self, x, y, z, foot_eps=0.0):
        return (x - self.half_w, y - self.eye_height + foot_eps, z - self.half_w,
                x + self.half_w, y + self.head_clear, z + self.half_w)

    @staticmethod
    def overlaps(a, b):
        return (a[0] < b.max_x and a[3] > b.min_x and
                a[1] < b.max_y and a[4] > b.min_y and
                a[2] < b.max_z and a[5] > b.min_z)

    def jump(self):
        if self.on_ground:
            self.vy = 0.23
            self.on_ground = False

    def update(self, dx, dz, dt, boxes, floor_y=-1.0):
        if self.tp_cooldown > 0:
            self.tp_cooldown = max(0.0, self.tp_cooldown - dt)

        if self.tp_cooldown <= 0:
            pa = self.get_aabb(self.x, self.y, self.z)
            for b in boxes:
                if b.teleport_to and (pa[0] < b.max_x + 0.05 and pa[3] > b.min_x - 0.05 and
                                     pa[1] <= b.max_y + 0.25 and pa[4] >= b.min_y - 0.05 and
                                     pa[2] < b.max_z + 0.05 and pa[5] > b.min_z - 0.05):
                    self.x, self.y, self.z = b.teleport_to
                    self.vy = 0.0
                    self.tp_cooldown = 25.0
                    return

        skin = 1e-4
        self.x += dx
        pa = self.get_aabb(self.x, self.y, self.z, 0.02)
        for b in boxes:
            if not b.teleport_to and self.overlaps(pa, b):
                self.x = (b.min_x - self.half_w - skin) if dx > 0 else (b.max_x + self.half_w + skin)
                pa = self.get_aabb(self.x, self.y, self.z, 0.02)

        self.z += dz
        pa = self.get_aabb(self.x, self.y, self.z, 0.02)
        for b in boxes:
            if not b.teleport_to and self.overlaps(pa, b):
                self.z = (b.min_z - self.half_w - skin) if dz > 0 else (b.max_z + self.half_w + skin)
                pa = self.get_aabb(self.x, self.y, self.z, 0.02)

        prev_foot_y = self.y - self.eye_height
        self.vy -= 0.012 * dt
        self.y += self.vy * dt
        self.on_ground = False

        if self.y - self.eye_height <= floor_y - 100.0:
            self.x, self.y, self.z = self.LOBBY_SPAWN
            self.vy, self.on_ground = 0.0, True
            return

        pa = self.get_aabb(self.x, self.y, self.z)
        for b in boxes:
            if not b.teleport_to and self.overlaps(pa, b):
                if self.vy <= 0 and prev_foot_y >= b.max_y - 25.0:
                    self.y, self.vy, self.on_ground = b.max_y + self.eye_height, 0.0, True
                elif self.vy > 0 and (self.y + self.head_clear - self.vy * dt) <= b.min_y + 0.08:
                    self.y, self.vy = b.min_y - self.head_clear, 0.0
                pa = self.get_aabb(self.x, self.y, self.z)
