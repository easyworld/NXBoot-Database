"""Derive the HOS ceiling from a digest-verified official Atmosphere build.

The source is data only. Never import or execute files from upstream. Fetch
ams_api_version.h at the actual release asset's full commit SHA, which can
differ from the original tag if a release is rebuilt.
"""
import io
import re
import stat
import struct
import zipfile
import zlib


HEADER_PATH = "libraries/libvapours/include/vapours/ams/ams_api_version.h"
_MIB = 1024 * 1024
_PKG = "atmosphere/package3"


def _require(ok, reason):
    if not ok:
        raise ValueError("Atmosphere: " + reason)


def _triple(values):
    _require(len(values) == 3 and all(re.fullmatch(r"0|[1-9][0-9]{0,2}", v)
                                     for v in values), "invalid version")
    result = tuple(map(int, values))
    _require(result[0] > 0 and max(result) <= 255, "version out of range")
    return result


def _source_versions(text):
    _require(isinstance(text, str) and len(text) <= 65536, "invalid version header")
    # Upstream uses six unconditional decimal definitions, read by atmosphere.mk.
    text = re.sub(r"/\*.*?\*/|//[^\n]*", " ", text, flags=re.S)
    _require(not re.search(r"(?m)^\s*#\s*(?:if|else|elif|undef|include)|\\\r?\n|/\*", text),
             "conditional or unfamiliar version header")
    versions = []
    for prefix in ("ATMOSPHERE_RELEASE_VERSION", "ATMOSPHERE_SUPPORTED_HOS_VERSION"):
        values = []
        for suffix in ("MAJOR", "MINOR", "MICRO"):
            key = prefix + "_" + suffix
            hits = re.findall(r"(?m)^[ \t]*#[ \t]*define[ \t]+" + key + r"\b(.*)$", text)
            _require(len(hits) == 1, "missing or duplicate " + key)
            values.append(hits[0].strip())
        versions.append(_triple(values))
    return versions


def _package_header(data):
    _require(isinstance(data, bytes) and 65536 <= len(data) <= 8 * _MIB, "ZIP size")
    end = struct.unpack_from("<4s4H2IH", data, len(data) - 22)
    _require(end[:3] == (b"PK\x05\x06", 0, 0) and 0 < end[3] == end[4] <= 64
             and end[5] + end[6] == len(data) - 22 and not end[7], "ZIP directory")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        items = z.infolist()
        _require(len(items) == end[4], "entry count")
        seen = set()
        total = 0
        package = None
        for item in items:
            path = item.filename
            parts = path.removesuffix("/").split("/")
            folded = "/".join(parts).lower()
            _require(path == item.orig_filename and 0 < len(path) < 96
                     and all(re.fullmatch(r"[A-Za-z0-9_.+-]+", p)
                             and not p.endswith(".") for p in parts)
                     and folded not in seen, "unsafe or duplicate path")
            seen.add(folded)
            mode = stat.S_IFMT(item.external_attr >> 16)
            _require(mode in (0, stat.S_IFDIR if item.is_dir() else stat.S_IFREG)
                     and item.flag_bits & ~0x800 == 0 and item.compress_type in (0, 8),
                     "unsupported ZIP entry")
            total += item.file_size
            _require((item.file_size == item.compress_size == 0 if item.is_dir()
                      else 0 < item.file_size <= 16 * _MIB) and total <= 40 * _MIB,
                     "expanded size")
            if path == _PKG:
                package = item
        _require(package is not None and package.file_size == 8 * _MIB, "package3 size or path")
        # Read only the expected member. Consuming the entire member verifies its CRC.
        with z.open(package) as f:
            header = f.read(64)
            size = len(header)
            while chunk := f.read(65536):
                size += len(chunk)
        _require(size == package.file_size, "truncated package3")
    return header


def ams_ceiling(header_text, zip_bytes, version, commit_sha, release_body):
    """Return x.y.z or raise ValueError. Caller checks the ZIP SHA-256 first."""
    _require(isinstance(commit_sha, str) and re.fullmatch(r"[0-9a-f]{40}", commit_sha)
             and int(commit_sha, 16), "expected full build SHA")
    _require(isinstance(version, str) and isinstance(release_body, str), "invalid metadata")
    ams, hos = _source_versions(header_text)
    _require(_triple(version.split(".")) == ams, "tag and source disagree")
    try:
        header = _package_header(zip_bytes)
    except (zipfile.BadZipFile, EOFError, NotImplementedError, struct.error, zlib.error) as exc:
        raise ValueError("Atmosphere: unreadable release ZIP") from exc
    magic, offset = struct.unpack_from("<4sI", header)
    _require(magic == b"PK31" and offset == 0x20, "PK31 header")
    magic, size, _, content, count, cap, build, revision = struct.unpack_from("<4s7I", header, offset)
    _require(magic == b"FSS0" and size == 8 * _MIB and content == 64
             and 0 < count <= 64, "FSS0 header")
    _require(revision == int(commit_sha[:8], 16), "package3 commit mismatch")
    _require(build.to_bytes(4, "big") == bytes((*ams, 0)), "package3 version mismatch")
    _require(cap.to_bytes(4, "big") == bytes((*hos, 0)), "package3 HOS mismatch")
    # Notes can omit a new HOS or mention older releases. They never grant support.
    for mention in re.findall(r"\bsupport (?:was )?added for ([0-9]+\.[0-9]+\.[0-9]+)\b",
                              release_body, re.I):
        _require(_triple(mention.split(".")) <= hos, "support claim exceeds build ceiling")
    return ".".join(map(str, hos))
