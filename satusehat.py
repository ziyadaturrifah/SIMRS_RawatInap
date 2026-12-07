"""FHIR Observation construction and SATUSEHAT transport helpers."""
import json
import os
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