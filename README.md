# Aptora — Smart Apartment Management System

## About this project
Aptora is a Flask and PostgreSQL web application for managing apartment owners, flats, maintenance collections and expenses.
I built the backend routes, database integration and the connected HTML/CSS pages for the apartment-management workflows.
The backend uses parameterized SQL, password hashing, session-based access checks and apartment-scoped data queries.
One challenging part was connecting multiple management workflows to persistent PostgreSQL data while keeping apartment records separate.
I also added backend validation to reject duplicate owner usernames within an apartment and invalid expense amounts.
The project currently supports owner/flat management, expense tracking, maintenance collections, reports and account workflows.
If I continued developing it, I would add automated integration tests, email-based password recovery and stronger database constraints.
ChatGPT was used to review/debug code, help implement validation, and improve the README; I reviewed and tested the changes locally.

## Features
- **Authentication:** Login functionality with Werkzeug password hashing.
- **Owner Management:** Add, view and update owner information.
- **Flat Management:** Manage apartment and flat records.
- **Expense Management:** Add, edit and view apartment expenses; amounts must be finite and greater than zero.
- **Maintenance Management:** Record maintenance collections and related information.
- **Reports:** Generate expense and collection reports.
- **Role-based Access:** Restrict administrative functionality to authorized users.

## Tech stack
| Layer | Technology |
|---|---|
| Backend | Python, Flask |
| Database | PostgreSQL (Supabase-compatible) |
| Frontend | HTML, CSS |
| Security | Werkzeug password hashing, parameterized SQL |
| Server | Gunicorn |

## Run locally

### Prerequisites
- Python 3.10+
- PostgreSQL database (a Supabase PostgreSQL connection string can be used)

### Setup
```bash
git clone https://github.com/thanusha0711-bit/Aptora-Smart-Apartment-Management.git
cd Aptora-Smart-Apartment-Management
python -m venv .venv
```

Activate the virtual environment:

**Windows PowerShell**
```powershell
.venv\Scripts\Activate.ps1
```

**macOS/Linux**
```bash
source .venv/bin/activate
```

Install dependencies:
```bash
pip install -r requirements.txt
```

Set the required environment variables (use your own values; never commit them):

**Windows PowerShell**
```powershell
$env:DATABASE_URL = "YOUR_POSTGRESQL_CONNECTION_STRING"
$env:SECRET_KEY = "GENERATE_A_LONG_RANDOM_SECRET"
```

**macOS/Linux**
```bash
export DATABASE_URL="YOUR_POSTGRESQL_CONNECTION_STRING"
export SECRET_KEY="GENERATE_A_LONG_RANDOM_SECRET"
```

Start the app:
```bash
python app.py
```
Open the local address printed by Flask in your browser.

## Validation tests
Run the unit tests with:
```bash
python -m unittest discover -s tests -v
```
The tests cover positive amount parsing and rejection of zero, negative, non-numeric, empty, infinity and NaN values. They do not replace a live PostgreSQL integration test.

## Example backend behavior
- Adding an expense with `amount=250.50` is accepted if the other required form fields and database values are valid.
- Adding an expense with `amount=0`, `amount=-10` or `amount=abc` is rejected with HTTP 400.
- Adding an owner using an existing username in the same apartment is rejected with HTTP 409. Username comparisons are case-insensitive.

## Known limitations
- Duplicate username checks are performed by the application; a database-level unique constraint should also be added after checking existing data and deciding the intended uniqueness scope.
- Password recovery currently uses a demonstration OTP flow; production email/SMS delivery and rate limiting are future improvements.
- Automated live-database integration tests are not included.

## AI tool disclosure
ChatGPT was used for code review/debugging, implementing input-validation changes, and README preparation. The project owner remains responsible for the project and should disclose any other AI tools used separately.

## Project structure
- `app.py` — Flask application and backend routes.
- `templates/` — HTML templates.
- `static/` — CSS and static assets.
- `tests/` — unit tests for input validation.
- `requirements.txt` — Python dependencies.
- `render.yaml` — Render deployment configuration.
