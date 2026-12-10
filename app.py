"""SIMRS - Modul Rawat Inap (Flask + SQLAlchemy).

Jalankan:  python app.py   ->  http://127.0.0.1:5000

Database: MySQL XAMPP (default). Database `simrs_rawat_inap`, semua tabel, dan data
contoh dibuat otomatis saat pertama dijalankan. Bila MySQL tidak menyala, aplikasi
memakai SQLite supaya tetap bisa dicoba. Pengaturan lewat variabel lingkungan:
DATABASE_URL, DB_BACKEND, DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME.

Di hosting (Render), DATABASE_URL berisi alamat PostgreSQL dan aplikasi dijalankan
dengan `gunicorn app:app`. Password akun contoh diambil dari SIMRS_ADMIN_PASSWORD,
SIMRS_DOCTOR_PASSWORD, dan SIMRS_NURSE_PASSWORD bila diisi.
"""
import math
import os
import re
import secrets
import hashlib
import json
from urllib.parse import quote_plus, urlsplit, urlunsplit
from datetime import date, datetime, time, timedelta
from functools import wraps

from flask import (Flask, abort, flash, g, jsonify, redirect, render_template, request,
                   session, url_for)
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import case, func, inspect, or_
from werkzeug.security import check_password_hash, generate_password_hash
from bidang import KONDISI_LAINNYA, KONDISI_PER_BIDANG, bidang_kondisi, bidang_sesuai, gabung_diagnosa
from data_dummy import PASIEN_DUMMY
from radiologi import (GAMBAR_CONTOH, KATALOG_RADIOLOGI, MENIT_ANTAR, MENIT_DINILAI, RADIOLOG_CONTOH,
                       STATUS_HAMIL, TAHAP_RADIOLOGI, URGENSI_RADIOLOGI, durasi_radiologi, katalog_radiologi,
                       langkah_radiologi, perlu_status_hamil)
from katalog_klinis import (KATALOG_ALERGEN, KATEGORI_ALERGI, KEPARAHAN_ALERGI,
                            MASTER_ICD10_SEED, SISTEM_KFA, SISTEM_SNOMED,
                            urai_teks_alergi_lama)
from satusehat import (build_allergy, build_composition, build_condition,
                       build_diagnostic_report, build_encounter, build_lab_observation,
                       build_medication, build_medication_request, build_observations,
                       build_service_request, get_access_token, satusehat_config,
                       send_allergy, send_composition, send_condition,
                       send_observation, send_resource)

def tentukan_database():
    """Kembalikan (uri, nama_backend). Urutan: DATABASE_URL, SQLite (bila diminta), MySQL XAMPP."""
    url = os.environ.get("DATABASE_URL")
    if url:
        if url.startswith(("postgres://", "postgresql://")):
            # Render memberi alamat postgres://, SQLAlchemy butuh driver psycopg 3.
            bagian = urlsplit(url)
            url = urlunsplit(("postgresql+psycopg", bagian.netloc, bagian.path,
                              bagian.query, bagian.fragment))
            return url, "PostgreSQL"
        return url, "DATABASE_URL"
    if os.environ.get("DB_BACKEND", "mysql").lower() == "sqlite":
        return "sqlite:///simrs.db", "SQLite"
    host = os.environ.get("DB_HOST", "127.0.0.1")
    port = int(os.environ.get("DB_PORT", "3306"))
    user = os.environ.get("DB_USER", "root")
    password = os.environ.get("DB_PASSWORD", "")  # XAMPP bawaan: root tanpa password
    nama = os.environ.get("DB_NAME", "simrs_rawat_inap")
    try:
        if not re.fullmatch(r"\w+", nama):
            raise ValueError("DB_NAME hanya boleh huruf, angka, dan underscore")
        import pymysql
        koneksi = pymysql.connect(host=host, port=port, user=user, password=password,
                                  connect_timeout=3)
        with koneksi.cursor() as cur:
            cur.execute(f"CREATE DATABASE IF NOT EXISTS `{nama}` "
                        "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
        koneksi.close()
        return (f"mysql+pymysql://{quote_plus(user)}:{quote_plus(password)}"
                f"@{host}:{port}/{nama}?charset=utf8mb4"), "MySQL"
    except Exception as e:  # MySQL mati / salah password / PyMySQL belum terpasang
        print(f"[SIMRS] MySQL tidak bisa dipakai ({e.__class__.__name__}: {e}).\n"
              "[SIMRS] Pastikan MySQL di XAMPP sudah Start. Sementara memakai SQLite.")
        return "sqlite:///simrs.db", "SQLite"


DB_URI, DB_BACKEND = tentukan_database()
app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY", "ganti-ini-sebelum-dikumpulkan"),
    SQLALCHEMY_DATABASE_URI=DB_URI,
    SQLALCHEMY_ENGINE_OPTIONS={"pool_pre_ping": True, "pool_recycle": 280},
    TEMPLATES_AUTO_RELOAD=True,
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
)
db = SQLAlchemy(app)
print(f"[SIMRS] Database aktif: {DB_BACKEND}")

KELAS = ["VIP", "Kelas 1", "Kelas 2", "Kelas 3"]
PENJAMIN = ["Umum", "BPJS", "Asuransi"]
GOL_DARAH = ["-", "A", "B", "AB", "O"]
SATUAN_DOSIS = ["mg", "mcg", "g", "mL", "IU", "tablet", "kapsul", "tetes", "puff", "unit"]
RUTE_OBAT = [
    ("oral", "Oral"),
    ("intravena", "Intravena"),
    ("intramuskular", "Intramuskular"),
    ("subkutan", "Subkutan"),
    ("topikal", "Topikal"),
    ("inhalasi", "Inhalasi"),
    ("rektal", "Rektal"),
    ("oftalmik", "Oftalmik"),
]
CARA_PULANG = ["Sembuh", "Membaik", "Dirujuk",
               "Pulang atas permintaan sendiri", "Meninggal"]
JENIS_RME = ["Rawat inap", "Rawat jalan", "IGD"]
ICD10 = [(kode, nama) for kode, nama, _ in MASTER_ICD10_SEED]
BULAN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun",
         "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
NAMA_HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]


