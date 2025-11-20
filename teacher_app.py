from flask import Flask, render_template, send_file, flash, redirect, url_for, jsonify, request, session
import csv, os, pandas as pd
from collections import defaultdict
from datetime import datetime

app = Flask(__name__)
app.secret_key = "teacher_secret"

# ---------------- NETWORK SIMULATION (DHCP / RIP / BGP) ----------------
connected_devices = {}  # DHCP-style lease table (IP -> last_seen)
rip_routing_table = {
    "192.168.1.0/24": {"next_hop": "192.168.1.1", "hop_count": 1},
    "192.168.2.0/24": {"next_hop": "192.168.1.2", "hop_count": 2},
    "10.10.0.0/24": {"next_hop": "192.168.1.254", "hop_count": 3}
}
bgp_routes = {
    "AS100": {"prefix": "192.168.1.0/24", "next_hop": "Router-A"},
    "AS200": {"prefix": "192.168.2.0/24", "next_hop": "Router-B"},
    "AS300": {"prefix": "10.10.0.0/24", "next_hop": "Router-C"}
}


# ---------------- LOAD TEACHER DATA ----------------
def load_teachers():
    if os.path.exists("teachers.csv"):
        df = pd.read_csv("teachers.csv")
        return df.to_dict(orient="records")
    return []


# ---------------- LOAD ATTENDANCE ----------------
def load_attendance(filter_date=None):
    rows = []
    subject_filter = session.get("subject")

    if subject_filter == "all":  # HOD
        subjects = ["dsa", "dcn", "dbms", "atc", "ism", "evs"]
    else:
        subjects = [subject_filter]

    for sub in subjects:
        file_name = f"attendance_{sub}.csv"
        if os.path.exists(file_name):
            with open(file_name, newline='') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    record = {
                        "date": row.get("Date", ""),
                        "time": row.get("Time", ""),
                        "rollno": row.get("RollNo", ""),
                        "name": row.get("Name", ""),
                        "ip": row.get("IP", ""),
                        "subject": row.get("Subject", "").lower()
                    }
                    if not filter_date or record["date"] == filter_date:
                        rows.append(record)
                        # Record device as connected (DHCP simulation)
                        ip = record["ip"]
                        if ip:
                            connected_devices[ip] = datetime.now().strftime("%H:%M:%S")
    return rows


# ---------------- LOGIN ----------------
@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        username = request.form.get("username").strip().lower()
        password = request.form.get("password").strip()
        teachers = load_teachers()

        for t in teachers:
            if t["Username"].lower() == username and t["Password"] == password:
                session['logged_in'] = True
                session['teacher_name'] = t["Name"]
                session['subject'] = t["Subject"].lower()
                flash(f"✅ Welcome {t['Name']} ({t['Subject'].upper()})")
                return redirect(url_for('dashboard'))

        flash("❌ Invalid username or password")
        return redirect(url_for('login'))
    return render_template('login.html')


# ---------------- LOGOUT ----------------
@app.route('/logout')
def logout():
    session.clear()
    flash("✅ Logged out successfully.")
    return redirect(url_for('login'))


# ---------------- DASHBOARD ----------------
@app.route('/')
def dashboard():
    if not session.get('logged_in'):
        flash("⚠️ Please log in first")
        return redirect(url_for('login'))
    return render_template('teacher.html')


# ---------------- ATTENDANCE BY DATE ----------------
@app.route('/attendance_by_date')
def attendance_by_date():
    if not session.get('logged_in'):
        return jsonify({"error": "Unauthorized"}), 401

    subject = session.get("subject").lower()

    if subject == "all":
        subjects = ["dsa", "dcn", "dbms", "atc", "ism", "evs"]
    else:
        subjects = [subject]

    date_subject_counts = defaultdict(lambda: defaultdict(int))
    all_records = []

    for sub in subjects:
        file_name = f"attendance_{sub}.csv"
        if not os.path.exists(file_name):
            continue
        with open(file_name, newline='') as f:
            reader = csv.DictReader(f)
            for row in reader:
                date = row.get("Date", "")
                if date:
                    date_subject_counts[date][sub] += 1
                    all_records.append(row)
                    # Track IP as connected
                    ip = row.get("IP", "")
                    if ip:
                        connected_devices[ip] = datetime.now().strftime("%H:%M:%S")

    if not date_subject_counts:
        return jsonify({"error": "No attendance data found"}), 404

    sorted_dates = sorted(date_subject_counts.keys())

    if subject == "all":
        subject_list = ["dsa", "dcn", "dbms", "atc", "ism", "evs"]
        chart_data = [
            {
                "date": d,
                "subjects": {s: date_subject_counts[d].get(s, 0) for s in subject_list}
            } for d in sorted_dates
        ]
        return jsonify({"role": "hod", "data": chart_data, "records": all_records})
    else:
        date_counts = {d: sum(date_subject_counts[d].values()) for d in sorted_dates}
        return jsonify({
            "role": "teacher",
            "dates": sorted_dates,
            "counts": [date_counts[d] for d in sorted_dates],
            "records": all_records
        })


