"""Order radiologi dari rawat inap: katalog pemeriksaan, tahapan, dan petunjuk langkah berikutnya.

Batas modul: rawat inap hanya memesan, memantau status, menyiapkan pasien, dan melihat hasil.
Pengambilan gambar, penyimpanan citra (DICOM/PACS) dan penulisan bacaan adalah pekerjaan unit Radiologi.
"""

from datetime import timedelta

KATALOG_RADIOLOGI = [
    {"nama": "Rontgen Toraks (PA)", "sinar": True, "kontras": False,
     "persiapan": "Lepas perhiasan dan benda logam di dada."},
    {"nama": "Rontgen Toraks portable (AP)", "sinar": True, "kontras": False,
     "persiapan": "Dilakukan di tempat tidur pasien; lepas benda logam di dada."},
    {"nama": "Rontgen Abdomen 3 posisi", "sinar": True, "kontras": False,
     "persiapan": "Lepas benda logam di perut."},
    {"nama": "USG Abdomen", "sinar": False, "kontras": False,
     "persiapan": "Puasa 6-8 jam sebelum pemeriksaan."},
    {"nama": "CT Scan Kepala tanpa kontras", "sinar": True, "kontras": False,
     "persiapan": "Lepas jepit rambut dan perhiasan kepala."},
    {"nama": "CT Scan Toraks dengan kontras", "sinar": True, "kontras": True,
     "persiapan": "Puasa 4 jam, jalur infus terpasang."},
    {"nama": "MRI Kepala", "sinar": False, "kontras": False,
     "persiapan": "Lepas semua benda logam; tanyakan implan atau alat pacu jantung."},
]

TAHAP_RADIOLOGI = ["Dipesan", "Dijadwalkan", "Diperiksa", "Dinilai dokter radiologi", "Hasil keluar"]
URGENSI_RADIOLOGI = ["Biasa", "Cito"]
STATUS_HAMIL = ["Tidak hamil", "Mungkin hamil", "Hamil"]

# Citra contoh: gambar publik yang sudah dianonimkan, bukan milik pasien di aplikasi.
# Kesimpulan diambil dari label sumber data, bukan bacaan dokter.
GAMBAR_CONTOH = {
    "nih": {
        "file": "radiologi/nih-00000001_000.png",
        "kesimpulan": "Sesuai label sumber data: kardiomegali (pembesaran jantung).",
        "sumber": "Citra publik NIH ChestX-ray (NIH Clinical Center), bukan milik pasien ini. "
                  "Kesimpulan diambil dari label sumber, bukan bacaan dokter.",
    },
    "ccby": {
        "file": "radiologi/ccby-41182_2020_203_fig5.jpg",
        "kesimpulan": "Sesuai label sumber data: pneumonia virus (COVID-19).",
        "sumber": "Citra publik (CC BY 4.0) dari artikel Tropical Medicine and Health, "
                  "doi 10.1186/s41182-020-00203-0, bukan milik pasien ini. "
                  "Kesimpulan diambil dari label sumber, bukan bacaan dokter.",
    },
}

RADIOLOG_CONTOH = "dr. Rina Hapsari, Sp.Rad"

# Lama kerja unit Radiologi dalam menit, patokan SPM RS (Kepmenkes 129/2008): hasil foto toraks <= 3 jam.
# (order diterima dan dijadwalkan, jadwal periksa dihitung dari waktu pesan, hasil keluar dihitung dari waktu periksa)
DURASI_RADIOLOGI = {
    "rontgen": {"Biasa": (20, 60, 90), "Cito": (5, 20, 40)},
    "usg": {"Biasa": (30, 180, 60), "Cito": (10, 45, 30)},
    "ct": {"Biasa": (20, 90, 120), "Cito": (5, 30, 45)},
    "mri": {"Biasa": (60, 300, 180), "Cito": (15, 90, 60)},
}
MENIT_ANTAR = 10    # pasien diantar ke Radiologi setelah perawat menandai siap
MENIT_DINILAI = 15  # gambar mulai dinilai dokter radiologi setelah pasien diperiksa


def katalog_radiologi(nama):
    """Data pemeriksaan dari katalog, atau None kalau tidak ada."""
    return next((k for k in KATALOG_RADIOLOGI if k["nama"] == nama), None)


def durasi_radiologi(nama, urgensi):
    """(diterima, jadwal, hasil) sebagai timedelta untuk satu jenis pemeriksaan dan urgensi."""
    n = (nama or "").lower()
    jenis = ("usg" if n.startswith("usg") else "ct" if n.startswith("ct ")
             else "mri" if n.startswith("mri") else "rontgen")
    menit = DURASI_RADIOLOGI[jenis]["Cito" if urgensi == "Cito" else "Biasa"]
    return tuple(timedelta(minutes=m) for m in menit)


def perlu_status_hamil(nama_pemeriksaan, jenis_kelamin, umur):
    """Status kehamilan wajib untuk pemeriksaan bersinar-X pada perempuan usia subur (10-55 tahun)."""
    k = katalog_radiologi(nama_pemeriksaan)
    return bool(k and k["sinar"] and jenis_kelamin == "P" and umur is not None and 10 <= umur <= 55)


def langkah_radiologi(tahap, batal=False, siap=False, perawat=False, hasil_baru=False):
    """Kalimat 'langkah berikutnya' untuk satu order."""
    if batal:
        return "Order dibatalkan."
    if tahap == 0:
        return "Langkah berikutnya: unit Radiologi menerima dan menjadwalkan order."
    if tahap == 1 and not siap:
        if perawat:
            return "Tugas Anda: siapkan pasien sesuai petunjuk, lalu tekan Pasien siap diantar."
        return "Langkah berikutnya: perawat menyiapkan pasien."
    if tahap == 1:
        return "Pasien sudah siap. Menunggu dipanggil unit Radiologi sesuai jadwal."
    if tahap == 2:
        return "Pasien sedang diperiksa di unit Radiologi."
    if tahap == 3:
        return "Gambar sedang dinilai dokter radiologi. Hasil akan muncul di sini."
    if hasil_baru:
        return "Hasil sudah keluar. Lihat hasilnya, lalu tekan Tandai sudah dilihat."
    return "Selesai."
