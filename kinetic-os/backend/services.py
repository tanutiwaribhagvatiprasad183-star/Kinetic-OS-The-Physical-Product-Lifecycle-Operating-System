"""
Kinetic OS – Core Engineering Mechanisms
  A. Digital Product Passport (Create, Append-Only Genealogy, SHA-256 Tamper Checksum)
  B. Spare-Parts Verification (2D DataMatrix Scan, Reject Consumed, Escrow & Warranty)
  C. Technician Allocation (Skill Gate + 4.5km Geo Filter + Merit Index Ranking + Masked Call Proxy)
  D. Repair Verification & Close Gate (6-Point Telemetry, Part OTP, 50m Geofence, 5-Point Handshake, UPI + Final OTP)
  E. Lifecycle Phases 7-10 (Refurbishment, DPP Resale, Certified Recycling) & DPDP Act Erasure
"""

import json
import math
import uuid
from datetime import datetime, timedelta

from .ai_engine import compute_confidence_gate
from .db import compute_dpp_hash, get_connection

SKILL_ORDER = {"L1": 1, "L2": 2, "L3": 3}


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def haversine_meters(lat1, lon1, lat2, lon2):
    return haversine_km(lat1, lon1, lat2, lon2) * 1000.0


def create_asset_with_dpp(data):
    conn = get_connection()
    try:
        serial = str(data.get("serial_number", "")).strip().upper()
        if not serial:
            return {"ok": False, "error": "Serial number is required."}, 400

        dup = conn.execute("SELECT asset_uuid FROM assets WHERE UPPER(serial_number) = ?", (serial,)).fetchone()
        if dup:
            return {"ok": False, "error": f"Serial number '{serial}' is already registered ({dup['asset_uuid']})."}, 409

        brand_name = str(data.get("brand_name", "Daikin")).strip()
        brand_row = conn.execute("SELECT * FROM brands WHERE LOWER(name) = LOWER(?)", (brand_name,)).fetchone()
        if not brand_row:
            brand_id = f"BRD-{brand_name[:3].upper()}"
            conn.execute("INSERT OR IGNORE INTO brands VALUES (?, ?, ?)", (brand_id, brand_name, "Registered OEM"))
        else:
            brand_id = brand_row["id"]
            brand_name = brand_row["name"]

        user_id = data.get("user_id") or "USR-101"
        society_id = data.get("society_id") or "SOC-BLR-01"
        mfg_year = int(data.get("mfg_year") or 2024)
        age = max(1, datetime.now().year - mfg_year)
        health_score = max(55, min(98, 98 - age * 5))
        asset_uuid = f"dpp-{uuid.uuid4().hex[:12]}"
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        dpp_doc = {
            "estimated_run_hours": age * 950,
            "health_index": health_score,
            "weibull_60day_risk_pct": round(min(65.0, 9.5 + age * 6.2), 1),
            "lei_score": round(min(0.65, 0.12 + age * 0.05), 2),
            "resale_valuation_inr": max(9000, 32000 - age * 3200),
            "scrap_valuation_inr": 3200,
            "maintenance_genealogy": [
                {
                    "event_id": "EVT-REG",
                    "timestamp": now,
                    "job_type": "Initial Registration & OCR Verification",
                    "request_id": None,
                    "technician_id": None,
                    "part_sku": None,
                    "warranty_end": f"{mfg_year + 2}-12-31",
                    "summary": f"Asset registered via OCR + customer confirmation ({brand_name} {data.get('model')}).",
                }
            ],
            "recycling_manifest": None,
        }

        asset_dict = {
            "asset_uuid": asset_uuid,
            "brand_name": brand_name,
            "model": str(data.get("model", "")).strip(),
            "serial_number": serial,
            "mfg_year": mfg_year,
        }
        dpp_hash = compute_dpp_hash(asset_dict, dpp_doc)

        conn.execute(
            """
            INSERT INTO assets (
                asset_uuid, user_id, society_id, brand_id, brand_name, appliance_type,
                model, serial_number, mfg_year, health_score, dpp_json, dpp_hash,
                lifecycle_phase, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Active', ?)
            """,
            (
                asset_uuid, user_id, society_id, brand_id, brand_name,
                data.get("appliance_type") or "Residential Inverter Split AC",
                asset_dict["model"], serial, mfg_year, health_score,
                json.dumps(dpp_doc), dpp_hash, now,
            ),
        )
        conn.commit()
        return {"ok": True, "asset_uuid": asset_uuid, "dpp_hash": dpp_hash}, 201
    finally:
        conn.close()


