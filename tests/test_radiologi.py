"""Tes order radiologi rawat inap: katalog, langkah berikutnya, dan hak akses."""
import os
import unittest

os.environ["DATABASE_URL"] = "sqlite://"

from datetime import datetime, timedelta

from app import (OrderRadiologi, RawatInap, User, akses_radiologi, app, db, jalankan_radiologi,
                 perkiraan_hasil_radiologi)
from radiologi import katalog_radiologi, langkah_radiologi, perlu_status_hamil
from werkzeug.security import generate_password_hash


class KatalogRadiologiTests(unittest.TestCase):
    def test_status_hamil_hanya_untuk_sinar_x_pada_perempuan_usia_subur(self):
        self.assertTrue(perlu_status_hamil("Rontgen Toraks (PA)", "P", 30))
        self.assertFalse(perlu_status_hamil("USG Abdomen", "P", 30))
        self.assertFalse(perlu_status_hamil("Rontgen Toraks (PA)", "L", 30))
        self.assertFalse(perlu_status_hamil("Rontgen Toraks (PA)", "P", 70))

    def test_katalog_dan_langkah(self):
        self.assertIsNone(katalog_radiologi("tidak ada"))
        self.assertIn("perawat", langkah_radiologi(1))
        self.assertIn("Tugas Anda", langkah_radiologi(1, perawat=True))
        self.assertIn("Tandai sudah dilihat", langkah_radiologi(4, hasil_baru=True))
        self.assertEqual(langkah_radiologi(2, batal=True), "Order dibatalkan.")


class AksesRadiologiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.config.update(TESTING=True)
        with app.app_context():
            if not User.query.filter_by(username="dokter_lain_tes").first():
                db.session.add(User(username="dokter_lain_tes", password_hash=generate_password_hash("x"),
                                    nama="dr. Dokter Lain Tes", role="dokter"))
                db.session.commit()
            cls.ids = {r: User.query.filter_by(role=r).order_by(User.id).first().id for r in ("admin", "dokter", "perawat")}
            cls.ids["lain"] = User.query.filter_by(username="dokter_lain_tes").first().id
            cls.rawat_id = RawatInap.query.filter_by(status="dirawat").first().id

    def client_as(self, key):
        c = app.test_client()
        with c.session_transaction() as s:
            s["user_id"] = self.ids[key]
            s["_csrf"] = "tes-radiologi"
        return c

    def pesan(self, key):
        return self.client_as(key).post(f"/rawat-inap/{self.rawat_id}/radiologi", data={
            "_csrf": "tes-radiologi", "pemeriksaan": "USG Abdomen", "alasan": "Hepatomegali?"})

    def test_hanya_dokter_yang_bisa_memesan(self):
        self.assertEqual(self.pesan("perawat").status_code, 403)
        self.assertEqual(self.pesan("admin").status_code, 403)
        self.assertEqual(self.pesan("dokter").status_code, 302)

    def test_dokter_lain_tidak_melihat_order_dan_hasil(self):
        self.pesan("dokter")
        with app.app_context():
            o = OrderRadiologi.query.filter_by(pemeriksaan="USG Abdomen").first()
            o.tahap = 4
            db.session.commit()
            dokter, lain, perawat, admin = (db.session.get(User, self.ids[k]) for k in ("dokter", "lain", "perawat", "admin"))
            self.assertTrue(akses_radiologi(o, dokter)["lihat_hasil"])
            self.assertTrue(akses_radiologi(o, perawat)["lihat_hasil"])
            self.assertFalse(akses_radiologi(o, lain)["lihat_order"])
            self.assertTrue(akses_radiologi(o, admin)["lihat_order"])
            self.assertFalse(akses_radiologi(o, admin)["lihat_hasil"])
            oid = o.id
        self.assertEqual(self.client_as("lain").get(f"/radiologi/{oid}/cetak").status_code, 403)
        self.assertEqual(self.client_as("dokter").get(f"/radiologi/{oid}/cetak").status_code, 200)


class WaktuRadiologiTests(unittest.TestCase):
    def test_tahap_maju_sesuai_waktu_dan_menunggu_perawat(self):
        kini = datetime(2026, 12, 9, 12, 0)
        o = OrderRadiologi(pemeriksaan="Rontgen Toraks (PA)", urgensi="Biasa", tahap=0,
                           waktu_dipesan=kini - timedelta(hours=3), dibatalkan=False)
        self.assertTrue(jalankan_radiologi(o, kini))
        self.assertEqual(o.tahap, 1)  # tanpa perawat, pasien tidak diperiksa
        self.assertEqual(o.jadwal, kini - timedelta(hours=2))
        self.assertIsNotNone(perkiraan_hasil_radiologi(o, kini))
        o.siap_pada = kini - timedelta(hours=2, minutes=40)
        jalankan_radiologi(o, kini)
        self.assertEqual(o.tahap, 4)
        self.assertEqual(o.waktu_diperiksa, kini - timedelta(hours=2))
        self.assertEqual(o.waktu_hasil, kini - timedelta(minutes=30))
        self.assertTrue(o.gambar)
        self.assertIsNone(perkiraan_hasil_radiologi(o, kini))

    def test_order_baru_belum_maju(self):
        kini = datetime(2026, 12, 9, 12, 0)
        o = OrderRadiologi(pemeriksaan="MRI Kepala", urgensi="Cito", tahap=0,
                           waktu_dipesan=kini - timedelta(minutes=5), dibatalkan=False)
        self.assertFalse(jalankan_radiologi(o, kini))
        self.assertEqual(o.tahap, 0)
