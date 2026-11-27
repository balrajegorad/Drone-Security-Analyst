from datetime import timezone, timedelta

PROPERTY_TZ = timezone(timedelta(hours=5, minutes=30))

def local_time(ts):
    return ts.astimezone(PROPERTY_TZ) if ts.tzinfo else ts.replace(tzinfo=PROPERTY_TZ)
