import sqlite3
from datetime import datetime
import os
import cv2

DB_NAME = 'database.db'

# Fungsi untuk menambahkan data presensi
def insert_attendance(name):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    # Ambil data siswa
    cursor.execute("SELECT * FROM siswa WHERE nama = ?", (name,))
    siswa = cursor.fetchone()

    if siswa:
        id_siswa = siswa[0]
        kelas = siswa[2]
        tanggal = datetime.now().strftime("%Y-%m-%d")
        jam = datetime.now().strftime("%H:%M")

        # Cek apakah sudah presensi hari ini
        cursor.execute("SELECT * FROM presensi WHERE id_siswa=? AND tanggal=?", (id_siswa, tanggal))
        existing = cursor.fetchone()

        if not existing:
            cursor.execute('''
                INSERT INTO presensi (id_siswa, nama, kelas, tanggal, jam)
                VALUES (?, ?, ?, ?, ?)
            ''', (id_siswa, name, kelas, tanggal, jam))

    conn.commit()
    conn.close()

# Fungsi untuk mengambil semua data presensi
def get_attendance_list():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute('''
        SELECT nama, kelas, tanggal, jam, keterangan, tahun_ajaran
        FROM presensi
        ORDER BY tanggal DESC, jam DESC
    ''')

    data = cursor.fetchall()
    conn.close()
    return data

# Fungsi untuk menambahkan siswa baru (saat registrasi)
def add_student(id_siswa, nama, kelas, image):
    # Simpan foto wajah ke folder
    foto_path = f"face_data/{id_siswa}.jpg"
    if not os.path.exists('face_data'):
        os.makedirs('face_data')

    # Simpan gambar dari kamera (OpenCV Image - format ndarray)
    cv2.imwrite(foto_path, image)

    # Simpan data siswa ke database
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute('''
        INSERT OR REPLACE INTO siswa (id_siswa, nama, kelas, foto_path)
        VALUES (?, ?, ?, ?)
    ''', (id_siswa, nama, kelas, foto_path))

    conn.commit()
    conn.close()
