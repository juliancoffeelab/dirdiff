from __future__ import annotations

import importlib
from dataclasses import dataclass
from functools import cache
from importlib.resources import files
from typing import Literal, TypedDict

from tree_sitter import Language, Node, Parser, Query, QueryCursor

from dirdiff.engines import DiffEngineRow

__all__ = [
    "FoldHint",
    "RegionSpec",
    "SourceRegion",
    "engine_row_has_change",
    "fold_hints",
    "regions_in",
]


def engine_row_has_change(row: DiffEngineRow) -> bool:
    """An equal row with a changed inline token still counts; hunk starts and
    fold discovery share this predicate.
    """
    if row["status"] != "equal":
        return True
    return any(
        token["status"] != "unchanged" for token in row.get("left_tokens", [])
    ) or any(
        token["status"] != "unchanged" for token in row.get("right_tokens", [])
    )


class FoldHint(TypedDict):
    # start_row/end_row are rendered-row indexes (half-open), not source lines.
    start_row: int
    end_row: int
    kind: Literal[
        "function_like",
        "class_like",
        "container",
        "section",
        "top_level",
    ]
    label: str


RegionKind = Literal[
    "function_like",
    "class_like",
    "container",
    "section",
    "top_level",
]
# A query names what a pattern folds by its capture.
_FOLD_CAPTURES: dict[str, RegionKind] = {
    "fold.function": "function_like",
    "fold.class": "class_like",
    "fold.container": "container",
    "fold.section": "section",
}
_OTHER_CAPTURES = frozenset({"fold.label", "anchor", "anchor.label"})
_MIN_HIDDEN_ROWS: dict[RegionKind, int] = {
    "function_like": 1,
    "class_like": 1,
    "container": 2,
    "section": 1,
}


@dataclass(frozen=True)
class RegionSpec:
    """One language's regions, defined by a query.

    A pattern captures a body to hide as `@fold.function`, `@fold.class` or
    `@fold.container`, labelled by `@fold.label`; `@fold.section` captures a
    heading whose section folds. An `@anchor` pattern, labelled by
    `@anchor.label`, captures a region that only names a place and never
    folds.
    """

    query_path: str
    # Kinds whose captured node begins on the line below its header, as an
    # indented block does. Any other begins on the header line, as a braced
    # body does, and hides from the next line on.
    starts_below: frozenset[RegionKind] = frozenset()


@dataclass(frozen=True)
class SourceRegion:
    node_type: str
    name: str | None
    start_byte: int
    end_byte: int
    # One-based and inclusive.
    start_line: int
    end_line: int
    # Index, in the same tuple, of the smallest region holding this one.
    parent: int | None


@dataclass
class FoldCandidate:
    kind: RegionKind
    fold_node: Node
    context_node: Node
    label_text: str | None
    context_start_row: int
    context_end_row: int
    hidden_start_row: int
    hidden_end_row: int
    context_start_byte: int
    context_end_byte: int
    # Set once by _assign_candidate_parents; None afterwards means a root.
    parent: FoldCandidate | None = None


@dataclass(frozen=True)
class TopLevelItem:
    start_row: int
    end_row: int
    start_byte: int
    end_byte: int
    label_kind: str


