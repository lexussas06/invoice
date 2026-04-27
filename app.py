from __future__ import annotations

import csv
import io
import os
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from flask import (
    Flask,
    Response,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

try:
    import pyodbc
except ImportError:  # pragma: no cover - optional unless SQL Server mode is used
    pyodbc = None


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "invoices.db"
DB_BACKEND = os.environ.get("DB_BACKEND", "sqlite").strip().lower()
SQLSERVER_CONNECTION_STRING = os.environ.get("SQLSERVER_CONNECTION_STRING", "").strip()
ADMIN_USERNAME = "Levy Sas"
ADMIN_PASSWORD = "M1l@no06"


def create_app() -> Flask:
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-this-in-production")

    @app.before_request
    def before_request() -> None:
        g.db = get_db()

    @app.teardown_appcontext
    def teardown_db(exception: Exception | None) -> None:
        db = g.pop("db", None)
        if db is not None:
            db.close()

    @app.route("/")
    def index() -> Any:
        if not current_user():
            return redirect(url_for("login"))
        return redirect(url_for("dashboard"))

    @app.route("/login", methods=["GET", "POST"])
    def login() -> Any:
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "").strip()
            user = query_one("SELECT * FROM users WHERE username = ?", (username,))
            if user and not verify_password(user, password):
                user = None
            if not user:
                flash("Invalid login details.", "error")
                return render_template("login.html")

            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["is_admin"] = bool(user["is_admin"])
            session["computer_name"] = user["computer_name"]
            session["location"] = user["location"]
            session["last_login_at"] = datetime.utcnow().isoformat(timespec="seconds")
            log_login_event(user["id"], user["username"], user["computer_name"], user["location"])
            flash("Logged in successfully.", "success")
            return redirect(url_for("dashboard"))

        return render_template("login.html")

    @app.route("/logout")
    def logout() -> Any:
        session.clear()
        flash("Logged out.", "success")
        return redirect(url_for("login"))

    @app.route("/dashboard")
    def dashboard() -> Any:
        user = require_user()
        if user is None:
            return redirect(url_for("login"))

        invoices = query_all(
            """
            SELECT id, invoice_number, customer_name, invoice_type, total_amount, created_by,
                   computer_name, location, created_at
            FROM invoices
            ORDER BY created_at DESC
            """
        )
        customers = query_all("SELECT * FROM customers ORDER BY name ASC")
        return render_template(
            "dashboard.html",
            invoices=invoices,
            customers=customers,
            user=user,
        )

    @app.route("/admin/workstations", methods=["GET", "POST"])
    def manage_workstations() -> Any:
        user = require_admin()
        if user is None:
            return redirect(url_for("dashboard"))

        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "").strip()
            computer_name = request.form.get("computer_name", "").strip()
            location = request.form.get("location", "").strip()

            if not username or not password or not computer_name or not location:
                flash("All fields are required.", "error")
            else:
                exists = query_one("SELECT id FROM users WHERE username = ?", (username,))
                if exists:
                    flash("Username already exists.", "error")
                else:
                    execute(
                        """
                        INSERT INTO users (username, password_hash, is_admin, computer_name, location)
                        VALUES (?, ?, 0, ?, ?)
                        """,
                        (username, generate_password_hash(password), computer_name, location),
                    )
                    flash("Work computer user registered.", "success")

        users = query_all("SELECT * FROM users ORDER BY is_admin DESC, username ASC")
        return render_template("workstations.html", users=users, user=user)

    @app.route("/customers", methods=["GET", "POST"])
    def customers() -> Any:
        user = require_user()
        if user is None:
            return redirect(url_for("login"))

        if request.method == "POST":
            name = request.form.get("name", "").strip()
            email = request.form.get("email", "").strip()
            phone = request.form.get("phone", "").strip()
            address = request.form.get("address", "").strip()

            if not name:
                flash("Customer name is required.", "error")
            else:
                execute(
                    """
                    INSERT INTO customers (name, email, phone, address)
                    VALUES (?, ?, ?, ?)
                    """,
                    (name, email, phone, address),
                )
                flash("Customer saved.", "success")
        customer_rows = query_all("SELECT * FROM customers ORDER BY created_at DESC")
        return render_template("customers.html", customers=customer_rows, user=user)

    @app.route("/invoice/new", methods=["GET", "POST"])
    def create_invoice() -> Any:
        user = require_user()
        if user is None:
            return redirect(url_for("login"))

        customers = query_all("SELECT * FROM customers ORDER BY name ASC")
        if request.method == "POST":
            customer_name = request.form.get("customer_name", "").strip()
            customer_email = request.form.get("customer_email", "").strip()
            customer_address = request.form.get("customer_address", "").strip()
            description = request.form.get("description", "").strip()
            invoice_type = request.form.get("invoice_type", "").strip()
            custom_invoice_type = request.form.get("custom_invoice_type", "").strip()
            tax_rate_text = request.form.get("tax_rate", "0").strip()
            line_descriptions = request.form.getlist("item_description[]")
            line_quantities = request.form.getlist("item_quantity[]")
            line_rates = request.form.getlist("item_rate[]")

            if invoice_type == "custom":
                invoice_type = custom_invoice_type or "custom"

            try:
                tax_rate = float(tax_rate_text)
            except ValueError:
                flash("Tax rate must be a valid number.", "error")
                return render_template("invoice_form.html", customers=customers, user=user)

            invoice_items = build_invoice_items(line_descriptions, line_quantities, line_rates)
            if not invoice_items:
                flash("Add at least one line item with quantity and rate.", "error")
                return render_template("invoice_form.html", customers=customers, user=user)

            if not customer_name or not invoice_type:
                flash("Customer and invoice type are required.", "error")
                return render_template("invoice_form.html", customers=customers, user=user)

            subtotal_amount = sum(item["line_total"] for item in invoice_items)
            tax_amount = round(subtotal_amount * (tax_rate / 100), 2)
            total_amount = round(subtotal_amount + tax_amount, 2)
            invoice_number = next_invoice_number()
            invoice_id = execute_returning_id(
                """
                INSERT INTO invoices (
                    invoice_number, customer_name, customer_email, customer_address,
                    description, invoice_type, subtotal_amount, tax_rate,
                    tax_amount, total_amount, created_by, computer_name, location, login_time
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    invoice_number,
                    customer_name,
                    customer_email,
                    customer_address,
                    description,
                    invoice_type,
                    subtotal_amount,
                    tax_rate,
                    tax_amount,
                    total_amount,
                    session.get("username"),
                    session.get("computer_name"),
                    session.get("location"),
                    session.get("last_login_at"),
                ),
            )
            insert_invoice_items(invoice_id, invoice_items)
            flash(f"Invoice {invoice_number} created.", "success")
            return redirect(url_for("view_invoice", invoice_number=invoice_number))

        return render_template("invoice_form.html", customers=customers, user=user)

    @app.route("/invoice/<invoice_number>")
    def view_invoice(invoice_number: str) -> Any:
        user = require_user()
        if user is None:
            return redirect(url_for("login"))

        invoice = query_one("SELECT * FROM invoices WHERE invoice_number = ?", (invoice_number,))
        if not invoice:
            flash("Invoice not found.", "error")
            return redirect(url_for("dashboard"))
        invoice_items = query_all(
            """
            SELECT item_description, quantity, unit_rate, line_total
            FROM invoice_items
            WHERE invoice_id = ?
            ORDER BY id ASC
            """,
            (invoice["id"],),
        )
        return render_template("invoice_view.html", invoice=invoice, invoice_items=invoice_items, user=user)

    @app.route("/export/invoices.csv")
    def export_invoices_csv() -> Response | Any:
        user = require_user()
        if user is None:
            return redirect(url_for("login"))
        rows = query_all(
            """
            SELECT invoice_number, customer_name, customer_email, customer_address,
                   invoice_type, subtotal_amount, tax_rate, tax_amount, total_amount,
                   created_by, computer_name, location, login_time, created_at
            FROM invoices
            ORDER BY created_at DESC
            """
        )
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "invoice_number",
                "customer_name",
                "customer_email",
                "customer_address",
                "invoice_type",
                "subtotal_amount",
                "tax_rate",
                "tax_amount",
                "total_amount",
                "created_by",
                "computer_name",
                "location",
                "login_time",
                "created_at",
            ]
        )
        for row in rows:
            writer.writerow([row[k] for k in row.keys()])
        return csv_response(output.getvalue(), "sastech_invoices.csv")

    @app.route("/export/customers.csv")
    def export_customers_csv() -> Response | Any:
        user = require_user()
        if user is None:
            return redirect(url_for("login"))
        rows = query_all(
            "SELECT name, email, phone, address, created_at FROM customers ORDER BY created_at DESC"
        )
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["name", "email", "phone", "address", "created_at"])
        for row in rows:
            writer.writerow([row[k] for k in row.keys()])
        return csv_response(output.getvalue(), "sastech_customers.csv")

    return app


def get_db() -> Any:
    if "db" not in g:
        conn = create_connection()
        g.db = conn
    return g.db


def create_connection() -> Any:
    if DB_BACKEND == "sqlserver":
        if pyodbc is None:
            raise RuntimeError(
                "pyodbc is required for SQL Server mode. Install dependencies from requirements.txt."
            )
        if not SQLSERVER_CONNECTION_STRING:
            raise RuntimeError(
                "SQLSERVER_CONNECTION_STRING is required when DB_BACKEND=sqlserver."
            )
        return pyodbc.connect(SQLSERVER_CONNECTION_STRING)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def query_all(sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    db = get_db()
    cursor = db.cursor() if DB_BACKEND == "sqlserver" else db
    cursor.execute(sql, params)
    return rows_to_dicts(cursor)


def query_one(sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
    db = get_db()
    cursor = db.cursor() if DB_BACKEND == "sqlserver" else db
    cursor.execute(sql, params)
    rows = rows_to_dicts(cursor)
    return rows[0] if rows else None


def execute(sql: str, params: tuple[Any, ...] = ()) -> None:
    db = get_db()
    cursor = db.cursor() if DB_BACKEND == "sqlserver" else db
    cursor.execute(sql, params)
    db.commit()


def execute_returning_id(sql: str, params: tuple[Any, ...] = ()) -> int:
    db = get_db()
    if DB_BACKEND == "sqlserver":
        cursor = db.cursor()
        cursor.execute(sql, params)
        cursor.execute("SELECT CAST(SCOPE_IDENTITY() AS INT) AS id")
        row = cursor.fetchone()
        identity_value = row[0] if row else None
        if identity_value is None:
            table_name = extract_insert_table_name(sql)
            if table_name:
                cursor.execute(f"SELECT TOP 1 id FROM {table_name} ORDER BY id DESC")
                fallback_row = cursor.fetchone()
                identity_value = fallback_row[0] if fallback_row else None
        db.commit()
        return int(identity_value) if identity_value is not None else 0
    cursor = db.execute(sql, params)
    db.commit()
    return int(cursor.lastrowid)


def extract_insert_table_name(sql: str) -> str | None:
    match = re.search(r"INSERT\s+INTO\s+([a-zA-Z0-9_\.]+)", sql, re.IGNORECASE)
    return match.group(1) if match else None


def rows_to_dicts(cursor: Any) -> list[dict[str, Any]]:
    description = cursor.description or []
    columns = [col[0].lower() for col in description]
    rows = cursor.fetchall()
    if not columns and rows:
        # sqlite row_factory can return mapping-like rows without description.
        return [dict(row) for row in rows]
    output: list[dict[str, Any]] = []
    for row in rows:
        if isinstance(row, sqlite3.Row):
            output.append(dict(row))
        else:
            output.append({columns[i]: row[i] for i in range(len(columns))})
    return output


def csv_response(content: str, filename: str) -> Response:
    return Response(
        content,
        mimetype="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def verify_password(user: dict[str, Any], raw_password: str) -> bool:
    hashed = user["password_hash"] if "password_hash" in user.keys() else None
    if hashed:
        return check_password_hash(hashed, raw_password)
    legacy_password = user["password"] if "password" in user.keys() else None
    if legacy_password and legacy_password == raw_password:
        # Auto-upgrade a legacy plaintext password on successful login.
        execute(
            "UPDATE users SET password_hash = ?, password = NULL WHERE id = ?",
            (generate_password_hash(raw_password), user["id"]),
        )
        return True
    return False


def build_invoice_items(
    descriptions: list[str], quantities: list[str], rates: list[str]
) -> list[dict[str, float | str]]:
    items: list[dict[str, float | str]] = []
    max_rows = max(len(descriptions), len(quantities), len(rates))
    for index in range(max_rows):
        description = descriptions[index].strip() if index < len(descriptions) else ""
        qty_text = quantities[index].strip() if index < len(quantities) else ""
        rate_text = rates[index].strip() if index < len(rates) else ""
        if not description and not qty_text and not rate_text:
            continue
        if not description or not qty_text or not rate_text:
            continue
        try:
            quantity = float(qty_text)
            unit_rate = float(rate_text)
        except ValueError:
            continue
        if quantity <= 0 or unit_rate < 0:
            continue
        line_total = round(quantity * unit_rate, 2)
        items.append(
            {
                "item_description": description,
                "quantity": quantity,
                "unit_rate": unit_rate,
                "line_total": line_total,
            }
        )
    return items


def insert_invoice_items(invoice_id: int, items: list[dict[str, float | str]]) -> None:
    db = get_db()
    sql = """
    INSERT INTO invoice_items (invoice_id, item_description, quantity, unit_rate, line_total)
    VALUES (?, ?, ?, ?, ?)
    """
    payload = [
        (
            invoice_id,
            item["item_description"],
            item["quantity"],
            item["unit_rate"],
            item["line_total"],
        )
        for item in items
    ]
    if DB_BACKEND == "sqlserver":
        cursor = db.cursor()
        cursor.executemany(sql, payload)
    else:
        db.executemany(sql, payload)
    db.commit()


def log_login_event(user_id: int, username: str, computer_name: str, location: str) -> None:
    try:
        execute(
            """
            INSERT INTO login_audit (user_id, username, computer_name, location, login_time)
            VALUES (?, ?, ?, ?, ?)
            """,
            (user_id, username, computer_name, location, datetime.utcnow().isoformat(timespec="seconds")),
        )
    except Exception:
        # Keep login flow resilient if the audit table has not been created yet.
        return


def current_user() -> dict[str, Any] | None:
    user_id = session.get("user_id")
    if not user_id:
        return None
    row = query_one("SELECT * FROM users WHERE id = ?", (user_id,))
    return dict(row) if row else None


def require_user() -> dict[str, Any] | None:
    return current_user()


def require_admin() -> dict[str, Any] | None:
    user = current_user()
    if not user or not user.get("is_admin"):
        flash("Admin access required.", "error")
        return None
    return user


def next_invoice_number() -> str:
    row = query_one("SELECT COUNT(*) AS c FROM invoices")
    count = int(row["c"]) if row else 0
    return f"SAS-{datetime.utcnow().year}-{count + 1:04d}"


def init_db() -> None:
    if DB_BACKEND == "sqlserver":
        # SQL Server schema is created via SSMS scripts.
        conn = create_connection()
        conn.close()
        return

    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT,
            password TEXT,
            is_admin INTEGER NOT NULL DEFAULT 0,
            computer_name TEXT NOT NULL,
            location TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT,
            phone TEXT,
            address TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS invoices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            invoice_number TEXT UNIQUE NOT NULL,
            customer_name TEXT NOT NULL,
            customer_email TEXT,
            customer_address TEXT,
            description TEXT NOT NULL,
            invoice_type TEXT NOT NULL,
            subtotal_amount REAL NOT NULL DEFAULT 0,
            tax_rate REAL NOT NULL DEFAULT 0,
            tax_amount REAL NOT NULL DEFAULT 0,
            total_amount REAL NOT NULL,
            created_by TEXT NOT NULL,
            computer_name TEXT NOT NULL,
            location TEXT NOT NULL,
            login_time TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS invoice_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            invoice_id INTEGER NOT NULL,
            item_description TEXT NOT NULL,
            quantity REAL NOT NULL,
            unit_rate REAL NOT NULL,
            line_total REAL NOT NULL,
            FOREIGN KEY (invoice_id) REFERENCES invoices(id)
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS login_audit (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            username TEXT NOT NULL,
            computer_name TEXT NOT NULL,
            location TEXT NOT NULL,
            login_time TEXT NOT NULL
        )
        """
    )
    ensure_column(conn, "users", "password_hash", "TEXT")
    ensure_column(conn, "users", "password", "TEXT")
    ensure_column(conn, "invoices", "subtotal_amount", "REAL NOT NULL DEFAULT 0")
    ensure_column(conn, "invoices", "tax_rate", "REAL NOT NULL DEFAULT 0")
    ensure_column(conn, "invoices", "tax_amount", "REAL NOT NULL DEFAULT 0")

    desired_admin = conn.execute("SELECT id FROM users WHERE username = ?", (ADMIN_USERNAME,)).fetchone()
    legacy_admin = conn.execute("SELECT id FROM users WHERE username = 'admin'").fetchone()
    if desired_admin:
        conn.execute(
            """
            UPDATE users
            SET password_hash = ?, password = NULL, is_admin = 1
            WHERE username = ?
            """,
            (generate_password_hash(ADMIN_PASSWORD), ADMIN_USERNAME),
        )
    elif legacy_admin:
        conn.execute(
            """
            UPDATE users
            SET username = ?, password_hash = ?, password = NULL, is_admin = 1
            WHERE username = 'admin'
            """,
            (ADMIN_USERNAME, generate_password_hash(ADMIN_PASSWORD)),
        )
    else:
        conn.execute(
            """
            INSERT INTO users (username, password_hash, is_admin, computer_name, location)
            VALUES (?, ?, 1, 'ADMIN-PC', 'Head Office')
            """
            ,
            (ADMIN_USERNAME, generate_password_hash(ADMIN_PASSWORD)),
        )
    conn.commit()
    conn.close()


def ensure_column(conn: sqlite3.Connection, table_name: str, column_name: str, definition: str) -> None:
    columns = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    existing = {col[1] for col in columns}
    if column_name not in existing:
        conn.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {definition}")


app = create_app()


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000, debug=True)
