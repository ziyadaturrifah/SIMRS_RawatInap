"""Data pasien contoh (belum dirawat) supaya daftar pasien untuk admisi tidak sedikit.

Format: nama, jenis kelamin, (tahun, bulan, tanggal lahir), alamat, golongan darah, penjamin, alergi, riwayat penyakit.
"""

PASIEN_DUMMY = [
    ("Arya Wicaksono", "L", (2012, 6, 3), "Jl. Manyar Kertoarjo No. 14, Surabaya", "O", "BPJS", None, None),
    ("Salsabila Putri", "P", (2018, 2, 21), "Jl. Raya Lawang No. 8, Malang", "A", "BPJS", "Tidak ada alergi", "Imunisasi dasar lengkap"),
    ("Kenzo Alfarizi", "L", (2023, 9, 10), "Jl. Pondok Jati No. 22, Sidoarjo", "B", "Umum", None, "Lahir cukup bulan"),
    ("Aisyah Nurhaliza", "P", (2015, 11, 30), "Jl. Wonokromo No. 5, Surabaya", "AB", "BPJS", "Alergi udang", None),
    ("Rafi Ardiansyah", "L", (2009, 4, 17), "Jl. Gubeng Kertajaya No. 9, Surabaya", "O", "Asuransi", None, "Asma sejak kecil"),
    ("Zahra Amelia", "P", (2025, 3, 2), "Jl. Bunguran No. 3, Gresik", "A", "BPJS", None, "Lahir BBLR 2.300 gram"),
    ("Annisa Rahmadani", "P", (1997, 5, 12), "Jl. Kertajaya Indah No. 40, Surabaya", "O", "BPJS", "Tidak ada alergi", "Hamil anak kedua, ANC rutin"),
    ("Fitri Handayani", "P", (2000, 8, 25), "Jl. Raya Krian No. 61, Sidoarjo", "B", "BPJS", None, "Kehamilan pertama"),
    ("Novi Kurniasari", "P", (1991, 1, 9), "Jl. Soekarno Hatta No. 17, Malang", "A", "Asuransi", "Alergi penisilin", "Riwayat keguguran 2024"),
    ("Dian Puspitasari", "P", (1989, 10, 14), "Jl. Pattimura No. 28, Jombang", "O", "Umum", None, "Mioma uteri"),
    ("Sutrisno", "L", (1950, 7, 7), "Jl. Raya Babat No. 12, Lamongan", "A", "BPJS", "Tidak ada alergi", "Hipertensi, riwayat stroke ringan 2022"),
    ("Suparmi", "P", (1947, 12, 19), "Jl. Gatot Subroto No. 33, Tulungagung", "B", "BPJS", None, "Diabetes melitus tipe 2, katarak"),
    ("Mulyadi", "L", (1958, 3, 28), "Jl. Pemuda No. 4, Bojonegoro", "O", "BPJS", "Alergi aspirin", "PPOK, mantan perokok"),
    ("Siti Khotijah", "P", (1953, 9, 6), "Jl. KH Hasyim Asyari No. 19, Jombang", "AB", "BPJS", None, "Gagal jantung, kontrol poli jantung"),
    ("Paiman", "L", (1961, 5, 22), "Jl. Raya Pandaan No. 70, Pasuruan", "A", "BPJS", None, "Pembesaran prostat"),
    ("Teguh Prakoso", "L", (1977, 2, 13), "Jl. Darmo Permai No. 15, Surabaya", "O", "Asuransi", "Tidak ada alergi", "Kolesterol tinggi"),
    ("Rizal Firmansyah", "L", (1986, 11, 1), "Jl. Raya Menganti No. 25, Gresik", "B", "Umum", None, "Riwayat batu ginjal"),
    ("Yuliana Sari", "P", (1982, 6, 18), "Jl. Simpang Darmo No. 7, Surabaya", "A", "BPJS", "Alergi debu", "Asma"),
    ("Hendra Gunawan", "L", (1974, 9, 29), "Jl. Raya Tuban No. 50, Tuban", "O", "BPJS", None, "Diabetes melitus tipe 2"),
    ("Lestari Wulandari", "P", (1985, 4, 4), "Jl. Merak No. 11, Madiun", "B", "Asuransi", None, "Tidak ada riwayat penyakit kronis"),
    ("Irfan Hakim", "L", (1994, 12, 27), "Jl. Ketintang No. 36, Surabaya", "AB", "Umum", "Tidak ada alergi", "Cedera lutut saat bermain bola"),
    ("Nanda Saputra", "L", (2002, 3, 15), "Jl. Klampis Jaya No. 20, Surabaya", "O", "BPJS", None, "Tidak ada riwayat penyakit kronis"),
    ("Dwi Astuti", "P", (1979, 7, 31), "Jl. Raya Kepanjen No. 9, Malang", "A", "BPJS", "Alergi obat sulfa", "Hipertensi"),
    ("Bagus Setiawan", "L", (1968, 1, 24), "Jl. Raya Mojosari No. 44, Mojokerto", "B", "BPJS", None, "Hepatitis B kronis"),
    ("Rosita Dewi", "P", (1965, 10, 10), "Jl. Raya Probolinggo No. 6, Probolinggo", "O", "BPJS", None, "Penyakit ginjal kronik"),
    ("Agung Prasetya", "L", (1990, 8, 8), "Jl. Mulyosari No. 52, Surabaya", "A", "Asuransi", "Tidak ada alergi", "Tidak ada riwayat penyakit kronis"),
    ("Wulan Maharani", "P", (1999, 2, 2), "Jl. Raya Batu No. 18, Batu", "B", "Umum", "Alergi seafood", "Dermatitis atopik"),
    ("Eko Purnomo", "L", (1971, 11, 11), "Jl. Raya Nganjuk No. 29, Nganjuk", "O", "BPJS", None, "Epilepsi, kontrol poli saraf"),
    ("Maria Ulfa", "P", (1987, 5, 5), "Jl. Bratang Binangun No. 13, Surabaya", "AB", "BPJS", None, "Tidak ada riwayat penyakit kronis"),
    ("Yusuf Maulana", "L", (1983, 12, 3), "Jl. Raya Bangil No. 41, Pasuruan", "A", "Asuransi", None, "Riwayat kecelakaan lalu lintas 2021"),
]
