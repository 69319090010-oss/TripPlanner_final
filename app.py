"""
app.py - TripPlanner: โปรแกรมวางแผนท่องเที่ยวและจัดการงบประมาณ (Flask + SQLite)

โครงสร้างการทำงานของไฟล์นี้
  1. ค่าคงที่และข้อมูลอ้างอิง (หมวดค่าใช้จ่าย, พิกัดจังหวัด)
  2. ฟังก์ชันตรวจสอบข้อมูล (Validation)        -> parse_amount, parse_date, validate_*
  3. ฟังก์ชันประมวลผล (Process)                 -> calculate_budget, summarize_trip, trip_dates
  4. เส้นทางของเว็บ (Routes)                    -> รับ Input จากฟอร์ม และส่ง Output ไปยัง Template
"""
import os
import re
import uuid
from datetime import date, datetime, timedelta

from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for

import ai_recommend as ai
import database as db

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "tripplanner-local-secret")
app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024  # จำกัดขนาดคำขอ 1 MB
app.json.ensure_ascii = False                    # ให้ JSON ใน Template แสดงภาษาไทยตรง ๆ

app.permanent_session_lifetime = timedelta(days=400)   # จำเครื่องไว้นานสุดที่เบราว์เซอร์ยอมให้
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"


@app.before_request
def identify_browser():
    """ให้รหัสสุ่มประจำเบราว์เซอร์ เพื่อแยกข้อมูลของแต่ละคน โดยไม่ต้องล็อกอิน"""
    if "owner" not in session:
        session["owner"] = uuid.uuid4().hex
        session.permanent = True
    g.owner = session["owner"]


# ----------------------------------------------------------------------
# 1. ค่าคงที่
# ----------------------------------------------------------------------
CATEGORIES = ["ค่าเดินทาง", "ค่าอาหาร", "ค่าที่พัก", "ค่าเข้าชม", "ซื้อของ", "อื่น ๆ"]
NEAR_LIMIT_PERCENT = 80.0      # ใช้เงินถึงกี่ % ของงบ จึงเริ่มแจ้งเตือน
MAX_TRIP_DAYS = 366            # ทริปยาวสุดที่รองรับ
MAX_AMOUNT = 100_000_000       # เพดานจำนวนเงินต่อรายการ

THAI_MONTHS = ["ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.",
               "ก.ค.", "ส.ค.", "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค."]

# พิกัดกลางของแต่ละจังหวัด ใช้แสดงบนแผนที่เมื่อผู้ใช้ไม่ได้ระบุพิกัดเอง (ตำแหน่งโดยประมาณ)
PROVINCE_COORDS = {
    "กระบี่": (8.0863, 98.9063), "กรุงเทพมหานคร": (13.7563, 100.5018),
    "กาญจนบุรี": (14.0228, 99.5328), "กาฬสินธุ์": (16.4314, 103.5058),
    "กำแพงเพชร": (16.4828, 99.5227), "ขอนแก่น": (16.4322, 102.8236),
    "จันทบุรี": (12.6114, 102.1039), "ฉะเชิงเทรา": (13.6904, 101.0779),
    "ชลบุรี": (13.3611, 100.9847), "ชัยนาท": (15.1851, 100.1251),
    "ชัยภูมิ": (15.8068, 102.0316), "ชุมพร": (10.4930, 99.1800),
    "เชียงราย": (19.9105, 99.8406), "เชียงใหม่": (18.7883, 98.9853),
    "ตรัง": (7.5563, 99.6114), "ตราด": (12.2428, 102.5175),
    "ตาก": (16.8840, 99.1258), "นครนายก": (14.2069, 101.2131),
    "นครปฐม": (13.8199, 100.0443), "นครพนม": (17.4108, 104.7783),
    "นครราชสีมา": (14.9799, 102.0978), "นครศรีธรรมราช": (8.4304, 99.9631),
    "นครสวรรค์": (15.7047, 100.1372), "นนทบุรี": (13.8591, 100.5217),
    "นราธิวาส": (6.4255, 101.8253), "น่าน": (18.7756, 100.7730),
    "บึงกาฬ": (18.3609, 103.6466), "บุรีรัมย์": (14.9930, 103.1029),
    "ปทุมธานี": (14.0208, 100.5250), "ประจวบคีรีขันธ์": (11.8126, 99.7957),
    "ปราจีนบุรี": (14.0509, 101.3727), "ปัตตานี": (6.8695, 101.2505),
    "พระนครศรีอยุธยา": (14.3532, 100.5689), "พะเยา": (19.1665, 99.9019),
    "พังงา": (8.4509, 98.5255), "พัทลุง": (7.6167, 100.0740),
    "พิจิตร": (16.4429, 100.3488), "พิษณุโลก": (16.8211, 100.2659),
    "เพชรบุรี": (13.1119, 99.9395), "เพชรบูรณ์": (16.4190, 101.1606),
    "แพร่": (18.1445, 100.1403), "ภูเก็ต": (7.8804, 98.3923),
    "มหาสารคาม": (16.1851, 103.3027), "มุกดาหาร": (16.5453, 104.7235),
    "แม่ฮ่องสอน": (19.3020, 97.9654), "ยโสธร": (15.7921, 104.1453),
    "ยะลา": (6.5411, 101.2804), "ร้อยเอ็ด": (16.0538, 103.6520),
    "ระนอง": (9.9529, 98.6085), "ระยอง": (12.6814, 101.2816),
    "ราชบุรี": (13.5283, 99.8134), "ลพบุรี": (14.7995, 100.6534),
    "ลำปาง": (18.2888, 99.4908), "ลำพูน": (18.5745, 99.0087),
    "เลย": (17.4860, 101.7223), "ศรีสะเกษ": (15.1186, 104.3220),
    "สกลนคร": (17.1545, 104.1348), "สงขลา": (7.1897, 100.5954),
    "สตูล": (6.6238, 100.0674), "สมุทรปราการ": (13.5991, 100.5998),
    "สมุทรสงคราม": (13.4098, 100.0023), "สมุทรสาคร": (13.5475, 100.2744),
    "สระแก้ว": (13.8240, 102.0646), "สระบุรี": (14.5289, 100.9101),
    "สิงห์บุรี": (14.8936, 100.3967), "สุโขทัย": (17.0056, 99.8264),
    "สุพรรณบุรี": (14.4745, 100.1177), "สุราษฎร์ธานี": (9.1382, 99.3217),
    "สุรินทร์": (14.8818, 103.4936), "หนองคาย": (17.8783, 102.7413),
    "หนองบัวลำภู": (17.2218, 102.4260), "อ่างทอง": (14.5896, 100.4550),
    "อำนาจเจริญ": (15.8657, 104.6258), "อุดรธานี": (17.4138, 102.7870),
    "อุตรดิตถ์": (17.6200, 100.0993), "อุทัยธานี": (15.3835, 100.0246),
    "อุบลราชธานี": (15.2287, 104.8564),
}
PROVINCE_ALIASES = {"กรุงเทพ": "กรุงเทพมหานคร", "กทม": "กรุงเทพมหานคร", "อยุธยา": "พระนครศรีอยุธยา",
                    "โคราช": "นครราชสีมา", "ปราจีน": "ปราจีนบุรี"}

