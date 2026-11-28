"""Public interface for the sec5-range-request exercise."""

from .ranges import (
    BOUNDARY,
    MAX_RANGES,
    batch_parse,
    build_multipart,
    check_if_range,
    merge_ranges,
    parse_range,
)

__all__ = [
    "BOUNDARY",
    "MAX_RANGES",
    "parse_range",
    "merge_ranges",
    "build_multipart",
    "check_if_range",
    "batch_parse",
]