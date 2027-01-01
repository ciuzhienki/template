#!/usr/bin/env -S python3 -B
"""Runs scripts/data of a rendered project in directories of its own, with a local server and a stand-in for `gh`. The job data of scripts/test copies this file beside the scripts."""

import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent
# Runs the command with the address of the server in place of GitHub.
LAUNCH = """
import runpy, sys
sys.path.insert(0, "scripts/data")
import archive
archive.HOST = sys.argv.pop(1)
# PATCH
runpy.run_path("scripts/data", run_name="__main__")
"""
# Keeps one release in a JSON file, and takes the calls of release.py alone.
GH = r"""#!/usr/bin/env python3
import hashlib, json, os, sys
from pathlib import Path
state = Path(os.environ["GH_STATE"])
release = json.loads(state.read_text()) if state.exists() else None
args = sys.argv[1:]
with open(os.environ["GH_LOG"], "a") as log:
    log.write(" ".join(args[:2]) + "\n")
if args[0] == "release":
    assert args[1] == "upload"
    for name in args[3:args.index("--repo")]:
        data = Path(name).read_bytes()
        digest = "sha256:" + hashlib.sha256(data).hexdigest()
        release["assets"].append({"name": Path(name).name, "size": len(data), "digest": digest, "state": "uploaded"})
        if os.environ.get("GH_BREAK"):
            state.write_text(json.dumps(release))
            sys.exit("the connection broke")
elif "/commits/" in args[1]:
    sys.exit(int(os.environ.get("GH_NO_COMMIT", "0")))
elif "POST" in args:
    fields = dict(a.split("=", 1) for a in args if "=" in a)
    release = {"id": 1, "tag_name": fields["tag_name"], "target": fields["target_commitish"], "draft": True, "assets": []}
    print(json.dumps(release))
elif "PATCH" in args:
    assert args[3].endswith("/releases/1")
    release["draft"] = False
elif "/assets" in args[-1]:
    print(json.dumps([release["assets"]]))
else:
    print(json.dumps([[release] * int(os.environ.get("GH_COPIES", "1")) if release else []]))
if release:
    state.write_text(json.dumps(release))
"""


class Server(http.server.BaseHTTPRequestHandler):
    """Serves the files of `root` by their name, and keeps the ranges asked for."""

    def do_GET(self):
        data = (self.server.root / Path(self.path).name).read_bytes()
        header = self.headers.get("Range", "")
        self.server.ranges.append(header)
        match = re.fullmatch(r"bytes=(\d+)-(\d+)", header)
        if match and self.server.partial:
            self.send_response(206)
            data = data[int(match[1]) : int(match[2]) + 1]
        else:
            self.send_response(200)
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_):
        pass


def group(key, topic, *files, **fields):
    return {
        "id": key,
        "version": "1",
        "topic": topic,
        "source": "commit 0",
        "environment": "HW1",
        "protocols": ["protocol.md"],
        "reproduce": ["true"],
        "files": list(files),
        **fields,
    }


class DataTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name) / "project"
        self.tools = Path(work.name) / "tools"
        self.tools.mkdir()
        (self.root / "data").mkdir(parents=True)
        shutil.copytree(
            SCRIPTS / "data",
            self.root / "scripts/data",
            ignore=shutil.ignore_patterns("*.test.py", "__pycache__"),
        )
        shutil.copy(SCRIPTS / "log", self.root / "scripts/log")
        (self.root / "protocol.md").write_text("A protocol.\n")
        self.catalog = self.root / "data/catalog.json"
        self.cache = self.root / "archives/lab/data"
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
        self.server.ranges, self.server.partial = [], True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        gh = self.tools / "gh"
        gh.write_text(GH)
        gh.chmod(0o755)
        self.env = {
            **os.environ,
            "PATH": f"{self.tools}:{os.environ['PATH']}",
            "GH_STATE": str(self.tools / "state.json"),
            "GH_LOG": str(self.tools / "calls"),
            "LOG_LEVEL": "info",
        }

    def run_data(self, *arguments, fails=None, patch="", **env):
        host = f"http://127.0.0.1:{self.server.server_port}"
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                "-c",
                LAUNCH.replace("# PATCH", patch),
                host,
                *map(str, arguments),
            ],
            cwd=self.root,
            env={**self.env, **env},
            check=False,
            capture_output=True,
            text=True,
        )
        if fails is None:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout)
            self.assertIn(fails, result.stderr)
            self.assertNotIn("Traceback", result.stderr)
        return result.stdout

    def write(self, *groups, repository="owner/name"):
        body = {"schema": 1, "repository": repository, "groups": list(groups)}
        self.catalog.write_text(json.dumps(body))

    def read(self):
        return json.loads(self.catalog.read_text())

    def collect(self):
        """Add three groups in two topics of one package, and one in another."""
        records = self.root / "archives/lab"
        for name, body in {
            "a/one.csv": b"1,2\n" * 50000,
            "a/empty": b"",
            "b/two.bin": os.urandom(70000),
            "c/thr\u00e9e.txt": b"3",
            "d/four.txt": b"4",
        }.items():
            (records / name).parent.mkdir(parents=True, exist_ok=True)
            (records / name).write_bytes(body)
        self.write(
            group("delta", "values/all", "d/four.txt"),
            group("gamma", "speed/wide", "c/thr\u00e9e.txt"),
            group("beta", "speed/deep", "b/two.bin", requires=["gamma"]),
            group("alpha", "speed/deep", "a/one.csv", "a/empty", requires=["beta"]),
        )
        self.run_data("add")
        self.records = records

    def commit(self):
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com"]
        (self.root / ".gitignore").write_text("/archives/\n/dist/\n")
        for arguments in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "x"]):
            subprocess.run([*git, *arguments], cwd=self.root, check=True)

    def publish_locally(self):
        self.run_data("publish")
        (self.server.root,) = (self.root / "dist/data").iterdir()
        return self.server.root

    def test_absent_catalog(self):
        self.run_data("lint")
        self.run_data("publish", fails="no groups")

    def test_round_trip(self):
        self.collect()
        self.run_data("lint")
        before = self.catalog.read_bytes()
        self.run_data("add")
        self.assertEqual(self.catalog.read_bytes(), before)
        packages = self.publish_locally()
        with tarfile.open(packages / "speed.tar.gz") as archive:
            self.assertEqual(
                archive.getnames(),
                ["a/empty", "a/one.csv", "b/two.bin", "c/thr\u00e9e.txt"],
            )
        subprocess.run(
            ["sha256sum", "--quiet", "-c", "SHA256SUMS"], cwd=packages, check=True
        )
        self.run_data("extract", "--all", "out")
        for item in (i for g in self.read()["groups"] for i in g["files"]):
            self.assertEqual(
                (self.root / "out" / item["path"]).read_bytes(),
                (self.records / item["path"]).read_bytes(),
            )
        self.run_data("extract", "--all", "out", fails="exists")
        self.run_data("verify", "--files", "out")
        (self.root / "out/a/empty").write_text("x")
        self.run_data("verify", "--files", "out", "--package", "values")
        self.run_data("verify", "--files", "out", fails="a/empty: differs")
        listing = self.run_data("list")
        listing = self.run_data("list", "--group", "alpha", "--requires")
        self.assertIn("gamma", listing)
        self.assertNotIn("delta", listing)
        listing = self.run_data("list")
        self.assertLess(listing.index("speed/deep"), listing.index("values/all"))

    def test_tag_follows_packages(self):
        self.collect()
        first = self.publish_locally()
        self.assertIn(first.name, self.run_data("list"))
        catalog = self.read()
        catalog["groups"].reverse()
        catalog["groups"][0]["environment"] = "HW2"
        self.catalog.write_text(json.dumps(catalog, indent=8))
        self.assertEqual(self.publish_locally(), first)
        catalog["groups"][0]["topic"] = "speed/new"
        self.catalog.write_text(json.dumps(catalog))
        self.assertNotIn(first.name, self.run_data("list"))

    def test_add_follows_rules(self):
        self.collect()
        (self.records / "link").symlink_to(self.root / "protocol.md")
        self.write(group("one", "a/b", "link"))
        self.run_data("add", fails="behind a link")
        self.write(group("one", "a/b", "d/four.txt"))
        self.run_data("add")
        self.assertIn("protocol.md", self.read()["groups"][0]["frozen"])
        self.commit()
        self.write(group("one", "a/b", "b/two.bin"))
        self.run_data("add", fails="raise its version")
        self.write(group("one", "a/b", "b/two.bin", version="2"))
        self.run_data("add")
        (self.root / "protocol.md").write_text("Another rule.\n")
        self.run_data("lint", fails="protocol.md changed after add")
        self.run_data("publish", fails="protocol.md changed after add")
        self.run_data("list", "--requires", fails="needs a selection")
        shutil.rmtree(self.cache)
        self.run_data("verify", fails="holds no group")

    def test_add_keeps_edits(self):
        self.collect()
        self.write(group("one", "a/b", "absent"))
        self.run_data("add", fails="no file")
        edit = "import archive\nold = archive.pack\n"
        edit += "def pack(*a):\n    old(*a)\n    open('data/catalog.json', 'a').write(' ')\n"
        edit += "archive.pack = pack\n"
        self.write(group("one", "a/b", "d/four.txt"))
        self.run_data("add", patch=edit, fails="changed meanwhile")
        self.assertNotIn("sha256", self.read()["groups"][0])

    def test_fetch_by_range(self):
        self.collect()
        self.publish_locally()
        shutil.rmtree(self.cache)
        sizes = {g["id"]: g["bytes"] for g in self.read()["groups"]}
        self.run_data("fetch", "--topic", "speed/deep")
        end = sizes["alpha"] + sizes["beta"]
        self.assertEqual(self.server.ranges, [f"bytes=0-{end - 1}"])
        self.run_data("verify", "--topic", "speed/deep")
        self.run_data("verify", "--group", "gamma", fails="not in the cache")
        # Only what the cache lacks or holds damaged travels again.
        alpha = next(g for g in self.read()["groups"] if g["id"] == "alpha")
        (self.cache / f"{alpha['sha256']}.tar.gz").write_bytes(b"damaged")
        self.run_data("verify", fails="alpha")
        self.run_data("fetch", "--package", "speed")
        self.assertEqual(
            self.server.ranges[1:],
            [
                f"bytes=0-{sizes['alpha'] - 1}",
                f"bytes={end}-{end + sizes['gamma'] - 1}",
            ],
        )
        self.run_data("fetch", "--all", "--from", self.server.root)
        self.run_data("verify", "--all")
        self.assertEqual(len(self.server.ranges), 3)

    def test_fetch_refuses(self):
        self.collect()
        packages = self.publish_locally()
        shutil.rmtree(self.cache)
        self.run_data("fetch", fails="select groups")
        self.run_data("fetch", "--group", "omega", fails="no group omega")
        self.server.partial = False
        self.run_data("fetch", "--all", fails="ignores byte ranges")
        self.server.partial = True
        body = bytearray((packages / "speed.tar.gz").read_bytes())
        body[20] ^= 1
        (packages / "speed.tar.gz").write_bytes(body)
        self.run_data("fetch", "--group", "alpha", fails="SHA-256 differs")
        self.assertEqual(list(self.cache.iterdir()), [])

    def test_lint_refuses(self):
        digest = {"bytes": 1, "sha256": "0" * 64}
        item = {"path": "x", **digest}
        good = group("one", "a/b", item, **digest)
        self.write(good)
        self.run_data("lint")
        for change, message in (
            ({"id": "One"}, "kebab-case"),
            ({"topic": "a"}, "<package>/<topic>"),
            ({"note": "x"}, "unknown note"),
            ({"environment": " "}, "environment is not a text"),
            ({"protocols": ["absent.md"]}, "no protocol absent.md"),
            ({"protocols": ["../protocol.md"]}, "plain relative path"),
            ({"outcome": "good"}, "outcome"),
            ({"reproduce": ["run $CPU"]}, "undeclared CPU"),
            ({"reproduce": ["CPU=$CPU run"]}, "undeclared CPU"),
            ({"reproduce": ["CPU=3 run", "run $CPU"]}, "undeclared CPU"),
            ({"reproduce": ["echo \"don't\" $CPU-1 'x'"]}, "undeclared CPU"),
            ({"reproduce": ["run ${#SET}; SET=1"]}, "undeclared SET"),
            ({"files": [item, {**item, "path": "x/y"}]}, "a file and a directory"),
            ({"review": ""}, "review is not a text"),
            ({"source": {"commit": None}}, "object of texts"),
            ({"project": 1}, "project is not an object"),
            ({"frozen": {"other.md": "0" * 64}}, "frozen does not map"),
            ({"requires": ["two"]}, "requires no other group two"),
            ({"requires": ["one"]}, "requires no other group one"),
            ({"files": []}, "has no files"),
            ({"files": ["x"]}, "lacks its path"),
            ({"files": [item, item]}, "twice"),
            ({"files": [{**item, "path": "/x"}]}, "plain relative path"),
            ({"bytes": 2 << 30}, "2 GiB"),
            ({"sha256": "0"}, "invalid size or digest"),
        ):
            with self.subTest(message):
                self.write({**good, **change})
                self.run_data("lint", fails=message)
        self.write(good, {**good, "files": [{**item, "path": "y"}]})
        self.run_data("lint", fails="the ID repeats")
        self.write(group("one", "a/b", "x"))
        self.run_data("lint", fails="has no digest")
        self.catalog.write_text('{"schema": 1, "schema": 1}')
        self.run_data("lint", fails="repeats a key")

    def test_lint_accepts_variables(self):
        digest = {"bytes": 1, "sha256": "0" * 64}
        commands = [
            "export N=1 M=2; run $N ${CPU}",
            "run $M ${SEED:-1} ${RUNS:=2}; run $RUNS",
            "while read -r LINE; do run $LINE; done",
            "awk '{",
            "  print $NF }'",
            "x=\"$(awk '{ print $NF }' x)\"",
            "for F in a b; do run $F; done",
            "awk '{ print $NF }' $HOME/x; echo \\$PRICE",
        ]
        self.write(
            group(
                "one",
                "a/b",
                {"path": "x", **digest},
                **digest,
                reproduce=commands,
                variables={"CPU": "An idle core"},
            )
        )
        self.run_data("lint")

    def test_upload(self):
        self.collect()
        self.commit()
        state, calls = Path(self.env["GH_STATE"]), Path(self.env["GH_LOG"])
        self.run_data("publish")
        self.assertFalse(calls.exists())
        self.run_data("publish", "--upload", GH_NO_COMMIT="1", fails="gh api")
        self.assertFalse(state.exists())
        # A broken upload leaves a draft, which the next run completes.
        self.run_data("publish", "--upload", GH_BREAK="1", fails="connection broke")
        self.assertTrue(json.loads(state.read_text())["draft"])
        self.run_data("publish", "--upload")
        release = json.loads(state.read_text())
        self.assertFalse(release["draft"])
        self.assertEqual(
            sorted(asset["name"] for asset in release["assets"]),
            ["SHA256SUMS", "index.json", "speed.tar.gz", "values.tar.gz"],
        )
        calls.unlink()
        self.run_data("publish", "--upload")
        self.assertNotIn("release", calls.read_text())
        self.run_data("publish", "--upload", GH_COPIES="2", fails="several releases")
        (self.root / "protocol.md").write_text("Changed.\n")
        self.run_data("publish", "--upload", fails="commit or remove")
        (self.root / "protocol.md").write_text("A protocol.\n")
        release["assets"][0]["digest"] = "sha256:0"
        state.write_text(json.dumps(release))
        self.run_data("publish", "--upload", fails="in the release differs")


if __name__ == "__main__":
    unittest.main()
