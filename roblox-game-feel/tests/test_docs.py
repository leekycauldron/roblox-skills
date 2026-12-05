"""Documentation consistency checks: every tool metric, finding id, file path and
config field that the Markdown names must exist in the code."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = [ROOT / "SKILL.md", ROOT / "README.md", *sorted((ROOT / "references").glob("*.md")), *sorted((ROOT / "genres").glob("*.md"))]
TOOLS = {p.stem: p.read_text(encoding="utf-8") for p in (ROOT / "scripts").glob("*.luau") if not p.name.startswith("_")}
ALL_CODE = "\n".join(TOOLS.values()) + (ROOT / "schemas" / "source_rules.json").read_text(encoding="utf-8")


class DocsTests(unittest.TestCase):
    def test_skill_frontmatter_meets_the_spec(self):
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        front = text.split("---")[1]
        name = re.search(r"^name: (.+)$", front, re.M).group(1).strip()
        description = re.search(r"^description: (.+)$", front, re.M).group(1).strip()
        self.assertEqual(name, "roblox-game-feel")
        self.assertRegex(name, r"^[a-z0-9]+(-[a-z0-9]+)*$")
        self.assertLessEqual(len(description), 1024, f"description is {len(description)} characters")
        self.assertLessEqual(len(text.splitlines()), 500)

    def test_tool_metrics_named_in_docs_exist(self):
        missing = []
        for doc in DOCS:
            for tool, metric in re.findall(r"`?\b(\w+_audit|gameplay_telemetry|inspect_gameplay)\.([a-z][a-z0-9_]+)`?", doc.read_text(encoding="utf-8")):
                if tool not in TOOLS or metric in ("luau", "py", "json", "md"):
                    continue
                base = re.sub(r"_(p50|p95)$", "", metric)
                if f'"{base}' not in TOOLS[tool]:
                    missing.append(f"{doc.name}: {tool}.{metric}")
        self.assertEqual(missing, [])

    def test_finding_ids_named_in_docs_exist(self):
        missing = []
        for doc in DOCS:
            for fid in set(re.findall(r"\b[A-Z][A-Z0-9]+(?:_[A-Z0-9]+){1,}\b", doc.read_text(encoding="utf-8"))):
                if fid.startswith(("TARGET_", "SKILL_", "CONFIG_")) or fid in ("GAMEFEEL_RESULT", "GAMEFEEL_CHUNK", "EXPECTED_BAD"):
                    continue
                if f'"{fid}"' not in ALL_CODE:
                    missing.append(f"{doc.name}: {fid}")
        self.assertEqual(sorted(missing), [])

    def test_relative_paths_named_in_docs_exist(self):
        missing = []
        pattern = re.compile(r"`((?:references|genres|scripts|modules|schemas|tests|examples|agents)/[\w./-]+\.(?:md|luau|py|json|yaml))`")
        for doc in DOCS:
            for rel in pattern.findall(doc.read_text(encoding="utf-8")):
                if not (ROOT / rel).is_file():
                    missing.append(f"{doc.name}: {rel}")
        self.assertEqual(missing, [])

    def test_every_reference_and_genre_is_reachable_from_skill_md(self):
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        for path in sorted((ROOT / "references").glob("*.md")):
            self.assertTrue(path.name in skill, f"SKILL.md never points to {path.name}")
        for path in sorted((ROOT / "genres").glob("*.md")):
            self.assertTrue(path.stem in skill, f"SKILL.md never names genre {path.stem}")


if __name__ == "__main__":
    unittest.main()
