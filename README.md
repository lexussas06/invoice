# SasTech Invoice Generator

Local invoice generator for SasTech Innovations (Pty) Ltd with:

- Admin login and registration of work computer users
- Saved customers for recurring invoices
- Invoice type logging (websites, design, supplier, printing, custom)
- Logged username, computer name, and location on every invoice
- Itemized line items (qty x rate) with tax rate support
- Print-friendly invoice page for browser PDF export
- CSV backup exports for invoices and customers
- Password hashing for stronger login security

## Setup

1. Install Python 3.10+.
2. Install dependencies:
   - `pip install -r requirements.txt`
3. Start app:
   - `python app.py`
4. Open:
   - [http://localhost:5000](http://localhost:5000)

## Default Admin Login

- Username: `Levy Sas`
- Password: `M1l@no06`

## Company Logo

Save your company logo image as:

- `static/logo.png`

The invoice page will display it automatically.

## Export Backups

After login:

- Invoices CSV: `/export/invoices.csv`
- Customers CSV: `/export/customers.csv`

## SQL Server (SSMS) Scripts

If you want to store data locally in Microsoft SQL Server, run these in SSMS in order:

1. `sql/01_create_database.sql`
2. `sql/02_create_tables_and_seed.sql`
3. `sql/03_sample_inserts.sql` (optional test data)
4. `sql/04_procedures_audit_and_reports.sql` (stored procedures + reports)

## Connect App to SQL Server

Set these environment variables before starting the app:

- `DB_BACKEND=sqlserver`
- `SQLSERVER_CONNECTION_STRING=Driver={ODBC Driver 17 for SQL Server};Server=localhost\\SQLEXPRESS;Database=SasTechInvoices;Trusted_Connection=yes;TrustServerCertificate=yes;`

Then run:

- `python app.py`

If you want to use SQLite again:

- remove `DB_BACKEND` (or set `DB_BACKEND=sqlite`)

### Important check

If new records do not appear in SQL Server, the app is likely still using SQLite (`invoices.db`).
Make sure you start the same terminal session where `DB_BACKEND` and `SQLSERVER_CONNECTION_STRING` are set.

## Deployment

### Option 1: Docker (recommended)

1. Build image:
   - `docker build -t sastech-invoice .`
2. Run container:
   - `docker run -d -p 5000:5000 --name sastech-invoice -e SECRET_KEY="your-strong-secret" -e DB_BACKEND=sqlite sastech-invoice`
3. Open:
   - [http://localhost:5000](http://localhost:5000)

For SQL Server in Docker, pass `DB_BACKEND=sqlserver` and `SQLSERVER_CONNECTION_STRING`.

### Option 2: Direct server (no Docker)

1. Install packages:
   - `pip install -r requirements.txt`
2. Set production env variables:
   - `SECRET_KEY=your-strong-secret`
   - `PORT=5000`
3. Start with Gunicorn:
   - `gunicorn wsgi:application --bind 0.0.0.0:5000`

### Deployment files added

- `wsgi.py`
- `Procfile`
- `Dockerfile`
- `.env.example`
