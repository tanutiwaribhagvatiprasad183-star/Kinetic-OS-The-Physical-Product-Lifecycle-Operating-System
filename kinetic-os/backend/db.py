"""
Kinetic OS – SQLite Database Layer (Exhibition MVP Mirror of Supabase PostgreSQL + JSONB DPP)
Tables: users, societies, brands, technicians, assets, service_requests, ai_jobs,
        diagnostic_telemetry, spare_parts, parts_consumed, warranties, resale_listings, whatsapp_logs
"""

import hashlib
import json
import os
import sqlite3
from datetime import datetime, timedelta

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "kinetic_os.db")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")


def ensure_dirs():
    os.makedirs(UPLOAD_DIR, exist_ok=True)


def get_connection():
    ensure_dirs()
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def compute_dpp_hash(asset_row_dict, dpp_doc):
    """Tamper-evidence SHA-256 checksum over immutable identity + append-only DPP genealogy."""
    payload = {
        "asset_uuid": asset_row_dict["asset_uuid"],
        "brand_name": asset_row_dict["brand_name"],
        "model": asset_row_dict["model"],
        "serial_number": asset_row_dict["serial_number"],
        "mfg_year": asset_row_dict["mfg_year"],
        "dpp_doc": dpp_doc,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def create_schema(conn):
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS societies (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            city TEXT NOT NULL,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            voltage_variance REAL NOT NULL,
            humidity_pct REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            phone TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('customer', 'technician', 'b2b_admin')),
            society_id TEXT REFERENCES societies(id),
            dpdp_consent INTEGER NOT NULL DEFAULT 1,
            anonymized INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS brands (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            oem_tier TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS technicians (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            phone TEXT NOT NULL,
            skill_level TEXT NOT NULL CHECK(skill_level IN ('L1', 'L2', 'L3')),
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            active INTEGER NOT NULL DEFAULT 1,
            first_time_right REAL NOT NULL,
            rating REAL NOT NULL,
            punctuality REAL NOT NULL,
            parts_compliance REAL NOT NULL,
            acceptance REAL NOT NULL,
            trust_score REAL NOT NULL,
            idfy_verified INTEGER NOT NULL DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS assets (
            asset_uuid TEXT PRIMARY KEY,
            user_id TEXT NOT NULL REFERENCES users(id),
            society_id TEXT NOT NULL REFERENCES societies(id),
            brand_id TEXT NOT NULL REFERENCES brands(id),
            brand_name TEXT NOT NULL,
            appliance_type TEXT NOT NULL DEFAULT 'Residential Inverter Split AC',
            model TEXT NOT NULL,
            serial_number TEXT NOT NULL UNIQUE,
            mfg_year INTEGER NOT NULL,
            health_score INTEGER NOT NULL DEFAULT 92,
            dpp_json TEXT NOT NULL,
            dpp_hash TEXT NOT NULL,
            lifecycle_phase TEXT NOT NULL DEFAULT 'Active',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS service_requests (
            id TEXT PRIMARY KEY,
            asset_uuid TEXT NOT NULL REFERENCES assets(asset_uuid),
            user_id TEXT NOT NULL REFERENCES users(id),
            technician_id TEXT REFERENCES technicians(id),
            symptom TEXT NOT NULL,
            problem_description TEXT NOT NULL,
            audio_filename TEXT,
            photo_filename TEXT,
            ai_job_id TEXT,
            ai_job_status TEXT NOT NULL DEFAULT 'QUEUED',
            ai_module_results TEXT,
            ai_confidence REAL,
            confidence_tier TEXT,
            lei_score REAL,
            lei_decision TEXT,
            price_band_min INTEGER,
            price_band_max INTEGER,
            warranty_reserve_3pct INTEGER,
            recommended_sku TEXT,
            part_approval_otp TEXT NOT NULL DEFAULT '4821',
            part_approved INTEGER NOT NULL DEFAULT 0,
            final_otp TEXT NOT NULL DEFAULT '7394',
            masked_call_proxy TEXT,
            proxy_revoked INTEGER NOT NULL DEFAULT 0,
            upi_payment_ref TEXT,
            status TEXT NOT NULL DEFAULT 'CREATED',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS ai_jobs (
            job_id TEXT PRIMARY KEY,
            request_id TEXT NOT NULL REFERENCES service_requests(id),
            status TEXT NOT NULL CHECK(status IN ('QUEUED', 'RUNNING', 'COMPLETED', 'FAILED')),
            created_at TEXT NOT NULL,
            completed_at TEXT
        );

        CREATE TABLE IF NOT EXISTS diagnostic_telemetry (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            request_id TEXT NOT NULL REFERENCES service_requests(id),
            suction_pressure REAL NOT NULL,
            discharge_pressure REAL NOT NULL,
            voltage REAL NOT NULL,
            current_amps REAL NOT NULL,
            filter_restriction TEXT NOT NULL,
            grille_delta_t REAL NOT NULL,
            recorded_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS spare_parts (
            sku TEXT PRIMARY KEY,
            oem_brand TEXT NOT NULL,
            part_name TEXT NOT NULL,
            wholesale_price INTEGER NOT NULL,
            mrp INTEGER NOT NULL,
            platform_price INTEGER NOT NULL,
            barcode_datamatrix TEXT NOT NULL UNIQUE,
            consumed INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS parts_consumed (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            request_id TEXT NOT NULL REFERENCES service_requests(id),
            sku TEXT NOT NULL REFERENCES spare_parts(sku),
            barcode_datamatrix TEXT NOT NULL,
            price_applied INTEGER NOT NULL,
            warranty_activated INTEGER NOT NULL DEFAULT 1,
            escrow_status TEXT NOT NULL DEFAULT 'HELD_IN_ESCROW',
            scanned_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS warranties (
            id TEXT PRIMARY KEY,
            asset_uuid TEXT NOT NULL REFERENCES assets(asset_uuid),
            request_id TEXT REFERENCES service_requests(id),
            part_sku TEXT,
            coverage_months INTEGER NOT NULL,
            start_date TEXT NOT NULL,
            end_date TEXT NOT NULL,
            status TEXT NOT NULL,
            claims_count INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS resale_listings (
            id TEXT PRIMARY KEY,
            asset_uuid TEXT NOT NULL REFERENCES assets(asset_uuid),
            dpp_certified INTEGER NOT NULL DEFAULT 1,
            fair_value INTEGER NOT NULL,
            escrow_status TEXT NOT NULL,
            listing_status TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS whatsapp_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            recipient_phone TEXT NOT NULL,
            template_name TEXT NOT NULL,
            message_body TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """
    )


def calc_merit_index(ftr, rating, punctuality, parts_comp, acceptance):
    rating_pct = (rating / 5.0) * 100.0
    score = (
        0.25 * ftr
        + 0.20 * rating_pct
        + 0.20 * punctuality
        + 0.20 * parts_comp
        + 0.15 * acceptance
    )
    return round(score, 2)


def seed_data(conn):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    today = datetime.now().strftime("%Y-%m-%d")

    societies = [
        ("SOC-BLR-01", "Prestige Lakeside Habitat, Whitefield", "Bengaluru", 12.9562, 77.7412, 14.5, 68.0),
        ("SOC-BLR-02", "Sobha Dream Acres, Panathur", "Bengaluru", 12.9368, 77.7051, 11.2, 64.0),
        ("SOC-MUM-01", "Hiranandani Gardens, Powai", "Mumbai", 19.1176, 72.9060, 9.8, 81.0),
    ]
    conn.executemany(
        "INSERT INTO societies VALUES (?, ?, ?, ?, ?, ?, ?)", societies
    )

    brands = [
        ("BRD-DKN", "Daikin", "Tier-1 Inverter OEM"),
        ("BRD-LG", "LG", "Tier-1 Inverter OEM"),
        ("BRD-SAM", "Samsung", "Tier-1 Inverter OEM"),
        ("BRD-VLT", "Voltas", "Tier-2 Domestic OEM"),
        ("BRD-BLU", "Blue Star", "Tier-1 Commercial & Home OEM"),
    ]
    conn.executemany("INSERT INTO brands VALUES (?, ?, ?)", brands)

    users = [
        ("USR-101", "Aarav Sharma", "+91-9845011223", "customer", "SOC-BLR-01", 1, 0, now),
        ("USR-102", "Priya Nair", "+91-9845044556", "customer", "SOC-BLR-02", 1, 0, now),
        ("USR-103", "Rohan Verma", "+91-9820177889", "customer", "SOC-MUM-01", 1, 0, now),
        ("USR-ADM", "Kinetic Operations Admin", "+91-8040001000", "b2b_admin", "SOC-BLR-01", 1, 0, now),
    ]
    conn.executemany("INSERT INTO users VALUES (?, ?, ?, ?, ?, ?, ?, ?)", users)

    raw_techs = [
        ("TECH-L3-01", "Vikram Rathore", "+91-9900112201", "L3", 12.9610, 77.7380, 1, 96.0, 4.9, 95.0, 99.0, 94.0, 1),
        ("TECH-L2-02", "Karthik Gowda", "+91-9900112202", "L2", 12.9502, 77.7310, 1, 91.0, 4.7, 92.0, 96.0, 90.0, 1),
        ("TECH-L1-03", "Imran Shaikh", "+91-9900112203", "L1", 12.9410, 77.7120, 1, 86.0, 4.5, 89.0, 92.0, 93.0, 1),
        ("TECH-L3-04", "Suresh Kulkarni", "+91-9900112204", "L3", 19.1205, 72.9095, 1, 94.0, 4.8, 93.0, 98.0, 91.0, 1),
        ("TECH-L2-05", "Deepak Menon", "+91-9900112205", "L2", 12.9715, 77.7520, 1, 88.0, 4.6, 87.0, 95.0, 88.0, 1),
    ]
    tech_rows = []
    for t in raw_techs:
        merit = calc_merit_index(t[7], t[8], t[9], t[10], t[11])
        tech_rows.append(t[:12] + (merit, t[12]))
    conn.executemany("INSERT INTO technicians VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", tech_rows)

    spare_parts = [
        ("SKU-DKN-CAP35", "Daikin", "Dual Run Capacitor 35+5 uF (Inverter Grade)", 620, 1150, 890, "DM-DKN-CAP-901", 0),
        ("SKU-DKN-PCB01", "Daikin", "Outdoor Inverter IPM Control PCB", 4200, 6800, 5150, "DM-DKN-PCB-902", 0),
        ("SKU-LG-SNS09", "LG", "NTC Evaporator & Ambient Thermistor Pair", 380, 750, 560, "DM-LG-SNS-441", 1),
        ("SKU-LG-BLW12", "LG", "BLDC Indoor Cross-Flow Blower Motor", 1850, 3100, 2390, "DM-LG-BLW-442", 0),
        ("SKU-SAM-PCB22", "Samsung", "WindFree Main Relay & Communication PCB", 3400, 5600, 4250, "DM-SAM-PCB-711", 0),
        ("SKU-VLT-FAN08", "Voltas", "Condenser Axial Fan Motor 1.5T", 1450, 2400, 1890, "DM-VLT-FAN-301", 0),
    ]
    conn.executemany("INSERT INTO spare_parts VALUES (?, ?, ?, ?, ?, ?, ?, ?)", spare_parts)

    assets_seed = [
        {
            "asset_uuid": "dpp-8f4a2100-1001",
            "user_id": "USR-101",
            "society_id": "SOC-BLR-01",
            "brand_id": "BRD-DKN",
            "brand_name": "Daikin",
            "appliance_type": "Residential Inverter Split AC",
            "model": "FTKF50UV16U (1.5 Ton 5-Star)",
            "serial_number": "DKN-INV-88412",
            "mfg_year": 2024,
            "health_score": 84,
            "lifecycle_phase": "Active",
            "dpp_doc": {
                "estimated_run_hours": 1840,
                "health_index": 84,
                "weibull_60day_risk_pct": 19.4,
                "lei_score": 0.24,
                "resale_valuation_inr": 26500,
                "scrap_valuation_inr": 3200,
                "maintenance_genealogy": [
                    {
                        "event_id": "EVT-001",
                        "timestamp": "2025-09-14 11:20:00",
                        "job_type": "Preventive Jet-Wash Maintenance",
                        "request_id": "REQ-2038",
                        "technician_id": "TECH-L2-02",
                        "part_sku": None,
                        "warranty_end": "2026-09-14",
                        "summary": "Cleaned evaporator coils, flushed drain tray, verified 6.2A nominal load."
                    }
                ],
                "recycling_manifest": None
            },
        },
        {
            "asset_uuid": "dpp-8f4a2100-1002",
            "user_id": "USR-102",
            "society_id": "SOC-BLR-02",
            "brand_id": "BRD-LG",
            "brand_name": "LG",
            "appliance_type": "Residential Dual Inverter AC",
            "model": "PS-Q19YNZE (1.5 Ton)",
            "serial_number": "LG-DUAL-55209",
            "mfg_year": 2023,
            "health_score": 76,
            "lifecycle_phase": "Active",
            "dpp_doc": {
                "estimated_run_hours": 3120,
                "health_index": 76,
                "weibull_60day_risk_pct": 31.2,
                "lei_score": 0.34,
                "resale_valuation_inr": 21800,
                "scrap_valuation_inr": 3100,
                "maintenance_genealogy": [
                    {
                        "event_id": "EVT-002",
                        "timestamp": "2026-10-18 16:05:00",
                        "job_type": "Verified Sensor Replacement",
                        "request_id": "REQ-2039",
                        "technician_id": "TECH-L2-02",
                        "part_sku": "SKU-LG-SNS09",
                        "warranty_end": "2027-10-18",
                        "summary": "Replaced NTC thermistor pair (DM-LG-SNS-441); grille delta-T restored to 11.4 C."
                    }
                ],
                "recycling_manifest": None
            },
        },
        {
            "asset_uuid": "dpp-8f4a2100-1003",
            "user_id": "USR-103",
            "society_id": "SOC-MUM-01",
            "brand_id": "BRD-VLT",
            "brand_name": "Voltas",
            "appliance_type": "Residential Inverter Split AC",
            "model": "185V Vectra Elite (1.5 Ton)",
            "serial_number": "VLT-VEC-30941",
            "mfg_year": 2020,
            "health_score": 52,
            "lifecycle_phase": "Refurbishment / Resale Candidate",
            "dpp_doc": {
                "estimated_run_hours": 6420,
                "health_index": 52,
                "weibull_60day_risk_pct": 64.5,
                "lei_score": 0.58,
                "resale_valuation_inr": 14200,
                "scrap_valuation_inr": 3400,
                "maintenance_genealogy": [
                    {
                        "event_id": "EVT-003",
                        "timestamp": "2026-06-11 14:15:00",
                        "job_type": "Condenser Fan Inspection",
                        "request_id": "REQ-2035",
                        "technician_id": "TECH-L3-04",
                        "part_sku": None,
                        "warranty_end": None,
                        "summary": "Balanced condenser fan mount; LEI 0.58 flagged for conditional repair / monitoring."
                    }
                ],
                "recycling_manifest": None
            },
        },
    ]

    for a in assets_seed:
        dpp_hash = compute_dpp_hash(a, a["dpp_doc"])
        conn.execute(
            """
            INSERT INTO assets (
                asset_uuid, user_id, society_id, brand_id, brand_name, appliance_type,
                model, serial_number, mfg_year, health_score, dpp_json, dpp_hash,
                lifecycle_phase, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                a["asset_uuid"], a["user_id"], a["society_id"], a["brand_id"], a["brand_name"],
                a["appliance_type"], a["model"], a["serial_number"], a["mfg_year"], a["health_score"],
                json.dumps(a["dpp_doc"]), dpp_hash, a["lifecycle_phase"], now
            ),
        )

    ai_sample_1 = {
        "acoustic_diagnosis": {"class": "bearing_wear", "confidence": 87.4, "model": "MFCC + 1D-CNN", "target": "88.5%"},
        "visual_pcb_triage": {"fault": "Weak start capacitor ripple / no burn spot", "confidence": 89.2, "model": "YOLOv8 + LED Classifier", "target": "92.0%"},
        "invoice_ocr": {"brand": "Daikin", "model": "FTKF50UV16U", "serial": "DKN-INV-88412", "confidence": 96.4, "model": "Donut / TrOCR"},
        "predictive_failure": {"risk_60d_pct": 24.8, "health_score": 84, "model": "XGBoost + Weibull"},
        "dynamic_pricing": {
            "part_wholesale": 620,
            "part_platform": 890,
            "part_mrp": 1150,
            "standard_labour": 550,
            "warranty_reserve_3pct": 43,
            "fair_price_min": 1390,
            "fair_price_max": 1580,
            "recommended_sku": "SKU-DKN-CAP35"
        }
    }

    ai_sample_2 = {
        "acoustic_diagnosis": {"class": "normal", "confidence": 91.2, "model": "MFCC + 1D-CNN", "target": "88.5%"},
        "visual_pcb_triage": {"fault": "CH05 / Thermistor Drift", "confidence": 92.6, "model": "YOLOv8 + LED Classifier", "target": "92.0%"},
        "invoice_ocr": {"brand": "LG", "model": "PS-Q19YNZE", "serial": "LG-DUAL-55209", "confidence": 96.1, "model": "Donut / TrOCR"},
        "predictive_failure": {"risk_60d_pct": 31.2, "health_score": 76, "model": "XGBoost + Weibull"},
        "dynamic_pricing": {
            "part_wholesale": 380,
            "part_platform": 560,
            "part_mrp": 750,
            "standard_labour": 500,
            "warranty_reserve_3pct": 32,
            "fair_price_min": 1020,
            "fair_price_max": 1180,
            "recommended_sku": "SKU-LG-SNS09"
        }
    }

    requests_seed = [
        (
            "REQ-2041", "dpp-8f4a2100-1001", "USR-101", "TECH-L2-02",
            "Compressor humming & weak cooling",
            "Outdoor compressor hums for 4 seconds then trips; indoor unit blows ambient air.",
            "sample_compressor_startup.wav", "sample_display_led.jpg",
            "JOB-2041", "COMPLETED", json.dumps(ai_sample_1), 88.3, "HIGH DETERMINISM",
            0.24, "REPAIR", 1390, 1580, 43, "SKU-DKN-CAP35",
            "4821", 1, "7394", "+91-80-PROXY-4410", 0, None,
            "ASSIGNED", now, now
        ),
        (
            "REQ-2039", "dpp-8f4a2100-1002", "USR-102", "TECH-L2-02",
            "Blinking LED CH05 & erratic cooling",
            "Indoor unit blinks 5 times after 15 minutes and shuts off compressor.",
            "sample_lg_normal.wav", "sample_lg_ch05.jpg",
            "JOB-2039", "COMPLETED", json.dumps(ai_sample_2), 91.9, "HIGH DETERMINISM",
            0.34, "REPAIR", 1020, 1180, 32, "SKU-LG-SNS09",
            "3319", 1, "8812", "+91-80-PROXY-3319", 1, "rzp_pay_Q9x2039UPI",
            "COMPLETED", "2026-10-18 10:15:00", "2026-10-18 16:05:00"
        ),
    ]
    conn.executemany(
        """
        INSERT INTO service_requests VALUES (
            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
        )
        """,
        requests_seed,
    )

    conn.executemany(
        "INSERT INTO ai_jobs VALUES (?, ?, ?, ?, ?)",
        [
            ("JOB-2041", "REQ-2041", "COMPLETED", now, now),
            ("JOB-2039", "REQ-2039", "COMPLETED", "2026-10-18 10:15:00", "2026-10-18 10:15:02"),
        ],
    )

    conn.execute(
        """
        INSERT INTO diagnostic_telemetry (
            request_id, suction_pressure, discharge_pressure, voltage, current_amps,
            filter_restriction, grille_delta_t, recorded_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        ("REQ-2039", 128.0, 385.0, 232.0, 5.8, "Clean (Low Drop)", 11.4, "2026-10-18 15:10:00"),
    )

    conn.execute(
        """
        INSERT INTO parts_consumed (
            request_id, sku, barcode_datamatrix, price_applied, warranty_activated, escrow_status, scanned_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        ("REQ-2039", "SKU-LG-SNS09", "DM-LG-SNS-441", 560, 1, "RELEASED_FROM_ESCROW", "2026-10-18 15:40:00"),
    )

    w_end = (datetime.now() + timedelta(days=320)).strftime("%Y-%m-%d")
    conn.executemany(
        "INSERT INTO warranties VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            ("WAR-1001", "dpp-8f4a2100-1001", None, None, 24, "2024-06-15", "2026-06-15", "EXPIRED", 0),
            ("WAR-1002", "dpp-8f4a2100-1002", "REQ-2039", "SKU-LG-SNS09", 12, "2026-10-18", w_end, "ACTIVE", 0),
        ],
    )

    conn.execute(
        "INSERT INTO resale_listings VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("RSL-3001", "dpp-8f4a2100-1003", 1, 14200, "ESCROW_READY", "CERTIFIED_LISTING", today),
    )

    conn.executemany(
        "INSERT INTO whatsapp_logs (recipient_phone, template_name, message_body, created_at) VALUES (?, ?, ?, ?)",
        [
            ("+91-9845011223", "triage_complete", "Kinetic OS: AI triage complete for REQ-2041 (88.3% High Determinism). Technician Karthik Gowda assigned.", now),
            ("+91-9845044556", "dpp_warranty_issued", "Kinetic OS: REQ-2039 verified & closed. Digital Warranty WAR-1002 activated on your LG Dual Inverter AC DPP.", "2026-10-18 16:05:00"),
        ],
    )


def ensure_initialized():
    conn = get_connection()
    create_schema(conn)
    count = conn.execute("SELECT COUNT(*) FROM assets").fetchone()[0]
    if count == 0:
        seed_data(conn)
        conn.commit()
    conn.close()


def reset_database():
    conn = get_connection()
    conn.executescript(
        """
        DROP TABLE IF EXISTS whatsapp_logs;
        DROP TABLE IF EXISTS resale_listings;
        DROP TABLE IF EXISTS warranties;
        DROP TABLE IF EXISTS parts_consumed;
        DROP TABLE IF EXISTS spare_parts;
        DROP TABLE IF EXISTS diagnostic_telemetry;
        DROP TABLE IF EXISTS ai_jobs;
        DROP TABLE IF EXISTS service_requests;
        DROP TABLE IF EXISTS assets;
        DROP TABLE IF EXISTS technicians;
        DROP TABLE IF EXISTS brands;
        DROP TABLE IF EXISTS users;
        DROP TABLE IF EXISTS societies;
        """
    )
    create_schema(conn)
    seed_data(conn)
    conn.commit()
    conn.close()