TOP_LEVEL_NODE_KINDS: dict[str, str] = {
    "abstract_class_declaration": "declaration",
    "alias_declaration": "declaration",
    "class_declaration": "declaration",
    "class_definition": "declaration",
    "class_specifier": "declaration",
    "const_item": "declaration",
    "declaration": "declaration",
    "decorated_definition": "declaration",
    "enum_item": "declaration",
    "enum_specifier": "declaration",
    "expression_statement": "declaration",
    "function_declaration": "declaration",
    "function_definition": "declaration",
    "function_item": "declaration",
    "future_import_statement": "import",
    "generator_function_declaration": "declaration",
    "impl_item": "declaration",
    "import_from_statement": "import",
    "import_statement": "import",
    "interface_declaration": "declaration",
    "let_declaration": "declaration",
    "lexical_declaration": "declaration",
    "linkage_specification": "declaration",
    "namespace_definition": "declaration",
    "preproc_def": "declaration",
    "preproc_function_def": "declaration",
    "preproc_include": "import",
    "method_definition": "declaration",
    "media_statement": "declaration",
    "keyframes_statement": "declaration",
    "rule_set": "declaration",
    "static_item": "declaration",
    "struct_item": "declaration",
    "struct_specifier": "declaration",
    "template_declaration": "declaration",
    "supports_statement": "declaration",
    "trait_item": "declaration",
    "type_alias_declaration": "declaration",
    "type_definition": "declaration",
    "union_specifier": "declaration",
    "type_item": "declaration",
    "use_declaration": "import",
    "using_declaration": "import",
    "variable_declaration": "declaration",
}


def fold_hints(
    module_name: str,
    language_attr: str,
    spec: RegionSpec,
    text: str,
    rows: list[DiffEngineRow],
) -> list[FoldHint]:
    if rows == []:
        return []

    language, query, captures = _load_language_query(
        module_name, language_attr, spec.query_path
    )

    parser = Parser(language)
    source_bytes = text.encode("utf-8")
    tree = parser.parse(source_bytes)
    right_line_to_row = {
        row["right_no"]: index
        for index, row in enumerate(rows)
        if row["right_no"] is not None
    }
    if right_line_to_row == {}:
        return []

    cursor = QueryCursor(query)
    if "fold.section" in captures:
        hints = _collect_markdown_section_hints(
            cursor.matches(tree.root_node),
            source_bytes,
            right_line_to_row,
            rows,
        )
    else:
        candidates = _collect_candidates(
            spec,
            cursor.matches(tree.root_node),
            source_bytes,
            right_line_to_row,
        )
        hints = []
        if candidates != []:
            _assign_candidate_parents(candidates)
            root_candidates = sorted(
                (
                    candidate
                    for candidate in candidates
                    if candidate.parent is None
                ),
                key=lambda candidate: (
                    candidate.context_start_byte,
                    candidate.context_end_byte,
                ),
            )

            for candidate in root_candidates:
                _collect_hints(candidate, candidates, rows, hints)
        hints.extend(
            _collect_top_level_hints(
                tree.root_node,
                source_bytes,
                right_line_to_row,
                rows,
                hints,
            )
        )
        hints.sort(key=_fold_hint_sort_key)
        # Regions opened on one line, as in `namespace a { namespace b {`,
        # hide the same rows; one hint stands for them.
        hints = [
            hint
            for index, hint in enumerate(hints)
            if index == 0
            or _fold_hint_sort_key(hint)
            != _fold_hint_sort_key(hints[index - 1])
        ]
    return hints


