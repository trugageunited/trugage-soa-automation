"""First working day of the month in Saudi Arabia (week runs Sunday to Thursday)."""
import datetime as dt

FRIDAY, SATURDAY = 4, 5


def first_working_day(year: int, month: int) -> dt.date:
    d = dt.date(year, month, 1)
    if d.weekday() == FRIDAY:
        return d + dt.timedelta(days=2)  # Sunday the 3rd
    if d.weekday() == SATURDAY:
        return d + dt.timedelta(days=1)  # Sunday the 2nd
    return d


def is_run_day(today: dt.date) -> bool:
    return today == first_working_day(today.year, today.month)
