import os
import subprocess
import tempfile
from pathlib import Path
from typing import Literal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from sqlalchemy import Engine

from dirdiff.change_source import GitChangeSource
from dirdiff.db import RepoMarkStore, RoomStore, open_sqlite_engine
from dirdiff.engines import DirdiffError, git_executable
from dirdiff.room_lord import RevisionsCaptureSelection, RoomLord

__all__: list[str] = []

ALEMBIC_INI = Path(__file__).parents[2] / "alembic.ini"

# A generated tree maps a relative POSIX path to a regular file's bytes or a
# symbolic link's target. Every file is mode 100644: the executable bit is
# excluded because a rebuilt side does not know it (the Snapshot does not
# store it, see `Room.write_trees`). Gitlinks (submodules) and LFS pointers
# are excluded for the same reason: a rebuilt side holds no repository
# reference and holds the LFS payload where the commit holds the pointer.
Entry = tuple[Literal["file"], bytes] | tuple[Literal["link"], str]
Tree = dict[str, Entry]

# Multi-line texts sharing most lines, so Git pairs a moved, edited File as a
# rename instead of a delete and an add.
TEXTS = [
    b"".join(b"line %d\n" % number for number in range(12)),
    b"".join(b"line %d\n" % number for number in range(12)) + b"tail\n",
    b"head\n" + b"".join(b"line %d\n" % number for number in range(12)),
    b"other\n",
    b"",
]
CONTENTS = st.one_of(st.sampled_from(TEXTS), st.binary(max_size=16))
# Targets inside the tree, dangling, escaping it and absolute.
TARGETS = st.sampled_from(["a", "b/c", "../a", "missing", "/tmp/dirdiff-x"])
FILE: Literal["file"] = "file"
LINK: Literal["link"] = "link"
ENTRIES: st.SearchStrategy[Entry] = st.one_of(
    st.tuples(st.just(FILE), CONTENTS),
    st.tuples(st.just(LINK), TARGETS),
)


@st.composite
def tree_pairs(
    draw: st.DrawFn, components: tuple[str, ...]
) -> tuple[Tree, Tree]:
    # A small namespace of short paths, so independently drawn entries
    # collide: a file in one tree where the other has a directory, and
    # directories emptied when every entry under them goes.
    paths = st.lists(st.sampled_from(components), min_size=1, max_size=3).map(
        "/".join
    )
    raw_entries = st.lists(st.tuples(paths, ENTRIES), max_size=8)

    def add(tree: Tree, path: str, entry: Entry) -> None:
        # A tree cannot hold a file at a path another entry needs as its
        # directory; the later entry is dropped.
        if any(
            path == known
            or path.startswith(known + "/")
            or known.startswith(path + "/")
            for known in tree
        ):
            return
        tree[path] = entry

    left: Tree = {}
    for path, entry in draw(raw_entries):
        add(left, path, entry)
    right: Tree = {}
    for path, entry in left.items():
        action = draw(
            st.sampled_from(["keep", "modify", "delete", "move", "copy"])
        )
        if action == "keep":
            add(right, path, entry)
        elif action == "modify":
            add(right, path, draw(ENTRIES))
        elif action == "move":
            add(right, draw(paths), entry)
        elif action == "copy":
            add(right, path, entry)
            add(right, draw(paths), entry)
    for path, entry in draw(raw_entries):
        add(right, path, entry)
    return left, right


def read_tree(directory: Path) -> dict[str, Entry | tuple[Literal["dir"]]]:
    found: dict[str, Entry | tuple[Literal["dir"]]] = {}
    for root, directories, files in os.walk(directory):
        for name in [*directories, *files]:
            path = Path(root) / name
            relative = path.relative_to(directory).as_posix()
            if path.is_symlink():
                found[relative] = ("link", os.readlink(path))
            elif path.is_dir():
                found[relative] = ("dir",)
            else:
                found[relative] = ("file", path.read_bytes())
    return found


