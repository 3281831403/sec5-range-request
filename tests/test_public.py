"""Public smoke tests for HTTP Range handling."""

from __future__ import annotations

from rangeh import batch_parse, check_if_range, merge_ranges, parse_range

LAST_MODIFIED = "Wed, 21 Oct 2015 07:28:00 GMT"


def test_open_ended_range_reaches_the_last_byte() -> None:
    assert parse_range("bytes=500-", 1000) == [(500, 999)]


def test_overlapping_ranges_are_coalesced() -> None:
    assert merge_ranges([(0, 10), (5, 20)], 100) == [(0, 20)]


def test_ranges_are_clipped_to_the_representation() -> None:
    assert merge_ranges([(0, 200)], 100) == [(0, 99)]


def test_weak_validator_never_authorises_a_partial_response() -> None:
    assert check_if_range('"v1"', LAST_MODIFIED, {"if-range": 'W/"v1"'}) is False


def test_batch_items_use_their_own_representation_size() -> None:
    assert batch_parse([("bytes=0-4", 1000), ("bytes=5-", 10)]) == [[(0, 4)], [(5, 9)]]