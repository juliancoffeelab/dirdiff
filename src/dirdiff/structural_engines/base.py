"""An engine only reads both trees, and returns a complete `Structure` or
raises: there are no partial results.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal, Protocol, Self

from pydantic import BaseModel, ConfigDict, model_validator

__all__ = [
    "ItemLabel",
    "RelationKind",
    "RelationStatus",
    "SemStructureEngineConfig",
    "Structure",
    "StructureEngineConfig",
    "StructureEngineProtocol",
    "StructureItem",
    "StructureItemSide",
    "StructureRelation",
    "StructureUnavailable",
]


class SemStructureEngineConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    engine: Literal["sem"]
    hide_cosmetic: bool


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


class _StructureModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class StructureItemSide(_StructureModel):
    """`parent` is always a key in `Structure.items`. `ranges` are 1-based and
    inclusive; `end == start - 1` is an empty span placed before line `start`:
    engines report those for some entities (JSON keys sharing a line with
    their parent). An entity has exactly one range; a File's free-code item has
    one per chunk the engine reported on this side, possibly none.
    """

    path: str
    parent: str | None
    ranges: list[tuple[int, int]]


class StructureItem(_StructureModel):
    """`moved` means the File path or parent differs, `modified` that the engine
    says its source changed; they and `renamed` are independent. An
    `unfollowed` item is one side of an item the engine gives no pairing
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
    unfollowed: bool

    @model_validator(mode="after")
    def _check(self) -> Self:
        assert self.old is not None or self.new is not None, self
        both = self.old is not None and self.new is not None
        assert both or not (self.moved or self.renamed or self.modified), self
        assert both or len(self.labels) == 0, self
        assert (self.old_name is not None) == self.renamed, self
        assert not (both and self.unfollowed), self
        for side in (self.old, self.new):
            if side is not None:
                for start, end in side.ranges:
                    assert start >= 1 and end >= start - 1, self
        return self


class StructureRelation(_StructureModel):
    source: str
    target: str
    kind: RelationKind
    status: RelationStatus


class Structure(_StructureModel):
    """`items` are the items whose status shows a change, the far items a
    relation from one reaches, and the ancestors of both; `relations` are
    every relation with a changed end, unchanged ones included.
    """

    kind: Literal["structure"]
    items: list[StructureItem]
    relations: list[StructureRelation]

    @model_validator(mode="after")
    def _check(self) -> Self:
        keys = {item.key for item in self.items}
        assert len(keys) == len(self.items), "duplicate item key"
        for item in self.items:
            for side in (item.old, item.new):
                if side is not None and side.parent is not None:
                    assert side.parent in keys, item
        for relation in self.relations:
            assert relation.source in keys, relation
            assert relation.target in keys, relation
        return self


class StructureUnavailable(_StructureModel):
    kind: Literal["unavailable"]
    reason: str


class StructureEngineProtocol(Protocol):
    def analyse(self, old: Path, new: Path) -> Structure:
        """Compare two immutable trees, each a complete side of one Snapshot.
        Raises `DirdiffError` with a message fit to show a person.
        """
        ...
