import csv
import random
import datetime
import os

# ---- Load student list ----
STUDENT_FILE = "students.csv"
if not os.path.exists(STUDENT_FILE):
    print("⚠️ students.csv not found!")
    exit()

students = []
with open(STUDENT_FILE, newline='', encoding='utf-8') as f:
    reader = csv.DictReader(f)
    for row in reader:
        students.append(row)

if not students:
    print("⚠️ No student data found in students.csv")
    exit()

# ---- Subjects with random attendance levels ----
subjects = {
    "dsa": random.randint(60, 90),
    "dcn": random.randint(70, 95),
    "dbms": random.randint(65, 85),
    "atc": random.randint(50, 80),
    "ism": random.randint(55, 90),
    "evs": random.randint(75, 100)
}

# ---- Dates (past 7 days) ----
today = datetime.date.today()
dates = [(today - datetime.timedelta(days=i)).isoformat() for i in range(7)]

# ---- Generate attendance data ----
for subject, attendance_percent in subjects.items():
    filename = f"attendance_{subject}.csv"
    with open(filename, "w", newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(["Date", "Time", "RollNo", "Name", "IP", "Subject"])

        for date in dates:
            # Random attendance percentage fluctuation per day
            daily_percent = random.randint(attendance_percent - 10, attendance_percent + 10)
            daily_percent = max(40, min(100, daily_percent))  # keep within [40%,100%]

            # Randomly pick that % of students
            present_count = int(len(students) * (daily_percent / 100))
            present_students = random.sample(students, present_count)

            for s in present_students:
                roll = s["RollNo"] if "RollNo" in s else s.get("USN")
                name = s["Name"]
                # Randomized time per student (within 8 AM – 10 AM)
                random_hour = random.randint(8, 10)
                random_minute = random.randint(0, 59)
                time = f"{random_hour:02}:{random_minute:02}:{random.randint(0,59):02}"
                ip = f"192.168.1.{random.randint(2, 200)}"
                writer.writerow([date, time, roll, name, ip, subject])

    print(f"✅ Generated {filename} ({attendance_percent}% avg, {len(dates)} days)")

print("\n🎉 All dummy attendance files generated successfully!\n")
