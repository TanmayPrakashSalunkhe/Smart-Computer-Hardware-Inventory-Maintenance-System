"""
Smart Computer Hardware Inventory & Maintenance System
--------------------------------------------------------
Flask REST API backend.

Runs out-of-the-box on SQLite (zero setup) so it's easy to demo.
The schema below mirrors schema_mysql.sql exactly, so switching the
DB_BACKEND to 'mysql' (with mysql-connector-python installed and a
MySQL server running) is a drop-in change -- see db.py comments.
"""

from flask import Flask, jsonify, request, g, send_from_directory
from datetime import datetime, date, timedelta
import sqlite3
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "inventory.db")

app = Flask(__name__, static_folder="static", static_url_path="")

# ------------------------------------------------------------------
# DB helpers
# ------------------------------------------------------------------

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


SCHEMA = """
CREATE TABLE IF NOT EXISTS assets (
    asset_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_tag       TEXT NOT NULL UNIQUE,
    category        TEXT NOT NULL CHECK(category IN
                        ('Desktop','Laptop','Server','Monitor','Printer',
                         'Networking','Peripheral','Storage','Other')),
    name            TEXT NOT NULL,
    manufacturer    TEXT,
    model           TEXT,
    serial_number   TEXT UNIQUE,
    purchase_date   TEXT,
    purchase_cost   REAL,
    vendor          TEXT,
    location        TEXT,
    assigned_to     TEXT,
    department      TEXT,
    status          TEXT NOT NULL DEFAULT 'Active' CHECK(status IN
                        ('Active','In Repair','In Storage','Retired','Disposed')),
    notes           TEXT,
    created_at      TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at      TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS warranties (
    warranty_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id        INTEGER NOT NULL,
    provider        TEXT NOT NULL,
    warranty_type   TEXT NOT NULL DEFAULT 'Manufacturer' CHECK(warranty_type IN
                        ('Manufacturer','Extended','Third-Party','Service Contract')),
    start_date      TEXT NOT NULL,
    end_date        TEXT NOT NULL,
    coverage_details TEXT,
    cost            REAL,
    contact_info    TEXT,
    created_at      TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (asset_id) REFERENCES assets(asset_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS maintenance_schedules (
    schedule_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id          INTEGER NOT NULL,
    maintenance_type  TEXT NOT NULL,
    frequency_days    INTEGER NOT NULL,
    last_performed    TEXT,
    next_due_date     TEXT NOT NULL,
    assigned_technician TEXT,
    active            INTEGER NOT NULL DEFAULT 1,
    created_at        TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (asset_id) REFERENCES assets(asset_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS maintenance_records (
    record_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id         INTEGER NOT NULL,
    schedule_id      INTEGER,
    maintenance_type TEXT NOT NULL,
    status           TEXT NOT NULL DEFAULT 'Scheduled' CHECK(status IN
                        ('Scheduled','In Progress','Completed','Overdue','Cancelled')),
    scheduled_date   TEXT,
    completed_date   TEXT,
    technician       TEXT,
    cost             REAL,
    description      TEXT,
    created_at       TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (asset_id) REFERENCES assets(asset_id) ON DELETE CASCADE,
    FOREIGN KEY (schedule_id) REFERENCES maintenance_schedules(schedule_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS configurations (
    config_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id        INTEGER NOT NULL,
    component_type  TEXT NOT NULL,
    component_name  TEXT NOT NULL,
    specification   TEXT,
    quantity        INTEGER NOT NULL DEFAULT 1,
    created_at      TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (asset_id) REFERENCES assets(asset_id) ON DELETE CASCADE
);
"""


