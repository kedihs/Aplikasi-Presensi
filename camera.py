import cv2
import numpy as np
import face_recognition
import sqlite3

def load_known_faces():
    conn = sqlite3.connect('database.db')
    conn.row_factory = sqlite3.Row
    data = conn.execute("SELECT nama, face_encoding FROM siswa WHERE face_encoding IS NOT NULL").fetchall()
    conn.close()

    known_encodings = []
    known_names = []

    for row in data:
        try:
            encoding = np.frombuffer(row['face_encoding'], dtype=np.float64)
            known_encodings.append(encoding)
            known_names.append(row['nama'])
        except Exception as e:
            print(f"❌ Gagal membaca encoding dari database: {e}")

    return known_encodings, known_names


def recognize_from_frame(frame, known_encodings, known_names):
    rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    face_locations = face_recognition.face_locations(rgb_frame, model="hog")
    face_encodings = face_recognition.face_encodings(rgb_frame, face_locations)

    if not face_encodings:
        return "Tidak dikenal"

    face_encoding = face_encodings[0]  # hanya wajah pertama
    matches = face_recognition.compare_faces(known_encodings, face_encoding)
    face_distances = face_recognition.face_distance(known_encodings, face_encoding)

    if matches:
        best_match_index = np.argmin(face_distances)
        if matches[best_match_index]:
            return known_names[best_match_index]

    return "Tidak dikenal"
