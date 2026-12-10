# CLEAN CITY — Smart Public Waste Monitoring System

A starter Flask application with three role-based dashboards:
- Citizen: submit a waste complaint with photo and GPS coordinates; track status and see cleaning proof.
- Admin: review complaints, assign cleaners, set expected cleaning time, approve or return completion proof.
- Cleaner: see assigned work, start a task, upload after-cleaning photo and GPS coordinates.

## 1. Requirements
- Python 3.10 or newer
- Visual Studio Code

## 2. Run the project
Open this folder in VS Code. Open Terminal > New Terminal and run:

```bash
python -m venv venv
```

Windows:
```bash
venv\Scripts\activate
```

macOS/Linux:
```bash
source venv/bin/activate
```

Install packages:
```bash
pip install -r requirements.txt
```

Start:
```bash
python app.py
```

Open http://127.0.0.1:5000 in your browser.

## 3. Demo accounts
Demo accounts are created automatically for local testing.
See the project setup instructions for details.

## 4. Workflow
1. Citizen submits a complaint with a photo and location.
2. Admin reviews it and assigns a cleaner with an expected completion time.
3. Cleaner starts the task and uploads an after-cleaning photo plus GPS coordinates.
4. Admin reviews the proof and either approves it (closes the complaint) or returns it for re-cleaning.
5. Citizen sees the status and before/after photos in their dashboard.

## 5. Important notes
- GPS buttons use the browser Geolocation API. The browser normally requires HTTPS or localhost and the user must grant location permission.
- This starter stores photos locally in `static/uploads` and data in SQLite (`clean_city.db`).
- Status updates appear when the user refreshes the dashboard. Real push/email/SMS notifications are not connected yet.
- Location coordinates are captured and displayed as submitted data; this starter does not yet perform distance-based GPS verification.
- Before public deployment, change `SECRET_KEY`, use a production server, add CSRF protection, validate uploads more strictly, and configure secure hosting/storage.
- The demo credentials are for local development only. Do not deploy them publicly.
