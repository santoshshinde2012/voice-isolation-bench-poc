"""The vibench package graph is a DAG, and the picker stays below the app and the report.

Imports inside functions count. That is how ``picker`` used to reach ``app`` and ``report``
without showing up at module scope.
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
PACKAGE = "vibench"


def _module_name(path: Path) -> str:
    parts = list(path.relative_to(SRC).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _is_type_checking(test: ast.expr) -> bool:
    if isinstance(test, ast.Name):
        return test.id == "TYPE_CHECKING"
    return isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"


def _imports(tree: ast.AST) -> list[ast.Import | ast.ImportFrom]:
    found: list[ast.Import | ast.ImportFrom] = []

    def walk(node: ast.AST) -> None:
        if isinstance(node, ast.If) and _is_type_checking(node.test):
            for statement in node.orelse:
                walk(statement)
            return
        if isinstance(node, ast.Import | ast.ImportFrom):
            found.append(node)
        for child in ast.iter_child_nodes(node):
            walk(child)

    walk(tree)
    return found


def _from_base(current: str, node: ast.ImportFrom) -> str:
    if node.level == 0:
        return node.module or ""
    parts = current.split(".")
    if node.level > len(parts):
        return ""
    prefix = parts[: len(parts) - node.level]
    if node.module:
        prefix.extend(node.module.split("."))
    return ".".join(prefix)


def _targets(current: str, node: ast.Import | ast.ImportFrom, modules: set[str]) -> list[str]:
    if isinstance(node, ast.Import):
        names = [alias.name for alias in node.names]
    else:
        base = _from_base(current, node)
        names = [base] if base else []
        for alias in node.names:
            if alias.name == "*":
                continue
            names.append(f"{base}.{alias.name}" if base else alias.name)
    resolved: list[str] = []
    for name in names:
        if name not in modules:
            continue
        parts = name.split(".")
        for index in range(1, len(parts) + 1):
            parent = ".".join(parts[:index])
            if parent in modules and parent != current:
                resolved.append(parent)
    return resolved


def _package(module: str) -> str | None:
    parts = module.split(".")
    if len(parts) < 2 or parts[0] != PACKAGE:
        return None
    return parts[1]


def import_graph() -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    """Return ``(module_graph, package_graph)`` of internal imports."""
    files = [path for path in (SRC / PACKAGE).rglob("*.py")]
    modules = {_module_name(path) for path in files}
    module_graph: dict[str, set[str]] = {name: set() for name in modules}
    for path in files:
        current = _module_name(path)
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in _imports(tree):
            for target in _targets(current, node, modules):
                module_graph[current].add(target)
    package_graph: dict[str, set[str]] = {}
    for source, targets in module_graph.items():
        source_package = _package(source)
        if source_package is None:
            continue
        package_graph.setdefault(source_package, set())
        for target in targets:
            target_package = _package(target)
            if target_package is not None and target_package != source_package:
                package_graph[source_package].add(target_package)
                package_graph.setdefault(target_package, set())
    return module_graph, package_graph


def _cycles(graph: dict[str, set[str]]) -> list[list[str]]:
    color = dict.fromkeys(graph, 0)
    found: list[list[str]] = []

    def visit(node: str, stack: list[str]) -> None:
        color[node] = 1
        stack.append(node)
        for nxt in sorted(graph.get(node, ())):
            if color.get(nxt, 0) == 0:
                visit(nxt, stack)
            elif color.get(nxt) == 1:
                found.append([*stack[stack.index(nxt) :], nxt])
        stack.pop()
        color[node] = 2

    for node in sorted(graph):
        if color[node] == 0:
            visit(node, [])
    return found


def test_modules_and_packages_are_acyclic() -> None:
    modules, packages = import_graph()
    module_cycles = _cycles(modules)
    package_cycles = _cycles(packages)
    assert module_cycles == []
    assert package_cycles == []
    assert "picker" in packages["report"]
    assert "picker" in packages["app"]


def test_picker_does_not_import_app_or_report() -> None:
    _modules, packages = import_graph()
    assert "app" not in packages["picker"]
    assert "report" not in packages["picker"]
