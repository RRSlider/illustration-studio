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

    def test_view_profiles_upgrade_and_replace(self):
        call("save",0,doc("Study"))
        data = {"a"*64:{"Eyes":[.5,None]}, "b"*64:{"Eyes":[.3,.4],"View":[1,1]},
                "c"*64:{"Eyes":[.1,.2],"View":[5,1],"Lids":[.3]}}
        call("measure",0,json.dumps(data).encode())
        eye=call("artist",0)["profile"]["Eyes"]
        self.assertEqual(eye["values"],[.3,.3])
        self.assertEqual(eye["views"]["5"]["n"],1)
        data["b"*64]["View"]=[5,1]
        call("measure",0,json.dumps(data).encode())
        profile=call("artist",0)["profile"]
        self.assertEqual(profile["Eyes"]["n"],3)
        self.assertEqual(profile["Eyes"]["views"],{"5":{"values":[.2,.3],"n":2}})
        self.assertNotIn("View",profile)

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


class Backup(unittest.TestCase):
    def test_pin_retention_portable_assets_and_rollback(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(projects,"root",Path(folder)):
            archive = Path(folder)/"backup.zip"
            call("put",asset,b"private")
            for n in range(6):
                data=json.dumps(dict(title=str(n),version=1,settings={},assets=[asset] if not n else [])).encode()
                call("save",n,data)
                if n==0:
                    call("history",1,json.dumps(dict(pin=1,keep=3,name="first")).encode())
            self.assertEqual(sorted(x["rev"] for x in projects.dispatch("list",b"")),[1,4,5,6])
            call("measure",0,json.dumps({"a"*64:{"Eyes":[.5,None]}}).encode())
            projects.record_artist(pid,"d"*32,1,{},[("a"*64,["lineart"],{})])
            projects.record_artist(pid,"e"*32,1,{},[("a"*64,["lineart"],{})])
            self.assertEqual(call("artist",0)["images"],1)
            projects.backup(pid,archive)
            with self.assertRaises(FileExistsError):
                projects.backup(pid,archive)
            target,rev=projects.restore(archive)
            self.assertNotEqual(target,pid)
            self.assertEqual(rev,6)
            self.assertEqual(projects.dispatch(f"get/{target}/{asset}",b""),b"private")
            self.assertEqual(projects.dispatch(f"artist/{target}/0",b""),call("artist",0))
            self.assertEqual(projects.dispatch(f"storage/{target}/6",b"")["pins"],{1:"first"})
            import zipfile
            damaged=Path(folder)/"bad.zip"
            with zipfile.ZipFile(archive) as src, zipfile.ZipFile(damaged,"w") as dst:
                for name in src.namelist():
                    if not name.startswith("assets/"):
                        dst.writestr(name,src.read(name))
            with self.assertRaises(KeyError):
                projects.restore(damaged)
            self.assertEqual(len(projects.dispatch("list",b"")),8)
            self.assertEqual(call("get",asset),b"private")
