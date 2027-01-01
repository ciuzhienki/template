# TEMPLATE MANAGED
# Packs groups into the cache, reads them back, and downloads them by byte range.

import gzip
import hashlib
import io
import os
import tarfile
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

from catalog import CACHE, Invalid, log, packages, require, tag

HOST = "https://github.com"
BLOCK = 1 << 20


def copy(source, output, info, name):
    """Copy exactly the bytes that the catalog names, or fail."""
    left, digest = info["bytes"], hashlib.sha256()
    while left:
        data = source.read(min(BLOCK, left))
        require(data, f"{name}: ends early")
        digest.update(data)
        left -= len(data)
        if output:
            output.write(data)
    require(digest.hexdigest() == info["sha256"], f"{name}: SHA-256 differs")


def member(output, level):
    return gzip.GzipFile(
        filename="", fileobj=output, mode="wb", compresslevel=level, mtime=0
    )


def trailer():
    """End the tar archive of a package, in a gzip member of its own."""
    stream = io.BytesIO()
    with member(stream, 0) as output:
        output.write(bytes(2 * tarfile.BLOCKSIZE))
    return stream.getvalue()


TRAILER = trailer()


def regular(base, name):
    """Find a file below a directory, and refuse a link, which could lead out of it."""
    path = base / name
    require(path.is_file(), f"no file {path}")
    require(path.resolve() == base.resolve() / name, f"{path} is or lies behind a link")
    return path


def describe(path):
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"bytes": path.stat().st_size, "sha256": digest}


def cached(group):
    return CACHE / f"{group['sha256']}.tar.gz"


def present(group):
    path = cached(group)
    return path.is_file() and describe(path) == {
        "bytes": group["bytes"],
        "sha256": group["sha256"],
    }


def pack(group, records):
    """Write the files of a group into the cache, and record what was written."""
    CACHE.mkdir(parents=True, exist_ok=True)
    files = []
    with tempfile.TemporaryDirectory(dir=CACHE) as work:
        partial = Path(work) / "group"
        with partial.open("xb") as stream, member(stream, 6) as output:
            for name in sorted(group["files"]):
                path = regular(records, name)
                info = {"path": name, **describe(path)}
                entry = tarfile.TarInfo(name)
                entry.size, entry.mode = info["bytes"], 0o644
                output.write(entry.tobuf(format=tarfile.PAX_FORMAT))
                with path.open("rb") as source:
                    copy(source, output, info, name)
                output.write(bytes(-entry.size % tarfile.BLOCKSIZE))
                files.append(info)
        group.update(files=files, **describe(partial))
        os.replace(partial, cached(group))


def members(group):
    """Give each file of a cached group with a stream, whose bytes copy checks."""
    require(
        present(group),
        f"{group['id']}: is not in the cache (hint: mise run data fetch)",
    )
    with tarfile.open(cached(group), "r|gz") as archive:
        entries = iter(archive)
        for info in group["files"]:
            entry = next(entries, None)
            require(
                entry and entry.isreg() and entry.name == info["path"],
                f"{group['id']}: the archive lacks {info['path']}",
            )
            require(entry.size == info["bytes"], f"{info['path']}: the size differs")
            yield info, archive.extractfile(entry)
        require(next(entries, None) is None, f"{group['id']}: has more files")


def unpack(group, destination=None):
    """Check every file of a cached group, and write each to the destination."""
    for info, source in members(group):
        if destination is None:
            copy(source, None, info, info["path"])
            continue
        path = destination / info["path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as output:
            copy(source, output, info, info["path"])


class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        require(newurl.startswith("https://"), "a redirect leaves HTTPS")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def open_range(catalog, name, start, size, directory):
    """Open a package at a group, in a directory or in the release."""
    if directory:
        stream = (directory / name).open("rb")
        stream.seek(start)
        return stream
    url = f"{HOST}/{catalog['repository']}/releases/download/{tag(catalog)}/{name}"
    span = {"Range": f"bytes={start}-{start + size - 1}"}
    opener = urllib.request.build_opener(Redirect)
    try:
        response = opener.open(urllib.request.Request(url, headers=span), timeout=90)
    except urllib.error.HTTPError as error:
        raise Invalid(
            f"{url}: {error} (hint: is the data of this catalog published?)"
        ) from error
    if response.status != 206:
        response.close()
        raise Invalid(f"{url}: the server ignores byte ranges")
    return response


def runs(spans, wanted):
    """Join the wanted groups that follow each other, for one request each."""
    result, end = [], None
    for start, group in spans:
        if group["id"] not in wanted:
            continue
        if start != end:
            result.append((start, []))
        result[-1][1].append(group)
        end = start + group["bytes"]
    return result


def fetch(catalog, chosen, directory):
    wanted = {group["id"] for group in chosen if not present(group)}
    require(
        directory or catalog["repository"] or not wanted,
        "the catalog names no repository (hint: set it, or pass --from)",
    )
    CACHE.mkdir(parents=True, exist_ok=True)
    for name, package in packages(catalog).items():
        for start, groups in runs(package["spans"], wanted):
            size = sum(group["bytes"] for group in groups)
            with open_range(
                catalog, f"{name}.tar.gz", start, size, directory
            ) as source:
                for group in groups:
                    with tempfile.TemporaryDirectory(dir=CACHE) as work:
                        partial = Path(work) / "group"
                        with partial.open("xb") as output:
                            copy(source, output, group, group["id"])
                        os.replace(partial, cached(group))
    log("I", f"fetched {len(wanted)} of {len(chosen)} groups, the rest was cached")
