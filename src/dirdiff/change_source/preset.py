from __future__ import annotations

import hashlib
import os
import posixpath
import stat
import tomllib
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Literal, TypeIs, override

from dirdiff.change_source.base import (
    ChangeSourceProtocol,
    FileChange,
    FileProperties,
    LazyReason,
    ListedChanges,
    ListedPath,
    LoadedFile,
    PresetGroup,
    SideName,
    SourceFiles,
    StorageFile,
    WorkspaceChanges,
    WorkspaceStorageProtocol,
    write_tree_files,
)
from dirdiff.engines import DirdiffError
from dirdiff.util import Ok, Result, Some, catch

__all__ = [
    "PresetCatalog",
    "PresetCatalogDir",
    "PresetChangeSource",
    "preset_catalogs",
]

_LAZY_REASONS: tuple[LazyReason, ...] = (
    "too_big",
    "generated",
    "deleted",
    "untracked",
    "pure_renamed",
)


# A directory case's File identical on both sides: (path, executable, bytes).
type ContextFile = tuple[str, bool, bytes]


def _is_lazy_reason(value: object) -> TypeIs[LazyReason]:
    return isinstance(value, str) and value in _LAZY_REASONS


@dataclass(frozen=True)
class PresetCatalogDir:
    catalog_id: str
    name: str
    root: Path


def preset_catalogs(presets_root: Path) -> tuple[PresetCatalogDir, ...]:
    if not presets_root.is_dir():
        return ()
    catalogs: list[PresetCatalogDir] = []
    for path in sorted(presets_root.iterdir()):
        if not path.is_dir():
            continue
        metadata_path = path / "preset.toml"
        if not metadata_path.exists():
            raise DirdiffError(f"Preset catalog is missing preset.toml: {path}")
        metadata = tomllib.loads(metadata_path.read_text(encoding="utf-8"))
        if set(metadata) != {"name"}:
            raise DirdiffError(
                f"Preset catalog metadata must contain only name: "
                f"{metadata_path}"
            )
        name = metadata["name"]
        if not isinstance(name, str) or name.strip() == "":
            raise DirdiffError(
                f"Preset catalog name must be a non-empty string: "
                f"{metadata_path}"
            )
        catalogs.append(
            PresetCatalogDir(catalog_id=path.name, name=name, root=path)
        )
    return tuple(catalogs)


