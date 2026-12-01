#!/usr/bin/env python3
"""Validate skill directories, YAML frontmatter, and relative reference links."""

from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = ROOT / "skills"
LINK_RE = re.compile(r"\[[^\]]+\]\((references/[^)#]+)\)")
MAX_SKILL_LINES = 180


def parse_frontmatter(text: str) -> dict[str, str]:
    if not text.startswith("---\n"):
        raise ValueError("missing opening YAML frontmatter '---'")
    end = text.find("\n---\n", 4)
    if end == -1:
        raise ValueError("missing closing YAML frontmatter '---'")
    block = text[4:end].splitlines()
    data: dict[str, str] = {}
    current_key: str | None = None
    buf: list[str] = []
    for line in block:
        if line and not line[0].isspace() and ":" in line:
            if current_key is not None:
                data[current_key] = " ".join(buf).strip()
            k, v = line.split(":", 1)
            current_key = k.strip()
            v = v.strip()
            buf = [] if v in (">-", ">", "|-", "|", "") else [v]
        elif current_key is not None:
            buf.append(line.strip())
    if current_key is not None:
        data[current_key] = " ".join(buf).strip()
    return data


def main() -> int:
    errors: list[str] = []
    if not SKILLS_DIR.is_dir():
        print(f"ERROR: missing {SKILLS_DIR}", file=sys.stderr)
        return 1

    skill_dirs = sorted(p for p in SKILLS_DIR.iterdir() if p.is_dir())
    if not skill_dirs:
        print("ERROR: no skill directories found", file=sys.stderr)
        return 1

    for sdir in skill_dirs:
        skill_md = sdir / "SKILL.md"
        if not skill_md.is_file():
            errors.append(f"{sdir.name}: missing SKILL.md")
            continue

        content = skill_md.read_text(encoding="utf-8")
        lines = content.splitlines()
        if len(lines) > MAX_SKILL_LINES:
            errors.append(f"{sdir.name}/SKILL.md: {len(lines)} lines exceeds {MAX_SKILL_LINES}")

        try:
            fm = parse_frontmatter(content)
        except ValueError as exc:
            errors.append(f"{sdir.name}/SKILL.md: {exc}")
            continue

        if fm.get("name") != sdir.name:
            errors.append(f"{sdir.name}/SKILL.md: frontmatter name {fm.get('name')!r} != dir name")
        if not fm.get("description"):
            errors.append(f"{sdir.name}/SKILL.md: empty description")

        referenced = set(LINK_RE.findall(content))
        for rel in sorted(referenced):
            target = sdir / rel
            if not target.is_file():
                errors.append(f"{sdir.name}/SKILL.md: broken link {rel}")

        refs_dir = sdir / "references"
        if refs_dir.is_dir():
            for ref_file in sorted(refs_dir.glob("*.md")):
                rel = f"references/{ref_file.name}"
                if rel not in referenced:
                    errors.append(f"{sdir.name}: unreferenced file {rel}")

        print(f"OK  {sdir.name:30s} ({len(lines):3d} lines, {len(referenced)} references)")

    if errors:
        print("\nValidation errors:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"\nAll {len(skill_dirs)} skills validated successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
