from datetime import date, datetime
from fastapi.testclient import TestClient

from app.main import app
from app.services.availability import IST_TZ, generate_slots_for_date
from app.services.supabase_repo import SlotConflictError


def test_generate_slots_skips_past_and_excludes_booked_and_blocked():
    target = date(2026, 12, 10)
    now_ist = datetime(2026, 12, 10, 10, 15, tzinfo=IST_TZ)  # 10:15 AM IST
    hours = {
        "is_open": True,
        "morning_start": "09:30",
        "morning_end": "11:30",
        "evening_start": "16:30",
        "evening_end": "17:30",
        "slot_duration_mins": 30,
    }
    booked = [
        (datetime(2026, 12, 10, 10, 30, tzinfo=IST_TZ), datetime(2026, 12, 10, 11, 0, tzinfo=IST_TZ))
    ]
    blocked = [
        (datetime(2026, 12, 10, 16, 30, tzinfo=IST_TZ), datetime(2026, 12, 10, 17, 0, tzinfo=IST_TZ))
    ]

    slots = generate_slots_for_date(target, hours, booked, blocked, now_ist=now_ist)
    by_time = {s["time"]: s["available"] for s in slots}

    # 09:30 and 10:00 are in the past relative to 10:15 AM
    assert "09:30" not in by_time
    assert "10:00" not in by_time
    # 10:30 is booked, 11:00 is free
    assert by_time["10:30"] is False
    assert by_time["11:00"] is True
    # 16:30 is blocked, 17:00 is free
    assert by_time["16:30"] is False
    assert by_time["17:00"] is True


def test_sunday_closed_returns_no_slots():
    sunday = date(2026, 12, 13)
    slots = generate_slots_for_date(sunday, {"is_open": False}, [], [])
    assert slots == []


def test_public_book_returns_409_with_refreshed_slots_on_conflict(monkeypatch):
    import app.main as main_mod

    def raise_conflict(_):
        raise SlotConflictError("Slot already taken")

    monkeypatch.setattr(main_mod, "book_public_appointment", raise_conflict)
    monkeypatch.setattr(
        main_mod,
        "get_available_slots_for_date",
        lambda d: [{"time": "11:00", "label": "11:00 AM", "session": "morning", "start_iso": f"{d}T11:00:00+05:30", "available": True}],
    )

    client = TestClient(app)
    resp = client.post(
        "/api/v1/public/book",
        json={
            "patient_name": "Arun",
            "phone": "9876543210",
            "age": 30,
            "start_iso": "2026-12-11T10:30:00+05:30",
        },
    )
    assert resp.status_code == 409
    body = resp.json()
    assert "Slot already taken" in body["detail"]
    assert len(body["refreshed_slots"]) == 1
    assert body["refreshed_slots"][0]["time"] == "11:00"
