# -*- coding: utf-8 -*-
"""纳米载体与磷脂双层建模（1 Blender unit = 1 nm）。

v0.4 修复与增强：
1. 拆分 `outer_heads` / `inner_heads`，并按当前 `cut` 的**真实可见球面面积**分别计算
   `outer_density_per_nm2` 与 `inner_density_per_nm2`；
2. `n_in` 与 `n_out` 均受 `max_headgroups` 保护；
3. 腔内药物引入 **3D 空间网格哈希最小距离碰撞检测**（零穿插、不穿透内小叶）；
4. 支持 `drug_style="spheres" | "ball_and_stick"`（按 CPK 杂原子上色）；
5. 支持 `carrier_type="liposome" | "peg_liposome" | "micelle"`；
6. 消除此前重复定义的 `_fib` / `_tube`。
"""
from __future__ import annotations

from pathlib import Path

from . import runner
from .ligand_geom import _LIGAND_GEOM
from .studio import _STUDIO, studio_code

_LIPID_COMMON = r"""
import bmesh
import math
import random
from mathutils import Vector, Quaternion


def _fib(n, jitter=0.0, seed=1):
    rnd = random.Random(seed)
    pts = []
    ga = math.pi * (3 - math.sqrt(5))
    for i in range(n):
        y = 1 - 2 * (i + 0.5) / n
        r = math.sqrt(max(0.0, 1 - y * y))
        th = ga * i
        v = Vector((math.cos(th) * r, y, math.sin(th) * r))
        if jitter:
            v = (v + Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-1, 1))) * jitter).normalized()
        pts.append(v)
    return pts


def _tangent_frame(n):
    up = Vector((0, 0, 1))
    if abs(n.dot(up)) > 0.95:
        up = Vector((1, 0, 0))
    e1 = n.cross(up).normalized()
    e2 = n.cross(e1).normalized()
    return e1, e2


def _visible_area(r_nm, cut, slice_nm):
    full = 4.0 * math.pi * r_nm * r_nm
    if cut == "none":
        return full
    if cut == "half":
        return 0.5 * full
    if cut == "slice":
        # 球带面积 = 2πR * (2 * min(slice_nm, R))
        h = 2.0 * min(float(slice_nm), r_nm)
        return 2.0 * math.pi * r_nm * h
    return 0.75 * full  # quarter cutout


def _tube(bm, pts, radius, seg=5):
    rings = []
    for i, p in enumerate(pts):
        if i == 0:
            d = pts[1] - pts[0]
        elif i == len(pts) - 1:
            d = pts[-1] - pts[-2]
        else:
            d = pts[i + 1] - pts[i - 1]
        if d.length < 1e-9:
            continue
        d.normalize()
        ref = Vector((0, 0, 1)) if abs(d.z) < 0.9 else Vector((1, 0, 0))
        a = d.cross(ref).normalized()
        b = d.cross(a).normalized()
        ring = [bm.verts.new(p + a * (math.cos(2 * math.pi * k / seg) * radius)
                               + b * (math.sin(2 * math.pi * k / seg) * radius))
                for k in range(seg)]
        rings.append(ring)
    for i in range(len(rings) - 1):
        r1, r2 = rings[i], rings[i + 1]
        for k in range(seg):
            k2 = (k + 1) % seg
            try:
                bm.faces.new((r1[k], r1[k2], r2[k2], r2[k]))
            except ValueError:
                pass


def _tail(bm, start, direction, n_carbons, seg_len=0.127, radius=0.085, seed=1, wobble=0.22):
    rnd = random.Random(seed)
    pts = [start.copy()]
    p = start.copy()
    d = direction.normalized()
    e1, e2 = _tangent_frame(d)
    phase = rnd.uniform(0, 6.28)
    for i in range(n_carbons):
        ang = phase + i * 2.4
        side = (e1 * math.cos(ang) + e2 * math.sin(ang)) * (seg_len * wobble)
        p = p + d * seg_len + side
        pts.append(p.copy())
    _tube(bm, pts, radius)


def _head_group(bm, center, normal, head_r=0.30, chol_r=0.20):
    e1, _ = _tangent_frame(normal)
    m = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=head_r)
    bmesh.ops.translate(bm, verts=m["verts"], vec=center)
    m = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=chol_r)
    bmesh.ops.translate(bm, verts=m["verts"], vec=center + normal * (head_r + chol_r * 0.75))
    for s in (-1, 1):
        m = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=chol_r * 0.85)
        bmesh.ops.translate(bm, verts=m["verts"],
                            vec=center + e1 * (s * head_r * 1.05) + normal * head_r * 0.45)


def _peg(bm, center, normal, n=8, radius=0.055):
    e1, _ = _tangent_frame(normal)
    p = center.copy()
    for i in range(n):
        p = p + normal * 0.35 + e1 * (0.10 if i % 2 == 0 else -0.10)
        m = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=radius * (1.0 - 0.03 * i))
        bmesh.ops.translate(bm, verts=m["verts"], vec=p)


def _aligned_cone(bm, start, end, r1, r2=0.0, seg=6):
    v = Vector(end) - Vector(start)
    L = v.length
    if L < 1e-6:
        return None
    c = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg,
                              radius1=r1, radius2=(r2 if r2 else r1), depth=L)
    rot = Vector((0, 0, 1)).rotation_difference(v.normalized()).to_matrix().to_4x4()
    bmesh.ops.transform(bm, matrix=rot, verts=c["verts"])
    bmesh.ops.translate(bm, verts=c["verts"], vec=(Vector(start) + v / 2))
    return c


def _pack_non_overlapping(target_n, r_in, min_dist, rnd, clustered=True):
    # 3D 空间网格哈希碰撞检测，保证相邻药物中心距 >= min_dist
    cell = max(min_dist, 0.2)
    grid = {}
    placed = []
    offs = [(dx, dy, dz) for dx in (-1, 0, 1) for dy in (-1, 0, 1) for dz in (-1, 0, 1)]
    clusters = []
    if clustered:
        nc = max(1, int(round(target_n / 40.0)))
        for _ in range(nc):
            cv = Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 1)))
            if cv.length < 1e-6:
                cv = Vector((1, 0, 0))
            clusters.append(cv.normalized() * (r_in * rnd.uniform(0.15, 0.55)))
    md2 = min_dist * min_dist
    tries = 0
    max_tries = max(400, target_n * 80)
    while len(placed) < target_n and tries < max_tries:
        tries += 1
        if clustered:
            cc = clusters[len(placed) % len(clusters)]
            v = cc + Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 1))) * (r_in * 0.22)
        else:
            v = Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-1, 1))) * r_in
        if v.length > r_in:
            continue
        ck = (int(v.x // cell), int(v.y // cell), int(v.z // cell))
        ok = True
        for dx, dy, dz in offs:
            for j in grid.get((ck[0] + dx, ck[1] + dy, ck[2] + dz), ()):
                if (v - placed[j]).length_squared < md2:
                    ok = False
                    break
            if not ok:
                break
        if not ok:
            continue
        grid.setdefault(ck, []).append(len(placed))
        placed.append(v)
    return placed
"""


