from datetime import date

import pytest

YEAR = (date(2025, 1, 1), date(2025, 12, 31))


@pytest.fixture
def stats(make_stats):
    return make_stats([
        ('2025-01-10T12:00:00Z', 1000, 'Sia'),
        ('2025-03-01T02:00:00Z', 2000, 'Siamese Dream'),  # still February in Barbados
        ('2025-12-01T12:00:00Z', 650, 'P!nk (Live)'),
    ])


def test_totals(stats):
    assert stats.get_total_listening(*YEAR) == 3650
    assert stats.get_total_listening_by_month() == {'2025-01-31': 1000, '2025-02-28': 2000, '2025-12-31': 650}
    assert stats.get_hour_listened(*YEAR) == {8: 1650, 22: 2000}


def test_exact_duplicates_count_once(make_stats):
    row = ('2025-01-10T12:00:00Z', 1000, 'A')
    stats = make_stats([row, row, ('2025-01-10T12:00:00Z', 1000, 'B')])
    assert stats.get_total_listening() == stats.get_total_listening(*YEAR) == 2000
    assert stats.get_total_listening_by_month() == {'2025-01-31': 2000}
    assert stats.get_hour_listened(*YEAR) == {8: 2000}


def test_average_uses_every_day_in_the_range(stats):
    assert stats.get_average_listening(*YEAR) == 10
    assert stats.get_average_listening(date(2020, 1, 1), date(2020, 12, 31)) == 0


def test_artist_name_must_match_exactly(stats):
    assert stats.get_artist_listening_time('sia') == 1000
    assert stats.get_artist_listening_time('P!nk (Live)') == 650


@pytest.mark.parametrize('last_play, expected', [
    ('2025-02-17T12:00:00Z', False),
    ('2025-12-31T12:00:00Z', False),  # the export could have been made that day
    ('2026-01-01T02:00:00Z', False),  # still December 31 in Barbados
    ('2026-01-01T12:00:00Z', True),
])
def test_full_history_needs_plays_after_the_range(make_stats, last_play, expected):
    stats = make_stats([('2025-01-10T12:00:00Z', 1000, 'A'), (last_play, 1000, 'A')])
    assert stats.has_full_history(*YEAR) is expected


def test_full_history_needs_plays_in_the_range(stats):
    assert not stats.has_full_history(date(2024, 1, 1), date(2024, 12, 31))
