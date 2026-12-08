"""Data katalog klinis terstruktur untuk Diagnosis (ICD-10) dan Alergi (SNOMED CT / KFA)."""
import re

# 75 kode ICD-10 yang umum pada layanan rawat inap rumah sakit.
# Format: (kode, nama_diagnosis, bidang_spesialis)
MASTER_ICD10_SEED = [
    # Penyakit Dalam - Infeksi & Tropis
    ("A01.0", "Demam tifoid", "Penyakit Dalam"),
    ("A01.4", "Demam paratifoid, tidak spesifik", "Penyakit Dalam"),
    ("A09", "Gastroenteritis dan kolitis infeksi", "Penyakit Dalam"),
    ("A41.9", "Sepsis, tidak spesifik", "Penyakit Dalam"),
    ("A90", "Demam dengue klasik", "Penyakit Dalam"),
    ("A91", "Demam berdarah dengue (DBD)", "Penyakit Dalam"),
    ("B18.1", "Hepatitis virus B kronik", "Penyakit Dalam"),
    # Penyakit Dalam - Endokrin, Nutrisi, Metabolik & Hematologi
    ("D50.9", "Anemia defisiensi besi", "Penyakit Dalam"),
    ("D64.9", "Anemia, tidak spesifik", "Penyakit Dalam"),
    ("D69.6", "Trombositopenia, tidak spesifik", "Penyakit Dalam"),
    ("E10.9", "Diabetes melitus tipe 1 tanpa komplikasi", "Penyakit Dalam"),
    ("E11.0", "Diabetes melitus tipe 2 dengan koma hiperosmolar", "Penyakit Dalam"),
    ("E11.9", "Diabetes melitus tipe 2", "Penyakit Dalam"),
    ("E16.2", "Hipoglikemia, tidak spesifik", "Penyakit Dalam"),
    ("E86", "Dehidrasi / deplesi volume cairan", "Penyakit Dalam"),
    ("E87.1", "Hiponatremia", "Penyakit Dalam"),
    ("E87.6", "Hipokalemia", "Penyakit Dalam"),
    # Penyakit Dalam - Gastroenterohepatologi & Nefrologi
    ("K21.9", "Penyakit refluks gastroesofagus (GERD)", "Penyakit Dalam"),
    ("K25.9", "Ulkus gaster", "Penyakit Dalam"),
    ("K29.7", "Gastritis", "Penyakit Dalam"),
    ("K30", "Dispepsia fungsional", "Penyakit Dalam"),
    ("K74.6", "Sirosis hati", "Penyakit Dalam"),
    ("K92.2", "Perdarahan saluran cerna", "Penyakit Dalam"),
    ("N17.9", "Gagal ginjal akut (AKI)", "Penyakit Dalam"),
    ("N18.5", "Penyakit ginjal kronik stadium 5", "Penyakit Dalam"),
    ("N39.0", "Infeksi saluran kemih", "Penyakit Dalam"),
    # Jantung dan Pembuluh Darah
    ("I10", "Hipertensi esensial", "Jantung dan Pembuluh Darah"),
    ("I11.0", "Penyakit jantung hipertensi dengan gagal jantung", "Jantung dan Pembuluh Darah"),
    ("I20.0", "Angina pektoris tidak stabil", "Jantung dan Pembuluh Darah"),
    ("I21.9", "Infark miokard akut", "Jantung dan Pembuluh Darah"),
    ("I48.9", "Fibrilasi atrium", "Jantung dan Pembuluh Darah"),
    ("I50.0", "Gagal jantung kongestif", "Jantung dan Pembuluh Darah"),
    # Pulmonologi (Paru)
    ("A15.0", "Tuberkulosis paru terkonfirmasi bakteriologis", "Pulmonologi (Paru)"),
    ("J06.9", "Infeksi saluran napas atas akut", "Pulmonologi (Paru)"),
    ("J15.9", "Pneumonia bakterial", "Pulmonologi (Paru)"),
    ("J18.0", "Bronkopneumonia", "Pulmonologi (Paru)"),
    ("J18.9", "Pneumonia", "Pulmonologi (Paru)"),
    ("J44.1", "PPOK eksaserbasi akut", "Pulmonologi (Paru)"),
    ("J45.9", "Asma bronkial", "Pulmonologi (Paru)"),
    ("J81", "Edema paru akut", "Pulmonologi (Paru)"),
    ("J90", "Efusi pleura", "Pulmonologi (Paru)"),
    # Neurologi (Saraf)
    ("G40.9", "Epilepsi", "Neurologi (Saraf)"),
    ("G43.9", "Migren", "Neurologi (Saraf)"),
    ("G45.9", "Serangan iskemik transien (TIA)", "Neurologi (Saraf)"),
    ("H81.1", "Vertigo posisi paroksismal jinak (BPPV)", "Neurologi (Saraf)"),
    ("I61.9", "Perdarahan intraserebral", "Neurologi (Saraf)"),
    ("I63.9", "Stroke iskemik", "Neurologi (Saraf)"),
    # Anak
    ("E46", "Malnutrisi energi-protein / gizi buruk", "Anak"),
    ("P59.9", "Ikterus neonatorum", "Anak"),
    ("R56.0", "Kejang demam", "Anak"),
    ("Z00.1", "Pemeriksaan kesehatan rutin anak", "Anak"),
    # Bedah Umum
    ("K35.8", "Apendisitis akut", "Bedah Umum"),
    ("K40.9", "Hernia inguinalis", "Bedah Umum"),
    ("K56.6", "Ileus obstruktif", "Bedah Umum"),
    ("K80.2", "Kolelitiasis", "Bedah Umum"),
    ("K81.0", "Kolesistitis akut", "Bedah Umum"),
    ("L02.9", "Abses kulit, furunkel, dan karbunkel", "Bedah Umum"),
    ("S01.4", "Luka robek pipi / regio temporal", "Bedah Umum"),
    ("T30.0", "Luka bakar derajat tidak spesifik", "Bedah Umum"),
    # Kebidanan dan Kandungan
    ("O03.9", "Abortus spontan inkomplit", "Kebidanan dan Kandungan"),
    ("O14.1", "Preeklampsia berat", "Kebidanan dan Kandungan"),
    ("O21.1", "Hiperemesis gravidarum dengan gangguan metabolik", "Kebidanan dan Kandungan"),
    ("O42.9", "Ketuban pecah dini", "Kebidanan dan Kandungan"),
    ("O72.1", "Perdarahan pascapersalinan", "Kebidanan dan Kandungan"),
    ("O80", "Persalinan spontan pervaginam", "Kebidanan dan Kandungan"),
    ("O82", "Persalinan dengan seksio sesarea", "Kebidanan dan Kandungan"),
    ("Z34.0", "Pemeriksaan kehamilan normal", "Kebidanan dan Kandungan"),
    # Orthopedi dan Traumatologi
    ("S52.5", "Fraktur ujung bawah tulang radius", "Orthopedi dan Traumatologi"),
    ("S72.0", "Fraktur leher femur", "Orthopedi dan Traumatologi"),
    ("S82.2", "Fraktur tulang tibia", "Orthopedi dan Traumatologi"),
    ("S93.4", "Sprain pergelangan kaki", "Orthopedi dan Traumatologi"),
    # Urologi
    ("N13.2", "Hidronefrosis dengan obstruksi batu ginjal/ureter", "Urologi"),
    ("N20.0", "Batu ginjal (nefrolitiasis)", "Urologi"),
    ("N40", "Hiperplasia prostat jinak (BPH)", "Urologi"),
    # Dermatologi dan Venereologi
    ("B02.9", "Herpes zoster tanpa komplikasi", "Dermatologi dan Venereologi"),
    ("B36.0", "Pityriasis versicolor", "Dermatologi dan Venereologi"),
    ("L03.1", "Selulitis tungkai", "Dermatologi dan Venereologi"),
    ("L30.9", "Dermatitis", "Dermatologi dan Venereologi"),
    ("L51.1", "Sindrom Stevens-Johnson", "Dermatologi dan Venereologi"),
    # Bedah Saraf
    ("M51.1", "Hernia nukleus pulposus (HNP) lumbal dengan radikulopati", "Bedah Saraf"),
    ("S06.0", "Komosio serebri / cedera kepala", "Bedah Saraf"),
    ("S06.5", "Perdarahan subdural traumatik", "Bedah Saraf"),
    # Anestesiologi dan Terapi Intensif
    ("J96.0", "Gagal napas akut", "Anestesiologi dan Terapi Intensif"),
    ("R57.9", "Syok, tidak spesifik", "Anestesiologi dan Terapi Intensif"),
    # Gejala Umum / Dokter Umum
    ("R05", "Batuk", "Dokter Umum"),
    ("R10.3", "Nyeri perut bawah", "Dokter Umum"),
    ("R50.9", "Demam tidak spesifik", "Dokter Umum"),
    ("R51", "Sakit kepala", "Dokter Umum"),
]

