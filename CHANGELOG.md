# Changelog

## v0.4.0 (2026-12-30)

- **Modular architecture**: Split monolithic 1,674-line `scenes.py` into `studio.py`, `ligand_geom.py`, `pdb_geom.py`, `mn_bridge.py`, `lipid_geom.py`, and a thin `scenes.py` facade.
- **Cross-tool bridge**: Added `bl_from_manifest` consuming `scene_manifest.json` (v1.0) with explicit world-space `.obj` axis mapping (`forward_axis='Y'`, `up_axis='Z'`, `global_scale=0.1`), CPK heteroatom ligand rendering, and 3D dashed interaction cylinders.
- **Nanocarrier accuracy**: Fixed `outer_heads` / `inner_heads` and visible-area density formulas for `slice` / `quarter` / `half` / `none` cutaways; added 3D spatial hash collision detection for encapsulated drugs and `carrier_type` (`liposome` | `peg_liposome` | `micelle`).
- **Blender 4.2–4.5 & imaging fixes**:
  - Compatible alpha material handling via `surface_render_method` (fallback to `blend_method`).
  - Replaced global white-threshold cutout with **8× downsampled edge-connected flood-fill** (`flatten_white_bg`) so internal specular highlights are never punched out.
  - Aligned preset descriptions (`nature`/`hero`/`paper_cycles`/`paper_gpu`), wired `threads` into CPU Cycles config, and added automatic `tile_size=256` safeguard above 500k vertices for 8GB GPUs.
  - Locked Molecular Nodes 4.5.11 `cartoon` while explicitly blocking its defective `surface` mesh generator.
- **Cleanup**: Fixed `ligand_sdf` pocket targeting, `ligand_resn` whitespace trimming, unified aromatic bond rendering (`t==4`), and implemented the `highlight` parameter.
