# TEMPLATE MANAGED
# Keeps experimental data outside Git: data/catalog.json, which Git tracks, names each file with its size and SHA-256, and a GitHub prerelease holds the bytes. docs/style/data.md explains the catalog.
#
# Files form groups, groups form topics, and topics form packages. A group is one gzip member of a tar archive, and a package is its members one after another, by topic and ID, so that `tar -xzf` reads the whole package while a byte range reads one group. The catalog alone gives each range. Every read checks the digests, and only fetch and publish --upload reach the network.
#
# usage: data lint | list [SELECTION] | add [--from DIR] | fetch SELECTION [--from DIR] | verify [SELECTION] [--files DIR] | extract SELECTION DIR | publish [--upload]
#   SELECTION is --all or any of --package, --topic, and --group, each of which may repeat, and --requires adds the groups that those require

import argparse
import http.client
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

from archive import cached, describe, fetch, pack, regular, unpack
from catalog import (
    CATALOG,
    RECORDS,
    ROOT,
    check,
    check_protocols,
    load,
    log,
    parse,
    require,
    save,
    select,
    tag,
)
from release import build, source, upload


def show(catalog, chosen):
    print(tag(catalog))
    topic = None
    for group in sorted(chosen, key=lambda g: (g["topic"], g["id"])):
        if group["topic"] != topic:
            topic = group["topic"]
            print(topic)
        outcome = group.get("outcome", "-")
        size = f"{group['bytes'] / (1 << 20):.1f} MiB"
        print(f"  {group['id']}  {group['version']}  {outcome}  {size}")


def committed():
    """Give the digest of each group in the last commit, by its ID and version."""
    name = CATALOG.relative_to(ROOT).as_posix()
    result = subprocess.run(
        ["git", "show", f"HEAD:./{name}"], cwd=ROOT, check=False, capture_output=True
    )
    # No commit holds a catalog yet.
    if result.returncode:
        return {}
    groups = parse(result.stdout, pending=True)["groups"]
    return {(g["id"], g["version"]): g["sha256"] for g in groups if "sha256" in g}


def add(records):
    before = CATALOG.read_bytes() if CATALOG.exists() else None
    catalog = load(pending=True)
    added = [group for group in catalog["groups"] if "sha256" not in group]
    published = committed() if added else {}
    for group in added:
        pack(group, records)
        old = published.get((group["id"], group["version"]), group["sha256"])
        require(old == group["sha256"], f"{group['id']}: changed, so raise its version")
        frozen = {
            name: describe(ROOT / name)["sha256"]
            for name in group["protocols"]
            if Path(name).name == "protocol.md"
        }
        if frozen:
            group["frozen"] = frozen
    if added:
        check(catalog)
        check_protocols(catalog)
        require(
            CATALOG.read_bytes() == before,
            "the catalog changed meanwhile (hint: run it again)",
        )
        save(catalog)
    log("I", f"added {len(added)} groups")


def extract(chosen, destination):
    """Write a new directory, which appears only once every file is right."""
    require(not destination.exists(), f"{destination} exists (hint: name a new one)")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as work:
        files = Path(work) / "files"
        files.mkdir()
        for group in chosen:
            unpack(group, files)
        files.rename(destination)
    log("I", f"extracted {len(chosen)} groups to {destination}")


def verify(catalog, chosen, files):
    """Check the groups in the cache, or their files in a directory."""
    groups = catalog["groups"] if chosen is None else chosen
    if chosen is None and not files:
        groups = [group for group in groups if cached(group).is_file()]
        require(
            groups or not catalog["groups"],
            "the cache holds no group (hint: mise run data fetch)",
        )
    for group in groups:
        if not files:
            unpack(group)
            continue
        for info in group["files"]:
            path = regular(files, info["path"])
            require(
                {"path": info["path"], **describe(path)} == info, f"{path}: differs"
            )
    log("I", f"verified {len(groups)} of {len(catalog['groups'])} groups")


def read_options(arguments):
    parser = argparse.ArgumentParser(prog="data", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("lint", help="check the catalog, offline")
    adding = commands.add_parser("add", help="pack the groups without a digest")
    adding.add_argument("--from", dest="source", type=Path, default=RECORDS)
    selecting = {
        "list": "print the tag of the release, and the groups by topic",
        "fetch": "download groups into the cache",
        "verify": "check the cached groups, file by file",
        "extract": "write the files of cached groups to a new directory",
    }
    for name, text_ in selecting.items():
        command = commands.add_parser(name, help=text_)
        command.add_argument("--all", action="store_true")
        for kind in ("package", "topic", "group"):
            command.add_argument(f"--{kind}", action="append", default=[])
        command.add_argument(
            "--requires", action="store_true", help="add the groups that they require"
        )
        if name == "verify":
            command.add_argument("--files", type=Path, help="check extracted files")
        if name == "fetch":
            command.add_argument("--from", dest="source", type=Path)
        if name == "extract":
            command.add_argument("destination", type=Path)
    publishing = commands.add_parser("publish", help="build the packages in dist/data/")
    publishing.add_argument("--upload", action="store_true", help="publish them too")
    return parser, parser.parse_args(arguments)


def main(arguments=None):
    parser, options = read_options(arguments)
    if options.command == "add":
        return add(options.source)
    # Before the catalog is read, so that both are of one commit.
    commit = source() if getattr(options, "upload", False) else None
    catalog = load()
    if options.command == "lint":
        return check_protocols(catalog)
    if options.command == "publish":
        require(catalog["groups"], "the catalog has no groups")
        check_protocols(catalog)
        target, assets = build(catalog)
        log("I", f"built {len(assets)} assets in {target.relative_to(ROOT)}")
        return upload(catalog, target, assets, commit) if commit else None
    chosen = select(catalog, options)
    if options.command == "list":
        return show(catalog, catalog["groups"] if chosen is None else chosen)
    if options.command == "verify":
        return verify(catalog, chosen, options.files)
    if chosen is None:
        parser.error("select groups with --all, --package, --topic, or --group")
    if options.command == "fetch":
        return fetch(catalog, chosen, options.source)
    return extract(chosen, options.destination.absolute())


if __name__ == "__main__":
    try:
        main()
    except (
        OSError,
        ValueError,
        EOFError,
        http.client.HTTPException,
        tarfile.TarError,
        subprocess.CalledProcessError,
    ) as error:
        log("E", str(error))
        sys.exit(1)
