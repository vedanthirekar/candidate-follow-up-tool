"""Build dist/stuck-report.html: the page plus everything it runs, in one file the client can double-click.

    python web/build.py

Inlines every stuck_report module, the pinned openpyxl wheels, and only the [limits], [statuses] and [columns]
sections of config.ini. Names and addresses from config.ini never go into the page.
"""
import base64
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from stuck_report.web import settings_from_ini  # noqa: E402

MARKER = "/*BUNDLE*/"
WHEELS = {  # checked against PyPI's published sha256 on 2026-12-15
    "et_xmlfile-2.0.0-py3-none-any.whl": "7a91720bc756843502c3b7504c77b8fe44217c85c537d85037f0f536151b2caa",
    "openpyxl-3.1.5-py2.py3-none-any.whl": "5282c12b107bffeef825f4617dc029afaf41d0ea60823bbb665ef3079dc79de2",
}


def build(root: Path) -> str:
    root = Path(root)
    modules = {path.name: path.read_text(encoding="utf-8")
               for path in sorted((root / "stuck_report").glob("*.py")) if path.name != "__main__.py"}
    wheels = {}
    for name, expected in WHEELS.items():
        data = (root / "web" / "vendor" / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != expected:
            raise SystemExit(f"{name} doesn't match its pinned checksum. Download it again from PyPI.")
        wheels[name] = base64.b64encode(data).decode("ascii")
    config = root / "config.ini"
    settings = settings_from_ini(config.read_text(encoding="utf-8-sig")) if config.is_file() else ""

    bundle = json.dumps({"modules": modules, "wheels": wheels, "settings": settings}, ensure_ascii=True, sort_keys=True)
    bundle = bundle.replace("<", "\\u003c")  # nothing inside can close the <script> element
    page = (root / "web" / "page.html").read_text(encoding="utf-8")
    if page.count(MARKER) != 1:
        raise SystemExit(f"web/page.html must contain {MARKER} exactly once.")
    return page.replace(MARKER, f"const BUNDLE = {bundle};")


def main() -> None:
    out = HERE.parent / "dist" / "stuck-report.html"
    out.parent.mkdir(exist_ok=True)
    with out.open("w", encoding="utf-8", newline="\n") as file:
        file.write(build(HERE.parent))
    print(f"Wrote {out} ({out.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
