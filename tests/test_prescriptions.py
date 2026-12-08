import os
import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import patch

os.environ["DATABASE_URL"] = "sqlite://"

from app import (Obat, RawatInap, ResepItem, User, app, db,
                 peringatan_alergi_obat)
from satusehat import build_medication, build_medication_request


def buat_obat(kode_kfa="KFA-TEST-1"):
    return SimpleNamespace(
        id=1,
        nama="Paracetamol",
        bentuk="Tablet",
        kekuatan="500 mg",
        kode_kfa=kode_kfa,
    )


def buat_resep():
    return SimpleNamespace(
        id=42,
        obat=buat_obat(),
        dosis=1,
        satuan_dosis="tablet",
        rute="oral",
        frekuensi=3,
        jumlah=10,
        aturan_pakai="Sesudah makan",
        waktu_order=datetime(2026, 12, 8, 10, 30),
    )


class BuildMedicationResourcesTests(unittest.TestCase):
    def test_build_medication_uses_kfa_code(self):
        resource = build_medication(buat_obat())

        self.assertEqual(resource["resourceType"], "Medication")
        self.assertEqual(resource["code"]["coding"][0]["system"], "http://sys-ids.kemkes.go.id/kfa")
        self.assertEqual(resource["code"]["coding"][0]["code"], "KFA-TEST-1")
        self.assertEqual(resource["form"]["text"], "Tablet")

    def test_build_medication_requires_kfa_code(self):
        with self.assertRaisesRegex(ValueError, "Kode KFA"):
            build_medication(buat_obat(""))

    def test_build_medication_uses_local_code_only_in_simulation(self):
        resource = build_medication(buat_obat(""), simulation=True)

        self.assertEqual(
            resource["code"]["coding"][0]["system"],
            "urn:simrs:medication-catalog",
        )
        self.assertEqual(resource["code"]["coding"][0]["code"], "obat-1")

    def test_build_medication_request_maps_structured_dosage_and_references(self):
        resource = build_medication_request(
            buat_resep(), "patient-1", "encounter-1", "practitioner-1",
            "organization-1", "medication-1",
        )

        self.assertEqual(resource["resourceType"], "MedicationRequest")
        self.assertEqual(resource["medicationReference"]["reference"], "Medication/medication-1")
        self.assertEqual(resource["subject"]["reference"], "Patient/patient-1")
        self.assertEqual(resource["encounter"]["reference"], "Encounter/encounter-1")
        self.assertEqual(resource["requester"]["reference"], "Practitioner/practitioner-1")
        dosage = resource["dosageInstruction"][0]
        self.assertEqual(dosage["timing"]["repeat"]["frequency"], 3)
        self.assertEqual(dosage["doseAndRate"][0]["doseQuantity"]["value"], 1)
        self.assertEqual(dosage["patientInstruction"], "Sesudah makan")
        self.assertEqual(resource["dispenseRequest"]["quantity"]["value"], 10)

    def test_build_medication_request_rejects_missing_references_and_invalid_dose(self):
        with self.assertRaisesRegex(ValueError, "IHS Number pasien"):
            build_medication_request(
                buat_resep(), "", "encounter-1", "practitioner-1",
                "organization-1", "medication-1",
            )
        resep = buat_resep()
        resep.frekuensi = 0
        with self.assertRaisesRegex(ValueError, "lebih dari 0"):
            build_medication_request(
                resep, "patient-1", "encounter-1", "practitioner-1",
                "organization-1", "medication-1",
            )


class PrescriptionWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.config.update(TESTING=True)
        with app.app_context():
            cls.admin_id = User.query.filter_by(role="admin").first().id
            cls.doctor_id = User.query.filter_by(role="dokter").first().id
            cls.nurse_id = User.query.filter_by(role="perawat").first().id
            rawat = RawatInap.query.filter_by(status="dirawat").first()
            cls.rawat_id = rawat.id
            cls.pasien_id = rawat.pasien_id
            cls.obat_id = Obat.query.filter_by(nama="Amoksisilin").first().id

    def client_as(self, user_id):
        client = app.test_client()
        with client.session_transaction() as session:
            session["user_id"] = user_id
            session["_csrf"] = "prescription-test-token"
        return client

    def test_admin_manages_catalog_while_clinical_roles_cannot(self):
        self.assertEqual(self.client_as(self.admin_id).get("/obat").status_code, 200)
        self.assertEqual(self.client_as(self.doctor_id).get("/obat").status_code, 403)
        self.assertEqual(self.client_as(self.nurse_id).get("/obat").status_code, 403)

    def test_admin_can_add_obat_with_kfa_code(self):
        response = self.client_as(self.admin_id).post(
            "/obat/baru",
            data={
                "_csrf": "prescription-test-token",
                "nama": "Obat Katalog Uji",
                "bentuk": "Tablet",
                "kekuatan": "25 mg",
                "kode_kfa": "KFA-TEST-CATALOG",
                "aktif": "1",
            },
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        with app.app_context():
            item = Obat.query.filter_by(kode_kfa="KFA-TEST-CATALOG").first()
            self.assertIsNotNone(item)
            self.assertTrue(item.aktif)

    def test_seeded_catalog_has_30_to_50_medicines(self):
        with app.app_context():
            jumlah = Obat.query.count()
        self.assertGreaterEqual(jumlah, 30)
        self.assertLessEqual(jumlah, 50)

    def test_nurse_can_view_prescriptions_but_cannot_create_them(self):
        client = self.client_as(self.nurse_id)
        page = client.get(f"/rawat-inap/{self.rawat_id}")
        self.assertEqual(page.status_code, 200)
        self.assertIn("Resep dan obat", page.get_data(as_text=True))
        response = client.post(
            f"/rawat-inap/{self.rawat_id}/resep",
            data={"_csrf": "prescription-test-token"},
        )
        self.assertEqual(response.status_code, 403)

    def test_doctor_can_create_prescription_and_sees_allergy_warning(self):
        with app.app_context():
            rawat = db.session.get(RawatInap, self.rawat_id)
            alergi_lama = rawat.pasien.alergi
            rawat.pasien.alergi = "Penisilin"
            db.session.commit()

        response = self.client_as(self.doctor_id).post(
            f"/rawat-inap/{self.rawat_id}/resep",
            data={
                "_csrf": "prescription-test-token",
                "obat_id": str(self.obat_id),
                "dosis": "1",
                "satuan_dosis": "tablet",
                "rute": "oral",
                "frekuensi": "3",
                "jumlah": "10",
                "aturan_pakai": "Sesudah makan",
            },
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("Potensi kecocokan alergi", response.get_data(as_text=True))
        with app.app_context():
            item = ResepItem.query.filter_by(rawat_id=self.rawat_id).order_by(
                ResepItem.id.desc()
            ).first()
            self.assertEqual(item.obat_id, self.obat_id)
            rawat = db.session.get(RawatInap, self.rawat_id)
            rawat.pasien.alergi = alergi_lama
            db.session.commit()

    def test_doctor_can_add_unlisted_medicine_while_creating_prescription(self):
        data = {
            "_csrf": "prescription-test-token",
            "mode_obat": "baru",
            "nama": "Obat Dokter Uji",
            "bentuk": "Tablet",
            "kekuatan": "25 mg",
            "kode_kfa": "",
            "dosis": "1",
            "satuan_dosis": "tablet",
            "rute": "oral",
            "frekuensi": "2",
            "jumlah": "6",
        }
        client = self.client_as(self.doctor_id)
        response = client.post(
            f"/rawat-inap/{self.rawat_id}/resep",
            data=data,
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("Tambah obat baru ke master", response.get_data(as_text=True))
        self.assertIn("ditambahkan ke master", response.get_data(as_text=True))
        with app.app_context():
            obat = Obat.query.filter_by(nama="Obat Dokter Uji").one()
            self.assertTrue(obat.aktif)
            self.assertIsNone(obat.kode_kfa)
            item = ResepItem.query.filter_by(
                rawat_id=self.rawat_id, obat_id=obat.id
            ).one()
            item_id = item.id

        duplicate_response = client.post(
            f"/rawat-inap/{self.rawat_id}/resep",
            data=data,
            follow_redirects=True,
        )
        self.assertIn("sudah ada di master", duplicate_response.get_data(as_text=True))
        with app.app_context():
            self.assertEqual(
                Obat.query.filter_by(nama="Obat Dokter Uji").count(),
                1,
            )
            self.assertEqual(
                ResepItem.query.filter_by(id=item_id).count(),
                1,
            )

    def test_new_rme_form_has_no_free_text_prescription_field(self):
        response = self.client_as(self.doctor_id).get(
            f"/pasien/{self.pasien_id}/rme/baru"
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('name="resep"', response.get_data(as_text=True))

    def test_send_creates_medication_before_medication_request(self):
        with app.app_context():
            rawat = db.session.get(RawatInap, self.rawat_id)
            rawat.pasien.satusehat_ihs_id = "patient-test"
            rawat.dokter.satusehat_ihs_id = "practitioner-test"
            rawat.satusehat_encounter_id = "encounter-test"
            obat = Obat(
                nama="Obat Uji",
                bentuk="Tablet",
                kekuatan="10 mg",
                kode_kfa="KFA-TEST-ORDER",
            )
            item = ResepItem(
                rawat=rawat,
                obat=obat,
                penulis_id=self.doctor_id,
                dosis=1,
                satuan_dosis="tablet",
                rute="oral",
                frekuensi=2,
                jumlah=10,
                waktu_order=datetime(2026, 12, 8, 10, 30),
            )
            db.session.add(item)
            db.session.commit()
            item_id = item.id

        config = {
            "organization_id": "organization-test",
            "client_id": "client-test",
            "client_secret": "secret-test",
            "auth_url": "https://example.test/token",
            "api_url": "https://example.test/fhir",
        }
        client = self.client_as(self.doctor_id)
        with patch("app.satusehat_config", return_value=config), \
                patch("app.get_access_token", return_value="token-test"), \
                patch("app._kirim_resource_satusehat",
                      side_effect=["medication-remote", "request-remote"]) as send:
            response = client.post(
                f"/resep/{item_id}/kirim-satusehat",
                data={"_csrf": "prescription-test-token"},
                follow_redirects=True,
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [call.args[0]["resourceType"] for call in send.call_args_list],
            ["Medication", "MedicationRequest"],
        )
        with app.app_context():
            item = db.session.get(ResepItem, item_id)
            self.assertEqual(item.satusehat_medication_id, "medication-remote")
            self.assertEqual(item.satusehat_medication_request_id, "request-remote")
            self.assertEqual(item.satusehat_status, "terkirim")

    def test_simulation_records_local_resources_without_network_calls(self):
        with app.app_context():
            rawat = db.session.get(RawatInap, self.rawat_id)
            item = ResepItem(
                rawat=rawat,
                obat=db.session.get(Obat, self.obat_id),
                penulis_id=self.doctor_id,
                dosis=1,
                satuan_dosis="tablet",
                rute="oral",
                frekuensi=2,
                jumlah=10,
            )
            db.session.add(item)
            db.session.commit()
            item_id = item.id

        client = self.client_as(self.doctor_id)
        with patch("app.get_access_token") as get_token, \
                patch("app.send_resource") as send_resource:
            response = client.post(
                f"/resep/{item_id}/simulasi-satusehat",
                data={"_csrf": "prescription-test-token"},
                follow_redirects=True,
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn(
            "Simulasikan pengiriman (lokal)",
            response.get_data(as_text=True),
        )
        self.assertIn("tidak ada data yang dikirim", response.get_data(as_text=True))
        get_token.assert_not_called()
        send_resource.assert_not_called()
        with app.app_context():
            item = db.session.get(ResepItem, item_id)
            self.assertEqual(item.satusehat_status, "simulasi")
            self.assertTrue(item.satusehat_medication_id.startswith("SIM-MED-"))
            self.assertTrue(item.satusehat_medication_request_id.startswith("SIM-MREQ-"))
            self.assertIn("tidak dikirim", item.satusehat_response)

    def test_simulation_does_not_replace_real_satusehat_status(self):
        with app.app_context():
            rawat = db.session.get(RawatInap, self.rawat_id)
            item = ResepItem(
                rawat=rawat,
                obat=db.session.get(Obat, self.obat_id),
                penulis_id=self.doctor_id,
                dosis=1,
                satuan_dosis="tablet",
                rute="oral",
                frekuensi=2,
                jumlah=10,
                satusehat_medication_id="medication-remote",
                satusehat_medication_request_id="request-remote",
                satusehat_status="terkirim",
            )
            db.session.add(item)
            db.session.commit()
            item_id = item.id

        response = self.client_as(self.doctor_id).post(
            f"/resep/{item_id}/simulasi-satusehat",
            data={"_csrf": "prescription-test-token"},
            follow_redirects=True,
        )

        self.assertIn("simulasi tidak mengubah statusnya", response.get_data(as_text=True))
        with app.app_context():
            item = db.session.get(ResepItem, item_id)
            self.assertEqual(item.satusehat_status, "terkirim")
            self.assertEqual(item.satusehat_medication_id, "medication-remote")
            self.assertEqual(item.satusehat_medication_request_id, "request-remote")


class AllergyWarningTests(unittest.TestCase):
    def test_matches_known_drug_class_and_ignores_no_allergy_text(self):
        obat = SimpleNamespace(
            nama="Amoksisilin", bentuk="Kapsul", kekuatan="500 mg"
        )
        self.assertIn("Potensi kecocokan", peringatan_alergi_obat("Penisilin", obat))
        self.assertIsNone(peringatan_alergi_obat("Tidak ada alergi obat", obat))
        self.assertIn("belum dirinci", peringatan_alergi_obat("Alergi obat", obat))


if __name__ == "__main__":
    unittest.main()
