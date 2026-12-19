"""UTC intervals are half-open internally; checkpoints split on milliseconds."""
from datetime import datetime, time, timedelta, timezone

import pytz


TICK = timedelta(milliseconds=1)
UTC = timezone.utc


def latest_submission_day(today):
    # Yesterday can advance up to retrieval_cutoff. Only a full day can finish.
    return today - timedelta(days=1)


def local_datetime(value, zone):
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(pytz.timezone(zone))


def day_bounds(day, zone='UTC'):
    tz = pytz.timezone(zone)

    def midnight(value):
        wall_time = datetime.combine(value, time.min)
        try:
            return tz.localize(wall_time, is_dst=None).astimezone(UTC)
        except pytz.AmbiguousTimeError:
            # Include both occurrences of a repeated midnight.
            return min(tz.localize(wall_time, is_dst=dst).astimezone(UTC) for dst in (True, False))
        except pytz.NonExistentTimeError:
            # A skipped midnight starts the day at the first valid instant.
            return max(tz.localize(wall_time, is_dst=dst).astimezone(UTC) for dst in (True, False))

    return midnight(day), midnight(day + timedelta(days=1))


def retrieval_cutoff(delay_hours=12, now=None, zone='UTC'):
    now = (now or datetime.now(UTC)).astimezone(UTC)
    midnight, _end = day_bounds(local_datetime(now, zone).date(), zone)
    cutoff = min(midnight, now - timedelta(hours=delay_hours))
    return cutoff.replace(microsecond=cutoff.microsecond // 1000 * 1000)


def api_stamp(value):
    return value.isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def hourly_intervals(start, end):
    """Partition a UTC interval at hour boundaries, with inclusive millisecond ends."""
    while start < end:
        following = min(start.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1), end)
        yield start, following - TICK
        start = following


def api_inclusive_end(last_millisecond):
    # ETA timestamps can contain seven fractional digits (.NET DateTime ticks).
    # Include the whole last millisecond, while excluding the next boundary.
    previous = last_millisecond + TICK - timedelta(microseconds=1)
    return previous.strftime('%Y-%m-%dT%H:%M:%S.%f') + '9Z'


def split_interval(start, end):
    """Split inclusive millisecond API bounds, without gaps or overlap."""
    if end - start < TICK:
        raise ValueError('ETA result limit reached within one millisecond')
    midpoint = start + (end - start) / 2
    midpoint = midpoint.replace(microsecond=midpoint.microsecond // 1000 * 1000)
    return (start, midpoint), (midpoint + TICK, end)