def regions_in(
    module_name: str, language_attr: str, spec: RegionSpec, text: str
) -> tuple[SourceRegion, ...]:
    """The regions of a text, each after the regions that hold it."""
    language, query, captures = _load_language_query(
        module_name, language_attr, spec.query_path
    )
    source_bytes = text.encode("utf-8")
    root = Parser(language).parse(source_bytes).root_node
    matches = QueryCursor(query).matches(root)

    def name_of(labels: list[Node]) -> str | None:
        if labels == []:
            return None
        return " ".join(_node_text(labels[0], source_bytes).split()) or None

    # (start byte, end byte, node type) -> (name, start line, end line)
    found: dict[tuple[int, int, str], tuple[str | None, int, int]] = {}
    if "fold.section" in captures:
        headings = sorted(
            (
                capture_map["fold.section"][0]
                for _pattern, capture_map in matches
                if capture_map.get("fold.section", []) != []
            ),
            key=lambda heading: heading.start_byte,
        )
        last_line = max(1, len(text.splitlines()))
        for index, heading in enumerate(headings):
            level = _markdown_heading_level(heading)
            following = next(
                (
                    later
                    for later in headings[index + 1 :]
                    if _markdown_heading_level(later) <= level
                ),
                None,
            )
            title = _node_text(heading, source_bytes).splitlines()
            found[
                (
                    heading.start_byte,
                    len(source_bytes)
                    if following is None
                    else following.start_byte,
                    "section",
                )
            ] = (
                (title[0].strip().lstrip("#").strip() if title != [] else "")
                or None,
                heading.start_point.row + 1,
                last_line if following is None else following.start_point.row,
            )
    else:
        for _pattern, capture_map in matches:
            folded = _folded(capture_map)
            anchor_nodes = capture_map.get("anchor", [])
            if folded is not None:
                node = _context_node(*folded)
                name = name_of(capture_map.get("fold.label", []))
            elif anchor_nodes != []:
                node = anchor_nodes[0]
                name = name_of(capture_map.get("anchor.label", []))
            else:
                continue
            key = (node.start_byte, node.end_byte, node.type)
            # Two patterns may capture one node; the named one wins.
            if key not in found or found[key][0] is None:
                found[key] = (name, *_node_line_span(node, source_bytes))

    regions: list[SourceRegion] = []
    enclosing: list[int] = []
    for (start_byte, end_byte, node_type), (
        name,
        start_line,
        end_line,
    ) in sorted(found.items(), key=lambda item: (item[0][0], -item[0][1])):
        while enclosing != [] and regions[enclosing[-1]].end_byte < end_byte:
            enclosing.pop()
        regions.append(
            SourceRegion(
                node_type,
                name,
                start_byte,
                end_byte,
                start_line,
                end_line,
                enclosing[-1] if enclosing != [] else None,
            )
        )
        enclosing.append(len(regions) - 1)
    return tuple(regions)


def _folded(
    capture_map: dict[str, list[Node]],
) -> tuple[RegionKind, Node] | None:
    """What one match folds, if it folds anything."""
    for capture, kind in _FOLD_CAPTURES.items():
        nodes = capture_map.get(capture, [])
        if nodes != []:
            return kind, nodes[0]
    return None


def _context_node(kind: RegionKind, fold_node: Node) -> Node:
    """The region a folded body belongs to: a function or class owns the
    body captured inside it, a container is its own region."""
    return (
        fold_node.parent
        if kind in {"function_like", "class_like"}
        and fold_node.parent is not None
        else fold_node
    )


