import os, re
from functools import wraps
from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
import mysql.connector
from mysql.connector import Error
from rapidfuzz import fuzz, process

load_dotenv()
app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "dev-secret-change-me")

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", "3306")),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", ""),
    "database": os.getenv("DB_NAME", "unseen_machinery"),
    "autocommit": False
}

def db():
    return mysql.connector.connect(**DB_CONFIG)

def query(sql, params=(), one=False, commit=False):
    conn = db()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute(sql, params)
        result = cur.fetchone() if one else cur.fetchall()
        if commit:
            conn.commit()
        return result
    finally:
        cur.close()
        conn.close()

def execute(sql, params=()):
    conn = db()
    cur = conn.cursor()
    try:
        cur.execute(sql, params)
        conn.commit()
        return cur.lastrowid
    finally:
        cur.close()
        conn.close()

def current_user():
    if "user_id" not in session:
        return None
    return query("SELECT u.*, d.department_name FROM users u LEFT JOIN departments d ON d.department_id=u.department_id WHERE user_id=%s", (session["user_id"],), one=True)

def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not current_user():
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapped

def role_required(*roles):
    def decorator(fn):
        @wraps(fn)
        @login_required
        def wrapped(*args, **kwargs):
            user = current_user()
            if user["role"] not in roles:
                flash("You do not have permission to access that page.", "error")
                return redirect(url_for("dashboard"))
            return fn(*args, **kwargs)
        return wrapped
    return decorator

@app.context_processor
def inject_user():
    return {"me": current_user()}

def audit(user_id, action, entity_type=None, entity_id=None):
    execute("INSERT INTO audit_logs(user_id,action,entity_type,entity_id) VALUES(%s,%s,%s,%s)",
            (user_id, action, entity_type, entity_id))

def normalize_name(value):
    value = value.lower().strip()
    value = re.sub(r"[^a-z0-9\s]", " ", value)
    return " ".join(value.split())

def extract_request(text):
    t = text.lower()
    quantity_match = re.search(r"\b(\d+)\b", t)
    quantity = int(quantity_match.group(1)) if quantity_match else None
    item = None
    for candidate in ["laptop", "computer", "chair", "printer", "projector", "software", "monitor", "desk"]:
        if candidate in t:
            item = candidate.title()
            break
    category = "Purchase" if any(w in t for w in ["buy", "purchase", "need", "order"]) else "General"
    priority = "High" if any(w in t for w in ["urgent", "urgently", "asap", "immediately"]) else "Normal"
    purpose = "New employee onboarding" if any(w in t for w in ["new employee", "new employees", "joining"]) else None
    department = "IT" if item in ["Laptop", "Computer", "Monitor", "Printer", "Software"] else "Administration"
    return {"category": category, "item": item, "quantity": quantity, "purpose": purpose,
            "priority": priority, "department": department}

@app.route("/")
def index():
    return redirect(url_for("dashboard") if current_user() else url_for("login"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = query("SELECT * FROM users WHERE email=%s", (email,), one=True)
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["user_id"]
            flash("Welcome back, " + user["full_name"] + ".", "success")
            return redirect(url_for("dashboard"))
        flash("Invalid email or password.", "error")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))

@app.route("/dashboard")
@login_required
def dashboard():
    user = current_user()
    if user["role"] == "employee":
        requests_data = query("""SELECT r.*, d.department_name, u.full_name AS owner_name
            FROM requests r LEFT JOIN departments d ON d.department_id=r.department_id
            LEFT JOIN users u ON u.user_id=r.current_owner_id
            WHERE r.requester_id=%s ORDER BY r.created_at DESC""", (user["user_id"],))
        stats = query("""SELECT COUNT(*) total,
            SUM(status IN ('Submitted','Under Review','Awaiting Approval','Reassigned')) pending,
            SUM(status='Approved') approved, SUM(status='Rejected') rejected
            FROM requests WHERE requester_id=%s""", (user["user_id"],), one=True)
        return render_template("employee_dashboard.html", requests=requests_data, stats=stats)
    if user["role"] == "approver":
        requests_data = query("""SELECT r.*, u.full_name requester_name, d.department_name
            FROM requests r JOIN users u ON u.user_id=r.requester_id
            LEFT JOIN departments d ON d.department_id=r.department_id
            WHERE r.current_owner_id=%s AND r.status IN ('Submitted','Under Review','Awaiting Approval','Reassigned')
            ORDER BY r.created_at DESC""", (user["user_id"],))
        return render_template("approver_dashboard.html", requests=requests_data)
    stats = query("""SELECT COUNT(*) total,
        SUM(status IN ('Submitted','Under Review','Awaiting Approval','Reassigned')) pending,
        SUM(status='Approved') approved, SUM(status='Rejected') rejected
        FROM requests""", one=True)
    requests_data = query("""SELECT r.*, u.full_name requester_name, d.department_name, o.full_name owner_name
        FROM requests r JOIN users u ON u.user_id=r.requester_id
        LEFT JOIN departments d ON d.department_id=r.department_id
        LEFT JOIN users o ON o.user_id=r.current_owner_id ORDER BY r.created_at DESC LIMIT 12""")
    people = query("SELECT COUNT(*) total FROM person_records", one=True)
    alerts = query("SELECT COUNT(*) total FROM duplicate_alerts WHERE verification_status='Pending'", one=True)
    approvers = query("SELECT user_id,full_name FROM users WHERE role='approver' AND availability=1 ORDER BY full_name")
    return render_template("admin_dashboard.html", stats=stats, requests=requests_data, people=people, alerts=alerts, approvers=approvers)

