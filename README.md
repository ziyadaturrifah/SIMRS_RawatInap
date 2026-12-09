# SIMRS - Modul Rawat Inap

Aplikasi web SIMRS dengan satu modul: **Rawat Inap**, lengkap dengan **Rekam Medis Elektronik (RME)** per pasien.
Dibuat dengan Python Flask, SQLAlchemy, MySQL (XAMPP), dan Bootstrap.

## Cara menjalankan di laptop (XAMPP)

1. Buka **XAMPP Control Panel**, klik **Start** pada **MySQL** (Apache tidak wajib).
2. Di terminal, dari folder yang berisi `app.py`:
   ```
   python -m pip install -r requirements.txt
   python app.py
   ```
   Kalau `python` tidak dikenali di Windows, ganti dengan `py` (`py -m pip install -r requirements.txt`, lalu `py app.py`).
3. Buka http://127.0.0.1:5000. Untuk mode debug Flask, isi `$env:FLASK_DEBUG = "1"` sebelum menjalankan.

Saat pertama dijalankan, aplikasi **otomatis membuat database `simrs_rawat_inap`, semua tabel, dan data pasien dummy**.
Bukti database ada: buka http://localhost/phpmyadmin. Di kolom kiri, klik tanda **+** pada grup **simrs**
(phpMyAdmin mengelompokkan database yang namanya diawali `simrs_`), lalu pilih `simrs_rawat_inap`.

Data dummy yang dibuat:

| Data | Jumlah |
|---|---|
| Pasien | 30 (dewasa, lansia, dan anak; BPJS, asuransi, umum) |
| Dokter | 30: 12 spesialis (Penyakit Dalam, Anak, Bedah Umum, Kebidanan dan Kandungan, Jantung, Saraf, Paru, Orthopedi, Urologi, Kulit dan Kelamin, Bedah Saraf, Anestesi), 2-3 dokter per spesialis, ditambah 3 dokter umum |
| Kamar dan bed | 16 kamar, 40 bed (VIP, kelas 1, kelas 2, kelas 3) |
| Rawat inap | 26 (20 sedang dirawat, 6 sudah pulang), dengan catatan harian |
| Rekam medis (RME) | 44 catatan SOAP dengan kode ICD-10 (rawat inap, rawat jalan, IGD) |

Data dummy hanya dibuat bila database masih kosong. Untuk mengulang dari awal, hapus database
`simrs_rawat_inap` di phpMyAdmin (tab Operations > Drop the database), lalu jalankan lagi aplikasinya.

Bawaan XAMPP adalah user `root` tanpa password. Bila MySQL kamu memakai password atau port lain, atur dulu
variabel lingkungan sebelum `python app.py` (PowerShell):

```
$env:DB_PASSWORD = "passwordmu"
$env:DB_PORT = "3307"
```

Variabel lain: `DB_HOST`, `DB_USER`, `DB_NAME`, atau `DATABASE_URL` (alamat lengkap, misalnya untuk hosting).
Jika MySQL belum menyala, aplikasi memberi peringatan dan sementara memakai SQLite agar tetap bisa dicoba.
Tulisan `[SIMRS] Database aktif: MySQL` di terminal memastikan kamu memakai MySQL.

### Alternatif: impor lewat phpMyAdmin
File `database/simrs_rawat_inap.sql` berisi struktur tabel dan data dummy yang sama.
phpMyAdmin > tab **Import** > pilih file > **Import**. Perhatian: file ini menghapus lalu membuat ulang
tabelnya, jadi data yang sudah kamu input akan kembali ke data contoh.

## Akun contoh

| Peran   | Username | Password    |
|---------|----------|-------------|
| Admin   | admin    | admin000    |
| Dokter  | dokter   | dokter000   |
| Perawat | perawat  | perawat000  |

Password sederhana ini dibuat agar mudah saat demo. Untuk deploy publik, isi `SIMRS_ADMIN_PASSWORD`,
`SIMRS_DOCTOR_PASSWORD`, dan `SIMRS_NURSE_PASSWORD`; password akun yang sudah ada ikut diperbarui otomatis
saat aplikasi dimulai (`sinkron_akun`), tanpa perlu reset database.

Tampilan dan hak akses tiap peran berbeda (dicek di server, bukan hanya disembunyikan di menu):

