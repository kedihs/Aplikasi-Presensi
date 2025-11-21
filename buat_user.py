import sqlite3
from werkzeug.security import generate_password_hash

# Hubungkan ke database
conn = sqlite3.connect('database.db')
cursor = conn.cursor()

# Buat tabel users jika belum ada
cursor.execute('''
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL,
    role TEXT
)
''')

# Buat user admin (ganti password sesuai keinginan)
username = 'admin'
password_hash = generate_password_hash('admin123')  # Ganti 'admin123' jika perlu
role = 'admin'

# Cek apakah sudah ada
existing = cursor.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
if not existing:
    cursor.execute("INSERT INTO users (username, password, role) VALUES (?, ?, ?)",
                   (username, password_hash, role))
    print("✅ User admin berhasil ditambahkan.")
else:
    print("⚠️ User admin sudah ada.")

conn.commit()
conn.close()
