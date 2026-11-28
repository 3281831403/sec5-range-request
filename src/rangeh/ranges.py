"""HTTP Range parsing, range coalescing and multipart/byteranges rendering.

The helpers are deliberately small and dependency free: a single Range field
value is parsed against a known representation size, the requested ranges are
clipped to the representation, a multipart/byteranges payload is rendered,
If-Range is evaluated and several independent values can be parsed as a batch.
"""

from __future__ import annotations

BOUNDARY = "rangeh-boundary"
MAX_RANGES = 16


def parse_range(value, size):
    """Parse one Range field value into inclusive ``(first, last)`` pairs.

    ``None`` means the Range header must be ignored and the full
    representation returned.
    """
    if value is None:
        return None
    text = str(value).strip()
    if not text or "=" not in text:
        return None
    unit, _, spec = text.partition("=")
    if "bytes" not in unit.strip().lower():
        return None
    if int(size) <= 0:
        return None
    total = int(size)
    parsed = []
    for element in spec.split(","):
        token = element.strip()
        if not token or "-" not in token:
            return None
        first, _, last = token.partition("-")
        first = first.strip()
        last = last.strip()
        if not first:
            if not last.isdigit():
                return None
            suffix = int(last)
            if suffix <= 0:
                suffix = total
            parsed.append((max(0, total - suffix), total - 1))
            continue
        if not first.isdigit():
            return None
        start = int(first)
        if start >= total:
            return None
        if not last:
            parsed.append((start, total))
            continue
        if not last.isdigit():
            return None
        end = int(last)
        if start > end:
            return None
        parsed.append((start, min(end, total - 1)))
    if not parsed:
        return None
    return parsed


def merge_ranges(ranges, size):
    """Return the ranges to serve for one response."""
    total = int(size)
    if total <= 0:
        return []
    cleaned = []
    for start, end in ranges:
        first = max(0, int(start))
        last = min(int(end), total)
        if first > last:
            continue
        cleaned.append((first, last))
    cleaned.sort()
    merged = list(cleaned)
    return merged


def build_multipart(ranges, body):
    """Render a multipart/byteranges payload for already coalesced ranges."""
    data = bytes(body)
    if not ranges:
        return b""
    marker = BOUNDARY.encode("ascii")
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
    for key, value in (headers or {}).items():
        if str(key) == name:
            return value
    return None


def check_if_range(etag, last_modified, headers):
    """Return True when a partial response may be served for this request."""
    value = _header(headers, "if-range")
    if value is None:
        return True
    text = str(value).strip()
    if not text:
        return True
    if text.startswith('"') or text.startswith("W/"):
        if etag is None:
            return False
        if text.startswith("W/"):
            text = text[2:]
        current = str(etag).strip()
        if current.startswith("W/"):
            return False
        return text == current
    if last_modified is None:
        return False
    return text == str(last_modified).strip()


def batch_parse(items):
    """Parse several independent ``(value, size)`` pairs."""
    results = []
    shared = None
    for value, size in items:
        if shared is None:
            shared = size
        results.append(parse_range(value, shared))
    return results