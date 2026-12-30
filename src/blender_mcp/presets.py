"""渲染预设（Blender 侧）。1 Blender unit = 1 nm（与几何模块一致）。

`device`: CPU | CUDA | OPTIX。GPU 需显卡驱动支持；不可用时 runner 回退 CPU 并
在结果里写 `device_fallback`，不静默失败。
"""
from __future__ import annotations

PRESETS: dict[str, dict] = {
    # ---------------------------------------------------------- 出版级（GPU）
    "nature": {
        "desc": "Nature 投稿：4800×3600 / 512spp / CUDA / OptiX 降噪 / Standard 纯白底",
        "engine": "CYCLES", "device": "CUDA", "samples": 512, "adaptive": 0.008,
        "denoise": True, "denoiser": "OPTIX", "tile_size": 1024,
        "width": 4800, "height": 3600, "view_transform": "Standard",
        "look": "None", "seed": 0,
    },
    "hero": {
        "desc": "封面级：6144×4608 / 1024spp / CUDA / Standard 纯白底（8GB 显存边界，重场景自动降 tile_size）",
        "engine": "CYCLES", "device": "CUDA", "samples": 1024, "adaptive": 0.005,
        "denoise": True, "denoiser": "OPTIX", "tile_size": 512,
        "width": 6144, "height": 4608, "view_transform": "Standard",
        "look": "None", "seed": 0,
    },
    "preview_gpu": {
        "desc": "构图预览：1200×900 / 64spp / CUDA（秒级，反复试机位用这个）",
        "engine": "CYCLES", "device": "CUDA", "samples": 64, "adaptive": 0.05,
        "denoise": True, "denoiser": "OPTIX", "tile_size": 1024,
        "width": 1200, "height": 900, "view_transform": "Standard",
        "look": "None", "seed": 0,
    },
    # ---------------------------------------------------------- 兼容旧名
    "paper_cycles": {
        "desc": "出版级（旧名，保留）：2400×1800 / 128spp / CPU / AgX 高对比",
        "engine": "CYCLES", "device": "CPU", "samples": 128, "adaptive": 0.02,
        "denoise": True, "denoiser": "OPENIMAGEDENOISE",
        "width": 2400, "height": 1800, "view_transform": "AgX",
        "look": "AgX - Medium High Contrast", "threads": 8, "seed": 0,
    },
    "paper_gpu": {
        "desc": "出版级 GPU：2400×1800 / 128spp / CUDA / AgX 高对比（旧 paper_cycles 的 GPU 版）",
        "engine": "CYCLES", "device": "CUDA", "samples": 128, "adaptive": 0.02,
        "denoise": True, "denoiser": "OPTIX", "tile_size": 1024,
        "width": 2400, "height": 1800, "view_transform": "AgX",
        "look": "AgX - Medium High Contrast", "seed": 0,
    },
    "preview": {
        "desc": "取景预览：640×480 / 24spp（本机 2–3 s）。Standard 色彩，白底不偏灰",
        "engine": "CYCLES", "device": "CPU", "samples": 24, "adaptive": 0.05,
        "denoise": True, "denoiser": "OPENIMAGEDENOISE",
        "width": 640, "height": 480, "view_transform": "Standard",
        "look": "None", "threads": 8, "seed": 0,
    },
    "schematic": {
        "desc": "示意图：正交相机友好，128spp，纯白背景，高对比",
        "engine": "CYCLES", "device": "CPU", "samples": 128, "adaptive": 0.02,
        "denoise": True, "denoiser": "OPENIMAGEDENOISE",
        "width": 2400, "height": 1800, "view_transform": "Standard",
        "look": "None", "threads": 8, "seed": 0,
    },
}

DEFAULT = "nature"


def get(name: str) -> dict:
    if name not in PRESETS:
        raise KeyError(f"无此预设: {name}；可选: {sorted(PRESETS)}")
    return PRESETS[name]


def list_all() -> dict[str, str]:
    return {k: v["desc"] for k, v in PRESETS.items()}
