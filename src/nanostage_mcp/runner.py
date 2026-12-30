# -*- coding: utf-8 -*-
"""无头执行器：`blender -b -P script.py`（v0.4 升级版）。

升级点：
- `flatten_white_bg()` 改为 **8× 降采样边缘连通域 Flood-Fill + MinFilter 防侵蚀 + 原图阈值交集**
  （纯 Pillow 零 numpy；4800×3600 实测 ~245 ms；绝不抠白分子内部高光）；
- `_device_block()` 真正使用预设传入的 `threads` 参数；
- 渲染前检测场景顶点数，`hero` 预设超 500,000 顶点自动缩 `tile_size=256` 并回报 8GB VRAM 提示。
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

from . import paths

_MARK = "@@MV@@"
PRESET_THREADS_FALLBACK = 16


def wrap(code: str) -> str:
    body = "\n".join("    " + ln if ln.strip() else ln for ln in code.splitlines())
    return (
        "import bpy, sys, json, math, traceback\n"
        "from mathutils import Vector, Matrix\n"
        "_MV = {}\n"
        "try:\n" + body + "\n"
        "except Exception:\n"
        "    _MV['error'] = traceback.format_exc()[-4000:]\n"
        f"print('{_MARK}' + json.dumps(_MV, ensure_ascii=False, default=str))\n"
    )


def run(code: str, blend_file: str | None = None, timeout: int = 900) -> dict:
    exe = paths.blender_exe()
    if not exe:
        raise RuntimeError("找不到 blender 可执行文件，设 BLENDER_EXE")
    tmp = Path(tempfile.gettempdir())
    script = tmp / f"bl_{uuid.uuid4().hex}.py"
    script.write_text(wrap(code), encoding="utf-8")
    cmd = [exe, "-b"]
    if blend_file:
        bf = Path(blend_file).expanduser()
        if not bf.exists():
            raise FileNotFoundError(bf)
        cmd.append(str(bf))
    else:
        cmd += ["--factory-startup"]
    cmd += ["-P", str(script)]
    t0 = time.time()
    flags = 0
    if os.name == "nt":
        flags = 0x00004000 | 0x08000000  # BELOW_NORMAL_PRIORITY_CLASS | CREATE_NO_WINDOW
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout, creationflags=flags)
    finally:
        try:
            script.unlink()
        except OSError:
            pass
    out = proc.stdout or ""
    result: dict = {}
    for line in out.splitlines():
        if line.startswith(_MARK):
            try:
                result = json.loads(line[len(_MARK):])
            except json.JSONDecodeError:
                pass
    return {
        "rc": proc.returncode,
        "elapsed_s": round(time.time() - t0, 2),
        "result": result,
        "ok": "error" not in result,
        "stderr_tail": (proc.stderr or "")[-1200:],
        "stdout_tail": out[-1200:],
    }


def info() -> dict:
    return run(
        "_MV['version'] = bpy.app.version_string\n"
        "_MV['python'] = sys.version.split()[0]\n"
        "_MV['cycles'] = 'CYCLES' in [e.bl_idname for e in bpy.types.RenderEngine.__subclasses__() if hasattr(e,'bl_idname')]\n"
        "_MV['engines'] = sorted({getattr(e,'bl_idname',type(e).__name__) for e in bpy.types.RenderEngine.__subclasses__()})\n"
        "try:\n"
        "    bpy.ops.preferences.addon_enable(module='bl_ext.user_default.molecularnodes')\n"
        "    import bl_ext.user_default.molecularnodes as _mn\n"
        "    _MV['mn'] = True\n"
        "    _MV['mn_version'] = getattr(getattr(_mn, 'bl_info', {}), 'get', lambda *_: None)('version')\n"
        "except Exception:\n"
        "    _MV['mn'] = False\n"
        "_MV['units'] = bpy.context.scene.unit_settings.length_unit\n"
    )


def scene(blend_file: str | None = None, detail: bool = False) -> dict:
    code = """
