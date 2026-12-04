"""
Kinetic OS – Async AI / ML Inference Pipeline (Prototype Exhibition Engine)
Simulates Celery + PyTorch CPU inference across the 5 blueprint modules:
  1. Acoustic Compressor Diagnosis (MFCC + 1D-CNN)
  2. Visual Error-Code & PCB Triage (YOLOv8 + LED Classifier)
  3. Invoice & Serial-Number OCR (Donut / TrOCR + Regex)
  4. Predictive Failure Engine (XGBoost / LightGBM + Weibull Hazard Rate)
  5. Dynamic Labour & Parts Pricing (Multi-variable Regression + 3% Warranty Reserve)
"""

import json
import math
import re
import threading
import time
from datetime import datetime

from .db import get_connection


def simulate_nameplate_ocr(filename="", text_hint=""):
    """
    Simulates Module 3 (Donut / TrOCR + regex fallback) on an uploaded invoice or nameplate.
    Extracts Brand, Model, Serial Number, and Mfg Year from filename/hint or returns clean OCR sample.
    """
    combined = f"{filename} {text_hint}".strip()
    brand = "Daikin"
    for candidate in ["Daikin", "LG", "Samsung", "Voltas", "Blue Star"]:
        if candidate.lower() in combined.lower():
            brand = candidate
            break

    serial_match = re.search(r"([A-Z]{2,4}-[A-Z0-9]{2,6}-\d{3,6})", combined.upper())
    serial_number = serial_match.group(1) if serial_match else f"{brand[:3].upper()}-INV-{int(time.time()) % 90000 + 10000}"

    year_match = re.search(r"\b(201\d|202[0-6])\b", combined)
    mfg_year = int(year_match.group(1)) if year_match else 2024

    model_defaults = {
        "Daikin": "FTKM50TV16U (1.5 Ton Inverter)",
        "LG": "RS-Q19YNZE (Dual Inverter 1.5T)",
        "Samsung": "AR18CY5ZAWK (WindFree 1.5T)",
        "Voltas": "183V Vectra Pearl (1.5 Ton)",
        "Blue Star": "IC518YNU (1.5 Ton 5-Star)",
    }

    return {
        "engine": "Donut / TrOCR (Blueprint Target: 96.0% field accuracy)",
        "confidence": 96.2,
        "extracted": {
            "brand_name": brand,
            "model": model_defaults.get(brand, "1.5 Ton Inverter Split AC"),
            "serial_number": serial_number,
            "mfg_year": mfg_year,
        },
        "note": "Prototype OCR simulation. Confirm or adjust fields before creating asset UUID.",
    }


def _select_triage_profile(symptom, description, brand_name, has_audio, has_photo):
    text = f"{symptom} {description}".lower()

    # Determine acoustic & visual diagnosis + confidence
    if "burn" in text or "pcb" in text or "power" in text or "e1" in text or "trip" in text:
        acoustic_class = "normal"
        acoustic_conf = 84.0 if has_audio else 68.0
        visual_fault = "PCB relay / IPM burn trace & error LED blink"
        visual_conf = 90.5 if has_photo else 76.0
        sku_map = {"Daikin": "SKU-DKN-PCB01", "Samsung": "SKU-SAM-PCB22"}
        recommended_sku = sku_map.get(brand_name, "SKU-DKN-PCB01")
    elif "noise" in text or "hum" in text or "vibrat" in text or "rattle" in text or "compressor" in text:
        acoustic_class = "bearing_wear" if "rattle" in text or "bearing" in text else "piston_slap"
        acoustic_conf = 88.4 if has_audio else 74.0
        visual_fault = "No PCB burn; start-capacitor / fan mount stress"
        visual_conf = 87.0 if has_photo else 79.0
        sku_map = {"Voltas": "SKU-VLT-FAN08", "LG": "SKU-LG-BLW12"}
        recommended_sku = sku_map.get(brand_name, "SKU-DKN-CAP35")
    elif "sensor" in text or "ch05" in text or "thermistor" in text or "frost" in text or "cool" in text:
        acoustic_class = "normal"
        acoustic_conf = 89.5 if has_audio else 82.0
        visual_fault = "Error display / thermistor drift detected"
        visual_conf = 91.2 if has_photo else 84.5
        sku_map = {"LG": "SKU-LG-SNS09", "Daikin": "SKU-DKN-CAP35"}
        recommended_sku = sku_map.get(brand_name, "SKU-DKN-CAP35")
    else:
        # Ambiguous / indeterminate symptom without media
        acoustic_class = "normal"
        acoustic_conf = 44.0 if not has_audio else 62.0
        visual_fault = "Inconclusive LED / external symptom"
        visual_conf = 42.0 if not has_photo else 61.0
        recommended_sku = "SKU-DKN-CAP35"

    if not has_audio and not has_photo and ("unknown" in text or "strange" in text or len(text.strip()) < 14):
        overall_conf = 43.5
    else:
        overall_conf = round((acoustic_conf * 0.45) + (visual_conf * 0.55), 1)

    return acoustic_class, acoustic_conf, visual_fault, visual_conf, overall_conf, recommended_sku