KATEGORI_ALERGI = [
    ("medication", "Obat"),
    ("food", "Makanan"),
    ("environment", "Lingkungan"),
]

KEPARAHAN_ALERGI = [
    ("ringan", "Ringan"),
    ("sedang", "Sedang"),
    ("berat", "Berat"),
]

SISTEM_SNOMED = "http://snomed.info/sct"
SISTEM_KFA = "http://sys-ids.kemkes.go.id/kfa"

# Referensi alergen baku (SNOMED CT) agar petugas bisa memilih cepat dengan kode terverifikasi.
# Format: (zat_indonesia, kategori, sistem_kode, kode, display_resmi)
KATALOG_ALERGEN = [
    ("Penisilin", "medication", SISTEM_SNOMED, "764146007", "Penicillin"),
    ("Amoksisilin", "medication", SISTEM_SNOMED, "372687004", "Amoxicillin"),
    ("Ampisilin", "medication", SISTEM_SNOMED, "387170002", "Ampicillin"),
    ("Sefalosporin", "medication", SISTEM_SNOMED, "764147003", "Cephalosporin"),
    ("Obat Sulfa / Sulfonamid", "medication", SISTEM_SNOMED, "387406002", "Sulfonamide"),
    ("Ibuprofen", "medication", SISTEM_SNOMED, "387207008", "Ibuprofen"),
    ("Aspirin", "medication", SISTEM_SNOMED, "387458008", "Aspirin"),
    ("Asam mefenamat", "medication", SISTEM_SNOMED, "387188005", "Mefenamic acid"),
    ("Metamizol / Antalgin", "medication", SISTEM_SNOMED, "387316009", "Metamizole"),
    ("Kodein", "medication", SISTEM_SNOMED, "387494007", "Codeine"),
    ("Paracetamol", "medication", SISTEM_SNOMED, "387517004", "Paracetamol"),
    ("Media kontras iodin", "medication", SISTEM_SNOMED, "409293003", "Iodinated contrast media"),
    ("Seafood / Makanan laut", "food", SISTEM_SNOMED, "44027008", "Seafood"),
    ("Udang", "food", SISTEM_SNOMED, "256334008", "Shrimp"),
    ("Ikan laut", "food", SISTEM_SNOMED, "735971005", "Fish"),
    ("Kacang tanah", "food", SISTEM_SNOMED, "256349002", "Peanut"),
    ("Telur", "food", SISTEM_SNOMED, "102263004", "Eggs (edible)"),
    ("Susu sapi", "food", SISTEM_SNOMED, "70813002", "Milk"),
    ("Gluten / Gandum", "food", SISTEM_SNOMED, "89811004", "Gluten"),
    ("Debu", "environment", SISTEM_SNOMED, "390952000", "Dust"),
    ("Lateks", "environment", SISTEM_SNOMED, "111088007", "Latex"),
    ("Udara dingin", "environment", SISTEM_SNOMED, "57941008", "Cold"),
]

