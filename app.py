from fastapi import FastAPI, HTTPException, Request, Depends, Response
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import os, requests
from typing import List, Optional
from datetime import datetime, timedelta
from dotenv import load_dotenv
from jose import JWTError, jwt

from models import LoginCredentials, SeatRequest, BookingCreate, BookingResponse, RenewalPayment
from src.bookin_system import (
    add_booking, get_all_bookings, get_booking, delete_booking,
    check_seat_availability, get_completed_one_month_bookings,
    update_booking, get_seat_details_from_system,
    mark_sms_sent, get_monthly_collection, process_monthly_renewal_actions,
    renew_booking_payment,
)

load_dotenv()

EMAIL       = os.getenv("EMAIL")
PASSWORD    = os.getenv("PASSWORD")
SECRET_KEY  = os.getenv("SECRET_KEY", "ms_library_secret_2025")
ALGORITHM   = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 24

# ── SMS provider keys (user fills only ONE of these) ──────────────────────────
# Option A: SMSMobileAPI  →  apna Android phone se SMS (100% FREE)
SMSMOBILE_API_KEY  = os.getenv("SMSMOBILE_API_KEY", "")

# Option B: WaSMS.net  →  apna Android phone se SMS (100% FREE)
WASMS_SECRET       = os.getenv("WASMS_SECRET", "")
WASMS_DEVICE_ID    = os.getenv("WASMS_DEVICE_ID", "")

# Option C: Fast2SMS  →  paid (₹5/SMS)
FAST2SMS_API_KEY   = os.getenv("FAST2SMS_API_KEY", "")

app = FastAPI(title="MS Library Seat Booking")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

security = HTTPBearer(auto_error=False)

@app.middleware("http")
async def protect_dashboard_static_file(request: Request, call_next):
    path = request.url.path.rstrip("/")
    if path in ("/static/index.html", "/static"):
        token = request.cookies.get("access_token")
        if not token or not verify_token(token):
            return RedirectResponse(url="/static/login.html")
    response = await call_next(request)
    if request.url.path == "/static/index.html":
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
    return response

@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    accept = request.headers.get("accept", "")
    if exc.status_code == 401 and "text/html" in accept:
        return RedirectResponse(url="/static/login.html")
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})

# ── JWT ───────────────────────────────────────────────────────────────────────
def create_access_token(data: dict):
    expire = datetime.utcnow() + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
    return jwt.encode({**data, "exp": expire}, SECRET_KEY, algorithm=ALGORITHM)

def verify_token(token: str):
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        return None

def get_current_user(credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)):
    if not credentials:
        raise HTTPException(status_code=401, detail="Token missing. Please login.")
    payload = verify_token(credentials.credentials)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid or expired token. Please login again.")
    return payload

# ── SMS Helper ────────────────────────────────────────────────────────────────
def build_sms_message(name: str, seat_number: int, reminder_stage: str = "first", completion_date: str = "") -> str:
    completion_line = f"Month completion date: {completion_date}\n" if completion_date else ""
    if reminder_stage == "second":
        return (
            f"Namaskar {name} ji,\n\n"
            f"MS Library reminder: Seat No. {seat_number} ka month complete hue 4 din ho gaye hain. "
            f"{completion_line}"
            f"Kripya seat jari rakhne ke liye fee jama karein.\n\n"
            f"- MS Library Management"
        )
    if reminder_stage == "final":
        return (
            f"Namaskar {name} ji,\n\n"
            f"Aapne abhi tak Seat No. {seat_number} ki fee jama nahi ki hai. "
            f"{completion_line}"
            f"Isliye aapki seat kal hata di jayegi. Agar seat jari rakhna chahte hain "
            f"to kripya aaj hi fee jama karein.\n\n"
            f"- MS Library Management"
        )
    return (
        f"Namaskar {name} ji,\n\n"
        f"MS Library ki taraf se reminder: aapki Seat No. {seat_number} ka ek mahina poora ho chuka hai. "
        f"{completion_line}"
        f"Kripya seat jari rakhne ke liye fee jama karein.\n\n"
        f"- MS Library Management"
    )

