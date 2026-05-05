from database import bookings_collection
from bson import ObjectId
from fastapi import HTTPException
from datetime import datetime, timedelta
import asyncio

def format_booking(booking):
    return {
        "id": str(booking["_id"]),
        "name": booking.get("name", ""),
        "father_name": booking.get("father_name", ""),
        "mobile": booking.get("mobile", ""),
        "address": booking.get("address", ""),
        "seat_number": int(booking.get("seat_number", 0)),
        "start_time": booking.get("start_time", ""),
        "end_time": booking.get("end_time", ""),
        "admission_date": booking.get("admission_date", ""),
        "fee_paid": float(booking.get("fee_paid", 0.0)),
        "sms_sent": booking.get("sms_sent", False),
        "reminder_stage": booking.get("reminder_stage", "none"),
        "first_reminder_sent_at": booking.get("first_reminder_sent_at"),
        "second_reminder_sent_at": booking.get("second_reminder_sent_at"),
        "final_reminder_sent_at": booking.get("final_reminder_sent_at"),
    }

async def handle_db_operation(operation, *args, **kwargs):
    try:
        return await operation(*args, **kwargs)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")

def seat_availability_query(seat_number, start_time, end_time):
    return {
        "seat_number": seat_number,
        "$or": [{"start_time": {"$lt": end_time}, "end_time": {"$gt": start_time}}]
    }

def parse_saved_date(value: str):
    if not value:
        return None
    try:
        return datetime.strptime(value[:10], "%Y-%m-%d").date()
    except Exception:
        return None

def get_deactivation_date(booking: dict, completion_date):
    final_sent_date = parse_saved_date(booking.get("final_reminder_sent_at"))
    if final_sent_date:
        return final_sent_date + timedelta(days=1)
    return completion_date + timedelta(days=6)

async def add_booking(booking_data: dict) -> dict:
    booking_data["seat_number"] = int(booking_data["seat_number"])
    booking_data["fee_paid"] = float(booking_data.get("fee_paid", 0.0))
    booking_data["sms_sent"] = False
    booking_data["reminder_stage"] = "none"
    booking_data["first_reminder_sent_at"] = None
    booking_data["second_reminder_sent_at"] = None
    booking_data["final_reminder_sent_at"] = None
    seat_number, start_time, end_time = booking_data["seat_number"], booking_data["start_time"], booking_data["end_time"]

    if await bookings_collection.find_one(seat_availability_query(seat_number, start_time, end_time)):
        raise HTTPException(status_code=400, detail=f"Seat {seat_number} is already booked for the specified time period.")

    result = await handle_db_operation(bookings_collection.insert_one, booking_data)
    return {"id": str(result.inserted_id), **booking_data}

async def get_all_bookings():
    bookings = await handle_db_operation(bookings_collection.find().to_list, length=200)
    return [format_booking(b) for b in bookings]

async def get_booking(booking_id: str):
    booking = await handle_db_operation(bookings_collection.find_one, {"_id": ObjectId(booking_id)})
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    return format_booking(booking)

async def delete_booking(booking_id: str):
    result = await handle_db_operation(bookings_collection.delete_one, {"_id": ObjectId(booking_id)})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Booking not found")
    return {"message": "Booking deleted successfully"}

async def check_seat_availability(start_time: str, end_time: str):
    booked_seats = {
        int(booking["seat_number"]) for booking in await handle_db_operation(
            bookings_collection.find(
                {"$or": [{"start_time": {"$lt": end_time}, "end_time": {"$gt": start_time}}]},
                {"seat_number": 1}
            ).to_list, length=200)
    }
    return sorted(set(range(1, 73)) - booked_seats)

