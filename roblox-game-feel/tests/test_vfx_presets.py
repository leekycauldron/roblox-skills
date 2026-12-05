"""Static checks on modules/VfxPresets.luau: only verified textures, every layer has a texture,
curves rather than constants, and every preset is documented in references/vfx-presets.md."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = (ROOT / "modules" / "VfxPresets.luau").read_text(encoding="utf-8")
DOC = (ROOT / "references" / "vfx-presets.md").read_text(encoding="utf-8")

VERIFIED = {
    "rbxasset://textures/particles/explosion01_implosion_main.dds",
    "rbxasset://textures/particles/explosion01_shockwave_main.dds",
    "rbxasset://textures/particles/sparkles_main.dds",
    "rbxasset://textures/particles/smoke_main.dds",
    "rbxasset://textures/particles/SquareParticle.png",
    "rbxasset://textures/particles/explosion01_core_main.dds",
}


class VfxPresetTests(unittest.TestCase):
    def test_only_verified_textures(self):
        used = set(re.findall(r'"(rbxasset(?:id)?://[^"]+)"', SRC))
        self.assertTrue(used, "no textures found")
        self.assertEqual(used - VERIFIED, set(), "unverified texture; render it and add it to references/vfx-presets.md")
        for path in used:
            self.assertIn(path, DOC)

    def test_every_layer_names_a_texture(self):
        for block in re.findall(r"props = \{(.*?)\n\t\t\t\}", SRC, re.S):
            self.assertIn("Texture = T.", block)

    def test_sizes_are_curves(self):
        # Size must have at least two keypoints (NS({ t, v, t, v ... })), never a constant
        for args in re.findall(r"Size = NS\(\{([^}]*)\}\)", SRC):
            self.assertGreaterEqual(len([a for a in args.split(",") if a.strip()]), 4, args)

    def test_presets_documented(self):
        names = re.findall(r"^PRESETS\.(\w+) = ", SRC, re.M)
        self.assertGreaterEqual(len(names), 8)
        for name in names:
            self.assertIn(f"`{name}`", DOC, f"{name} missing from references/vfx-presets.md")


if __name__ == "__main__":
    unittest.main()