# ---------------- DOWNLOAD SELECTED DATE ----------------
@app.route('/download_selected/<selected_date>')
def download_selected(selected_date):
    if not session.get('logged_in'):
        flash("⚠️ Please log in first")
        return redirect(url_for('login'))

    subject = session.get("subject").lower()

    if subject == "all":  # HOD
        subjects = ["dsa", "dcn", "dbms", "atc", "ism", "evs"]
        merged_data = []
        for sub in subjects:
            file_name = f"attendance_{sub}.csv"
            if os.path.exists(file_name):
                df = pd.read_csv(file_name)
                df['Subject'] = sub
                merged_data.append(df[df['Date'].astype(str) == str(selected_date)])
        if not merged_data:
            flash("⚠️ No data found for this date across all subjects.")
            return redirect(url_for('dashboard'))
        df_filtered = pd.concat(merged_data)
    else:
        file_name = f"attendance_{subject}.csv"
        if not os.path.exists(file_name):
            flash(f"⚠️ No attendance file found for {subject.upper()}")
            return redirect(url_for('dashboard'))
        df = pd.read_csv(file_name)
        df_filtered = df[df['Date'].astype(str) == str(selected_date)]

    df_filtered = df_filtered.sort_values(by=['Date', 'Subject', 'RollNo'])
    temp_file = f"attendance_{subject}_{selected_date}.csv"
    df_filtered.to_csv(temp_file, index=False)
    return send_file(temp_file, as_attachment=True)


# ---------------- DOWNLOAD EXCEL ----------------
@app.route('/download_excel')
def download_excel():
    if not session.get('logged_in'):
        flash("⚠️ Please log in first")
        return redirect(url_for('login'))

    if session.get("subject") != "all":
        flash("⚠️ Excel report is available only for HOD")
        return redirect(url_for('dashboard'))

    from openpyxl import load_workbook
    from openpyxl.styles import PatternFill, Font, Alignment

    filename = "attendance_report.xlsx"
    subjects = ["dsa", "dcn", "dbms", "atc", "ism", "evs"]

    with pd.ExcelWriter(filename, engine="openpyxl") as writer:
        for sub in subjects:
            file_name = f"attendance_{sub}.csv"
            if not os.path.exists(file_name) or os.stat(file_name).st_size == 0:
                pd.DataFrame(columns=['Date', 'Time', 'RollNo', 'Name', 'IP', 'Subject']).to_excel(writer, sheet_name=sub.upper(), index=False)
                continue

            try:
                df = pd.read_csv(file_name)
            except pd.errors.EmptyDataError:
                df = pd.DataFrame(columns=['Date', 'Time', 'RollNo', 'Name', 'IP', 'Subject'])

            if df.empty:
                pd.DataFrame(columns=['Date', 'Time', 'RollNo', 'Name', 'IP', 'Subject']).to_excel(writer, sheet_name=sub.upper(), index=False)
                continue

            df = df.sort_values(by=['Date', 'RollNo'])

            formatted_rows = []
            for date, group in df.groupby('Date'):
                formatted_rows.append({'Date': f"📅 Date: {date}", 'Time': '', 'RollNo': '', 'Name': '', 'IP': '', 'Subject': ''})
                formatted_rows.extend(group.to_dict('records'))
                formatted_rows.append({'Date': '', 'Time': '', 'RollNo': '', 'Name': '', 'IP': '', 'Subject': ''})

            pd.DataFrame(formatted_rows).to_excel(writer, sheet_name=sub.upper(), index=False)

    wb = load_workbook(filename)
    fill_blue = PatternFill(start_color="DDEBF7", end_color="DDEBF7", fill_type="solid")
    bold_font = Font(bold=True)
    center_align = Alignment(horizontal="center")

    for ws in wb.worksheets:
        ws.column_dimensions['A'].width = 18
        ws.column_dimensions['B'].width = 12
        ws.column_dimensions['C'].width = 14
        ws.column_dimensions['D'].width = 24
        ws.column_dimensions['E'].width = 16
        ws.column_dimensions['F'].width = 12
        for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
            cell_value = row[0].value
            if cell_value and "📅 Date:" in str(cell_value):
                for cell in row:
                    cell.fill = fill_blue
                    cell.font = bold_font
                    cell.alignment = center_align

    wb.save(filename)
    flash("✅ HOD Excel report generated — datewise, color-coded, subjectwise!")
    return send_file(filename, as_attachment=True)


# ---------------- NETWORK ENDPOINTS ----------------
@app.route('/net/dhcp')
def net_dhcp():
    """Show connected devices (simulated DHCP leases)."""
    return jsonify(connected_devices)

@app.route('/net/rip')
def net_rip():
    """Show simulated RIP routing table."""
    return jsonify(rip_routing_table)

@app.route('/net/bgp')
def net_bgp():
    """Show simulated BGP route advertisements."""
    return jsonify(bgp_routes)


# ---------------- RUN ----------------
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5002, debug=True)
