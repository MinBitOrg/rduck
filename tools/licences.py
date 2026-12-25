"""Lists the licence of everything a project ships, and fails on one that is not approved.

    uv run python tools/licences.py            # check
    uv run python tools/licences.py --write    # also update docs/licences.md

Python packages come from the environment, so run `uv sync` first. Development tools that are not
part of a project are not listed.
"""

from __future__ import annotations

import json
import re
import sys
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).parents[1]

APPROVED = {
    "0BSD", "Apache-2.0", "Artistic-1.0-Perl", "BSD-2-Clause", "BSD-3-Clause", "BlueOak-1.0.0",
    "CC0-1.0", "ISC", "MIT", "MIT-0", "MPL-2.0", "PSF-2.0", "PostgreSQL", "Python-2.0", "Unlicense",
    "Zlib",
}  # fmt: skip

# Packages that describe their licence in words. Each one was looked up by hand.
LOOKED_UP = {
    # Its metadata lists both, and its LICENSE file lets you choose.
    "text-unidecode": "Artistic-1.0-Perl OR GPL-2.0-or-later",
}

IMAGES = {
    "postgres": "PostgreSQL",
    "chrislusf/seaweedfs": "Apache-2.0",
    "python": "PSF-2.0",
    "node (build only)": "MIT",
}

NAMES = {
    "apache 2.0": "Apache-2.0",
    "apache license 2.0": "Apache-2.0",
    "apache license, version 2.0": "Apache-2.0",
    "apache software license": "Apache-2.0",
    "apache-2.0 license": "Apache-2.0",
    "apache": "Apache-2.0",
    "bsd license": "BSD-3-Clause",
    "bsd": "BSD-3-Clause",
    "bsd 3-clause": "BSD-3-Clause",
    "3-clause bsd license": "BSD-3-Clause",
    "isc license (iscl)": "ISC",
    "mit license": "MIT",
    "mit": "MIT",
    "the unlicense (unlicense)": "Unlicense",
    "mozilla public license 2.0 (mpl 2.0)": "MPL-2.0",
    "python software foundation license": "PSF-2.0",
}


def python_licence(name: str) -> str:
    if name in LOOKED_UP:
        return LOOKED_UP[name]
    try:
        info = metadata.metadata(name)
    except metadata.PackageNotFoundError:
        return "not installed"
    # `info[...]` warns about fields that are missing, and `get_all` does not.
    if expression := info.get_all("License-Expression"):
        return str(expression[0])
    classifiers = [
        c.rpartition(" :: ")[2]
        for c in info.get_all("Classifier") or []
        if c.startswith("License ::") and not c.endswith("OSI Approved")
    ]
    stated = classifiers or ["".join(info.get_all("License") or []).strip().partition("\n")[0]]
    return " AND ".join(NAMES.get(s.lower(), s) for s in stated) or "unknown"


def python_packages() -> dict[str, str]:
    text = (ROOT / "template" / "requirements.txt").read_text()
    found = re.findall(r"^([A-Za-z0-9_.-]+)==([^\s;]+)(.*)$", text, re.M)
    return {
        f"{name} {version}": python_licence(name)
        for name, version, condition in found
        if "win32" not in condition or "!= 'win32'" in condition
    }


def web_packages() -> dict[str, str]:
    lock = json.loads((ROOT / "template" / "web" / "package-lock.json").read_text())
    shipped = {
        path.rpartition("node_modules/")[2]: package
        for path, package in lock["packages"].items()
        if path and (not package.get("dev") or path == "node_modules/swagger-ui-dist")
    }
    return {
        f"{name} {package['version']}": package.get("license", "unknown")
        for name, package in shipped.items()
    }


def approved(licence: str) -> bool:
    """`A OR B` needs one approved licence. `A AND B` needs both."""
    return all(
        any(part.strip(" ()") in APPROVED for part in choice.split(" OR "))
        for choice in licence.split(" AND ")
    )


def main() -> None:
    sections = {
        "Container images": IMAGES,
        "Python packages": python_packages(),
        "Web packages": web_packages(),
    }
    refused = [
        f"{name}: {licence}"
        for packages in sections.values()
        for name, licence in packages.items()
        if not approved(licence)
    ]
    if "--write" in sys.argv:
        lines = ["# Licences", "", "What a generated project ships. Made by `tools/licences.py`."]
        for title, packages in sections.items():
            lines += ["", f"## {title}", "", "| Name | Licence |", "| --- | --- |"]
            lines += [f"| {name} | {licence} |" for name, licence in sorted(packages.items())]
        (ROOT / "docs" / "licences.md").write_text("\n".join(lines) + "\n")
    if refused:
        raise SystemExit("These licences are not approved:\n  " + "\n  ".join(refused))
    print(f"{sum(map(len, sections.values()))} licences approved")


if __name__ == "__main__":
    main()