def lipid_code(radius_nm: float = 30.0, bilayer_nm: float = 4.2,
               spacing_nm: float = 0.85, cut: str = "slice", slice_nm: float = 1.6,
               tail_carbons: int = 16, peg_every: int = 12, peg_len: int = 8,
               head_color=(0.74, 0.87, 0.97), tail_color=(0.96, 0.87, 0.70),
               inner_color=(0.50, 0.68, 0.92), peg_color=(0.55, 0.86, 0.72),
               jitter: float = 0.10, seed: int = 11,
               drug_sdf: str | None = None, drug_count: int = 0,
               drug_scale: float = 1.0, drug_style: str = "ball_and_stick",
               carrier_type: str = "liposome", max_headgroups: int = 60000) -> str:
    """原子级脂质体 / PEG 化隐形脂质体 / 胶束（真实可见面积密度 + 药物防碰撞装填）。"""
    drug_line = str(Path(drug_sdf).as_posix()) if drug_sdf else "None"
    eff_peg_every = 0 if carrier_type == "micelle" else (peg_every if peg_every else (12 if carrier_type == "peg_liposome" else 0))
    return f"""
{_STUDIO}
{_LIGAND_GEOM}
{_LIPID_COMMON}
_clear_scene()
R = {float(radius_nm)}
T = {float(bilayer_nm)}
SP = {float(spacing_nm)}
CUT = {cut!r}
SLICE = {float(slice_nm)}
CARRIER = {carrier_type!r}

def visible(v, r_nm):
    if CUT == "none":
        return True
    if CUT == "half":
        return v.y <= 0
    if CUT == "slice":
        return abs(v.y) * r_nm <= SLICE
    return not (v.x > 0 and v.y > 0)

mats = {{
    "head_out": _mat("head_out", {tuple(head_color)!r}, rough=0.30),
    "head_in": _mat("head_in", {tuple(inner_color)!r}, rough=0.32),
    "tail": _mat("tail", {tuple(tail_color)!r}, rough=0.55),
    "peg": _mat("peg", {tuple(peg_color)!r}, rough=0.35),
}}

n_out = min(int(4 * math.pi * R * R / (SP * SP)), {int(max_headgroups)})
n_in = 0 if CARRIER == "micelle" else min(int(4 * math.pi * max(0.5, R - T) ** 2 / (SP * SP)), {int(max_headgroups)})

bm_ho = bmesh.new()
bm_hi = bmesh.new()
bm_t = bmesh.new()
bm_p = bmesh.new()
outer_heads = 0
inner_heads = 0
pegs = 0

for idx, p in enumerate(_fib(n_out, jitter={float(jitter)}, seed={int(seed)})):
    if not visible(p, R):
        continue
    c = p * R
    _head_group(bm_ho, c, p, head_r=0.30, chol_r=0.20)
    outer_heads += 1
    tail_len_c = {int(tail_carbons)} if CARRIER != "micelle" else max(8, int(R / 0.14))
    for s in (-1, 1):
        start = c - p * 0.42 + _tangent_frame(p)[0] * (0.15 * s)
        _tail(bm_t, start, -p, tail_len_c, seed={int(seed)} + idx * 2 + s, wobble=0.50)
    if {int(eff_peg_every)} and idx % {int(eff_peg_every)} == 0:
        _peg(bm_p, c + p * 0.55, p, n={int(peg_len)})
        pegs += 1

if CARRIER != "micelle" and n_in > 0:
    r_inner = max(0.8, R - T)
    for idx, p in enumerate(_fib(n_in, jitter={float(jitter)}, seed={int(seed)} + 7)):
        if not visible(p, r_inner):
            continue
        c = p * r_inner
        _head_group(bm_hi, c, p, head_r=0.30, chol_r=0.20)
        inner_heads += 1
        for s in (-1, 1):
            start = c + p * 0.42 + _tangent_frame(p)[0] * (0.15 * s)
            _tail(bm_t, start, p, {int(tail_carbons)}, seed={int(seed)} + 999 + idx * 2 + s, wobble=0.50)

_smooth(_obj_from_bm("HeadOuter", bm_ho, mats["head_out"]))
if inner_heads:
    _smooth(_obj_from_bm("HeadInner", bm_hi, mats["head_in"]))
_smooth(_obj_from_bm("Tails", bm_t, mats["tail"]))
if pegs:
    _smooth(_obj_from_bm("PEG", bm_p, mats["peg"]))

area_out = _visible_area(R, CUT, SLICE)
area_in = _visible_area(max(0.8, R - T), CUT, SLICE) if inner_heads else 0.0
_MV.update({{
    "carrier_type": CARRIER,
    "outer_heads": outer_heads,
    "inner_heads": inner_heads,
    "headgroups": outer_heads + inner_heads,
    "pegs": pegs,
    "radius_nm": R,
    "bilayer_nm": T,
    "spacing_nm": SP,
    "cut": CUT,
    "outer_area_visible_nm2": round(area_out, 2),
    "outer_density_per_nm2": round(outer_heads / max(area_out, 1e-6), 3),
    "inner_density_per_nm2": round(inner_heads / max(area_in, 1e-6), 3) if inner_heads else 0.0,
}})

DRUG = {drug_line!r}
if DRUG != "None" and {int(drug_count)} > 0 and CARRIER != "micelle":
    da, db = _parse_sdf(DRUG)
    dc = Vector((0, 0, 0))
    for a in da:
        dc += a["xyz"]
    dc /= max(1, len(da))
    base = [(a["xyz"] - dc) * 0.1 * {float(drug_scale)} for a in da]
    drug_bound_r = max((p.length for p in base), default=0.35) + 0.16
    min_center_dist = drug_bound_r * 2.0 + 0.15
    r_in_safe = max(R - T - drug_bound_r - 0.6, 0.5)
    rnd = random.Random({int(seed)} + 31)
    centers = _pack_non_overlapping({int(drug_count)}, r_in_safe, min_center_dist, rnd, clustered=True)

    groups = {{}}
    bm_bonds = bmesh.new() if {drug_style!r} == "ball_and_stick" else None
    sc_vdw = 0.30 if {drug_style!r} == "ball_and_stick" else 1.0
    for cv in centers:
        q = Quaternion((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 1)))
        q.normalize()
        rot = q.to_matrix()
        placed_pts = [cv + rot @ bp for bp in base]
        for a, pos in zip(da, placed_pts):
            ek = a["elem"]
            if ek not in groups:
                groups[ek] = bmesh.new()
            m = bmesh.ops.create_icosphere(groups[ek], subdivisions=1, radius=VDW.get(ek, 0.16) * sc_vdw * {float(drug_scale)})
            bmesh.ops.translate(groups[ek], verts=m["verts"], vec=pos)
        if bm_bonds is not None:
            for i1, i2, t in db:
                _bond_tube(bm_bonds, placed_pts[i1], placed_pts[i2], 0.018 * {float(drug_scale)}, seg=6, n_bond=_bond_order(t))
    for ek, bm in groups.items():
        _smooth(_obj_from_bm("Drug_" + ek, bm, _mat("m_drug_" + ek, CPK.get(ek, CPK["DEFAULT"]), rough=0.26)))
    if bm_bonds is not None:
        _smooth(_obj_from_bm("DrugBonds", bm_bonds, _mat("m_drug_bond", (0.58, 0.60, 0.64), rough=0.38)))
    # 回报最小真实中心距供回归断言
    min_pair = 999.0
    for i in range(len(centers)):
        for j in range(i + 1, len(centers)):
            d0 = (centers[i] - centers[j]).length
            if d0 < min_pair:
                min_pair = d0
    _MV["drugs_placed"] = len(centers)
    _MV["drug_min_center_dist_nm"] = round(min_pair, 3) if len(centers) >= 2 else None
    _MV["drug_required_min_dist_nm"] = round(min_center_dist, 3)
    _MV["drug_extent_nm"] = round(drug_bound_r, 2)
"""


