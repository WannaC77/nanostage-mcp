# Examples

## 1. Liposome Cutaway (Atomic Detail, Collision-Free Drug Packing)

```python
from nanostage_mcp import scenes

scenes.lipid(
    out_blend="./out/liposome.blend",
    render_png="./out/liposome.png",
    radius_nm=18.0,
    bilayer_nm=4.2,
    spacing_nm=1.0,
    cut="slice",
    slice_nm=2.0,
    carrier_type="peg_liposome",
    preset="preview_gpu",
)
```

## 2. Render from a `molspec-mcp` `scene_manifest.json`

```python
from nanostage_mcp import scenes

scenes.from_manifest(
    manifest_json="./out_manifest/scene_manifest.json",
    out_blend="./out/complex_hero.blend",
    render_png="./out/complex_hero.png",
    preset="nature",
    show_interactions=True,
    show_pocket_surface=True,
)
```
