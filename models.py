from pydantic import BaseModel
from typing import List, Optional

class LoginCredentials(BaseModel):
    email: str
    password: str

class SeatRequest(BaseModel):
    seat_number: int

class BookingCreate(BaseModel):
    name: str
    father_name: str
    mobile: str
    address: str
    seat_number: int
    start_time: str
    end_time: str
    admission_date: str
    fee_paid: float = 0.0

class BookingResponse(BaseModel):
    id: str
    name: str
    father_name: str
    mobile: str
    address: str
    seat_number: int
    start_time: str
    end_time: str
    admission_date: str
    fee_paid: float = 0.0
    sms_sent: Optional[bool] = False
    reminder_stage: Optional[str] = "none"
    first_reminder_sent_at: Optional[str] = None
    second_reminder_sent_at: Optional[str] = None
    final_reminder_sent_at: Optional[str] = None

class RenewalPayment(BaseModel):
    fee_paid: float = 0.0
