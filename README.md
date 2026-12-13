# Aptora – Smart Apartment Management System

## About this project

Aptora is a Flask and PostgreSQL web application designed to simplify apartment management.
I built the backend routes, database integration, and connected HTML/CSS pages for managing owners, flats, maintenance collections, and expenses.
I implemented authentication, password hashing, session-based access checks, and apartment-specific data handling.
The hardest problem I worked on was connecting different management features to a shared PostgreSQL database while keeping apartment records properly separated.
I also worked on backend input validation to prevent duplicate usernames and invalid expense amounts.
The project currently supports owner and flat management, expense tracking, maintenance collections, and reports.
If I continue developing it, I would add more automated integration tests, email-based password recovery, and database-level uniqueness constraints.

## Features

- **User authentication:** Login, password hashing, and session-based access.
- **Owner management:** Add, view, and edit apartment owners.
- **Flat management:** Manage apartment flat information.
- **Expense management:** Add, view, and edit expenses with positive-amount validation.
- **Maintenance management:** Manage maintenance collections.
- **Reports:** Generate expense and collection reports.
- **Input validation:** Reject duplicate usernames within an apartment and invalid expense amounts.
- **Responsive interface:** HTML and CSS-based application pages.

## Tech stack

| Component | Technology |
|---|---|
| Backend | Python, Flask |
| Database | PostgreSQL |
| Database hosting | Supabase-compatible PostgreSQL |
| Frontend | HTML, CSS |
| Password security | Werkzeug |
| Deployment support | Gunicorn, Render |

## How to run locally

### Prerequisites

- Python 3.10 or later
- PostgreSQL database (a Supabase PostgreSQL database can also be used)
- Git

### 1. Clone the repository

```bash
git clone https://github.com/thanusha0711-bit/Aptora-Smart-Apartment-Management.git
cd Aptora-Smart-Apartment-Management
```

### 2. Create a virtual environment

```bash
python -m venv .venv
```

Activate it:

**Windows PowerShell**
```powershell
.venv\Scripts\Activate.ps1
```

**macOS/Linux**
```bash
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Set the database connection string and Flask secret key. Do not commit these values to GitHub.

**Windows PowerShell**
```powershell
$env:DATABASE_URL = "YOUR_POSTGRESQL_CONNECTION_STRING"
$env:SECRET_KEY = "YOUR_RANDOM_SECRET_KEY"
```

**macOS/Linux**
```bash
export DATABASE_URL="YOUR_POSTGRESQL_CONNECTION_STRING"
export SECRET_KEY="YOUR_RANDOM_SECRET_KEY"
```

### 5. Start the application

```bash
python app.py
```

Open the local URL printed in the terminal.

The application requires a correctly configured PostgreSQL database.

## Testing

Run the automated validation tests:

```bash
python -m unittest discover -s tests -v
```

The validation tests cover:
- Positive integer and decimal amounts.
- Zero and negative amounts.
- Empty and non-numeric values.
- Infinity and NaN.

The application was also manually tested for duplicate username registration, invalid expense amounts, valid expense entry, editing expenses, and data persistence.

These manual checks were performed locally; automated live-database integration tests are not currently included.

## Example validation behaviour

| Input | Expected result |
|---|---|
| Expense amount: `250.50` | Accepted |
| Expense amount: `0` | Rejected |
| Expense amount: `-100` | Rejected |
| Expense amount: `abc` | Rejected |
| Existing username in the same apartment | Registration rejected |

## Known limitations and future improvements

- Database-level unique constraints should be added for usernames after confirming the intended uniqueness scope.
- Password recovery currently uses a demonstration OTP workflow; production email/SMS delivery and rate limiting are future improvements.
- Automated integration tests against a live PostgreSQL database are not included.
- Additional security testing and production deployment checks are still needed.

## AI tool disclosure

**ChatGPT (OpenAI):** Used for code review, debugging assistance, implementing and reviewing input-validation changes, and README preparation. I reviewed the suggested changes and tested the application locally.

No other AI tools were used.  
*(If you used another AI tool during development, add its name and what you used it for here.)*

## Project structure

```text
Aptora-Smart-Apartment-Management/
│
├── app.py
├── validation.py
├── requirements.txt
├── README.md
├── render.yaml
│
├── static/
│   └── CSS, images and other static assets
│
├── templates/
│   └── HTML application pages
│
└── tests/
    └── test_validation.py
```