def commit_trees(repo: Path, trees: dict[str, Tree]) -> dict[str, str]:
    # fast-import writes the commits without a worktree, so a generated tree
    # reaches Git byte for byte whatever this file system can hold.
    stream = bytearray()
    for mark, (branch, tree) in enumerate(trees.items(), start=1):
        stream += b"commit refs/heads/%s\n" % branch.encode()
        stream += b"mark :%d\n" % mark
        stream += b"committer T <t@example.com> 0 +0000\n"
        stream += b"data %d\n%s\n" % (len(branch), branch.encode())
        stream += b"deleteall\n"
        for path, entry in tree.items():
            if entry[0] == "file":
                mode, data = b"100644", entry[1]
            else:
                mode, data = b"120000", entry[1].encode()
            stream += b"M %s inline %s\ndata %d\n%s\n" % (
                mode,
                path.encode(),
                len(data),
                data,
            )
        stream += b"\n"
    # With core.ignorecase, which Git sets on a case-insensitive file system,
    # fast-import keeps one of two paths differing only in case.
    subprocess.run(
        [
            git_executable(),
            "-c",
            "core.ignorecase=false",
            "fast-import",
            "--quiet",
        ],
        cwd=repo,
        input=bytes(stream),
        check=True,
        capture_output=True,
    )
    return {
        branch: subprocess.run(
            [git_executable(), "rev-parse", f"refs/heads/{branch}"],
            cwd=repo,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        for branch in trees
    }


@pytest.fixture(scope="module")
def engine(tmp_path_factory: pytest.TempPathFactory) -> Engine:
    # Migrating takes most of an example's time, so the examples share one
    # database; each has its own repository, mark, Room and store.
    return open_sqlite_engine(
        tmp_path_factory.mktemp("db") / "db.sqlite", ALEMBIC_INI
    )


def git(repo: Path, *args: str) -> None:
    subprocess.run(
        [git_executable(), *args], cwd=repo, check=True, capture_output=True
    )


@pytest.mark.parametrize(
    "layout",
    [
        # Stored left (a commit), rebuilt right.
        "commit-commit",
        # Stored left (a commit), rebuilt right (the worktree, as in Head).
        "commit-worktree",
        # Stored right (a commit), rebuilt left (the index).
        "index-commit",
    ],
)
@given(pair=tree_pairs(("a", "b", "c")))
@settings(max_examples=60, deadline=None)
def test_rebuilt_side_equals_the_other_tree(
    engine: Engine, layout: str, pair: tuple[Tree, Tree]
) -> None:
    left_tree, right_tree = pair
    with tempfile.TemporaryDirectory(prefix="dirdiff-tree-proptest-") as raw:
        tmp = Path(raw)
        repo = tmp / "repo"
        repo.mkdir()
        git(repo, "init", "-q")
        commits = commit_trees(repo, {"left": left_tree, "right": right_tree})
        if layout == "commit-commit":
            left, right = commits["left"], commits["right"]
        elif layout == "commit-worktree":
            git(repo, "read-tree", commits["right"])
            git(repo, "checkout-index", "--all", "--force")
            left, right = commits["left"], "worktree"
        else:
            assert layout == "index-commit"
            git(repo, "read-tree", commits["left"])
            left, right = "index", commits["right"]
        mark = RepoMarkStore(engine).new_mark(path=repo, name="repo")
        room, snapshot_id = RoomLord(
            RoomStore(engine), tmp / "store"
        ).corresponding_room(
            mark_id=mark.id,
            selection=RevisionsCaptureSelection(left, right),
            source=GitChangeSource(
                repo,
                left=left,
                right=right,
                show_untracked=True,
                max_link_target_bytes=1 << 20,
            ),
            left_label="left",
            right_label="right",
        )
        (tmp / "left").mkdir()
        (tmp / "right").mkdir()

        room.write_trees(
            snapshot_id,
            room.snapshot_tree(snapshot_id).map_err(DirdiffError).or_raise(),
            tmp / "left",
            tmp / "right",
        )

        for directory, tree in [
            (tmp / "left", left_tree),
            (tmp / "right", right_tree),
        ]:
            expected: dict[str, Entry | tuple[Literal["dir"]]] = dict(tree)
            for path in tree:
                for parent in Path(path).parents[:-1]:
                    expected[parent.as_posix()] = ("dir",)
            actual = read_tree(directory)
            # No directory is left empty, by removal or otherwise.
            assert [
                path
                for path, entry in actual.items()
                if entry == ("dir",) and not any((directory / path).iterdir())
            ] == []
            assert actual == expected


@given(pair=tree_pairs(("a", "A", "b")))
@settings(max_examples=60, deadline=None)
def test_paths_naming_one_entry_raise(
    engine: Engine, pair: tuple[Tree, Tree]
) -> None:
    left_tree, right_tree = pair
    with tempfile.TemporaryDirectory(prefix="dirdiff-tree-proptest-") as raw:
        tmp = Path(raw)
        (tmp / "probe").touch()
        case_insensitive = (tmp / "PROBE").exists()
        repo = tmp / "repo"
        repo.mkdir()
        git(repo, "init", "-q")
        commits = commit_trees(repo, {"left": left_tree, "right": right_tree})
        mark = RepoMarkStore(engine).new_mark(path=repo, name="repo")
        room, snapshot_id = RoomLord(
            RoomStore(engine), tmp / "store"
        ).corresponding_room(
            mark_id=mark.id,
            selection=RevisionsCaptureSelection(
                commits["left"], commits["right"]
            ),
            source=GitChangeSource(
                repo,
                left=commits["left"],
                right=commits["right"],
                show_untracked=False,
                max_link_target_bytes=1 << 20,
            ),
            left_label="left",
            right_label="right",
        )
        (tmp / "left").mkdir()
        (tmp / "right").mkdir()
        # Two distinct entries of one side, files or directories, that this
        # file system names as one.
        colliding = False
        for tree in (left_tree, right_tree):
            entries = {
                prefix
                for path in tree
                for prefix in [path, *map(str, Path(path).parents[:-1])]
            }
            folded = {entry.casefold() for entry in entries}
            colliding = colliding or (
                case_insensitive and len(folded) < len(entries)
            )

        if colliding:
            with pytest.raises(DirdiffError):
                room.write_trees(
                    snapshot_id,
                    room.snapshot_tree(snapshot_id)
                    .map_err(DirdiffError)
                    .or_raise(),
                    tmp / "left",
                    tmp / "right",
                )
        else:
            room.write_trees(
                snapshot_id,
                room.snapshot_tree(snapshot_id)
                .map_err(DirdiffError)
                .or_raise(),
                tmp / "left",
                tmp / "right",
            )
            for directory, tree in [
                (tmp / "left", left_tree),
                (tmp / "right", right_tree),
            ]:
                assert {
                    path: entry
                    for path, entry in read_tree(directory).items()
                    if entry != ("dir",)
                } == tree


@given(
    stored=tree_pairs(("a", "b", "c")),
    other=tree_pairs(("a", "b", "c")),
)
@settings(max_examples=30, deadline=None)
def test_equal_tree_identities_store_one_tree(
    engine: Engine, stored: tuple[Tree, Tree], other: tuple[Tree, Tree]
) -> None:
    tree, first_right = stored
    _, second_right = other
    with tempfile.TemporaryDirectory(prefix="dirdiff-tree-proptest-") as raw:
        tmp = Path(raw)
        repo = tmp / "repo"
        repo.mkdir()
        git(repo, "init", "-q")
        # Two commits with one tree: distinct commit ids, one tree identity.
        commits = commit_trees(
            repo,
            {
                "base-one": tree,
                "base-two": tree,
                "first": first_right,
                "second": second_right,
            },
        )
        assert commits["base-one"] != commits["base-two"]
        mark = RepoMarkStore(engine).new_mark(path=repo, name="repo")
        lord = RoomLord(RoomStore(engine), tmp / "store")
        captured = []
        for base, right in [("base-one", "first"), ("base-two", "second")]:
            captured.append(
                lord.corresponding_room(
                    mark_id=mark.id,
                    selection=RevisionsCaptureSelection(
                        commits[base], commits[right]
                    ),
                    source=GitChangeSource(
                        repo,
                        left=commits[base],
                        right=commits[right],
                        show_untracked=False,
                        max_link_target_bytes=1 << 20,
                    ),
                    left_label=base,
                    right_label=right,
                )
            )
            assert len(list((tmp / "store" / "trees").iterdir())) == 1

        for index, ((room, snapshot_id), right_tree) in enumerate(
            zip(captured, [first_right, second_right], strict=True)
        ):
            (tmp / f"left-{index}").mkdir()
            (tmp / f"right-{index}").mkdir()
            room.write_trees(
                snapshot_id,
                room.snapshot_tree(snapshot_id)
                .map_err(DirdiffError)
                .or_raise(),
                tmp / f"left-{index}",
                tmp / f"right-{index}",
            )
            for directory, expected in [
                (tmp / f"left-{index}", tree),
                (tmp / f"right-{index}", right_tree),
            ]:
                assert {
                    path: entry
                    for path, entry in read_tree(directory).items()
                    if entry != ("dir",)
                } == expected