NAV = [  # (endpoint ที่ถือว่าเมนูนี้ทำงานอยู่, endpoint ปลายทาง, ชื่อเมนู, ไอคอน)
    (("dashboard",), "dashboard", "Dashboard", "dashboard"),
    (("trip_new",), "trip_new", "สร้างทริปใหม่", "plus"),
    (("trips", "trip_detail", "trip_edit"), "trips", "รายการทริปทั้งหมด", "list"),
    (("itinerary",), "itinerary", "ตารางกำหนดการเดินทาง", "calendar"),
    (("places",), "places", "สถานที่ท่องเที่ยว", "pin"),
    (("recommend",), "recommend", "AI แนะนำเที่ยว", "compass"),
    (("expenses",), "expenses", "บันทึกรายจ่าย", "wallet"),
    (("reports",), "reports", "สรุปงบประมาณ", "chart"),
    (("travel_map",), "travel_map", "แผนที่ท่องเที่ยว", "map"),
]

MONEY_PATTERN = re.compile(r"^-?\d+(\.\d+)?$")


# ----------------------------------------------------------------------
# Template helpers
# ----------------------------------------------------------------------
@app.template_filter("baht")
def baht_filter(value):
    return f"{float(value or 0):,.2f}"


@app.template_filter("thai_date")
def thai_date_filter(value):
    """แปลง 2026-12-20 เป็น 20 ธ.ค. 2569"""
    if not value:
        return "-"
    d = to_date(value)
    return f"{d.day} {THAI_MONTHS[d.month - 1]} {d.year + 543}"


@app.context_processor
def inject_globals():
    return {
        "NAV": NAV,
        "CATEGORIES": CATEGORIES,
        "NEAR_LIMIT": int(NEAR_LIMIT_PERCENT),
        "PROVINCES": sorted(PROVINCE_COORDS),
        "endpoint": request.endpoint,
        "today": date.today().isoformat(),
    }


# ----------------------------------------------------------------------
# 2. การตรวจสอบข้อมูล (Validation)
# ----------------------------------------------------------------------
def parse_amount(raw, label, errors, allow_zero=True, required=True):
    """แปลงข้อความเป็นจำนวนเงิน พร้อมตรวจว่าเป็นตัวเลข ไม่ติดลบ และไม่เกินเพดาน"""
    text = (raw or "").strip().replace(",", "")
    if text == "":
        if required:
            errors.append(f"กรุณากรอก{label}")
        return 0.0
    if not MONEY_PATTERN.match(text):           # มีตัวอักษรหรือรูปแบบผิด
        errors.append(f"{label}ต้องเป็นตัวเลขเท่านั้น")
        return 0.0
    value = float(text)
    if value < 0:
        errors.append(f"{label}ห้ามติดลบ")
    elif value == 0 and not allow_zero:
        errors.append(f"{label}ต้องมากกว่า 0")
    elif value > MAX_AMOUNT:
        errors.append(f"{label}สูงเกินกว่าที่ระบบรองรับ")
    return round(value, 2)


