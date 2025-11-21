from flask import Flask, render_template, request, redirect, jsonify, send_file, flash, url_for, session
import sqlite3, os, base64, cv2
from datetime import datetime
from camera import load_known_faces, recognize_from_frame
from PIL import Image
import io
import pandas as pd
import face_recognition
import numpy as np
import csv
from werkzeug.utils import secure_filename
from datetime import datetime, timedelta
from werkzeug.security import check_password_hash, generate_password_hash
from functools import wraps
import pickle
from collections import defaultdict
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib.units import cm
from io import BytesIO

app = Flask(__name__)
app.secret_key = 'shidek_2025_ai_presensi_rahasia'
app.config['UPLOAD_FOLDER'] = 'static/faces'

# ------------------------------
# Konstanta & helper global
# ------------------------------
BULAN_NAMA = {
    '07': 'Juli', '08': 'Agustus', '09': 'September', '10': 'Oktober',
    '11': 'November', '12': 'Desember', '01': 'Januari', '02': 'Februari',
    '03': 'Maret', '04': 'April', '05': 'Mei', '06': 'Juni'
}

def month_to_semester(bulan_code):
    """Return 1 or 2 based on month code 'MM'"""
    try:
        b = int(bulan_code)
    except:
        return 1
    return 1 if 7 <= b <= 12 else 2

def get_tahun_ajaran():
    """Ambil tahun ajaran aktif dari tabel settings"""
    conn = get_db_connection()
    row = conn.execute("SELECT value FROM settings WHERE key='tahun_ajaran'").fetchone()
    conn.close()
    return row['value'] if row else '2025/2026'


# Middleware login_required
def login_required(f):
    @wraps(f)
    def wrapped(*args, **kwargs):
        if 'username' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return wrapped


# Utility function
def get_db_connection():
    conn = sqlite3.connect('database.db')
    conn.row_factory = sqlite3.Row
    return conn

def get_week_of_month(date):
    """
    Mengembalikan minggu keberapa (1–5) dari tanggal yang diberikan.
    Hitungan dimulai dari hari Senin di awal bulan.
    """
    first_day = date.replace(day=1)
    first_day_weekday = first_day.weekday()  # 0 = Senin
    offset = (date.day + first_day_weekday - 1) // 7 + 1
    return offset

# Login
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        conn = get_db_connection()
        user = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        conn.close()

        if user and check_password_hash(user['password'], password):
            session['user_id'] = user['id']
            session['username'] = user['username']
            return redirect(url_for('index'))
        else:
            # Kirim error hanya jika POST dan gagal login
            return render_template('login.html', error='Username atau password salah')

    # GET request, tidak kirim error
    return render_template('login.html')


# Logout
@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))



# 1. Home / Dashboard
@app.route('/')
@login_required
def index():
    conn = get_db_connection()

    # Ambil tahun ajaran
    tahun_ajaran_row = conn.execute("SELECT value FROM settings WHERE key='tahun_ajaran'").fetchone()
    tahun_ajaran = tahun_ajaran_row['value'] if tahun_ajaran_row else '2025/2026'

    # Jumlah siswa, kelas, mapel
    jumlah_siswa = conn.execute("SELECT COUNT(*) as total FROM siswa").fetchone()['total']
    jumlah_kelas = conn.execute("SELECT COUNT(DISTINCT kelas) as total FROM siswa").fetchone()['total']
    jumlah_mapel = conn.execute("SELECT COUNT(*) as total FROM mapel").fetchone()['total']

    # Semester
    now = datetime.now()
    bulan_sekarang = int(now.strftime('%m'))
    semester = int(request.args.get('semester', 1 if bulan_sekarang >= 7 else 2))
    bulan_range = ['07','08','09','10','11','12'] if semester == 1 else ['01','02','03','04','05','06']

    # =============================
    # RATA-RATA KEHADIRAN SISWA
    # =============================
    minggu_rows = conn.execute(f"""
        SELECT DISTINCT strftime('%W', tanggal) as minggu
        FROM presensi
        WHERE tahun_ajaran=? AND strftime('%m', tanggal) IN ({','.join(['?']*len(bulan_range))})
    """, [tahun_ajaran] + bulan_range).fetchall()
    total_minggu = len(minggu_rows) or 1

    siswa_rows = conn.execute("SELECT id_siswa FROM siswa").fetchall()
    
    total_scan = len(siswa_rows) * total_minggu
    total_hadir = 0

    for s in siswa_rows:
        id_siswa = s['id_siswa']
        minggu_unik = conn.execute(f"""
            SELECT COUNT(DISTINCT strftime('%W', tanggal)) as total
            FROM presensi
            WHERE id_siswa=? AND tahun_ajaran=? 
              AND strftime('%m', tanggal) IN ({','.join(['?']*len(bulan_range))})
              AND keterangan = '✅'
        """, [id_siswa, tahun_ajaran] + bulan_range).fetchone()['total']

        total_hadir += minggu_unik


    rata_hadir = round((total_hadir / total_scan) * 100, 2) if total_scan > 0 else 0

    # ========================
    # GRAFIK KETIDAKHADIRAN
    # ========================
    bulan_nama = {
        '07': 'Juli', '08': 'Agustus', '09': 'September', '10': 'Oktober',
        '11': 'November', '12': 'Desember', '01': 'Januari', '02': 'Februari',
        '03': 'Maret', '04': 'April', '05': 'Mei', '06': 'Juni'
    }

    bulan_labels = [bulan_nama[b] for b in bulan_range]
    izin_data, sakit_data, alpa_data = [], [], []

    for b in bulan_range:
        izin = conn.execute("""
            SELECT COUNT(*) as total FROM presensi
            WHERE tahun_ajaran=? AND strftime('%m', tanggal)=? AND keterangan='i'
        """, (tahun_ajaran, b)).fetchone()['total']
        sakit = conn.execute("""
            SELECT COUNT(*) as total FROM presensi
            WHERE tahun_ajaran=? AND strftime('%m', tanggal)=? AND keterangan='s'
        """, (tahun_ajaran, b)).fetchone()['total']
        alpa = conn.execute("""
            SELECT COUNT(*) as total FROM presensi
            WHERE tahun_ajaran=? AND strftime('%m', tanggal)=? AND keterangan='a'
        """, (tahun_ajaran, b)).fetchone()['total']
        izin_data.append(izin)
        sakit_data.append(sakit)
        alpa_data.append(alpa)

    # ============================
    # GRAFIK RATA-RATA NILAI PER KELAS
    # ============================

    def clean_float_list(rows, key):
        def safe_float(val):
            try:
                return float(str(val).replace(',', '.').strip())
            except:
                return None
        return [v for v in [safe_float(r[key]) for r in rows] if v is not None]

    kelas_rows = conn.execute("SELECT DISTINCT kelas FROM siswa ORDER BY kelas").fetchall()
    kelas_labels = [k['kelas'] for k in kelas_rows]

    nilai_harian_data = []
    nilai_sumatif_data = []
    nilai_pts_data = []
    nilai_pas_data = []

    for kelas in kelas_labels:
        siswa_ids = conn.execute("SELECT id_siswa FROM siswa WHERE kelas=?", (kelas,)).fetchall()
        siswa_ids = [str(s['id_siswa']) for s in siswa_ids]
        if not siswa_ids:
            nilai_harian_data.append(0)
            nilai_sumatif_data.append(0)
            nilai_pts_data.append(0)
            nilai_pas_data.append(0)
            continue

        placeholders = ','.join(['?'] * len(siswa_ids))

    
        # Harian dari tabel baru
        harian_rows = conn.execute(f"""
            SELECT nilai FROM nilai_harian_mingguan
            WHERE id_siswa IN ({placeholders}) AND semester=? AND tahun_ajaran=?
        """, siswa_ids + [semester, tahun_ajaran]).fetchall()
        nilai_harian = clean_float_list(harian_rows, 'nilai')
        nilai_harian_data.append(round(sum(nilai_harian)/len(nilai_harian), 2) if nilai_harian else 0)



        # Sumatif
        sumatif_rows = conn.execute(f"""
            SELECT nilai_sumatif FROM nilai
            WHERE id_siswa IN ({placeholders}) AND semester=? AND tahun_ajaran=? AND nilai_sumatif IS NOT NULL
        """, siswa_ids + [semester, tahun_ajaran]).fetchall()
        nilai_sumatif = clean_float_list(sumatif_rows, 'nilai_sumatif')
        nilai_sumatif_data.append(round(sum(nilai_sumatif)/len(nilai_sumatif), 2) if nilai_sumatif else 0)

        # PTS
        pts_rows = conn.execute(f"""
            SELECT nilai_pts FROM nilai
            WHERE id_siswa IN ({placeholders}) AND semester=? AND tahun_ajaran=? AND nilai_pts IS NOT NULL
        """, siswa_ids + [semester, tahun_ajaran]).fetchall()
        nilai_pts = clean_float_list(pts_rows, 'nilai_pts')
        nilai_pts_data.append(round(sum(nilai_pts)/len(nilai_pts), 2) if nilai_pts else 0)

        # PAS
        pas_rows = conn.execute(f"""
            SELECT nilai_pas FROM nilai
            WHERE id_siswa IN ({placeholders}) AND semester=? AND tahun_ajaran=? AND nilai_pas IS NOT NULL
        """, siswa_ids + [semester, tahun_ajaran]).fetchall()
        nilai_pas = clean_float_list(pas_rows, 'nilai_pas')
        nilai_pas_data.append(round(sum(nilai_pas)/len(nilai_pas), 2) if nilai_pas else 0)

    conn.close()

    return render_template('index.html',
                           jumlah_siswa=jumlah_siswa,
                           jumlah_kelas=jumlah_kelas,
                           jumlah_mapel=jumlah_mapel,
                           rata_hadir=rata_hadir,
                           bulan_labels=bulan_labels,
                           izin_data=izin_data,
                           sakit_data=sakit_data,
                           alpa_data=alpa_data,
                           kelas_labels=kelas_labels,
                           nilai_harian_data=nilai_harian_data,
                           nilai_sumatif_data=nilai_sumatif_data,
                           nilai_pts_data=nilai_pts_data,
                           nilai_pas_data=nilai_pas_data,
                           semester=semester,
                           tahun=tahun_ajaran)



