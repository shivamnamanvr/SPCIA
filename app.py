"""
Smart Project Change Impact Analyzer (SPCIA)
Backend : Flask + SQLite
Modules : Auth · Projects · Change Requests · Impact Analysis
"""

from flask import (
    Flask, render_template, request,
    redirect, url_for, session, flash
)
import sqlite3
import hashlib
from functools import wraps

app = Flask(__name__)
app.secret_key = "spcia_secret_key_2024"
DATABASE = "spcia.db"

# ── Change-type options ──────────────────────────────────────────────
CHANGE_TYPES = [
    "Scope Change", "Requirement Change", "Design Change",
    "Budget Change", "Timeline Change", "Technology Change",
    "Resource Change", "Other",
]

# ── Impact multipliers (time %, cost %) ──────────────────────────────
IMPACT_RULES = {
    "Low":    {"time_pct": 5,  "cost_pct": 5,  "risk": "Low"},
    "Medium": {"time_pct": 10, "cost_pct": 15, "risk": "Medium"},
    "High":   {"time_pct": 20, "cost_pct": 25, "risk": "High"},
}


# ════════════════════════════════════════════════════════════════════
# DATABASE
# ════════════════════════════════════════════════════════════════════

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Create all tables if they do not exist yet."""
    with get_db() as conn:

        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id       INTEGER PRIMARY KEY AUTOINCREMENT,
                name     TEXT    NOT NULL,
                email    TEXT    NOT NULL UNIQUE,
                password TEXT    NOT NULL,
                role     TEXT    NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                id             INTEGER  PRIMARY KEY AUTOINCREMENT,
                name           TEXT     NOT NULL,
                description    TEXT,
                estimated_time REAL     NOT NULL,
                estimated_cost REAL     NOT NULL,
                team_size      INTEGER  NOT NULL,
                created_by     INTEGER  NOT NULL,
                created_at     DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (created_by) REFERENCES users(id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS change_requests (
                id           INTEGER  PRIMARY KEY AUTOINCREMENT,
                project_id   INTEGER  NOT NULL,
                change_type  TEXT     NOT NULL,
                description  TEXT     NOT NULL,
                complexity   TEXT     NOT NULL,
                status       TEXT     NOT NULL DEFAULT 'Pending',
                submitted_by INTEGER  NOT NULL,
                created_at   DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (project_id)   REFERENCES projects(id),
                FOREIGN KEY (submitted_by) REFERENCES users(id)
            )
        """)

        # ── Impact Analysis table ────────────────────────────────────
        # One record per change request, auto-created on CR submission.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS impact_analysis (
                id                INTEGER  PRIMARY KEY AUTOINCREMENT,
                change_request_id INTEGER  NOT NULL UNIQUE,
                project_id        INTEGER  NOT NULL,
                original_time     REAL     NOT NULL,
                original_cost     REAL     NOT NULL,
                time_pct          REAL     NOT NULL,
                cost_pct          REAL     NOT NULL,
                updated_time      REAL     NOT NULL,
                updated_cost      REAL     NOT NULL,
                time_increase     REAL     NOT NULL,
                cost_increase     REAL     NOT NULL,
                risk_level        TEXT     NOT NULL,
                created_at        DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (change_request_id) REFERENCES change_requests(id),
                FOREIGN KEY (project_id)        REFERENCES projects(id)
            )
        """)

        # ── Orphan cleanup on every startup ────────────────────────
        # Removes records left behind by projects deleted before the
        # cascade-delete fix was applied (clears the stale counts).

        # Step 1: impact records whose change request no longer exists
        conn.execute("""
            DELETE FROM impact_analysis
            WHERE change_request_id NOT IN (SELECT id FROM change_requests)
        """)

        # Step 2: impact records whose project no longer exists
        conn.execute("""
            DELETE FROM impact_analysis
            WHERE project_id NOT IN (SELECT id FROM projects)
        """)

        # Step 3: change requests whose project no longer exists
        conn.execute("""
            DELETE FROM change_requests
            WHERE project_id NOT IN (SELECT id FROM projects)
        """)

        conn.commit()


def hash_password(pw: str) -> str:
    return hashlib.sha256(pw.encode()).hexdigest()


def calculate_and_store_impact(conn, cr_id: int, project_id: int,
                                complexity: str):
    """
    Compute impact figures and insert/replace a row in impact_analysis.
    Called automatically whenever a change request is created or its
    complexity / project is edited.
    """
    rule = IMPACT_RULES[complexity]

    project = conn.execute(
        "SELECT estimated_time, estimated_cost FROM projects WHERE id = ?",
        (project_id,)
    ).fetchone()

    if not project:
        return   # safety-guard; should not happen in normal flow

    orig_time = project["estimated_time"]
    orig_cost = project["estimated_cost"]

    time_inc = round(orig_time * rule["time_pct"] / 100, 2)
    cost_inc = round(orig_cost * rule["cost_pct"] / 100, 2)

    conn.execute("""
        INSERT INTO impact_analysis
            (change_request_id, project_id,
             original_time, original_cost,
             time_pct, cost_pct,
             updated_time, updated_cost,
             time_increase, cost_increase,
             risk_level)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(change_request_id) DO UPDATE SET
            project_id    = excluded.project_id,
            original_time = excluded.original_time,
            original_cost = excluded.original_cost,
            time_pct      = excluded.time_pct,
            cost_pct      = excluded.cost_pct,
            updated_time  = excluded.updated_time,
            updated_cost  = excluded.updated_cost,
            time_increase = excluded.time_increase,
            cost_increase = excluded.cost_increase,
            risk_level    = excluded.risk_level
    """, (
        cr_id, project_id,
        orig_time, orig_cost,
        rule["time_pct"], rule["cost_pct"],
        round(orig_time + time_inc, 2),
        round(orig_cost + cost_inc, 2),
        time_inc, cost_inc,
        rule["risk"],
    ))


# ════════════════════════════════════════════════════════════════════
# DECORATORS
# ════════════════════════════════════════════════════════════════════

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to continue.", "error")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated


def pm_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if session.get("user_role") != "Project Manager":
            flash("Only Project Managers can perform this action.", "error")
            return redirect(url_for("projects"))
        return f(*args, **kwargs)
    return decorated


# ════════════════════════════════════════════════════════════════════
# AUTH
# ════════════════════════════════════════════════════════════════════

@app.route("/")
def index():
    return redirect(url_for("login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name  = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        pw    = request.form.get("password", "")
        role  = request.form.get("role", "")

        if not all([name, email, pw, role]):
            flash("All fields are required.", "error")
            return render_template("register.html")

        if role not in ("Project Manager", "Team Member"):
            flash("Invalid role.", "error")
            return render_template("register.html")

        try:
            with get_db() as conn:
                conn.execute(
                    "INSERT INTO users (name,email,password,role) VALUES(?,?,?,?)",
                    (name, email, hash_password(pw), role)
                )
                conn.commit()
            flash("Registration successful! Please log in.", "success")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            flash("An account with this email already exists.", "error")

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        pw    = request.form.get("password", "")

        if not email or not pw:
            flash("Email and password are required.", "error")
            return render_template("login.html")

        with get_db() as conn:
            user = conn.execute(
                "SELECT * FROM users WHERE email=? AND password=?",
                (email, hash_password(pw))
            ).fetchone()

        if user:
            session.update({
                "user_id":   user["id"],
                "user_name": user["name"],
                "user_role": user["role"],
            })
            return redirect(url_for("dashboard"))
        flash("Invalid email or password.", "error")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))


# ════════════════════════════════════════════════════════════════════
# DASHBOARD
# ════════════════════════════════════════════════════════════════════

@app.route("/dashboard")
@login_required
def dashboard():
    with get_db() as conn:
        projects = conn.execute("""
            SELECT p.*, u.name AS manager_name
            FROM   projects p JOIN users u ON p.created_by = u.id
            ORDER  BY p.created_at DESC LIMIT 4
        """).fetchall()

        total_projects = conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]

        recent_crs = conn.execute("""
            SELECT cr.*, p.name AS project_name, u.name AS submitter_name
            FROM   change_requests cr
            JOIN   projects p ON cr.project_id  = p.id
            JOIN   users    u ON cr.submitted_by = u.id
            ORDER  BY cr.created_at DESC LIMIT 5
        """).fetchall()

        total_crs = conn.execute("SELECT COUNT(*) FROM change_requests").fetchone()[0]

        # Latest 4 impact records for dashboard widget
        recent_impacts = conn.execute("""
            SELECT ia.*,
                   p.name  AS project_name,
                   cr.change_type,
                   cr.complexity,
                   cr.description
            FROM   impact_analysis ia
            JOIN   projects        p  ON ia.project_id        = p.id
            JOIN   change_requests cr ON ia.change_request_id = cr.id
            ORDER  BY ia.created_at DESC
            LIMIT  4
        """).fetchall()

        total_impacts = conn.execute(
            "SELECT COUNT(*) FROM impact_analysis"
        ).fetchone()[0]

        # Aggregate totals for summary bar
        agg = conn.execute("""
            SELECT
                SUM(cost_increase)  AS total_cost_impact,
                SUM(time_increase)  AS total_time_impact,
                COUNT(CASE WHEN risk_level='High'   THEN 1 END) AS high_risk,
                COUNT(CASE WHEN risk_level='Medium' THEN 1 END) AS med_risk
            FROM impact_analysis
        """).fetchone()

    return render_template(
        "dashboard.html",
        name=session["user_name"],
        role=session["user_role"],
        projects=projects,
        total_projects=total_projects,
        recent_crs=recent_crs,
        total_crs=total_crs,
        recent_impacts=recent_impacts,
        total_impacts=total_impacts,
        agg=agg,
    )


# ════════════════════════════════════════════════════════════════════
# PROJECTS
# ════════════════════════════════════════════════════════════════════

@app.route("/projects")
@login_required
def projects():
    with get_db() as conn:
        all_projects = conn.execute("""
            SELECT p.*, u.name AS manager_name
            FROM   projects p JOIN users u ON p.created_by = u.id
            ORDER  BY p.created_at DESC
        """).fetchall()
    return render_template("projects.html", projects=all_projects, role=session["user_role"])


@app.route("/projects/new", methods=["GET", "POST"])
@login_required
@pm_required
def new_project():
    if request.method == "POST":
        name      = request.form.get("name", "").strip()
        desc      = request.form.get("description", "").strip()
        est_time  = request.form.get("estimated_time", "")
        est_cost  = request.form.get("estimated_cost", "")
        team_size = request.form.get("team_size", "")

        if not all([name, est_time, est_cost, team_size]):
            flash("Name, Time (days), Cost and Team Size are required.", "error")
            return render_template("project_form.html", action="new", project=None)
        try:
            est_time  = int(est_time)    # whole days
            est_cost  = float(est_cost)
            team_size = int(team_size)
            if est_time <= 0 or est_cost <= 0 or team_size <= 0:
                raise ValueError
        except ValueError:
            flash("Time (days), Cost and Team Size must be positive numbers.", "error")
            return render_template("project_form.html", action="new", project=None)

        with get_db() as conn:
            conn.execute("""
                INSERT INTO projects
                    (name,description,estimated_time,estimated_cost,team_size,created_by)
                VALUES(?,?,?,?,?,?)
            """, (name, desc, est_time, est_cost, team_size, session["user_id"]))
            conn.commit()
        flash(f'Project "{name}" created successfully!', "success")
        return redirect(url_for("projects"))

    return render_template("project_form.html", action="new", project=None)


@app.route("/projects/<int:pid>/edit", methods=["GET", "POST"])
@login_required
@pm_required
def edit_project(pid):
    with get_db() as conn:
        project = conn.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()

    if not project:
        flash("Project not found.", "error")
        return redirect(url_for("projects"))

    if request.method == "POST":
        name      = request.form.get("name", "").strip()
        desc      = request.form.get("description", "").strip()
        est_time  = request.form.get("estimated_time", "")
        est_cost  = request.form.get("estimated_cost", "")
        team_size = request.form.get("team_size", "")

        if not all([name, est_time, est_cost, team_size]):
            flash("All required fields must be filled.", "error")
            return render_template("project_form.html", action="edit", project=project)
        try:
            est_time  = int(est_time)    # whole days
            est_cost  = float(est_cost)
            team_size = int(team_size)
            if est_time <= 0 or est_cost <= 0 or team_size <= 0:
                raise ValueError
        except ValueError:
            flash("Time (days), Cost and Team Size must be positive numbers.", "error")
            return render_template("project_form.html", action="edit", project=project)

        with get_db() as conn:
            conn.execute("""
                UPDATE projects
                SET name=?,description=?,estimated_time=?,estimated_cost=?,team_size=?
                WHERE id=?
            """, (name, desc, est_time, est_cost, team_size, pid))
            # Recalculate all impact records tied to this project
            crs = conn.execute(
                "SELECT id, complexity FROM change_requests WHERE project_id=?", (pid,)
            ).fetchall()
            for cr in crs:
                calculate_and_store_impact(conn, cr["id"], pid, cr["complexity"])
            conn.commit()

        flash(f'Project "{name}" updated. Impact figures recalculated.', "success")
        return redirect(url_for("projects"))

    return render_template("project_form.html", action="edit", project=project)


@app.route("/projects/<int:pid>/delete", methods=["POST"])
@login_required
@pm_required
def delete_project(pid):
    with get_db() as conn:
        p = conn.execute("SELECT name FROM projects WHERE id=?", (pid,)).fetchone()
        if p:
            # 1. Find all change requests belonging to this project
            cr_rows = conn.execute(
                "SELECT id FROM change_requests WHERE project_id=?", (pid,)
            ).fetchall()
            cr_ids = [r["id"] for r in cr_rows]

            # 2. Delete impact analysis records for those change requests
            if cr_ids:
                placeholders = ",".join("?" * len(cr_ids))
                conn.execute(
                    f"DELETE FROM impact_analysis WHERE change_request_id IN ({placeholders})",
                    cr_ids
                )

            # 3. Delete all change requests for this project
            conn.execute("DELETE FROM change_requests WHERE project_id=?", (pid,))

            # 4. Finally delete the project itself
            conn.execute("DELETE FROM projects WHERE id=?", (pid,))

            conn.commit()

            cr_count = len(cr_ids)
            flash(
                f'Project "{p["name"]}" deleted along with '
                f'{cr_count} change request(s) and their impact records.',
                "success"
            )
        else:
            flash("Project not found.", "error")
    return redirect(url_for("projects"))


# ════════════════════════════════════════════════════════════════════
# CHANGE REQUESTS
# ════════════════════════════════════════════════════════════════════

@app.route("/change-requests")
@login_required
def change_requests():
    with get_db() as conn:
        all_crs = conn.execute("""
            SELECT cr.*, p.name AS project_name, u.name AS submitter_name
            FROM   change_requests cr
            JOIN   projects p ON cr.project_id  = p.id
            JOIN   users    u ON cr.submitted_by = u.id
            ORDER  BY cr.created_at DESC
        """).fetchall()
    return render_template(
        "change_requests.html",
        change_requests=all_crs,
        role=session["user_role"]
    )


@app.route("/change-requests/new", methods=["GET", "POST"])
@login_required
def new_change_request():
    with get_db() as conn:
        all_projects = conn.execute(
            "SELECT id, name FROM projects ORDER BY name"
        ).fetchall()

    if request.method == "POST":
        project_id  = request.form.get("project_id", "")
        change_type = request.form.get("change_type", "").strip()
        description = request.form.get("description", "").strip()
        complexity  = request.form.get("complexity", "")

        if not all([project_id, change_type, description, complexity]):
            flash("All fields are required.", "error")
            return render_template(
                "change_request_form.html", action="new", cr=None,
                projects=all_projects, change_types=CHANGE_TYPES
            )
        if complexity not in IMPACT_RULES:
            flash("Invalid complexity value.", "error")
            return render_template(
                "change_request_form.html", action="new", cr=None,
                projects=all_projects, change_types=CHANGE_TYPES
            )

        with get_db() as conn:
            cur = conn.execute("""
                INSERT INTO change_requests
                    (project_id,change_type,description,complexity,submitted_by)
                VALUES(?,?,?,?,?)
            """, (project_id, change_type, description, complexity, session["user_id"]))
            cr_id = cur.lastrowid
            # ── Auto-calculate impact immediately ────────────────────
            calculate_and_store_impact(conn, cr_id, int(project_id), complexity)
            conn.commit()

        flash("Change request submitted and impact analysis generated!", "success")
        return redirect(url_for("impact_analysis"))

    return render_template(
        "change_request_form.html", action="new", cr=None,
        projects=all_projects, change_types=CHANGE_TYPES
    )


@app.route("/change-requests/<int:cr_id>/edit", methods=["GET", "POST"])
@login_required
@pm_required
def edit_change_request(cr_id):
    with get_db() as conn:
        cr           = conn.execute("SELECT * FROM change_requests WHERE id=?", (cr_id,)).fetchone()
        all_projects = conn.execute("SELECT id, name FROM projects ORDER BY name").fetchall()

    if not cr:
        flash("Change request not found.", "error")
        return redirect(url_for("change_requests"))

    if request.method == "POST":
        project_id  = request.form.get("project_id", "")
        change_type = request.form.get("change_type", "").strip()
        description = request.form.get("description", "").strip()
        complexity  = request.form.get("complexity", "")
        status      = request.form.get("status", "Pending")

        if not all([project_id, change_type, description, complexity]):
            flash("All fields are required.", "error")
            return render_template(
                "change_request_form.html", action="edit", cr=cr,
                projects=all_projects, change_types=CHANGE_TYPES
            )

        with get_db() as conn:
            conn.execute("""
                UPDATE change_requests
                SET project_id=?,change_type=?,description=?,complexity=?,status=?
                WHERE id=?
            """, (project_id, change_type, description, complexity, status, cr_id))
            # Recalculate impact whenever complexity / project changes
            calculate_and_store_impact(conn, cr_id, int(project_id), complexity)
            conn.commit()

        flash("Change request updated and impact recalculated.", "success")
        return redirect(url_for("change_requests"))

    return render_template(
        "change_request_form.html", action="edit", cr=cr,
        projects=all_projects, change_types=CHANGE_TYPES
    )


@app.route("/change-requests/<int:cr_id>/delete", methods=["POST"])
@login_required
@pm_required
def delete_change_request(cr_id):
    with get_db() as conn:
        cr = conn.execute("SELECT id FROM change_requests WHERE id=?", (cr_id,)).fetchone()
        if cr:
            conn.execute("DELETE FROM impact_analysis    WHERE change_request_id=?", (cr_id,))
            conn.execute("DELETE FROM change_requests    WHERE id=?", (cr_id,))
            conn.commit()
            flash("Change request and its impact analysis deleted.", "success")
        else:
            flash("Change request not found.", "error")
    return redirect(url_for("change_requests"))


# ════════════════════════════════════════════════════════════════════
# IMPACT ANALYSIS
# ════════════════════════════════════════════════════════════════════

@app.route("/impact-analysis")
@login_required
def impact_analysis():
    """Show all computed impact records with full detail."""
    with get_db() as conn:
        records = conn.execute("""
            SELECT
                ia.*,
                p.name        AS project_name,
                p.team_size,
                cr.change_type,
                cr.complexity,
                cr.description,
                cr.status,
                u.name        AS submitter_name
            FROM   impact_analysis ia
            JOIN   projects        p  ON ia.project_id        = p.id
            JOIN   change_requests cr ON ia.change_request_id = cr.id
            JOIN   users           u  ON cr.submitted_by      = u.id
            ORDER  BY ia.created_at DESC
        """).fetchall()

        # Summary aggregates
        agg = conn.execute("""
            SELECT
                COUNT(*)                                          AS total,
                SUM(cost_increase)                                AS total_cost_impact,
                SUM(time_increase)                                AS total_time_impact,
                COUNT(CASE WHEN risk_level='High'   THEN 1 END)  AS high_risk,
                COUNT(CASE WHEN risk_level='Medium' THEN 1 END)  AS med_risk,
                COUNT(CASE WHEN risk_level='Low'    THEN 1 END)  AS low_risk
            FROM impact_analysis
        """).fetchone()

    return render_template(
        "impact_analysis.html",
        records=records,
        agg=agg,
        role=session["user_role"],
    )


# ════════════════════════════════════════════════════════════════════
# ENTRY POINT
# ════════════════════════════════════════════════════════════════════

# ════════════════════════════════════════════════════════════════════
# PROFILE
# ════════════════════════════════════════════════════════════════════

@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    """View and update the logged-in user's profile."""
    with get_db() as conn:
        user = conn.execute(
            "SELECT * FROM users WHERE id=?", (session["user_id"],)
        ).fetchone()

    if request.method == "POST":
        name         = request.form.get("name", "").strip()
        new_password = request.form.get("new_password", "").strip()

        if not name:
            flash("Name cannot be empty.", "error")
            return render_template("profile.html", user=user)

        if new_password:
            if len(new_password) < 6:
                flash("Password must be at least 6 characters.", "error")
                return render_template("profile.html", user=user)
            with get_db() as conn:
                conn.execute(
                    "UPDATE users SET name=?, password=? WHERE id=?",
                    (name, hash_password(new_password), session["user_id"])
                )
                conn.commit()
        else:
            with get_db() as conn:
                conn.execute(
                    "UPDATE users SET name=? WHERE id=?",
                    (name, session["user_id"])
                )
                conn.commit()

        session["user_name"] = name
        flash("Profile updated successfully!", "success")
        return redirect(url_for("profile"))

    return render_template("profile.html", user=user)


if __name__ == "__main__":
    init_db()
    app.run(debug=True)