| Fitur                              | Admin | Dokter | Perawat |
|------------------------------------|:-----:|:------:|:-------:|
| Kamar, bed, dan data dokter        | ya    | -      | -       |
| Daftarkan pasien baru              | ya    | -      | ya      |
| Ubah data pasien                   | ya    | ya     | ya      |
| Admisi rawat inap                  | ya    | ya     | -       |
| Catatan harian / tanda vital       | -     | ya     | ya      |
| Pindah kamar                       | ya    | -      | ya      |
| Pulangkan pasien                   | -     | ya     | -       |
| Order laboratorium                 | -     | ya     | -       |
| Isi hasil laboratorium             | ya    | -      | ya      |
| Lihat hasil laboratorium           | ya    | ya     | ya      |
| Tulis, ubah, kirim RME SATUSEHAT   | -     | ya     | -       |
| Kirim order/hasil lab SATUSEHAT    | ya    | ya     | -       |
| Hapus pasien / catatan RME         | ya    | -      | -       |

Dashboard juga berbeda: admin melihat ringkasan data master, dokter melihat "Pasien Saya" (pasien dengan DPJP
dokter itu, dihubungkan lewat nama yang sama dengan data dokter) dan RME terakhirnya, perawat melihat pasien
yang belum dicatat hari ini.

## Fitur dan kriteria penilaian

| Kriteria | Yang tersedia |
|---|---|
| Front-end | Dashboard peta bed, tampilan responsif (desktop dan HP), validasi form, pesan kesalahan jelas |
| Menu pencarian | Pasien, rawat inap, kamar, dokter, dan **rekam medis** (nama, no. RM, diagnosa, kode ICD-10, keluhan, obat) |
| Fungsionalitas | Admisi, catatan harian, pindah kamar, pemulangan, biaya otomatis, RME per pasien, resep terstruktur, order dan hasil laboratorium |
| Integrasi database | 13 tabel MySQL berelasi lewat SQLAlchemy |
| Kompleksitas dan kelengkapan | Login berperan, CSRF, paginasi, riwayat pindah kamar, BOR, RME format SOAP dengan ICD-10 |

### Rekam medis elektronik (RME)
- Menu **Rekam medis**: semua catatan, bisa dicari dan difilter (jenis pelayanan, dokter).
- Per pasien (menu Pasien > RME, atau tombol Rekam medis di detail pasien/rawat inap): alergi, riwayat penyakit, dan linimasa catatan.
- Satu catatan memakai format **SOAP**: keluhan (S), tanda vital dan pemeriksaan (O), diagnosa dengan kode ICD-10 (A), serta rencana dan tindakan (P). BMI dihitung otomatis.
- Catatan bisa dikaitkan dengan rawat inap, dicetak, dan diubah oleh penulisnya atau admin. Hanya admin yang bisa menghapus.

### Resep obat terstruktur
- Dokter membuat resep dari halaman detail rawat inap; dokter dan perawat dapat melihat daftar resep serta peringatan kecocokan teks dengan alergi pasien.
- Saat membuat resep, dokter dapat memilih obat katalog atau menambahkan obat baru langsung ke katalog aktif. Kode KFA boleh kosong untuk penggunaan lokal; jangan mengisi kode perkiraan.
- Admin mengelola **Master Obat**: nama, bentuk, kekuatan, kode KFA, dan status aktif. Seed menyediakan 35 contoh obat tanpa mengarang kode KFA; lengkapi kode dari sumber resmi sebelum mengirim ke SATUSEHAT.
- Resep menyimpan dosis, satuan dosis, rute, frekuensi harian, jumlah, dan aturan pakai. Resep teks bebas lama di RME tetap ditampilkan sebagai data historis, tetapi form RME baru tidak membuat resep teks.
- Tombol **Simulasikan pengiriman (lokal)** membentuk resource contoh dan mencatat status simulasi di SIMRS, tetapi tidak menghubungi atau mengirim data ke SATUSEHAT. Pengiriman sungguhan tetap memerlukan kode KFA terverifikasi, kredensial, IHS Number pasien/dokter, dan Encounter SATUSEHAT asli.
- Pengiriman ke SATUSEHAT membentuk `Medication` dan `MedicationRequest`. Peringatan alergi berbasis kecocokan teks sederhana dan bukan pengganti pemeriksaan klinis.

