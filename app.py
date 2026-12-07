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
import os
import re
import secrets
from urllib.parse import quote_plus, urlsplit, urlunsplit
from datetime import date, datetime, time, timedelta
from functools import wraps

from flask import (Flask, abort, flash, g, redirect, render_template, request,
                   session, url_for)
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import case, func, or_
from werkzeug.security import check_password_hash, generate_password_hash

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
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
)
db = SQLAlchemy(app)
print(f"[SIMRS] Database aktif: {DB_BACKEND}")

KELAS = ["VIP", "Kelas 1", "Kelas 2", "Kelas 3"]
PENJAMIN = ["Umum", "BPJS", "Asuransi"]
GOL_DARAH = ["-", "A", "B", "AB", "O"]
CARA_PULANG = ["Sembuh", "Membaik", "Dirujuk",
               "Pulang atas permintaan sendiri", "Meninggal"]
JENIS_RME = ["Rawat inap", "Rawat jalan", "IGD"]
ICD10 = [
    ("A01.0", "Demam tifoid"), ("A09", "Gastroenteritis dan kolitis"),
    ("A91", "Demam berdarah dengue"), ("E11.9", "Diabetes melitus tipe 2"),
    ("I10", "Hipertensi esensial"), ("I21.9", "Infark miokard akut"),
    ("I50.0", "Gagal jantung kongestif"), ("J06.9", "Infeksi saluran napas atas akut"),
    ("J18.9", "Pneumonia"), ("K29.7", "Gastritis"), ("K30", "Dispepsia"),
    ("K35.8", "Apendisitis akut"), ("L30.9", "Dermatitis"), ("N39.0", "Infeksi saluran kemih"),
    ("O82", "Persalinan dengan seksio sesarea"), ("R50.9", "Demam tidak spesifik"),
    ("R51", "Sakit kepala"), ("S82.2", "Fraktur tulang tibia"), ("D64.9", "Anemia"),
    ("J45.9", "Asma"), ("K21.9", "Penyakit refluks gastroesofagus"),
]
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
    alergi = db.Column(db.String(255))            # data RME: alergi obat/makanan
    riwayat_penyakit = db.Column(db.Text)         # data RME: riwayat penyakit dahulu
    rme = db.relationship("Rme", back_populates="pasien", order_by="Rme.waktu.desc()")
    rawat = db.relationship("RawatInap", back_populates="pasien",
                            order_by="RawatInap.tgl_masuk.desc()")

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
    rawat = db.relationship("RawatInap", back_populates="dokter")


