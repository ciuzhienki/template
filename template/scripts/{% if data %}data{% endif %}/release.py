# TEMPLATE MANAGED
# Builds the packages in dist/data/, and publishes them as a GitHub prerelease through a draft.

import json
import os
import subprocess
import tempfile
from pathlib import Path

from archive import TRAILER, cached, copy, describe
from catalog import DIST, ROOT, index, log, packages, require, tag


def gh(*arguments):
    result = subprocess.run(
        ["gh", *arguments], check=False, capture_output=True, text=True
    )
    require(result.returncode == 0, f"gh {arguments[0]}: {result.stderr.strip()}")
    return result.stdout


def build(catalog):
    """Join the cached groups into packages, and write an index and the digests beside them."""
    absent = [group["id"] for group in catalog["groups"] if not cached(group).is_file()]
    require(
        not absent,
        f"not in the cache: {', '.join(absent)} (hint: mise run data fetch --all)",
    )
    target = DIST / tag(catalog)
    target.mkdir(parents=True, exist_ok=True)
    assets = {}
    with tempfile.TemporaryDirectory(dir=DIST) as work:
        for name, package in packages(catalog).items():
            with (Path(work) / f"{name}.tar.gz").open("xb") as output:
                for _, group in package["spans"]:
                    with cached(group).open("rb") as source:
                        copy(source, output, group, group["id"])
                output.write(TRAILER)
        body = json.dumps(index(catalog), ensure_ascii=False, sort_keys=True) + "\n"
        (Path(work) / "index.json").write_text(body, encoding="utf-8")
        for path in sorted(Path(work).iterdir()):
            assets[path.name] = describe(path)
        sums = "".join(f"{info['sha256']}  {name}\n" for name, info in assets.items())
        (Path(work) / "SHA256SUMS").write_text(sums, encoding="utf-8")
        assets["SHA256SUMS"] = describe(Path(work) / "SHA256SUMS")
        for name in assets:
            os.replace(Path(work) / name, target / name)
    return target, assets


def find_release(repository, name):
    """Find the release of a tag. Drafts have no tag yet, so several can name one."""
    pages = json.loads(
        gh("api", "--paginate", "--slurp", f"repos/{repository}/releases?per_page=100")
    )
    found = [item for page in pages for item in page if item["tag_name"] == name]
    require(len(found) < 2, f"{name} has several releases (hint: delete the drafts)")
    return found[0] if found else None


def check_assets(repository, release, assets):
    """Compare the assets of a release with the files here, and name the missing."""
    address = f"repos/{repository}/releases/{release['id']}/assets?per_page=100"
    pages = json.loads(gh("api", "--paginate", "--slurp", address))
    there = {asset["name"]: asset for page in pages for asset in page}
    unknown = there.keys() - assets.keys()
    require(not unknown, f"the release has other assets: {', '.join(sorted(unknown))}")
    for name, asset in there.items():
        expected = (assets[name]["bytes"], f"sha256:{assets[name]['sha256']}")
        require(
            asset["state"] == "uploaded"
            and (asset["size"], asset.get("digest")) == expected,
            f"{name} in the release differs (hint: delete a failed upload by hand)",
        )
    return sorted(assets.keys() - there.keys())


def git(*arguments):
    return subprocess.check_output(["git", *arguments], cwd=ROOT, text=True).strip()


def source():
    """Name the commit of a clean checkout, which the release marks."""
    require(not git("status", "--porcelain"), "commit or remove the changes first")
    return git("rev-parse", "HEAD")


def upload(catalog, target, assets, commit):
    """Fill a draft, and publish it once it holds every asset. Never replace one."""
    repository, name = catalog["repository"], target.name
    require(repository, "the catalog names no repository")
    release = find_release(repository, name)
    if release is None:
        # Fails for a commit that GitHub does not have, which a tag cannot mark.
        gh("api", f"repos/{repository}/commits/{commit}", "--jq", ".sha")
        notes = f"Experimental data of `data/catalog.json` at {commit}. `index.json` lists the files, and `SHA256SUMS` the digests."
        fields = {
            "tag_name": name,
            "target_commitish": commit,
            "name": name,
            "body": notes,
        }
        pairs = [part for key in fields for part in ("-f", f"{key}={fields[key]}")]
        flags = ("-F", "draft=true", "-F", "prerelease=true")
        release = json.loads(
            gh("api", "-X", "POST", f"repos/{repository}/releases", *pairs, *flags)
        )
    missing = check_assets(repository, release, assets)
    if not release["draft"]:
        require(not missing, f"the published release lacks {', '.join(missing)}")
        log("I", f"{name} is published already, with the same assets")
        return
    if missing:
        paths = [str(target / file) for file in missing]
        gh("release", "upload", name, *paths, "--repo", repository)
        missing = check_assets(repository, release, assets)
        require(not missing, f"the draft still lacks {', '.join(missing)}")
    # By its ID, since another draft may have taken the name meanwhile.
    address = f"repos/{repository}/releases/{release['id']}"
    gh("api", "-X", "PATCH", address, "-F", "draft=false", "-f", "make_latest=false")
    log("I", f"published {name}")
