# -*- coding: utf-8 -*-
"""统一小分子 SDF 几何构建（1 Blender unit = 1 nm）。

修复点：
- 统一 `t == 4` 芳香键为 `n_bond=2`（与 `mn_bridge` 共享同一份代码）；
- 默认采用「C 原子用强调色 + 杂原子（N/O/S/P/卤素）保持 CPK 色」，提高论文辨识度；
- 真正实现 `highlight` 参数（支持元素名如 `"O"` 或 0 基原子下标如 `"0"` / `0`）。
"""
from __future__ import annotations

from pathlib import Path

from . import runner
from .studio import _STUDIO, studio_code

CPK_DEFAULT = {
    "C": (0.56, 0.57, 0.61), "N": (0.25, 0.42, 0.92), "O": (0.95, 0.35, 0.28),
    "S": (0.92, 0.78, 0.22), "P": (0.95, 0.55, 0.12), "H": (0.92, 0.92, 0.94),
    "F": (0.42, 0.80, 0.40), "CL": (0.20, 0.72, 0.30), "BR": (0.60, 0.28, 0.16),
    "I": (0.42, 0.20, 0.62), "FE": (0.85, 0.50, 0.18), "ZN": (0.50, 0.52, 0.58),
    "DEFAULT": (0.55, 0.55, 0.58),
}

VDW_DEFAULT = {
    "C": 0.170, "N": 0.155, "O": 0.152, "S": 0.180, "P": 0.180, "H": 0.110,
    "F": 0.147, "CL": 0.175, "BR": 0.185, "I": 0.198, "FE": 0.190, "ZN": 0.140,
    "MG": 0.170, "CA": 0.190, "NA": 0.220, "K": 0.240, "SE": 0.190,
}

_LIGAND_GEOM = r"""
import bmesh
import math
from mathutils import Vector

VDW = """ + repr(VDW_DEFAULT) + r"""
CPK = """ + repr(CPK_DEFAULT) + r"""


def _parse_sdf(path):
    lines = open(path, encoding="utf-8", errors="replace").read().splitlines()
    atoms, bonds = [], []
    na = nb = 0
    i = 0
    for k, ln in enumerate(lines[:12]):
        if "V2000" in ln or "V3000" in ln:
            if "V3000" in ln:
                raise RuntimeError("V3000 暂不支持，用 V2000 molblock")
            na = int(ln[0:3])
            nb = int(ln[3:6])
            i = k + 1
            break
    if not na:
        raise RuntimeError("SDF counts 行解析失败")
    for k in range(i, i + na):
        ln = lines[k]
        atoms.append({
            "idx": len(atoms),
            "elem": ln[31:34].strip().upper() or "C",
            "xyz": Vector((float(ln[0:10]), float(ln[10:20]), float(ln[20:30]))),
        })
    for k in range(i + na, i + na + nb):
        ln = lines[k]
        bonds.append((int(ln[0:3]) - 1, int(ln[3:6]) - 1, int(ln[6:9])))
    return atoms, bonds


def _bond_order(t):
    return 2 if t in (2, 4) else (3 if t == 3 else 1)


def _bond_tube(bm, p1, p2, radius, seg=10, offset=None, n_bond=1):
    v = p2 - p1
    L = v.length
    if L < 1e-6:
        return
    d = v.normalized()
    if offset is None:
        ref = Vector((0, 0, 1)) if abs(d.z) < 0.9 else Vector((1, 0, 0))
        offset = d.cross(ref).normalized()
    if n_bond <= 1:
        shifts = [0.0]
    elif n_bond == 2:
        shifts = (-0.5, 0.5)
    elif n_bond == 3:
        shifts = (-0.55, 0.0, 0.55)
    else:
        shifts = (-0.6, -0.2, 0.2, 0.6)
    for s in shifts:
        a = p1 + offset * (s * radius * 3.0)
        b = p2 + offset * (s * radius * 3.0)
        c = bmesh.ops.create_cone(bm, cap_ends=False, segments=seg,
                                  radius1=radius, radius2=radius, depth=L)
        rot = Vector((0, 0, 1)).rotation_difference(d).to_matrix().to_4x4()
        bmesh.ops.transform(bm, matrix=rot, verts=c["verts"])
        bmesh.ops.translate(bm, verts=c["verts"], vec=(a + b) / 2)


def _build_sdf_ligand(sdf_path, offset_angstrom=None, scale=0.28, bond_r=0.015,
                      subdiv=4, carbon_color=None, bond_color=(0.58, 0.60, 0.64),
                      highlight=None, prefix="Lig", style="ball_and_stick"):
    # 返回 (atoms_nm, n_bonds, center_nm)
    latoms, lbonds = _parse_sdf(sdf_path)
    if not latoms:
        raise RuntimeError("SDF 里没有原子")
    off = offset_angstrom if offset_angstrom is not None else Vector((0.0, 0.0, 0.0))
    for a in latoms:
        a["xyz"] = (a["xyz"] - off) * 0.1

    sc = 1.0 if style == "spheres" else float(scale)
    hi_map = {}
    if highlight:
        for k, v in highlight.items():
            hi_map[str(k).upper()] = tuple(v)

    groups = {}
    for a in latoms:
        ek = a["elem"]
        idx_s = str(a["idx"])
        if idx_s in hi_map:
            mk = "HI_" + idx_s
            col = hi_map[idx_s]
        elif ek in hi_map:
            mk = "HI_" + ek
            col = hi_map[ek]
        elif ek == "C" and carbon_color is not None:
            mk = "C_accent"
            col = tuple(carbon_color)
        else:
            mk = ek
            col = CPK.get(ek, CPK["DEFAULT"])
        if mk not in groups:
            groups[mk] = [bmesh.new(), col]
        r = VDW.get(ek, 0.16) * sc
        m = bmesh.ops.create_icosphere(groups[mk][0], subdivisions=subdiv, radius=r)
        bmesh.ops.translate(groups[mk][0], verts=m["verts"], vec=a["xyz"])

    for mk, (bm, col) in groups.items():
        _smooth(_obj_from_bm(f"{prefix}_{mk}", bm, _mat(f"m_{prefix}_{mk}", col, rough=0.25)))

    if style != "spheres":
        bmb = bmesh.new()
        for i1, i2, t in lbonds:
            o = _bond_order(t)
            if o == 1:
                _bond_tube(bmb, latoms[i1]["xyz"], latoms[i2]["xyz"], bond_r * 1.15, seg=10)
            else:
                _bond_tube(bmb, latoms[i1]["xyz"], latoms[i2]["xyz"], bond_r * 0.85, seg=10, n_bond=o)
        b_col = tuple(bond_color)
        _smooth(_obj_from_bm(f"{prefix}Bonds", bmb, _mat(f"m_{prefix}_bond", b_col, rough=0.38)))

    center = Vector((0.0, 0.0, 0.0))
    for a in latoms:
        center += a["xyz"]
    center /= max(1, len(latoms))
    return latoms, len(lbonds), center
"""


