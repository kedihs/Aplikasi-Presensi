import sqlite3
from werkzeug.security import generate_password_hash

# Buat koneksi ke database
conn = sqlite3.connect('database.db')
cursor = conn.cursor()

# Tabel siswa
cursor.execute('''
CREATE TABLE IF NOT EXISTS siswa (
    id_siswa TEXT PRIMARY KEY,
    nama TEXT NOT NULL,
    nama_panggilan TEXT,
    kelas TEXT NOT NULL,
    foto_path TEXT,
    face_encoding BLOB
)
''')

# Tabel presensi
cursor.execute('''
CREATE TABLE IF NOT EXISTS presensi (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_siswa TEXT,
    nama TEXT,
    kelas TEXT,
    tanggal TEXT,
    jam TEXT,
    keterangan TEXT DEFAULT 'Hadir',
    tahun_ajaran TEXT,
    FOREIGN KEY (id_siswa) REFERENCES siswa(id_siswa)
)
''')

# Tabel settings
cursor.execute('''
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
)
''')

# Inisialisasi tahun ajaran jika belum ada
cursor.execute('''
INSERT OR IGNORE INTO settings (key, value) VALUES ('tahun_ajaran', '2025/2026')
''')

# Tabel users (admin login)
cursor.execute('''
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL,
    role TEXT DEFAULT 'admin'
)
''')

# Tambahkan user admin jika belum ada
admin_username = 'admin'
admin_password = generate_password_hash('admin123')

cursor.execute('''
INSERT OR IGNORE INTO users (username, password, role)
VALUES (?, ?, ?)
''', (admin_username, admin_password, 'admin'))

# Commit dan tutup koneksi
conn.commit()
conn.close()

print("✅ Database dan semua tabel berhasil dibuat.")
