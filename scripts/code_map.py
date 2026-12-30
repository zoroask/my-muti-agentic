"""Map of the project's Python code: what is defined where, and who uses it.

    python scripts/code_map.py                     # outline of every Python file
    python scripts/code_map.py scripts tests       # outline of some folders or files
    python scripts/code_map.py --find NAME         # definitions and every use of a name
    python scripts/code_map.py --file scripts/x.py # one file: outline, importers, text mentions

Read the map first, then open only the lines it points to. It parses the files
fresh each run, so there is no index to go stale. No model, no network, no install.

Uses are split in two: "sure" (same file, or an import that points to the
definition) and "maybe" (matched by name only). A name with no definition lists
every match as "maybe". A local variable with the same name counts as a use.
Names built at run time (getattr, strings) are not seen, so search the text
before a delete or a rename.
"""

from __future__ import annotations

import argparse
import ast
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP = {"references", "runs", "node_modules", "__pycache__", ".git", ".venv", "venv"}
TEXT = {".md", ".json", ".yml", ".yaml", ".toml", ".html", ".js", ".mjs", ".ts", ".tsx", ".jsx", ".ps1", ".sh", ".txt"}
TEXT_MAX = 2_000_000  # bytes; larger text files are not searched
DEFS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


@dataclass
class Definition:
    name: str  # dotted inside the file, e.g. "Store.save"
    line: int
    end: int
    head: str
    doc: str
    value: bool = False  # a module constant or class attribute; not in the outline


@dataclass
class Use:
    name: str
    line: int
    where: str  # enclosing definition, or "module level"
    kind: str  # call, reference, write or import
    base: str  # "" for a plain name, else the text before the last dot


@dataclass
class Module:
    path: str
    lines: int
    defs: list[Definition] = field(default_factory=list)
    uses: list[Use] = field(default_factory=list)
    # local name -> every (dotted module, name inside it or "") it can come from
    imports: dict[str, list[tuple[str, str]]] = field(default_factory=dict)
    error: str = ""


def project_files(root: Path) -> list[str]:
    """Tracked and new files, without ignored ones; a plain walk outside git."""
    try:
        out = subprocess.run(["git", "-c", "core.quotepath=off", "ls-files", "-z", "-co", "--exclude-standard"], cwd=root,
                             capture_output=True, check=True, timeout=30).stdout.decode("utf-8", "replace")
        names = out.split("\0")
    except (OSError, subprocess.SubprocessError):
        names = [p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()]
    return sorted({n for n in names if n and not SKIP & set(n.split("/")) and (root / n).is_file()})


def head_of(node: ast.AST) -> str:
    if isinstance(node, ast.ClassDef):
        bases = ", ".join(ast.unparse(b) for b in node.bases)
        return f"class {node.name}({bases})" if bases else f"class {node.name}"
    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    returns = f" -> {ast.unparse(node.returns)}" if node.returns else ""
    return f"{prefix} {node.name}({ast.unparse(node.args)}){returns}"


