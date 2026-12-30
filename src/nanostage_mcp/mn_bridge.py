# -*- coding: utf-8 -*-
"""Molecular Nodes 4.5.11 桥接器（锁定 Blender 4.5 LTS）。

已知约束（实机实测）：
- MN 4.5.11 的 `cartoon` 明显优于自研 ribbon（spiral/arrow/loop 全部顺滑连续）；
- MN 4.5.11 的 `surface` 输出破洞纸片，**禁止启用**；需要口袋表面请走 PyMOL 导出 SES `.obj`；
- MN 内部把 `_world_scale` 写死为 0.01（1 unit = 100 Å），需用 `obj.scale=(10,10,10)` 统一到 1 nm。
"""
from __future__ import annotations

from pathlib import Path

from . import runner
from .ligand_geom import _LIGAND_GEOM
from .studio import _STUDIO


def mn_available() -> dict:
    code = r"""
try:
    bpy.ops.preferences.addon_enable(module="bl_ext.user_default.molecularnodes")
    import bl_ext.user_default.molecularnodes as mn
    _MV["mn"] = True
    import os, re as _re
    _man = os.path.join(os.path.dirname(mn.__file__), "blender_manifest.toml")
    try:
        _t = open(_man, encoding="utf-8").read()
        _m = _re.search(r'^version\s*=\s*"([^"]+)"', _t, _re.M)
        _MV["mn_version"] = _m.group(1) if _m else None
        _b = _re.search(r'blender_version_min\s*=\s*"([^"]+)"', _t)
        _MV["mn_min_blender"] = _b.group(1) if _b else None
    except Exception as _e:
        _MV["mn_version"] = "unreadable: " + str(_e)[:80]
    _MV["styles"] = [s for s in dir(mn) if s.startswith("Style")]
except Exception as e:
    _MV["mn"] = False
    _MV["error"] = type(e).__name__ + ": " + str(e)[:200]
"""
    return runner.run(code)


def _mn_build_block(pdb_path: str, styles: list[str]) -> str:
    safe_styles = [s for s in styles if str(s).lower() != "surface"]
    blocked = [s for s in styles if str(s).lower() == "surface"]
    warn_line = (
        f'_MV.setdefault("warnings", []).append("已拦截 MN 4.5.11 破洞 surface 样式 {blocked}；请用 PyMOL export_surface .obj")\n'
        if blocked else ""
    )
    if not safe_styles:
        safe_styles = ["cartoon"]
    return f"""
{warn_line}
bpy.ops.preferences.addon_enable(module="bl_ext.user_default.molecularnodes")
import bl_ext.user_default.molecularnodes as mn
_mol = mn.Molecule.load({str(Path(pdb_path).as_posix())!r}, name="Molecule", remove_solvent=True)
_mol.create_object("Molecule")
_obj = _mol.object
_obj.scale = (10.0, 10.0, 10.0)
for _s in {repr(safe_styles)}:
    try:
        _mol.add_style(_s)
    except Exception as _e:
        _MV.setdefault("style_errors", []).append(str(_e)[:160])
_mol.evaluate()
_MV["mn_atoms"] = len(_obj.data.vertices)
_MV["mn_styles"] = len(_obj.modifiers)
_MV["engine"] = "molecularnodes"
"""


def mn_scene(pdb_path: str, out_blend: str, styles: list | None = None,
             ligand_sdf: str | None = None, ligand_scale: float = 0.28,
             bond_radius: float = 0.015, carbon_color: tuple[float, float, float] | None = (0.91, 0.57, 0.23),
             focus: str | None = "ligand", ortho_scale: float | None = None,
             cam_dir=(0.9, -1.0, 0.45), bg=(1, 1, 1), studio_kw: dict | None = None) -> dict:
    """MN 4.5.11 卡通 + 统一 `ligand_geom` 精确配体球棍（CPK 杂原子色 + 统一芳香键）。"""
    styles = styles or ["cartoon"]
    code = _STUDIO + _LIGAND_GEOM + "\n_clear_scene()\n" + _mn_build_block(pdb_path, styles)
    if ligand_sdf:
        code += f"""
_la, _nb, _lc = _build_sdf_ligand(
    {str(Path(ligand_sdf).as_posix())!r},
    offset_angstrom=Vector((0.0, 0.0, 0.0)),
    scale={float(ligand_scale)},
    bond_r={float(bond_radius)},
    subdiv=4,
    carbon_color={tuple(carbon_color) if carbon_color else None!r},
)
_MV["ligand_atoms"] = len(_la)
_MV["ligand_bonds"] = _nb
_MV["ligand_center"] = [round(_lc.x, 3), round(_lc.y, 3), round(_lc.z, 3)]
"""
    code += f"""
bpy.ops.wm.save_as_mainfile(filepath={str(Path(out_blend).as_posix())!r})
_MV["blend"] = {str(Path(out_blend).as_posix())!r}
"""
    r = runner.run(code)
    if not r.get("ok"):
        return r

    target = (0.0, 0.0, 0.0)
    if focus == "ligand" and r["result"].get("ligand_center"):
        target = tuple(r["result"]["ligand_center"])

    code2 = _STUDIO + f"""
from mathutils import Vector
_objs = [o for o in bpy.data.objects if o.type == 'MESH']
_xs, _ys, _zs = [], [], []
for _o in _objs:
    for _c in _o.bound_box:
        _p = _o.matrix_world @ Vector(_c)
        _xs.append(_p.x); _ys.append(_p.y); _zs.append(_p.z)
_ext = max(max(_xs) - min(_xs), max(_ys) - min(_ys), max(_zs) - min(_zs)) if _xs else 10.0
_MV["extent"] = round(_ext, 3)
_studio(target={target!r}, cam_dir={tuple(cam_dir)!r},
        ortho_scale={float(ortho_scale) if ortho_scale else 0.0} or _ext * 1.12,
        ortho=True, bg={tuple(bg)!r}, **{studio_kw or {}})
bpy.ops.wm.save_as_mainfile(filepath={str(Path(out_blend).as_posix())!r})
"""
    r2 = runner.run(code2, blend_file=out_blend)
    r["studio"] = {"ok": r2.get("ok"), "target": target,
                   "error": r2["result"].get("error", "")[:200] if not r2.get("ok") else ""}
    return r
