import sqlite3

DB_PATH = 'database.db'  # ganti jika nama database kamu berbeda

def ekstrak_nilai(nilai_string):
    """Ambil angka pertama yang valid dari string koma-koma."""
    try:
        parts = [p.strip() for p in str(nilai_string).split(',') if p.strip()]
        if parts:
            return float(parts[0])
    except:
        pass
    return None

def bersihkan_data():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    rows = conn.execute("SELECT id, nilai_harian FROM nilai WHERE nilai_harian IS NOT NULL").fetchall()
    total_bersih = 0

    for row in rows:
        id_nilai = row['id']
        nilai_harian = row['nilai_harian']

        try:
            # Jika sudah float, tidak perlu diubah
            float(nilai_harian)
            continue
        except:
            pass  # lanjut ke proses ekstraksi

        nilai_baru = ekstrak_nilai(nilai_harian)

        if nilai_baru is not None:
            conn.execute("UPDATE nilai SET nilai_harian=? WHERE id=?", (nilai_baru, id_nilai))
            total_bersih += 1
            print(f"✔️ Update ID {id_nilai}: '{nilai_harian}' → {nilai_baru}")
        else:
            print(f"❌ Gagal parsing ID {id_nilai}: '{nilai_harian}'")

    conn.commit()
    conn.close()

    print(f"\nSelesai. Total data yang dibersihkan: {total_bersih}")

if __name__ == "__main__":
    bersihkan_data()
