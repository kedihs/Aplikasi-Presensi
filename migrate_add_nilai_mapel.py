import sqlite3

DB_NAME = 'database.db'

conn = sqlite3.connect(DB_NAME)
c = conn.cursor()

# Buat tabel mapel
c.execute('''
CREATE TABLE IF NOT EXISTS mapel (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nama TEXT NOT NULL
)
''')

# Buat tabel nilai
c.execute('''
CREATE TABLE IF NOT EXISTS nilai (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_siswa TEXT NOT NULL,
    kode_mapel INTEGER NOT NULL,
    nilai_harian TEXT,
    nilai_sumatif TEXT,
    nilai_pts TEXT,
    nilai_pas TEXT,
    semester INTEGER,
    tahun_ajaran TEXT,
    created_at TEXT,
    updated_at TEXT,
    FOREIGN KEY (id_siswa) REFERENCES siswa(id_siswa),
    FOREIGN KEY (kode_mapel) REFERENCES mapel(id)
)
''')

conn.commit()
conn.close()

print("✅ Tabel 'mapel' dan 'nilai' berhasil dibuat (jika belum ada).")
