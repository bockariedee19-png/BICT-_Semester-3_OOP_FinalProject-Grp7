#!/usr/bin/env python3
"""
MediCore HMS - Hospital Management System
Single file: Python OOP + PyQt6 + PostgreSQL

Requirements:   pip install PyQt6 psycopg2-binary
Run:            python main.py
First login:    admin / admin123   (change it in Settings)
The database is created automatically if the PostgreSQL user may create databases.
"""
import sys, os, json, csv, hashlib, secrets, math, datetime as dt
from decimal import Decimal

import psycopg2
from PyQt6.QtCore import Qt, QDate, QDateTime, QTime, QRectF, QPointF, QEvent, QTimer, pyqtSignal
from PyQt6.QtGui import (QColor, QFont, QPainter, QPdfWriter, QTextDocument, QPageSize, QIcon, QPixmap, QPen,
                         QBrush, QLinearGradient, QPainterPath, QKeySequence, QShortcut)
from PyQt6.QtWidgets import (
    QApplication, QWidget, QMainWindow, QDialog, QVBoxLayout, QHBoxLayout, QGridLayout,
    QFormLayout, QLabel, QLineEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QDateEdit,
    QDateTimeEdit, QComboBox, QCheckBox, QPushButton, QTableWidget, QTableWidgetItem,
    QHeaderView, QAbstractItemView, QMessageBox, QFileDialog, QInputDialog, QTabWidget,
    QStackedWidget, QFrame, QScrollArea, QSplitter, QGroupBox, QButtonGroup)

CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hms_config.json")
DEFAULT_DB = dict(host="localhost", port=5432, dbname="hospital_db", user="postgres", password="postgres")
ROLES = ["admin", "doctor", "nurse", "receptionist", "pharmacist", "lab_technician", "accountant"]

# page -> (read/write roles, read-only roles). "*" = every role. admin always has full access.
ACCESS = {
    "Dashboard": (set(), {"*"}),
    "Patients": ({"receptionist", "nurse", "doctor"}, {"pharmacist", "lab_technician", "accountant"}),
    "Doctors": (set(), {"doctor", "nurse", "receptionist", "accountant"}),
    "Appointments": ({"receptionist", "doctor", "nurse"}, {"accountant"}),
    "Medical Records": ({"doctor", "nurse"}, set()),
    "Consultations": ({"doctor"}, {"nurse", "accountant"}),
    "Prescriptions": ({"doctor"}, {"nurse", "pharmacist"}),
    "Laboratory": ({"lab_technician", "doctor"}, {"nurse"}),
    "Pharmacy": ({"pharmacist"}, {"doctor", "nurse"}),
    "Billing": ({"accountant", "receptionist"}, set()),
    "Wards & Beds": ({"nurse"}, {"doctor", "receptionist"}),
    "Reports": ({"accountant"}, {"doctor"}),
    "Staff": (set(), set()),
    "Settings": (set(), {"*"}),
}

STATUS_COLORS = {
    "Scheduled": "#2563eb", "Confirmed": "#0891b2", "Completed": "#16a34a", "Cancelled": "#dc2626",
    "Pending": "#d97706", "In Progress": "#7c3aed", "Paid": "#16a34a", "Unpaid": "#dc2626",
    "Partial": "#d97706", "Available": "#16a34a", "Occupied": "#dc2626", "Maintenance": "#6b7280",
    "Dispensed": "#16a34a", "Low": "#d97706", "Expired": "#dc2626", "OK": "#16a34a",
    "Urgent": "#d97706", "STAT": "#dc2626", "Billed": "#16a34a", "Not billed": "#6b7280"}

LK_PATIENT = "SELECT id, name||'  (P-'||LPAD(id::text,5,'0')||')' FROM patients ORDER BY name"
LK_DOCTOR = "SELECT id, name||' - '||COALESCE(specialty,'') FROM doctors ORDER BY name"
LK_MEDICINE = "SELECT id, name||' (stock '||stock||')' FROM medicines ORDER BY name"
LK_TEST = "SELECT id, name||' ('||price||')' FROM lab_tests ORDER BY name"
LK_WARD = "SELECT id, name FROM wards ORDER BY name"

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS users(id SERIAL PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL, role TEXT NOT NULL, active BOOLEAN DEFAULT TRUE, last_login TIMESTAMP);
CREATE TABLE IF NOT EXISTS patients(id SERIAL PRIMARY KEY, name TEXT NOT NULL, gender TEXT, dob DATE,
    phone TEXT DEFAULT '', email TEXT DEFAULT '', blood_group TEXT DEFAULT 'Unknown', address TEXT DEFAULT '',
    allergies TEXT DEFAULT '', emergency_contact TEXT DEFAULT '', created_at TIMESTAMP DEFAULT NOW());
CREATE TABLE IF NOT EXISTS doctors(id SERIAL PRIMARY KEY, name TEXT NOT NULL, specialty TEXT, phone TEXT DEFAULT '',
    email TEXT DEFAULT '', fee NUMERIC(12,2) DEFAULT 0, schedule TEXT DEFAULT '', available BOOLEAN DEFAULT TRUE);
