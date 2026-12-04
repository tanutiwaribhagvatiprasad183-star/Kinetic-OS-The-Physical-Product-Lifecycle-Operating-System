"""
Kinetic OS – Flask REST API & Static Frontend Server
Modular controllers mirroring the Node.js/Express API in the Exhibition Blueprint.
"""

import json
import os
import random
from datetime import datetime

from flask import Flask, jsonify, request, send_from_directory
from werkzeug.utils import secure_filename

from .ai_engine import enqueue_ai_triage, simulate_nameplate_ocr
from .db import UPLOAD_DIR, ensure_initialized, get_connection, reset_database
from .services import (
    allocate_technician,
    close_repair_job,
    create_asset_with_dpp,
    dpdp_anonymize_user,
    handle_lifecycle_phase,
    record_telemetry,
    verify_and_consume_part,
    verify_asset_dpp_hash,
)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONTEND_DIR = os.path.join(PROJECT_ROOT, "frontend")

app = Flask(__name__, static_folder=FRONTEND_DIR, static_url_path="")
ensure_initialized()


def row_to_dict(row):
    return dict(row) if row is not None else None


@app.route("/")
def serve_index():
    return send_from_directory(FRONTEND_DIR, "index.html")


@app.route("/api/health", methods=["GET"])
def api_health():
    return jsonify({"status": "ok", "system": "Kinetic OS Exhibition MVP", "timestamp": datetime.now().isoformat()})


@app.route("/api/dashboard", methods=["GET"])
def api_dashboard():
    conn = get_connection()
    try:
        assets_count = conn.execute("SELECT COUNT(*) FROM assets").fetchone()[0]
        reqs = conn.execute("SELECT status, ai_confidence, lei_decision FROM service_requests").fetchall()
        techs_count = conn.execute("SELECT COUNT(*) FROM technicians WHERE active = 1").fetchone()[0]
        parts_avail = conn.execute("SELECT COUNT(*) FROM spare_parts WHERE consumed = 0").fetchone()[0]
        warranties_active = conn.execute("SELECT COUNT(*) FROM warranties WHERE status = 'ACTIVE'").fetchone()[0]
        resale_count = conn.execute("SELECT COUNT(*) FROM resale_listings").fetchone()[0]

        status_counts = {"CREATED": 0, "DIAGNOSED": 0, "ASSIGNED": 0, "IN_PROGRESS": 0, "COMPLETED": 0}
        for r in reqs:
            status_counts[r["status"]] = status_counts.get(r["status"], 0) + 1

        return jsonify({
            "assets_count": assets_count,
            "requests_total": len(reqs),
            "status_counts": status_counts,
            "technicians_active": techs_count,
            "parts_available": parts_avail,
            "warranties_active": warranties_active,
            "resale_listings": resale_count,
        })
    finally:
        conn.close()


@app.route("/api/societies", methods=["GET"])
def api_societies():
    conn = get_connection()
    try:
        rows = conn.execute("SELECT * FROM societies ORDER BY name").fetchall()
        return jsonify([dict(r) for r in rows])
    finally:
        conn.close()


@app.route("/api/users", methods=["GET"])
def api_users():
    conn = get_connection()
    try:
        rows = conn.execute("SELECT * FROM users ORDER BY id").fetchall()
        return jsonify([dict(r) for r in rows])
    finally:
        conn.close()


@app.route("/api/auth/otp", methods=["POST"])
def api_auth_otp():
    """Simulated Truecaller / OTP login & role selection."""
    data = request.get_json(silent=True) or {}
    role = data.get("role", "customer")
    phone = data.get("phone", "+91-9845011223")
    conn = get_connection()
    try:
        user = conn.execute("SELECT * FROM users WHERE phone = ?", (phone,)).fetchone()
        return jsonify({
            "ok": True,
            "role": role,
            "phone": phone,
            "user": dict(user) if user else {"id": "USR-GUEST", "name": "Demo User", "role": role},
            "token": f"kos-jwt-demo-{role}",
            "note": "Simulated OTP authentication (no external Truecaller/SMS call).",
        })
    finally:
        conn.close()


