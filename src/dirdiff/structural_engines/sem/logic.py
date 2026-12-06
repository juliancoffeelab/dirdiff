"""Reads sem's output into a `Structure`. The sem quirks it relies on are
stated where each is met.

Output this module cannot read faithfully raises `DirdiffError`; it is never
corrected.
"""

from __future__ import annotations

import pickle
import zlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dirdiff.engines import DirdiffError
from dirdiff.structural_engines.base import (
    ItemLabel,
    RelationKind,
    RelationStatus,
    Structure,
    StructureItem,
    StructureItemSide,
    StructureRelation,
)
from dirdiff.structural_engines.sem._logic.driver import (
    SemChange,
    SemGraph,
    SemOutput,
    run_sem,
)

__all__ = ["SemStructureEngine"]
__for_test__ = [
    "sem_analyze",
]


@dataclass(frozen=True, slots=True)
class SemStructureEngine:
    hide_cosmetic: bool

    def analyse(self, old: Path, new: Path) -> Structure:
        return sem_analyze(old, new, hide_cosmetic=self.hide_cosmetic)


# Keyed by the tree paths: a structural engine is given immutable trees, so a
# path names one tree for as long as it exists. A failure is not cached. sem's
# output is cached rather than the record so that every `hide_cosmetic` reads
# one run.
@lru_cache(maxsize=10)
def _compressed_sem_output(old: Path, new: Path) -> bytes:
    return zlib.compress(pickle.dumps(run_sem(old, new)))


@dataclass(frozen=True, slots=True)
class _Item:
    """An engine entity has exactly one range; a File's free-code item has one
    per chunk sem reported on this side, possibly none.
    """

    id: str
    path: str
    name: str
    kind: str
    parent: str | None
    ranges: tuple[tuple[int, int], ...]


@dataclass(frozen=True, slots=True)
class _Pair:
    old_id: str
    new_id: str
    modified: bool
    labels: frozenset[ItemLabel]


type _Relation = tuple[str, str, RelationKind]


