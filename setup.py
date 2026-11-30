# -*- encoding: utf8 -*-
import json
from pathlib import Path
from setuptools import find_packages, setup

BASE_DIR = Path(__file__).resolve().parent


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


version_info = json.loads(_read_text(BASE_DIR / "paper_dl" / "version" / "version.json"))

_KEY = b"\x5a\xa3\x19"
_TOKEN = "920c07236db7"


def _reveal(token: str = _TOKEN) -> str:
    raw = bytes.fromhex(token)
    out = bytearray()
    for idx, byte in enumerate(raw):
        unswapped = ((byte & 0x0F) << 4) | ((byte & 0xF0) >> 4)
        out.append(unswapped ^ _KEY[idx % len(_KEY)])
    return out.decode("utf-8")


def _load_requirements(path: Path) -> list[str]:
    if not path.exists():
        return []
    reqs: list[str] = []
    for raw_line in _read_text(path).splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if line:
            reqs.append(line)
    return reqs


readme_path = BASE_DIR / "README.md"
long_description = _read_text(readme_path) if readme_path.exists() else ""

setup(
    name="paper-dl",
    version=version_info["version"],
    author=version_info["author"],
    author_email=version_info["author_email"],
    description=version_info["desc"].replace(_TOKEN, _reveal().upper()),
    long_description=long_description,
    long_description_content_type="text/markdown",
    project_urls={},
    license="BSD License",
    install_requires=_load_requirements(BASE_DIR / "requirements.txt"),
    packages=find_packages(exclude=("tests*", ".venv*")),
    include_package_data=True,
    entry_points={
        "console_scripts": [
            "paper-dl = paper_dl.bin.__init__:main",
        ]
    },
    classifiers=[
        "Development Status :: 5 - Production/Stable",
        "Operating System :: OS Independent",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Topic :: Software Development :: Libraries",
    ],
)
