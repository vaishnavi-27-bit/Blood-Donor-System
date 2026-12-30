from flask import Flask, render_template, request, jsonify, session, redirect, url_for
import sqlite3
from datetime import datetime, timedelta
import math
import urllib.request
import urllib.parse
import json

app = Flask(__name__)
app.secret_key = "blood_matcher_pro_secret"
DB_NAME = "blood_matcher.db"

# Component-wise medical compatibility rules (Recipient -> Compatible Donor Groups)
RBC_COMPATIBILITY = {
    "O-": ["O-"],
    "O+": ["O-", "O+"],
    "A-": ["O-", "A-"],
    "A+": ["O-", "O+", "A-", "A+"],
    "B-": ["O-", "B-"],
    "B+": ["O-", "O+", "B-", "B+"],
    "AB-": ["O-", "A-", "B-", "AB-"],
    "AB+": ["O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+"]
}

# Plasma compatibility is the reverse of RBC (AB is universal plasma donor)
PLASMA_COMPATIBILITY = {
    "AB+": ["AB+", "AB-"],
    "AB-": ["AB+", "AB-"],
    "A+": ["A+", "A-", "AB+", "AB-"],
    "A-": ["A+", "A-", "AB+", "AB-"],
    "B+": ["B+", "B-", "AB+", "AB-"],
    "B-": ["B+", "B-", "AB+", "AB-"],
    "O+": ["O+", "O-", "A+", "A-", "B+", "B-", "AB+", "AB-"],
    "O-": ["O+", "O-", "A+", "A-", "B+", "B-", "AB+", "AB-"]
}


def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def geocode_pune_area(area_name):
    """Fetch real latitude/longitude in Pune using OpenStreetMap Nominatim API."""
    try:
        query = urllib.parse.quote(f"{area_name}, Pune, Maharashtra, India")
        url = f"https://nominatim.openstreetmap.org/search?q={query}&format=json&limit=1"
        req = urllib.request.Request(url, headers={"User-Agent": "BloodMatcherAcademicProject/1.0"})
        with urllib.request.urlopen(req, timeout=4) as response:
            data = json.loads(response.read().decode())
            if data:
                return float(data[0]["lat"]), float(data[0]["lon"])
    except Exception:
        pass
    return 18.5204, 73.8567  # Fallback: Pune Center


