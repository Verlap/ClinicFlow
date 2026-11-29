"""Rule 6: a slot must fall entirely within one working window, in the provider's zone."""

from zoneinfo import ZoneInfo

from app.contexts.scheduling.application.ports import ProviderSnapshot
from app.contexts.scheduling.domain.value_objects import TimeSlot


def fits_working_hours(slot: TimeSlot, provider: ProviderSnapshot) -> bool:
    """Whether ``slot`` lies within a single working window of ``provider``.

    Weekday and times are evaluated in the provider's timezone. A slot that crosses local
    midnight (including one ending exactly at 00:00) never fits, because a window is a pair of
    ``time`` values within one day.
    """
    tz = ZoneInfo(provider.timezone)
    local_start = slot.starts_at.astimezone(tz)
    local_end = slot.ends_at.astimezone(tz)
    if local_start.date() != local_end.date():
        return False
    weekday = local_start.weekday()
    start, end = local_start.time(), local_end.time()
    return any(
        window.weekday == weekday and window.start_time <= start and end <= window.end_time
        for window in provider.working_windows
    )