_PETA_KATA_KUNCI_ALERGEN = {
    "penisilin": KATALOG_ALERGEN[0],
    "penicillin": KATALOG_ALERGEN[0],
    "amoksisilin": KATALOG_ALERGEN[1],
    "amoxicillin": KATALOG_ALERGEN[1],
    "ampisilin": KATALOG_ALERGEN[2],
    "sefalosporin": KATALOG_ALERGEN[3],
    "sulfa": KATALOG_ALERGEN[4],
    "obat sulfa": KATALOG_ALERGEN[4],
    "sulfonamid": KATALOG_ALERGEN[4],
    "ibuprofen": KATALOG_ALERGEN[5],
    "aspirin": KATALOG_ALERGEN[6],
    "asam mefenamat": KATALOG_ALERGEN[7],
    "metamizol": KATALOG_ALERGEN[8],
    "antalgin": KATALOG_ALERGEN[8],
    "kodein": KATALOG_ALERGEN[9],
    "paracetamol": KATALOG_ALERGEN[10],
    "kontras iodin": KATALOG_ALERGEN[11],
    "media kontras iodin": KATALOG_ALERGEN[11],
    "seafood": KATALOG_ALERGEN[12],
    "makanan laut": KATALOG_ALERGEN[12],
    "udang": KATALOG_ALERGEN[13],
    "ikan": KATALOG_ALERGEN[14],
    "kacang": KATALOG_ALERGEN[15],
    "kacang tanah": KATALOG_ALERGEN[15],
    "telur": KATALOG_ALERGEN[16],
    "susu": KATALOG_ALERGEN[17],
    "gluten": KATALOG_ALERGEN[18],
    "debu": KATALOG_ALERGEN[19],
    "lateks": KATALOG_ALERGEN[20],
    "dingin": KATALOG_ALERGEN[21],
}