def sem_analyze(old: Path, new: Path, *, hide_cosmetic: bool) -> Structure:
    """Raises `DirdiffError` with a message fit to show a person.

    The record keeps every item whose status shows a change, the far items a
    relation from one reaches, and the ancestors of both. A pair's parent is
    compared after the old parent is mapped through the pairing. A relation's
    identity is its source key, target key and kind, so relations of a renamed
    or moved item stay unchanged.
    """
    output = pickle.loads(zlib.decompress(_compressed_sem_output(old, new)))
    assert isinstance(output, SemOutput), output

    def graph_items(graph: SemGraph) -> dict[str, _Item]:
        items: dict[str, _Item] = {}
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
            items[entity["id"]] = _Item(
                id=entity["id"],
                path=entity["filePath"],
                name=entity["name"],
                kind=entity["entityType"],
                parent=entity.get("parentId"),
                ranges=((entity["startLine"], entity["endLine"]),),
            )
        for item in items.values():
            if item.parent is not None and item.parent not in items:
                raise DirdiffError(
                    f"sem graph parent of {item.id!r} is missing"
                )
        return items

    def graph_relations(
        graph: SemGraph, items: dict[str, _Item]
    ) -> list[_Relation]:
        relations: list[_Relation] = []
        for edge in graph["edges"]:
            kind: RelationKind = edge["refType"]
            if kind == "":
                raise DirdiffError("sem graph reports an edge without a kind")
            if edge["fromEntity"] not in items or edge["toEntity"] not in items:
                raise DirdiffError(
                    f"sem graph edge {edge['fromEntity']!r} -> {edge['toEntity']!r}"
                    " names a missing entity"
                )
            relations.append((edge["fromEntity"], edge["toEntity"], kind))
        return relations

    old_items = graph_items(output.old_graph)
    new_items = graph_items(output.new_graph)
    old_relations = graph_relations(output.old_graph, old_items)
    new_relations = graph_relations(output.new_graph, new_items)

    # `sem graph` leaves out Files the tree's own `.gitignore` names although
    # they are committed, while `sem diff` still reports changes in them.
    # Those changes are left out here, so such a File shows no items. A
    # deleted entity's `entityId` is its old id; every other change's is the
    # new id.
    entity_changes = [
        change
        for change in output.changes
        if change["entityType"] != "orphan"
        and change["entityId"]
        in (old_items if change["changeType"] == "deleted" else new_items)
    ]

    # Reported changes. A change names its entity by `entityId`; the old
    # entity of a change with both sides is found by old path, old name and
    # old line range. A null `oldFilePath` or `oldEntityName` means the same
    # as the new one: sem sets an old path only for a renamed File.
    pairs: list[_Pair] = []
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
                    and item.ranges[0] == span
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
                    _Pair(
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
                _Pair(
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
    free: dict[tuple[str | None, str | None], list[SemChange]] = {}
    for change in [c for c in output.changes if c["entityType"] == "orphan"]:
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
    for index in (0, 1):
        paths = [key[index] for key in free if key[index] is not None]
        if len(set(paths)) != len(paths):
            raise DirdiffError(
                "sem reports free code of one File under two pairings"
            )
    for (old_free, new_free), changes in free.items():
        for side_items, free_path, ranges in (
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
            if item_id in side_items:
                raise DirdiffError(f"sem graph already has {item_id!r}")
            line_ranges: list[tuple[int, int]] = []
            for start, end in ranges:
                if start is None or end is None or not end >= start - 1 >= 0:
                    raise DirdiffError(
                        f"sem orphan in {free_path!r} has lines {start}-{end}"
                    )
                line_ranges.append((start, end))
            side_items[item_id] = _Item(
                id=item_id,
                path=free_path,
                name="free code",
                kind="free-code",
                parent=None,
                ranges=tuple(line_ranges),
            )
        if old_free is not None and new_free is not None:
            cosmetic = all(c["structuralChange"] is False for c in changes)
            pairs.append(
                _Pair(
                    old_id=f"{old_free}::free-code",
                    new_id=f"{new_free}::free-code",
                    modified=True,
                    labels=frozenset({"cosmetic"} if cosmetic else ()),
                )
            )

    if hide_cosmetic:
        # dirdiff's filter, not a sem option: a change sem judged
        # non-structural is no change at all.
        pairs = [
            _Pair(
                old_id=pair.old_id,
                new_id=pair.new_id,
                modified=False,
                labels=pair.labels - {"cosmetic"},
            )
            if "cosmetic" in pair.labels
            else pair
            for pair in pairs
        ]

    pair_of_old = {pair.old_id: pair for pair in pairs}
    paired_new = {pair.new_id for pair in pairs}

    def old_key(item_id: str) -> str:
        pair = pair_of_old.get(item_id)
        return f"new:{pair.new_id}" if pair is not None else f"old:{item_id}"

    def side(item: _Item, parent: str | None) -> StructureItemSide:
        return StructureItemSide(
            path=item.path, parent=parent, ranges=list(item.ranges)
        )

    items: dict[str, StructureItem] = {}
    for pair in pairs:
        old_item = old_items[pair.old_id]
        new_item = new_items[pair.new_id]
        old_parent = (
            None if old_item.parent is None else old_key(old_item.parent)
        )
        new_parent = (
            None if new_item.parent is None else f"new:{new_item.parent}"
        )
        renamed = old_item.name != new_item.name
        item_key = f"new:{new_item.id}"
        items[item_key] = StructureItem(
            key=item_key,
            # sem can report a different kind on each side of one paired item
            # (a method rewritten as a function); the new side's is shown.
            #
            # TODO: figure out a better way to report that later
            kind=new_item.kind,
            name=new_item.name,
            old_name=old_item.name if renamed else None,
            old=side(old_item, old_parent),
            new=side(new_item, new_parent),
            moved=old_item.path != new_item.path or old_parent != new_parent,
            renamed=renamed,
            modified=pair.modified,
            labels=sorted(pair.labels),
            unfollowed=False,
        )
    for old_item in old_items.values():
        if old_item.id in pair_of_old:
            continue
        item_key = f"old:{old_item.id}"
        parent = None if old_item.parent is None else old_key(old_item.parent)
        items[item_key] = StructureItem(
            key=item_key,
            kind=old_item.kind,
            name=old_item.name,
            old_name=None,
            old=side(old_item, parent),
            new=None,
            moved=False,
            renamed=False,
            modified=False,
            labels=[],
            unfollowed=old_item.id in unfollowed_old,
        )
    for new_item in new_items.values():
        if new_item.id in paired_new:
            continue
        item_key = f"new:{new_item.id}"
        parent = None if new_item.parent is None else f"new:{new_item.parent}"
        items[item_key] = StructureItem(
            key=item_key,
            kind=new_item.kind,
            name=new_item.name,
            old_name=None,
            old=None,
            new=side(new_item, parent),
            moved=False,
            renamed=False,
            modified=False,
            labels=[],
            unfollowed=new_item.id in unfollowed_new,
        )
    changed = {
        item_key
        for item_key, item in items.items()
        if ((item.old is None or item.new is None) and not item.unfollowed)
        or item.moved
        or item.renamed
        or item.modified
        or len(item.labels) > 0
    }

    old_identities: set[_Relation] = {
        (old_key(source), old_key(target), kind)
        for source, target, kind in old_relations
    }
    new_identities: set[_Relation] = {
        (f"new:{source}", f"new:{target}", kind)
        for source, target, kind in new_relations
    }
    relations: list[StructureRelation] = []
    reached: set[str] = set()
    for identity in sorted(old_identities | new_identities):
        source, target, kind = identity
        if source not in changed and target not in changed:
            continue
        status: RelationStatus = (
            "unchanged"
            if identity in old_identities and identity in new_identities
            else "unfollowed"
            if items[source].unfollowed or items[target].unfollowed
            else "removed"
            if identity in old_identities
            else "added"
        )
        relations.append(
            StructureRelation(
                source=source, target=target, kind=kind, status=status
            )
        )
        reached.update((source, target))

    # Every kept item's ancestors on both sides are kept too, so a kept
    # `parent` always names a kept item.
    kept: set[str] = set()
    pending = [*changed, *reached]
    while len(pending) > 0:
        item_key = pending.pop()
        if item_key in kept:
            continue
        kept.add(item_key)
        for item_side in (items[item_key].old, items[item_key].new):
            if item_side is not None and item_side.parent is not None:
                pending.append(item_side.parent)
    return Structure(
        kind="structure",
        items=[
            item for item_key, item in sorted(items.items()) if item_key in kept
        ],
        relations=relations,
    )
