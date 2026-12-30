"""Operations on where things are and who may use them. Effects:
  {"op": "moved", "pairs": [[from, to], ...]}         a rename or a move of files or folders, with all they hold
  {"op": "folder_made", "paths": [...]}
  {"op": "removed", "paths": [...], "permanent": bool}  permanent: the trash is not enough
  {"op": "permissions", "paths": [...], "change": "executable" | "not_executable" | "read_only" | "writable"}
"""
from __future__ import annotations

from .tree import OPERATIONS, BadCase, checker, make_parents, under

CHANGES = ("executable", "not_executable", "read_only", "writable")


def _present(tree: dict, path: str) -> list:
    if path not in tree:
        raise BadCase(f"not there: {path}")
    return [p for p in tree if under(p, path)]


def moved(tree: dict, effect: dict) -> None:
    for source, target in effect["pairs"]:
        paths = _present(tree, source)
        if target in tree or under(target, source):
            raise BadCase(f"taken: {target}")
        make_parents(tree, target)
        for path in paths:
            tree[target + path[len(source):]] = tree.pop(path)


def folder_made(tree: dict, effect: dict) -> None:
    for path in effect["paths"]:
        if path in tree:
            raise BadCase(f"taken: {path}")
        make_parents(tree, path)
        tree[path] = {"type": "dir", "mode": None}


def removed(tree: dict, effect: dict) -> None:
    for path in effect["paths"]:
        for gone in _present(tree, path):
            del tree[gone]


def permissions(tree: dict, effect: dict) -> None:
    if effect["change"] not in CHANGES:
        raise BadCase(f"unknown change: {effect['change']}")
    for path in effect["paths"]:
        _present(tree, path)
        if tree[path]["type"] != "file" or "change" in tree[path]:
            raise BadCase(f"no single change of one file: {path}")
        tree[path] = tree[path] | {"change": effect["change"]}


OPERATIONS.update(moved=moved, folder_made=folder_made, removed=removed, permissions=permissions)
CHECKERS = {name: checker(name, (name,)) for name in ("moved", "folder_made", "removed", "permissions")}

__all__ = ["CHANGES", "CHECKERS"]