def parse_date(raw, label, errors, required=True):
    """แปลงข้อความ YYYY-MM-DD เป็น date; ถ้าผิดรูปแบบจะเพิ่มข้อความผิดพลาด"""
    text = (raw or "").strip()
    if not text:
        if required:
            errors.append(f"กรุณาระบุ{label}")
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        errors.append(f"{label}ไม่ถูกต้อง")
        return None


def parse_time(raw, errors):
    text = (raw or "").strip()
    if not text:
        errors.append("กรุณาระบุเวลา")
        return ""
    try:
        datetime.strptime(text, "%H:%M")
    except ValueError:
        errors.append("เวลาไม่ถูกต้อง (รูปแบบ ชม:นาที เช่น 09:30)")
        return ""
    return text


def parse_text(raw, label, errors, max_len, required=False):
    text = (raw or "").strip()
    if required and not text:
        errors.append(f"กรุณากรอก{label}")
    elif len(text) > max_len:
        errors.append(f"{label}ยาวเกินไป (ไม่เกิน {max_len} ตัวอักษร)")
    return text


def normalize_province(name):
    text = (name or "").strip()
    for prefix in ("จังหวัด", "จ."):
        if text.startswith(prefix):
            text = text[len(prefix):].strip()
    return PROVINCE_ALIASES.get(text, text)


def extract_latlng(url):
    """ดึงพิกัดจากลิงก์ Google Maps แบบยาว (ลิงก์สั้นอ่านพิกัดไม่ได้)"""
    patterns = [
        r"@(-?\d+\.\d+),(-?\d+\.\d+)",
        r"!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)",
        r"[?&](?:q|ll|query|destination)=(-?\d+\.\d+)(?:,|%2C)(-?\d+\.\d+)",
    ]
    for pattern in patterns:
        match = re.search(pattern, url or "")
        if match:
            return float(match.group(1)), float(match.group(2))
    return None, None


def validate_trip(form):
    errors = []
    name = parse_text(form.get("name"), "ชื่อทริป", errors, 120, required=True)
    destination = parse_text(form.get("destination"), "จังหวัด/จุดหมายปลายทาง", errors, 120, required=True)
    start = parse_date(form.get("start_date"), "วันที่เริ่มต้น", errors)
    end = parse_date(form.get("end_date"), "วันที่สิ้นสุด", errors)
    if start and end:
        if end < start:
            errors.append("วันที่สิ้นสุดต้องไม่ก่อนวันที่เริ่มต้น")
        elif (end - start).days + 1 > MAX_TRIP_DAYS:
            errors.append(f"ทริปยาวได้ไม่เกิน {MAX_TRIP_DAYS} วัน")
    budget = parse_amount(form.get("budget"), "งบประมาณ", errors)
    notes = parse_text(form.get("notes"), "บันทึกเพิ่มเติม", errors, 1000)
    clean = {
        "name": name, "destination": destination,
        "start_date": start.isoformat() if start else "",
        "end_date": end.isoformat() if end else "",
        "budget": budget, "notes": notes,
    }
    return clean, errors


def validate_place(form):
    errors = []
    name = parse_text(form.get("name"), "ชื่อสถานที่", errors, 120, required=True)
    province = parse_text(form.get("province"), "จังหวัด", errors, 80, required=True)
    description = parse_text(form.get("description"), "รายละเอียด", errors, 1000)
    est_cost = parse_amount(form.get("est_cost"), "ค่าใช้จ่ายโดยประมาณ", errors, required=False)

    map_url = parse_text(form.get("map_url"), "ลิงก์แผนที่", errors, 500)
    if map_url and not re.match(r"^https?://", map_url, re.IGNORECASE):
        errors.append("ลิงก์แผนที่ต้องขึ้นต้นด้วย http:// หรือ https://")

    lat_raw = (form.get("lat") or "").strip()
    lng_raw = (form.get("lng") or "").strip()
    lat = lng = None
    if lat_raw or lng_raw:
        try:
            lat, lng = float(lat_raw), float(lng_raw)
            if not (-90 <= lat <= 90 and -180 <= lng <= 180):
                errors.append("ละติจูดต้องอยู่ระหว่าง -90 ถึง 90 และลองจิจูดระหว่าง -180 ถึง 180")
        except ValueError:
            errors.append("ละติจูดและลองจิจูดต้องเป็นตัวเลข และต้องกรอกทั้งสองช่อง")
    elif map_url:
        lat, lng = extract_latlng(map_url)  # ลองดึงพิกัดจากลิงก์ให้อัตโนมัติ

    trip_id = form.get("trip_id", type=int)
    if trip_id is not None and db.get_trip(trip_id) is None:
        errors.append("ไม่พบทริปที่เลือก")

    clean = {"trip_id": trip_id, "name": name, "province": province, "description": description,
             "est_cost": est_cost, "map_url": map_url, "lat": lat, "lng": lng}
    return clean, errors


