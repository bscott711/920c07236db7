import shutil
from pathlib import Path

ROOT = Path(".")
NEW_PKG = "paper_dl"


def main() -> None:
    old_dir = ROOT / "scihub"
    new_dir = ROOT / NEW_PKG
    if old_dir.exists() and not new_dir.exists():
        shutil.move(str(old_dir), str(new_dir))

    manifest = ROOT / "MANIFEST.in"
    if manifest.exists():
        manifest.write_text(
            manifest.read_text(encoding="utf-8").replace("scihub/", f"{NEW_PKG}/"),
            encoding="utf-8",
        )

    setup_py = ROOT / "setup.py"
    if setup_py.exists():
        text = setup_py.read_text(encoding="utf-8")
        text = text.replace("'scihub', 'version', 'version.json'", f"'{NEW_PKG}', 'version', 'version.json'")
        text = text.replace("scihub.bin.__init__:main", f"{NEW_PKG}.bin.__init__:main")
        setup_py.write_text(text, encoding="utf-8")

    for py_file in ROOT.rglob("*.py"):
        if py_file.name == Path(__file__).name:
            continue
        text = py_file.read_text(encoding="utf-8")
        updated = text.replace("from scihub.", f"from {NEW_PKG}.").replace("import scihub.", f"import {NEW_PKG}.")
        if updated != text:
            py_file.write_text(updated, encoding="utf-8")


if __name__ == "__main__":
    main()
