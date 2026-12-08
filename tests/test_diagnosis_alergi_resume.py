"""Tes unit Anggota 2: Master ICD-10, Condition, AllergyIntolerance, dan Resume Medis (Composition)."""
import os
import unittest
from datetime import datetime
from types import SimpleNamespace

os.environ["DATABASE_URL"] = "sqlite://"

from app import (Alergi, Bed, Dokter, Icd10, Pasien, RawatInap, Rme, User,
                 app, db, dt_input, peringatan_alergi_obat)
from satusehat import build_allergy, build_composition, build_condition


class BuildConditionTests(unittest.TestCase):
    def test_build_condition_maps_icd10_and_encounter_references(self):
        dx = {
            "id": 12,
            "kode_icd": "A91",
            "nama_icd": "Demam berdarah dengue (DBD)",
            "diagnosa": "Demam berdarah dengue (DBD); grade II",
            "waktu": datetime(2026, 12, 8, 9, 30),
            "patient_name": "Siti Aminah",
            "practitioner_name": "dr. Andi Prasetyo, Sp.PD",
        }
        res = build_condition(dx, "P001", "ENC-001", "N001", "ORG-001")

        self.assertEqual(res["resourceType"], "Condition")
        self.assertEqual(res["clinicalStatus"]["coding"][0]["code"], "active")
        self.assertEqual(res["category"][0]["coding"][0]["code"], "encounter-diagnosis")
        self.assertEqual(res["code"]["coding"][0]["system"], "http://hl7.org/fhir/sid/icd-10")
        self.assertEqual(res["code"]["coding"][0]["code"], "A91")
        self.assertEqual(res["code"]["coding"][0]["display"], "Demam berdarah dengue (DBD)")
        self.assertEqual(res["subject"]["reference"], "Patient/P001")
        self.assertEqual(res["encounter"]["reference"], "Encounter/ENC-001")
        self.assertEqual(res["recorder"]["reference"], "Practitioner/N001")
        self.assertEqual(res["identifier"][0]["value"], "cond-12")

    def test_build_condition_requires_icd10_and_references(self):
        with self.assertRaisesRegex(ValueError, "Kode ICD-10"):
            build_condition({"kode_icd": ""}, "P001", "ENC-001")
        with self.assertRaisesRegex(ValueError, "ID Encounter"):
            build_condition({"kode_icd": "J18.9"}, "P001", "")


class BuildAllergyTests(unittest.TestCase):
    def buat_alergi(self, keparahan="berat", kode="764146007"):
        return SimpleNamespace(
            id=7,
            zat="Penisilin",
            kategori="medication",
            sistem_kode="http://snomed.info/sct",
            kode_zat=kode,
            display_kode="Penicillin",
            reaksi="Sesak napas dan urtikaria",
            tingkat_keparahan=keparahan,
            dicatat_pada=datetime(2026, 12, 8, 10, 0),
        )

    def test_build_allergy_maps_snomed_severity_and_criticality(self):
        res = build_allergy(self.buat_alergi("berat"), "P001", "N001", "ORG-001",
                            encounter_id="ENC-001")

        self.assertEqual(res["resourceType"], "AllergyIntolerance")
        self.assertEqual(res["clinicalStatus"]["coding"][0]["code"], "active")
        self.assertEqual(res["verificationStatus"]["coding"][0]["code"], "confirmed")
        self.assertEqual(res["category"], ["medication"])
        self.assertEqual(res["criticality"], "high")
        self.assertEqual(res["code"]["coding"][0]["system"], "http://snomed.info/sct")
        self.assertEqual(res["code"]["coding"][0]["code"], "764146007")
        self.assertEqual(res["patient"]["reference"], "Patient/P001")
        self.assertEqual(res["encounter"]["reference"], "Encounter/ENC-001")
        self.assertEqual(res["recorder"]["reference"], "Practitioner/N001")
        self.assertEqual(res["reaction"][0]["severity"], "severe")

    def test_build_allergy_requires_code_unless_simulation(self):
        with self.assertRaisesRegex(ValueError, "Kode SNOMED CT"):
            build_allergy(self.buat_alergi(kode=""), "P001", "N001", "ORG-001")
        sim = build_allergy(self.buat_alergi(keparahan="ringan", kode=""),
                            "P001", "N001", "ORG-001", simulation=True)
        self.assertEqual(sim["criticality"], "low")
        self.assertEqual(sim["code"]["coding"][0]["system"], "urn:simrs:allergy-catalog")