def lipid(out_blend: str, render_png: str | None = None, preset: str = "preview_gpu",
          cam_scale: float | None = None, **params) -> dict:
    radius = float(params.get("radius_nm", 30.0))
    scale = cam_scale or radius * 2.35
    cut = params.get("cut", "slice")
    cam_dir = (0.0, -1.0, 0.06) if cut == "slice" else (1.0, 0.9, 0.35)
    code = lipid_code(**params)
    code += studio_code(cam_dir=cam_dir, ortho_scale=scale, ambient=0.20, key=1.05, fill=0.7, rim=0.6)
    code += f"""
bpy.ops.wm.save_as_mainfile(filepath={str(Path(out_blend).as_posix())!r})
_MV["blend"] = {str(Path(out_blend).as_posix())!r}
"""
    r = runner.run(code)
    if render_png:
        r["render"] = runner.render(out_blend, render_png, preset=preset)
    return r


def liposome_code(radius_nm: float = 25.0, bilayer_nm: float = 4.0,
                  head_r: float = 0.38, tail_len: float = 1.9, tail_r: float = 0.11,
                  spacing_nm: float = 1.9, cut: str = "slice", slice_nm: float = 2.2,
                  drug_count: int = 24, drug_r: float = 0.55,
                  peg_every: int = 0, max_heads: int = 9000,
                  head_color=(0.55, 0.74, 0.92), tail_color=(0.93, 0.87, 0.62),
                  inner_color=(0.30, 0.52, 0.80), drug_color=(0.86, 0.24, 0.52)) -> str:
    """示意级双层脂质体（修复口径 + 药物防碰撞）。"""
    return f"""
{_STUDIO}
{_LIPID_COMMON}
_clear_scene()
R = {float(radius_nm)}
T = {float(bilayer_nm)}
HR = {float(head_r)}
TL = {float(tail_len)}
TR = {float(tail_r)}
SP = {float(spacing_nm)}
CUT = {cut!r}
SLICE = {float(slice_nm)}

def visible(v, r_nm):
    if CUT == "none":
        return True
    if CUT == "half":
        return v.y <= 0
    if CUT == "slice":
        return abs(v.y) * r_nm <= SLICE
    return not (v.x > 0 and v.y > 0)

n_out = min(int(4 * math.pi * R * R / (SP * SP)), {int(max_heads)})
n_in = min(int(n_out * (max(0.5, R - T) ** 2) / (R ** 2)), {int(max_heads)})

mats = {{
    "head_out": _mat("head_out", {tuple(head_color)!r}, rough=0.35, alpha=0.96),
    "tail": _mat("tail", {tuple(tail_color)!r}, rough=0.55, alpha=0.88),
    "head_in": _mat("head_in", {tuple(inner_color)!r}, rough=0.35, alpha=0.96),
    "drug": _mat("drug", {tuple(drug_color)!r}, rough=0.28),
}}

def _tail_pair(bm, base, dirvec, seg_len, r, sep=0.13):
    up = Vector((0, 0, 1))
    side = dirvec.cross(up)
    if side.length < 1e-6:
        side = dirvec.cross(Vector((1, 0, 0)))
    side = side.normalized()
    n = 0
    for sgn in (-1, 1):
        shift = side * (sep * sgn)
        if _aligned_cone(bm, base + shift, base + dirvec * seg_len + shift * 0.45, r):
            n += 1
    return n

bm_ho = bmesh.new()
bm_hi = bmesh.new()
bm_tail = bmesh.new()
outer_heads = inner_heads = tails = peg = 0

for p in _fib(n_out):
    if not visible(p, R):
        continue
    c = p * R
    m = bmesh.ops.create_icosphere(bm_ho, subdivisions=2, radius=HR)
    bmesh.ops.translate(bm_ho, verts=m["verts"], vec=c)
    outer_heads += 1
    tails += _tail_pair(bm_tail, c - p * HR, -p, TL, TR)
    if {int(peg_every)} and outer_heads % {int(peg_every)} == 0:
        for seg in range(3):
            s = c + p * (0.6 + seg * 0.55)
            m2 = bmesh.ops.create_icosphere(bm_ho, subdivisions=1, radius=0.22)
            bmesh.ops.translate(bm_ho, verts=m2["verts"], vec=s)
        peg += 1

r_inner = max(0.8, R - T)
for p in _fib(n_in):
    if not visible(p, r_inner):
        continue
    c = p * r_inner
    m = bmesh.ops.create_icosphere(bm_hi, subdivisions=2, radius=HR)
    bmesh.ops.translate(bm_hi, verts=m["verts"], vec=c)
    inner_heads += 1
    tails += _tail_pair(bm_tail, c + p * HR, p, TL, TR)

_smooth(_obj_from_bm("HeadsOuter", bm_ho, mats["head_out"]))
_smooth(_obj_from_bm("HeadsInner", bm_hi, mats["head_in"]))
_smooth(_obj_from_bm("Tails", bm_tail, mats["tail"]))

rnd = random.Random(7)
rad_in = max(R - T - TL - {float(drug_r)} - 0.5, 0.8)
min_d = {float(drug_r)} * 2.0 + 0.15
centers = _pack_non_overlapping({int(drug_count)}, rad_in, min_d, rnd, clustered=False)
bm_d = bmesh.new()
for c in centers:
    m = bmesh.ops.create_icosphere(bm_d, subdivisions=2, radius={float(drug_r)})
    bmesh.ops.translate(bm_d, verts=m["verts"], vec=c)
_smooth(_obj_from_bm("Drug", bm_d, mats["drug"]))

area_out = _visible_area(R, CUT, SLICE)
area_in = _visible_area(r_inner, CUT, SLICE)
_MV.update({{
    "outer_heads": outer_heads, "inner_heads": inner_heads,
    "tails": tails, "drugs": len(centers), "peg": peg,
    "radius_nm": R, "bilayer_nm": T, "cut": CUT,
    "outer_area_visible_nm2": round(area_out, 2),
    "outer_density_per_nm2": round(outer_heads / max(area_out, 1e-6), 3),
    "inner_density_per_nm2": round(inner_heads / max(area_in, 1e-6), 3),
    "drug_required_min_dist_nm": round(min_d, 3),
}})
"""


