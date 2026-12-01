from dirdiff.structural_engines import (
    Analysis,
    Item,
    LineRange,
    Pair,
    Provenance,
    Relation,
    derive_structure,
)

__all__: list[str] = []

PROVENANCE = Provenance(tool="t", version="1", commands=(("t", "x"),))


def test_rename_keeps_relations_unchanged_and_child_of_renamed_parent_unmoved() -> (
    None
):
    analysis = Analysis(
        old_items=(
            Item(
                "a.py::A", "a.py", "A", "class", None, (LineRange(1, 4),), True
            ),
            Item(
                "a.py::A::m",
                "a.py",
                "m",
                "function",
                "a.py::A",
                (LineRange(2, 3),),
                True,
            ),
            Item(
                "a.py::main",
                "a.py",
                "main",
                "function",
                None,
                (LineRange(6, 7),),
                True,
            ),
        ),
        new_items=(
            Item(
                "a.py::B", "a.py", "B", "class", None, (LineRange(1, 4),), True
            ),
            Item(
                "a.py::B::m",
                "a.py",
                "m",
                "function",
                "a.py::B",
                (LineRange(2, 3),),
                True,
            ),
            Item(
                "a.py::main",
                "a.py",
                "main",
                "function",
                None,
                (LineRange(6, 7),),
                True,
            ),
        ),
        old_relations=(
            Relation("a.py::main", "a.py::A", "typeref"),
            Relation("a.py::main", "a.py::A::m", "calls"),
        ),
        new_relations=(
            Relation("a.py::main", "a.py::B", "typeref"),
            Relation("a.py::main", "a.py::B::m", "calls"),
        ),
        pairs=(
            Pair("a.py::A", "a.py::B", modified=False, labels=frozenset()),
            Pair(
                "a.py::A::m", "a.py::B::m", modified=False, labels=frozenset()
            ),
            Pair("a.py::main", "a.py::main", modified=True, labels=frozenset()),
        ),
        unfollowed_old=frozenset(),
        unfollowed_new=frozenset(),
        provenance=PROVENANCE,
    )
    structure = derive_structure(
        analysis, old_paths=frozenset({"a.py"}), new_paths=frozenset({"a.py"})
    )
    by_key = {item.key: item for item in structure.items}
    assert set(by_key) == {"new:a.py::B", "new:a.py::B::m", "new:a.py::main"}
    renamed = by_key["new:a.py::B"]
    assert (renamed.renamed, renamed.old_name, renamed.moved) == (
        True,
        "A",
        False,
    )
    child = by_key["new:a.py::B::m"]
    assert child.old is not None and child.old.parent == "new:a.py::B"
    assert (child.moved, child.renamed, child.modified) == (False, False, False)
    assert [(r.target, r.kind, r.status) for r in structure.relations] == [
        ("new:a.py::B", "typeref", "unchanged"),
        ("new:a.py::B::m", "calls", "unchanged"),
    ]


def test_kind_change_is_one_removed_and_one_added_item() -> None:
    analysis = Analysis(
        old_items=(
            Item(
                "a.ts::function::T",
                "a.ts",
                "T",
                "function",
                None,
                (LineRange(1, 1),),
                True,
            ),
            Item(
                "a.ts::function::u",
                "a.ts",
                "u",
                "function",
                None,
                (LineRange(3, 3),),
                True,
            ),
        ),
        new_items=(
            Item(
                "a.ts::class::T",
                "a.ts",
                "T",
                "class",
                None,
                (LineRange(1, 1),),
                True,
            ),
            Item(
                "a.ts::function::u",
                "a.ts",
                "u",
                "function",
                None,
                (LineRange(3, 3),),
                True,
            ),
        ),
        old_relations=(
            Relation("a.ts::function::u", "a.ts::function::T", "calls"),
        ),
        new_relations=(
            Relation("a.ts::function::u", "a.ts::class::T", "calls"),
        ),
        pairs=(
            Pair(
                "a.ts::function::u",
                "a.ts::function::u",
                modified=False,
                labels=frozenset(),
            ),
        ),
        unfollowed_old=frozenset(),
        unfollowed_new=frozenset(),
        provenance=PROVENANCE,
    )
    structure = derive_structure(
        analysis, old_paths=frozenset({"a.ts"}), new_paths=frozenset({"a.ts"})
    )
    assert [
        (item.key, item.old is not None, item.new is not None)
        for item in structure.items
    ] == [
        ("new:a.ts::class::T", False, True),
        ("new:a.ts::function::u", True, True),
        ("old:a.ts::function::T", True, False),
    ]
    assert [(r.target, r.status) for r in structure.relations] == [
        ("new:a.ts::class::T", "added"),
        ("old:a.ts::function::T", "removed"),
    ]


