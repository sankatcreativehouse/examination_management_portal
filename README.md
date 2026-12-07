# Examination Management Portal (EMP)

This guide explains how to set up and run the portal on Windows with Visual Studio Code. The project uses **Flask and SQLite**. You do not need to install or configure MySQL or create a database manually.

## 1. Extract and open the project

1. Find the downloaded examination_management_portal.zip in File Explorer.
2. Right-click it and choose **Extract All…**.
3. Open VS Code.
4. Choose **File → Open Folder…** and select the extracted examination_management_portal folder. It should contain app.py, requirements.txt, templates, and static.
5. Choose **Terminal → New Terminal**. The terminal should be open in the project folder.

## 2. Check Python

In the VS Code terminal, run:

    py --version

Python 3.10 or newer is recommended. If Windows says that py is not recognized, install Python from python.org, select the option to add Python to PATH during setup, restart VS Code, and run the version command again.

## 3. Create a project environment

Run this once from the project folder:

    py -m venv .venv

Activate it in PowerShell:

    .\.venv\Scripts\Activate.ps1

The terminal prompt should now start with (.venv). If PowerShell says script execution is disabled, allow scripts only in this terminal by running:

    Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass

Then activate again, or skip activation and use the virtual-environment Python directly as shown below.

## 4. Install Flask

With the environment activated, run:

    pip install -r requirements.txt

If you skipped activation, run:

    .\.venv\Scripts\python.exe -m pip install -r requirements.txt

Wait for installation to finish. An internet connection may be required to download Flask the first time.

## 5. Start the portal

With the environment activated, run:

    py app.py

If you skipped activation, run:

    .\.venv\Scripts\python.exe app.py

Keep this terminal running. The first start creates the SQLite file emp.sqlite3 and seeds the administrator automatically. No database browser or manual database setup is needed.

Open this address in a browser:

    http://127.0.0.1:5000

To stop the portal, return to the VS Code terminal and press **Ctrl+C**.

## 6. Sign in as administrator

Use the seeded demo account:

- Email: **admin@emp.local**
- Password: **Admin123!**

The administrator account is created by the application; there is no admin registration page. Change the demo password before using the application beyond a local demo.

## 7. Walk through a full demonstration

Keep the portal running in the VS Code terminal throughout the demo.

### A. Create a course and examination as admin

1. Sign in as admin.
2. In **Courses**, enter a course code and course name, then add it.
3. In **Create examination**, choose that course and enter the examination name, type, duration, and maximum marks.
4. Set the slot-creation window so it includes the current time. For example, set its start a few minutes before now and its end later today.
5. Set the student-booking window to start after slot creation ends, and choose a later closing time.
6. Change the examination status from the default **Draft** to **Scheduled**, then create the examination.

The scheduled status and active slot-creation window are both needed for the examiner to see the examination. If you leave it as Draft, slot creation remains closed.

### B. Register and approve an examiner

1. Open a separate browser window or an incognito/private window.
2. Visit http://127.0.0.1:5000/register/examiner and create the examiner account.
3. Return to the admin window and refresh the dashboard.
4. Under **Examiner access**, approve the new examiner.
5. Sign in as the examiner at http://127.0.0.1:5000/login.

### C. Create an examination slot as examiner

1. On the examiner dashboard, find **Create a slot**.
2. Select the examination and enter the exam date, start and end times, and student capacity.
3. Publish the slot. It should appear under **My slots**.

If **Create a slot** is missing, check that the exam is Scheduled and that the current time falls within its slot-creation start and end times.

### D. Register a student and book the slot

1. In another browser profile/private window, visit http://127.0.0.1:5000/register/student and create a student account.
2. Sign in with that student's email and password.
3. Find the slot under **Available slots** and click **Book**.
4. Confirm it appears under **Booking history & results**.

The registration confirmation currently uses generic wording that mentions examiner approval even for students. Student accounts are active immediately; sign in normally after student registration.

### E. Evaluate and publish a result

1. Return to the examiner session and refresh the dashboard.
2. Find the student under **Booked students & evaluation**.
3. Enter marks and feedback. Check **Publish**, then save.
4. Return to the student session and refresh. The published marks and feedback appear in **Booking history & results**.

## 8. SQLite database and reset

The database file emp.sqlite3 is stored beside app.py. The app creates its tables and administrator account in code. To reset the local demo, stop the server with **Ctrl+C**, delete emp.sqlite3, then run the app again. This permanently removes the demo accounts, courses, exams, slots, bookings, and evaluations stored in that local database.

## Troubleshooting

- **The browser cannot connect:** Confirm py app.py is still running and open http://127.0.0.1:5000.
- **Port 5000 is already in use:** Close the other running Flask app or stop it with Ctrl+C in its terminal, then restart this one.
- **Examiner cannot see Create a slot:** Approve the examiner, set the examination to Scheduled, and ensure the current time is within the slot-creation window.
- **Student cannot book:** Ensure the slot exists, has seats available, and the current time is within the student-booking window. A student can have only one active booking per exam.
- **Flask is missing:** Activate .venv and run pip install -r requirements.txt again.

## Technical and report notes

- Stack: Python, Flask, Jinja2, HTML, Bootstrap, SQLite.
- Tables: users, courses, examinations, rubrics, slots, bookings, evaluations.
- No separate JSON API is included; the features use Flask web routes.
- Bootstrap styling loads from jsDelivr. Core portal workflows are standard server-rendered forms and do not require JavaScript.
- AI declaration suggestion for the project report: **An AI coding assistant was used to generate the initial application structure, routes, templates, and documentation. I reviewed and practiced the workflows and will explain and modify the submitted code during the demonstration.** Add your own student details and presentation video link to the report.


Additional implementation notes: Administrators can search people, examinations, slots, and bookings by names or record IDs. Examiners can update their empty slots before booking starts. Evaluations store per-criterion rubric scores and the total. SQLite triggers protect capacity and duplicate-booking constraints even when requests arrive concurrently. The student registration message clearly confirms immediate access.
