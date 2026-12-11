import ctypes
import math
import pygame

c_f = ctypes.c_float

try:
    gles = ctypes.CDLL("libGLESv2.so")
    gles.glCreateShader.restype = ctypes.c_uint
    gles.glCreateProgram.restype = ctypes.c_uint
    gles.glGetUniformLocation.restype = ctypes.c_int
    gles.glShaderSource.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.POINTER(ctypes.c_char_p), ctypes.c_void_p]
    gles.glTexImage2D.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint, ctypes.c_uint, ctypes.c_char_p]
    gles.glTexSubImage2D.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint, ctypes.c_uint, ctypes.c_char_p]
    gles.glVertexAttribPointer.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.c_uint, ctypes.c_ubyte, ctypes.c_int, ctypes.c_void_p]
    HAS_GLES = True
except OSError:
    HAS_GLES = False

VERT_SHADER = """#version 100
attribute vec2 a_pos;
varying vec2 v_uv;
void main() {
    v_uv = a_pos;
    gl_Position = vec4(a_pos, 0.0, 1.0);
}
"""

FRAG_SHADER = """#version 100
precision highp float;
varying vec2 v_uv;

uniform vec2 u_res;
uniform float u_fov;
uniform vec3 u_cam_pos;
uniform vec2 u_angles;
uniform vec3 u_sun_dir;
uniform float u_sun_vis;
uniform float u_day_k;
uniform vec3 u_sky;
uniform float u_flash_on;

uniform int u_box_count;
uniform vec4 u_box_min[32];
uniform vec4 u_box_max[32];
uniform vec4 u_box_col[32];

uniform int u_light_count;
uniform vec4 u_light_pos[6];
uniform vec4 u_light_col[6];

vec2 intersectBox(vec3 ro, vec3 inv, vec3 bmin, vec3 bmax, out vec3 outN) {
    vec3 t0 = (bmin - ro) * inv;
    vec3 t1 = (bmax - ro) * inv;
    vec3 tsmaller = min(t0, t1);
    vec3 tbigger = max(t0, t1);
    float tnear = max(max(tsmaller.x, tsmaller.y), tsmaller.z);
    float tfar = min(min(tbigger.x, tbigger.y), tbigger.z);
    if (tnear > tfar || tfar < 0.05) return vec2(-1.0);
    float t = (tnear > 0.05) ? tnear : tfar;
    vec3 p = ro + (t / inv);
    vec3 c = (bmin + bmax) * 0.5;
    vec3 d = abs((p - c) / ((bmax - bmin) * 0.5));
    if (d.x > d.y && d.x > d.z) outN = vec3(sign(p.x - c.x), 0.0, 0.0);
    else if (d.y > d.z) outN = vec3(0.0, sign(p.y - c.y), 0.0);
    else outN = vec3(0.0, 0.0, sign(p.z - c.z));
    return vec2(t, tfar);
}

int traceScene(vec3 ro, vec3 rd, out float bestT, out vec3 bestN, out vec3 bestCol, out float bestFlag) {
    bestT = 999.0;
    bestN = vec3(0.0, 1.0, 0.0);
    bestCol = u_sky;
    bestFlag = -1.0;
    int hitIdx = -1;
    vec3 inv = 1.0 / rd;
    for (int i = 0; i < 32; i++) {
        if (i >= u_box_count) break;
        vec3 n;
        vec2 h = intersectBox(ro, inv, u_box_min[i].xyz, u_box_max[i].xyz, n);
        if (h.x > 0.05 && h.x < bestT) {
            bestT = h.x;
            bestN = n;
            bestCol = u_box_col[i].rgb;
            bestFlag = u_box_min[i].w;
            hitIdx = i;
        }
    }
    return hitIdx;
}

vec3 shadowFilter(vec3 ro, vec3 rd, float maxDist) {
    vec3 inv = 1.0 / rd;
    vec3 filterCol = vec3(1.0);
    // Мягкая контактная тень от игрока (острая у ног, мягкая у головы)
    vec3 pMin = vec3(u_cam_pos.x - 0.34, u_cam_pos.y - 0.85, u_cam_pos.z - 0.34);
    vec3 pMax = vec3(u_cam_pos.x + 0.34, u_cam_pos.y + 0.55, u_cam_pos.z + 0.34);
    vec3 pn;
    vec2 ph = intersectBox(ro, inv, pMin, pMax, pn);
    if (ph.x > 0.005 && ph.x < maxDist) {
        float pThick = ph.y - ph.x;
        float pSoft = clamp(0.02 + ph.x * 0.06, 0.02, 0.28);
        float pVis = 1.0 - smoothstep(0.0, pSoft, pThick);
        filterCol *= pVis;
        if (pVis < 0.01) return vec3(0.0);
    }

    for (int i = 0; i < 32; i++) {
        if (i >= u_box_count) break;
        if ((u_box_min[i].w > 1.5 && u_box_min[i].w < 2.5) || u_box_min[i].y > 4.2) continue;
        vec3 n;
        vec2 h = intersectBox(ro, inv, u_box_min[i].xyz, u_box_max[i].xyz, n);
        if (h.x > 0.02 && h.x < maxDist) {
            float a = u_box_col[i].a;
            float thick = h.y - h.x;
            float softWidth = clamp(0.015 + h.x * 0.055, 0.015, 0.45);
            float shadowAmt = smoothstep(0.0, softWidth, thick);
            if (a > 0.95) {
                filterCol *= (1.0 - shadowAmt);
                if (filterCol.r < 0.01) return vec3(0.0);
            } else {
                vec3 glassCol = mix(vec3(1.0), u_box_col[i].rgb * 1.45, (1.0 - a) * shadowAmt);
                filterCol *= glassCol;
            }
        }
    }
    return filterCol;
}

vec3 shadeHit(vec3 hp, vec3 n, vec3 tint, float flag, vec3 lookDir) {
    if (abs(flag - 2.0) < 0.2) {
        return tint * 1.45 + vec3(0.25);
    }
    float ambient = 0.26 + 0.08 * max(n.y, 0.0);
    float direct = ambient;
    float ndots = dot(n, u_sun_dir);
    float sunK = clamp(u_sun_dir.y * 2.5 + 0.35, 0.0, 1.0);
    vec3 sunTint = vec3(1.0);
    if (u_sun_vis > 0.5 && ndots > 0.01) {
        vec3 sFilter = shadowFilter(hp + n * 0.0025, u_sun_dir, 30.0);
        direct += 0.78 * ndots * sunK * max(max(sFilter.r, sFilter.g), sFilter.b);
        sunTint = sFilter;
    }
    vec3 col = tint * direct * sunTint;

    for (int i = 0; i < 6; i++) {

        vec3 lv = u_light_pos[i].xyz - hp;
        float dist = length(lv);
        float rad = u_light_pos[i].w;
        if (dist < rad) {
            vec3 ldir = lv / max(0.001, dist);
            float ndotl = dot(n, ldir);
            if (ndotl > 0.01) {
                vec3 lFilter = shadowFilter(hp + n * 0.0025, ldir, dist - 0.0025);
                float att = pow(1.0 - dist / rad, 1.4) * ndotl * 1.15;
                col += (tint * 0.5 + 0.18) * (u_light_col[i].rgb * lFilter) * att;
            }
        }
    }

    if (u_flash_on > 0.5) {
        vec3 lv = u_cam_pos - hp;
        float dist = length(lv);
        float rad = 12.0;
        if (dist < rad) {
            vec3 ldir = lv / max(0.001, dist);
            float ndotl = max(dot(n, ldir), 0.15);
            float att = pow(1.0 - dist / rad, 1.5) * ndotl * 1.15;
            col += (tint * 0.55 + 0.20) * vec3(1.0, 0.58, 0.22) * att;
        }
    }

    return clamp(col, 0.0, 1.0);
}

void main() {
    float yaw = u_angles.x;
    float pitch = u_angles.y;
    float cy = cos(yaw), sy = sin(yaw);
    float cp = cos(pitch), sp = sin(pitch);

    vec2 px = (vec2(v_uv.x, -v_uv.y) * 0.5) * u_res / u_fov;
    vec3 r1 = vec3(px.x, px.y * cp + sp, -px.y * sp + cp);
    vec3 rd = normalize(vec3(r1.x * cy + r1.z * sy, r1.y, -r1.x * sy + r1.z * cy));
    vec3 lookDir = normalize(vec3(sy * cp, sp, cy * cp));

    float t, flag;
    vec3 n, tint, glow, rglow;
    int hit = traceScene(u_cam_pos, rd, t, n, tint, flag);
    vec3 finalCol;

    if (hit < 0) {
        float sdot = dot(rd, u_sun_dir);
        finalCol = (u_sun_vis > 0.5 && sdot > 0.996) ? vec3(1.0, 0.96, 0.75) : u_sky;
    } else {
        vec3 hp = u_cam_pos + rd * t;
        finalCol = shadeHit(hp, n, tint, flag, lookDir);
        if (flag > 2.5) {
            finalCol = mix(u_sky * (tint * 1.35), finalCol, 0.45);
        }
        if (abs(flag - 1.0) < 0.2 && n.y > 0.5) {
            float rt, rflag;
            vec3 rn, rtint;
            vec3 rrd = vec3(rd.x, -rd.y, rd.z);
            int rhit = traceScene(hp + vec3(0.0, 0.03, 0.0), rrd, rt, rn, rtint, rflag);
            vec3 refl = (rhit < 0) ? u_sky : shadeHit(hp + vec3(0.0, 0.03, 0.0) + rrd * rt, rn, rtint, rflag, lookDir);
            finalCol = mix(finalCol, refl, 0.30);
        }
    }

 if (u_sun_dir.y > -0.1) {
     float maxRay = (hit < 0) ? 26.0 : min(t, 26.0);
     vec3 sunCol = mix(vec3(1.0, 0.55, 0.25), vec3(1.0, 0.95, 0.80), clamp(u_sun_dir.y * 2.0 + 0.3, 0.0, 1.0));
     float viewSun = pow(max(dot(rd, u_sun_dir), 0.0), 2.0) * 0.65 + 0.35;
     float shaft = 0.35 + 0.65 * pow(max(0.0, sin((u_cam_pos.x + rd.x * maxRay * 0.45) * 1.1 + (u_cam_pos.z + rd.z * maxRay * 0.45) * 1.1)), 2.0);
     finalCol += sunCol * (maxRay / 26.0) * viewSun * shaft * 0.42;
 }
 finalCol = clamp(finalCol, 0.0, 1.0);
 gl_FragColor = vec4(finalCol, 1.0);
}
"""

