"""Tes daftar kondisi pasien dan pencocokannya dengan bidang dokter spesialis."""
import unittest

from bidang import KONDISI_LAINNYA, bidang_kondisi, bidang_sesuai, gabung_diagnosa


class BidangTests(unittest.TestCase):
    def test_kondisi_dipetakan_ke_bidang(self):
        self.assertEqual(bidang_kondisi("Pneumonia"), "Pulmonologi (Paru)")
        self.assertEqual(bidang_kondisi("Stroke / lemah separuh badan"), "Neurologi (Saraf)")
        self.assertIsNone(bidang_kondisi("tidak ada di daftar"))

    def test_pasien_anak_diutamakan_ke_dokter_anak(self):
        self.assertEqual(bidang_sesuai("Pneumonia", umur=4), ["Anak", "Pulmonologi (Paru)"])
        self.assertEqual(bidang_sesuai("Pneumonia", umur=40), ["Pulmonologi (Paru)"])

    def test_gabung_diagnosa(self):
        self.assertEqual(gabung_diagnosa("Sesak napas", "batuk 3 hari"), "Sesak napas; batuk 3 hari")
        self.assertEqual(gabung_diagnosa("Sesak napas", ""), "Sesak napas")
        self.assertEqual(gabung_diagnosa(KONDISI_LAINNYA, "observasi pasca jatuh"), "observasi pasca jatuh")
