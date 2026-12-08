import datetime as dt

from soa.schedule import first_working_day, is_run_day


def test_weekday_first():
    assert first_working_day(2026, 12) == dt.date(2026, 12, 1)  # Tuesday


def test_friday_first_moves_to_sunday():
    assert dt.date(2027, 1, 1).weekday() == 4
    assert first_working_day(2027, 1) == dt.date(2027, 1, 3)


def test_saturday_first_moves_to_sunday():
    assert dt.date(2026, 8, 1).weekday() == 5
    assert first_working_day(2026, 8) == dt.date(2026, 8, 2)


def test_sunday_first_runs_on_first():
    assert dt.date(2026, 11, 1).weekday() == 6
    assert first_working_day(2026, 11) == dt.date(2026, 11, 1)


def test_exactly_one_run_day_in_days_1_to_3_every_month():
    for y in (2026, 2027, 2028):
        for m in range(1, 13):
            days = [dt.date(y, m, d) for d in (1, 2, 3) if is_run_day(dt.date(y, m, d))]
            assert len(days) == 1
            assert days[0].weekday() not in (4, 5)
