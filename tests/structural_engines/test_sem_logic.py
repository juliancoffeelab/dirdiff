from pathlib import Path

from dirdiff.structural_engines import LineRange, Pair, Relation, sem_analyze

__all__: list[str] = []


def test_function_moved_between_files_is_deleted_plus_added(
    tmp_path: Path,
) -> None:
    old = tmp_path / "old"
    new = tmp_path / "new"
    old.mkdir()
    new.mkdir()
    (old / "a.py").write_text(
        "def helper():\n    return 1\n\n\ndef main():\n    return helper()\n"
    )
    (new / "a.py").write_text(
        "from b import helper\n\n\ndef main():\n    return helper()\n"
    )
    (new / "b.py").write_text("def helper():\n    return 1\n")

    analysis = sem_analyze(old, new)

    # sem does not pair a function moved across Files; neither do we.
    assert set(analysis.pairs) == {
        Pair(
            "a.py::function::main",
            "a.py::function::main",
            modified=False,
            labels=frozenset(),
        ),
        Pair(
            "a.py::free-code",
            "a.py::free-code",
            modified=True,
            labels=frozenset(),
        ),
    }
    assert {i.id for i in analysis.old_items} == {
        "a.py::function::helper",
        "a.py::function::main",
        "a.py::free-code",
    }
    assert {i.id for i in analysis.new_items} == {
        "b.py::function::helper",
        "a.py::function::main",
        "a.py::free-code",
    }
    assert analysis.old_relations == (
        Relation("a.py::function::main", "a.py::function::helper", "calls"),
    )
    assert analysis.new_relations == (
        Relation("a.py::function::main", "b.py::function::helper", "calls"),
    )
    [free_old] = [i for i in analysis.old_items if i.kind == "free-code"]
    [free_new] = [i for i in analysis.new_items if i.kind == "free-code"]
    # The added import is the only free-code chunk; the old side has none.
    assert (free_old.ranges, free_new.ranges) == ((), (LineRange(1, 1),))
    assert not free_new.relations_reported
    assert analysis.provenance.tool == "sem"
