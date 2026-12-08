-- SIMRS Modul Rawat Inap: struktur dan data contoh (MySQL / MariaDB, XAMPP)
-- Cara pakai: phpMyAdmin > tab Import > pilih file ini > Import.
-- Aplikasi (python app.py) juga membuat database dan isi yang sama secara otomatis.
-- Isi: 30 pasien, 30 dokter (12 spesialis + dokter umum), 16 kamar / 40 bed,
--      26 rawat inap (20 dirawat, 6 pulang), 44 catatan RME, dan 18 jenis lab.

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;
CREATE DATABASE IF NOT EXISTS `simrs_rawat_inap` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE `simrs_rawat_inap`;

DROP TABLE IF EXISTS `rme`;
DROP TABLE IF EXISTS `order_lab`;
DROP TABLE IF EXISTS `riwayat_bed`;
DROP TABLE IF EXISTS `catatan`;
DROP TABLE IF EXISTS `rawat_inap`;
DROP TABLE IF EXISTS `jenis_lab`;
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

CREATE TABLE jenis_lab (
	id INTEGER NOT NULL AUTO_INCREMENT,
	nama VARCHAR(100) NOT NULL,
	kode_loinc VARCHAR(20) NOT NULL,
	satuan VARCHAR(30) NOT NULL,
	nilai_rujukan_min FLOAT,
	nilai_rujukan_maks FLOAT,
	PRIMARY KEY (id),
	UNIQUE (nama),
	UNIQUE (kode_loinc)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE order_lab (
	id INTEGER NOT NULL AUTO_INCREMENT,
	rawat_id INTEGER NOT NULL,
	jenis_lab_id INTEGER NOT NULL,
	pemesan_id INTEGER NOT NULL,
	pengisi_id INTEGER,
	waktu_order DATETIME NOT NULL,
	status VARCHAR(20) NOT NULL,
	hasil FLOAT,
	waktu_hasil DATETIME,
	satusehat_service_request_id VARCHAR(64),
	satusehat_observation_id VARCHAR(64),
	satusehat_diagnostic_report_id VARCHAR(64),
	satusehat_status VARCHAR(20) NOT NULL DEFAULT 'belum dikirim',
	satusehat_dikirim_pada DATETIME,
	satusehat_response TEXT,
	PRIMARY KEY (id),
	FOREIGN KEY(rawat_id) REFERENCES rawat_inap (id),
	FOREIGN KEY(jenis_lab_id) REFERENCES jenis_lab (id),
	FOREIGN KEY(pemesan_id) REFERENCES user (id),
	FOREIGN KEY(pengisi_id) REFERENCES user (id)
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

INSERT INTO jenis_lab
	(id, nama, kode_loinc, satuan, nilai_rujukan_min, nilai_rujukan_maks) VALUES
(1, 'Hemoglobin', '718-7', 'g/dL', 12, 17),
(2, 'Leukosit', '6690-2', '10*3/uL', 4, 10),
(3, 'Trombosit', '777-3', '10*3/uL', 150, 400),
(4, 'Glukosa darah sewaktu', '2345-7', 'mg/dL', 70, 140),
(5, 'Ureum', '3094-0', 'mg/dL', 10, 50),
(6, 'Kreatinin', '2160-0', 'mg/dL', 0.6, 1.3),
(7, 'Natrium', '2951-2', 'mmol/L', 135, 145),
(8, 'Kalium', '2823-3', 'mmol/L', 3.5, 5.1),
(9, 'Klorida', '2075-0', 'mmol/L', 98, 107),
(10, 'Hematokrit', '4544-3', '%', 36, 50),
(11, 'Eritrosit', '789-8', '10*6/uL', 4, 5.5),
(12, 'CRP', '1988-5', 'mg/L', 0, 5),
(13, 'AST (SGOT)', '1920-8', 'U/L', 5, 40),
(14, 'ALT (SGPT)', '1742-6', 'U/L', 7, 56),
(15, 'Bilirubin total', '1975-2', 'mg/dL', 0.1, 1.2),
(16, 'HbA1c', '4548-4', '%', 4, 5.6),
(17, 'Kalsium', '17861-6', 'mg/dL', 8.5, 10.5),
(18, 'Kolesterol total', '2093-3', 'mg/dL', 0, 200);

INSERT INTO `dokter` (`id`, `nama`, `spesialis`) VALUES
(1, 'dr. Andi Prasetyo, Sp.PD', 'Penyakit Dalam'),
(2, 'dr. Rina Kartika, Sp.A', 'Anak'),
(3, 'dr. Budi Hartono, Sp.B', 'Bedah Umum'),
(4, 'dr. Maya Lestari, Sp.OG', 'Kebidanan dan Kandungan'),
(5, 'dr. Hendra Wijaya, Sp.JP', 'Jantung dan Pembuluh Darah'),
(6, 'dr. Sri Rahayu, Sp.PD', 'Penyakit Dalam'),
(7, 'dr. Yusuf Hidayat, Sp.PD-KGEH', 'Penyakit Dalam'),
(8, 'dr. Anisa Putri, Sp.A', 'Anak'),
(9, 'dr. Fikri Maulana, Sp.A', 'Anak'),
(10, 'dr. Dimas Saputra, Sp.B', 'Bedah Umum'),
(11, 'dr. Wulan Sari, Sp.OG', 'Kebidanan dan Kandungan'),
(12, 'dr. Teguh Santoso, Sp.OG', 'Kebidanan dan Kandungan'),
(13, 'dr. Lukman Hakim, Sp.JP', 'Jantung dan Pembuluh Darah'),
(14, 'dr. Ratna Dewi, Sp.N', 'Neurologi (Saraf)'),
(15, 'dr. Bambang Sutrisno, Sp.N', 'Neurologi (Saraf)'),
(16, 'dr. Indah Permatasari, Sp.P', 'Pulmonologi (Paru)'),
(17, 'dr. Arif Rahman, Sp.P', 'Pulmonologi (Paru)'),
(18, 'dr. Galih Pratama, Sp.OT', 'Orthopedi dan Traumatologi'),
(19, 'dr. Siska Amelia, Sp.OT', 'Orthopedi dan Traumatologi'),
(20, 'dr. Reza Firmansyah, Sp.U', 'Urologi'),
(21, 'dr. Nanda Kurniawan, Sp.U', 'Urologi'),
(22, 'dr. Putri Ayu Lestari, Sp.DVE', 'Dermatologi dan Venereologi'),
(23, 'dr. Laras Wijayanti, Sp.DVE', 'Dermatologi dan Venereologi'),
(24, 'dr. Hasan Basri, Sp.BS', 'Bedah Saraf'),
(25, 'dr. Okta Wirawan, Sp.BS', 'Bedah Saraf'),
(26, 'dr. Melinda Susanti, Sp.An', 'Anestesiologi dan Terapi Intensif'),
(27, 'dr. Gilang Ramadhan, Sp.An', 'Anestesiologi dan Terapi Intensif'),
(28, 'dr. Kurnia Sari', 'Dokter Umum'),
(29, 'dr. Rizky Aditya', 'Dokter Umum'),
(30, 'dr. Nadia Safitri', 'Dokter Umum');

INSERT INTO `kamar` (`id`, `nama`, `kelas`, `tarif`) VALUES
(1, 'Anggrek 101', 'VIP', 900000),
(2, 'Anggrek 102', 'VIP', 900000),
(3, 'Anggrek 103', 'VIP', 900000),
(4, 'Anggrek 104', 'VIP', 900000),
(5, 'Melati 201', 'Kelas 1', 500000),
(6, 'Melati 202', 'Kelas 1', 500000),
(7, 'Melati 203', 'Kelas 1', 500000),
(8, 'Melati 204', 'Kelas 1', 500000),
(9, 'Dahlia 301', 'Kelas 2', 300000),
(10, 'Dahlia 302', 'Kelas 2', 300000),
(11, 'Dahlia 303', 'Kelas 2', 300000),
(12, 'Dahlia 304', 'Kelas 2', 300000),
(13, 'Kenanga 401', 'Kelas 3', 150000),
(14, 'Kenanga 402', 'Kelas 3', 150000),
(15, 'Kenanga 403', 'Kelas 3', 150000),
(16, 'Kenanga 404', 'Kelas 3', 150000);

INSERT INTO `pasien` (`id`, `no_rm`, `nama`, `jenis_kelamin`, `tgl_lahir`, `alamat`, `telepon`, `gol_darah`, `penjamin`, `alergi`, `riwayat_penyakit`) VALUES
(1, 'RM-000001', 'Siti Aminah', 'P', '1978-03-14', 'Jl. Merdeka No. 12, Malang', '081234560001', 'O', 'BPJS', 'Tidak ada alergi obat', 'Hipertensi sejak 2019, kontrol rutin'),
(2, 'RM-000002', 'Budi Santoso', 'L', '1965-11-02', 'Jl. Pahlawan No. 45, Sidoarjo', '081234560002', 'A', 'BPJS', 'Alergi penisilin (ruam)', 'Hipertensi dan dislipidemia sejak 2015'),
(3, 'RM-000003', 'Dewi Lestari', 'P', '1992-07-21', 'Jl. Mawar No. 3, Surabaya', '081234560003', 'B', 'Asuransi', 'Tidak ada alergi', 'Riwayat seksio sesarea tahun 2020'),
(4, 'RM-000004', 'Agus Wijaya', 'L', '1984-01-30', 'Jl. Diponegoro No. 88, Gresik', '081234560004', 'AB', 'Umum', 'Alergi seafood', 'Tidak ada riwayat penyakit kronis'),
(5, 'RM-000005', 'Rina Marlina', 'P', '2016-05-09', 'Jl. Kenanga No. 7, Mojokerto', '081234560005', 'A', 'BPJS', 'Tidak ada alergi', 'Imunisasi dasar lengkap'),
(6, 'RM-000006', 'Hadi Kusuma', 'L', '1958-09-17', 'Jl. Veteran No. 21, Kediri', '081234560006', 'O', 'BPJS', 'Alergi sulfa', 'Diabetes melitus tipe 2 sejak 2012'),
(7, 'RM-000007', 'Nur Aini', 'P', '1999-12-05', 'Jl. Anggrek No. 19, Surabaya', '081234560007', 'B', 'Umum', 'Tidak ada alergi', 'Tidak ada riwayat penyakit kronis'),
(8, 'RM-000008', 'Fajar Ramadhan', 'L', '1990-04-25', 'Jl. Sudirman No. 60, Pasuruan', '081234560008', 'O', 'Asuransi', NULL, NULL),
(9, 'RM-000009', 'Lia Permata', 'P', '1987-08-11', 'Jl. Cendana No. 5, Jombang', '081234560009', 'A', 'BPJS', 'Alergi amoksisilin (gatal)', 'Asma ringan saat kecil'),
(10, 'RM-000010', 'Joko Susilo', 'L', '1952-02-03', 'Jl. Gajah Mada No. 33, Madiun', '081234560010', 'AB', 'BPJS', 'Tidak ada alergi', 'Riwayat merokok 30 tahun, hipertensi'),
(11, 'RM-000011', 'Sri Wahyuni', 'P', '1971-06-28', 'Jl. Melati No. 14, Blitar', '081234560011', 'O', 'Umum', 'Alergi debu', 'Asma sejak remaja'),
(12, 'RM-000012', 'Bayu Pratama', 'L', '2003-10-19', 'Jl. Kartini No. 9, Surabaya', '081234560012', 'B', 'Umum', NULL, NULL),
(13, 'RM-000013', 'Eka Putri', 'P', '1995-03-02', 'Jl. Flamboyan No. 27, Sidoarjo', '081234560013', 'A', 'Asuransi', 'Alergi ibuprofen (sesak)', 'Gastritis kronis'),
(14, 'RM-000014', 'Rudi Hartanto', 'L', '1969-05-15', 'Jl. Pemuda No. 71, Probolinggo', '081234560014', 'O', 'BPJS', 'Tidak ada alergi', 'Hipertensi sejak 2018'),
(15, 'RM-000015', 'Ahmad Fauzi', 'L', '1975-08-08', 'Jl. Ahmad Yani No. 102, Surabaya', '081234560015', 'O', 'BPJS', 'Tidak ada alergi', 'Hipertensi tidak terkontrol, dislipidemia'),
(16, 'RM-000016', 'Putri Rahmawati', 'P', '1998-02-17', 'Jl. Teuku Umar No. 8, Malang', '081234560016', 'A', 'BPJS', NULL, NULL),
(17, 'RM-000017', 'Wahyu Nugroho', 'L', '1960-12-01', 'Jl. Hayam Wuruk No. 56, Kediri', '081234560017', 'B', 'BPJS', 'Tidak ada alergi', 'Hepatitis B kronis sejak 2010'),
(18, 'RM-000018', 'Indah Sulistyowati', 'P', '1988-09-23', 'Jl. Sumatra No. 40, Surabaya', '081234560018', 'O', 'Asuransi', NULL, NULL),
(19, 'RM-000019', 'Dimas Aditya', 'L', '2019-04-12', 'Jl. Kalimantan No. 15, Sidoarjo', '081234560019', 'A', 'BPJS', 'Alergi telur', 'Riwayat kejang demam usia 2 tahun, imunisasi lengkap'),
(20, 'RM-000020', 'Kartini Handayani', 'P', '1949-11-30', 'Jl. Panglima Sudirman No. 3, Tuban', '081234560020', 'AB', 'BPJS', 'Alergi kodein', 'PPOK, mantan perokok berat, hipertensi'),
(21, 'RM-000021', 'Yoga Pratama', 'L', '2001-07-04', 'Jl. Raya Darmo No. 77, Surabaya', '081234560021', 'B', 'Umum', NULL, NULL),
(22, 'RM-000022', 'Ayu Kusumawati', 'P', '1993-01-27', 'Jl. Imam Bonjol No. 11, Malang', '081234560022', 'O', 'Asuransi', 'Tidak ada alergi', 'Kehamilan pertama, ANC rutin di bidan'),
(23, 'RM-000023', 'Slamet Riyadi', 'L', '1955-03-19', 'Jl. Brawijaya No. 25, Lamongan', '081234560023', 'A', 'BPJS', 'Tidak ada alergi', 'Diabetes melitus tipe 2, hipertensi'),
(24, 'RM-000024', 'Nabila Azzahra', 'P', '2021-10-02', 'Jl. Mangga No. 6, Gresik', '081234560024', 'O', 'BPJS', 'Tidak ada alergi', 'Imunisasi dasar lengkap, BBLR saat lahir'),
(25, 'RM-000025', 'Hendro Saputro', 'L', '1980-06-14', 'Jl. Basuki Rahmat No. 90, Surabaya', '081234560025', 'B', 'Asuransi', 'Alergi metamizol', 'Obesitas, dislipidemia'),
(26, 'RM-000026', 'Ratih Purwasih', 'P', '1983-12-09', 'Jl. Jaksa Agung Suprapto No. 18, Malang', '081234560026', 'A', 'Umum', NULL, NULL),
(27, 'RM-000027', 'Arif Setiawan', 'L', '1972-05-22', 'Jl. Ngagel Jaya No. 31, Surabaya', '081234560027', 'O', 'BPJS', 'Tidak ada alergi', 'Kontak serumah dengan penderita TB'),
(28, 'RM-000028', 'Mega Safitri', 'P', '1996-08-30', 'Jl. Rungkut Asri No. 12, Surabaya', '081234560028', 'B', 'BPJS', 'Alergi kacang', 'Tidak ada riwayat penyakit kronis'),
(29, 'RM-000029', 'Bambang Irawan', 'L', '1963-02-11', 'Jl. Wahidin No. 47, Pasuruan', '081234560029', 'AB', 'BPJS', 'Alergi kontras iodin', 'Penyakit ginjal kronik, hemodialisis 2x seminggu sejak 2023'),
(30, 'RM-000030', 'Citra Anggraini', 'P', '1990-11-05', 'Jl. Kusuma Bangsa No. 9, Mojokerto', '081234560030', 'A', 'Asuransi', 'Tidak ada alergi', 'Riwayat batu ginjal tahun 2022');

INSERT INTO `user` (`id`, `username`, `password_hash`, `nama`, `role`) VALUES
(1, 'admin', 'scrypt:32768:8:1$3iGEBtI0hmDx63H3$f4696e00f96ae31bfeda6f4460e285cf75b7e2aad0546c04271690e87e73cf741352112e9bfd8a49cd5f4365fb547f5dbadd70ef100ee3689822c35586a7cf00', 'Administrator RS', 'admin'),
(2, 'dokter', 'scrypt:32768:8:1$JpBTBAnDQ0fiNUg8$931858f953e6111a34c9ac85e09fa618ce4c16a928e2456a5fdde7650a0081d68c3bd8b3ffae3334ab40501d7616c34c19286f75d99ebfb8469315a2f58e9e06', 'dr. Andi Prasetyo, Sp.PD', 'dokter'),
(3, 'perawat', 'scrypt:32768:8:1$Ujd8v0NoI8WcO1J6$eb7888becc3c9314b2757c7b68906e3c20c1412611a6ac8fefccfaed6f78691835aa971b7b08b71fd957bca0d8e935b928ed365c7e4a4f972e2ff6b282cc3f0d', 'Ns. Lestari', 'perawat');

INSERT INTO `bed` (`id`, `kamar_id`, `nomor`) VALUES
(1, 1, 1),
(2, 2, 1),
(3, 3, 1),
(4, 4, 1),
(5, 5, 1),
(6, 5, 2),
(7, 6, 1),
(8, 6, 2),
(9, 7, 1),
(10, 7, 2),
(11, 8, 1),
(12, 8, 2),
(13, 9, 1),
(14, 9, 2),
(15, 9, 3),
(16, 10, 1),
(17, 10, 2),
(18, 10, 3),
(19, 11, 1),
(20, 11, 2),
(21, 11, 3),
(22, 12, 1),
(23, 12, 2),
(24, 12, 3),
(25, 13, 1),
(26, 13, 2),
(27, 13, 3),
(28, 13, 4),
(29, 14, 1),
(30, 14, 2),
(31, 14, 3),
(32, 14, 4),
(33, 15, 1),
(34, 15, 2),
(35, 15, 3),
(36, 15, 4),
(37, 16, 1),
(38, 16, 2),
(39, 16, 3),
(40, 16, 4);

INSERT INTO `rawat_inap` (`id`, `no_rawat`, `pasien_id`, `dokter_id`, `tgl_masuk`, `tgl_keluar`, `diagnosa_awal`, `status`, `cara_pulang`, `ringkasan_pulang`, `total_biaya`) VALUES
(1, 'RI-20261204-001', 1, 1, '2026-12-04 09:20:00', NULL, 'Demam berdarah dengue (DBD) grade II', 'dirawat', NULL, NULL, NULL),
(2, 'RI-20261202-002', 2, 5, '2026-12-02 09:20:00', NULL, 'Gagal jantung kongestif NYHA III', 'dirawat', NULL, NULL, NULL),
(3, 'RI-20261206-003', 3, 4, '2026-12-06 09:20:00', NULL, 'Pasca persalinan seksio sesarea', 'dirawat', NULL, NULL, NULL),
(4, 'RI-20261205-004', 4, 18, '2026-12-05 09:20:00', NULL, 'Fraktur tibia dekstra, pasca ORIF', 'dirawat', NULL, NULL, NULL),
(5, 'RI-20261205-005', 5, 2, '2026-12-05 09:20:00', NULL, 'Gastroenteritis akut dengan dehidrasi sedang', 'dirawat', NULL, NULL, NULL),
(6, 'RI-20261201-006', 6, 6, '2026-12-01 09:20:00', NULL, 'Diabetes melitus tipe 2 dengan hiperglikemia', 'dirawat', NULL, NULL, NULL),
(7, 'RI-20261206-007', 7, 1, '2026-12-06 09:20:00', NULL, 'Demam tifoid', 'dirawat', NULL, NULL, NULL),
(8, 'RI-20261203-010', 10, 13, '2026-12-03 09:20:00', NULL, 'Infark miokard akut (STEMI anterior)', 'dirawat', NULL, NULL, NULL),
(9, 'RI-20261204-015', 15, 14, '2026-12-04 09:20:00', NULL, 'Stroke iskemik akut, hemiparesis kanan', 'dirawat', NULL, NULL, NULL),
(10, 'RI-20261130-017', 17, 7, '2026-11-30 09:20:00', NULL, 'Sirosis hati dengan asites', 'dirawat', NULL, NULL, NULL),
(11, 'RI-20261203-020', 20, 16, '2026-12-03 09:20:00', NULL, 'PPOK eksaserbasi akut', 'dirawat', NULL, NULL, NULL),
(12, 'RI-20261205-019', 19, 8, '2026-12-05 09:20:00', NULL, 'Kejang demam sederhana', 'dirawat', NULL, NULL, NULL),
(13, 'RI-20261206-024', 24, 9, '2026-12-06 09:20:00', NULL, 'Bronkopneumonia', 'dirawat', NULL, NULL, NULL),
(14, 'RI-20261205-023', 23, 20, '2026-12-05 09:20:00', NULL, 'Benign prostatic hyperplasia, pasca TURP', 'dirawat', NULL, NULL, NULL),
(15, 'RI-20261205-022', 22, 11, '2026-12-05 09:20:00', NULL, 'Preeklampsia berat, hamil 36 minggu', 'dirawat', NULL, NULL, NULL),
(16, 'RI-20261206-025', 25, 10, '2026-12-06 09:20:00', NULL, 'Kolelitiasis simptomatik', 'dirawat', NULL, NULL, NULL),
(17, 'RI-20261205-021', 21, 24, '2026-12-05 09:20:00', NULL, 'Cedera kepala sedang pasca kecelakaan lalu lintas', 'dirawat', NULL, NULL, NULL),
(18, 'RI-20261202-027', 27, 17, '2026-12-02 09:20:00', NULL, 'Tuberkulosis paru kasus baru', 'dirawat', NULL, NULL, NULL),
(19, 'RI-20261204-029', 29, 6, '2026-12-04 09:20:00', NULL, 'Penyakit ginjal kronik stadium 5', 'dirawat', NULL, NULL, NULL),
(20, 'RI-20261205-028', 28, 22, '2026-12-05 09:20:00', NULL, 'Selulitis tungkai kiri', 'dirawat', NULL, NULL, NULL),
(21, 'RI-20261128-008', 8, 3, '2026-11-28 09:20:00', '2026-12-02 12:20:00', 'Apendisitis akut, pasca apendektomi', 'pulang', 'Sembuh', 'Kondisi stabil, kontrol rawat jalan 1 minggu.', 1200000),
(22, 'RI-20261125-009', 9, 16, '2026-11-25 09:20:00', '2026-11-30 12:20:00', 'Pneumonia komunitas', 'pulang', 'Sembuh', 'Kondisi stabil, kontrol rawat jalan 1 minggu.', 750000),
(23, 'RI-20261122-011', 11, 17, '2026-11-22 09:20:00', '2026-11-25 12:20:00', 'Asma eksaserbasi akut sedang', 'pulang', 'Membaik', 'Kondisi stabil, kontrol rawat jalan 1 minggu.', 1500000),
(24, 'RI-20261117-013', 13, 12, '2026-11-17 09:20:00', '2026-11-19 12:20:00', 'Persalinan spontan pervaginam', 'pulang', 'Sembuh', 'Kondisi stabil, kontrol rawat jalan 1 minggu.', 600000),
(25, 'RI-20261112-026', 26, 10, '2026-11-12 09:20:00', '2026-11-15 12:20:00', 'Hernia inguinalis lateralis dekstra, pasca herniorafi', 'pulang', 'Sembuh', 'Kondisi stabil, kontrol rawat jalan 1 minggu.', 1500000),
(26, 'RI-20261119-030', 30, 21, '2026-11-19 09:20:00', '2026-11-22 12:20:00', 'Batu ginjal kiri, pasca ureteroskopi', 'pulang', 'Membaik', 'Kondisi stabil, kontrol rawat jalan 1 minggu.', 900000);

INSERT INTO `catatan` (`id`, `rawat_id`, `waktu`, `penulis_id`, `suhu`, `tekanan_darah`, `nadi`, `keluhan`, `instruksi`) VALUES
(1, 1, '2026-12-04 14:20:00', 3, 38.6, '110/70', 96, 'Mual dan lemas', 'Lanjutkan infus dan obat sesuai advis'),
(2, 1, '2026-12-05 14:20:00', 2, 38.0, '120/80', 90, 'Nyeri berkurang, nafsu makan membaik', 'Diet lunak, pantau cairan masuk dan keluar'),
(3, 1, '2026-12-06 14:20:00', 3, 37.4, '130/85', 84, 'Keluhan membaik, mulai mobilisasi', 'Evaluasi ulang saat visite besok pagi'),
(4, 2, '2026-12-02 14:20:00', 3, 36.7, '150/90', 104, 'Mual dan lemas', 'Lanjutkan infus dan obat sesuai advis'),
(5, 2, '2026-12-03 14:20:00', 2, 36.5, '120/80', 98, 'Nyeri berkurang, nafsu makan membaik', 'Diet lunak, pantau cairan masuk dan keluar'),
(6, 2, '2026-12-04 14:20:00', 3, 36.5, '130/85', 92, 'Keluhan membaik, mulai mobilisasi', 'Evaluasi ulang saat visite besok pagi'),
(7, 3, '2026-12-06 14:20:00', 3, 36.9, '120/80', 88, 'Mual dan lemas', 'Lanjutkan infus dan obat sesuai advis'),
(8, 4, '2026-12-05 14:20:00', 3, 37.2, '125/80', 90, 'Mual dan lemas', 'Lanjutkan infus dan obat sesuai advis'),
(9, 4, '2026-12-06 14:20:00', 2, 36.6, '120/80', 84, 'Nyeri berkurang, nafsu makan membaik', 'Diet lunak, pantau cairan masuk dan keluar'),
(10, 5, '2026-12-05 14:20:00', 3, 37.9, '100/60', 118, 'Mual dan lemas', 'Lanjutkan infus dan obat sesuai advis'),
(11, 5, '2026-12-06 14:20:00', 2, 37.3, '120/80', 112, 'Nyeri berkurang, nafsu makan membaik', 'Diet lunak, pantau cairan masuk dan keluar'),
(12, 6, '2026-12-01 14:20:00', 3, 36.8, '140/90', 92, 'Mual dan lemas', 'Lanjutkan infus dan obat sesuai advis'),
(13, 6, '2026-12-02 14:20:00', 2, 36.5, '120/80', 86, 'Nyeri berkurang, nafsu makan membaik', 'Diet lunak, pantau cairan masuk dan keluar'),
(14, 6, '2026-12-03 14:20:00', 3, 36.5, '130/85', 80, 'Keluhan membaik, mulai mobilisasi', 'Evaluasi ulang saat visite besok pagi'),
(15, 7, '2026-12-06 14:20:00', 3, 38.9, '110/70', 84, 'Mual dan lemas', 'Lanjutkan infus dan obat sesuai advis'),
(16, 8, '2026-12-03 14:20:00', 3, 36.6, '140/85', 98, 'Mual dan lemas', 'Lanjutkan infus dan obat sesuai advis'),
(17, 8, '2026-12-04 14:20:00', 2, 36.5, '120/80', 92, 'Nyeri berkurang, nafsu makan membaik', 'Diet lunak, pantau cairan masuk dan keluar'),
(18, 8, '2026-12-05 14:20:00', 3, 36.5, '130/85', 86, 'Keluhan membaik, mulai mobilisasi', 'Evaluasi ulang saat visite besok pagi'),
(19, 9, '2026-12-04 14:20:00', 3, 36.8, '170/100', 86, 'Mual dan lemas', 'Lanjutkan infus dan obat sesuai advis'),
(20, 9, '2026-12-05 14:20:00', 2, 36.5, '120/80', 80, 'Nyeri berkurang, nafsu makan membaik', 'Diet lunak, pantau cairan masuk dan keluar'),
(21, 9, '2026-12-06 14:20:00', 3, 36.5, '130/85', 80, 'Keluhan membaik, mulai mobilisasi', 'Evaluasi ulang saat visite besok pagi'),
(22, 10, '2026-11-30 14:20:00', 3, 36.7, '100/70', 88, 'Mual dan lemas', 'Lanjutkan infus dan obat sesuai advis'),
(23, 10, '2026-12-01 14:20:00', 2, 36.5, '120/80', 82, 'Nyeri berkurang, nafsu makan membaik', 'Diet lunak, pantau cairan masuk dan keluar'),
(24, 10, '2026-12-02 14:20:00', 3, 36.5, '130/85', 80, 'Keluhan membaik, mulai mobilisasi', 'Evaluasi ulang saat visite besok pagi'),
(25, 11, '2026-12-03 14:20:00', 3, 37.4, '140/80', 102, 'Mual dan lemas', 'Lanjutkan infus dan obat sesuai advis'),
(26, 11, '2026-12-04 14:20:00', 2, 36.8, '120/80', 96, 'Nyeri berkurang, nafsu makan membaik', 'Diet lunak, pantau cairan masuk dan keluar'),
(27, 11, '2026-12-05 14:20:00', 3, 36.5, '130/85', 90, 'Keluhan membaik, mulai mobilisasi', 'Evaluasi ulang saat visite besok pagi'),
(28, 12, '2026-12-05 14:20:00', 3, 38.7, '90/60', 120, 'Mual dan lemas', 'Lanjutkan infus dan obat sesuai advis'),
(29, 12, '2026-12-06 14:20:00', 2, 38.1, '120/80', 114, 'Nyeri berkurang, nafsu makan membaik', 'Diet lunak, pantau cairan masuk dan keluar'),
(30, 13, '2026-12-06 14:20:00', 3, 38.3, '90/60', 132, 'Mual dan lemas', 'Lanjutkan infus dan obat sesuai advis'),
(31, 14, '2026-12-05 14:20:00', 3, 36.9, '135/85', 82, 'Mual dan lemas', 'Lanjutkan infus dan obat sesuai advis'),
(32, 14, '2026-12-06 14:20:00', 2, 36.5, '120/80', 80, 'Nyeri berkurang, nafsu makan membaik', 'Diet lunak, pantau cairan masuk dan keluar'),
(33, 15, '2026-12-05 14:20:00', 3, 36.8, '165/110', 96, 'Mual dan lemas', 'Lanjutkan infus dan obat sesuai advis'),
(34, 15, '2026-12-06 14:20:00', 2, 36.5, '120/80', 90, 'Nyeri berkurang, nafsu makan membaik', 'Diet lunak, pantau cairan masuk dan keluar'),
(35, 16, '2026-12-06 14:20:00', 3, 37.3, '130/80', 90, 'Mual dan lemas', 'Lanjutkan infus dan obat sesuai advis'),
(36, 17, '2026-12-05 14:20:00', 3, 37.0, '120/80', 80, 'Mual dan lemas', 'Lanjutkan infus dan obat sesuai advis'),
(37, 17, '2026-12-06 14:20:00', 2, 36.5, '120/80', 80, 'Nyeri berkurang, nafsu makan membaik', 'Diet lunak, pantau cairan masuk dan keluar'),
(38, 18, '2026-12-02 14:20:00', 3, 37.8, '120/80', 94, 'Mual dan lemas', 'Lanjutkan infus dan obat sesuai advis'),
(39, 18, '2026-12-03 14:20:00', 2, 37.2, '120/80', 88, 'Nyeri berkurang, nafsu makan membaik', 'Diet lunak, pantau cairan masuk dan keluar'),
(40, 18, '2026-12-04 14:20:00', 3, 36.6, '130/85', 82, 'Keluhan membaik, mulai mobilisasi', 'Evaluasi ulang saat visite besok pagi'),
(41, 19, '2026-12-04 14:20:00', 3, 36.6, '160/95', 88, 'Mual dan lemas', 'Lanjutkan infus dan obat sesuai advis'),
(42, 19, '2026-12-05 14:20:00', 2, 36.5, '120/80', 82, 'Nyeri berkurang, nafsu makan membaik', 'Diet lunak, pantau cairan masuk dan keluar'),
(43, 19, '2026-12-06 14:20:00', 3, 36.5, '130/85', 80, 'Keluhan membaik, mulai mobilisasi', 'Evaluasi ulang saat visite besok pagi'),
(44, 20, '2026-12-05 14:20:00', 3, 38.1, '120/70', 92, 'Mual dan lemas', 'Lanjutkan infus dan obat sesuai advis'),
(45, 20, '2026-12-06 14:20:00', 2, 37.5, '120/80', 86, 'Nyeri berkurang, nafsu makan membaik', 'Diet lunak, pantau cairan masuk dan keluar'),
(46, 21, '2026-11-28 14:20:00', 3, 37.9, '120/80', 92, 'Mual dan lemas', 'Lanjutkan infus dan obat sesuai advis'),
(47, 21, '2026-11-29 14:20:00', 2, 37.3, '120/80', 86, 'Nyeri berkurang, nafsu makan membaik', 'Diet lunak, pantau cairan masuk dan keluar'),
(48, 22, '2026-11-25 14:20:00', 3, 38.8, '110/70', 104, 'Mual dan lemas', 'Lanjutkan infus dan obat sesuai advis'),
(49, 22, '2026-11-26 14:20:00', 2, 38.2, '120/80', 98, 'Nyeri berkurang, nafsu makan membaik', 'Diet lunak, pantau cairan masuk dan keluar'),
(50, 23, '2026-11-22 14:20:00', 3, 36.9, '130/80', 108, 'Mual dan lemas', 'Lanjutkan infus dan obat sesuai advis'),
(51, 23, '2026-11-23 14:20:00', 2, 36.5, '120/80', 102, 'Nyeri berkurang, nafsu makan membaik', 'Diet lunak, pantau cairan masuk dan keluar'),
(52, 24, '2026-11-17 14:20:00', 3, 36.8, '120/80', 86, 'Mual dan lemas', 'Lanjutkan infus dan obat sesuai advis'),
(53, 24, '2026-11-18 14:20:00', 2, 36.5, '120/80', 80, 'Nyeri berkurang, nafsu makan membaik', 'Diet lunak, pantau cairan masuk dan keluar'),
(54, 25, '2026-11-12 14:20:00', 3, 36.7, '125/80', 80, 'Mual dan lemas', 'Lanjutkan infus dan obat sesuai advis'),
(55, 25, '2026-11-13 14:20:00', 2, 36.5, '120/80', 80, 'Nyeri berkurang, nafsu makan membaik', 'Diet lunak, pantau cairan masuk dan keluar'),
(56, 26, '2026-11-19 14:20:00', 3, 36.8, '130/80', 84, 'Mual dan lemas', 'Lanjutkan infus dan obat sesuai advis'),
(57, 26, '2026-11-20 14:20:00', 2, 36.5, '120/80', 80, 'Nyeri berkurang, nafsu makan membaik', 'Diet lunak, pantau cairan masuk dan keluar');

INSERT INTO `riwayat_bed` (`id`, `rawat_id`, `bed_id`, `mulai`, `selesai`, `tarif`) VALUES
(1, 1, 13, '2026-12-04 09:20:00', NULL, 300000),
(2, 2, 5, '2026-12-02 09:20:00', NULL, 500000),
(3, 3, 1, '2026-12-06 09:20:00', NULL, 900000),
(4, 4, 16, '2026-12-05 09:20:00', NULL, 300000),
(5, 5, 25, '2026-12-05 09:20:00', NULL, 150000),
(6, 6, 6, '2026-12-01 09:20:00', NULL, 500000),
(7, 7, 19, '2026-12-06 09:20:00', NULL, 300000),
(8, 8, 2, '2026-12-03 09:20:00', NULL, 900000),
(9, 9, 7, '2026-12-04 09:20:00', NULL, 500000),
(10, 10, 29, '2026-11-30 09:20:00', NULL, 150000),
(11, 11, 9, '2026-12-03 09:20:00', NULL, 500000),
(12, 12, 26, '2026-12-05 09:20:00', NULL, 150000),
(13, 13, 27, '2026-12-06 09:20:00', NULL, 150000),
(14, 14, 22, '2026-12-05 09:20:00', NULL, 300000),
(15, 15, 3, '2026-12-05 09:20:00', NULL, 900000),
(16, 16, 11, '2026-12-06 09:20:00', NULL, 500000),
(17, 17, 4, '2026-12-05 09:20:00', NULL, 900000),
(18, 18, 33, '2026-12-02 09:20:00', NULL, 150000),
(19, 19, 34, '2026-12-04 09:20:00', NULL, 150000),
(20, 20, 17, '2026-12-05 09:20:00', NULL, 300000),
(21, 21, 14, '2026-11-28 09:20:00', '2026-12-02 12:20:00', 300000),
(22, 22, 37, '2026-11-25 09:20:00', '2026-11-30 12:20:00', 150000),
(23, 23, 8, '2026-11-22 09:20:00', '2026-11-25 12:20:00', 500000),
(24, 24, 20, '2026-11-17 09:20:00', '2026-11-19 12:20:00', 300000),
(25, 25, 10, '2026-11-12 09:20:00', '2026-11-15 12:20:00', 500000),
(26, 26, 23, '2026-11-19 09:20:00', '2026-11-22 12:20:00', 300000);

INSERT INTO `rme` (`id`, `pasien_id`, `rawat_id`, `dokter_id`, `penulis_id`, `waktu`, `jenis`, `keluhan`, `tekanan_darah`, `nadi`, `suhu`, `respirasi`, `spo2`, `berat_badan`, `tinggi_badan`, `pemeriksaan`, `kode_icd`, `diagnosa`, `rencana`, `tindakan`, `resep`) VALUES
(1, 1, 1, 1, 2, '2026-12-04 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Demam berdarah dengue (DBD) grade II.', '110/70', 96, 38.6, 20, 98, 55.0, 155.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'A91', 'Demam berdarah dengue (DBD) grade II', 'Rawat inap, pantau trombosit dan hematokrit tiap 12 jam', 'Pemasangan infus, cek darah lengkap serial', 'Infus RL 500 ml/8 jam; Paracetamol 500 mg 3x1'),
(2, 2, 2, 5, 2, '2026-12-02 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Gagal jantung kongestif NYHA III.', '150/90', 104, 36.7, 24, 93, 56.0, 156.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'I50.0', 'Gagal jantung kongestif NYHA III', 'Batasi cairan 1,5 L/hari, monitor balans cairan dan EKG', 'Pemasangan oksigen nasal 3 L/menit, EKG, foto toraks', 'Furosemid 40 mg IV 2x1; Captopril 12,5 mg 2x1; Spironolakton 25 mg 1x1'),
(3, 3, 3, 4, 2, '2026-12-06 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Pasca persalinan seksio sesarea.', '120/80', 88, 36.9, 18, 99, 57.0, 157.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'O82', 'Pasca persalinan seksio sesarea', 'Mobilisasi dini, rawat luka operasi, edukasi menyusui', 'Seksio sesarea, perawatan luka', 'Asam mefenamat 500 mg 3x1; Cefadroxil 500 mg 2x1'),
(4, 4, 4, 18, 2, '2026-12-05 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Fraktur tibia dekstra, pasca ORIF.', '125/80', 90, 37.2, 18, 98, 58.0, 158.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'S82.2', 'Fraktur tibia dekstra, pasca ORIF', 'Imobilisasi, kontrol nyeri, fisioterapi bertahap', 'Open reduction internal fixation (ORIF)', 'Ketorolac 30 mg IV 3x1; Ceftriaxone 1 g IV 2x1'),
(5, 5, 5, 2, 2, '2026-12-05 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Gastroenteritis akut dengan dehidrasi sedang.', '100/60', 118, 37.9, 26, 98, 18.0, 99.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'A09', 'Gastroenteritis akut dengan dehidrasi sedang', 'Rehidrasi, diet lunak, pantau frekuensi diare', 'Pemasangan infus, cek elektrolit', 'Zinc 20 mg 1x1; Oralit setiap diare; Infus KaEN 3B'),
(6, 6, 6, 6, 2, '2026-12-01 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Diabetes melitus tipe 2 dengan hiperglikemia.', '140/90', 92, 36.8, 20, 97, 60.0, 160.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'E11.9', 'Diabetes melitus tipe 2 dengan hiperglikemia', 'Atur diet DM 1700 kkal, koreksi gula darah, edukasi', 'Cek gula darah 4x sehari', 'Insulin aspart sesuai skala; Insulin glargine 10 IU malam'),
(7, 7, 7, 1, 2, '2026-12-06 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Demam tifoid.', '110/70', 84, 38.9, 20, 98, 61.0, 161.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'A01.0', 'Demam tifoid', 'Tirah baring, diet lunak, observasi demam', 'Pemasangan infus, tes Widal dan Tubex', 'Ceftriaxone 2 g IV 1x1; Paracetamol 500 mg 3x1'),
(8, 10, 8, 13, 2, '2026-12-03 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Infark miokard akut (STEMI anterior).', '140/85', 98, 36.6, 22, 95, 64.0, 164.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'I21.9', 'Infark miokard akut (STEMI anterior)', 'Monitor EKG kontinu, rencana angiografi koroner', 'EKG 12 lead serial, cek troponin', 'Aspirin 80 mg 1x1; Clopidogrel 75 mg 1x1; Atorvastatin 40 mg 1x1'),
(9, 15, 9, 14, 2, '2026-12-04 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Stroke iskemik akut, hemiparesis kanan.', '170/100', 86, 36.8, 20, 96, 69.0, 169.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'I63.9', 'Stroke iskemik akut, hemiparesis kanan', 'Posisi kepala 30 derajat, fisioterapi, cegah aspirasi', 'CT scan kepala tanpa kontras', 'Aspirin 160 mg 1x1; Citicoline 500 mg IV 2x1; Amlodipin 10 mg 1x1'),
(10, 17, 10, 7, 2, '2026-11-30 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Sirosis hati dengan asites.', '100/70', 88, 36.7, 20, 97, 71.0, 156.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'K74.6', 'Sirosis hati dengan asites', 'Diet rendah garam, pantau lingkar perut dan berat badan harian', 'Parasentesis diagnostik, USG abdomen', 'Spironolakton 100 mg 1x1; Propranolol 10 mg 2x1; Laktulosa sirup 3x15 ml'),
(11, 20, 11, 16, 2, '2026-12-03 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: PPOK eksaserbasi akut.', '140/80', 102, 37.4, 26, 90, 74.0, 159.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'J44.1', 'PPOK eksaserbasi akut', 'Oksigen target SpO2 88-92%, nebulisasi, fisioterapi dada', 'Nebulisasi, analisa gas darah', 'Nebulisasi salbutamol-ipratropium 3x1; Metilprednisolon 62,5 mg IV 1x1'),
(12, 19, 12, 8, 2, '2026-12-05 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Kejang demam sederhana.', '90/60', 120, 38.7, 28, 98, 17.0, 103.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'R56.0', 'Kejang demam sederhana', 'Observasi kejang, kompres hangat, edukasi orang tua', 'Pemasangan infus, cek darah lengkap', 'Paracetamol sirup 160 mg 4x1; Diazepam rektal 5 mg bila kejang'),
(13, 24, 13, 9, 2, '2026-12-06 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Bronkopneumonia.', '90/60', 132, 38.3, 40, 94, 17.0, 98.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'J18.0', 'Bronkopneumonia', 'Oksigen bila sesak, nebulisasi, pantau tanda distres napas', 'Foto toraks, nebulisasi', 'Ampisilin 200 mg IV 4x1; Gentamisin 20 mg IV 1x1; Nebulisasi NaCl 3%'),
(14, 23, 14, 20, 2, '2026-12-05 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Benign prostatic hyperplasia, pasca TURP.', '135/85', 82, 36.9, 18, 98, 57.0, 162.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'N40', 'Benign prostatic hyperplasia, pasca TURP', 'Irigasi kateter kontinu, pantau warna urin', 'Transurethral resection of the prostate (TURP)', 'Ceftriaxone 1 g IV 2x1; Tamsulosin 0,4 mg 1x1'),
(15, 22, 15, 11, 2, '2026-12-05 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Preeklampsia berat, hamil 36 minggu.', '165/110', 96, 36.8, 20, 98, 56.0, 161.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'O14.1', 'Preeklampsia berat, hamil 36 minggu', 'Pantau tekanan darah tiap jam, terminasi kehamilan bila memburuk', 'CTG, cek protein urin', 'MgSO4 sesuai protokol; Nifedipin 10 mg 3x1'),
(16, 25, 16, 10, 2, '2026-12-06 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Kolelitiasis simptomatik.', '130/80', 90, 37.3, 20, 98, 59.0, 164.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'K80.2', 'Kolelitiasis simptomatik', 'Puasa pra operasi, rencana kolesistektomi laparoskopi', 'USG abdomen, konsul anestesi', 'Ketorolac 30 mg IV 3x1; Ceftriaxone 1 g IV 1x1'),
(17, 21, 17, 24, 2, '2026-12-05 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Cedera kepala sedang pasca kecelakaan lalu lintas.', '120/80', 76, 37.0, 18, 98, 55.0, 160.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'S06.0', 'Cedera kepala sedang pasca kecelakaan lalu lintas', 'Observasi GCS tiap jam, posisi kepala 30 derajat', 'CT scan kepala, jahit luka robek', 'Ceftriaxone 1 g IV 2x1; Ranitidin 50 mg IV 2x1; Paracetamol 1 g IV 3x1'),
(18, 27, 18, 17, 2, '2026-12-02 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Tuberkulosis paru kasus baru.', '120/80', 94, 37.8, 22, 95, 61.0, 166.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'A15.0', 'Tuberkulosis paru kasus baru', 'Mulai OAT kategori 1, edukasi etika batuk, isolasi', 'Tes cepat molekuler (TCM) sputum, foto toraks', 'OAT FDC 4 tablet 1x1; Vitamin B6 10 mg 1x1'),
(19, 29, 19, 6, 2, '2026-12-04 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Penyakit ginjal kronik stadium 5.', '160/95', 88, 36.6, 22, 96, 63.0, 168.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'N18.5', 'Penyakit ginjal kronik stadium 5', 'Hemodialisis terjadwal, batasi cairan dan kalium', 'Hemodialisis', 'Asam folat 1 mg 1x1; CaCO3 500 mg 3x1; Eritropoietin 3000 IU 2x/minggu'),
(20, 28, 20, 22, 2, '2026-12-05 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Selulitis tungkai kiri.', '120/70', 92, 38.1, 20, 98, 62.0, 167.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'L03.1', 'Selulitis tungkai kiri', 'Elevasi tungkai, tandai batas kemerahan, kompres', 'Perawatan luka, cek darah lengkap', 'Cefazolin 1 g IV 3x1; Paracetamol 500 mg 3x1'),
(21, 8, 21, 3, 2, '2026-11-28 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Apendisitis akut, pasca apendektomi.', '120/80', 92, 37.9, 20, 98, 62.0, 162.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'K35.8', 'Apendisitis akut, pasca apendektomi', 'Pasca apendektomi, mobilisasi dan diet bertahap', 'Apendektomi', 'Ceftriaxone 1 g IV 2x1; Ketorolac 30 mg IV 3x1'),
(22, 9, 22, 16, 2, '2026-11-25 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Pneumonia komunitas.', '110/70', 104, 38.8, 26, 93, 63.0, 163.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'J18.9', 'Pneumonia komunitas', 'Oksigen bila SpO2 < 94%, antibiotik sesuai pedoman', 'Foto toraks, kultur sputum', 'Levofloksasin 750 mg 1x1; Ambroksol 30 mg 3x1'),
(23, 11, 23, 17, 2, '2026-11-22 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Asma eksaserbasi akut sedang.', '130/80', 108, 36.9, 28, 92, 65.0, 165.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'J45.9', 'Asma eksaserbasi akut sedang', 'Nebulisasi tiap 6 jam, oksigen, evaluasi peak flow', 'Nebulisasi', 'Nebulisasi salbutamol 3x1; Metilprednisolon 4 mg 3x1'),
(24, 13, 24, 12, 2, '2026-11-17 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Persalinan spontan pervaginam.', '120/80', 86, 36.8, 18, 99, 67.0, 167.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'O80', 'Persalinan spontan pervaginam', 'Observasi kala IV, edukasi menyusui', 'Pertolongan persalinan normal', 'Asam mefenamat 500 mg 3x1; Tablet tambah darah 1x1'),
(25, 26, 25, 10, 2, '2026-11-12 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Hernia inguinalis lateralis dekstra, pasca herniorafi.', '125/80', 80, 36.7, 18, 99, 60.0, 165.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'K40.9', 'Hernia inguinalis lateralis dekstra, pasca herniorafi', 'Mobilisasi bertahap, hindari mengangkat beban berat', 'Herniorafi', 'Cefadroxil 500 mg 2x1; Asam mefenamat 500 mg 3x1'),
(26, 30, 26, 21, 2, '2026-11-19 10:20:00', 'Rawat inap', 'Pasien masuk untuk perawatan dengan diagnosa awal: Batu ginjal kiri, pasca ureteroskopi.', '130/80', 84, 36.8, 18, 98, 64.0, 169.0, 'Keadaan umum sedang, kesadaran compos mentis. Pemeriksaan fisik sesuai diagnosa.', 'N20.0', 'Batu ginjal kiri, pasca ureteroskopi', 'Minum air putih 2-3 L/hari, kontrol USG 2 minggu', 'Ureteroskopi dan litotripsi laser', 'Ciprofloxacin 500 mg 2x1; Natrium diklofenak 50 mg 2x1'),
(27, 11, NULL, 28, 2, '2026-12-01 10:15:00', 'Rawat jalan', 'Batuk pilek dan nyeri tenggorokan 3 hari', '120/80', 82, 36.8, 18, 98, 65.0, 165.0, 'Keadaan umum baik, tidak tampak sakit berat.', 'J06.9', 'Infeksi saluran napas atas akut', 'Istirahat, banyak minum', '-', 'Paracetamol 500 mg 3x1; CTM 4 mg 2x1'),
(28, 12, NULL, 29, 2, '2026-11-25 10:15:00', 'Rawat jalan', 'Nyeri ulu hati, mual setelah makan pedas', '120/80', 82, 36.8, 18, 98, 66.0, 166.0, 'Keadaan umum baik, tidak tampak sakit berat.', 'K30', 'Dispepsia', 'Hindari makanan pedas dan asam', '-', 'Omeprazol 20 mg 2x1; Antasida 3x1'),
(29, 13, NULL, 7, 2, '2026-11-17 10:15:00', 'Rawat jalan', 'Perut perih dan sering sendawa', '120/80', 82, 36.8, 18, 98, 67.0, 167.0, 'Keadaan umum baik, tidak tampak sakit berat.', 'K29.7', 'Gastritis', 'Makan teratur, kurangi kopi', '-', 'Lansoprazol 30 mg 1x1; Sukralfat sirup 3x1'),
(30, 14, NULL, 13, 2, '2026-11-29 10:15:00', 'Rawat jalan', 'Pusing dan tengkuk berat', '150/90', 82, 36.8, 18, 98, 68.0, 168.0, 'Keadaan umum baik, tidak tampak sakit berat.', 'I10', 'Hipertensi esensial', 'Diet rendah garam, kontrol 2 minggu', '-', 'Amlodipin 10 mg 1x1'),
(31, 6, NULL, 6, 2, '2026-10-28 10:15:00', 'Rawat jalan', 'Kontrol rutin diabetes, kadang lemas', '120/80', 82, 36.8, 18, 98, 60.0, 160.0, 'Keadaan umum baik, tidak tampak sakit berat.', 'E11.9', 'Diabetes melitus tipe 2', 'Cek HbA1c, edukasi diet', '-', 'Metformin 500 mg 2x1; Glimepirid 2 mg 1x1'),
(32, 4, NULL, 22, 2, '2026-11-07 10:15:00', 'Rawat jalan', 'Gatal dan ruam kemerahan di lengan', '120/80', 82, 36.8, 18, 98, 58.0, 158.0, 'Keadaan umum baik, tidak tampak sakit berat.', 'L30.9', 'Dermatitis', 'Hindari alergen, gunakan pelembap', '-', 'Cetirizin 10 mg 1x1; Hidrokortison krim 1%'),
(33, 8, NULL, 20, 2, '2026-11-19 10:15:00', 'Rawat jalan', 'Nyeri berkemih dan sering BAK', '120/80', 82, 36.8, 18, 98, 62.0, 162.0, 'Keadaan umum baik, tidak tampak sakit berat.', 'N39.0', 'Infeksi saluran kemih', 'Perbanyak minum air putih', '-', 'Ciprofloxacin 500 mg 2x1'),
(34, 16, NULL, 11, 2, '2026-11-23 10:15:00', 'Rawat jalan', 'Kontrol kehamilan 28 minggu, tidak ada keluhan', '120/80', 82, 36.8, 18, 98, 70.0, 155.0, 'Keadaan umum baik, tidak tampak sakit berat.', 'Z34.0', 'Pemeriksaan kehamilan normal', 'Kontrol tiap 2 minggu, USG bulan depan', '-', 'Tablet tambah darah 1x1; Kalsium 500 mg 1x1'),
(35, 18, NULL, 15, 2, '2026-11-27 10:15:00', 'Rawat jalan', 'Sakit kepala berdenyut sebelah kiri, mual', '120/80', 82, 36.8, 18, 98, 72.0, 157.0, 'Keadaan umum baik, tidak tampak sakit berat.', 'G43.9', 'Migren', 'Catat pencetus, tidur cukup', '-', 'Paracetamol 1 g bila nyeri; Flunarizin 5 mg 1x1 malam'),
(36, 18, NULL, 23, 2, '2026-11-04 10:15:00', 'Rawat jalan', 'Bercak putih bersisik di punggung', '120/80', 82, 36.8, 18, 98, 72.0, 157.0, 'Keadaan umum baik, tidak tampak sakit berat.', 'B36.0', 'Pityriasis versicolor', 'Jaga kulit tetap kering', '-', 'Ketokonazol krim 2%; Ketokonazol sampo 2x seminggu'),
(37, 12, NULL, 19, 2, '2026-12-03 10:15:00', 'IGD', 'Nyeri pergelangan kaki kanan setelah terkilir saat futsal', '120/80', 82, 36.8, 18, 98, 66.0, 166.0, 'Keadaan umum baik, tidak tampak sakit berat.', 'S93.4', 'Sprain pergelangan kaki', 'RICE, kontrol poli orthopedi 1 minggu', 'Perawatan luka/imobilisasi sesuai kasus', 'Natrium diklofenak 50 mg 2x1'),
(38, 21, NULL, 30, 2, '2026-12-04 10:15:00', 'IGD', 'Luka robek di pelipis kiri setelah jatuh dari motor', '120/80', 82, 36.8, 18, 98, 55.0, 160.0, 'Keadaan umum baik, tidak tampak sakit berat.', 'S01.4', 'Vulnus laceratum regio temporal', 'Rawat luka, observasi tanda cedera kepala', 'Perawatan luka/imobilisasi sesuai kasus', 'Asam mefenamat 500 mg 3x1; Amoksisilin 500 mg 3x1'),
(39, 20, NULL, 5, 2, '2026-10-23 10:15:00', 'Rawat jalan', 'Kontrol hipertensi, kaki sedikit bengkak', '150/90', 82, 36.8, 18, 98, 74.0, 159.0, 'Keadaan umum baik, tidak tampak sakit berat.', 'I10', 'Hipertensi esensial', 'Diet rendah garam, cek fungsi ginjal', '-', 'Amlodipin 5 mg 1x1; Candesartan 8 mg 1x1'),
(40, 23, NULL, 1, 2, '2026-10-08 10:15:00', 'Rawat jalan', 'Kontrol diabetes dan tekanan darah', '120/80', 82, 36.8, 18, 98, 57.0, 162.0, 'Keadaan umum baik, tidak tampak sakit berat.', 'E11.9', 'Diabetes melitus tipe 2', 'Cek gula darah puasa dan HbA1c', '-', 'Metformin 500 mg 3x1; Amlodipin 5 mg 1x1'),
(41, 26, NULL, 28, 2, '2026-11-02 10:15:00', 'IGD', 'Nyeri perut kanan bawah hilang timbul', '120/80', 82, 36.8, 18, 98, 60.0, 165.0, 'Keadaan umum baik, tidak tampak sakit berat.', 'R10.3', 'Nyeri perut kanan bawah, suspek hernia', 'Konsul bedah umum, USG inguinal', 'Perawatan luka/imobilisasi sesuai kasus', 'Paracetamol 500 mg 3x1'),
(42, 24, NULL, 2, 2, '2026-11-09 10:15:00', 'Rawat jalan', 'Imunisasi dan pemeriksaan tumbuh kembang', '90/60', 110, 36.8, 24, 98, 17.0, 98.0, 'Keadaan umum baik, tidak tampak sakit berat.', 'Z00.1', 'Pemeriksaan kesehatan rutin anak', 'Lanjut imunisasi sesuai jadwal', '-', '-'),
(43, 27, NULL, 16, 2, '2026-11-30 10:15:00', 'Rawat jalan', 'Batuk lebih dari 3 minggu, keringat malam', '120/80', 82, 36.8, 18, 98, 61.0, 166.0, 'Keadaan umum baik, tidak tampak sakit berat.', 'R05', 'Batuk kronik, suspek TB paru', 'Tes cepat molekuler sputum, foto toraks', '-', 'Ambroksol 30 mg 3x1'),
(44, 30, NULL, 21, 2, '2026-10-08 10:15:00', 'Rawat jalan', 'Nyeri pinggang kiri menjalar ke perut bawah', '120/80', 82, 36.8, 18, 98, 64.0, 169.0, 'Keadaan umum baik, tidak tampak sakit berat.', 'N20.0', 'Batu ginjal kiri', 'USG ginjal, rencana ureteroskopi', '-', 'Natrium diklofenak 50 mg 2x1; Tamsulosin 0,4 mg 1x1');

SET FOREIGN_KEY_CHECKS = 1;
