# TEMPLATE MANAGED
# Reads and checks data/catalog.json, and derives from it the packages, their byte ranges, and the tag of the release.

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / "data/catalog.json"
RECORDS = ROOT / "archives/lab"
CACHE = RECORDS / "data"
DIST = ROOT / "dist/data"
# GitHub takes only assets below 2 GiB.
LIMIT = 2 << 30
# What ends the archive of a package takes less than this.
MARGIN = 1 << 12
NAME = r"[a-z0-9]+(?:-[a-z0-9]+)*"
DIGEST = re.compile(r"[0-9a-f]{64}")
OUTCOMES = {"adopted", "rejected", "superseded"}
REQUIRED = {"id", "version", "topic", "source", "environment", "protocols", "reproduce"}
OPTIONAL = {"variables", "review", "requires", "outcome", "project", "frozen"}
PACKED = {"files", "bytes", "sha256"}


class Invalid(ValueError):
    """A catalog, a file, or a release that is not as it should be."""


def require(condition, message):
    if not condition:
        raise Invalid(message)


def log(level, message):
    subprocess.run([ROOT / "scripts/log", level, "data", message], check=True)


def text(value):
    return isinstance(value, str) and bool(value.strip())


def checksum(info):
    return (
        type(info.get("bytes")) is int
        and info["bytes"] >= 0
        and isinstance(info.get("sha256"), str)
        and DIGEST.fullmatch(info["sha256"]) is not None
    )


def relative(name):
    """Accept only a plain path below the directory that it is joined to."""
    require(text(name), f"{name!r} is not a path")
    path = PurePosixPath(name)
    require(
        name == path.as_posix()
        and not path.is_absolute()
        and ".." not in path.parts
        and name != "."
        and not re.search(r"[\\:\x00-\x1f]", name),
        f"{name!r} is not a plain relative path",
    )
    return name


def unique(pairs):
    found = dict(pairs)
    require(len(found) == len(pairs), "a JSON object repeats a key")
    return found


def unquote(match):
    """Drop what the shell takes literally, and keep a text in double quotes."""
    part = match[0]
    if not part.startswith('"'):
        return ""
    # Single quotes count again inside "$(...)".
    return re.sub(r"'[^']*'", "", part) if "$(" in part else part


def undefined(commands, variables):
    """Name the variables in upper case that the commands, which run in order in one shell, read before they set them."""
    quoted = r'"(?:\\.|[^"\\])*"|' + r"'[^']*'|\\."
    script = re.sub(quoted, unquote, "\n".join(commands))
    value = r'(?:"[^"]*"|\$\([^)]*\)|[^\s;"])*'
    found = set()
    for match in re.finditer(r"\$(?:\{[#!]?)?([A-Z][A-Z0-9_]*)\b", script):
        name, rest = match[1], script[match.end() :]
        # ${NAME:-default} needs no value from outside.
        if "{" in match[0] and re.match(":?[-=]", rest):
            continue
        # NAME=value before a command holds for that command alone.
        given = (
            rf"(?:^|[\s;(]){name}={value}(?:\s+\w+={value})*\s*[;\n&|)]",
            rf"\b(?:export|declare|readonly)\s[^\n;]*\b{name}=[^\n;]*[\s;]",
            rf"\$\{{{name}:?=",
            rf"\bfor\s+{name}\b",
            rf"\bread\s[^\n;]*\b{name}\b",
        )
        if not any(re.search(rule, script[: match.start()]) for rule in given):
            found.add(name)
    return sorted(found - variables.keys() - {"HOME", "PWD", "OLDPWD"})


def texts(value):
    return isinstance(value, list) and bool(value) and all(map(text, value))


def check_group(group):
    require(
        isinstance(group, dict) and text(group.get("id")), "a group has no text as ID"
    )
    key = group["id"]
    require(re.fullmatch(NAME, key), f"{key}: the ID is not in kebab-case")
    absent, unknown = (
        REQUIRED - group.keys(),
        group.keys() - REQUIRED - OPTIONAL - PACKED,
    )
    require(not absent, f"{key}: lacks {', '.join(sorted(absent))}")
    require(not unknown, f"{key}: unknown {', '.join(sorted(unknown))}")
    for field in ("version", "topic", "environment", "review"):
        require(text(group.get(field, "-")), f"{key}: {field} is not a text")
    source = group["source"]
    require(
        text(source)
        or isinstance(source, dict)
        and source
        and all(map(text, source.values())),
        f"{key}: the source is neither a text nor an object of texts",
    )
    # The scripts carry the fields of the project along without reading them.
    require(
        isinstance(group.get("project", {}), dict), f"{key}: project is not an object"
    )
    require(
        re.fullmatch(f"{NAME}/{NAME}", group["topic"]),
        f"{key}: the topic is not <package>/<topic> in kebab-case",
    )
    for field in ("protocols", "reproduce", "requires"):
        require(
            field not in group or texts(group[field]),
            f"{key}: {field} is not a list of texts",
        )
    for name in group["protocols"]:
        relative(name)
    frozen = group.get("frozen", {})
    require(
        isinstance(frozen, dict)
        and frozen.keys() <= set(group["protocols"])
        and all(isinstance(d, str) and DIGEST.fullmatch(d) for d in frozen.values()),
        f"{key}: frozen does not map protocols to digests",
    )
    variables = group.get("variables", {})
    require(
        isinstance(variables, dict) and all(map(text, variables.values())),
        f"{key}: variables do not each have a description",
    )
    names = undefined(group["reproduce"], variables)
    require(not names, f"{key}: reproduce reads undeclared {', '.join(names)}")
    if "outcome" in group:
        require(
            text(group["outcome"]) and group["outcome"] in OUTCOMES,
            f"{key}: the outcome is none of {', '.join(sorted(OUTCOMES))}",
        )