def validate_itinerary(form):
    errors = []
    trip = db.get_trip(form.get("trip_id", type=int))
    if trip is None:
        errors.append("ไม่พบทริปที่เลือก")

    day = parse_date(form.get("day_date"), "วันที่เดินทาง", errors)
    if trip and day:
        if not (to_date(trip["start_date"]) <= day <= to_date(trip["end_date"])):
            errors.append("วันที่เดินทางต้องอยู่ในช่วงวันที่ของทริป "
                          f"({thai_date_filter(trip['start_date'])} - {thai_date_filter(trip['end_date'])})")
    time_text = parse_time(form.get("time"), errors)

    place_id = form.get("place_id", type=int)
    place = db.get_place(place_id) if place_id else None
    if place_id and place is None:
        errors.append("ไม่พบสถานที่ที่เลือก")
    place_name = parse_text(form.get("place_name"), "ชื่อสถานที่", errors, 120)
    if not place_name and place:
        place_name = place["name"]
    if not place_name and not any("ชื่อสถานที่" in e for e in errors):
        errors.append("กรุณาเลือกหรือระบุสถานที่")

    activity = parse_text(form.get("activity"), "รายละเอียดกิจกรรม", errors, 500)
    cost_raw = (form.get("est_cost") or "").strip()
    if cost_raw == "" and place:
        est_cost = float(place["est_cost"])   # ไม่กรอก -> ใช้ค่าประมาณของสถานที่
    else:
        est_cost = parse_amount(cost_raw, "ค่าใช้จ่ายโดยประมาณ", errors, required=False)

    clean = {"trip_id": trip["id"] if trip else None, "day_date": day.isoformat() if day else "",
             "time": time_text, "place_id": place["id"] if place else None,
             "place_name": place_name, "activity": activity, "est_cost": est_cost}
    return clean, errors


def validate_expense(form):
    errors = []
    trip = db.get_trip(form.get("trip_id", type=int))
    if trip is None:
        errors.append("กรุณาเลือกทริป")
    category = (form.get("category") or "").strip()
    if category not in CATEGORIES:
        errors.append("กรุณาเลือกประเภทค่าใช้จ่าย")
    amount = parse_amount(form.get("amount"), "จำนวนเงิน", errors, allow_zero=False)
    spent_on = parse_date(form.get("expense_date"), "วันที่ใช้จ่าย", errors)
    description = parse_text(form.get("description"), "รายละเอียด", errors, 500)
    clean = {"trip_id": trip["id"] if trip else None, "category": category, "amount": amount,
             "expense_date": spent_on.isoformat() if spent_on else "", "description": description}
    return clean, errors


# ----------------------------------------------------------------------
# 3. การประมวลผล (Process)
# ----------------------------------------------------------------------
def to_date(text):
    return datetime.strptime(text, "%Y-%m-%d").date()


def trip_length(start, end):
    return (to_date(end) - to_date(start)).days + 1


def trip_dates(start, end):
    """คืนรายการวันที่ตั้งแต่วันเริ่มจนวันสิ้นสุด (ใช้ while loop)"""
    days = []
    current, last = to_date(start), to_date(end)
    while current <= last:
        days.append(current.isoformat())
        current += timedelta(days=1)
    return days


def trip_phase(trip):
    """สถานะของทริปตามวันที่ปัจจุบัน"""
    today = date.today()
    if today < to_date(trip["start_date"]):
        return "ยังไม่เริ่มเดินทาง"
    elif today <= to_date(trip["end_date"]):
        return "กำลังเดินทาง"
    else:
        return "เดินทางเสร็จสิ้น"