def liposome(out_blend: str, render_png: str | None = None,
             preset: str = "schematic", cam_scale: float | None = None,
             **params) -> dict:
    radius = float(params.get("radius_nm", 25.0))
    scale = cam_scale or radius * 2.9
    cut = params.get("cut", "slice")
    cam_dir = (0.0, -1.0, 0.10) if cut == "slice" else (1.0, 0.9, 0.45)
    code = liposome_code(**params)
    code += studio_code(cam_dir=cam_dir, ortho_scale=scale)
    code += f"""
bpy.context.view_layer.update()
sc = bpy.context.scene
cam = sc.camera
rot = cam.matrix_world.to_3x3()
right = (rot @ Vector((1, 0, 0))).normalized()
up = (rot @ Vector((0, 1, 0))).normalized()
base = -right * {radius * 1.05:.2f} - up * {radius * 0.95:.2f}
bpy.ops.mesh.primitive_cube_add(size=1, location=base)
bar = bpy.context.object
bar.name = "ScaleBar"
bar.scale = (10.0, 0.16, 0.16)
bar.data.materials.append(_mat("m_bar", (0.12, 0.12, 0.12), rough=0.9))
tc = bpy.data.curves.new("ScaleTxt", type='FONT')
tc.body = "10 nm"
tc.size = max(1.2, {radius * 0.09:.2f})
tc.align_x = 'CENTER'
to = bpy.data.objects.new("ScaleTxt", tc)
sc.collection.objects.link(to)
to.location = base + up * max(1.6, {radius * 0.12:.2f})
to.rotation_euler = cam.rotation_euler
to.data.materials.append(_mat("m_txt", (0.1, 0.1, 0.1), rough=0.9))
_MV["scalebar_nm"] = 10
bpy.ops.wm.save_as_mainfile(filepath={str(Path(out_blend).as_posix())!r})
_MV["blend"] = {str(Path(out_blend).as_posix())!r}
"""
    r = runner.run(code)
    if render_png:
        r["render"] = runner.render(out_blend, render_png, preset=preset)
    return r