def check_files(group, seen, pending):
    """Check the files of a group, which are paths alone until add has read them."""
    key, files = group["id"], group.get("files")
    require(isinstance(files, list) and files, f"{key}: has no files")
    recorded = "sha256" in group or "bytes" in group
    require(pending or recorded, f"{key}: has no digest (hint: mise run data add)")
    if recorded:
        require(checksum(group), f"{key}: invalid size or digest")
        require(0 < group["bytes"] < LIMIT, f"{key}: is empty or not below 2 GiB")
    for item in files:
        if recorded:
            require(
                isinstance(item, dict)
                and item.keys() == {"path", "bytes", "sha256"}
                and checksum(item),
                f"{key}: a file lacks its path, size, or digest (hint: to add files, remove sha256 and bytes of the group, list paths alone, and raise its version)",
            )
        else:
            require(text(item), f"{key}: list paths alone until add has read them")
        name = relative(item["path"] if recorded else item)
        require(name not in seen, f"{key}: {name} is in the catalog twice")
        seen.add(name)


def check(catalog, pending=False):
    """Check the whole catalog. Only add accepts groups whose files it has yet to read."""
    require(
        isinstance(catalog, dict)
        and catalog.keys() == {"schema", "repository", "groups"}
        and catalog["schema"] == 1
        and isinstance(catalog["groups"], list),
        "the catalog needs schema 1, repository, and groups",
    )
    require(
        catalog["repository"] is None
        or text(catalog["repository"])
        and re.fullmatch(r"[\w-][\w.-]*/[\w-][\w.-]*", catalog["repository"]),
        "the repository is neither null nor <owner>/<name>",
    )
    ids, seen = set(), set()
    for group in catalog["groups"]:
        check_group(group)
        require(group["id"] not in ids, f"{group['id']}: the ID repeats")
        ids.add(group["id"])
        check_files(group, seen, pending)
    for group in catalog["groups"]:
        unknown = set(group.get("requires", [])) - (ids - {group["id"]})
        require(
            not unknown,
            f"{group['id']}: requires no other group {', '.join(sorted(unknown))}",
        )
    for name in seen:
        for parent in PurePosixPath(name).parents:
            require(str(parent) not in seen, f"{parent} is a file and a directory")
    if not pending:
        for name, package in packages(catalog).items():
            size = package["bytes"]
            require(size < LIMIT - MARGIN, f"{name}: the package is not below 2 GiB")
    return catalog


def parse(data, pending=False):
    return check(json.loads(data, object_pairs_hook=unique), pending)


def load(pending=False):
    if not CATALOG.exists():
        return {"schema": 1, "repository": None, "groups": []}
    return parse(CATALOG.read_bytes(), pending)


def save(catalog):
    body = json.dumps(catalog, ensure_ascii=False, indent="\t") + "\n"
    # One line for each file, which a diff shows as such.
    body = re.sub(
        r'\{\s+("path": .*?),\n\s+("bytes": \d+),\n\s+("sha256": "\w+")\s+\}',
        r"{ \1, \2, \3 }",
        body,
    )
    partial = CATALOG.with_suffix(".tmp")
    partial.write_text(body, encoding="utf-8")
    os.replace(partial, CATALOG)


def packages(catalog):
    """Give the groups of each package in order, with the offset of each."""
    result = {}
    for group in sorted(catalog["groups"], key=lambda g: (g["topic"], g["id"])):
        name = group["topic"].split("/")[0]
        package = result.setdefault(name, {"bytes": 0, "spans": []})
        package["spans"].append((package["bytes"], group))
        package["bytes"] += group["bytes"]
    return dict(sorted(result.items()))


def index(catalog):
    """Keep what decides the bytes of the packages, so that other edits need no release."""
    return {
        name: [
            {
                "offset": start,
                **{key: group[key] for key in ("id", "topic", "bytes", "sha256")},
                "files": group["files"],
            }
            for start, group in package["spans"]
        ]
        for name, package in packages(catalog).items()
    }


def tag(catalog):
    """Name the release after its packages."""
    body = json.dumps(index(catalog), sort_keys=True, separators=(",", ":"))
    return "data-" + hashlib.sha256(body.encode()).hexdigest()[:12]


def check_protocols(catalog):
    """Check that each protocol exists, and that a frozen one is as it was."""
    for group in catalog["groups"]:
        for name in group["protocols"]:
            require((ROOT / name).is_file(), f"{group['id']}: no protocol {name}")
        for name, digest in group.get("frozen", {}).items():
            actual = hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
            require(actual == digest, f"{group['id']}: {name} changed after add")


def select(catalog, options):
    """Give the groups that the options name, or None without any."""
    if options.all:
        return catalog["groups"]
    kinds = {"package": options.package, "topic": options.topic, "group": options.group}
    if not any(kinds.values()):
        require(not options.requires, "--requires needs a selection")
        return None
    chosen = {}
    for kind, names in kinds.items():
        for name in names:
            found = [
                group
                for group in catalog["groups"]
                if name
                == {
                    "package": group["topic"].split("/")[0],
                    "topic": group["topic"],
                    "group": group["id"],
                }[kind]
            ]
            require(found, f"no {kind} {name} (hint: mise run data list)")
            chosen.update((group["id"], group) for group in found)
    if options.requires:
        groups = {group["id"]: group for group in catalog["groups"]}
        pending = list(chosen)
        while pending:
            for name in groups[pending.pop()].get("requires", []):
                if name not in chosen:
                    chosen[name] = groups[name]
                    pending.append(name)
    return list(chosen.values())