def send_sms_smsmobileapi(mobile: str, name: str, seat_number: int, reminder_stage: str = "first", completion_date: str = "") -> bool:
    """
    Option A: SMSMobileAPI — aapke Android phone se SMS jayega.
    FREE hai — sirf SIM ka normal SMS balance use hoga.
    Setup: smsmobileapi.com par register karo → app install karo → API key lo
    """
    try:
        resp = requests.get(
            "https://api.smsmobileapi.com/sendsms/",
            params={
                "apikey":     SMSMOBILE_API_KEY,
                "recipients": "+91" + mobile.lstrip("0").lstrip("+91"),
                "message":    build_sms_message(name, seat_number, reminder_stage, completion_date),
            },
            timeout=15,
        )
        data = resp.json()
        if data.get("result", {}).get("error") == 0:
            print(f"[SMSMobileAPI ✅] Sent to {mobile}")
            return True
        print(f"[SMSMobileAPI ❌] {data}")
        return False
    except Exception as e:
        print(f"[SMSMobileAPI ERROR] {e}")
        return False

def send_sms_wasms(mobile: str, name: str, seat_number: int, reminder_stage: str = "first", completion_date: str = "") -> bool:
    """
    Option B: WaSMS.net — aapke Android phone se SMS jayega.
    FREE hai — sirf SIM ka normal SMS balance use hoga.
    Setup: sys.wasms.net par register karo → app install karo → secret & device id lo
    """
    try:
        resp = requests.post(
            "https://sys.wasms.net/api/send/sms",
            data={
                "secret":    WASMS_SECRET,
                "device":    WASMS_DEVICE_ID,
                "phone":     "+91" + mobile.lstrip("0").lstrip("+91"),
                "message":   build_sms_message(name, seat_number, reminder_stage, completion_date),
            },
            timeout=15,
        )
        data = resp.json()
        if data.get("status") == "success" or data.get("success"):
            print(f"[WaSMS ✅] Sent to {mobile}")
            return True
        print(f"[WaSMS ❌] {data}")
        return False
    except Exception as e:
        print(f"[WaSMS ERROR] {e}")
        return False

def send_sms_fast2sms(mobile: str, name: str, seat_number: int, reminder_stage: str = "first", completion_date: str = "") -> bool:
    """
    Option C: Fast2SMS — paid (₹5/SMS), koi app install nahi.
    """
    try:
        resp = requests.post(
            "https://www.fast2sms.com/dev/bulkV2",
            json={
                "route":    "q",
                "message":  build_sms_message(name, seat_number, reminder_stage, completion_date),
                "language": "english",
                "flash":    0,
                "numbers":  mobile,
            },
            headers={"authorization": FAST2SMS_API_KEY},
            timeout=15,
        )
        data = resp.json()
        if data.get("return") is True:
            print(f"[Fast2SMS ✅] Sent to {mobile}")
            return True
        print(f"[Fast2SMS ❌] {data}")
        return False
    except Exception as e:
        print(f"[Fast2SMS ERROR] {e}")
        return False

def send_sms(mobile: str, name: str, seat_number: int, reminder_stage: str = "first", completion_date: str = "") -> bool:
    """
    Automatic provider selection:
    1st priority → SMSMobileAPI  (FREE)
    2nd priority → WaSMS         (FREE)
    3rd priority → Fast2SMS      (Paid)
    """
    if SMSMOBILE_API_KEY:
        return send_sms_smsmobileapi(mobile, name, seat_number, reminder_stage, completion_date)
    if WASMS_SECRET and WASMS_DEVICE_ID:
        return send_sms_wasms(mobile, name, seat_number, reminder_stage, completion_date)
    if FAST2SMS_API_KEY:
        return send_sms_fast2sms(mobile, name, seat_number, reminder_stage, completion_date)

    print(f"[SMS SKIPPED] Koi API key set nahi hai .env mein. Mobile: {mobile}")
    return False

# ── Auth Routes ───────────────────────────────────────────────────────────────
@app.post("/api/login")
async def login(credentials: LoginCredentials, response: Response):
    if (credentials.email.strip().lower() == EMAIL.strip().lower() and
            credentials.password.strip() == PASSWORD.strip()):
        token = create_access_token({"sub": credentials.email})
        response.set_cookie(
            key="access_token",
            value=token,
            httponly=True,
            samesite="lax",
            max_age=ACCESS_TOKEN_EXPIRE_HOURS * 60 * 60,
        )
        return {"status": "success", "access_token": token, "token_type": "bearer"}
    raise HTTPException(status_code=401, detail="Invalid email or password")