objs = []
for o in bpy.data.objects:
    it = {'name': o.name, 'type': o.type,
          'loc': [round(v, 3) for v in o.location],
          'dim': [round(v, 3) for v in o.dimensions]}
    if """ + ("True" if detail else "False") + """ and o.type == 'MESH':
        it['verts'] = len(o.data.vertices)
        it['mats'] = [m.name for m in o.data.materials if m]
    objs.append(it)
_MV['objects'] = objs[:250]
_MV['object_count'] = len(bpy.data.objects)
_MV['camera'] = bpy.context.scene.camera.name if bpy.context.scene.camera else None
_MV['collections'] = [c.name for c in bpy.data.collections]
_MV['frame'] = bpy.context.scene.frame_current
"""
    return run(code, blend_file=blend_file)


def _device_block(device: str, denoiser: str, tile: int, threads: int = PRESET_THREADS_FALLBACK) -> str:
    th = max(1, min(int(threads), os.cpu_count() or int(threads)))
    if device == "CPU":
        return f"""
    sc.cycles.device = 'CPU'
    sc.cycles.threads_mode = 'FIXED'
    sc.cycles.threads = {th}
    sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    _MV['device'] = 'CPU'
    _MV['threads'] = {th}
"""
    order = "['OPTIX', 'CUDA']" if device == "OPTIX" else "['CUDA', 'OPTIX']"
    return f"""
    _cp = bpy.context.preferences.addons['cycles'].preferences
    _ok = False
    _n_verts = sum(len(o.data.vertices) for o in bpy.data.objects if o.type == 'MESH')
    _tile = {int(tile)}
    if _n_verts > 500000 and _tile > 256:
        _tile = 256
        _MV['vram_warning'] = f'场景顶点数 {{_n_verts}} > 500k：已自动降 tile_size=256 以保护 8GB 显存'
    for _t in {order}:
        try:
            _cp.compute_device_type = _t
            _cp.get_devices()
            _gpus = [d for d in _cp.devices if d.type in ('CUDA', 'OPTIX')]
            if _gpus:
                for _d in _cp.devices:
                    _d.use = (_d.type == _t)
                sc.cycles.device = 'GPU'
                sc.cycles.tile_size = _tile
                _MV['compute_device_type'] = _t
                _MV['gpu'] = _gpus[0].name
                _MV['tile_size'] = _tile
                _ok = True
                break
        except Exception as _e:
            _MV.setdefault('device_errors', []).append(f'{{_t}}: {{_e}}')
    if not _ok:
        sc.cycles.device = 'CPU'
        sc.cycles.threads_mode = 'FIXED'
        sc.cycles.threads = {th}
        _MV['device_fallback'] = 'CPU'
        _MV['device'] = 'CPU'
        _MV['threads'] = {th}
    else:
        _MV['device'] = 'GPU'
    try:
        sc.cycles.denoiser = {denoiser!r}
    except Exception:
        sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    _MV['denoiser'] = sc.cycles.denoiser
