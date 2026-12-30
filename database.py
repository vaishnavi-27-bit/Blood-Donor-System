import sqlite3

DB_NAME = "blood_matcher.db"

def get_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row  # lets you access columns by name
    return conn

def init_db():
    conn = get_connection()
    cursor = conn.cursor()

    # 1. Users (Donor, Hospital, Blood Bank)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('donor', 'hospital', 'blood_bank')),
            phone TEXT,
            area TEXT,
            lat REAL,
            lng REAL
        )
    """)

    # 2. Donor Profiles (with 90-day cooldown & verification)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS donors (
            user_id INTEGER PRIMARY KEY,
            blood_group TEXT NOT NULL,
            last_donation_date TEXT,
            is_available INTEGER DEFAULT 1,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    # 3. Live Blood Bank Inventory (by component)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS blood_inventory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bank_id INTEGER NOT NULL,
            blood_group TEXT NOT NULL,
            component TEXT NOT NULL, -- e.g., RBC, Platelets, Plasma
            units INTEGER DEFAULT 0,
            updated_at TEXT,
            FOREIGN KEY (bank_id) REFERENCES users(id)
        )
    """)

    # 4. Emergency SOS Requests
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS emergency_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            hospital_id INTEGER,
            blood_group TEXT NOT NULL,
            component TEXT NOT NULL,
            units_needed INTEGER DEFAULT 1,
            lat REAL,
            lng REAL,
            status TEXT DEFAULT 'Open', -- Open, Matched, Fulfilled
            created_at TEXT
        )
    """)

    conn.commit()
    conn.close()

if __name__ == "__main__":
    init_db()
    print(f"Database '{DB_NAME}' created successfully.")