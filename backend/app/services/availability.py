from datetime import date, datetime, time, timedelta, timezone
from typing import Optional

IST_TZ = timezone(timedelta(hours=5, minutes=30))


def _parse_hhmm(val: str) -> time:
    parts = str(val).split(":")
    return time(int(parts[0]), int(parts[1]))


def _overlaps(a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime) -> bool:
    return a_start < b_end and a_end > b_start


def generate_slots_for_date(
    target_date: date,
    clinic_hours: Optional[dict],
    booked_ranges: list[tuple[datetime, datetime]],
    blocked_ranges: list[tuple[datetime, datetime]],
    now_ist: Optional[datetime] = None,
) -> list[dict]:
    """
    Generate morning & evening time slots for `target_date`, marking each slot
    available=True/False against existing appointments, blocked_slots, and past times.
    """
    if clinic_hours is None or not clinic_hours.get("is_open", True):
        return []

    current_ist = (now_ist or datetime.now(IST_TZ)).astimezone(IST_TZ)
    duration = int(clinic_hours.get("slot_duration_mins", 30))

    windows = [
        ("morning", _parse_hhmm(clinic_hours["morning_start"]), _parse_hhmm(clinic_hours["morning_end"])),
        ("evening", _parse_hhmm(clinic_hours["evening_start"]), _parse_hhmm(clinic_hours["evening_end"])),
    ]

    slots: list[dict] = []
    for session_name, win_start, win_end in windows:
        cursor = datetime.combine(target_date, win_start, tzinfo=IST_TZ)
        end_dt = datetime.combine(target_date, win_end, tzinfo=IST_TZ)

        while cursor + timedelta(minutes=duration) <= end_dt:
            slot_end = cursor + timedelta(minutes=duration)

            # Skip past slots if booking for today
            if target_date == current_ist.date() and cursor <= current_ist:
                cursor = slot_end
                continue
            if target_date < current_ist.date():
                cursor = slot_end
                continue

            is_booked = any(_overlaps(cursor, slot_end, b0, b1) for b0, b1 in booked_ranges)
            is_blocked = any(_overlaps(cursor, slot_end, blk0, blk1) for blk0, blk1 in blocked_ranges)

            slots.append(
                {
                    "time": cursor.strftime("%H:%M"),
                    "label": cursor.strftime("%I:%M %p"),
                    "session": session_name,
                    "start_iso": cursor.isoformat(),
                    "available": not (is_booked or is_blocked),
                }
            )
            cursor = slot_end

    return slots
