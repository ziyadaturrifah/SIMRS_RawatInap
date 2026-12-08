"""Daftar kondisi/gejala utama pasien rawat inap, dikelompokkan per bidang dokter spesialis.

Nama bidang harus sama persis dengan kolom Dokter.spesialis supaya dokter yang sesuai bisa ditemukan.
"""

KONDISI_LAINNYA = "Lainnya / belum jelas"
USIA_ANAK = 18

KONDISI_PER_BIDANG = {
    "Penyakit Dalam": [
        "Demam tifoid", "Demam berdarah (DBD)", "Gula darah tidak terkontrol (diabetes)",
        "Tekanan darah tinggi tidak terkontrol", "Diare dan muntah dengan dehidrasi",
        "Gagal ginjal kronik", "Anemia berat",
    ],
    "Anak": [
        "Demam pada anak", "Diare pada anak", "Kejang demam", "Sesak napas / pneumonia pada anak",
        "Bayi kuning (ikterus neonatorum)", "Gizi buruk",
    ],
    "Bedah Umum": [
        "Usus buntu (apendisitis)", "Hernia", "Batu empedu", "Abses / benjolan bernanah",
        "Luka robek luas", "Luka bakar",
    ],
    "Kebidanan dan Kandungan": [
        "Persalinan / akan melahirkan", "Ketuban pecah dini", "Preeklamsia",
        "Perdarahan saat hamil", "Keguguran (abortus)", "Mual muntah berat saat hamil",
    ],
    "Jantung dan Pembuluh Darah": [
        "Nyeri dada (curiga serangan jantung)", "Gagal jantung / sesak saat aktivitas",
        "Berdebar / irama jantung tidak teratur",
    ],
    "Neurologi (Saraf)": [
        "Stroke / lemah separuh badan", "Kejang / epilepsi", "Vertigo berat", "Sakit kepala hebat",
        "Penurunan kesadaran",
    ],
    "Pulmonologi (Paru)": [
        "Sesak napas", "Serangan asma berat", "Pneumonia", "Batuk lama / TBC paru",
        "PPOK kambuh", "Batuk darah",
    ],
    "Orthopedi dan Traumatologi": [
        "Patah tulang (fraktur)", "Dislokasi sendi", "Cedera tulang/sendi akibat kecelakaan",
        "Nyeri sendi berat",
    ],
    "Urologi": [
        "Batu ginjal / saluran kemih", "Sulit kencing / pembesaran prostat", "Kencing darah",
    ],
    "Dermatologi dan Venereologi": [
        "Infeksi kulit luas (selulitis)", "Herpes zoster", "Reaksi obat berat pada kulit (SJS)",
        "Ruam / alergi kulit berat",
    ],
    "Bedah Saraf": [
        "Cedera kepala", "Perdarahan otak", "Tumor otak", "Saraf terjepit (HNP)",
    ],
    "Anestesiologi dan Terapi Intensif": [
        "Pasien kritis butuh ICU", "Gagal napas / butuh ventilator", "Syok",
    ],
    "Dokter Umum": [KONDISI_LAINNYA],
}


def bidang_kondisi(kondisi):
    """Bidang dokter untuk kondisi yang dipilih, atau None kalau kondisi tidak ada di daftar."""
    for bidang, daftar in KONDISI_PER_BIDANG.items():
        if kondisi in daftar:
            return bidang
    return None


def bidang_sesuai(kondisi, umur=None):
    """Bidang yang sesuai, paling diutamakan di depan. Pasien anak diutamakan ke dokter anak."""
    bidang = bidang_kondisi(kondisi)
    if not bidang:
        return []
    hasil = [bidang]
    if umur is not None and umur < USIA_ANAK and bidang != "Anak" and kondisi != KONDISI_LAINNYA:
        hasil.insert(0, "Anak")
    return hasil


def gabung_diagnosa(kondisi, catatan):
    """Teks diagnosa awal yang disimpan: kondisi terpilih ditambah catatan tambahan."""
    catatan = (catatan or "").strip()
    if kondisi == KONDISI_LAINNYA:
        teks = catatan
    else:
        teks = f"{kondisi}; {catatan}" if catatan else kondisi
    return teks[:255]
