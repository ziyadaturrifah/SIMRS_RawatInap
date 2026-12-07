-- SIMRS Modul Rawat Inap: struktur dan data contoh (MySQL / MariaDB, XAMPP)
-- Cara pakai: phpMyAdmin > tab Import > pilih file ini > Import.
-- Aplikasi (python app.py) juga membuat database dan isi yang sama secara otomatis.

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;
CREATE DATABASE IF NOT EXISTS `simrs_rawat_inap` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE `simrs_rawat_inap`;

DROP TABLE IF EXISTS `rme`;
DROP TABLE IF EXISTS `riwayat_bed`;
DROP TABLE IF EXISTS `catatan`;
DROP TABLE IF EXISTS `rawat_inap`;
DROP TABLE IF EXISTS `bed`;
DROP TABLE IF EXISTS `user`;
DROP TABLE IF EXISTS `pasien`;
DROP TABLE IF EXISTS `kamar`;
DROP TABLE IF EXISTS `dokter`;

CREATE TABLE dokter (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	nama VARCHAR(120) NOT NULL, 
	spesialis VARCHAR(80) NOT NULL, 
	PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE kamar (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	nama VARCHAR(60) NOT NULL, 
	kelas VARCHAR(20) NOT NULL, 
	tarif INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (nama)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE pasien (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	no_rm VARCHAR(20) NOT NULL, 
	nama VARCHAR(120) NOT NULL, 
	jenis_kelamin VARCHAR(1) NOT NULL, 
	tgl_lahir DATE NOT NULL, 
	alamat VARCHAR(255), 
	telepon VARCHAR(30), 
	gol_darah VARCHAR(2), 
	penjamin VARCHAR(20), 
	alergi VARCHAR(255), 
	riwayat_penyakit TEXT, 
	PRIMARY KEY (id), 
	UNIQUE (no_rm)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE user (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	username VARCHAR(40) NOT NULL, 
	password_hash VARCHAR(255) NOT NULL, 
	nama VARCHAR(100) NOT NULL, 
	`role` VARCHAR(20) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (username)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE bed (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	kamar_id INTEGER NOT NULL, 
	nomor INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(kamar_id) REFERENCES kamar (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE rawat_inap (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	no_rawat VARCHAR(30) NOT NULL, 
	pasien_id INTEGER NOT NULL, 
	dokter_id INTEGER NOT NULL, 
	tgl_masuk DATETIME NOT NULL, 
	tgl_keluar DATETIME, 
	diagnosa_awal VARCHAR(255) NOT NULL, 
	status VARCHAR(10) NOT NULL, 
	cara_pulang VARCHAR(60), 
	ringkasan_pulang TEXT, 
	total_biaya INTEGER, 
	PRIMARY KEY (id), 
	UNIQUE (no_rawat), 
	FOREIGN KEY(pasien_id) REFERENCES pasien (id), 
	FOREIGN KEY(dokter_id) REFERENCES dokter (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE catatan (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	rawat_id INTEGER NOT NULL, 
	waktu DATETIME NOT NULL, 
	penulis_id INTEGER, 
	suhu FLOAT, 
	tekanan_darah VARCHAR(10), 
	nadi INTEGER, 
	keluhan TEXT, 
	instruksi TEXT, 
	PRIMARY KEY (id), 
	FOREIGN KEY(rawat_id) REFERENCES rawat_inap (id), 
	FOREIGN KEY(penulis_id) REFERENCES user (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE riwayat_bed (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	rawat_id INTEGER NOT NULL, 
	bed_id INTEGER NOT NULL, 
	mulai DATETIME NOT NULL, 
	selesai DATETIME, 
	tarif INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(rawat_id) REFERENCES rawat_inap (id), 
	FOREIGN KEY(bed_id) REFERENCES bed (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE rme (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	pasien_id INTEGER NOT NULL, 
	rawat_id INTEGER, 
	dokter_id INTEGER NOT NULL, 
	penulis_id INTEGER, 
	waktu DATETIME NOT NULL, 
	jenis VARCHAR(20) NOT NULL, 
	keluhan TEXT, 
	tekanan_darah VARCHAR(10), 
	nadi INTEGER, 
	suhu FLOAT, 
	respirasi INTEGER, 
	spo2 INTEGER, 
	berat_badan FLOAT, 
	tinggi_badan FLOAT, 
	pemeriksaan TEXT, 
	kode_icd VARCHAR(10), 
	diagnosa VARCHAR(255) NOT NULL, 
	rencana TEXT, 
	tindakan TEXT, 
	resep TEXT, 
	PRIMARY KEY (id), 
	FOREIGN KEY(pasien_id) REFERENCES pasien (id), 
	FOREIGN KEY(rawat_id) REFERENCES rawat_inap (id), 
	FOREIGN KEY(dokter_id) REFERENCES dokter (id), 
	FOREIGN KEY(penulis_id) REFERENCES user (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- data tabel dokter
INSERT INTO `dokter` (`id`, `nama`, `spesialis`) VALUES
(1, 'dr. Andi Prasetyo, Sp.PD', 'Penyakit Dalam'),
(2, 'dr. Hendra Wijaya, Sp.JP', 'Jantung dan Pembuluh Darah'),
(3, 'dr. Maya Lestari, Sp.OG', 'Kebidanan dan Kandungan'),
(4, 'dr. Budi Hartono, Sp.B', 'Bedah'),
(5, 'dr. Rina Kartika, Sp.A', 'Anak');

-- data tabel kamar
INSERT INTO `kamar` (`id`, `nama`, `kelas`, `tarif`) VALUES
(1, 'Anggrek 101', 'VIP', 900000),
(2, 'Anggrek 102', 'VIP', 900000),
(3, 'Melati 201', 'Kelas 1', 500000),
(4, 'Melati 202', 'Kelas 1', 500000),
(5, 'Dahlia 301', 'Kelas 2', 300000),
(6, 'Dahlia 302', 'Kelas 2', 300000),
(7, 'Kenanga 401', 'Kelas 3', 150000),
(8, 'Kenanga 402', 'Kelas 3', 150000);

-- data tabel pasien
INSERT INTO `pasien` (`id`, `no_rm`, `nama`, `jenis_kelamin`, `tgl_lahir`, `alamat`, `telepon`, `gol_darah`, `penjamin`, `alergi`, `riwayat_penyakit`) VALUES
(1, 'RM-000001', 'Siti Aminah', 'P', '1978-03-14', 'Jl. Merdeka No. 12, Malang', '081234560001', 'O', 'BPJS', 'Tidak ada alergi obat', 'Hipertensi sejak 2019, kontrol rutin'),
(2, 'RM-000002', 'Budi Santoso', 'L', '1965-11-02', 'Jl. Pahlawan No. 45, Sidoarjo', '081234560002', 'A', 'BPJS', 'Alergi penisilin (ruam)', 'Hipertensi dan dislipidemia sejak 2015'),
(3, 'RM-000003', 'Dewi Lestari', 'P', '1992-07-21', 'Jl. Mawar No. 3, Surabaya', '081234560003', 'B', 'Asuransi', NULL, NULL),
(4, 'RM-000004', 'Agus Wijaya', 'L', '1984-01-30', 'Jl. Diponegoro No. 88, Gresik', '081234560004', 'AB', 'Umum', 'Alergi seafood', 'Tidak ada riwayat penyakit kronis'),
(5, 'RM-000005', 'Rina Marlina', 'P', '2016-05-09', 'Jl. Kenanga No. 7, Mojokerto', '081234560005', 'A', 'BPJS', 'Tidak ada alergi', 'Imunisasi dasar lengkap'),
(6, 'RM-000006', 'Hadi Kusuma', 'L', '1958-09-17', 'Jl. Veteran No. 21, Kediri', '081234560006', 'O', 'BPJS', 'Alergi sulfa', 'Diabetes melitus tipe 2 sejak 2012'),
(7, 'RM-000007', 'Nur Aini', 'P', '1999-12-05', 'Jl. Anggrek No. 19, Surabaya', '081234560007', 'B', 'Umum', NULL, NULL),
(8, 'RM-000008', 'Fajar Ramadhan', 'L', '1990-04-25', 'Jl. Sudirman No. 60, Pasuruan', '081234560008', 'O', 'Asuransi', NULL, NULL),
(9, 'RM-000009', 'Lia Permata', 'P', '1987-08-11', 'Jl. Cendana No. 5, Jombang', '081234560009', 'A', 'BPJS', NULL, NULL),
(10, 'RM-000010', 'Joko Susilo', 'L', '1952-02-03', 'Jl. Gajah Mada No. 33, Madiun', '081234560010', 'AB', 'BPJS', 'Tidak ada alergi', 'Riwayat merokok 30 tahun, hipertensi'),
(11, 'RM-000011', 'Sri Wahyuni', 'P', '1971-06-28', 'Jl. Melati No. 14, Blitar', '081234560011', 'O', 'Umum', 'Alergi debu', 'Asma sejak remaja'),
(12, 'RM-000012', 'Bayu Pratama', 'L', '2003-10-19', 'Jl. Kartini No. 9, Surabaya', '081234560012', 'B', 'Umum', NULL, NULL),
(13, 'RM-000013', 'Eka Putri', 'P', '1995-03-02', 'Jl. Flamboyan No. 27, Sidoarjo', '081234560013', 'A', 'Asuransi', 'Alergi ibuprofen (sesak)', 'Gastritis kronis'),
(14, 'RM-000014', 'Rudi Hartanto', 'L', '1969-05-15', 'Jl. Pemuda No. 71, Probolinggo', '081234560014', 'O', 'BPJS', NULL, NULL);

-- data tabel user
INSERT INTO `user` (`id`, `username`, `password_hash`, `nama`, `role`) VALUES
(1, 'admin', 'scrypt:32768:8:1$Uelh5cTS5ELJ4sH4$e85641295c84cb97db99fda9dc709494f1ba91a76ffefdd23943b70aadf6bcc6a533dc1fec1b5674919de994162189588c39949216b3cfd4b157d242674bd712', 'Administrator RS', 'admin'),
(2, 'dokter', 'scrypt:32768:8:1$bY4QNnHTF8wMSGKs$c841bbb067078d1d9309d879b398435a8c1306739b57ceb735dc716167f66d32c4b0a13707b328f3bd577f618ff093ea5800309a362d0698a3f92044b95c7f72', 'dr. Andi Prasetyo, Sp.PD', 'dokter'),
(3, 'perawat', 'scrypt:32768:8:1$Mmdk2yjun6XOAfcT$571f8393d08319d8d99543c3c53a2145af2dd87e315b73ce32a0103a84e1470c3fbab409bbf45e880d23880d5a87c4f1d949185f2e1e86eef7b21636f4c04686', 'Ns. Lestari', 'perawat');

-- data tabel bed
INSERT INTO `bed` (`id`, `kamar_id`, `nomor`) VALUES
(1, 1, 1),
(2, 2, 1),
(3, 3, 1),
(4, 3, 2),
(5, 4, 1),
(6, 4, 2),
(7, 5, 1),
(8, 5, 2),
(9, 5, 3),
(10, 6, 1),
(11, 6, 2),
(12, 6, 3),
(13, 7, 1),
(14, 7, 2),
(15, 7, 3),
(16, 7, 4),
(17, 8, 1),
(18, 8, 2),
(19, 8, 3),
(20, 8, 4);

-- data tabel rawat_inap
INSERT INTO `rawat_inap` (`id`, `no_rawat`, `pasien_id`, `dokter_id`, `tgl_masuk`, `tgl_keluar`, `diagnosa_awal`, `status`, `cara_pulang`, `ringkasan_pulang`, `total_biaya`) VALUES
(1, 'RI-20261204-001', 1, 1, '2026-12-04 09:20:00', NULL, 'Demam berdarah dengue (DBD) grade II', 'dirawat', NULL, NULL, NULL),
(2, 'RI-20261202-002', 2, 2, '2026-12-02 09:20:00', NULL, 'Gagal jantung kongestif', 'dirawat', NULL, NULL, NULL),
(3, 'RI-20261206-003', 3, 3, '2026-12-06 09:20:00', NULL, 'Pasca persalinan sesar', 'dirawat', NULL, NULL, NULL),
(4, 'RI-20261205-004', 4, 4, '2026-12-05 09:20:00', NULL, 'Fraktur tibia dekstra, pasca operasi', 'dirawat', NULL, NULL, NULL),
(5, 'RI-20261205-005', 5, 5, '2026-12-05 09:20:00', NULL, 'Gastroenteritis akut dengan dehidrasi sedang', 'dirawat', NULL, NULL, NULL),
(6, 'RI-20261201-006', 6, 1, '2026-12-01 09:20:00', NULL, 'Diabetes melitus tipe 2 tidak terkontrol', 'dirawat', NULL, NULL, NULL),
(7, 'RI-20261206-007', 7, 1, '2026-12-06 09:20:00', NULL, 'Tifoid (demam tifoid)', 'dirawat', NULL, NULL, NULL),
(8, 'RI-20261203-010', 10, 2, '2026-12-03 09:20:00', NULL, 'Infark miokard akut', 'dirawat', NULL, NULL, NULL),
(9, 'RI-20261128-008', 8, 4, '2026-11-28 09:20:00', '2026-12-02 12:20:00', 'Apendisitis akut, pasca apendektomi', 'pulang', 'Sembuh', 'Kondisi stabil, kontrol rawat jalan 1 minggu.', 1200000),
(10, 'RI-20261125-009', 9, 1, '2026-11-25 09:20:00', '2026-11-30 12:20:00', 'Pneumonia komunitas', 'pulang', 'Sembuh', 'Kondisi stabil, kontrol rawat jalan 1 minggu.', 750000);

-- data tabel catatan
INSERT INTO `catatan` (`id`, `rawat_id`, `waktu`, `penulis_id`, `suhu`, `tekanan_darah`, `nadi`, `keluhan`, `instruksi`) VALUES
(1, 1, '2026-12-04 14:20:00', 3, 36.4, '120/80', 78, 'Mual dan lemas', 'Lanjutkan infus dan obat oral'),
(2, 1, '2026-12-05 14:20:00', 2, 36.8, '130/85', 82, 'Nyeri berkurang, nafsu makan membaik', 'Diet lunak, pantau cairan'),
(3, 1, '2026-12-06 14:20:00', 3, 37.2, '110/70', 86, 'Keluhan membaik, mulai mobilisasi', 'Evaluasi ulang besok pagi'),
(4, 2, '2026-12-02 14:20:00', 3, 36.4, '120/80', 78, 'Mual dan lemas', 'Lanjutkan infus dan obat oral'),
(5, 2, '2026-12-03 14:20:00', 2, 36.8, '130/85', 82, 'Nyeri berkurang, nafsu makan membaik', 'Diet lunak, pantau cairan'),
(6, 2, '2026-12-04 14:20:00', 3, 37.2, '110/70', 86, 'Keluhan membaik, mulai mobilisasi', 'Evaluasi ulang besok pagi'),
(7, 3, '2026-12-06 14:20:00', 3, 36.4, '120/80', 78, 'Mual dan lemas', 'Lanjutkan infus dan obat oral'),
(8, 4, '2026-12-05 14:20:00', 3, 36.4, '120/80', 78, 'Mual dan lemas', 'Lanjutkan infus dan obat oral'),
(9, 4, '2026-12-06 14:20:00', 2, 36.8, '130/85', 82, 'Nyeri berkurang, nafsu makan membaik', 'Diet lunak, pantau cairan'),
(10, 5, '2026-12-05 14:20:00', 3, 36.4, '120/80', 78, 'Mual dan lemas', 'Lanjutkan infus dan obat oral'),
(11, 5, '2026-12-06 14:20:00', 2, 36.8, '130/85', 82, 'Nyeri berkurang, nafsu makan membaik', 'Diet lunak, pantau cairan'),
(12, 6, '2026-12-01 14:20:00', 3, 36.4, '120/80', 78, 'Mual dan lemas', 'Lanjutkan infus dan obat oral'),
(13, 6, '2026-12-02 14:20:00', 2, 36.8, '130/85', 82, 'Nyeri berkurang, nafsu makan membaik', 'Diet lunak, pantau cairan'),
(14, 6, '2026-12-03 14:20:00', 3, 37.2, '110/70', 86, 'Keluhan membaik, mulai mobilisasi', 'Evaluasi ulang besok pagi'),
(15, 7, '2026-12-06 14:20:00', 3, 36.4, '120/80', 78, 'Mual dan lemas', 'Lanjutkan infus dan obat oral'),
(16, 8, '2026-12-03 14:20:00', 3, 36.4, '120/80', 78, 'Mual dan lemas', 'Lanjutkan infus dan obat oral'),
(17, 8, '2026-12-04 14:20:00', 2, 36.8, '130/85', 82, 'Nyeri berkurang, nafsu makan membaik', 'Diet lunak, pantau cairan'),
(18, 8, '2026-12-05 14:20:00', 3, 37.2, '110/70', 86, 'Keluhan membaik, mulai mobilisasi', 'Evaluasi ulang besok pagi'),
(19, 9, '2026-11-28 14:20:00', 3, 36.4, '120/80', 78, 'Mual dan lemas', 'Lanjutkan infus dan obat oral'),
(20, 9, '2026-11-29 14:20:00', 2, 36.8, '130/85', 82, 'Nyeri berkurang, nafsu makan membaik', 'Diet lunak, pantau cairan'),
(21, 10, '2026-11-25 14:20:00', 3, 36.4, '120/80', 78, 'Mual dan lemas', 'Lanjutkan infus dan obat oral'),
(22, 10, '2026-11-26 14:20:00', 2, 36.8, '130/85', 82, 'Nyeri berkurang, nafsu makan membaik', 'Diet lunak, pantau cairan');

-- data tabel riwayat_bed
INSERT INTO `riwayat_bed` (`id`, `rawat_id`, `bed_id`, `mulai`, `selesai`, `tarif`) VALUES
(1, 1, 5, '2026-12-04 09:20:00', NULL, 500000),
(2, 2, 3, '2026-12-02 09:20:00', NULL, 500000),
(3, 3, 1, '2026-12-06 09:20:00', NULL, 900000),
(4, 4, 10, '2026-12-05 09:20:00', NULL, 300000),
(5, 5, 15, '2026-12-05 09:20:00', NULL, 150000),
(6, 6, 6, '2026-12-01 09:20:00', NULL, 500000),
(7, 7, 11, '2026-12-06 09:20:00', NULL, 300000),
(8, 8, 4, '2026-12-03 09:20:00', NULL, 500000),
(9, 9, 12, '2026-11-28 09:20:00', '2026-12-02 12:20:00', 300000),
(10, 10, 16, '2026-11-25 09:20:00', '2026-11-30 12:20:00', 150000);

-- data tabel rme
INSERT INTO `rme` (`id`, `pasien_id`, `rawat_id`, `dokter_id`, `penulis_id`, `waktu`, `jenis`, `keluhan`, `tekanan_darah`, `nadi`, `suhu`, `respirasi`, `spo2`, `berat_badan`, `tinggi_badan`, `pemeriksaan`, `kode_icd`, `diagnosa`, `rencana`, `tindakan`, `resep`) VALUES
(1, 1, 1, 1, 2, '2026-12-04 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Demam berdarah dengue (DBD) grade II.', '120/80', 84, 37.8, 20, 97, 60.0, 160.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'A91', 'Demam berdarah dengue (DBD) grade II', 'Rawat inap, pantau trombosit dan hematokrit tiap 12 jam', 'Pemasangan infus dan observasi tanda vital', 'Infus RL 500 ml; Paracetamol 500 mg 3x1'),
(2, 2, 2, 2, 2, '2026-12-02 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Gagal jantung kongestif.', '120/80', 84, 37.8, 20, 97, 61.0, 161.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'I50.0', 'Gagal jantung kongestif', 'Batasi cairan, monitor balans cairan dan EKG', 'Pemasangan infus dan observasi tanda vital', 'Furosemid 40 mg 1x1; Captopril 12,5 mg 2x1'),
(3, 3, 3, 3, 2, '2026-12-06 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Pasca persalinan sesar.', '120/80', 84, 37.8, 20, 97, 62.0, 162.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'O82', 'Pasca persalinan sesar', 'Mobilisasi dini, rawat luka operasi', 'Pemasangan infus dan observasi tanda vital', 'Asam mefenamat 500 mg 3x1; Cefadroxil 500 mg 2x1'),
(4, 4, 4, 4, 2, '2026-12-05 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Fraktur tibia dekstra, pasca operasi.', '120/80', 84, 37.8, 20, 97, 63.0, 163.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'S82.2', 'Fraktur tibia dekstra, pasca operasi', 'Imobilisasi, kontrol nyeri, fisioterapi bertahap', 'Pemasangan infus dan observasi tanda vital', 'Ketorolac 30 mg IV 3x1; Ceftriaxone 1 g IV 2x1'),
(5, 5, 5, 5, 2, '2026-12-05 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Gastroenteritis akut dengan dehidrasi sedang.', '120/80', 84, 37.8, 20, 97, 64.0, 164.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'A09', 'Gastroenteritis akut dengan dehidrasi sedang', 'Rehidrasi, diet lunak, pantau frekuensi diare', 'Pemasangan infus dan observasi tanda vital', 'Zinc 20 mg 1x1; Oralit setiap diare'),
(6, 6, 6, 1, 2, '2026-12-01 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Diabetes melitus tipe 2 tidak terkontrol.', '120/80', 84, 37.8, 20, 97, 65.0, 165.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'E11.9', 'Diabetes melitus tipe 2 tidak terkontrol', 'Atur diet DM, koreksi gula darah, edukasi', 'Pemasangan infus dan observasi tanda vital', 'Insulin aspart sesuai skala; Metformin 500 mg 2x1'),
(7, 7, 7, 1, 2, '2026-12-06 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Tifoid (demam tifoid).', '120/80', 84, 37.8, 20, 97, 66.0, 166.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'A01.0', 'Tifoid (demam tifoid)', 'Tirah baring, diet lunak, observasi demam', 'Pemasangan infus dan observasi tanda vital', 'Ceftriaxone 2 g IV 1x1; Paracetamol 500 mg 3x1'),
(8, 10, 8, 2, 2, '2026-12-03 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Infark miokard akut.', '120/80', 84, 37.8, 20, 97, 69.0, 169.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'I21.9', 'Infark miokard akut', 'Monitor EKG kontinu, rencana angiografi koroner', 'Pemasangan infus dan observasi tanda vital', 'Aspirin 80 mg 1x1; Clopidogrel 75 mg 1x1; Atorvastatin 40 mg 1x1'),
(9, 8, 9, 4, 2, '2026-11-28 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Apendisitis akut, pasca apendektomi.', '120/80', 84, 37.8, 20, 97, 67.0, 167.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'K35.8', 'Apendisitis akut, pasca apendektomi', 'Pasca apendektomi, mobilisasi dan diet bertahap', 'Pemasangan infus dan observasi tanda vital', 'Ceftriaxone 1 g IV 2x1; Ketorolac 30 mg IV 3x1'),
(10, 9, 10, 1, 2, '2026-11-25 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Pneumonia komunitas.', '120/80', 84, 37.8, 20, 97, 68.0, 168.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'J18.9', 'Pneumonia komunitas', 'Oksigen bila SpO2 < 94%, antibiotik sesuai pedoman', 'Pemasangan infus dan observasi tanda vital', 'Levofloksasin 750 mg 1x1; Ambroksol 30 mg 3x1'),
(11, 11, NULL, 1, 2, '2026-12-01 10:15:00', 'Rawat jalan', 'Batuk pilek dan nyeri tenggorokan 3 hari', '120/80', 80, 36.8, 18, 98, 72.0, 168.0, 'Keadaan umum baik, tidak tampak sakit berat.', 'J06.9', 'Infeksi saluran napas atas akut', 'Istirahat, banyak minum', '-', 'Paracetamol 500 mg 3x1; CTM 4 mg 2x1'),
(12, 12, NULL, 1, 2, '2026-11-25 10:15:00', 'Rawat jalan', 'Nyeri ulu hati, mual setelah makan pedas', '120/80', 80, 36.8, 18, 98, 73.0, 169.0, 'Keadaan umum baik, tidak tampak sakit berat.', 'K30', 'Dispepsia', 'Hindari makanan pedas dan asam', '-', 'Omeprazol 20 mg 2x1; Antasida 3x1'),
(13, 13, NULL, 1, 2, '2026-11-17 10:15:00', 'Rawat jalan', 'Perut perih dan sering sendawa', '120/80', 80, 36.8, 18, 98, 74.0, 170.0, 'Keadaan umum baik, tidak tampak sakit berat.', 'K29.7', 'Gastritis', 'Makan teratur, kurangi kopi', '-', 'Lansoprazol 30 mg 1x1; Sukralfat sirup 3x1'),
(14, 14, NULL, 2, 2, '2026-11-29 10:15:00', 'Rawat jalan', 'Pusing dan tengkuk berat', '130/80', 80, 36.8, 18, 98, 75.0, 171.0, 'Keadaan umum baik, tidak tampak sakit berat.', 'I10', 'Hipertensi esensial', 'Diet rendah garam, kontrol 2 minggu', '-', 'Amlodipin 10 mg 1x1'),
(15, 6, NULL, 1, 2, '2026-10-28 10:15:00', 'Rawat jalan', 'Kontrol rutin diabetes, kadang lemas', '120/80', 80, 36.8, 18, 98, 67.0, 163.0, 'Keadaan umum baik, tidak tampak sakit berat.', 'E11.9', 'Diabetes melitus tipe 2', 'Cek HbA1c, edukasi diet', '-', 'Metformin 500 mg 2x1; Glimepirid 2 mg 1x1'),
(16, 4, NULL, 4, 2, '2026-11-07 10:15:00', 'Rawat jalan', 'Gatal dan ruam kemerahan di lengan', '120/80', 80, 36.8, 18, 98, 65.0, 161.0, 'Keadaan umum baik, tidak tampak sakit berat.', 'L30.9', 'Dermatitis', 'Hindari alergen, gunakan pelembap', '-', 'Cetirizin 10 mg 1x1; Hidrokortison krim 1%'),
(17, 8, NULL, 5, 2, '2026-11-19 10:15:00', 'Rawat jalan', 'Nyeri berkemih dan sering BAK', '120/80', 80, 36.8, 18, 98, 69.0, 165.0, 'Keadaan umum baik, tidak tampak sakit berat.', 'N39.0', 'Infeksi saluran kemih', 'Perbanyak minum air putih', '-', 'Ciprofloxacin 500 mg 2x1');

SET FOREIGN_KEY_CHECKS = 1;
