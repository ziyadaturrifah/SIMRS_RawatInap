import os
import unittest
from types import SimpleNamespace

from flask import g

os.environ["DATABASE_URL"] = "sqlite://"

from app import IZIN, JenisLab, OrderLab, RawatInap, User, app, bisa, db


class LabPermissionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.config.update(TESTING=True)
        with app.app_context():
            cls.admin_id = User.query.filter_by(role="admin").first().id
            cls.doctor_id = User.query.filter_by(role="dokter").first().id
            cls.nurse_id = User.query.filter_by(role="perawat").first().id
            cls.rawat_id = RawatInap.query.filter_by(status="dirawat").first().id
            cls.jenis_lab_id = JenisLab.query.filter_by(kode_loinc="718-7").first().id

    def client_as(self, user_id):
        client = app.test_client()
        with client.session_transaction() as session:
            session["user_id"] = user_id
            session["_csrf"] = "lab-test-token"
        return client

    def test_permission_matrix(self):
        self.assertEqual(IZIN["order_lab"], frozenset({"dokter"}))
        self.assertEqual(IZIN["isi_hasil_lab"], frozenset({"perawat", "admin"}))
        self.assertTrue({"dokter", "perawat"}.issubset(IZIN["lihat_hasil_lab"]))

        with app.test_request_context("/"):
            g.user = SimpleNamespace(role="perawat")
            self.assertTrue(bisa("lihat_hasil_lab"))
            self.assertFalse(bisa("order_lab"))
            self.assertFalse(bisa("unknown_action"))

    def test_server_rejects_roles_without_lab_permission(self):
        order = self.client_as(self.nurse_id).post(
            f"/rawat-inap/{self.rawat_id}/lab/order",
            data={"_csrf": "lab-test-token", "jenis_lab_ids": [str(self.jenis_lab_id)]},
        )
        result = self.client_as(self.doctor_id).post(
            "/order-lab/1/hasil",
            data={"_csrf": "lab-test-token", "hasil": "18"},
        )

        self.assertEqual(order.status_code, 403)
        self.assertEqual(result.status_code, 403)

    def test_doctor_orders_nurse_saves_and_abnormal_result_is_displayed(self):
        doctor = self.client_as(self.doctor_id)
        detail = doctor.get(f"/rawat-inap/{self.rawat_id}")
        self.assertEqual(detail.status_code, 200)
        self.assertIn(b"Buat order pemeriksaan", detail.data)

        order_response = doctor.post(
            f"/rawat-inap/{self.rawat_id}/lab/order",
            data={"_csrf": "lab-test-token", "jenis_lab_ids": [str(self.jenis_lab_id)]},
        )
        self.assertEqual(order_response.status_code, 302)

        with app.app_context():
            order_id = OrderLab.query.filter_by(
                rawat_id=self.rawat_id, jenis_lab_id=self.jenis_lab_id
            ).one().id

        nurse = self.client_as(self.nurse_id)
        result_response = nurse.post(
            f"/order-lab/{order_id}/hasil",
            data={"_csrf": "lab-test-token", "hasil": "18"},
        )
        self.assertEqual(result_response.status_code, 302)

        with app.app_context():
            order = db.session.get(OrderLab, order_id)
            self.assertEqual(order.status, "selesai")
            self.assertTrue(order.abnormal)

        detail_with_result = nurse.get(f"/rawat-inap/{self.rawat_id}")
        self.assertEqual(detail_with_result.status_code, 200)
        self.assertIn(b"Di luar rentang normal", detail_with_result.data)


if __name__ == "__main__":
    unittest.main()