def init_db():
    fresh = not os.path.exists(DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    conn.executescript(SCHEMA)
    conn.commit()
    if fresh:
        seed(conn)
    conn.close()


def seed(conn):
    cur = conn.cursor()
    today = date.today()

    assets = [
        ("AST-1001", "Laptop", "Dell Latitude 5440", "Dell", "Latitude 5440", "DL5440-A1092",
         "2024-02-10", 1299.00, "Dell Direct", "HQ - 3rd Floor", "Priya Sharma", "Engineering",
         "Active", "Assigned to new hire onboarding batch."),
        ("AST-1002", "Desktop", "HP EliteDesk 800 G9", "HP", "EliteDesk 800 G9", "HP800G9-B2201",
         "2023-06-15", 899.50, "HP Store", "HQ - 2nd Floor", "Rahul Verma", "Finance",
         "Active", None),
        ("AST-1003", "Server", "Dell PowerEdge R650", "Dell", "PowerEdge R650", "PE650-SRV0007",
         "2022-11-01", 8450.00, "Dell Enterprise", "Server Room A", "IT Infrastructure Team", "IT",
         "Active", "Primary application server - RAID 10."),
        ("AST-1004", "Laptop", "MacBook Pro 14\"", "Apple", "MacBook Pro 14 M3", "MBP14-C99231",
         "2024-09-05", 1999.00, "Apple Business", "Remote", "Ananya Iyer", "Design",
         "Active", None),
        ("AST-1005", "Monitor", "Dell UltraSharp U2723QE", "Dell", "U2723QE", "MON-D9911",
         "2023-01-20", 549.00, "Dell Direct", "HQ - 3rd Floor", "Priya Sharma", "Engineering",
         "Active", None),
        ("AST-1006", "Networking", "Cisco Catalyst 9300", "Cisco", "C9300-48P", "CIS9300-4471",
         "2021-08-12", 5200.00, "CDW", "Server Room A", "IT Infrastructure Team", "IT",
         "Active", "Core switch - stack member 1."),
        ("AST-1007", "Laptop", "Lenovo ThinkPad X1 Carbon", "Lenovo", "X1 Carbon Gen 11", "TP-X1C-7734",
         "2023-03-18", 1650.00, "Lenovo Direct", "HQ - 1st Floor", "Karan Mehta", "Sales",
         "In Repair", "Keyboard replacement in progress."),
        ("AST-1008", "Printer", "HP LaserJet Enterprise M507", "HP", "M507dn", "HPLJ-M507-2210",
         "2022-05-02", 620.00, "HP Store", "HQ - 2nd Floor", None, "Shared",
         "Active", None),
        ("AST-1009", "Desktop", "Dell OptiPlex 7010", "Dell", "OptiPlex 7010", "OPT7010-1188",
         "2019-09-10", 749.00, "Dell Direct", "Storage Room", None, "IT",
         "In Storage", "Awaiting redeployment or disposal review."),
        ("AST-1010", "Storage", "Synology RS3621xs+", "Synology", "RS3621xs+", "SYN-RS3621-091",
         "2023-07-22", 3899.00, "CDW", "Server Room A", "IT Infrastructure Team", "IT",
         "Active", "Primary NAS - 80TB raw."),
    ]

    cur.executemany(
        """INSERT INTO assets
           (asset_tag, category, name, manufacturer, model, serial_number, purchase_date,
            purchase_cost, vendor, location, assigned_to, department, status, notes)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        assets,
    )

    asset_ids = {row[0]: i + 1 for i, row in enumerate(assets)}

    warranties = [
        (asset_ids["AST-1001"], "Dell ProSupport", "Manufacturer", "2024-02-10", "2027-02-10",
         "Next business day on-site service", 189.00, "1-800-DELL-SUP"),
        (asset_ids["AST-1002"], "HP Care Pack", "Manufacturer", "2023-06-15", "2025-06-15",
         "3-year parts & labor", 149.00, "hpsupport.com"),
        (asset_ids["AST-1003"], "Dell ProSupport Plus", "Extended", "2022-11-01", "2026-11-01",
         "24x7 mission-critical support, 4hr response", 1450.00, "1-800-DELL-SUP"),
        (asset_ids["AST-1004"], "AppleCare+", "Manufacturer", "2024-09-05", "2027-09-05",
         "Accidental damage + hardware", 299.00, "apple.com/support"),
        (asset_ids["AST-1005"], "Dell Standard", "Manufacturer", "2023-01-20", "2026-01-20",
         "3-year limited hardware warranty", 0.00, "1-800-DELL-SUP"),
        (asset_ids["AST-1006"], "Cisco SmartNet", "Service Contract", "2021-08-12", "2025-08-12",
         "8x5xNBD replacement", 890.00, "cisco.com/smartnet"),
        (asset_ids["AST-1007"], "Lenovo Premier Support", "Extended", "2023-03-18", "2025-08-18",
         "On-site repair, accidental damage", 210.00, "lenovo.com/support"),
        (asset_ids["AST-1010"], "Synology Extended", "Extended", "2023-07-22", "2026-07-22",
         "Advanced replacement service", 650.00, "synology.com/support"),
    ]
    cur.executemany(
        """INSERT INTO warranties
           (asset_id, provider, warranty_type, start_date, end_date, coverage_details, cost, contact_info)
           VALUES (?,?,?,?,?,?,?,?)""",
        warranties,
    )

    def d(days_offset):
        return (today + timedelta(days=days_offset)).isoformat()

    schedules = [
        (asset_ids["AST-1003"], "Firmware & RAID Health Check", 90, d(-95), d(-5), "IT Infrastructure Team", 1),
        (asset_ids["AST-1006"], "Switch Firmware Update", 180, d(-170), d(10), "IT Infrastructure Team", 1),
        (asset_ids["AST-1010"], "NAS Disk SMART Check", 30, d(-28), d(2), "IT Infrastructure Team", 1),
        (asset_ids["AST-1008"], "Printer Maintenance Kit Service", 365, d(-300), d(65), "Facilities Vendor", 1),
        (asset_ids["AST-1001"], "Laptop Health Diagnostic", 180, None, d(45), "Helpdesk Team", 1),
        (asset_ids["AST-1002"], "Dust Cleaning & Thermal Paste", 365, d(-40), d(325), "Helpdesk Team", 1),
    ]
    cur.executemany(
        """INSERT INTO maintenance_schedules
           (asset_id, maintenance_type, frequency_days, last_performed, next_due_date, assigned_technician, active)
           VALUES (?,?,?,?,?,?,?)""",
        schedules,
    )

    records = [
        (asset_ids["AST-1007"], None, "Keyboard Replacement", "In Progress", d(-2), None,
         "Vikram Nair", 85.00, "Multiple keys unresponsive; replacement part ordered."),
        (asset_ids["AST-1003"], 1, "Firmware & RAID Health Check", "Completed", d(-95), d(-93),
         "IT Infrastructure Team", 0.00, "All disks healthy, firmware updated to latest stable."),
        (asset_ids["AST-1009"], None, "Pre-disposal Data Wipe", "Scheduled", d(7), None,
         "IT Infrastructure Team", 0.00, "Certified wipe before decommission decision."),
        (asset_ids["AST-1010"], 3, "NAS Disk SMART Check", "Completed", d(-28), d(-28),
         "IT Infrastructure Team", 0.00, "No reallocated sectors detected."),
        (asset_ids["AST-1005"], None, "Panel Calibration", "Completed", d(-60), d(-58),
         "Helpdesk Team", 0.00, "Color calibrated for design review room standard."),
    ]
    cur.executemany(
        """INSERT INTO maintenance_records
           (asset_id, schedule_id, maintenance_type, status, scheduled_date, completed_date,
            technician, cost, description)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        records,
    )

    configs = [
        (asset_ids["AST-1001"], "CPU", "Intel Core Ultra 7 155U", "14-core, up to 4.8GHz", 1),
        (asset_ids["AST-1001"], "RAM", "DDR5 SO-DIMM", "16GB", 2),
        (asset_ids["AST-1001"], "Storage", "NVMe SSD", "512GB", 1),
        (asset_ids["AST-1001"], "OS", "Windows 11 Pro", "23H2", 1),

        (asset_ids["AST-1003"], "CPU", "Intel Xeon Silver 4410Y", "12-core, 2.0GHz", 2),
        (asset_ids["AST-1003"], "RAM", "DDR5 ECC RDIMM", "32GB", 8),
        (asset_ids["AST-1003"], "Storage", "SAS SSD (RAID 10)", "1.92TB", 6),
        (asset_ids["AST-1003"], "OS", "Ubuntu Server LTS", "22.04", 1),

        (asset_ids["AST-1004"], "CPU", "Apple M3 Pro", "12-core", 1),
        (asset_ids["AST-1004"], "RAM", "Unified Memory", "18GB", 1),
        (asset_ids["AST-1004"], "Storage", "SSD", "512GB", 1),
        (asset_ids["AST-1004"], "OS", "macOS Sonoma", "14.x", 1),

        (asset_ids["AST-1010"], "Storage", "Enterprise HDD", "16TB", 5),
        (asset_ids["AST-1010"], "RAM", "DDR4 ECC", "16GB", 4),
    ]
    cur.executemany(
        """INSERT INTO configurations (asset_id, component_type, component_name, specification, quantity)
           VALUES (?,?,?,?,?)""",
        configs,
    )

    conn.commit()


# ------------------------------------------------------------------
# Serialization helpers
# ------------------------------------------------------------------

def row_to_dict(row):
    return {k: row[k] for k in row.keys()} if row else None


def rows_to_list(rows):
    return [row_to_dict(r) for r in rows]


# ------------------------------------------------------------------
# Frontend
# ------------------------------------------------------------------

@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


# ------------------------------------------------------------------
# Dashboard / stats
# ------------------------------------------------------------------

@app.route("/api/dashboard/stats")
def dashboard_stats():
    db = get_db()
    total_assets = db.execute("SELECT COUNT(*) c FROM assets").fetchone()["c"]
    active_assets = db.execute("SELECT COUNT(*) c FROM assets WHERE status='Active'").fetchone()["c"]
    in_repair = db.execute("SELECT COUNT(*) c FROM assets WHERE status='In Repair'").fetchone()["c"]
    retired = db.execute("SELECT COUNT(*) c FROM assets WHERE status IN ('Retired','Disposed')").fetchone()["c"]

    today = date.today().isoformat()
    soon = (date.today() + timedelta(days=30)).isoformat()

    warranty_expiring = db.execute(
        "SELECT COUNT(*) c FROM warranties WHERE end_date BETWEEN ? AND ?", (today, soon)
    ).fetchone()["c"]
    warranty_expired = db.execute(
        "SELECT COUNT(*) c FROM warranties WHERE end_date < ?", (today,)
    ).fetchone()["c"]

    maint_due_soon = db.execute(
        "SELECT COUNT(*) c FROM maintenance_schedules WHERE active=1 AND next_due_date BETWEEN ? AND ?",
        (today, (date.today() + timedelta(days=14)).isoformat()),
    ).fetchone()["c"]
    maint_overdue = db.execute(
        "SELECT COUNT(*) c FROM maintenance_schedules WHERE active=1 AND next_due_date < ?", (today,)
    ).fetchone()["c"]

    by_category = rows_to_list(db.execute(
        "SELECT category, COUNT(*) count FROM assets GROUP BY category ORDER BY count DESC"
    ).fetchall())

    total_value = db.execute("SELECT COALESCE(SUM(purchase_cost),0) v FROM assets").fetchone()["v"]

    return jsonify({
        "total_assets": total_assets,
        "active_assets": active_assets,
        "in_repair": in_repair,
        "retired": retired,
        "warranty_expiring_soon": warranty_expiring,
        "warranty_expired": warranty_expired,
        "maintenance_due_soon": maint_due_soon,
        "maintenance_overdue": maint_overdue,
        "by_category": by_category,
        "total_value": round(total_value, 2),
    })


@app.route("/api/alerts")
def alerts():
    db = get_db()
    today = date.today().isoformat()
    soon = (date.today() + timedelta(days=30)).isoformat()
    maint_soon = (date.today() + timedelta(days=14)).isoformat()

    warranty_alerts = rows_to_list(db.execute(
        """SELECT w.warranty_id, a.asset_id, a.asset_tag, a.name, w.provider, w.end_date,
                  CASE WHEN w.end_date < ? THEN 'Expired' ELSE 'Expiring Soon' END AS alert_type
           FROM warranties w JOIN assets a ON a.asset_id = w.asset_id
           WHERE w.end_date <= ?
           ORDER BY w.end_date ASC""",
        (today, soon),
    ).fetchall())

    maintenance_alerts = rows_to_list(db.execute(
        """SELECT s.schedule_id, a.asset_id, a.asset_tag, a.name, s.maintenance_type, s.next_due_date,
                  CASE WHEN s.next_due_date < ? THEN 'Overdue' ELSE 'Due Soon' END AS alert_type
           FROM maintenance_schedules s JOIN assets a ON a.asset_id = s.asset_id
           WHERE s.active = 1 AND s.next_due_date <= ?
           ORDER BY s.next_due_date ASC""",
        (today, maint_soon),
    ).fetchall())

    return jsonify({"warranty_alerts": warranty_alerts, "maintenance_alerts": maintenance_alerts})


# ------------------------------------------------------------------
# Assets CRUD
# ------------------------------------------------------------------

ASSET_FIELDS = ["asset_tag", "category", "name", "manufacturer", "model", "serial_number",
                 "purchase_date", "purchase_cost", "vendor", "location", "assigned_to",
                 "department", "status", "notes"]


@app.route("/api/assets", methods=["GET"])
def list_assets():
    db = get_db()
    q = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    status = request.args.get("status", "").strip()

    sql = "SELECT * FROM assets WHERE 1=1"
    params = []
    if q:
        sql += """ AND (asset_tag LIKE ? OR name LIKE ? OR manufacturer LIKE ?
                        OR model LIKE ? OR serial_number LIKE ? OR assigned_to LIKE ?)"""
        like = f"%{q}%"
        params += [like] * 6
    if category:
        sql += " AND category = ?"
        params.append(category)
    if status:
        sql += " AND status = ?"
        params.append(status)
    sql += " ORDER BY asset_id DESC"

    rows = db.execute(sql, params).fetchall()
    return jsonify(rows_to_list(rows))


@app.route("/api/assets/<int:asset_id>", methods=["GET"])
def get_asset(asset_id):
    db = get_db()
    asset = db.execute("SELECT * FROM assets WHERE asset_id=?", (asset_id,)).fetchone()
    if not asset:
        return jsonify({"error": "Asset not found"}), 404
    result = row_to_dict(asset)
    result["warranties"] = rows_to_list(db.execute(
        "SELECT * FROM warranties WHERE asset_id=? ORDER BY end_date DESC", (asset_id,)).fetchall())
    result["maintenance_schedules"] = rows_to_list(db.execute(
        "SELECT * FROM maintenance_schedules WHERE asset_id=? ORDER BY next_due_date ASC", (asset_id,)).fetchall())
    result["maintenance_records"] = rows_to_list(db.execute(
        "SELECT * FROM maintenance_records WHERE asset_id=? ORDER BY created_at DESC", (asset_id,)).fetchall())
    result["configurations"] = rows_to_list(db.execute(
        "SELECT * FROM configurations WHERE asset_id=? ORDER BY component_type", (asset_id,)).fetchall())
    return jsonify(result)


@app.route("/api/assets", methods=["POST"])
def create_asset():
    data = request.get_json(force=True)
    missing = [f for f in ["asset_tag", "category", "name"] if not data.get(f)]
    if missing:
        return jsonify({"error": f"Missing required fields: {', '.join(missing)}"}), 400

    db = get_db()
    values = [data.get(f) for f in ASSET_FIELDS]
    try:
        cur = db.execute(
            f"""INSERT INTO assets ({', '.join(ASSET_FIELDS)})
                VALUES ({', '.join(['?'] * len(ASSET_FIELDS))})""",
            values,
        )
        db.commit()
    except sqlite3.IntegrityError as e:
        return jsonify({"error": str(e)}), 409
    return jsonify({"asset_id": cur.lastrowid, "message": "Asset created"}), 201


@app.route("/api/assets/<int:asset_id>", methods=["PUT"])
def update_asset(asset_id):
    db = get_db()
    existing = db.execute("SELECT * FROM assets WHERE asset_id=?", (asset_id,)).fetchone()
    if not existing:
        return jsonify({"error": "Asset not found"}), 404

    data = request.get_json(force=True)
    updates = {f: data[f] for f in ASSET_FIELDS if f in data}
    if not updates:
        return jsonify({"error": "No valid fields to update"}), 400

    set_clause = ", ".join(f"{k}=?" for k in updates)
    values = list(updates.values()) + [asset_id]
    try:
        db.execute(f"UPDATE assets SET {set_clause}, updated_at=CURRENT_TIMESTAMP WHERE asset_id=?", values)
        db.commit()
    except sqlite3.IntegrityError as e:
        return jsonify({"error": str(e)}), 409
    return jsonify({"message": "Asset updated"})


@app.route("/api/assets/<int:asset_id>", methods=["DELETE"])
def delete_asset(asset_id):
    db = get_db()
    existing = db.execute("SELECT * FROM assets WHERE asset_id=?", (asset_id,)).fetchone()
    if not existing:
        return jsonify({"error": "Asset not found"}), 404
    db.execute("DELETE FROM assets WHERE asset_id=?", (asset_id,))
    db.commit()
    return jsonify({"message": "Asset deleted"})


# ------------------------------------------------------------------
# Warranties CRUD
# ------------------------------------------------------------------

WARRANTY_FIELDS = ["asset_id", "provider", "warranty_type", "start_date", "end_date",
                    "coverage_details", "cost", "contact_info"]


@app.route("/api/warranties", methods=["GET"])
def list_warranties():
    db = get_db()
    rows = db.execute(
        """SELECT w.*, a.asset_tag, a.name AS asset_name
           FROM warranties w JOIN assets a ON a.asset_id = w.asset_id
           ORDER BY w.end_date ASC"""
    ).fetchall()
    return jsonify(rows_to_list(rows))


@app.route("/api/warranties", methods=["POST"])
def create_warranty():
    data = request.get_json(force=True)
    missing = [f for f in ["asset_id", "provider", "start_date", "end_date"] if not data.get(f)]
    if missing:
        return jsonify({"error": f"Missing required fields: {', '.join(missing)}"}), 400
    db = get_db()
    data.setdefault("warranty_type", "Manufacturer")
    values = [data.get(f) for f in WARRANTY_FIELDS]
    cur = db.execute(
        f"INSERT INTO warranties ({', '.join(WARRANTY_FIELDS)}) VALUES ({', '.join(['?'] * len(WARRANTY_FIELDS))})",
        values,
    )
    db.commit()
    return jsonify({"warranty_id": cur.lastrowid, "message": "Warranty added"}), 201


@app.route("/api/warranties/<int:warranty_id>", methods=["DELETE"])
def delete_warranty(warranty_id):
    db = get_db()
    db.execute("DELETE FROM warranties WHERE warranty_id=?", (warranty_id,))
    db.commit()
    return jsonify({"message": "Warranty deleted"})


# ------------------------------------------------------------------
# Maintenance schedules & records
# ------------------------------------------------------------------

SCHEDULE_FIELDS = ["asset_id", "maintenance_type", "frequency_days", "last_performed",
                    "next_due_date", "assigned_technician", "active"]

RECORD_FIELDS = ["asset_id", "schedule_id", "maintenance_type", "status", "scheduled_date",
                  "completed_date", "technician", "cost", "description"]


@app.route("/api/maintenance/schedules", methods=["GET"])
def list_schedules():
    db = get_db()
    rows = db.execute(
        """SELECT s.*, a.asset_tag, a.name AS asset_name
           FROM maintenance_schedules s JOIN assets a ON a.asset_id = s.asset_id
           WHERE s.active = 1
           ORDER BY s.next_due_date ASC"""
    ).fetchall()
    return jsonify(rows_to_list(rows))


@app.route("/api/maintenance/schedules", methods=["POST"])
def create_schedule():
    data = request.get_json(force=True)
    missing = [f for f in ["asset_id", "maintenance_type", "frequency_days", "next_due_date"] if not data.get(f)]
    if missing:
        return jsonify({"error": f"Missing required fields: {', '.join(missing)}"}), 400
    db = get_db()
    data.setdefault("active", 1)
    values = [data.get(f) for f in SCHEDULE_FIELDS]
    cur = db.execute(
        f"INSERT INTO maintenance_schedules ({', '.join(SCHEDULE_FIELDS)}) "
        f"VALUES ({', '.join(['?'] * len(SCHEDULE_FIELDS))})",
        values,
    )
    db.commit()
    return jsonify({"schedule_id": cur.lastrowid, "message": "Schedule created"}), 201


@app.route("/api/maintenance/records", methods=["GET"])
def list_records():
    db = get_db()
    status = request.args.get("status", "").strip()
    sql = """SELECT r.*, a.asset_tag, a.name AS asset_name
              FROM maintenance_records r JOIN assets a ON a.asset_id = r.asset_id
              WHERE 1=1"""
    params = []
    if status:
        sql += " AND r.status = ?"
        params.append(status)
    sql += " ORDER BY r.created_at DESC"
    rows = db.execute(sql, params).fetchall()
    return jsonify(rows_to_list(rows))


@app.route("/api/maintenance/records", methods=["POST"])
def create_record():
    data = request.get_json(force=True)
    missing = [f for f in ["asset_id", "maintenance_type"] if not data.get(f)]
    if missing:
        return jsonify({"error": f"Missing required fields: {', '.join(missing)}"}), 400
    db = get_db()
    data.setdefault("status", "Scheduled")
    values = [data.get(f) for f in RECORD_FIELDS]
    cur = db.execute(
        f"INSERT INTO maintenance_records ({', '.join(RECORD_FIELDS)}) "
        f"VALUES ({', '.join(['?'] * len(RECORD_FIELDS))})",
        values,
    )
    db.commit()

    # If a schedule_id is provided and status is Completed, roll the schedule forward
    if data.get("schedule_id") and data.get("status") == "Completed":
        sched = db.execute("SELECT * FROM maintenance_schedules WHERE schedule_id=?",
                            (data["schedule_id"],)).fetchone()
        if sched:
            completed = data.get("completed_date") or date.today().isoformat()
            next_due = (datetime.strptime(completed, "%Y-%m-%d").date() +
                        timedelta(days=sched["frequency_days"])).isoformat()
            db.execute(
                "UPDATE maintenance_schedules SET last_performed=?, next_due_date=? WHERE schedule_id=?",
                (completed, next_due, data["schedule_id"]),
            )
            db.commit()

    return jsonify({"record_id": cur.lastrowid, "message": "Maintenance record created"}), 201


@app.route("/api/maintenance/records/<int:record_id>", methods=["PUT"])
def update_record(record_id):
    db = get_db()
    existing = db.execute("SELECT * FROM maintenance_records WHERE record_id=?", (record_id,)).fetchone()
    if not existing:
        return jsonify({"error": "Record not found"}), 404
    data = request.get_json(force=True)
    updates = {f: data[f] for f in RECORD_FIELDS if f in data}
    if not updates:
        return jsonify({"error": "No valid fields to update"}), 400
    set_clause = ", ".join(f"{k}=?" for k in updates)
    values = list(updates.values()) + [record_id]
    db.execute(f"UPDATE maintenance_records SET {set_clause} WHERE record_id=?", values)
    db.commit()
    return jsonify({"message": "Record updated"})


# ------------------------------------------------------------------
# Configurations CRUD
# ------------------------------------------------------------------

CONFIG_FIELDS = ["asset_id", "component_type", "component_name", "specification", "quantity"]


@app.route("/api/configurations", methods=["POST"])
def create_config():
    data = request.get_json(force=True)
    missing = [f for f in ["asset_id", "component_type", "component_name"] if not data.get(f)]
    if missing:
        return jsonify({"error": f"Missing required fields: {', '.join(missing)}"}), 400
    db = get_db()
    data.setdefault("quantity", 1)
    values = [data.get(f) for f in CONFIG_FIELDS]
    cur = db.execute(
        f"INSERT INTO configurations ({', '.join(CONFIG_FIELDS)}) VALUES ({', '.join(['?'] * len(CONFIG_FIELDS))})",
        values,
    )
    db.commit()
    return jsonify({"config_id": cur.lastrowid, "message": "Configuration added"}), 201


@app.route("/api/configurations/<int:config_id>", methods=["DELETE"])
def delete_config(config_id):
    db = get_db()
    db.execute("DELETE FROM configurations WHERE config_id=?", (config_id,))
    db.commit()
    return jsonify({"message": "Configuration deleted"})


init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
