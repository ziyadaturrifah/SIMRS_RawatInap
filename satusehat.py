"""FHIR Observation construction and SATUSEHAT transport helpers."""
import json
import math
import os
from datetime import datetime
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


FHIR_PROFILE = "https://fhir.kemkes.go.id/r4/StructureDefinition/Observation"
VITALS_CATEGORY = {
    "coding": [{
        "system": "http://terminology.hl7.org/CodeSystem/observation-category",
        "code": "vital-signs",
        "display": "Vital Signs",
    }]
}


def build_observations(data, patient_id, practitioner_id, encounter_id, organization_id, rme_id):
    """Map available RME measurements to SATUSEHAT FHIR R4 Observations."""
    if not all((patient_id, practitioner_id, encounter_id, organization_id)):
        raise ValueError("IHS pasien, IHS praktisi, ID encounter, dan ID organisasi wajib tersedia.")

    common = {
        "resourceType": "Observation",
        "meta": {"profile": [FHIR_PROFILE]},
        "status": "final",
        "category": [VITALS_CATEGORY],
        "subject": {"reference": f"Patient/{patient_id}"},
        "encounter": {"reference": f"Encounter/{encounter_id}"},
        "performer": [
            {"reference": f"Practitioner/{practitioner_id}"},
            {"reference": f"Organization/{organization_id}"},
        ],
        "effectiveDateTime": data["waktu"],
        "identifier": [],
    }

    definitions = [
        ("nadi", "8867-4", "Heart rate", "beats/min", "/min"),
        ("suhu", "8310-5", "Body temperature", "Cel", "Cel"),
        ("respirasi", "9279-1", "Respiratory rate", "breaths/min", "/min"),
        ("spo2", "59408-5", "Oxygen saturation in Arterial blood", "%", "%"),
        ("berat_badan", "29463-7", "Body weight", "kg", "kg"),
        ("tinggi_badan", "8302-2", "Body height", "cm", "cm"),
    ]
    observations = []

    def add_observation(code, display, value):
        observation = dict(common)
        observation["code"] = {"coding": [{
            "system": "http://loinc.org", "code": code, "display": display,
        }]}
        observation["identifier"] = [{
            "system": f"http://sys-ids.kemkes.go.id/observation/{organization_id}",
            "value": f"rme-{rme_id}-{code}",
        }]
        observation.update(value)
        observations.append(observation)

    blood_pressure = (data.get("tekanan_darah") or "").strip()
    if blood_pressure:
        parts = blood_pressure.replace(" ", "").split("/")
        if len(parts) != 2:
            raise ValueError("Tekanan darah harus memakai format sistolik/diastolik, misalnya 120/80.")
        try:
            systolic, diastolic = (int(part) for part in parts)
        except ValueError as exc:
            raise ValueError("Nilai tekanan darah tidak valid.") from exc
        add_observation("85354-9", "Blood pressure panel", {
            "component": [
                {"code": {"coding": [{"system": "http://loinc.org", "code": "8480-6", "display": "Systolic blood pressure"}]},
                 "valueQuantity": {"value": systolic, "unit": "mmHg", "system": "http://unitsofmeasure.org", "code": "mm[Hg]"}},
                {"code": {"coding": [{"system": "http://loinc.org", "code": "8462-4", "display": "Diastolic blood pressure"}]},
                 "valueQuantity": {"value": diastolic, "unit": "mmHg", "system": "http://unitsofmeasure.org", "code": "mm[Hg]"}},
            ]
        })

    for field, code, display, unit, ucum in definitions:
        value = data.get(field)
        if value is not None and value != "":
            add_observation(code, display, {"valueQuantity": {
                "value": value, "unit": unit,
                "system": "http://unitsofmeasure.org", "code": ucum,
            }})

    physical_exam = (data.get("pemeriksaan") or "").strip()
    if physical_exam:
        add_observation("29545-1", "Physical findings Narrative", {
            "category": [{"coding": [{
                "system": "http://terminology.hl7.org/CodeSystem/observation-category",
                "code": "exam",
                "display": "Exam",
            }]}],
            "valueString": physical_exam,
        })

    if not observations:
        raise ValueError("RME ini belum memiliki hasil pemeriksaan fisik untuk dikirim.")
    return observations


def send_observation(observation, base_url, access_token, resource_id=None, timeout=20):
    """Create or update one Observation on the configured FHIR R4 endpoint."""
    if resource_id:
        observation["id"] = resource_id
    method = "PUT" if resource_id else "POST"
    suffix = f"/{resource_id}" if resource_id else ""
    url = f"{base_url.rstrip('/')}/Observation{suffix}"
    request = Request(url, data=json.dumps(observation).encode("utf-8"), method=method, headers={
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/fhir+json",
        "Accept": "application/fhir+json",
    })
    try:
        with urlopen(request, timeout=timeout) as response:
            result = json.loads(response.read().decode("utf-8"))
            return response.status, result
    except HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            body = json.dumps(json.loads(body), ensure_ascii=False)
        except (ValueError, TypeError):
            body = body[:2000]
        return exc.code, {"error": body}
    except (URLError, TimeoutError) as exc:
        return None, {"error": str(getattr(exc, "reason", exc))}


