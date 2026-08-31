import os
import bcrypt
import psycopg2
from dotenv import load_dotenv

load_dotenv()

DB_URL = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/kaveri")

def hash_pw(pw: str) -> str:
    return bcrypt.hashpw(pw.encode('utf-8'), bcrypt.gensalt(rounds=12)).decode('utf-8')

def seed_database():
    print("Connecting to database...")
    conn = psycopg2.connect(DB_URL)
    conn.autocommit = False
    cur = conn.cursor()

    try:
        print("Seeding properties, room types, and rooms...")
        cur.execute("""
        INSERT INTO properties (property_id, name, city, star_rating) VALUES
        (1, 'Kaveri Grand Heritage', 'Ooty', 5),
        (2, 'Kaveri Misty Woods', 'Wayanad', 4),
        (3, 'Kaveri Riverside Estate', 'Coorg', 5)
        ON CONFLICT (property_id) DO NOTHING;

        INSERT INTO room_types (room_type_id, name, max_occupancy) VALUES
        (1, 'Standard', 2),
        (2, 'Deluxe', 3),
        (3, 'Suite', 4)
        ON CONFLICT (room_type_id) DO NOTHING;

        INSERT INTO rooms (room_id, property_id, room_type_id, room_number) VALUES
        (1, 1, 1, '101'), (2, 1, 2, '102'), (3, 1, 3, '103'),
        (4, 2, 1, '201'), (5, 2, 2, '202'),
        (6, 3, 1, '301'), (7, 3, 2, '302'), (8, 3, 3, '303')
        ON CONFLICT (room_id) DO NOTHING;
        """)

        # Reset sequences safely
        cur.execute("""
        SELECT setval('properties_property_id_seq', COALESCE((SELECT MAX(property_id) FROM properties), 1));
        SELECT setval('room_types_room_type_id_seq', COALESCE((SELECT MAX(room_type_id) FROM room_types), 1));
        SELECT setval('rooms_room_id_seq', COALESCE((SELECT MAX(room_id) FROM rooms), 1));
        """)

        print("Seeding guest accounts and staff profiles for all 3 properties...")
        cur.execute("""
        INSERT INTO guests (guest_id, full_name, email, phone)
        VALUES (1, 'Regular Guest', 'myguest@example.com', '+91 9876543210')
        ON CONFLICT (guest_id) DO NOTHING;
        SELECT setval('guests_guest_id_seq', COALESCE((SELECT MAX(guest_id) FROM guests), 1));
        """)

        hashed_pass = hash_pw("password123")

        # Accounts for Owner, Ooty (1), Wayanad (2), Coorg (3), and Guest
        accounts_to_seed = [
            ('owner@kaveristays.com', 'Kaveri Owner', 'owner', None, None),
            ('manager.ooty@kaveristays.com', 'Ooty Manager', 'manager', 1, None),
            ('staff.ooty@kaveristays.com', 'Ooty Front Desk', 'staff', 1, None),
            ('manager.wayanad@kaveristays.com', 'Wayanad Manager', 'manager', 2, None),
            ('staff.wayanad@kaveristays.com', 'Wayanad Front Desk', 'staff', 2, None),
            ('manager.coorg@kaveristays.com', 'Coorg Manager', 'manager', 3, None),
            ('staff.coorg@kaveristays.com', 'Coorg Desk Staff', 'staff', 3, None),
            ('myguest@example.com', 'Regular Guest', 'guest', None, 1)
        ]

        for email, name, role, prop_id, g_id in accounts_to_seed:
            cur.execute("""
            INSERT INTO accounts (email, password_hash, full_name, role, property_id, guest_id)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (LOWER(TRIM(email))) DO UPDATE 
            SET password_hash = EXCLUDED.password_hash, role = EXCLUDED.role, property_id = EXCLUDED.property_id;
            """, (email, hashed_pass, name, role, prop_id, g_id))

        conn.commit()
        print("Database accounts seeded for Ooty, Wayanad, and Coorg.")
    except Exception as e:
        conn.rollback()
        print(f"Error during seeding: {e}")
    finally:
        cur.close()
        conn.close()

if __name__ == "__main__":
    seed_database()