def _collect_markdown_section_hints(
    matches: list[tuple[int, dict[str, list[Node]]]],
    source_bytes: bytes,
    right_line_to_row: dict[int, int],
    rows: list[DiffEngineRow],
) -> list[FoldHint]:
    headings: list[tuple[Node, int, str]] = []
    for _pattern, capture_map in matches:
        heading_nodes = capture_map.get("fold.section", [])
        if heading_nodes == []:
            continue
        heading = heading_nodes[0]
        heading_lines = _node_text(heading, source_bytes).splitlines()
        label_text = heading_lines[0].strip() if heading_lines else ""
        headings.append(
            (
                heading,
                _markdown_heading_level(heading),
                label_text,
            )
        )

    if headings == []:
        return []

    # One pass over the source fixes every line's end offset, so per-heading
    # context extension is an index lookup instead of a byte re-walk.
    line_end_bytes: list[int] = []
    position = 0
    for line in source_bytes.splitlines(keepends=True):
        position += len(line)
        line_end_bytes.append(position)

    candidates: list[FoldCandidate] = []
    for index, (heading, level, label_text) in enumerate(headings):
        context_start_line, _ = _node_line_span(heading, source_bytes)
        _, heading_end_line = _node_line_span(heading, source_bytes)
        context_end_line = max(right_line_to_row)
        for next_heading, next_level, _next_label in headings[index + 1 :]:
            if next_level <= level:
                context_end_line = next_heading.start_point.row
                break

        row_span = _lines_to_row_span(
            right_line_to_row,
            context_start_line,
            context_end_line,
        )
        hidden_row_span = _lines_to_row_span(
            right_line_to_row,
            heading_end_line + 1,
            context_end_line,
        )
        if row_span is None or hidden_row_span is None:
            continue

        candidates.append(
            FoldCandidate(
                kind="section",
                fold_node=heading,
                context_node=heading,
                label_text=label_text,
                context_start_row=row_span[0],
                context_end_row=row_span[1],
                hidden_start_row=hidden_row_span[0],
                hidden_end_row=hidden_row_span[1],
                context_start_byte=heading.start_byte,
                context_end_byte=(
                    line_end_bytes[context_end_line - 1]
                    if 1 <= context_end_line <= len(line_end_bytes)
                    else len(source_bytes)
                ),
            )
        )

    if candidates == []:
        return []

    _assign_candidate_parents(candidates)
    root_candidates = sorted(
        (candidate for candidate in candidates if candidate.parent is None),
        key=lambda candidate: (
            candidate.context_start_byte,
            candidate.context_end_byte,
        ),
    )
    hints: list[FoldHint] = []
    for candidate in root_candidates:
        _collect_hints(candidate, candidates, rows, hints)
    hints.sort(key=_fold_hint_sort_key)
    return hints


def _collect_candidates(
    spec: RegionSpec,
    matches: list[tuple[int, dict[str, list[Node]]]],
    source_bytes: bytes,
    right_line_to_row: dict[int, int],
) -> list[FoldCandidate]:
    deduped: dict[tuple[str, int, int, int, int], FoldCandidate] = {}

    for _pattern, capture_map in matches:
        folded = _folded(capture_map)
        if folded is None:
            continue

        kind, fold_node = folded
        context_node = _context_node(kind, fold_node)
        context_start_line, context_end_line = _node_line_span(
            context_node, source_bytes
        )
        hidden_start_line, hidden_end_line = _hidden_line_span(
            fold_node,
            source_bytes,
            kind in spec.starts_below,
        )
        if hidden_start_line > hidden_end_line:
            continue

        row_span = _lines_to_row_span(
            right_line_to_row,
            context_start_line,
            context_end_line,
        )
        hidden_row_span = _lines_to_row_span(
            right_line_to_row,
            hidden_start_line,
            hidden_end_line,
        )
        if row_span is None or hidden_row_span is None:
            continue

        label_nodes = capture_map.get("fold.label", [])
        label_text = (
            _node_text(label_nodes[0], source_bytes).strip()
            if label_nodes
            else None
        )
        if label_text == "":
            label_text = None
        candidate = FoldCandidate(
            kind=kind,
            fold_node=fold_node,
            context_node=context_node,
            label_text=label_text,
            context_start_row=row_span[0],
            context_end_row=row_span[1],
            hidden_start_row=hidden_row_span[0],
            hidden_end_row=hidden_row_span[1],
            context_start_byte=context_node.start_byte,
            context_end_byte=context_node.end_byte,
        )
        dedupe_key = (
            kind,
            candidate.context_start_byte,
            candidate.context_end_byte,
            candidate.hidden_start_row,
            candidate.hidden_end_row,
        )
        existing = deduped.get(dedupe_key)
        if existing is None or (
            existing.label_text is None and candidate.label_text is not None
        ):
            deduped[dedupe_key] = candidate

    return sorted(
        deduped.values(),
        key=lambda candidate: (
            candidate.context_start_byte,
            candidate.context_end_byte,
        ),
    )


