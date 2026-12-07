"""P0-1 regression & acceptance tests: repo health, README CLI sync, A01 story-driven duration, and de-slop gates."""

from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys

from pipeline.common import Beat, Episode
from pipeline.story_check import check_story

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


def _make_ep(tmp_path: pathlib.Path, word_count: int, extra_text: str = "") -> Episode:
    words = ["malam", "hujan", "teras", "lampu", "pintu", "kayu", "kopi", "gelas", "langkah", "sunyi"]
    body = " ".join(words[i % len(words)] for i in range(word_count)) + (f" {extra_text}" if extra_text else "")
    ep_dir = tmp_path / "stories/uji-a01/episodes/ep01"
    story_dir = tmp_path / "stories/uji-a01"
    ep_dir.mkdir(parents=True, exist_ok=True)
    story = {
        "title": "Uji A01",
        "slug": "uji-a01",
        "format": "oneshot",
        "channel": "kemenyan-malam",
        "tts_engine": "gemini-3.8-flash-tts",
        "gemini_voices": {
            "narrator": {"voice": "Varo", "style": "Tenang."},
        },
        "characters": [
            {"name": "narrator", "character_block": "Javanese man", "effect": "none"},
        ],
    }
    beat = Beat(
        id="b001",
        part=1,
        part_title="Bagian 1",
        speaker="narrator",
        text=body,
        shot="s01",
        pause_after=0.35,
    )
    return Episode(
        slug="uji-a01",
        ep_name="ep01",
        story_dir=story_dir,
        dir=ep_dir,
        story=story,
        script={"episode": 1, "parts": [{"part": 1, "title": "Bagian 1", "beats": []}]},
        styles={"beats": {}},
        sound=None,
        beats=[beat],
    )


def test_check_repo_passes_with_zero_em_dashes() -> None:
    proc = subprocess.run(
        [sys.executable, "pchkm.py", "check-repo"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"check-repo failed: {proc.stdout}\n{proc.stderr}"
    data = json.loads(proc.stdout)
    assert data["pass"] is True
    assert data["em_dash_hits"] == []
    assert data["yaml_errors"] == []


def test_readme_cli_matches_pchkm_subcommands() -> None:
    proc = subprocess.run(
        [sys.executable, "pchkm.py", "--help"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    m = re.search(r"\{([a-z0-9_,-]+)\}", proc.stdout)
    assert m, f"Could not parse subcommands from pchkm.py --help:\n{proc.stdout}"
    cmds = [c.strip() for c in m.group(1).split(",") if c.strip()]
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    for cmd in cmds:
        assert f"pchkm.py {cmd}" in readme, f"Command `pchkm.py {cmd}` missing from README.md"
    for dead in ("pchkm.py slice ", "pchkm.py block ", "pchkm.py build "):
        assert dead not in readme, f"Dead CLI command `{dead.strip()}` still present in README.md"


def test_a01_story_driven_duration_does_not_block_or_concern(tmp_path: pathlib.Path) -> None:
    short_ep = _make_ep(tmp_path / "short", word_count=120)
    res_short = check_story(short_ep)
    assert res_short["verdict"] == "APPROVE", f"Short oneshot flagged unexpectedly: {res_short}"
    assert res_short["concerns"] == []
    assert res_short["rejects"] == []
    assert any("A01 guidance" in n for n in res_short["notes"])

    long_ep = _make_ep(tmp_path / "long", word_count=420)
    res_long = check_story(long_ep)
    assert res_long["verdict"] == "APPROVE", f"Long oneshot flagged unexpectedly: {res_long}"
    assert res_long["concerns"] == []
    assert res_long["rejects"] == []
    assert any("A01 guidance" in n for n in res_long["notes"])


def test_defective_em_dash_and_cliche_still_reject(tmp_path: pathlib.Path) -> None:
    bad_ep = _make_ep(tmp_path / "bad", word_count=280, extra_text="Bulu kudukku merinding \u2014 entah mengapa.")
    res_bad = check_story(bad_ep)
    assert res_bad["verdict"] == "REJECT"
    assert any("em dash" in r for r in res_bad["rejects"])
    assert any("klise" in r for r in res_bad["rejects"])