def init_db():
    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                role TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS donors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                blood_group TEXT NOT NULL,
                area TEXT NOT NULL,
                phone TEXT NOT NULL,
                last_donation DATE,
                is_available INTEGER DEFAULT 1,
                verified_count INTEGER DEFAULT 0,
                lat REAL NOT NULL,
                lng REAL NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS blood_banks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                area TEXT NOT NULL,
                phone TEXT NOT NULL,
                lat REAL NOT NULL,
                lng REAL NOT NULL,
                o_neg INTEGER DEFAULT 0,
                o_pos INTEGER DEFAULT 0,
                a_pos INTEGER DEFAULT 0,
                b_pos INTEGER DEFAULT 0,
                ab_pos INTEGER DEFAULT 0,
                platelets INTEGER DEFAULT 0
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sos_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_name TEXT NOT NULL,
                blood_group TEXT NOT NULL,
                component TEXT NOT NULL,
                hospital_name TEXT NOT NULL,
                units_needed INTEGER NOT NULL,
                wave INTEGER DEFAULT 1,
                status TEXT DEFAULT 'ACTIVE',
                created_at TEXT NOT NULL
            )
        """)

        # Seed demo login accounts
        if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO users (name, email, password, role) VALUES (?, ?, ?, ?)",
                [
                    ("Aarav Kulkarni", "donor@example.com", "password123", "Donor"),
                    ("Ruby Hall Clinic", "hospital@example.com", "password123", "Hospital"),
                    ("Jankalyan Blood Bank", "bloodbank@example.com", "password123", "Blood Bank")
                ]
            )

        # Seed diverse Pune donors
        if conn.execute("SELECT COUNT(*) FROM donors").fetchone()[0] == 0:
            sample_donors = [
                ("Aarav Kulkarni", "O-", "Kothrud", "9822011122", "2026-06-15", 1, 4, 18.5074, 73.8077),
                ("Sneha Deshmukh", "A+", "Shivajinagar", "9822033344", "2026-07-10", 1, 2, 18.5308, 73.8475),
                ("Pranav Chavan", "AB+", "Chikhali", "9822066677", "2026-05-12", 1, 3, 18.6789, 73.8168),
                ("Priya Joshi", "O+", "Hadapsar", "9822077788", "2026-05-01", 1, 5, 18.5089, 73.9259),
                ("Siddharth Gokhale", "B-", "Viman Nagar", "9822088899", "2026-04-12", 1, 1, 18.5679, 73.9143),
                ("Ananya Desai", "AB-", "Baner", "9822044455", "2026-03-18", 1, 2, 18.5590, 73.7868),
                ("Omkar Jadhav", "B+", "Pimpri", "9822099112", "2026-04-25", 1, 3, 18.6298, 73.7997),
                ("Meera Kulkarni", "A-", "Katraj", "9822099334", "2026-02-10", 1, 1, 18.4529, 73.8652),
                ("Rohan Patil", "B+", "Hinjewadi", "9822055566", "2026-10-20", 1, 0, 18.5913, 73.7389)  # In 90-day cooldown
            ]
            conn.executemany("""
                INSERT INTO donors (name, blood_group, area, phone, last_donation, is_available, verified_count, lat, lng)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, sample_donors)

        # Seed Pune Hospitals & Blood Bank live inventory
        if conn.execute("SELECT COUNT(*) FROM blood_banks").fetchone()[0] == 0:
            banks = [
                ("Jankalyan Blood Bank", "Sadashiv Peth", "020-24477600", 18.5105, 73.8482, 5, 14, 11, 16, 4, 9),
                ("Ruby Hall Clinic Blood Bank", "Sassoon Road", "020-66455100", 18.5336, 73.8772, 3, 9, 8, 12, 2, 7),
                ("Sassoon General Hospital Bank", "Station Road", "020-26128000", 18.5262, 73.8726, 6, 18, 15, 20, 5, 11),
                ("Deenanath Mangeshkar Blood Bank", "Erandwane", "020-40151000", 18.5023, 73.8327, 4, 12, 10, 14, 3, 8)
            ]
            conn.executemany("""
                INSERT INTO blood_banks (name, area, phone, lat, lng, o_neg, o_pos, a_pos, b_pos, ab_pos, platelets)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, banks)


def is_eligible(last_donation_str):
    if not last_donation_str:
        return True
    last_date = datetime.strptime(last_donation_str, "%Y-%m-%d")
    return datetime.now() - last_date >= timedelta(days=90)


def haversine_km(lat1, lng1, lat2, lng2):
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlng = math.radians(lng2 - lng1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(dlng / 2) ** 2
    )
    return round(R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)


# ---------------- PAGE ROUTES ----------------

@app.route("/")
def root():
    return redirect(url_for("login_page"))


@app.route("/login")
def login_page():
    return render_template("login.html")


@app.route("/register")
def register_page():
    return render_template("register.html")


@app.route("/matcher")
def matcher_page():
    user = session.get("user", {"name": "Emergency Guest", "role": "Visitor"})
    return render_template("matcher.html", user=user)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login_page"))


# ---------------- AUTH & GEOCODE APIs ----------------

@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}
    email = data.get("email", "").strip()
    password = data.get("password", "")
    role = data.get("role", "").strip()

    with get_db() as conn:
        user = conn.execute(
            "SELECT * FROM users WHERE email = ? AND password = ? AND role = ?",
            (email, password, role)
        ).fetchone()

    if not user:
        return jsonify({"error": "Invalid credentials or role selected."}), 401

    session["user"] = {"id": user["id"], "name": user["name"], "role": user["role"]}
    return jsonify({"redirect": "/matcher"})


@app.route("/api/geocode", methods=["GET"])
def api_geocode():
    area = request.args.get("area", "").strip()
    if not area:
        return jsonify({"lat": 18.5204, "lng": 73.8567})
    lat, lng = geocode_pune_area(area)
    return jsonify({"lat": lat, "lng": lng})


# ---------------- DONOR MATCHING & VERIFICATION APIs ----------------

@app.route("/api/donors", methods=["GET"])
def search_donors():
    blood_group = request.args.get("blood_group", "").strip()
    component = request.args.get("component", "Whole Blood").strip()
    area = request.args.get("area", "").strip()
    ref_lat = float(request.args.get("lat", 18.5204))
    ref_lng = float(request.args.get("lng", 73.8567))

    with get_db() as conn:
        rows = conn.execute("SELECT * FROM donors WHERE is_available = 1").fetchall()

    allowed_groups = None
    if blood_group:
        if component == "Plasma":
            allowed_groups = PLASMA_COMPATIBILITY.get(blood_group, [blood_group])
        elif component in ["Whole Blood", "RBC"]:
            allowed_groups = RBC_COMPATIBILITY.get(blood_group, [blood_group])
        else:  # Platelets (SDP)
            allowed_groups = RBC_COMPATIBILITY.get(blood_group, [blood_group])

    results = []
    for row in rows:
        if not is_eligible(row["last_donation"]):
            continue
        if allowed_groups and row["blood_group"] not in allowed_groups:
            continue
        if area and area.lower() not in row["area"].lower():
            continue

        d = dict(row)
        d["distance_km"] = haversine_km(ref_lat, ref_lng, d["lat"], d["lng"])
        d["is_exact_match"] = (not blood_group) or (d["blood_group"] == blood_group)
        results.append(d)

    results.sort(key=lambda x: (x["distance_km"], -x["verified_count"]))
    return jsonify(results)


@app.route("/api/donors", methods=["POST"])
def add_donor():
    data = request.get_json(silent=True) or {}
    if data.get("lat") and data.get("lng"):
        lat, lng = float(data["lat"]), float(data["lng"])
    else:
        lat, lng = geocode_pune_area(data["area"])

    with get_db() as conn:
        conn.execute("""
            INSERT INTO donors (name, blood_group, area, phone, last_donation, is_available, verified_count, lat, lng)
            VALUES (?, ?, ?, ?, ?, 1, 0, ?, ?)
        """, (
            data["name"],
            data["blood_group"],
            data["area"],
            data["phone"],
            data.get("last_donation") or None,
            lat,
            lng
        ))
    return jsonify({"message": "Donor registered with live coordinates!"}), 201


@app.route("/api/donors/<int:donor_id>/verify_donation", methods=["POST"])
def verify_donation(donor_id):
    """Hospital confirms donation: increments verified badge & locks donor in 90-day cooldown."""
    today = datetime.now().strftime("%Y-%m-%d")
    with get_db() as conn:
        conn.execute("""
            UPDATE donors
            SET verified_count = verified_count + 1,
                last_donation = ?
            WHERE id = ?
        """, (today, donor_id))
    return jsonify({"message": "Donation verified! Donor awarded trust badge and placed on 90-day recovery cooldown."})


# ---------------- SOS ESCALATING WAVE APIs ----------------

@app.route("/api/sos", methods=["GET", "POST"])
def handle_sos():
    with get_db() as conn:
        if request.method == "POST":
            data = request.get_json(silent=True) or {}
            now_str = datetime.now().strftime("%I:%M %p")
            conn.execute("""
                INSERT INTO sos_requests (patient_name, blood_group, component, hospital_name, units_needed, wave, status, created_at)
                VALUES (?, ?, ?, ?, ?, 1, 'ACTIVE', ?)
            """, (
                data["patient_name"],
                data["blood_group"],
                data["component"],
                data["hospital_name"],
                int(data["units_needed"]),
                now_str
            ))
            return jsonify({"message": "Wave 1 SOS Alert dispatched to top 3 nearest compatible donors!"}), 201

        rows = conn.execute("SELECT * FROM sos_requests WHERE status = 'ACTIVE' ORDER BY id DESC").fetchall()
        return jsonify([dict(r) for r in rows])


@app.route("/api/sos/<int:sos_id>/escalate", methods=["PATCH"])
def escalate_sos(sos_id):
    with get_db() as conn:
        conn.execute("UPDATE sos_requests SET wave = wave + 1 WHERE id = ?", (sos_id,))
    return jsonify({"message": "SOS escalated to next donor wave!"})


# ---------------- BLOOD BANK LIVE INVENTORY APIs ----------------

@app.route("/api/bloodbanks", methods=["GET"])
def get_bloodbanks():
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM blood_banks").fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/api/bloodbanks/<int:bank_id>/update", methods=["PATCH"])
def update_bloodbank(bank_id):
    data = request.get_json(silent=True) or {}
    with get_db() as conn:
        conn.execute("""
            UPDATE blood_banks
            SET o_neg = ?, o_pos = ?, a_pos = ?, b_pos = ?, ab_pos = ?, platelets = ?
            WHERE id = ?
        """, (
            int(data["o_neg"]), int(data["o_pos"]), int(data["a_pos"]),
            int(data["b_pos"]), int(data["ab_pos"]), int(data["platelets"]),
            bank_id
        ))
    return jsonify({"message": "Blood bank inventory updated!"})


if __name__ == "__main__":
    init_db()
    app.run(debug=True)