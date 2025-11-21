import sqlite3

DB_PATH = 'database.db'  # Ganti kalau file database kamu ada di lokasi lain

conn = sqlite3.connect(DB_PATH)
c = conn.cursor()

# Hapus data presensi dengan status i (izin), s (sakit), atau a (alpa)
c.execute("""
    DELETE FROM presensi
    WHERE keterangan IN ('i', 's', 'a')
""")

deleted_rows = c.rowcount

conn.commit()
conn.close()

print(f"✅ {deleted_rows} data ketidakhadiran (izin, sakit, alpa) berhasil dihapus.")