def calculate_budget(budget, expenses, days):
    """
    คำนวณสรุปงบประมาณ: ค่าใช้จ่ายรวม, เงินคงเหลือ, % การใช้งบ, เฉลี่ยต่อวัน,
    สรุปตามหมวด และสถานะ (ok / near / over) พร้อมข้อความแจ้งเตือน
    """
    budget = float(budget or 0)
    total = 0.0
    by_category = {}
    for e in expenses:                                   # for: รวมค่าใช้จ่ายและแยกตามหมวด
        total += e["amount"]
        by_category[e["category"]] = by_category.get(e["category"], 0.0) + e["amount"]

    remaining = budget - total
    if budget > 0:
        percent = total / budget * 100
    elif total > 0:
        percent = 100.0
    else:
        percent = 0.0
    avg_per_day = total / days if days > 0 else 0.0

    if total > budget:                                   # if / elif / else: ประเมินสถานะงบ
        status = "over"
        message = f"ใช้เงินเกินงบประมาณไป {total - budget:,.2f} บาท ({percent:.1f}% ของงบ)"
    elif percent >= NEAR_LIMIT_PERCENT:
        status = "near"
        if remaining == 0:
            message = "ใช้งบครบตามที่กำหนดแล้ว"
        else:
            message = f"ใช้งบไปแล้ว {percent:.1f}% เหลืออีก {remaining:,.2f} บาท ควรระวังการใช้จ่าย"
    else:
        status = "ok"
        message = f"ยังมีงบเหลือ {remaining:,.2f} บาท (ใช้ไป {percent:.1f}%)"

    # เรียงหมวดตามลำดับมาตรฐาน แล้วตามด้วยหมวดอื่นที่อาจมีอยู่
    ordered = [c for c in CATEGORIES if c in by_category]
    ordered += [c for c in by_category if c not in CATEGORIES]
    category_rows = []
    for name in ordered:                                 # for: สรุปค่าใช้จ่ายแต่ละประเภท
        amount = by_category[name]
        share = amount / total * 100 if total > 0 else 0.0
        category_rows.append({"name": name, "amount": round(amount, 2), "share": round(share, 1)})

    return {"budget": budget, "total": round(total, 2), "remaining": round(remaining, 2),
            "percent": round(percent, 1), "avg_per_day": round(avg_per_day, 2),
            "status": status, "message": message, "category_rows": category_rows,
            "count": len(expenses)}


def summarize_trip(trip):
    """รวมข้อมูลทริปกับผลคำนวณงบประมาณของทริปนั้น"""
    expenses = db.list_expenses(trip["id"])
    days = trip_length(trip["start_date"], trip["end_date"])
    data = dict(trip)
    data.update(calculate_budget(trip["budget"], expenses, days))
    data["days"] = days
    data["phase"] = trip_phase(trip)
    return data


def get_trip_or_404(trip_id):
    trip = db.get_trip(trip_id)
    if trip is None:
        abort(404)
    return trip


def make_reopen(dialog, form, errors, record_id, noun):
    """เก็บข้อมูลที่ผู้ใช้กรอกไว้ เพื่อเปิดฟอร์มพร้อมข้อความผิดพลาดอีกครั้ง"""
    return {"dialog": dialog, "title": ("แก้ไข" if record_id else "เพิ่ม") + noun,
            "data": form.to_dict(), "errors": errors}


def flash_budget_status(trip_id):
    """หลังบันทึกรายจ่าย: แจ้งเตือนถ้างบเกินหรือใกล้ถึงงบ"""
    trip = db.get_trip(trip_id)
    if trip is None:
        return
    s = summarize_trip(trip)
    if s["status"] == "over":
        flash(f"คำเตือน ทริป \"{trip['name']}\": {s['message']}", "danger")
    elif s["status"] == "near":
        flash(f"แจ้งเตือน ทริป \"{trip['name']}\": {s['message']}", "warning")


# ----------------------------------------------------------------------
# 4. Routes
# ----------------------------------------------------------------------
@app.route("/")
def dashboard():
    trips = [summarize_trip(t) for t in db.list_trips()]
    total_budget = 0.0
    for t in trips:                                      # for: รวมงบของทุกทริป
        total_budget += t["budget"]
    overall = calculate_budget(total_budget, db.list_expenses(), 0)

    alerts = []
    for t in trips:
        if t["status"] in ("over", "near"):
            alerts.append(t)

    chart = {
        "categories": {"labels": [r["name"] for r in overall["category_rows"]],
                       "values": [r["amount"] for r in overall["category_rows"]]},
        "trips": {"labels": [t["name"] for t in trips],
                  "budget": [t["budget"] for t in trips],
                  "spent": [t["total"] for t in trips]},
    }
    return render_template("dashboard.html", trips=trips, overall=overall, alerts=alerts,
                           place_count=db.count_rows("places"), chart=chart)


# ----- ทริป -----
@app.route("/trips")
def trips():
    items = [summarize_trip(t) for t in db.list_trips()]
    return render_template("trips.html", trips=items)


def handle_trip_form(trip):
    """ใช้ร่วมกันทั้งหน้าสร้างทริปใหม่ (trip=None) และหน้าแก้ไขทริป"""
    if request.method == "POST":
        clean, errors = validate_trip(request.form)
        if errors:
            return render_template("trip_form.html", trip=trip, form=request.form.to_dict(),
                                   errors=errors), 400
        if trip is None:
            new_id = db.insert_trip(clean)
            flash("สร้างทริปเรียบร้อยแล้ว เริ่มเพิ่มกำหนดการและสถานที่ได้เลย", "success")
            return redirect(url_for("trip_detail", trip_id=new_id))
        db.update_trip(trip["id"], clean)
        outside = db.count_itinerary_outside(trip["id"], clean["start_date"], clean["end_date"])
        if outside:
            flash(f"บันทึกแล้ว แต่มีกำหนดการ {outside} รายการอยู่นอกช่วงวันที่ใหม่ กรุณาตรวจสอบ", "warning")
        else:
            flash("แก้ไขข้อมูลทริปเรียบร้อยแล้ว", "success")
        return redirect(url_for("trip_detail", trip_id=trip["id"]))
    form = dict(trip) if trip else {}
    return render_template("trip_form.html", trip=trip, form=form, errors=[])


