"""Helpers that make generated schema files deterministic: the same tenant always produces byte-identical files."""

import re
import sys
from collections.abc import Iterable
from typing import Any

_FROM_IMPORT = re.compile(r"^from\s+(\S+)\s+import\s+(.+)$")
_IMPORT = re.compile(r"^import\s+(.+)$")

_STDLIB, _THIRD_PARTY, _LOCAL = range(3)


def _section(module: str) -> int:
    if module.startswith("."):
        return _LOCAL
    if module.split(".")[0] in sys.stdlib_module_names:
        return _STDLIB
    return _THIRD_PARTY


def _module_sort_key(module: str) -> tuple:
    """Alphabetical by dotted path, compared part by part so a parent module always sorts before its children
    (liminal.orm < liminal.orm.column < liminal.orm_extras). Relative imports go furthest first (... before ..)."""
    dots = len(module) - len(module.lstrip("."))
    return (-dots, tuple(part.lower() for part in module.lstrip(".").split(".")))


def _name_sort_key(name: str) -> tuple:
    """isort's order-by-type: CONSTANTS, then Classes, then functions and variables; alphabetical within each."""
    imported = name.split(" as ")[0].strip()
    if imported.isupper() and len(imported) > 1:
        rank = 0
    elif imported[:1].isupper():
        rank = 1
    else:
        rank = 2
    return (rank, imported.lower(), imported, name)


def render_imports(statements: Iterable[str]) -> str:
    """Render import statements as one deterministic, isort-style block.

    Statements are de-duplicated; `from` imports of the same module are merged into one line with sorted names.
    They are grouped into standard library, third party (including liminal) and local relative imports, with a blank
    line between groups. Within a group, `import x` lines come before `from x import y` lines, each sorted by module.
    """
    plain: set[str] = set()
    from_imports: dict[str, set[str]] = {}
    for statement in statements:
        statement = statement.strip()
        if not statement:
            continue
        if match := _FROM_IMPORT.match(statement):
            module, names = match.groups()
            from_imports.setdefault(module, set()).update(
                " ".join(n.split()) for n in names.split(",") if n.strip()
            )
        elif match := _IMPORT.match(statement):
            plain.update(" ".join(m.split()) for m in match.group(1).split(","))
        else:
            raise ValueError(f"Not an import statement: {statement!r}")

    sections: list[list[str]] = [[] for _ in range(3)]
    for module in sorted(plain, key=lambda m: _module_sort_key(m.split(" as ")[0])):
        sections[_section(module)].append(f"import {module}")
    for module in sorted(from_imports, key=_module_sort_key):
        names = ", ".join(sorted(from_imports[module], key=_name_sort_key))
        sections[_section(module)].append(f"from {module} import {names}")
    return "\n\n".join("\n".join(lines) for lines in sections if lines)


def deterministic_repr(value: Any) -> str:
    """repr() that writes sets in sorted order, so generated code doesn't depend on Python's hash seed."""
    if isinstance(value, set | frozenset):
        if not value:
            return "set()" if isinstance(value, set) else "frozenset()"
        items = ", ".join(sorted(deterministic_repr(v) for v in value))
        return f"{{{items}}}" if isinstance(value, set) else f"frozenset({{{items}}})"
    if isinstance(value, list):
        return f"[{', '.join(deterministic_repr(v) for v in value)}]"
    if isinstance(value, dict):
        items = ", ".join(
            f"{deterministic_repr(k)}: {deterministic_repr(v)}"
            for k, v in value.items()
        )
        return f"{{{items}}}"
    return repr(value)