class _PresetWorkspace(WorkspaceStorageProtocol):
    def __init__(self, presets_root: Path) -> None:
        self.presets_root = presets_root.expanduser().resolve()

    def _preset_group_dirs(self) -> list[Path]:
        if not self.presets_root.exists():
            return []
        return sorted(
            path for path in self.presets_root.iterdir() if path.is_dir()
        )

    def _is_directory_case(self, case_dir: Path) -> bool:
        return os.path.lexists(case_dir / "old") or os.path.lexists(
            case_dir / "new"
        )

    def _case_dirs(self, group_name: str) -> list[Path]:
        group_dir = self.presets_root / group_name
        if not group_dir.is_dir():
            raise DirdiffError(f"Unknown preset group: {group_name}")
        cases: list[Path] = []
        for path in sorted(group_dir.iterdir()):
            if not path.is_dir():
                continue
            if self._is_directory_case(path):
                cases.append(path)
                continue
            old_files = sorted(path.glob("old.*"))
            new_files = sorted(path.glob("new.*"))
            if len(old_files) > 1 or len(new_files) > 1:
                continue
            if old_files == [] and new_files == []:
                continue
            cases.append(path)
        return cases

    def _list_preset_names(self) -> list[str]:
        return [
            group_dir.name
            for group_dir in self._preset_group_dirs()
            if self._case_dirs(group_dir.name)
        ]

    def list_preset_groups(self) -> list[PresetGroup]:
        return [
            {
                "id": group_dir.name,
                "display_name": group_dir.name.replace("-", " ").title(),
            }
            for group_dir in self._preset_group_dirs()
            if self._case_dirs(group_dir.name)
        ]

    def default_preset_name(self) -> str:
        names = self._list_preset_names()
        if names == []:
            raise DirdiffError(f"No presets found in {self.presets_root}.")
        return names[0]

    def _preset_pair(self, preset_dir: Path) -> tuple[Path | None, Path | None]:
        old_files = sorted(preset_dir.glob("old.*"))
        new_files = sorted(preset_dir.glob("new.*"))
        if len(old_files) > 1 or len(new_files) > 1:
            raise DirdiffError(
                f"Preset {preset_dir.name} must contain at most one old.* and one new.* file."
            )
        if old_files == [] and new_files == []:
            raise DirdiffError(
                f"Preset {preset_dir.name} must contain an old.* or a new.* file."
            )
        return (
            old_files[0] if old_files != [] else None,
            new_files[0] if new_files != [] else None,
        )

    def lazy_reason_metadata(
        self,
        repository_path: str,
    ) -> tuple[LazyReason, str] | None:
        normalized_path = self.normalize_repo_path(repository_path)
        preset_dir = self.presets_root / PurePosixPath(normalized_path).parent
        metadata_path = preset_dir / "preset.toml"
        if not metadata_path.exists():
            return None
        content = metadata_path.read_text(encoding="utf-8")
        metadata = tomllib.loads(content)
        if set(metadata) != {"lazy_reason"}:
            raise DirdiffError(
                f"Preset metadata must contain only lazy_reason: {metadata_path}"
            )
        reason = metadata["lazy_reason"]
        if not _is_lazy_reason(reason):
            raise DirdiffError(f"Unsupported preset lazy_reason: {reason!r}")
        return reason, content

    def list_changes(
        self,
        group: str,
    ) -> tuple[ListedChanges, tuple[ContextFile, ...]]:
        # Shape validation only: the fixture listing below is the single
        # directory scan, and it doubles as the emptiness check the full
        # group validation would otherwise repeat.
        normalized_group = group.strip()
        if normalized_group == "":
            normalized_group = self.default_preset_name()
        candidate = PurePosixPath(normalized_group)
        if candidate.is_absolute():
            raise DirdiffError("Preset name must be preset-relative.")
        if normalized_group.startswith("../") or normalized_group == "..":
            raise DirdiffError("Preset name must stay inside the presets root.")
        if len(candidate.parts) != 1:
            raise DirdiffError("Preset name must be a top-level group.")
        if not (self.presets_root / normalized_group).is_dir():
            raise DirdiffError(f"Unknown preset: {normalized_group}")
        case_dirs = self._case_dirs(normalized_group)
        if case_dirs == []:
            raise DirdiffError(
                f"Preset group has no fixtures: {normalized_group}"
            )
        entries: list[ListedPath] = []
        context: list[ContextFile] = []
        for preset_dir in case_dirs:
            prefix = f"{normalized_group}/{preset_dir.name}"
            old_files = sorted(preset_dir.glob("old.*"))
            new_files = sorted(preset_dir.glob("new.*"))
            if self._is_directory_case(preset_dir):
                if old_files != [] or new_files != []:
                    raise DirdiffError(
                        f"Preset {prefix} holds both old.*/new.* files and "
                        "old/ or new/ directories."
                    )
                if os.path.lexists(preset_dir / "preset.toml"):
                    raise DirdiffError(
                        f"Preset {prefix} is a directory case and cannot "
                        "have a preset.toml."
                    )
                sides: list[dict[str, tuple[bytes, bool]]] = []
                for side in ("old", "new"):
                    side_dir = preset_dir / side
                    if side_dir.is_symlink() or not side_dir.is_dir():
                        raise DirdiffError(
                            f"Preset {prefix} needs both old/ and new/ "
                            "directories."
                        )
                    files: dict[str, tuple[bytes, bool]] = {}

                    def unreadable(error: OSError) -> None:
                        raise DirdiffError(
                            f"Cannot read {error.filename}: {error.strerror}"
                        ) from error

                    for root, directories, names in os.walk(
                        side_dir, onerror=unreadable
                    ):
                        for name in [*directories, *names]:
                            entry = Path(root) / name
                            relative = entry.relative_to(side_dir).as_posix()
                            mode = entry.lstat().st_mode
                            if stat.S_ISLNK(mode):
                                raise DirdiffError(
                                    f"Preset {prefix} has a symbolic link at "
                                    f"{side}/{relative}; directory cases "
                                    "hold no links."
                                )
                            if stat.S_ISDIR(mode):
                                continue
                            if not stat.S_ISREG(mode):
                                raise DirdiffError(
                                    f"Preset {prefix} has a non-regular file "
                                    f"at {side}/{relative}."
                                )
                            files[relative] = (
                                entry.read_bytes(),
                                bool(mode & stat.S_IXUSR),
                            )
                    if files == {}:
                        raise DirdiffError(
                            f"Preset {prefix} has no files in {side}/."
                        )
                    sides.append(files)
                old_side, new_side = sides
                changed = False
                for relative in sorted({*old_side, *new_side}):
                    path = f"{prefix}/{relative}"
                    old_file = old_side.get(relative)
                    new_file = new_side.get(relative)
                    if old_file is not None and old_file == new_file:
                        context.append((path, old_file[1], old_file[0]))
                        continue
                    changed = True
                    entries.append(
                        ListedPath(
                            left_path=None if old_file is None else path,
                            right_path=None if new_file is None else path,
                            display_name=path,
                            change_type=(
                                "modify"
                                if old_file is not None and new_file is not None
                                else "add"
                                if old_file is None
                                else "delete"
                            ),
                            lazy_reason_override=None,
                            left_properties=(
                                None
                                if old_file is None
                                else FileProperties("file", old_file[1])
                            ),
                            right_properties=(
                                None
                                if new_file is None
                                else FileProperties("file", new_file[1])
                            ),
                        )
                    )
                if not changed:
                    raise DirdiffError(
                        f"Preset {prefix} has no File that differs between "
                        "old/ and new/."
                    )
                continue
            old_path = old_files[0] if old_files != [] else None
            new_path = new_files[0] if new_files != [] else None
            left_side = (
                None if old_path is None else f"{prefix}/{old_path.name}"
            )
            right_side = (
                None if new_path is None else f"{prefix}/{new_path.name}"
            )
            # The File is named by the side it ends on, and by the side it
            # started on when the Tab deletes it. Metadata is read from
            # the same path: it lives beside both sides in the fixture
            # directory, so either one reaches it.
            display_name = right_side if right_side is not None else left_side
            assert display_name is not None, (
                "a listed fixture has at least one present side"
            )
            lazy_reason = self.lazy_reason_metadata(display_name)
            entries.append(
                ListedPath(
                    left_path=left_side,
                    right_path=right_side,
                    display_name=display_name,
                    # No declared change type: which of old.*/new.* exist is it.
                    change_type=(
                        "modify"
                        if left_side is not None and right_side is not None
                        else "add"
                        if left_side is None
                        else "delete"
                    ),
                    lazy_reason_override=(
                        lazy_reason[0] if lazy_reason is not None else None
                    ),
                    lazy_metadata_content=(
                        lazy_reason[1] if lazy_reason is not None else None
                    ),
                    left_properties=(
                        None
                        if old_path is None
                        else self.file_properties(
                            f"{prefix}/{old_path.name}", "old"
                        )
                    ),
                    right_properties=(
                        None
                        if new_path is None
                        else self.file_properties(
                            f"{prefix}/{new_path.name}", "new"
                        )
                    ),
                )
            )
        return ListedChanges(tuple(entries), None, None), tuple(context)

    @override
    def normalize_repo_path(self, raw_path: str) -> str:
        if raw_path.strip() == "":
            raise DirdiffError("Preset path is required.")
        if raw_path.endswith("/"):
            raise DirdiffError("Preset path must point to a file.")
        candidate = PurePosixPath(raw_path)
        if candidate.is_absolute():
            raise DirdiffError("Use a preset-relative path.")
        normalized = posixpath.normpath(candidate.as_posix())
        if normalized.startswith("../") or normalized == "..":
            raise DirdiffError("Preset path must stay inside the presets root.")
        parts = PurePosixPath(normalized).parts
        case_dir = self.presets_root / PurePosixPath(*parts[:2])
        if len(parts) < 3 or (
            len(parts) > 3 and not self._is_directory_case(case_dir)
        ):
            raise DirdiffError(
                "Preset path must look like <group>/<preset>/<file>."
            )
        if not case_dir.is_dir():
            raise DirdiffError(f"Unknown preset path: {normalized}")
        return normalized

    def _fixture_file(self, normalized_path: str, side: SideName) -> Path:
        parts = PurePosixPath(normalized_path).parts
        case_dir = self.presets_root / PurePosixPath(*parts[:2])
        if not self._is_directory_case(case_dir):
            return self.presets_root / normalized_path
        assert side in ("old", "new"), side
        return case_dir / side / PurePosixPath(*parts[2:])

    @override
    def file_properties(self, path: str, side: SideName) -> FileProperties:
        normalized = self.normalize_repo_path(path)
        file_path = self._fixture_file(normalized, side)
        try:
            mode = file_path.lstat().st_mode
        except OSError as exc:
            # TODO(hosting): Redact `exc` at this reviewer-facing boundary;
            # OSError text exposes the server's absolute preset filesystem path.
            raise DirdiffError(
                f"Could not inspect preset file {normalized}: {exc}"
            ) from exc
        if stat.S_ISLNK(mode):
            return FileProperties("symbolic_link", False)
        if not stat.S_ISREG(mode):
            raise DirdiffError(
                f"Preset path is not a regular file or symbolic link: {normalized}"
            )
        return FileProperties("file", bool(mode & stat.S_IXUSR))

    @override
    def file_size(self, path: str, side: SideName) -> int:
        normalized = self.normalize_repo_path(path)
        file_path = self._fixture_file(normalized, side)
        try:
            metadata = file_path.lstat()
            if stat.S_ISLNK(metadata.st_mode):
                return len(os.readlink(os.fsencode(file_path)))
            if stat.S_ISREG(metadata.st_mode):
                return metadata.st_size
        except OSError as exc:
            # TODO(hosting): Redact `exc` at this reviewer-facing boundary;
            # OSError text exposes the server's absolute preset filesystem path.
            raise DirdiffError(
                f"Could not inspect preset file {normalized}: {exc}"
            ) from exc
        raise DirdiffError(
            f"Preset path is not a regular file or symbolic link: {normalized}"
        )

    @override
    def load_version(self, path: str, side: SideName) -> bytes:
        normalized_path = self.normalize_repo_path(path)
        # Resolve the manifest path to its on-disk fixture. In a directory
        # case `side` picks old/ or new/. A pair case's path already names its
        # side-specific file, so `side` does not participate there: a direct
        # file when the path exists as written, otherwise the old/new member
        # of its fixture pair matching the file name.
        file_path = self._fixture_file(normalized_path, side)
        preset_dir = self.presets_root / PurePosixPath(
            *PurePosixPath(normalized_path).parts[:2]
        )
        if (
            not file_path.is_symlink()
            and not file_path.is_file()
            and not self._is_directory_case(preset_dir)
        ):
            old_path, new_path = self._preset_pair(preset_dir)
            wanted_name = PurePosixPath(normalized_path).name
            if old_path is not None and wanted_name == old_path.name:
                file_path = old_path
            elif new_path is not None and wanted_name == new_path.name:
                file_path = new_path
            else:
                raise DirdiffError(f"Preset file is missing: {normalized_path}")
        if file_path.is_symlink():
            try:
                return os.readlink(os.fsencode(file_path))
            except OSError as exc:
                raise DirdiffError(
                    f"Could not read preset link {normalized_path}: {exc}"
                ) from exc
        if not file_path.exists():
            raise DirdiffError(f"Preset file is missing: {normalized_path}")
        try:
            return file_path.read_bytes()
        except OSError as exc:
            raise DirdiffError(
                f"Could not read preset file {normalized_path}: {exc}"
            ) from exc

    @override
    def load_versions(
        self, sides: tuple[StorageFile, ...]
    ) -> tuple[Result[bytes, DirdiffError], ...]:
        load = catch(DirdiffError)(self.load_version)
        return tuple(
            load(path, side) for path, side, _properties, _object_id in sides
        )


