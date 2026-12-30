from datetime import datetime, timedelta
from database import get_connection, init_db

init_db()
conn = get_connection()
cursor = conn.cursor()

# Sample Users (Donor, Hospital, Blood Bank) in Pune
users = [
    ("Aarav Patil", "donor@example.com", "password123", "donor", "9876543210", "Kothrud", 18.5074, 73.8077),
    ("Deenanath Mangeshkar Hospital", "hospital@example.com", "password123", "hospital", "02040151000", "Erandwane", 18.5062, 73.8336),
    ("Sassoon Blood Bank", "bank@example.com", "password123", "blood_bank", "02026128000", "Shivajinagar", 18.5263, 73.8732),
]

for u in users:
    cursor.execute("""
        INSERT OR IGNORE INTO users (name, email, password, role, phone, area, lat, lng)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, u)

# Get inserted IDs
donor_id = cursor.execute("SELECT id FROM users WHERE email = 'donor@example.com'").fetchone()["id"]
bank_id = cursor.execute("SELECT id FROM users WHERE email = 'bank@example.com'").fetchone()["id"]

# Sample Donor Profile (last donated 120 days ago -> eligible)
last_donated = (datetime.now() - timedelta(days=120)).strftime("%Y-%m-%d")
cursor.execute("""
    INSERT OR IGNORE INTO donors (user_id, blood_group, last_donation_date, is_available)
    VALUES (?, ?, ?, ?)
""", (donor_id, "O+", last_donated, 1))

# Sample Blood Bank Inventory
now = datetime.now().strftime("%Y-%m-%d %H:%M")
inventory = [
    (bank_id, "O+", "RBC", 12, now),
    (bank_id, "O-", "RBC", 4, now),
    (bank_id, "A+", "Platelets", 8, now),
]
for item in inventory:
    cursor.execute("""
        INSERT INTO blood_inventory (bank_id, blood_group, component, units, updated_at)
        VALUES (?, ?, ?, ?, ?)
    """, item)

conn.commit()
conn.close()
print("Sample records inserted successfully!")