class Kamar(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nama = db.Column(db.String(60), unique=True, nullable=False)
    kelas = db.Column(db.String(20), nullable=False)
    tarif = db.Column(db.Integer, nullable=False)  # rupiah per hari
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
    diagnosa_awal = db.Column(db.String(255), nullable=False)
    status = db.Column(db.String(10), nullable=False, default="dirawat")
    cara_pulang = db.Column(db.String(60))
    ringkasan_pulang = db.Column(db.Text)
    total_biaya = db.Column(db.Integer)  # terisi saat pasien pulang
    pasien = db.relationship("Pasien", back_populates="rawat")
    dokter = db.relationship("Dokter", back_populates="rawat")
    riwayat_bed = db.relationship("RiwayatBed", back_populates="rawat",
                                  order_by="RiwayatBed.mulai",
                                  cascade="all, delete-orphan")
    catatan = db.relationship("Catatan", back_populates="rawat",
                              order_by="Catatan.waktu.desc()",
                              cascade="all, delete-orphan")
    rme = db.relationship("Rme", back_populates="rawat")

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
                JENIS_RME=JENIS_RME, ICD10=ICD10)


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
    return render_template(
        "dashboard.html",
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


def _isi_pasien(p, f, lahir):
    p.nama = f["nama"].strip()
    p.jenis_kelamin = f["jenis_kelamin"]
    p.tgl_lahir = lahir
    p.alamat = f.get("alamat", "").strip()
    p.telepon = f.get("telepon", "").strip()
    p.gol_darah = f.get("gol_darah") if f.get("gol_darah") in GOL_DARAH else "-"
    p.penjamin = f.get("penjamin") if f.get("penjamin") in PENJAMIN else "Umum"
    p.alergi = f.get("alergi", "").strip()[:255]
    p.riwayat_penyakit = f.get("riwayat_penyakit", "").strip()


@app.route("/pasien/baru", methods=["GET", "POST"])
@login_required
def pasien_baru():
    if request.method == "POST":
        errors, lahir = _validasi_pasien(request.form)
        if not errors:
            p = Pasien(no_rm=buat_no_rm())
            _isi_pasien(p, request.form, lahir)
            db.session.add(p)
            db.session.commit()
            flash(f"Pasien {p.nama} tersimpan dengan nomor {p.no_rm}.", "success")
            return redirect(url_for("pasien_detail", id=p.id))
        for e in errors:
            flash(e, "danger")
    return render_template("pasien_form.html", pasien=None, form=request.form)


@app.route("/pasien/<int:id>")
@login_required
def pasien_detail(id):
    return render_template("pasien_detail.html", pasien=db.get_or_404(Pasien, id))


@app.route("/pasien/<int:id>/ubah", methods=["GET", "POST"])
@login_required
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
                riwayat_penyakit=p.riwayat_penyakit)
    return render_template("pasien_form.html", pasien=p, form=form)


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
@login_required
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
            k = Kamar(nama=nama, kelas=request.form["kelas"], tarif=tarif)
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
            db.session.commit()
            flash("Data kamar diperbarui. Pasien yang sudah masuk tetap memakai tarif lama.", "success")
            return redirect(url_for("kamar_list"))
        for e in errors:
            flash(e, "danger")
        return render_template("kamar_form.html", kamar=k, form=request.form)
    return render_template("kamar_form.html", kamar=k,
                           form=dict(nama=k.nama, kelas=k.kelas, tarif=k.tarif))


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
@login_required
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
@login_required
def rawat_baru():
    dirawat_ids = db.session.query(RawatInap.pasien_id).filter(RawatInap.status == "dirawat")
    pasien_opts = Pasien.query.filter(~Pasien.id.in_(dirawat_ids)).order_by(Pasien.nama).all()
    dokter_opts = Dokter.query.order_by(Dokter.nama).all()

    if request.method == "POST":
        f = request.form
        errors = []
        pasien = next((p for p in pasien_opts if str(p.id) == f.get("pasien_id")), None)
        dokter = db.session.get(Dokter, f.get("dokter_id", type=int)) if f.get("dokter_id") else None
        bed = db.session.get(Bed, f.get("bed_id", type=int)) if f.get("bed_id") else None
        masuk = parse_dt(f.get("tgl_masuk"))
        diagnosa = f.get("diagnosa_awal", "").strip()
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
        if not diagnosa:
            errors.append("Diagnosa awal wajib diisi.")
        if not errors:
            tarif = bed.kamar.tarif
            r = RawatInap(no_rawat=buat_no_rawat(), pasien=pasien, dokter=dokter,
                          tgl_masuk=masuk, diagnosa_awal=diagnosa, status="dirawat")
            r.riwayat_bed.append(RiwayatBed(bed=bed, mulai=masuk, tarif=tarif))
            db.session.add(r)
            db.session.commit()
            flash(f"{pasien.nama} diterima di {bed.label}.", "success")
            return redirect(url_for("rawat_detail", id=r.id))
        for e in errors:
            flash(e, "danger")
        form = f
    else:
        form = dict(pasien_id=request.args.get("pasien_id", ""),
                    bed_id=request.args.get("bed_id", ""),
                    tgl_masuk=dt_input(datetime.now()))
    return render_template("rawat_form.html", form=form, pasien_opts=pasien_opts,
                           dokter_opts=dokter_opts, kamar_opts=kamar_tersedia())


