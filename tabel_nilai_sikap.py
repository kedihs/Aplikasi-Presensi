import sqlite3

DB_PATH = 'database.db'
conn = sqlite3.connect(DB_PATH)
c = conn.cursor()

c.execute("""
CREATE TABLE IF NOT EXISTS nilai_sikap (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_siswa INTEGER NOT NULL,
    kelas TEXT NOT NULL,
    semester INTEGER NOT NULL,
    tahun_ajaran TEXT NOT NULL,
    sikap_spiritual TEXT,  -- SB, B, C, K
    sikap_sosial TEXT,     -- SB, B, C, K
    deskripsi TEXT,
    FOREIGN KEY(id_siswa) REFERENCES siswa(id_siswa)
);
""")

conn.commit()
conn.close()
print("✅ Tabel nilai_sikap sudah dibuat ulang dengan kolom minggu_ke.")
