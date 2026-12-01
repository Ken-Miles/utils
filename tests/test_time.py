import datetime

from ..src.kens_utils.clock import now, utcnow


def test_utcnow_is_aware_utc():
    current = utcnow()
    assert current.tzinfo is not None
    assert current.utcoffset() == datetime.timedelta(0)


def test_now_without_tz_is_naive():
    assert now().tzinfo is None


def test_now_with_tz_is_aware_in_that_zone():
    jst = datetime.timezone(datetime.timedelta(hours=9))
    current = now(jst)
    assert current.utcoffset() == datetime.timedelta(hours=9)