def test_relation_into_unchanged_file_yields_only_the_reached_far_item() -> (
    None
):
    analysis = Analysis(
        old_items=(
            Item(
                "a.py::f",
                "a.py",
                "f",
                "function",
                None,
                (LineRange(1, 2),),
                True,
            ),
            Item(
                "b.py::g",
                "b.py",
                "g",
                "function",
                None,
                (LineRange(1, 2),),
                True,
            ),
            Item(
                "b.py::h",
                "b.py",
                "h",
                "function",
                None,
                (LineRange(4, 5),),
                True,
            ),
        ),
        new_items=(
            Item(
                "a.py::f",
                "a.py",
                "f",
                "function",
                None,
                (LineRange(1, 3),),
                True,
            ),
            Item(
                "b.py::g",
                "b.py",
                "g",
                "function",
                None,
                (LineRange(1, 2),),
                True,
            ),
            Item(
                "b.py::h",
                "b.py",
                "h",
                "function",
                None,
                (LineRange(4, 5),),
                True,
            ),
        ),
        old_relations=(Relation("b.py::h", "b.py::g", "calls"),),
        new_relations=(
            Relation("a.py::f", "b.py::g", "calls"),
            Relation("b.py::h", "b.py::g", "calls"),
        ),
        pairs=tuple(
            Pair(i, i, modified=i == "a.py::f", labels=frozenset())
            for i in ("a.py::f", "b.py::g", "b.py::h")
        ),
        unfollowed_old=frozenset(),
        unfollowed_new=frozenset(),
        provenance=PROVENANCE,
    )
    structure = derive_structure(
        analysis, old_paths=frozenset({"a.py"}), new_paths=frozenset({"a.py"})
    )
    assert [(item.key, item.changed_file) for item in structure.items] == [
        ("new:a.py::f", True),
        ("new:b.py::g", False),
    ]
    # The relation between two unchanged-File items is not kept.
    assert [(r.source, r.target, r.status) for r in structure.relations] == [
        ("new:a.py::f", "new:b.py::g", "added"),
    ]


def test_far_method_brings_its_unchanged_class_and_nothing_else() -> None:
    def side() -> tuple[Item, ...]:
        return (
            Item(
                "a.py::f",
                "a.py",
                "f",
                "function",
                None,
                (LineRange(1, 2),),
                True,
            ),
            Item(
                "b.py::C", "b.py", "C", "class", None, (LineRange(1, 6),), True
            ),
            Item(
                "b.py::C::m",
                "b.py",
                "m",
                "function",
                "b.py::C",
                (LineRange(2, 3),),
                True,
            ),
            Item(
                "b.py::C::n",
                "b.py",
                "n",
                "function",
                "b.py::C",
                (LineRange(5, 6),),
                True,
            ),
        )

    analysis = Analysis(
        old_items=side(),
        new_items=side(),
        old_relations=(),
        new_relations=(Relation("a.py::f", "b.py::C::m", "calls"),),
        pairs=tuple(
            Pair(i, i, modified=i == "a.py::f", labels=frozenset())
            for i in ("a.py::f", "b.py::C", "b.py::C::m", "b.py::C::n")
        ),
        unfollowed_old=frozenset(),
        unfollowed_new=frozenset(),
        provenance=PROVENANCE,
    )
    structure = derive_structure(
        analysis, old_paths=frozenset({"a.py"}), new_paths=frozenset({"a.py"})
    )
    by_key = {item.key: item for item in structure.items}
    assert sorted(by_key) == ["new:a.py::f", "new:b.py::C", "new:b.py::C::m"]
    method = by_key["new:b.py::C::m"]
    assert method.old is not None and method.new is not None
    assert (method.old.parent, method.new.parent) == (
        "new:b.py::C",
        "new:b.py::C",
    )
    cls = by_key["new:b.py::C"]
    assert (cls.changed_file, cls.moved, cls.renamed, cls.modified) == (
        False,
        False,
        False,
        False,
    )


def test_moved_and_modified_item_keeps_both_facts_and_labels() -> None:
    analysis = Analysis(
        old_items=(
            Item(
                "a.py::f",
                "a.py",
                "f",
                "function",
                None,
                (LineRange(1, 2),),
                True,
            ),
        ),
        new_items=(
            Item(
                "b.py::f",
                "b.py",
                "f",
                "function",
                None,
                (LineRange(5, 7),),
                True,
            ),
        ),
        old_relations=(),
        new_relations=(),
        pairs=(
            Pair(
                "a.py::f",
                "b.py::f",
                modified=True,
                labels=frozenset({"cosmetic"}),
            ),
        ),
        unfollowed_old=frozenset(),
        unfollowed_new=frozenset(),
        provenance=PROVENANCE,
    )
    # Only the old File is changed: the item still counts as in a changed File.
    structure = derive_structure(
        analysis, old_paths=frozenset({"a.py"}), new_paths=frozenset()
    )
    [item] = structure.items
    assert (item.moved, item.modified, item.renamed) == (True, True, False)
    assert item.labels == ["cosmetic"]
    assert item.changed_file
    assert item.old is not None and item.old.ranges == [(1, 2)]
    assert item.new is not None and item.new.ranges == [(5, 7)]