@app.route("/trips/new", methods=["GET", "POST"])
def trip_new():
    return handle_trip_form(None)


@app.route("/trips/<int:trip_id>/edit", methods=["GET", "POST"])
def trip_edit(trip_id):
    return handle_trip_form(get_trip_or_404(trip_id))


@app.route("/trips/<int:trip_id>")
def trip_detail(trip_id):
    summary = summarize_trip(get_trip_or_404(trip_id))
    items = db.list_itinerary(trip_id)
    planned = 0.0
    for item in items:
        planned += item["est_cost"]
    return render_template("trip_detail.html", trip=summary, itinerary=items[:6],
                           itinerary_count=len(items), planned=planned,
                           places=db.list_places(trip_id), expenses=db.list_expenses(trip_id)[:6])


@app.route("/trips/<int:trip_id>/delete", methods=["POST"])
def trip_delete(trip_id):
    trip = get_trip_or_404(trip_id)
    db.delete_trip(trip_id)
    flash(f"ลบทริป \"{trip['name']}\" พร้อมกำหนดการและรายจ่ายของทริปแล้ว", "success")
    return redirect(url_for("trips"))


# ----- สถานที่ท่องเที่ยว -----
def render_places(trip_id=None, reopen=None, status=200):
    items = db.list_places(trip_id)
    total_cost = 0.0
    for p in items:
        total_cost += p["est_cost"]
    return render_template("places.html", places=items, trips=db.list_trips(), filter_trip=trip_id,
                           total_cost=total_cost, reopen=reopen), status


@app.route("/places")
def places():
    return render_places(request.args.get("trip_id", type=int))


@app.route("/places/save", methods=["POST"])
def place_save():
    record_id = request.form.get("id", type=int)
    back_trip = request.form.get("back_trip", type=int)
    clean, errors = validate_place(request.form)
    if errors:
        return render_places(back_trip, make_reopen("place-dialog", request.form, errors,
                                                    record_id, "สถานที่ท่องเที่ยว"), 400)
    if record_id:
        if db.get_place(record_id) is None:
            abort(404)
        db.update_place(record_id, clean)
        flash("แก้ไขสถานที่เรียบร้อยแล้ว", "success")
    else:
        db.insert_place(clean)
        flash("เพิ่มสถานที่เรียบร้อยแล้ว", "success")
    return redirect(url_for("places", trip_id=back_trip) if back_trip else url_for("places"))


@app.route("/places/<int:place_id>/delete", methods=["POST"])
def place_delete(place_id):
    place = db.get_place(place_id)
    if place is None:
        abort(404)
    db.delete_place(place_id)
    flash(f"ลบสถานที่ \"{place['name']}\" แล้ว", "success")
    return redirect(request.referrer or url_for("places"))


# ----- AI แนะนำที่เที่ยวและที่พัก -----
def parse_count(raw, label, errors, maximum):
    text = (raw or "").strip()
    if not text.isdecimal() or not 1 <= int(text) <= maximum:
        errors.append(f"{label}ต้องเป็นจำนวนเต็ม 1 ถึง {maximum}")
        return 1
    return int(text)


@app.route("/recommend", methods=["GET", "POST"])
def recommend():
    errors, result, status = [], None, 200
    source = request.form if request.method == "POST" else request.args
    trip_id = source.get("trip_id", type=int)
    trip = get_trip_or_404(trip_id) if trip_id is not None else None

    if request.method == "POST":
        form = request.form.to_dict()
        destination = parse_text(form.get("destination"), "จุดหมายปลายทาง", errors, 120, required=True)
        budget = parse_amount(form.get("budget"), "งบประมาณ", errors, allow_zero=False)
        days = parse_count(form.get("days"), "จำนวนวัน", errors, 30)
        people = parse_count(form.get("people"), "จำนวนคน", errors, 20)
        if not ai.has_key():
            errors.append("ยังไม่ได้ตั้งค่า GROQ_API_KEY")
        if errors:
            status = 400
        else:
            try:
                result = ai.recommend(destination, budget, days, people)
            except ai.AIError as e:
                errors, status = [str(e)], 502
    else:
        form = {"destination": "", "budget": "", "days": 3, "people": 2}
        if trip:                                   # เติมค่าจากทริป ใช้งบคงเหลือ
            summary = summarize_trip(trip)
            left = summary["remaining"]
            form.update(destination=trip["destination"], days=min(summary["days"], 30),
                        budget=f"{left:.2f}" if left > 0 else "")

    return render_template("recommend.html", trips=db.list_trips(), trip_id=trip_id, form=form,
                           errors=errors, result=result, ready=ai.has_key()), status


