"""Every requirement of the current release has a check (QUA-1)."""

import re
import tomllib

import pytest

from conftest import ROOT

DESIGN = ROOT / "docs" / "design"


def planned(release: str) -> set[str]:
    """The requirements of this release and earlier ones, from the table in the roadmap."""
    found: set[str] = set()
    for line in (DESIGN / "06-roadmap.md").read_text().splitlines():
        row = re.fullmatch(r"\| (0\.\d+) \| ([A-Z]+-\d.*) \|", line)
        if row and int(row[1].partition(".")[2]) <= int(release.partition(".")[2]):
            found |= set(re.findall(r"[A-Z]+-\d+", row[2].partition("Shoulds")[0]))
    return found


def marked() -> set[str]:
    files = [*ROOT.glob("packages/*/tests/*.py"), *ROOT.glob("tests/**/*.py")]
    marks = [m for f in files for m in re.findall(r"mark\.req\(([^)]*)\)", f.read_text())]
    return {name for mark in marks for name in re.findall(r"[A-Z]+-\d+", mark)}


@pytest.mark.req("QUA-1")
def test_every_requirement_of_this_release_has_a_check() -> None:
    checks = tomllib.loads((ROOT / "docs" / "checks.toml").read_text())
    listed = set(checks["automated"]) | set(checks["manual"])
    needed = planned(checks["release"])
    assert len(needed) > 25, "the roadmap's table was not understood"
    assert needed - marked() - listed == set()

    known = set(
        re.findall(r"^\| ([A-Z]+-\d+) \|", (DESIGN / "03-requirements.md").read_text(), re.M)
    )
    assert (marked() | listed) - known == set(), "these requirements don't exist"