def compute_confidence_gate(confidence):
    if confidence >= 85.0:
        return {
            "tier": "HIGH DETERMINISM",
            "min_skill": "L1",
            "action": "Pre-order verified part and dispatch technician carrying it.",
        }
    if confidence >= 50.0:
        return {
            "tier": "PROBABILISTIC",
            "min_skill": "L2",
            "action": "Request extra audio/photo; dispatch technician with multi-part diagnostic kit.",
        }
    return {
        "tier": "INDETERMINATE",
        "min_skill": "L3",
        "action": "No automated part pre-order; dispatch Level-3 master diagnostic technician.",
    }


def compute_lei_decision(mfg_year, repair_count, part_platform_price, resale_value):
    """
    Lifecycle Efficiency Index (LEI) decision rule from Page 2 Section 4:
      < 0.45: REPAIR
      0.45 - 0.70: CONDITIONAL_REPAIR
      > 0.70: REPLACE_BUYBACK
    """
    age = max(1, datetime.now().year - int(mfg_year or 2024))
    cost_ratio = (part_platform_price + 650) / max(resale_value, 8000)
    lei = min(0.95, round(0.06 * age + 0.08 * repair_count + 0.55 * cost_ratio, 2))
    if lei < 0.45:
        decision = "REPAIR"
    elif lei <= 0.70:
        decision = "CONDITIONAL_REPAIR"
    else:
        decision = "REPLACE_BUYBACK"
    return lei, decision


