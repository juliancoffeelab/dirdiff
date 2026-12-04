from pathlib import Path

from dirdiff.structural_engines.sem.logic import sem_analyze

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

    structure = sem_analyze(old, new, hide_cosmetic=False)

    # sem does not pair a function moved across Files; neither do we. `main`
    # is unchanged and kept only because its relations changed.
    items = {item.key: item for item in structure.items}
    assert list(items) == [
        "new:a.py::free-code",
        "new:a.py::function::main",
        "new:b.py::function::helper",
        "old:a.py::function::helper",
    ]
    main = items["new:a.py::function::main"]
    assert (main.moved, main.renamed, main.modified) == (False, False, False)
    assert [
        (r.source, r.target, r.kind, r.status) for r in structure.relations
    ] == [
        (
            "new:a.py::function::main",
            "new:b.py::function::helper",
            "calls",
            "added",
        ),
        (
            "new:a.py::function::main",
            "old:a.py::function::helper",
            "calls",
            "removed",
        ),
    ]
    free = items["new:a.py::free-code"]
    assert free.modified
    # The added import is the only free-code chunk; the old side has none.
    assert free.old is not None and free.new is not None
    assert (free.old.ranges, free.new.ranges) == ([], [(1, 1)])
