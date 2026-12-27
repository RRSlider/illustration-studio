import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

source = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(source))
import projects

pid = "b" * 32
asset = "c" * 32


def doc(title, assets=()):
    return json.dumps(dict(version=1, title=title, assets=assets)).encode()


def call(op, arg, data=b""):
    return projects.dispatch(f"{op}/{pid}/{arg}", data)


class Library(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        change = patch.object(projects, "root", Path(directory.name))
        change.start()
        self.addCleanup(change.stop)

    def test_revision_history_conflict_and_clean_close(self):
        self.assertEqual(call("save", 0, doc("one")), 1)
        self.assertEqual(call("save", 1, doc("two")), 2)
        with self.assertRaises(ValueError):
            call("save", 1, doc("stale window"))
        self.assertEqual(call("close", 2, doc("two")), 2)
        self.assertTrue(projects.dispatch("list", b"")[0]["clean"])
        self.assertEqual(call("save", 2, doc("three")), 3)
        self.assertFalse(projects.dispatch("list", b"")[0]["clean"])
        self.assertEqual(call("read", 2), doc("two"))
        with self.assertRaises(ValueError):
            call("read", 1)
        call("delete", 3)
        self.assertEqual(projects.dispatch("list", b""), [])

    def test_incomplete_save_and_asset_isolation(self):
        call("save", 0, doc("safe"))
        with self.assertRaises(ValueError):
            call("save", 1, doc("incomplete", [asset]))
        self.assertEqual(call("read", 1), doc("safe"))
        call("put", asset, b"image")
        call("save", 1, doc("complete", [asset]))
        self.assertEqual(call("get", asset), b"image")
        with self.assertRaises(ValueError):
            projects.dispatch("get/" + "d" * 32 + "/" + asset, b"")
        call("delete", 2)
        with self.assertRaises(ValueError):
            call("get", asset)

    def test_crash_during_revision_transaction(self):
        call("save", 0, doc("safe"))
        code = """
import os, sys, projects
from pathlib import Path
projects.root=Path(sys.argv[1])
with projects.database() as db:
    db.execute("BEGIN IMMEDIATE")
    db.execute("UPDATE revisions SET payload=zeroblob(4194304)")
    os._exit(17)
"""
        proc = subprocess.run(
            [sys.executable, "-c", code, str(projects.root)], cwd=source, timeout=20
        )
        self.assertEqual(proc.returncode, 17)
        self.assertEqual(call("read", 1), doc("safe"))
