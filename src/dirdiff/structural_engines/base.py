"""An engine only reads both trees, and returns a complete `Analysis` or
raises: there are no partial results.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, model_validator

__all__ = [
    "Analysis",
    "Item",
    "ItemLabel",
    "LineRange",
    "Pair",
    "Provenance",
    "Relation",
    "RelationKind",
    "RelationStatus",
    "SemStructureEngineConfig",
    "Structure",
    "StructureEngineConfig",
    "StructureItem",
    "StructureItemSide",
    "StructureRelation",
    "StructureUnavailable",
]


class SemStructureEngineConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    engine: Literal["sem"]


type StructureEngineConfig = SemStructureEngineConfig


type RelationKind = str
"""sem reports `calls`, `typeref` and `imports` (a re-export naming the
target); labels pass through unmapped.
"""

type ItemLabel = Literal["cosmetic", "reordered"]
"""`cosmetic` marks a change the engine judged non-structural (formatting,
comments) and never marks a rename. `reordered` marks a pair whose only
reported change is its position among its siblings.
"""

type RelationStatus = Literal["added", "removed", "unchanged", "unfollowed"]
"""Decided after old item ids are mapped through the pairing. A relation with
an unfollowed end is `unfollowed`: whether it changed is unknown.
"""


@dataclass(frozen=True)
class LineRange:
    """1-based and inclusive. `end == start - 1` is an empty span placed before
    line `start`: engines report those for some entities (JSON keys sharing a
    line with their parent).
    """

    start: int
    end: int

    def __post_init__(self) -> None:
        assert self.start >= 1, self
        assert self.end >= self.start - 1, self


@dataclass(frozen=True)
class Item:
    """An engine entity has exactly one range; a File's free-code item has one
    per chunk the engine reported on this side, possibly none.
    `relations_reported` is False for items the engine never relates to
    anything, so their lack of relations says nothing.
    """

    id: str
    path: str
    name: str
    kind: str
    parent: str | None
    ranges: tuple[LineRange, ...]
    relations_reported: bool


@dataclass(frozen=True)
class Relation:
    source: str
    target: str
    kind: RelationKind

    def __post_init__(self) -> None:
        assert self.kind != "", self


@dataclass(frozen=True)
class Pair:
    old_id: str
    new_id: str
    modified: bool
    labels: frozenset[ItemLabel]


@dataclass(frozen=True)
class Provenance:
    tool: str
    version: str
    commands: tuple[tuple[str, ...], ...]


@dataclass(frozen=True)
class Analysis:
    """The pairing is complete: an item absent from `pairs` exists on its side
    only, unless it is unfollowed: the engine's output gives no pairing for it,
    so whether and to what it corresponds is unknown.
    """

    old_items: tuple[Item, ...]
    new_items: tuple[Item, ...]
    old_relations: tuple[Relation, ...]
    new_relations: tuple[Relation, ...]
    pairs: tuple[Pair, ...]
    unfollowed_old: frozenset[str]
    unfollowed_new: frozenset[str]
    provenance: Provenance

    def __post_init__(self) -> None:
        for items, relations in (
            (self.old_items, self.old_relations),
            (self.new_items, self.new_relations),
        ):
            ids = {item.id for item in items}
            assert len(ids) == len(items), "duplicate item id on one side"
            for item in items:
                assert item.parent is None or item.parent in ids, item
            for relation in relations:
                assert relation.source in ids, relation
                assert relation.target in ids, relation
        old_ids = {item.id for item in self.old_items}
        new_ids = {item.id for item in self.new_items}
        paired_old = [pair.old_id for pair in self.pairs]
        paired_new = [pair.new_id for pair in self.pairs]
        assert len(set(paired_old)) == len(paired_old), "old item paired twice"
        assert len(set(paired_new)) == len(paired_new), "new item paired twice"
        assert set(paired_old) <= old_ids, "pair names a missing old item"
        assert set(paired_new) <= new_ids, "pair names a missing new item"
        assert self.unfollowed_old <= old_ids - set(paired_old), (
            "unfollowed old item is missing or paired"
        )
        assert self.unfollowed_new <= new_ids - set(paired_new), (
            "unfollowed new item is missing or paired"
        )


class _StructureModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class StructureItemSide(_StructureModel):
    """`parent` is always a key in `Structure.items`; `ranges` are as in
    `LineRange`.
    """

    path: str
    parent: str | None
    ranges: list[tuple[int, int]]


class StructureItem(_StructureModel):
    """`moved` means the File path or parent differs, `modified` that the engine
    says its source changed; they and `renamed` are independent. `changed_file`
    is False for a far item: one in a File the Snapshot does not change,
    present only because a relation reaches it or it encloses such an item.
    An `unfollowed` item is one side of an item the engine gives no pairing
    for; nothing about its change is known.
    """

    key: str
    kind: str
    name: str
    old_name: str | None
    old: StructureItemSide | None
    new: StructureItemSide | None
    moved: bool
    renamed: bool
    modified: bool
    labels: list[ItemLabel]
    relations_reported: bool
    changed_file: bool
    unfollowed: bool

    @model_validator(mode="after")
    def _check(self) -> Self:
        assert self.old is not None or self.new is not None, self
        both = self.old is not None and self.new is not None
        assert both or not (self.moved or self.renamed or self.modified), self
        assert both or len(self.labels) == 0, self
        assert (self.old_name is not None) == self.renamed, self
        assert not (both and self.unfollowed), self
        assert self.changed_file or both or self.unfollowed, (
            "a far item is unchanged"
        )
        return self


class StructureRelation(_StructureModel):
    source: str
    target: str
    kind: RelationKind
    status: RelationStatus


class Structure(_StructureModel):
    """`items` are every item of a changed File plus far items and their
    ancestors; `relations` are every relation with at least one end in a
    changed File, unchanged ones included.
    """

    kind: Literal["structure"]
    tool: str
    version: str
    commands: list[list[str]]
    items: list[StructureItem]
    relations: list[StructureRelation]

    @model_validator(mode="after")
    def _check(self) -> Self:
        keys = {item.key for item in self.items}
        assert len(keys) == len(self.items), "duplicate item key"
        for relation in self.relations:
            assert relation.source in keys, relation
            assert relation.target in keys, relation
        return self


class StructureUnavailable(_StructureModel):
    kind: Literal["unavailable"]
    reason: str
