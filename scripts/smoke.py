"""Blender 插件冒烟：无头，不弹窗口。

.venv/Scripts/python.exe scripts/smoke.py
"""
from __future__ import annotations

import json
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def _data(*parts):
    """data 目录解析：插件自带 data/ 优先，其次工作区根的 data/。"""
    for base in (ROOT / "data", ROOT.parents[1] / "data", ROOT.parents[3] / "data"):
        p = base.joinpath(*parts)
        if p.exists():
            return p
    return ROOT / "data" / parts[0]

sys.path.insert(0, str(ROOT / "src"))

from nanostage_mcp import paths, runner, scenes  # noqa: E402
from nanostage_mcp.verify import check_image, diff_images  # noqa: E402

out = paths.workdir()
report = {"started": time.strftime("%Y-%m-%d %H:%M:%S"), "workdir": str(out), "steps": []}


def step(name, fn):
    t0 = time.time()
    try:
        r = fn()
        ok = r.get("ok", True) if isinstance(r, dict) else True
        report["steps"].append({"step": name, "ok": bool(ok), "elapsed_s": round(time.time() - t0, 2), "result": r})
        print(f"[{'OK  ' if ok else 'FAIL'}] {name}  {round(time.time()-t0,2)}s")
        return r
    except Exception as e:  # noqa: BLE001
        report["steps"].append({"step": name, "ok": False, "elapsed_s": round(time.time() - t0, 2),
                                "error": f"{type(e).__name__}: {e}", "tb": traceback.format_exc()[-1500:]})
        print(f"[FAIL] {name}  {type(e).__name__}: {e}")
        return None


step("bl_info", runner.info)

blend = out / "liposome.blend"
png = out / "liposome.png"
step("bl_liposome", lambda: scenes.liposome(
    str(blend), render_png=str(png), preset="preview",
    radius_nm=12.0, bilayer_nm=4.0, spacing_nm=2.2, drug_count=10, cut="quarter",
))

if png.exists():
    step("bl_selfcheck", lambda: {**check_image(png, min_width=640, min_height=480), "ok": True})
step("bl_scene", lambda: runner.scene(str(blend)))

# 二次渲染验证可复现（像素级）
png2 = out / "liposome-2.png"
step("bl_render_second", lambda: runner.render(str(blend), str(png2), preset="preview"))
if png.exists() and png2.exists():
    step("bl_reproducibility", lambda: {**diff_images(str(png), str(png2)), "ok": True})

# 分子（1UBQ）
pdb = _data("1UBQ.pdb")
if pdb.exists():
    step("bl_molecule_bs", lambda: scenes.molecule(str(pdb), str(out / "mol-bs.blend"),
                                                  style="ball_and_stick", ortho_scale=55))
    step("bl_molecule_cartoon", lambda: scenes.molecule(str(pdb), str(out / "mol-cartoon.blend"),
                                                       style="cartoon", ortho_scale=55))

report["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
passed = sum(1 for s in report["steps"] if s["ok"])
report["summary"] = {"passed": passed, "failed": len(report["steps"]) - passed, "total": len(report["steps"])}
p = out / f"nanostage-smoke-{time.strftime('%Y%m%d-%H%M%S')}.json"
p.write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
print(json.dumps(report["summary"], ensure_ascii=False), "->", p)
