import sqlite3

conn = sqlite3.connect("database.db")
c = conn.cursor()

# Tambah kolom bulan kalau belum ada
c.execute("PRAGMA table_info(nilai)")
columns = [col[1] for col in c.fetchall()]
if 'bulan' not in columns:
    c.execute("ALTER TABLE nilai ADD COLUMN bulan TEXT")

conn.commit()
conn.close()
print("✅ Kolom 'bulan' sudah dipastikan ada di tabel nilai.")
