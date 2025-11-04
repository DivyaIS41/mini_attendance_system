from flask import Flask, render_template, request, redirect, url_for, flash
import csv, datetime, os, importlib

app = Flask(__name__)
app.secret_key = "student_secret"

# ---------------- LOAD STUDENTS ----------------
def load_students():
    students = {}
    if os.path.exists('students.csv'):
        with open('students.csv', newline='') as f:
            reader = csv.DictReader(f)
            for row in reader:
                students[row['RollNo']] = {"pin": row['PIN'], "name": row['Name']}
    return students


# ---------------- CHECK DUPLICATE ATTENDANCE ----------------
def has_attended_today(roll, subject):
    today = str(datetime.date.today())
    file_name = f"attendance_{subject.lower()}.csv"
    if not os.path.exists(file_name):
        return False

    with open(file_name, newline='') as f:
        reader = csv.DictReader(f)
        for row in reader:
            if (
                row['RollNo'].strip().lower() == roll.strip().lower()
                and row['Date'].strip() == today
                and row['Subject'].strip().lower() == subject.lower()
            ):
                return True
    return False


# ---------------- SAVE ATTENDANCE ----------------
def save_attendance(roll, ip, subject):
    students = load_students()
    name = students.get(roll, {}).get("name", "Unknown")
    now = datetime.datetime.now()
    today = str(now.date())
    subject = subject.lower()

    file_name = f"attendance_{subject}.csv"
    file_exists = os.path.exists(file_name)

    with open(file_name, 'a', newline='') as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(['Date', 'Time', 'RollNo', 'Name', 'IP', 'Subject'])
        writer.writerow([today, now.strftime("%H:%M:%S"), roll, name, ip, subject])
    return True


# ---------------- GET CURRENT + NEXT CLASS ----------------
def get_today_classes():
    importlib.invalidate_caches()
    timetable_file = "timetable.csv"
    if not os.path.exists(timetable_file):
        return None, None

    now = datetime.datetime.now()
    current_day = now.strftime("%A").lower()
    current_time = now.time()

    todays_classes = []

    with open(timetable_file, newline='') as f:
        reader = csv.DictReader(f)
        for row in reader:
            day = row["Day"].strip().lower()
            if day != current_day:
                continue

            start = row["Start"].strip()
            end = row["End"].strip()
            subject = row["Subject"].strip().lower()
            room = row.get("Room", "N/A").strip()

            try:
                start_time = datetime.datetime.strptime(start, "%H:%M").time()
                end_time = datetime.datetime.strptime(end, "%H:%M").time()
            except ValueError:
                continue

            todays_classes.append({
                "Subject": subject,
                "Start": start_time,
                "End": end_time,
                "Room": room
            })

    # Sort by start time
    todays_classes.sort(key=lambda x: x["Start"])

    current_class = None
    next_class = None

    for i, cls in enumerate(todays_classes):
        if cls["Start"] <= current_time <= cls["End"]:
            cls["Ongoing"] = True
            current_class = cls
            # Get next one if exists
            if i + 1 < len(todays_classes):
                next_class = todays_classes[i + 1]
                next_class["Ongoing"] = False
            break
        elif cls["Start"] > current_time:
            next_class = cls
            next_class["Ongoing"] = False
            break

    return current_class, next_class


# ---------------- CHECK IF CLASS IS SCHEDULED ----------------
def is_class_scheduled(subject):
    importlib.invalidate_caches()
    timetable_file = "timetable.csv"
    if not os.path.exists(timetable_file):
        return False, "⚠️ Timetable file not found!"

    now = datetime.datetime.now()
    current_day = now.strftime("%A")
    current_time = now.time()

    with open(timetable_file, newline='') as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                day = row["Day"].strip().lower()
                start_str = row["Start"].strip()
                end_str = row["End"].strip()
                sub = row["Subject"].strip().lower()

                if not day or not start_str or not end_str or not sub:
                    continue

                start_time = datetime.datetime.strptime(start_str, "%H:%M").time()
                end_time = datetime.datetime.strptime(end_str, "%H:%M").time()

                # 10-minute grace buffer
                start_buffer = (datetime.datetime.combine(datetime.date.today(), start_time) - datetime.timedelta(minutes=10)).time()
                end_buffer = (datetime.datetime.combine(datetime.date.today(), end_time) + datetime.timedelta(minutes=10)).time()

                if day == current_day.lower() and sub == subject.lower():
                    if start_buffer <= current_time <= end_buffer:
                        return True, None
            except Exception:
                continue

    return False, f"⚠️ No class scheduled for {subject.upper()} right now."


# ---------------- ROUTES ----------------
@app.route('/')
def index():
    current_class, next_class = get_today_classes()

    display_info = {
        "current_class": None,
        "next_class": None
    }

    if current_class:
        display_info["current_class"] = {
            "Subject": current_class["Subject"].upper(),
            "Start": current_class["Start"].strftime("%H:%M"),
            "End": current_class["End"].strftime("%H:%M"),
            "Room": current_class["Room"]
        }

    if next_class:
        display_info["next_class"] = {
            "Subject": next_class["Subject"].upper(),
            "Start": next_class["Start"].strftime("%H:%M"),
            "End": next_class["End"].strftime("%H:%M"),
            "Room": next_class["Room"]
        }

    return render_template('index.html', info=display_info)


@app.route('/submit', methods=['POST'])
def submit():
    roll = request.form.get('roll').strip()
    pin = request.form.get('pin').strip()
    subject = request.form.get("subject").strip().lower()
    ip = request.remote_addr

    students = load_students()

    if roll not in students:
        flash("❌ Roll number not found.")
        return redirect(url_for('index'))

    if students[roll]["pin"] != pin:
        flash("❌ Incorrect PIN.")
        return redirect(url_for('index'))

    class_ok, message = is_class_scheduled(subject)
    if not class_ok:
        flash(message)
        return redirect(url_for('index'))

    if has_attended_today(roll, subject):
        flash("⚠️ You have already marked attendance today for this subject.")
        return redirect(url_for('index'))

    save_attendance(roll, ip, subject)
    flash(f"✅ Attendance marked successfully for {subject.upper()}!")
    return redirect(url_for('index'))


# ---------------- RUN ----------------
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001, debug=True)
