from flask import Flask, render_template, request, redirect, session, send_file, jsonify, abort
from werkzeug.security import generate_password_hash, check_password_hash
from validation import parse_positive_amount
import os, io, random, hmac, secrets, time, html
import psycopg2
from datetime import datetime
from openpyxl import Workbook
from openpyxl.styles import Font

apartment_code = "APT" + str(random.randint(1000,9999))

from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY")
if not app.secret_key:
    raise RuntimeError("Set the SECRET_KEY environment variable before starting Aptora.")

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)

DATABASE_URL = os.environ.get("DATABASE_URL")


def get_db():
    return psycopg2.connect(
        DATABASE_URL,
        sslmode="require"
    )


def verify_and_upgrade_password(stored_password, entered_password):
    """Verify a password and transparently upgrade legacy plaintext values."""
    if not stored_password or entered_password is None:
        return False, None

    if stored_password.startswith(("scrypt:", "pbkdf2:")):
        try:
            return check_password_hash(stored_password, entered_password), None
        except (ValueError, TypeError):
            return False, None

    if hmac.compare_digest(str(stored_password), str(entered_password)):
        return True, generate_password_hash(entered_password)

    return False, None

# ================= INIT DB =================
def init_db():
    db = get_db()
    cur = db.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id SERIAL PRIMARY KEY,
        username TEXT,
        password TEXT,
        role TEXT
    );
    """)

    cur.execute("""
    ALTER TABLE users
        ADD COLUMN IF NOT EXISTS apartment_id INTEGER;
    """)

    cur.execute("""
    ALTER TABLE users
        ADD COLUMN IF NOT EXISTS flat_ids TEXT;
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS apartments (
        id SERIAL PRIMARY KEY,
        apartment_name TEXT UNIQUE,
        apartment_code TEXT UNIQUE,
        address TEXT,
        maintenance_amount REAL
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS flats (
        id SERIAL PRIMARY KEY,
        number TEXT,
        owner TEXT
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS collections (
        id SERIAL PRIMARY KEY,
        flat_id INTEGER,
        amount REAL,
        date DATE,
        description TEXT,
        months_paid INTEGER DEFAULT 1        
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS expenses (
        id SERIAL PRIMARY KEY,
        category TEXT,
        amount REAL,
        date DATE,
        description TEXT
    );
    """)
    cur.execute("""
    ALTER TABLE flats
        ADD COLUMN IF NOT EXISTS apartment_id INTEGER;
    """)

    cur.execute("""
    ALTER TABLE collections
        ADD COLUMN IF NOT EXISTS apartment_id INTEGER;
    """)

    cur.execute("""
    ALTER TABLE expenses
        ADD COLUMN IF NOT EXISTS apartment_id INTEGER;
    """)

    db.commit()
    cur.close()
    db.close()

@app.route('/create_users')
def create_users():
    # Legacy demo endpoint removed: it previously created public default accounts.
    abort(404)

# ================= REGISTER APARTMENT =================
@app.route('/register_apartment', methods=['GET', 'POST'])
def register_apartment():

    if request.method == 'POST':

        apartment_name = request.form['apartment_name']
        address = request.form['address']
        maintenance_amount = request.form['maintenance_amount']
        opening_balance = request.form['opening_balance']

        username = request.form['username']
        password = request.form['password']

        flat_numbers = request.form.getlist('flat_no[]')
        owner_names = request.form.getlist('owner_name[]')

        import random

        apartment_code = "APT" + str(random.randint(1000, 9999))

        db = get_db()
        cur = db.cursor()

        try:

            # ================= CREATE APARTMENT =================

            cur.execute("""
                INSERT INTO apartments
                (
                    name,
                    address,
                    apartment_code,
                    maintenance_amount,
                    opening_balance
                )
                VALUES (%s,%s,%s,%s,%s)
                RETURNING id
            """,
            (
                apartment_name,
                address,
                apartment_code,
                maintenance_amount,
                opening_balance
            ))

            apartment_id = cur.fetchone()[0]

            # ================= CREATE ADMIN =================

            cur.execute("""
                INSERT INTO users
                (
                    username,
                    password,
                    role,
                    apartment_id
                )
                VALUES (%s,%s,%s,%s)
            """,
            (
                username,
                generate_password_hash(password),
                "admin",
                apartment_id
            ))

            # ================= INSERT FLATS =================

            for flat_no, owner_name in zip(
                flat_numbers,
                owner_names
            ):

                cur.execute("""
                    INSERT INTO flats
                    (
                        number,
                        owner,
                        apartment_id
                    )
                    VALUES (%s,%s,%s)
                """,
                (
                    flat_no,
                    owner_name,
                    apartment_id
                ))

            db.commit()

            return f"""
            <h2>Apartment Created Successfully!</h2>
            <b>Apartment Name:</b> {html.escape(str(apartment_name))}<br>
            <b>Apartment Code:</b> {html.escape(str(apartment_code))}<br>
            <b>Opening Balance:</b> ₹{html.escape(str(opening_balance))}<br>
            <b>Maintenance Amount:</b> ₹{html.escape(str(maintenance_amount))}<br>
            <b>Admin Username:</b> {html.escape(str(username))}<br>
            <p>Your admin account has been created. Sign in using the password you chose.</p>
            <a href="/login">Go to Login</a>
            """

        except Exception as e:

            db.rollback()

            return f"Error: {str(e)}"

        finally:

            cur.close()
            db.close()

    return render_template("register_apartment.html")

# ================= LOGIN =================
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        apartment_code = request.form.get('apartment_code', '').strip()
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')

        db = None
        cur = None
        try:
            db = get_db()
            cur = db.cursor()
            cur.execute("""
                SELECT
                    u.id,
                    u.username,
                    u.password,
                    u.role,
                    u.flat_ids,
                    u.apartment_id
                FROM users u
                JOIN apartments a ON u.apartment_id = a.id
                WHERE u.username = %s AND a.apartment_code = %s
            """, (username, apartment_code))
            user = cur.fetchone()

            if user:
                valid, upgraded_hash = verify_and_upgrade_password(user[2], password)
                if valid:
                    if upgraded_hash:
                        cur.execute(
                            "UPDATE users SET password=%s WHERE id=%s",
                            (upgraded_hash, user[0])
                        )
                        db.commit()

                    session.clear()
                    session['user'] = user[1]
                    session['role'] = user[3]
                    session['flat_ids'] = user[4]
                    session['apartment_id'] = user[5]
                    return redirect('/')

            return "Invalid credentials"

        except Exception:
            app.logger.exception("Login failed")
            return "Unable to log in. Please try again."
        finally:
            if cur:
                cur.close()
            if db:
                db.close()

    return render_template("login.html")


@app.route('/api/login', methods=['POST'])
def api_login():
    data = request.get_json(silent=True) or {}
    username = str(data.get('username', '')).strip()
    password = data.get('password', '')
    apartment_code = str(data.get('apartment_code', '')).strip()

    if not username or not password or not apartment_code:
        return {"status": "fail"}, 400

    db = None
    cur = None
    try:
        db = get_db()
        cur = db.cursor()
        cur.execute("""
            SELECT u.id, u.password
            FROM users u
            JOIN apartments a ON u.apartment_id = a.id
            WHERE u.username=%s AND a.apartment_code=%s
        """, (username, apartment_code))
        user = cur.fetchone()

        if not user:
            return {"status": "fail"}, 401

        valid, upgraded_hash = verify_and_upgrade_password(user[1], password)
        if not valid:
            return {"status": "fail"}, 401

        if upgraded_hash:
            cur.execute("UPDATE users SET password=%s WHERE id=%s",
                        (upgraded_hash, user[0]))
            db.commit()

        return {"status": "success"}
    except Exception:
        app.logger.exception("API login failed")
        return {"status": "error"}, 500
    finally:
        if cur:
            cur.close()
        if db:
            db.close()


@app.route('/forgot_password', methods=['GET', 'POST'])
def forgot_password():
    message = None
    otp = None
    db = None
    cur = None

    try:
        if request.method == 'POST':
            db = get_db()
            cur = db.cursor()
            action = request.form.get('action')

            if action == "send":
                username = request.form.get('username', '').strip()
                cur.execute(
                    "SELECT id FROM users WHERE username=%s ORDER BY id LIMIT 1",
                    (username,)
                )
                user = cur.fetchone()

                if not user:
                    message = "User not found"
                else:
                    otp = str(secrets.randbelow(900000) + 100000)
                    session['otp'] = otp
                    session['otp_created_at'] = time.time()
                    session['reset_user_id'] = user[0]
                    message = "Verification code generated. This demo currently displays the code on this page."

            elif action == "reset":
                entered_otp = request.form.get('entered_otp', '').strip()
                new_password = request.form.get('new_password', '')

                otp_valid = (
                    session.get('otp')
                    and entered_otp == session.get('otp')
                    and time.time() - session.get('otp_created_at', 0) <= 300
                    and session.get('reset_user_id')
                )

                if not otp_valid:
                    message = "Invalid or expired OTP. Please request a new code."
                    session.pop('otp', None)
                    session.pop('otp_created_at', None)
                    session.pop('reset_user_id', None)
                elif not new_password:
                    message = "Please enter a new password."
                else:
                    cur.execute(
                        "UPDATE users SET password=%s WHERE id=%s",
                        (generate_password_hash(new_password), session['reset_user_id'])
                    )
                    db.commit()
                    session.pop('otp', None)
                    session.pop('otp_created_at', None)
                    session.pop('reset_user_id', None)
                    message = "Password updated! Please log in."

    except Exception:
        app.logger.exception("Password reset failed")
        message = "Unable to reset password. Please try again."
    finally:
        if cur:
            cur.close()
        if db:
            db.close()

    # Re-display the current code only during the demo flow; it is not emailed.
    if session.get('otp') and time.time() - session.get('otp_created_at', 0) <= 300:
        otp = session['otp']

    return render_template("forgot_password.html", message=message, otp=otp)


@app.route('/logout')
def logout():
    session.clear()
    return redirect('/login')

# ================= HOME =================
@app.route('/')
def home():

    if 'user' not in session:
        return redirect('/login')

    apartment_id = session['apartment_id']

    db = get_db()
    cur = db.cursor()

    # ================= APARTMENT DETAILS =================

    cur.execute("""
        SELECT
            name,
            apartment_code,
            maintenance_amount,
            opening_balance
        FROM apartments
        WHERE id=%s
    """, (apartment_id,))

    apartment = cur.fetchone()

    apartment_name = apartment[0]
    apartment_code = apartment[1]
    maintenance_amount = float(apartment[2] or 0)
    opening_balance = float(apartment[3] or 0)

    # ================= TOTAL FLATS =================

    cur.execute("""
        SELECT COUNT(*)
        FROM flats
        WHERE apartment_id=%s
    """, (apartment_id,))

    total_flats = cur.fetchone()[0]

    # ================= TOTAL COLLECTION =================

    cur.execute("""
        SELECT COALESCE(SUM(amount),0)
        FROM collections
        WHERE apartment_id=%s
    """, (apartment_id,))

    total_collection = float(cur.fetchone()[0] or 0)

    # ================= TOTAL EXPENSE =================

    cur.execute("""
        SELECT COALESCE(SUM(amount),0)
        FROM expenses
        WHERE apartment_id=%s
    """, (apartment_id,))

    total_expense = float(cur.fetchone()[0] or 0)

    # ================= CURRENT BALANCE =================

    balance = (
        opening_balance
        + total_collection
        - total_expense
    )

    cur.close()
    db.close()

    return render_template(
        "home.html",
        apartment_name=apartment_name,
        apartment_code=apartment_code,
        maintenance_amount=maintenance_amount,
        total_flats=total_flats,
        opening_balance=opening_balance,
        total_collection=total_collection,
        total_expense=total_expense,
        balance=balance
    )

# ================= FLATS =================
from datetime import datetime

@app.route('/flats')
def flats():

    if 'user' not in session:
        return redirect('/login')

    db = get_db()
    cur = db.cursor()

    try:

        # ===== ADMIN CAN SEE ALL FLATS =====
        if session.get('role') == 'admin':

            cur.execute("""

                SELECT
                    f.id,
                    f.number,
                    f.owner,

                    COALESCE(SUM(c.amount),0) as total,

                    EXISTS(

                        SELECT 1
                        FROM collections cc

                        WHERE cc.flat_id = f.id

                        AND (
                            DATE_TRUNC('month', CURRENT_DATE)
                            <=
                            DATE_TRUNC('month', cc.date)
                            + ((cc.months_paid - 1) * INTERVAL '1 month')
                        )

                    ) as paid

                FROM flats f

                LEFT JOIN collections c
                ON f.id = c.flat_id

                WHERE f.apartment_id = %s

                GROUP BY f.id

                ORDER BY f.id

            """, (session['apartment_id'],))

        # ===== OWNERS CAN SEE ONLY THEIR FLATS =====
        else:

            flat_ids = session.get('flat_ids', '')

            flat_ids = tuple(
                int(x)
                for x in flat_ids.split(',')
            )

            cur.execute("""

                SELECT
                    f.id,
                    f.number,
                    f.owner,

                    COALESCE(SUM(c.amount),0) as total,

                    EXISTS(

                        SELECT 1
                        FROM collections cc

                        WHERE cc.flat_id = f.id

                        AND (
                            DATE_TRUNC('month', CURRENT_DATE)
                            <=
                            DATE_TRUNC('month', cc.date)
                            + ((cc.months_paid - 1) * INTERVAL '1 month')
                        )

                    ) as paid

                FROM flats f

                LEFT JOIN collections c
                ON f.id = c.flat_id

                WHERE f.id IN %s
                AND f.apartment_id = %s

                GROUP BY f.id

                ORDER BY f.id

            """,
            (
                flat_ids,
                session['apartment_id']
            ))
        flats = cur.fetchall()

        return render_template(
            "flats.html",
            flats=flats
        )

    except Exception as e:

        return f"Error: {str(e)}"

    finally:

        cur.close()
        db.close()

@app.route('/search_flats')
def search_flats():

    if 'user' not in session:
        return redirect('/login')

    query = request.args.get('q', '').lower()

    db = get_db()
    cur = db.cursor()

    apartment_id = session['apartment_id']

    # ===== ADMIN =====
    if session.get('role') == 'admin':

        cur.execute("""
            SELECT
                f.id,
                f.number,
                f.owner,
                COALESCE(SUM(c.amount),0)

            FROM flats f

            LEFT JOIN collections c
            ON f.id = c.flat_id

            WHERE f.apartment_id=%s
            AND (
                LOWER(f.number) LIKE %s
                OR LOWER(f.owner) LIKE %s
            )

            GROUP BY f.id

            ORDER BY f.id
        """,
        (
            apartment_id,
            f"%{query}%",
            f"%{query}%"
        ))

    # ===== OWNERS =====
    else:

        flat_ids = tuple(
            int(x)
            for x in session.get(
                'flat_ids',
                ''
            ).split(',')
            if x
        )

        cur.execute("""
            SELECT
                f.id,
                f.number,
                f.owner,
                COALESCE(SUM(c.amount),0)

            FROM flats f

            LEFT JOIN collections c
            ON f.id = c.flat_id

            WHERE f.id=ANY(%s)

            AND (
                LOWER(f.number) LIKE %s
                OR LOWER(f.owner) LIKE %s
            )

            GROUP BY f.id

            ORDER BY f.id
        """,
        (
            flat_ids,
            f"%{query}%",
            f"%{query}%"
        ))

    flats = cur.fetchall()

    cur.close()
    db.close()

    return render_template(
        "flats.html",
        flats=flats
    )

@app.route('/flat/<int:id>', methods=['GET', 'POST'])
def flat(id):

    if 'user' not in session:
        return redirect('/login')

    apartment_id = session['apartment_id']

    # ===== OWNER SECURITY =====
    if session.get('role') == 'owner':

        allowed = [
            int(x)
            for x in session.get(
                'flat_ids',
                ''
            ).split(',')
            if x
        ]

        if id not in allowed:
            return "Access Denied"

    db = get_db()
    cur = db.cursor()

    try:

        # ===== ADD MAINTENANCE =====
        if request.method == 'POST':

            if session.get('role') != 'admin':
                return "Access Denied"

            amount = request.form.get('amount')
            date = request.form.get('date')
            description = request.form.get(
                'description',
                ''
            )

            months_paid = request.form['months_paid']

            if not amount or not date:
                return "Missing data"

            cur.execute("""
                INSERT INTO collections
                (
                    flat_id,
                    amount,
                    date,
                    description,
                    months_paid,
                    apartment_id
                )
                VALUES (%s,%s,%s,%s,%s,%s)
            """,
            (
                id,
                amount,
                date,
                description,
                months_paid,
                apartment_id
            ))

            db.commit()

            return redirect(f"/flat/{id}")

        # ===== GET FLAT =====

        cur.execute("""
            SELECT
                id,
                number,
                owner

            FROM flats

            WHERE id=%s
            AND apartment_id=%s
        """,
        (
            id,
            apartment_id
        ))

        flat = cur.fetchone()

        if not flat:
            return "Flat not found"

        # ===== HISTORY =====

        cur.execute("""
            SELECT
                id,
                amount,
                date,
                description

            FROM collections

            WHERE flat_id=%s
            AND apartment_id=%s

            ORDER BY id DESC
        """,
        (
            id,
            apartment_id
        ))

        history = cur.fetchall()

        # ===== TOTAL =====

        cur.execute("""
            SELECT COALESCE(SUM(amount),0)

            FROM collections

            WHERE flat_id=%s
            AND apartment_id=%s
        """,
        (
            id,
            apartment_id
        ))

        total = cur.fetchone()[0]

        return render_template(
            "flat.html",
            flat=flat,
            history=history,
            total=total
        )

    except Exception as e:

        return f"Error: {str(e)}"

    finally:

        cur.close()
        db.close()

@app.route('/add_flats')
def add_flats():

    if 'user' not in session:
        return redirect('/login')

    apartment_id = session['apartment_id']

    db = get_db()
    cur = db.cursor()

    flats = [
        ("001","Mr.Babu"),
        ("002","Mr.Babu"),
        ("101","Mr.Subbaiah"),
        ("102","Mr.Tapan"),
        ("201","Mr.Debasish"),
        ("202","Mr.Subramanian"),
        ("301 & 302","Mr.Jethwa"),
        ("303","Mr.Rajagopalan"),
        ("304","Mr.Anil"),
        ("401 & 402","Mr.Praveen"),
        ("403","Mr.Raj"),
        ("404","Mr.Raj")
    ]

    for number, owner in flats:

        cur.execute("""
            INSERT INTO flats
            (
                number,
                owner,
                apartment_id
            )
            VALUES (%s,%s,%s)
        """,
        (
            number,
            owner,
            apartment_id
        ))

    db.commit()

    cur.close()
    db.close()

    return "Flats added successfully."

@app.route('/download_flat/<int:id>')
def download_flat(id):

    if 'user' not in session:
        return redirect('/login')

    from_date = request.args.get("from_date")
    to_date = request.args.get("to_date")

    db = get_db()
    cur = db.cursor()

    # Apartment Name
    cur.execute("""
        SELECT name
        FROM apartments
        WHERE id=%s
    """, (session['apartment_id'],))

    apartment_name = cur.fetchone()[0]

    # Flat Details
    cur.execute("""
        SELECT number, owner
        FROM flats
        WHERE id=%s
        AND apartment_id=%s
    """, (
        id,
        session['apartment_id']
    ))

    flat = cur.fetchone()

    if not flat:
        return "Flat not found"

    query = """
        SELECT amount, date, description
        FROM collections
        WHERE flat_id=%s
    """

    params = [id]

    if from_date:
        query += " AND date >= %s"
        params.append(from_date)

    if to_date:
        query += " AND date <= %s"
        params.append(to_date)

    query += " ORDER BY date ASC"

    cur.execute(query, tuple(params))

    rows = cur.fetchall()

    cur.close()
    db.close()

    buffer = io.BytesIO()

    pdf = SimpleDocTemplate(buffer)

    styles = getSampleStyleSheet()

    data = [["Amount", "Date", "Description"]]

    total = 0

    for r in rows:

        data.append([
            f"₹{r[0]}",
            r[1].strftime("%d-%m-%Y"),
            r[2] or ""
        ])

        total += r[0]

    table = Table(
        data,
        colWidths=[100,120,200]
    )

    table.setStyle(TableStyle([
        ("BACKGROUND",(0,0),(-1,0),colors.HexColor("#4f46e5")),
        ("TEXTCOLOR",(0,0),(-1,0),colors.white),
        ("GRID",(0,0),(-1,-1),1,colors.black),
        ("ALIGN",(0,0),(-1,-1),"CENTER")
    ]))

    elements = [

        Paragraph(
            apartment_name,
            styles["Title"]
        ),

        Spacer(1,10),

        Paragraph(
            f"Flat {flat[0]} - {flat[1]}",
            styles["Heading2"]
        ),

        Spacer(1,10),

        Paragraph(
            f"Period: {from_date or 'Start'} to {to_date or 'Today'}",
            styles["Normal"]
        ),

        Spacer(1,10),

        table,

        Spacer(1,10),

        Paragraph(
            f"Total Collected: ₹{total}",
            styles["Heading2"]
        )
    ]

    pdf.build(elements)

    buffer.seek(0)

    return send_file(
        buffer,
        as_attachment=True,
        download_name=f"Flat_{flat[0]}.pdf",
        mimetype='application/pdf'
    )


@app.route('/download_flat_page/<int:id>')
def download_flat_page(id):

    if 'user' not in session:
        return redirect('/login')

    db = get_db()
    cur = db.cursor()

    cur.execute("""
        SELECT id
        FROM flats
        WHERE id=%s
        AND apartment_id=%s
    """,
    (
        id,
        session['apartment_id']
    ))

    flat = cur.fetchone()

    cur.close()
    db.close()

    if not flat:
        return "Access Denied"

    return render_template(
        "download_flat.html",
        flat_id=id
    )

@app.route('/delete_collection/<int:id>')
def delete_collection(id):

    if session.get('role') != 'admin':
        return "Access Denied"

    db = get_db()
    cur = db.cursor()

    cur.execute("""
        SELECT flat_id

        FROM collections

        WHERE id=%s
        AND apartment_id=%s
    """,
    (
        id,
        session['apartment_id']
    ))

    row = cur.fetchone()

    if row:

        cur.execute("""
            DELETE FROM collections

            WHERE id=%s
            AND apartment_id=%s
        """,
        (
            id,
            session['apartment_id']
        ))

        db.commit()

        flat_id = row[0]

    else:

        flat_id = None

    cur.close()
    db.close()

    return redirect(
        f'/flat/{flat_id}'
        if flat_id
        else '/flats'
    )

@app.route('/delete_flat/<int:id>')
def delete_flat(id):

    if session.get('role') != 'admin':
        return "Access Denied"

    db = get_db()
    cur = db.cursor()

    cur.execute("""
        DELETE FROM flats

        WHERE id=%s
        AND apartment_id=%s
    """,
    (
        id,
        session['apartment_id']
    ))

    db.commit()

    cur.close()
    db.close()

    return redirect('/flats')

@app.route('/edit_collection/<int:id>', methods=['GET', 'POST'])
def edit_collection(id):

    # LOGIN CHECK
    if 'user' not in session:
        return redirect('/login')

    # ADMIN ONLY
    if session.get('role') != 'admin':
        return redirect('/flats')

    db = get_db()
    cur = db.cursor()

    # SAVE UPDATED DATA
    if request.method == 'POST':

        amount = request.form['amount']
        date = request.form['date']
        description = request.form['description']
        months_paid = request.form['months_paid']
        
        cur.execute("""
            UPDATE collections
            SET amount=%s,
                date=%s,
                description=%s,
                months_paid=%s
            WHERE id=%s
            AND apartment_id=%s
        """, (
            amount,
            date,
            description,
            months_paid,
            id,
            session['apartment_id']
        ))

        db.commit()

        # GET FLAT ID TO REDIRECT BACK
        cur.execute("""
            SELECT flat_id
            FROM collections
            WHERE id=%s
            AND apartment_id=%s
        """,
        (
            id,
            session['apartment_id']
        ))
        flat_id = cur.fetchone()[0]

        cur.close()
        db.close()

        return redirect(f'/flat/{flat_id}')

    # FETCH CURRENT DATA
    cur.execute("""
        SELECT *
        FROM collections
        WHERE id=%s
        AND apartment_id=%s
    """,
    (
        id,
        session['apartment_id']
    ))

    collection = cur.fetchone()

    cur.close()
    db.close()

    return render_template(
        'edit_collection.html',
        collection=collection
    )

# ================= EXPENSES =================
@app.route('/expenses', methods=['GET', 'POST'])
def expenses():

    if 'user' not in session:
        return redirect('/login')

    apartment_id = session['apartment_id']

    db = get_db()
    cur = db.cursor()

    try:

        # ===== ADD EXPENSE =====
        if request.method == 'POST':

            if session.get('role') != 'admin':
                return "Access Denied"

            category = request.form.get('category')
            amount = request.form.get('amount')
            date = request.form.get('date')
            description = request.form.get('description', '')
            valid_amount = parse_positive_amount(amount)
            if valid_amount is None:
                return "Expense amount must be a valid number greater than zero.", 400

            cur.execute("""
                INSERT INTO expenses
                (
                    category,
                    amount,
                    date,
                    description,
                    apartment_id
                )
                VALUES (%s,%s,%s,%s,%s)
            """,
            (
                category,
                valid_amount,
                date,
                description,
                apartment_id
            ))

            db.commit()

            return redirect('/expenses')

        # ===== FETCH EXPENSES =====

        cur.execute("""
            SELECT *
            FROM expenses
            WHERE apartment_id=%s
            ORDER BY id DESC
        """, (apartment_id,))

        expenses = cur.fetchall()

        cur.execute("""
            SELECT COALESCE(SUM(amount),0)
            FROM expenses
            WHERE apartment_id=%s
        """, (apartment_id,))

        total_expenses = cur.fetchone()[0]

        cur.execute("""
            SELECT
                category,
                SUM(amount)

            FROM expenses

            WHERE apartment_id=%s

            GROUP BY category
        """, (apartment_id,))

        chart = cur.fetchall()

        categories = [c[0] for c in chart]
        values = [float(c[1]) for c in chart]

        return render_template(
            "expenses.html",
            expenses=expenses,
            total_expenses=total_expenses,
            categories=categories,
            values=values
        )

    except Exception as e:
        return f"Error: {str(e)}"

    finally:

        cur.close()
        db.close()

@app.route('/download_expenses')
def download_expenses():

    if 'user' not in session:
        return redirect('/login')

    from_date = request.args.get("from_date")
    to_date = request.args.get("to_date")

    db = get_db()
    cur = db.cursor()

    # Get apartment name
    cur.execute("""
        SELECT name
        FROM apartments
        WHERE id=%s
    """, (session['apartment_id'],))

    apartment_name = cur.fetchone()[0]

    # Fetch expenses ONLY for this apartment
    cur.execute("""
        SELECT category, amount, date, description
        FROM expenses
        WHERE apartment_id=%s
        AND (%s IS NULL OR date >= %s)
        AND (%s IS NULL OR date <= %s)
        ORDER BY date ASC
    """, (
        session['apartment_id'],
        from_date, from_date,
        to_date, to_date
    ))

    rows = cur.fetchall()

    cur.close()
    db.close()

    buffer = io.BytesIO()

    pdf = SimpleDocTemplate(buffer)

    styles = getSampleStyleSheet()

    data = [["Category", "Amount", "Date", "Description"]]

    total = 0

    for r in rows:

        data.append([
            r[0],
            f"₹{r[1]}",
            r[2].strftime("%d-%m-%Y"),
            r[3] or ""
        ])

        total += r[1]

    table = Table(data)

    table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor("#4f46e5")),
        ('TEXTCOLOR', (0,0), (-1,0), colors.white),
        ('GRID', (0,0), (-1,-1), 1, colors.black),
        ('ALIGN', (0,0), (-1,-1), 'CENTER')
    ]))

    elements = [

        Paragraph(
            f"{apartment_name} Expense Report",
            styles["Title"]
        ),

        Spacer(1,10),

        Paragraph(
            f"Period: {from_date or 'Start'} to {to_date or 'Today'}",
            styles["Normal"]
        ),

        Spacer(1,10),

        table,

        Spacer(1,10),

        Paragraph(
            f"Total Expenses: ₹{total}",
            styles["Heading2"]
        )
    ]

    pdf.build(elements)

    buffer.seek(0)

    return send_file(
        buffer,
        as_attachment=True,
        download_name="expenses_report.pdf"
    )

@app.route('/download_expenses_page')
def download_expenses_page():

    if 'user' not in session:
        return redirect('/login')

    return render_template(
        "download_expenses.html"
    )


@app.route('/delete_expense/<int:id>')
def delete_expense(id):

    if session.get('role') != 'admin':
        return "Access Denied"

    db = get_db()
    cur = db.cursor()

    cur.execute("""
        DELETE FROM expenses

        WHERE id=%s
        AND apartment_id=%s
    """,
    (
        id,
        session['apartment_id']
    ))

    db.commit()

    cur.close()
    db.close()

    return redirect('/expenses')

@app.route('/fix_users_table')
def fix_users_table():
    # Legacy schema-maintenance endpoint disabled; run migrations privately.
    abort(404)

@app.route('/download_expenses_excel')
def download_expenses_excel():

    if 'user' not in session:
        return redirect('/login')

    db = get_db()
    cur = db.cursor()

    # Get apartment name
    cur.execute("""
        SELECT name
        FROM apartments
        WHERE id=%s
    """,
    (
        session['apartment_id'],
    ))

    apartment_name = cur.fetchone()[0]

    # Get expenses for this apartment only
    cur.execute("""
        SELECT
            category,
            amount,
            date,
            description

        FROM expenses

        WHERE apartment_id=%s

        ORDER BY date ASC
    """,
    (
        session['apartment_id'],
    ))

    rows = cur.fetchall()

    cur.close()
    db.close()

    wb = Workbook()
    ws = wb.active
    ws.title = "Expenses"

    headers = [
        "Category",
        "Amount",
        "Date",
        "Description"
    ]

    for col, header in enumerate(headers, 1):

        cell = ws.cell(
            row=1,
            column=col
        )

        cell.value = header
        cell.font = Font(
            bold=True
        )

    total = 0

    for row_num, row in enumerate(rows, 2):

        ws.cell(
            row=row_num,
            column=1
        ).value = row[0]

        ws.cell(
            row=row_num,
            column=2
        ).value = row[1]

        ws.cell(
            row=row_num,
            column=3
        ).value = str(row[2])

        ws.cell(
            row=row_num,
            column=4
        ).value = row[3]

        total += row[1]

    ws.cell(
        row=len(rows) + 3,
        column=1
    ).value = "Total Expense"

    ws.cell(
        row=len(rows) + 3,
        column=2
    ).value = total

    # Optional column widths
    ws.column_dimensions['A'].width = 20
    ws.column_dimensions['B'].width = 15
    ws.column_dimensions['C'].width = 20
    ws.column_dimensions['D'].width = 40

    file_path = (
        apartment_name
        .replace(" ", "_")
        + "_expenses.xlsx"
    )

    wb.save(file_path)

    return send_file(
        file_path,
        as_attachment=True
    )

@app.route('/download_collections_excel')
def download_collections_excel():

    if 'user' not in session:
        return redirect('/login')

    db = get_db()
    cur = db.cursor()

    # Get apartment name
    cur.execute("""
        SELECT name
        FROM apartments
        WHERE id=%s
    """, (
        session['apartment_id'],
    ))

    apartment_name = cur.fetchone()[0]

    # Get collections for this apartment only
    cur.execute("""
        SELECT
            f.number,
            f.owner,
            c.amount,
            c.date,
            c.description

        FROM collections c

        JOIN flats f
        ON c.flat_id = f.id

        WHERE c.apartment_id=%s

        ORDER BY
            f.number,
            c.date
    """,
    (
        session['apartment_id'],
    ))

    rows = cur.fetchall()

    cur.close()
    db.close()

    wb = Workbook()
    ws = wb.active
    ws.title = "Maintenance Report"

    current_flat = None
    row_num = 1
    grand_total = 0

    for r in rows:

        flat_no = r[0]
        owner = r[1]
        amount = r[2]
        date = r[3]
        desc = r[4]

        # New flat section
        if current_flat != flat_no:

            current_flat = flat_no

            ws.merge_cells(
                start_row=row_num,
                start_column=1,
                end_row=row_num,
                end_column=4
            )

            cell = ws.cell(
                row=row_num,
                column=1
            )

            cell.value = (
                f"Flat {flat_no} - {owner}"
            )

            cell.font = Font(
                bold=True,
                size=14
            )

            row_num += 1

            headers = [
                "Amount",
                "Date",
                "Description",
                ""
            ]

            for col, h in enumerate(headers, 1):

                c = ws.cell(
                    row=row_num,
                    column=col
                )

                c.value = h
                c.font = Font(
                    bold=True
                )

            row_num += 1

        ws.cell(
            row=row_num,
            column=1
        ).value = amount

        ws.cell(
            row=row_num,
            column=2
        ).value = str(date)

        ws.cell(
            row=row_num,
            column=3
        ).value = desc

        grand_total += amount

        row_num += 1

    # Grand Total
    row_num += 2

    total_cell = ws.cell(
        row=row_num,
        column=1
    )

    total_cell.value = "Grand Total"

    total_cell.font = Font(
        bold=True,
        size=13
    )

    ws.cell(
        row=row_num,
        column=2
    ).value = grand_total

    # Column widths
    ws.column_dimensions['A'].width = 20
    ws.column_dimensions['B'].width = 20
    ws.column_dimensions['C'].width = 40

    file_path = (
        apartment_name
        .replace(" ", "_")
        + "_maintenance_report.xlsx"
    )

    wb.save(file_path)

    return send_file(
        file_path,
        as_attachment=True
    )

@app.route('/edit_expense/<int:id>', methods=['GET', 'POST'])
def edit_expense(id):

    if 'user' not in session:
        return redirect('/login')

    if session.get('role') != 'admin':
        return redirect('/expenses')

    db = get_db()
    cur = db.cursor()

    apartment_id = session['apartment_id']

    if request.method == 'POST':

        category = request.form['category']
        amount = request.form['amount']
        date = request.form['date']
        description = request.form['description']
        valid_amount = parse_positive_amount(amount)
        if valid_amount is None:
            cur.close()
            db.close()
            return "Expense amount must be a valid number greater than zero.", 400

        cur.execute("""
            UPDATE expenses

            SET
                category=%s,
                amount=%s,
                date=%s,
                description=%s

            WHERE id=%s
            AND apartment_id=%s
        """,
        (
            category,
            valid_amount,
            date,
            description,
            id,
            apartment_id
        ))

        db.commit()

        cur.close()
        db.close()

        return redirect('/expenses')

    cur.execute("""
        SELECT *

        FROM expenses

        WHERE id=%s
        AND apartment_id=%s
    """,
    (
        id,
        apartment_id
    ))

    expense = cur.fetchone()

    cur.close()
    db.close()

    if not expense:
        return "Expense not found"

    return render_template(
        'edit_expense.html',
        expense=expense
    )


@app.route('/show_users')
def show_users():
    if 'user' not in session:
        return redirect('/login')
    if session.get('role') != 'admin':
        return "Access Denied", 403

    db = get_db()
    cur = db.cursor()
    try:
        cur.execute("""
            SELECT username, role
            FROM users
            WHERE apartment_id=%s
            ORDER BY username
        """, (session['apartment_id'],))
        users = cur.fetchall()
        return jsonify([
            {"username": row[0], "role": row[1]} for row in users
        ])
    finally:
        cur.close()
        db.close()


@app.route('/add_owner', methods=['GET', 'POST'])
def add_owner():
    if 'user' not in session:
        return redirect('/login')
    if session.get('role') != 'admin':
        return "Access Denied", 403

    db = get_db()
    cur = db.cursor()
    try:
        if request.method == 'POST':
            username = request.form.get('username', '').strip()
            password = request.form.get('password', '')
            flat_ids = request.form.getlist('flat_ids')

            if not username or not password:
                return "Username and password are required.", 400
            if not flat_ids:
                return "Please select a flat.", 400

            cur.execute(
                "SELECT id FROM users WHERE LOWER(username)=LOWER(%s) AND apartment_id=%s LIMIT 1",
                (username, session['apartment_id'])
            )
            if cur.fetchone():
                return "That username already exists in this apartment. Choose another username.", 409

            cur.execute("""
                INSERT INTO users
                    (username, password, role, apartment_id, flat_ids)
                VALUES (%s, %s, %s, %s, %s)
            """, (
                username,
                generate_password_hash(password),
                'owner',
                session['apartment_id'],
                ",".join(flat_ids)
            ))
            db.commit()
            return redirect('/show_owners')

        cur.execute("""
            SELECT id, number
            FROM flats
            WHERE apartment_id=%s
            ORDER BY number
        """, (session['apartment_id'],))
        flats = cur.fetchall()
        return render_template('add_owner.html', flats=flats)
    finally:
        cur.close()
        db.close()


@app.route('/show_owners')
def show_owners():
    if 'user' not in session:
        return redirect('/login')
    if session.get('role') != 'admin':
        return "Access Denied", 403

    db = get_db()
    cur = db.cursor()
    try:
        cur.execute("""
            SELECT id, username, flat_ids, role, apartment_id
            FROM users
            WHERE apartment_id=%s
            ORDER BY username
        """, (session['apartment_id'],))
        owners = cur.fetchall()
        return render_template("show_owners.html", owners=owners)
    finally:
        cur.close()
        db.close()


@app.route('/delete_owner/<int:id>')
def delete_owner(id):

    if 'user' not in session:
        return redirect('/login')

    if session.get('role') != 'admin':
        return "Access Denied"

    db = get_db()
    cur = db.cursor()

    apartment_id = session['apartment_id']

    # Prevent deleting admins
    cur.execute("""
        SELECT role
        FROM users
        WHERE id=%s
        AND apartment_id=%s
    """, (
        id,
        apartment_id
    ))

    user = cur.fetchone()

    if user and user[0] == "admin":

        cur.close()
        db.close()

        return "Admin account cannot be deleted."

    cur.execute("""
        DELETE FROM users
        WHERE id=%s
        AND apartment_id=%s
    """, (
        id,
        apartment_id
    ))

    db.commit()

    cur.close()
    db.close()

    return redirect('/show_owners')

@app.route('/edit_owner/<int:id>', methods=['GET', 'POST'])
def edit_owner(id):
    if 'user' not in session:
        return redirect('/login')
    if session.get('role') != 'admin':
        return "Access Denied", 403

    db = get_db()
    cur = db.cursor()
    apartment_id = session['apartment_id']

    try:
        if request.method == 'POST':
            username = request.form.get('username', '').strip()
            new_password = request.form.get('password', '')
            flat_ids = ",".join(request.form.getlist('flat_ids'))

            if not username:
                return "Username is required.", 400

            cur.execute("""
                SELECT id FROM users
                WHERE LOWER(username)=LOWER(%s)
                  AND apartment_id=%s
                  AND id<>%s
                LIMIT 1
            """, (username, apartment_id, id))
            if cur.fetchone():
                return "That username already exists in this apartment. Choose another username.", 409

            if new_password:
                cur.execute("""
                    UPDATE users
                    SET username=%s, password=%s, flat_ids=%s
                    WHERE id=%s AND apartment_id=%s
                """, (
                    username,
                    generate_password_hash(new_password),
                    flat_ids,
                    id,
                    apartment_id
                ))
            else:
                cur.execute("""
                    UPDATE users
                    SET username=%s, flat_ids=%s
                    WHERE id=%s AND apartment_id=%s
                """, (username, flat_ids, id, apartment_id))

            if cur.rowcount == 0:
                return "Owner not found.", 404

            db.commit()
            return redirect('/show_owners')

        cur.execute("""
            SELECT id, username, flat_ids
            FROM users
            WHERE id=%s AND apartment_id=%s
        """, (id, apartment_id))
        owner = cur.fetchone()

        if not owner:
            return "Owner not found.", 404

        cur.execute("""
            SELECT id, number
            FROM flats
            WHERE apartment_id=%s
            ORDER BY number
        """, (apartment_id,))
        flats = cur.fetchall()

        return render_template("edit_owner.html", owner=owner, flats=flats)
    finally:
        cur.close()
        db.close()


@app.route('/settings')
def settings():

    if 'user' not in session:
        return redirect('/login')

    return render_template("settings.html")

@app.route('/change_opening_balance', methods=['GET','POST'])
def change_opening_balance():

    if session.get('role') != 'admin':
        return "Access Denied"

    db = get_db()
    cur = db.cursor()

    if request.method == 'POST':

        amount = request.form['amount']

        cur.execute("""
            UPDATE apartments
            SET opening_balance=%s
            WHERE id=%s
        """,(
            amount,
            session['apartment_id']
        ))

        db.commit()

        return redirect('/settings')

    return render_template(
        'change_opening_balance.html'
    )

@app.route('/change_maintenance', methods=['GET','POST'])
def change_maintenance():

    if session.get('role') != 'admin':
        return "Access Denied"

    db = get_db()
    cur = db.cursor()

    if request.method == 'POST':

        amount = request.form['amount']

        cur.execute("""
            UPDATE apartments
            SET maintenance_amount=%s
            WHERE id=%s
        """,(
            amount,
            session['apartment_id']
        ))

        db.commit()

        return redirect('/settings')

    return render_template(
        'change_maintenance.html'
    )

@app.route('/change_password', methods=['GET', 'POST'])
def change_password():
    if 'user' not in session:
        return redirect('/login')

    if request.method == 'POST':
        old = request.form.get('old_password', '')
        new = request.form.get('new_password', '')

        if not new:
            return "New password is required.", 400

        db = get_db()
        cur = db.cursor()
        try:
            cur.execute("""
                SELECT id, password
                FROM users
                WHERE username=%s AND apartment_id=%s
            """, (session['user'], session['apartment_id']))
            user = cur.fetchone()

            if not user or not verify_and_upgrade_password(user[1], old)[0]:
                return "Incorrect Password", 400

            cur.execute(
                "UPDATE users SET password=%s WHERE id=%s",
                (generate_password_hash(new), user[0])
            )
            db.commit()
            return redirect('/settings')
        finally:
            cur.close()
            db.close()

    return render_template('change_password.html')


@app.route('/edit_apartment', methods=['GET','POST'])
def edit_apartment():

    if session.get('role') != 'admin':
        return "Access Denied"

    db = get_db()
    cur = db.cursor()

    if request.method == 'POST':

        name = request.form['name']
        address = request.form['address']

        cur.execute("""
            UPDATE apartments
            SET name=%s,
                address=%s
            WHERE id=%s
        """,(
            name,
            address,
            session['apartment_id']
        ))

        db.commit()

        return redirect('/settings')

    cur.execute("""
        SELECT name,address
        FROM apartments
        WHERE id=%s
    """,(session['apartment_id'],))

    apartment = cur.fetchone()

    cur.close()
    db.close()

    return render_template(
        "edit_apartment.html",
        apartment=apartment
    )

# ================= API =================

@app.route('/api/flats')
def api_flats():

    if 'user' not in session:
        return jsonify([])

    db = get_db()
    cur = db.cursor()

    cur.execute("""
        SELECT
            id,
            number,
            owner

        FROM flats

        WHERE apartment_id=%s
    """,
    (
        session['apartment_id'],
    ))

    rows = cur.fetchall()

    cur.close()
    db.close()

    return jsonify([
        {
            "id": r[0],
            "number": r[1],
            "owner": r[2]
        }
        for r in rows
    ])


# ================= RUN =================

if __name__ == "__main__":

    init_db()

    port = int(
        os.environ.get(
            "PORT",
            5000
        )
    )

    app.run(
        host="0.0.0.0",
        port=port,
        debug=False
    )