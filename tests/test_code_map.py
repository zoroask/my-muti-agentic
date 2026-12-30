"""scripts/code_map.py: outline, uses and file view on a small project."""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from scripts import code_map

FILES = {
    "pkg/__init__.py": "from .store import Store, save\n",
    "pkg/store.py": (
        "import json\n\n\ndef save(path, data=None) -> bool:\n    \"\"\"Write it.\n\n    More.\"\"\"\n    return json.dumps(data)\n\n\n"
        "class Store:\n    def load(self):\n        return self.clean()\n\n    def clean(self):\n        return save(1)\n"),
    "app.py": (
        "import json\nfrom pkg.store import save as keep, Store\nimport pkg.store as st\n\n\n"
        "def run(thing):\n    keep(1)\n    st.save(2)\n    thing.save(3)\n    json.save(4)\n    return Store.load\n"),
    "facade.py": "from pkg import save\nsave(1)\n",
    "other.py": "from shutil import save\nsave(1)\n\n\ndef load():\n    pass\n",
    "scope.py": (
        "try:\n    from pkg.store import save\nexcept ImportError:\n    from shutil import copy as save\n\nLIMIT = 3\n\n\n"
        "def outer():\n    def inner():\n        return LIMIT\n    save(1)\n    return inner()\n\n\n"
        "class Box:\n    size = 1\n\n    def get(self):\n        return self.size\n\n    value = property(get)\n\n\n"
        "Box.size = 2\n"),
    "caller.py": "from scope import (\n    Box,\n    LIMIT,\n)\nCOMMAND = 'python scope.py'\nBox.size = LIMIT\nthing.missing = 1\n__import__('copy').copy(1).clean()\n",
    "broken.py": "def (:\n",
    "README.md": "Run `python pkg/store.py`.\n",
    "runs/skip.py": "def save(): pass\n",
}


class CodeMapTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name, text in FILES.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    def run_map(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(code_map.main(list(args), self.root), 0)
        return out.getvalue()

    def parts(self, name):
        text = self.run_map("--find", name)
        sure, maybe = text.split("USED=")[1].split("MAYBE=")
        spots = lambda part: [line.split()[0] for line in part.splitlines()[1:] if line.startswith("  ")]
        return spots(text.split("USED=")[0]), spots(sure), spots(maybe)

    def test_outline_has_lines_signatures_and_docs(self):
        text = self.run_map("pkg")
        self.assertIn("  4-8  def save(path, data=None) -> bool  # Write it.", text)
        self.assertIn("  11-16  class Store", text)
        self.assertIn("    12-13  def load(self)", text)
        self.assertNotIn("app.py", text)

    def test_find_separates_sure_from_maybe(self):
        defined, sure, maybe = self.parts("save")
        self.assertEqual(defined, ["pkg/store.py:4-8"])
        self.assertEqual(sure, ["app.py:2", "app.py:7", "app.py:8", "pkg/__init__.py:1", "pkg/store.py:16", "scope.py:2", "scope.py:12"])
        # A re-export stays visible; json.save and shutil.save are ruled out.
        self.assertEqual(maybe, ["app.py:9", "facade.py:1", "facade.py:2"])

    def test_find_method_and_module_forms(self):
        defined, sure, maybe = self.parts("Store.clean")
        self.assertEqual((defined, sure, maybe), (["pkg/store.py:15-16"], ["pkg/store.py:13"], ["caller.py:8"]))
        self.assertEqual(self.parts("Store.load")[1], ["app.py:11"])
        self.assertEqual(self.parts("store.save")[0], ["pkg/store.py:4-8"])
        self.assertEqual(self.parts("nothing"), ([], [], []))

    def test_scopes_constants_and_writes(self):
        self.assertEqual(self.parts("inner"), (["scope.py:10-11"], ["scope.py:13"], []))
        self.assertEqual(self.parts("Box.get")[1], ["scope.py:22"])
        self.assertEqual(self.parts("LIMIT"), (["scope.py:6-6"], ["caller.py:3", "caller.py:6", "scope.py:11"], []))
        self.assertEqual(self.parts("size")[1], ["caller.py:6", "scope.py:20", "scope.py:25"])
        self.assertEqual(self.parts("missing"), ([], [], ["caller.py:7"]))
        self.assertIn("NAMED_IN_TEXT=1\n  caller.py:5", self.run_map("--file", "scope.py"))

    def test_unreadable_files_are_named(self):
        self.assertIn("NOT_READ=broken.py", self.run_map("--find", "save"))
        self.assertIn("broken.py  NOT READ", self.run_map())

    def test_file_view_lists_importers_and_text(self):
        text = self.run_map("--file", "pkg/store.py")
        self.assertIn("IMPORTED_BY=3\n  app.py\n  pkg/__init__.py\n  scope.py", text)
        self.assertIn("NAMED_IN_TEXT=1\n  README.md:1", text)

    def test_bad_paths_are_refused(self):
        for args in (["--file", "none.py"], ["../x"], ["nowhere"]):
            with self.subTest(args), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                self.run_map(*args)


if __name__ == "__main__":
    unittest.main()