def _assign_candidate_parents(candidates: list[FoldCandidate]) -> None:
    ordered = sorted(
        candidates,
        key=lambda candidate: (
            candidate.context_start_byte,
            -candidate.context_end_byte,
        ),
    )
    enclosing: list[FoldCandidate] = []
    for candidate in ordered:
        while len(enclosing) > 0 and not _contains(enclosing[-1], candidate):
            enclosing.pop()
        candidate.parent = enclosing[-1] if len(enclosing) > 0 else None
        enclosing.append(candidate)


def _collect_hints(
    candidate: FoldCandidate,
    all_candidates: list[FoldCandidate],
    rows: list[DiffEngineRow],
    hints: list[FoldHint],
) -> None:
    def region_is_unchanged() -> bool:
        return _rows_are_unchanged(
            rows[candidate.context_start_row : candidate.context_end_row]
        )

    def has_ancestor_kind(region_kind: RegionKind) -> bool:
        parent = candidate.parent
        while parent is not None:
            if parent.kind == region_kind:
                return True
            parent = parent.parent
        return False

    if candidate.kind == "class_like":
        if region_is_unchanged():
            hint = _candidate_to_hint(candidate, rows)
            if hint is not None:
                hints.append(hint)
        for child in _child_candidates(candidate, all_candidates):
            if child.kind in {"function_like", "class_like"}:
                _collect_hints(child, all_candidates, rows, hints)
    elif candidate.kind == "function_like":
        if region_is_unchanged():
            hint = _candidate_to_hint(candidate, rows)
            if hint is not None:
                hints.append(hint)
        else:
            for child in _child_candidates(candidate, all_candidates):
                if child.kind in {"function_like", "class_like"}:
                    _collect_hints(child, all_candidates, rows, hints)
    elif candidate.kind == "container":
        if not has_ancestor_kind("function_like") and not (
            has_ancestor_kind("class_like")
        ):
            if region_is_unchanged():
                hint = _candidate_to_hint(candidate, rows)
                if hint is not None:
                    hints.append(hint)
            else:
                for child in _child_candidates(candidate, all_candidates):
                    if child.kind == "container":
                        _collect_hints(child, all_candidates, rows, hints)
    elif candidate.kind == "section":
        if region_is_unchanged():
            hint = _candidate_to_hint(candidate, rows)
            if hint is not None:
                hints.append(hint)
        else:
            for child in _child_candidates(candidate, all_candidates):
                if child.kind == "section":
                    _collect_hints(child, all_candidates, rows, hints)


def _candidate_to_hint(
    candidate: FoldCandidate,
    rows: list[DiffEngineRow],
) -> FoldHint | None:
    hidden_rows = candidate.hidden_end_row - candidate.hidden_start_row
    if hidden_rows < _MIN_HIDDEN_ROWS[candidate.kind]:
        return None
    visible_index = candidate.hidden_start_row - 1
    visible_label = ""
    if 0 <= visible_index < len(rows):
        raw_visible_label = rows[visible_index]["right_text"]
        visible_label = (
            "" if raw_visible_label is None else raw_visible_label.strip()
        )
    if candidate.kind == "section":
        if candidate.label_text is not None:
            label = candidate.label_text
        else:
            label = visible_label
    elif visible_label != "":
        label = visible_label
    elif candidate.label_text is not None:
        label = candidate.label_text
    else:
        label = ""
    return {
        "start_row": candidate.hidden_start_row,
        "end_row": candidate.hidden_end_row,
        "kind": candidate.kind,
        "label": label,
    }


