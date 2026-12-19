"""Read the two package-date tables and the FS version table of one Hekate tag.

These are upstream estimates. A trailing '+' is bounded by support explicitly
announced for this release, never interpreted as support for future firmware.
"""
import re
from datetime import date, datetime, timezone


_VER = r'[1-9][0-9]{0,2}(?:\.(?:0|[1-9][0-9]{0,2})){2}'
_PKG = re.compile(
    r'\{\s*"([0-9]{8})"\s*,\s*[A-Za-z0-9_]+(?:\s*,\s*[A-Za-z0-9_]+)*'
    r'\s*\},\s*//\s*(' + _VER + r')(?:(\+)|\s*-\s*(' + _VER + r'))?'
    r'(?:\s+\(Patched relocator\))?\.?')
_FS = re.compile(
    r'\{\s*"FS"\s*,\s*"(?:\\x[0-9a-fA-F]{2}){8}"\s*,\s*_fs_patches_[a-z0-9_]+'
    r'\s*\},\s*//\s*FS\s+(' + _VER + r')(?:-[0-9]+\.[0-9]+)?(\s+exFAT)?')


def _version(value):
    if not isinstance(value, str) or not re.fullmatch(_VER, value):
        raise ValueError('Malformed HOS version')
    parts = tuple(map(int, value.split('.')))
    if max(parts) > 255:
        raise ValueError('HOS version exceeds NXD1 field size')
    return parts


def _rows(text, declaration, pattern, limit):
    if not isinstance(text, str) or not 0 < len(text) <= 1_000_000 or '\x00' in text:
        raise ValueError('Invalid Hekate source')
    text = text.replace('\r\n', '\n')
    starts = list(re.finditer(r'(?m)^[ \t]*static\s+const\s+' + declaration +
                              r'\s*\[\s*\]\s*=\s*\{\s*$', text))
    if len(starts) != 1:
        raise ValueError('Missing or ambiguous Hekate table')
    start = starts[0]
    prefix = text[:start.start()]
    if prefix.rfind('/*') > prefix.rfind('*/') or re.search(r'(?m)^\s*#\s*if', prefix):
        raise ValueError('Commented or conditional table')
    body = text[start.end():]
    end = re.search(r'(?m)^[ \t]*\};[ \t]*$', body)
    if not end:
        raise ValueError('Unterminated Hekate table')
    lines = [line.strip() for line in body[:end.start()].split('\n') if line.strip()]
    if not 0 < len(lines) <= limit:
        raise ValueError('Unexpected Hekate table size')
    result = []
    for line in lines:
        match = pattern.fullmatch(line) if len(line) <= 512 else None
        if not match:
            raise ValueError('Unrecognized Hekate row')
        result.append(match.groups())
    return result


def parse_map(boot_text, nyx_text, fs_text, hos_max, previous):
    """Return NXD1 build rows or raise ValueError without changing previous."""
    ceiling = _version(hos_max)
    if (not isinstance(previous, list) or not 0 < len(previous) <= 96 or
            any(not isinstance(row, list) or len(row) != 3 for row in previous)):
        raise ValueError('Missing or invalid baseline')
    declaration = r'pkg1_id_t\s+_pkg1_ids'
    rows = _rows(boot_text, declaration, _PKG, 96)
    if rows != _rows(nyx_text, declaration, _PKG, 96) or len(rows) < len(previous):
        raise ValueError('Hekate tables disagree or lost existing entries')
    fs = _rows(fs_text, r'kip1_id_t\s+_kip_ids', _FS, 512)
    for exfat in (False, True):
        if max((_version(v) for v, flag in fs if bool(flag) == exfat), default=None) != ceiling:
            raise ValueError('Release and FS support ceilings disagree')
    today = datetime.now(timezone.utc).date()
    builds = []
    last = (0, 0, 0)
    for idx, (stamp, lo, plus, upper) in enumerate(rows):
        day = date(int(stamp[:4]), int(stamp[4:6]), int(stamp[6:]))
        if day > today or (idx and stamp <= builds[-1][0]):
            raise ValueError('Future or non-increasing package date')
        if plus and idx != len(rows) - 1:
            raise ValueError('Only the newest range may be open')
        hi = hos_max if plus else upper or lo
        low, high = _version(lo), _version(hi)
        if not last < low <= high <= ceiling:
            raise ValueError('Overlapping, reversed or out-of-bounds range')
        if low[0] != high[0] or (idx and low[0] > last[0]+1):
            raise ValueError('Unexpected firmware generation change')
        builds.append([stamp, lo, hi])
        last = high
    old_tail, tail = previous[-1], builds[len(previous)-1]
    if (last != ceiling or builds[:len(previous)-1] != previous[:-1] or
            tail[:2] != old_tail[:2] or _version(tail[2]) < _version(old_tail[2])):
        raise ValueError('History changed, support regressed or release not covered')
    return builds
