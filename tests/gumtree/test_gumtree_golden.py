from pathlib import Path

import pytest
from helpers import GoldenJsonSnapshotExtension, tool_json
from syrupy.assertion import SnapshotAssertion

from dirdiff.engines.gumtree.logic import build_gumtree_rows_from_json

PRESETS_ROOT = Path(__file__).parents[1] / "presets" / "gumtree"
GOLDEN_ROOT = Path(__file__).parents[1] / "golden" / "gumtree"
BROKEN_PRESET_GROUPS: set[str] = {
    "borked",
}


class GumTreeGoldenSnapshotExtension(GoldenJsonSnapshotExtension):
    preset_root = PRESETS_ROOT
    golden_root = GOLDEN_ROOT
    snapshot_function_name = "test_gumtree_preset_rows_match_golden"


@pytest.fixture
def snapshot_json(snapshot: SnapshotAssertion) -> SnapshotAssertion:
    return snapshot.with_defaults(
        extension_class=GumTreeGoldenSnapshotExtension
    )


@pytest.mark.parametrize(
    "preset_dir",
    [
        path
        for path in sorted(PRESETS_ROOT.glob("*/*"))
        if path.is_dir()
        and path.relative_to(PRESETS_ROOT).parts[0] not in BROKEN_PRESET_GROUPS
    ],
    ids=str,
)
def test_gumtree_preset_rows_match_golden(
    preset_dir: Path,
    snapshot_json: SnapshotAssertion,
) -> None:
    old_files = sorted(preset_dir.glob("old.*"))
    new_files = sorted(preset_dir.glob("new.*"))
    assert len(old_files) == 1, preset_dir
    assert len(new_files) == 1, preset_dir
    old_path = old_files[0]
    new_path = new_files[0]
    old_text = old_path.read_bytes().decode("utf-8")
    new_text = new_path.read_bytes().decode("utf-8")

    diff_json = tool_json(
        "gumtree",
        f"presets/{preset_dir.relative_to(PRESETS_ROOT).as_posix()}",
        left=old_path,
        right=new_path,
    )
    rows = build_gumtree_rows_from_json(
        diff_json=diff_json,
        left_text=old_text,
        right_text=new_text,
        left_path_hint=old_path.name,
        right_path_hint=new_path.name,
    )

    assert (
        snapshot_json(name=preset_dir.relative_to(PRESETS_ROOT).as_posix())
        == rows
    )