def _collect_top_level_hints(
    root_node: Node,
    source_bytes: bytes,
    right_line_to_row: dict[int, int],
    rows: list[DiffEngineRow],
    existing_hints: list[FoldHint],
) -> list[FoldHint]:
    items = _collect_top_level_items(
        root_node,
        source_bytes,
        right_line_to_row,
    )
    if items == []:
        return []

    existing_ranges = {
        (int(hint["start_row"]), int(hint["end_row"]))
        for hint in existing_hints
    }
    hints: list[FoldHint] = []
    run: list[TopLevelItem] = []

    for item in items:
        if not _rows_are_unchanged(rows[item.start_row : item.end_row]):
            _append_top_level_run_hint(run, rows, existing_ranges, hints)
            run = []
            continue
        if run != []:
            intervening_rows = rows[run[-1].end_row : item.start_row]
            if any(engine_row_has_change(row) for row in intervening_rows):
                _append_top_level_run_hint(run, rows, existing_ranges, hints)
                run = []
        if run != [] and run[-1].label_kind != item.label_kind:
            _append_top_level_run_hint(run, rows, existing_ranges, hints)
            run = []
        run.append(item)

    _append_top_level_run_hint(run, rows, existing_ranges, hints)
    return hints


def _collect_top_level_items(
    root_node: Node,
    source_bytes: bytes,
    right_line_to_row: dict[int, int],
) -> list[TopLevelItem]:
    if root_node.type == "document":
        return _collect_json_top_level_items(
            root_node,
            source_bytes,
            right_line_to_row,
        )

    items: list[TopLevelItem] = []
    for child in root_node.children:
        classified = _classify_top_level_node(child)
        if classified is None:
            continue
        node, label_kind = classified
        start_line, end_line = _node_line_span(node, source_bytes)
        row_span = _lines_to_row_span(
            right_line_to_row,
            start_line,
            end_line,
        )
        if row_span is None:
            continue
        items.append(
            TopLevelItem(
                start_row=row_span[0],
                end_row=row_span[1],
                start_byte=node.start_byte,
                end_byte=node.end_byte,
                label_kind=label_kind,
            )
        )
    return items


def _collect_json_top_level_items(
    root_node: Node,
    source_bytes: bytes,
    right_line_to_row: dict[int, int],
) -> list[TopLevelItem]:
    containers = [
        child
        for child in root_node.children
        if child.is_named and child.type in {"object", "array"}
    ]
    if len(containers) != 1:
        return []

    top_container = containers[0]
    items: list[TopLevelItem] = []
    for child in top_container.children:
        if not child.is_named:
            continue
        label_kind = _json_top_level_label_kind(child)
        if label_kind is None:
            continue
        start_line, end_line = _node_line_span(child, source_bytes)
        row_span = _lines_to_row_span(
            right_line_to_row,
            start_line,
            end_line,
        )
        if row_span is None:
            continue
        items.append(
            TopLevelItem(
                start_row=row_span[0],
                end_row=row_span[1],
                start_byte=child.start_byte,
                end_byte=child.end_byte,
                label_kind=label_kind,
            )
        )
    return items


def _json_top_level_label_kind(node: Node) -> str | None:
    if node.type == "pair":
        return "property"
    if node.type in {
        "object",
        "array",
        "string",
        "number",
        "true",
        "false",
        "null",
    }:
        return "item"
    return None


def _classify_top_level_node(node: Node) -> tuple[Node, str] | None:
    if node.type == "export_statement":
        return node, "declaration"
    label_kind = TOP_LEVEL_NODE_KINDS.get(node.type)
    if label_kind is None:
        return None
    return node, label_kind


def _append_top_level_run_hint(
    run: list[TopLevelItem],
    rows: list[DiffEngineRow],
    existing_ranges: set[tuple[int, int]],
    hints: list[FoldHint],
) -> None:
    if run == []:
        return
    start_row = run[0].start_row
    end_row = run[-1].end_row
    if end_row - start_row < 1:
        return
    if len(run) == 1 and (start_row, end_row) in existing_ranges:
        return
    if not _rows_are_unchanged(rows[start_row:end_row]):
        return
    hints.append(
        {
            "start_row": start_row,
            "end_row": end_row,
            "kind": "top_level",
            "label": _top_level_run_label(run),
        }
    )