### Pengiriman hasil pemeriksaan ke SATUSEHAT
- Dari detail RME, tombol **Kirim SATUSEHAT** mengirim tanda vital dan narasi pemeriksaan fisik sebagai FHIR R4 `Observation`.
- Isi **IHS Number SATUSEHAT** pada data pasien, serta **ID Encounter** dan **IHS Number praktisi** pada RME. ID tersebut harus berasal dari pemetaan SATUSEHAT yang sah; nomor rekam medis lokal tidak bisa menggantikannya.
- Atur kredensial berikut di environment aplikasi. Default-nya sandbox; produksi hanya dipilih dengan `SATUSEHAT_ENV=production`.
   ```powershell
   $env:SATUSEHAT_CLIENT_ID = "..."
   $env:SATUSEHAT_CLIENT_SECRET = "..."
   $env:SATUSEHAT_ORGANIZATION_ID = "..."
   $env:SATUSEHAT_ENV = "sandbox"
   ```
- Untuk endpoint khusus, aplikasi juga menerima `SATUSEHAT_FHIR_URL` dan `SATUSEHAT_AUTH_URL`. Jangan simpan kredensial di repository atau gunakan data pasien nyata pada sandbox/demo.
- Status dan ID resource tersimpan. Jika nilai RME berubah, pengiriman berikutnya memperbarui resource yang sama; pengiriman parsial dapat dilanjutkan.

### Laboratorium
- Dokter membuat order dari detail rawat inap; perawat atau admin memasukkan hasil numerik. Nilai di luar rentang rujukan katalog ditandai.
- Katalog awal berisi 18 pemeriksaan umum dengan kode LOINC, satuan UCUM, serta rentang rujukan contoh. Sesuaikan rentang berdasarkan laboratorium dan kelompok pasien sebelum penggunaan klinis.
- Aksi kirim lab membentuk dan mengirim FHIR R4 `ServiceRequest`, `Observation`, dan `DiagnosticReport` memakai helper SATUSEHAT yang sudah ada. Pengiriman memerlukan konfigurasi SATUSEHAT, IHS Number pasien/dokter, dan ID Encounter SATUSEHAT (bukan ID simulasi).
- ID resource yang dikirim disimpan pada order. Pengiriman ulang memperbarui resource yang sama jika SATUSEHAT sebelumnya mengembalikan ID.

### Radiologi
- Dokter memesan pemeriksaan radiologi dari detail rawat inap: jenis pemeriksaan, urgensi (Biasa/Cito), alasan pemeriksaan, dan status kehamilan (hanya untuk sinar-X pada pasien perempuan usia 10-55 tahun). Persiapan pasien tampil otomatis.
- Order melewati 5 tahap: Dipesan, Dijadwalkan, Diperiksa, Dinilai dokter radiologi, Hasil keluar. Perawat menandai "Pasien siap diantar"; pemesan dapat membatalkan order sebelum pasien diperiksa.
- Kerja unit Radiologi disimulasikan menurut waktu, tanpa tombol: tahap maju sendiri dan setiap order menampilkan perkiraan hasil keluar. Tahap Diperiksa baru terjadi setelah perawat menandai pasien siap. Patokan waktu mengikuti SPM RS (Kepmenkes 129/2008, hasil foto toraks <= 3 jam): Rontgen Biasa dijadwalkan sekitar 1 jam setelah dipesan dan hasilnya keluar 1,5 jam setelah diperiksa; Rontgen Cito dijadwalkan 20 menit setelah dipesan dan hasilnya keluar 40 menit setelah diperiksa; USG, CT dan MRI lebih lama. Durasi dapat diubah di `DURASI_RADIOLOGI` (`radiologi.py`).
- Hasil (gambar + kesimpulan) hanya terlihat oleh dokter pemesan, DPJP, dan perawat. Admin hanya melihat status. Dokter lain tidak melihat order. Hasil dapat dicetak atau disimpan sebagai PDF.
- ServiceRequest SATUSEHAT hanya disimulasikan (ID `SIM-SR-...`). Data contoh dibuat untuk pasien Nur Aini.

#### Sumber gambar contoh radiologi
Gambar di `static/radiologi/` adalah citra publik, bukan milik pasien di aplikasi ini. Sumbernya dicantumkan di sini (tidak ditampilkan di halaman hasil). Kesimpulan pada data contoh diambil dari label sumber, bukan bacaan dokter.
- `nih-00000001_000.png`: NIH ChestX-ray dataset, disediakan oleh NIH Clinical Center (https://nihcc.app.box.com/v/ChestXray-NIHCC). Wang X, Peng Y, Lu L, Lu Z, Bagheri M, Summers RM. ChestX-ray8: Hospital-scale Chest X-ray Database and Benchmarks on Weakly-Supervised Classification and Localization of Common Thorax Diseases. IEEE CVPR 2017, hlm. 3462-3471. Label sumber: Cardiomegaly.
- `ccby-41182_2020_203_fig5.jpg`: Gambar 5 dari artikel Tropical Medicine and Health, doi:10.1186/s41182-020-00203-0, lisensi CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/), diperoleh melalui https://github.com/ieee8023/covid-chestxray-dataset. Gambar tidak diubah, hanya ditampilkan dalam ukuran berbeda.