def run_ai_pipeline(job_id, request_id):
    """Background worker simulating Celery + PyTorch CPU inference."""
    time.sleep(1.1)  # Realistic non-blocking async processing delay

    conn = get_connection()
    try:
        conn.execute("UPDATE ai_jobs SET status = 'RUNNING' WHERE job_id = ?", (job_id,))
        conn.commit()

        req = conn.execute("SELECT * FROM service_requests WHERE id = ?", (request_id,)).fetchone()
        if not req:
            return

        asset = conn.execute("SELECT * FROM assets WHERE asset_uuid = ?", (req["asset_uuid"],)).fetchone()
        society = conn.execute("SELECT * FROM societies WHERE id = ?", (asset["society_id"],)).fetchone()
        user = conn.execute("SELECT * FROM users WHERE id = ?", (req["user_id"],)).fetchone()

        dpp_doc = json.loads(asset["dpp_json"])
        repair_count = len(dpp_doc.get("maintenance_genealogy", []))
        has_audio = bool(req["audio_filename"])
        has_photo = bool(req["photo_filename"])

        acoustic_class, acoustic_conf, visual_fault, visual_conf, overall_conf, rec_sku = _select_triage_profile(
            req["symptom"], req["problem_description"], asset["brand_name"], has_audio, has_photo
        )

        # Override low-confidence trigger if user explicitly requested indeterminate / unclear test
        if "unclear" in req["symptom"].lower() or "intermittent" in req["symptom"].lower():
            overall_conf = min(overall_conf, 46.0)

        gate = compute_confidence_gate(overall_conf)

        # Module 4: Predictive Failure Engine (XGBoost + Weibull Hazard simulation)
        age_years = max(0.5, datetime.now().year - asset["mfg_year"])
        volt_var = society["voltage_variance"] if society else 10.0
        humidity = society["humidity_pct"] if society else 65.0
        hazard = 1.0 - math.exp(-((age_years * 0.14) + (volt_var * 0.015) + (humidity * 0.003) + (repair_count * 0.12)))
        risk_60d_pct = round(min(94.0, max(8.0, hazard * 100.0)), 1)
        new_health = max(25, min(98, int(round(100 - (risk_60d_pct * 0.65)))))

        # Module 5: Dynamic Labour & Parts Pricing
        part = conn.execute("SELECT * FROM spare_parts WHERE sku = ?", (rec_sku,)).fetchone()
        if not part:
            part = conn.execute("SELECT * FROM spare_parts LIMIT 1").fetchone()
            rec_sku = part["sku"]

        standard_labour = 550 if gate["min_skill"] != "L3" else 750
        seasonal_surge = 80  # simulated summer/ambient temp surge factor
        subtotal = part["platform_price"] + standard_labour + seasonal_surge
        warranty_reserve_3pct = int(round(subtotal * 0.03))
        fair_min = int(round((subtotal + warranty_reserve_3pct) * 0.95))
        fair_max = int(round((subtotal + warranty_reserve_3pct) * 1.06))

        resale_val = dpp_doc.get("resale_valuation_inr", 20000)
        lei_score, lei_decision = compute_lei_decision(asset["mfg_year"], repair_count, part["platform_price"], resale_val)

        module_results = {
            "acoustic_diagnosis": {
                "class": acoustic_class,
                "confidence": acoustic_conf,
                "model": "MFCC + 1D-CNN (Prototype)",
                "target": "88.5%",
            },
            "visual_pcb_triage": {
                "fault": visual_fault,
                "confidence": visual_conf,
                "model": "YOLOv8 + LED Classifier (Prototype)",
                "target": "92.0%",
            },
            "invoice_ocr": {
                "brand": asset["brand_name"],
                "model": asset["model"],
                "serial": asset["serial_number"],
                "confidence": 96.0,
                "model": "Donut / TrOCR (Prototype)",
            },
            "predictive_failure": {
                "risk_60d_pct": risk_60d_pct,
                "health_score": new_health,
                "model": "XGBoost + Weibull Hazard",
            },
            "dynamic_pricing": {
                "part_name": part["part_name"],
                "recommended_sku": rec_sku,
                "part_wholesale": part["wholesale_price"],
                "part_platform": part["platform_price"],
                "part_mrp": part["mrp"],
                "standard_labour": standard_labour,
                "seasonal_surge": seasonal_surge,
                "warranty_reserve_3pct": warranty_reserve_3pct,
                "fair_price_min": fair_min,
                "fair_price_max": fair_max,
            },
            "confidence_gate": gate,
            "lei": {"score": lei_score, "decision": lei_decision},
        }

        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            """
            UPDATE service_requests
            SET ai_job_status = 'COMPLETED',
                ai_module_results = ?,
                ai_confidence = ?,
                confidence_tier = ?,
                lei_score = ?,
                lei_decision = ?,
                price_band_min = ?,
                price_band_max = ?,
                warranty_reserve_3pct = ?,
                recommended_sku = ?,
                status = 'DIAGNOSED',
                updated_at = ?
            WHERE id = ?
            """,
            (
                json.dumps(module_results),
                overall_conf,
                gate["tier"],
                lei_score,
                lei_decision,
                fair_min,
                fair_max,
                warranty_reserve_3pct,
                rec_sku,
                now,
                request_id,
            ),
        )

        # Update asset Weibull risk in DPP JSON
        dpp_doc["weibull_60day_risk_pct"] = risk_60d_pct
        dpp_doc["lei_score"] = lei_score
        conn.execute(
            "UPDATE assets SET dpp_json = ?, health_score = ? WHERE asset_uuid = ?",
            (json.dumps(dpp_doc), new_health, asset["asset_uuid"]),
        )

        conn.execute(
            "UPDATE ai_jobs SET status = 'COMPLETED', completed_at = ? WHERE job_id = ?",
            (now, job_id),
        )

        if user:
            conn.execute(
                "INSERT INTO whatsapp_logs (recipient_phone, template_name, message_body, created_at) VALUES (?, ?, ?, ?)",
                (
                    user["phone"],
                    "ai_triage_ready",
                    f"Kinetic OS: AI triage complete for {request_id}. Confidence {overall_conf}% ({gate['tier']}). Fair price band: Rs {fair_min}-{fair_max}.",
                    now,
                ),
            )

        conn.commit()
    finally:
        conn.close()


def enqueue_ai_triage(request_id):
    conn = get_connection()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    job_id = f"JOB-{request_id.split('-')[-1]}-{int(time.time()) % 1000}"
    conn.execute(
        "INSERT INTO ai_jobs (job_id, request_id, status, created_at) VALUES (?, ?, 'QUEUED', ?)",
        (job_id, request_id, now),
    )
    conn.execute(
        "UPDATE service_requests SET ai_job_id = ?, ai_job_status = 'QUEUED', updated_at = ? WHERE id = ?",
        (job_id, now, request_id),
    )
    conn.commit()
    conn.close()

    worker = threading.Thread(target=run_ai_pipeline, args=(job_id, request_id), daemon=True)
    worker.start()
    return job_id
