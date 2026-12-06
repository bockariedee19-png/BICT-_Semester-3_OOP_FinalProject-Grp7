# BICT-_Semester-3_OOP_FinalProject-Grp7
# 🏥 MediCore – Hospital Management System (HMS)

**MediCore** is a desktop-based Hospital Management System developed using Python, Object-Oriented Programming (OOP), PyQt6 and PostgreSQL. The system is designed to simplify hospital operations by providing an integrated platform for managing patients, doctors, appointments, medical records, laboratory services, pharmacy, billing and hospital administration.

## 📌 Project Overview

The MediCore Hospital Management System provides a centralized desktop application that helps healthcare facilities manage their daily activities efficiently.

The application features a modern graphical user interface, role-based access control, secure password hashing and automated database initialization.

## 🚀 Key Features

### 1. Dashboard
- Hospital overview and statistics.
- Quick navigation to important modules.
- Patient registration shortcuts.
- Appointment and billing shortcuts.

### 2. Patient Management
- Register new patients.
- Manage patient information.
- Store contact and emergency details.
- Record blood groups and allergies.
- View patient history.

### 3. Doctor Management
- Register and manage doctors.
- Store medical specialties.
- Manage contact information.
- Record consultation fees.
- Manage doctor availability.

### 4. Appointment Management
- Schedule patient appointments.
- Assign doctors to patients.
- Track appointment status.
- Record appointment reasons.

### 5. Medical Records
- Maintain patient medical histories.
- Record diagnoses and treatments.
- Store additional medical notes.
- Track medical record dates.

### 6. Consultation Management
- Record patient consultations.
- Document symptoms and diagnoses.
- Store consultation notes.
- Manage consultation fees.

### 7. Prescription Management
- Create prescriptions.
- Assign medicines to patients.
- Record dosage and duration.
- Manage prescription status.

### 8. Laboratory Management
- Manage laboratory tests.
- Register laboratory orders.
- Record test results.
- Track test priorities and statuses.

### 9. Pharmacy Management
- Manage medicine inventory.
- Monitor medicine stock levels.
- Track expiry dates.
- Monitor low-stock medicines.
- Manage prescriptions and dispensing status.

### 10. Billing and Payments
- Generate patient invoices.
- Manage invoice items.
- Record payments.
- Track outstanding balances.
- Monitor payment statuses.

### 11. Ward and Bed Management
- Manage hospital wards.
- Register hospital beds.
- Track bed availability.
- Manage patient admissions and discharges.
- Record ward charges.

### 12. Reports
- Access hospital reporting functionality.
- View financial and operational information.

### 13. Staff Management
- Manage hospital system users.
- Assign staff roles.
- Manage user accounts.

### 14. System Settings
- Customize hospital information.
- Configure currency.
- Adjust tax settings.
- Change application themes.
- Configure database connection settings.

## 🛠️ Technologies Used

| Technology | Purpose |
|---|---|
| Python | Main programming language |
| PyQt6 | Graphical User Interface |
| PostgreSQL | Database management |
| Psycopg2 | PostgreSQL connectivity |
| OOP | Application architecture |
| JSON | Database configuration storage |
| Hashlib | Password hashing |
| CSV | Data handling |

## 👥 User Roles

The system supports the following roles:

- Administrator
- Doctor
- Nurse
- Receptionist
- Pharmacist
- Laboratory Technician
- Accountant

Each role has different access permissions depending on its responsibilities.

## 📂 Project Structure

```text
MediCore-Hospital-Management-System/
│
├── main.py
├── hms_config.json
├── README.md
│
└── Database/
    └── PostgreSQL Database
```

**Note:** The `hms_config.json` configuration file is generated when database settings are saved. The PostgreSQL database schema is initialized automatically by the application.

## ⚙️ Installation and Setup

### Step 1: Clone the Repository

```bash
git clone https://github.com/YOUR-USERNAME/MediCore-Hospital-Management-System.git
```

### Step 2: Enter the Project Folder

```bash
cd MediCore-Hospital-Management-System
```

### Step 3: Install Dependencies

```bash
pip install PyQt6 psycopg2-binary
```

### Step 4: Install PostgreSQL

Ensure PostgreSQL is installed and running on your computer.

The default database configuration is:

```text
Host: localhost
Port: 5432
Database: hospital_db
Username: postgres
Password: postgres
```

You can change these settings through the application's database configuration window.

### Step 5: Run the Application

```bash
python main.py
```

The application initializes the database tables automatically. It also creates sample laboratory tests, wards, beds and medicines when the corresponding tables are empty.

## 🔐 Default Login Credentials

For the initial installation:

```text
Username: admin
Password: admin123
```

**Important:** Change the default administrator password after your first login. Do not use default credentials in a production environment.

## 🔒 Security Features

- Password hashing using PBKDF2-HMAC-SHA256.
- Salted password storage.
- Role-based access permissions.
- User account activation controls.
- Database transactions with rollback on errors.

## 🎯 Project Objectives

1. To computerize hospital administrative operations.
2. To improve patient information management.
3. To simplify appointment scheduling.
4. To improve medical record organization.
5. To streamline pharmacy and laboratory operations.
6. To improve billing and payment management.
7. To provide controlled access for different hospital staff members.

## 🔮 Future Improvements

- Online patient appointment booking.
- SMS and email notifications.
- Patient and doctor portals.
- Electronic prescription printing.
- Advanced analytics and reporting.
- Automated database backups.
- Cloud-based deployment.
- Integration with external healthcare systems.

## ⚠️ Disclaimer

MediCore is an academic software project and should not be used to manage real patient care without appropriate clinical validation, security testing, privacy safeguards and regulatory compliance.

## 👩‍💻 Developer

**Developed by:** Group 7 Members

**Project Name:** MediCore Hospital Management System

**Project Type:** Desktop Application

**Field:** Information and Communication Technology (ICT)

**Programming Language:** Python

---

⭐ If you find this project interesting, consider giving the repository a star on GitHub.

**MediCore – Simplifying Hospital Management Through Technology.**