@app.route("/api/ocr/nameplate", methods=["POST"])
def api_ocr_nameplate():
    filename = ""
    text_hint = ""
    if request.content_type and "multipart/form-data" in request.content_type:
        file = request.files.get("file")
        text_hint = request.form.get("hint", "")
        if file and file.filename:
            filename = secure_filename(file.filename)
            file.save(os.path.join(UPLOAD_DIR, filename))
    else:
        data = request.get_json(silent=True) or {}
        filename = data.get("filename", "")
        text_hint = data.get("hint", "")

    return jsonify(simulate_nameplate_ocr(filename, text_hint))


@app.route("/api/assets", methods=["GET"])
def api_list_assets():
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT a.*, u.name AS owner_name, u.phone AS owner_phone, u.anonymized AS owner_anonymized,
                   s.name AS society_name, s.city, s.latitude AS society_lat, s.longitude AS society_lon
            FROM assets a
            JOIN users u ON a.user_id = u.id
            JOIN societies s ON a.society_id = s.id
            ORDER BY a.created_at DESC
            """
        ).fetchall()
        results = []
        for r in rows:
            item = dict(r)
            item["dpp_doc"] = json.loads(item.pop("dpp_json"))
            results.append(item)
        return jsonify(results)
    finally:
        conn.close()


@app.route("/api/assets", methods=["POST"])
def api_create_asset():
    data = request.get_json(silent=True) or {}
    payload, code = create_asset_with_dpp(data)
    return jsonify(payload), code


@app.route("/api/assets/<asset_uuid>", methods=["GET"])
def api_get_asset(asset_uuid):
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT a.*, u.name AS owner_name, u.phone AS owner_phone, u.anonymized AS owner_anonymized,
                   s.name AS society_name, s.city, s.latitude AS society_lat, s.longitude AS society_lon,
                   s.voltage_variance, s.humidity_pct
            FROM assets a
            JOIN users u ON a.user_id = u.id
            JOIN societies s ON a.society_id = s.id
            WHERE a.asset_uuid = ?
            """,
            (asset_uuid,),
        ).fetchone()
        if not row:
            return jsonify({"ok": False, "error": "Asset not found"}), 404
        asset = dict(row)
        asset["dpp_doc"] = json.loads(asset.pop("dpp_json"))

        warranties = [
            dict(w)
            for w in conn.execute("SELECT * FROM warranties WHERE asset_uuid = ? ORDER BY start_date DESC", (asset_uuid,)).fetchall()
        ]
        requests_hist = [
            dict(sr)
            for sr in conn.execute(
                "SELECT id, symptom, status, ai_confidence, confidence_tier, lei_score, lei_decision, upi_payment_ref, created_at, updated_at FROM service_requests WHERE asset_uuid = ? ORDER BY created_at DESC",
                (asset_uuid,),
            ).fetchall()
        ]
        asset["warranties"] = warranties
        asset["service_requests"] = requests_hist
        return jsonify(asset)
    finally:
        conn.close()


@app.route("/api/assets/<asset_uuid>/verify-hash", methods=["GET"])
def api_verify_hash(asset_uuid):
    payload, code = verify_asset_dpp_hash(asset_uuid)
    return jsonify(payload), code


@app.route("/api/assets/<asset_uuid>/lifecycle", methods=["POST"])
def api_asset_lifecycle(asset_uuid):
    data = request.get_json(silent=True) or {}
    action = data.get("action", "refurbish")
    payload, code = handle_lifecycle_phase(asset_uuid, action, data)
    return jsonify(payload), code


