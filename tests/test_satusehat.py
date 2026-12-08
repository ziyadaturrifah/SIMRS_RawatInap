import unittest
from datetime import datetime
from types import SimpleNamespace

from satusehat import (
    build_diagnostic_report,
    build_lab_observation,
    build_observations,
    build_service_request,
)


def buat_order(status="selesai", hasil=14.2):
    jenis = SimpleNamespace(
        nama="Hemoglobin",
        kode_loinc="718-7",
        satuan="g/dL",
        nilai_rujukan_min=12,
        nilai_rujukan_maks=17,
    )
    return SimpleNamespace(
        id=1,
        jenis_lab=jenis,
        status=status,
        hasil=hasil,
        waktu_order=datetime(2026, 12, 8, 10, 0),
        waktu_hasil=datetime(2026, 12, 8, 11, 0),
    )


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


class BuildLabResourcesTests(unittest.TestCase):
    def test_build_service_request_uses_encounter_and_loinc(self):
        resource = build_service_request(
            buat_order("menunggu"), "patient-1", "encounter-1",
            "practitioner-1", "organization-1",
        )

        self.assertEqual(resource["resourceType"], "ServiceRequest")
        self.assertEqual(resource["status"], "active")
        self.assertEqual(resource["subject"]["reference"], "Patient/patient-1")
        self.assertEqual(resource["encounter"]["reference"], "Encounter/encounter-1")
        self.assertEqual(resource["code"]["coding"][0]["code"], "718-7")

    def test_build_observation_includes_range_and_service_request(self):
        resource = build_lab_observation(
            buat_order(hasil=18), "patient-1", "encounter-1",
            "practitioner-1", "organization-1", "service-1",
        )

        self.assertEqual(resource["valueQuantity"]["value"], 18)
        self.assertEqual(resource["referenceRange"][0]["low"]["value"], 12)
        self.assertEqual(resource["referenceRange"][0]["high"]["value"], 17)
        self.assertEqual(resource["basedOn"][0]["reference"], "ServiceRequest/service-1")

    def test_build_diagnostic_report_links_observation(self):
        resource = build_diagnostic_report(
            buat_order(), "patient-1", "encounter-1", "observation-1",
            "service-1", "practitioner-1", "organization-1",
        )

        self.assertEqual(resource["resourceType"], "DiagnosticReport")
        self.assertEqual(resource["result"][0]["reference"], "Observation/observation-1")
        self.assertEqual(resource["basedOn"][0]["reference"], "ServiceRequest/service-1")

    def test_build_observation_requires_saved_result(self):
        with self.assertRaises(ValueError):
            build_lab_observation(
                buat_order(hasil=None), "patient-1", "encounter-1",
                "practitioner-1", "organization-1", "service-1",
            )


if __name__ == "__main__":
    unittest.main()
