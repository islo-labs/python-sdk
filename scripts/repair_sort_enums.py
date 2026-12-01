"""Repair Fern's colliding sort identifiers without changing their wire values.

Run after generation, or use --check to reject uncorrected generated output.
"""

from __future__ import annotations

import argparse
import ast
import copy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def repair(tree: ast.Module) -> None:
    for enum in (node for node in tree.body if isinstance(node, ast.ClassDef)):
        members = [
            node
            for node in enum.body
            if isinstance(node, ast.Assign)
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id != "_UNKNOWN"
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ]
        values = [node.value.value for node in members]
        if not values or not any(value.startswith("-") and value[1:] in values for value in values):
            continue
        visitor = next(node for node in enum.body if isinstance(node, ast.FunctionDef) and node.name == "visit")
        cases = [node for node in visitor.body if isinstance(node, ast.If)]
        if len(cases) != len(members):
            raise ValueError(f"Unexpected visitor structure in {enum.name}")
        parameters = []
        for member, case in zip(members, cases, strict=True):
            value = member.value.value
            name = value.removeprefix("-") + ("_desc" if value.startswith("-") else "_asc")
            member.targets[0].id = name.upper()
            case.test.comparators[0].attr = name.upper()
            case.body[0].value.func.id = name
            parameter = copy.deepcopy(visitor.args.args[1])
            parameter.arg = name
            parameters.append(parameter)
        visitor.args.args = [visitor.args.args[0], *parameters, visitor.args.args[-1]]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    changed = []
    for path in sorted((ROOT / "src/islo").rglob("*_request_sort.py")):
        source = path.read_text()
        tree = ast.parse(source)
        before = ast.dump(tree)
        repair(tree)
        if before == ast.dump(tree):
            continue
        changed.append(path.relative_to(ROOT))
        if not args.check:
            path.write_text(source.splitlines()[0] + "\n\n" + ast.unparse(tree) + "\n")
    if changed:
        print("Sort enum repairs " + ("required" if args.check else "applied") + ":")
        print("\n".join(map(str, changed)))
        if args.check:
            print("Run: uv run python scripts/repair_sort_enums.py")
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