## Alur rawat inap
1. Daftarkan pasien. 2. Terima pasien (pilih dokter dan bed). 3. Catat perkembangan harian dan RME, pindah kamar bila perlu.
4. Pulangkan pasien: bed kosong lagi, total biaya kamar tersimpan.

## Struktur database
`user`, `pasien` (+alergi, riwayat penyakit), `dokter`, `kamar` (1) - (N) `bed`, `rawat_inap`, `riwayat_bed`, `catatan`, `rme`, `jenis_lab`, `order_lab`, `obat`, `resep_item`.

## Deploy demo online gratis (PythonAnywhere)
1. Akun gratis PythonAnywhere **tidak menyediakan MySQL** (hanya akun berbayar), jadi di sana aplikasi memakai
   SQLite lewat `DB_BACKEND=sqlite` (lihat langkah 4). Di laptop tetap memakai MySQL XAMPP.
2. Tab **Consoles** > Bash:
   ```
   git clone https://github.com/ziyadaturrifah/SIMRS_RawatInap.git
   cd SIMRS_RawatInap
   mkvirtualenv --python=/usr/bin/python3.13 simrs-venv
   pip install -r requirements.txt
   ```
3. Tab **Web** > Add a new web app > Manual configuration > Python 3.13. Isi **Virtualenv** dengan
   `/home/<username>/.virtualenvs/simrs-venv`, serta **Source code** dan **Working directory** dengan `/home/<username>/SIMRS_RawatInap`.
4. Buka file WSGI di tab Web, hapus isinya, lalu isi:
   ```python
   import os, sys
   path = "/home/<username>/SIMRS_RawatInap"
   if path not in sys.path:
       sys.path.insert(0, path)
   os.environ["DB_BACKEND"] = "sqlite"
   os.environ["SECRET_KEY"] = "<teks-acak-panjang>"
   os.environ["SIMRS_ADMIN_PASSWORD"] = "admin000"
   os.environ["SIMRS_DOCTOR_PASSWORD"] = "dokter000"
   os.environ["SIMRS_NURSE_PASSWORD"] = "perawat000"
   from app import app as application
   ```
   Jangan unggah atau bagikan isi file WSGI ini. Kalau memakai akun berbayar dengan MySQL, ganti baris `DB_BACKEND`
   dengan `DATABASE_URL` berisi `mysql+pymysql://<username>:<password>@<username>.mysql.pythonanywhere-services.com/<username>%24simrs?charset=utf8mb4`.
5. Klik **Reload**. Tabel dan data contoh dibuat otomatis (file `instance/simrs.db`) saat pertama diakses.
   Akun gratis juga perlu menekan tombol **Run until 1 month from today** di tab Web setiap bulan.
6. Setelah ada perubahan di GitHub: Bash console > `git pull`, lalu Reload di tab Web.

**Demo saja:** jangan gunakan data pasien nyata atau informasi kesehatan sensitif.

## Alternatif deploy demo (Render)
Repo ini juga berisi `render.yaml` untuk membuat web service (`gunicorn app:app`) dan database PostgreSQL di Render.
Alamat `postgres://` dari Render otomatis diubah ke driver `psycopg`, dan password akun dibuat acak lewat
`SIMRS_*_PASSWORD`. Free web service bisa tidur saat tidak dipakai dan database gratis Render punya masa berlaku;
cek ketentuan terbaru Render.

## GitHub kelompok
Repository: https://github.com/ziyadaturrifah/SIMRS_RawatInap
```
git clone https://github.com/ziyadaturrifah/SIMRS_RawatInap.git
```
Anggota lain: clone, jalankan XAMPP MySQL, lalu langkah "Cara menjalankan". Setiap laptop punya database sendiri.
Selalu `git pull` sebelum `git push`.

## Struktur folder
```
app.py                       model, route, data contoh, konfigurasi database
templates/                   halaman HTML (Jinja2)
static/style.css             tampilan
database/simrs_rawat_inap.sql  struktur dan data dummy untuk phpMyAdmin
requirements.txt             daftar library
render.yaml                  konfigurasi deploy Render
```

