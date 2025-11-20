from flask import Flask, render_template, request, redirect, url_for, flash
import csv, datetime, os, importlib

app = Flask(__name__)
app.secret_key = "student_secret"

# ---------------- DEVICE LOCKS ----------------
# Each IP maps to one RollNo (one student per device)
device_student_map = {}  # {ip: rollno}
# Track what subjects a device has marked for the day
device_subject_log = {}  # {ip: {date: set(subjects)}}
_last_reset_date = datetime.date.today()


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
    """Check if this student already marked attendance today for this subject."""
    today = str(datetime.date.today())
    file_name = f"attendance_{subject.lower()}.csv"
    if not os.path.exists(file_name):
        return False

    with open(file_name, newline='') as f:
        reader = csv.DictReader(f)
        for row in reader:
            if (
                row.get('RollNo', '').strip().lower() == roll.strip().lower()
                and row.get('Date', '').strip() == today
                and row.get('Subject', '').strip().lower() == subject.lower()
            ):
                return True
    return False


# ---------------- SAVE ATTENDANCE ----------------
def save_attendance(roll, ip, subject):
    """Save attendance to the subject CSV."""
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
            if row.get("Day", "").strip().lower() != current_day:
                continue

            try:
                start_time = datetime.datetime.strptime(row["Start"].strip(), "%H:%M").time()
                end_time = datetime.datetime.strptime(row["End"].strip(), "%H:%M").time()
                subject = row["Subject"].strip().lower()
                room = row.get("Room", "N/A").strip()
            except Exception:
                continue

            todays_classes.append({
                "Subject": subject,
                "Start": start_time,
                "End": end_time,
                "Room": room
            })

    todays_classes.sort(key=lambda x: x["Start"])

    current_class = None
    next_class = None

    for i, cls in enumerate(todays_classes):
        if cls["Start"] <= current_time <= cls["End"]:
            current_class = cls
            if i + 1 < len(todays_classes):
                next_class = todays_classes[i + 1]
            break
        elif cls["Start"] > current_time:
            next_class = cls
            break

    return current_class, next_class


# ---------------- CHECK IF CLASS IS SCHEDULED ----------------
def is_class_scheduled(subject):
    """Verify class timing from timetable."""
    importlib.invalidate_caches()
    timetable_file = "timetable.csv"
    if not os.path.exists(timetable_file):
        return False, "⚠️ Timetable file not found!"

    now = datetime.datetime.now()
    current_day = now.strftime("%A").lower()
    current_time = now.time()

    with open(timetable_file, newline='') as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                if row["Day"].strip().lower() != current_day:
                    continue

                start_time = datetime.datetime.strptime(row["Start"].strip(), "%H:%M").time()
                end_time = datetime.datetime.strptime(row["End"].strip(), "%H:%M").time()
                sub = row["Subject"].strip().lower()

                # 10-minute grace buffer
                start_buffer = (datetime.datetime.combine(datetime.date.today(), start_time) - datetime.timedelta(minutes=10)).time()
                end_buffer = (datetime.datetime.combine(datetime.date.today(), end_time) + datetime.timedelta(minutes=10)).time()

                if sub == subject.lower() and start_buffer <= current_time <= end_buffer:
                    return True, None
            except Exception:
                continue

    return False, f"⚠️ No class scheduled for {subject.upper()} right now."


# ---------------- ROUTES ----------------
@app.route('/')
def index():
    current_class, next_class = get_today_classes()

    display_info = {"current_class": None, "next_class": None}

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
    global device_student_map, device_subject_log, _last_reset_date

    # Auto-reset device logs daily
    today = datetime.date.today()
    if today != _last_reset_date:
        device_student_map.clear()
        device_subject_log.clear()
        _last_reset_date = today

    roll = request.form.get('roll', '').strip()
    pin = request.form.get('pin', '').strip()
    subject = request.form.get('subject', '').strip().lower()
    ip = request.remote_addr

    students = load_students()

    # Validate student
    if roll not in students:
        flash("❌ Roll number not found.")
        return redirect(url_for('index'))

    if students[roll]["pin"] != pin:
        flash("❌ Incorrect PIN.")
        return redirect(url_for('index'))

    # Lock device to first student used
    if ip in device_student_map and device_student_map[ip] != roll:
        flash("⚠️ This device is already linked to another student. Proxy not allowed.")
        return redirect(url_for('index'))
    else:
        device_student_map[ip] = roll

    # Check class schedule
    class_ok, message = is_class_scheduled(subject)
    if not class_ok:
        flash(message)
        return redirect(url_for('index'))

    # Check if already attended this subject today (same device or roll)
    if has_attended_today(roll, subject):
        flash("⚠️ You have already marked attendance for this subject today.")
        return redirect(url_for('index'))

    # Check device subject log
    if ip not in device_subject_log:
        device_subject_log[ip] = {}
    if today not in device_subject_log[ip]:
        device_subject_log[ip][today] = set()
    if subject in device_subject_log[ip][today]:
        flash("⚠️ This device has already marked attendance for this subject today.")
        return redirect(url_for('index'))

    # Save attendance
    save_attendance(roll, ip, subject)
    device_subject_log[ip][today].add(subject)

    flash(f"✅ Attendance marked successfully for {subject.upper()}!")
    return redirect(url_for('index'))


# ---------------- RUN ----------------
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001, debug=True)