@app.route("/rawat-inap/<int:id>")
@login_required
def rawat_detail(id):
    r = db.get_or_404(RawatInap, id)
    return render_template("rawat_detail.html", r=r, kamar_opts=kamar_tersedia(),
                           sekarang=dt_input(datetime.now()))


@app.route("/rawat-inap/<int:id>/catatan", methods=["POST"])
@login_required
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
@login_required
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
    return redirect(url_for("rawat_detail", id=id))


@app.route("/rawat-inap/<int:id>/pulang", methods=["POST"])
@login_required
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
    d["diagnosa"] = f.get("diagnosa", "").strip()
    if not d["diagnosa"]:
        errors.append("Diagnosa wajib diisi.")
    d["kode_icd"] = f.get("kode_icd", "").strip().upper()[:10]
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
    for kolom in ("keluhan", "pemeriksaan", "rencana", "tindakan", "resep"):
        d[kolom] = f.get(kolom, "").strip()
    return errors, d


def _form_dari_rme(r):
    return dict(waktu=dt_input(r.waktu), jenis=r.jenis, dokter_id=r.dokter_id,
                rawat_id=r.rawat_id or "", keluhan=r.keluhan, tekanan_darah=r.tekanan_darah,
                nadi=r.nadi, suhu=r.suhu, respirasi=r.respirasi, spo2=r.spo2,
                berat_badan=r.berat_badan, tinggi_badan=r.tinggi_badan,
                pemeriksaan=r.pemeriksaan, kode_icd=r.kode_icd, diagnosa=r.diagnosa,
                rencana=r.rencana, tindakan=r.tindakan, resep=r.resep)


def _boleh_ubah_rme(r):
    return g.user.role == "admin" or r.penulis_id == g.user.id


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
@login_required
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
        form = dict(waktu=dt_input(datetime.now()), jenis="Rawat inap" if aktif else "Rawat jalan",
                    dokter_id=dokter_id, rawat_id=rawat_id)
    return render_template("rme_form.html", pasien=pasien, r=None, form=form,
                           dokter_opts=Dokter.query.order_by(Dokter.nama).all())


@app.route("/rme/<int:id>")
@login_required
def rme_detail(id):
    r = db.get_or_404(Rme, id)
    return render_template("rme_detail.html", r=r, boleh_ubah=_boleh_ubah_rme(r))