class Reader(ast.NodeVisitor):
    def __init__(self, module: Module) -> None:
        self.module = module
        self.stack: list[str] = []
        self.calls: set[int] = set()
        self.functions = 0  # how many functions we are inside
        self.shared: set[str] = set()  # names declared `global` or `nonlocal`

    def visit_definition(self, node) -> None:
        for outer in node.decorator_list:
            self.visit(outer)
        doc = (ast.get_docstring(node) or "").strip().split("\n")[0]
        self.stack.append(node.name)
        self.module.defs.append(Definition(".".join(self.stack), node.lineno, node.end_lineno or node.lineno, head_of(node), doc))
        inside = not isinstance(node, ast.ClassDef)
        self.functions += inside
        for name, value in ast.iter_fields(node):
            if name != "decorator_list":
                for child in value if isinstance(value, list) else [value]:
                    if isinstance(child, ast.AST):
                        self.visit(child)
        self.functions -= inside
        self.stack.pop()

    visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef = visit_definition

    def use(self, name: str, node: ast.AST, kind: str, base: str = "") -> None:
        self.module.uses.append(Use(name, node.lineno, ".".join(self.stack) or "module level", kind, base))

    def visit_Call(self, node: ast.Call) -> None:
        self.calls.add(id(node.func))
        self.generic_visit(node)

    def kind(self, node) -> str:
        if not isinstance(node.ctx, ast.Load):
            return "write"
        return "call" if id(node) in self.calls else "reference"

    def visit_Global(self, node) -> None:
        self.shared.update(node.names)

    visit_Nonlocal = visit_Global

    def visit_Name(self, node: ast.Name) -> None:
        dotted = ".".join([*self.stack, node.id])
        if isinstance(node.ctx, ast.Load) or node.id in self.shared:
            self.use(node.id, node, self.kind(node))
        elif not self.functions and all(d.name != dotted for d in self.module.defs):
            self.module.defs.append(Definition(dotted, node.lineno, node.lineno, f"{node.id} = ...", "", True))
        elif not self.functions:
            self.use(node.id, node, "write")

    def visit_Attribute(self, node: ast.Attribute) -> None:
        self.use(node.attr, node, self.kind(node), ast.unparse(node.value))
        self.visit(node.value)

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self.module.imports.setdefault(alias.asname or alias.name, []).append((alias.name, ""))

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        folder = self.module.path.split("/")[:-1]
        parts = folder[: len(folder) - node.level + 1] if node.level else []
        source = ".".join([*parts, *(node.module or "").split(".")]).strip(".")
        for alias in node.names:
            self.module.imports.setdefault(alias.asname or alias.name, []).append((source, alias.name))
            self.use(alias.name, alias, "import", source)


def read_module(root: Path, path: str) -> Module:
    try:
        text = (root / path).read_text(encoding="utf-8-sig")
        module = Module(path, text.count("\n") + 1)
        Reader(module).visit(ast.parse(text))
    except (OSError, UnicodeDecodeError, SyntaxError, ValueError, RecursionError) as error:
        return Module(path, 0, error=f"{type(error).__name__}: {error}")
    return module


def points_to(dotted: str, path: str) -> bool:
    """True when an import of `dotted` can mean the file `path`.

    A bare `import auto_status` counts too: scripts and hooks import siblings
    after they add their folder to sys.path.
    """
    target = path[: -len("/__init__.py")] if path.endswith("/__init__.py") else path.removesuffix(".py")
    wanted = dotted.replace(".", "/")
    return bool(wanted) and (target == wanted or target.endswith("/" + wanted))


def is_sure(use: Use, module: Module, definition: Definition, home: Module) -> bool:
    """The use is tied to this definition by its file or by an import."""
    owner, _, last = definition.name.rpartition(".")
    if use.kind == "import":
        return not owner and points_to(use.base, home.path)
    if not use.base:
        if owner:  # nested: seen from its own scope, and from functions inside an outer function
            deeper = use.where.startswith(owner + ".") and all(d.name != owner or not d.head.startswith("class") for d in home.defs)
            return module is home and (use.where == owner or deeper)
        sources = module.imports.get(use.name)
        if sources:
            return any(points_to(source, home.path) and name == last for source, name in sources)
        return module is home
    if use.base in ("self", "cls"):
        return module is home and bool(owner) and use.where.split(".")[0] == owner.split(".")[0]
    if owner:  # Class.method
        return (module is home and use.base == owner) or any(
            name == owner and points_to(source, home.path) for source, name in module.imports.get(use.base, []))
    return any(points_to(".".join(filter(None, pair)), home.path) for pair in module.imports.get(use.base, []))


def outline(module: Module) -> list[str]:
    if module.error:
        return [f"{module.path}  NOT READ: {module.error}"]
    lines = [f"{module.path}  ({module.lines} lines)"]
    for item in (d for d in module.defs if not d.value):
        depth = item.name.count(".") + 1
        doc = f"  # {item.doc[:90]}" if item.doc else ""
        lines.append(f"{'  ' * depth}{item.line}-{item.end}  {item.head}{doc}")
    return lines


