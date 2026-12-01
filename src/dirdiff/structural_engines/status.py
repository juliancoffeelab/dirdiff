"""`derive_structure` is the one place dirdiff decides item and relation
statuses. It never corrects, filters or invents what the engine reported.
"""

from __future__ import annotations

from dirdiff.structural_engines.base import (
    Analysis,
    Item,
    RelationKind,
    RelationStatus,
    Structure,
    StructureItem,
    StructureItemSide,
    StructureRelation,
)

__all__ = ["derive_structure"]


def derive_structure(
    analysis: Analysis,
    *,
    old_paths: frozenset[str],
    new_paths: frozenset[str],
) -> Structure:
    """A pair's parent is compared after the old parent is mapped through the
    pairing. A relation's identity is its source key, target key and kind, so
    relations of a renamed or moved item stay unchanged.
    """
    old_items = {item.id: item for item in analysis.old_items}
    new_items = {item.id: item for item in analysis.new_items}
    pair_of_old = {pair.old_id: pair for pair in analysis.pairs}
    paired_new = {pair.new_id for pair in analysis.pairs}

    def old_key(item_id: str) -> str:
        pair = pair_of_old.get(item_id)
        return f"new:{pair.new_id}" if pair is not None else f"old:{item_id}"

    def side(item: Item, parent: str | None) -> StructureItemSide:
        return StructureItemSide(
            path=item.path,
            parent=parent,
            ranges=[(r.start, r.end) for r in item.ranges],
        )

    items: dict[str, StructureItem] = {}
    for pair in analysis.pairs:
        old = old_items[pair.old_id]
        new = new_items[pair.new_id]
        assert old.kind == new.kind, (old, new)
        assert old.relations_reported == new.relations_reported, (old, new)
        old_parent = None if old.parent is None else old_key(old.parent)
        new_parent = None if new.parent is None else f"new:{new.parent}"
        renamed = old.name != new.name
        key = f"new:{new.id}"
        items[key] = StructureItem(
            key=key,
            kind=new.kind,
            name=new.name,
            old_name=old.name if renamed else None,
            old=side(old, old_parent),
            new=side(new, new_parent),
            moved=old.path != new.path or old_parent != new_parent,
            renamed=renamed,
            modified=pair.modified,
            labels=sorted(pair.labels),
            relations_reported=new.relations_reported,
            changed_file=old.path in old_paths or new.path in new_paths,
            unfollowed=False,
        )
    for old in analysis.old_items:
        if old.id in pair_of_old:
            continue
        key = f"old:{old.id}"
        parent = None if old.parent is None else old_key(old.parent)
        items[key] = StructureItem(
            key=key,
            kind=old.kind,
            name=old.name,
            old_name=None,
            old=side(old, parent),
            new=None,
            moved=False,
            renamed=False,
            modified=False,
            labels=[],
            relations_reported=old.relations_reported,
            changed_file=old.path in old_paths,
            unfollowed=old.id in analysis.unfollowed_old,
        )
    for new in analysis.new_items:
        if new.id in paired_new:
            continue
        key = f"new:{new.id}"
        parent = None if new.parent is None else f"new:{new.parent}"
        items[key] = StructureItem(
            key=key,
            kind=new.kind,
            name=new.name,
            old_name=None,
            old=None,
            new=side(new, parent),
            moved=False,
            renamed=False,
            modified=False,
            labels=[],
            relations_reported=new.relations_reported,
            changed_file=new.path in new_paths,
            unfollowed=new.id in analysis.unfollowed_new,
        )

    type Identity = tuple[str, str, RelationKind]
    old_relations: set[Identity] = {
        (old_key(r.source), old_key(r.target), r.kind)
        for r in analysis.old_relations
    }
    new_relations: set[Identity] = {
        (f"new:{r.source}", f"new:{r.target}", r.kind)
        for r in analysis.new_relations
    }
    relations: list[StructureRelation] = []
    reached: set[str] = set()
    for identity in sorted(old_relations | new_relations):
        source, target, kind = identity
        if not (items[source].changed_file or items[target].changed_file):
            continue
        status: RelationStatus = (
            "unchanged"
            if identity in old_relations and identity in new_relations
            else "unfollowed"
            if items[source].unfollowed or items[target].unfollowed
            else "removed"
            if identity in old_relations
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
    pending = [key for key, item in items.items() if item.changed_file]
    pending.extend(reached)
    while len(pending) > 0:
        key = pending.pop()
        if key in kept:
            continue
        kept.add(key)
        for item_side in (items[key].old, items[key].new):
            if item_side is not None and item_side.parent is not None:
                pending.append(item_side.parent)
    kept_items = [item for key, item in sorted(items.items()) if key in kept]
    for item in kept_items:
        for item_side in (item.old, item.new):
            if item_side is not None and item_side.parent is not None:
                assert item_side.parent in kept, item
    return Structure(
        kind="structure",
        tool=analysis.provenance.tool,
        version=analysis.provenance.version,
        commands=[list(command) for command in analysis.provenance.commands],
        items=kept_items,
        relations=relations,
    )
