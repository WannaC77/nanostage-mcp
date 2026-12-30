"""出图像素自检（Blender 侧独立实现，与 PyMOL 插件无共享代码）。

判据用像素差，不用 md5：Blender 渲染像素可完全一致但文件 md5 不同（PNG 元数据）。
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from PIL import Image


def _bg_from_corners(im: Image.Image, box: int = 12) -> tuple[int, int, int]:
    # 取四角 box×box 区块的众数。单个角像素可能是降噪器在 tile 边界的伪影
    # （实测 4800×3600 图四角 3 个像素偏色，直接取角会把整张图判成非白底）
    w, h = im.size
    cs = []
    for x0, y0 in ((0, 0), (w - box, 0), (0, h - box), (w - box, h - box)):
        for x in range(max(0, x0), min(w, x0 + box)):
            for y in range(max(0, y0), min(h, y0 + box)):
                cs.append(im.getpixel((x, y))[:3])
    return max(set(cs), key=cs.count)


def check_image(path: str | Path, min_width: int = 1600, min_height: int = 1000,
                edge_px: int = 3, bg_tol: int = 10, closeup: bool = False) -> dict:
    """closeup=True 用于口袋特写图：主体被边缘裁切是刻意的，跳过 not_cropped。"""
    """{ok, checks[], stats{}}。ok=False 时不得对外宣称出图成功。"""
    p = Path(path)
    checks: list[dict] = []

    def add(name, passed, value=None, hint=""):
        checks.append({"check": name, "pass": bool(passed), "value": value, "hint": hint})

    if not p.exists():
        return {"ok": False, "path": str(p), "error": "文件不存在", "checks": []}
    size_bytes = p.stat().st_size
    add("file_exists", True, size_bytes)
    add("file_not_empty", size_bytes > 2048, size_bytes)
    try:
        im = Image.open(p)
        im.load()
    except Exception as e:  # noqa: BLE001
        add("decodable", False, str(e)[:120])
        return {"ok": False, "path": str(p), "checks": checks}

    w, h = im.size
    add("width_ok", w >= int(min_width * 0.95), w, f"请求 {min_width}px")
    add("height_ok", h >= int(min_height * 0.95), h, f"请求 {min_height}px")

    has_alpha = im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)
    rgb = im.convert("RGBA") if has_alpha else im.convert("RGB")

    # PyMOL 的 PNG 常是 RGBA 但全不透明：此时必须按 RGB 判背景，否则主体占比恒为 100%
    use_alpha = False
    if has_alpha:
        hist = rgb.getchannel("A").histogram()
        transparent_ratio = sum(hist[:9]) / (w * h)
        use_alpha = transparent_ratio > 0.05

    px = rgb.load()
    if use_alpha:
        subj = 0
        total = 0
        step = max(1, min(w, h) // 400)
        for x in range(0, w, step):
            for y in range(0, h, step):
                total += 1
                if px[x, y][3] > 8:
                    subj += 1
        subj_ratio = subj / max(total, 1)
        bg_desc = "transparent"
    else:
        bg = _bg_from_corners(rgb)
        subj = 0
        total = 0
        step = max(1, min(w, h) // 400)
        for x in range(0, w, step):
            for y in range(0, h, step):
                total += 1
                r, g, b = px[x, y][:3]
                if abs(r - bg[0]) > bg_tol or abs(g - bg[1]) > bg_tol or abs(b - bg[2]) > bg_tol:
                    subj += 1
        subj_ratio = subj / max(total, 1)
        bg_desc = "#%02x%02x%02x" % bg

    edge_hit = edge_total = 0
    ring = []
    for x in range(0, w, step):
        ring += [(x, y) for y in range(0, edge_px, max(1, step))]
        ring += [(x, y) for y in range(h - edge_px, h, max(1, step))]
    for y in range(0, h, step):
        ring += [(x, y) for x in range(0, edge_px, max(1, step))]
        ring += [(x, y) for x in range(w - edge_px, w, max(1, step))]
    for (x, y) in ring:
        edge_total += 1
        if use_alpha:
            if px[x, y][3] > 8:
                edge_hit += 1
        else:
            r, g, b = px[x, y][:3]
            if abs(r - bg[0]) > bg_tol or abs(g - bg[1]) > bg_tol or abs(b - bg[2]) > bg_tol:
                edge_hit += 1
    edge_ratio = edge_hit / max(edge_total, 1)

    add("subject_present", subj_ratio > 0.01, round(subj_ratio, 4), "主体占比 <1% 多为空场景")
    if closeup:
        add("closeup_intentional", True, round(edge_ratio, 4), "特写图：主体贴边属刻意构图")
    else:
        add("not_cropped", edge_ratio < 0.35, round(edge_ratio, 4), "边框非背景过多 → 主体可能被裁")

    colors = rgb.convert("RGB").getcolors(maxcolors=200000)
    ncolors = len(colors) if colors else 200000
    add("not_uniform", ncolors > 24, ncolors)

    # 出版图专用判据：背景是否纯白、主体是否过曝/发灰
    # （这两条是为了让 QA 能分辨「AgX 把白底压成灰」「三点光把白球打爆」这类废图）
    tone = {}
    if not use_alpha:
        white_bg = all(c >= 246 for c in bg)
        add("background_white", white_bg, bg_desc, "出版图背景应 >=246；AgX 会把纯白压成 ~242 灰")

        lums, over, under = [], 0, 0
        for x in range(0, w, step):
            for y in range(0, h, step):
                r, g, b = px[x, y][:3]
                if abs(r - bg[0]) <= bg_tol and abs(g - bg[1]) <= bg_tol and abs(b - bg[2]) <= bg_tol:
                    continue
                lum = 0.299 * r + 0.587 * g + 0.114 * b
                lums.append(lum)
                if lum >= 250:
                    over += 1
                if lum <= 12:
                    under += 1
        n_sub = max(1, len(lums))
        over_ratio = over / n_sub
        mean_lum = sum(lums) / n_sub if lums else 0.0
        var = (sum((v - mean_lum) ** 2 for v in lums) / n_sub) ** 0.5 if lums else 0.0
        tone = {"mean_lum": round(mean_lum, 1), "std_lum": round(var, 1),
                "overexposed_ratio": round(over_ratio, 3),
                "black_clipped_ratio": round(under / n_sub, 3)}
        add("not_overexposed", over_ratio < 0.30, round(over_ratio, 3),
            "主体 >=30% 像素亮度>=250 → 光太强，白球被打爆")
        add("has_tonal_range", var > 18, round(var, 1),
            "主体亮度标准差 <18 → 灰平、缺立体感")
        add("not_underlit", mean_lum > 55, round(mean_lum, 1),
            "主体平均亮度 <55 → 整体过暗")

    return {
        "ok": all(c["pass"] for c in checks),
        "path": str(p.resolve()),
        "md5": hashlib.md5(p.read_bytes()).hexdigest(),
        "checks": checks,
        "stats": {"width": w, "height": h, "mode": im.mode, "bytes": size_bytes,
                  "background": bg_desc, "subject_ratio": round(subj_ratio, 4),
                  "border_ratio": round(edge_ratio, 4), "ncolors": ncolors, **tone},
    }


def diff_images(a: str | Path, b: str | Path) -> dict:
    """可复现性判据：pixels_differing == 0 即视觉一致（md5 不同不算失败）。"""
    ia, ib = Image.open(a).convert("RGB"), Image.open(b).convert("RGB")
    if ia.size != ib.size:
        return {"same_size": False, "size_a": ia.size, "size_b": ib.size}
    from PIL import ImageChops

    diff = ImageChops.difference(ia, ib)
    hist = diff.convert("L").histogram()
    n = sum(hist)
    return {
        "same_size": True,
        "max_abs_diff": max(e[1] for e in diff.getextrema()),
        "mean_abs_diff": round(sum(i * c for i, c in enumerate(hist)) / max(n, 1), 6),
        "pixels_differing": n - hist[0],
        "identical": diff.getbbox() is None,
    }