@app.route('/export_ketidakhadiran', methods=['POST'])
@login_required
def export_ketidakhadiran():
    conn = get_db_connection()
    tahun_ajaran_row = conn.execute("SELECT value FROM settings WHERE key='tahun_ajaran'").fetchone()
    tahun_ajaran = tahun_ajaran_row['value'] if tahun_ajaran_row else '2025/2026'

    # Ambil semua siswa
    siswa = conn.execute("SELECT id_siswa, nama, kelas FROM siswa").fetchall()

    # Ambil semua tanggal presensi semester berjalan
    presensi = conn.execute("SELECT DISTINCT tanggal FROM presensi WHERE tahun_ajaran=? ORDER BY tanggal", (tahun_ajaran,)).fetchall()
    semua_tanggal = [p['tanggal'] for p in presensi]

    # Hitung ketidakhadiran
    data = []
    for s in siswa:
        hadir_tanggal = conn.execute("SELECT tanggal FROM presensi WHERE id_siswa=? AND tahun_ajaran=?", (s['id_siswa'], tahun_ajaran)).fetchall()
        tanggal_hadir = set([h['tanggal'] for h in hadir_tanggal])
        tidak_hadir = len(set(semua_tanggal) - tanggal_hadir)
        data.append({
            'ID Siswa': s['id_siswa'],
            'Nama': s['nama'],
            'Kelas': s['kelas'],
            'Jumlah Tidak Hadir': tidak_hadir
        })

    conn.close()

    # Export ke Excel
    df = pd.DataFrame(data)
    file_path = 'ketidakhadiran_siswa.xlsx'
    df.to_excel(file_path, index=False)

    return send_file(file_path, as_attachment=True)

# 2. Tambah siswa
@app.route('/register')
@login_required
def register():
    conn = get_db_connection()
    tahun_ajaran_row = conn.execute("SELECT value FROM settings WHERE key='tahun_ajaran'").fetchone()
    tahun_ajaran = tahun_ajaran_row['value'] if tahun_ajaran_row else '2025/2026'
    return render_template('register.html', tahun=tahun_ajaran)

