import sqlite3

conn = sqlite3.connect('database.db')
c = conn.cursor()

# Tambahkan kolom 'kode' jika belum ada
c.execute("PRAGMA table_info(mapel)")
columns = [col[1] for col in c.fetchall()]
if 'kode' not in columns:
    c.execute("ALTER TABLE mapel ADD COLUMN kode TEXT")

# Isi kolom 'kode' untuk yang masih kosong
rows = c.execute("SELECT id FROM mapel WHERE kode IS NULL OR kode = ''").fetchall()
for i, row in enumerate(rows, start=1):
    kode = f"MP{i:03d}"
    c.execute("UPDATE mapel SET kode = ? WHERE id = ?", (kode, row[0]))

conn.commit()
conn.close()
print("✅ Kolom 'kode' berhasil ditambahkan dan diisi.")
