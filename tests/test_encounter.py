"""Tes build_encounter() tanpa jaringan: admisi, pindah kamar, dan pemulangan."""
import unittest

from satusehat import build_encounter, cara_keluar, indikator_kelas


class BuildEncounterTests(unittest.TestCase):
    def setUp(self):
        self.data = {
            "no_rawat": "RI-20261208-001",
            "patient_id": "P02478375538",
            "patient_name": "Siti Aminah",
            "practitioner_id": "N10000001",
            "practitioner_name": "dr. Andi Prasetyo, Sp.PD",
            "mulai": "2026-12-08T01:00:00+00:00",
            "selesai": None,
            "cara_pulang": None,
            "lama_jam": 5,
            "lokasi": [{"location_id": "loc-melati", "nama": "Melati 202 / Bed 2", "kelas": "Kelas 1",
                        "mulai": "2026-12-08T01:00:00+00:00", "selesai": None}],
        }

    def test_admisi_menghasilkan_encounter_rawat_inap_berjalan(self):
        e = build_encounter(self.data, "org-1")
        self.assertEqual(e["resourceType"], "Encounter")
        self.assertEqual(e["status"], "in-progress")
        self.assertEqual(e["class"]["code"], "IMP")
        self.assertEqual(e["subject"]["reference"], "Patient/P02478375538")
        self.assertEqual(e["participant"][0]["individual"]["reference"], "Practitioner/N10000001")
        self.assertEqual(e["identifier"][0]["system"], "http://sys-ids.kemkes.go.id/encounter/org-1")
        self.assertEqual(e["identifier"][0]["value"], "RI-20261208-001")
        self.assertNotIn("end", e["period"])
        self.assertNotIn("hospitalization", e)
        kelas = e["location"][0]["extension"][0]["extension"]
        self.assertEqual(kelas[0]["valueCodeableConcept"]["coding"][0]["code"], "1")
        self.assertEqual(kelas[1]["valueCodeableConcept"]["coding"][0]["code"], "kelas-tetap")

    def test_pindah_kamar_menutup_lokasi_lama_dan_menandai_naik_kelas(self):
        self.data["lokasi"][0]["selesai"] = "2026-12-09T03:00:00+00:00"
        self.data["lokasi"].append({"location_id": "loc-anggrek", "nama": "Anggrek 101 / Bed 1", "kelas": "VIP",
                                    "mulai": "2026-12-09T03:00:00+00:00", "selesai": None})
        e = build_encounter(self.data, "org-1")
        self.assertEqual(len(e["location"]), 2)
        self.assertEqual(e["location"][0]["period"]["end"], "2026-12-09T03:00:00+00:00")
        self.assertNotIn("end", e["location"][1]["period"])
        upgrade = e["location"][1]["extension"][0]["extension"][1]["valueCodeableConcept"]["coding"][0]["code"]
        self.assertEqual(upgrade, "naik-kelas")

    def test_pemulangan_menutup_kunjungan(self):
        self.data.update(selesai="2026-12-10T05:00:00+00:00", cara_pulang="Membaik", lama_jam=52)
        self.data["lokasi"][0]["selesai"] = "2026-12-10T05:00:00+00:00"
        e = build_encounter(self.data, "org-1")
        self.assertEqual(e["status"], "finished")
        self.assertEqual(e["period"]["end"], "2026-12-10T05:00:00+00:00")
        self.assertEqual(e["participant"][0]["period"]["end"], "2026-12-10T05:00:00+00:00")
        self.assertEqual(e["hospitalization"]["dischargeDisposition"]["coding"][0]["code"], "home")
        self.assertEqual([h["status"] for h in e["statusHistory"]], ["in-progress", "finished"])

    def test_wajib_ada_ihs_dan_location(self):
        self.data["practitioner_id"] = None
        self.data["lokasi"][0]["location_id"] = None
        with self.assertRaises(ValueError) as ctx:
            build_encounter(self.data, "org-1")
        self.assertIn("IHS Number dokter DPJP", str(ctx.exception))
        self.assertIn("ID Location kamar", str(ctx.exception))

    def test_pemetaan_cara_pulang(self):
        kode = lambda cara, jam=10: cara_keluar(cara, jam)["coding"][0]["code"]
        self.assertEqual(kode("Sembuh"), "home")
        self.assertEqual(kode("Pulang atas permintaan sendiri"), "aadvice")
        self.assertEqual(kode("Dirujuk"), "other-hcf")
        self.assertEqual(kode("Meninggal", 20), "exp-lt48h")
        self.assertEqual(kode("Meninggal", 72), "exp-gt48h")
        self.assertEqual(kode("Lainnya"), "oth")

    def test_indikator_kelas(self):
        self.assertEqual(indikator_kelas(None, "Kelas 2"), "kelas-tetap")
        self.assertEqual(indikator_kelas("Kelas 2", "Kelas 2"), "kelas-tetap")
        self.assertEqual(indikator_kelas("Kelas 3", "Kelas 1"), "naik-kelas")
        self.assertEqual(indikator_kelas("VIP", "Kelas 2"), "titip-rawat")


if __name__ == "__main__":
    unittest.main()