def urai_teks_alergi_lama(teks):
    """Ubah teks alergi lama (misalnya 'Alergi penisilin (ruam)') menjadi daftar dict terstruktur.

    Mengembalikan [] bila kosong atau berisi penanda 'tidak ada alergi'.
    """
    if not teks:
        return []
    bersih = teks.strip()
    rendah = re.sub(r"\s+", " ", bersih.casefold())
    if rendah in {"-", "tidak ada", "tidak ada alergi", "tidak ada alergi obat", "tidak ada alergi tercatat"}:
        return []
    hasil = []
    for bagian in re.split(r"[;|,]", bersih):
        potong = bagian.strip()
        if not potong:
            continue
        reaksi = ""
        m = re.match(r"^(.+?)\(([^)]+)\)\s*$", potong)
        if m:
            potong, reaksi = m.group(1).strip(), m.group(2).strip()
        zat_asli = re.sub(r"^(alergi\s*(obat|makanan)?\s*:?\s*)", "", potong, flags=re.IGNORECASE).strip()
        if not zat_asli or zat_asli.casefold() in {"tidak ada", "tidak ada alergi", "tidak ada alergi obat"}:
            continue
        kunci = zat_asli.casefold()
        ref = _PETA_KATA_KUNCI_ALERGEN.get(kunci)
        if not ref:
            for k, v in _PETA_KATA_KUNCI_ALERGEN.items():
                if k in kunci:
                    ref = v
                    break
        keparahan = "berat" if any(x in reaksi.casefold() for x in ("sesak", "anafilaksis", "syok", "bengkak")) else (
            "ringan" if reaksi else "sedang"
        )
        if ref:
            zat, kategori, sistem, kode, display = ref
        else:
            zat, kategori, sistem, kode, display = zat_asli.capitalize(), "medication", SISTEM_SNOMED, None, zat_asli
        hasil.append({
            "zat": zat,
            "kategori": kategori,
            "sistem_kode": sistem,
            "kode_zat": kode,
            "display_kode": display,
            "reaksi": reaksi.capitalize() if reaksi else "",
            "tingkat_keparahan": keparahan,
        })
    return hasil