def get_access_token(client_id, client_secret, auth_url, timeout=20):
    """Get a client-credentials token without persisting the secret or token."""
    from base64 import b64encode

    request = Request(
        f"{auth_url.rstrip('/')}/accesstoken?grant_type=client_credentials",
        data=b"",
        method="POST",
        headers={
            "Authorization": "Basic " + b64encode(f"{client_id}:{client_secret}".encode()).decode(),
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        raise RuntimeError(f"Gagal memperoleh token SATUSEHAT: {exc}") from exc
    token = payload.get("access_token")
    if not token:
        raise RuntimeError("Respons SATUSEHAT tidak berisi access_token.")
    return token


def satusehat_config():
    """Read integration configuration; production must be selected explicitly."""
    environment = os.environ.get("SATUSEHAT_ENV", "sandbox").lower()
    if environment == "production":
        api_host = "https://api-satusehat.kemkes.go.id"
        auth_host = "https://api-satusehat.kemkes.go.id"
    else:
        api_host = "https://api-satusehat-stg.dto.kemkes.go.id"
        auth_host = "https://api-satusehat-stg.dto.kemkes.go.id"
    return {
        "environment": environment,
        "client_id": os.environ.get("SATUSEHAT_CLIENT_ID", "").strip(),
        "client_secret": os.environ.get("SATUSEHAT_CLIENT_SECRET", "").strip(),
        "organization_id": os.environ.get("SATUSEHAT_ORGANIZATION_ID", "").strip(),
        "api_url": os.environ.get("SATUSEHAT_FHIR_URL", f"{api_host}/fhir-r4/v1"),
        "auth_url": os.environ.get("SATUSEHAT_AUTH_URL", f"{auth_host}/oauth2/v1"),
    }

# --------------------------------------------------------------------------
# Encounter rawat inap (tahap Pendaftaran Kunjungan dan Pemulangan)
# --------------------------------------------------------------------------
# Kode di bawah diambil dari panduan rawat inap SATUSEHAT dan halaman resource Encounter.
# Sebelum dipakai dengan akun sandbox sungguhan, cocokkan lagi dengan dokumentasi terbaru:
# terutama kode kelas 3/VIP/VVIP dan sistem kode serviceClass.
ENCOUNTER_STATUS_MASUK = "in-progress"      # pasien sudah menempati kamar
ENCOUNTER_STATUS_PULANG = "finished"
ENCOUNTER_CLASS = {
    "system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
    "code": "IMP",
    "display": "inpatient encounter",
}
SERVICE_CLASS_URL = "https://fhir.kemkes.go.id/r4/StructureDefinition/ServiceClass"
SERVICE_CLASS_SYSTEM = "http://terminology.kemkes.go.id/CodeSystem/locationServiceClass-Inpatient"
UPGRADE_CLASS_SYSTEM = "http://terminology.kemkes.go.id/CodeSystem/locationUpgradeClass"
KELAS_SATUSEHAT = {             # kelas kamar di SIMRS -> (kode, display)
    "Kelas 1": ("1", "Kelas 1"),
    "Kelas 2": ("2", "Kelas 2"),
    "Kelas 3": ("3", "Kelas 3"),
    "VIP": ("vip", "Kelas VIP"),
    "VVIP": ("vvip", "Kelas VVIP"),
}
URUTAN_KELAS_SATUSEHAT = ["Kelas 3", "Kelas 2", "Kelas 1", "VIP", "VVIP"]   # rendah -> tinggi
UPGRADE_CLASS = {
    "kelas-tetap": "Kelas Tetap Perawatan",
    "naik-kelas": "Kenaikan Kelas Perawatan",
    "titip-rawat": "Titip Kelas Perawatan",
}
HL7_DISCHARGE = "http://terminology.hl7.org/CodeSystem/discharge-disposition"
KEMKES_DISCHARGE = "http://terminology.kemkes.go.id/CodeSystem/discharge-disposition"


def indikator_kelas(kelas_sebelumnya, kelas_sekarang):
    """Kode perubahan kelas saat pasien pindah kamar.

    Lokasi pertama dan kelas yang sama -> kelas-tetap. Pindah ke kelas lebih tinggi -> naik-kelas.
    Pindah ke kelas lebih rendah dianggap titip-rawat (misalnya kamar kelasnya penuh).
    """
    if not kelas_sebelumnya or kelas_sebelumnya == kelas_sekarang:
        return "kelas-tetap"
    urutan = URUTAN_KELAS_SATUSEHAT
    if kelas_sebelumnya in urutan and kelas_sekarang in urutan:
        if urutan.index(kelas_sekarang) > urutan.index(kelas_sebelumnya):
            return "naik-kelas"
    return "titip-rawat"


def cara_keluar(cara_pulang, lama_jam):
    """Petakan pilihan cara pulang SIMRS ke Encounter.hospitalization.dischargeDisposition."""
    peta = {
        "Sembuh": (HL7_DISCHARGE, "home", "Home"),
        "Membaik": (HL7_DISCHARGE, "home", "Home"),
        "Pulang atas permintaan sendiri": (HL7_DISCHARGE, "aadvice", "Left against advice"),
        "Dirujuk": (HL7_DISCHARGE, "other-hcf", "Other healthcare facility"),
    }
    if cara_pulang == "Meninggal":
        sistem, kode, tampil = ((KEMKES_DISCHARGE, "exp-lt48h", "Meninggal < 48 jam") if lama_jam < 48
                                else (KEMKES_DISCHARGE, "exp-gt48h", "Meninggal > 48 jam"))
    elif cara_pulang in peta:
        sistem, kode, tampil = peta[cara_pulang]
    else:
        return {"coding": [{"system": HL7_DISCHARGE, "code": "oth", "display": "Other"}],
                "text": cara_pulang or "Lainnya"}
    return {"coding": [{"system": sistem, "code": kode, "display": tampil}], "text": cara_pulang}


def build_encounter(data, organization_id):
    """Bentuk Encounter rawat inap dari data SIMRS yang sudah disiapkan app.py.

    data berisi: no_rawat, patient_id, patient_name, practitioner_id, practitioner_name,
    mulai (UTC, ISO 8601), selesai (UTC atau None), cara_pulang, lama_jam, dan
    lokasi = daftar {location_id, nama, kelas, mulai, selesai}, urut dari kamar pertama.
    Bila selesai terisi, Encounter dianggap ditutup (pasien pulang).
    """
    wajib = {
        "IHS Number pasien": data.get("patient_id"),
        "IHS Number dokter DPJP": data.get("practitioner_id"),
        "ID Organization rumah sakit": organization_id,
    }
    kosong = [nama for nama, nilai in wajib.items() if not nilai]
    kosong += [f"ID Location kamar {lok['nama']}" for lok in data["lokasi"] if not lok.get("location_id")]
    if kosong:
        raise ValueError("Data SATUSEHAT belum lengkap: " + ", ".join(dict.fromkeys(kosong)) + ".")
    if not data["lokasi"]:
        raise ValueError("Rawat inap ini belum punya riwayat kamar.")

    pulang = bool(data.get("selesai"))
    status = ENCOUNTER_STATUS_PULANG if pulang else ENCOUNTER_STATUS_MASUK

    lokasi, kelas_lalu = [], None
    for lok in data["lokasi"]:
        kode_kelas, tampil_kelas = KELAS_SATUSEHAT.get(lok["kelas"], (lok["kelas"].lower(), lok["kelas"]))
        upgrade = indikator_kelas(kelas_lalu, lok["kelas"])
        periode = {"start": lok["mulai"]}
        if lok.get("selesai"):
            periode["end"] = lok["selesai"]
        lokasi.append({
            "location": {"reference": f"Location/{lok['location_id']}", "display": lok["nama"]},
            "period": periode,
            "extension": [{
                "url": SERVICE_CLASS_URL,
                "extension": [
                    {"url": "value", "valueCodeableConcept": {"coding": [{
                        "system": SERVICE_CLASS_SYSTEM, "code": kode_kelas, "display": tampil_kelas}]}},
                    {"url": "upgradeClassIndicator", "valueCodeableConcept": {"coding": [{
                        "system": UPGRADE_CLASS_SYSTEM, "code": upgrade, "display": UPGRADE_CLASS[upgrade]}]}},
                ],
            }],
        })
        kelas_lalu = lok["kelas"]

    periode = {"start": data["mulai"]}
    if pulang:
        periode["end"] = data["selesai"]
    riwayat_status = [{"status": ENCOUNTER_STATUS_MASUK,
                       "period": dict(periode, **({"end": data["selesai"]} if pulang else {}))}]
    if pulang:
        riwayat_status.append({"status": ENCOUNTER_STATUS_PULANG,
                               "period": {"start": data["selesai"], "end": data["selesai"]}})

    encounter = {
        "resourceType": "Encounter",
        "identifier": [{
            "system": f"http://sys-ids.kemkes.go.id/encounter/{organization_id}",
            "value": data["no_rawat"],
        }],
        "status": status,
        "class": ENCOUNTER_CLASS,
        "subject": {"reference": f"Patient/{data['patient_id']}", "display": data.get("patient_name", "")},
        "participant": [{
            "type": [{"coding": [{
                "system": "http://terminology.hl7.org/CodeSystem/v3-ParticipationType",
                "code": "ATND", "display": "attender",
            }]}],
            "individual": {"reference": f"Practitioner/{data['practitioner_id']}",
                           "display": data.get("practitioner_name", "")},
            "period": dict(periode),
        }],
        "period": periode,
        "location": lokasi,
        "statusHistory": riwayat_status,
        "serviceProvider": {"reference": f"Organization/{organization_id}"},
    }
    if pulang:
        encounter["hospitalization"] = {
            "dischargeDisposition": cara_keluar(data.get("cara_pulang"), data.get("lama_jam", 0)),
        }
    return encounter


def send_resource(resource, base_url, access_token, resource_id=None, timeout=20):
    """Buat (POST) atau perbarui (PUT) satu resource FHIR apa pun, misalnya Encounter."""
    resource = dict(resource)
    if resource_id:
        resource["id"] = resource_id
    suffix = f"/{resource_id}" if resource_id else ""
    url = f"{base_url.rstrip('/')}/{resource['resourceType']}{suffix}"
    request = Request(url, data=json.dumps(resource).encode("utf-8"),
                      method="PUT" if resource_id else "POST", headers={
                          "Authorization": f"Bearer {access_token}",
                          "Content-Type": "application/fhir+json",
                          "Accept": "application/fhir+json",
                      })
    try:
        with urlopen(request, timeout=timeout) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        return exc.code, {"error": body[:2000]}
    except (URLError, TimeoutError) as exc:
        return None, {"error": str(getattr(exc, "reason", exc))}


def _lab_datetime(value):
    if not isinstance(value, datetime):
        raise ValueError("Waktu resource laboratorium tidak valid.")
    return value.isoformat() if value.tzinfo else value.strftime("%Y-%m-%dT%H:%M:%S+07:00")


def build_medication(obat, simulation=False):
    kode_kfa = (getattr(obat, "kode_kfa", None) or "").strip()
    if not kode_kfa and not simulation:
        raise ValueError("Kode KFA obat belum diisi.")
    if not all((getattr(obat, "nama", None), getattr(obat, "bentuk", None),
                getattr(obat, "kekuatan", None))):
        raise ValueError("Nama, bentuk, dan kekuatan obat wajib tersedia.")
    display = f"{obat.nama} {obat.kekuatan}"
    if kode_kfa:
        coding = {
            "system": "http://sys-ids.kemkes.go.id/kfa",
            "code": kode_kfa,
            "display": display,
        }
    else:
        obat_id = getattr(obat, "id", None)
        if not obat_id:
            raise ValueError("ID lokal obat wajib tersedia untuk simulasi.")
        coding = {
            "system": "urn:simrs:medication-catalog",
            "code": f"obat-{obat_id}",
            "display": display,
        }
    return {
        "resourceType": "Medication",
        "meta": {"profile": [
            "https://fhir.kemkes.go.id/r4/StructureDefinition/Medication"
        ]},
        "code": {
            "coding": [coding],
            "text": display,
        },
        "form": {"text": obat.bentuk},
        "status": "active",
    }


_MEDICATION_ROUTES = {
    "oral": ("26643006", "Oral route"),
    "intravena": ("47625008", "Intravenous route"),
    "intramuskular": ("78421000", "Intramuscular route"),
    "subkutan": ("34206005", "Subcutaneous route"),
    "topikal": ("6064005", "Topical route"),
    "inhalasi": ("447694001", "Inhalation route"),
    "rektal": ("37161004", "Rectal route"),
    "oftalmik": ("54485002", "Ophthalmic route"),
}
_MEDICATION_DOSE_UNITS = {
    "mg": "mg",
    "mcg": "ug",
    "g": "g",
    "mL": "mL",
    "IU": "[iU]",
    "tablet": "{tbl}",
    "kapsul": "{cap}",
    "tetes": "{drop}",
    "puff": "{puff}",
    "unit": "1",
}


def build_medication_request(resep, patient_id, encounter_id,
                             practitioner_id, organization_id, medication_id):
    references = {
        "IHS Number pasien": patient_id,
        "ID Encounter": encounter_id,
        "IHS Number dokter": practitioner_id,
        "ID Organization": organization_id,
        "ID Medication": medication_id,
    }
    missing = [label for label, value in references.items() if not value]
    if missing:
        raise ValueError("Referensi SATUSEHAT belum lengkap: " + ", ".join(missing) + ".")

    route = _MEDICATION_ROUTES.get((getattr(resep, "rute", "") or "").lower())
    if not route:
        raise ValueError("Rute pemberian obat tidak valid.")
    satuan = getattr(resep, "satuan_dosis", None)
    if satuan not in _MEDICATION_DOSE_UNITS:
        raise ValueError("Satuan dosis obat tidak valid.")
    try:
        dosis = float(resep.dosis)
        frekuensi = int(resep.frekuensi)
        jumlah = int(resep.jumlah)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Dosis, frekuensi, dan jumlah resep tidak valid.") from exc
    if not math.isfinite(dosis) or dosis <= 0 or frekuensi < 1 or jumlah < 1:
        raise ValueError("Dosis, frekuensi, dan jumlah resep harus lebih dari 0.")

    obat = resep.obat
    aturan = (getattr(resep, "aturan_pakai", None) or "").strip()
    instruksi = f"{dosis:g} {satuan}, {frekuensi} kali sehari"
    if aturan:
        instruksi += f". {aturan}"
    return {
        "resourceType": "MedicationRequest",
        "meta": {"profile": [
            "https://fhir.kemkes.go.id/r4/StructureDefinition/MedicationRequest"
        ]},
        "identifier": [{
            "system": f"http://sys-ids.kemkes.go.id/prescription/{organization_id}",
            "value": f"resep-{resep.id}",
        }],
        "status": "active",
        "intent": "order",
        "medicationReference": {
            "reference": f"Medication/{medication_id}",
            "display": f"{obat.nama} {obat.kekuatan}",
        },
        "subject": {"reference": f"Patient/{patient_id}"},
        "encounter": {"reference": f"Encounter/{encounter_id}"},
        "authoredOn": _lab_datetime(resep.waktu_order),
        "requester": {"reference": f"Practitioner/{practitioner_id}"},
        "dosageInstruction": [{
            "text": instruksi,
            "timing": {"repeat": {
                "frequency": frekuensi,
                "period": 1,
                "periodUnit": "d",
            }},
            "route": {
                "coding": [{
                    "system": "http://snomed.info/sct",
                    "code": route[0],
                    "display": route[1],
                }],
                "text": route[1],
            },
            "doseAndRate": [{
                "doseQuantity": {
                    "value": dosis,
                    "unit": satuan,
                    "system": "http://unitsofmeasure.org",
                    "code": _MEDICATION_DOSE_UNITS[satuan],
                }
            }],
            **({"patientInstruction": aturan} if aturan else {}),
        }],
        "dispenseRequest": {
            "quantity": {
                "value": jumlah,
                "unit": obat.bentuk,
            }
        },
    }


def _lab_code(order_lab):
    return {
        "coding": [{
            "system": "http://loinc.org",
            "code": order_lab.jenis_lab.kode_loinc,
            "display": order_lab.jenis_lab.nama,
        }],
        "text": order_lab.jenis_lab.nama,
    }


def _lab_references(order_lab, patient_ihs_id, encounter_id,
                    practitioner_id, organization_id):
    references = {
        "Patient": patient_ihs_id,
        "Encounter": encounter_id,
        "Practitioner": practitioner_id,
        "Organization": organization_id,
    }
    missing = [name for name, value in references.items() if not value]
    if missing:
        raise ValueError("Referensi SATUSEHAT belum lengkap: " + ", ".join(missing) + ".")
    if not order_lab.jenis_lab.kode_loinc:
        raise ValueError("Kode LOINC pemeriksaan laboratorium belum diisi.")
    return {
        "subject": {"reference": f"Patient/{patient_ihs_id}"},
        "encounter": {"reference": f"Encounter/{encounter_id}"},
        "practitioner": {"reference": f"Practitioner/{practitioner_id}"},
        "organization": {"reference": f"Organization/{organization_id}"},
    }


def build_service_request(order_lab, patient_ihs_id, encounter_id,
                          practitioner_id, organization_id):
    refs = _lab_references(
        order_lab, patient_ihs_id, encounter_id, practitioner_id, organization_id
    )
    return {
        "resourceType": "ServiceRequest",
        "identifier": [{
            "system": f"http://sys-ids.kemkes.go.id/servicerequest/{organization_id}",
            "value": f"lab-{order_lab.id}",
        }],
        "status": "completed" if order_lab.status == "selesai" else "active",
        "intent": "order",
        "category": [{
            "coding": [{
                "system": "http://snomed.info/sct",
                "code": "108252007",
                "display": "Laboratory procedure",
            }],
        }],
        "code": _lab_code(order_lab),
        "subject": refs["subject"],
        "encounter": refs["encounter"],
        "authoredOn": _lab_datetime(order_lab.waktu_order),
        "requester": refs["practitioner"],
        "performer": [refs["organization"]],
    }


def build_lab_observation(order_lab, patient_ihs_id, encounter_id,
                          practitioner_id, organization_id, service_request_id):
    if order_lab.hasil is None or order_lab.waktu_hasil is None:
        raise ValueError("Hasil dan waktu hasil harus tersedia untuk membuat Observation.")
    if not service_request_id:
        raise ValueError("ServiceRequest harus terkirim sebelum Observation.")
    refs = _lab_references(
        order_lab, patient_ihs_id, encounter_id, practitioner_id, organization_id
    )
    jenis = order_lab.jenis_lab
    resource = {
        "resourceType": "Observation",
        "identifier": [{
            "system": f"http://sys-ids.kemkes.go.id/observation/{organization_id}",
            "value": f"lab-{order_lab.id}-{jenis.kode_loinc}",
        }],
        "status": "final",
        "category": [{
            "coding": [{
                "system": "http://terminology.hl7.org/CodeSystem/observation-category",
                "code": "laboratory",
                "display": "Laboratory",
            }],
        }],
        "code": _lab_code(order_lab),
        "subject": refs["subject"],
        "encounter": refs["encounter"],
        "basedOn": [{"reference": f"ServiceRequest/{service_request_id}"}],
        "effectiveDateTime": _lab_datetime(order_lab.waktu_hasil),
        "issued": _lab_datetime(order_lab.waktu_hasil),
        "performer": [refs["practitioner"], refs["organization"]],
        "valueQuantity": {
            "value": order_lab.hasil,
            "unit": jenis.satuan,
            "system": "http://unitsofmeasure.org",
            "code": jenis.satuan,
        },
    }
    low, high = jenis.nilai_rujukan_min, jenis.nilai_rujukan_maks
    if low is not None or high is not None:
        reference_range = {}
        if low is not None:
            reference_range["low"] = {
                "value": low, "unit": jenis.satuan,
                "system": "http://unitsofmeasure.org", "code": jenis.satuan,
            }
        if high is not None:
            reference_range["high"] = {
                "value": high, "unit": jenis.satuan,
                "system": "http://unitsofmeasure.org", "code": jenis.satuan,
            }
        resource["referenceRange"] = [reference_range]
    return resource


def build_diagnostic_report(order_lab, patient_ihs_id, encounter_id,
                            observation_id, service_request_id,
                            practitioner_id, organization_id):
    if order_lab.hasil is None or order_lab.waktu_hasil is None:
        raise ValueError("Hasil dan waktu hasil harus tersedia untuk membuat DiagnosticReport.")
    if not observation_id or not service_request_id:
        raise ValueError("Observation dan ServiceRequest harus terkirim sebelum DiagnosticReport.")
    refs = _lab_references(
        order_lab, patient_ihs_id, encounter_id, practitioner_id, organization_id
    )
    waktu_hasil = _lab_datetime(order_lab.waktu_hasil)
    return {
        "resourceType": "DiagnosticReport",
        "identifier": [{
            "system": f"http://sys-ids.kemkes.go.id/diagnostic/{organization_id}",
            "value": f"lab-{order_lab.id}-{order_lab.jenis_lab.kode_loinc}",
        }],
        "status": "final",
        "category": [{
            "coding": [{
                "system": "http://terminology.hl7.org/CodeSystem/v2-0074",
                "code": "LAB",
                "display": "Laboratory",
            }],
        }],
        "code": _lab_code(order_lab),
        "subject": refs["subject"],
        "encounter": refs["encounter"],
        "basedOn": [{"reference": f"ServiceRequest/{service_request_id}"}],
        "effectiveDateTime": waktu_hasil,
        "issued": waktu_hasil,
        "performer": [refs["organization"]],
        "resultsInterpreter": [refs["practitioner"]],
        "result": [{"reference": f"Observation/{observation_id}"}],
    }


# --------------------------------------------------------------------------
# Diagnosis (Condition), Alergi (AllergyIntolerance), Resume Medis (Composition)
# --------------------------------------------------------------------------
from html import escape as _html_escape


def _get_val(obj, key, default=None):
    if isinstance(obj, dict):
        val = obj.get(key, default)
    else:
        val = getattr(obj, key, default)
    return default if val is None else val


def _fhir_datetime(value, fallback_now=False):
    if isinstance(value, datetime):
        return value.isoformat() if value.tzinfo else value.strftime("%Y-%m-%dT%H:%M:%S+07:00")
    if isinstance(value, str) and value.strip():
        return value.strip()
    if fallback_now:
        return datetime.now().strftime("%Y-%m-%dT%H:%M:%S+07:00")
    raise ValueError("Waktu pencatatan resource SATUSEHAT tidak valid.")


def build_condition(diagnosis, patient_id, encounter_id,
                    practitioner_id=None, organization_id=None):
    """Bentuk resource FHIR R4 Condition (diagnosis ICD-10 kunjungan) untuk SATUSEHAT."""
    wajib = {
        "IHS Number pasien": patient_id,
        "ID Encounter": encounter_id,
    }
    kosong = [nama for nama, nilai in wajib.items() if not nilai]
    if kosong:
        raise ValueError("Referensi SATUSEHAT belum lengkap: " + ", ".join(kosong) + ".")

    kode_icd = (_get_val(diagnosis, "kode_icd", "") or "").strip().upper()
    if not kode_icd:
        raise ValueError("Kode ICD-10 diagnosis wajib dipilih sebelum membentuk Condition.")
    diagnosa_teks = (_get_val(diagnosis, "diagnosa", "") or "").strip()
    nama_icd = (_get_val(diagnosis, "nama_icd", "") or diagnosa_teks or kode_icd).strip()
    waktu = _get_val(diagnosis, "waktu")
    record_id = _get_val(diagnosis, "id")
    patient_name = (_get_val(diagnosis, "patient_name", "") or "").strip()
    practitioner_name = (_get_val(diagnosis, "practitioner_name", "") or "").strip()

    subject = {"reference": f"Patient/{patient_id}"}
    if patient_name:
        subject["display"] = patient_name

    condition = {
        "resourceType": "Condition",
        "clinicalStatus": {
            "coding": [{
                "system": "http://terminology.hl7.org/CodeSystem/condition-clinical",
                "code": "active",
                "display": "Active",
            }],
        },
        "category": [{
            "coding": [{
                "system": "http://terminology.hl7.org/CodeSystem/condition-category",
                "code": "encounter-diagnosis",
                "display": "Encounter Diagnosis",
            }],
        }],
        "code": {
            "coding": [{
                "system": "http://hl7.org/fhir/sid/icd-10",
                "code": kode_icd,
                "display": nama_icd,
            }],
            "text": diagnosa_teks or nama_icd,
        },
        "subject": subject,
        "encounter": {"reference": f"Encounter/{encounter_id}"},
        "recordedDate": _fhir_datetime(waktu, fallback_now=True),
    }
    if organization_id and record_id:
        condition["identifier"] = [{
            "system": f"http://sys-ids.kemkes.go.id/condition/{organization_id}",
            "value": f"cond-{record_id}",
        }]
    if practitioner_id:
        recorder = {"reference": f"Practitioner/{practitioner_id}"}
        if practitioner_name:
            recorder["display"] = practitioner_name
        condition["recorder"] = recorder
    return condition


def send_condition(condition, base_url, access_token, resource_id=None, timeout=20):
    """Kirim (POST) atau perbarui (PUT) satu resource Condition ke endpoint SATUSEHAT."""
    return send_resource(condition, base_url, access_token, resource_id=resource_id, timeout=timeout)


_ALLERGY_CATEGORIES = {"food", "medication", "environment", "biologic"}
_ALLERGY_SEVERITY_MAP = {
    "ringan": ("low", "mild"),
    "sedang": ("low", "moderate"),
    "berat": ("high", "severe"),
}


def build_allergy(alergi, patient_id, practitioner_id, organization_id,
                  encounter_id=None, simulation=False):
    """Bentuk resource FHIR R4 AllergyIntolerance terstruktur (SNOMED CT / KFA)."""
    wajib = {
        "IHS Number pasien": patient_id,
        "IHS Number praktisi": practitioner_id,
        "ID Organization": organization_id,
    }
    kosong = [nama for nama, nilai in wajib.items() if not nilai]
    if kosong:
        raise ValueError("Referensi SATUSEHAT belum lengkap: " + ", ".join(kosong) + ".")

    zat = (_get_val(alergi, "zat", "") or "").strip()
    if not zat:
        raise ValueError("Nama zat pemicu alergi wajib diisi.")
    kategori = (_get_val(alergi, "kategori", "medication") or "").strip().lower()
    if kategori not in _ALLERGY_CATEGORIES:
        raise ValueError("Kategori alergi tidak valid (gunakan medication, food, atau environment).")
    keparahan = (_get_val(alergi, "tingkat_keparahan", "sedang") or "").strip().lower()
    if keparahan not in _ALLERGY_SEVERITY_MAP:
        raise ValueError("Tingkat keparahan alergi tidak valid (gunakan ringan, sedang, atau berat).")

    kode_zat = (_get_val(alergi, "kode_zat", "") or "").strip()
    sistem_kode = (_get_val(alergi, "sistem_kode", "") or "http://snomed.info/sct").strip()
    display_kode = (_get_val(alergi, "display_kode", "") or zat).strip()
    alergi_id = _get_val(alergi, "id", 1)

    if not kode_zat and not simulation:
        raise ValueError("Kode SNOMED CT / KFA alergen wajib diisi untuk pengiriman SATUSEHAT.")
    if kode_zat:
        coding = {
            "system": sistem_kode,
            "code": kode_zat,
            "display": display_kode,
        }
    else:
        coding = {
            "system": "urn:simrs:allergy-catalog",
            "code": f"alergi-{alergi_id}",
            "display": zat,
        }

    criticality, severity_code = _ALLERGY_SEVERITY_MAP[keparahan]
    reaksi = (_get_val(alergi, "reaksi", "") or "").strip()
    waktu = _get_val(alergi, "dicatat_pada")
    patient_name = (_get_val(alergi, "patient_name", "") or "").strip()
    practitioner_name = (_get_val(alergi, "practitioner_name", "") or "").strip()

    patient_ref = {"reference": f"Patient/{patient_id}"}
    if patient_name:
        patient_ref["display"] = patient_name
    recorder_ref = {"reference": f"Practitioner/{practitioner_id}"}
    if practitioner_name:
        recorder_ref["display"] = practitioner_name

    resource = {
        "resourceType": "AllergyIntolerance",
        "identifier": [{
            "system": f"http://sys-ids.kemkes.go.id/allergy/{organization_id}",
            "use": "official",
            "value": f"alergi-{alergi_id}",
        }],
        "clinicalStatus": {
            "coding": [{
                "system": "http://terminology.hl7.org/CodeSystem/allergyintolerance-clinical",
                "code": "active",
                "display": "Active",
            }],
        },
        "verificationStatus": {
            "coding": [{
                "system": "http://terminology.hl7.org/CodeSystem/allergyintolerance-verification",
                "code": "confirmed",
                "display": "Confirmed",
            }],
        },
        "category": [kategori],
        "criticality": criticality,
        "code": {
            "coding": [coding],
            "text": f"{zat} ({reaksi})" if reaksi else zat,
        },
        "patient": patient_ref,
        "recordedDate": _fhir_datetime(waktu, fallback_now=True),
        "recorder": recorder_ref,
    }
    if encounter_id:
        resource["encounter"] = {"reference": f"Encounter/{encounter_id}"}
    if reaksi:
        resource["reaction"] = [{
            "manifestation": [{"text": reaksi}],
            "severity": severity_code,
        }]
    return resource


def send_allergy(allergy, base_url, access_token, resource_id=None, timeout=20):
    """Kirim (POST) atau perbarui (PUT) satu resource AllergyIntolerance ke endpoint SATUSEHAT."""
    return send_resource(allergy, base_url, access_token, resource_id=resource_id, timeout=timeout)


def _xhtml_div(items):
    if isinstance(items, str):
        lines = [items.strip()] if items.strip() else []
    else:
        lines = [str(x).strip() for x in (items or []) if str(x).strip()]
    if not lines:
        return '<div xmlns="http://www.w3.org/1999/xhtml"><p>Tidak ada catatan.</p></div>'
    if len(lines) == 1:
        return f'<div xmlns="http://www.w3.org/1999/xhtml"><p>{_html_escape(lines[0])}</p></div>'
    li = "".join(f"<li>{_html_escape(line)}</li>" for line in lines)
    return f'<div xmlns="http://www.w3.org/1999/xhtml"><ul>{li}</ul></div>'


def build_composition(data, patient_id, encounter_id, practitioner_id, organization_id):
    """Bentuk resource FHIR R4 Composition (Resume Medis Rawat Inap / Discharge Summary, LOINC 18842-5)."""
    wajib = {
        "IHS Number pasien": patient_id,
        "ID Encounter": encounter_id,
        "IHS Number dokter DPJP": practitioner_id,
        "ID Organization": organization_id,
    }
    kosong = [nama for nama, nilai in wajib.items() if not nilai]
    if kosong:
        raise ValueError("Referensi SATUSEHAT belum lengkap: " + ", ".join(kosong) + ".")

    no_rawat = (_get_val(data, "no_rawat", "") or "").strip()
    if not no_rawat:
        raise ValueError("Nomor rawat inap wajib tersedia untuk membentuk Composition.")

    raw_dx = _get_val(data, "diagnosis", []) or []
    dx_texts, dx_entries = [], []
    for item in raw_dx:
        if isinstance(item, dict):
            kode = (item.get("kode") or "").strip()
            nama = (item.get("nama") or "").strip()
            label = f"{kode} - {nama}" if kode and nama else (nama or kode)
            if label:
                dx_texts.append(label)
            cid = (item.get("condition_id") or "").strip()
            if cid and not cid.startswith("SIM-"):
                dx_entries.append({"reference": f"Condition/{cid}", "display": label})
        elif str(item).strip():
            dx_texts.append(str(item).strip())
    if not dx_texts:
        raise ValueError("Resume medis wajib memuat minimal satu diagnosis.")

    tindakan = _get_val(data, "tindakan", []) or []
    ringkasan = (_get_val(data, "ringkasan_pulang", "") or "").strip()
    cara_pulang = (_get_val(data, "cara_pulang", "") or "").strip()
    ringkasan_items = []
    if cara_pulang:
        ringkasan_items.append(f"Cara keluar: {cara_pulang}")
    if ringkasan:
        ringkasan_items.append(ringkasan)

    raw_obat = _get_val(data, "obat_pulang", []) or []
    obat_texts, obat_entries = [], []
    for item in raw_obat:
        if isinstance(item, dict):
            teks = (item.get("teks") or "").strip()
            if teks:
                obat_texts.append(teks)
            mreq_id = (item.get("medication_request_id") or "").strip()
            if mreq_id and not mreq_id.startswith("SIM-"):
                obat_entries.append({"reference": f"MedicationRequest/{mreq_id}", "display": teks})
        elif str(item).strip():
            obat_texts.append(str(item).strip())

    patient_name = (_get_val(data, "patient_name", "") or "").strip()
    practitioner_name = (_get_val(data, "practitioner_name", "") or "").strip()
    waktu = _get_val(data, "waktu")

    subject = {"reference": f"Patient/{patient_id}"}
    if patient_name:
        subject["display"] = patient_name
    author = {"reference": f"Practitioner/{practitioner_id}"}
    if practitioner_name:
        author["display"] = practitioner_name

    sec_dx = {
        "title": "Diagnosis Pulang",
        "code": {"coding": [{"system": "http://loinc.org", "code": "11535-2", "display": "Hospital discharge DX"}]},
        "text": {"status": "additional", "div": _xhtml_div(dx_texts)},
    }
    if dx_entries:
        sec_dx["entry"] = dx_entries

    sec_proc = {
        "title": "Tindakan dan Prosedur Medis",
        "code": {"coding": [{"system": "http://loinc.org", "code": "47519-4", "display": "History of Procedures Document"}]},
        "text": {"status": "additional", "div": _xhtml_div(tindakan)},
    }

    sec_summary = {
        "title": "Ringkasan Pulang dan Instruksi Tindak Lanjut",
        "code": {"coding": [{"system": "http://loinc.org", "code": "8653-8", "display": "Hospital Discharge instructions"}]},
        "text": {"status": "additional", "div": _xhtml_div(ringkasan_items)},
    }

    sec_meds = {
        "title": "Obat Selama Rawat dan Obat Pulang",
        "code": {"coding": [{"system": "http://loinc.org", "code": "10183-2", "display": "Hospital discharge medications"}]},
        "text": {"status": "additional", "div": _xhtml_div(obat_texts)},
    }
    if obat_entries:
        sec_meds["entry"] = obat_entries

    judul = f"Resume Medis Rawat Inap - {patient_name}" if patient_name else "Resume Medis Rawat Inap"
    return {
        "resourceType": "Composition",
        "identifier": {
            "system": f"http://sys-ids.kemkes.go.id/composition/{organization_id}",
            "value": f"resume-{no_rawat}",
        },
        "status": "final",
        "type": {
            "coding": [{
                "system": "http://loinc.org",
                "code": "18842-5",
                "display": "Discharge summary",
            }],
        },
        "category": [{
            "coding": [{
                "system": "http://loinc.org",
                "code": "LP173421-1",
                "display": "Report",
            }],
        }],
        "subject": subject,
        "encounter": {"reference": f"Encounter/{encounter_id}"},
        "date": _fhir_datetime(waktu, fallback_now=True),
        "author": [author],
        "title": judul,
        "custodian": {"reference": f"Organization/{organization_id}"},
        "section": [sec_dx, sec_proc, sec_summary, sec_meds],
    }


def send_composition(composition, base_url, access_token, resource_id=None, timeout=20):
    """Kirim (POST) atau perbarui (PUT) satu resource Composition ke endpoint SATUSEHAT."""
    return send_resource(composition, base_url, access_token, resource_id=resource_id, timeout=timeout)

