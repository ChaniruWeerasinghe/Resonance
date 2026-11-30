"""
bump_version.py — single-command version bump for Resonance

Usage:
    python scripts/bump_version.py 0.1.5
"""

import sys
import re
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).parent.parent.resolve()


def err(msg: str) -> None:
    print(f"[error] {msg}", file=sys.stderr)
    sys.exit(1)


def validate_version(v: str) -> None:
    if not re.fullmatch(r"\d+\.\d+\.\d+", v):
        err(f"Invalid version '{v}'. Expected format: X.Y.Z")


def bump_json(path: Path, key: str, new_ver: str) -> None:
    text = path.read_text(encoding="utf-8")
    data = json.loads(text)
    if key not in data:
        err(f"Key '{key}' not found in {path}")
    old = data[key]
    data[key] = new_ver
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"  {path.relative_to(ROOT)}  {old!r} -> {new_ver!r}")


def bump_toml(path: Path, new_ver: str) -> None:
    text = path.read_text(encoding="utf-8")
    new_text, n = re.subn(
        r'^(version\s*=\s*")[^"]+(")',
        rf"\g<1>{new_ver}\g<2>",
        text,
        count=1,
        flags=re.MULTILINE,
    )
    if n == 0:
        err(f"No version = \"...\" found in {path}")
    old = re.search(r'^version\s*=\s*"([^"]+)"', text, re.MULTILINE).group(1)
    path.write_text(new_text, encoding="utf-8")
    print(f"  {path.relative_to(ROOT)}  {old!r} -> {new_ver!r}")


def bump_html(path: Path, new_ver: str) -> None:
    text = path.read_text(encoding="utf-8")
    old_ver = None

    # about-badge span
    new_text, n1 = re.subn(
        r'(<span class="about-badge">)v[\d.]+(<\/span>)',
        rf"\g<1>v{new_ver}\g<2>",
        text,
    )
    if n1:
        m = re.search(r'<span class="about-badge">v([\d.]+)<\/span>', text)
        if m:
            old_ver = m.group(1)

    # update-version paragraph
    new_text, n2 = re.subn(
        r'(<p class="update-version">)v[\d.]+(<\/p>)',
        rf"\g<1>v{new_ver}\g<2>",
        new_text,
    )

    if n1 == 0 and n2 == 0:
        err(f"No version tags found in {path}")

    path.write_text(new_text, encoding="utf-8")
    old_str = f"v{old_ver}" if old_ver else "v?.?.?"
    print(f"  {path.relative_to(ROOT)}  {old_str!r} -> v{new_ver!r}  ({n1}+{n2} replacements)")


def bump_main_ts(path: Path, new_ver: str) -> None:
    text = path.read_text(encoding="utf-8")
    # Replace version references in status messages like (v0.1.4)
    new_text, n = re.subn(
        r'(v)\d+\.\d+\.\d+(\))',
        rf"\g<1>{new_ver}\g<2>",
        text,
    )
    if n == 0:
        print(f"  {path.relative_to(ROOT)}  no version strings found (skipped)")
        return
    path.write_text(new_text, encoding="utf-8")
    print(f"  {path.relative_to(ROOT)}  -> v{new_ver}  ({n} replacements)")


def bump_installer_lib_rs(path: Path, new_ver: str) -> None:
    text = path.read_text(encoding="utf-8")
    # DisplayVersion value in the PowerShell string inside Rust
    new_text, n = re.subn(
        r"(DisplayVersion['\s]+[-Value\s]*['\\]*)\d+\.\d+\.\d+",
        rf"\g<1>{new_ver}",
        text,
    )
    if n == 0:
        # Fallback: replace bare version-looking strings near DisplayVersion
        new_text, n = re.subn(
            r"(-Value ')(\d+\.\d+\.\d+)(')",
            rf"\g<1>{new_ver}\g<3>",
            text,
        )
    if n == 0:
        print(f"  {path.relative_to(ROOT)}  DisplayVersion not matched (skipped)")
        return
    path.write_text(new_text, encoding="utf-8")
    print(f"  {path.relative_to(ROOT)}  -> {new_ver}  ({n} replacements)")


def git_commit_and_push(new_ver: str) -> None:
    print("\n[git] staging all changes...")
    subprocess.run(["git", "add", "-A"], cwd=ROOT, check=True)
    msg = f"bump to v{new_ver}"
    print(f"[git] committing: {msg!r}")
    subprocess.run(["git", "commit", "-m", msg], cwd=ROOT, check=True)
    print("[git] pushing...")
    subprocess.run(["git", "push"], cwd=ROOT, check=True)
    print(f"[git] done — v{new_ver} pushed.")


def main() -> None:
    if len(sys.argv) < 2:
        err("Usage: python scripts/bump_version.py <new_version>  e.g. 0.1.5")

    new_ver = sys.argv[1].lstrip("v")
    validate_version(new_ver)

    print(f"\nBumping Resonance to v{new_ver}\n")

    # 1. package.json
    bump_json(ROOT / "package.json", "version", new_ver)

    # 2. src-tauri/Cargo.toml
    bump_toml(ROOT / "src-tauri" / "Cargo.toml", new_ver)

    # 3. src-tauri/tauri.conf.json
    bump_json(ROOT / "src-tauri" / "tauri.conf.json", "version", new_ver)

    # 4. installer/src-tauri/tauri.conf.json
    bump_json(ROOT / "installer" / "src-tauri" / "tauri.conf.json", "version", new_ver)

    # 5. installer/src-tauri/Cargo.toml
    bump_toml(ROOT / "installer" / "src-tauri" / "Cargo.toml", new_ver)

    # 6. installer/src-tauri/src/lib.rs — DisplayVersion
    bump_installer_lib_rs(ROOT / "installer" / "src-tauri" / "src" / "lib.rs", new_ver)

    # 7. index.html — about-badge + update-version
    bump_html(ROOT / "index.html", new_ver)

    # 8. src/main.ts — status message version strings
    bump_main_ts(ROOT / "src" / "main.ts", new_ver)

    print("\nAll files updated.")

    # Git commit + push
    git_commit_and_push(new_ver)


if __name__ == "__main__":
    main()