# ----- ตารางกำหนดการเดินทาง -----
def render_itinerary(trip_id=None, reopen=None, status=200):
    all_trips = db.list_trips()
    if not all_trips:
        return render_template("itinerary.html", trips=[], trip=None, days=[], reopen=reopen), status
    if trip_id is None:
        trip = all_trips[0]
    else:
        trip = get_trip_or_404(trip_id)

    items = db.list_itinerary(trip["id"])
    days = []
    planned = 0.0
    n = 0
    for day in trip_dates(trip["start_date"], trip["end_date"]):   # while ถูกใช้ใน trip_dates
        n += 1
        day_items = []
        day_cost = 0.0
        for it in items:                                           # for: จัดกลุ่มรายการตามวัน
            if it["day_date"] == day:
                day_items.append(it)
                day_cost += it["est_cost"]
        planned += day_cost
        days.append({"number": n, "date": day, "items": day_items, "cost": day_cost})

    budget = float(trip["budget"])
    if budget <= 0:
        plan_note = None
    elif planned > budget:
        plan_note = ("over", f"ค่าใช้จ่ายตามแผน {planned:,.2f} บาท เกินงบประมาณ {planned - budget:,.2f} บาท")
    elif planned >= budget * NEAR_LIMIT_PERCENT / 100:
        plan_note = ("near", f"ค่าใช้จ่ายตามแผน {planned:,.2f} บาท ใกล้ถึงงบประมาณ {budget:,.2f} บาท")
    else:
        plan_note = ("ok", f"ค่าใช้จ่ายตามแผน {planned:,.2f} บาท จากงบ {budget:,.2f} บาท")

    return render_template("itinerary.html", trips=all_trips, trip=trip, days=days, planned=planned,
                           plan_note=plan_note, places=db.list_places(), reopen=reopen), status


@app.route("/itinerary")
def itinerary():
    return render_itinerary(request.args.get("trip_id", type=int))


@app.route("/itinerary/save", methods=["POST"])
def itinerary_save():
    record_id = request.form.get("id", type=int)
    form_trip = request.form.get("trip_id", type=int)
    clean, errors = validate_itinerary(request.form)
    if errors and db.get_trip(form_trip) is None:       # ไม่รู้ว่าเป็นทริปไหน จึงเปิดฟอร์มซ้ำไม่ได้
        for message in errors:
            flash(message, "danger")
        return redirect(url_for("itinerary"))
    if errors:
        reopen = make_reopen("itinerary-dialog", request.form, errors, record_id, "กำหนดการ")
        return render_itinerary(form_trip, reopen, 400)
    if record_id:
        if db.get_itinerary_item(record_id) is None:
            abort(404)
        db.update_itinerary(record_id, clean)
        flash("แก้ไขกำหนดการเรียบร้อยแล้ว", "success")
    else:
        db.insert_itinerary(clean)
        flash("เพิ่มกำหนดการเรียบร้อยแล้ว", "success")
    return redirect(url_for("itinerary", trip_id=clean["trip_id"]))


@app.route("/itinerary/<int:item_id>/delete", methods=["POST"])
def itinerary_delete(item_id):
    item = db.get_itinerary_item(item_id)
    if item is None:
        abort(404)
    db.delete_itinerary(item_id)
    flash("ลบกำหนดการแล้ว", "success")
    return redirect(url_for("itinerary", trip_id=item["trip_id"]))


# ----- รายจ่าย -----
def render_expenses(trip_id=None, reopen=None, status=200):
    all_trips = db.list_trips()
    items = db.list_expenses(trip_id)
    if trip_id is not None:
        trip = get_trip_or_404(trip_id)
        summary = summarize_trip(trip)
    else:
        total_budget = 0.0
        total_days = 0
        for t in all_trips:
            total_budget += t["budget"]
            total_days += trip_length(t["start_date"], t["end_date"])
        summary = calculate_budget(total_budget, items, total_days)
    return render_template("expenses.html", expenses=items, trips=all_trips, filter_trip=trip_id,
                           summary=summary, reopen=reopen), status


@app.route("/expenses")
def expenses():
    return render_expenses(request.args.get("trip_id", type=int))


@app.route("/expenses/save", methods=["POST"])
def expense_save():
    record_id = request.form.get("id", type=int)
    back_trip = request.form.get("back_trip", type=int)
    clean, errors = validate_expense(request.form)
    if errors:
        reopen = make_reopen("expense-dialog", request.form, errors, record_id, "รายจ่าย")
        return render_expenses(back_trip, reopen, 400)
    if record_id:
        if db.get_expense(record_id) is None:
            abort(404)
        db.update_expense(record_id, clean)
        flash("แก้ไขรายจ่ายเรียบร้อยแล้ว", "success")
    else:
        db.insert_expense(clean)
        flash("บันทึกรายจ่ายเรียบร้อยแล้ว", "success")

    trip = db.get_trip(clean["trip_id"])
    spent_on = to_date(clean["expense_date"])
    if not (to_date(trip["start_date"]) <= spent_on <= to_date(trip["end_date"])):
        flash("หมายเหตุ: วันที่ใช้จ่ายอยู่นอกช่วงวันที่ของทริป", "warning")
    flash_budget_status(trip["id"])
    return redirect(url_for("expenses", trip_id=back_trip) if back_trip else url_for("expenses"))


