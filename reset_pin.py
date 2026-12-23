"""Reset the exit PIN of a ParkEase pass.

Put this file in the SAME folder as parkease_pro.py and parking.db, close the app, then run:

    python reset_pin.py            -> lists active passes
    python reset_pin.py PE-1A2B3C4D  -> sets a new random 6-digit PIN for that pass
    python reset_pin.py PE-1A2B3C4D 123456  -> sets your own PIN
"""
import sqlite3, sys, secrets, hashlib
from pathlib import Path
from datetime import datetime

DB = Path(__file__).with_name('parking.db')


def hash_pin(pin):
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac('sha256', pin.encode(), salt, 180000)
    return salt.hex() + ':' + digest.hex()


if not DB.exists():
    sys.exit(f'parking.db not found next to this script: {DB}')

conn = sqlite3.connect(DB)

if len(sys.argv) < 2:
    rows = conn.execute("SELECT pass_ref, vehicle_number, slot_id, mode, status FROM parking_passes "
                        "WHERE status IN ('Booked','Parked') ORDER BY pass_id DESC").fetchall()
    if not rows:
        print('No active passes found.')
    for r in rows:
        print(f'{r[0]}  vehicle={r[1]}  slot={r[2]:02d}  mode={r[3]}  status={r[4]}')
    sys.exit()

ref = sys.argv[1].strip().upper()
pin = sys.argv[2] if len(sys.argv) > 2 else f'{secrets.randbelow(1000000):06d}'
if not (pin.isdigit() and len(pin) == 6):
    sys.exit('PIN must be exactly 6 digits.')

row = conn.execute('SELECT vehicle_number FROM parking_passes WHERE pass_ref=?', (ref,)).fetchone()
if not row:
    sys.exit(f'No pass found with reference {ref}')

with conn:
    conn.execute('UPDATE parking_passes SET pin_hash=? WHERE pass_ref=?', (hash_pin(pin), ref))
    conn.execute('INSERT INTO activity_log(event,details,created_at) VALUES(?,?,?)',
                 ('PIN_RESET', f'{ref} | {row[0]} | reset via script', datetime.now().isoformat(timespec='seconds')))

print(f'Done. New exit PIN for {ref} ({row[0]}): {pin}')