UI_VERT = """#version 100
attribute vec2 a_pos;
varying vec2 v_uv;
void main() {
    v_uv = vec2((a_pos.x + 1.0) * 0.5, (1.0 - a_pos.y) * 0.5);
    gl_Position = vec4(a_pos, 0.0, 1.0);
}
"""

UI_FRAG = """#version 100
precision highp float;
varying vec2 v_uv;
uniform sampler2D u_tex;
void main() {
    gl_FragColor = texture2D(u_tex, v_uv);
}
"""
class GPURaytracer:
    def __init__(self, W, H, win_w, win_h):
        self.W, self.H = W, H
        self.win_w, self.win_h = win_w, win_h
        self.rt_w, self.rt_h = 4096, max(1, int(4096 * (win_h / max(1, win_w))))
        self.ready = False
        if not HAS_GLES:
            return
        try:
            self.rt_prog = self._build_program(VERT_SHADER, FRAG_SHADER)
            self.ui_prog = self._build_program(UI_VERT, UI_FRAG)
            quad = (c_f * 8)(-1.0, -1.0, 1.0, -1.0, -1.0, 1.0, 1.0, 1.0)
            self.vbo = ctypes.c_uint(0)
            gles.glGenBuffers(1, ctypes.byref(self.vbo))
            gles.glBindBuffer(0x8892, self.vbo)
            gles.glBufferData(0x8892, ctypes.sizeof(quad), quad, 0x88E4)

            self.fbo = ctypes.c_uint(0)
            self.rt_tex = ctypes.c_uint(0)
            gles.glGenFramebuffers(1, ctypes.byref(self.fbo))
            gles.glGenTextures(1, ctypes.byref(self.rt_tex))
            gles.glBindTexture(0x0DE1, self.rt_tex)
            gles.glTexParameteri(0x0DE1, 0x2801, 0x2601)
            gles.glTexParameteri(0x0DE1, 0x2800, 0x2601)
            gles.glTexParameteri(0x0DE1, 0x2802, 0x812F)
            gles.glTexParameteri(0x0DE1, 0x2803, 0x812F)
            gles.glTexImage2D(0x0DE1, 0, 0x1908, self.rt_w, self.rt_h, 0, 0x1908, 0x1401, None)
            gles.glBindFramebuffer(0x8D40, self.fbo)
            gles.glFramebufferTexture2D(0x8D40, 0x8CE0, 0x0DE1, self.rt_tex, 0)
            gles.glBindFramebuffer(0x8D40, 0)

            self.ui_tex = ctypes.c_uint(0)
            gles.glGenTextures(1, ctypes.byref(self.ui_tex))
            gles.glBindTexture(0x0DE1, self.ui_tex)
            gles.glTexParameteri(0x0DE1, 0x2801, 0x2601)
            gles.glTexParameteri(0x0DE1, 0x2800, 0x2601)
            gles.glTexParameteri(0x0DE1, 0x2802, 0x812F)
            gles.glTexParameteri(0x0DE1, 0x2803, 0x812F)
            gles.glTexImage2D(0x0DE1, 0, 0x1908, W, H, 0, 0x1908, 0x1401, None)
            self.ready = True
        except Exception:
            self.ready = False
        
    def _compile(self, stype, src):
        sh = gles.glCreateShader(stype)
        c_src = ctypes.c_char_p(src.encode("utf-8"))
        gles.glShaderSource(sh, 1, ctypes.byref(c_src), None)
        gles.glCompileShader(sh)
        return sh

    def _build_program(self, vsrc, fsrc):
        vs = self._compile(0x8B31, vsrc)
        fs = self._compile(0x8B30, fsrc)
        prog = gles.glCreateProgram()
        gles.glAttachShader(prog, vs)
        gles.glAttachShader(prog, fs)
        gles.glLinkProgram(prog)
        return prog

    def _loc(self, prog, name):
        return gles.glGetUniformLocation(prog, name.encode("utf-8"))

    def render_rt_pass(self, boxes, point_lights, player, yaw, pitch, fov, sun_state, flash_on):
        gles.glBindFramebuffer(0x8D40, self.fbo)
        gles.glViewport(0, 0, self.rt_w, self.rt_h)
        gles.glDisable(0x0BE2)
        gles.glUseProgram(self.rt_prog)

        sx, sy, sz, _, _, sun_vis, sky = sun_state
        sl = math.sqrt(sx * sx + sy * sy + sz * sz) + 1e-5
        day_k = max(0.0, min(1.0, (sy + 0.15) / 1.15))

        gles.glUniform2f(self._loc(self.rt_prog, "u_res"), c_f(self.rt_w), c_f(self.rt_h))
        gles.glUniform1f(self._loc(self.rt_prog, "u_fov"), c_f(fov))
        gles.glUniform3f(self._loc(self.rt_prog, "u_cam_pos"), c_f(player.x), c_f(player.y), c_f(player.z))
        gles.glUniform2f(self._loc(self.rt_prog, "u_angles"), c_f(yaw), c_f(pitch))
        gles.glUniform3f(self._loc(self.rt_prog, "u_sun_dir"), c_f(sx / sl), c_f(sy / sl), c_f(sz / sl))
        gles.glUniform1f(self._loc(self.rt_prog, "u_sun_vis"), c_f(1.0 if sun_vis else 0.0))
        gles.glUniform1f(self._loc(self.rt_prog, "u_day_k"), c_f(day_k))
        gles.glUniform3f(self._loc(self.rt_prog, "u_sky"), c_f(sky[0] / 255.0), c_f(sky[1] / 255.0), c_f(sky[2] / 255.0))
        gles.glUniform1f(self._loc(self.rt_prog, "u_flash_on"), c_f(1.0 if flash_on else 0.0))

        near = sorted(
            [b for b in boxes if math.hypot((b.min_x + b.max_x) * 0.5 - player.x, (b.min_z + b.max_z) * 0.5 - player.z) < 36.0],
            key=lambda b: (0 if b.teleport_to else 1, math.hypot((b.min_x + b.max_x) * 0.5 - player.x, (b.min_z + b.max_z) * 0.5 - player.z))
        )[:32]
        n_b = len(near)
        gles.glUniform1i(self._loc(self.rt_prog, "u_box_count"), n_b)
        bmin_arr = (c_f * (n_b * 4))()
        bmax_arr = (c_f * (n_b * 4))()
        bcol_arr = (c_f * (n_b * 4))()
        for i, b in enumerate(near):
            fl = 2.0 if b.teleport_to else (1.0 if b.is_floor else 0.0)
            bmin_arr[i * 4:i * 4 + 4] = [b.min_x, b.min_y, b.min_z, fl]
            bmax_arr[i * 4:i * 4 + 4] = [b.max_x, b.max_y, b.max_z, 0.0]
            bcol_arr[i * 4:i * 4 + 4] = [b.tint[0] / 255.0, b.tint[1] / 255.0, b.tint[2] / 255.0, getattr(b, "alpha", 1.0)]

        gles.glUniform4fv(self._loc(self.rt_prog, "u_box_min"), n_b, bmin_arr)
        gles.glUniform4fv(self._loc(self.rt_prog, "u_box_max"), n_b, bmax_arr)
        gles.glUniform4fv(self._loc(self.rt_prog, "u_box_col"), n_b, bcol_arr)

        l_list = point_lights[:10]
        n_l = len(l_list)
        gles.glUniform1i(self._loc(self.rt_prog, "u_light_count"), n_l)
        lpos_arr = (c_f * (n_l * 4))()
        lcol_arr = (c_f * (n_l * 4))()
        for i, (lx, ly, lz, lc, lr) in enumerate(l_list):
            lpos_arr[i * 4:i * 4 + 4] = [lx, ly, lz, lr]
            lcol_arr[i * 4:i * 4 + 4] = [lc[0] / 255.0, lc[1] / 255.0, lc[2] / 255.0, 1.0]
        gles.glUniform4fv(self._loc(self.rt_prog, "u_light_pos"), n_l, lpos_arr)
        gles.glUniform4fv(self._loc(self.rt_prog, "u_light_col"), n_l, lcol_arr)

        gles.glBindBuffer(0x8892, self.vbo)
        gles.glEnableVertexAttribArray(0)
        gles.glVertexAttribPointer(0, 2, 0x1406, 0, 0, 0)
        gles.glDrawArrays(0x0005, 0, 4)

        gles.glBindFramebuffer(0x8D40, 0)
        gles.glViewport(0, 0, self.win_w, self.win_h)
        gles.glUseProgram(self.ui_prog)
        gles.glActiveTexture(0x84C0)
        gles.glBindTexture(0x0DE1, self.rt_tex)
        gles.glUniform1i(self._loc(self.ui_prog, "u_tex"), 0)
        gles.glDrawArrays(0x0005, 0, 4)

    def blit_surface_to_gl(self, surf, alpha_blend=False):
        raw = pygame.image.tostring(surf, "RGBA", False)
        gles.glBindFramebuffer(0x8D40, 0)
        gles.glViewport(0, 0, self.win_w, self.win_h)
        if alpha_blend:
            gles.glEnable(0x0BE2)
            gles.glBlendFunc(0x0302, 0x0303)
        else:
            gles.glDisable(0x0BE2)
        gles.glUseProgram(self.ui_prog)
        gles.glActiveTexture(0x84C0)
        gles.glBindTexture(0x0DE1, self.ui_tex)
        gles.glTexSubImage2D(0x0DE1, 0, 0, 0, self.W, self.H, 0x1908, 0x1401, raw)
        gles.glUniform1i(self._loc(self.ui_prog, "u_tex"), 0)
        gles.glBindBuffer(0x8892, self.vbo)
        gles.glEnableVertexAttribArray(0)
        gles.glVertexAttribPointer(0, 2, 0x1406, 0, 0, 0)
        gles.glDrawArrays(0x0005, 0, 4)
