from datetime import datetime, timedelta, timezone


HEARTBEAT_INTERVAL_SECONDS = 5

RIDER_OFFLINE_AFTER_SECONDS = 60


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def get_online_cutoff() -> datetime:

    return utc_now() - timedelta(
        seconds=RIDER_OFFLINE_AFTER_SECONDS
    )


def is_rider_online(rider) -> bool:

    if not rider.is_available:
        return False

    if rider.location_updated_at is None:
        return False

    return (
        rider.location_updated_at
        > get_online_cutoff()
    )