@app.route('/register', methods=['POST'])
@login_required
def register_post():
    data = request.get_json()
    id_siswa = data['id_siswa']
    nama = data['nama']
    nama_panggilan = data.get('nama_panggilan', '')
    kelas = data['kelas']
    image_data = data.get('image')

    filepath = None
    face_encoding_blob = None

    if image_data:
        image_data = image_data.replace('data:image/jpeg;base64,', '')
        image_bytes = base64.b64decode(image_data)

        # Simpan foto siswa
        filename = f"{id_siswa}_{nama}.jpg"
        filepath = os.path.join('static', 'faces', filename)
        with open(filepath, 'wb') as f:
            f.write(image_bytes)

        # Deteksi dan hitung face encoding
        try:
            np_image = np.frombuffer(image_bytes, np.uint8)
            img = cv2.imdecode(np_image, cv2.IMREAD_COLOR)
            rgb_img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
            face_locations = face_recognition.face_locations(rgb_img)

            if face_locations:
                encoding = face_recognition.face_encodings(rgb_img, face_locations)[0]
                face_encoding_blob = encoding.tobytes()
            else:
                return jsonify({'message': '❌ Wajah tidak terdeteksi. Coba ulangi.'})
        except Exception as e:
            print("Error encoding:", e)
            return jsonify({'message': '❌ Gagal memproses foto.'})

    # Simpan ke database
    conn = get_db_connection()
    conn.execute("""
        INSERT INTO siswa (id_siswa, nama, nama_panggilan, kelas, foto_path, face_encoding)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (id_siswa, nama, nama_panggilan, kelas, filepath, face_encoding_blob))
    conn.commit()
    conn.close()

    return jsonify({'message': '✅ Data siswa berhasil disimpan!'})



# 3. Daftar siswa
@app.route('/siswa')
@login_required
def daftar_siswa():
    conn = get_db_connection()
    tahun_ajaran_row = conn.execute("SELECT value FROM settings WHERE key='tahun_ajaran'").fetchone()
    tahun_ajaran = tahun_ajaran_row['value'] if tahun_ajaran_row else '2025/2026'

    # Ambil daftar kelas unik
    kelas_list = [row['kelas'] for row in conn.execute("SELECT DISTINCT kelas FROM siswa ORDER BY kelas ASC").fetchall()]
    selected_kelas = request.args.get('kelas', kelas_list[0] if kelas_list else '')

    # Ambil siswa berdasarkan kelas yang dipilih
    siswa = conn.execute("SELECT * FROM siswa WHERE kelas=?", (selected_kelas,)).fetchall() if selected_kelas else []

    conn.close()
    return render_template('daftar_siswa.html', 
                           siswa=siswa, 
                           kelas_list=kelas_list,
                           selected_kelas=selected_kelas,
                           tahun=tahun_ajaran)


@app.route('/edit_siswa/<id_siswa>', methods=['GET', 'POST'])
@login_required
def edit_siswa(id_siswa):
    conn = get_db_connection()
    tahun_ajaran_row = conn.execute("SELECT value FROM settings WHERE key='tahun_ajaran'").fetchone()
    tahun_ajaran = tahun_ajaran_row['value'] if tahun_ajaran_row else '2025/2026'
    siswa = conn.execute('SELECT * FROM siswa WHERE id_siswa = ?', (id_siswa,)).fetchone()

    if request.method == 'POST':
        data = request.get_json()
        nama = data['nama']
        kelas = data['kelas']
        nama_panggilan = data['nama_panggilan']
        image_data = data.get('image', None)

        foto_path = siswa['foto_path']

        # Jika ada foto baru, proses dan simpan
        if image_data:
            image_data = image_data.replace('data:image/jpeg;base64,', '')
            image_bytes = base64.b64decode(image_data)
            nparr = np.frombuffer(image_bytes, np.uint8)
            img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

            rgb_img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
            face_locations = face_recognition.face_locations(rgb_img)
            if not face_locations:
                return jsonify({'success': False, 'message': '❌ Wajah tidak terdeteksi. Silakan ulangi pengambilan foto.'})

            filename = f"{id_siswa}_{nama}.jpg"
            filepath = os.path.join('static', 'faces', filename)  # relatif
            with open(filepath, 'wb') as f:
                f.write(image_bytes)

            foto_path = filepath

        conn.execute(
            "UPDATE siswa SET nama=?, kelas=?, nama_panggilan=?, foto_path=? WHERE id_siswa=?",
            (nama, kelas, nama_panggilan, foto_path, id_siswa)
        )
        conn.commit()
        conn.close()
        return jsonify({'success': True, 'message': '✅ Data siswa berhasil diperbarui.'})

    conn.close()
    return render_template('edit_siswa.html', siswa=siswa, tahun=tahun_ajaran)


@app.route('/hapus_siswa/<id_siswa>', methods=['POST'])
@login_required
def hapus_siswa(id_siswa):
    conn = get_db_connection()
    siswa = conn.execute('SELECT * FROM siswa WHERE id_siswa = ?', (id_siswa,)).fetchone()
    if siswa:
        # Hapus foto siswa kalau ada
        if siswa['foto_path'] and os.path.exists(siswa['foto_path']):
            os.remove(siswa['foto_path'])

        # Hapus data terkait dari tabel lain
        conn.execute('DELETE FROM presensi WHERE id_siswa = ?', (id_siswa,))
        conn.execute('DELETE FROM nilai WHERE id_siswa = ?', (id_siswa,))
        conn.execute('DELETE FROM nilai_harian_mingguan WHERE id_siswa = ?', (id_siswa,))
        conn.execute('DELETE FROM siswa WHERE id_siswa = ?', (id_siswa,))

        conn.commit()
    
    conn.close()
    flash('🗑️ Siswa dan semua datanya berhasil dihapus.', 'success')
    return redirect(url_for('daftar_siswa'))



@app.route('/export_rekap_mingguan', methods=['POST'])
@login_required
def export_rekap_mingguan():
    from datetime import datetime
    import pandas as pd

    kelas = request.form['kelas']
    semester = int(request.form['semester'])
    conn = get_db_connection()

    # Ambil tahun ajaran aktif
    tahun_ajaran_row = conn.execute("SELECT value FROM settings WHERE key='tahun_ajaran'").fetchone()
    tahun_ajaran = tahun_ajaran_row['value'] if tahun_ajaran_row else '2025/2026'

    # Tentukan range bulan berdasarkan semester
    bulan_range = ['07','08','09','10','11','12'] if semester == 1 else ['01','02','03','04','05','06']

    # Ambil daftar siswa berdasarkan kelas
    siswa_list = conn.execute(
        "SELECT id_siswa, nama FROM siswa WHERE kelas=? ORDER BY nama", (kelas,)
    ).fetchall()

    # Ambil data presensi semester ini
    query = f"""
        SELECT id_siswa, tanggal FROM presensi 
        WHERE kelas=? AND tahun_ajaran=? AND strftime('%m', tanggal) IN ({','.join('?' * len(bulan_range))})
    """
    presensi = conn.execute(query, tuple([kelas, tahun_ajaran] + bulan_range)).fetchall()
    conn.close()

    # Siapkan data kosong
    data_export = []
    for siswa in siswa_list:
        row = {'Nama': siswa['nama']}
        for bulan in bulan_range:
            for minggu in ['1','2','3','4','5']:
                row[f"{bulan}-{minggu}"] = ''
        data_export.append(row)

    # Tandai presensi ✅
    for p in presensi:
        try:
            tgl = datetime.strptime(p['tanggal'], "%Y-%m-%d")
            bulan = tgl.strftime('%m')
            minggu = (tgl.day - 1) // 7 + 1
            if minggu > 5:
                minggu = 5

            # Cari nama siswa berdasarkan id_siswa
            match_nama = next((s['nama'] for s in siswa_list if s['id_siswa'] == p['id_siswa']), None)
            if not match_nama:
                continue

            for row in data_export:
                if row['Nama'] == match_nama:
                    row[f"{bulan}-{minggu}"] = '✅'

        except Exception as e:
            print("❌ Error saat memproses presensi:", p, e)

    # Export ke Excel
    df = pd.DataFrame(data_export)
    filename = f"rekap_mingguan_{kelas}_semester{semester}.xlsx"
    df.to_excel(filename, index=False)
    return send_file(filename, as_attachment=True)


# 4. Scan presensi
@app.route('/scan')
@login_required
def scan():
    conn = get_db_connection()
    tahun_ajaran_row = conn.execute("SELECT value FROM settings WHERE key='tahun_ajaran'").fetchone()
    tahun_ajaran = tahun_ajaran_row['value'] if tahun_ajaran_row else '2025/2026'
    return render_template('scan.html', tahun=tahun_ajaran)

@app.route('/scan/process', methods=['POST'])
def scan_process():
    data = request.get_json()
    image_data = data['image']
    image_data = image_data.replace('data:image/jpeg;base64,', '')
    image_bytes = base64.b64decode(image_data)

    nparr = np.frombuffer(image_bytes, np.uint8)
    frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

    known_encodings, known_names = load_known_faces()
    recognized = recognize_from_frame(frame, known_encodings, known_names)

    now = datetime.now()
    tanggal = now.strftime('%Y-%m-%d')
    jam = now.strftime('%H:%M:%S')

    conn = get_db_connection()
    tahun_ajaran = conn.execute("SELECT value FROM settings WHERE key='tahun_ajaran'").fetchone()
    tahun = tahun_ajaran['value'] if tahun_ajaran else '2025/2026'

    if recognized:
        nama = recognized
        siswa = conn.execute("SELECT id_siswa, kelas, nama_panggilan FROM siswa WHERE nama=?", (nama,)).fetchone()
        if siswa:
            id_siswa = siswa['id_siswa']
            kelas = siswa['kelas']
            nama_panggilan = siswa['nama_panggilan']
            existing = conn.execute("SELECT * FROM presensi WHERE id_siswa=? AND tanggal=?", (id_siswa, tanggal)).fetchone()
            if not existing:
                conn.execute("""
                    INSERT INTO presensi (id_siswa, nama, kelas, tanggal, jam, keterangan, tahun_ajaran) 
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """, (id_siswa, nama, kelas, tanggal, jam, '✅', tahun))

                conn.commit()
        conn.close()
        return jsonify({'status': 'success', 'nama': nama, 'nama_panggilan': nama_panggilan})
    else:
        conn.close()
        return jsonify({'status': 'fail'})


@app.route('/export', methods=['POST'])
@login_required
def export_excel():
    kelas = request.form['kelas']
    bulan = request.form['bulan']
    conn = get_db_connection()
    tahun_ajaran = conn.execute("SELECT value FROM settings WHERE key='tahun_ajaran'").fetchone()
    tahun = tahun_ajaran['value'] if tahun_ajaran else '2025/2026'

    presensi = conn.execute("""
        SELECT * FROM presensi 
        WHERE kelas=? AND strftime('%m', tanggal)=? AND tahun_ajaran=?
    """, (kelas, bulan.zfill(2), tahun)).fetchall()
    conn.close()

    df = pd.DataFrame(presensi)
    file_path = f"rekap_{kelas}_{bulan}.xlsx"
    df.to_excel(file_path, index=False)

    return send_file(file_path, as_attachment=True)


@app.route('/rekap_mingguan', methods=['GET', 'POST'])
@login_required
def rekap_mingguan():
    conn = get_db_connection()
    
    # Ambil daftar kelas dan tahun ajaran
    kelas_list = [row['kelas'] for row in conn.execute(
        "SELECT DISTINCT kelas FROM siswa ORDER BY kelas ASC").fetchall()]
    tahun_ajaran_row = conn.execute(
        "SELECT value FROM settings WHERE key='tahun_ajaran'").fetchone()
    tahun_ajaran = tahun_ajaran_row['value'] if tahun_ajaran_row else '2025/2026'

    # Ambil data dari form (jika POST)
    selected_kelas = request.form.get('kelas') if request.method == 'POST' else (kelas_list[0] if kelas_list else '')
    selected_semester = int(request.form.get('semester', 1))

    # Tentukan bulan berdasarkan semester
    bulan_range = ['07', '08', '09', '10', '11', '12'] if selected_semester == 1 else ['01', '02', '03', '04', '05', '06']
    bulan_nama = {
        '01': 'Januari', '02': 'Februari', '03': 'Maret', '04': 'April',
        '05': 'Mei', '06': 'Juni', '07': 'Juli', '08': 'Agustus',
        '09': 'September', '10': 'Oktober', '11': 'November', '12': 'Desember'
    }

    # Ambil siswa dalam kelas
    siswa_list = conn.execute(
        "SELECT id_siswa, nama FROM siswa WHERE kelas=? ORDER BY nama", 
        (selected_kelas,)
    ).fetchall()

    # Ambil presensi siswa
    query = f"""
        SELECT id_siswa, tanggal, keterangan FROM presensi
        WHERE kelas=? AND tahun_ajaran=? AND strftime('%m', tanggal) IN ({','.join(['?'] * len(bulan_range))})
    """
    presensi = conn.execute(query, (selected_kelas, tahun_ajaran, *bulan_range)).fetchall()
    conn.close()

    # Inisialisasi struktur data presensi
    data_presensi = {
        s['id_siswa']: {bulan: {str(m): '' for m in range(1, 6)} for bulan in bulan_range}
        for s in siswa_list
    }

    # Isi presensi ke minggu yang tepat
    for p in presensi:
        tgl = datetime.strptime(p['tanggal'], "%Y-%m-%d")
        bulan = tgl.strftime('%m')
        minggu = get_week_of_month(tgl)

        if p['id_siswa'] in data_presensi and bulan in data_presensi[p['id_siswa']]:
            data_presensi[p['id_siswa']][bulan][str(minggu)] = p['keterangan']

    return render_template(
        'rekap_mingguan.html',
        siswa_list=siswa_list,
        data_presensi=data_presensi,
        bulan_range=bulan_range,
        bulan_nama=bulan_nama,
        kelas_list=kelas_list,
        selected_kelas=selected_kelas,
        selected_semester=selected_semester,
        tahun=tahun_ajaran,
        enumerate=enumerate,
        range=range
    )


@app.route('/mapel')
@login_required
def daftar_mapel():
    conn = get_db_connection()
    mapel = conn.execute("SELECT * FROM mapel ORDER BY nama").fetchall()
    conn.close()
    return render_template('mapel/daftar_mapel.html', mapel=mapel)

@app.route('/mapel/tambah', methods=['POST'])
@login_required
def tambah_mapel():
    nama = request.form['nama'].strip()
    if not nama:
        flash("Nama mapel tidak boleh kosong.", "error")
        return redirect(url_for('daftar_mapel'))

    conn = get_db_connection()

    last = conn.execute("SELECT kode FROM mapel ORDER BY id DESC LIMIT 1").fetchone()
    if last and last['kode']:
        last_num = int(last['kode'].replace('MP', ''))
        next_kode = f"MP{last_num + 1:03d}"
    else:
        next_kode = "MP001"

    conn.execute("INSERT INTO mapel (kode, nama) VALUES (?, ?)", (next_kode, nama))
    conn.commit()
    conn.close()

    flash(f"✅ Mapel '{nama}' berhasil ditambahkan dengan kode {next_kode}.", "success")
    return redirect(url_for('daftar_mapel'))


@app.route('/mapel/hapus/<int:id>', methods=['POST'])
@login_required
def hapus_mapel(id):
    conn = get_db_connection()
    conn.execute("DELETE FROM mapel WHERE id=?", (id,))
    conn.commit()
    conn.close()
    flash("🗑️ Mapel berhasil dihapus.", "success")
    return redirect(url_for('daftar_mapel'))


@app.route('/nilai')
@login_required
def halaman_nilai():
    conn = get_db_connection()
    kelas_list = [row['kelas'] for row in conn.execute(
        "SELECT DISTINCT kelas FROM siswa ORDER BY kelas").fetchall()]
    mapel_list = conn.execute("SELECT * FROM mapel ORDER BY nama").fetchall()

    selected_kelas = request.args.get('kelas') or (kelas_list[0] if kelas_list else '')
    selected_mapel = int(request.args.get('mapel') or (mapel_list[0]['id'] if mapel_list else 0))
    selected_jenis = request.args.get('jenis', 'harian')
    selected_bulan = request.args.get('bulan', datetime.now().strftime('%m'))
    selected_semester = int(request.args.get('semester', 1))

    tahun_ajaran = '2025/2026'
    siswa_list = conn.execute(
        "SELECT id_siswa, nama FROM siswa WHERE kelas=? ORDER BY nama",
        (selected_kelas,)
    ).fetchall()

    nilai_map = {}

    for siswa in siswa_list:
        id_siswa = siswa['id_siswa']

        if selected_jenis == 'harian':
            mingguan = conn.execute("""
                SELECT minggu_ke, nilai FROM nilai_harian_mingguan
                WHERE id_siswa=? AND kode_mapel=? AND bulan=? AND semester=? AND tahun_ajaran=?
            """, (id_siswa, selected_mapel, selected_bulan, selected_semester, tahun_ajaran)).fetchall()

            nilai_mingguan = {row['minggu_ke']: row['nilai'] for row in mingguan}
            nilai_map[id_siswa] = nilai_mingguan

        elif selected_jenis == 'sumatif':
            row = conn.execute("""
                SELECT nilai_sumatif FROM nilai
                WHERE id_siswa=? AND kode_mapel=? AND bulan=? AND semester=? AND tahun_ajaran=?
            """, (id_siswa, selected_mapel, selected_bulan, selected_semester, tahun_ajaran)).fetchone()
            nilai_map[id_siswa] = {
                'nilai_sumatif': row['nilai_sumatif'] if row else None
            }

        else:  # PTS / PAS
            row = conn.execute("""
                SELECT nilai_pts, nilai_pas FROM nilai
                WHERE id_siswa=? AND kode_mapel=? AND semester=? AND tahun_ajaran=? AND bulan IS NULL
            """, (id_siswa, selected_mapel, selected_semester, tahun_ajaran)).fetchone()
            nilai_map[id_siswa] = row if row else {}

    bulan_nama = {
        '07': 'Juli', '08': 'Agustus', '09': 'September', '10': 'Oktober', '11': 'November', '12': 'Desember',
        '01': 'Januari', '02': 'Februari', '03': 'Maret', '04': 'April', '05': 'Mei', '06': 'Juni'
    }

    conn.close()

    return render_template('nilai/daftar_nilai.html',
                           kelas_list=kelas_list,
                           mapel_list=mapel_list,
                           selected_kelas=selected_kelas,
                           selected_mapel=selected_mapel,
                           selected_jenis=selected_jenis,
                           selected_bulan=selected_bulan,
                           selected_semester=selected_semester,
                           siswa_list=siswa_list,
                           nilai_map=nilai_map,
                           bulan_nama=bulan_nama)


@app.route('/nilai/update', methods=['POST'])
@login_required
def update_nilai():
    conn = get_db_connection()
    data = request.get_json()

    id_siswa = int(data['id_siswa'])
    kode_mapel = int(data['kode_mapel'])
    tahun_ajaran = '2025/2026'
    semester = int(data.get('semester', 1))
    bulan = data.get('bulan')

    # === Nilai Harian Mingguan ===
    if data.get('kolom') == 'mingguan':
        minggu_ke = int(data['minggu_ke'])
        nilai = data['nilai']

        existing = conn.execute("""
            SELECT * FROM nilai_harian_mingguan
            WHERE id_siswa=? AND kode_mapel=? AND bulan=? AND minggu_ke=? 
            AND semester=? AND tahun_ajaran=?
        """, (id_siswa, kode_mapel, bulan, minggu_ke, semester, tahun_ajaran)).fetchone()

        if existing:
            conn.execute("""
                UPDATE nilai_harian_mingguan
                SET nilai=?, updated_at=datetime('now')
                WHERE id_siswa=? AND kode_mapel=? AND bulan=? AND minggu_ke=? 
                AND semester=? AND tahun_ajaran=?
            """, (nilai, id_siswa, kode_mapel, bulan, minggu_ke, semester, tahun_ajaran))
        else:
            conn.execute("""
                INSERT INTO nilai_harian_mingguan 
                (id_siswa, kode_mapel, bulan, minggu_ke, nilai, semester, tahun_ajaran, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'))
            """, (id_siswa, kode_mapel, bulan, minggu_ke, nilai, semester, tahun_ajaran))

        conn.commit()
        conn.close()
        return {'success': True}

    # === Nilai Sumatif Harian (pakai bulan) ===
    if 'nilai_sumatif' in data:
        nilai_baru = data['nilai_sumatif']

        existing = conn.execute("""
            SELECT * FROM nilai
            WHERE id_siswa=? AND kode_mapel=? AND bulan=? AND semester=? AND tahun_ajaran=?
        """, (id_siswa, kode_mapel, bulan, semester, tahun_ajaran)).fetchone()

        if existing:
            conn.execute("""
                UPDATE nilai
                SET nilai_sumatif=?, updated_at=datetime('now')
                WHERE id_siswa=? AND kode_mapel=? AND bulan=? AND semester=? AND tahun_ajaran=?
            """, (nilai_baru, id_siswa, kode_mapel, bulan, semester, tahun_ajaran))
        else:
            conn.execute("""
                INSERT INTO nilai (id_siswa, kode_mapel, bulan, nilai_sumatif, semester, tahun_ajaran, created_at)
                VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
            """, (id_siswa, kode_mapel, bulan, nilai_baru, semester, tahun_ajaran))

        conn.commit()
        conn.close()
        return {'success': True}

    # === PTS & PAS (tanpa bulan) ===
    for k in ['nilai_pts', 'nilai_pas']:
        if k in data:
            nilai_baru = data[k]
            existing = conn.execute("""
                SELECT * FROM nilai
                WHERE id_siswa=? AND kode_mapel=? AND semester=? AND tahun_ajaran=? AND bulan IS NULL
            """, (id_siswa, kode_mapel, semester, tahun_ajaran)).fetchone()

            if existing:
                conn.execute(f"""
                    UPDATE nilai
                    SET {k}=?, updated_at=datetime('now')
                    WHERE id_siswa=? AND kode_mapel=? AND semester=? AND tahun_ajaran=? AND bulan IS NULL
                """, (nilai_baru, id_siswa, kode_mapel, semester, tahun_ajaran))
            else:
                conn.execute(f"""
                    INSERT INTO nilai (id_siswa, kode_mapel, {k}, semester, tahun_ajaran, created_at)
                    VALUES (?, ?, ?, ?, ?, datetime('now'))
                """, (id_siswa, kode_mapel, nilai_baru, semester, tahun_ajaran))

            conn.commit()
            conn.close()
            return {'success': True}

    conn.close()
    return {'success': False}



@app.route('/rekap_nilai')
@login_required
def rekap_nilai():
    conn = get_db_connection()

    # Daftar kelas
    kelas_list = [row['kelas'] for row in conn.execute(
        "SELECT DISTINCT kelas FROM siswa ORDER BY kelas"
    ).fetchall()]
    selected_kelas = request.args.get('kelas') or (kelas_list[0] if kelas_list else '')
    selected_semester = int(request.args.get('semester', 1))
    tahun_ajaran = '2025/2026'

    # Semua siswa di kelas
    siswa_list = conn.execute(
        "SELECT id_siswa, nama FROM siswa WHERE kelas=? ORDER BY nama",
        (selected_kelas,)
    ).fetchall()

    hasil_nilai = []
    for siswa in siswa_list:
        id_siswa = siswa['id_siswa']

        # ===== Nilai harian dari tabel nilai_harian_mingguan =====
        nilai_harian_row = conn.execute("""
            SELECT AVG(nilai) as rata
            FROM nilai_harian_mingguan
            WHERE id_siswa=? AND semester=? AND tahun_ajaran=?
        """, (id_siswa, selected_semester, tahun_ajaran)).fetchone()
        avg_harian = round(nilai_harian_row['rata'], 2) if nilai_harian_row and nilai_harian_row['rata'] is not None else '-'

        # ===== Nilai sumatif harian (rata-rata semua bulan) =====
        sumatif_rows = conn.execute("""
            SELECT nilai_sumatif
            FROM nilai
            WHERE id_siswa=? AND semester=? AND tahun_ajaran=? AND bulan IS NOT NULL
        """, (id_siswa, selected_semester, tahun_ajaran)).fetchall()

        sumatif_list = [float(row['nilai_sumatif']) for row in sumatif_rows if row['nilai_sumatif'] is not None]
        avg_sumatif = round(sum(sumatif_list) / len(sumatif_list), 2) if sumatif_list else '-'

        # ===== PTS & PAS (tanpa bulan) =====
        pts_pas_row = conn.execute("""
            SELECT nilai_pts, nilai_pas
            FROM nilai
            WHERE id_siswa=? AND semester=? AND tahun_ajaran=? AND bulan IS NULL
            LIMIT 1
        """, (id_siswa, selected_semester, tahun_ajaran)).fetchone()

        pts = pts_pas_row['nilai_pts'] if pts_pas_row and pts_pas_row['nilai_pts'] is not None else '-'
        pas = pts_pas_row['nilai_pas'] if pts_pas_row and pts_pas_row['nilai_pas'] is not None else '-'

        hasil_nilai.append({
            'nama': siswa['nama'],
            'nilai_harian': avg_harian,
            'nilai_sumatif': avg_sumatif,
            'pts': pts,
            'pas': pas
        })

    conn.close()

    return render_template('nilai/rekap_nilai.html',
                           kelas_list=kelas_list,
                           selected_kelas=selected_kelas,
                           selected_semester=selected_semester,
                           hasil_nilai=hasil_nilai)



# -------------------------
# Route laporan (preview)
# -------------------------
@app.route('/laporan', methods=['GET', 'POST'])
@login_required
def laporan():
    conn = get_db_connection()

    # daftar kelas & mapel
    kelas_list = [r['kelas'] for r in conn.execute("SELECT DISTINCT kelas FROM siswa ORDER BY kelas").fetchall()]
    mapel_rows = conn.execute("SELECT * FROM mapel ORDER BY nama").fetchall()
    mapel_list = mapel_rows

    # tahun ajaran
    tahun_row = conn.execute("SELECT value FROM settings WHERE key='tahun_ajaran'").fetchone()
    tahun_ajaran = tahun_row['value'] if tahun_row else '2025/2026'

    # Read filters (support GET & POST)
    periode_type = request.values.get('periode_type', 'bulan')
    periode_value = request.values.get('periode_value', datetime.now().strftime('%m'))
    jenis_laporan = request.values.get('jenis', 'presensi')
    kelas = request.values.get('kelas', kelas_list[0] if kelas_list else '')
    mapel = request.values.get('mapel', None)
    # default mapel if not provided
    if mapel is None and mapel_list:
        mapel = mapel_list[0]['id']
    try:
        mapel = int(mapel) if mapel is not None else None
    except:
        mapel = None

    # Preview: kita tampilkan preview sesuai filter (always show preview with defaults)
    preview = None
    try:
        if jenis_laporan == 'presensi':
            preview = build_presensi_preview(conn, tahun_ajaran, periode_type, periode_value, kelas)
        elif jenis_laporan == 'nilai':
            preview = build_nilai_preview(conn, tahun_ajaran, periode_type, periode_value, kelas, mapel)
        else:
            preview = build_nilai_sikap_preview(conn, tahun_ajaran, periode_type, periode_value, kelas)
    except Exception as e:
        # jangan crash app jika preview gagal; tampilkan None
        print("Error build preview:", e)
        preview = None

    conn.close()

    return render_template('laporan.html',
                           kelas_list=kelas_list,
                           mapel_list=mapel_list,
                           tahun_ajaran=tahun_ajaran,
                           periode_type=periode_type,
                           periode_value=periode_value,
                           kelas=kelas,
                           jenis_laporan=jenis_laporan,
                           mapel=mapel,
                           preview=preview,
                           bulan_nama=BULAN_NAMA)

# -------------------------
# Helper: presensi preview
# -------------------------
def build_presensi_preview(conn, tahun_ajaran, periode_type, periode_value, kelas):
    result = {}
    siswa = conn.execute("SELECT id_siswa, nama FROM siswa WHERE kelas=? ORDER BY nama", (kelas,)).fetchall()
    siswa_map = {s['id_siswa']: s['nama'] for s in siswa}

    rows = []
    if periode_type == 'bulan':
        bulan = str(periode_value).zfill(2)
        rows = conn.execute("""
            SELECT id_siswa,
                   SUM(CASE WHEN keterangan='✅' THEN 1 ELSE 0 END) as hadir,
                   SUM(CASE WHEN keterangan='i' THEN 1 ELSE 0 END) as izin,
                   SUM(CASE WHEN keterangan='s' THEN 1 ELSE 0 END) as sakit,
                   SUM(CASE WHEN keterangan='a' THEN 1 ELSE 0 END) as alpa
            FROM presensi
            WHERE tahun_ajaran=? AND strftime('%m', tanggal)=? AND kelas=?
            GROUP BY id_siswa
        """, (tahun_ajaran, bulan, kelas)).fetchall()

        rows_map = {r['id_siswa']: r for r in rows}
        data = []
        for s in siswa:
            r = rows_map.get(s['id_siswa'])
            data.append({
                'id_siswa': s['id_siswa'],
                'nama': s['nama'],
                'hadir': (r['hadir'] or 0) if r else 0,
                'izin': (r['izin'] or 0) if r else 0,
                'sakit': (r['sakit'] or 0) if r else 0,
                'alpa': (r['alpa'] or 0) if r else 0
            })

        result['type'] = 'bulan'
        result['label'] = BULAN_NAMA.get(bulan, bulan)
        result['rows'] = data

    else:
        # semester
        sem = int(periode_value) if str(periode_value).isdigit() and int(periode_value) in (1,2) else 1
        bulan_range = ['07','08','09','10','11','12'] if sem == 1 else ['01','02','03','04','05','06']
        placeholders = ','.join(['?'] * len(bulan_range))
        params = [tahun_ajaran] + bulan_range + [kelas]
        rows = conn.execute(f"""
            SELECT id_siswa,
                   SUM(CASE WHEN keterangan='✅' THEN 1 ELSE 0 END) as hadir,
                   SUM(CASE WHEN keterangan='i' THEN 1 ELSE 0 END) as izin,
                   SUM(CASE WHEN keterangan='s' THEN 1 ELSE 0 END) as sakit,
                   SUM(CASE WHEN keterangan='a' THEN 1 ELSE 0 END) as alpa
            FROM presensi
            WHERE tahun_ajaran=? AND strftime('%m', tanggal) IN ({placeholders}) AND kelas=?
            GROUP BY id_siswa
        """, params).fetchall()

        rows_map = {r['id_siswa']: r for r in rows}
        data = []
        for s in siswa:
            r = rows_map.get(s['id_siswa'])
            data.append({
                'id_siswa': s['id_siswa'],
                'nama': s['nama'],
                'hadir': (r['hadir'] or 0) if r else 0,
                'izin': (r['izin'] or 0) if r else 0,
                'sakit': (r['sakit'] or 0) if r else 0,
                'alpa': (r['alpa'] or 0) if r else 0
            })

        result['type'] = 'semester'
        result['label'] = f"Semester {sem}"
        result['rows'] = data

    return result

# -------------------------
# Helper: nilai preview
# -------------------------
def build_nilai_preview(conn, tahun_ajaran, periode_type, periode_value, kelas, mapel):
    """
    Return dict:
      { type, label, rows: [ {id_siswa, nama, harian, sumatif, pts, pas}, ... ] }
    """
    result = {}
    siswa = conn.execute(
        "SELECT id_siswa, nama FROM siswa WHERE kelas=? ORDER BY nama",
        (kelas,)
    ).fetchall()
    rows_data = []

    if periode_type == 'bulan':
        bulan = str(periode_value).zfill(2)
        sem_for_month = month_to_semester(bulan)

        for s in siswa:
            id_s = s['id_siswa']

            # --- Harian: rata-rata mingguan dalam bulan itu ---
            minggu_rows = conn.execute("""
                SELECT minggu_ke, AVG(nilai) as rata_minggu
                FROM nilai_harian_mingguan
                WHERE id_siswa=? AND kode_mapel=? AND bulan=? AND semester=? AND tahun_ajaran=?
                GROUP BY minggu_ke
            """, (id_s, mapel, bulan, sem_for_month, tahun_ajaran)).fetchall()
            minggu_rata = [r['rata_minggu'] for r in minggu_rows if r['rata_minggu'] is not None]
            harian = round(sum(minggu_rata) / len(minggu_rata), 2) if minggu_rata else '-'

            # --- Sumatif (bulan tertentu) ---
            sumatif_row = conn.execute("""
                SELECT nilai_sumatif
                FROM nilai
                WHERE id_siswa=? AND kode_mapel=? AND bulan=? AND semester=? AND tahun_ajaran=?
                LIMIT 1
            """, (id_s, mapel, bulan, sem_for_month, tahun_ajaran)).fetchone()
            sumatif = sumatif_row['nilai_sumatif'] if sumatif_row and sumatif_row['nilai_sumatif'] is not None else '-'

            # --- PTS / PAS tidak ditampilkan untuk per bulan ---
            pts = '-'
            pas = '-'

            rows_data.append({
                'id_siswa': id_s,
                'nama': s['nama'],
                'harian': harian,
                'sumatif': sumatif,
                'pts': pts,
                'pas': pas
            })

        result['label'] = BULAN_NAMA.get(bulan, bulan)

    else:
        sem = int(periode_value) if str(periode_value).isdigit() and int(periode_value) in (1, 2) else 1
        bulan_range = ['07', '08', '09', '10', '11', '12'] if sem == 1 else ['01', '02', '03', '04', '05', '06']

        for s in siswa:
            id_s = s['id_siswa']

            # --- Harian: rata-rata mingguan → bulanan → semester ---
            bulan_rata_list = []
            for b in bulan_range:
                minggu_rows = conn.execute("""
                    SELECT minggu_ke, AVG(nilai) as rata_minggu
                    FROM nilai_harian_mingguan
                    WHERE id_siswa=? AND kode_mapel=? AND bulan=? AND semester=? AND tahun_ajaran=?
                    GROUP BY minggu_ke
                """, (id_s, mapel, b, sem, tahun_ajaran)).fetchall()
                minggu_rata = [r['rata_minggu'] for r in minggu_rows if r['rata_minggu'] is not None]
                if minggu_rata:
                    bulan_rata_list.append(sum(minggu_rata) / len(minggu_rata))
            harian = round(sum(bulan_rata_list) / len(bulan_rata_list), 2) if bulan_rata_list else '-'

            # --- Sumatif: rata-rata semua bulan di semester ---
            params = [id_s, mapel, sem, tahun_ajaran] + bulan_range
            placeholders = ','.join(['?'] * len(bulan_range))
            sumatif_rows = conn.execute(f"""
                SELECT nilai_sumatif
                FROM nilai
                WHERE id_siswa=? AND kode_mapel=? AND semester=? AND tahun_ajaran=? AND bulan IN ({placeholders})
            """, params).fetchall()
            sumatif_list = [float(r['nilai_sumatif']) for r in sumatif_rows if r['nilai_sumatif'] is not None]
            avg_sumatif = round(sum(sumatif_list) / len(sumatif_list), 2) if sumatif_list else '-'

            # --- PTS & PAS (semester level, bulan IS NULL) ---
            pts_row = conn.execute("""
                SELECT nilai_pts, nilai_pas
                FROM nilai
                WHERE id_siswa=? AND kode_mapel=? AND semester=? AND tahun_ajaran=? AND bulan IS NULL
                LIMIT 1
            """, (id_s, mapel, sem, tahun_ajaran)).fetchone()
            pts = pts_row['nilai_pts'] if pts_row and pts_row['nilai_pts'] is not None else '-'
            pas = pts_row['nilai_pas'] if pts_row and pts_row['nilai_pas'] is not None else '-'

            rows_data.append({
                'id_siswa': id_s,
                'nama': s['nama'],
                'harian': harian,
                'sumatif': avg_sumatif,
                'pts': pts,
                'pas': pas
            })

        result['label'] = f"Semester {sem}"

    result['type'] = periode_type
    result['rows'] = rows_data
    return result


# -------------------------
# Helper: nilai_sikap preview
# -------------------------
def build_nilai_sikap_preview(conn, tahun_ajaran, periode_type, periode_value, kelas):
    result = {}
    siswa = conn.execute(
        "SELECT id_siswa, nama FROM siswa WHERE kelas=? ORDER BY nama",
        (kelas,)
    ).fetchall()

    rows_data = []
    if periode_type == 'bulan':
        bulan = periode_value.zfill(2)
        semester = month_to_semester(bulan)
    else:
        semester = int(periode_value)

    for s in siswa:
        nilai_row = conn.execute("""
            SELECT sikap_spiritual, sikap_sosial
            FROM nilai_sikap
            WHERE id_siswa=? AND semester=? AND tahun_ajaran=?
        """, (s['id_siswa'], semester, tahun_ajaran)).fetchone()

        rows_data.append({
            'nama': s['nama'],
            'sikap_spiritual': nilai_row['sikap_spiritual'] if nilai_row else '',
            'sikap_sosial': nilai_row['sikap_sosial'] if nilai_row else ''
        })

    result['type'] = periode_type
    result['label'] = f"Semester {semester}"
    result['rows'] = rows_data
    return result



# -------------------------
# Cetak PDF
# -------------------------
@app.route('/laporan/cetak_pdf', methods=['POST'])
@login_required
def laporan_cetak_pdf():
    conn = get_db_connection()
    tahun_row = conn.execute("SELECT value FROM settings WHERE key='tahun_ajaran'").fetchone()
    tahun_ajaran = tahun_row['value'] if tahun_row else '2025/2026'

    jenis = request.form.get('jenis', 'presensi')
    periode_type = request.form.get('periode_type', 'bulan')
    periode_value = request.form.get('periode_value', datetime.now().strftime('%m'))
    kelas = request.form.get('kelas', '')
    mapel = request.form.get('mapel', None)
    try:
        mapel = int(mapel) if mapel is not None else None
    except:
        mapel = None

    if jenis == 'presensi':
        preview = build_presensi_preview(conn, tahun_ajaran, periode_type, periode_value, kelas)
        title = f"Laporan Presensi - {kelas} - {preview.get('label')}"
    elif jenis == 'nilai':
        preview = build_nilai_preview(conn, tahun_ajaran, periode_type, periode_value, kelas, mapel)
        title = f"Laporan Nilai - {kelas} - {preview.get('label')}"
    else:
        preview = build_nilai_sikap_preview(conn, tahun_ajaran, periode_type, periode_value, kelas)
        title = f"Laporan Nilai Sikap - {kelas} - {preview.get('label')}"


    # Generate PDF
    buffer = BytesIO()
    p = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    margin = 2 * cm
    y = height - margin

    p.setFont("Helvetica-Bold", 14)
    p.drawString(margin, y, title)
    y -= 1 * cm

    p.setFont("Helvetica", 10)

    if jenis == 'presensi':
        # header
        p.drawString(margin, y, "No")
        p.drawString(margin + 2.5 * cm, y, "Nama")
        p.drawString(margin + 10 * cm, y, "Hadir")
        p.drawString(margin + 12 * cm, y, "Izin")
        p.drawString(margin + 14 * cm, y, "Sakit")
        p.drawString(margin + 16 * cm, y, "Alpa")
        y -= 0.6 * cm

        for idx, r in enumerate(preview['rows'], start=1):
            if y < margin + 2 * cm:
                p.showPage()
                y = height - margin
                p.setFont("Helvetica", 10)
            p.drawString(margin, y, str(idx))
            p.drawString(margin + 2.5 * cm, y, r['nama'])
            p.drawString(margin + 10 * cm, y, str(r['hadir']))
            p.drawString(margin + 12 * cm, y, str(r['izin']))
            p.drawString(margin + 14 * cm, y, str(r['sakit']))
            p.drawString(margin + 16 * cm, y, str(r['alpa']))
            y -= 0.5 * cm
    elif jenis == 'nilai':
        # nilai
        p.drawString(margin, y, "No")
        p.drawString(margin + 1.8 * cm, y, "Nama")
        p.drawString(margin + 10 * cm, y, "Harian")
        p.drawString(margin + 12 * cm, y, "Sumatif")
        p.drawString(margin + 14 * cm, y, "PTS")
        p.drawString(margin + 16 * cm, y, "PAS")
        y -= 0.6 * cm

        for idx, r in enumerate(preview['rows'], start=1):
            if y < margin + 2 * cm:
                p.showPage()
                y = height - margin
                p.setFont("Helvetica", 10)
            p.drawString(margin, y, str(idx))
            p.drawString(margin + 1.8 * cm, y, r['nama'])
            p.drawString(margin + 10 * cm, y, str(r['harian']))
            p.drawString(margin + 12 * cm, y, str(r['sumatif']))
            p.drawString(margin + 14 * cm, y, str(r['pts']))
            p.drawString(margin + 16 * cm, y, str(r['pas']))
            y -= 0.5 * cm
    else:
        #nilai_sikap
        p.drawString(margin, y, "No")
        p.drawString(margin + 2 * cm, y, "Nama")
        p.drawString(margin + 10 * cm, y, "Sikap Spiritual")
        p.drawString(margin + 14 * cm, y, "Sikap Sosial")
        y -= 0.6 * cm

        for idx, r in enumerate(preview['rows'], start=1):
            if y < margin + 2 * cm:
                p.showPage()
                y = height - margin
                p.setFont("Helvetica", 10)

            p.drawString(margin, y, str(idx))
            p.drawString(margin + 2 * cm, y, r['nama'])
            p.drawString(margin + 10 * cm, y, r['sikap_spiritual'] or '-')
            p.drawString(margin + 14 * cm, y, r['sikap_sosial'] or '-')
            y -= 0.5 * cm



    p.showPage()
    p.save()
    buffer.seek(0)
    conn.close()

    filename = f"laporan_{jenis}_{kelas}_{periode_type}_{periode_value}.pdf"
    return send_file(buffer, as_attachment=True, download_name=filename, mimetype='application/pdf')



@app.route('/nilai_sikap', methods=['GET'])
@login_required
def nilai_sikap():
    conn = get_db_connection()
    kelas_list = [r['kelas'] for r in conn.execute("SELECT DISTINCT kelas FROM siswa ORDER BY kelas").fetchall()]
    selected_kelas = request.args.get('kelas', kelas_list[0] if kelas_list else '')
    selected_semester = int(request.args.get('semester', 1))

    siswa_list = conn.execute("SELECT id_siswa, nama FROM siswa WHERE kelas=? ORDER BY nama", (selected_kelas,)).fetchall()

    # Ambil nilai sikap yang sudah ada
    nilai_map = {}
    for s in siswa_list:
        row = conn.execute("""
            SELECT sikap_spiritual, sikap_sosial, deskripsi
            FROM nilai_sikap
            WHERE id_siswa=? AND semester=? AND tahun_ajaran=?
        """, (s['id_siswa'], selected_semester, get_tahun_ajaran())).fetchone()
        nilai_map[s['id_siswa']] = row if row else {}

    conn.close()
    return render_template('nilai_sikap.html',
                           kelas_list=kelas_list,
                           selected_kelas=selected_kelas,
                           selected_semester=selected_semester,
                           siswa_list=siswa_list,
                           nilai_map=nilai_map)

@app.route('/nilai/sikap/update', methods=['POST'])
@login_required
def nilai_sikap_update():
    data = request.get_json()
    id_siswa = data.get('id_siswa')
    semester = data.get('semester')
    tahun_ajaran = data.get('tahun_ajaran')
    sikap_spiritual = data.get('sikap_spiritual')  # bisa None / ""
    sikap_sosial = data.get('sikap_sosial')        # bisa None / ""

    conn = get_db_connection()

    # Cek apakah data sudah ada
    existing = conn.execute("""
        SELECT * FROM nilai_sikap 
        WHERE id_siswa=? AND semester=? AND tahun_ajaran=?
    """, (id_siswa, semester, tahun_ajaran)).fetchone()

    # Kalau dua-duanya kosong, jangan insert/update
    if not sikap_spiritual and not sikap_sosial:
        if existing:
            # Hapus data kalau sebelumnya ada isinya
            conn.execute("""
                DELETE FROM nilai_sikap 
                WHERE id_siswa=? AND semester=? AND tahun_ajaran=?
            """, (id_siswa, semester, tahun_ajaran))
            conn.commit()
        conn.close()
        return jsonify({'success': True, 'message': 'Nilai sikap dihapus (kosong).'})

    # Kalau sudah ada data → update
    if existing:
        conn.execute("""
            UPDATE nilai_sikap
            SET sikap_spiritual=?, sikap_sosial=?
            WHERE id_siswa=? AND semester=? AND tahun_ajaran=?
        """, (sikap_spiritual, sikap_sosial, id_siswa, semester, tahun_ajaran))
    else:
        conn.execute("""
            INSERT INTO nilai_sikap (id_siswa, semester, tahun_ajaran, sikap_spiritual, sikap_sosial)
            VALUES (?, ?, ?, ?, ?)
        """, (id_siswa, semester, tahun_ajaran, sikap_spiritual, sikap_sosial))

    conn.commit()
    conn.close()
    return jsonify({'success': True})

# 6. Settings
@app.route('/settings', methods=['GET', 'POST'])
@login_required
def settings():
    conn = get_db_connection()
    if request.method == 'POST':
        tahun = request.form['tahun_ajaran']
        conn.execute("UPDATE settings SET value=? WHERE key='tahun_ajaran'", (tahun,))
        conn.commit()
    tahun_ajaran = conn.execute("SELECT value FROM settings WHERE key='tahun_ajaran'").fetchone()
    conn.close()
    return render_template('settings.html', tahun=tahun_ajaran['value'] if tahun_ajaran else '2025/2026')

@app.route('/ubah_akun', methods=['GET', 'POST'])
@login_required
def ubah_akun():
    conn = get_db_connection()
    user = conn.execute("SELECT * FROM users WHERE username=?", (session['username'],)).fetchone()

    if request.method == 'POST':
        new_username = request.form['username']
        new_password = request.form['password']
        confirm_password = request.form['confirm']

        if new_password != confirm_password:
            flash("❌ Password konfirmasi tidak cocok", "error")
            return redirect(url_for('ubah_akun'))

        hashed_pw = generate_password_hash(new_password)

        conn.execute("UPDATE users SET username=?, password=? WHERE username=?",
                     (new_username, hashed_pw, session['username']))
        conn.commit()
        conn.close()

        session.clear()  # logout dulu
        flash("✅ Username dan password berhasil diperbarui. Silakan login ulang.", "success")
        return redirect(url_for('login'))

    conn.close()
    return render_template('ubah_akun.html', current_user=user)


@app.route('/rekap_mingguan/update', methods=['POST'])
@login_required
def update_rekap_mingguan():
    data = request.get_json()
    id_siswa = data['id_siswa']
    bulan = data['bulan'].zfill(2)
    minggu = int(data['minggu'])
    status = data['status']

    conn = get_db_connection()
    tahun_ajaran_row = conn.execute("SELECT value FROM settings WHERE key='tahun_ajaran'").fetchone()
    tahun_ajaran = tahun_ajaran_row['value'] if tahun_ajaran_row else '2025/2026'

    try:
        tahun_ini = datetime.now().year
        for day in range(1, 32):
            try:
                tanggal = datetime(year=tahun_ini, month=int(bulan), day=day)
            except ValueError:
                continue

            if ((tanggal.day - 1) // 7 + 1) == minggu:
                tanggal_str = tanggal.strftime('%Y-%m-%d')

                # Cek apakah sudah ada presensi untuk tanggal tersebut
                existing = conn.execute("""
                    SELECT * FROM presensi 
                    WHERE id_siswa=? AND tanggal=? AND tahun_ajaran=?
                """, (id_siswa, tanggal_str, tahun_ajaran)).fetchone()

                if not existing:
                    conn.execute("""
                        INSERT INTO presensi (id_siswa, nama, kelas, tanggal, jam, keterangan, tahun_ajaran)
                        SELECT id_siswa, nama, kelas, ?, '', ?, ?
                        FROM siswa WHERE id_siswa=?
                    """, (tanggal_str, status, tahun_ajaran, id_siswa))
                break  # stop setelah dapat tanggal yang cocok

        conn.commit()
        return jsonify({'success': True})
    except Exception as e:
        print("❌ Error menyimpan keterangan:", e)
        return jsonify({'success': False})
    finally:
        conn.close()



@app.route('/export_dashboard_ketidakhadiran', methods=['POST'])
@login_required
def export_dashboard_ketidakhadiran():
    conn = get_db_connection()
    tahun_ajaran = conn.execute("SELECT value FROM settings WHERE key='tahun_ajaran'").fetchone()['value']

    siswa_list = conn.execute("SELECT id_siswa, nama, kelas FROM siswa").fetchall()

    now = datetime.now()
    bulan = now.month
    semester = 1 if bulan >= 7 else 2
    bulan_range = ['07','08','09','10','11','12'] if semester == 1 else ['01','02','03','04','05','06']

    data_export = []
    for siswa in siswa_list:
        id_siswa = siswa['id_siswa']
        data = conn.execute("""
            SELECT keterangan FROM presensi 
            WHERE id_siswa=? AND tahun_ajaran=? AND strftime('%m', tanggal) IN ({})
        """.format(','.join(['?'] * len(bulan_range))),
        [id_siswa, tahun_ajaran] + bulan_range).fetchall()

        total_i = sum(1 for d in data if d['keterangan'] == 'i')
        total_s = sum(1 for d in data if d['keterangan'] == 's')
        total_a = sum(1 for d in data if d['keterangan'] == 'a')
        total = total_i + total_s + total_a

        if total > 0:
            data_export.append({
                'Nama': siswa['nama'],
                'Kelas': siswa['kelas'],
                'Izin': total_i,
                'Sakit': total_s,
                'Alpa': total_a,
                'Total Tidak Hadir': total
            })

    conn.close()
    df = pd.DataFrame(data_export)
    filename = f"ketidakhadiran_dashboard.xlsx"
    df.to_excel(filename, index=False)
    return send_file(filename, as_attachment=True)

@app.route('/reset_presensi', methods=['POST'])
@login_required
def reset_presensi():
    conn = get_db_connection()
    conn.execute("DELETE FROM presensi")
    conn.commit()
    conn.close()
    flash("🗑️ Semua data kehadiran berhasil dihapus.", "success")
    return redirect(url_for('settings'))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)




