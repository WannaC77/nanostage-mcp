# -*- coding: utf-8 -*-
"""CI-safe tests for nanostage-mcp (pure-Python/Pillow always run; live Blender tests skip cleanly if absent)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

from nanostage_mcp import paths, presets, runner, scenes


class TestCoreOffline(unittest.TestCase):
    def test_presets_desc_matches_view_transform(self):
        for name, cfg in presets.PRESETS.items():
            self.assertEqual("AgX" in cfg["desc"], cfg["view_transform"] == "AgX", name)

    def test_flatten_white_bg_preserves_internal_highlights(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "highlight.png"
            im = Image.new("RGB", (2400, 1800), (245, 245, 245))
            d = ImageDraw.Draw(im)
            d.ellipse([800, 500, 1600, 1300], fill=(70, 100, 140))
            d.ellipse([1080, 780, 1320, 1020], fill=(248, 248, 248))
            im.save(p)

            res = runner.flatten_white_bg(str(p), thresh=238)
            self.assertTrue(res["flattened"])
            out = Image.open(p).convert("RGB")
            self.assertEqual(out.getpixel((10, 10)), (255, 255, 255))
            self.assertEqual(out.getpixel((2390, 1790)), (255, 255, 255))
            self.assertEqual(out.getpixel((1200, 900)), (248, 248, 248))


@unittest.skipUnless(paths.blender_exe(), "Blender executable unavailable")
class TestBlenderIntegration(unittest.TestCase):
    def test_alpha_material_blender_4x_compatible(self):
        from nanostage_mcp.studio import _STUDIO

        r = runner.run(_STUDIO + '\nm = _mat("a", (0.5, 0.7, 0.9), alpha=0.25)\n_MV["ok"] = True\n')
        self.assertTrue(r["ok"], r["result"].get("error"))

    def test_lipid_cut_density_consistent(self):
        with tempfile.TemporaryDirectory() as td:
            expected = 1.0 / (2.0 * 2.0)
            for cut in ("slice", "quarter", "none"):
                r = scenes.lipid(
                    str(Path(td) / f"{cut}.blend"),
                    radius_nm=12.0, bilayer_nm=4.0, spacing_nm=2.0,
                    cut=cut, slice_nm=2.5, drug_count=0,
                )
                self.assertTrue(r["ok"], r["result"].get("error"))
                self.assertAlmostEqual(r["result"]["outer_density_per_nm2"], expected, delta=expected * 0.25)


if __name__ == "__main__":
    unittest.main(verbosity=2)