def verify_asset_dpp_hash(asset_uuid):
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM assets WHERE asset_uuid = ?", (asset_uuid,)).fetchone()
        if not row:
            return {"ok": False, "error": "Asset not found."}, 404
        dpp_doc = json.loads(row["dpp_json"])
        recomputed = compute_dpp_hash(dict(row), dpp_doc)
        return {
            "ok": True,
            "asset_uuid": asset_uuid,
            "stored_hash": row["dpp_hash"],
            "recomputed_hash": recomputed,
            "tamper_free": recomputed == row["dpp_hash"],
        }, 200
    finally:
        conn.close()


def allocate_technician(request_id):
    """
    Page 2 Section 5C:
      1. Confidence gate sets min skill level (L1, L2, or L3 if <50%)
      2. Filter active technicians >= skill within 4.5 km of society coordinates
      3. Rank by Merit Index (trust_score), then distance
      4. Assign top technician, set status ASSIGNED, open masked call proxy
    """
    conn = get_connection()
    try:
        req = conn.execute("SELECT * FROM service_requests WHERE id = ?", (request_id,)).fetchone()
        if not req:
            return {"ok": False, "error": "Service request not found."}, 404

        asset = conn.execute("SELECT * FROM assets WHERE asset_uuid = ?", (req["asset_uuid"],)).fetchone()
        society = conn.execute("SELECT * FROM societies WHERE id = ?", (asset["society_id"],)).fetchone()
        user = conn.execute("SELECT * FROM users WHERE id = ?", (req["user_id"],)).fetchone()

        gate = compute_confidence_gate(req["ai_confidence"] if req["ai_confidence"] is not None else 85.0)
        min_skill = gate["min_skill"]
        min_skill_rank = SKILL_ORDER[min_skill]

        techs = conn.execute("SELECT * FROM technicians WHERE active = 1").fetchall()
        candidates = []
        for t in techs:
            dist_km = haversine_km(society["latitude"], society["longitude"], t["latitude"], t["longitude"])
            skill_ok = SKILL_ORDER[t["skill_level"]] >= min_skill_rank
            within_radius = dist_km <= 4.5
            if skill_ok and within_radius:
                candidates.append({
                    "id": t["id"],
                    "name": t["name"],
                    "skill_level": t["skill_level"],
                    "trust_score": t["trust_score"],
                    "distance_km": round(dist_km, 2),
                    "within_3km_alert": dist_km <= 3.0,
                    "idfy_verified": bool(t["idfy_verified"]),
                })

        # Fallback if demo society is in another city or strict filter empty: pick best active >= skill
        fallback_used = False
        if not candidates:
            fallback_used = True
            for t in techs:
                if SKILL_ORDER[t["skill_level"]] >= min_skill_rank:
                    dist_km = haversine_km(society["latitude"], society["longitude"], t["latitude"], t["longitude"])
                    candidates.append({
                        "id": t["id"],
                        "name": t["name"],
                        "skill_level": t["skill_level"],
                        "trust_score": t["trust_score"],
                        "distance_km": round(dist_km, 2),
                        "within_3km_alert": False,
                        "idfy_verified": bool(t["idfy_verified"]),
                    })

        candidates.sort(key=lambda c: (-c["trust_score"], c["distance_km"]))
        chosen = candidates[0]
        proxy_num = f"+91-80-PROXY-{request_id.split('-')[-1]}"
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        conn.execute(
            """
            UPDATE service_requests
            SET technician_id = ?, masked_call_proxy = ?, proxy_revoked = 0,
                status = 'ASSIGNED', updated_at = ?
            WHERE id = ?
            """,
            (chosen["id"], proxy_num, now, request_id),
        )
        if user:
            conn.execute(
                "INSERT INTO whatsapp_logs (recipient_phone, template_name, message_body, created_at) VALUES (?, ?, ?, ?)",
                (
                    user["phone"],
                    "technician_assigned",
                    f"Kinetic OS: {chosen['name']} ({chosen['skill_level']}, Merit {chosen['trust_score']}) assigned to {request_id}. Masked call proxy: {proxy_num}.",
                    now,
                ),
            )
        conn.commit()
        return {
            "ok": True,
            "assigned": chosen,
            "min_skill_required": min_skill,
            "fallback_used": fallback_used,
            "candidates": candidates,
            "masked_call_proxy": proxy_num,
        }, 200
    finally:
        conn.close()


