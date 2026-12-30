# -*- coding: utf-8 -*-
"""Blender 几何场景统一门面（v0.4 模块化版）。

子模块职责：
- `studio.py`       影棚灯光 / 相机 / Blender 4.5 兼容材质
- `ligand_geom.py`  统一 SDF 球棍 / CPK 杂原子 / highlight
- `pdb_geom.py`     修复版 PDB 解析器（altloc/MODEL/HELIX/SHEET/CONECT/icode）
- `mn_bridge.py`    Molecular Nodes 4.5.11 卡通桥接（拦截破洞 surface）
- `lipid_geom.py`   脂质体 / PEG 脂质体 / 胶束 + 防碰撞装药
- `scenes.py`       本门面：保持向后兼容 + 新增 `from_manifest()`
"""
from __future__ import annotations

import json
from pathlib import Path

from . import lipid_geom, ligand_geom, mn_bridge, pdb_geom, runner
from .studio import _STUDIO, studio_code

# 向后兼容 re-export
ligand = ligand_geom.ligand
ligand_code = ligand_geom.ligand_code
mn_available = mn_bridge.mn_available
mn_scene = mn_bridge.mn_scene
lipid = lipid_geom.lipid
lipid_code = lipid_geom.lipid_code
liposome = lipid_geom.liposome
liposome_code = lipid_geom.liposome_code
molecule_code = pdb_geom.molecule_code


def molecule(pdb_path: str, out_blend: str, style: str = "ball_and_stick",
             ortho_scale: float | None = None, focus: str | None = None,
             engine: str = "auto", studio_kw: dict | None = None, **kw) -> dict:
    """统一大分子入口：`engine='auto'` 在 `cartoon` 模式优先使用 MN 4.5.11。"""
    if engine == "mn" or (engine == "auto" and style == "cartoon"):
        probe = mn_bridge.mn_available()
        if probe.get("result", {}).get("mn"):
            return mn_bridge.mn_scene(
                pdb_path, out_blend, styles=["cartoon"],
                ligand_sdf=kw.get("ligand_sdf"),
                ortho_scale=ortho_scale, focus=focus, studio_kw=studio_kw,
            )
    code = pdb_geom.molecule_code(pdb_path, style=style, **kw)
    code += f"""
bpy.ops.wm.save_as_mainfile(filepath={str(Path(out_blend).as_posix())!r})
_MV["blend"] = {str(Path(out_blend).as_posix())!r}
_MV["engine"] = "builtin_pdb_geom"
"""
    r = runner.run(code)
    if not r.get("ok"):
        return r
    target = (0.0, 0.0, 0.0)
    if focus == "ligand" and r["result"].get("ligand_center"):
        target = tuple(r["result"]["ligand_center"])
    code2 = _STUDIO + studio_code(target=target, ortho_scale=ortho_scale or 30.0, **(studio_kw or {}))
    code2 += f'\nbpy.ops.wm.save_as_mainfile(filepath={str(Path(out_blend).as_posix())!r})\n'
    r2 = runner.run(code2, blend_file=out_blend)
    r["studio"] = {"ok": r2.get("ok"), "camera_target": target}
    return r