class BuildCompositionTests(unittest.TestCase):
    def test_build_composition_creates_discharge_summary_sections(self):
        data = {
            "no_rawat": "RI-20261208-001",
            "waktu": datetime(2026, 12, 12, 11, 0),
            "patient_name": "Budi Santoso",
            "practitioner_name": "dr. Andi Prasetyo, Sp.PD",
            "diagnosis": [{"kode": "K35.8", "nama": "Apendisitis akut", "condition_id": "COND-REAL-1"}],
            "tindakan": ["Apendektomi"],
            "cara_pulang": "Sembuh",
            "ringkasan_pulang": "Kondisi stabil, kontrol poli bedah 7 hari lagi.",
            "obat_pulang": [{"teks": "Cefadroxil 500 mg 2x1", "medication_request_id": "MREQ-REAL-1"}],
        }
        comp = build_composition(data, "P001", "ENC-001", "N001", "ORG-001")

        self.assertEqual(comp["resourceType"], "Composition")
        self.assertEqual(comp["status"], "final")
        self.assertEqual(comp["type"]["coding"][0]["code"], "18842-5")
        self.assertEqual(comp["subject"]["reference"], "Patient/P001")
        self.assertEqual(comp["encounter"]["reference"], "Encounter/ENC-001")
        self.assertEqual(comp["author"][0]["reference"], "Practitioner/N001")
        self.assertEqual(comp["custodian"]["reference"], "Organization/ORG-001")
        self.assertEqual(len(comp["section"]), 4)
        self.assertEqual(comp["section"][0]["entry"][0]["reference"], "Condition/COND-REAL-1")
        self.assertEqual(comp["section"][3]["entry"][0]["reference"], "MedicationRequest/MREQ-REAL-1")

    def test_build_composition_requires_diagnosis_and_references(self):
        with self.assertRaisesRegex(ValueError, "diagnosis"):
            build_composition({"no_rawat": "RI-1", "diagnosis": []}, "P1", "E1", "N1", "O1")