async def get_completed_one_month_bookings():
    current_date = datetime.now().date()
    bookings = await handle_db_operation(bookings_collection.find().to_list, length=200)
    result = []
    for b in bookings:
        try:
            admit_date = datetime.strptime(b.get("admission_date", ""), "%Y-%m-%d").date()
            completion_date = admit_date + timedelta(days=30)
            if current_date >= completion_date:
                result.append({
                    "id": str(b["_id"]),
                    "name": b.get("name", ""),
                    "mobile": b.get("mobile", ""),
                    "seat_number": int(b.get("seat_number", 0)),
                    "admission_date": b.get("admission_date", ""),
                    "completion_date": completion_date.strftime("%Y-%m-%d"),
                    "sms_sent": b.get("sms_sent", False),
                    "reminder_stage": b.get("reminder_stage", "none"),
                    "first_reminder_sent_at": b.get("first_reminder_sent_at"),
                    "second_reminder_sent_at": b.get("second_reminder_sent_at"),
                    "final_reminder_sent_at": b.get("final_reminder_sent_at"),
                    "deactivate_on": get_deactivation_date(b, completion_date).strftime("%Y-%m-%d"),
                })
        except Exception:
            pass
    return result

async def update_booking(booking_id: str, booking_data: dict):
    if not await handle_db_operation(bookings_collection.find_one, {"_id": ObjectId(booking_id)}):
        raise HTTPException(status_code=404, detail="Booking not found")
    booking_data["seat_number"] = int(booking_data["seat_number"])
    booking_data["fee_paid"] = float(booking_data.get("fee_paid", 0.0))
    booking_data["sms_sent"] = False
    booking_data["reminder_stage"] = "none"
    booking_data["first_reminder_sent_at"] = None
    booking_data["second_reminder_sent_at"] = None
    booking_data["final_reminder_sent_at"] = None
    result = await handle_db_operation(bookings_collection.update_one, {"_id": ObjectId(booking_id)}, {"$set": booking_data})
    if result.modified_count == 0:
        raise HTTPException(status_code=400, detail="No changes detected")
    return {"message": "Booking updated successfully"}

async def get_seat_details_from_system(seat_number: int):
    bookings = await handle_db_operation(bookings_collection.find({"seat_number": seat_number}).to_list, length=100)
    return [format_booking(b) for b in bookings]

async def mark_sms_sent(booking_id: str):
    await mark_reminder_sent(booking_id, "first")

async def mark_reminder_sent(booking_id: str, stage: str):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    field_by_stage = {
        "first": "first_reminder_sent_at",
        "second": "second_reminder_sent_at",
        "final": "final_reminder_sent_at",
    }
    update = {"reminder_stage": stage}
    if stage == "first":
        update["sms_sent"] = True
    if stage in field_by_stage:
        update[field_by_stage[stage]] = now
    await handle_db_operation(bookings_collection.update_one, {"_id": ObjectId(booking_id)}, {"$set": update})

async def renew_booking_payment(booking_id: str, fee_paid: float = 0.0):
    booking = await handle_db_operation(bookings_collection.find_one, {"_id": ObjectId(booking_id)})
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    required_fields = {
        "name": "Name",
        "father_name": "Father name",
        "mobile": "Mobile",
        "address": "Address",
        "seat_number": "Seat number",
        "start_time": "Start time",
        "end_time": "End time",
        "admission_date": "Admission date",
    }
    missing = [
        label for field, label in required_fields.items()
        if booking.get(field) in (None, "", 0)
    ]
    if fee_paid <= 0:
        missing.append("Renewal fee")
    if missing:
        raise HTTPException(status_code=400, detail=f"Please fill before renew: {', '.join(missing)}")
    update = {
        "admission_date": datetime.now().date().strftime("%Y-%m-%d"),
        "fee_paid": float(fee_paid),
        "sms_sent": False,
        "reminder_stage": "none",
        "first_reminder_sent_at": None,
        "second_reminder_sent_at": None,
        "final_reminder_sent_at": None,
    }
    await handle_db_operation(bookings_collection.update_one, {"_id": ObjectId(booking_id)}, {"$set": update})
    return {"message": "Payment marked and seat renewed successfully"}

async def deactivate_booking_for_nonpayment(booking_id: str):
    return await delete_booking(booking_id)