@app.route("/rme/<int:id>/ubah", methods=["GET", "POST"])
@login_required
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
                           dokter_opts=Dokter.query.order_by(Dokter.nama).all())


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
def seed():
    if User.query.first():
        return
    accounts = [
        ("admin", os.environ.get("SIMRS_ADMIN_PASSWORD", "admin123"), "Administrator RS", "admin"),
        ("dokter", os.environ.get("SIMRS_DOCTOR_PASSWORD", "dokter123"),
         "dr. Andi Prasetyo, Sp.PD", "dokter"),
        ("perawat", os.environ.get("SIMRS_NURSE_PASSWORD", "perawat123"), "Ns. Lestari", "perawat"),
    ]
    for uname, pw, nama, role in accounts:
        db.session.add(User(username=uname, password_hash=generate_password_hash(pw),
                            nama=nama, role=role))

    dokter = [Dokter(nama=n, spesialis=s) for n, s in [
        ("dr. Andi Prasetyo, Sp.PD", "Penyakit Dalam"), ("dr. Rina Kartika, Sp.A", "Anak"),
        ("dr. Budi Hartono, Sp.B", "Bedah"), ("dr. Maya Lestari, Sp.OG", "Kebidanan dan Kandungan"),
        ("dr. Hendra Wijaya, Sp.JP", "Jantung dan Pembuluh Darah")]]

    spesifikasi = [("Anggrek 101", "VIP", 900000, 1), ("Anggrek 102", "VIP", 900000, 1),
                   ("Melati 201", "Kelas 1", 500000, 2), ("Melati 202", "Kelas 1", 500000, 2),
                   ("Dahlia 301", "Kelas 2", 300000, 3), ("Dahlia 302", "Kelas 2", 300000, 3),
                   ("Kenanga 401", "Kelas 3", 150000, 4), ("Kenanga 402", "Kelas 3", 150000, 4)]
    beds = []
    for nama, kelas, tarif, n in spesifikasi:
        k = Kamar(nama=nama, kelas=kelas, tarif=tarif)
        k.beds = [Bed(nomor=i) for i in range(1, n + 1)]
        beds.extend(k.beds)
        db.session.add(k)

    data_pasien = [
        ("Siti Aminah", "P", date(1978, 3, 14), "Jl. Merdeka No. 12, Malang", "081234560001", "O", "BPJS"),
        ("Budi Santoso", "L", date(1965, 11, 2), "Jl. Pahlawan No. 45, Sidoarjo", "081234560002", "A", "BPJS"),
        ("Dewi Lestari", "P", date(1992, 7, 21), "Jl. Mawar No. 3, Surabaya", "081234560003", "B", "Asuransi"),
        ("Agus Wijaya", "L", date(1984, 1, 30), "Jl. Diponegoro No. 88, Gresik", "081234560004", "AB", "Umum"),
        ("Rina Marlina", "P", date(2016, 5, 9), "Jl. Kenanga No. 7, Mojokerto", "081234560005", "A", "BPJS"),
        ("Hadi Kusuma", "L", date(1958, 9, 17), "Jl. Veteran No. 21, Kediri", "081234560006", "O", "BPJS"),
        ("Nur Aini", "P", date(1999, 12, 5), "Jl. Anggrek No. 19, Surabaya", "081234560007", "B", "Umum"),
        ("Fajar Ramadhan", "L", date(1990, 4, 25), "Jl. Sudirman No. 60, Pasuruan", "081234560008", "O", "Asuransi"),
        ("Lia Permata", "P", date(1987, 8, 11), "Jl. Cendana No. 5, Jombang", "081234560009", "A", "BPJS"),
        ("Joko Susilo", "L", date(1952, 2, 3), "Jl. Gajah Mada No. 33, Madiun", "081234560010", "AB", "BPJS"),
        ("Sri Wahyuni", "P", date(1971, 6, 28), "Jl. Melati No. 14, Blitar", "081234560011", "O", "Umum"),
        ("Bayu Pratama", "L", date(2003, 10, 19), "Jl. Kartini No. 9, Surabaya", "081234560012", "B", "Umum"),
        ("Eka Putri", "P", date(1995, 3, 2), "Jl. Flamboyan No. 27, Sidoarjo", "081234560013", "A", "Asuransi"),
        ("Rudi Hartanto", "L", date(1969, 5, 15), "Jl. Pemuda No. 71, Probolinggo", "081234560014", "O", "BPJS"),
    ]
    pasien = []
    for i, (n, jk, lahir, alamat, tel, gol, pj) in enumerate(data_pasien, 1):
        p = Pasien(no_rm=f"RM-{i:06d}", nama=n, jenis_kelamin=jk, tgl_lahir=lahir,
                   alamat=alamat, telepon=tel, gol_darah=gol, penjamin=pj)
        pasien.append(p)
        db.session.add(p)
    for i, (alergi, riwayat) in {
        0: ("Tidak ada alergi obat", "Hipertensi sejak 2019, kontrol rutin"),
        1: ("Alergi penisilin (ruam)", "Hipertensi dan dislipidemia sejak 2015"),
        3: ("Alergi seafood", "Tidak ada riwayat penyakit kronis"),
        4: ("Tidak ada alergi", "Imunisasi dasar lengkap"),
        5: ("Alergi sulfa", "Diabetes melitus tipe 2 sejak 2012"),
        9: ("Tidak ada alergi", "Riwayat merokok 30 tahun, hipertensi"),
        10: ("Alergi debu", "Asma sejak remaja"),
        12: ("Alergi ibuprofen (sesak)", "Gastritis kronis"),
    }.items():
        pasien[i].alergi, pasien[i].riwayat_penyakit = alergi, riwayat
    db.session.flush()

    sekarang = datetime.now()
    # (pasien, dokter, bed, hari lalu, diagnosa, lama rawat bila sudah pulang atau None)
    kasus = [
        (0, 0, 4, 3, "Demam berdarah dengue (DBD) grade II", None),
        (1, 4, 2, 5, "Gagal jantung kongestif", None),
        (2, 3, 0, 1, "Pasca persalinan sesar", None),
        (3, 2, 9, 2, "Fraktur tibia dekstra, pasca operasi", None),
        (4, 1, 14, 2, "Gastroenteritis akut dengan dehidrasi sedang", None),
        (5, 0, 5, 6, "Diabetes melitus tipe 2 tidak terkontrol", None),
        (6, 0, 10, 1, "Tifoid (demam tifoid)", None),
        (9, 4, 3, 4, "Infark miokard akut", None),
        (7, 2, 11, 9, "Apendisitis akut, pasca apendektomi", 4),
        (8, 0, 15, 12, "Pneumonia komunitas", 5),
    ]
    RME_KASUS = {
        0: ("A91", "Rawat inap, pantau trombosit dan hematokrit tiap 12 jam", "Infus RL 500 ml; Paracetamol 500 mg 3x1"),
        1: ("I50.0", "Batasi cairan, monitor balans cairan dan EKG", "Furosemid 40 mg 1x1; Captopril 12,5 mg 2x1"),
        2: ("O82", "Mobilisasi dini, rawat luka operasi", "Asam mefenamat 500 mg 3x1; Cefadroxil 500 mg 2x1"),
        3: ("S82.2", "Imobilisasi, kontrol nyeri, fisioterapi bertahap", "Ketorolac 30 mg IV 3x1; Ceftriaxone 1 g IV 2x1"),
        4: ("A09", "Rehidrasi, diet lunak, pantau frekuensi diare", "Zinc 20 mg 1x1; Oralit setiap diare"),
        5: ("E11.9", "Atur diet DM, koreksi gula darah, edukasi", "Insulin aspart sesuai skala; Metformin 500 mg 2x1"),
        6: ("A01.0", "Tirah baring, diet lunak, observasi demam", "Ceftriaxone 2 g IV 1x1; Paracetamol 500 mg 3x1"),
        9: ("I21.9", "Monitor EKG kontinu, rencana angiografi koroner", "Aspirin 80 mg 1x1; Clopidogrel 75 mg 1x1; Atorvastatin 40 mg 1x1"),
        7: ("K35.8", "Pasca apendektomi, mobilisasi dan diet bertahap", "Ceftriaxone 1 g IV 2x1; Ketorolac 30 mg IV 3x1"),
        8: ("J18.9", "Oksigen bila SpO2 < 94%, antibiotik sesuai pedoman", "Levofloksasin 750 mg 1x1; Ambroksol 30 mg 3x1"),
    }
    for pi, di, bi, hari, diag, lama in kasus:
        masuk = (sekarang - timedelta(days=hari)).replace(hour=9, minute=20, second=0, microsecond=0)
        r = RawatInap(no_rawat=f"RI-{masuk:%Y%m%d}-{pi + 1:03d}", pasien=pasien[pi],
                      dokter=dokter[di], tgl_masuk=masuk, diagnosa_awal=diag)
        rb = RiwayatBed(bed=beds[bi], mulai=masuk, tarif=beds[bi].kamar.tarif)
        r.riwayat_bed.append(rb)
        for h in range(min(hari, 3) if lama is None else 2):
            r.catatan.append(Catatan(
                waktu=masuk + timedelta(days=h, hours=5), penulis_id=3 if h % 2 == 0 else 2,
                suhu=round(36.4 + (h * 0.4) % 1.8, 1), tekanan_darah=["120/80", "130/85", "110/70"][h % 3],
                nadi=78 + h * 4, keluhan=["Mual dan lemas", "Nyeri berkurang, nafsu makan membaik",
                                          "Keluhan membaik, mulai mobilisasi"][h % 3],
                instruksi=["Lanjutkan infus dan obat oral", "Diet lunak, pantau cairan",
                           "Evaluasi ulang besok pagi"][h % 3]))
        icd, rencana, resep = RME_KASUS[pi]
        r.rme.append(Rme(
            pasien=pasien[pi], dokter=dokter[di], penulis_id=2, waktu=masuk + timedelta(hours=1),
            jenis="Rawat inap", keluhan=f"Pasien masuk untuk perawatan dengan diagnosa awal: {diag}.",
            tekanan_darah="120/80", nadi=84, suhu=37.8, respirasi=20, spo2=97,
            berat_badan=60 + pi, tinggi_badan=160 + pi,
            pemeriksaan="Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.",
            kode_icd=icd, diagnosa=diag, rencana=rencana, tindakan="Pemasangan infus dan observasi tanda vital",
            resep=resep))
        if lama is not None:
            keluar = masuk + timedelta(days=lama, hours=3)
            rb.selesai = keluar
            r.tgl_keluar, r.status = keluar, "pulang"
            r.cara_pulang = "Sembuh"
            r.ringkasan_pulang = "Kondisi stabil, kontrol rawat jalan 1 minggu."
            r.total_biaya = rb.biaya
        db.session.add(r)
    rawat_jalan = [
        (10, 0, 6, "Batuk pilek dan nyeri tenggorokan 3 hari", "J06.9", "Infeksi saluran napas atas akut", "Istirahat, banyak minum", "Paracetamol 500 mg 3x1; CTM 4 mg 2x1"),
        (11, 0, 12, "Nyeri ulu hati, mual setelah makan pedas", "K30", "Dispepsia", "Hindari makanan pedas dan asam", "Omeprazol 20 mg 2x1; Antasida 3x1"),
        (12, 0, 20, "Perut perih dan sering sendawa", "K29.7", "Gastritis", "Makan teratur, kurangi kopi", "Lansoprazol 30 mg 1x1; Sukralfat sirup 3x1"),
        (13, 4, 8, "Pusing dan tengkuk berat", "I10", "Hipertensi esensial", "Diet rendah garam, kontrol 2 minggu", "Amlodipin 10 mg 1x1"),
        (5, 0, 40, "Kontrol rutin diabetes, kadang lemas", "E11.9", "Diabetes melitus tipe 2", "Cek HbA1c, edukasi diet", "Metformin 500 mg 2x1; Glimepirid 2 mg 1x1"),
        (3, 2, 30, "Gatal dan ruam kemerahan di lengan", "L30.9", "Dermatitis", "Hindari alergen, gunakan pelembap", "Cetirizin 10 mg 1x1; Hidrokortison krim 1%"),
        (7, 1, 18, "Nyeri berkemih dan sering BAK", "N39.0", "Infeksi saluran kemih", "Perbanyak minum air putih", "Ciprofloxacin 500 mg 2x1"),
    ]
    for pi, di, hari_lalu, keluhan, icd, diag, rencana, resep in rawat_jalan:
        db.session.add(Rme(
            pasien=pasien[pi], dokter=dokter[di], penulis_id=2, jenis="Rawat jalan",
            waktu=(sekarang - timedelta(days=hari_lalu)).replace(hour=10, minute=15, second=0, microsecond=0),
            keluhan=keluhan, tekanan_darah="130/80" if icd == "I10" else "120/80", nadi=80,
            suhu=36.8, respirasi=18, spo2=98, berat_badan=62 + pi, tinggi_badan=158 + pi,
            pemeriksaan="Keadaan umum baik, tidak tampak sakit berat.", kode_icd=icd,
            diagnosa=diag, rencana=rencana, tindakan="-", resep=resep))
    db.session.commit()


os.makedirs(app.instance_path, exist_ok=True)

with app.app_context():
    db.create_all()
    seed()

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000)),
        debug=os.environ.get("FLASK_DEBUG") == "1",
    )