def _top_level_run_label(run: list[TopLevelItem]) -> str:
    def plural_label(count: int, noun: str) -> str:
        if count == 1:
            return f"{count} {noun}"
        if noun.endswith("property"):
            return f"{count} {noun.removesuffix('property')}properties"
        return f"{count} {noun}s"

    if all(item.label_kind == "import" for item in run):
        return plural_label(len(run), "unchanged import")
    if len({item.label_kind for item in run}) == 1:
        label_kind = run[0].label_kind
        return plural_label(len(run), f"unchanged {label_kind}")
    return plural_label(len(run), "unchanged top-level declaration")


def _fold_hint_sort_key(hint: FoldHint) -> tuple[int, int]:
    return int(hint["start_row"]), int(hint["end_row"])


def _child_candidates(
    parent: FoldCandidate,
    all_candidates: list[FoldCandidate],
) -> list[FoldCandidate]:
    return sorted(
        (
            candidate
            for candidate in all_candidates
            if candidate.parent is parent
        ),
        key=lambda candidate: (
            candidate.context_start_byte,
            candidate.context_end_byte,
        ),
    )


def _rows_are_unchanged(rows: list[DiffEngineRow]) -> bool:
    return bool(rows) and all(not engine_row_has_change(row) for row in rows)


def _contains(
    outer: FoldCandidate,
    inner: FoldCandidate,
) -> bool:
    return (
        outer.context_start_byte <= inner.context_start_byte
        and outer.context_end_byte >= inner.context_end_byte
        and (
            outer.context_start_byte < inner.context_start_byte
            or outer.context_end_byte > inner.context_end_byte
        )
    )


def _node_line_span(node: Node, source_bytes: bytes) -> tuple[int, int]:
    start_line = node.start_point.row + 1
    end_line = node.end_point.row + 1
    if (
        node.end_byte > node.start_byte
        and node.end_point.column == 0
        and source_bytes[node.end_byte - 1 : node.end_byte] == b"\n"
    ):
        end_line -= 1
    return start_line, max(start_line, end_line)


def _hidden_line_span(
    node: Node,
    source_bytes: bytes,
    starts_below: bool,
) -> tuple[int, int]:
    start_line, end_line = _node_line_span(node, source_bytes)
    if not starts_below:
        start_line += 1
    return start_line, end_line


def _lines_to_row_span(
    right_line_to_row: dict[int, int],
    start_line: int,
    end_line: int,
) -> tuple[int, int] | None:
    start_row = right_line_to_row.get(start_line)
    end_row = right_line_to_row.get(end_line)
    if start_row is None or end_row is None:
        return None
    return start_row, end_row + 1


def _node_text(node: Node, source_bytes: bytes) -> str:
    return source_bytes[node.start_byte : node.end_byte].decode(
        "utf-8", errors="ignore"
    )


def _markdown_heading_level(node: Node) -> int:
    if node.type == "atx_heading":
        for child in node.children:
            if child.type.startswith("atx_h") and child.type.endswith(
                "_marker"
            ):
                return int(
                    child.type.removeprefix("atx_h").removesuffix("_marker")
                )
        return 6
    if node.type == "setext_heading":
        for child in node.children:
            if child.type == "setext_h1_underline":
                return 1
            if child.type == "setext_h2_underline":
                return 2
        return 2
    return 6


@cache
def _load_language_query(
    module_name: str,
    language_attr: str,
    query_path: str,
) -> tuple[Language, Query, frozenset[str]]:
    module = importlib.import_module(module_name)
    language_factory = getattr(module, language_attr)
    language = Language(language_factory())
    query = Query(
        language,
        files("dirdiff").joinpath(query_path).read_text(encoding="utf-8"),
    )
    captures = frozenset(
        query.capture_name(index)
        # The stub declares this property as a method.
        for index in range(query.capture_count)  # type: ignore[call-overload]
    )
    unknown = captures - _FOLD_CAPTURES.keys() - _OTHER_CAPTURES
    assert unknown == frozenset(), f"{query_path} captures unknown {unknown}"
    return language, query, captures
