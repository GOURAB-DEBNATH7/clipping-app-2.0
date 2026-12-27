from clipforge.core import fmt_ts, parse_manual, parse_ts


def test_parse_ts_formats():
    assert parse_ts("95.5") == 95.5
    assert parse_ts("2:03") == 123.0
    assert parse_ts("1:02:03") == 3723.0


def test_fmt_ts():
    assert fmt_ts(65) == "1:05"
    assert fmt_ts(3723) == "1:02:03"


def test_parse_manual_multiple_clips():
    clips = parse_manual("0:30-1:15 Intro\n2:00-2:45 Best tip")
    assert [(clip.start, clip.end, clip.title) for clip in clips] == [
        (30.0, 75.0, "Intro"),
        (120.0, 165.0, "Best tip"),
    ]
