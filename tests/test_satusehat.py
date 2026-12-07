import unittest

from satusehat import build_observations


class BuildObservationsTests(unittest.TestCase):
    def setUp(self):
        self.data = {
            "waktu": "2026-12-07T09:30:00+07:00",
            "tekanan_darah": "120/80",
            "nadi": 76,
            "suhu": 36.7,
            "respirasi": 18,
            "spo2": 98,
            "berat_badan": 65.5,
            "tinggi_badan": 170,
            "pemeriksaan": "Keadaan umum baik, kesadaran compos mentis.",
        }

    def build(self, data=None):
        return build_observations(data or self.data, "patient-1", "practitioner-1",
                                  "encounter-1", "organization-1", 42)

    def test_maps_blood_pressure_and_other_vitals(self):
        resources = self.build()
        self.assertEqual(len(resources), 7)
            self.assertEqual(len(resources), 8)
        pressure = resources[0]
        self.assertEqual(pressure["code"]["coding"][0]["code"], "85354-9")
        self.assertEqual(pressure["component"][0]["valueQuantity"]["value"], 120)
        self.assertEqual(pressure["component"][1]["valueQuantity"]["value"], 80)
        self.assertEqual(resources[1]["valueQuantity"]["unit"], "beats/min")
        self.assertEqual(resources[0]["subject"]["reference"], "Patient/patient-1")
    self.assertEqual(resources[-1]["valueString"], self.data["pemeriksaan"])

    def test_requires_satusehat_references(self):
        with self.assertRaises(ValueError):
            build_observations(self.data, "", "practitioner-1", "encounter-1", "organization-1", 42)

    def test_rejects_malformed_blood_pressure(self):
        data = dict(self.data, tekanan_darah="120-80")
        with self.assertRaises(ValueError):
            self.build(data)


if __name__ == "__main__":
    unittest.main()