def may_be(use: Use, module: Module, paths: list[str]) -> bool:
    """Not tied to the definition, but not ruled out by an import from elsewhere."""
    if use.kind == "import":
        sources = [(use.base, use.name)]
    elif use.base:
        if not use.base.replace(".", "").isidentifier():
            return True  # the result of a call or an index: its type is unknown
        sources = module.imports.get(use.base) or module.imports.get(use.base.split(".")[0])
        if not sources:
            return True  # an object: its type is unknown
    elif use.name in module.imports:
        sources = module.imports[use.name]
    else:
        return "*" in module.imports
    return any(points_to(source, path) for source, _ in sources for path in paths)


def find(modules: list[Module], name: str) -> list[str]:
    """Definitions of `name` (also `Class.name` or `module.name`) and its uses, sure ones first."""
    head, _, last = name.rpartition(".")
    homes = [(m, d) for m in modules for d in m.defs if d.name == name or d.name.endswith("." + name)]
    if not homes and head:
        homes = [(m, d) for m in modules for d in m.defs if d.name == last and points_to(head, m.path)]
    paths = [m.path for m in modules]
    lines = [f"DEFINED={len(homes)}"]
    lines += [f"  {m.path}:{d.line}-{d.end}  {d.name}  {d.head}" for m, d in homes]
    sure: list[str] = []
    maybe: list[str] = []
    for module in modules:
        for use in module.uses:
            # `from x import name as other`: follow the new name back.
            if use.name != last and (use.base or all(n != last for _, n in module.imports.get(use.name, []))):
                continue
            text = f"  {module.path}:{use.line}  {use.kind} in {use.where}"
            if any(is_sure(use, module, d, m) for m, d in homes):
                sure.append(text)
            elif not homes or (not use.base and any(m is module for m, _ in homes)) or may_be(use, module, paths):
                maybe.append(text + (f"  ({use.base[:40]}.{use.name})" if use.base and use.kind != "import" else ""))
    lines += [f"USED={len(sure)} (sure)", *sure]
    lines += [f"MAYBE={len(maybe)} (same name, owner unknown)", *maybe]
    return lines


def mentions(root: Path, files: list[str], path: str) -> list[str]:
    """Scripts, commands, docs and settings that name this file: they break on a rename."""
    needle, found = path.rpartition("/")[2], []
    for name in files:
        target = root / name
        if target.suffix.lower() not in TEXT | {".py"} or name == path or target.stat().st_size > TEXT_MAX:
            continue
        for number, line in enumerate(target.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if needle in line:
                found.append(f"  {name}:{number}")
    return found


def about_file(root: Path, files: list[str], modules: list[Module], path: str) -> list[str]:
    module = next(m for m in modules if m.path == path)
    importers = [m.path for m in modules if m is not module and any(
        points_to(source, path) or points_to(".".join(filter(None, (source, name))), path)
        for pairs in m.imports.values() for source, name in pairs)]
    named = mentions(root, files, path)
    return [*outline(module), f"IMPORTED_BY={len(importers)}", *(f"  {p}" for p in importers),
            f"NAMED_IN_TEXT={len(named)}", *named]


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("paths", nargs="*", help="folders or files to outline (default: all)")
    parser.add_argument("--find", metavar="NAME", help="function, class, Class.method or module.function")
    parser.add_argument("--file", metavar="PATH", help="one Python file")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    root = root.resolve()
    files = project_files(root)

    def relative(value: str) -> str:
        target = (root / value).resolve()
        if not target.is_relative_to(root):
            parser.error(f"outside the project: {value}")
        return target.relative_to(root).as_posix()

    wanted = [relative(p) for p in args.paths]
    python = [f for f in files if f.endswith(".py")]
    if args.file:
        path = relative(args.file)
        if path not in python:
            parser.error(f"not a Python file of this project: {args.file}")
    elif wanted and "." not in wanted:
        kept = [f for f in python if any(f == w or f.startswith(w + "/") for w in wanted)]
        if not kept:
            parser.error("no Python file under: " + ", ".join(args.paths))
        if not args.find:
            python = kept
    modules = [read_module(root, f) for f in python]
    if args.file:
        lines = about_file(root, files, modules, path)
    elif args.find:
        lines = find(modules, args.find)
    else:
        lines = [line for m in modules for line in outline(m)]
    lines += [f"NOT_READ={m.path} {m.error}" for m in modules if m.error and (args.find or args.file)]
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
