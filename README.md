# nanostage-mcp

![python](https://img.shields.io/badge/python-3.11%2B-blue)
![blender](https://img.shields.io/badge/blender-4.2--4.5%20LTS-orange)
![license](https://img.shields.io/badge/license-MIT-green)
![tools](https://img.shields.io/badge/tools-15-purple)
[![CI](https://github.com/WannaC77/nanostage-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/WannaC77/nanostage-mcp/actions/workflows/ci.yml)

**Turn molecular mechanisms and nanocarrier concepts into studio-lit Cycles 3D scenes — headless, reproducible, and physically grounded.**

> **English** | [简体中文](README.zh-CN.md)

---

## Why the Name `NanoStage`?

**NanoStage = Nanoscale Stage** — think of it as a *studio soundstage built for the nanometer scale*. While **[MolSpec](https://github.com/WannaC77/molspec-mcp)** (*Molecular Specification*) verifies and locks down exact molecular facts, `NanoStage` takes those specs — together with liposomes, PEGylated stealth vesicles, and micelles — onto a physically lit Blender Cycles stage to turn scientific concepts into unmistakable journal figures and cover art.

> **Spec first (`MolSpec`), then Stage (`NanoStage`).**

## Philosophy: Turning Ideas Into Unmistakable Visuals

`nanostage-mcp` is designed for **communicating research ideas clearly through accurate, publication-grade 3D modeling and rendering** — not for claiming *de novo* molecular simulations or replacing wet-lab characterization.

It complements structural viewers like PyMOL by handling what they cannot easily render: **liposome & micelle cutaways, PEGylated stealth vesicles, collision-free drug packing, Molecular Nodes cartoons, and physically lit Cycles hero figures**.

```
scene_manifest.json (from molspec-mcp or custom script)
    │
    ▼
nanostage-mcp (1 Blender unit = 1 nm)
  ├── studio.py       ── 3-point Sun rig, Light Path background separation, Blender 4.2–4.5 alpha materials
  ├── mn_bridge.py    ── Molecular Nodes 4.5.11 cartoon (blocks defective MN surface)
  ├── pdb_geom.py     ── Repaired PDB fallback (per-residue altloc, MODEL 1, HELIX/SHEET, CONECT, icodes)
  ├── ligand_geom.py  ── V2000 SDF builder (accent C + CPK heteroatoms, aromatic double tubes, highlight)
  ├── lipid_geom.py   ── Liposome / PEG-liposome / micelle cutaways + hash-grid collision-free drug packing
  └── runner.py       ── Headless Cycles GPU/CPU + 8× downsampled edge flood-fill pure-white background
```

---

## Showcase

| `1K4T` from `scene_manifest.json` (`bl_from_manifest`) | PEGylated Liposome Cutaway (`bl_lipid`) |
| :---: | :---: |
| ![Blender manifest demo](docs/images/blender_manifest_demo.png) | ![Liposome cutaway demo](docs/images/liposome_demo.png) |

---

## Engineering Highlights

- **Zero heavy dependencies in the MCP venv**: Only `mcp` and `pillow` are needed.
- **Highlight-safe pure-white background**: `flatten_white_bg` performs an **8× downsampled edge-connected flood-fill** with `MinFilter` margin protection — removing gray denoiser corners in ~250 ms at 4K while preserving 100% of internal specular highlights.
- **True cutaway density reporting**: Reports separate `outer_density_per_nm2` and `inner_density_per_nm2` divided by the *actual visible spherical surface area* for `slice`, `quarter`, `half`, and `none` cutaways.
- **Zero-overlap drug encapsulation**: 3D spatial hash grid guarantees encapsulated molecules never interpenetrate each other or the inner leaflet.
- **GPU-aware & low-friction**: Auto-enables CUDA/OptiX with automatic CPU fallback and `tile_size=256` protection above 500k vertices on 8 GB GPUs; runs at `BELOW_NORMAL` priority on Windows so your desktop stays responsive.

---

## Installation

```bash
git clone https://github.com/WannaC77/nanostage-mcp.git
cd nanostage-mcp
python -m venv .venv
.venv/Scripts/python.exe -m pip install -e .    # Linux/macOS: .venv/bin/python
```

Install **Blender 4.2–4.5 LTS** separately. *(Optional for best protein cartoons on Blender 4.5 LTS)*: install **Molecular Nodes 4.5.11** (4.5.12+ requires Blender 5.1+).

---

## MCP Client Configuration

```json
{
  "mcpServers": {
    "nanostage": {
      "command": "/path/to/nanostage-mcp/.venv/Scripts/python",
      "args": ["-m", "nanostage_mcp.server"],
      "env": {
        "PYTHONIOENCODING": "utf-8",
        "BLENDER_EXE": "/path/to/blender",
        "NANOSTAGE_MCP_WORKDIR": "/path/to/output_renders"
      }
    }
  }
}
```

---

## Render Presets

| Preset | Resolution | SPP | Device | Color Management | Use Case |
|---|---:|---:|---|---|---|
| `nature` | 4800×3600 | 512 | CUDA / OptiX | Standard (pure white bg) | Journal main figures |
| `hero` | 6144×4608 | 1024 | CUDA / OptiX | Standard (pure white bg) | Cover art (auto `tile_size=256` > 500k verts) |
| `paper_gpu` | 2400×1800 | 128 | CUDA / OptiX | AgX Medium High Contrast | Dramatic editorial lighting |
| `paper_cycles` | 2400×1800 | 128 | CPU | AgX Medium High Contrast | CPU fallback |
| `schematic` | 2400×1800 | 128 | CPU | Standard | Clean diagrams & slides |
| `preview_gpu` | 1200×900 | 64 | CUDA / OptiX | Standard | Fast framing iteration |
| `preview` | 640×480 | 24 | CPU | Standard | Smoke checks |

---

## Tool Catalog (15 Tools)

| Category | Tools | Purpose |
|---|---|---|
| Environment & Control | `bl_info`, `bl_presets`, `bl_env`, `bl_run`, `bl_scene`, `bl_render` | Probe environment/MN, run bpy, inspect scene, Cycles render + self-check |
| Cross-Tool Bridge | `bl_from_manifest` | Assemble MN cartoon + CPK ligand + PyMOL SES `.obj` + 3D interaction dashes |
| Molecular & Nanocarriers | `bl_molecule`, `bl_mn_molecule`, `bl_mn_status`, `bl_ligand`, `bl_lipid`, `bl_liposome` | Protein/DNA geometry, SDF ball-and-stick, atomic/schematic liposomes & micelles |
| Verification | `bl_check`, `bl_diff` | Size/crop/white-bg/exposure checks, pixel-exact reproducibility |

---

## Companion Repository

For headless structural analysis, exact interaction checks, CJK annotations, SAR grids, and `scene_manifest.json` export, see **[molspec-mcp](https://github.com/WannaC77/molspec-mcp)**.

## License

MIT License — © 2026 WannaC77. See [LICENSE](LICENSE) and [CITATION.cff](CITATION.cff).
