"""sem diffs commits, so each call commits both trees into a private
repository in a temporary directory, isolated from the user's git and sem
configuration. The sem quirks it relies on are stated where each is met.

Output this module cannot read faithfully raises `DirdiffError`; it is never
corrected.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Literal, NotRequired, TypedDict

from pydantic import TypeAdapter, ValidationError

from dirdiff.engines import DirdiffError, git_executable
from dirdiff.structural_engines.base import (
    Analysis,
    Item,
    ItemLabel,
    LineRange,
    Pair,
    Provenance,
    Relation,
    RelationKind,
)

__all__ = ["sem_analyze"]

# `--no-default-excludes` stops sem's own excludes from hiding Files.
_GRAPH_ARGS = ("graph", ".", "--json", "--no-cache", "--no-default-excludes")
_DIFF_ARGS = ("diff", "HEAD~1..HEAD", "--json")


class _SemEntity(TypedDict):
    id: str
    name: str
    entityType: str
    filePath: str
    parentId: NotRequired[str]
    startLine: int
    endLine: int


class _SemEdge(TypedDict):
    fromEntity: str
    toEntity: str
    refType: str


class _SemGraph(TypedDict):
    entities: list[_SemEntity]
    edges: list[_SemEdge]


class _SemChange(TypedDict):
    """Line fields of the side a change type lacks are null;
    `structuralChange` is null when sem makes no judgement.
    """

    entityId: str
    changeType: Literal[
        "added", "deleted", "modified", "renamed", "moved", "reordered"
    ]
    entityType: str
    entityName: str
    oldEntityName: str | None
    filePath: str
    oldFilePath: str | None
    startLine: int | None
    endLine: int | None
    oldStartLine: int | None
    oldEndLine: int | None
    structuralChange: bool | None


class _SemDiff(TypedDict):
    changes: list[_SemChange]


# Unknown keys (`stats`, `summary`, contents, ...) are ignored.
_GRAPH = TypeAdapter(_SemGraph)
_DIFF = TypeAdapter(_SemDiff)


def sem_analyze(old: Path, new: Path) -> Analysis:
    """Raises `DirdiffError` with a message fit to show a person."""
    sem = shutil.which("sem")
    if sem is None:
        raise DirdiffError("sem is not installed: no `sem` executable on PATH")

    with tempfile.TemporaryDirectory(prefix="dirdiff-sem-") as raw:
        scratch = Path(raw)
        repo = scratch / "repo"
        repo.mkdir()
        (scratch / "xdg").mkdir()
        (scratch / "home").mkdir()
        env = {
            "PATH": os.environ["PATH"],
            "HOME": str(scratch / "home"),
            "XDG_CONFIG_HOME": str(scratch / "xdg"),
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "SEM_CLOUD": "0",
        }

        def run(argv: list[str]) -> str:
            done = subprocess.run(
                argv,
                cwd=repo,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            if done.returncode != 0:
                raise DirdiffError(
                    f"`{' '.join(argv)}` failed ({done.returncode}): "
                    f"{done.stderr.strip()}"
                )
            return done.stdout

        def commit(tree: Path, message: str) -> None:
            """Ignored paths are committed too, so the commit is exactly
            `tree`.
            """
            for entry in repo.iterdir():
                if entry.name == ".git":
                    continue
                if entry.is_dir() and not entry.is_symlink():
                    shutil.rmtree(entry)
                else:
                    entry.unlink()
            shutil.copytree(tree, repo, symlinks=True, dirs_exist_ok=True)
            git = [
                git_executable(),
                "-c",
                "user.name=dirdiff",
                "-c",
                "user.email=dirdiff@localhost",
                "-c",
                "commit.gpgsign=false",
            ]
            run([*git, "add", "-A", "-f"])
            run([*git, "commit", "-q", "--allow-empty", "-m", message])

        def graph() -> _SemGraph:
            output = run([sem, *_GRAPH_ARGS])
            try:
                return _GRAPH.validate_json(output)
            except ValidationError as error:
                raise DirdiffError(
                    f"unreadable sem graph output: {error}"
                ) from error

        version = run([sem, "--version"]).strip().removeprefix("sem ")
        run([git_executable(), "init", "-q"])
        commit(old, "old")
        old_graph = graph()
        commit(new, "new")
        new_graph = graph()
        try:
            diff = _DIFF.validate_json(run([sem, *_DIFF_ARGS]))
        except ValidationError as error:
            raise DirdiffError(
                f"unreadable sem diff output: {error}"
            ) from error

    def graph_items(graph: _SemGraph) -> dict[str, Item]:
        items: dict[str, Item] = {}
        for entity in graph["entities"]:
            if entity["id"] in items:
                raise DirdiffError(f"sem graph reports {entity['id']!r} twice")
            if not (
                entity["startLine"] >= 1
                and entity["endLine"] >= entity["startLine"] - 1
            ):
                raise DirdiffError(
                    f"sem graph reports lines {entity['startLine']}-{entity['endLine']}"
                    f" for {entity['id']!r}"
                )
            items[entity["id"]] = Item(
                id=entity["id"],
                path=entity["filePath"],
                name=entity["name"],
                kind=entity["entityType"],
                parent=entity.get("parentId"),
                ranges=(LineRange(entity["startLine"], entity["endLine"]),),
                relations_reported=True,
            )
        for item in items.values():
            if item.parent is not None and item.parent not in items:
                raise DirdiffError(
                    f"sem graph parent of {item.id!r} is missing"
                )
        return items

    def graph_relations(
        graph: _SemGraph, items: dict[str, Item]
    ) -> tuple[Relation, ...]:
        relations: list[Relation] = []
        for edge in graph["edges"]:
            kind: RelationKind = edge["refType"]
            if kind == "":
                raise DirdiffError("sem graph reports an edge without a kind")
            if edge["fromEntity"] not in items or edge["toEntity"] not in items:
                raise DirdiffError(
                    f"sem graph edge {edge['fromEntity']!r} -> {edge['toEntity']!r}"
                    " names a missing entity"
                )
            relations.append(
                Relation(edge["fromEntity"], edge["toEntity"], kind)
            )
        return tuple(relations)

    old_items = graph_items(old_graph)
    new_items = graph_items(new_graph)
    old_relations = graph_relations(old_graph, old_items)
    new_relations = graph_relations(new_graph, new_items)

    # `sem graph` leaves out Files the tree's own `.gitignore` names although
    # they are committed, while `sem diff` still reports changes in them.
    # Those changes are left out here, so such a File shows no items. A
    # deleted entity's `entityId` is its old id; every other change's is the
    # new id.
    entity_changes = [
        change
        for change in diff["changes"]
        if change["entityType"] != "orphan"
        and change["entityId"]
        in (old_items if change["changeType"] == "deleted" else new_items)
    ]

    # Reported changes. A change names its entity by `entityId`; the old
    # entity of a change with both sides is found by old path, old name and
    # old line range. A null `oldFilePath` or `oldEntityName` means the same
    # as the new one: sem sets an old path only for a renamed File.
    pairs: list[Pair] = []
    claimed_old: set[str] = set()
    claimed_new: set[str] = set()

    def claim(old_id: str | None, new_id: str | None) -> None:
        for item_id, claimed in ((old_id, claimed_old), (new_id, claimed_new)):
            if item_id is None:
                continue
            if item_id in claimed:
                raise DirdiffError(f"sem diff reports {item_id!r} twice")
            claimed.add(item_id)

    for change in entity_changes:
        match change["changeType"]:
            case "added":
                claim(None, change["entityId"])
            case "deleted":
                claim(change["entityId"], None)
            case "modified" | "renamed" | "moved" | "reordered":
                path = (
                    change["oldFilePath"]
                    if change["oldFilePath"] is not None
                    else change["filePath"]
                )
                name = (
                    change["oldEntityName"]
                    if change["oldEntityName"] is not None
                    else change["entityName"]
                )
                span = (change["oldStartLine"], change["oldEndLine"])
                found = [
                    item.id
                    for item in old_items.values()
                    if item.path == path
                    and item.name == name
                    and (item.ranges[0].start, item.ranges[0].end) == span
                ]
                if len(found) != 1:
                    raise DirdiffError(
                        f"sem diff {change['changeType']} {change['entityId']!r}:"
                        f" {len(found)} old entities named {name!r} at"
                        f" {path}:{span[0]}-{span[1]}"
                    )
                old_id = found[0]
                claim(old_id, change["entityId"])
                structural = change["structuralChange"]
                # sem judges a renamed entity's own name change as
                # non-structural, so for any pair whose name differs only a
                # structural change is a modification, and it is never
                # cosmetic. A moved entity has a judgement exactly when its
                # source changed.
                renamed = name != change["entityName"]
                labels: set[ItemLabel] = set()
                match change["changeType"]:
                    case "reordered":
                        modified = False
                        labels.add("reordered")
                    case _ if renamed:
                        modified = structural is True
                    case "modified":
                        modified = True
                    case "moved" | "renamed":
                        modified = structural is not None
                if modified and not renamed and structural is False:
                    labels.add("cosmetic")
                pairs.append(
                    Pair(
                        old_id=old_id,
                        new_id=change["entityId"],
                        modified=modified,
                        labels=frozenset(labels),
                    )
                )

    # `sem diff` lists only changes, so an id on both sides that no change
    # claimed is one unchanged item. sem quirk: it gives same-named items in
    # one File line-disambiguated ids (`f@L3`; as its
    # `is_line_disambiguated_id`, the text after the last `@L` starts with an
    # ASCII digit), so one id may name different items once lines shift, and
    # sem matches such an item without reporting it when it found no change.
    # Its output gives no pairing for an unclaimed one: it is unfollowed.
    def line_disambiguated(item_id: str) -> bool:
        _, at, suffix = item_id.rpartition("@L")
        return at != "" and suffix[:1] in tuple("0123456789")

    unfollowed_old = frozenset(
        item_id
        for item_id in old_items
        if item_id not in claimed_old and line_disambiguated(item_id)
    )
    unfollowed_new = frozenset(
        item_id
        for item_id in new_items
        if item_id not in claimed_new and line_disambiguated(item_id)
    )
    for item_id in old_items:
        if (
            item_id not in claimed_old
            and item_id not in unfollowed_old
            and item_id in new_items
            and item_id not in claimed_new
        ):
            pairs.append(
                Pair(
                    old_id=item_id,
                    new_id=item_id,
                    modified=False,
                    labels=frozenset(),
                )
            )

    # Free code: `orphan` changes, code outside any entity, become their
    # File's free-code item, which sem never relates to anything. An orphan's
    # change type does not say which sides hold the File (code moved into a
    # new File is reported `modified`), so the written trees are asked.
    free: dict[tuple[str | None, str | None], list[_SemChange]] = {}
    for change in [c for c in diff["changes"] if c["entityType"] == "orphan"]:
        new_path = change["filePath"]
        if change["oldFilePath"] is None:
            old_path = new_path if (old / new_path).is_file() else None
        else:
            old_path = (
                change["oldFilePath"]
                if (old / change["oldFilePath"]).is_file()
                else None
            )
        key = (old_path, new_path if (new / new_path).is_file() else None)
        if key == (None, None):
            raise DirdiffError(
                f"sem reports free code in {new_path!r}, absent on both sides"
            )
        free.setdefault(key, []).append(change)
    for side in (0, 1):
        paths = [key[side] for key in free if key[side] is not None]
        if len(set(paths)) != len(paths):
            raise DirdiffError(
                "sem reports free code of one File under two pairings"
            )
    for (old_free, new_free), changes in free.items():
        for items, free_path, ranges in (
            (
                old_items,
                old_free,
                [
                    (c["oldStartLine"], c["oldEndLine"])
                    for c in changes
                    if c["changeType"] in ("deleted", "modified")
                ],
            ),
            (
                new_items,
                new_free,
                [
                    (c["startLine"], c["endLine"])
                    for c in changes
                    if c["changeType"] in ("added", "modified")
                ],
            ),
        ):
            if free_path is None:
                continue
            item_id = f"{free_path}::free-code"
            if item_id in items:
                raise DirdiffError(f"sem graph already has {item_id!r}")
            line_ranges: list[LineRange] = []
            for start, end in ranges:
                if start is None or end is None or not end >= start - 1 >= 0:
                    raise DirdiffError(
                        f"sem orphan in {free_path!r} has lines {start}-{end}"
                    )
                line_ranges.append(LineRange(start, end))
            items[item_id] = Item(
                id=item_id,
                path=free_path,
                name="free code",
                kind="free-code",
                parent=None,
                ranges=tuple(line_ranges),
                relations_reported=False,
            )
        if old_free is not None and new_free is not None:
            cosmetic = all(c["structuralChange"] is False for c in changes)
            pairs.append(
                Pair(
                    old_id=f"{old_free}::free-code",
                    new_id=f"{new_free}::free-code",
                    modified=True,
                    labels=frozenset({"cosmetic"} if cosmetic else ()),
                )
            )

    return Analysis(
        old_items=tuple(old_items.values()),
        new_items=tuple(new_items.values()),
        old_relations=old_relations,
        new_relations=new_relations,
        pairs=tuple(pairs),
        unfollowed_old=unfollowed_old,
        unfollowed_new=unfollowed_new,
        provenance=Provenance(
            tool="sem",
            version=version,
            commands=(("sem", *_GRAPH_ARGS), ("sem", *_DIFF_ARGS)),
        ),
    )