CREATE TABLE IF NOT EXISTS appointments(id SERIAL PRIMARY KEY, patient_id INT NOT NULL REFERENCES patients(id),
    doctor_id INT NOT NULL REFERENCES doctors(id), appt_time TIMESTAMP NOT NULL, status TEXT DEFAULT 'Scheduled',
    reason TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS medical_records(id SERIAL PRIMARY KEY, patient_id INT NOT NULL REFERENCES patients(id),
    doctor_id INT NOT NULL REFERENCES doctors(id), record_date DATE NOT NULL, record_type TEXT DEFAULT 'Diagnosis',
    diagnosis TEXT DEFAULT '', treatment TEXT DEFAULT '', notes TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS consultations(id SERIAL PRIMARY KEY, patient_id INT NOT NULL REFERENCES patients(id),
    doctor_id INT NOT NULL REFERENCES doctors(id), appointment_id INT, consult_time TIMESTAMP NOT NULL,
    symptoms TEXT DEFAULT '', diagnosis TEXT DEFAULT '', notes TEXT DEFAULT '', fee NUMERIC(12,2) DEFAULT 0,
    billed BOOLEAN DEFAULT FALSE);
CREATE TABLE IF NOT EXISTS medicines(id SERIAL PRIMARY KEY, name TEXT NOT NULL, category TEXT DEFAULT 'Other',
    manufacturer TEXT DEFAULT '', stock INT DEFAULT 0, unit_price NUMERIC(12,2) DEFAULT 0,
    reorder_level INT DEFAULT 10, expiry DATE);
CREATE TABLE IF NOT EXISTS prescriptions(id SERIAL PRIMARY KEY, patient_id INT NOT NULL REFERENCES patients(id),
    doctor_id INT NOT NULL REFERENCES doctors(id), medicine_id INT NOT NULL REFERENCES medicines(id),
    quantity INT DEFAULT 1, dosage TEXT DEFAULT '', duration TEXT DEFAULT '', instructions TEXT DEFAULT '',
    presc_date DATE NOT NULL, status TEXT DEFAULT 'Pending');
CREATE TABLE IF NOT EXISTS lab_tests(id SERIAL PRIMARY KEY, name TEXT NOT NULL, category TEXT DEFAULT '',
    price NUMERIC(12,2) DEFAULT 0, normal_range TEXT DEFAULT '', turnaround TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS lab_orders(id SERIAL PRIMARY KEY, patient_id INT NOT NULL REFERENCES patients(id),
    doctor_id INT NOT NULL REFERENCES doctors(id), test_id INT NOT NULL REFERENCES lab_tests(id),
    order_time TIMESTAMP NOT NULL, priority TEXT DEFAULT 'Routine', status TEXT DEFAULT 'Pending',
    notes TEXT DEFAULT '', result TEXT, result_time TIMESTAMP, billed BOOLEAN DEFAULT FALSE);
CREATE TABLE IF NOT EXISTS invoices(id SERIAL PRIMARY KEY, patient_id INT NOT NULL REFERENCES patients(id),
    invoice_date TIMESTAMP DEFAULT NOW(), notes TEXT DEFAULT '', total NUMERIC(12,2) DEFAULT 0,
    paid NUMERIC(12,2) DEFAULT 0, status TEXT DEFAULT 'Unpaid');
CREATE TABLE IF NOT EXISTS invoice_items(id SERIAL PRIMARY KEY, invoice_id INT NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
    description TEXT NOT NULL, quantity INT DEFAULT 1, unit_price NUMERIC(12,2) DEFAULT 0);
CREATE TABLE IF NOT EXISTS payments(id SERIAL PRIMARY KEY, invoice_id INT NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
    amount NUMERIC(12,2) NOT NULL, method TEXT DEFAULT 'Cash', reference TEXT DEFAULT '',
    paid_at TIMESTAMP DEFAULT NOW(), received_by TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS wards(id SERIAL PRIMARY KEY, name TEXT UNIQUE NOT NULL, ward_type TEXT DEFAULT 'General',
    floor TEXT DEFAULT '', daily_rate NUMERIC(12,2) DEFAULT 0);
CREATE TABLE IF NOT EXISTS beds(id SERIAL PRIMARY KEY, ward_id INT NOT NULL REFERENCES wards(id) ON DELETE CASCADE,
    bed_no TEXT NOT NULL, status TEXT DEFAULT 'Available', patient_id INT REFERENCES patients(id) ON DELETE SET NULL,
    admitted_at TIMESTAMP, UNIQUE(ward_id, bed_no));
CREATE TABLE IF NOT EXISTS admissions(id SERIAL PRIMARY KEY, patient_id INT REFERENCES patients(id) ON DELETE CASCADE,
    bed_id INT REFERENCES beds(id) ON DELETE SET NULL, admitted_at TIMESTAMP, discharged_at TIMESTAMP,
    reason TEXT DEFAULT '', charge NUMERIC(12,2) DEFAULT 0);
"""


# ============================================================ CORE: database, settings, session
def hash_password(pw):
    salt = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 150_000).hex()
    return f"{salt}${h}"


def verify_password(pw, stored):
    try:
        salt, h = stored.split("$")
        return secrets.compare_digest(hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 150_000).hex(), h)
    except Exception:
        return False


class Database:
    cfg = dict(DEFAULT_DB)
    conn = None

    @classmethod
    def load_cfg(cls):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE) as f:
                    cls.cfg.update(json.load(f))
            except Exception:
                pass

    @classmethod
    def save_cfg(cls, cfg=None):
        if cfg:
            cls.cfg = dict(cfg)
        with open(CONFIG_FILE, "w") as f:
            json.dump(cls.cfg, f, indent=2)

    @classmethod
    def connect(cls):
        try:
            cls.conn = psycopg2.connect(connect_timeout=5, **cls.cfg)
        except psycopg2.OperationalError as e:
            if "does not exist" not in str(e):
                raise
            tmp = psycopg2.connect(connect_timeout=5, **{**cls.cfg, "dbname": "postgres"})
            tmp.autocommit = True
            tmp.cursor().execute('CREATE DATABASE "%s"' % cls.cfg["dbname"].replace('"', ""))
            tmp.close()
            cls.conn = psycopg2.connect(connect_timeout=5, **cls.cfg)

    @classmethod
    def query(cls, sql, params=None):
        if cls.conn is None or cls.conn.closed:
            cls.connect()
        try:
            with cls.conn.cursor() as cur:
                cur.execute(sql, params)
                rows = cur.fetchall() if cur.description else []
            cls.conn.commit()
            return rows
        except Exception:
            cls.conn.rollback()
            raise

    @classmethod
    def scalar(cls, sql, params=None):
        rows = cls.query(sql, params)
        return rows[0][0] if rows else None

    @classmethod
    def run(cls, statements):
        """Execute several (sql, params) statements in ONE transaction."""
        if cls.conn is None or cls.conn.closed:
            cls.connect()
        try:
            with cls.conn.cursor() as cur:
                for sql, params in statements:
                    cur.execute(sql, params)
            cls.conn.commit()
        except Exception:
            cls.conn.rollback()
            raise

    @classmethod
    def init_schema(cls):
        cls.query(SCHEMA)
        if not cls.scalar("SELECT COUNT(*) FROM users"):
            cls.query("INSERT INTO users(username,password_hash,full_name,role) VALUES('admin',%s,'System Administrator','admin')",
                      (hash_password("admin123"),))
        if not cls.scalar("SELECT COUNT(*) FROM lab_tests"):
            for n, c, p, r, t in [("Complete Blood Count", "Hematology", 15, "WBC 4-11 x10^9/L", "2 hours"),
                                  ("Blood Glucose (Fasting)", "Biochemistry", 8, "70-100 mg/dL", "1 hour"),
                                  ("Lipid Profile", "Biochemistry", 25, "Chol < 200 mg/dL", "4 hours"),
                                  ("Urinalysis", "Microbiology", 10, "Negative", "2 hours"),
                                  ("Liver Function Test", "Biochemistry", 30, "ALT 7-56 U/L", "6 hours"),
                                  ("Chest X-Ray", "Radiology", 40, "-", "1 hour")]:
                cls.query("INSERT INTO lab_tests(name,category,price,normal_range,turnaround) VALUES(%s,%s,%s,%s,%s)", (n, c, p, r, t))
        if not cls.scalar("SELECT COUNT(*) FROM wards"):
            for n, t, f, r in [("General Ward A", "General", "1", 40), ("ICU", "ICU", "2", 250), ("Maternity", "Maternity", "1", 80)]:
                wid = cls.query("INSERT INTO wards(name,ward_type,floor,daily_rate) VALUES(%s,%s,%s,%s) RETURNING id", (n, t, f, r))[0][0]
                for i in range(1, 7):
                    cls.query("INSERT INTO beds(ward_id,bed_no) VALUES(%s,%s)", (wid, f"B{i:02d}"))
        if not cls.scalar("SELECT COUNT(*) FROM medicines"):
            for n, c, m, s, p, rl in [("Paracetamol 500mg", "Analgesic", "Generic Pharma", 500, 0.2, 100),
                                      ("Amoxicillin 500mg", "Antibiotic", "MediLabs", 300, 0.8, 80),
                                      ("Ibuprofen 400mg", "Analgesic", "Generic Pharma", 250, 0.35, 60),
                                      ("Metformin 500mg", "Diabetes", "HealthCorp", 200, 0.5, 50),
                                      ("Amlodipine 5mg", "Cardiac", "HealthCorp", 150, 0.6, 40),
                                      ("Vitamin C 1000mg", "Vitamin", "NutriLife", 400, 0.25, 80)]:
                cls.query("INSERT INTO medicines(name,category,manufacturer,stock,unit_price,reorder_level,expiry) VALUES(%s,%s,%s,%s,%s,%s,%s)",
                          (n, c, m, s, p, rl, dt.date.today() + dt.timedelta(days=540)))


class Settings:
    DEFAULTS = {"hospital_name": "MediCore General Hospital", "address": "", "phone": "", "currency": "$",
                "tax_rate": "0", "theme": "light", "slot_minutes": "30"}
    cache = dict(DEFAULTS)

    @classmethod
    def load(cls):
        cls.cache = dict(cls.DEFAULTS)
        cls.cache.update(dict(Database.query("SELECT key,value FROM settings")))

    @classmethod
    def get(cls, k):
        return cls.cache.get(k, cls.DEFAULTS.get(k, ""))

    @classmethod
    def set(cls, k, v):
        Database.query("INSERT INTO settings(key,value) VALUES(%s,%s) ON CONFLICT(key) DO UPDATE SET value=EXCLUDED.value", (k, str(v)))
        cls.cache[k] = str(v)


class Session:
    uid = None
    username = ""
    name = ""
    role = ""

    @classmethod
    def clear(cls):
        cls.uid, cls.username, cls.name, cls.role = None, "", "", ""


def access(page):
    if Session.role == "admin":
        return "rw"
    rw, ro = ACCESS.get(page, (set(), set()))
    if Session.role in rw:
        return "rw"
    if Session.role in ro or "*" in ro:
        return "r"
    return None


def money(v):
    return f"{Settings.get('currency')}{float(v or 0):,.2f}"


def fmt(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, (Decimal, float)):
        return f"{float(v):,.2f}"
    if isinstance(v, dt.datetime):
        return v.strftime("%Y-%m-%d %H:%M")
    if isinstance(v, dt.date):
        return v.strftime("%Y-%m-%d")
    return str(v)


# ============================================================ BRAND HELPERS
PREFS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hms_prefs.json")
APP_VERSION = "2.0"


class Prefs:
    """Small per-computer preferences (e.g. remembered username). Never stores passwords."""

    @staticmethod
    def _read():
        try:
            with open(PREFS_FILE) as f:
                return json.load(f)
        except Exception:
            return {}

    @staticmethod
    def get(key, default=""):
        return Prefs._read().get(key, default)

    @staticmethod
    def set(key, value):
        data = Prefs._read()
        if value in ("", None):
            data.pop(key, None)
        else:
            data[key] = value
        try:
            with open(PREFS_FILE, "w") as f:
                json.dump(data, f)
        except Exception:
            pass


def draw_logo(p, rect, bg, fg):
    """MediCore mark: rounded square with a medical cross."""
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(bg))
    s = rect.width()
    p.drawRoundedRect(rect, s * 0.28, s * 0.28)
    p.setBrush(QColor(fg))
    t, l = s * 0.19, s * 0.56
    c = rect.center()
    p.drawRoundedRect(QRectF(c.x() - l / 2, c.y() - t / 2, l, t), t * 0.35, t * 0.35)
    p.drawRoundedRect(QRectF(c.x() - t / 2, c.y() - l / 2, t, l), t * 0.35, t * 0.35)


def make_logo_pixmap(size, bg="#0f766e", fg="#ffffff"):
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    draw_logo(p, QRectF(0, 0, size, size), bg, fg)
    p.end()
    return pm


class LogoMark(QWidget):
    def __init__(self, size=40, bg="#0f766e", fg="#ffffff"):
        super().__init__()
        self.bg, self.fg = bg, fg
        self.setFixedSize(size, size)

    def paintEvent(self, e):
        p = QPainter(self)
        draw_logo(p, QRectF(0, 0, self.width(), self.height()), self.bg, self.fg)


def emoji_icon(ch, px=16):
    pm = QPixmap(px * 2, px * 2)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    f = QFont()
    f.setPixelSize(px * 2 - 8)
    p.setFont(f)
    p.setOpacity(0.7)
    p.drawText(QRectF(0, 0, px * 2, px * 2), Qt.AlignmentFlag.AlignCenter, ch)
    p.end()
    return QIcon(pm)


def tint(color, alpha):
    c = QColor(color)
    return f"rgba({c.red()},{c.green()},{c.blue()},{alpha})"


# ============================================================ THEME
def build_qss(theme):
    dark = theme == "dark"
    p = dict(bg="#0a1419" if dark else "#f3f6f7", card="#101d24" if dark else "#ffffff",
             text="#e3edf0" if dark else "#10222b", muted="#8aa1ab" if dark else "#5b7079",
             border="#1c2f39" if dark else "#dce5e9", alt="#0d1a20" if dark else "#f8fafb",
             head="#0d1a20" if dark else "#f8fafb", sel="#134e4a" if dark else "#cdeee9",
             hover="#16272f" if dark else "#eef3f5", primary="#0d9488" if dark else "#0f766e",
             primary_h="#0f766e" if dark else "#115e59", side="#071219" if dark else "#0a1f2b",
             notice_bg="#2a2208" if dark else "#fffbeb", notice_bd="#5b4a10" if dark else "#fde68a")
    qss = """
    QWidget{font-family:'Segoe UI','Inter','Helvetica Neue',Arial,sans-serif;font-size:13px;color:@text@;}
    QMainWindow,QDialog,#Content{background:@bg@;}
    QLabel{background:transparent;}
    QToolTip{background:@card@;color:@text@;border:1px solid @border@;padding:4px 6px;}
    QLineEdit,QTextEdit,QSpinBox,QDoubleSpinBox,QDateEdit,QDateTimeEdit,QComboBox{background:@card@;
        border:1px solid @border@;border-radius:8px;padding:7px 10px;selection-background-color:@primary@;selection-color:white;}
    QLineEdit:hover,QTextEdit:hover,QSpinBox:hover,QDoubleSpinBox:hover,QDateEdit:hover,QDateTimeEdit:hover,QComboBox:hover{border:1px solid @muted@;}
    QLineEdit:focus,QTextEdit:focus,QSpinBox:focus,QDoubleSpinBox:focus,QDateEdit:focus,QDateTimeEdit:focus,QComboBox:focus{border:2px solid @primary@;padding:6px 9px;}
    QLineEdit:disabled,QComboBox:disabled{color:@muted@;}
    QComboBox::drop-down{border:none;width:26px;}
    QComboBox QAbstractItemView{background:@card@;border:1px solid @border@;selection-background-color:@primary@;selection-color:white;}
    QCheckBox{spacing:8px;}
    QPushButton{background:@primary@;color:white;border:none;border-radius:8px;padding:8px 16px;font-weight:600;}
    QPushButton:hover{background:@primary_h@;}
    QPushButton:pressed{background:@primary_h@;padding-top:9px;}
    QPushButton:disabled{background:@border@;color:@muted@;}
    QPushButton[kind="ghost"]{background:@card@;color:@text@;border:1px solid @border@;}
    QPushButton[kind="ghost"]:hover{background:@hover@;border:1px solid @muted@;}
    QPushButton[kind="danger"]{background:#ef4444;color:white;}
    QPushButton[kind="danger"]:hover{background:#dc2626;}
    QPushButton[kind="success"]{background:#16a34a;color:white;}
    QPushButton[kind="success"]:hover{background:#15803d;}
    QPushButton[kind="link"]{background:transparent;color:@primary@;padding:2px;font-weight:600;}
    QPushButton[kind="link"]:hover{background:transparent;text-decoration:underline;}
    QTableWidget{background:@card@;alternate-background-color:@alt@;border:1px solid @border@;border-radius:10px;
        gridline-color:transparent;selection-background-color:@sel@;selection-color:@text@;}
    QTableWidget::item{padding:4px 8px;border:none;}
    QTableWidget::item:hover{background:@hover@;}
    QHeaderView::section{background:@head@;color:@muted@;border:none;border-bottom:1px solid @border@;padding:10px 8px;font-weight:700;}
    QTabWidget::pane{border:none;}
    QTabBar::tab{padding:9px 18px;margin-right:6px;border-radius:8px;background:transparent;color:@muted@;font-weight:600;}
    QTabBar::tab:selected{background:@primary@;color:white;}
    QTabBar::tab:hover:!selected{background:@hover@;}
    QGroupBox{background:@card@;border:1px solid @border@;border-radius:12px;margin-top:16px;padding:18px 14px 12px 14px;font-weight:700;}
    QGroupBox::title{subcontrol-origin:margin;left:14px;padding:0 6px;}
    QScrollArea{border:none;background:transparent;}
    QScrollBar:vertical{background:transparent;width:10px;margin:2px;}
    QScrollBar::handle:vertical{background:@border@;border-radius:4px;min-height:30px;}
    QScrollBar::handle:vertical:hover{background:@muted@;}
    QScrollBar:horizontal{background:transparent;height:10px;margin:2px;}
    QScrollBar::handle:horizontal{background:@border@;border-radius:4px;min-width:30px;}
    QScrollBar::add-line,QScrollBar::sub-line{width:0;height:0;}
    QStatusBar{background:@card@;border-top:1px solid @border@;}
    QStatusBar QLabel{color:@muted@;padding:0 6px;}
    QStatusBar::item{border:none;}

    /* sidebar */
    #Sidebar{background:@side@;}
    #Sidebar QScrollArea,#NavHost{background:transparent;}
    #Brand{color:white;font-size:18px;font-weight:800;}
    #BrandSub{color:#6f8c99;font-size:11px;}
    #NavSection{color:#58747f;font-size:11px;font-weight:700;padding:12px 6px 4px 6px;}
    #NavBtn{background:transparent;color:#9fb6bf;text-align:left;padding:9px 14px;border-radius:8px;font-weight:600;}
    #NavBtn:hover{background:#14303c;color:white;}
    #NavBtn:checked{background:@primary@;color:white;}
    #UserCard{background:#0f2a37;border-radius:12px;}
    #Avatar{background:#0d9488;color:white;border-radius:19px;font-weight:800;font-size:13px;}
    #UserName{color:white;font-weight:700;}
    #UserRole{color:#7f9aa6;font-size:11px;}
    #SignOut{background:transparent;color:#b6c8cf;border:1px solid #24404d;border-radius:8px;padding:7px;font-weight:600;}
    #SignOut:hover{background:#17394a;color:white;}

    /* content */
    #TopBar{background:@card@;border-bottom:1px solid @border@;}
    #PageTitle{font-size:20px;font-weight:800;}
    #Greeting{font-size:22px;font-weight:800;}
    #Card{background:@card@;border:1px solid @border@;border-radius:12px;}
    #CardValue{font-size:24px;font-weight:800;}
    #CardTitle,#Muted{color:@muted@;font-weight:600;}
    #DlgTitle{font-size:17px;font-weight:800;}
    #Error{color:#ef4444;font-weight:600;}
    #Warn{color:#d97706;font-weight:600;}
    #StatusOk{color:#16a34a;font-weight:600;}
    #StatusBad{color:#dc2626;font-weight:600;}
    QStatusBar #StatusOk{color:#16a34a;}
    QStatusBar #StatusBad{color:#dc2626;}
    #Banner,#Notice{background:@notice_bg@;border:1px solid @notice_bd@;border-radius:10px;}
    #Banner QLabel,#Notice QLabel{color:@text@;font-weight:600;}

    /* sign in */
    #LoginRight{background:@card@;}
    #LoginTitle{font-size:28px;font-weight:800;}
    #LoginSub{color:@muted@;font-size:14px;}
    #FieldLabel{font-weight:700;font-size:12px;}
    #LoginRight QLineEdit{padding:10px 12px;font-size:14px;}
    #LoginRight QLineEdit:focus{padding:9px 11px;}
    #HeroBrand{color:white;font-size:20px;font-weight:800;}
    #HeroTitle{color:white;font-size:34px;font-weight:800;}
    #HeroText{color:#c9e4e1;font-size:14px;}
    #HeroFeature{color:#e6f6f4;font-size:14px;font-weight:600;}
    #HeroFoot{color:#8fc9c2;font-size:11px;}
    """
    for k, v in p.items():
        qss = qss.replace(f"@{k}@", v)
    return qss


def apply_theme():
    QApplication.instance().setStyleSheet(build_qss(Settings.get("theme")))


# ============================================================ UI HELPERS
def info(parent, text, title="Information"):
    QMessageBox.information(parent, title, text)


def warn(parent, text):
    QMessageBox.warning(parent, "Check input", text)


def error(parent, text):
    QMessageBox.critical(parent, "Error", text)


def confirm(parent, text):
    return QMessageBox.question(parent, "Confirm", text) == QMessageBox.StandardButton.Yes


def btn(text, kind="primary", slot=None):
    b = QPushButton(text)
    b.setProperty("kind", kind)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if slot:
        b.clicked.connect(lambda _=False: slot())
    return b


def make_table(headers):
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    t.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    t.setAlternatingRowColors(True)
    t.setShowGrid(False)
    t.verticalHeader().setVisible(False)
    t.verticalHeader().setDefaultSectionSize(38)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    return t


def fill_table(t, rows, has_id=False, row_color=None):
    t.setRowCount(len(rows))
    for r, row in enumerate(rows):
        for c, v in enumerate(row[1:] if has_id else row):
            it = QTableWidgetItem(fmt(v))
            col = STATUS_COLORS.get(it.text())
            if col:
                it.setForeground(QColor(col))
                f = it.font()
                f.setBold(True)
                it.setFont(f)
            t.setItem(r, c, it)
        if has_id:
            t.item(r, 0).setData(Qt.ItemDataRole.UserRole, row[0])
        bg = row_color(row) if row_color else None
        if bg:
            for c in range(t.columnCount()):
                if t.item(r, c):
                    t.item(r, c).setBackground(QColor(bg))


def table_id(t):
    r = t.currentRow()
    return t.item(r, 0).data(Qt.ItemDataRole.UserRole) if r >= 0 and t.item(r, 0) else None


def export_csv(parent, table, default="export.csv"):
    path, _ = QFileDialog.getSaveFileName(parent, "Export CSV", default, "CSV (*.csv)")
    if not path:
        return
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow([table.horizontalHeaderItem(c).text() for c in range(table.columnCount())])
        for r in range(table.rowCount()):
            if not table.isRowHidden(r):
                w.writerow([table.item(r, c).text() if table.item(r, c) else "" for c in range(table.columnCount())])
    info(parent, f"Exported to:\n{path}")


def page_header(text):
    l = QLabel(text)
    l.setObjectName("PageTitle")
    return l


# ============================================================ FORMS
class Field:
    def __init__(self, name, label, kind="text", choices=None, lookup=None, required=False,
                 default=None, virtual=False, placeholder=""):
        self.name, self.label, self.kind, self.choices, self.lookup = name, label, kind, choices or [], lookup
        self.required, self.default, self.virtual, self.placeholder = required, default, virtual, placeholder


class FormDialog(QDialog):
    def __init__(self, parent, title, fields, values=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(480)
        self.fields, self.widgets = fields, {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(14)
        h = QLabel(title)
        h.setObjectName("DlgTitle")
        lay.addWidget(h)
        form = QFormLayout()
        form.setVerticalSpacing(12)
        for f in fields:
            w = self._make(f)
            self.widgets[f.name] = w
            form.addRow(f.label + (" *" if f.required else ""), w)
            if f.default is not None:
                self._set(f, w, f.default)
            if values and values.get(f.name) is not None:
                self._set(f, w, values[f.name])
        lay.addLayout(form)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(btn("Cancel", "ghost", self.reject))
        row.addWidget(btn("Save", "primary", self.accept))
        lay.addLayout(row)

    def _make(self, f):
        k = f.kind
        if k in ("text", "password"):
            w = QLineEdit()
            w.setPlaceholderText(f.placeholder)
            if k == "password":
                w.setEchoMode(QLineEdit.EchoMode.Password)
        elif k == "area":
            w = QTextEdit()
            w.setFixedHeight(82)
            w.setAcceptRichText(False)
        elif k == "int":
            w = QSpinBox()
            w.setRange(0, 10 ** 9)
        elif k == "float":
            w = QDoubleSpinBox()
            w.setRange(0, 10 ** 9)
            w.setDecimals(2)
        elif k == "date":
            w = QDateEdit(QDate.currentDate())
            w.setCalendarPopup(True)
            w.setDisplayFormat("yyyy-MM-dd")
        elif k == "datetime":
            w = QDateTimeEdit(QDateTime.currentDateTime())
            w.setCalendarPopup(True)
            w.setDisplayFormat("yyyy-MM-dd HH:mm")
        elif k == "combo":
            w = QComboBox()
            w.addItems(f.choices)
        elif k == "lookup":
            w = QComboBox()
            if not f.required:
                w.addItem("-- none --", None)
            for i, l in Database.query(f.lookup):
                w.addItem(l, i)
        else:  # bool
            w = QCheckBox("Yes")
            w.setChecked(True)
        return w

    def _set(self, f, w, v):
        k = f.kind
        if k in ("text", "password"):
            w.setText(str(v))
        elif k == "area":
            w.setPlainText(str(v))
        elif k == "int":
            w.setValue(int(v))
        elif k == "float":
            w.setValue(float(v))
        elif k == "date":
            w.setDate(QDate(v.year, v.month, v.day))
        elif k == "datetime":
            w.setDateTime(QDateTime(QDate(v.year, v.month, v.day), QTime(v.hour, v.minute)))
        elif k == "combo":
            i = w.findText(str(v))
            if i >= 0:
                w.setCurrentIndex(i)
        elif k == "lookup":
            i = w.findData(v)
            if i >= 0:
                w.setCurrentIndex(i)
        else:
            w.setChecked(bool(v))

    def _get(self, f, w):
        k = f.kind
        if k == "text":
            return w.text().strip()
        if k == "password":
            return w.text()
        if k == "area":
            return w.toPlainText().strip()
        if k in ("int", "float"):
            return w.value()
        if k == "date":
            return w.date().toPyDate()
        if k == "datetime":
            return w.dateTime().toPyDateTime()
        if k == "combo":
            return w.currentText()
        if k == "lookup":
            return w.currentData()
        return w.isChecked()

    def values(self):
        return {f.name: self._get(f, self.widgets[f.name]) for f in self.fields}

    def accept(self):
        for f in self.fields:
            v = self._get(f, self.widgets[f.name])
            if f.required and (v is None or v == ""):
                warn(self, f"'{f.label}' is required.")
                return
        super().accept()


# ============================================================ GENERIC CRUD PAGE
class CrudPage(QWidget):
    """Reusable list page: search, add/edit/delete, CSV export, custom action buttons."""

    def __init__(self, singular, page, table, fields, sql, headers, row_color=None):
        super().__init__()
        self.singular, self.page, self.table_name, self.fields = singular, page, table, fields
        self.sql, self.headers, self.row_color = sql, headers, row_color
        self.write = access(page) == "rw"
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 8, 4, 4)
        lay.setSpacing(12)
        tb = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search...")
        self.search.setFixedWidth(300)
        self.search.textChanged.connect(self.apply_filter)
        tb.addWidget(self.search)
        tb.addStretch()
        self.extra = QHBoxLayout()
        tb.addLayout(self.extra)
        self.b_add = btn(f"+ New {singular}", "primary", lambda: self.open_form())
        self.b_edit = btn("Edit", "ghost", self.edit_selected)
        self.b_del = btn("Delete", "danger", self.delete_selected)
        for b in (self.b_add, self.b_edit, self.b_del):
            b.setVisible(self.write)
            tb.addWidget(b)
        tb.addWidget(btn("Export CSV", "ghost", lambda: export_csv(self, self.tbl, f"{table}.csv")))
        tb.addWidget(btn("Refresh", "ghost", self.refresh))
        lay.addLayout(tb)
        self.tbl = make_table(headers)
        self.tbl.doubleClicked.connect(lambda _: self.edit_selected() if self.write else None)
        lay.addWidget(self.tbl)
        self.count = QLabel("")
        self.count.setObjectName("Muted")
        lay.addWidget(self.count)

    # ---- hooks for subclasses
    def prepare(self, vals, rid):
        return vals

    def after_save(self, rid, vals, is_new):
        pass

    def can_delete(self, rid):
        pass

    # ---- infrastructure
    def add_action(self, text, fn, kind="ghost", needs_row=True, visible=None):
        b = btn(text, kind)
        b.clicked.connect(lambda _=False: self._run(fn, needs_row))
        b.setVisible(self.write if visible is None else visible)
        self.extra.addWidget(b)
        return b

    def _run(self, fn, needs_row):
        rid = None
        if needs_row:
            rid = self.selected_id()
            if rid is None:
                info(self, "Please select a row first.")
                return
        try:
            fn(rid)
            self.refresh()
        except ValueError as e:
            warn(self, str(e))
        except Exception as e:
            error(self, f"Operation failed:\n{e}")

    def selected_id(self):
        return table_id(self.tbl)

    def refresh(self):
        try:
            rows = Database.query(self.sql)
        except Exception as e:
            error(self, f"Could not load data:\n{e}")
            return
        fill_table(self.tbl, rows, True, self.row_color)
        self.apply_filter()

    def apply_filter(self):
        t = self.search.text().lower()
        shown = 0
        for r in range(self.tbl.rowCount()):
            vis = not t or any(self.tbl.item(r, c) and t in self.tbl.item(r, c).text().lower()
                               for c in range(self.tbl.columnCount()))
            self.tbl.setRowHidden(r, not vis)
            shown += vis
        self.count.setText(f"{shown} record(s)")

    def edit_selected(self):
        rid = self.selected_id()
        if rid is None:
            info(self, "Please select a row first.")
        else:
            self.open_form(rid)

    def open_form(self, rid=None):
        values = None
        if rid:
            cols = [f.name for f in self.fields if not f.virtual]
            row = Database.query(f"SELECT {','.join(cols)} FROM {self.table_name} WHERE id=%s", (rid,))[0]
            values = dict(zip(cols, row))
        title = ("Edit " if rid else "New ") + self.singular
        while True:
            dlg = FormDialog(self, title, self.fields, values)
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return
            entered = dlg.values()
            try:
                vals = self.prepare(dict(entered), rid)
                cols = list(vals)
                if rid:
                    Database.query(f"UPDATE {self.table_name} SET {', '.join(c + '=%s' for c in cols)} WHERE id=%s",
                                   [*vals.values(), rid])
                    new_id = rid
                else:
                    new_id = Database.query(
                        f"INSERT INTO {self.table_name}({','.join(cols)}) VALUES({','.join(['%s'] * len(cols))}) RETURNING id",
                        list(vals.values()))[0][0]
                self.after_save(new_id, vals, rid is None)
                break
            except ValueError as e:
                warn(self, str(e))
                values = entered
            except psycopg2.IntegrityError as e:
                warn(self, "Duplicate or invalid value:\n" + str(e).split("\n")[0])
                values = entered
            except Exception as e:
                error(self, f"Could not save:\n{e}")
                return
        self.refresh()

    def delete_selected(self):
        rid = self.selected_id()
        if rid is None:
            info(self, "Please select a row first.")
            return
        if not confirm(self, f"Delete this {self.singular.lower()}? This cannot be undone."):
            return
        try:
            self.can_delete(rid)
            Database.query(f"DELETE FROM {self.table_name} WHERE id=%s", (rid,))
        except ValueError as e:
            warn(self, str(e))
        except psycopg2.IntegrityError:
            warn(self, "This record is used by other data (appointments, invoices, ...) and cannot be deleted.")
        except Exception as e:
            error(self, f"Could not delete:\n{e}")
        self.refresh()


class TabsPage(QWidget):
    def __init__(self, tabs):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        for label, w in tabs:
            self.tabs.addTab(w, label)
        self.tabs.currentChanged.connect(lambda i: self.tabs.widget(i).refresh())
        lay.addWidget(self.tabs)

    def refresh(self):
        self.tabs.currentWidget().refresh()


# ============================================================ BILLING HELPERS
def recalc_invoice(iid):
    sub = float(Database.scalar("SELECT COALESCE(SUM(quantity*unit_price),0) FROM invoice_items WHERE invoice_id=%s", (iid,)))
    try:
        tax = float(Settings.get("tax_rate") or 0)
    except ValueError:
        tax = 0
    total = round(sub * (1 + tax / 100), 2)
    paid = float(Database.scalar("SELECT COALESCE(SUM(amount),0) FROM payments WHERE invoice_id=%s", (iid,)))
    status = "Paid" if total > 0 and paid >= total - 0.005 else "Partial" if paid > 0 else "Unpaid"
    Database.query("UPDATE invoices SET total=%s, paid=%s, status=%s WHERE id=%s", (total, paid, status, iid))


def add_charge(patient_id, description, qty, price):
    """Adds a line to the patient's open invoice (creates one if needed)."""
    iid = Database.scalar("SELECT id FROM invoices WHERE patient_id=%s AND status<>'Paid' ORDER BY id DESC LIMIT 1", (patient_id,))
    if not iid:
        iid = Database.query("INSERT INTO invoices(patient_id) VALUES(%s) RETURNING id", (patient_id,))[0][0]
    Database.query("INSERT INTO invoice_items(invoice_id,description,quantity,unit_price) VALUES(%s,%s,%s,%s)",
                   (iid, description, qty, price))
    recalc_invoice(iid)
    return iid


# ============================================================ DASHBOARD
class StatCard(QFrame):
    def __init__(self, title, color, icon=""):
        super().__init__()
        self.setObjectName("Card")
        self.setMinimumHeight(92)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 14, 16, 14)
        col = QVBoxLayout()
        col.setSpacing(2)
        t = QLabel(title)
        t.setObjectName("CardTitle")
        self.value = QLabel("-")
        self.value.setObjectName("CardValue")
        col.addStretch()
        col.addWidget(t)
        col.addWidget(self.value)
        col.addStretch()
        lay.addLayout(col, 1)
        ic = QLabel(icon)
        ic.setFixedSize(44, 44)
        ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ic.setStyleSheet(f"background:{tint(color, 40)};border-radius:12px;font-size:20px;")
        lay.addWidget(ic, 0, Qt.AlignmentFlag.AlignTop)

    def set_value(self, v):
        self.value.setText(str(v))


def short_num(v):
    v = float(v)
    if abs(v) >= 1_000_000:
        return f"{v / 1_000_000:.1f}M"
    if abs(v) >= 10_000:
        return f"{v / 1000:.0f}k"
    return f"{v:,.0f}"


class BarChart(QFrame):
    def __init__(self, title, color="#2563eb", money_fmt=False, highlight=None):
        super().__init__()
        self.setObjectName("Card")
        self.title, self.color, self.money_fmt, self.data = title, color, money_fmt, []
        self.highlight = highlight  # index of the bar to emphasise (e.g. today); None = all equal
        self.setMinimumHeight(250)

    def set_data(self, data):
        self.data = data
        self.update()

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        dark = Settings.get("theme") == "dark"
        txt = QColor("#e3edf0" if dark else "#10222b")
        muted = QColor("#8aa1ab" if dark else "#5b7079")
        grid = QColor(255, 255, 255, 22) if dark else QColor(16, 34, 43, 20)
        w, h = self.width(), self.height()
        f = QFont(self.font())
        f.setBold(True)
        f.setPixelSize(15)
        p.setFont(f)
        p.setPen(txt)
        p.drawText(20, 30, self.title)
        f.setBold(False)
        f.setPixelSize(12)
        p.setFont(f)
        if not self.data or all(float(v) == 0 for _, v in self.data):
            p.setPen(muted)
            p.drawText(QRectF(0, 40, w, h - 40), Qt.AlignmentFlag.AlignCenter, "No data yet")
            return
        mx = max(float(v) for _, v in self.data) or 1
        left, top, bottom = 20, 58, 30
        plot_h = h - top - bottom
        p.setPen(QPen(grid, 1))
        for i in range(4):
            y = top + plot_h * i / 3
            p.drawLine(int(left), int(y), int(w - left), int(y))
        bw = (w - 2 * left) / len(self.data)
        for i, (lab, v) in enumerate(self.data):
            bh = plot_h * float(v) / mx
            r = QRectF(left + i * bw + bw * 0.22, top + plot_h - bh, bw * 0.56, max(bh, 3))
            strong = self.highlight is None or i == self.highlight
            c = QColor(self.color)
            c2 = QColor(self.color)
            c.setAlpha(255 if strong else 150)
            c2.setAlpha(190 if strong else 90)
            grad = QLinearGradient(0, r.top(), 0, r.bottom())
            grad.setColorAt(0, c)
            grad.setColorAt(1, c2)
            p.setBrush(QBrush(grad))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(r, 6, 6)
            p.setPen(txt if strong else muted)
            p.drawText(QRectF(left + i * bw, h - bottom + 6, bw, 18), Qt.AlignmentFlag.AlignCenter, str(lab))
            p.setPen(txt)
            p.drawText(QRectF(left + i * bw, r.top() - 20, bw, 16), Qt.AlignmentFlag.AlignCenter, short_num(v))


class DashboardPage(QWidget):
    def __init__(self):
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        outer.addWidget(sc)
        body = QWidget()
        sc.setWidget(body)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(4, 8, 12, 8)
        lay.setSpacing(16)

        head = QHBoxLayout()
        gl = QVBoxLayout()
        gl.setSpacing(2)
        self.greeting = QLabel()
        self.greeting.setObjectName("Greeting")
        self.date = QLabel()
        self.date.setObjectName("Muted")
        gl.addWidget(self.greeting)
        gl.addWidget(self.date)
        head.addLayout(gl)
        head.addStretch()
        for text, page, kind in (("+ Register patient", "Patients", "primary"),
                                 ("Book appointment", "Appointments", "ghost"),
                                 ("Open billing", "Billing", "ghost")):
            if access(page) == "rw" or (page == "Billing" and access(page)):
                head.addWidget(btn(text, kind, lambda pg=page: self.goto(pg)))
        lay.addLayout(head)

        self.banner = QFrame()
        self.banner.setObjectName("Banner")
        bl = QHBoxLayout(self.banner)
        bl.setContentsMargins(16, 10, 12, 10)
        self.banner_text = QLabel()
        bl.addWidget(self.banner_text, 1)
        if access("Pharmacy"):
            bl.addWidget(btn("Review stock", "ghost", lambda: self.goto("Pharmacy")))
        self.banner.setVisible(False)
        lay.addWidget(self.banner)

        grid = QGridLayout()
        grid.setSpacing(14)
        specs = [("patients", "Total patients", "#2563eb", "🧑"), ("doctors", "Doctors available", "#0891b2", "🩺"),
                 ("appts", "Appointments today", "#7c3aed", "📅"), ("lab", "Pending lab orders", "#d97706", "🧪"),
                 ("beds", "Beds occupied", "#dc2626", "🛏"), ("revenue", "Revenue this month", "#16a34a", "💰"),
                 ("due", "Outstanding balance", "#ea580c", "🧾"), ("stock", "Low or expired stock", "#e11d48", "💊")]
        self.cards = {}
        for i, (k, t, c, ic) in enumerate(specs):
            self.cards[k] = StatCard(t, c, ic)
            grid.addWidget(self.cards[k], i // 4, i % 4)
        lay.addLayout(grid)
        row = QHBoxLayout()
        row.setSpacing(14)
        self.c1 = BarChart("Revenue, last 7 days", "#16a34a", highlight=6)
        self.c2 = BarChart("Appointments, next 7 days", "#0f766e", highlight=0)
        row.addWidget(self.c1)
        row.addWidget(self.c2)
        lay.addLayout(row)
        row2 = QHBoxLayout()
        row2.setSpacing(14)
        g1, g2 = QGroupBox("Upcoming appointments"), QGroupBox("Stock alerts")
        self.t1 = make_table(["Time", "Patient", "Doctor", "Status"])
        self.t2 = make_table(["Medicine", "Stock", "Reorder at", "Expiry"])
        for g, t in ((g1, self.t1), (g2, self.t2)):
            QVBoxLayout(g).addWidget(t)
            t.setMinimumHeight(250)
            row2.addWidget(g)
        lay.addLayout(row2)

    def goto(self, page):
        w = self.window()
        if hasattr(w, "go"):
            w.go(page)

    def refresh(self):
        q = Database.scalar
        hr = dt.datetime.now().hour
        part = "morning" if hr < 12 else "afternoon" if hr < 17 else "evening"
        first = (Session.name.split() or ["there"])[0]
        self.greeting.setText(f"Good {part}, {first}")
        self.date.setText(f"{dt.date.today():%A, %d %B %Y}")
        self.cards["patients"].set_value(q("SELECT COUNT(*) FROM patients"))
        self.cards["doctors"].set_value(q("SELECT COUNT(*) FROM doctors WHERE available"))
        self.cards["appts"].set_value(q("SELECT COUNT(*) FROM appointments WHERE appt_time::date=CURRENT_DATE AND status<>'Cancelled'"))
        self.cards["lab"].set_value(q("SELECT COUNT(*) FROM lab_orders WHERE status IN ('Pending','In Progress')"))
        self.cards["beds"].set_value(f"{q('SELECT COUNT(*) FROM beds WHERE status=%s', ('Occupied',))} / {q('SELECT COUNT(*) FROM beds')}")
        self.cards["revenue"].set_value(money(q("SELECT COALESCE(SUM(amount),0) FROM payments WHERE date_trunc('month',paid_at)=date_trunc('month',now())")))
        self.cards["due"].set_value(money(q("SELECT COALESCE(SUM(total-paid),0) FROM invoices WHERE status<>'Paid'")))
        low = q("SELECT COUNT(*) FROM medicines WHERE stock<=reorder_level OR expiry<CURRENT_DATE")
        self.cards["stock"].set_value(low)
        self.banner.setVisible(bool(low))
        if low:
            self.banner_text.setText(f"⚠  {low} medicine{'s are' if low != 1 else ' is'} low on stock or expired.")
        rev = Database.query("SELECT d::date, COALESCE((SELECT SUM(amount) FROM payments WHERE paid_at::date=d::date),0) "
                             "FROM generate_series(CURRENT_DATE-6, CURRENT_DATE, interval '1 day') d ORDER BY 1")
        self.c1.set_data([(r[0].strftime("%a"), r[1]) for r in rev])
        ap = Database.query("SELECT d::date, (SELECT COUNT(*) FROM appointments WHERE appt_time::date=d::date AND status<>'Cancelled') "
                            "FROM generate_series(CURRENT_DATE, CURRENT_DATE+6, interval '1 day') d ORDER BY 1")
        self.c2.set_data([(r[0].strftime("%a"), r[1]) for r in ap])
        fill_table(self.t1, Database.query(
            "SELECT a.appt_time,p.name,d.name,a.status FROM appointments a JOIN patients p ON p.id=a.patient_id "
            "JOIN doctors d ON d.id=a.doctor_id WHERE a.appt_time>=now() AND a.status IN ('Scheduled','Confirmed') "
            "ORDER BY a.appt_time LIMIT 10"))
        fill_table(self.t2, Database.query(
            "SELECT name,stock,reorder_level,expiry FROM medicines WHERE stock<=reorder_level OR expiry<CURRENT_DATE+90 "
            "ORDER BY stock LIMIT 10"))


# ============================================================ PATIENTS
class PatientHistoryDialog(QDialog):
    def __init__(self, parent, pid):
        super().__init__(parent)
        p = Database.query("SELECT name,gender,dob,phone,blood_group,allergies FROM patients WHERE id=%s", (pid,))[0]
        self.setWindowTitle("Patient history")
        self.resize(960, 600)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.addWidget(page_header(f"{p[0]}  -  P-{pid:05d}"))
        sub = QLabel(f"{p[1] or ''}  |  DOB {fmt(p[2])}  |  {p[3]}  |  Blood {p[4]}  |  Allergies: {p[5] or 'none recorded'}")
        sub.setObjectName("Muted")
        lay.addWidget(sub)
        tabs = QTabWidget()
        lay.addWidget(tabs)
        defs = [
            ("Appointments", "SELECT a.appt_time,d.name,a.status,a.reason FROM appointments a JOIN doctors d ON d.id=a.doctor_id WHERE a.patient_id=%s ORDER BY 1 DESC",
             ["Time", "Doctor", "Status", "Reason"]),
            ("Records", "SELECT r.record_date,r.record_type,r.diagnosis,r.treatment FROM medical_records r WHERE r.patient_id=%s ORDER BY 1 DESC",
             ["Date", "Type", "Diagnosis", "Treatment"]),
            ("Consultations", "SELECT c.consult_time,d.name,c.symptoms,c.diagnosis,c.fee FROM consultations c JOIN doctors d ON d.id=c.doctor_id WHERE c.patient_id=%s ORDER BY 1 DESC",
             ["Time", "Doctor", "Symptoms", "Diagnosis", "Fee"]),
            ("Prescriptions", "SELECT x.presc_date,m.name,x.quantity,x.dosage,x.status FROM prescriptions x JOIN medicines m ON m.id=x.medicine_id WHERE x.patient_id=%s ORDER BY 1 DESC",
             ["Date", "Medicine", "Qty", "Dosage", "Status"]),
            ("Lab", "SELECT o.order_time,t.name,o.status,o.result FROM lab_orders o JOIN lab_tests t ON t.id=o.test_id WHERE o.patient_id=%s ORDER BY 1 DESC",
             ["Ordered", "Test", "Status", "Result"]),
            ("Invoices", "SELECT invoice_date,total,paid,status FROM invoices WHERE patient_id=%s ORDER BY 1 DESC",
             ["Date", "Total", "Paid", "Status"]),
        ]
        for name, sql, hd in defs:
            t = make_table(hd)
            fill_table(t, Database.query(sql, (pid,)))
            tabs.addTab(t, name)
        lay.addWidget(btn("Close", "ghost", self.accept))


class PatientsPage(CrudPage):
    def __init__(self):
        fields = [
            Field("name", "Full name", required=True),
            Field("gender", "Gender", "combo", ["Male", "Female", "Other"]),
            Field("dob", "Date of birth", "date", default=dt.date(1990, 1, 1)),
            Field("phone", "Phone"), Field("email", "Email"),
            Field("blood_group", "Blood group", "combo", ["Unknown", "A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]),
            Field("address", "Address", "area"), Field("allergies", "Allergies", "area"),
            Field("emergency_contact", "Emergency contact")]
        sql = ("SELECT id,'P-'||LPAD(id::text,5,'0'),name,gender,dob,EXTRACT(YEAR FROM age(dob))::int,phone,blood_group,created_at::date "
               "FROM patients ORDER BY id DESC")
        super().__init__("Patient", "Patients", "patients", fields, sql,
                         ["ID", "Name", "Gender", "DOB", "Age", "Phone", "Blood", "Registered"])
        self.add_action("History", lambda rid: PatientHistoryDialog(self, rid).exec(), "ghost", visible=True)


class DoctorsPage(CrudPage):
    def __init__(self):
        fields = [
            Field("name", "Full name", required=True),
            Field("specialty", "Specialty", "combo", ["General Practice", "Cardiology", "Dermatology", "Neurology", "Orthopedics",
                                                      "Pediatrics", "Gynecology", "Surgery", "Psychiatry", "Radiology", "Emergency"]),
            Field("phone", "Phone"), Field("email", "Email"),
            Field("fee", "Consultation fee", "float"),
            Field("schedule", "Schedule", placeholder="e.g. Mon-Fri 09:00-17:00"),
            Field("available", "Available", "bool")]
        super().__init__("Doctor", "Doctors", "doctors", fields,
                         "SELECT id,name,specialty,phone,email,fee,schedule,available FROM doctors ORDER BY name",
                         ["Name", "Specialty", "Phone", "Email", "Fee", "Schedule", "Available"])


# ============================================================ APPOINTMENTS / RECORDS / CONSULTATIONS
class AppointmentsPage(CrudPage):
    def __init__(self):
        fields = [
            Field("patient_id", "Patient", "lookup", lookup=LK_PATIENT, required=True),
            Field("doctor_id", "Doctor", "lookup", lookup=LK_DOCTOR, required=True),
            Field("appt_time", "Date & time", "datetime"),
            Field("status", "Status", "combo", ["Scheduled", "Confirmed", "Completed", "Cancelled"]),
            Field("reason", "Reason", "area")]
        sql = ("SELECT a.id,a.appt_time,p.name,d.name,d.specialty,a.status,a.reason FROM appointments a "
               "JOIN patients p ON p.id=a.patient_id JOIN doctors d ON d.id=a.doctor_id ORDER BY a.appt_time DESC")
        super().__init__("Appointment", "Appointments", "appointments", fields, sql,
                         ["Time", "Patient", "Doctor", "Specialty", "Status", "Reason"])
        for label, status, kind in (("Confirm", "Confirmed", "ghost"), ("Complete", "Completed", "success"), ("Cancel", "Cancelled", "danger")):
            self.add_action(label, lambda rid, s=status: Database.query("UPDATE appointments SET status=%s WHERE id=%s", (s, rid)), kind)
        self.add_action("Start Consultation", self.start_consult, "ghost", visible=Session.role in ("admin", "doctor"))

    def prepare(self, v, rid):
        slot = int(Settings.get("slot_minutes") or 30)
        if v["status"] != "Cancelled":
            n = Database.scalar(
                "SELECT COUNT(*) FROM appointments WHERE doctor_id=%s AND status<>'Cancelled' AND id<>COALESCE(%s,0) "
                "AND appt_time > %s - make_interval(mins=>%s) AND appt_time < %s + make_interval(mins=>%s)",
                (v["doctor_id"], rid, v["appt_time"], slot, v["appt_time"], slot))
            if n:
                raise ValueError(f"This doctor already has an appointment within {slot} minutes of that time.")
        return v

    def start_consult(self, rid):
        a = Database.query("SELECT patient_id,doctor_id,reason,status FROM appointments WHERE id=%s", (rid,))[0]
        if a[3] == "Cancelled":
            raise ValueError("A cancelled appointment cannot be consulted.")
        fee = Database.scalar("SELECT fee FROM doctors WHERE id=%s", (a[1],))
        Database.run([("INSERT INTO consultations(patient_id,doctor_id,appointment_id,consult_time,symptoms,fee) VALUES(%s,%s,%s,NOW(),%s,%s)",
                       (a[0], a[1], rid, a[2], fee)), ("UPDATE appointments SET status='Completed' WHERE id=%s", (rid,))])
        info(self, "Consultation created (see the Consultations page) and appointment marked as completed.")


class RecordsPage(CrudPage):
    def __init__(self):
        fields = [
            Field("patient_id", "Patient", "lookup", lookup=LK_PATIENT, required=True),
            Field("doctor_id", "Doctor", "lookup", lookup=LK_DOCTOR, required=True),
            Field("record_date", "Date", "date"),
            Field("record_type", "Type", "combo", ["Diagnosis", "Surgery", "Vaccination", "Allergy", "Follow-up", "Imaging", "Other"]),
            Field("diagnosis", "Diagnosis", "area"), Field("treatment", "Treatment", "area"), Field("notes", "Notes", "area")]
        sql = ("SELECT r.id,r.record_date,p.name,d.name,r.record_type,r.diagnosis,r.treatment FROM medical_records r "
               "JOIN patients p ON p.id=r.patient_id JOIN doctors d ON d.id=r.doctor_id ORDER BY r.record_date DESC,r.id DESC")
        super().__init__("Record", "Medical Records", "medical_records", fields, sql,
                         ["Date", "Patient", "Doctor", "Type", "Diagnosis", "Treatment"])
        self.add_action("View Details", self.view, "ghost", visible=True)

    def view(self, rid):
        r = Database.query("SELECT p.name,r.record_type,r.diagnosis,r.treatment,r.notes FROM medical_records r JOIN patients p ON p.id=r.patient_id WHERE r.id=%s", (rid,))[0]
        info(self, f"Patient: {r[0]}\nType: {r[1]}\n\nDiagnosis:\n{r[2]}\n\nTreatment:\n{r[3]}\n\nNotes:\n{r[4]}", "Medical record")


class ConsultationsPage(CrudPage):
    def __init__(self):
        fields = [
            Field("patient_id", "Patient", "lookup", lookup=LK_PATIENT, required=True),
            Field("doctor_id", "Doctor", "lookup", lookup=LK_DOCTOR, required=True),
            Field("consult_time", "Date & time", "datetime"),
            Field("symptoms", "Symptoms", "area"), Field("diagnosis", "Diagnosis", "area"),
            Field("notes", "Advice / notes", "area"),
            Field("fee", "Fee (0 = doctor's default)", "float")]
        sql = ("SELECT c.id,c.consult_time,p.name,d.name,c.diagnosis,c.fee,CASE WHEN c.billed THEN 'Billed' ELSE 'Not billed' END "
               "FROM consultations c JOIN patients p ON p.id=c.patient_id JOIN doctors d ON d.id=c.doctor_id ORDER BY c.consult_time DESC")
        super().__init__("Consultation", "Consultations", "consultations", fields, sql,
                         ["Time", "Patient", "Doctor", "Diagnosis", "Fee", "Billing"])
        self.add_action("Bill Fee", self.bill, "success", visible=self.write or Session.role == "admin")
        self.add_action("Save to Medical Record", self.to_record, "ghost")

    def prepare(self, v, rid):
        if not v["fee"]:
            v["fee"] = Database.scalar("SELECT fee FROM doctors WHERE id=%s", (v["doctor_id"],)) or 0
        return v

    def bill(self, rid):
        c = Database.query("SELECT c.patient_id,c.fee,c.billed,d.name FROM consultations c JOIN doctors d ON d.id=c.doctor_id WHERE c.id=%s", (rid,))[0]
        if c[2]:
            raise ValueError("This consultation is already billed.")
        add_charge(c[0], f"Consultation - {c[3]}", 1, c[1])
        Database.query("UPDATE consultations SET billed=TRUE WHERE id=%s", (rid,))
        info(self, "Consultation fee added to the patient's invoice.")

    def to_record(self, rid):
        c = Database.query("SELECT patient_id,doctor_id,consult_time::date,diagnosis,notes FROM consultations WHERE id=%s", (rid,))[0]
        Database.query("INSERT INTO medical_records(patient_id,doctor_id,record_date,record_type,diagnosis,treatment,notes) "
                       "VALUES(%s,%s,%s,'Diagnosis',%s,%s,'From consultation')", (c[0], c[1], c[2], c[3], c[4]))
        info(self, "Saved to the patient's medical records.")


class PrescriptionsPage(CrudPage):
    def __init__(self, pending_only=False):
        fields = [
            Field("patient_id", "Patient", "lookup", lookup=LK_PATIENT, required=True),
            Field("doctor_id", "Doctor", "lookup", lookup=LK_DOCTOR, required=True),
            Field("medicine_id", "Medicine", "lookup", lookup=LK_MEDICINE, required=True),
            Field("quantity", "Quantity", "int", default=1),
            Field("dosage", "Dosage", placeholder="e.g. 1 tablet, 3 times a day"),
            Field("duration", "Duration", placeholder="e.g. 7 days"),
            Field("instructions", "Instructions", "area"),
            Field("presc_date", "Date", "date")]
        sql = ("SELECT x.id,x.presc_date,p.name,d.name,m.name,x.quantity,x.dosage,x.duration,x.status FROM prescriptions x "
               "JOIN patients p ON p.id=x.patient_id JOIN doctors d ON d.id=x.doctor_id JOIN medicines m ON m.id=x.medicine_id "
               + ("WHERE x.status='Pending' " if pending_only else "") + "ORDER BY x.id DESC")
        super().__init__("Prescription", "Prescriptions", "prescriptions", fields, sql,
                         ["Date", "Patient", "Doctor", "Medicine", "Qty", "Dosage", "Duration", "Status"])
        self.add_action("Dispense", self.dispense, "success", visible=Session.role in ("admin", "pharmacist"))

    def prepare(self, v, rid):
        if v["quantity"] < 1:
            raise ValueError("Quantity must be at least 1.")
        return v

    def dispense(self, rid):
        r = Database.query("SELECT x.status,x.quantity,x.patient_id,m.id,m.name,m.stock,m.unit_price,m.expiry FROM prescriptions x "
                           "JOIN medicines m ON m.id=x.medicine_id WHERE x.id=%s", (rid,))[0]
        if r[0] == "Dispensed":
            raise ValueError("Already dispensed.")
        if r[7] and r[7] < dt.date.today():
            raise ValueError(f"{r[4]} is expired and cannot be dispensed.")
        if r[5] < r[1]:
            raise ValueError(f"Insufficient stock: only {r[5]} available.")
        Database.run([("UPDATE medicines SET stock=stock-%s WHERE id=%s", (r[1], r[3])),
                      ("UPDATE prescriptions SET status='Dispensed' WHERE id=%s", (rid,))])
        add_charge(r[2], f"Medicine: {r[4]}", r[1], r[6])
        info(self, "Dispensed. Stock updated and the cost was added to the patient's invoice.")


# ============================================================ LABORATORY
class LabOrdersPage(CrudPage):
    def __init__(self):
        fields = [
            Field("patient_id", "Patient", "lookup", lookup=LK_PATIENT, required=True),
            Field("doctor_id", "Ordered by", "lookup", lookup=LK_DOCTOR, required=True),
            Field("test_id", "Test", "lookup", lookup=LK_TEST, required=True),
            Field("order_time", "Order time", "datetime"),
            Field("priority", "Priority", "combo", ["Routine", "Urgent", "STAT"]),
            Field("status", "Status", "combo", ["Pending", "In Progress", "Completed", "Cancelled"]),
            Field("notes", "Clinical notes", "area")]
        sql = ("SELECT o.id,o.order_time,p.name,t.name,d.name,o.priority,o.status,COALESCE(LEFT(o.result,40),'') FROM lab_orders o "
               "JOIN patients p ON p.id=o.patient_id JOIN doctors d ON d.id=o.doctor_id JOIN lab_tests t ON t.id=o.test_id ORDER BY o.id DESC")
        super().__init__("Lab Order", "Laboratory", "lab_orders", fields, sql,
                         ["Ordered", "Patient", "Test", "Doctor", "Priority", "Status", "Result"])
        self.add_action("Mark In Progress", lambda rid: Database.query("UPDATE lab_orders SET status='In Progress' WHERE id=%s AND status='Pending'", (rid,)))
        self.add_action("Enter Result", self.enter_result, "success", visible=Session.role in ("admin", "lab_technician", "doctor"))
        self.add_action("View Result", self.view_result, "ghost", visible=True)

    def enter_result(self, rid):
        r = Database.query("SELECT o.patient_id,t.name,t.price,t.normal_range,o.result,o.billed FROM lab_orders o JOIN lab_tests t ON t.id=o.test_id WHERE o.id=%s", (rid,))[0]
        text, ok = QInputDialog.getMultiLineText(self, "Enter result", f"{r[1]}   (normal range: {r[3] or '-'})", r[4] or "")
        if not ok or not text.strip():
            return
        Database.query("UPDATE lab_orders SET result=%s,status='Completed',result_time=NOW() WHERE id=%s", (text.strip(), rid))
        if not r[5]:
            add_charge(r[0], f"Lab: {r[1]}", 1, r[2])
            Database.query("UPDATE lab_orders SET billed=TRUE WHERE id=%s", (rid,))

    def view_result(self, rid):
        r = Database.query("SELECT p.name,t.name,t.normal_range,o.status,o.result,o.result_time FROM lab_orders o JOIN patients p ON p.id=o.patient_id "
                           "JOIN lab_tests t ON t.id=o.test_id WHERE o.id=%s", (rid,))[0]
        info(self, f"Patient: {r[0]}\nTest: {r[1]}\nNormal range: {r[2] or '-'}\nStatus: {r[3]}\nReported: {fmt(r[5])}\n\nResult:\n{r[4] or 'Not available yet'}", "Lab result")


class LabTestsPage(CrudPage):
    def __init__(self):
        fields = [Field("name", "Test name", required=True), Field("category", "Category"),
                  Field("price", "Price", "float"), Field("normal_range", "Normal range"), Field("turnaround", "Turnaround time")]
        super().__init__("Test", "Laboratory", "lab_tests", fields,
                         "SELECT id,name,category,price,normal_range,turnaround FROM lab_tests ORDER BY name",
                         ["Test", "Category", "Price", "Normal range", "Turnaround"])


class LaboratoryPage(TabsPage):
    def __init__(self):
        super().__init__([("Lab Orders", LabOrdersPage()), ("Test Catalog", LabTestsPage())])


# ============================================================ PHARMACY
class MedicinesPage(CrudPage):
    def __init__(self):
        fields = [
            Field("name", "Medicine name", required=True),
            Field("category", "Category", "combo", ["Analgesic", "Antibiotic", "Antiviral", "Cardiac", "Diabetes", "Vitamin", "Other"]),
            Field("manufacturer", "Manufacturer"), Field("stock", "Stock quantity", "int"),
            Field("unit_price", "Unit price", "float"), Field("reorder_level", "Reorder level", "int", default=10),
            Field("expiry", "Expiry date", "date", default=dt.date.today() + dt.timedelta(days=365))]
        sql = ("SELECT id,name,category,manufacturer,stock,unit_price,reorder_level,expiry,"
               "CASE WHEN expiry<CURRENT_DATE THEN 'Expired' WHEN stock<=reorder_level THEN 'Low' ELSE 'OK' END FROM medicines ORDER BY name")
        super().__init__("Medicine", "Pharmacy", "medicines", fields, sql,
                         ["Name", "Category", "Manufacturer", "Stock", "Unit price", "Reorder", "Expiry", "Status"])
        self.add_action("Restock", self.restock, "success")

    def restock(self, rid):
        n, ok = QInputDialog.getInt(self, "Restock", "Quantity received:", 50, 1, 10 ** 6)
        if ok:
            Database.query("UPDATE medicines SET stock=stock+%s WHERE id=%s", (n, rid))


class PharmacyPage(TabsPage):
    def __init__(self):
        super().__init__([("Inventory", MedicinesPage()), ("Dispensing Queue", PrescriptionsPage(pending_only=True))])


# ============================================================ BILLING
def invoice_html(iid):
    inv = Database.query("SELECT i.id,i.invoice_date,p.name,p.phone,i.total,i.paid,i.status,i.notes FROM invoices i JOIN patients p ON p.id=i.patient_id WHERE i.id=%s", (iid,))[0]
    items = Database.query("SELECT description,quantity,unit_price FROM invoice_items WHERE invoice_id=%s ORDER BY id", (iid,))
    pays = Database.query("SELECT paid_at,method,amount FROM payments WHERE invoice_id=%s ORDER BY id", (iid,))
    sub = sum(float(q) * float(p) for _, q, p in items)
    rows = "".join(f"<tr><td>{d}</td><td align='right'>{q}</td><td align='right'>{money(p)}</td><td align='right'>{money(q * p)}</td></tr>" for d, q, p in items)
    prow = "".join(f"<tr><td>{fmt(a)}</td><td>{b}</td><td align='right'>{money(c)}</td></tr>" for a, b, c in pays)
    return f"""<h1 style='color:#2563eb'>{Settings.get('hospital_name')}</h1>
    <p>{Settings.get('address')} {Settings.get('phone')}</p><hr>
    <h2>Invoice INV-{inv[0]:05d}</h2>
    <p><b>Date:</b> {fmt(inv[1])}<br><b>Patient:</b> {inv[2]} ({inv[3]})<br><b>Status:</b> {inv[6]}</p>
    <table width='100%' cellspacing='0' cellpadding='6' border='1'>
    <tr bgcolor='#e2e8f0'><th align='left'>Description</th><th>Qty</th><th>Unit price</th><th>Amount</th></tr>{rows}</table>
    <p align='right'>Subtotal: {money(sub)}<br>Tax ({Settings.get('tax_rate')}%): {money(float(inv[4]) - sub)}<br>
    <b>Total: {money(inv[4])}</b><br>Paid: {money(inv[5])}<br><b>Balance: {money(float(inv[4]) - float(inv[5]))}</b></p>
    <h3>Payments</h3><table width='100%' cellspacing='0' cellpadding='5' border='1'>{prow}</table>
    <p>{inv[7] or ''}</p><p><i>Thank you for choosing {Settings.get('hospital_name')}.</i></p>"""


class BillingPage(QWidget):
    def __init__(self):
        super().__init__()
        self.write = access("Billing") == "rw"
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 8, 4, 4)
        lay.setSpacing(12)
        tb = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search invoices...")
        self.search.setFixedWidth(280)
        self.search.textChanged.connect(self.filter)
        self.status = QComboBox()
        self.status.addItems(["All", "Unpaid", "Partial", "Paid"])
        self.status.currentIndexChanged.connect(self.refresh)
        tb.addWidget(self.search)
        tb.addWidget(self.status)
        tb.addStretch()
        if self.write:
            tb.addWidget(btn("+ New Invoice", "primary", self.new_invoice))
            tb.addWidget(btn("Record Payment", "success", self.add_payment))
            tb.addWidget(btn("Delete", "danger", self.delete_invoice))
        tb.addWidget(btn("Export PDF", "ghost", self.export_pdf))
        tb.addWidget(btn("Export CSV", "ghost", lambda: export_csv(self, self.inv, "invoices.csv")))
        lay.addLayout(tb)
        split = QSplitter(Qt.Orientation.Vertical)
        lay.addWidget(split)
        self.inv = make_table(["Invoice", "Date", "Patient", "Total", "Paid", "Balance", "Status"])
        self.inv.itemSelectionChanged.connect(self.load_details)
        split.addWidget(self.inv)
        bottom = QWidget()
        bl = QHBoxLayout(bottom)
        bl.setContentsMargins(0, 0, 0, 0)
        gi, gp = QGroupBox("Invoice items"), QGroupBox("Payments")
        self.items = make_table(["Description", "Qty", "Unit price", "Amount"])
        self.pays = make_table(["Date", "Method", "Reference", "Amount"])
        vi, vp = QVBoxLayout(gi), QVBoxLayout(gp)
        vi.addWidget(self.items)
        if self.write:
            r = QHBoxLayout()
            r.addWidget(btn("+ Add Item", "ghost", self.add_item))
            r.addWidget(btn("Remove Item", "ghost", self.remove_item))
            r.addStretch()
            vi.addLayout(r)
        vp.addWidget(self.pays)
        self.summary = QLabel("")
        self.summary.setObjectName("Muted")
        vp.addWidget(self.summary)
        bl.addWidget(gi, 3)
        bl.addWidget(gp, 2)
        split.addWidget(bottom)
        split.setSizes([300, 300])

    def cur(self):
        return table_id(self.inv)

    def filter(self):
        t = self.search.text().lower()
        for r in range(self.inv.rowCount()):
            self.inv.setRowHidden(r, bool(t) and not any(t in self.inv.item(r, c).text().lower() for c in range(self.inv.columnCount())))

    def refresh(self):
        keep = self.cur()
        sql = ("SELECT i.id,'INV-'||LPAD(i.id::text,5,'0'),i.invoice_date,p.name,i.total,i.paid,i.total-i.paid,i.status "
               "FROM invoices i JOIN patients p ON p.id=i.patient_id")
        st, params = self.status.currentText(), None
        if st != "All":
            sql += " WHERE i.status=%s"
            params = (st,)
        fill_table(self.inv, Database.query(sql + " ORDER BY i.id DESC", params), True)
        self.filter()
        for r in range(self.inv.rowCount()):
            if self.inv.item(r, 0).data(Qt.ItemDataRole.UserRole) == keep:
                self.inv.selectRow(r)
                break
        self.load_details()

    def load_details(self):
        iid = self.cur()
        if iid is None:
            self.items.setRowCount(0)
            self.pays.setRowCount(0)
            self.summary.setText("")
            return
        fill_table(self.items, Database.query("SELECT id,description,quantity,unit_price,quantity*unit_price FROM invoice_items WHERE invoice_id=%s ORDER BY id", (iid,)), True)
        fill_table(self.pays, Database.query("SELECT id,paid_at,method,reference,amount FROM payments WHERE invoice_id=%s ORDER BY id", (iid,)), True)
        t = Database.query("SELECT total,paid FROM invoices WHERE id=%s", (iid,))
        if t:
            self.summary.setText(f"Total {money(t[0][0])}   |   Paid {money(t[0][1])}   |   Balance {money(float(t[0][0]) - float(t[0][1]))}")

    def guard(self, fn):
        try:
            fn()
        except ValueError as e:
            warn(self, str(e))
        except Exception as e:
            error(self, f"Operation failed:\n{e}")

    def need(self):
        iid = self.cur()
        if iid is None:
            info(self, "Select an invoice first.")
        return iid

    def new_invoice(self):
        d = FormDialog(self, "New Invoice", [Field("patient_id", "Patient", "lookup", lookup=LK_PATIENT, required=True), Field("notes", "Notes", "area")])
        if d.exec() == QDialog.DialogCode.Accepted:
            v = d.values()
            self.guard(lambda: Database.query("INSERT INTO invoices(patient_id,notes) VALUES(%s,%s)", (v["patient_id"], v["notes"])))
            self.refresh()
            self.inv.selectRow(0)

    def add_item(self):
        iid = self.need()
        if iid is None:
            return
        d = FormDialog(self, "Add Item", [Field("description", "Description", required=True), Field("quantity", "Quantity", "int", default=1),
                                          Field("unit_price", "Unit price", "float")])
        if d.exec() == QDialog.DialogCode.Accepted:
            v = d.values()

            def go():
                if v["quantity"] < 1:
                    raise ValueError("Quantity must be at least 1.")
                Database.query("INSERT INTO invoice_items(invoice_id,description,quantity,unit_price) VALUES(%s,%s,%s,%s)",
                               (iid, v["description"], v["quantity"], v["unit_price"]))
                recalc_invoice(iid)
            self.guard(go)
            self.refresh()

    def remove_item(self):
        iid, itid = self.need(), table_id(self.items)
        if iid is None:
            return
        if itid is None:
            info(self, "Select an item to remove.")
            return
        self.guard(lambda: (Database.query("DELETE FROM invoice_items WHERE id=%s", (itid,)), recalc_invoice(iid)))
        self.refresh()

    def add_payment(self):
        iid = self.need()
        if iid is None:
            return
        tot, paid = Database.query("SELECT total,paid FROM invoices WHERE id=%s", (iid,))[0]
        bal = float(tot) - float(paid)
        if bal <= 0.004:
            info(self, "This invoice has no outstanding balance.")
            return
        d = FormDialog(self, f"Record Payment (balance {money(bal)})",
                       [Field("amount", "Amount", "float", required=True),
                        Field("method", "Method", "combo", ["Cash", "Card", "Insurance", "Bank Transfer", "Mobile Money"]),
                        Field("reference", "Reference")], {"amount": bal})
        if d.exec() == QDialog.DialogCode.Accepted:
            v = d.values()

            def go():
                if v["amount"] <= 0 or v["amount"] > bal + 0.005:
                    raise ValueError("Amount must be greater than 0 and not exceed the balance.")
                Database.query("INSERT INTO payments(invoice_id,amount,method,reference,received_by) VALUES(%s,%s,%s,%s,%s)",
                               (iid, v["amount"], v["method"], v["reference"], Session.name))
                recalc_invoice(iid)
            self.guard(go)
            self.refresh()

    def delete_invoice(self):
        iid = self.need()
        if iid is not None and confirm(self, "Delete this invoice with its items and payments?"):
            self.guard(lambda: Database.query("DELETE FROM invoices WHERE id=%s", (iid,)))
            self.refresh()

    def export_pdf(self):
        iid = self.need()
        if iid is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save invoice", f"invoice_{iid:05d}.pdf", "PDF (*.pdf)")
        if not path:
            return
        doc = QTextDocument()
        doc.setHtml(invoice_html(iid))
        w = QPdfWriter(path)
        w.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        doc.print(w)
        info(self, f"Invoice saved to:\n{path}")


# ============================================================ WARDS & BEDS
class WardsListPage(CrudPage):
    def __init__(self):
        fields = [Field("name", "Ward name", required=True),
                  Field("ward_type", "Type", "combo", ["General", "ICU", "Maternity", "Pediatric", "Surgical", "Emergency", "Private"]),
                  Field("floor", "Floor"), Field("daily_rate", "Daily rate", "float")]
        sql = ("SELECT w.id,w.name,w.ward_type,w.floor,w.daily_rate,(SELECT COUNT(*) FROM beds b WHERE b.ward_id=w.id),"
               "(SELECT COUNT(*) FROM beds b WHERE b.ward_id=w.id AND b.status='Occupied') FROM wards w ORDER BY w.name")
        super().__init__("Ward", "Wards & Beds", "wards", fields, sql, ["Ward", "Type", "Floor", "Daily rate", "Beds", "Occupied"])


class BedsPage(CrudPage):
    def __init__(self):
        fields = [Field("ward_id", "Ward", "lookup", lookup=LK_WARD, required=True), Field("bed_no", "Bed number", required=True),
                  Field("status", "Status", "combo", ["Available", "Maintenance", "Occupied"])]
        sql = ("SELECT b.id,w.name,b.bed_no,b.status,COALESCE(p.name,''),b.admitted_at,"
               "CASE WHEN b.admitted_at IS NULL THEN NULL ELSE GREATEST(1,CEIL(EXTRACT(EPOCH FROM now()-b.admitted_at)/86400))::int END "
               "FROM beds b JOIN wards w ON w.id=b.ward_id LEFT JOIN patients p ON p.id=b.patient_id ORDER BY w.name,b.bed_no")
        super().__init__("Bed", "Wards & Beds", "beds", fields, sql, ["Ward", "Bed", "Status", "Patient", "Admitted", "Days"])
        self.add_action("Admit Patient", self.admit, "success")
        self.add_action("Discharge", self.discharge, "ghost")

    def prepare(self, v, rid):
        old = Database.scalar("SELECT status FROM beds WHERE id=%s", (rid,)) if rid else None
        if (old == "Occupied") != (v["status"] == "Occupied"):
            raise ValueError("Use 'Admit Patient' / 'Discharge' to change a bed's occupied state.")
        return v

    def can_delete(self, rid):
        if Database.scalar("SELECT status FROM beds WHERE id=%s", (rid,)) == "Occupied":
            raise ValueError("Discharge the patient before deleting this bed.")

    def admit(self, rid):
        b = Database.query("SELECT status FROM beds WHERE id=%s", (rid,))[0]
        if b[0] != "Available":
            raise ValueError(f"Bed is {b[0].lower()} and cannot receive a patient.")
        d = FormDialog(self, "Admit patient", [Field("patient_id", "Patient", "lookup", lookup=LK_PATIENT, required=True),
                                               Field("reason", "Reason for admission", "area")])
        if d.exec() != QDialog.DialogCode.Accepted:
            return
        v = d.values()
        if Database.scalar("SELECT COUNT(*) FROM beds WHERE patient_id=%s", (v["patient_id"],)):
            raise ValueError("This patient is already admitted to another bed.")
        Database.run([("UPDATE beds SET status='Occupied',patient_id=%s,admitted_at=NOW() WHERE id=%s", (v["patient_id"], rid)),
                      ("INSERT INTO admissions(patient_id,bed_id,admitted_at,reason) VALUES(%s,%s,NOW(),%s)", (v["patient_id"], rid, v["reason"]))])

    def discharge(self, rid):
        b = Database.query("SELECT b.status,b.patient_id,b.admitted_at,b.bed_no,w.name,w.daily_rate FROM beds b JOIN wards w ON w.id=b.ward_id WHERE b.id=%s", (rid,))[0]
        if b[0] != "Occupied":
            raise ValueError("This bed is not occupied.")
        days = max(1, math.ceil((dt.datetime.now() - b[2]).total_seconds() / 86400))
        charge = days * float(b[5])
        if not confirm(self, f"Discharge patient after {days} day(s)?\nWard charge {money(charge)} will be added to their invoice."):
            return
        Database.run([("UPDATE beds SET status='Available',patient_id=NULL,admitted_at=NULL WHERE id=%s", (rid,)),
                      ("UPDATE admissions SET discharged_at=NOW(),charge=%s WHERE bed_id=%s AND discharged_at IS NULL", (charge, rid))])
        add_charge(b[1], f"Ward stay: {b[4]} bed {b[3]} ({days} day(s))", days, b[5])


class WardsPage(TabsPage):
    def __init__(self):
        super().__init__([("Beds", BedsPage()), ("Wards", WardsListPage())])


# ============================================================ REPORTS
class ReportsPage(QWidget):
    REPORTS = {
        "Revenue by day": ("SELECT paid_at::date,COUNT(*),SUM(amount) FROM payments WHERE paid_at::date BETWEEN %(a)s AND %(b)s GROUP BY 1 ORDER BY 1",
                           ["Date", "Payments", "Total"]),
        "Payments by method": ("SELECT method,COUNT(*),SUM(amount) FROM payments WHERE paid_at::date BETWEEN %(a)s AND %(b)s GROUP BY 1 ORDER BY 3 DESC",
                               ["Method", "Payments", "Total"]),
        "Appointments by doctor": ("SELECT d.name,d.specialty,COUNT(*),COUNT(*) FILTER (WHERE a.status='Completed'),COUNT(*) FILTER (WHERE a.status='Cancelled') "
                                   "FROM appointments a JOIN doctors d ON d.id=a.doctor_id WHERE a.appt_time::date BETWEEN %(a)s AND %(b)s GROUP BY 1,2 ORDER BY 3 DESC",
                                   ["Doctor", "Specialty", "Total", "Completed", "Cancelled"]),
        "Consultation income by doctor": ("SELECT d.name,COUNT(*),SUM(c.fee) FROM consultations c JOIN doctors d ON d.id=c.doctor_id "
                                          "WHERE c.consult_time::date BETWEEN %(a)s AND %(b)s GROUP BY 1 ORDER BY 3 DESC", ["Doctor", "Consultations", "Fees"]),
        "New patients by gender": ("SELECT COALESCE(gender,'Unknown'),COUNT(*) FROM patients WHERE created_at::date BETWEEN %(a)s AND %(b)s GROUP BY 1 ORDER BY 2 DESC",
                                   ["Gender", "Patients"]),
        "Top prescribed medicines": ("SELECT m.name,SUM(x.quantity),COUNT(*) FROM prescriptions x JOIN medicines m ON m.id=x.medicine_id "
                                     "WHERE x.presc_date BETWEEN %(a)s AND %(b)s GROUP BY 1 ORDER BY 2 DESC LIMIT 25", ["Medicine", "Units", "Prescriptions"]),
        "Lab tests performed": ("SELECT t.name,COUNT(*),SUM(t.price) FROM lab_orders o JOIN lab_tests t ON t.id=o.test_id "
                                "WHERE o.order_time::date BETWEEN %(a)s AND %(b)s GROUP BY 1 ORDER BY 2 DESC", ["Test", "Orders", "Value"]),
        "Outstanding invoices": ("SELECT 'INV-'||LPAD(i.id::text,5,'0'),p.name,i.invoice_date::date,i.total,i.paid,i.total-i.paid FROM invoices i "
                                 "JOIN patients p ON p.id=i.patient_id WHERE i.status<>'Paid' AND i.total>0 ORDER BY 6 DESC",
                                 ["Invoice", "Patient", "Date", "Total", "Paid", "Balance"]),
        "Low stock & expiring medicines": ("SELECT name,stock,reorder_level,expiry FROM medicines WHERE stock<=reorder_level OR expiry<CURRENT_DATE+90 ORDER BY stock",
                                           ["Medicine", "Stock", "Reorder level", "Expiry"]),
        "Bed occupancy by ward": ("SELECT w.name,COUNT(b.id),COUNT(*) FILTER (WHERE b.status='Occupied'),"
                                  "ROUND(100.0*COUNT(*) FILTER (WHERE b.status='Occupied')/NULLIF(COUNT(b.id),0),1) FROM wards w LEFT JOIN beds b ON b.ward_id=w.id GROUP BY 1 ORDER BY 1",
                                  ["Ward", "Beds", "Occupied", "Occupancy %"]),
        "Admissions": ("SELECT a.admitted_at,p.name,a.discharged_at,a.charge,a.reason FROM admissions a JOIN patients p ON p.id=a.patient_id "
                       "WHERE a.admitted_at::date BETWEEN %(a)s AND %(b)s ORDER BY 1 DESC", ["Admitted", "Patient", "Discharged", "Charge", "Reason"]),
    }

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 8, 4, 4)
        lay.setSpacing(12)
        tb = QHBoxLayout()
        self.combo = QComboBox()
        self.combo.addItems(self.REPORTS)
        self.combo.setMinimumWidth(280)
        self.d1 = QDateEdit(QDate.currentDate().addDays(-30))
        self.d2 = QDateEdit(QDate.currentDate())
        for d in (self.d1, self.d2):
            d.setCalendarPopup(True)
            d.setDisplayFormat("yyyy-MM-dd")
        tb.addWidget(self.combo)
        tb.addWidget(QLabel("From"))
        tb.addWidget(self.d1)
        tb.addWidget(QLabel("To"))
        tb.addWidget(self.d2)
        tb.addWidget(btn("Run Report", "primary", self.run))
        tb.addStretch()
        tb.addWidget(btn("Export CSV", "ghost", lambda: export_csv(self, self.tbl, "report.csv")))
        lay.addLayout(tb)
        self.tbl = make_table(["-"])
        lay.addWidget(self.tbl)
        self.lbl = QLabel("")
        self.lbl.setObjectName("Muted")
        lay.addWidget(self.lbl)

    def refresh(self):
        self.run()

    def run(self):
        sql, headers = self.REPORTS[self.combo.currentText()]
        try:
            rows = Database.query(sql, {"a": self.d1.date().toPyDate(), "b": self.d2.date().toPyDate()})
        except Exception as e:
            error(self, f"Report failed:\n{e}")
            return
        self.tbl.setColumnCount(len(headers))
        self.tbl.setHorizontalHeaderLabels(headers)
        fill_table(self.tbl, rows)
        self.lbl.setText(f"{len(rows)} row(s). Period: {self.d1.date().toString('yyyy-MM-dd')} to {self.d2.date().toString('yyyy-MM-dd')} (where applicable)")


# ============================================================ STAFF
class StaffPage(CrudPage):
    def __init__(self):
        fields = [Field("username", "Username", required=True), Field("full_name", "Full name", required=True),
                  Field("role", "Role", "combo", ROLES), Field("active", "Active", "bool"),
                  Field("password", "Password", "password", virtual=True, placeholder="leave blank to keep current (min 6 chars)")]
        super().__init__("User", "Staff", "users", fields,
                         "SELECT id,username,full_name,role,active,last_login FROM users ORDER BY username",
                         ["Username", "Full name", "Role", "Active", "Last login"])

    def prepare(self, v, rid):
        pw = v.pop("password")
        v["username"] = v["username"].lower()
        if rid is None and not pw:
            raise ValueError("A password is required for new users.")
        if pw:
            if len(pw) < 6:
                raise ValueError("Password must be at least 6 characters.")
            v["password_hash"] = hash_password(pw)
        if rid == Session.uid and (not v["active"] or v["role"] != "admin"):
            raise ValueError("You cannot deactivate or demote your own account.")
        return v

    def can_delete(self, rid):
        if rid == Session.uid:
            raise ValueError("You cannot delete your own account.")


# ============================================================ SETTINGS
class DBConfigDialog(QDialog):
    def __init__(self, parent=None, message=""):
        super().__init__(parent)
        self.setWindowTitle("PostgreSQL connection")
        self.setMinimumWidth(440)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.addWidget(page_header("Database settings"))
        if message:
            m = QLabel(message)
            m.setObjectName("Error")
            m.setWordWrap(True)
            lay.addWidget(m)
        form = QFormLayout()
        self.e = {}
        for k, lab in (("host", "Host"), ("port", "Port"), ("dbname", "Database"), ("user", "User"), ("password", "Password")):
            w = QLineEdit(str(Database.cfg.get(k, "")))
            if k == "password":
                w.setEchoMode(QLineEdit.EchoMode.Password)
            self.e[k] = w
            form.addRow(lab, w)
        lay.addLayout(form)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(btn("Test", "ghost", self.test))
        row.addWidget(btn("Cancel", "ghost", self.reject))
        row.addWidget(btn("Save & Connect", "primary", self.save))
        lay.addLayout(row)

    def cfg(self):
        c = {k: w.text().strip() for k, w in self.e.items()}
        c["port"] = int(c["port"] or 5432)
        return c

    def test(self):
        try:
            psycopg2.connect(connect_timeout=5, **self.cfg()).close()
            info(self, "Connection successful.")
        except Exception as e:
            error(self, f"Connection failed:\n{e}")

    def save(self):
        try:
            Database.save_cfg(self.cfg())
            if Database.conn:
                Database.conn.close()
            Database.conn = None
            Database.connect()
            Database.init_schema()
            self.accept()
        except Exception as e:
            error(self, f"Could not connect:\n{e}")


class SettingsPage(QWidget):
    def __init__(self, on_change=None):
        super().__init__()
        self.on_change = on_change
        is_admin = Session.role == "admin"
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        outer.addWidget(sc)
        body = QWidget()
        sc.setWidget(body)
        grid = QGridLayout(body)
        grid.setContentsMargins(4, 8, 12, 8)
        grid.setSpacing(16)
        grid.setAlignment(Qt.AlignmentFlag.AlignTop)

        g1 = QGroupBox("Hospital profile")
        f1 = QFormLayout(g1)
        self.fields = {}
        for k, lab in (("hospital_name", "Hospital name"), ("address", "Address"), ("phone", "Phone"), ("currency", "Currency symbol"),
                       ("tax_rate", "Tax rate (%)"), ("slot_minutes", "Appointment slot (min)")):
            w = QLineEdit(Settings.get(k))
            self.fields[k] = w
            f1.addRow(lab, w)
        b1 = btn("Save profile", "primary", self.save_profile)
        f1.addRow(b1)
        g1.setEnabled(is_admin)

        g2 = QGroupBox("Appearance")
        f2 = QFormLayout(g2)
        self.theme = QComboBox()
        self.theme.addItems(["light", "dark"])
        self.theme.setCurrentText(Settings.get("theme"))
        f2.addRow("Theme", self.theme)
        f2.addRow(btn("Apply theme", "primary", self.save_theme))

        g3 = QGroupBox(f"My account  ({Session.username} - {Session.role})")
        f3 = QFormLayout(g3)
        self.p_old, self.p_new, self.p_new2 = QLineEdit(), QLineEdit(), QLineEdit()
        for w in (self.p_old, self.p_new, self.p_new2):
            w.setEchoMode(QLineEdit.EchoMode.Password)
        f3.addRow("Current password", self.p_old)
        f3.addRow("New password", self.p_new)
        f3.addRow("Confirm new", self.p_new2)
        f3.addRow(btn("Change password", "primary", self.change_pw))

        g4 = QGroupBox("Database")
        f4 = QVBoxLayout(g4)
        c = Database.cfg
        lab = QLabel(f"{c['user']}@{c['host']}:{c['port']}/{c['dbname']}")
        lab.setObjectName("Muted")
        f4.addWidget(lab)
        f4.addWidget(btn("Change connection...", "ghost", lambda: DBConfigDialog(self).exec()))
        g4.setEnabled(is_admin)
        grid.addWidget(g1, 0, 0)
        grid.addWidget(g2, 0, 1)
        grid.addWidget(g3, 1, 0)
        grid.addWidget(g4, 1, 1)

    def refresh(self):
        pass

    def save_profile(self):
        try:
            float(self.fields["tax_rate"].text() or 0)
            int(self.fields["slot_minutes"].text() or 30)
        except ValueError:
            warn(self, "Tax rate and appointment slot must be numbers.")
            return
        for k, w in self.fields.items():
            Settings.set(k, w.text().strip())
        if self.on_change:
            self.on_change()
        info(self, "Settings saved.")

    def save_theme(self):
        Settings.set("theme", self.theme.currentText())
        apply_theme()

    def change_pw(self):
        row = Database.query("SELECT password_hash FROM users WHERE id=%s", (Session.uid,))[0]
        if not verify_password(self.p_old.text(), row[0]):
            warn(self, "Current password is incorrect.")
        elif len(self.p_new.text()) < 6:
            warn(self, "New password must be at least 6 characters.")
        elif self.p_new.text() != self.p_new2.text():
            warn(self, "New passwords do not match.")
        else:
            Database.query("UPDATE users SET password_hash=%s WHERE id=%s", (hash_password(self.p_new.text()), Session.uid))
            for w in (self.p_old, self.p_new, self.p_new2):
                w.clear()
            info(self, "Password changed.")


# ============================================================ LOGIN + MAIN WINDOW
class LoginHero(QFrame):
    """Left side of the sign-in page: brand gradient with a slow ECG trace sweeping across."""

    CYCLE = 240
    BEAT = [(0, 0), (70, 0), (82, -10), (94, 0), (116, 0), (126, 14), (138, -64), (152, 40),
            (162, 0), (190, 0), (204, -14), (220, 0), (240, 0)]

    def __init__(self):
        super().__init__()
        self.setObjectName("LoginLeft")
        self.phase = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)

    def showEvent(self, e):
        self.timer.start(40)
        super().showEvent(e)

    def hideEvent(self, e):
        self.timer.stop()
        super().hideEvent(e)

    def _tick(self):
        self.phase += 7
        self.update()

    def _path(self, w, base):
        path = QPainterPath()
        path.moveTo(0, base)
        for c in range(int(w // self.CYCLE) + 2):
            for dx, dy in self.BEAT:
                path.lineTo(c * self.CYCLE + dx, base + dy)
        return path

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        g = QLinearGradient(0, 0, w, h)
        g.setColorAt(0, QColor("#08202b"))
        g.setColorAt(0.55, QColor("#0b4a4f"))
        g.setColorAt(1, QColor("#0f766e"))
        p.fillRect(self.rect(), g)
        # soft concentric rings in the top-right corner
        p.setBrush(Qt.BrushStyle.NoBrush)
        for i, r in enumerate(range(140, 620, 90)):
            p.setPen(QPen(QColor(255, 255, 255, 22 - i * 3), 1.5))
            p.drawEllipse(QPointF(w * 0.98, h * 0.02), r, r)
        # ECG trace: faint full line + bright sweeping segment
        path = self._path(w, h * 0.84)
        pen = QPen(QColor(94, 234, 212, 55), 2.5)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawPath(path)
        head = self.phase % (w + 320)
        tail = 300
        sweep = QLinearGradient(head - tail, 0, head, 0)
        sweep.setColorAt(0, QColor(153, 246, 228, 0))
        sweep.setColorAt(1, QColor(153, 246, 228, 235))
        pen2 = QPen(QBrush(sweep), 3.5)
        pen2.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        pen2.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen2)
        p.setClipRect(QRectF(head - tail, 0, tail + 4, h))
        p.drawPath(path)


class LoginWindow(QWidget):
    logged_in = pyqtSignal()
    MAX_TRIES, LOCK_SECONDS = 5, 30

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Welcome to MediCore - Sign in")
        self.resize(1040, 660)
        self.setMinimumSize(880, 600)
        self.fails, self.lock_left = 0, 0
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_hero(), 11)
        root.addWidget(self._build_form(), 10)
        self.lock_timer = QTimer(self)
        self.lock_timer.timeout.connect(self._tick_lock)
        self.move(self.screen().availableGeometry().center() - self.rect().center())
        (self.pw if self.user.text() else self.user).setFocus()

    # ---------------------------------------------------------------- layout
    def _build_hero(self):
        hero = LoginHero()
        lay = QVBoxLayout(hero)
        lay.setContentsMargins(56, 48, 56, 36)
        lay.setSpacing(0)
        brand = QHBoxLayout()
        brand.setSpacing(12)
        brand.addWidget(LogoMark(44, QColor(255, 255, 255, 36), "#ffffff"))
        bn = QLabel("MediCore")
        bn.setObjectName("HeroBrand")
        brand.addWidget(bn)
        brand.addStretch()
        lay.addLayout(brand)
        lay.addStretch(2)
        title = QLabel("Every patient, every department, one place.")
        title.setObjectName("HeroTitle")
        title.setWordWrap(True)
        text = QLabel("Secure hospital management for clinical staff, pharmacy, laboratory and finance teams.")
        text.setObjectName("HeroText")
        text.setWordWrap(True)
        lay.addWidget(title)
        lay.addSpacing(12)
        lay.addWidget(text)
        lay.addSpacing(22)
        for f in ("Patient records and medical history", "Appointments and consultations",
                  "Pharmacy, laboratory and ward management", "Billing, payments and reports"):
            lab = QLabel(f"<span style='color:#5eead4;font-weight:800'>✓</span>&nbsp;&nbsp;{f}")
            lab.setObjectName("HeroFeature")
            lay.addWidget(lab)
            lay.addSpacing(8)
        lay.addStretch(3)
        foot = QLabel(f"© {dt.date.today().year} MediCore HMS. Version {APP_VERSION}")
        foot.setObjectName("HeroFoot")
        lay.addWidget(foot)
        return hero

    def _build_form(self):
        right = QFrame()
        right.setObjectName("LoginRight")
        outer = QHBoxLayout(right)
        outer.setContentsMargins(24, 24, 24, 24)
        card = QWidget()
        card.setMinimumWidth(320)
        card.setMaximumWidth(400)
        outer.addStretch(1)
        outer.addWidget(card, 100)
        outer.addStretch(1)
        cl = QVBoxLayout(card)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        cl.addStretch(1)

        cl.addWidget(LogoMark(48, "#0f766e"), 0, Qt.AlignmentFlag.AlignLeft)
        cl.addSpacing(18)
        title = QLabel("Welcome to MediCore")
        title.setObjectName("LoginTitle")
        sub = QLabel(f"Sign in to {Settings.get('hospital_name')} to continue.")
        sub.setObjectName("LoginSub")
        sub.setWordWrap(True)
        cl.addWidget(title)
        cl.addSpacing(4)
        cl.addWidget(sub)
        cl.addSpacing(26)

        # username
        ul = QLabel("Username")
        ul.setObjectName("FieldLabel")
        self.user = QLineEdit(Prefs.get("remember_user"))
        self.user.setPlaceholderText("Enter your username")
        self.user.addAction(emoji_icon("👤"), QLineEdit.ActionPosition.LeadingPosition)
        self.user.setClearButtonEnabled(True)
        cl.addWidget(ul)
        cl.addSpacing(6)
        cl.addWidget(self.user)
        cl.addSpacing(14)

        # password
        pr = QHBoxLayout()
        pl = QLabel("Password")
        pl.setObjectName("FieldLabel")
        pr.addWidget(pl)
        pr.addStretch()
        pr.addWidget(btn("Forgot password?", "link", self.forgot))
        self.pw = QLineEdit()
        self.pw.setPlaceholderText("Enter your password")
        self.pw.setEchoMode(QLineEdit.EchoMode.Password)
        self.pw.addAction(emoji_icon("🔒"), QLineEdit.ActionPosition.LeadingPosition)
        self.eye = self.pw.addAction(emoji_icon("👁"), QLineEdit.ActionPosition.TrailingPosition)
        self.eye.setToolTip("Show or hide password")
        self.eye.triggered.connect(self.toggle_pw)
        self.pw.installEventFilter(self)
        self.pw.returnPressed.connect(self.login)
        self.user.returnPressed.connect(self.pw.setFocus)
        cl.addLayout(pr)
        cl.addSpacing(6)
        cl.addWidget(self.pw)
        self.caps = QLabel("⚠  Caps Lock is on")
        self.caps.setObjectName("Warn")
        self.caps.setVisible(False)
        cl.addSpacing(4)
        cl.addWidget(self.caps)
        cl.addSpacing(10)

        self.remember = QCheckBox("Remember my username")
        self.remember.setChecked(bool(self.user.text()))
        cl.addWidget(self.remember)
        cl.addSpacing(10)

        self.err = QLabel("")
        self.err.setObjectName("Error")
        self.err.setWordWrap(True)
        cl.addWidget(self.err)
        cl.addSpacing(6)
        self.signin = btn("Sign in", "primary", self.login)
        self.signin.setMinimumHeight(44)
        cl.addWidget(self.signin)

        if self._default_admin_active():
            cl.addSpacing(18)
            note = QFrame()
            note.setObjectName("Notice")
            nl = QVBoxLayout(note)
            nl.setContentsMargins(12, 10, 12, 10)
            nt = QLabel("First time here? Sign in with admin / admin123, then change the password in Settings.")
            nt.setWordWrap(True)
            nl.addWidget(nt)
            cl.addWidget(note)

        cl.addStretch(1)
        cl.addSpacing(10)
        status = QHBoxLayout()
        ok = Database.conn is not None and not Database.conn.closed
        dot = QLabel(f"●  Connected to {Database.cfg.get('dbname', '')}" if ok else "●  Database not connected")
        dot.setObjectName("StatusOk" if ok else "StatusBad")
        status.addWidget(dot)
        status.addStretch()
        status.addWidget(btn("Database settings", "link", self.open_db_settings))
        cl.addLayout(status)
        cl.addSpacing(4)
        help_ = QLabel("Need access? Ask your hospital administrator to create an account for you.")
        help_.setObjectName("Muted")
        help_.setWordWrap(True)
        cl.addWidget(help_)
        return right

    # ---------------------------------------------------------------- behaviour
    def _default_admin_active(self):
        try:
            rows = Database.query("SELECT password_hash FROM users WHERE username='admin' AND active")
            return bool(rows) and verify_password("admin123", rows[0][0])
        except Exception:
            return False

    def eventFilter(self, obj, ev):
        if obj is self.pw:
            if ev.type() == QEvent.Type.KeyPress:
                t = ev.text()
                if len(t) == 1 and t.isalpha():
                    shift = bool(ev.modifiers() & Qt.KeyboardModifier.ShiftModifier)
                    self.caps.setVisible((t.isupper() and not shift) or (t.islower() and shift))
            elif ev.type() == QEvent.Type.FocusOut:
                self.caps.setVisible(False)
        return super().eventFilter(obj, ev)

    def toggle_pw(self):
        hidden = self.pw.echoMode() == QLineEdit.EchoMode.Password
        self.pw.setEchoMode(QLineEdit.EchoMode.Normal if hidden else QLineEdit.EchoMode.Password)

    def forgot(self):
        info(self, "Passwords are reset by an administrator.\n\nContact your hospital administrator and ask them "
                   "to reset your password. You can change it yourself afterwards in Settings.", "Forgot password")

    def open_db_settings(self):
        DBConfigDialog(self).exec()

    def _tick_lock(self):
        self.lock_left -= 1
        if self.lock_left <= 0:
            self.lock_timer.stop()
            self.fails = 0
            self.signin.setEnabled(True)
            self.err.setText("")
        else:
            self.err.setText(f"Too many failed attempts. Try again in {self.lock_left} seconds.")

    def _fail(self, msg):
        self.fails += 1
        left = self.MAX_TRIES - self.fails
        if left <= 0:
            self.lock_left = self.LOCK_SECONDS
            self.signin.setEnabled(False)
            self.err.setText(f"Too many failed attempts. Try again in {self.lock_left} seconds.")
            self.lock_timer.start(1000)
        else:
            self.err.setText(f"{msg} {left} attempt{'s' if left != 1 else ''} left.")
        self.pw.selectAll()
        self.pw.setFocus()

    def login(self):
        if self.lock_left > 0:
            return
        u, p = self.user.text().strip().lower(), self.pw.text()
        if not u or not p:
            self.err.setText("Enter your username and password.")
            (self.user if not u else self.pw).setFocus()
            return
        self.signin.setEnabled(False)
        self.signin.setText("Signing in...")
        QApplication.processEvents()
        try:
            rows = Database.query("SELECT id,password_hash,full_name,role,active FROM users WHERE username=%s", (u,))
        except Exception as e:
            self.signin.setEnabled(True)
            self.signin.setText("Sign in")
            self.err.setText(f"Database error: {e}")
            return
        ok = bool(rows) and verify_password(p, rows[0][1])
        self.signin.setEnabled(True)
        self.signin.setText("Sign in")
        if not ok:
            self._fail("Invalid username or password.")
            return
        if not rows[0][4]:
            self.err.setText("This account is disabled. Contact your administrator.")
            return
        Session.uid, Session.username, Session.name, Session.role = rows[0][0], u, rows[0][2], rows[0][3]
        Database.query("UPDATE users SET last_login=NOW() WHERE id=%s", (Session.uid,))
        Prefs.set("remember_user", u if self.remember.isChecked() else "")
        self.fails = 0
        self.pw.clear()
        self.err.setText("")
        self.logged_in.emit()


class MainWindow(QMainWindow):
    SECTIONS = [("Overview", ["Dashboard"]),
                ("Patient care", ["Patients", "Doctors", "Appointments", "Medical Records", "Consultations", "Prescriptions"]),
                ("Departments", ["Laboratory", "Pharmacy", "Wards & Beds"]),
                ("Finance", ["Billing", "Reports"]),
                ("Administration", ["Staff", "Settings"])]

    def __init__(self, on_logout):
        super().__init__()
        self.on_logout = on_logout
        self.resize(1420, 860)
        self.setMinimumSize(1100, 650)
        self.factories = {
            "Dashboard": ("🏠", DashboardPage), "Patients": ("🧑", PatientsPage), "Doctors": ("🩺", DoctorsPage),
            "Appointments": ("📅", AppointmentsPage), "Medical Records": ("📋", RecordsPage),
            "Consultations": ("💬", ConsultationsPage), "Prescriptions": ("💊", PrescriptionsPage),
            "Laboratory": ("🧪", LaboratoryPage), "Pharmacy": ("🏪", PharmacyPage), "Billing": ("💳", BillingPage),
            "Wards & Beds": ("🛏", WardsPage), "Reports": ("📊", ReportsPage), "Staff": ("👥", StaffPage),
            "Settings": ("⚙", lambda: SettingsPage(self.update_branding))}
        self.pages = {}
        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---------------- sidebar
        side = QFrame()
        side.setObjectName("Sidebar")
        side.setFixedWidth(248)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(14, 18, 14, 14)
        sl.setSpacing(0)
        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        brand_row.addWidget(LogoMark(38, "#0d9488"))
        bcol = QVBoxLayout()
        bcol.setSpacing(0)
        brand = QLabel("MediCore")
        brand.setObjectName("Brand")
        self.brand_sub = QLabel()
        self.brand_sub.setObjectName("BrandSub")
        self.brand_sub.setWordWrap(True)
        bcol.addWidget(brand)
        bcol.addWidget(self.brand_sub)
        brand_row.addLayout(bcol, 1)
        sl.addLayout(brand_row)
        sl.addSpacing(10)

        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.nav = {}
        host = QWidget()
        host.setObjectName("NavHost")
        nl = QVBoxLayout(host)
        nl.setContentsMargins(0, 0, 0, 0)
        nl.setSpacing(2)
        count = 0
        for section, names in self.SECTIONS:
            allowed = [n for n in names if n in self.factories and access(n)]
            if not allowed:
                continue
            if section != "Overview":
                lab = QLabel(section)
                lab.setObjectName("NavSection")
                nl.addWidget(lab)
            for name in allowed:
                b = QPushButton(f"  {self.factories[name][0]}   {name}")
                b.setObjectName("NavBtn")
                b.setCheckable(True)
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.clicked.connect(lambda _=False, n=name: self.go(n))
                self.group.addButton(b)
                nl.addWidget(b)
                self.nav[name] = b
                count += 1
                if count <= 9:
                    b.setToolTip(f"{name}  (Ctrl+{count})")
                    sc = QShortcut(QKeySequence(f"Ctrl+{count}"), self)
                    sc.activated.connect(lambda n=name: self.go(n))
        nl.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.viewport().setAutoFillBackground(False)
        scroll.setWidget(host)
        sl.addWidget(scroll, 1)
        sl.addSpacing(10)

        card = QFrame()
        card.setObjectName("UserCard")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(12, 12, 12, 12)
        cl.setSpacing(10)
        ur = QHBoxLayout()
        ur.setSpacing(10)
        initials = "".join(w[0] for w in Session.name.split()[:2]).upper() or "?"
        av = QLabel(initials)
        av.setObjectName("Avatar")
        av.setFixedSize(38, 38)
        av.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ucol = QVBoxLayout()
        ucol.setSpacing(0)
        un = QLabel(Session.name)
        un.setObjectName("UserName")
        ro = QLabel(Session.role.replace("_", " ").title())
        ro.setObjectName("UserRole")
        ucol.addWidget(un)
        ucol.addWidget(ro)
        ur.addWidget(av)
        ur.addLayout(ucol, 1)
        cl.addLayout(ur)
        so = QPushButton("Sign out")
        so.setObjectName("SignOut")
        so.setCursor(Qt.CursorShape.PointingHandCursor)
        so.clicked.connect(self.sign_out)
        cl.addWidget(so)
        sl.addWidget(card)
        root.addWidget(side)

        # ---------------- content
        content = QWidget()
        content.setObjectName("Content")
        ct = QVBoxLayout(content)
        ct.setContentsMargins(0, 0, 0, 0)
        ct.setSpacing(0)
        top = QFrame()
        top.setObjectName("TopBar")
        top.setFixedHeight(64)
        tl = QHBoxLayout(top)
        tl.setContentsMargins(24, 0, 24, 0)
        tl.setSpacing(12)
        self.title = page_header("")
        tl.addWidget(self.title)
        tl.addStretch()
        self.hospital = QLabel()
        self.hospital.setObjectName("Muted")
        tl.addWidget(self.hospital)
        self.theme_btn = btn("", "ghost", self.toggle_theme)
        tl.addWidget(self.theme_btn)
        ct.addWidget(top)
        self.stack = QStackedWidget()
        wrap = QVBoxLayout()
        wrap.setContentsMargins(24, 16, 24, 16)
        wrap.addWidget(self.stack)
        ct.addLayout(wrap)
        root.addWidget(content, 1)

        # ---------------- status bar
        sb = self.statusBar()
        sb.setSizeGripEnabled(False)
        db = Database.cfg
        dbl = QLabel(f"●  Connected to {db.get('dbname', '')} on {db.get('host', '')}")
        dbl.setObjectName("StatusOk")
        sb.addWidget(dbl)
        self.clock = QLabel()
        sb.addPermanentWidget(QLabel("F5 refresh   Ctrl+1 to Ctrl+9 jump to page"))
        sb.addPermanentWidget(self.clock)
        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self.tick)
        self.clock_timer.start(1000)
        self.tick()
        QShortcut(QKeySequence("F5"), self).activated.connect(self.refresh_current)

        self.update_branding()
        self.sync_theme_btn()
        first = next(iter(self.nav))
        self.nav[first].setChecked(True)
        self.go(first)

    def tick(self):
        self.clock.setText(dt.datetime.now().strftime("%a %d %b %Y   %H:%M:%S"))

    def sign_out(self):
        if confirm(self, "Sign out of MediCore?"):
            self.on_logout()

    def sync_theme_btn(self):
        self.theme_btn.setText("☀  Light mode" if Settings.get("theme") == "dark" else "🌙  Dark mode")

    def toggle_theme(self):
        Settings.set("theme", "light" if Settings.get("theme") == "dark" else "dark")
        apply_theme()
        self.sync_theme_btn()

    def update_branding(self):
        self.brand_sub.setText(Settings.get("hospital_name"))
        self.hospital.setText(Settings.get("hospital_name"))
        self.setWindowTitle(f"{Settings.get('hospital_name')} - MediCore HMS")

    def refresh_current(self):
        page = self.stack.currentWidget()
        if page is not None and hasattr(page, "refresh"):
            try:
                page.refresh()
            except Exception as e:
                error(self, f"Could not refresh:\n{e}")

    def go(self, name):
        if name not in self.pages:
            self.pages[name] = self.factories[name][1]()
            self.stack.addWidget(self.pages[name])
        page = self.pages[name]
        self.stack.setCurrentWidget(page)
        self.title.setText(name)
        if name in self.nav:
            self.nav[name].setChecked(True)
        self.sync_theme_btn()
        try:
            page.refresh()
        except Exception as e:
            error(self, f"Could not load {name}:\n{e}")


class AppController:
    def __init__(self):
        self.login = None
        self.main = None

    def show_login(self):
        self.login = LoginWindow()
        self.login.logged_in.connect(self.on_login)
        self.login.show()

    def on_login(self):
        old, self.main = self.login, MainWindow(self.logout)
        self.main.show()
        old.close()

    def logout(self):
        Session.clear()
        old = self.main
        self.show_login()
        old.close()
        old.deleteLater()


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setWindowIcon(QIcon(make_logo_pixmap(128)))
    Database.load_cfg()
    apply_theme()
    msg = ""
    while True:
        try:
            Database.connect()
            Database.init_schema()
            break
        except Exception as e:
            msg = f"Could not connect to PostgreSQL:\n{e}"
            if DBConfigDialog(None, msg).exec() == QDialog.DialogCode.Accepted:
                break
            sys.exit(1)
    Settings.load()
    apply_theme()
    ctrl = AppController()
    ctrl.show_login()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