def record_telemetry(request_id, data):
    conn = get_connection()
    try:
        req = conn.execute("SELECT * FROM service_requests WHERE id = ?", (request_id,)).fetchone()
        if not req:
            return {"ok": False, "error": "Service request not found."}, 404

        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            """
            INSERT INTO diagnostic_telemetry (
                request_id, suction_pressure, discharge_pressure, voltage,
                current_amps, filter_restriction, grille_delta_t, recorded_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                request_id,
                float(data["suction_pressure"]),
                float(data["discharge_pressure"]),
                float(data["voltage"]),
                float(data["current_amps"]),
                str(data["filter_restriction"]),
                float(data["grille_delta_t"]),
                now,
            ),
        )
        conn.execute(
            "UPDATE service_requests SET status = 'IN_PROGRESS', updated_at = ? WHERE id = ? AND status IN ('CREATED', 'DIAGNOSED', 'ASSIGNED')",
            (now, request_id),
        )
        conn.commit()
        return {"ok": True, "message": "6-point diagnostic telemetry logged."}, 201
    finally:
        conn.close()


def verify_and_consume_part(request_id, barcode):
    """
    Page 2 Section 5B:
      1. Match barcode_datamatrix against spare_parts catalogue
      2. Reject unknown or already-consumed barcodes (anti-counterfeit!)
      3. Record parts_consumed, activate warranty, mark barcode consumed, append to DPP
    """
    conn = get_connection()
    try:
        code = str(barcode or "").strip().upper()
        req = conn.execute("SELECT * FROM service_requests WHERE id = ?", (request_id,)).fetchone()
        if not req:
            return {"ok": False, "error": "Service request not found."}, 404
        if not req["part_approved"]:
            return {"ok": False, "error": "Customer must approve part price via OTP before part scan."}, 400

        part = conn.execute("SELECT * FROM spare_parts WHERE UPPER(barcode_datamatrix) = ?", (code,)).fetchone()
        if not part:
            return {"ok": False, "error": f"Unknown 2D DataMatrix barcode '{code}'. Potential unverified/counterfeit part rejected."}, 404
        if part["consumed"]:
            return {"ok": False, "error": f"Barcode '{code}' was ALREADY CONSUMED on a prior job. Duplicate/reconditioned install blocked!"}, 409

        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        today = datetime.now().strftime("%Y-%m-%d")
        end_date = (datetime.now() + timedelta(days=365)).strftime("%Y-%m-%d")
        warranty_id = f"WAR-{uuid.uuid4().hex[:6].upper()}"

        conn.execute("UPDATE spare_parts SET consumed = 1 WHERE sku = ?", (part["sku"],))
        conn.execute(
            """
            INSERT INTO parts_consumed (
                request_id, sku, barcode_datamatrix, price_applied, warranty_activated, escrow_status, scanned_at
            ) VALUES (?, ?, ?, ?, 1, 'ESCROW_LOCKED_PENDING_CLOSE', ?)
            """,
            (request_id, part["sku"], part["barcode_datamatrix"], part["platform_price"], now),
        )
        conn.execute(
            "INSERT INTO warranties VALUES (?, ?, ?, ?, 12, ?, ?, 'ACTIVE', 0)",
            (warranty_id, req["asset_uuid"], request_id, part["sku"], today, end_date),
        )
        conn.commit()
        return {
            "ok": True,
            "part": dict(part),
            "warranty_id": warranty_id,
            "warranty_end": end_date,
        }, 200
    finally:
        conn.close()


def close_repair_job(request_id, data):
    """
    Page 2 Section 5D Close Gate:
      - GPS within 50 m of registered society address
      - Thermal-gun grille reading < 14.0 C
      - 5-point handshake verified
      - 4-digit customer final OTP matches
      - Simulated Razorpay UPI settlement
      - Appends immutable genealogy event to DPP, updates health_score & dpp_hash, revokes proxy
    """
    conn = get_connection()
    try:
        req = conn.execute("SELECT * FROM service_requests WHERE id = ?", (request_id,)).fetchone()
        if not req:
            return {"ok": False, "error": "Service request not found."}, 404
        if req["status"] == "COMPLETED":
            return {"ok": False, "error": "Job is already completed."}, 400

        asset = conn.execute("SELECT * FROM assets WHERE asset_uuid = ?", (req["asset_uuid"],)).fetchone()
        society = conn.execute("SELECT * FROM societies WHERE id = ?", (asset["society_id"],)).fetchone()
        user = conn.execute("SELECT * FROM users WHERE id = ?", (req["user_id"],)).fetchone()

        telemetry_count = conn.execute("SELECT COUNT(*) FROM diagnostic_telemetry WHERE request_id = ?", (request_id,)).fetchone()[0]
        if telemetry_count == 0:
            return {"ok": False, "error": "Close Gate Blocked: Log the 6-point diagnostic telemetry before closing."}, 400

        tech_lat = float(data.get("tech_lat", society["latitude"]))
        tech_lon = float(data.get("tech_lon", society["longitude"]))
        distance_m = round(haversine_meters(society["latitude"], society["longitude"], tech_lat, tech_lon), 1)
        if distance_m > 50.0:
            return {
                "ok": False,
                "error": f"Geofence Gate Blocked: Technician GPS is {distance_m} m from registered society (must be <= 50.0 m).",
                "distance_m": distance_m,
            }, 400

        grille_temp = float(data.get("thermal_grille_c", 99.0))
        if grille_temp >= 14.0:
            return {
                "ok": False,
                "error": f"Quality Gate Blocked: Thermal-gun grille reading is {grille_temp} °C (must be < 14.0 °C).",
            }, 400

        handshake = data.get("handshake", {})
        required_checks = ["old_part_photo", "barcode_scanned", "thermal_ok", "multimeter_ok"]
        if not all(handshake.get(k) for k in required_checks):
            return {"ok": False, "error": "5-Point Handshake Incomplete: All physical verification checks must be confirmed."}, 400

        submitted_otp = str(data.get("final_otp", "")).strip()
        if submitted_otp != req["final_otp"]:
            return {"ok": False, "error": f"Invalid Final Customer OTP (expected {req['final_otp']} in exhibition demo)."}, 400

        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        upi_ref = data.get("upi_payment_ref") or f"rzp_pay_{uuid.uuid4().hex[:8].upper()}"

        consumed = conn.execute("SELECT * FROM parts_consumed WHERE request_id = ?", (request_id,)).fetchone()
        part_sku = consumed["sku"] if consumed else None
        if consumed:
            conn.execute("UPDATE parts_consumed SET escrow_status = 'RELEASED_FROM_ESCROW' WHERE request_id = ?", (request_id,))

        warranty = conn.execute("SELECT * FROM warranties WHERE request_id = ?", (request_id,)).fetchone()
        warranty_end = warranty["end_date"] if warranty else None

        # Append-only DPP update + health_score refresh + SHA-256 dpp_hash recompute
        dpp_doc = json.loads(asset["dpp_json"])
        events = dpp_doc.get("maintenance_genealogy", [])
        events.append(
            {
                "event_id": f"EVT-{len(events) + 1:03d}",
                "timestamp": now,
                "job_type": f"Verified Repair ({req['symptom']})",
                "request_id": request_id,
                "technician_id": req["technician_id"],
                "part_sku": part_sku,
                "warranty_end": warranty_end,
                "summary": f"5-point verified close at {distance_m}m geofence; grille {grille_temp} C; UPI {upi_ref}.",
            }
        )
        dpp_doc["maintenance_genealogy"] = events
        new_health = min(96, asset["health_score"] + 8)
        dpp_doc["health_index"] = new_health
        new_hash = compute_dpp_hash(dict(asset), dpp_doc)

        conn.execute(
            "UPDATE assets SET dpp_json = ?, health_score = ?, dpp_hash = ? WHERE asset_uuid = ?",
            (json.dumps(dpp_doc), new_health, new_hash, asset["asset_uuid"]),
        )
        conn.execute(
            """
            UPDATE service_requests
            SET status = 'COMPLETED', upi_payment_ref = ?, proxy_revoked = 1, updated_at = ?
            WHERE id = ?
            """,
            (upi_ref, now, request_id),
        )

        if user:
            conn.execute(
                "INSERT INTO whatsapp_logs (recipient_phone, template_name, message_body, created_at) VALUES (?, ?, ?, ?)",
                (
                    user["phone"],
                    "repair_closed_invoice",
                    f"Kinetic OS: {request_id} COMPLETED! Payment {upi_ref} settled. DPP updated (hash {new_hash[:12]}...) & call proxy revoked.",
                    now,
                ),
            )

        conn.commit()
        return {
            "ok": True,
            "request_id": request_id,
            "upi_payment_ref": upi_ref,
            "distance_m": distance_m,
            "new_health_score": new_health,
            "dpp_hash": new_hash,
        }, 200
    finally:
        conn.close()


def handle_lifecycle_phase(asset_uuid, action, payload):
    """Phases 7, 8, 10: Refurbishment, DPP-Certified Resale Listing, Certified Recycling."""
    conn = get_connection()
    try:
        asset = conn.execute("SELECT * FROM assets WHERE asset_uuid = ?", (asset_uuid,)).fetchone()
        if not asset:
            return {"ok": False, "error": "Asset not found."}, 404

        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        today = datetime.now().strftime("%Y-%m-%d")
        dpp_doc = json.loads(asset["dpp_json"])
        events = dpp_doc.get("maintenance_genealogy", [])

        if action == "resale":
            fair_value = int(payload.get("fair_value") or dpp_doc.get("resale_valuation_inr", 15000))
            listing_id = f"RSL-{uuid.uuid4().hex[:5].upper()}"
            conn.execute(
                "INSERT INTO resale_listings VALUES (?, ?, 1, ?, 'ESCROW_READY', 'CERTIFIED_LISTING', ?)",
                (listing_id, asset_uuid, fair_value, today),
            )
            phase = "DPP-Certified Resale"
            events.append({
                "event_id": f"EVT-{len(events) + 1:03d}",
                "timestamp": now,
                "job_type": "DPP-Certified Resale Listing",
                "request_id": None,
                "technician_id": None,
                "part_sku": None,
                "warranty_end": None,
                "summary": f"Listed on verified resale marketplace ({listing_id}) at fair value Rs {fair_value}.",
            })
        elif action == "recycle":
            manifest_id = f"CPCB-R32-{uuid.uuid4().hex[:6].upper()}"
            phase = "Certified Recycling"
            dpp_doc["recycling_manifest"] = {
                "manifest_id": manifest_id,
                "refrigerant_recovered_kg": 0.72,
                "hazardous_segregated": True,
                "scrap_value_inr": dpp_doc.get("scrap_valuation_inr", 3200),
                "certified_at": today,
            }
            events.append({
                "event_id": f"EVT-{len(events) + 1:03d}",
                "timestamp": now,
                "job_type": "Certified Recycling & CPCB Manifest",
                "request_id": None,
                "technician_id": None,
                "part_sku": None,
                "warranty_end": None,
                "summary": f"Decommissioned under CPCB manifest {manifest_id}; refrigerant recovered.",
            })
        else:
            phase = "Refurbishment (6-Month Reserve)"
            events.append({
                "event_id": f"EVT-{len(events) + 1:03d}",
                "timestamp": now,
                "job_type": "OEM Buyback / Refurbishment",
                "request_id": None,
                "technician_id": None,
                "part_sku": None,
                "warranty_end": None,
                "summary": "Routed to refurbishment track with 6-month warranty reserve.",
            })

        dpp_doc["maintenance_genealogy"] = events
        new_hash = compute_dpp_hash(dict(asset), dpp_doc)
        conn.execute(
            "UPDATE assets SET lifecycle_phase = ?, dpp_json = ?, dpp_hash = ? WHERE asset_uuid = ?",
            (phase, json.dumps(dpp_doc), new_hash, asset_uuid),
        )
        conn.commit()
        return {"ok": True, "lifecycle_phase": phase, "dpp_hash": new_hash}, 200
    finally:
        conn.close()


def dpdp_anonymize_user(user_id):
    """DPDP Act 2023 erasure simulation: anonymizes PII while preserving anonymized failure curves."""
    conn = get_connection()
    try:
        user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            return {"ok": False, "error": "User not found."}, 404
        conn.execute(
            "UPDATE users SET name = ?, phone = ?, anonymized = 1 WHERE id = ?",
            (f"Anonymized-Owner-{user_id[-3:]}", "REDACTED-DPDP-2023", user_id),
        )
        conn.commit()
        return {"ok": True, "user_id": user_id, "message": "User PII erased per DPDP Act 2023; anonymized DPP failure curves preserved."}, 200
    finally:
        conn.close()