# --------------------------------------------------------------------------
# Model database
# --------------------------------------------------------------------------
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(40), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    nama = db.Column(db.String(100), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # admin / dokter / perawat


class Pasien(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    no_rm = db.Column(db.String(20), unique=True, nullable=False)
    nama = db.Column(db.String(120), nullable=False)
    jenis_kelamin = db.Column(db.String(1), nullable=False)  # L / P
    tgl_lahir = db.Column(db.Date, nullable=False)
    alamat = db.Column(db.String(255))
    telepon = db.Column(db.String(30))
    gol_darah = db.Column(db.String(2), default="-")
    penjamin = db.Column(db.String(20), default="Umum")
    alergi = db.Column(db.String(255))            # ringkasan alergi (disinkronkan dari tabel Alergi)
    riwayat_penyakit = db.Column(db.Text)         # data RME: riwayat penyakit dahulu
    satusehat_ihs_id = db.Column(db.String(64))
    alergi_items = db.relationship("Alergi", back_populates="pasien",
                                   order_by="Alergi.id", cascade="all, delete-orphan")
    rme = db.relationship("Rme", back_populates="pasien", order_by="Rme.waktu.desc()")
    rawat = db.relationship("RawatInap", back_populates="pasien",
                            order_by="RawatInap.tgl_masuk.desc()")

    @property
    def teks_alergi(self):
        if self.alergi_items:
            return "; ".join(a.ringkasan for a in self.alergi_items)
        return self.alergi

    @property
    def umur(self):
        t = date.today()
        return t.year - self.tgl_lahir.year - (
            (t.month, t.day) < (self.tgl_lahir.month, self.tgl_lahir.day))

    @property
    def rawat_aktif(self):
        return next((r for r in self.rawat if r.status == "dirawat"), None)


class Dokter(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nama = db.Column(db.String(120), nullable=False)
    spesialis = db.Column(db.String(80), nullable=False)
    satusehat_ihs_id = db.Column(db.String(64))   # IHS Number Practitioner
    rawat = db.relationship("RawatInap", back_populates="dokter")


class Icd10(db.Model):
    """Master kode diagnosis ICD-10 yang umum di rawat inap."""
    __tablename__ = "icd10"
    id = db.Column(db.Integer, primary_key=True)
    kode = db.Column(db.String(10), unique=True, nullable=False)
    nama = db.Column(db.String(255), nullable=False)
    bidang = db.Column(db.String(80))

    @property
    def label(self):
        return f"{self.kode} — {self.nama}"


class Alergi(db.Model):
    """Data alergi terstruktur per pasien untuk keamanan klinis dan AllergyIntolerance SATUSEHAT."""
    __tablename__ = "alergi"
    id = db.Column(db.Integer, primary_key=True)
    pasien_id = db.Column(db.Integer, db.ForeignKey("pasien.id"), nullable=False)
    kategori = db.Column(db.String(20), nullable=False, default="medication")
    zat = db.Column(db.String(120), nullable=False)
    sistem_kode = db.Column(db.String(80), default=SISTEM_SNOMED)
    kode_zat = db.Column(db.String(64))
    display_kode = db.Column(db.String(120))
    reaksi = db.Column(db.String(160))
    tingkat_keparahan = db.Column(db.String(20), nullable=False, default="sedang")
    dicatat_pada = db.Column(db.DateTime, nullable=False, default=datetime.now)
    pencatat_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    satusehat_allergy_id = db.Column(db.String(64))
    satusehat_status = db.Column(db.String(20), nullable=False, default="belum dikirim")
    satusehat_dikirim_pada = db.Column(db.DateTime)
    satusehat_response = db.Column(db.Text)
    satusehat_hash = db.Column(db.String(64))
    pasien = db.relationship("Pasien", back_populates="alergi_items")
    pencatat = db.relationship("User")

    @property
    def label_kategori(self):
        return dict(KATEGORI_ALERGI).get(self.kategori, self.kategori)

    @property
    def label_keparahan(self):
        return dict(KEPARAHAN_ALERGI).get(self.tingkat_keparahan, self.tingkat_keparahan)

    @property
    def ringkasan(self):
        if self.reaksi:
            return f"{self.zat} ({self.reaksi}, {self.label_keparahan.lower()})"
        return f"{self.zat} ({self.label_keparahan.lower()})"


class JenisLab(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nama = db.Column(db.String(100), nullable=False, unique=True)
    kode_loinc = db.Column(db.String(20), nullable=False, unique=True)
    satuan = db.Column(db.String(30), nullable=False)
    nilai_rujukan_min = db.Column(db.Float)
    nilai_rujukan_maks = db.Column(db.Float)
    order_lab = db.relationship("OrderLab", back_populates="jenis_lab")


class Obat(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nama = db.Column(db.String(120), nullable=False)
    bentuk = db.Column(db.String(50), nullable=False)
    kekuatan = db.Column(db.String(50), nullable=False)
    kode_kfa = db.Column(db.String(64), unique=True)
    aktif = db.Column(db.Boolean, nullable=False, default=True)
    resep_items = db.relationship("ResepItem", back_populates="obat")


class Kamar(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nama = db.Column(db.String(60), unique=True, nullable=False)
    kelas = db.Column(db.String(20), nullable=False)
    tarif = db.Column(db.Integer, nullable=False)  # rupiah per hari
    satusehat_location_id = db.Column(db.String(64))   # ID Location kamar di SATUSEHAT
    beds = db.relationship("Bed", back_populates="kamar", order_by="Bed.nomor",
                           cascade="all, delete-orphan")


URUTAN_KELAS = case({k: i for i, k in enumerate(KELAS)}, value=Kamar.kelas, else_=99)


class Bed(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    kamar_id = db.Column(db.Integer, db.ForeignKey("kamar.id"), nullable=False)
    nomor = db.Column(db.Integer, nullable=False)
    kamar = db.relationship("Kamar", back_populates="beds")
    riwayat = db.relationship("RiwayatBed", back_populates="bed")

    @property
    def aktif(self):
        """Riwayat bed yang sedang berjalan (bed terisi) atau None (kosong)."""
        return next((r for r in self.riwayat if r.selesai is None), None)

    @property
    def label(self):
        return f"{self.kamar.nama} / Bed {self.nomor}"


class RawatInap(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    no_rawat = db.Column(db.String(30), unique=True, nullable=False)
    pasien_id = db.Column(db.Integer, db.ForeignKey("pasien.id"), nullable=False)
    dokter_id = db.Column(db.Integer, db.ForeignKey("dokter.id"), nullable=False)
    tgl_masuk = db.Column(db.DateTime, nullable=False)
    tgl_keluar = db.Column(db.DateTime)
    kode_icd = db.Column(db.String(10))
    diagnosa_awal = db.Column(db.String(255), nullable=False)
    status = db.Column(db.String(10), nullable=False, default="dirawat")
    cara_pulang = db.Column(db.String(60))
    ringkasan_pulang = db.Column(db.Text)
    total_biaya = db.Column(db.Integer)  # terisi saat pasien pulang
    # Encounter SATUSEHAT: dibuat saat admisi, diperbarui saat pindah kamar, ditutup saat pulang.
    satusehat_encounter_id = db.Column(db.String(64))
    satusehat_status = db.Column(db.String(20), default="belum dikirim")
    satusehat_dikirim_pada = db.Column(db.DateTime)
    satusehat_response = db.Column(db.Text)
    satusehat_hash = db.Column(db.String(64))
    # Composition SATUSEHAT (Resume Medis Pulang)
    satusehat_composition_id = db.Column(db.String(64))
    satusehat_composition_status = db.Column(db.String(20), default="belum dikirim")
    satusehat_composition_dikirim_pada = db.Column(db.DateTime)
    satusehat_composition_response = db.Column(db.Text)
    satusehat_composition_hash = db.Column(db.String(64))
    pasien = db.relationship("Pasien", back_populates="rawat")
    dokter = db.relationship("Dokter", back_populates="rawat")
    riwayat_bed = db.relationship("RiwayatBed", back_populates="rawat",
                                  order_by="RiwayatBed.mulai",
                                  cascade="all, delete-orphan")
    catatan = db.relationship("Catatan", back_populates="rawat",
                              order_by="Catatan.waktu.desc()",
                              cascade="all, delete-orphan")
    rme = db.relationship("Rme", back_populates="rawat")
    order_lab = db.relationship("OrderLab", back_populates="rawat",
                                order_by="OrderLab.waktu_order.desc()",
                                cascade="all, delete-orphan")
    resep_items = db.relationship("ResepItem", back_populates="rawat",
                                  order_by="ResepItem.waktu_order.desc()",
                                  cascade="all, delete-orphan")

    @property
    def bed_sekarang(self):
        return next((r.bed for r in self.riwayat_bed if r.selesai is None), None)

    @property
    def lama_rawat(self):
        akhir = self.tgl_keluar or datetime.now()
        return max(1, (akhir.date() - self.tgl_masuk.date()).days)

    @property
    def biaya_kamar(self):
        if self.status == "pulang" and self.total_biaya is not None:
            return self.total_biaya
        return sum(r.biaya for r in self.riwayat_bed)


class RiwayatBed(db.Model):
    """Satu baris per bed yang pernah ditempati (mendukung pindah kamar)."""
    id = db.Column(db.Integer, primary_key=True)
    rawat_id = db.Column(db.Integer, db.ForeignKey("rawat_inap.id"), nullable=False)
    bed_id = db.Column(db.Integer, db.ForeignKey("bed.id"), nullable=False)
    mulai = db.Column(db.DateTime, nullable=False)
    selesai = db.Column(db.DateTime)
    tarif = db.Column(db.Integer, nullable=False)  # salinan tarif saat masuk bed
    rawat = db.relationship("RawatInap", back_populates="riwayat_bed")
    bed = db.relationship("Bed", back_populates="riwayat")

    @property
    def hari(self):
        akhir = self.selesai or datetime.now()
        return max(1, (akhir.date() - self.mulai.date()).days)

    @property
    def biaya(self):
        return self.hari * self.tarif


class Catatan(db.Model):
    """Catatan perkembangan harian / visite."""
    id = db.Column(db.Integer, primary_key=True)
    rawat_id = db.Column(db.Integer, db.ForeignKey("rawat_inap.id"), nullable=False)
    waktu = db.Column(db.DateTime, nullable=False, default=datetime.now)
    penulis_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    suhu = db.Column(db.Float)
    tekanan_darah = db.Column(db.String(10))
    nadi = db.Column(db.Integer)
    keluhan = db.Column(db.Text)
    instruksi = db.Column(db.Text)
    rawat = db.relationship("RawatInap", back_populates="catatan")
    penulis = db.relationship("User")


class OrderLab(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    rawat_id = db.Column(db.Integer, db.ForeignKey("rawat_inap.id"), nullable=False)
    jenis_lab_id = db.Column(db.Integer, db.ForeignKey("jenis_lab.id"), nullable=False)
    pemesan_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    pengisi_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    waktu_order = db.Column(db.DateTime, nullable=False, default=datetime.now)
    status = db.Column(db.String(20), nullable=False, default="menunggu")
    hasil = db.Column(db.Float)
    waktu_hasil = db.Column(db.DateTime)
    satusehat_service_request_id = db.Column(db.String(64))
    satusehat_observation_id = db.Column(db.String(64))
    satusehat_diagnostic_report_id = db.Column(db.String(64))
    satusehat_status = db.Column(db.String(20), nullable=False, default="belum dikirim")
    satusehat_dikirim_pada = db.Column(db.DateTime)
    satusehat_response = db.Column(db.Text)
    rawat = db.relationship("RawatInap", back_populates="order_lab")
    jenis_lab = db.relationship("JenisLab", back_populates="order_lab")
    pemesan = db.relationship("User", foreign_keys=[pemesan_id])
    pengisi = db.relationship("User", foreign_keys=[pengisi_id])

    @property
    def abnormal(self):
        if self.hasil is None:
            return False
        jenis = self.jenis_lab
        return ((jenis.nilai_rujukan_min is not None and self.hasil < jenis.nilai_rujukan_min)
                or (jenis.nilai_rujukan_maks is not None and self.hasil > jenis.nilai_rujukan_maks))


class OrderRadiologi(db.Model):
    """Order pemeriksaan radiologi dari rawat inap. Tahap dan hasil dikirim oleh unit Radiologi."""
    __tablename__ = "order_radiologi"
    id = db.Column(db.Integer, primary_key=True)
    rawat_id = db.Column(db.Integer, db.ForeignKey("rawat_inap.id"), nullable=False)
    no_order = db.Column(db.String(30), unique=True, nullable=False)
    pemeriksaan = db.Column(db.String(80), nullable=False)
    urgensi = db.Column(db.String(10), nullable=False, default="Biasa")
    alasan = db.Column(db.String(255), nullable=False)
    status_hamil = db.Column(db.String(20))
    pemesan_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    pemesan_nama = db.Column(db.String(120), nullable=False)
    tahap = db.Column(db.Integer, nullable=False, default=0)
    waktu_dipesan = db.Column(db.DateTime, nullable=False, default=datetime.now)
    waktu_dijadwalkan = db.Column(db.DateTime)
    waktu_diperiksa = db.Column(db.DateTime)
    waktu_dinilai = db.Column(db.DateTime)
    waktu_hasil = db.Column(db.DateTime)
    jadwal = db.Column(db.DateTime)
    siap_oleh = db.Column(db.String(120))
    siap_pada = db.Column(db.DateTime)
    gambar = db.Column(db.String(120))
    sumber_gambar = db.Column(db.Text)
    kesimpulan = db.Column(db.Text)
    radiolog = db.Column(db.String(120))
    dibatalkan = db.Column(db.Boolean, nullable=False, default=False)
    dilihat = db.Column(db.Text)  # JSON {nama dokter: waktu}
    satusehat_service_request_id = db.Column(db.String(64))
    satusehat_status = db.Column(db.String(20), nullable=False, default="belum dikirim")
    rawat = db.relationship("RawatInap", backref=db.backref(
        "order_radiologi", order_by="OrderRadiologi.waktu_dipesan.desc()"))
    pemesan = db.relationship("User", foreign_keys=[pemesan_id])

    @property
    def waktu_tahap(self):
        return [self.waktu_dipesan, self.waktu_dijadwalkan, self.waktu_diperiksa,
                self.waktu_dinilai, self.waktu_hasil]

    @property
    def dilihat_dict(self):
        try:
            return json.loads(self.dilihat or "{}")
        except ValueError:
            return {}


class ResepItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    rawat_id = db.Column(db.Integer, db.ForeignKey("rawat_inap.id"), nullable=False)
    obat_id = db.Column(db.Integer, db.ForeignKey("obat.id"), nullable=False)
    penulis_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    dosis = db.Column(db.Float, nullable=False)
    satuan_dosis = db.Column(db.String(20), nullable=False)
    rute = db.Column(db.String(20), nullable=False)
    frekuensi = db.Column(db.Integer, nullable=False)
    jumlah = db.Column(db.Integer, nullable=False)
    aturan_pakai = db.Column(db.String(255))
    waktu_order = db.Column(db.DateTime, nullable=False, default=datetime.now)
    satusehat_medication_id = db.Column(db.String(64))
    satusehat_medication_request_id = db.Column(db.String(64))
    satusehat_status = db.Column(db.String(20), nullable=False, default="belum dikirim")
    satusehat_dikirim_pada = db.Column(db.DateTime)
    satusehat_response = db.Column(db.Text)
    rawat = db.relationship("RawatInap", back_populates="resep_items")
    obat = db.relationship("Obat", back_populates="resep_items")
    penulis = db.relationship("User")


class Rme(db.Model):
    """Rekam medis elektronik: satu baris per pertemuan/pemeriksaan (format SOAP)."""
    __tablename__ = "rme"
    id = db.Column(db.Integer, primary_key=True)
    pasien_id = db.Column(db.Integer, db.ForeignKey("pasien.id"), nullable=False)
    rawat_id = db.Column(db.Integer, db.ForeignKey("rawat_inap.id"))  # opsional
    dokter_id = db.Column(db.Integer, db.ForeignKey("dokter.id"), nullable=False)
    penulis_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    waktu = db.Column(db.DateTime, nullable=False, default=datetime.now)
    jenis = db.Column(db.String(20), nullable=False, default="Rawat jalan")
    # S - subjective
    keluhan = db.Column(db.Text)
    # O - objective
    tekanan_darah = db.Column(db.String(10))
    nadi = db.Column(db.Integer)
    suhu = db.Column(db.Float)
    respirasi = db.Column(db.Integer)
    spo2 = db.Column(db.Integer)
    berat_badan = db.Column(db.Float)
    tinggi_badan = db.Column(db.Float)
    pemeriksaan = db.Column(db.Text)
    # A - assessment
    kode_icd = db.Column(db.String(10))
    diagnosa = db.Column(db.String(255), nullable=False)
    # P - plan
    rencana = db.Column(db.Text)
    tindakan = db.Column(db.Text)
    resep = db.Column(db.Text)
    satusehat_encounter_id = db.Column(db.String(64))
    satusehat_practitioner_id = db.Column(db.String(64))
    satusehat_status = db.Column(db.String(20), default="belum dikirim")
    satusehat_dikirim_pada = db.Column(db.DateTime)
    satusehat_response = db.Column(db.Text)
    satusehat_observation_ids = db.Column(db.Text)
    satusehat_condition_id = db.Column(db.String(64))
    satusehat_condition_status = db.Column(db.String(20), default="belum dikirim")
    satusehat_condition_dikirim_pada = db.Column(db.DateTime)
    satusehat_condition_response = db.Column(db.Text)
    satusehat_condition_hash = db.Column(db.String(64))
    pasien = db.relationship("Pasien", back_populates="rme")
    rawat = db.relationship("RawatInap", back_populates="rme")
    dokter = db.relationship("Dokter")
    penulis = db.relationship("User")

    @property
    def bmi(self):
        if self.berat_badan and self.tinggi_badan:
            return round(self.berat_badan / ((self.tinggi_badan / 100) ** 2), 1)
        return None


# --------------------------------------------------------------------------
# Helper, filter template, keamanan
# --------------------------------------------------------------------------
@app.template_filter("rupiah")
def rupiah(v):
    return "Rp" + f"{int(v or 0):,}".replace(",", ".")


@app.template_filter("tgl")
def tgl(d):
    return f"{d.day} {BULAN[d.month - 1]} {d.year}" if d else "-"


@app.template_filter("tglwaktu")
def tglwaktu(d):
    return f"{d.day} {BULAN[d.month - 1]} {d.year}, {d:%H:%M}" if d else "-"


def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_hex(16)
    return session["_csrf"]


app.jinja_env.globals["csrf_token"] = csrf_token


@app.before_request
def muat_user():
    uid = session.get("user_id")
    g.user = db.session.get(User, uid) if uid else None


@app.before_request
def lindungi_csrf():
    if request.method == "POST":
        token = session.get("_csrf")
        if not token or token != request.form.get("_csrf"):
            abort(400)


@app.context_processor
def sisipkan_konteks():
    return dict(user=getattr(g, "user", None), KELAS=KELAS, PENJAMIN=PENJAMIN,
                GOL_DARAH=GOL_DARAH, CARA_PULANG=CARA_PULANG, today=date.today().isoformat(),
                JENIS_RME=JENIS_RME, ICD10=ICD10,
                SATUAN_DOSIS=SATUAN_DOSIS, RUTE_OBAT=RUTE_OBAT,
                KATEGORI_ALERGI=KATEGORI_ALERGI, KEPARAHAN_ALERGI=KEPARAHAN_ALERGI,
                KATALOG_ALERGEN=KATALOG_ALERGEN)


def login_required(f):
    @wraps(f)
    def wrapper(*a, **k):
        if not g.user:
            return redirect(url_for("login", next=request.path))
        return f(*a, **k)
    return wrapper


def admin_required(f):
    @wraps(f)
    @login_required
    def wrapper(*a, **k):
        if g.user.role != "admin":
            abort(403)
        return f(*a, **k)
    return wrapper


# Hak akses per peran. Dicek di server (izin_wajib) dan dipakai template (bisa).
IZIN = {
    "kelola_master": {"admin"},                # kamar, bed, dan data dokter
    "hapus_data": {"admin"},                   # hapus pasien dan catatan RME
    "daftar_pasien": {"admin", "perawat"},     # registrasi pasien baru
    "ubah_pasien": {"admin", "perawat", "dokter"},  # ubah data, alergi, riwayat
    "admisi": {"admin", "dokter"},             # terima pasien rawat inap
    "catatan_harian": {"dokter", "perawat"},   # catatan harian dan tanda vital
    "pindah_kamar": {"admin", "perawat"},
    "pulangkan": {"dokter"},
    "tulis_rme": {"dokter"},                   # tulis, ubah, dan kirim RME
    "kirim_kunjungan": {"admin", "dokter"},    # kirim ulang Encounter rawat inap ke SATUSEHAT
    "order_lab": {"dokter"},
    "isi_hasil_lab": {"admin", "perawat"},
    "lihat_hasil_lab": {"admin", "dokter", "perawat"},
    "kirim_lab": {"admin", "dokter"},
    "lihat_resep": {"dokter", "perawat"},
    "buat_resep": {"dokter"},
    "kirim_resep": {"dokter"},
    "buat_resume": {"dokter"},                 # kelola dan kirim Resume Medis Pulang (Composition)
    "lihat_resume": {"admin", "dokter", "perawat"},
    "order_radiologi": {"dokter"},             # pesan pemeriksaan radiologi
    "siapkan_radiologi": {"perawat"},          # tandai pasien siap diantar ke Radiologi
    "lihat_radiologi": {"admin", "dokter", "perawat"},  # hasil hanya untuk dokter terkait dan perawat
}
PERAN_INFO = {
    "admin": ("Administrator", "Mengelola kamar, bed, dokter, dan data master"),
    "dokter": ("Dokter", "Pemeriksaan, rekam medis, resep, admisi, dan pemulangan pasien"),
    "perawat": ("Perawat", "Pendaftaran pasien, tanda vital, resep, catatan harian, dan pindah kamar"),
}


def bisa(aksi):
    user = getattr(g, "user", None)
    return bool(user) and user.role in IZIN.get(aksi, ())


app.jinja_env.globals["bisa"] = bisa
app.jinja_env.globals["PERAN_INFO"] = PERAN_INFO


_ALERGI_ALIASES = {
    "penisilin": {"amoksisilin", "amoxicillin", "ampisilin", "ampicillin", "penicillin"},
    "penicillin": {"amoksisilin", "amoxicillin", "ampisilin", "ampicillin", "penisilin"},
    "sulfa": {"kotrimoksazol", "cotrimoxazole", "sulfamethoxazole"},
    "sulfamid": {"kotrimoksazol", "cotrimoxazole", "sulfamethoxazole"},
}


def peringatan_alergi_obat(alergi, obat):
    if not alergi or not obat:
        return None
    alergi_text = re.sub(r"\s+", " ", alergi.casefold()).strip()
    if alergi_text in {"-", "tidak ada", "tidak ada alergi", "tidak ada alergi obat"}:
        return None
    nama_obat = re.sub(
        r"[^a-z0-9]+", " ",
        f"{obat.nama} {obat.bentuk} {obat.kekuatan}".casefold(),
    ).strip()
    alergi_bersih = re.sub(r"\([^)]*\)", " ", alergi_text)
    for token in re.split(r",|;|\||/|\bdan\b", alergi_bersih):
        token_asli = token.strip()
        token = re.sub(r"^(alergi\s*(obat)?\s*:?\s*)", "", token_asli).strip()
        token = re.sub(r"[^a-z0-9]+", " ", token).strip()
        if token in {"tidak diketahui", "unknown"}:
            return "Alergi obat pasien belum teridentifikasi. Verifikasi sebelum pemberian obat."
        if not token and "alergi obat" in token_asli:
            return "Alergi obat pasien belum dirinci. Verifikasi sebelum pemberian obat."
        if token in {"", "tidak ada", "tidak ada alergi", "tidak ada alergi obat", "obat", "makanan"}:
            continue
        aliases = _ALERGI_ALIASES.get(token, set())
        if token in nama_obat or any(alias in nama_obat for alias in aliases):
            return (f"Potensi kecocokan alergi: {token}. Verifikasi alergi pasien "
                    "sebelum pemberian obat.")
    return None


app.jinja_env.globals["peringatan_alergi_obat"] = peringatan_alergi_obat


def izin_wajib(aksi):
    def dekorator(f):
        @wraps(f)
        @login_required
        def wrapper(*a, **k):
            if not bisa(aksi):
                abort(403)
            return f(*a, **k)
        return wrapper
    return dekorator


def parse_date(s):
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def parse_dt(s):
    try:
        return datetime.strptime(s, "%Y-%m-%dT%H:%M")
    except (TypeError, ValueError):
        return None


def dt_input(d):
    return d.strftime("%Y-%m-%dT%H:%M")


def kamar_tersedia():
    """[(kamar, [bed kosong, ...])] hanya kamar yang masih punya bed kosong."""
    hasil = []
    for k in Kamar.query.order_by(URUTAN_KELAS, Kamar.nama).all():
        kosong = [b for b in k.beds if b.aktif is None]
        if kosong:
            hasil.append((k, kosong))
    return hasil


def buat_no_rawat():
    prefix = f"RI-{date.today():%Y%m%d}-"
    n = RawatInap.query.filter(RawatInap.no_rawat.like(prefix + "%")).count()
    return f"{prefix}{n + 1:03d}"


def buat_no_rm():
    maks = db.session.query(func.max(Pasien.id)).scalar() or 0
    return f"RM-{maks + 1:06d}"


# --------------------------------------------------------------------------
# Auth
# --------------------------------------------------------------------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        u = User.query.filter_by(username=request.form.get("username", "").strip()).first()
        if u and check_password_hash(u.password_hash, request.form.get("password", "")):
            session.clear()
            session["user_id"] = u.id
            nxt = request.args.get("next", "")
            if nxt.startswith("/") and not nxt.startswith("//"):
                return redirect(nxt)
            return redirect(url_for("dashboard"))
        flash("Username atau password salah. Periksa lagi lalu coba masuk.", "danger")
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))


# --------------------------------------------------------------------------
# Dashboard
# --------------------------------------------------------------------------
@app.route("/")
@login_required
def dashboard():
    total_bed = Bed.query.count()
    terisi = RiwayatBed.query.filter(RiwayatBed.selesai.is_(None)).count()
    awal_hari = datetime.combine(date.today(), time.min)
    hari = date.today()
    dirawat_semua = RawatInap.query.filter_by(status="dirawat").all()
    ekstra = {}
    if g.user.role == "admin":
        ekstra = dict(
            jml_pasien=Pasien.query.count(), jml_dokter=Dokter.query.count(),
            jml_kamar=Kamar.query.count(), jml_rme=Rme.query.count(),
            jml_akun=User.query.count(), jml_spesialis=db.session.query(Dokter.spesialis).distinct().count(),
        )
    elif g.user.role == "dokter":
        # Akun dokter dihubungkan ke data dokter lewat nama yang sama.
        dokter_saya = Dokter.query.filter_by(nama=g.user.nama).first()
        pasien_saya = [r for r in dirawat_semua if dokter_saya and r.dokter_id == dokter_saya.id]
        rme_saya = (Rme.query.filter_by(penulis_id=g.user.id)
                    .order_by(Rme.waktu.desc()).limit(6).all())
        ekstra = dict(
            dokter_saya=dokter_saya, pasien_saya=pasien_saya, rme_saya=rme_saya,
            rme_hari_ini=Rme.query.filter(Rme.penulis_id == g.user.id, Rme.waktu >= awal_hari).count(),
            rme_total_saya=Rme.query.filter_by(penulis_id=g.user.id).count(),
        )
    else:  # perawat
        belum_dicatat = [r for r in dirawat_semua
                         if not any(c.waktu >= awal_hari for c in r.catatan)]
        belum_dicatat.sort(key=lambda r: r.tgl_masuk)
        ekstra = dict(belum_dicatat=belum_dicatat,
                      sudah_dicatat=len(dirawat_semua) - len(belum_dicatat))
    return render_template(
        "dashboard.html",
        **ekstra,
        total_bed=total_bed,
        dirawat=terisi,
        bed_kosong=total_bed - terisi,
        bor=round(terisi / total_bed * 100) if total_bed else 0,
        masuk_hari_ini=RawatInap.query.filter(RawatInap.tgl_masuk >= awal_hari).count(),
        pulang_hari_ini=RawatInap.query.filter(RawatInap.tgl_keluar >= awal_hari).count(),
        kamar=Kamar.query.order_by(URUTAN_KELAS, Kamar.nama).all(),
        terbaru=RawatInap.query.filter_by(status="dirawat")
        .order_by(RawatInap.tgl_masuk.desc()).limit(6).all(),
        tanggal_teks=f"{NAMA_HARI[hari.weekday()]}, {hari.day} {BULAN[hari.month - 1]} {hari.year}",
    )


# --------------------------------------------------------------------------
# Pasien
# --------------------------------------------------------------------------
@app.route("/pasien")
@login_required
def pasien_list():
    q = request.args.get("q", "").strip()
    penjamin = request.args.get("penjamin", "")
    page = request.args.get("page", 1, type=int)
    query = Pasien.query
    if q:
        like = f"%{q}%"
        query = query.filter(or_(Pasien.nama.ilike(like), Pasien.no_rm.ilike(like),
                                 Pasien.telepon.ilike(like), Pasien.alamat.ilike(like)))
    if penjamin in PENJAMIN:
        query = query.filter(Pasien.penjamin == penjamin)
    pagination = query.order_by(Pasien.nama).paginate(page=page, per_page=10, error_out=False)
    return render_template("pasien_list.html", pagination=pagination, q=q, penjamin=penjamin)


def _validasi_pasien(f):
    errors = []
    if not f.get("nama", "").strip():
        errors.append("Nama pasien wajib diisi.")
    if f.get("jenis_kelamin") not in ("L", "P"):
        errors.append("Pilih jenis kelamin pasien.")
    lahir = parse_date(f.get("tgl_lahir"))
    if not lahir or lahir > date.today():
        errors.append("Tanggal lahir tidak valid.")
    return errors, lahir


def sinkron_kolom_alergi(pasien):
    """Perbarui kolom ringkasan Pasien.alergi dari tabel Alergi terstruktur agar tampilan lama tetap kompatibel."""
    if pasien.alergi_items:
        pasien.alergi = "; ".join(a.ringkasan for a in pasien.alergi_items)[:255]
    else:
        pasien.alergi = None


def _baca_alergi(f):
    zat = f.get("zat", "").strip()
    kategori = f.get("kategori", "medication").strip().lower()
    sistem_kode = f.get("sistem_kode", SISTEM_SNOMED).strip() or SISTEM_SNOMED
    kode_zat = f.get("kode_zat", "").strip()[:64] or None
    display_kode = f.get("display_kode", "").strip()[:120] or None
    reaksi = f.get("reaksi", "").strip()[:160]
    keparahan = f.get("tingkat_keparahan", "sedang").strip().lower()

    # Isi otomatis kode SNOMED CT bila nama zat cocok dengan katalog alergen baku.
    for ref_zat, ref_kat, ref_sis, ref_kode, ref_disp in KATALOG_ALERGEN:
        if zat.casefold() in (ref_zat.casefold(), ref_disp.casefold()):
            if not kode_zat:
                kode_zat = ref_kode
                sistem_kode = ref_sis
                display_kode = ref_disp
            if not f.get("kategori"):
                kategori = ref_kat
            break

    errors = []
    if not zat:
        errors.append("Nama zat pemicu alergi wajib diisi.")
    elif len(zat) > 120:
        errors.append("Nama zat alergi maksimal 120 karakter.")
    if kategori not in dict(KATEGORI_ALERGI):
        errors.append("Pilih kategori alergi yang valid.")
    if keparahan not in dict(KEPARAHAN_ALERGI):
        errors.append("Pilih tingkat keparahan alergi.")
    if sistem_kode not in (SISTEM_SNOMED, SISTEM_KFA):
        errors.append("Sistem kode alergi harus SNOMED CT atau KFA.")
    return errors, dict(
        zat=zat,
        kategori=kategori,
        sistem_kode=sistem_kode,
        kode_zat=kode_zat,
        display_kode=display_kode or zat[:120],
        reaksi=reaksi,
        tingkat_keparahan=keparahan,
    )


def _isi_pasien(p, f, lahir):
    p.nama = f["nama"].strip()
    p.jenis_kelamin = f["jenis_kelamin"]
    p.tgl_lahir = lahir
    p.alamat = f.get("alamat", "").strip()
    p.telepon = f.get("telepon", "").strip()
    p.gol_darah = f.get("gol_darah") if f.get("gol_darah") in GOL_DARAH else "-"
    p.penjamin = f.get("penjamin") if f.get("penjamin") in PENJAMIN else "Umum"
    if "alergi" in f and not p.alergi_items:
        p.alergi = f.get("alergi", "").strip()[:255] or None
    p.riwayat_penyakit = f.get("riwayat_penyakit", "").strip()
    p.satusehat_ihs_id = f.get("satusehat_ihs_id", "").strip()[:64] or None


@app.route("/pasien/baru", methods=["GET", "POST"])
@izin_wajib("daftar_pasien")
def pasien_baru():
    if request.method == "POST":
        errors, lahir = _validasi_pasien(request.form)
        alergi_awal = None
        if request.form.get("alergi_zat", "").strip():
            err_alergi, alergi_awal = _baca_alergi({
                "zat": request.form.get("alergi_zat", ""),
                "kategori": request.form.get("alergi_kategori", "medication"),
                "reaksi": request.form.get("alergi_reaksi", ""),
                "tingkat_keparahan": request.form.get("alergi_keparahan", "sedang"),
                "kode_zat": request.form.get("alergi_kode", ""),
                "sistem_kode": request.form.get("alergi_sistem", SISTEM_SNOMED),
            })
            errors.extend(err_alergi)
        if not errors:
            p = Pasien(no_rm=buat_no_rm())
            _isi_pasien(p, request.form, lahir)
            db.session.add(p)
            db.session.flush()
            if alergi_awal:
                p.alergi_items.append(Alergi(pencatat_id=g.user.id, **alergi_awal))
                sinkron_kolom_alergi(p)
            db.session.commit()
            flash(f"Pasien {p.nama} tersimpan dengan nomor {p.no_rm}.", "success")
            return redirect(url_for("pasien_detail", id=p.id))
        for e in errors:
            flash(e, "danger")
    return render_template("pasien_form.html", pasien=None, form=request.form)


@app.route("/pasien/<int:id>")
@login_required
def pasien_detail(id):
    p = db.get_or_404(Pasien, id)
    return render_template("pasien_detail.html", pasien=p, mode_simulasi=not satusehat_siap())


@app.route("/pasien/<int:id>/alergi", methods=["POST"])
@izin_wajib("ubah_pasien")
def pasien_alergi_tambah(id):
    p = db.get_or_404(Pasien, id)
    errors, data = _baca_alergi(request.form)
    if errors:
        for e in errors:
            flash(e, "danger")
        return redirect(url_for("pasien_detail", id=p.id))
    duplikat = Alergi.query.filter(
        Alergi.pasien_id == p.id,
        func.lower(Alergi.zat) == data["zat"].lower(),
    ).first()
    if duplikat:
        for k, v in data.items():
            setattr(duplikat, k, v)
        duplikat.pencatat_id = g.user.id
        duplikat.dicatat_pada = datetime.now()
        pesan = f"Data alergi {data['zat']} diperbarui."
    else:
        p.alergi_items.append(Alergi(pencatat_id=g.user.id, **data))
        pesan = f"Alergi {data['zat']} ditambahkan ke rekam pasien."
    db.session.flush()
    sinkron_kolom_alergi(p)
    db.session.commit()
    flash(pesan, "success")
    return redirect(url_for("pasien_detail", id=p.id))


@app.route("/alergi/<int:id>/hapus", methods=["POST"])
@izin_wajib("ubah_pasien")
def alergi_hapus(id):
    item = db.get_or_404(Alergi, id)
    pasien = item.pasien
    zat = item.zat
    db.session.delete(item)
    db.session.flush()
    sinkron_kolom_alergi(pasien)
    db.session.commit()
    flash(f"Riwayat alergi {zat} dihapus.", "success")
    return redirect(url_for("pasien_detail", id=pasien.id))


@app.route("/alergi/<int:id>/kirim-satusehat", methods=["POST"])
@izin_wajib("ubah_pasien")
def alergi_kirim_satusehat(id):
    item = db.get_or_404(Alergi, id)
    pasien = item.pasien
    config = satusehat_config()
    rawat_aktif = pasien.rawat_aktif or (pasien.rawat[0] if pasien.rawat else None)
    dokter_ref = rawat_aktif.dokter if rawat_aktif else Dokter.query.first()
    encounter_id = rawat_aktif.satusehat_encounter_id if rawat_aktif else None
    simulasi = (not satusehat_siap()) or request.form.get("simulasi") == "1"

    if simulasi:
        patient_id = pasien.satusehat_ihs_id or f"SIM-PS-{pasien.id:04d}"
        practitioner_id = (dokter_ref.satusehat_ihs_id if dokter_ref and dokter_ref.satusehat_ihs_id
                           else f"SIM-DR-{(dokter_ref.id if dokter_ref else 1):04d}")
        org_id = config["organization_id"] or ORG_SIMULASI
        try:
            payload = build_allergy(item, patient_id, practitioner_id, org_id,
                                    encounter_id=encounter_id, simulation=True)
        except ValueError as exc:
            flash(f"Simulasi AllergyIntolerance gagal: {exc}", "danger")
            return redirect(url_for("pasien_detail", id=pasien.id))
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
        if item.satusehat_allergy_id and item.satusehat_hash == digest:
            flash("Data alergi belum berubah sejak pencatatan terakhir.", "success")
            return redirect(url_for("pasien_detail", id=pasien.id))
        item.satusehat_allergy_id = item.satusehat_allergy_id or f"SIM-ALG-{secrets.token_hex(5)}"
        item.satusehat_hash = digest
        item.satusehat_status = "simulasi"
        item.satusehat_dikirim_pada = datetime.now()
        item.satusehat_response = "Simulasi: AllergyIntolerance dibentuk di SIMRS, tidak dikirim ke server Kemenkes."
        db.session.commit()
        flash(f"AllergyIntolerance ({item.zat}) tercatat dalam mode simulasi.", "success")
        return redirect(url_for("pasien_detail", id=pasien.id))

    practitioner_ihs = dokter_ref.satusehat_ihs_id if dokter_ref else None
    wajib = {
        "IHS Number pasien": pasien.satusehat_ihs_id,
        "IHS Number praktisi": practitioner_ihs,
        "kode SNOMED CT / KFA alergen": item.kode_zat,
    }
    kurang = [k for k, v in wajib.items() if not v]
    if kurang:
        flash("Belum bisa mengirim alergi ke SATUSEHAT: " + ", ".join(kurang) + ".", "danger")
        return redirect(url_for("pasien_detail", id=pasien.id))
    enc_nyata = encounter_id if encounter_id and not encounter_id.startswith("SIM-") else None
    try:
        payload = build_allergy(item, pasien.satusehat_ihs_id, practitioner_ihs,
                                config["organization_id"], encounter_id=enc_nyata)
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
        if item.satusehat_allergy_id and not item.satusehat_allergy_id.startswith("SIM-") and item.satusehat_hash == digest:
            flash("Data alergi tidak berubah sejak pengiriman terakhir.", "success")
            return redirect(url_for("pasien_detail", id=pasien.id))
        token = get_access_token(config["client_id"], config["client_secret"], config["auth_url"])
        prev_id = None if (item.satusehat_allergy_id or "").startswith("SIM-") else item.satusehat_allergy_id
        status, response = send_allergy(payload, config["api_url"], token, resource_id=prev_id)
        item.satusehat_dikirim_pada = datetime.now()
        if status is not None and 200 <= status < 300:
            item.satusehat_allergy_id = response.get("id", prev_id)
            item.satusehat_hash = digest
            item.satusehat_status = "terkirim"
            item.satusehat_response = None
            flash(f"AllergyIntolerance ({item.zat}) berhasil dikirim ke SATUSEHAT.", "success")
        else:
            item.satusehat_status = "gagal"
            item.satusehat_response = f"HTTP {status or 'jaringan'}: {str(response)[:1000]}"
            flash(f"Pengiriman alergi gagal: {item.satusehat_response}", "danger")
    except (ValueError, RuntimeError) as exc:
        item.satusehat_status = "gagal"
        item.satusehat_dikirim_pada = datetime.now()
        item.satusehat_response = str(exc)[:1500]
        flash(f"Pengiriman alergi ke SATUSEHAT gagal: {exc}", "danger")
    db.session.commit()
    return redirect(url_for("pasien_detail", id=pasien.id))


@app.route("/pasien/<int:id>/ubah", methods=["GET", "POST"])
@izin_wajib("ubah_pasien")
def pasien_ubah(id):
    p = db.get_or_404(Pasien, id)
    if request.method == "POST":
        errors, lahir = _validasi_pasien(request.form)
        if not errors:
            _isi_pasien(p, request.form, lahir)
            db.session.commit()
            flash("Data pasien diperbarui.", "success")
            return redirect(url_for("pasien_detail", id=p.id))
        for e in errors:
            flash(e, "danger")
        return render_template("pasien_form.html", pasien=p, form=request.form)
    form = dict(nama=p.nama, jenis_kelamin=p.jenis_kelamin,
                tgl_lahir=p.tgl_lahir.isoformat(), alamat=p.alamat, telepon=p.telepon,
                gol_darah=p.gol_darah, penjamin=p.penjamin, alergi=p.alergi,
                riwayat_penyakit=p.riwayat_penyakit,
                satusehat_ihs_id=p.satusehat_ihs_id)
    return render_template("pasien_form.html", pasien=p, form=form)


@app.route("/pasien/<int:id>/ihs-simulasi", methods=["POST"])
@izin_wajib("ubah_pasien")
def pasien_ihs_simulasi(id):
    """Meniru pencarian IHS Number pasien di SATUSEHAT. Nomor dibuat dari data pasien di database sendiri."""
    p = db.get_or_404(Pasien, id)
    if p.satusehat_ihs_id:
        flash(f"{p.nama} sudah punya IHS Number: {p.satusehat_ihs_id}.", "warning")
    else:
        p.satusehat_ihs_id = f"SIM-PS-{p.id:04d}"
        db.session.commit()
        flash(f"\u2713 IHS Number {p.nama} ditemukan di SATUSEHAT (simulasi): {p.satusehat_ihs_id}. "
              "Nomor ini dipakai untuk mencatat kunjungan rawat inap pasien ini.", "success")
    return redirect(url_for("pasien_ubah", id=p.id))


@app.route("/pasien/<int:id>/hapus", methods=["POST"])
@admin_required
def pasien_hapus(id):
    p = db.get_or_404(Pasien, id)
    if p.rawat:
        flash("Pasien yang punya riwayat rawat inap tidak bisa dihapus.", "danger")
        return redirect(url_for("pasien_detail", id=id))
    db.session.delete(p)
    db.session.commit()
    flash("Data pasien dihapus.", "success")
    return redirect(url_for("pasien_list"))


# --------------------------------------------------------------------------
# Kamar & bed
# --------------------------------------------------------------------------
@app.route("/kamar")
@izin_wajib("kelola_master")
def kamar_list():
    q = request.args.get("q", "").strip()
    kelas = request.args.get("kelas", "")
    query = Kamar.query
    if q:
        query = query.filter(Kamar.nama.ilike(f"%{q}%"))
    if kelas in KELAS:
        query = query.filter(Kamar.kelas == kelas)
    return render_template("kamar_list.html", kamar=query.order_by(URUTAN_KELAS, Kamar.nama).all(),
                           q=q, kelas=kelas)


def _validasi_kamar(f, kamar_id=None):
    errors = []
    nama = f.get("nama", "").strip()
    if not nama:
        errors.append("Nama kamar wajib diisi.")
    else:
        dup = Kamar.query.filter(func.lower(Kamar.nama) == nama.lower())
        if kamar_id:
            dup = dup.filter(Kamar.id != kamar_id)
        if dup.first():
            errors.append("Nama kamar sudah dipakai. Gunakan nama lain.")
    if f.get("kelas") not in KELAS:
        errors.append("Pilih kelas kamar.")
    try:
        tarif = int(f.get("tarif", ""))
        if tarif <= 0:
            raise ValueError
    except ValueError:
        tarif = None
        errors.append("Tarif per hari harus berupa angka lebih dari 0.")
    return errors, nama, tarif


@app.route("/kamar/baru", methods=["GET", "POST"])
@admin_required
def kamar_baru():
    if request.method == "POST":
        errors, nama, tarif = _validasi_kamar(request.form)
        jumlah = request.form.get("jumlah_bed", type=int) or 0
        if not 1 <= jumlah <= 20:
            errors.append("Jumlah bed harus antara 1 dan 20.")
        if not errors:
            k = Kamar(nama=nama, kelas=request.form["kelas"], tarif=tarif,
                      satusehat_location_id=request.form.get("satusehat_location_id", "").strip()[:64] or None)
            k.beds = [Bed(nomor=i) for i in range(1, jumlah + 1)]
            db.session.add(k)
            db.session.commit()
            flash(f"Kamar {k.nama} dengan {jumlah} bed ditambahkan.", "success")
            return redirect(url_for("kamar_list"))
        for e in errors:
            flash(e, "danger")
    return render_template("kamar_form.html", kamar=None, form=request.form)


@app.route("/kamar/<int:id>/ubah", methods=["GET", "POST"])
@admin_required
def kamar_ubah(id):
    k = db.get_or_404(Kamar, id)
    if request.method == "POST":
        errors, nama, tarif = _validasi_kamar(request.form, k.id)
        if not errors:
            k.nama, k.kelas, k.tarif = nama, request.form["kelas"], tarif
            k.satusehat_location_id = request.form.get("satusehat_location_id", "").strip()[:64] or None
            db.session.commit()
            flash("Data kamar diperbarui. Pasien yang sudah masuk tetap memakai tarif lama.", "success")
            return redirect(url_for("kamar_list"))
        for e in errors:
            flash(e, "danger")
        return render_template("kamar_form.html", kamar=k, form=request.form)
    return render_template("kamar_form.html", kamar=k,
                           form=dict(nama=k.nama, kelas=k.kelas, tarif=k.tarif,
                                     satusehat_location_id=k.satusehat_location_id or ""))


@app.route("/kamar/<int:id>/location-simulasi", methods=["POST"])
@admin_required
def kamar_location_simulasi(id):
    """Meniru pendaftaran kamar ke SATUSEHAT. ID dibuat dari data kamar di database sendiri."""
    k = db.get_or_404(Kamar, id)
    if k.satusehat_location_id:
        flash(f"Kamar {k.nama} sudah punya ID Location: {k.satusehat_location_id}.", "warning")
    else:
        k.satusehat_location_id = f"SIM-LOC-{k.id:04d}"
        db.session.commit()
        flash(f"\u2713 Kamar {k.nama} sudah terdaftar di SATUSEHAT (simulasi). "
              f"ID Location: {k.satusehat_location_id}.", "success")
    return redirect(url_for("kamar_list"))


@app.route("/kamar/<int:id>/tambah-bed", methods=["POST"])
@admin_required
def bed_tambah(id):
    k = db.get_or_404(Kamar, id)
    nomor = max([b.nomor for b in k.beds], default=0) + 1
    db.session.add(Bed(kamar_id=k.id, nomor=nomor))
    db.session.commit()
    flash(f"Bed {nomor} ditambahkan ke {k.nama}.", "success")
    return redirect(url_for("kamar_list"))


@app.route("/bed/<int:id>/hapus", methods=["POST"])
@admin_required
def bed_hapus(id):
    b = db.get_or_404(Bed, id)
    if b.riwayat:
        flash("Bed yang pernah dipakai pasien tidak bisa dihapus.", "danger")
    else:
        db.session.delete(b)
        db.session.commit()
        flash("Bed dihapus.", "success")
    return redirect(url_for("kamar_list"))


# --------------------------------------------------------------------------
# Dokter
# --------------------------------------------------------------------------
@app.route("/dokter", methods=["GET", "POST"])
@izin_wajib("kelola_master")
def dokter_list():
    if request.method == "POST":
        if g.user.role != "admin":
            abort(403)
        nama = request.form.get("nama", "").strip()
        spesialis = request.form.get("spesialis", "").strip()
        if not nama or not spesialis:
            flash("Nama dan spesialis dokter wajib diisi.", "danger")
        else:
            db.session.add(Dokter(nama=nama, spesialis=spesialis))
            db.session.commit()
            flash(f"{nama} ditambahkan.", "success")
        return redirect(url_for("dokter_list"))
    q = request.args.get("q", "").strip()
    query = Dokter.query
    if q:
        like = f"%{q}%"
        query = query.filter(or_(Dokter.nama.ilike(like), Dokter.spesialis.ilike(like)))
    return render_template("dokter_list.html", dokter=query.order_by(Dokter.nama).all(), q=q)


@app.route("/dokter/<int:id>/ihs", methods=["POST"])
@izin_wajib("kelola_master")
def dokter_ihs(id):
    d = db.get_or_404(Dokter, id)
    d.satusehat_ihs_id = request.form.get("satusehat_ihs_id", "").strip()[:64] or None
    db.session.commit()
    flash(f"IHS Number {d.nama} disimpan.", "success")
    return redirect(url_for("dokter_list", q=request.args.get("q", "")))


@app.route("/dokter/<int:id>/ihs-simulasi", methods=["POST"])
@izin_wajib("kelola_master")
def dokter_ihs_simulasi(id):
    """Meniru pencarian IHS Number di SATUSEHAT. Nomor dibuat dari data dokter di database sendiri."""
    d = db.get_or_404(Dokter, id)
    if d.satusehat_ihs_id:
        flash(f"{d.nama} sudah punya IHS Number: {d.satusehat_ihs_id}.", "warning")
    else:
        d.satusehat_ihs_id = f"SIM-DR-{d.id:04d}"
        db.session.commit()
        flash(f"\u2713 IHS Number {d.nama} ditemukan di SATUSEHAT (simulasi): {d.satusehat_ihs_id}. "
              "Nomor ini dipakai untuk mencatat kunjungan pasien yang ditangani dokter ini.", "success")
    return redirect(url_for("dokter_list", q=request.args.get("q", "")))


@app.route("/dokter/<int:id>/hapus", methods=["POST"])
@admin_required
def dokter_hapus(id):
    d = db.get_or_404(Dokter, id)
    if d.rawat:
        flash("Dokter yang pernah menangani pasien tidak bisa dihapus.", "danger")
    else:
        db.session.delete(d)
        db.session.commit()
        flash("Dokter dihapus.", "success")
    return redirect(url_for("dokter_list"))


# --------------------------------------------------------------------------
# Master obat
# --------------------------------------------------------------------------
def _baca_obat(form, obat_id=None):
    nama = form.get("nama", "").strip()
    bentuk = form.get("bentuk", "").strip()
    kekuatan = form.get("kekuatan", "").strip()
    kode_kfa = form.get("kode_kfa", "").strip() or None
    aktif = form.get("aktif") == "1"
    errors = []
    if not nama:
        errors.append("Nama obat wajib diisi.")
    if not bentuk:
        errors.append("Bentuk obat wajib diisi.")
    if not kekuatan:
        errors.append("Kekuatan obat wajib diisi.")
    if len(nama) > 120 or len(bentuk) > 50 or len(kekuatan) > 50:
        errors.append("Nama, bentuk, atau kekuatan obat melebihi panjang maksimum.")
    if kode_kfa and len(kode_kfa) > 64:
        errors.append("Kode KFA tidak boleh lebih dari 64 karakter.")
    if kode_kfa:
        duplikat = Obat.query.filter(func.lower(Obat.kode_kfa) == kode_kfa.lower())
        if obat_id:
            duplikat = duplikat.filter(Obat.id != obat_id)
        if duplikat.first():
            errors.append("Kode KFA sudah digunakan obat lain.")
    return errors, dict(nama=nama, bentuk=bentuk, kekuatan=kekuatan,
                        kode_kfa=kode_kfa, aktif=aktif)


@app.route("/obat")
@izin_wajib("kelola_master")
def obat_list():
    q = request.args.get("q", "").strip()
    query = Obat.query
    if q:
        like = f"%{q}%"
        query = query.filter(or_(Obat.nama.ilike(like), Obat.bentuk.ilike(like),
                                 Obat.kekuatan.ilike(like), Obat.kode_kfa.ilike(like)))
    return render_template("obat_list.html", obat=query.order_by(Obat.nama, Obat.kekuatan).all(), q=q)


@app.route("/obat/baru", methods=["GET", "POST"])
@izin_wajib("kelola_master")
def obat_baru():
    if request.method == "POST":
        errors, data = _baca_obat(request.form)
        if not errors:
            db.session.add(Obat(**data))
            db.session.commit()
            flash(f"Obat {data['nama']} ditambahkan.", "success")
            return redirect(url_for("obat_list"))
        for error in errors:
            flash(error, "danger")
        return render_template("obat_form.html", obat=None, form=request.form)
    return render_template("obat_form.html", obat=None, form={"aktif": "1"})


@app.route("/obat/<int:id>/ubah", methods=["GET", "POST"])
@izin_wajib("kelola_master")
def obat_ubah(id):
    obat = db.get_or_404(Obat, id)
    if request.method == "POST":
        errors, data = _baca_obat(request.form, obat.id)
        if not errors:
            for key, value in data.items():
                setattr(obat, key, value)
            db.session.commit()
            flash(f"Data obat {obat.nama} diperbarui.", "success")
            return redirect(url_for("obat_list"))
        for error in errors:
            flash(error, "danger")
        return render_template("obat_form.html", obat=obat, form=request.form)
    return render_template("obat_form.html", obat=obat, form={
        "nama": obat.nama,
        "bentuk": obat.bentuk,
        "kekuatan": obat.kekuatan,
        "kode_kfa": obat.kode_kfa or "",
        "aktif": "1" if obat.aktif else "",
    })


# --------------------------------------------------------------------------
# Rawat inap
# --------------------------------------------------------------------------
@app.route("/rawat-inap")
@login_required
def rawat_list():
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "")
    dokter_id = request.args.get("dokter", type=int)
    page = request.args.get("page", 1, type=int)
    query = RawatInap.query.join(Pasien)
    if q:
        like = f"%{q}%"
        di_kamar = (db.session.query(RiwayatBed.rawat_id)
                    .join(Bed, RiwayatBed.bed_id == Bed.id)
                    .join(Kamar, Bed.kamar_id == Kamar.id)
                    .filter(RiwayatBed.selesai.is_(None), Kamar.nama.ilike(like)))
        query = query.filter(or_(Pasien.nama.ilike(like), Pasien.no_rm.ilike(like),
                                 RawatInap.no_rawat.ilike(like),
                                 RawatInap.diagnosa_awal.ilike(like),
                                 RawatInap.id.in_(di_kamar)))
    if status in ("dirawat", "pulang"):
        query = query.filter(RawatInap.status == status)
    if dokter_id:
        query = query.filter(RawatInap.dokter_id == dokter_id)
    pagination = query.order_by(RawatInap.tgl_masuk.desc()).paginate(
        page=page, per_page=10, error_out=False)
    return render_template("rawat_list.html", pagination=pagination, q=q, status=status,
                           dokter_id=dokter_id, dokter=Dokter.query.order_by(Dokter.nama).all())


@app.route("/rawat-inap/baru", methods=["GET", "POST"])
@izin_wajib("admisi")
def rawat_baru():
    dirawat_ids = db.session.query(RawatInap.pasien_id).filter(RawatInap.status == "dirawat")
    pasien_opts = Pasien.query.filter(~Pasien.id.in_(dirawat_ids)).order_by(Pasien.nama).all()
    dokter_opts = Dokter.query.order_by(Dokter.nama).all()
    icd_opts = Icd10.query.order_by(Icd10.kode).all()

    if request.method == "POST":
        f = request.form
        errors = []
        pasien = next((p for p in pasien_opts if str(p.id) == f.get("pasien_id")), None)
        dokter = db.session.get(Dokter, f.get("dokter_id", type=int)) if f.get("dokter_id") else None
        bed = db.session.get(Bed, f.get("bed_id", type=int)) if f.get("bed_id") else None
        masuk = parse_dt(f.get("tgl_masuk"))
        kode_icd = f.get("kode_icd", "").strip().upper()
        icd_obj = Icd10.query.filter_by(kode=kode_icd).first() if kode_icd else None
        catatan = f.get("catatan", "").strip()
        if not pasien:
            errors.append("Pilih pasien. Pasien yang sedang dirawat tidak bisa diterima lagi.")
        if not dokter:
            errors.append("Pilih dokter penanggung jawab.")
        if not bed or bed.aktif:
            errors.append("Pilih bed yang masih kosong.")
        if not masuk:
            errors.append("Tanggal dan jam masuk tidak valid.")
        elif masuk > datetime.now() + timedelta(minutes=5):
            errors.append("Waktu masuk tidak boleh di masa depan.")
        if not icd_obj:
            errors.append("Pilih kode diagnosis awal dari daftar master ICD-10.")
        if not errors:
            diagnosa = (f"{icd_obj.kode} - {icd_obj.nama}; {catatan}" if catatan
                        else f"{icd_obj.kode} - {icd_obj.nama}")[:255]
            tarif = bed.kamar.tarif
            r = RawatInap(no_rawat=buat_no_rawat(), pasien=pasien, dokter=dokter,
                          tgl_masuk=masuk, kode_icd=icd_obj.kode,
                          diagnosa_awal=diagnosa, status="dirawat")
            r.riwayat_bed.append(RiwayatBed(bed=bed, mulai=masuk, tarif=tarif))
            db.session.add(r)
            db.session.commit()
            flash(f"{pasien.nama} diterima di {bed.label}.", "success")
            sesuai = [icd_obj.bidang] if icd_obj.bidang else []
            if pasien.umur < 18 and sesuai and sesuai[0] not in ("Anak", "Dokter Umum"):
                sesuai.insert(0, "Anak")
            if sesuai and icd_obj.bidang != "Dokter Umum" and dokter.spesialis not in sesuai:
                flash(f"Catatan: diagnosis \"{icd_obj.kode} - {icd_obj.nama}\" umumnya sesuai bidang "
                      f"{', '.join(sesuai)}, sedangkan {dokter.nama} adalah dokter {dokter.spesialis}. "
                      "Pastikan pilihan dokter penanggung jawab ini memang disengaja.", "warning")
            sinkron_encounter(r)
            return redirect(url_for("rawat_detail", id=r.id))
        for e in errors:
            flash(e, "danger")
        form = f
    else:
        form = dict(pasien_id=request.args.get("pasien_id", ""),
                    bed_id=request.args.get("bed_id", ""),
                    tgl_masuk=dt_input(datetime.now()))
    return render_template("rawat_form.html", form=form, pasien_opts=pasien_opts,
                           dokter_opts=dokter_opts, kamar_opts=kamar_tersedia(),
                           icd_opts=icd_opts, kondisi_per_bidang=KONDISI_PER_BIDANG)


@app.route("/rawat-inap/<int:id>")
@login_required
def rawat_detail(id):
    r = db.get_or_404(RawatInap, id)
    return render_template("rawat_detail.html", r=r, kamar_opts=kamar_tersedia(),
                           sekarang=dt_input(datetime.now()), syarat_ss=syarat_encounter(r),
                           pratinjau_ss=pratinjau_teks(r), mode_simulasi=not satusehat_siap(),
                           jenis_lab=JenisLab.query.order_by(JenisLab.nama).all(),
                           obat_opts=Obat.query.filter_by(aktif=True).order_by(Obat.nama).all(),
                           satusehat_resep_siap=satusehat_siap(),
                           radiologi=konteks_radiologi(r))


def _dokter_terkait_radiologi(o, user):
    """Dokter pemesan atau DPJP pasien."""
    if not user or user.role != "dokter":
        return False
    if o.pemesan_id == user.id or o.pemesan_nama == user.nama:
        return True
    return bool(o.rawat.dokter and o.rawat.dokter.nama == user.nama)


def akses_radiologi(o, user=None):
    """Aturan: dokter lain tidak melihat order, admin hanya status, perawat dan dokter terkait melihat hasil."""
    user = user or g.user
    peran = user.role if user else None
    terkait = _dokter_terkait_radiologi(o, user)
    selesai = o.tahap == 4 and not o.dibatalkan
    return {
        "lihat_order": peran in ("admin", "perawat") or terkait,
        "lihat_hasil": selesai and (peran == "perawat" or terkait),
        "terkait": terkait,
        "pemesan": peran == "dokter" and (o.pemesan_id == user.id or o.pemesan_nama == user.nama),
    }


def buat_no_radiologi(waktu):
    awal = f"RAD-{waktu:%Y%m%d}-"
    n = OrderRadiologi.query.filter(OrderRadiologi.no_order.like(awal + "%")).count()
    return f"{awal}{n + 1:03d}"


def gambar_tersedia(path):
    return bool(path) and os.path.exists(os.path.join(app.static_folder, path))


def jalankan_radiologi(o, kini=None):
    """Simulasi kerja unit Radiologi menurut waktu: tahap maju sendiri, tanpa tombol.

    Tahap Diperiksa baru terjadi setelah perawat menandai pasien siap diantar.
    Waktu yang dicatat adalah waktu kejadiannya, bukan waktu halaman dibuka. Mengembalikan True bila ada perubahan.
    """
    if o.dibatalkan or o.tahap >= 4 or not o.waktu_dipesan:
        return False
    kini = kini or datetime.now()
    terima, slot, baca = durasi_radiologi(o.pemeriksaan, o.urgensi)
    awal = o.tahap
    if o.tahap == 0 and kini >= o.waktu_dipesan + terima:
        o.tahap, o.waktu_dijadwalkan = 1, o.waktu_dipesan + terima
    if o.tahap >= 1 and not o.jadwal:
        o.jadwal = o.waktu_dipesan + slot
    if o.tahap == 1 and o.siap_pada:
        periksa = max(o.jadwal, o.siap_pada + timedelta(minutes=MENIT_ANTAR))
        if kini >= periksa:
            o.tahap, o.waktu_diperiksa = 2, periksa
    if o.tahap == 2 and kini >= o.waktu_diperiksa + timedelta(minutes=MENIT_DINILAI):
        o.tahap, o.waktu_dinilai = 3, o.waktu_diperiksa + timedelta(minutes=MENIT_DINILAI)
    if o.tahap == 3 and kini >= o.waktu_diperiksa + baca:
        o.tahap, o.waktu_hasil, o.radiolog = 4, o.waktu_diperiksa + baca, RADIOLOG_CONTOH
        if o.pemeriksaan.startswith("Rontgen"):
            contoh = GAMBAR_CONTOH["ccby"]
            o.gambar, o.kesimpulan, o.sumber_gambar = contoh["file"], contoh["kesimpulan"], contoh["sumber"]
        else:
            o.kesimpulan = "Gambar dan kesimpulan lengkap dibuka di sistem Radiologi."
    return o.tahap != awal


def perkiraan_hasil_radiologi(o, kini=None):
    """Perkiraan waktu hasil keluar, atau None bila order selesai atau dibatalkan."""
    if o.dibatalkan or o.tahap >= 4 or not o.waktu_dipesan:
        return None
    kini = kini or datetime.now()
    _, slot, baca = durasi_radiologi(o.pemeriksaan, o.urgensi)
    if o.waktu_diperiksa:
        return o.waktu_diperiksa + baca
    jadwal = o.jadwal or o.waktu_dipesan + slot
    return max(jadwal, (o.siap_pada or kini) + timedelta(minutes=MENIT_ANTAR)) + baca


def konteks_radiologi(r):
    """Data panel radiologi untuk pengguna yang sedang login."""
    orders = []
    perawat = g.user.role == "perawat"
    kini = datetime.now()
    if any([jalankan_radiologi(o, kini) for o in r.order_radiologi]):
        db.session.commit()
    for o in r.order_radiologi:
        a = akses_radiologi(o)
        if not a["lihat_order"]:
            continue
        dilihat = o.dilihat_dict
        baru = a["terkait"] and o.tahap == 4 and not o.dibatalkan and g.user.nama not in dilihat
        perlu_siap = not o.dibatalkan and o.tahap == 1 and not o.siap_pada
        kat = katalog_radiologi(o.pemeriksaan) or {}
        orders.append({
            "o": o, "akses": a, "baru": baru, "aksi": baru or (perawat and perlu_siap),
            "langkah": langkah_radiologi(o.tahap, o.dibatalkan, bool(o.siap_pada), perawat, baru),
            "persiapan": kat.get("persiapan", ""), "bisa_siap": perawat and perlu_siap,
            "bisa_batal": a["pemesan"] and not o.dibatalkan and o.tahap < 2,
            "ada_gambar": gambar_tersedia(o.gambar), "dilihat": dilihat,
            "perkiraan": perkiraan_hasil_radiologi(o, kini),
            "tunggu_perawat": not o.dibatalkan and o.tahap <= 1 and not o.siap_pada,
            "riwayat": [(TAHAP_RADIOLOGI[i], w) for i, w in enumerate(o.waktu_tahap) if w],
        })
    orders.sort(key=lambda x: 0 if x["aksi"] else 1)
    p = r.pasien
    return {"orders": orders, "katalog": KATALOG_RADIOLOGI, "tahap": TAHAP_RADIOLOGI,
            "status_hamil": STATUS_HAMIL,
            "tanya_hamil": p.jenis_kelamin == "P" and 10 <= p.umur <= 55}


def _ambil_order_radiologi(id):
    o = db.get_or_404(OrderRadiologi, id)
    if jalankan_radiologi(o):
        db.session.commit()
    return o, url_for("rawat_detail", id=o.rawat_id) + "#radiologi"


@app.route("/rawat-inap/<int:id>/radiologi", methods=["POST"])
@izin_wajib("order_radiologi")
def radiologi_order(id):
    r = db.get_or_404(RawatInap, id)
    tujuan = url_for("rawat_detail", id=id) + "#radiologi"
    if r.status != "dirawat":
        flash("Order radiologi hanya untuk pasien yang sedang dirawat.", "danger")
        return redirect(tujuan)
    f = request.form
    nama = f.get("pemeriksaan", "")
    alasan = f.get("alasan", "").strip()[:255]
    urgensi = f.get("urgensi") if f.get("urgensi") in URGENSI_RADIOLOGI else "Biasa"
    hamil = f.get("status_hamil") or None
    wajib_hamil = perlu_status_hamil(nama, r.pasien.jenis_kelamin, r.pasien.umur)
    errors = []
    if not katalog_radiologi(nama):
        errors.append("Pilih jenis pemeriksaan radiologi.")
    if not alasan:
        errors.append("Isi alasan pemeriksaan (keterangan klinis).")
    if wajib_hamil and hamil not in STATUS_HAMIL:
        errors.append("Isi status kehamilan pasien.")
    if errors:
        for e in errors:
            flash(e, "danger")
        return redirect(tujuan)
    kini = datetime.now()
    o = OrderRadiologi(rawat=r, no_order=buat_no_radiologi(kini), pemeriksaan=nama, urgensi=urgensi,
                       alasan=alasan, status_hamil=hamil if wajib_hamil else None,
                       pemesan_id=g.user.id, pemesan_nama=g.user.nama, waktu_dipesan=kini,
                       # Permintaan pemeriksaan (ServiceRequest) tercatat otomatis, mode simulasi.
                       satusehat_service_request_id="SIM-SR-" + secrets.token_hex(5),
                       satusehat_status="simulasi")
    db.session.add(o)
    db.session.commit()
    flash(f"Order {o.pemeriksaan} ({o.no_order}) dikirim ke unit Radiologi.", "success")
    return redirect(tujuan)


@app.route("/radiologi/<int:id>/batal", methods=["POST"])
@login_required
def radiologi_batal(id):
    o, tujuan = _ambil_order_radiologi(id)
    if not akses_radiologi(o)["pemesan"]:
        abort(403)
    if o.dibatalkan or o.tahap >= 2:
        flash("Order tidak bisa dibatalkan karena pasien sudah diperiksa.", "warning")
    else:
        o.dibatalkan = True
        db.session.commit()
        flash(f"Order {o.no_order} dibatalkan.", "success")
    return redirect(tujuan)


@app.route("/radiologi/<int:id>/siap", methods=["POST"])
@izin_wajib("siapkan_radiologi")
def radiologi_siap(id):
    o, tujuan = _ambil_order_radiologi(id)
    if o.dibatalkan or o.tahap != 1 or o.siap_pada:
        flash("Order ini tidak sedang menunggu persiapan pasien.", "warning")
    else:
        o.siap_oleh, o.siap_pada = g.user.nama, datetime.now()
        db.session.commit()
        flash("Pasien ditandai siap diantar ke Radiologi.", "success")
    return redirect(tujuan)


@app.route("/radiologi/<int:id>/dilihat", methods=["POST"])
@login_required
def radiologi_dilihat(id):
    o, tujuan = _ambil_order_radiologi(id)
    if not akses_radiologi(o)["terkait"] or o.tahap != 4:
        abort(403)
    d = o.dilihat_dict
    d[g.user.nama] = f"{datetime.now():%d/%m/%Y %H:%M}"
    o.dilihat = json.dumps(d)
    db.session.commit()
    return redirect(tujuan)


@app.route("/radiologi/<int:id>/cetak")
@login_required
def radiologi_cetak(id):
    o, _ = _ambil_order_radiologi(id)
    if not akses_radiologi(o)["lihat_hasil"]:
        abort(403)
    return render_template("radiologi_cetak.html", o=o, r=o.rawat, ada_gambar=gambar_tersedia(o.gambar))


@app.route("/rawat-inap/<int:id>/resep", methods=["POST"])
@izin_wajib("buat_resep")
def resep_baru(id):
    rawat = db.get_or_404(RawatInap, id)
    if rawat.status != "dirawat":
        flash("Resep baru hanya bisa dibuat untuk pasien yang sedang dirawat.", "danger")
        return redirect(url_for("rawat_detail", id=id))

    obat_baru = None
    mode_obat = request.form.get("mode_obat", "katalog")
    if mode_obat == "baru":
        form_obat = request.form.to_dict()
        form_obat["aktif"] = "1"
        errors, obat_baru = _baca_obat(form_obat)
        if not errors:
            duplikat = Obat.query.filter(
                func.lower(Obat.nama) == obat_baru["nama"].lower(),
                func.lower(Obat.bentuk) == obat_baru["bentuk"].lower(),
                func.lower(Obat.kekuatan) == obat_baru["kekuatan"].lower(),
            ).first()
            if duplikat:
                errors.append("Obat tersebut sudah ada di master; pilih dari katalog.")
        if errors:
            for error in errors:
                flash(error, "danger")
            return redirect(url_for("rawat_detail", id=id))
        obat = None
    elif mode_obat == "katalog":
        obat = db.session.get(Obat, request.form.get("obat_id", type=int))
        if not obat or not obat.aktif:
            flash("Pilih obat aktif dari master obat atau pilih tambah obat baru.", "danger")
            return redirect(url_for("rawat_detail", id=id))
    else:
        flash("Pilih sumber obat yang valid.", "danger")
        return redirect(url_for("rawat_detail", id=id))

    try:
        dosis = float(request.form.get("dosis", "").strip().replace(",", "."))
        frekuensi = int(request.form.get("frekuensi", ""))
        jumlah = int(request.form.get("jumlah", ""))
    except (TypeError, ValueError):
        flash("Dosis, frekuensi, dan jumlah harus berupa angka yang valid.", "danger")
        return redirect(url_for("rawat_detail", id=id))
    if not math.isfinite(dosis) or not 0 < dosis <= 100000:
        flash("Dosis harus lebih dari 0 dan tidak melebihi 100.000.", "danger")
        return redirect(url_for("rawat_detail", id=id))
    if not 1 <= frekuensi <= 24:
        flash("Frekuensi harus antara 1 dan 24 kali per hari.", "danger")
        return redirect(url_for("rawat_detail", id=id))
    if not 1 <= jumlah <= 100000:
        flash("Jumlah obat harus antara 1 dan 100.000.", "danger")
        return redirect(url_for("rawat_detail", id=id))
    satuan_dosis = request.form.get("satuan_dosis", "")
    rute = request.form.get("rute", "")
    if satuan_dosis not in SATUAN_DOSIS:
        flash("Pilih satuan dosis yang valid.", "danger")
        return redirect(url_for("rawat_detail", id=id))
    if rute not in {value for value, _ in RUTE_OBAT}:
        flash("Pilih rute pemberian obat yang valid.", "danger")
        return redirect(url_for("rawat_detail", id=id))

    aturan_pakai = request.form.get("aturan_pakai", "").strip()
    if len(aturan_pakai) > 255:
        flash("Aturan pakai tidak boleh lebih dari 255 karakter.", "danger")
        return redirect(url_for("rawat_detail", id=id))
    if obat_baru:
        obat = Obat(**obat_baru)
        db.session.add(obat)
        db.session.flush()
    item = ResepItem(
        rawat=rawat,
        obat=obat,
        penulis_id=g.user.id,
        dosis=dosis,
        satuan_dosis=satuan_dosis,
        rute=rute,
        frekuensi=frekuensi,
        jumlah=jumlah,
        aturan_pakai=aturan_pakai or None,
    )
    db.session.add(item)
    db.session.commit()
    if obat_baru:
        flash(f"Obat {obat.nama} ditambahkan ke master.", "success")
    flash(f"Resep {obat.nama} berhasil disimpan.", "success")
    warning = peringatan_alergi_obat(rawat.pasien.alergi, obat)
    if warning:
        flash(warning, "warning")
    return redirect(url_for("rawat_detail", id=id))


@app.route("/rawat-inap/<int:id>/lab/order", methods=["POST"])
@izin_wajib("order_lab")
def lab_order_baru(id):
    r = db.get_or_404(RawatInap, id)
    if r.status != "dirawat":
        flash("Order laboratorium hanya bisa dibuat untuk pasien yang sedang dirawat.", "danger")
        return redirect(url_for("rawat_detail", id=id))
    try:
        ids = [int(value) for value in request.form.getlist("jenis_lab_ids")]
    except ValueError:
        flash("Pilih pemeriksaan laboratorium yang valid.", "danger")
        return redirect(url_for("rawat_detail", id=id))
    if not ids or len(ids) != len(set(ids)):
        flash("Pilih minimal satu pemeriksaan laboratorium tanpa pilihan ganda.", "danger")
        return redirect(url_for("rawat_detail", id=id))
    jenis_lab = JenisLab.query.filter(JenisLab.id.in_(ids)).all()
    if len(jenis_lab) != len(ids):
        flash("Satu atau lebih pemeriksaan laboratorium tidak ditemukan.", "danger")
        return redirect(url_for("rawat_detail", id=id))
    waktu = datetime.now()
    db.session.add_all([
        OrderLab(rawat=r, jenis_lab=jenis, pemesan_id=g.user.id,
                 waktu_order=waktu, status="menunggu")
        for jenis in jenis_lab
    ])
    db.session.commit()
    flash(f"{len(jenis_lab)} pemeriksaan laboratorium berhasil diorder.", "success")
    return redirect(url_for("rawat_detail", id=id))


@app.route("/order-lab/<int:id>/hasil", methods=["POST"])
@izin_wajib("isi_hasil_lab")
def lab_hasil_simpan(id):
    order = db.get_or_404(OrderLab, id)
    if order.status != "menunggu":
        flash("Hasil order ini sudah tersimpan dan tidak dapat diubah.", "danger")
        return redirect(url_for("rawat_detail", id=order.rawat_id))
    try:
        hasil = float(request.form.get("hasil", "").strip().replace(",", "."))
    except ValueError:
        hasil = None
    if hasil is None or not math.isfinite(hasil):
        flash("Hasil pemeriksaan harus berupa angka yang valid.", "danger")
        return redirect(url_for("rawat_detail", id=order.rawat_id))
    order.hasil = hasil
    order.waktu_hasil = datetime.now()
    order.pengisi_id = g.user.id
    order.status = "selesai"
    db.session.commit()
    flash(f"Hasil {order.jenis_lab.nama} berhasil disimpan.", "success")
    return redirect(url_for("rawat_detail", id=order.rawat_id))


def _kirim_resource_satusehat(resource, config, token, resource_id=None):
    status, response = send_resource(resource, config["api_url"], token,
                                     resource_id=resource_id)
    if status is None or not 200 <= status < 300:
        detail = response.get("error", response) if isinstance(response, dict) else response
        raise RuntimeError(f"HTTP {status or 'jaringan'}: {str(detail)[:1000]}")
    if isinstance(response, dict):
        remote_id = response.get("id") or resource_id
    else:
        remote_id = resource_id
    if not remote_id:
        raise RuntimeError("SATUSEHAT menerima resource tanpa mengembalikan ID resource.")
    return remote_id


@app.route("/resep/<int:id>/kirim-satusehat", methods=["POST"])
@izin_wajib("kirim_resep")
def resep_kirim_satusehat(id):
    item = db.get_or_404(ResepItem, id)
    rawat = item.rawat
    config = satusehat_config()
    required = {
        "IHS Number pasien": rawat.pasien.satusehat_ihs_id,
        "IHS Number dokter": rawat.dokter.satusehat_ihs_id,
        "ID Encounter": rawat.satusehat_encounter_id,
        "ID Organization": config["organization_id"],
        "client ID": config["client_id"],
        "client secret": config["client_secret"],
        "kode KFA obat": item.obat.kode_kfa,
    }
    missing = [label for label, value in required.items() if not value]
    if rawat.satusehat_encounter_id and rawat.satusehat_encounter_id.startswith("SIM-"):
        missing.append("ID Encounter SATUSEHAT asli (bukan simulasi)")
    if missing:
        flash("Belum bisa mengirim resep: " + ", ".join(missing) + ".", "danger")
        return redirect(url_for("rawat_detail", id=rawat.id))
    if rawat.status != "dirawat":
        flash("Resep hanya bisa dikirim untuk pasien yang masih dirawat.", "danger")
        return redirect(url_for("rawat_detail", id=rawat.id))

    if item.satusehat_medication_id and item.satusehat_medication_id.startswith("SIM-"):
        item.satusehat_medication_id = None
    if (item.satusehat_medication_request_id
            and item.satusehat_medication_request_id.startswith("SIM-")):
        item.satusehat_medication_request_id = None
    item.satusehat_dikirim_pada = datetime.now()
    try:
        token = get_access_token(config["client_id"], config["client_secret"], config["auth_url"])
        medication = build_medication(item.obat)
        item.satusehat_medication_id = _kirim_resource_satusehat(
            medication, config, token, item.satusehat_medication_id
        )
        item.satusehat_status = "sebagian"
        db.session.commit()
        medication_request = build_medication_request(
            item, rawat.pasien.satusehat_ihs_id, rawat.satusehat_encounter_id,
            rawat.dokter.satusehat_ihs_id, config["organization_id"],
            item.satusehat_medication_id,
        )
        item.satusehat_medication_request_id = _kirim_resource_satusehat(
            medication_request, config, token, item.satusehat_medication_request_id
        )
        item.satusehat_status = "terkirim"
        item.satusehat_response = None
        db.session.commit()
        flash("Medication dan MedicationRequest berhasil dikirim ke SATUSEHAT.", "success")
    except (ValueError, RuntimeError) as exc:
        item.satusehat_status = (
            "sebagian" if item.satusehat_medication_id else "gagal"
        )
        item.satusehat_response = str(exc)[:2000]
        db.session.commit()
        flash(f"Pengiriman resep ke SATUSEHAT gagal: {exc}", "danger")
    return redirect(url_for("rawat_detail", id=rawat.id))


@app.route("/resep/<int:id>/simulasi-satusehat", methods=["POST"])
@izin_wajib("kirim_resep")
def resep_simulasi_satusehat(id):
    item = db.get_or_404(ResepItem, id)
    rawat = item.rawat
    if rawat.status != "dirawat":
        flash("Simulasi resep hanya bisa dilakukan untuk pasien yang masih dirawat.", "danger")
        return redirect(url_for("rawat_detail", id=rawat.id))
    if item.satusehat_status in {"terkirim", "sebagian"}:
        flash(
            "Resep sudah memiliki pengiriman SATUSEHAT nyata; simulasi tidak mengubah statusnya.",
            "warning",
        )
        return redirect(url_for("rawat_detail", id=rawat.id))

    medication_id = f"SIM-MED-{secrets.token_hex(6)}"
    medication_request_id = f"SIM-MREQ-{secrets.token_hex(6)}"
    config = satusehat_config()
    patient_id = rawat.pasien.satusehat_ihs_id or f"SIM-PATIENT-{rawat.pasien_id}"
    encounter_id = rawat.satusehat_encounter_id or f"SIM-ENCOUNTER-{rawat.id}"
    practitioner_id = rawat.dokter.satusehat_ihs_id or f"SIM-PRACTITIONER-{rawat.dokter_id}"
    organization_id = config["organization_id"] or "SIM-ORGANIZATION"
    try:
        build_medication(item.obat, simulation=True)
        build_medication_request(
            item, patient_id, encounter_id, practitioner_id, organization_id,
            medication_id,
        )
    except ValueError as exc:
        flash(f"Simulasi resep gagal: {exc}", "danger")
        return redirect(url_for("rawat_detail", id=rawat.id))

    item.satusehat_medication_id = medication_id
    item.satusehat_medication_request_id = medication_request_id
    item.satusehat_status = "simulasi"
    item.satusehat_response = (
        "SIMULASI LOKAL: Medication dan MedicationRequest dibentuk di SIMRS. "
        "Data tidak dikirim ke SATUSEHAT."
    )
    db.session.commit()
    flash("Simulasi selesai; tidak ada data yang dikirim ke SATUSEHAT.", "success")
    return redirect(url_for("rawat_detail", id=rawat.id))


@app.route("/order-lab/<int:id>/kirim-satusehat", methods=["POST"])
@izin_wajib("kirim_lab")
def lab_kirim_satusehat(id):
    order = db.get_or_404(OrderLab, id)
    r = order.rawat
    config = satusehat_config()
    required = {
        "IHS Number pasien": r.pasien.satusehat_ihs_id,
        "IHS Number dokter": r.dokter.satusehat_ihs_id,
        "ID Encounter": r.satusehat_encounter_id,
        "ID Organization": config["organization_id"],
        "client ID": config["client_id"],
        "client secret": config["client_secret"],
    }
    missing = [label for label, value in required.items() if not value]
    if missing or (r.satusehat_encounter_id or "").startswith("SIM-"):
        if (r.satusehat_encounter_id or "").startswith("SIM-"):
            missing.append("ID Encounter SATUSEHAT asli (bukan simulasi)")
        flash("Belum bisa mengirim order lab: " + ", ".join(missing) + ".", "danger")
        return redirect(url_for("rawat_detail", id=r.id))

    order.satusehat_dikirim_pada = datetime.now()
    try:
        token = get_access_token(config["client_id"], config["client_secret"], config["auth_url"])
        service_request = build_service_request(
            order, r.pasien.satusehat_ihs_id, r.satusehat_encounter_id,
            r.dokter.satusehat_ihs_id, config["organization_id"],
        )
        order.satusehat_service_request_id = _kirim_resource_satusehat(
            service_request, config, token, order.satusehat_service_request_id
        )
        if order.status == "selesai":
            observation = build_lab_observation(
                order, r.pasien.satusehat_ihs_id, r.satusehat_encounter_id,
                r.dokter.satusehat_ihs_id, config["organization_id"],
                order.satusehat_service_request_id,
            )
            order.satusehat_observation_id = _kirim_resource_satusehat(
                observation, config, token, order.satusehat_observation_id
            )
            report = build_diagnostic_report(
                order, r.pasien.satusehat_ihs_id, r.satusehat_encounter_id,
                order.satusehat_observation_id, order.satusehat_service_request_id,
                r.dokter.satusehat_ihs_id, config["organization_id"],
            )
            order.satusehat_diagnostic_report_id = _kirim_resource_satusehat(
                report, config, token, order.satusehat_diagnostic_report_id
            )
        order.satusehat_status = "terkirim"
        order.satusehat_response = None
        db.session.commit()
        pesan = ("Order dan hasil laboratorium berhasil dikirim ke SATUSEHAT."
                 if order.status == "selesai"
                 else "Order ServiceRequest berhasil dikirim ke SATUSEHAT.")
        flash(pesan, "success")
    except (ValueError, RuntimeError) as exc:
        order.satusehat_status = (
            "sebagian" if order.satusehat_service_request_id else "gagal"
        )
        order.satusehat_response = str(exc)[:2000]
        db.session.commit()
        flash(f"Pengiriman laboratorium ke SATUSEHAT gagal: {exc}", "danger")
    return redirect(url_for("rawat_detail", id=r.id))


# --------------------------------------------------------------------------
# SATUSEHAT: Encounter rawat inap
# --------------------------------------------------------------------------
def satusehat_siap():
    c = satusehat_config()
    return all((c["client_id"], c["client_secret"], c["organization_id"]))


def ke_utc(d):
    """Waktu di SIMRS disimpan sebagai WIB tanpa zona. SATUSEHAT meminta UTC (+00:00)."""
    return (d - timedelta(hours=7)).strftime("%Y-%m-%dT%H:%M:%S+00:00") if d else None


def syarat_encounter(r):
    """Daftar cek syarat pengiriman yang ditampilkan di panel Kunjungan SATUSEHAT."""
    kamar = []
    for rb in r.riwayat_bed:
        if rb.bed.kamar not in kamar:
            kamar.append(rb.bed.kamar)
    nama_kamar = ", ".join(k.nama for k in kamar)
    return [  # (teks bila sudah, teks bila belum, terpenuhi, tautan perbaikan)
        ("IHS Number pasien sudah ada", "IHS Number pasien belum diisi",
         bool(r.pasien.satusehat_ihs_id), url_for("pasien_ubah", id=r.pasien_id) if bisa("ubah_pasien") else None),
        (f"IHS Number dokter DPJP ({r.dokter.nama}) sudah ada", f"IHS Number dokter DPJP ({r.dokter.nama}) belum diisi admin",
         bool(r.dokter.satusehat_ihs_id), url_for("dokter_list") if bisa("kelola_master") else None),
        (f"ID Location kamar {nama_kamar} sudah ada", f"ID Location kamar {nama_kamar} belum diisi admin",
         all(k.satusehat_location_id for k in kamar), url_for("kamar_list") if bisa("kelola_master") else None),
        ("Akun SATUSEHAT rumah sakit sudah diatur" if satusehat_siap() else
         "Mode simulasi: data dibentuk dan dicatat di SIMRS, tidak dikirim ke server Kemenkes",
         "", True, None),
    ]


def data_encounter(r):
    """Kumpulkan data rawat inap menjadi bentuk yang dipahami build_encounter()."""
    selesai = r.tgl_keluar if r.status == "pulang" else None
    lama_jam = ((selesai or datetime.now()) - r.tgl_masuk).total_seconds() / 3600
    return {
        "no_rawat": r.no_rawat,
        "patient_id": r.pasien.satusehat_ihs_id,
        "patient_name": r.pasien.nama,
        "practitioner_id": r.dokter.satusehat_ihs_id,
        "practitioner_name": r.dokter.nama,
        "mulai": ke_utc(r.tgl_masuk),
        "selesai": ke_utc(selesai),
        "cara_pulang": r.cara_pulang,
        "lama_jam": lama_jam,
        "lokasi": [{
            "location_id": rb.bed.kamar.satusehat_location_id,
            "nama": rb.bed.label,
            "kelas": rb.bed.kamar.kelas,
            "mulai": ke_utc(rb.mulai),
            "selesai": ke_utc(rb.selesai),
        } for rb in r.riwayat_bed],
    }


ORG_SIMULASI = "ORG-SIMULASI"


def pratinjau_encounter(r):
    """(encounter, pesan_error) untuk ditampilkan di panel. Tidak mengirim apa pun."""
    org = satusehat_config()["organization_id"] or ORG_SIMULASI
    try:
        return build_encounter(data_encounter(r), org), None
    except ValueError as exc:
        return None, str(exc)


def ringkasan_encounter(r, encounter):
    """Hanya yang ditambahkan untuk SATUSEHAT (nomor IHS dan kode). Nama pasien, dokter, kamar,
    dan waktu tidak diulang karena sudah tampil di kotak Ringkasan."""
    status = {"in-progress": "Sedang dirawat", "finished": "Selesai, pasien pulang"}
    baris = [
        ("IHS Number pasien", r.pasien.satusehat_ihs_id),
        ("IHS Number dokter DPJP", r.dokter.satusehat_ihs_id),
        ("Status kunjungan", f"{status.get(encounter['status'], encounter['status'])} \u2192 kode {encounter['status']}"),
    ]
    for rb, lok in zip(r.riwayat_bed, encounter["location"]):
        kelas = lok["extension"][0]["extension"]
        kode_kelas = kelas[0]["valueCodeableConcept"]["coding"][0]
        perubahan = kelas[1]["valueCodeableConcept"]["coding"][0]
        id_lokasi = lok["location"]["reference"].split("/", 1)[1]
        baris.append((f"Kamar {rb.bed.kamar.nama}",
                      f"ID Location {id_lokasi} \u00b7 {kode_kelas['display']} \u2192 kode {kode_kelas['code']}"
                      f" \u00b7 {perubahan['display']} \u2192 kode {perubahan['code']}"))
    if encounter.get("hospitalization"):
        cara = encounter["hospitalization"]["dischargeDisposition"]["coding"][0]["code"]
        baris.append(("Cara pulang", f"{r.cara_pulang} \u2192 kode {cara}"))
    return baris


def pratinjau_teks(r):
    """Encounter dalam bentuk teks JSON yang rapi untuk ditampilkan, atau pesan data yang kurang."""
    encounter, error = pratinjau_encounter(r)
    if not encounter:
        return None, error, []
    return json.dumps(encounter, indent=2, ensure_ascii=False), None, ringkasan_encounter(r, encounter)


def isi_id_simulasi(r):
    """Mode simulasi saja: lengkapi ID SATUSEHAT yang masih kosong (IHS pasien, IHS dokter DPJP,
    dan Location tiap kamar yang pernah ditempati) dengan ID contoh berawalan SIM-, memakai format
    yang sama dengan tombol simulasi manual. ID yang sudah terisi tidak diubah."""
    if r.pasien and not r.pasien.satusehat_ihs_id:
        r.pasien.satusehat_ihs_id = f"SIM-PS-{r.pasien.id:04d}"
    if r.dokter and not r.dokter.satusehat_ihs_id:
        r.dokter.satusehat_ihs_id = f"SIM-DR-{r.dokter.id:04d}"
    for rb in r.riwayat_bed:
        kamar = rb.bed.kamar
        if kamar and not kamar.satusehat_location_id:
            kamar.satusehat_location_id = f"SIM-LOC-{kamar.id:04d}"


def simulasi_encounter(r, manual=False):
    """Mode simulasi (belum ada akun sandbox): Encounter dibentuk dan dicatat di SIMRS
    seolah-olah terkirim, tetapi tidak dikirim ke server SATUSEHAT."""
    isi_id_simulasi(r)
    encounter, error = pratinjau_encounter(r)
    r.satusehat_dikirim_pada = datetime.now()
    if error:
        r.satusehat_status = "gagal"
        r.satusehat_response = error
        db.session.commit()
        flash(f"Kunjungan belum tercatat (simulasi SATUSEHAT): {error}", "warning")
        return
    digest = hashlib.sha256(json.dumps(encounter, sort_keys=True, ensure_ascii=False)
                            .encode("utf-8")).hexdigest()
    if r.satusehat_encounter_id and r.satusehat_hash == digest:
        if manual:
            flash("Data kunjungan tidak berubah sejak pencatatan terakhir.", "success")
        return
    baru = not r.satusehat_encounter_id
    r.satusehat_encounter_id = r.satusehat_encounter_id or f"SIM-{secrets.token_hex(6)}"
    r.satusehat_hash = digest
    r.satusehat_status = "selesai" if r.status == "pulang" else "terkirim"
    r.satusehat_response = "Simulasi: Encounter dibentuk dan dicatat di SIMRS, tidak dikirim ke server Kemenkes."
    db.session.commit()
    aksi = "ditutup" if r.status == "pulang" else ("tercatat" if baru else "diperbarui")
    flash(f"Kunjungan {aksi} (simulasi SATUSEHAT).", "success")


def sinkron_encounter(r, manual=False):
    """Kirim atau perbarui Encounter. Tidak pernah menggagalkan admisi, pindah kamar, atau pemulangan:
    bila gagal, status disimpan dan petugas bisa menekan "Kirim ulang" di halaman detail."""
    if not satusehat_siap():
        simulasi_encounter(r, manual)
        return
    config = satusehat_config()
    try:
        encounter = build_encounter(data_encounter(r), config["organization_id"])
        digest = hashlib.sha256(json.dumps(encounter, sort_keys=True, ensure_ascii=False)
                                .encode("utf-8")).hexdigest()
        if r.satusehat_encounter_id and r.satusehat_hash == digest:
            if manual:
                flash("Data kunjungan tidak berubah sejak pengiriman terakhir.", "success")
            return
        token = get_access_token(config["client_id"], config["client_secret"], config["auth_url"])
        status, response = send_resource(encounter, config["api_url"], token,
                                         resource_id=r.satusehat_encounter_id)
        r.satusehat_dikirim_pada = datetime.now()
        if status is not None and 200 <= status < 300:
            sudah_ada = bool(r.satusehat_encounter_id)
            r.satusehat_encounter_id = response.get("id", r.satusehat_encounter_id)
            r.satusehat_hash = digest
            r.satusehat_status = "selesai" if r.status == "pulang" else "terkirim"
            r.satusehat_response = None
            if r.status == "pulang":
                flash("Kunjungan di SATUSEHAT ditutup.", "success")
            else:
                flash("Kunjungan di SATUSEHAT diperbarui." if sudah_ada else "Kunjungan tercatat di SATUSEHAT.",
                      "success")
        else:
            r.satusehat_status = "gagal"
            r.satusehat_response = f"HTTP {status or 'jaringan'}: {json.dumps(response, ensure_ascii=False)[:1500]}"
            flash("Kunjungan belum terkirim ke SATUSEHAT. Coba kirim ulang dari halaman ini.", "warning")
    except (ValueError, RuntimeError) as exc:
        r.satusehat_status = "gagal"
        r.satusehat_dikirim_pada = datetime.now()
        r.satusehat_response = str(exc)[:2000]
        flash(f"Kunjungan belum terkirim ke SATUSEHAT: {exc}", "warning")
    db.session.commit()


@app.route("/rawat-inap/<int:id>/kirim-satusehat", methods=["POST"])
@izin_wajib("kirim_kunjungan")
def rawat_kirim_satusehat(id):
    r = db.get_or_404(RawatInap, id)
    sinkron_encounter(r, manual=True)
    return redirect(url_for("rawat_detail", id=r.id))


@app.route("/rawat-inap/<int:id>/catatan", methods=["POST"])
@izin_wajib("catatan_harian")
def catatan_tambah(id):
    r = db.get_or_404(RawatInap, id)
    if r.status != "dirawat":
        flash("Pasien sudah pulang, catatan baru tidak bisa ditambahkan.", "danger")
        return redirect(url_for("rawat_detail", id=id))
    f = request.form
    try:
        suhu = float(f["suhu"].replace(",", ".")) if f.get("suhu") else None
        nadi = int(f["nadi"]) if f.get("nadi") else None
    except ValueError:
        flash("Suhu dan nadi harus berupa angka.", "danger")
        return redirect(url_for("rawat_detail", id=id))
    td = f.get("tekanan_darah", "").strip()
    keluhan = f.get("keluhan", "").strip()
    instruksi = f.get("instruksi", "").strip()
    if not any([suhu, nadi, td, keluhan, instruksi]):
        flash("Isi minimal satu kolom catatan sebelum menyimpan.", "danger")
        return redirect(url_for("rawat_detail", id=id))
    db.session.add(Catatan(rawat=r, penulis_id=g.user.id, waktu=datetime.now(), suhu=suhu,
                           nadi=nadi, tekanan_darah=td, keluhan=keluhan, instruksi=instruksi))
    db.session.commit()
    flash("Catatan harian tersimpan.", "success")
    return redirect(url_for("rawat_detail", id=id))


@app.route("/rawat-inap/<int:id>/pindah", methods=["POST"])
@izin_wajib("pindah_kamar")
def rawat_pindah(id):
    r = db.get_or_404(RawatInap, id)
    bed_baru = db.session.get(Bed, request.form.get("bed_id", type=int) or 0)
    if r.status != "dirawat":
        flash("Pasien sudah pulang, tidak bisa dipindahkan.", "danger")
    elif not bed_baru or bed_baru.aktif:
        flash("Pilih bed tujuan yang masih kosong.", "danger")
    else:
        sekarang = datetime.now()
        for rb in r.riwayat_bed:
            if rb.selesai is None:
                rb.selesai = sekarang
        tarif = bed_baru.kamar.tarif
        r.riwayat_bed.append(RiwayatBed(bed=bed_baru, mulai=sekarang, tarif=tarif))
        db.session.commit()
        flash(f"Pasien dipindahkan ke {bed_baru.label}.", "success")
        sinkron_encounter(r)
    return redirect(url_for("rawat_detail", id=id))


@app.route("/rawat-inap/<int:id>/pulang", methods=["POST"])
@izin_wajib("pulangkan")
def rawat_pulang(id):
    r = db.get_or_404(RawatInap, id)
    f = request.form
    keluar = parse_dt(f.get("tgl_keluar"))
    if r.status != "dirawat":
        flash("Pasien ini sudah dipulangkan.", "danger")
    elif f.get("cara_pulang") not in CARA_PULANG:
        flash("Pilih cara pulang.", "danger")
    elif not keluar or keluar < r.tgl_masuk:
        flash("Waktu pulang tidak valid. Waktu pulang harus setelah waktu masuk.", "danger")
    else:
        for rb in r.riwayat_bed:
            if rb.selesai is None:
                rb.selesai = keluar
        r.tgl_keluar = keluar
        r.status = "pulang"
        r.cara_pulang = f["cara_pulang"]
        r.ringkasan_pulang = f.get("ringkasan_pulang", "").strip()
        r.total_biaya = sum(x.biaya for x in r.riwayat_bed)
        db.session.commit()
        flash(f"{r.pasien.nama} dipulangkan. Total biaya kamar {rupiah(r.total_biaya)}.", "success")
        sinkron_encounter(r)
    return redirect(url_for("rawat_detail", id=id))


# --------------------------------------------------------------------------
# Rekam medis elektronik (RME)
# --------------------------------------------------------------------------
def _angka(nilai, tipe, minimum=None, maksimum=None):
    """(nilai, ok). Kosong dianggap None dan valid."""
    nilai = (nilai or "").strip().replace(",", ".")
    if not nilai:
        return None, True
    try:
        n = tipe(nilai)
    except ValueError:
        return None, False
    if (minimum is not None and n < minimum) or (maksimum is not None and n > maksimum):
        return None, False
    return n, True


def _baca_rme(f, pasien):
    """Validasi form RME. Kembalikan (daftar_error, dict_data)."""
    errors, d = [], {}
    d["waktu"] = parse_dt(f.get("waktu"))
    if not d["waktu"]:
        errors.append("Tanggal dan jam pemeriksaan tidak valid.")
    elif d["waktu"] > datetime.now() + timedelta(minutes=5):
        errors.append("Waktu pemeriksaan tidak boleh di masa depan.")
    d["jenis"] = f.get("jenis")
    if d["jenis"] not in JENIS_RME:
        errors.append("Pilih jenis pelayanan.")
    dokter = db.session.get(Dokter, f.get("dokter_id", type=int)) if f.get("dokter_id") else None
    if not dokter:
        errors.append("Pilih dokter pemeriksa.")
    d["dokter_id"] = dokter.id if dokter else None
    rawat_id = f.get("rawat_id", type=int) if f.get("rawat_id") else None
    if rawat_id and rawat_id not in [r.id for r in pasien.rawat]:
        errors.append("Data rawat inap tidak sesuai dengan pasien ini.")
        rawat_id = None
    d["rawat_id"] = rawat_id
    kode_icd = f.get("kode_icd", "").strip().upper()[:10]
    icd_obj = Icd10.query.filter_by(kode=kode_icd).first() if kode_icd else None
    if not icd_obj:
        errors.append("Pilih kode diagnosis dari daftar master ICD-10.")
        d["kode_icd"] = kode_icd
        d["diagnosa"] = f.get("diagnosa", "").strip()
    else:
        d["kode_icd"] = icd_obj.kode
        catatan_dx = f.get("catatan_diagnosa", "").strip()
        dx_input = f.get("diagnosa", "").strip()
        if catatan_dx:
            d["diagnosa"] = f"{icd_obj.nama}; {catatan_dx}"[:255]
        elif dx_input:
            d["diagnosa"] = dx_input[:255]
        else:
            d["diagnosa"] = icd_obj.nama
    d["satusehat_encounter_id"] = f.get("satusehat_encounter_id", "").strip()[:64] or None
    d["satusehat_practitioner_id"] = f.get("satusehat_practitioner_id", "").strip()[:64] or None
    d["tekanan_darah"] = f.get("tekanan_darah", "").strip()[:10]
    for kolom, tipe, lo, hi, label in [("nadi", int, 20, 300, "Nadi"),
                                       ("suhu", float, 30, 45, "Suhu"),
                                       ("respirasi", int, 4, 80, "Respirasi"),
                                       ("spo2", int, 30, 100, "SpO2"),
                                       ("berat_badan", float, 0.5, 500, "Berat badan"),
                                       ("tinggi_badan", float, 20, 250, "Tinggi badan")]:
        d[kolom], ok = _angka(f.get(kolom), tipe, lo, hi)
        if not ok:
            errors.append(f"{label} tidak valid. Isi dengan angka yang masuk akal atau kosongkan.")
    for kolom in ("keluhan", "pemeriksaan", "rencana", "tindakan"):
        d[kolom] = f.get(kolom, "").strip()
    return errors, d


def _form_dari_rme(r):
    catatan_dx = ""
    icd_obj = Icd10.query.filter_by(kode=r.kode_icd).first() if r.kode_icd else None
    if icd_obj and r.diagnosa and r.diagnosa != icd_obj.nama:
        prefix = icd_obj.nama + "; "
        catatan_dx = r.diagnosa[len(prefix):] if r.diagnosa.startswith(prefix) else r.diagnosa
    return dict(waktu=dt_input(r.waktu), jenis=r.jenis, dokter_id=r.dokter_id,
                rawat_id=r.rawat_id or "", keluhan=r.keluhan, tekanan_darah=r.tekanan_darah,
                nadi=r.nadi, suhu=r.suhu, respirasi=r.respirasi, spo2=r.spo2,
                berat_badan=r.berat_badan, tinggi_badan=r.tinggi_badan,
                pemeriksaan=r.pemeriksaan, kode_icd=r.kode_icd, diagnosa=r.diagnosa,
                catatan_diagnosa=catatan_dx,
                rencana=r.rencana, tindakan=r.tindakan,
                satusehat_encounter_id=r.satusehat_encounter_id,
                satusehat_practitioner_id=r.satusehat_practitioner_id)


def _boleh_ubah_rme(r):
    return bisa("tulis_rme") and r.penulis_id == g.user.id


@app.route("/rme")
@login_required
def rme_list():
    q = request.args.get("q", "").strip()
    jenis = request.args.get("jenis", "")
    dokter_id = request.args.get("dokter", type=int)
    page = request.args.get("page", 1, type=int)
    query = Rme.query.join(Pasien, Rme.pasien_id == Pasien.id).join(Dokter, Rme.dokter_id == Dokter.id)
    if q:
        like = f"%{q}%"
        query = query.filter(or_(Pasien.nama.ilike(like), Pasien.no_rm.ilike(like),
                                 Rme.diagnosa.ilike(like), Rme.kode_icd.ilike(like),
                                 Rme.keluhan.ilike(like), Rme.resep.ilike(like),
                                 Dokter.nama.ilike(like)))
    if jenis in JENIS_RME:
        query = query.filter(Rme.jenis == jenis)
    if dokter_id:
        query = query.filter(Rme.dokter_id == dokter_id)
    pagination = query.order_by(Rme.waktu.desc()).paginate(page=page, per_page=10, error_out=False)
    return render_template("rme_list.html", pagination=pagination, q=q, jenis=jenis,
                           dokter_id=dokter_id, dokter=Dokter.query.order_by(Dokter.nama).all())


@app.route("/pasien/<int:id>/rme")
@login_required
def rme_pasien(id):
    pasien = db.get_or_404(Pasien, id)
    q = request.args.get("q", "").strip()
    query = Rme.query.filter(Rme.pasien_id == id)
    if q:
        like = f"%{q}%"
        query = query.filter(or_(Rme.diagnosa.ilike(like), Rme.kode_icd.ilike(like),
                                 Rme.keluhan.ilike(like), Rme.resep.ilike(like),
                                 Rme.tindakan.ilike(like)))
    return render_template("rme_pasien.html", pasien=pasien, q=q,
                           entri=query.order_by(Rme.waktu.desc()).all())


@app.route("/pasien/<int:id>/rme/baru", methods=["GET", "POST"])
@izin_wajib("tulis_rme")
def rme_baru(id):
    pasien = db.get_or_404(Pasien, id)
    if request.method == "POST":
        errors, data = _baca_rme(request.form, pasien)
        if not errors:
            r = Rme(pasien_id=pasien.id, penulis_id=g.user.id, **data)
            db.session.add(r)
            db.session.commit()
            flash("Catatan rekam medis tersimpan.", "success")
            return redirect(url_for("rme_pasien", id=pasien.id))
        for e in errors:
            flash(e, "danger")
        form = request.form
    else:
        aktif = pasien.rawat_aktif
        rawat_id = request.args.get("rawat_id", type=int) or (aktif.id if aktif else "")
        dokter_id = aktif.dokter_id if aktif else ""
        rawat_obj = db.session.get(RawatInap, rawat_id) if rawat_id else aktif
        form = dict(waktu=dt_input(datetime.now()), jenis="Rawat inap" if rawat_obj else "Rawat jalan",
                    dokter_id=rawat_obj.dokter_id if rawat_obj else dokter_id,
                    rawat_id=rawat_id,
                    kode_icd=(rawat_obj.kode_icd or "") if rawat_obj else "")
    return render_template("rme_form.html", pasien=pasien, r=None, form=form,
                           dokter_opts=Dokter.query.order_by(Dokter.nama).all(),
                           icd_opts=Icd10.query.order_by(Icd10.kode).all())


@app.route("/rme/<int:id>")
@login_required
def rme_detail(id):
    r = db.get_or_404(Rme, id)
    config = satusehat_config()
    icd_obj = Icd10.query.filter_by(kode=r.kode_icd).first() if r.kode_icd else None
    return render_template("rme_detail.html", r=r, icd_obj=icd_obj,
                           boleh_ubah=_boleh_ubah_rme(r),
                           mode_simulasi=not satusehat_siap(),
                           satusehat_configured=all((config["client_id"],
                                                     config["client_secret"],
                                                     config["organization_id"])))


@app.route("/rme/<int:id>/kirim-diagnosis", methods=["POST"])
@izin_wajib("tulis_rme")
def rme_kirim_diagnosis(id):
    r = db.get_or_404(Rme, id)
    if not r.kode_icd:
        flash("Pilih kode ICD-10 diagnosis terlebih dahulu sebelum mengirim Condition.", "danger")
        return redirect(url_for("rme_detail", id=r.id))
    config = satusehat_config()
    icd_obj = Icd10.query.filter_by(kode=r.kode_icd).first()
    enc_id = r.satusehat_encounter_id or (r.rawat.satusehat_encounter_id if r.rawat else None)
    prac_id = r.satusehat_practitioner_id or (r.dokter.satusehat_ihs_id if r.dokter else None)
    simulasi = (not satusehat_siap()) or request.form.get("simulasi") == "1"

    data_dx = {
        "id": r.id,
        "kode_icd": r.kode_icd,
        "nama_icd": icd_obj.nama if icd_obj else r.diagnosa,
        "diagnosa": r.diagnosa,
        "waktu": r.waktu,
        "patient_name": r.pasien.nama,
        "practitioner_name": r.dokter.nama if r.dokter else "",
    }
    if simulasi:
        p_id = r.pasien.satusehat_ihs_id or f"SIM-PS-{r.pasien_id:04d}"
        e_id = enc_id or f"SIM-ENC-{r.rawat_id or r.id}"
        pr_id = prac_id or f"SIM-DR-{r.dokter_id:04d}"
        org_id = config["organization_id"] or ORG_SIMULASI
        condition = build_condition(data_dx, p_id, e_id, pr_id, org_id)
        digest = hashlib.sha256(json.dumps(condition, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
        if r.satusehat_condition_id and r.satusehat_condition_hash == digest:
            flash("Data Condition diagnosis belum berubah sejak pencatatan terakhir.", "success")
            return redirect(url_for("rme_detail", id=r.id))
        r.satusehat_condition_id = r.satusehat_condition_id or f"SIM-COND-{secrets.token_hex(5)}"
        r.satusehat_condition_hash = digest
        r.satusehat_condition_status = "simulasi"
        r.satusehat_condition_dikirim_pada = datetime.now()
        r.satusehat_condition_response = (
            f"Simulasi: Condition ({r.kode_icd}) dibentuk di SIMRS, tidak dikirim ke server Kemenkes."
        )
        db.session.commit()
        flash(f"Diagnosis {r.kode_icd} tercatat sebagai Condition (simulasi SATUSEHAT).", "success")
        return redirect(url_for("rme_detail", id=r.id))

    wajib = {
        "IHS Number pasien": r.pasien.satusehat_ihs_id,
        "ID Encounter": enc_id,
        "IHS Number dokter": prac_id,
    }
    kurang = [k for k, v in wajib.items() if not v]
    if enc_id and enc_id.startswith("SIM-"):
        kurang.append("ID Encounter SATUSEHAT asli (bukan simulasi)")
    if kurang:
        flash("Belum bisa mengirim Condition ke SATUSEHAT: " + ", ".join(kurang) + ".", "danger")
        return redirect(url_for("rme_detail", id=r.id))

    try:
        condition = build_condition(data_dx, r.pasien.satusehat_ihs_id, enc_id,
                                    prac_id, config["organization_id"])
        digest = hashlib.sha256(json.dumps(condition, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
        if (r.satusehat_condition_id and not r.satusehat_condition_id.startswith("SIM-")
                and r.satusehat_condition_hash == digest):
            flash("Data diagnosis tidak berubah sejak pengiriman terakhir.", "success")
            return redirect(url_for("rme_detail", id=r.id))
        token = get_access_token(config["client_id"], config["client_secret"], config["auth_url"])
        prev_id = None if (r.satusehat_condition_id or "").startswith("SIM-") else r.satusehat_condition_id
        status, response = send_condition(condition, config["api_url"], token, resource_id=prev_id)
        r.satusehat_condition_dikirim_pada = datetime.now()
        if status is not None and 200 <= status < 300:
            r.satusehat_condition_id = response.get("id", prev_id)
            r.satusehat_condition_hash = digest
            r.satusehat_condition_status = "terkirim"
            r.satusehat_condition_response = None
            flash(f"Condition diagnosis ({r.kode_icd}) berhasil dikirim ke SATUSEHAT.", "success")
        else:
            r.satusehat_condition_status = "gagal"
            r.satusehat_condition_response = f"HTTP {status or 'jaringan'}: {str(response)[:1000]}"
            flash(f"Pengiriman Condition gagal: {r.satusehat_condition_response}", "danger")
    except (ValueError, RuntimeError) as exc:
        r.satusehat_condition_status = "gagal"
        r.satusehat_condition_dikirim_pada = datetime.now()
        r.satusehat_condition_response = str(exc)[:1500]
        flash(f"Pengiriman Condition ke SATUSEHAT gagal: {exc}", "danger")
    db.session.commit()
    return redirect(url_for("rme_detail", id=r.id))


@app.route("/rme/<int:id>/kirim-satusehat", methods=["POST"])
@izin_wajib("tulis_rme")
def rme_kirim_satusehat(id):
    r = db.get_or_404(Rme, id)
    if not _boleh_ubah_rme(r):
        abort(403)

    config = satusehat_config()
    if not all((config["client_id"], config["client_secret"], config["organization_id"])):
        flash("Konfigurasi SATUSEHAT belum lengkap. Atur kredensial dan ID organisasi di environment.", "danger")
        return redirect(url_for("rme_detail", id=r.id))

    saved_ids = {}
    try:
        saved_ids = json.loads(r.satusehat_observation_ids or "{}")
        observations = build_observations(
            {
                "waktu": r.waktu.isoformat(timespec="seconds") + "+07:00",
                "tekanan_darah": r.tekanan_darah,
                "nadi": r.nadi,
                "suhu": r.suhu,
                "respirasi": r.respirasi,
                "spo2": r.spo2,
                "berat_badan": r.berat_badan,
                "tinggi_badan": r.tinggi_badan,
                "pemeriksaan": r.pemeriksaan,
            },
            r.pasien.satusehat_ihs_id,
            r.satusehat_practitioner_id or (r.dokter.satusehat_ihs_id if r.dokter else None),
            r.satusehat_encounter_id or (r.rawat.satusehat_encounter_id if r.rawat else None),
            config["organization_id"],
            r.id,
        )
        token = get_access_token(config["client_id"], config["client_secret"], config["auth_url"])
        failures = []
        for observation in observations:
            identifier = observation["identifier"][0]["value"]
            code = observation["code"]["coding"][0]["code"]
            digest = hashlib.sha256(
                json.dumps(observation, sort_keys=True, ensure_ascii=False).encode("utf-8")
            ).hexdigest()
            previous = saved_ids.get(code)
            if isinstance(previous, dict) and previous.get("hash") == digest:
                continue
            resource_id = previous.get("id") if isinstance(previous, dict) else previous
            status, response = send_observation(observation, config["api_url"], token,
                                                resource_id=resource_id)
            if status is not None and 200 <= status < 300:
                saved_ids[code] = {
                    "id": response.get("id", resource_id or identifier),
                    "hash": digest,
                }
            else:
                failures.append(f"{code}: HTTP {status or 'jaringan'}")
        r.satusehat_observation_ids = json.dumps(saved_ids)
        r.satusehat_dikirim_pada = datetime.now()
        r.satusehat_status = "gagal" if failures and not saved_ids else "sebagian" if failures else "berhasil"
        r.satusehat_response = "; ".join(failures) if failures else "Seluruh Observation berhasil diterima."
        db.session.commit()
        if failures:
            flash("Pengiriman belum lengkap: " + ", ".join(failures), "warning")
        else:
            flash("Hasil pemeriksaan fisik berhasil dikirim ke SATUSEHAT.", "success")
    except (ValueError, RuntimeError) as exc:
        r.satusehat_status = "gagal"
        r.satusehat_dikirim_pada = datetime.now()
        r.satusehat_response = str(exc)[:2000]
        db.session.commit()
        flash(f"Pengiriman SATUSEHAT gagal: {exc}", "danger")
    return redirect(url_for("rme_detail", id=r.id))


@app.route("/rme/<int:id>/ubah", methods=["GET", "POST"])
@izin_wajib("tulis_rme")
def rme_ubah(id):
    r = db.get_or_404(Rme, id)
    if not _boleh_ubah_rme(r):
        abort(403)
    if request.method == "POST":
        errors, data = _baca_rme(request.form, r.pasien)
        if not errors:
            for k, v in data.items():
                setattr(r, k, v)
            db.session.commit()
            flash("Catatan rekam medis diperbarui.", "success")
            return redirect(url_for("rme_detail", id=r.id))
        for e in errors:
            flash(e, "danger")
        form = request.form
    else:
        form = _form_dari_rme(r)
    return render_template("rme_form.html", pasien=r.pasien, r=r, form=form,
                           dokter_opts=Dokter.query.order_by(Dokter.nama).all(),
                           icd_opts=Icd10.query.order_by(Icd10.kode).all())


# --------------------------------------------------------------------------
# Resume Medis Pulang (halaman cetak & Composition SATUSEHAT)
# --------------------------------------------------------------------------
def kumpulkan_resume_medis(r):
    """Gabungkan diagnosis, tindakan, ringkasan pulang, dan obat pulang dari data rawat inap."""
    rme_entries = sorted(r.rme, key=lambda x: x.waktu)
    diagnosis, seen_dx = [], set()
    for ent in reversed(rme_entries):
        kunci = (ent.kode_icd or "", ent.diagnosa)
        if kunci not in seen_dx:
            seen_dx.add(kunci)
            diagnosis.append({
                "kode": ent.kode_icd or "",
                "nama": ent.diagnosa,
                "condition_id": ent.satusehat_condition_id,
                "peran": "Diagnosis Utama" if not diagnosis else "Diagnosis Sekunder",
            })
    if not diagnosis:
        icd_obj = Icd10.query.filter_by(kode=r.kode_icd).first() if r.kode_icd else None
        diagnosis.append({
            "kode": r.kode_icd or "",
            "nama": icd_obj.nama if icd_obj else r.diagnosa_awal,
            "condition_id": None,
            "peran": "Diagnosis Utama",
        })

    tindakan, rencana_list = [], []
    for ent in rme_entries:
        if ent.tindakan and ent.tindakan.strip() != "-":
            for baris in re.split(r"[;\n]", ent.tindakan):
                b = baris.strip()
                if b and b not in tindakan:
                    tindakan.append(b)
        if ent.rencana and ent.rencana.strip() != "-":
            b = ent.rencana.strip()
            if b not in rencana_list:
                rencana_list.append(b)

    obat_pulang = []
    for item in reversed(r.resep_items):
        rute_lbl = dict(RUTE_OBAT).get(item.rute, item.rute)
        teks = (f"{item.obat.nama} {item.obat.kekuatan} ({item.obat.bentuk}) — "
                f"{item.dosis:g} {item.satuan_dosis}, {rute_lbl}, {item.frekuensi}x/hari, "
                f"jumlah {item.jumlah}")
        if item.aturan_pakai:
            teks += f" ({item.aturan_pakai})"
        obat_pulang.append({
            "teks": teks,
            "medication_request_id": item.satusehat_medication_request_id,
        })
    if not obat_pulang:
        for ent in rme_entries:
            if ent.resep and ent.resep.strip() != "-":
                for baris in re.split(r"[;\n]", ent.resep):
                    b = baris.strip()
                    if b and not any(o["teks"] == b for o in obat_pulang):
                        obat_pulang.append({"teks": b, "medication_request_id": None})

    vital_akhir = rme_entries[-1] if rme_entries else None
    catatan_akhir = r.catatan[0] if r.catatan else None
    lab_selesai = [o for o in r.order_lab if o.status == "selesai"]
    ringkasan_gabung = r.ringkasan_pulang or ("; ".join(rencana_list) if rencana_list else "")

    return {
        "no_rawat": r.no_rawat,
        "waktu": r.tgl_keluar or datetime.now(),
        "patient_name": r.pasien.nama,
        "practitioner_name": r.dokter.nama,
        "diagnosis": diagnosis,
        "tindakan": tindakan,
        "rencana": rencana_list,
        "cara_pulang": r.cara_pulang or "",
        "ringkasan_pulang": ringkasan_gabung,
        "obat_pulang": obat_pulang,
        "vital_akhir": vital_akhir,
        "catatan_akhir": catatan_akhir,
        "lab_selesai": lab_selesai,
    }


def pratinjau_composition(r, resume_data):
    config = satusehat_config()
    p_id = r.pasien.satusehat_ihs_id or f"SIM-PS-{r.pasien_id:04d}"
    e_id = r.satusehat_encounter_id or f"SIM-ENC-{r.id}"
    pr_id = r.dokter.satusehat_ihs_id or f"SIM-DR-{r.dokter_id:04d}"
    org_id = config["organization_id"] or ORG_SIMULASI
    try:
        comp = build_composition(resume_data, p_id, e_id, pr_id, org_id)
        return json.dumps(comp, indent=2, ensure_ascii=False), None
    except ValueError as exc:
        return None, str(exc)


@app.route("/rawat-inap/<int:id>/resume", methods=["GET", "POST"])
@izin_wajib("lihat_resume")
def rawat_resume(id):
    r = db.get_or_404(RawatInap, id)
    if r.status != "pulang":
        flash("Resume medis pulang baru tersedia setelah pasien dipulangkan.", "warning")
        return redirect(url_for("rawat_detail", id=r.id))
    if request.method == "POST":
        if not bisa("buat_resume"):
            abort(403)
        r.ringkasan_pulang = request.form.get("ringkasan_pulang", "").strip()
        db.session.commit()
        flash("Ringkasan dan instruksi pulang pada resume medis diperbarui.", "success")
        return redirect(url_for("rawat_resume", id=r.id))
    resume = kumpulkan_resume_medis(r)
    comp_json, comp_err = pratinjau_composition(r, resume)
    return render_template("resume_medis.html", r=r, resume=resume,
                           comp_json=comp_json, comp_err=comp_err,
                           mode_simulasi=not satusehat_siap())


@app.route("/rawat-inap/<int:id>/resume/kirim-satusehat", methods=["POST"])
@izin_wajib("buat_resume")
def rawat_resume_kirim_satusehat(id):
    r = db.get_or_404(RawatInap, id)
    if r.status != "pulang":
        flash("Resume medis hanya dapat dikirim setelah pasien dipulangkan.", "danger")
        return redirect(url_for("rawat_detail", id=r.id))
    resume = kumpulkan_resume_medis(r)
    config = satusehat_config()
    simulasi = (not satusehat_siap()) or request.form.get("simulasi") == "1"

    if simulasi:
        p_id = r.pasien.satusehat_ihs_id or f"SIM-PS-{r.pasien_id:04d}"
        e_id = r.satusehat_encounter_id or f"SIM-ENC-{r.id}"
        pr_id = r.dokter.satusehat_ihs_id or f"SIM-DR-{r.dokter_id:04d}"
        org_id = config["organization_id"] or ORG_SIMULASI
        try:
            comp = build_composition(resume, p_id, e_id, pr_id, org_id)
        except ValueError as exc:
            flash(f"Simulasi Composition gagal: {exc}", "danger")
            return redirect(url_for("rawat_resume", id=r.id))
        digest = hashlib.sha256(json.dumps(comp, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
        if r.satusehat_composition_id and r.satusehat_composition_hash == digest:
            flash("Resume medis Composition belum berubah sejak pencatatan terakhir.", "success")
            return redirect(url_for("rawat_resume", id=r.id))
        r.satusehat_composition_id = r.satusehat_composition_id or f"SIM-COMP-{secrets.token_hex(5)}"
        r.satusehat_composition_hash = digest
        r.satusehat_composition_status = "simulasi"
        r.satusehat_composition_dikirim_pada = datetime.now()
        r.satusehat_composition_response = (
            "Simulasi: Composition (LOINC 18842-5 Discharge summary) dibentuk di SIMRS, "
            "tidak dikirim ke server Kemenkes."
        )
        db.session.commit()
        flash("Resume Medis Pulang tercatat sebagai Composition (simulasi SATUSEHAT).", "success")
        return redirect(url_for("rawat_resume", id=r.id))

    wajib = {
        "IHS Number pasien": r.pasien.satusehat_ihs_id,
        "IHS Number dokter DPJP": r.dokter.satusehat_ihs_id,
        "ID Encounter": r.satusehat_encounter_id,
    }
    kurang = [k for k, v in wajib.items() if not v]
    if r.satusehat_encounter_id and r.satusehat_encounter_id.startswith("SIM-"):
        kurang.append("ID Encounter SATUSEHAT asli (bukan simulasi)")
    if kurang:
        flash("Belum bisa mengirim Composition ke SATUSEHAT: " + ", ".join(kurang) + ".", "danger")
        return redirect(url_for("rawat_resume", id=r.id))

    try:
        comp = build_composition(resume, r.pasien.satusehat_ihs_id, r.satusehat_encounter_id,
                                 r.dokter.satusehat_ihs_id, config["organization_id"])
        digest = hashlib.sha256(json.dumps(comp, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
        if (r.satusehat_composition_id and not r.satusehat_composition_id.startswith("SIM-")
                and r.satusehat_composition_hash == digest):
            flash("Data resume medis tidak berubah sejak pengiriman terakhir.", "success")
            return redirect(url_for("rawat_resume", id=r.id))
        token = get_access_token(config["client_id"], config["client_secret"], config["auth_url"])
        prev_id = None if (r.satusehat_composition_id or "").startswith("SIM-") else r.satusehat_composition_id
        status, response = send_composition(comp, config["api_url"], token, resource_id=prev_id)
        r.satusehat_composition_dikirim_pada = datetime.now()
        if status is not None and 200 <= status < 300:
            r.satusehat_composition_id = response.get("id", prev_id)
            r.satusehat_composition_hash = digest
            r.satusehat_composition_status = "terkirim"
            r.satusehat_composition_response = None
            flash("Resume Medis Pulang (Composition) berhasil dikirim ke SATUSEHAT.", "success")
        else:
            r.satusehat_composition_status = "gagal"
            r.satusehat_composition_response = f"HTTP {status or 'jaringan'}: {str(response)[:1000]}"
            flash(f"Pengiriman Composition gagal: {r.satusehat_composition_response}", "danger")
    except (ValueError, RuntimeError) as exc:
        r.satusehat_composition_status = "gagal"
        r.satusehat_composition_dikirim_pada = datetime.now()
        r.satusehat_composition_response = str(exc)[:1500]
        flash(f"Pengiriman Composition ke SATUSEHAT gagal: {exc}", "danger")
    db.session.commit()
    return redirect(url_for("rawat_resume", id=r.id))


@app.route("/rme/<int:id>/hapus", methods=["POST"])
@admin_required
def rme_hapus(id):
    r = db.get_or_404(Rme, id)
    pid = r.pasien_id
    db.session.delete(r)
    db.session.commit()
    flash("Catatan rekam medis dihapus.", "success")
    return redirect(url_for("rme_pasien", id=pid))


# --------------------------------------------------------------------------
# Error page
# --------------------------------------------------------------------------
# --------------------------------------------------------------------------
# Pratinjau payload FHIR (untuk penguji: isi resource yang akan dikirim ke SATUSEHAT)
# --------------------------------------------------------------------------
def _id_pratinjau(nilai, cadangan):
    """Pakai ID SATUSEHAT bila ada; bila belum, pakai ID contoh agar payload tetap bisa dilihat."""
    return nilai or cadangan


def _peringatan_umum(pasien, dokter, encounter_id):
    hasil = []
    if not pasien.satusehat_ihs_id:
        hasil.append("IHS Number pasien belum diisi (payload memakai ID contoh).")
    if dokter is not None and not dokter.satusehat_ihs_id:
        hasil.append("IHS Number dokter belum diisi (payload memakai ID contoh).")
    if not encounter_id:
        hasil.append("Encounter belum tercatat (payload memakai ID contoh).")
    elif encounter_id.startswith("SIM-"):
        hasil.append("Encounter masih ID simulasi, bukan ID asli SATUSEHAT.")
    if not satusehat_siap():
        hasil.append("Kredensial SATUSEHAT belum diatur: mode simulasi, data tidak dikirim ke server Kemenkes.")
    return hasil


def _payload_resep(item):
    r = item.rawat
    org = satusehat_config()["organization_id"] or ORG_SIMULASI
    pid = _id_pratinjau(r.pasien.satusehat_ihs_id, f"SIM-PATIENT-{r.pasien_id}")
    eid = _id_pratinjau(r.satusehat_encounter_id, f"SIM-ENCOUNTER-{r.id}")
    prid = _id_pratinjau(r.dokter.satusehat_ihs_id, f"SIM-PRACTITIONER-{r.dokter_id}")
    med_id = _id_pratinjau(item.satusehat_medication_id, f"SIM-MED-{item.id}")
    peringatan = _peringatan_umum(r.pasien, r.dokter, r.satusehat_encounter_id)
    if not item.obat.kode_kfa:
        peringatan.append("Kode KFA obat belum diisi; pengiriman sungguhan memerlukan kode KFA terverifikasi.")
    resources = [
        ("Medication", build_medication(item.obat, simulation=True)),
        ("MedicationRequest", build_medication_request(item, pid, eid, prid, org, med_id)),
    ]
    pemetaan = [("Obat dan kekuatan", "Medication.code"), ("Kode KFA", "Medication.code.coding"),
                ("Pasien", "MedicationRequest.subject"), ("Kunjungan", "MedicationRequest.encounter"),
                ("Dokter", "MedicationRequest.requester"), ("Dosis dan aturan", "dosageInstruction")]
    return resources, peringatan, pemetaan


def _payload_lab(order):
    r = order.rawat
    org = satusehat_config()["organization_id"] or ORG_SIMULASI
    pid = _id_pratinjau(r.pasien.satusehat_ihs_id, f"SIM-PATIENT-{r.pasien_id}")
    eid = _id_pratinjau(r.satusehat_encounter_id, f"SIM-ENCOUNTER-{r.id}")
    prid = _id_pratinjau(r.dokter.satusehat_ihs_id, f"SIM-PRACTITIONER-{r.dokter_id}")
    sr_id = _id_pratinjau(order.satusehat_service_request_id, f"SIM-SR-{order.id}")
    obs_id = _id_pratinjau(order.satusehat_observation_id, f"SIM-OBS-{order.id}")
    peringatan = _peringatan_umum(r.pasien, r.dokter, r.satusehat_encounter_id)
    resources = [("ServiceRequest", build_service_request(order, pid, eid, prid, org))]
    if order.status == "selesai":
        resources.append(("Observation", build_lab_observation(order, pid, eid, prid, org, sr_id)))
        resources.append(("DiagnosticReport", build_diagnostic_report(order, pid, eid, obs_id, sr_id, prid, org)))
    else:
        peringatan.append("Hasil belum diisi: Observation dan DiagnosticReport baru dibentuk setelah hasil tersimpan.")
    pemetaan = [("Jenis pemeriksaan", "ServiceRequest.code (LOINC)"), ("Pasien", "subject"),
                ("Kunjungan", "encounter"), ("Dokter pemesan", "requester"),
                ("Nilai hasil", "Observation.valueQuantity"), ("Satuan", "UCUM")]
    return resources, peringatan, pemetaan


def _payload_diagnosis(rme):
    if not rme.kode_icd:
        raise ValueError("Kode ICD-10 belum dipilih pada catatan ini.")
    org = satusehat_config()["organization_id"] or ORG_SIMULASI
    enc = rme.satusehat_encounter_id or (rme.rawat.satusehat_encounter_id if rme.rawat else None)
    prac = rme.satusehat_practitioner_id or (rme.dokter.satusehat_ihs_id if rme.dokter else None)
    icd = Icd10.query.filter_by(kode=rme.kode_icd).first()
    data = {"id": rme.id, "kode_icd": rme.kode_icd, "nama_icd": icd.nama if icd else rme.diagnosa,
            "diagnosa": rme.diagnosa, "waktu": rme.waktu, "patient_name": rme.pasien.nama,
            "practitioner_name": rme.dokter.nama if rme.dokter else ""}
    condition = build_condition(
        data, _id_pratinjau(rme.pasien.satusehat_ihs_id, f"SIM-PS-{rme.pasien_id:04d}"),
        _id_pratinjau(enc, f"SIM-ENC-{rme.rawat_id or rme.id}"),
        _id_pratinjau(prac, f"SIM-DR-{rme.dokter_id:04d}"), org)
    peringatan = _peringatan_umum(rme.pasien, rme.dokter, enc)
    pemetaan = [("Kode ICD-10", "Condition.code.coding"), ("Nama diagnosis", "code.text"),
                ("Pasien", "subject"), ("Kunjungan", "encounter"), ("Waktu", "recordedDate")]
    return [("Condition", condition)], peringatan, pemetaan


def _payload_vital(rme):
    org = satusehat_config()["organization_id"] or ORG_SIMULASI
    enc = rme.satusehat_encounter_id or (rme.rawat.satusehat_encounter_id if rme.rawat else None)
    prac = rme.satusehat_practitioner_id or (rme.dokter.satusehat_ihs_id if rme.dokter else None)
    observations = build_observations(
        {"waktu": rme.waktu.isoformat(timespec="seconds") + "+07:00",
         "tekanan_darah": rme.tekanan_darah, "nadi": rme.nadi, "suhu": rme.suhu,
         "respirasi": rme.respirasi, "spo2": rme.spo2, "berat_badan": rme.berat_badan,
         "tinggi_badan": rme.tinggi_badan, "pemeriksaan": rme.pemeriksaan},
        _id_pratinjau(rme.pasien.satusehat_ihs_id, f"SIM-PS-{rme.pasien_id:04d}"),
        _id_pratinjau(prac, f"SIM-DR-{rme.dokter_id:04d}"),
        _id_pratinjau(enc, f"SIM-ENC-{rme.rawat_id or rme.id}"), org, rme.id)
    if not observations:
        raise ValueError("Catatan ini belum punya tanda vital atau pemeriksaan fisik.")
    pemetaan = [("Tekanan darah", "LOINC 8480-6 dan 8462-4"), ("Nadi", "LOINC"), ("Suhu", "LOINC"),
                ("Respirasi dan SpO2", "LOINC"), ("Berat dan tinggi", "LOINC")]
    return [(f"Observation: {o['code']['coding'][0].get('display', '')}", o) for o in observations], \
        _peringatan_umum(rme.pasien, rme.dokter, enc), pemetaan


@app.route("/payload/<jenis>/<int:id>")
@login_required
def payload_fhir(jenis, id):
    """Isi resource FHIR yang dibentuk SIMRS untuk satu data. Hanya menampilkan, tidak mengirim apa pun."""
    peta = {"resep": (ResepItem, "lihat_resep", _payload_resep),
            "lab": (OrderLab, "lihat_hasil_lab", _payload_lab),
            "diagnosis": (Rme, None, _payload_diagnosis),
            "vital": (Rme, None, _payload_vital)}
    if jenis not in peta:
        abort(404)
    model, aksi, pembuat = peta[jenis]
    if aksi and not bisa(aksi):
        abort(403)
    objek = db.get_or_404(model, id)
    try:
        resources, peringatan, pemetaan = pembuat(objek)
    except ValueError as exc:
        return jsonify(error=str(exc), resources=[], peringatan=[], pemetaan=[])
    return jsonify(
        simulasi=not satusehat_siap(), peringatan=peringatan, pemetaan=pemetaan,
        resources=[{"tipe": t, "json": json.dumps(b, indent=2, ensure_ascii=False)} for t, b in resources])


@app.errorhandler(400)
@app.errorhandler(403)
@app.errorhandler(404)
def error(e):
    pesan = {400: "Permintaan tidak valid. Muat ulang halaman lalu coba lagi.",
             403: "Anda tidak punya akses ke halaman ini.",
             404: "Halaman atau data tidak ditemukan."}[e.code]
    return render_template("error.html", kode=e.code, pesan=pesan), e.code


# --------------------------------------------------------------------------
# Data contoh
# --------------------------------------------------------------------------
def daftar_akun():
    """Akun demo. Password mudah diingat untuk presentasi; di hosting bisa diganti lewat variabel lingkungan."""
    return [
        ("admin", os.environ.get("SIMRS_ADMIN_PASSWORD", "admin000"), "Administrator RS", "admin"),
        ("dokter", os.environ.get("SIMRS_DOCTOR_PASSWORD", "dokter000"),
         "dr. Andi Prasetyo, Sp.PD", "dokter"),
        ("perawat", os.environ.get("SIMRS_NURSE_PASSWORD", "perawat000"), "Ns. Lestari", "perawat"),
    ]


def sinkron_akun():
    """Samakan password akun demo yang sudah ada dengan konfigurasi saat ini (tanpa perlu reset database)."""
    berubah = False
    for uname, pw, nama, role in daftar_akun():
        u = User.query.filter_by(username=uname).first()
        if u and (u.role != role or not check_password_hash(u.password_hash, pw)):
            u.password_hash = generate_password_hash(pw)
            u.role = role
            berubah = True
    if berubah:
        db.session.commit()


def tambah_radiologi_dummy():
    """Order radiologi contoh: hanya untuk pasien Nur Aini (DPJP dokter demo), dibuat sekali saja."""
    dokter_user = User.query.filter_by(role="dokter").order_by(User.id).first()
    perawat_user = User.query.filter_by(role="perawat").order_by(User.id).first()
    if not dokter_user:
        return
    r = (RawatInap.query.join(Pasien).filter(Pasien.nama == "Nur Aini", RawatInap.status == "dirawat")
         .order_by(RawatInap.tgl_masuk.desc()).first())
    if not r or any(o.pemesan_id == dokter_user.id for o in r.order_radiologi):
        return

    def tambah(**data):
        o = OrderRadiologi(no_order=buat_no_radiologi(data["waktu_dipesan"]),
                           satusehat_service_request_id="SIM-SR-" + secrets.token_hex(5),
                           satusehat_status="simulasi", **data)
        db.session.add(o)
        db.session.flush()

    m = r.tgl_masuk.replace(second=0, microsecond=0) + timedelta(hours=2)
    nih = GAMBAR_CONTOH["nih"]
    hamil = "Tidak hamil" if perlu_status_hamil("Rontgen Toraks (PA)", r.pasien.jenis_kelamin, r.pasien.umur) else None
    tambah(rawat=r, pemeriksaan="Rontgen Toraks (PA)", urgensi="Biasa",
           alasan="Sesak saat aktivitas, edema tungkai. Susp. kardiomegali.", status_hamil=hamil,
           pemesan_id=dokter_user.id, pemesan_nama=dokter_user.nama, tahap=4, waktu_dipesan=m,
           waktu_dijadwalkan=m + timedelta(minutes=20), jadwal=m + timedelta(minutes=60),
           siap_oleh=perawat_user.nama if perawat_user else None, siap_pada=m + timedelta(minutes=45),
           waktu_diperiksa=m + timedelta(minutes=60), waktu_dinilai=m + timedelta(minutes=75),
           waktu_hasil=m + timedelta(minutes=150), radiolog=RADIOLOG_CONTOH,
           gambar=nih["file"], kesimpulan=nih["kesimpulan"], sumber_gambar=nih["sumber"],
           dilihat=json.dumps({dokter_user.nama: f"{m + timedelta(hours=4):%d/%m/%Y %H:%M}"}))
    db.session.commit()


def tambah_pasien_dummy():
    """Tambahkan pasien contoh sekali saja, juga ke database lama. No. RM mengikuti urutan biasa."""
    nama0, _, lahir0 = PASIEN_DUMMY[0][:3]
    if Pasien.query.filter_by(nama=nama0, tgl_lahir=date(*lahir0)).first():
        return
    for i, (nama, jk, lahir, alamat, gol, pj, alergi, riwayat) in enumerate(PASIEN_DUMMY, 1):
        db.session.add(Pasien(no_rm=buat_no_rm(), nama=nama, jenis_kelamin=jk, tgl_lahir=date(*lahir),
                              alamat=alamat, telepon=f"08133300{i:02d}", gol_darah=gol, penjamin=pj,
                              alergi=alergi, riwayat_penyakit=riwayat))
        db.session.flush()
    db.session.commit()


def migrasi_data_klinis():
    """Konversi alergi teks lama menjadi baris Alergi terstruktur & isi kode_icd rawat inap lama."""
    berubah = False
    for p in Pasien.query.all():
        if not p.alergi_items and p.alergi:
            terurai = urai_teks_alergi_lama(p.alergi)
            if terurai:
                for item in terurai:
                    p.alergi_items.append(Alergi(**item))
                db.session.flush()
                sinkron_kolom_alergi(p)
                berubah = True
            elif p.alergi.strip().casefold() in {"tidak ada", "tidak ada alergi", "tidak ada alergi obat"}:
                p.alergi = None
                berubah = True
    for r in RawatInap.query.filter(RawatInap.kode_icd.is_(None)).all():
        if r.rme and r.rme[0].kode_icd:
            r.kode_icd = r.rme[0].kode_icd
            berubah = True
    if berubah:
        db.session.commit()


def lengkapi_id_simulasi_semua():
    """Mode simulasi saja: isi ID SATUSEHAT contoh (berawalan SIM-) untuk semua pasien, dokter, dan kamar
    yang masih kosong, agar kunjungan bisa tercatat tanpa mengisi satu per satu. Tidak dijalankan
    bila kredensial SATUSEHAT sudah diatur, dan tidak mengubah ID yang sudah ada."""
    if satusehat_siap():
        return
    for p in Pasien.query.filter(db.or_(Pasien.satusehat_ihs_id.is_(None), Pasien.satusehat_ihs_id == "")):
        p.satusehat_ihs_id = f"SIM-PS-{p.id:04d}"
    for d in Dokter.query.filter(db.or_(Dokter.satusehat_ihs_id.is_(None), Dokter.satusehat_ihs_id == "")):
        d.satusehat_ihs_id = f"SIM-DR-{d.id:04d}"
    for k in Kamar.query.filter(db.or_(Kamar.satusehat_location_id.is_(None), Kamar.satusehat_location_id == "")):
        k.satusehat_location_id = f"SIM-LOC-{k.id:04d}"
    db.session.commit()


def seed():
    for kode, nama, bidang in MASTER_ICD10_SEED:
        ada_icd = Icd10.query.filter_by(kode=kode).first()
        if not ada_icd:
            db.session.add(Icd10(kode=kode, nama=nama, bidang=bidang))
        elif not ada_icd.bidang and bidang:
            ada_icd.bidang = bidang
    jenis_lab_seed = [
        ("Hemoglobin", "718-7", "g/dL", 12, 17),
        ("Leukosit", "6690-2", "10*3/uL", 4, 10),
        ("Trombosit", "777-3", "10*3/uL", 150, 400),
        ("Glukosa darah sewaktu", "2345-7", "mg/dL", 70, 140),
        ("Ureum", "3094-0", "mg/dL", 10, 50),
        ("Kreatinin", "2160-0", "mg/dL", 0.6, 1.3),
        ("Natrium", "2951-2", "mmol/L", 135, 145),
        ("Kalium", "2823-3", "mmol/L", 3.5, 5.1),
        ("Klorida", "2075-0", "mmol/L", 98, 107),
        ("Hematokrit", "4544-3", "%", 36, 50),
        ("Eritrosit", "789-8", "10*6/uL", 4, 5.5),
        ("CRP", "1988-5", "mg/L", 0, 5),
        ("AST (SGOT)", "1920-8", "U/L", 5, 40),
        ("ALT (SGPT)", "1742-6", "U/L", 7, 56),
        ("Bilirubin total", "1975-2", "mg/dL", 0.1, 1.2),
        ("HbA1c", "4548-4", "%", 4, 5.6),
        ("Kalsium", "17861-6", "mg/dL", 8.5, 10.5),
        ("Kolesterol total", "2093-3", "mg/dL", 0, 200),
    ]
    for nama, loinc, satuan, minimum, maksimum in jenis_lab_seed:
        if not JenisLab.query.filter_by(kode_loinc=loinc).first():
            db.session.add(JenisLab(
                nama=nama, kode_loinc=loinc, satuan=satuan,
                nilai_rujukan_min=minimum, nilai_rujukan_maks=maksimum,
            ))
    obat_seed = [
            ("Paracetamol", "Tablet", "500 mg"),
            ("Ibuprofen", "Tablet", "400 mg"),
            ("Asam mefenamat", "Kapsul", "500 mg"),
            ("Amoksisilin", "Kapsul", "500 mg"),
            ("Ampisilin", "Kapsul", "500 mg"),
            ("Azitromisin", "Tablet", "500 mg"),
            ("Sefiksim", "Kapsul", "200 mg"),
            ("Seftriakson", "Serbuk injeksi", "1 g"),
            ("Siprofloksasin", "Tablet", "500 mg"),
            ("Metronidazol", "Tablet", "500 mg"),
            ("Omeprazol", "Kapsul", "20 mg"),
            ("Pantoprazol", "Tablet", "40 mg"),
            ("Antasida", "Tablet kunyah", "200 mg/200 mg/50 mg"),
            ("Ondansetron", "Tablet", "4 mg"),
            ("Metoklopramid", "Tablet", "10 mg"),
            ("Amlodipin", "Tablet", "5 mg"),
            ("Amlodipin", "Tablet", "10 mg"),
            ("Kaptopril", "Tablet", "25 mg"),
            ("Furosemid", "Tablet", "40 mg"),
            ("Spironolakton", "Tablet", "25 mg"),
            ("Metformin", "Tablet", "500 mg"),
            ("Metformin", "Tablet", "850 mg"),
            ("Glimepirid", "Tablet", "2 mg"),
            ("Salbutamol", "Inhaler", "100 mcg/dosis"),
            ("Ambroksol", "Tablet", "30 mg"),
            ("Setirizin", "Tablet", "10 mg"),
            ("Loratadin", "Tablet", "10 mg"),
            ("Deksametason", "Tablet", "0,5 mg"),
            ("Hidrokortison", "Serbuk injeksi", "100 mg"),
            ("Insulin regular", "Cairan injeksi", "100 IU/mL"),
            ("Natrium klorida 0,9%", "Infus", "500 mL"),
            ("Ringer laktat", "Infus", "500 mL"),
            ("Dekstrosa 5%", "Infus", "500 mL"),
            ("Kalium klorida", "Konsentrat injeksi", "7,46%"),
            ("Lidokain", "Injeksi", "2%"),
    ]
    for nama, bentuk, kekuatan in obat_seed:
            ada = Obat.query.filter_by(nama=nama, bentuk=bentuk, kekuatan=kekuatan).first()
            if not ada:
                db.session.add(Obat(nama=nama, bentuk=bentuk, kekuatan=kekuatan))
    db.session.commit()
    if User.query.first():
        sinkron_akun()
        return
    for uname, pw, nama, role in daftar_akun():
        db.session.add(User(username=uname, password_hash=generate_password_hash(pw),
                            nama=nama, role=role))

    # 12 spesialis (2-3 dokter tiap spesialis) ditambah dokter umum IGD/poli umum.
    dokter = [Dokter(nama=n, spesialis=s) for n, s in [
        ("dr. Andi Prasetyo, Sp.PD", "Penyakit Dalam"),                       # 0
        ("dr. Rina Kartika, Sp.A", "Anak"),                                   # 1
        ("dr. Budi Hartono, Sp.B", "Bedah Umum"),                             # 2
        ("dr. Maya Lestari, Sp.OG", "Kebidanan dan Kandungan"),               # 3
        ("dr. Hendra Wijaya, Sp.JP", "Jantung dan Pembuluh Darah"),           # 4
        ("dr. Sri Rahayu, Sp.PD", "Penyakit Dalam"),                          # 5
        ("dr. Yusuf Hidayat, Sp.PD-KGEH", "Penyakit Dalam"),                  # 6
        ("dr. Anisa Putri, Sp.A", "Anak"),                                    # 7
        ("dr. Fikri Maulana, Sp.A", "Anak"),                                  # 8
        ("dr. Dimas Saputra, Sp.B", "Bedah Umum"),                            # 9
        ("dr. Wulan Sari, Sp.OG", "Kebidanan dan Kandungan"),                 # 10
        ("dr. Teguh Santoso, Sp.OG", "Kebidanan dan Kandungan"),              # 11
        ("dr. Lukman Hakim, Sp.JP", "Jantung dan Pembuluh Darah"),            # 12
        ("dr. Ratna Dewi, Sp.N", "Neurologi (Saraf)"),                        # 13
        ("dr. Bambang Sutrisno, Sp.N", "Neurologi (Saraf)"),                  # 14
        ("dr. Indah Permatasari, Sp.P", "Pulmonologi (Paru)"),                # 15
        ("dr. Arif Rahman, Sp.P", "Pulmonologi (Paru)"),                      # 16
        ("dr. Galih Pratama, Sp.OT", "Orthopedi dan Traumatologi"),           # 17
        ("dr. Siska Amelia, Sp.OT", "Orthopedi dan Traumatologi"),            # 18
        ("dr. Reza Firmansyah, Sp.U", "Urologi"),                             # 19
        ("dr. Nanda Kurniawan, Sp.U", "Urologi"),                             # 20
        ("dr. Putri Ayu Lestari, Sp.DVE", "Dermatologi dan Venereologi"),     # 21
        ("dr. Laras Wijayanti, Sp.DVE", "Dermatologi dan Venereologi"),       # 22
        ("dr. Hasan Basri, Sp.BS", "Bedah Saraf"),                            # 23
        ("dr. Okta Wirawan, Sp.BS", "Bedah Saraf"),                           # 24
        ("dr. Melinda Susanti, Sp.An", "Anestesiologi dan Terapi Intensif"),  # 25
        ("dr. Gilang Ramadhan, Sp.An", "Anestesiologi dan Terapi Intensif"),  # 26
        ("dr. Kurnia Sari", "Dokter Umum"),                                   # 27
        ("dr. Rizky Aditya", "Dokter Umum"),                                  # 28
        ("dr. Nadia Safitri", "Dokter Umum"),                                 # 29
    ]]
    db.session.add_all(dokter)

    # 16 kamar, 40 bed: VIP 1 bed, kelas 1 dua bed, kelas 2 tiga bed, kelas 3 empat bed.
    spesifikasi = ([(f"Anggrek {n}", "VIP", 900000, 1) for n in (101, 102, 103, 104)]
                   + [(f"Melati {n}", "Kelas 1", 500000, 2) for n in (201, 202, 203, 204)]
                   + [(f"Dahlia {n}", "Kelas 2", 300000, 3) for n in (301, 302, 303, 304)]
                   + [(f"Kenanga {n}", "Kelas 3", 150000, 4) for n in (401, 402, 403, 404)])
    bed_map = {}
    for nama, kelas, tarif, n in spesifikasi:
        k = Kamar(nama=nama, kelas=kelas, tarif=tarif)
        k.beds = [Bed(nomor=i) for i in range(1, n + 1)]
        for b in k.beds:
            bed_map[(nama, b.nomor)] = b
        db.session.add(k)

    data_pasien = [
        ("Siti Aminah", "P", date(1978, 3, 14), "Jl. Merdeka No. 12, Malang", "O", "BPJS"),
        ("Budi Santoso", "L", date(1965, 11, 2), "Jl. Pahlawan No. 45, Sidoarjo", "A", "BPJS"),
        ("Dewi Lestari", "P", date(1992, 7, 21), "Jl. Mawar No. 3, Surabaya", "B", "Asuransi"),
        ("Agus Wijaya", "L", date(1984, 1, 30), "Jl. Diponegoro No. 88, Gresik", "AB", "Umum"),
        ("Rina Marlina", "P", date(2016, 5, 9), "Jl. Kenanga No. 7, Mojokerto", "A", "BPJS"),
        ("Hadi Kusuma", "L", date(1958, 9, 17), "Jl. Veteran No. 21, Kediri", "O", "BPJS"),
        ("Nur Aini", "P", date(1999, 12, 5), "Jl. Anggrek No. 19, Surabaya", "B", "Umum"),
        ("Fajar Ramadhan", "L", date(1990, 4, 25), "Jl. Sudirman No. 60, Pasuruan", "O", "Asuransi"),
        ("Lia Permata", "P", date(1987, 8, 11), "Jl. Cendana No. 5, Jombang", "A", "BPJS"),
        ("Joko Susilo", "L", date(1952, 2, 3), "Jl. Gajah Mada No. 33, Madiun", "AB", "BPJS"),
        ("Sri Wahyuni", "P", date(1971, 6, 28), "Jl. Melati No. 14, Blitar", "O", "Umum"),
        ("Bayu Pratama", "L", date(2003, 10, 19), "Jl. Kartini No. 9, Surabaya", "B", "Umum"),
        ("Eka Putri", "P", date(1995, 3, 2), "Jl. Flamboyan No. 27, Sidoarjo", "A", "Asuransi"),
        ("Rudi Hartanto", "L", date(1969, 5, 15), "Jl. Pemuda No. 71, Probolinggo", "O", "BPJS"),
        ("Ahmad Fauzi", "L", date(1975, 8, 8), "Jl. Ahmad Yani No. 102, Surabaya", "O", "BPJS"),
        ("Putri Rahmawati", "P", date(1998, 2, 17), "Jl. Teuku Umar No. 8, Malang", "A", "BPJS"),
        ("Wahyu Nugroho", "L", date(1960, 12, 1), "Jl. Hayam Wuruk No. 56, Kediri", "B", "BPJS"),
        ("Indah Sulistyowati", "P", date(1988, 9, 23), "Jl. Sumatra No. 40, Surabaya", "O", "Asuransi"),
        ("Dimas Aditya", "L", date(2019, 4, 12), "Jl. Kalimantan No. 15, Sidoarjo", "A", "BPJS"),
        ("Kartini Handayani", "P", date(1949, 11, 30), "Jl. Panglima Sudirman No. 3, Tuban", "AB", "BPJS"),
        ("Yoga Pratama", "L", date(2001, 7, 4), "Jl. Raya Darmo No. 77, Surabaya", "B", "Umum"),
        ("Ayu Kusumawati", "P", date(1993, 1, 27), "Jl. Imam Bonjol No. 11, Malang", "O", "Asuransi"),
        ("Slamet Riyadi", "L", date(1955, 3, 19), "Jl. Brawijaya No. 25, Lamongan", "A", "BPJS"),
        ("Nabila Azzahra", "P", date(2021, 10, 2), "Jl. Mangga No. 6, Gresik", "O", "BPJS"),
        ("Hendro Saputro", "L", date(1980, 6, 14), "Jl. Basuki Rahmat No. 90, Surabaya", "B", "Asuransi"),
        ("Ratih Purwasih", "P", date(1983, 12, 9), "Jl. Jaksa Agung Suprapto No. 18, Malang", "A", "Umum"),
        ("Arif Setiawan", "L", date(1972, 5, 22), "Jl. Ngagel Jaya No. 31, Surabaya", "O", "BPJS"),
        ("Mega Safitri", "P", date(1996, 8, 30), "Jl. Rungkut Asri No. 12, Surabaya", "B", "BPJS"),
        ("Bambang Irawan", "L", date(1963, 2, 11), "Jl. Wahidin No. 47, Pasuruan", "AB", "BPJS"),
        ("Citra Anggraini", "P", date(1990, 11, 5), "Jl. Kusuma Bangsa No. 9, Mojokerto", "A", "Asuransi"),
    ]
    pasien = []
    for i, (n, jk, lahir, alamat, gol, pj) in enumerate(data_pasien, 1):
        p = Pasien(no_rm=f"RM-{i:06d}", nama=n, jenis_kelamin=jk, tgl_lahir=lahir,
                   alamat=alamat, telepon=f"0812345600{i:02d}", gol_darah=gol, penjamin=pj)
        pasien.append(p)
        db.session.add(p)
    for i, (alergi, riwayat) in {
        0: ("Tidak ada alergi obat", "Hipertensi sejak 2019, kontrol rutin"),
        1: ("Alergi penisilin (ruam)", "Hipertensi dan dislipidemia sejak 2015"),
        2: ("Tidak ada alergi", "Riwayat seksio sesarea tahun 2020"),
        3: ("Alergi seafood", "Tidak ada riwayat penyakit kronis"),
        4: ("Tidak ada alergi", "Imunisasi dasar lengkap"),
        5: ("Alergi sulfa", "Diabetes melitus tipe 2 sejak 2012"),
        6: ("Tidak ada alergi", "Tidak ada riwayat penyakit kronis"),
        8: ("Alergi amoksisilin (gatal)", "Asma ringan saat kecil"),
        9: ("Tidak ada alergi", "Riwayat merokok 30 tahun, hipertensi"),
        10: ("Alergi debu", "Asma sejak remaja"),
        12: ("Alergi ibuprofen (sesak)", "Gastritis kronis"),
        13: ("Tidak ada alergi", "Hipertensi sejak 2018"),
        14: ("Tidak ada alergi", "Hipertensi tidak terkontrol, dislipidemia"),
        16: ("Tidak ada alergi", "Hepatitis B kronis sejak 2010"),
        18: ("Alergi telur", "Riwayat kejang demam usia 2 tahun, imunisasi lengkap"),
        19: ("Alergi kodein", "PPOK, mantan perokok berat, hipertensi"),
        21: ("Tidak ada alergi", "Kehamilan pertama, ANC rutin di bidan"),
        22: ("Tidak ada alergi", "Diabetes melitus tipe 2, hipertensi"),
        23: ("Tidak ada alergi", "Imunisasi dasar lengkap, BBLR saat lahir"),
        24: ("Alergi metamizol", "Obesitas, dislipidemia"),
        26: ("Tidak ada alergi", "Kontak serumah dengan penderita TB"),
        27: ("Alergi kacang", "Tidak ada riwayat penyakit kronis"),
        28: ("Alergi kontras iodin", "Penyakit ginjal kronik, hemodialisis 2x seminggu sejak 2023"),
        29: ("Tidak ada alergi", "Riwayat batu ginjal tahun 2022"),
    }.items():
        pasien[i].alergi, pasien[i].riwayat_penyakit = alergi, riwayat
    db.session.flush()

    sekarang = datetime.now()
    # (pasien, dokter, (kamar, bed), hari lalu, diagnosa, ICD-10, rencana, resep, tindakan,
    #  (TD, nadi, suhu, RR, SpO2), lama rawat bila sudah pulang atau None, cara pulang)
    kasus = [
        (0, 0, ("Dahlia 301", 1), 3, "Demam berdarah dengue (DBD) grade II", "A91",
         "Rawat inap, pantau trombosit dan hematokrit tiap 12 jam", "Infus RL 500 ml/8 jam; Paracetamol 500 mg 3x1",
         "Pemasangan infus, cek darah lengkap serial", ("110/70", 96, 38.6, 20, 98), None, None),
        (1, 4, ("Melati 201", 1), 5, "Gagal jantung kongestif NYHA III", "I50.0",
         "Batasi cairan 1,5 L/hari, monitor balans cairan dan EKG", "Furosemid 40 mg IV 2x1; Captopril 12,5 mg 2x1; Spironolakton 25 mg 1x1",
         "Pemasangan oksigen nasal 3 L/menit, EKG, foto toraks", ("150/90", 104, 36.7, 24, 93), None, None),
        (2, 3, ("Anggrek 101", 1), 1, "Pasca persalinan seksio sesarea", "O82",
         "Mobilisasi dini, rawat luka operasi, edukasi menyusui", "Asam mefenamat 500 mg 3x1; Cefadroxil 500 mg 2x1",
         "Seksio sesarea, perawatan luka", ("120/80", 88, 36.9, 18, 99), None, None),
        (3, 17, ("Dahlia 302", 1), 2, "Fraktur tibia dekstra, pasca ORIF", "S82.2",
         "Imobilisasi, kontrol nyeri, fisioterapi bertahap", "Ketorolac 30 mg IV 3x1; Ceftriaxone 1 g IV 2x1",
         "Open reduction internal fixation (ORIF)", ("125/80", 90, 37.2, 18, 98), None, None),
        (4, 1, ("Kenanga 401", 1), 2, "Gastroenteritis akut dengan dehidrasi sedang", "A09",
         "Rehidrasi, diet lunak, pantau frekuensi diare", "Zinc 20 mg 1x1; Oralit setiap diare; Infus KaEN 3B",
         "Pemasangan infus, cek elektrolit", ("100/60", 118, 37.9, 26, 98), None, None),
        (5, 5, ("Melati 201", 2), 6, "Diabetes melitus tipe 2 dengan hiperglikemia", "E11.9",
         "Atur diet DM 1700 kkal, koreksi gula darah, edukasi", "Insulin aspart sesuai skala; Insulin glargine 10 IU malam",
         "Cek gula darah 4x sehari", ("140/90", 92, 36.8, 20, 97), None, None),
        (6, 0, ("Dahlia 303", 1), 4, "Demam tifoid", "A01.0",
         "Tirah baring, diet lunak, observasi demam", "Ceftriaxone 2 g IV 1x1; Paracetamol 500 mg 3x1",
         "Pemasangan infus, tes Widal dan Tubex", ("110/70", 84, 38.9, 20, 98), None, None),
        (9, 12, ("Anggrek 102", 1), 4, "Infark miokard akut (STEMI anterior)", "I21.9",
         "Monitor EKG kontinu, rencana angiografi koroner", "Aspirin 80 mg 1x1; Clopidogrel 75 mg 1x1; Atorvastatin 40 mg 1x1",
         "EKG 12 lead serial, cek troponin", ("140/85", 98, 36.6, 22, 95), None, None),
        (14, 13, ("Melati 202", 1), 3, "Stroke iskemik akut, hemiparesis kanan", "I63.9",
         "Posisi kepala 30 derajat, fisioterapi, cegah aspirasi", "Aspirin 160 mg 1x1; Citicoline 500 mg IV 2x1; Amlodipin 10 mg 1x1",
         "CT scan kepala tanpa kontras", ("170/100", 86, 36.8, 20, 96), None, None),
        (16, 6, ("Kenanga 402", 1), 7, "Sirosis hati dengan asites", "K74.6",
         "Diet rendah garam, pantau lingkar perut dan berat badan harian", "Spironolakton 100 mg 1x1; Propranolol 10 mg 2x1; Laktulosa sirup 3x15 ml",
         "Parasentesis diagnostik, USG abdomen", ("100/70", 88, 36.7, 20, 97), None, None),
        (19, 15, ("Melati 203", 1), 4, "PPOK eksaserbasi akut", "J44.1",
         "Oksigen target SpO2 88-92%, nebulisasi, fisioterapi dada", "Nebulisasi salbutamol-ipratropium 3x1; Metilprednisolon 62,5 mg IV 1x1",
         "Nebulisasi, analisa gas darah", ("140/80", 102, 37.4, 26, 90), None, None),
        (18, 7, ("Kenanga 401", 2), 2, "Kejang demam sederhana", "R56.0",
         "Observasi kejang, kompres hangat, edukasi orang tua", "Paracetamol sirup 160 mg 4x1; Diazepam rektal 5 mg bila kejang",
         "Pemasangan infus, cek darah lengkap", ("90/60", 120, 38.7, 28, 98), None, None),
        (23, 8, ("Kenanga 401", 3), 1, "Bronkopneumonia", "J18.0",
         "Oksigen bila sesak, nebulisasi, pantau tanda distres napas", "Ampisilin 200 mg IV 4x1; Gentamisin 20 mg IV 1x1; Nebulisasi NaCl 3%",
         "Foto toraks, nebulisasi", ("90/60", 132, 38.3, 40, 94), None, None),
        (22, 19, ("Dahlia 304", 1), 2, "Benign prostatic hyperplasia, pasca TURP", "N40",
         "Irigasi kateter kontinu, pantau warna urin", "Ceftriaxone 1 g IV 2x1; Tamsulosin 0,4 mg 1x1",
         "Transurethral resection of the prostate (TURP)", ("135/85", 82, 36.9, 18, 98), None, None),
        (21, 10, ("Anggrek 103", 1), 2, "Preeklampsia berat, hamil 36 minggu", "O14.1",
         "Pantau tekanan darah tiap jam, terminasi kehamilan bila memburuk", "MgSO4 sesuai protokol; Nifedipin 10 mg 3x1",
         "CTG, cek protein urin", ("165/110", 96, 36.8, 20, 98), None, None),
        (24, 9, ("Melati 204", 1), 1, "Kolelitiasis simptomatik", "K80.2",
         "Puasa pra operasi, rencana kolesistektomi laparoskopi", "Ketorolac 30 mg IV 3x1; Ceftriaxone 1 g IV 1x1",
         "USG abdomen, konsul anestesi", ("130/80", 90, 37.3, 20, 98), None, None),
        (20, 23, ("Anggrek 104", 1), 2, "Cedera kepala sedang pasca kecelakaan lalu lintas", "S06.0",
         "Observasi GCS tiap jam, posisi kepala 30 derajat", "Ceftriaxone 1 g IV 2x1; Ranitidin 50 mg IV 2x1; Paracetamol 1 g IV 3x1",
         "CT scan kepala, jahit luka robek", ("120/80", 76, 37.0, 18, 98), None, None),
        (26, 16, ("Kenanga 403", 1), 5, "Tuberkulosis paru kasus baru", "A15.0",
         "Mulai OAT kategori 1, edukasi etika batuk, isolasi", "OAT FDC 4 tablet 1x1; Vitamin B6 10 mg 1x1",
         "Tes cepat molekuler (TCM) sputum, foto toraks", ("120/80", 94, 37.8, 22, 95), None, None),
        (28, 5, ("Kenanga 403", 2), 3, "Penyakit ginjal kronik stadium 5", "N18.5",
         "Hemodialisis terjadwal, batasi cairan dan kalium", "Asam folat 1 mg 1x1; CaCO3 500 mg 3x1; Eritropoietin 3000 IU 2x/minggu",
         "Hemodialisis", ("160/95", 88, 36.6, 22, 96), None, None),
        (27, 21, ("Dahlia 302", 2), 2, "Selulitis tungkai kiri", "L03.1",
         "Elevasi tungkai, tandai batas kemerahan, kompres", "Cefazolin 1 g IV 3x1; Paracetamol 500 mg 3x1",
         "Perawatan luka, cek darah lengkap", ("120/70", 92, 38.1, 20, 98), None, None),
        # Pasien yang sudah pulang
        (7, 2, ("Dahlia 301", 2), 9, "Apendisitis akut, pasca apendektomi", "K35.8",
         "Pasca apendektomi, mobilisasi dan diet bertahap", "Ceftriaxone 1 g IV 2x1; Ketorolac 30 mg IV 3x1",
         "Apendektomi", ("120/80", 92, 37.9, 20, 98), 4, "Sembuh"),
        (8, 15, ("Kenanga 404", 1), 12, "Pneumonia komunitas", "J18.9",
         "Oksigen bila SpO2 < 94%, antibiotik sesuai pedoman", "Levofloksasin 750 mg 1x1; Ambroksol 30 mg 3x1",
         "Foto toraks, kultur sputum", ("110/70", 104, 38.8, 26, 93), 5, "Sembuh"),
        (10, 16, ("Melati 202", 2), 15, "Asma eksaserbasi akut sedang", "J45.9",
         "Nebulisasi tiap 6 jam, oksigen, evaluasi peak flow", "Nebulisasi salbutamol 3x1; Metilprednisolon 4 mg 3x1",
         "Nebulisasi", ("130/80", 108, 36.9, 28, 92), 3, "Membaik"),
        (12, 11, ("Dahlia 303", 2), 20, "Persalinan spontan pervaginam", "O80",
         "Observasi kala IV, edukasi menyusui", "Asam mefenamat 500 mg 3x1; Tablet tambah darah 1x1",
         "Pertolongan persalinan normal", ("120/80", 86, 36.8, 18, 99), 2, "Sembuh"),
        (25, 9, ("Melati 203", 2), 25, "Hernia inguinalis lateralis dekstra, pasca herniorafi", "K40.9",
         "Mobilisasi bertahap, hindari mengangkat beban berat", "Cefadroxil 500 mg 2x1; Asam mefenamat 500 mg 3x1",
         "Herniorafi", ("125/80", 80, 36.7, 18, 99), 3, "Sembuh"),
        (29, 20, ("Dahlia 304", 2), 18, "Batu ginjal kiri, pasca ureteroskopi", "N20.0",
         "Minum air putih 2-3 L/hari, kontrol USG 2 minggu", "Ciprofloxacin 500 mg 2x1; Natrium diklofenak 50 mg 2x1",
         "Ureteroskopi dan litotripsi laser", ("130/80", 84, 36.8, 18, 98), 3, "Membaik"),
    ]
    instruksi_harian = [("Mual dan lemas", "Lanjutkan infus dan obat sesuai advis"),
                        ("Nyeri berkurang, nafsu makan membaik", "Diet lunak, pantau cairan masuk dan keluar"),
                        ("Keluhan membaik, mulai mobilisasi", "Evaluasi ulang saat visite besok pagi")]
    for pi, di, (kamar_nm, bed_no), hari, diag, icd, rencana, resep, tindakan, vital, lama, cara in kasus:
        td, nadi, suhu, rr, spo2 = vital
        bed = bed_map[(kamar_nm, bed_no)]
        masuk = (sekarang - timedelta(days=hari)).replace(hour=9, minute=20, second=0, microsecond=0)
        r = RawatInap(no_rawat=f"RI-{masuk:%Y%m%d}-{pi + 1:03d}", pasien=pasien[pi],
                      dokter=dokter[di], tgl_masuk=masuk, kode_icd=icd, diagnosa_awal=diag)
        rb = RiwayatBed(bed=bed, mulai=masuk, tarif=bed.kamar.tarif)
        r.riwayat_bed.append(rb)
        for h in range(min(hari, 3) if lama is None else 2):
            keluhan, instruksi = instruksi_harian[h % 3]
            r.catatan.append(Catatan(
                waktu=masuk + timedelta(days=h, hours=5), penulis_id=3 if h % 2 == 0 else 2,
                suhu=round(max(36.5, suhu - h * 0.6), 1), tekanan_darah=td if h == 0 else ["130/85", "120/80"][h % 2],
                nadi=max(80, nadi - h * 6), keluhan=keluhan, instruksi=instruksi))
        r.rme.append(Rme(
            pasien=pasien[pi], dokter=dokter[di], penulis_id=2, waktu=masuk + timedelta(hours=1),
            jenis="Rawat inap", keluhan=f"Pasien masuk untuk perawatan dengan diagnosa awal: {diag}.",
            tekanan_darah=td, nadi=nadi, suhu=suhu, respirasi=rr, spo2=spo2,
            berat_badan=(14 + pi % 5) if pasien[pi].umur < 12 else 55 + pi % 20,
            tinggi_badan=(95 + pi % 10) if pasien[pi].umur < 12 else 155 + pi % 15,
            pemeriksaan="Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.",
            kode_icd=icd, diagnosa=diag, rencana=rencana, tindakan=tindakan, resep=resep))
        if lama is not None:
            keluar = masuk + timedelta(days=lama, hours=3)
            rb.selesai = keluar
            r.tgl_keluar, r.status = keluar, "pulang"
            r.cara_pulang = cara
            r.ringkasan_pulang = "Kondisi stabil, kontrol rawat jalan 1 minggu."
            r.total_biaya = rb.biaya
        db.session.add(r)

    # (pasien, dokter, hari lalu, jenis, keluhan, ICD-10, diagnosa, rencana, resep)
    rawat_jalan = [
        (10, 27, 6, "Rawat jalan", "Batuk pilek dan nyeri tenggorokan 3 hari", "J06.9", "Infeksi saluran napas atas akut", "Istirahat, banyak minum", "Paracetamol 500 mg 3x1; CTM 4 mg 2x1"),
        (11, 28, 12, "Rawat jalan", "Nyeri ulu hati, mual setelah makan pedas", "K30", "Dispepsia", "Hindari makanan pedas dan asam", "Omeprazol 20 mg 2x1; Antasida 3x1"),
        (12, 6, 20, "Rawat jalan", "Perut perih dan sering sendawa", "K29.7", "Gastritis", "Makan teratur, kurangi kopi", "Lansoprazol 30 mg 1x1; Sukralfat sirup 3x1"),
        (13, 12, 8, "Rawat jalan", "Pusing dan tengkuk berat", "I10", "Hipertensi esensial", "Diet rendah garam, kontrol 2 minggu", "Amlodipin 10 mg 1x1"),
        (5, 5, 40, "Rawat jalan", "Kontrol rutin diabetes, kadang lemas", "E11.9", "Diabetes melitus tipe 2", "Cek HbA1c, edukasi diet", "Metformin 500 mg 2x1; Glimepirid 2 mg 1x1"),
        (3, 21, 30, "Rawat jalan", "Gatal dan ruam kemerahan di lengan", "L30.9", "Dermatitis", "Hindari alergen, gunakan pelembap", "Cetirizin 10 mg 1x1; Hidrokortison krim 1%"),
        (7, 19, 18, "Rawat jalan", "Nyeri berkemih dan sering BAK", "N39.0", "Infeksi saluran kemih", "Perbanyak minum air putih", "Ciprofloxacin 500 mg 2x1"),
        (15, 10, 14, "Rawat jalan", "Kontrol kehamilan 28 minggu, tidak ada keluhan", "Z34.0", "Pemeriksaan kehamilan normal", "Kontrol tiap 2 minggu, USG bulan depan", "Tablet tambah darah 1x1; Kalsium 500 mg 1x1"),
        (17, 14, 10, "Rawat jalan", "Sakit kepala berdenyut sebelah kiri, mual", "G43.9", "Migren", "Catat pencetus, tidur cukup", "Paracetamol 1 g bila nyeri; Flunarizin 5 mg 1x1 malam"),
        (17, 22, 33, "Rawat jalan", "Bercak putih bersisik di punggung", "B36.0", "Pityriasis versicolor", "Jaga kulit tetap kering", "Ketokonazol krim 2%; Ketokonazol sampo 2x seminggu"),
        (11, 18, 4, "IGD", "Nyeri pergelangan kaki kanan setelah terkilir saat futsal", "S93.4", "Sprain pergelangan kaki", "RICE, kontrol poli orthopedi 1 minggu", "Natrium diklofenak 50 mg 2x1"),
        (20, 29, 3, "IGD", "Luka robek di pelipis kiri setelah jatuh dari motor", "S01.4", "Vulnus laceratum regio temporal", "Rawat luka, observasi tanda cedera kepala", "Asam mefenamat 500 mg 3x1; Amoksisilin 500 mg 3x1"),
        (19, 4, 45, "Rawat jalan", "Kontrol hipertensi, kaki sedikit bengkak", "I10", "Hipertensi esensial", "Diet rendah garam, cek fungsi ginjal", "Amlodipin 5 mg 1x1; Candesartan 8 mg 1x1"),
        (22, 0, 60, "Rawat jalan", "Kontrol diabetes dan tekanan darah", "E11.9", "Diabetes melitus tipe 2", "Cek gula darah puasa dan HbA1c", "Metformin 500 mg 3x1; Amlodipin 5 mg 1x1"),
        (25, 27, 35, "IGD", "Nyeri perut kanan bawah hilang timbul", "R10.3", "Nyeri perut kanan bawah, suspek hernia", "Konsul bedah umum, USG inguinal", "Paracetamol 500 mg 3x1"),
        (23, 1, 28, "Rawat jalan", "Imunisasi dan pemeriksaan tumbuh kembang", "Z00.1", "Pemeriksaan kesehatan rutin anak", "Lanjut imunisasi sesuai jadwal", "-"),
        (26, 15, 7, "Rawat jalan", "Batuk lebih dari 3 minggu, keringat malam", "R05", "Batuk kronik, suspek TB paru", "Tes cepat molekuler sputum, foto toraks", "Ambroksol 30 mg 3x1"),
        (29, 20, 60, "Rawat jalan", "Nyeri pinggang kiri menjalar ke perut bawah", "N20.0", "Batu ginjal kiri", "USG ginjal, rencana ureteroskopi", "Natrium diklofenak 50 mg 2x1; Tamsulosin 0,4 mg 1x1"),
    ]
    for pi, di, hari_lalu, jenis, keluhan, icd, diag, rencana, resep in rawat_jalan:
        p = pasien[pi]
        anak = p.umur < 12
        db.session.add(Rme(
            pasien=p, dokter=dokter[di], penulis_id=2, jenis=jenis,
            waktu=(sekarang - timedelta(days=hari_lalu)).replace(hour=10, minute=15, second=0, microsecond=0),
            keluhan=keluhan, tekanan_darah=("90/60" if anak else "150/90" if icd == "I10" else "120/80"),
            nadi=110 if anak else 82, suhu=36.8, respirasi=24 if anak else 18, spo2=98,
            berat_badan=(14 + pi % 5) if anak else 55 + pi % 20,
            tinggi_badan=(95 + pi % 10) if anak else 155 + pi % 15,
            pemeriksaan="Keadaan umum baik, tidak tampak sakit berat.", kode_icd=icd,
            diagnosa=diag, rencana=rencana, tindakan="-" if jenis != "IGD" else "Perawatan luka/imobilisasi sesuai kasus",
            resep=resep))
    db.session.commit()


os.makedirs(app.instance_path, exist_ok=True)

with app.app_context():
    db.create_all()
    columns = {
        "pasien": {"satusehat_ihs_id": "VARCHAR(64)"},
        "rme": {
            "satusehat_encounter_id": "VARCHAR(64)",
            "satusehat_practitioner_id": "VARCHAR(64)",
            "satusehat_status": "VARCHAR(20)",
            "satusehat_dikirim_pada": "DATETIME",
            "satusehat_response": "TEXT",
            "satusehat_observation_ids": "TEXT",
            "satusehat_condition_id": "VARCHAR(64)",
            "satusehat_condition_status": "VARCHAR(20)",
            "satusehat_condition_dikirim_pada": "DATETIME",
            "satusehat_condition_response": "TEXT",
            "satusehat_condition_hash": "VARCHAR(64)",
        },
        "rawat_inap": {
            "kode_icd": "VARCHAR(10)",
            "satusehat_encounter_id": "VARCHAR(64)",
            "satusehat_status": "VARCHAR(20)",
            "satusehat_dikirim_pada": "DATETIME",
            "satusehat_response": "TEXT",
            "satusehat_hash": "VARCHAR(64)",
            "satusehat_composition_id": "VARCHAR(64)",
            "satusehat_composition_status": "VARCHAR(20)",
            "satusehat_composition_dikirim_pada": "DATETIME",
            "satusehat_composition_response": "TEXT",
            "satusehat_composition_hash": "VARCHAR(64)",
        },
        "dokter": {"satusehat_ihs_id": "VARCHAR(64)"},
        "kamar": {"satusehat_location_id": "VARCHAR(64)"},
    }
    with db.engine.begin() as connection:
        inspector = inspect(db.engine)
        for table, definitions in columns.items():
            existing = {column["name"] for column in inspector.get_columns(table)}
            for name, sql_type in definitions.items():
                if name not in existing:
                    connection.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {name} {sql_type}")
    seed()
    tambah_pasien_dummy()
    tambah_radiologi_dummy()
    migrasi_data_klinis()
    lengkapi_id_simulasi_semua()

if __name__ == "__main__":
    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", 5000)),
        debug=os.environ.get("FLASK_DEBUG") == "1",
    )
