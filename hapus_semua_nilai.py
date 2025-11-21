import sqlite3

# Ganti jika nama file database kamu berbeda
DB_PATH = 'database.db'

def hapus_data_nilai():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # Hapus semua data dari tabel nilai
    cur.execute("DELETE FROM nilai")
    print("✅ Semua data dari tabel 'nilai' telah dihapus.")

    # Hapus semua data dari tabel nilai_harian_mingguan (jika ada)
    try:
        cur.execute("DELETE FROM nilai_harian_mingguan")
        print("✅ Semua data dari tabel 'nilai_harian_mingguan' telah dihapus.")
    except sqlite3.OperationalError as e:
        print("⚠️ Tabel 'nilai_harian_mingguan' tidak ditemukan atau error:", e)

    conn.commit()
    conn.close()
    print("✅ Proses selesai. Data nilai telah dibersihkan dari semua tabel.")

if __name__ == "__main__":
    hapus_data_nilai()