@app.route("/request/new", methods=["GET", "POST"])
@role_required("employee")
def new_request():
    if request.method == "POST":
        description = request.form.get("description", "").strip()
        if len(description) < 5:
            flash("Please enter a more detailed request.", "error")
            return redirect(url_for("new_request"))
        details = extract_request(description)
        dept = query("SELECT department_id FROM departments WHERE department_name=%s", (details["department"],), one=True)
        department_id = dept["department_id"] if dept else None
        approver = query("""SELECT user_id FROM users WHERE role='approver' AND department_id=%s AND availability=1
                            ORDER BY user_id LIMIT 1""", (department_id,), one=True) if department_id else None
        if not approver:
            approver = query("SELECT user_id FROM users WHERE role='approver' AND availability=1 ORDER BY user_id LIMIT 1", one=True)
        owner_id = approver["user_id"] if approver else None
        conn = db()
        cur = conn.cursor()
        try:
            cur.execute("""INSERT INTO requests(requester_id,description,category,item,quantity,purpose,priority,department_id,status,current_owner_id)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (session["user_id"], description, details["category"], details["item"], details["quantity"],
                 details["purpose"], details["priority"], department_id, "Awaiting Approval" if owner_id else "Submitted", owner_id))
            rid = cur.lastrowid
            if owner_id:
                cur.execute("INSERT INTO assignments(request_id,approver_id) VALUES(%s,%s)", (rid, owner_id))
            cur.execute("INSERT INTO approval_history(request_id,actor_id,action,comments) VALUES(%s,%s,%s,%s)",
                        (rid, session["user_id"], "Submitted", "Request submitted and structured by local rules."))
            conn.commit()
        except:
            conn.rollback()
            raise
        finally:
            cur.close()
            conn.close()
        audit(session["user_id"], "Submitted request", "request", rid)
        flash(f"Request #{rid} submitted. Review the extracted details below in request history.", "success")
        return redirect(url_for("dashboard"))
    return render_template("submit_request.html")

@app.route("/requests/<int:rid>")
@login_required
def request_detail(rid):
    user = current_user()
    data = query("""SELECT r.*, u.full_name requester_name, d.department_name, o.full_name owner_name
        FROM requests r JOIN users u ON u.user_id=r.requester_id
        LEFT JOIN departments d ON d.department_id=r.department_id
        LEFT JOIN users o ON o.user_id=r.current_owner_id WHERE r.request_id=%s""", (rid,), one=True)
    if not data:
        flash("Request not found.", "error")
        return redirect(url_for("dashboard"))
    if user["role"] == "employee" and data["requester_id"] != user["user_id"]:
        flash("You cannot view this request.", "error")
        return redirect(url_for("dashboard"))
    if user["role"] == "approver" and data["current_owner_id"] != user["user_id"]:
        flash("This request is not assigned to you.", "error")
        return redirect(url_for("dashboard"))
    history = query("""SELECT h.*, u.full_name actor_name FROM approval_history h
        LEFT JOIN users u ON u.user_id=h.actor_id WHERE h.request_id=%s ORDER BY h.created_at DESC""", (rid,))
    return render_template("request_detail.html", item=data, history=history)

@app.route("/requests/<int:rid>/decision", methods=["POST"])
@role_required("approver")
def decision(rid):
    action = request.form.get("action")
    comments = request.form.get("comments", "").strip()
    if action not in ["Approved", "Rejected"]:
        flash("Invalid decision.", "error")
        return redirect(url_for("dashboard"))
    item = query("SELECT * FROM requests WHERE request_id=%s AND current_owner_id=%s", (rid, session["user_id"]), one=True)
    if not item:
        flash("Request is not assigned to you.", "error")
        return redirect(url_for("dashboard"))
    execute("UPDATE requests SET status=%s WHERE request_id=%s", (action, rid))
    execute("INSERT INTO approval_history(request_id,actor_id,action,comments) VALUES(%s,%s,%s,%s)",
            (rid, session["user_id"], action, comments))
    audit(session["user_id"], action + " request", "request", rid)
    flash(f"Request #{rid} marked {action.lower()}.", "success")
    return redirect(url_for("dashboard"))

@app.route("/availability", methods=["POST"])
@role_required("approver")
def availability():
    available = 1 if request.form.get("available") == "1" else 0
    execute("UPDATE users SET availability=%s WHERE user_id=%s", (available, session["user_id"]))
    # When an approver becomes unavailable, automatically move their open requests
    # to an available authorised alternate in the same department.
    if available == 0:
        me = current_user()
        open_items = query("""SELECT request_id, department_id FROM requests
            WHERE current_owner_id=%s AND status IN ('Submitted','Under Review','Awaiting Approval','Reassigned')""",
            (session["user_id"],))
        for item in open_items:
            alternate = query("""SELECT user_id FROM users
                WHERE role='approver' AND availability=1 AND user_id<>%s
                AND (department_id=%s OR department_id IS NULL)
                ORDER BY CASE WHEN department_id=%s THEN 0 ELSE 1 END, user_id LIMIT 1""",
                (session["user_id"], item["department_id"], item["department_id"]), one=True)
            if alternate:
                conn = db()
                cur = conn.cursor()
                try:
                    cur.execute("UPDATE requests SET current_owner_id=%s,status='Reassigned' WHERE request_id=%s",
                                (alternate["user_id"], item["request_id"]))
                    cur.execute("INSERT INTO assignments(request_id,approver_id,reassignment_reason) VALUES(%s,%s,%s)",
                                (item["request_id"], alternate["user_id"], "Automatic reassignment: primary approver unavailable"))
                    cur.execute("INSERT INTO approval_history(request_id,actor_id,action,comments) VALUES(%s,%s,'Reassigned',%s)",
                                (item["request_id"], session["user_id"], "Automatically reassigned because the primary approver marked themselves unavailable."))
                    conn.commit()
                except:
                    conn.rollback()
                    raise
                finally:
                    cur.close()
                    conn.close()
    flash("Availability updated. Open requests were reassigned where an authorised alternate was available.", "success")
    return redirect(url_for("dashboard"))

@app.route("/admin/reassign/<int:rid>", methods=["POST"])
@role_required("admin")
def reassign(rid):
    target_id = request.form.get("approver_id", type=int)
    target = query("SELECT * FROM users WHERE user_id=%s AND role='approver' AND availability=1", (target_id,), one=True)
    item = query("SELECT * FROM requests WHERE request_id=%s", (rid,), one=True)
    if not item or not target:
        flash("Choose a valid available approver.", "error")
        return redirect(url_for("dashboard"))
    reason = request.form.get("reason", "Administrator reassignment")
    conn = db()
    cur = conn.cursor()
    try:
        cur.execute("UPDATE requests SET current_owner_id=%s,status='Reassigned' WHERE request_id=%s", (target_id, rid))
        cur.execute("INSERT INTO assignments(request_id,approver_id,reassignment_reason) VALUES(%s,%s,%s)", (rid,target_id,reason))
        cur.execute("INSERT INTO approval_history(request_id,actor_id,action,comments) VALUES(%s,%s,'Reassigned',%s)",
                    (rid,session["user_id"],reason))
        conn.commit()
    except:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()
    audit(session["user_id"], "Reassigned request", "request", rid)
    flash("Request reassigned successfully.", "success")
    return redirect(url_for("dashboard"))

@app.route("/people", methods=["GET", "POST"])
@role_required("admin")
def people():
    if request.method == "POST":
        name = request.form.get("full_name", "").strip()
        employee_id = request.form.get("employee_id", "").strip() or None
        email = request.form.get("email", "").strip() or None
        dept_id = request.form.get("department_id", type=int) or None
        if not name:
            flash("Person name is required.", "error")
            return redirect(url_for("people"))
        existing = query("SELECT * FROM person_records",)
        matches = []
        norm = normalize_name(name)
        for p in existing:
            score = max(fuzz.ratio(norm, normalize_name(p["full_name"])),
                        fuzz.token_sort_ratio(norm, normalize_name(p["full_name"])))
            if score >= 70:
                matches.append((p, score))
        matches.sort(key=lambda x: x[1], reverse=True)
        if matches:
            conn = db()
            cur = conn.cursor()
            try:
                for p, score in matches[:5]:
                    reason = "Normalised name similarity"
                    cur.execute("""INSERT INTO duplicate_alerts(new_person_name,existing_person_id,similarity_score,match_reason)
                        VALUES(%s,%s,%s,%s)""", (name,p["person_id"],score,reason))
                conn.commit()
            finally:
                cur.close()
                conn.close()
            return render_template("duplicate_review.html", name=name, matches=matches[:5],
                                   employee_id=employee_id, email=email, dept_id=dept_id,
                                   departments=query("SELECT * FROM departments"))
        execute("""INSERT INTO person_records(full_name,employee_id,email,department_id)
                   VALUES(%s,%s,%s,%s)""", (name,employee_id,email,dept_id))
        audit(session["user_id"], "Created person record", "person", None)
        flash("Person record created.", "success")
        return redirect(url_for("people"))
    return render_template("people.html", people=query("""SELECT p.*,d.department_name FROM person_records p
        LEFT JOIN departments d ON d.department_id=p.department_id ORDER BY p.created_at DESC"""),
        departments=query("SELECT * FROM departments"))

@app.route("/people/confirm", methods=["POST"])
@role_required("admin")
def confirm_person():
    name = request.form.get("full_name", "").strip()
    employee_id = request.form.get("employee_id", "").strip() or None
    email = request.form.get("email", "").strip() or None
    dept_id = request.form.get("department_id", type=int) or None
    decision = request.form.get("decision")
    match_id = request.form.get("match_id", type=int)
    if decision == "same":
        execute("""UPDATE duplicate_alerts SET verification_status='Confirmed Duplicate',verified_by=%s
                   WHERE existing_person_id=%s AND new_person_name=%s AND verification_status='Pending'""",
                (session["user_id"],match_id,name))
        flash("Confirmed as duplicate. Existing person record retained; no new record created.", "success")
    else:
        execute("""INSERT INTO person_records(full_name,employee_id,email,department_id)
                   VALUES(%s,%s,%s,%s)""", (name,employee_id,email,dept_id))
        execute("""UPDATE duplicate_alerts SET verification_status='Not Duplicate',verified_by=%s
                   WHERE existing_person_id=%s AND new_person_name=%s AND verification_status='Pending'""",
                (session["user_id"],match_id,name))
        flash("Marked as a different person. New record created.", "success")
    return redirect(url_for("people"))

@app.route("/admin/alerts")
@role_required("admin")
def alerts():
    data = query("""SELECT a.*,p.full_name existing_name,p.employee_id,u.full_name verifier
        FROM duplicate_alerts a JOIN person_records p ON p.person_id=a.existing_person_id
        LEFT JOIN users u ON u.user_id=a.verified_by ORDER BY a.created_at DESC""")
    return render_template("alerts.html", alerts=data)

@app.route("/setup-demo", methods=["GET", "POST"])
def setup_demo():
    if request.method == "POST":
        try:
            departments = ["IT", "Administration", "Finance", "Human Resources"]
            for d in departments:
                execute("INSERT IGNORE INTO departments(department_name) VALUES(%s)", (d,))
            depts = {d["department_name"]: d["department_id"] for d in query("SELECT * FROM departments")}
            users = [
                ("Aarav Employee","employee@demo.com","employee","IT","EMP001"),
                ("Maya IT Approver","approver@demo.com","approver","IT","APR001"),
                ("Riya Alternate","alternate@demo.com","approver","IT","APR002"),
                ("Dev Administrator","admin@demo.com","admin","Administration","ADM001"),
            ]
            for name,email,role,dept,eid in users:
                exists = query("SELECT user_id FROM users WHERE email=%s",(email,),one=True)
                if not exists:
                    execute("""INSERT INTO users(full_name,email,password_hash,role,department_id,employee_id)
                        VALUES(%s,%s,%s,%s,%s,%s)""",
                        (name,email,generate_password_hash("Demo@123"),role,depts[dept],eid))
            sample = [
                ("Rahul Kumar","EMP100","rahul@example.test","IT"),
                ("Ananya Gowda","EMP101","ananya@example.test","Human Resources"),
                ("Lahari V Prabhu","EMP102","lahari@example.test","Administration"),
                ("Karthik Ashok Alur","EMP103","karthik@example.test","IT"),
                ("Mohammed Sameer","EMP104","sameer@example.test","Finance"),
            ]
            for n,e,em,d in sample:
                if not query("SELECT person_id FROM person_records WHERE employee_id=%s",(e,),one=True):
                    execute("INSERT INTO person_records(full_name,employee_id,email,department_id) VALUES(%s,%s,%s,%s)",
                            (n,e,em,depts[d]))
            flash("Demo data is ready. Demo password for all accounts: Demo@123", "success")
            return redirect(url_for("login"))
        except Error as e:
            flash("Database setup failed: " + str(e), "error")
    return render_template("setup_demo.html")

@app.errorhandler(Error)
def handle_db_error(error):
    return render_template("error.html", message="Database error: " + str(error)), 500

if __name__ == "__main__":
    app.run(debug=True)
