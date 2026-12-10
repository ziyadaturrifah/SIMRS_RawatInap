"""Tes ID SATUSEHAT simulasi otomatis: admisi dan pemulangan tanpa peringatan data belum lengkap."""
import os
import unittest

os.environ["DATABASE_URL"] = "sqlite://"

from datetime import datetime

from app import (Bed, Dokter, Kamar, Pasien, RawatInap, RiwayatBed, app, db, isi_id_simulasi,
                 lengkapi_id_simulasi_semua, simulasi_encounter)


class IdSimulasiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.config.update(TESTING=True)

    def buat_rawat(self):
        kamar = Kamar.query.first()
        bed = kamar.bed[0] if hasattr(kamar, "bed") else Bed.query.first()
        pasien = Pasien(no_rm="SIM-TES-%d" % Pasien.query.count(), nama="Pasien Tes ID", jenis_kelamin="L",
                        tgl_lahir=datetime(1990, 1, 1).date())
        dokter = Dokter.query.first()
        db.session.add(pasien)
        db.session.flush()
        r = RawatInap(no_rawat="RI-TES-%d" % RawatInap.query.count(), pasien=pasien, dokter=dokter,
                      tgl_masuk=datetime.now(), diagnosa_awal="A09 - Diare", status="dirawat")
        r.riwayat_bed.append(RiwayatBed(bed=bed, mulai=datetime.now(), tarif=kamar.tarif))
        db.session.add(r)
        db.session.commit()
        return r

    def test_isi_id_simulasi_hanya_mengisi_yang_kosong(self):
        with app.app_context():
            r = self.buat_rawat()
            r.dokter.satusehat_ihs_id = "N-ASLI-1"
            isi_id_simulasi(r)
            self.assertTrue(r.pasien.satusehat_ihs_id.startswith("SIM-PS-"))
            self.assertEqual(r.dokter.satusehat_ihs_id, "N-ASLI-1")
            self.assertTrue(r.riwayat_bed[0].bed.kamar.satusehat_location_id.startswith("SIM-LOC-"))

    def test_encounter_simulasi_tercatat_tanpa_isi_manual(self):
        with app.test_request_context():
            r = self.buat_rawat()
            r.pasien.satusehat_ihs_id = None
            r.dokter.satusehat_ihs_id = None
            r.riwayat_bed[0].bed.kamar.satusehat_location_id = None
            db.session.commit()
            simulasi_encounter(r)
            self.assertEqual(r.satusehat_status, "terkirim")
            self.assertTrue(r.satusehat_encounter_id.startswith("SIM-"))
            r.status = "pulang"
            r.tgl_keluar = datetime.now()
            r.cara_pulang = "Membaik"
            simulasi_encounter(r)
            self.assertEqual(r.satusehat_status, "selesai")

    def test_lengkapi_semua_tidak_menyisakan_id_kosong(self):
        with app.app_context():
            lengkapi_id_simulasi_semua()
            self.assertEqual(Pasien.query.filter(db.or_(Pasien.satusehat_ihs_id.is_(None),
                                                        Pasien.satusehat_ihs_id == "")).count(), 0)
            self.assertEqual(Dokter.query.filter(Dokter.satusehat_ihs_id.is_(None)).count(), 0)
            self.assertEqual(Kamar.query.filter(Kamar.satusehat_location_id.is_(None)).count(), 0)


if __name__ == "__main__":
    unittest.main()