def ligand_code(sdf_path: str, style: str = "ball_and_stick",
                scale: float = 0.24, bond_radius: float = 0.014,
                atom_subdiv: int = 4, center: bool = True,
                carbon_color: tuple[float, float, float] | None = None,
                bond_color: tuple[float, float, float] = (0.60, 0.62, 0.66),
                highlight: dict | None = None) -> str:
    """SDF（V2000）→ 球棍 / 空间填充，支持 C 强调色与 `highlight` 基团高亮。"""
    return f"""
{_STUDIO}
{_LIGAND_GEOM}
_clear_scene()
_raw_a, _raw_b = _parse_sdf({str(Path(sdf_path).as_posix())!r})
if not _raw_a:
    raise RuntimeError("SDF 里没有原子")
_xs = [a["xyz"].x for a in _raw_a]; _ys = [a["xyz"].y for a in _raw_a]; _zs = [a["xyz"].z for a in _raw_a]
_off = Vector(((min(_xs) + max(_xs)) / 2, (min(_ys) + max(_ys)) / 2, (min(_zs) + max(_zs)) / 2)) if {bool(center)} else Vector((0, 0, 0))
_ext = max(max(_xs) - min(_xs), max(_ys) - min(_ys), max(_zs) - min(_zs)) / 10.0
_la, _nb, _lc = _build_sdf_ligand(
    {str(Path(sdf_path).as_posix())!r},
    offset_angstrom=_off,
    scale={float(scale)},
    bond_r={float(bond_radius)},
    subdiv={int(atom_subdiv)},
    carbon_color={tuple(carbon_color) if carbon_color else None!r},
    bond_color={tuple(bond_color)!r},
    highlight={highlight or {}!r},
    style={style!r},
)
_MV.update({{"atoms": len(_la), "bonds": _nb, "extent_nm": round(_ext, 2), "style": {style!r},
            "highlight_applied": bool({bool(highlight)})}})
"""


def ligand(sdf_path: str, out_blend: str, style: str = "ball_and_stick",
           ortho_scale: float | None = None, **kw) -> dict:
    code = ligand_code(sdf_path, style=style, **kw)
    code += studio_code(ortho_scale=ortho_scale or 1.8)
    code += f"""
bpy.ops.wm.save_as_mainfile(filepath={str(Path(out_blend).as_posix())!r})
_MV["blend"] = {str(Path(out_blend).as_posix())!r}
"""
    return runner.run(code)
