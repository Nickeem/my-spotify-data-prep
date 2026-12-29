from datetime import date

import pytest

import ListeningAnalysis as analysis_module

SONG = 60_000


@pytest.fixture
def analyse(make_stats, monkeypatch):
    monkeypatch.setattr(analysis_module, 'MIN_YEAR_PLAYS', 2)
    return lambda rows: make_stats(rows).analysis


def test_top_lists(analyse):
    analysis = analyse([
        ('2025-01-01T12:00:00Z', SONG, 'A', 'One', 'X'),
        ('2025-01-02T12:00:00Z', SONG, 'A', 'One', 'Y'),  # same song on another album
        ('2025-01-03T12:00:00Z', 5 * SONG, 'B', 'One', 'X'),  # same names by another artist
        ('2025-01-04T12:00:00Z', 29_999, 'B', 'One', 'X'),  # time counts, but not as a play
        ('2025-01-05T12:00:00Z', 9 * SONG, None, None, None),  # podcast
    ])
    assert analysis.get_top_artists() == [
        {'artist': 'B', 'ms_played': 5 * SONG + 29_999}, {'artist': 'A', 'ms_played': 2 * SONG}]
    assert analysis.get_top_songs() == [
        {'track': 'One', 'artist': 'A', 'plays': 2}, {'track': 'One', 'artist': 'B', 'plays': 1}]
    assert analysis.get_top_albums(limit=2) == [
        {'album': 'X', 'artist': 'B', 'ms_played': 5 * SONG + 29_999},
        {'album': 'X', 'artist': 'A', 'ms_played': SONG}]


def test_exact_duplicates_count_once(analyse):
    row = ('2025-01-01T12:00:00Z', SONG, 'A')
    analysis = analyse([row, row])
    assert analysis.get_top_artists() == [{'artist': 'A', 'ms_played': SONG}]
    assert analysis.get_top_songs()[0]['plays'] == 1


def test_yearly_stats(analyse):
    analysis = analyse([
        ('2016-12-24T12:00:00Z', SONG, 'Early'),  # too few plays in 2016
        ('2023-06-01T12:00:00Z', SONG, 'A'), ('2023-06-02T12:00:00Z', SONG, 'A'),
        ('2024-01-01T12:00:00Z', 2 * SONG, 'A'), ('2024-05-01T12:00:00Z', SONG, 'B'),
        ('2024-06-01T12:00:00Z', 1000, 'C'),  # not played long enough to be new in 2024
        ('2025-01-01T12:00:00Z', 9 * SONG, 'C'), ('2025-02-01T12:00:00Z', SONG, 'B'),
    ])
    assert analysis.get_top_artist_by_year() == [
        {'year': 2023, 'artist': 'A', 'ms_played': 2 * SONG, 'complete': False},  # starts in June
        {'year': 2024, 'artist': 'A', 'ms_played': 2 * SONG, 'complete': True},
        {'year': 2025, 'artist': 'C', 'ms_played': 9 * SONG, 'complete': False},  # ends in February
    ]
    assert analysis.get_new_artists_by_year() == [
        {'year': 2024, 'new_artists': 1, 'top_artist': 'B', 'complete': True},
        {'year': 2025, 'new_artists': 1, 'top_artist': 'C', 'complete': False},
    ]


def test_longest_streak(analyse):
    analysis = analyse([
        ('2024-12-31T12:00:00Z', SONG, 'A'), ('2025-01-01T12:00:00Z', SONG, 'A'),
        ('2025-01-01T15:00:00Z', SONG, 'A'), ('2025-01-02T12:00:00Z', SONG, 'A'),
        ('2025-01-03T12:00:00Z', 1000, 'A'),  # too short to continue the streak
        ('2025-01-04T12:00:00Z', SONG, 'A'),
    ])
    assert analysis.get_longest_streak() == 3


def test_weekday_hours_include_hours_without_plays(analyse):
    analysis = analyse([
        ('2025-01-07T02:00:00Z', SONG, 'A'),  # Monday 22:00 in Barbados
        ('2025-01-12T12:00:00Z', SONG, 'A'),  # Sunday 08:00
        ('2026-01-05T12:00:00Z', SONG, 'A'),  # outside the range
    ])
    hours = analysis.get_weekday_hours(date(2025, 1, 1), date(2025, 12, 31))
    assert [len(day) for day in hours] == [24] * 7
    assert hours[0][22] == hours[6][8] == SONG
    assert sum(map(sum, hours)) == 2 * SONG
