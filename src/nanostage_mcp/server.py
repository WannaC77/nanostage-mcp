"""MCP 服务端（Blender 插件 v0.4）。

工具全名 `bl_*`。任何时候都不调用 PyMOL；结构分析去 `pymol` 插件。
跨插件协同通过 `bl_from_manifest` 读取 `scene_manifest.json`。
"""
from __future__ import annotations

from pathlib import Path

from mcp.server.mcpserver import MCPServer

from . import paths, presets, runner, scenes
from .verify import check_image, diff_images

MAX_CHARS = 24000

server = MCPServer(
    name="nanostage",
    title="Blender Sci-Viz",
    version="0.4.0",
    instructions=(
        "只做 Blender 侧的事：跨尺度几何装配、材质、Cycles 渲染。结构分析请用 pymol 插件。"
        "1 Blender unit = 1 nm。所有渲染走无头 `blender -b`，不弹窗口。"
        "优先用 bl_from_manifest 消费 molspec-mcp 导出的 scene_manifest.json。"
        "MN 4.5.11 仅用于 cartoon；表面一律使用 PyMOL 导出的 SES .obj。"
        "出图后必看 selfcheck.ok；ok=false 要如实回报。"
    ),
)


def _shrink(payload: dict) -> dict:
    import json

    s = json.dumps(payload, ensure_ascii=False, default=str)
    if len(s) <= MAX_CHARS:
        return payload
    payload = dict(payload)
    payload["truncated"] = True
    payload["hint"] = "结果超预算；用 detail=false 或更小的 scope"
    for k in ("objects", "elements", "checks"):
        v = payload.get(k)
        if isinstance(v, list) and len(v) > 1:
            while len(json.dumps(payload, ensure_ascii=False, default=str)) > MAX_CHARS and len(v) > 1:
                payload[k] = v = v[:-1]
    return payload


# ------------------------------------------------------------------ 环境

@server.tool(description="Blender 环境：版本、Python、可用渲染引擎、是否装了 Molecular Nodes")
def bl_info() -> dict:
    return _shrink(runner.info())


@server.tool(description="渲染预设清单（engine 无关，仅 Blender 侧）")
def bl_presets() -> dict:
    return {"presets": presets.list_all(), "unit": "1 Blender unit = 1 nm"}


# ------------------------------------------------------------------ 执行

@server.tool(description="在 Blender 无头进程执行 bpy 代码；可传 blend_file 打开现有工程。代码里的 _MV 字典会作为 result 返回")
def bl_run(code: str, blend_file: str | None = None, timeout: int = 900) -> dict:
    return _shrink(runner.run(code, blend_file=blend_file, timeout=timeout))


@server.tool(description="场景摘要：对象/类型/位置/尺寸/相机/集合。detail=true 时含顶点数与材质")
def bl_scene(blend_file: str | None = None, detail: bool = False) -> dict:
    return _shrink(runner.scene(blend_file=blend_file, detail=detail))


@server.tool(description="Cycles 渲染并回读自检（8×降采样边缘 Flood-Fill 纯白底保护高光），另存 .blend 快照")
def bl_render(out: str, blend_file: str | None = None, preset: str = "nature",
              width: int | None = None, height: int | None = None,
              samples: int | None = None, transparent: bool = False,
              camera: str | None = None, extra_code: str = "") -> dict:
    r = runner.render(blend_file, out, preset=preset, width=width, height=height,
                      samples=samples, transparent=transparent, camera=camera,
                      extra=extra_code)
    p = Path(out)
    if p.exists():
        w = width or presets.get(preset)["width"]
        h = height or presets.get(preset)["height"]
        r["selfcheck"] = check_image(p, min_width=w, min_height=h)
        r["ok"] = r.get("ok", True) and r["selfcheck"]["ok"]
    else:
        r["ok"] = False
        r["error"] = "渲染未产出文件"
    return _shrink(r)


# ------------------------------------------------------------------ 跨插件协同

@server.tool(description="读取 molspec-mcp 导出的 scene_manifest.json（v1.0）：MN 卡通 + CPK 杂原子配体 + PyMOL SES .obj + 3D 作用力虚线")
def bl_from_manifest(manifest_json: str, out_blend: str, render_png: str | None = None,
                     preset: str = "preview_gpu", show_interactions: bool = True,
                     show_pocket_surface: bool = True, focus: str = "ligand",
                     ortho_scale: float | None = None, use_mn: bool = True) -> dict:
    r = scenes.from_manifest(
        manifest_json, out_blend, render_png=render_png, preset=preset,
        show_interactions=show_interactions, show_pocket_surface=show_pocket_surface,
        focus=focus, ortho_scale=ortho_scale, use_mn=use_mn,
    )
    if render_png and Path(render_png).exists():
        p = presets.get(preset)
        r["selfcheck"] = check_image(render_png, min_width=p["width"], min_height=p["height"])
    return _shrink(r)


# ------------------------------------------------------------------ 几何

