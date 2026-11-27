"""Explicit capture clock and visual lighting are independent evidence."""
from datetime import datetime, timedelta


def parse_capture_start(value):
    if value is None:
        return None
    ts = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if ts.utcoffset() is None:
        raise ValueError('capture_start must include a timezone offset')
    return ts


def capture_flags(start, offset, lighting):
    return {'capture_time_known': start is not None,
            'capture_timestamp': (start + timedelta(seconds=offset)).isoformat() if start else None,
            'timestamp_source': 'user_supplied_capture_start' if start else 'processing_time_proxy',
            'lighting': lighting if lighting in ('daylight', 'dark', 'uncertain') else 'uncertain'}