def get_due_reminder_stage(booking: dict, current_date=None):
    current_date = current_date or datetime.now().date()
    try:
        admit_date = datetime.strptime(booking.get("admission_date", ""), "%Y-%m-%d").date()
    except Exception:
        return None

    completion_date = admit_date + timedelta(days=30)
    first_sent_date = parse_saved_date(booking.get("first_reminder_sent_at"))
    second_sent_date = parse_saved_date(booking.get("second_reminder_sent_at"))
    final_sent_date = parse_saved_date(booking.get("final_reminder_sent_at"))
    second_date = (first_sent_date + timedelta(days=4)) if first_sent_date else completion_date + timedelta(days=4)
    final_date = (second_sent_date + timedelta(days=1)) if second_sent_date else completion_date + timedelta(days=5)
    deactivate_date = (final_sent_date + timedelta(days=1)) if final_sent_date else completion_date + timedelta(days=6)
    stage = booking.get("reminder_stage") or "none"

    if stage == "final" and current_date >= deactivate_date:
        return "deactivate"
    if stage == "second" and current_date >= final_date:
        return "final"
    if stage == "first" and current_date >= second_date:
        return "second"
    if stage == "none" and current_date >= completion_date:
        return "first"
    return None

async def process_monthly_renewal_actions(send_message):
    bookings = await handle_db_operation(bookings_collection.find().to_list, length=500)
    sent, manual_deactivation_due, skipped, failed = [], [], [], []
    reminder_jobs = []

    for booking in bookings:
        action = get_due_reminder_stage(booking)
        name = booking.get("name", "")
        if not action:
            skipped.append(name)
            continue

        booking_id = str(booking["_id"])
        seat_number = int(booking.get("seat_number", 0))
        admit_date = parse_saved_date(booking.get("admission_date"))
        completion_date = (admit_date + timedelta(days=30)).strftime("%Y-%m-%d") if admit_date else ""
        if action == "deactivate":
            manual_deactivation_due.append({"id": booking_id, "name": name, "seat_number": seat_number})
            continue

        reminder_jobs.append({
            "id": booking_id,
            "mobile": booking.get("mobile", ""),
            "name": name,
            "seat_number": seat_number,
            "stage": action,
            "completion_date": completion_date,
        })

    semaphore = asyncio.Semaphore(10)

    async def send_one(job):
        async with semaphore:
            ok = await asyncio.to_thread(
                send_message,
                job["mobile"],
                job["name"],
                job["seat_number"],
                job["stage"],
                job["completion_date"],
            )
            return job, ok

    results = await asyncio.gather(*(send_one(job) for job in reminder_jobs))
    for job, ok in results:
        if ok:
            await mark_reminder_sent(job["id"], job["stage"])
            sent.append({"name": job["name"], "seat_number": job["seat_number"], "stage": job["stage"]})
        else:
            failed.append({"name": job["name"], "seat_number": job["seat_number"], "stage": job["stage"]})

    return {
        "sent": sent,
        "manual_deactivation_due": manual_deactivation_due,
        "deactivated": [],
        "skipped": skipped,
        "failed": failed,
    }

async def get_monthly_collection():
    """Returns fee collected per month"""
    bookings = await handle_db_operation(bookings_collection.find().to_list, length=200)
    monthly = {}
    for b in bookings:
        try:
            admit_date = datetime.strptime(b.get("admission_date", ""), "%Y-%m-%d")
            key = admit_date.strftime("%Y-%m")          # e.g. "2025-03"
            label = admit_date.strftime("%B %Y")        # e.g. "March 2025"
            fee = float(b.get("fee_paid", 0.0))
            if key not in monthly:
                monthly[key] = {"month": label, "total_fee": 0.0, "count": 0}
            monthly[key]["total_fee"] += fee
            monthly[key]["count"] += 1
        except Exception:
            pass
    return sorted(monthly.values(), key=lambda x: x["month"])
