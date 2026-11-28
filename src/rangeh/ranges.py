"""HTTP Range parsing, range coalescing and multipart/byteranges rendering.

The helpers are deliberately small and dependency free: a single Range field
value is parsed against a known representation size, the requested ranges are
clipped to the representation, a multipart/byteranges payload is rendered,
If-Range is evaluated and several independent values can be parsed as a batch.
"""

from __future__ import annotations

BOUNDARY = "rangeh-boundary"
MAX_RANGES = 16


def _parse_element(token, total):
    """Parse one ``first-last`` element. ``None`` means unsatisfiable/invalid."""
    first, _, last = token.partition("-")
    first = first.strip()
    last = last.strip()
    if not first:
        # Suffix form ``-n``: the final ``n`` bytes.
        if not last.isdigit():
            return None
        suffix = int(last)
        if suffix == 0:
            return None
        if suffix >= total:
            return (0, total - 1)
        return (total - suffix, total - 1)
    if not first.isdigit():
        return None
    start = int(first)
    if start >= total:
        return None
    if not last:
        return (start, total - 1)
    if not last.isdigit():
        return None
    end = int(last)
    if start > end:
        return None
    if end >= total:
        end = total - 1
    return (start, end)


def parse_range(value, size):
    """Parse one Range field value into inclusive ``(first, last)`` pairs.

    ``None`` means the Range header must be ignored and the full
    representation returned.  The origins are returned in request order and
    are neither merged nor de-duplicated.
    """
    if value is None:
        return None
    total = int(size)
    if total <= 0:
        return None
    text = str(value).strip()
    unit, sep, spec = text.partition("=")
    if not sep:
        return None
    if unit.strip().lower() != "bytes":
        return None
    parsed = []
    for element in spec.split(","):
        token = element.strip()
        if not token or "-" not in token:
            return None
        pair = _parse_element(token, total)
        if pair is None:
            return None
        parsed.append(pair)
    if not parsed:
        return None
    return parsed


def merge_ranges(ranges, size):
    """Return the coalesced ranges to serve for one response."""
    total = int(size)
    if total <= 0:
        return []
    cleaned = []
    for start, end in ranges:
        first = max(0, int(start))
        last = min(int(end), total - 1)
        if first > last:
            continue
        cleaned.append((first, last))
    cleaned.sort()
    merged = []
    for first, last in cleaned:
        if merged and first <= merged[-1][1] + 1:
            prev_first, prev_last = merged[-1]
            merged[-1] = (prev_first, max(prev_last, last))
        else:
            merged.append((first, last))
    if len(merged) > MAX_RANGES:
        raise ValueError("too many ranges")
    return merged


def build_multipart(ranges, body):
    """Render a multipart/byteranges payload for already coalesced ranges."""
    data = bytes(body)
    if not ranges:
        return b""
    marker = BOUNDARY.encode("ascii")
    if marker in data:
        raise ValueError("boundary collision")
    total = len(data)
    parts = []
    for start, end in ranges:
        parts.append(b"--" + marker + b"\r\n")
        parts.append(b"Content-Type: application/octet-stream\r\n")
        parts.append(b"Content-Range: bytes %d-%d/%d\r\n\r\n" % (start, end, total))
        parts.append(data[start:end + 1])
        parts.append(b"\r\n")
    parts.append(b"--" + marker + b"--\r\n")
    return b"".join(parts)


def _header(headers, name):
    wanted = name.lower()
    for key, value in (headers or {}).items():
        if str(key).lower() == wanted:
            return value
    return None


def _is_weak(tag):
    return str(tag).strip().startswith("W/")


def check_if_range(etag, last_modified, headers):
    """Return True when a partial response may be served for this request."""
    value = _header(headers, "if-range")
    if value is None:
        return True
    text = str(value).strip()
    if not text:
        return True
    if text.startswith('"') or text.startswith("W/"):
        # An entity-tag validator.  A weak validator never matches.
        if text.startswith("W/"):
            return False
        if etag is None:
            return False
        current = str(etag).strip()
        if _is_weak(current):
            return False
        return text == current
    if last_modified is None:
        return False
    return text == str(last_modified).strip()


def batch_parse(items):
    """Parse several independent ``(value, size)`` pairs."""
    return [parse_range(value, size) for value, size in items]
