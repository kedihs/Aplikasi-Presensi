import sqlite3

DB_NAME = "database.db"
TAHUN_AJARAN = "2025/2026"

def main():
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()

    print("=== Update Presensi: Set Semua Jadi HADIR (✅) ===")

    # Semua rentang tanggal yang mau di-update
    target_ranges = [
        # September M3–M4 (2025)
        ("2025-09-15", "2025-09-30"),
        # Oktober M1–M4
        ("2025-10-01", "2025-10-31"),
        # November M1–M4
        ("2025-11-01", "2025-11-30"),
    ]

    total_updated = 0

    for awal, akhir in target_ranges:
        print(f"- Update tanggal {awal} s/d {akhir}")

        cur.execute("""
            UPDATE presensi
            SET keterangan = '✅'
            WHERE tanggal BETWEEN ? AND ?
              AND tahun_ajaran = ?
        """, (awal, akhir, TAHUN_AJARAN))

        total_updated += cur.rowcount

    conn.commit()
    conn.close()

    print(f"\n🎉 SELESAI! Total baris yang diperbarui: {total_updated}")

if __name__ == "__main__":
    main()