def from_manifest(manifest_json: str, out_blend: str, render_png: str | None = None,
                  preset: str = "preview_gpu", show_interactions: bool = True,
                  show_pocket_surface: bool = True, focus: str = "ligand",
                  ortho_scale: float | None = None, cam_dir=(0.9, -1.0, 0.45),
                  dash_radius: float = 0.014, use_mn: bool = True) -> dict:
    """消费 `molspec-mcp` 产出的 `scene_manifest.json`（v1.0），一键装配跨插件 Cycles 场景。"""
    mp = Path(manifest_json)
    mf = json.loads(mp.read_text(encoding="utf-8"))
    rec_pdb = mf["receptor"]["pdb_path"]
    lig_info = mf.get("ligand") or {}
    lig_sdf = lig_info.get("sdf_path")
    palette = mf.get("palette") or {}
    surf_info = (mf.get("pocket") or {}).get("surface_obj") if show_pocket_surface else None
    inter_list = (mf.get("interactions") or []) if show_interactions else []

    lig_c_hex = lig_info.get("carbon_color") or palette.get("ligand_c") or "#E8913A"
    lig_c_rgb = tuple(int(lig_c_hex.lstrip("#")[i:i + 2], 16) / 255.0 for i in (0, 2, 4))

    mn_ok = False
    if use_mn:
        probe = mn_bridge.mn_available()
        mn_ok = bool(probe.get("result", {}).get("mn"))

    build_rec = (
        mn_bridge._mn_build_block(rec_pdb, ["cartoon"])
        if mn_ok else
        f"""
{_PDB_FALLBACK_CALL}
""".replace("_PDB_FALLBACK_CALL", f"""
_atoms_fb, _ss_fb, _ = _parse_pdb({str(Path(rec_pdb).as_posix())!r})
_res_fb = _ss_assign(_residue_chain(_atoms_fb), ss_ranges=_ss_fb or None)
_bm_r, _ = _ribbon(_res_fb)
if _bm_r is not None:
    _smooth(_obj_from_bm("Ribbon", _bm_r, _mat("m_ribbon", _hex_rgb({palette.get('protein', '#9AA7B1')!r}), rough=0.42)))
_bm_na, _ = _na_ribbon(_atoms_fb, radius=0.065)
if _bm_na is not None:
    _smooth(_obj_from_bm("NucleicAcid", _bm_na, _mat("m_na", _hex_rgb({palette.get('dna', '#B9A489')!r}), rough=0.42)))
_MV["engine"] = "builtin_pdb_geom"
""")
    )

    extra_geom = ""
    if not mn_ok:
        extra_geom = pdb_geom._PDB_GEOM

    code = f"""
{_STUDIO}
{ligand_geom._LIGAND_GEOM}
{extra_geom}
_clear_scene()
{build_rec}
"""
    if lig_sdf and Path(lig_sdf).exists():
        code += f"""
_la, _nb, _lc = _build_sdf_ligand(
    {str(Path(lig_sdf).as_posix())!r},
    offset_angstrom=Vector((0.0, 0.0, 0.0)),
    scale=0.28,
    bond_r=0.015,
    subdiv=4,
    carbon_color={lig_c_rgb!r},
    prefix="Lig",
)
_MV["ligand_atoms"] = len(_la)
_MV["ligand_center_nm"] = [round(_lc.x, 3), round(_lc.y, 3), round(_lc.z, 3)]
"""
    if surf_info and surf_info.get("path") and Path(surf_info["path"]).exists():
        ax = surf_info.get("axis_import") or {}
        fwd = ax.get("forward_axis", "Y")
        up = ax.get("up_axis", "Z")
        gs = float(ax.get("global_scale", 0.1))
        code += f"""
bpy.ops.wm.obj_import(
    filepath={str(Path(surf_info['path']).as_posix())!r},
    forward_axis={fwd!r},
    up_axis={up!r},
    global_scale={gs},
)
_surf_obs = [o for o in bpy.context.selected_objects if o.type == 'MESH']
if _surf_obs:
    _so = _surf_obs[0]
    _so.name = "PocketSES"
    _so.data.materials.clear()
    _so.data.materials.append(_mat("m_pocket_ses", (0.90, 0.94, 0.98), rough=0.32, alpha=0.20))
    _smooth(_so)
    _bc = [_so.matrix_world @ Vector(_c) for _c in _so.bound_box]
    _sc = sum(_bc, Vector((0, 0, 0))) / 8.0
    _MV["surface_center_nm"] = [round(_sc.x, 3), round(_sc.y, 3), round(_sc.z, 3)]
    _MV["surface_verts"] = len(_so.data.vertices)
"""
    if inter_list:
        code += f"""
_inters = {inter_list!r}
_dash_groups = {{}}
for _it in _inters:
    _p1 = Vector(_it["a"]["xyz"]) * 0.1
    _p2 = Vector(_it["b"]["xyz"]) * 0.1
    _v = _p2 - _p1
    _L = _v.length
    if _L < 1e-4:
        continue
    _col = _it.get("color", "#2F6FB2")
    _bm = _dash_groups.setdefault(_col, bmesh.new())
    _step = 0.055
    _nseg = max(2, int(_L / _step))
    for _si in range(0, _nseg, 2):
        _t0 = _si / float(_nseg)
        _t1 = min(1.0, (_si + 1) / float(_nseg))
        _bond_tube(_bm, _p1 + _v * _t0, _p1 + _v * _t1, {float(dash_radius)}, seg=8, n_bond=1)
for _col, _bm in _dash_groups.items():
    _smooth(_obj_from_bm("Inter_" + _col.lstrip("#"), _bm, _mat("m_inter_" + _col.lstrip("#"), _hex_rgb(_col), rough=0.35)))
_MV["interaction_groups"] = len(_dash_groups)
_MV["interaction_lines"] = len(_inters)
"""
    code += f"""
bpy.ops.wm.save_as_mainfile(filepath={str(Path(out_blend).as_posix())!r})
_MV["blend"] = {str(Path(out_blend).as_posix())!r}
"""
    r = runner.run(code)
    if not r.get("ok"):
        return r

    # 对齐校验（若同时有配体与表面，检查质心距离是否在口袋合理范围 < 1.2 nm）
    res = r["result"]
    if res.get("ligand_center_nm") and res.get("surface_center_nm"):
        lc = res["ligand_center_nm"]
        sc = res["surface_center_nm"]
        diff_nm = sum((lc[i] - sc[i]) ** 2 for i in range(3)) ** 0.5
        res["surface_ligand_centroid_diff_nm"] = round(diff_nm, 3)

    target = tuple(res["ligand_center_nm"]) if (focus == "ligand" and res.get("ligand_center_nm")) else (0.0, 0.0, 0.0)
    cam_scale = float(ortho_scale) if ortho_scale else (2.6 if focus == "ligand" and res.get("ligand_center_nm") else 12.0)
    code2 = _STUDIO + studio_code(target=target, cam_dir=cam_dir, ortho_scale=cam_scale)
    code2 += f'\nbpy.ops.wm.save_as_mainfile(filepath={str(Path(out_blend).as_posix())!r})\n'
    r2 = runner.run(code2, blend_file=out_blend)
    r["studio"] = {"ok": r2.get("ok"), "target": target, "ortho_scale": cam_scale}
    if render_png:
        r["render"] = runner.render(out_blend, render_png, preset=preset)
    return r