@app.route("/expenses/<int:expense_id>/delete", methods=["POST"])
def expense_delete(expense_id):
    if db.get_expense(expense_id) is None:
        abort(404)
    db.delete_expense(expense_id)
    flash("ลบรายการรายจ่ายแล้ว", "success")
    return redirect(request.referrer or url_for("expenses"))


# ----- รายงานสรุปงบประมาณ -----
@app.route("/reports")
def reports():
    all_trips = db.list_trips()
    trip_id = request.args.get("trip_id", type=int)
    if trip_id is not None:
        selected = [summarize_trip(get_trip_or_404(trip_id))]
    else:
        selected = [summarize_trip(t) for t in all_trips]

    total_budget = 0.0
    total_days = 0
    for t in selected:
        total_budget += t["budget"]
        total_days += t["days"]
    expense_rows = db.list_expenses(trip_id)
    summary = calculate_budget(total_budget, expense_rows, total_days)

    per_day = {}
    for e in expense_rows:                               # for: รวมค่าใช้จ่ายรายวัน
        per_day[e["expense_date"]] = per_day.get(e["expense_date"], 0.0) + e["amount"]
    if trip_id is not None:
        bar = {"title": "ค่าใช้จ่ายรายวัน", "labels": [thai_date_filter(d) for d in sorted(per_day)],
               "series": [{"name": "ค่าใช้จ่าย", "values": [round(per_day[d], 2) for d in sorted(per_day)]}]}
    else:
        bar = {"title": "งบประมาณเทียบกับค่าใช้จ่ายแต่ละทริป", "labels": [t["name"] for t in selected],
               "series": [{"name": "งบประมาณ", "values": [t["budget"] for t in selected]},
                          {"name": "ค่าใช้จ่าย", "values": [t["total"] for t in selected]}]}
    chart = {"pie": {"labels": [r["name"] for r in summary["category_rows"]],
                     "values": [r["amount"] for r in summary["category_rows"]]}, "bar": bar}
    return render_template("reports.html", trips=all_trips, selected=selected, filter_trip=trip_id,
                           summary=summary, chart=chart)


# ----- แผนที่ -----
@app.route("/map")
def travel_map():
    trip_id = request.args.get("trip_id", type=int)
    if trip_id is not None:
        get_trip_or_404(trip_id)
    markers, unmapped = [], []
    for p in db.list_places(trip_id):
        approx = p["lat"] is None or p["lng"] is None
        if not approx:
            lat, lng = p["lat"], p["lng"]
        else:
            base = PROVINCE_COORDS.get(normalize_province(p["province"]))
            if base is None:
                unmapped.append(p)
                continue
            # เลื่อนหมุดเล็กน้อยตามรหัสสถานที่ เพื่อไม่ให้หมุดในจังหวัดเดียวกันซ้อนทับกัน
            lat = base[0] + ((p["id"] * 37) % 100 - 50) / 1000
            lng = base[1] + ((p["id"] * 53) % 100 - 50) / 1000
        markers.append({"id": p["id"], "name": p["name"], "province": p["province"],
                        "description": p["description"], "est_cost": p["est_cost"],
                        "map_url": p["map_url"], "trip_name": p["trip_name"],
                        "lat": round(lat, 6), "lng": round(lng, 6), "approx": approx})
    return render_template("map.html", markers=markers, unmapped=unmapped,
                           trips=db.list_trips(), filter_trip=trip_id)


# ----- ข้อผิดพลาด -----
@app.errorhandler(404)
def not_found(_):
    return render_template("error.html", code=404, title="ไม่พบหน้าที่ต้องการ",
                           text="ข้อมูลนี้อาจถูกลบไปแล้ว หรือลิงก์ไม่ถูกต้อง"), 404


@app.errorhandler(413)
def too_large(_):
    return render_template("error.html", code=413, title="ข้อมูลที่ส่งมีขนาดใหญ่เกินไป",
                           text="กรุณาลดปริมาณข้อมูลแล้วลองใหม่"), 413


@app.errorhandler(500)
def server_error(_):
    return render_template("error.html", code=500, title="เกิดข้อผิดพลาดในระบบ",
                           text="กรุณาลองใหม่อีกครั้ง หากยังเกิดซ้ำให้ตรวจสอบข้อความในหน้าต่าง Terminal"), 500


db.init_db()

if __name__ == "__main__":
    # ตั้งค่าพอร์ตได้ด้วยตัวแปรแวดล้อม PORT เช่น PORT=5001 python app.py
    port = int(os.environ.get("PORT", 5000))
    app.run(host="127.0.0.1", port=port, debug=os.environ.get("FLASK_DEBUG", "1") == "1")