@server.tool(description="PDB 结构 → Blender 几何（engine=auto|mn|builtin）。hybrid = ribbon + CPK 杂原子配体 + 围绕当前配体的口袋细棍 + 核酸骨架")
def bl_molecule(pdb_path: str, out_blend: str, style: str = "ball_and_stick",
                engine: str = "auto", ortho_scale: float | None = None,
                scale: float = 1.0, ribbon_width: float = 0.22,
                ribbon_thickness: float = 0.045, ligand_sdf: str | None = None,
                ligand_resn: str | None = None, pocket_resn: int = 8,
                pocket_cutoff_nm: float = 0.45, pocket_surface: bool = False,
                focus: str | None = None) -> dict:
    return _shrink(scenes.molecule(
        pdb_path, out_blend, style=style, engine=engine, ortho_scale=ortho_scale,
        scale=scale, ribbon_width=ribbon_width, ribbon_thickness=ribbon_thickness,
        ligand_sdf=ligand_sdf, ligand_resn=ligand_resn, pocket_resn=pocket_resn,
        pocket_cutoff_nm=pocket_cutoff_nm, pocket_surface=pocket_surface, focus=focus,
    ))


@server.tool(description="Molecular Nodes 4.5.11 卡通 + 统一精确配体球棍（自动拦截破洞 surface 样式）")
def bl_mn_molecule(pdb_path: str, out_blend: str, styles: list | None = None,
                   ligand_sdf: str | None = None, ligand_scale: float = 0.28,
                   ortho_scale: float | None = None, focus: str | None = "ligand") -> dict:
    return _shrink(scenes.mn_scene(pdb_path, out_blend, styles=styles,
                                   ligand_sdf=ligand_sdf, ligand_scale=ligand_scale,
                                   ortho_scale=ortho_scale, focus=focus))


@server.tool(description="探测 Molecular Nodes 是否可用（版本、可用样式）")
def bl_mn_status() -> dict:
    return _shrink(scenes.mn_available())


@server.tool(description="小分子 SDF → 球棍/空间填充（键级来自 SDF，支持 C 强调色与 highlight 基团高亮）")
def bl_ligand(sdf_path: str, out_blend: str, style: str = "ball_and_stick",
              ortho_scale: float | None = None, scale: float = 0.24,
              bond_radius: float = 0.014, highlight: dict | None = None) -> dict:
    return _shrink(scenes.ligand(sdf_path, out_blend, style=style,
                                 ortho_scale=ortho_scale, scale=scale,
                                 bond_radius=bond_radius, highlight=highlight))


@server.tool(description="原子级纳米载体（carrier_type: liposome|peg_liposome|micelle）+ 真实可见面积密度 + 防碰撞 CPK 药物装填")
def bl_lipid(out_blend: str, render_png: str | None = None,
             radius_nm: float = 26.0, bilayer_nm: float = 4.2,
             spacing_nm: float = 0.85, cut: str = "slice", slice_nm: float = 1.0,
             tail_carbons: int = 16, peg_every: int = 12,
             carrier_type: str = "liposome", drug_style: str = "ball_and_stick",
             drug_sdf: str | None = None, drug_count: int = 0,
             cam_scale: float | None = None, preset: str = "preview_gpu") -> dict:
    r = scenes.lipid(out_blend, render_png=render_png, preset=preset,
                     cam_scale=cam_scale, radius_nm=radius_nm, bilayer_nm=bilayer_nm,
                     spacing_nm=spacing_nm, cut=cut, slice_nm=slice_nm,
                     tail_carbons=tail_carbons, peg_every=peg_every,
                     carrier_type=carrier_type, drug_style=drug_style,
                     drug_sdf=drug_sdf, drug_count=drug_count)
    if render_png and Path(render_png).exists():
        p = presets.get(preset)
        r["selfcheck"] = check_image(render_png, min_width=p["width"], min_height=p["height"])
    return _shrink(r)


@server.tool(description="示意级双层脂质体剖面（修复内外小叶口径 + 药物防碰撞）")
def bl_liposome(out_blend: str, render_png: str | None = None,
                radius_nm: float = 25.0, bilayer_nm: float = 4.0,
                spacing_nm: float = 1.9, cut: str = "quarter",
                drug_count: int = 24, peg_every: int = 0,
                preset: str = "schematic") -> dict:
    r = scenes.liposome(out_blend, render_png=render_png, preset=preset,
                        radius_nm=radius_nm, bilayer_nm=bilayer_nm,
                        spacing_nm=spacing_nm, cut=cut, drug_count=drug_count,
                        peg_every=peg_every)
    if render_png and Path(render_png).exists():
        p = presets.get(preset)
        r["selfcheck"] = check_image(render_png, min_width=p["width"], min_height=p["height"])
        r["ok"] = r["selfcheck"]["ok"]
    return _shrink(r)


# ------------------------------------------------------------------ 校验

@server.tool(description="图片自检：尺寸/主体占比/贴边裁切/纯白底/曝光/色阶")
def bl_check(path: str, min_width: int = 1200, min_height: int = 900) -> dict:
    return check_image(path, min_width=min_width, min_height=min_height)


@server.tool(description="两图逐像素差异；pixels_differing==0 即可复现")
def bl_diff(path_a: str, path_b: str) -> dict:
    return diff_images(path_a, path_b)


@server.tool(description="默认产物目录与可执行文件探测")
def bl_env() -> dict:
    return {"workdir": str(paths.workdir()), "blender": paths.blender_exe(),
            "tmp": str(paths.tmpdir())}


def main() -> None:
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
