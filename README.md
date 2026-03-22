# Smart Project Change Impact Analyzer (SPCIA)
### User Authentication Module — Setup & Run Guide

---

## Project Structure

```
spcia/
├── app.py                  ← Flask backend (routes, DB logic)
├── spcia.db                ← SQLite database (auto-created on first run)
├── templates/
│   ├── base.html           ← Shared navbar, flash messages layout
│   ├── login.html          ← Login page
│   ├── register.html       ← Registration page
│   └── dashboard.html      ← Dashboard (after login)
└── static/
    └── style.css           ← Full stylesheet (dark navy theme)
```

---

## Prerequisites

- Python 3.8 or higher
- pip (Python package manager)

---

## Step-by-Step Setup

### 1. Create and navigate to project folder

```bash
mkdir spcia
cd spcia
```

### 2. Copy all provided files into the folder structure shown above

Make sure `templates/` and `static/` are subfolders inside `spcia/`.

### 3. Create a virtual environment (recommended)

```bash
python -m venv venv
```

Activate it:
- **Windows:**   `venv\Scripts\activate`
- **macOS/Linux:** `source venv/bin/activate`

### 4. Install Flask

```bash
pip install flask
```

### 5. Run the application

```bash
python app.py
```

You should see output like:
```
 * Running on http://127.0.0.1:5000
 * Debug mode: on
```

### 6. Open in browser

Visit → **http://127.0.0.1:5000**

---

## Usage Flow

1. **Register** — Click "Create one" on the login page. Fill in Name, Email, Password, and Role.
2. **Login** — Use your registered email and password.
3. **Dashboard** — See your name, role, module overview, and impact rules.
4. **Logout** — Click the "Logout" button in the top-right navbar.

---

## Database

- The SQLite database file `spcia.db` is **auto-created** when you first run `app.py`.
- No manual SQL setup needed.
- Passwords are stored as **SHA-256 hashes** (never plain text).

---

## Default Roles

| Role | Access |
|------|--------|
| Project Manager | Full access (create/edit projects) |
| Team Member | View access for projects |

---

## Notes for Final Year Submission

- All currency values displayed in **₹ (Indian Rupees)**
- Full name **"Smart Project Change Impact Analyzer (SPCIA)"** shown throughout UI
- Impact analysis rules table shown on dashboard:
  - Low → +5% time, +5% cost
  - Medium → +10% time, +15% cost
  - High → +20% time, +25% cost

---

*Built with Flask · SQLite · HTML · CSS · JavaScript*
