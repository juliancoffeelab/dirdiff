from __future__ import annotations

import ast
import re
import sys
import tempfile
import time
import tomllib
from argparse import Namespace
from collections.abc import Iterator, Sequence
from contextlib import redirect_stdout
from dataclasses import dataclass
from io import StringIO
from pathlib import Path
from typing import ClassVar, Protocol, override

import mypy.build
import mypy.dmypy.client
import mypy.dmypy_server
import mypy.find_sources
import mypy.options
from mypy.errors import CompileError

TRUTHY_CODE = "SBT001"
OR_FALLBACK_CODE = "SBT002"
OBJECT_ANNOTATION_CODE = "SBT003"
BOOL_INSTANCE = "builtins.bool"
OBJECT_INSTANCE = "builtins.object"
SBT_CACHE_DIR = Path(".sbt") / "mypy_cache"

__all__ = ["StrictBoolPlugin"]


class _OptionRegistrar(Protocol):
    def add_option(
        self,
        name: str,
        *,
        default: str,
        parse_from_config: bool,
        help: str,
    ) -> None: ...


@dataclass(frozen=True)
class Diagnostic:
    path: str
    line: int
    column: int
    code: str
    message: str

    def flake8_error(self) -> tuple[int, int, str, type[StrictBoolPlugin]]:
        return (
            self.line,
            self.column,
            f"{self.code} {self.message}",
            StrictBoolPlugin,
        )


class StrictBoolPlugin:
    name = "dirdiff-strict-bool"
    version = "0.2.0"
    _enabled_codes = frozenset(
        {TRUTHY_CODE, OR_FALLBACK_CODE, OBJECT_ANNOTATION_CODE}
    )
    _flake8_paths: Sequence[str] = ()
    _mypy_config = Path("pyproject.toml")
    _diagnostics_by_path: ClassVar[dict[str, list[Diagnostic]]] = {}
    _has_checked = False

    def __init__(self, tree: ast.AST, filename: str) -> None:
        self.filename = filename

    @classmethod
    def add_options(cls, parser: _OptionRegistrar) -> None:
        parser.add_option(
            "--sbt-mypy-config",
            default="pyproject.toml",
            parse_from_config=True,
            help="Path to pyproject.toml containing [tool.mypy].",
        )

    @classmethod
    def parse_options(cls, options: Namespace) -> None:
        filenames = getattr(options, "filenames", ())
        if isinstance(filenames, list | tuple):
            cls._flake8_paths = tuple(str(filename) for filename in filenames)
        else:
            cls._flake8_paths = ()
        cls._enabled_codes = _enabled_codes_from_options(options=options)
        cls._mypy_config = Path(str(options.sbt_mypy_config))
        # The one-pass flag lives in one process: every flake8 worker would run
        # its own whole-program mypy build and dmypy daemon.
        if len(cls._enabled_codes) > 0 and (
            options.jobs.is_auto or options.jobs.n_jobs > 1
        ):
            raise ValueError(
                "SBT checks need `flake8 --jobs 1` (as `make flake-sbt` runs "
                "them); deselect SBT to run other checks in parallel"
            )

    def run(self) -> Iterator[tuple[int, int, str, type[StrictBoolPlugin]]]:
        plugin_type = type(self)
        if len(plugin_type._enabled_codes) == 0:
            return

        path = str(Path(self.filename).resolve())
        if not plugin_type._has_checked:
            # Flake8 makes one instance per file; the first one runs a single
            # mypy+dmypy pass over all inputs and later instances reuse it.

            def _group_diagnostics(
                diagnostics: Sequence[Diagnostic],
            ) -> dict[str, list[Diagnostic]]:
                grouped: dict[str, list[Diagnostic]] = {}
                for diagnostic in diagnostics:
                    grouped.setdefault(diagnostic.path, []).append(diagnostic)
                return grouped

            paths = plugin_type._flake8_paths or (path,)
            diagnostics = _collect_diagnostics(
                paths=paths,
                config_path=plugin_type._mypy_config,
                enabled_codes=plugin_type._enabled_codes,
            )
            plugin_type._diagnostics_by_path = _group_diagnostics(diagnostics)
            plugin_type._has_checked = True

        for diagnostic in plugin_type._diagnostics_by_path.get(path, []):
            yield diagnostic.flake8_error()