class WorkflowAnggota2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.config.update(TESTING=True)
        with app.app_context():
            cls.admin_id = User.query.filter_by(role="admin").first().id
            cls.doctor_id = User.query.filter_by(role="dokter").first().id
            cls.nurse_id = User.query.filter_by(role="perawat").first().id

    def client_as(self, user_id):
        client = app.test_client()
        with client.session_transaction() as sess:
            sess["user_id"] = user_id
            sess["_csrf"] = "anggota2-csrf"
        return client

    def test_master_icd10_has_50_to_100_codes(self):
        with app.app_context():
            jumlah = Icd10.query.count()
        self.assertGreaterEqual(jumlah, 50)
        self.assertLessEqual(jumlah, 100)

    def test_rme_requires_valid_master_icd10_and_only_doctor_can_write(self):
        with app.app_context():
            pasien_id = Pasien.query.first().id
            dokter_id = Dokter.query.first().id

        # Perawat ditolak menulis diagnosis RME
        res_nurse = self.client_as(self.nurse_id).post(
            f"/pasien/{pasien_id}/rme/baru",
            data={"_csrf": "anggota2-csrf"},
        )
        self.assertEqual(res_nurse.status_code, 403)

        # Kode tidak ada di master ICD-10 ditolak
        res_invalid = self.client_as(self.doctor_id).post(
            f"/pasien/{pasien_id}/rme/baru",
            data={
                "_csrf": "anggota2-csrf",
                "waktu": dt_input(datetime.now()),
                "jenis": "Rawat inap",
                "dokter_id": str(dokter_id),
                "kode_icd": "ZZ99.9",
            },
            follow_redirects=True,
        )
        self.assertIn("master ICD-10", res_invalid.get_data(as_text=True))

        # Kode valid dari master ICD-10 berhasil disimpan & Condition bisa disimulasikan
        res_ok = self.client_as(self.doctor_id).post(
            f"/pasien/{pasien_id}/rme/baru",
            data={
                "_csrf": "anggota2-csrf",
                "waktu": dt_input(datetime.now()),
                "jenis": "Rawat inap",
                "dokter_id": str(dokter_id),
                "kode_icd": "J18.9",
                "catatan_diagnosa": "lobus kanan bawah",
            },
            follow_redirects=True,
        )
        self.assertEqual(res_ok.status_code, 200)
        with app.app_context():
            rme = Rme.query.filter_by(pasien_id=pasien_id, kode_icd="J18.9").order_by(Rme.id.desc()).first()
            self.assertIsNotNone(rme)
            self.assertIn("Pneumonia", rme.diagnosa)
            rme_id = rme.id

        sim_cond = self.client_as(self.doctor_id).post(
            f"/rme/{rme_id}/kirim-diagnosis",
            data={"_csrf": "anggota2-csrf", "simulasi": "1"},
            follow_redirects=True,
        )
        self.assertEqual(sim_cond.status_code, 200)
        with app.app_context():
            rme = db.session.get(Rme, rme_id)
            self.assertEqual(rme.satusehat_condition_status, "simulasi")
            self.assertTrue((rme.satusehat_condition_id or "").startswith("SIM-COND-"))

    def test_structured_allergy_crud_and_legacy_compatibility(self):
        with app.app_context():
            pasien = Pasien.query.filter_by(nama="Siti Aminah").first()
            pasien_id = pasien.id

        # Perawat boleh menambah alergi terstruktur (izin ubah_pasien)
        res = self.client_as(self.nurse_id).post(
            f"/pasien/{pasien_id}/alergi",
            data={
                "_csrf": "anggota2-csrf",
                "zat": "Penisilin",
                "kategori": "medication",
                "reaksi": "Ruam gatal",
                "tingkat_keparahan": "berat",
            },
            follow_redirects=True,
        )
        self.assertEqual(res.status_code, 200)
        html = res.get_data(as_text=True)
        self.assertIn("Penisilin", html)
        self.assertIn("764146007", html)

        with app.app_context():
            pasien = db.session.get(Pasien, pasien_id)
            self.assertIn("Penisilin", pasien.alergi or "")
            alergi_obj = Alergi.query.filter_by(pasien_id=pasien_id, zat="Penisilin").first()
            self.assertIsNotNone(alergi_obj)
            self.assertEqual(alergi_obj.kode_zat, "764146007")
            # Peringatan obat Anggota 3 tetap terbaca dari kolom pasien.alergi yang tersinkron
            amox = SimpleNamespace(nama="Amoksisilin", bentuk="Kapsul", kekuatan="500 mg")
            self.assertIsNotNone(peringatan_alergi_obat(pasien.alergi, amox))

    def test_resume_medis_pulang_printable_and_doctor_only_edit(self):
        with app.app_context():
            pulang = RawatInap.query.filter_by(status="pulang").first()
            dirawat = RawatInap.query.filter_by(status="dirawat").first()
            pulang_id, dirawat_id = pulang.id, dirawat.id

        # Pasien belum pulang tidak bisa buka halaman resume
        belum = self.client_as(self.doctor_id).get(f"/rawat-inap/{dirawat_id}/resume", follow_redirects=False)
        self.assertEqual(belum.status_code, 302)

        # Detail rawat inap pasien pulang menampilkan tombol Resume Medis Pulang
        detail = self.client_as(self.doctor_id).get(f"/rawat-inap/{pulang_id}")
        self.assertIn("Resume Medis Pulang", detail.get_data(as_text=True))

        # Halaman cetak resume menampilkan diagnosis, tindakan, ringkasan pulang, dan obat
        page = self.client_as(self.doctor_id).get(f"/rawat-inap/{pulang_id}/resume")
        self.assertEqual(page.status_code, 200)
        teks = page.get_data(as_text=True)
        self.assertIn("RESUME MEDIS PULANG", teks)
        self.assertIn("Diagnosis (ICD-10)", teks)
        self.assertIn("Tindakan dan Prosedur Medis", teks)
        self.assertIn("Terapi Obat Selama Dirawat", teks)

        # Perawat boleh melihat, tetapi tidak boleh mengubah/mengirim resume
        self.assertEqual(self.client_as(self.nurse_id).get(f"/rawat-inap/{pulang_id}/resume").status_code, 200)
        self.assertEqual(
            self.client_as(self.nurse_id).post(
                f"/rawat-inap/{pulang_id}/resume",
                data={"_csrf": "anggota2-csrf", "ringkasan_pulang": "Ubah"},
            ).status_code,
            403,
        )

        # Dokter bisa memperbarui ringkasan dan mencatat Composition
        upd = self.client_as(self.doctor_id).post(
            f"/rawat-inap/{pulang_id}/resume",
            data={"_csrf": "anggota2-csrf", "ringkasan_pulang": "Bebas keluhan, kontrol 7 hari lagi."},
            follow_redirects=True,
        )
        self.assertIn("Bebas keluhan, kontrol 7 hari lagi.", upd.get_data(as_text=True))

        kirim = self.client_as(self.doctor_id).post(
            f"/rawat-inap/{pulang_id}/resume/kirim-satusehat",
            data={"_csrf": "anggota2-csrf", "simulasi": "1"},
            follow_redirects=True,
        )
        self.assertEqual(kirim.status_code, 200)
        with app.app_context():
            r = db.session.get(RawatInap, pulang_id)
            self.assertEqual(r.satusehat_composition_status, "simulasi")
            self.assertTrue((r.satusehat_composition_id or "").startswith("SIM-COMP-"))

    def test_admission_uses_master_icd10_code(self):
        with app.app_context():
            dirawat_ids = db.session.query(RawatInap.pasien_id).filter(RawatInap.status == "dirawat")
            pasien = Pasien.query.filter(~Pasien.id.in_(dirawat_ids)).first()
            dokter = Dokter.query.first()
            bed = next(b for b in Bed.query.all() if b.aktif is None)
            pid, did, bid = pasien.id, dokter.id, bed.id

        res = self.client_as(self.doctor_id).post(
            "/rawat-inap/baru",
            data={
                "_csrf": "anggota2-csrf",
                "pasien_id": str(pid),
                "dokter_id": str(did),
                "bed_id": str(bid),
                "tgl_masuk": dt_input(datetime.now()),
                "kode_icd": "A01.0",
                "catatan": "demam 5 hari",
            },
            follow_redirects=True,
        )
        self.assertEqual(res.status_code, 200)
        self.assertIn("A01.0 - Demam tifoid; demam 5 hari", res.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
