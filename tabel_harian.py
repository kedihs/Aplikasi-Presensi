import sqlite3

DB_PATH = 'database.db'
conn = sqlite3.connect(DB_PATH)
c = conn.cursor()

# Drop tabel lama (jika tidak ada data penting)
c.execute("DROP TABLE IF EXISTS nilai_harian_mingguan")

# Buat ulang tabel dengan kolom minggu_ke
c.execute("""
CREATE TABLE IF NOT EXISTS nilai_harian_mingguan (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_siswa INTEGER NOT NULL,
    kode_mapel INTEGER NOT NULL,
    minggu_ke INTEGER NOT NULL,
    bulan TEXT NOT NULL,
    semester INTEGER NOT NULL,
    tahun_ajaran TEXT NOT NULL,
    nilai REAL NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
""")

conn.commit()
conn.close()
print("✅ Tabel nilai_harian_mingguan sudah dibuat ulang dengan kolom minggu_ke.")