class StrictBoolVisitor(ast.NodeVisitor):
    def __init__(
        self,
        tree: ast.Module,
        path: str,
        status_file: str,
        enabled_codes: frozenset[str],
    ) -> None:
        self.path = path
        self.status_file = status_file
        self.enabled_codes = enabled_codes
        self.diagnostics: list[Diagnostic] = []
        self._boolean_context = 0
        self._or_parent = 0
        self._condition_expr_ids: set[int] = set()
        self._type_by_span: dict[str, str | None] = {}
        self._type_is_names: set[str] = set()
        self._typing_modules: set[str] = set()
        self._object_names = {"object"}
        self._in_direct_class_body = 0
        for statement in tree.body:
            if isinstance(statement, ast.ImportFrom):
                if statement.module in {"typing", "typing_extensions"}:
                    self._type_is_names.update(
                        alias.asname or alias.name
                        for alias in statement.names
                        if alias.name == "TypeIs"
                    )
                elif statement.module == "builtins":
                    self._object_names.update(
                        alias.asname or alias.name
                        for alias in statement.names
                        if alias.name == "object"
                    )
            elif isinstance(statement, ast.Import):
                self._typing_modules.update(
                    alias.asname or alias.name
                    for alias in statement.names
                    if alias.name in {"typing", "typing_extensions"}
                )

    @override
    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._check_function_annotations(node)
        self._check_type_parameters(node.type_params)
        direct_class_body = self._in_direct_class_body
        self._in_direct_class_body = 0
        for statement in node.body:
            self.visit(statement)
        self._in_direct_class_body = direct_class_body

    @override
    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._check_function_annotations(node)
        self._check_type_parameters(node.type_params)
        direct_class_body = self._in_direct_class_body
        self._in_direct_class_body = 0
        for statement in node.body:
            self.visit(statement)
        self._in_direct_class_body = direct_class_body

    @override
    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._check_type_parameters(node.type_params)
        for decorator in node.decorator_list:
            self.visit(decorator)
        for base in node.bases:
            self.visit(base)
        for keyword in node.keywords:
            self.visit(keyword.value)
        self._in_direct_class_body += 1
        for statement in node.body:
            self.visit(statement)
        self._in_direct_class_body -= 1

    @override
    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        self._check_object_annotation(node.annotation)
        if node.value is not None:
            self.visit(node.value)

    @override
    def visit_TypeAlias(self, node: ast.TypeAlias) -> None:
        self._check_type_parameters(node.type_params)
        self._check_object_annotation(node.value)

    def _check_function_annotations(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> None:
        positional = (*node.args.posonlyargs, *node.args.args)
        narrowed_index = 0
        if (
            self._in_direct_class_body > 0
            and len(positional) > 0
            and positional[0].arg in {"self", "cls"}
        ):
            narrowed_index = 1
        narrowed_argument = (
            positional[narrowed_index]
            if len(positional) > narrowed_index
            else None
        )
        is_type_is = _is_type_is_annotation(
            node.returns,
            type_is_names=self._type_is_names,
            typing_modules=self._typing_modules,
        )
        for argument in (
            *positional,
            *node.args.kwonlyargs,
            node.args.vararg,
            node.args.kwarg,
        ):
            if argument is None or argument.annotation is None:
                continue
            if (
                is_type_is
                and argument is narrowed_argument
                and (
                    _is_object_name(
                        argument.annotation, object_names=self._object_names
                    )
                    or self._annotation_type(argument.annotation)
                    == OBJECT_INSTANCE
                )
            ):
                continue
            self._check_object_annotation(argument.annotation)
        if node.returns is not None:
            self._check_object_annotation(node.returns)
        for default in (*node.args.defaults, *node.args.kw_defaults):
            if default is not None:
                self.visit(default)
        for decorator in node.decorator_list:
            self.visit(decorator)

    def _check_type_parameters(self, parameters: list[ast.type_param]) -> None:
        for parameter in parameters:
            if (
                isinstance(parameter, ast.TypeVar)
                and parameter.bound is not None
            ):
                self._check_object_annotation(parameter.bound)
            if (
                isinstance(
                    parameter, ast.TypeVar | ast.ParamSpec | ast.TypeVarTuple
                )
                and parameter.default_value is not None
            ):
                self._check_object_annotation(parameter.default_value)

    def _check_object_annotation(self, annotation: ast.expr) -> None:
        if OBJECT_ANNOTATION_CODE not in self.enabled_codes:
            return
        type_text = self._annotation_type(annotation)
        has_object_name = any(
            _is_object_name(child, object_names=self._object_names)
            for child in ast.walk(annotation)
        )
        if has_object_name or (
            type_text is not None and OBJECT_INSTANCE in type_text
        ):
            self._add(
                annotation,
                OBJECT_ANNOTATION_CODE,
                "builtins.object is forbidden outside a TypeIs parameter",
            )

    def _annotation_type(self, annotation: ast.expr) -> str | None:
        return self._expression_type(annotation)

    @override
    def visit_If(self, node: ast.If) -> None:
        self._check_boolean_condition(node.test)
        self.generic_visit(node)

    @override
    def visit_While(self, node: ast.While) -> None:
        self._check_boolean_condition(node.test)
        self.generic_visit(node)

    @override
    def visit_Assert(self, node: ast.Assert) -> None:
        self._check_boolean_condition(node.test)
        self.generic_visit(node)

    @override
    def visit_BoolOp(self, node: ast.BoolOp) -> None:
        is_or = isinstance(node.op, ast.Or)
        if (
            is_or
            and OR_FALLBACK_CODE in self.enabled_codes
            and self._boolean_context == 0
            and self._or_parent == 0
            and id(node) not in self._condition_expr_ids
            and not self._is_boolean_operation(node)
        ):
            self._add(
                node,
                OR_FALLBACK_CODE,
                "avoid value fallback with 'or'; make the fallback explicit",
            )

        if is_or:
            self._or_parent += 1
        self.generic_visit(node)
        if is_or:
            self._or_parent -= 1

    def _check_boolean_condition(self, expression: ast.expr) -> None:
        self._boolean_context += 1
        self._check_bool_expr(expression)
        self._boolean_context -= 1

    def _check_bool_expr(self, expression: ast.expr) -> None:
        self._condition_expr_ids.add(id(expression))
        if isinstance(expression, ast.BoolOp):
            for value in expression.values:
                self._check_bool_expr(value)
            return
        if isinstance(expression, ast.UnaryOp) and isinstance(
            expression.op, ast.Not
        ):
            self._check_bool_expr(expression.operand)
            return
        if isinstance(expression, ast.Compare):
            return
        if (
            self._is_bool_type(expression)
            or TRUTHY_CODE not in self.enabled_codes
        ):
            return
        self._add(
            expression,
            TRUTHY_CODE,
            "implicit truthiness is forbidden; use an explicit bool expression",
        )

    def _is_boolean_operation(self, expression: ast.expr) -> bool:
        if isinstance(expression, ast.BoolOp):
            return all(
                self._is_boolean_operation(value) for value in expression.values
            )
        if isinstance(expression, ast.UnaryOp) and isinstance(
            expression.op, ast.Not
        ):
            return self._is_boolean_operation(expression.operand)
        if isinstance(expression, ast.Compare):
            return True
        return self._is_bool_type(expression)

    def _is_bool_type(self, expression: ast.expr) -> bool:
        type_text = self._expression_type(expression)
        return type_text is not None and _is_bool_type_text(type_text)

    def _expression_type(self, expression: ast.expr) -> str | None:
        # dmypy expects the AST's exact byte span with a one-based start column.
        assert expression.end_lineno is not None
        assert expression.end_col_offset is not None
        location = (
            f"{self.path}:{expression.lineno}:{expression.col_offset + 1}:"
            f"{expression.end_lineno}:{expression.end_col_offset}"
        )
        if location not in self._type_by_span:
            self._type_by_span[location] = _inspect_type(
                status_file=self.status_file,
                location=location,
            )
        return self._type_by_span[location]

    def _add(self, expression: ast.expr, code: str, message: str) -> None:
        self.diagnostics.append(
            Diagnostic(
                path=self.path,
                line=expression.lineno,
                column=expression.col_offset,  # zero-based, unlike dmypy's
                code=code,
                message=message,
            )
        )


def _collect_diagnostics(
    paths: Sequence[str],
    config_path: Path,
    enabled_codes: frozenset[str],
) -> list[Diagnostic]:
    started = time.monotonic()
    options = _read_pyproject_options(config_path=config_path)
    expanded_paths = _expand_python_paths(paths=paths, options=options)
    if len(expanded_paths) == 0:
        return []

    options.incremental = True
    options.cache_fine_grained = True
    options.cache_dir = str(SBT_CACHE_DIR)
    sources = mypy.find_sources.create_source_list(
        paths=expanded_paths,
        options=options,
        allow_empty_dir=False,
    )
    try:
        mypy.build.build(
            sources=sources,
            options=options,
            stdout=StringIO(),
            stderr=StringIO(),
        )
    except CompileError as error:
        # SBT reads the types mypy infers, so it checks nothing without a clean
        # build; reporting the type errors themselves is mypy's job.
        raise RuntimeError(
            "SBT needs a clean mypy build:\n" + "\n".join(error.messages)
        ) from error

    with tempfile.TemporaryDirectory(prefix="dirdiff-sbt-") as temporary_dir:
        status_file = str(Path(temporary_dir) / "dmypy.json")
        daemon_options = _read_pyproject_options(config_path=config_path)
        daemon_options.incremental = True
        daemon_options.local_partial_types = True
        daemon_options.cache_fine_grained = True
        daemon_options.use_fine_grained_cache = True
        daemon_options.cache_dir = str(SBT_CACHE_DIR)
        result = mypy.dmypy_server.daemonize(
            daemon_options,
            status_file,
            # The daemon is detached, so a flake8 killed before its `stop`
            # request would leave it running; idle, it exits by itself.
            timeout=60,
            log_file=None,
        )
        if result != 0:
            raise RuntimeError(
                f"SBT could not start dmypy: exit status {result}"
            )
        with redirect_stdout(StringIO()):
            mypy.dmypy.client.wait_for_server(status_file)
        try:
            response = mypy.dmypy.client.request(
                status_file,
                "check",
                files=list(expanded_paths),
                export_types=True,
            )
            if response.get("status") != 0:
                raise RuntimeError(
                    "SBT needs a clean mypy run:\n"
                    f"{response.get('out', '')}{response.get('err', '')}"
                )

            diagnostics: list[Diagnostic] = []
            for raw_path in expanded_paths:
                path = Path(raw_path).resolve()
                tree = ast.parse(path.read_text(), filename=str(path))
                visitor = StrictBoolVisitor(
                    tree=tree,
                    path=str(path),
                    status_file=status_file,
                    enabled_codes=enabled_codes,
                )
                visitor.visit(tree)
                diagnostics.extend(visitor.diagnostics)
        finally:
            mypy.dmypy.client.request(status_file, "stop", timeout=5)

    diagnostics.sort(
        key=lambda item: (item.path, item.line, item.column, item.code)
    )
    print(
        f"SBT debug: checked {len(expanded_paths)} files in "
        f"{time.monotonic() - started:.3f}s",
        file=sys.stderr,
    )
    return diagnostics


def _inspect_type(status_file: str, location: str) -> str | None:
    response = mypy.dmypy.client.request(
        status_file,
        "inspect",
        show="type",
        location=location,
        verbosity=2,
        limit=0,
        include_span=False,
        include_kind=False,
        include_object_attrs=False,
        union_attrs=False,
        force_reload=False,
    )
    if response.get("status") != 0:
        return None
    output = response.get("out")
    if not isinstance(output, str):
        return None
    output = output.removesuffix("\n")
    if output.startswith('"') and output.endswith('"'):
        return output[1:-1]
    return output


def _is_bool_type_text(type_text: str) -> bool:
    def is_bool_atom(item: str) -> bool:
        if item == BOOL_INSTANCE:
            return True
        if not item.startswith("Literal[") or not item.endswith("]"):
            return False
        values = item.removeprefix("Literal[").removesuffix("]").split(", ")
        return len(values) > 0 and all(
            value in {"True", "False"} for value in values
        )

    return all(is_bool_atom(item) for item in type_text.split(" | "))


def _is_type_is_annotation(
    annotation: ast.expr | None,
    *,
    type_is_names: set[str],
    typing_modules: set[str],
) -> bool:
    if not isinstance(annotation, ast.Subscript):
        return False
    constructor = annotation.value
    return (
        isinstance(constructor, ast.Name) and constructor.id in type_is_names
    ) or (
        isinstance(constructor, ast.Attribute)
        and constructor.attr == "TypeIs"
        and isinstance(constructor.value, ast.Name)
        and constructor.value.id in typing_modules
    )


def _is_object_name(annotation: ast.AST, *, object_names: set[str]) -> bool:
    return (
        isinstance(annotation, ast.Name) and annotation.id in object_names
    ) or (
        isinstance(annotation, ast.Attribute)
        and annotation.attr == "object"
        and isinstance(annotation.value, ast.Name)
        and annotation.value.id == "builtins"
    )


def _enabled_codes_from_options(options: Namespace) -> frozenset[str]:
    def _option_code_prefixes(
        options: Namespace, names: Sequence[str]
    ) -> set[str]:
        prefixes: set[str] = set()
        for name in names:
            raw_value = getattr(options, name, ())
            if isinstance(raw_value, str):
                prefixes.add(raw_value)
            elif isinstance(raw_value, list | tuple | set | frozenset):
                prefixes.update(
                    item for item in raw_value if isinstance(item, str)
                )
        return prefixes

    selected = _option_code_prefixes(
        options=options, names=("select", "extend_select")
    )
    ignored = _option_code_prefixes(
        options=options, names=("ignore", "extend_ignore")
    )
    codes = {TRUTHY_CODE, OR_FALLBACK_CODE, OBJECT_ANNOTATION_CODE}
    if len(selected) > 0:
        codes = {
            code
            for code in codes
            if any(code.startswith(prefix) for prefix in selected)
        }
    if len(ignored) > 0:
        codes = {
            code
            for code in codes
            if not any(code.startswith(prefix) for prefix in ignored)
        }
    return frozenset(codes)


def _expand_python_paths(
    paths: Sequence[str], options: mypy.options.Options
) -> list[str]:
    exclude_patterns = [re.compile(pattern) for pattern in options.exclude]
    expanded: list[str] = []
    for raw_path in paths:
        path = Path(raw_path)
        candidates = path.rglob("*.py") if path.is_dir() else (path,)
        for candidate in candidates:
            candidate_text = str(candidate)
            if candidate.suffix == ".py" and not any(
                pattern.search(candidate_text) is not None
                for pattern in exclude_patterns
            ):
                expanded.append(candidate_text)
    return expanded


def _read_pyproject_options(config_path: Path) -> mypy.options.Options:
    options = mypy.options.Options()
    if not config_path.exists():
        return options
    config = tomllib.loads(config_path.read_text())
    tool = config.get("tool")
    if not isinstance(tool, dict):
        return options
    mypy_config = tool.get("mypy")
    if not isinstance(mypy_config, dict):
        return options
    python_version = mypy_config.get("python_version")
    if isinstance(python_version, str):
        major, minor = python_version.split(".", maxsplit=1)
        options.python_version = (int(major), int(minor))
    exclude = mypy_config.get("exclude")
    if isinstance(exclude, list):
        options.exclude = [item for item in exclude if isinstance(item, str)]
    if mypy_config.get("strict") is True:
        _set_strict_options(options)
    return options


def _set_strict_options(options: mypy.options.Options) -> None:
    options.check_untyped_defs = True
    options.disallow_any_generics = True
    options.disallow_incomplete_defs = True
    options.disallow_subclassing_any = True
    options.disallow_untyped_calls = True
    options.disallow_untyped_decorators = True
    options.disallow_untyped_defs = True
    options.implicit_optional = False
    options.strict_equality = True
    options.warn_redundant_casts = True
    options.warn_return_any = True
    options.warn_unused_ignores = True