@app.route("/api/requests", methods=["GET"])
def api_list_requests():
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT sr.*, a.brand_name, a.model, a.serial_number, a.mfg_year, a.society_id,
                   u.name AS customer_name, u.phone AS customer_phone,
                   s.name AS society_name, s.latitude AS society_lat, s.longitude AS society_lon,
                   t.name AS technician_name, t.skill_level AS technician_skill, t.trust_score AS technician_merit
            FROM service_requests sr
            JOIN assets a ON sr.asset_uuid = a.asset_uuid
            JOIN users u ON sr.user_id = u.id
            JOIN societies s ON a.society_id = s.id
            LEFT JOIN technicians t ON sr.technician_id = t.id
            ORDER BY sr.created_at DESC
            """
        ).fetchall()
        results = []
        for r in rows:
            item = dict(r)
            item["ai_module_results"] = json.loads(item["ai_module_results"]) if item["ai_module_results"] else None
            item["telemetry"] = [
                dict(t)
                for t in conn.execute("SELECT * FROM diagnostic_telemetry WHERE request_id = ? ORDER BY id DESC", (item["id"],)).fetchall()
            ]
            item["parts_consumed"] = [
                dict(p)
                for p in conn.execute("SELECT * FROM parts_consumed WHERE request_id = ? ORDER BY id DESC", (item["id"],)).fetchall()
            ]
            results.append(item)
        return jsonify(results)
    finally:
        conn.close()


@app.route("/api/requests", methods=["POST"])
def api_create_request():
    """Non-blocking diagnostic request intake: saves media, creates row, enqueues async AI job, returns 202."""
    audio_filename = None
    photo_filename = None

    if request.content_type and "multipart/form-data" in request.content_type:
        asset_uuid = request.form.get("asset_uuid", "")
        symptom = request.form.get("symptom", "")
        problem_description = request.form.get("problem_description", "")
        audio = request.files.get("audio")
        photo = request.files.get("photo")
        if audio and audio.filename:
            audio_filename = secure_filename(audio.filename)
            audio.save(os.path.join(UPLOAD_DIR, audio_filename))
        if photo and photo.filename:
            photo_filename = secure_filename(photo.filename)
            photo.save(os.path.join(UPLOAD_DIR, photo_filename))
    else:
        data = request.get_json(silent=True) or {}
        asset_uuid = data.get("asset_uuid", "")
        symptom = data.get("symptom", "")
        problem_description = data.get("problem_description", "")
        audio_filename = data.get("audio_filename")
        photo_filename = data.get("photo_filename")

    if not asset_uuid or not symptom:
        return jsonify({"ok": False, "error": "asset_uuid and symptom are required."}), 400

    conn = get_connection()
    try:
        asset = conn.execute("SELECT * FROM assets WHERE asset_uuid = ?", (asset_uuid,)).fetchone()
        if not asset:
            return jsonify({"ok": False, "error": "Registered asset not found."}), 404

        count_row = conn.execute("SELECT COUNT(*) FROM service_requests").fetchone()[0]
        req_id = f"REQ-{2042 + count_row + random.randint(0, 50)}"
        while conn.execute("SELECT 1 FROM service_requests WHERE id = ?", (req_id,)).fetchone():
            req_id = f"REQ-{random.randint(2100, 9999)}"

        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        part_otp = f"{random.randint(1000, 9999)}"
        final_otp = f"{random.randint(1000, 9999)}"

        conn.execute(
            """
            INSERT INTO service_requests (
                id, asset_uuid, user_id, symptom, problem_description,
                audio_filename, photo_filename, ai_job_status,
                part_approval_otp, final_otp, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'QUEUED', ?, ?, 'CREATED', ?, ?)
            """,
            (
                req_id, asset_uuid, asset["user_id"], symptom.strip(),
                (problem_description or symptom).strip(),
                audio_filename, photo_filename, part_otp, final_otp, now, now,
            ),
        )
        conn.commit()
    finally:
        conn.close()

    job_id = enqueue_ai_triage(req_id)
    return jsonify({
        "ok": True,
        "request_id": req_id,
        "job_id": job_id,
        "ai_job_status": "QUEUED",
        "part_approval_otp": part_otp,
        "final_otp": final_otp,
        "message": "Non-blocking intake complete. Media saved and AI triage job enqueued.",
    }), 202


@app.route("/api/jobs/<job_id>", methods=["GET"])
def api_job_status(job_id):
    conn = get_connection()
    try:
        job = conn.execute("SELECT * FROM ai_jobs WHERE job_id = ?", (job_id,)).fetchone()
        if not job:
            return jsonify({"ok": False, "error": "AI job not found."}), 404
        req = conn.execute("SELECT * FROM service_requests WHERE id = ?", (job["request_id"],)).fetchone()
        req_dict = dict(req) if req else None
        if req_dict and req_dict["ai_module_results"]:
            req_dict["ai_module_results"] = json.loads(req_dict["ai_module_results"])
        return jsonify({"job": dict(job), "request": req_dict})
    finally:
        conn.close()


@app.route("/api/requests/<request_id>/allocate", methods=["POST"])
def api_allocate_technician(request_id):
    payload, code = allocate_technician(request_id)
    return jsonify(payload), code


@app.route("/api/requests/<request_id>/approve-part", methods=["POST"])
def api_approve_part(request_id):
    data = request.get_json(silent=True) or {}
    otp = str(data.get("otp", "")).strip()
    conn = get_connection()
    try:
        req = conn.execute("SELECT * FROM service_requests WHERE id = ?", (request_id,)).fetchone()
        if not req:
            return jsonify({"ok": False, "error": "Request not found."}), 404
        if otp != req["part_approval_otp"]:
            return jsonify({"ok": False, "error": f"Invalid Part Approval OTP (demo OTP: {req['part_approval_otp']})."}), 400
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn.execute("UPDATE service_requests SET part_approved = 1, updated_at = ? WHERE id = ?", (now, request_id))
        conn.commit()
        return jsonify({"ok": True, "message": "Part price & replacement approved via customer OTP."})
    finally:
        conn.close()


@app.route("/api/requests/<request_id>/telemetry", methods=["POST"])
def api_record_telemetry(request_id):
    data = request.get_json(silent=True) or {}
    payload, code = record_telemetry(request_id, data)
    return jsonify(payload), code


@app.route("/api/requests/<request_id>/scan-part", methods=["POST"])
def api_scan_part(request_id):
    data = request.get_json(silent=True) or {}
    payload, code = verify_and_consume_part(request_id, data.get("barcode_datamatrix"))
    return jsonify(payload), code


@app.route("/api/requests/<request_id>/close", methods=["POST"])
def api_close_request(request_id):
    data = request.get_json(silent=True) or {}
    payload, code = close_repair_job(request_id, data)
    return jsonify(payload), code


@app.route("/api/technicians", methods=["GET"])
def api_list_technicians():
    conn = get_connection()
    try:
        rows = conn.execute("SELECT * FROM technicians ORDER BY trust_score DESC").fetchall()
        return jsonify([dict(r) for r in rows])
    finally:
        conn.close()


@app.route("/api/spare-parts", methods=["GET"])
def api_list_spare_parts():
    conn = get_connection()
    try:
        rows = conn.execute("SELECT * FROM spare_parts ORDER BY oem_brand, sku").fetchall()
        return jsonify([dict(r) for r in rows])
    finally:
        conn.close()


@app.route("/api/resale", methods=["GET"])
def api_list_resale():
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT rl.*, a.brand_name, a.model, a.serial_number, a.mfg_year, a.health_score, a.dpp_hash
            FROM resale_listings rl
            JOIN assets a ON rl.asset_uuid = a.asset_uuid
            ORDER BY rl.created_at DESC
            """
        ).fetchall()
        return jsonify([dict(r) for r in rows])
    finally:
        conn.close()


@app.route("/api/whatsapp-logs", methods=["GET"])
def api_whatsapp_logs():
    conn = get_connection()
    try:
        rows = conn.execute("SELECT * FROM whatsapp_logs ORDER BY id DESC LIMIT 20").fetchall()
        return jsonify([dict(r) for r in rows])
    finally:
        conn.close()


@app.route("/api/privacy/erase", methods=["POST"])
def api_dpdp_erase():
    data = request.get_json(silent=True) or {}
    user_id = data.get("user_id", "")
    payload, code = dpdp_anonymize_user(user_id)
    return jsonify(payload), code


@app.route("/api/admin/reset", methods=["POST"])
def api_admin_reset():
    reset_database()
    return jsonify({"ok": True, "message": "Kinetic OS SQLite database reset to exhibition seed data."})