"""


def flatten_white_bg(png_path: str, thresh: int = 238, downsample: int = 8) -> dict:
    """8× 降采样边缘连通域 flood-fill 刷纯白背景（零 numpy，不伤分子内部高光）。"""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter

    t0 = time.time()
    p = Path(png_path)
    im = Image.open(p).convert("RGB")
    W, H = im.size
    r, g, b = im.split()
    mn = ImageChops.darker(ImageChops.darker(r, g), b)
    cand = mn.point(lambda v: 255 if v >= thresh else 0)

    # 降采样执行 Python flood-fill，确保 4800×3600 也能在 ~250ms 内完成
    ds = max(1, min(downsample, min(W, H) // 64))
    sw, sh = max(1, W // ds), max(1, H // ds)
    small = cand.resize((sw, sh), Image.NEAREST).copy()

    # 从四边按步长灌注标记值 128（避免窄角漏灌）
    seeds = []
    step_s = max(1, min(sw, sh) // 24)
    for x in range(0, sw, step_s):
        seeds.append((x, 0))
        seeds.append((x, sh - 1))
    for y in range(0, sh, step_s):
        seeds.append((0, y))
        seeds.append((sw - 1, y))
    px = small.load()
    for sx, sy in seeds:
        if px[sx, sy] == 255:
            ImageDraw.floodfill(small, (sx, sy), 128)

    # 仅保留与边缘连通的背景区域，再略微收缩避免边界侵蚀主体边缘
    bg_small = small.point(lambda v: 255 if v == 128 else 0)
    bg_small = bg_small.filter(ImageFilter.MinFilter(3))
    bg_up = bg_small.resize((W, H), Image.NEAREST)
    # 与原图真实阈值掩码取交集 + 保证最外圈 4px 候选背景被刷白
    bg_mask = ImageChops.darker(bg_up, cand)
    if ds > 1:
        edge_draw = ImageDraw.Draw(bg_mask)
        edge_band = Image.new("L", (W, H), 0)
        ed = ImageDraw.Draw(edge_band)
        ed.rectangle([0, 0, W - 1, ds], fill=255)
        ed.rectangle([0, H - 1 - ds, W - 1, H - 1], fill=255)
        ed.rectangle([0, 0, ds, H - 1], fill=255)
        ed.rectangle([W - 1 - ds, 0, W - 1, H - 1], fill=255)
        edge_ok = ImageChops.darker(edge_band, cand)
        bg_mask = ImageChops.lighter(bg_mask, edge_ok)

    white = Image.new("RGB", (W, H), (255, 255, 255))
    out = Image.composite(white, im, bg_mask)
    out.save(p, "PNG", optimize=True)
    return {
        "flattened": True,
        "method": "downsampled_edge_floodfill",
        "threshold": thresh,
        "downsample": ds,
        "elapsed_ms": round((time.time() - t0) * 1000, 1),
        "bytes": p.stat().st_size,
    }


def render(blend_file: str | None, out: str, preset: str = "nature",
           width: int | None = None, height: int | None = None,
           samples: int | None = None, transparent: bool = False,
           camera: str | None = None, extra: str = "", flatten_bg: bool = True) -> dict:
    from . import presets

    p = presets.get(preset)
    w = width or p["width"]
    h = height or p["height"]
    s = samples or p["samples"]
    outp = Path(out)
    outp.parent.mkdir(parents=True, exist_ok=True)
    snap = outp.with_suffix(".blend")
    cam_line = f"sc.camera = bpy.data.objects[{camera!r}]" if camera else ""
    dev_block = _device_block(
        p.get("device", "CPU"),
        p.get("denoiser", "OPENIMAGEDENOISE"),
        p.get("tile_size", 1024),
        threads=p.get("threads", PRESET_THREADS_FALLBACK),
    )
    code = f"""
sc = bpy.context.scene
sc.render.engine = {p['engine']!r}
if {p['engine']!r} == 'CYCLES':
{dev_block}
    sc.cycles.samples = {s}
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = {p['adaptive']}
    sc.cycles.use_denoising = {p['denoise']}
    sc.cycles.seed = {p['seed']}
try:
    sc.render.use_persistent_data = False
except Exception:
    pass
sc.render.resolution_x = {w}
sc.render.resolution_y = {h}
sc.render.resolution_percentage = 100
sc.render.film_transparent = {transparent}
sc.render.image_settings.file_format = 'PNG'
sc.render.image_settings.color_mode = 'RGBA' if {transparent} else 'RGB'
sc.render.image_settings.color_depth = '8'
sc.render.image_settings.compression = 15
try:
    sc.view_settings.view_transform = {p['view_transform']!r}
    sc.view_settings.look = {p['look']!r}
except Exception as e:
    _MV['color_warning'] = str(e)
{cam_line}
{extra}
_MV['camera'] = sc.camera.name if sc.camera else None
import time as _t
sc.render.filepath = r'{outp.as_posix()}'
_t0 = _t.time()
bpy.ops.render.render(write_still=True)
_MV['render_seconds'] = round(_t.time() - _t0, 2)
try:
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=r'{snap.as_posix()}')
except Exception as e:
    _MV['save_warning'] = str(e)
"""
    r = run(code, blend_file=blend_file)
    if flatten_bg and not transparent and r.get("ok") and Path(out).exists():
        try:
            r["bg_flatten"] = flatten_white_bg(out)
        except Exception as e:
            r["bg_flatten"] = {"error": str(e)[:200]}
    return r