class PresetCatalog:
    root: Path

    def __init__(self, root: Path) -> None:
        self.root = root.expanduser().resolve()
        self._workspace = _PresetWorkspace(self.root)

    def list_preset_groups(self) -> list[PresetGroup]:
        return self._workspace.list_preset_groups()

    def default_preset_name(self) -> str:
        return self._workspace.default_preset_name()


class PresetChangeSource(ChangeSourceProtocol):
    def __init__(
        self, catalog_root: Path, *, group: str, max_link_target_bytes: int
    ) -> None:
        assert max_link_target_bytes >= 0
        self._workspace = _PresetWorkspace(catalog_root)
        self._group = group
        # Bounds only the reached non-link target of a link; outer content and
        # raw link payloads are unbounded.
        self._max_link_target_bytes = max_link_target_bytes
        # Fixture bytes are acquired once; later edits need a fresh source.
        self._files: SourceFiles | None = None
        self._context: tuple[ContextFile, ...] = ()

    @override
    def changes(self) -> WorkspaceChanges:
        if self._files is None:
            listing, self._context = self._workspace.list_changes(self._group)
            self._files = SourceFiles(
                self._workspace,
                listing,
                left="old",
                right="new",
                identity_namespace=b"preset-materialized-bytes-v1-links-v1",
                max_link_target_bytes=self._max_link_target_bytes,
            )
        return self._files.changes

    @override
    def load(self, files: Sequence[FileChange]) -> Sequence[LoadedFile]:
        assert self._files is not None, "changes() must precede load()"
        return self._files.load(files)

    # The left tree is the captured Files' left sides plus the context Files
    # of directory cases, which are identical on both sides; so the right tree
    # adds nothing to Snapshot equality. The left value digests that tree, so
    # it also addresses the stored tree. A context entry's kind is `context`,
    # which no captured side has, so a group without context keeps the address
    # its tree was already stored under.
    @override
    def full_tree_identities(self) -> tuple[bytes, bytes]:
        assert self._files is not None, "changes() must precede trees"
        digest = hashlib.sha256()
        entries = [
            (
                side.key.path,
                side.properties.kind.encode(),
                side.properties.executable,
                side.content_identity,
            )
            for file in self._files.changes.files
            if Some.present(file.left)
            for side in [file.left.value]
        ]
        entries.extend(
            (path, b"context", executable, content)
            for path, executable, content in self._context
        )
        for path, kind, executable, identity in sorted(
            entries, key=lambda entry: entry[0]
        ):
            for value in (
                path.encode(),
                kind,
                b"1" if executable else b"0",
                identity,
            ):
                digest.update(len(value).to_bytes(8, "big"))
                digest.update(value)
        return b"preset-left-v1\0" + digest.digest(), b"preset-captured-v1"

    @override
    def tree_side(self) -> Literal["left", "right"]:
        return "left"

    @override
    def write_tree(self, directory: Path) -> None:
        assert self._files is not None, "changes() must precede trees"
        source_files = self._files

        def files() -> Iterator[
            tuple[PurePosixPath, Literal["file", "executable", "link"], bytes]
        ]:
            # Load results are retained, so this returns the captured bytes.
            for loaded in source_files.load(source_files.changes.files):
                if not Some.present(loaded.change.left):
                    continue
                side = loaded.change.left.value
                if side.properties.kind == "repository_reference":
                    continue
                content = loaded.left.must().content
                if not Ok.good(content):
                    raise DirdiffError(
                        f"Could not write {side.key.path}: {content.error}"
                    )
                if side.properties.kind == "symbolic_link":
                    kind: Literal["file", "executable", "link"] = "link"
                else:
                    kind = (
                        "executable" if side.properties.executable else "file"
                    )
                yield PurePosixPath(side.key.path), kind, content.value
            for path, executable, content_bytes in self._context:
                yield (
                    PurePosixPath(path),
                    "executable" if executable else "file",
                    content_bytes,
                )

        write_tree_files(directory, files())