@app.get("/api/check-session")
async def check_session(response: Response, credentials: Optional[HTTPAuthorizationCredentials] = Depends(security), user=Depends(get_current_user)):
    if credentials:
        response.set_cookie(
            key="access_token",
            value=credentials.credentials,
            httponly=True,
            samesite="lax",
            max_age=ACCESS_TOKEN_EXPIRE_HOURS * 60 * 60,
        )
    return {"status": "authenticated", "user": user.get("sub")}

@app.get("/api/logout")
async def logout(response: Response, user=Depends(get_current_user)):
    response.delete_cookie("access_token")
    return {"status": "success", "message": "Logged out successfully"}

# ── Booking Routes ────────────────────────────────────────────────────────────
@app.post("/book-seat/", response_model=BookingResponse)
async def book_seat(booking: BookingCreate, user=Depends(get_current_user)):
    return await add_booking(booking.dict())

@app.get("/bookings/", response_model=List[BookingResponse])
async def get_bookings(user=Depends(get_current_user)):
    return await get_all_bookings()

@app.get("/bookings/{booking_id}", response_model=BookingResponse)
async def get_booking_by_id(booking_id: str, user=Depends(get_current_user)):
    return await get_booking(booking_id)

@app.delete("/bookings/{booking_id}")
async def delete_booking_by_id(booking_id: str, user=Depends(get_current_user)):
    return await delete_booking(booking_id)

@app.get("/available-seats/")
async def available_seats(start_time: str, end_time: str, user=Depends(get_current_user)):
    return await check_seat_availability(start_time, end_time)

@app.get("/completed-one-month-bookings/")
async def completed_bookings(user=Depends(get_current_user)):
    return await get_completed_one_month_bookings()

@app.put("/bookings/{booking_id}")
async def update_booking_by_id(booking_id: str, booking: BookingCreate, user=Depends(get_current_user)):
    return await update_booking(booking_id, booking.dict())

@app.post("/bookings/{booking_id}/renew")
async def renew_booking_by_id(booking_id: str, payment: RenewalPayment, user=Depends(get_current_user)):
    return await renew_booking_payment(booking_id, payment.fee_paid)

@app.post("/bookings/{booking_id}/deactivate")
async def deactivate_booking_by_id(booking_id: str, user=Depends(get_current_user)):
    return await delete_booking(booking_id)

@app.post("/seat-details/", response_model=List[BookingResponse])
async def seat_details(seat_request: SeatRequest, user=Depends(get_current_user)):
    return await get_seat_details_from_system(seat_request.seat_number)

@app.get("/monthly-collection/")
async def monthly_collection(user=Depends(get_current_user)):
    return await get_monthly_collection()

# ── SMS Routes ────────────────────────────────────────────────────────────────
@app.post("/send-renewal-sms/{booking_id}")
async def send_renewal_sms(booking_id: str, user=Depends(get_current_user)):
    booking = await get_booking(booking_id)
    success = send_sms(booking["mobile"], booking["name"], booking["seat_number"])
    if success:
        await mark_sms_sent(booking_id)
        return {"status": "sent", "message": f"SMS sent to {booking['mobile']}"}
    return {"status": "failed", "message": "SMS failed. Check karo .env mein API key set hai ya nahi."}

@app.post("/auto-send-renewal-sms/")
async def auto_send_renewal_sms(user=Depends(get_current_user)):
    return await process_monthly_renewal_actions(send_sms)

@app.post("/send-all-renewal-sms/")
async def send_all_renewal_sms(user=Depends(get_current_user)):
    return await process_monthly_renewal_actions(send_sms)

# ── Static & Health ───────────────────────────────────────────────────────────
@app.get("/health")
async def health_check():
    return {"status": "healthy"}

@app.get("/", response_class=HTMLResponse)
async def get_index():
    return RedirectResponse(url="/static/login.html")

@app.get("/static/index.html", response_class=HTMLResponse)
async def protected_index(request: Request):
    token = request.cookies.get("access_token")
    if not token or not verify_token(token):
        return RedirectResponse(url="/static/login.html")
    return FileResponse("static/index.html")

app.mount("/static", StaticFiles(directory="static"), name="static")
