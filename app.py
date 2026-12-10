import os, sqlite3
from datetime import datetime, timedelta
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
UPLOAD_DIR = os.path.join(BASE_DIR, "static", "uploads")
DB_PATH = os.path.join(BASE_DIR, "clean_city.db")
os.makedirs(UPLOAD_DIR, exist_ok=True)

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-key-before-deployment")
app.config["UPLOAD_FOLDER"] = UPLOAD_DIR
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn
def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('citizen','admin','cleaner'))
        );

        CREATE TABLE IF NOT EXISTS complaints (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            citizen_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            description TEXT,
            location TEXT NOT NULL,
            latitude REAL,
            longitude REAL,
            photo TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Submitted',
            cleaner_id INTEGER,
            expected_at TEXT,
            cleaner_photo TEXT,
            cleaner_latitude REAL,
            cleaner_longitude REAL,
            cleaner_note TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            citizen_feedback TEXT,
            FOREIGN KEY(citizen_id) REFERENCES users(id),
            FOREIGN KEY(cleaner_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            complaint_id INTEGER,
            message TEXT NOT NULL,
            is_read INTEGER DEFAULT 0,
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id),
            FOREIGN KEY(complaint_id) REFERENCES complaints(id)
        );
        """)

        seeds = [
            ("Demo Citizen", "citizen@cleancity.test", "citizen123", "citizen"),
            ("Demo Admin", "admin@cleancity.test", "admin123", "admin"),
            ("Demo Cleaner", "cleaner@cleancity.test", "cleaner123", "cleaner"),
        ]

        for name, email, password, role in seeds:
            exists = con.execute(
                "SELECT id FROM users WHERE email=?", (email,)
            ).fetchone()

            if not exists:
                con.execute(
                    "INSERT INTO users(name,email,password,role) VALUES(?,?,?,?)",
                    (name, email, generate_password_hash(password), role)
                )

  
        
def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper

def role_required(role):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if "user_id" not in session:
                return redirect(url_for("login"))
            if session.get("role") != role:
                flash("You do not have permission to access that page.", "error")
                return redirect(url_for("dashboard"))
            return fn(*args, **kwargs)
        return wrapper
    return decorator

def save_photo(file):
    if not file or not file.filename:
        return None
    filename = secure_filename(file.filename)
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        return None
    unique = datetime.now().strftime("%Y%m%d%H%M%S%f") + "_" + filename
    file.save(os.path.join(UPLOAD_DIR, unique))
    return unique

@app.context_processor
def inject_now():
    return {"current_year": datetime.now().year}

@app.route("/")
def index():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return render_template("index.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or not email or len(password) < 6:
            flash("Enter your name, a valid email and a password of at least 6 characters.", "error")
            return redirect(url_for("register"))
        try:
            with db() as con:
                con.execute("INSERT INTO users(name,email,password,role) VALUES(?,?,?,?)",
                            (name, email, generate_password_hash(password), "citizen"))
            flash("Account created. Please log in.", "success")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            flash("That email is already registered.", "error")
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        with db() as con:
            user = con.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if user and check_password_hash(user["password"], password):
            session.clear()
            session.update(user_id=user["id"], name=user["name"], role=user["role"])
            return redirect(url_for("dashboard"))
        flash("Incorrect email or password.", "error")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))

@app.route("/dashboard")
@login_required
def dashboard():
    role = session["role"]
    if role == "citizen":
        return redirect(url_for("citizen_dashboard"))
    if role == "admin":
        return redirect(url_for("admin_dashboard"))
    return redirect(url_for("cleaner_dashboard"))

@app.route("/citizen")
@role_required("citizen")
def citizen_dashboard():
    with db() as con:
        rows = con.execute("""
            SELECT c.*, u.name AS cleaner_name FROM complaints c
            LEFT JOIN users u ON u.id=c.cleaner_id
            WHERE c.citizen_id=? ORDER BY c.created_at DESC
        """, (session["user_id"],)).fetchall()

        notifications = con.execute("""
            SELECT * FROM notifications
            WHERE user_id=?
            ORDER BY created_at DESC
        """, (session["user_id"],)).fetchall()

    return render_template(
        "citizen.html",
        complaints=rows,
        notifications=notifications
    )
@app.route("/complaint/new", methods=["GET", "POST"])
@role_required("citizen")
def new_complaint():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        location = request.form.get("location", "").strip()
        lat = request.form.get("latitude") or None
        lon = request.form.get("longitude") or None
        photo = save_photo(request.files.get("photo"))
        if not title or not location or not photo:
            flash("Title, location and a valid photo (JPG/PNG/WEBP) are required.", "error")
            return redirect(url_for("new_complaint"))
        now = datetime.now().isoformat(timespec="minutes")
        with db() as con:
            con.execute("""INSERT INTO complaints
                (citizen_id,title,description,location,latitude,longitude,photo,status,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,'Submitted',?,?)""",
                (session["user_id"], title, description, location, lat, lon, photo, now, now))
        flash("Complaint submitted successfully.", "success")
        return redirect(url_for("citizen_dashboard"))
    return render_template("new_complaint.html")

@app.route("/admin")
@role_required("admin")
def admin_dashboard():
    import math

    with db() as con:
        complaints = con.execute("""
            SELECT c.*, citizen.name AS citizen_name, cleaner.name AS cleaner_name
            FROM complaints c
            JOIN users citizen ON citizen.id=c.citizen_id
            LEFT JOIN users cleaner ON cleaner.id=c.cleaner_id
            ORDER BY CASE c.status
                WHEN 'Submitted' THEN 0
                WHEN 'Verified' THEN 1
                WHEN 'Assigned' THEN 2
                WHEN 'In Progress' THEN 3
                WHEN 'Completed - Awaiting Admin' THEN 4
                ELSE 5 END,
                c.created_at DESC
        """).fetchall()

        notifications = con.execute("""
            SELECT * FROM notifications
            WHERE user_id=?
            ORDER BY created_at DESC
        """, (session["user_id"],)).fetchall()
        cleaners = con.execute("""
            SELECT id, name FROM users
            WHERE role='cleaner'
            ORDER BY name
        """).fetchall()
        stats = {
            
            "total": con.execute(
                "SELECT COUNT(*) FROM complaints"
            ).fetchone()[0],

            "pending": con.execute(
                "SELECT COUNT(*) FROM complaints WHERE status != 'Closed'"
            ).fetchone()[0],

            "completed": con.execute(
                "SELECT COUNT(*) FROM complaints WHERE status IN ('Completed - Awaiting Admin','Closed')"
            ).fetchone()[0],

            "submitted": con.execute(
                "SELECT COUNT(*) FROM complaints WHERE status='Submitted'"
            ).fetchone()[0],

            "resolved": con.execute(
                "SELECT COUNT(*) FROM complaints WHERE status='Closed'"
            ).fetchone()[0]
        }

    updated_complaints = []

    for row in complaints:
        c = dict(row)

        c["gps_distance_m"] = None
        c["gps_verification"] = "GPS not available"

        try:
            if (
                c["latitude"] is not None
                and c["longitude"] is not None
                and c["cleaner_latitude"] is not None
                and c["cleaner_longitude"] is not None
            ):
                lat1 = math.radians(float(c["latitude"]))
                lon1 = math.radians(float(c["longitude"]))
                lat2 = math.radians(float(c["cleaner_latitude"]))
                lon2 = math.radians(float(c["cleaner_longitude"]))

                dlat = lat2 - lat1
                dlon = lon2 - lon1

                a = (
                    math.sin(dlat / 2) ** 2
                    + math.cos(lat1) * math.cos(lat2)
                    * math.sin(dlon / 2) ** 2
                )

                a = min(1, max(0, a))

                distance = 6371000 * 2 * math.asin(math.sqrt(a))

                c["gps_distance_m"] = round(distance, 2)

                if distance <= 100:
                    c["gps_verification"] = "VERIFIED - Within 100 metres"
                    c["gps_warning"] = False
                else:
                    c["gps_verification"] = "WARNING - Outside 100 metres"
                    c["gps_warning"] = True

            else:
                c["gps_verification"] = "GPS not available"
                c["gps_warning"] = True

        except (ValueError, TypeError):
            c["gps_verification"] = "INVALID GPS COORDINATES"
            c["gps_warning"] = True

        updated_complaints.append(c)

    # Calculate citizen feedback analytics
    feedback_total = 0
    satisfied = 0
    unsatisfied = 0
    ratings = []

    for c in updated_complaints:
        feedback = c.get("citizen_feedback")

        if feedback:
            feedback_total += 1

            if "Yes, cleaned properly" in feedback:
                satisfied += 1

            elif "No, issue remains" in feedback:
                unsatisfied += 1

            if " | Rating: " in feedback:
                try:
                    rating_text = feedback.split(" | Rating: ")[1]
                    rating = float(rating_text.split("/")[0])
                    if 1 <= rating <= 5:
                        ratings.append(rating)
                except (ValueError, IndexError):
                    pass

    stats["feedback_total"] = feedback_total
    stats["satisfied"] = satisfied
    stats["unsatisfied"] = unsatisfied
    stats["average_rating"] = (
        round(sum(ratings) / len(ratings), 1) if ratings else 0
    )

    return render_template(
    "admin.html",
    complaints=updated_complaints,
    cleaners=cleaners,
    stats=stats,
    notifications=notifications
    )

@app.route("/admin/complaint/<int:cid>/assign", methods=["POST"])
@role_required("admin")
def assign_complaint(cid):
    cleaner_id = request.form.get("cleaner_id")
    expected = request.form.get("expected_at", "").strip()

    with db() as con:
        cleaner = con.execute(
            "SELECT id FROM users WHERE id=? AND role='cleaner'",
            (cleaner_id,)
        ).fetchone()

        complaint = con.execute(
            "SELECT id, citizen_id FROM complaints WHERE id=?",
            (cid,)
        ).fetchone()

        if not cleaner or not complaint:
            flash("Select a valid cleaner and complaint.", "error")

        else:
            now = datetime.now().isoformat(timespec="minutes")

            con.execute("""
                UPDATE complaints
                SET cleaner_id=?, expected_at=?, status='Assigned', updated_at=?
                WHERE id=?
            """, (cleaner_id, expected or None, now, cid))

            # Notify cleaner
            con.execute("""
                INSERT INTO notifications
                (user_id, complaint_id, message, created_at)
                VALUES (?, ?, ?, ?)
            """, (
                cleaner_id,
                cid,
                f"You have been assigned complaint #{cid}.",
                now
            ))

            # Notify citizen
            con.execute("""
                INSERT INTO notifications
                (user_id, complaint_id, message, created_at)
                VALUES (?, ?, ?, ?)
            """, (
                complaint["citizen_id"],
                cid,
                f"Your complaint #{cid} has been assigned to a cleaner.",
                now
            ))

            flash("Complaint assigned and notifications sent.", "success")

    return redirect(url_for("admin_dashboard"))
@app.route("/admin/complaint/<int:cid>/verify", methods=["POST"])
@role_required("admin")
def verify_completion(cid):
    import math

    action = request.form.get("action")
    now = datetime.now().isoformat(timespec="minutes")

    with db() as con:
        row = con.execute("""
            SELECT id, latitude, longitude,
                   cleaner_latitude, cleaner_longitude, status
            FROM complaints
            WHERE id=?
        """, (cid,)).fetchone()

        if not row:
            flash("Complaint not found.", "error")

        elif action == "approve":

            if row["status"] != "Completed - Awaiting Admin":
                flash("This complaint is not awaiting verification.", "error")

            else:
                try:
                    lat1 = math.radians(float(row["latitude"]))
                    lon1 = math.radians(float(row["longitude"]))
                    lat2 = math.radians(float(row["cleaner_latitude"]))
                    lon2 = math.radians(float(row["cleaner_longitude"]))

                    if not (-90 <= float(row["latitude"]) <= 90
                            and -180 <= float(row["longitude"]) <= 180
                            and -90 <= float(row["cleaner_latitude"]) <= 90
                            and -180 <= float(row["cleaner_longitude"]) <= 180):
                        raise ValueError("Invalid coordinates")

                    dlat = lat2 - lat1
                    dlon = lon2 - lon1

                    a = (
                        math.sin(dlat / 2) ** 2
                        + math.cos(lat1) * math.cos(lat2)
                        * math.sin(dlon / 2) ** 2
                    )

                    a = min(1, max(0, a))
                    distance = 6371000 * 2 * math.asin(math.sqrt(a))

                    if distance <= 100:
                        con.execute("""
                            UPDATE complaints
                            SET status='Closed', updated_at=?
                            WHERE id=?
                        """, (now, cid))

                        flash("GPS verified. Cleaning approved successfully.", "success")

                    else:
                        flash(
                            f"Approval blocked! Cleaner is {round(distance, 2)} metres away. Re-cleaning or verification is required.",
                            "error"
                        )

                except (ValueError, TypeError):
                    flash("Approval blocked! Valid citizen and cleaner GPS coordinates are required.", "error")

        elif action == "reopen" and row:
            con.execute("""
                UPDATE complaints
                SET status='Assigned',
                    cleaner_photo=NULL,
                    cleaner_latitude=NULL,
                    cleaner_longitude=NULL,
                    updated_at=?
                WHERE id=?
            """, (now, cid))

            flash("Task returned for re-cleaning. Cleaner must submit new proof.", "success")

    return redirect(url_for("admin_dashboard"))

@app.route("/cleaner")
@role_required("cleaner")
def cleaner_dashboard():
    with db() as con:
        rows = con.execute("""
            SELECT c.*, citizen.name AS citizen_name FROM complaints c
            JOIN users citizen ON citizen.id=c.citizen_id
            WHERE c.cleaner_id=? ORDER BY c.created_at DESC
        """, (session["user_id"],)).fetchall()

        notifications = con.execute("""
            SELECT * FROM notifications
            WHERE user_id=?
            ORDER BY created_at DESC
        """, (session["user_id"],)).fetchall()
        cleaners = con.execute(
            "SELECT id,name FROM users WHERE role='cleaner' ORDER BY name"
        ).fetchall()
    return render_template(
        "cleaner.html",
        complaints=rows,
        notifications=notifications
    )

@app.route("/cleaner/complaint/<int:cid>/start", methods=["POST"])
@role_required("cleaner")
def start_task(cid):
    now = datetime.now().isoformat(timespec="minutes")
    with db() as con:
        con.execute("""UPDATE complaints SET status='In Progress', updated_at=?
                       WHERE id=? AND cleaner_id=? AND status='Assigned'""",
                    (now, cid, session["user_id"]))
    flash("Task marked as in progress.", "success")
    return redirect(url_for("cleaner_dashboard"))

@app.route("/cleaner/complaint/<int:cid>/complete", methods=["POST"])
@role_required("cleaner")
def complete_task(cid):
    lat = request.form.get("latitude") or None
    lon = request.form.get("longitude") or None
    note = request.form.get("note", "").strip()

    # GPS is compulsory for verification
    try:
        lat = float(lat)
        lon = float(lon)

        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError

    except (TypeError, ValueError):
        flash("Please capture a valid GPS location before submitting proof.", "error")
        return redirect(url_for("cleaner_dashboard"))

    photo = save_photo(request.files.get("photo"))

    if not photo:
        flash("Please upload a valid after-cleaning photo.", "error")
        return redirect(url_for("cleaner_dashboard"))

    now = datetime.now().isoformat(timespec="minutes")

    with db() as con:
        cur = con.execute("""
            UPDATE complaints
            SET cleaner_photo=?,
                cleaner_latitude=?,
                cleaner_longitude=?,
                cleaner_note=?,
                status='Completed - Awaiting Admin',
                updated_at=?
            WHERE id=?
            AND cleaner_id=?
            AND status IN ('Assigned','In Progress')
        """, (
            photo, lat, lon, note, now,
            cid, session["user_id"]
        ))

        if cur.rowcount:
            # Notify all admins
            admins = con.execute(
                "SELECT id FROM users WHERE role='admin'"
            ).fetchall()

            for admin in admins:
                con.execute("""
                    INSERT INTO notifications
                    (user_id, complaint_id, message, created_at)
                    VALUES (?, ?, ?, ?)
                """, (
                    admin["id"],
                    cid,
                    f"Cleaner submitted completion proof for complaint #{cid}. Please verify it.",
                    now
                ))

            flash("GPS and completion proof sent to admin for verification.", "success")
        else:
            flash("Task could not be updated. Check that it is assigned to you.", "error")

    return redirect(url_for("cleaner_dashboard"))

@app.route("/citizen/complaint/<int:cid>/feedback", methods=["POST"])
@role_required("citizen")
def feedback(cid):
    value = request.form.get("feedback", "").strip()
    rating = request.form.get("rating", "").strip()

    if value not in ("Yes, cleaned properly", "No, issue remains"):
        flash("Please select a valid feedback option.", "error")
        return redirect(url_for("citizen_dashboard"))

    try:
        rating = int(rating)
        if rating < 1 or rating > 5:
            raise ValueError
    except (ValueError, TypeError):
        flash("Please select a rating between 1 and 5 stars.", "error")
        return redirect(url_for("citizen_dashboard"))

    with db() as con:
        row = con.execute(
            "SELECT id,status FROM complaints WHERE id=? AND citizen_id=?",
            (cid, session["user_id"])
        ).fetchone()

        if row and row["status"] == "Closed":
            con.execute("""
                UPDATE complaints
                SET citizen_feedback=?, updated_at=?
                WHERE id=?
            """, (
                value + " | Rating: " + str(rating) + "/5",
                datetime.now().isoformat(timespec="minutes"),
                cid
            ))

            flash("Thank you for your feedback and rating!", "success")
        else:
            flash("Feedback is available only for closed complaints.", "error")

    return redirect(url_for("citizen_dashboard"))

@app.route("/uploads/<path:filename>")
def uploaded_file(filename):
    return send_from_directory(UPLOAD_DIR, filename)

@app.errorhandler(413)
def too_large(_):
    flash("Photo is too large. Maximum upload size is 8 MB.", "error")
    return redirect(request.referrer or url_for("dashboard"))

if __name__ == "__main__":
    init_db()
    app.run(debug=True)
