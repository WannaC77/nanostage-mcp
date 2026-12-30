# Consuming `scene_manifest.json` (v1.0)

`bl_from_manifest` turns any `scene_manifest.json` produced by `molspec-mcp` (or your own pipeline) into a studio-lit Cycles `.blend` scene and optional PNG render.

## Unit & Axis Convention

- Manifest coordinates and `.obj` vertices are in **world space · Ångströms (Å)**.
- `nanostage-mcp` uses **`1 Blender unit = 1 nm`**, so all coordinates are scaled by `0.1`.
- Surface meshes are imported via:
  ```python
  bpy.ops.wm.obj_import(
      filepath=surface_path,
      forward_axis="Y",
      up_axis="Z",
      global_scale=0.1,
  )
  ```
- After building the scene, `from_manifest` reports `surface_ligand_centroid_diff_nm` so alignment errors can be caught immediately.

## Molecular Nodes 4.5.11 Note

Blender 4.5 LTS supports up to **Molecular Nodes 4.5.11** (4.5.12+ requires Blender 5.1+). `mn_bridge.py` uses MN `cartoon` for crisp secondary structures and blocks MN `surface` (known holey output in 4.5.11), favoring PyMOL-exported SES `.obj` meshes instead.
