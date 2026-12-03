"""sem diffs commits, so each call commits both trees, read in place, into a
private repository in a temporary directory, isolated from the user's git and
sem configuration. That repository has no files checked out: `sem diff` reads
the commits only. sem quirk: it finds a repository only through a `.git`
directory, never a `.git` file or Git's environment, and with a `.git` file it
reports text Files as binary.

`sem graph` runs in each tree itself, and honours every `.gitignore` above it
and the enclosing repository, whose root its paths are relative to; nothing
turns that off. So both trees must sit where neither exists, as in the system
temporary directory.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, NotRequired, TypedDict

from pydantic import TypeAdapter, ValidationError

from dirdiff.engines import DirdiffError, git_executable

__all__ = [
    "DIFF_ARGS",
    "GRAPH_ARGS",
    "SemChange",
    "SemGraph",
    "run_sem",
]

# `--no-default-excludes` stops sem's own excludes from hiding Files.
GRAPH_ARGS = ("graph", ".", "--json", "--no-cache", "--no-default-excludes")
DIFF_ARGS = ("diff", "HEAD~1..HEAD", "--json")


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


class SemGraph(TypedDict):
    entities: list[_SemEntity]
    edges: list[_SemEdge]


class SemChange(TypedDict):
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
    changes: list[SemChange]


# Unknown keys (`stats`, `summary`, contents, ...) are ignored.
_GRAPH = TypeAdapter(SemGraph)
_DIFF = TypeAdapter(_SemDiff)


@dataclass(frozen=True, slots=True)
class SemOutput:
    version: str
    old_graph: SemGraph
    new_graph: SemGraph
    changes: list[SemChange]


def run_sem(old: Path, new: Path) -> SemOutput:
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

        def run(argv: list[str], cwd: Path = repo) -> str:
            done = subprocess.run(
                argv,
                cwd=cwd,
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
            git = [
                git_executable(),
                f"--git-dir={repo / '.git'}",
                f"--work-tree={tree.resolve()}",
                "-c",
                "user.name=dirdiff",
                "-c",
                "user.email=dirdiff@localhost",
                "-c",
                "commit.gpgsign=false",
            ]
            run([*git, "add", "-A", "-f"])
            run([*git, "commit", "-q", "--allow-empty", "-m", message])

        def graph(tree: Path) -> SemGraph:
            output = run([sem, *GRAPH_ARGS], cwd=tree)
            try:
                return _GRAPH.validate_json(output)
            except ValidationError as error:
                raise DirdiffError(
                    f"unreadable sem graph output: {error}"
                ) from error

        version = run([sem, "--version"]).strip().removeprefix("sem ")
        run([git_executable(), "init", "-q"])
        commit(old, "old")
        commit(new, "new")
        old_graph = graph(old)
        new_graph = graph(new)
        try:
            diff = _DIFF.validate_json(run([sem, *DIFF_ARGS]))
        except ValidationError as error:
            raise DirdiffError(
                f"unreadable sem diff output: {error}"
            ) from error
    return SemOutput(version, old_graph, new_graph, diff["changes"])
