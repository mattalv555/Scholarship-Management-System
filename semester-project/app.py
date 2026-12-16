import csv
import os
import urllib.parse
from flask import Flask, render_template, request, redirect, url_for, session, send_file, jsonify

app = Flask(__name__)
app.secret_key = 'z0muTcSuiHUhNYxawAdzY1xHqw44vEo3'

# CSV file paths
accounts_csv = "./storage/accounts.csv"
applications_csv = "./storage/applications.csv"
scholarships_csv = "./storage/scholarships.csv"
students_csv = "./storage/students.csv"
unapproved_accounts_csv = "./storage/unapproved_accounts.csv"
decisions_csv = "./storage/decisions.csv"
archived_csv = "./storage/archivedscholarships.csv"

manual_overrides = {}
nextScholarshipID = 18
required_gpa_copy = "Required GPA"

# Read all scholarships from CSV
def get_scholarships():
    scholarships = []
    if os.path.exists(scholarships_csv):
        with open(scholarships_csv, mode="r") as file:
            reader = csv.DictReader(file)
            for row in reader:
                scholarships.append(row)
    return scholarships

def get_scholarship_name_by_id(scholarship_id):
    scholarships = get_scholarships()
    for s in scholarships:
        if s["Scholarship ID"] == scholarship_id:
            return s["Name"]
    return "(Unknown Scholarship)"

def get_applications():
    applications = []
    if os.path.exists(applications_csv):
        with open(applications_csv, mode="r") as file:
            reader = csv.DictReader(file)
            for row in reader:
                applications.append(row)
    return applications

def get_accounts():
    accounts = []
    if os.path.exists(accounts_csv):
        with open(accounts_csv, mode="r") as file:
            reader = csv.DictReader(file)
            for row in reader:
                accounts.append(row)
    return accounts

def get_students():
    students = []
    if os.path.exists(students_csv):
        with open(students_csv, mode="r") as file:
            reader = csv.DictReader(file)
            for row in reader:
                students.append(row)
    return students

def calculate_match_score(applicant, scholarship):
    match_score = 0

    # 1. Major
    if applicant["Major"] == scholarship["Major"] or scholarship["Major"] == "Any Major":
        match_score += 1

    # 2. GPA
    try:
        if required_gpa_copy in scholarship and float(scholarship[required_gpa_copy]) <= float(applicant["GPA"]):
            match_score += 1
    except ValueError:
        pass

    # 3. Deadline check
    from datetime import datetime
    try:
        deadline_str = scholarship.get("Application Deadline", "").strip()
        deadline = datetime.strptime(deadline_str, "%m/%d/%Y").date()
        today = datetime.today().date()
        if today <= deadline:
            match_score += 1
    except Exception:
        pass

    # 4. Ethnicity match (if required)
    other_req = scholarship.get("Other Scholarship Requirements", "").lower()
    applicant_ethnicity = applicant.get("Ethnicity", "").lower()

    if "hispanic" in other_req and "hispanic" in applicant_ethnicity:
        match_score += 1
    elif "minority" in other_req and applicant_ethnicity != "caucasian":
        match_score += 1
    elif "female" in other_req and "female" in applicant.get("Applicant Pronoun", "").lower():
        match_score += 1
    elif "first-generation" in other_req and "first" in other_req and "generation" in other_req:
        match_score += 1

    return match_score

def generate_ranked_list():
    scholarships = get_scholarships()
    applications = get_applications()
    matching_results = []

    for scholarship in scholarships:
        scholarship_id = scholarship["Scholarship ID"]

        relevant_apps = [app for app in applications if app["Scholarship ID"] == scholarship_id]

        for applicant in relevant_apps:
            match_score = calculate_match_score(applicant, scholarship)

            key = (scholarship_id, applicant["Applicant First Name"] + " " + applicant["Applicant Last Name"])
            if key in manual_overrides:
                match_score = manual_overrides[key]

            matching_results.append({
                "Scholarship ID": scholarship_id,
                "Scholarship Name": scholarship["Name"],
                "Applicant Name": f"{applicant['Applicant First Name']} {applicant['Applicant Last Name']}",
                "Applicant Major": applicant["Major"],
                "Applicant GPA": applicant["GPA"],
                "Match Score": match_score
            })

    return sorted(matching_results, key=lambda x: x["Match Score"], reverse=True)

def is_student_eligible(student, scholarship):
    if (
        (str(student["Major"]).find(scholarship["Major"]) != -1 or str(scholarship["Major"]).find(student["Major"]) != -1 or str(scholarship["Major"]) == "Any Major") and
        float(student["GPA"]) >= float(scholarship["Required GPA"])
    ):
        return True
    else:
        return False

#function to find scholarships a student is eligible for
def student_eligible_scholarships(student_ID):
    scholarships = get_scholarships()
    students = get_students()

    curr_student = {}
    for student in students:
        if int(student["Student ID"]) == int(student_ID):
            curr_student = student

    eligible_scholarships = []

    for scholarship in scholarships:
        if is_student_eligible(curr_student, scholarship):
            eligible_scholarships.append(scholarship)

    return eligible_scholarships

#function to get acc by name
def get_account_by_name(name):
    if os.path.exists(accounts_csv):
        with open(accounts_csv, mode="r") as file:
            reader = csv.DictReader(file)
            for row in reader:
                if row["Account Name"].lower() == name.lower():
                    return row
    return None

def generate_new_id():
    max_id = 0
    with open(applications_csv, newline='', encoding='utf-8') as csvfile:
        reader = csv.DictReader(csvfile)
        for row in reader:
            try:
                max_id = max(max_id, int(row["Applicant ID"]))
            except ValueError:
                continue
    return max_id + 1

#filter scholarship  by gpa
def get_matching_scholarships_by_gpa(user_gpa):
    scholarships = get_scholarships()
    matched = []

    for scholarship in scholarships:
        required_gpa = scholarship.get(required_gpa_copy, "").strip()
        if required_gpa:
            try:
                if float(user_gpa) >= float(required_gpa):
                    matched.append(scholarship)
            except ValueError:
                continue  # Skip if GPA is not a valid float
        else:
            matched.append(scholarship)  # No GPA requirement, include it

    return matched

@app.route('/')
def login_page():
    return redirect(url_for("login"))

@app.route('/login', methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        session['username'] = username
        session['password'] = password

        accounts = get_accounts()
        for account in accounts:
            if account["UserName"] == username and account["Password"] == password:
                user_type = account["User Type"]
                
                session['userType'] = user_type
                session['firstName'] = account["First Name"]
                session['lastName'] = account["Last Name"]
                session['net_id'] = account.get("Net ID")

                if user_type == "Student":
                    return redirect(url_for("student_home"))
                elif user_type == "Scholarship Admin":
                    return redirect('scholarship-admin-home')
                elif user_type == "Scholarship Donor":
                    return redirect(url_for("sdh_page"))
                elif user_type == "System Admin":
                    return redirect(url_for("index"))

        return "Invalid username or password. Select the back arrow to try again."

    return render_template('login-page.html')

@app.route('/index')
def index():
    return render_template('index.html')

@app.route('/sdhPage')
def sdh_page():
    return render_template('scholarship-donor-home.html')

@app.route('/applicant-match', methods=['GET', 'POST'])
def applicant_match():
    results = generate_ranked_list()
    return render_template('applicant-match.html', results=results)

@app.route('/manual_override', methods=['POST'])
def manual_override():
    scholarship_id = str(request.form['scholarship_id'])
    applicant_name = request.form['applicant_name']
    new_score = int(request.form['new_score'])
    manual_overrides[(scholarship_id, applicant_name)] = new_score
    return redirect(url_for('applicant_match'))

@app.route('/scholarships')
def scholarships():
    scholarships_list = get_scholarships()
    return render_template('scholarships.html', scholarships=scholarships_list, role=session["userType"])

@app.route("/application_form", methods=["GET", "POST"])
def application_form():
    scholarship_id = request.args.get("edit_id") or request.args.get("duplicate_id")
    is_edit = "edit_id" in request.args
    prefill_data = {}

    if scholarship_id:
        with open(applications_csv, newline='', encoding='utf-8') as csvfile:
            reader = csv.DictReader(csvfile)
            for row in reader:
                if row["Scholarship ID"] == scholarship_id:
                    prefill_data = row
                    break

    if request.method == "POST":
        # Collect submitted data
        submitted_data = {
            "Scholarship ID": scholarship_id if is_edit else str(generate_new_id()),
            "Applicant First Name": request.form["first_name"],
            "Applicant Last Name": request.form["last_name"],
            "Applicant Pronoun": request.form["preferred_pronoun"],
            "Applicant ID": request.form["student_id"],
            "Applicant Net ID": "",
            "Major": request.form["major"],
            "Minor": request.form["minor"],
            "GPA": request.form["gpa"],
            "Year": request.form["year"],
            "Ethnicity": request.form["ethnicity"],
            "Academic Achievements": "",
            "Financial Info": "",
            "Written Essay": request.form["essay"],
            "Work Experience": request.form["work_experience"],
        }

        updated_rows = []
        found = False
        # Read and update if editing
        if is_edit:
            with open(applications_csv, newline='', encoding='utf-8') as csvfile:
                reader = list(csv.DictReader(csvfile))
                fieldnames = reader[0].keys()
                for row in reader:
                    if row["Scholarship ID"] == scholarship_id:
                        updated_rows.append(submitted_data)
                        found = True
                    else:
                        updated_rows.append(row)
        else:
            # Get fieldnames from CSV
            with open(applications_csv, newline='', encoding='utf-8') as csvfile:
                reader = csv.DictReader(csvfile)
                fieldnames = reader.fieldnames
                updated_rows = list(reader)
            updated_rows.append(submitted_data)

        # Write to CSV
        with open(applications_csv, "w", newline='', encoding='utf-8') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(updated_rows)

        return redirect(url_for("scholarships"))

    return render_template("application-form.html", application=prefill_data, is_edit=is_edit)

@app.route('/scholarship/<name>')
def scholarship_detail(name):
    decoded_name = urllib.parse.unquote(name)  # Decode name from URL
    scholarships_list = get_scholarships()
    selected_scholarship = next((sch for sch in scholarships_list if sch["Name"] == decoded_name), None)

    if not selected_scholarship:
        return "Scholarship not found", 404

    return render_template('scholarship-detail.html', scholarship=selected_scholarship)


@app.route('/student-app', methods=['GET', 'POST'])
def student_app():
    if request.method == 'POST':
        # Get form data
        scholarship_id = request.form.get('scholarship_id')  # Get scholarship ID from form
        first_name = request.form.get('first_name')
        last_name = request.form.get('last_name')
        pronoun = request.form.get('pronoun')
        student_id = request.form.get('student_id')
        net_id = request.form.get('net_id')
        degree_major = request.form.get('degree_major')
        degree_minor = request.form.get('degree_minor')
        gpa = request.form.get('gpa')
        year = request.form.get('year')
        ethnicity = request.form.get('ethnicity')
        academic_achievements = request.form.get('academic_achievements')
        financial_info = request.form.get('financial_info')
        written_essays = request.form.get('written_essays')
        work_experience = request.form.get('work_experience')

        # Write to applications_csv
        try:
            with open(applications_csv, mode="a", newline="") as file:
                writer = csv.writer(file)
                writer.writerow([
                    scholarship_id, first_name, last_name, pronoun, student_id,
                    net_id, degree_major, degree_minor, gpa, year, ethnicity,
                    academic_achievements, financial_info, written_essays, work_experience
                ])
        except Exception as e:
            return f"Error: {str(e)}"

        return redirect(url_for('student_home'))  # Redirect to home after successful form submission

    # GET method: grab scholarship ID passed as a query parameter
    scholarship_id = request.args.get('scholarship_id')

    # Fetch scholarship data from scholarships_csv
    scholarship_data = {}
    with open(scholarships_csv, mode="r") as file:
        reader = csv.reader(file)
        for row in reader:
            if row[0] == scholarship_id:  # Find the scholarship by ID
                scholarship_data = {
                    'name': row[1],
                    'amount': row[2],
                    'description': row[3],
                    'deadline': row[10]
                }
                break

    return render_template('student-application.html', scholarship_id=scholarship_id, scholarship_data=scholarship_data)


@app.route('/create-scholarship', methods=['GET', 'POST'])
def create_scholarship():
    if request.method == 'POST':
        global nextScholarshipID
        scholarshipID = nextScholarshipID
        nextScholarshipID += 1
        name = request.form.get('scholarship_name')
        amount = request.form.get('scholarship_amount')
        description = request.form.get('scholarship_description')
        donor_name = request.form.get('donor_name')
        donor_phone = request.form.get('donor_phone')
        donor_email = request.form.get('donor_email')
        num_scholarships = request.form.get('num_scholarships')
        required_majors = request.form.get('required_majors')
        required_gpa = request.form.get('required_gpa')
        app_deadline = request.form.get('application_deadline')
        other_requirements = request.form.get('other_requirements')

        try:
            with open(scholarships_csv, mode="a", newline="") as file:
                writer = csv.writer(file)
                writer.writerow(
                    [scholarshipID, name, amount, description, donor_name, donor_phone, donor_email,
                     num_scholarships, required_majors, required_gpa, app_deadline, other_requirements]
                )
        except Exception as e:
            return f"Error: {str(e)}"

        return redirect('scholarship-admin-home')

    return render_template('create-scholarship.html')

@app.route('/scholarship-review-step1')
def scholarship_review_step1():
    scholarships_list = get_scholarships()

    return render_template('scholarship-review-1.html', scholarships=scholarships_list, )

@app.route('/scholarship-review-step2')
def scholarship_review_step2():
    id = request.args.get('id')
    applications_list = generate_ranked_list()
    return render_template('scholarship-review-2.html', id=str(id), applications=applications_list)

@app.route('/scholarship-admin-home')
def scholarship_admin_home():
    return render_template('scholarship-admin-home.html')

@app.route('/applicant-reviewer-home')
def applicant_reviewer_home():
    return render_template('applicant-reviewer-home.html')

@app.route('/student-home')
def student_home():
    return render_template('student-home.html')

@app.route('/applicant-matches/results', methods=['POST'])
def applicant_match_results():
    applicant_name = request.form.get('applicant_name')
    if not applicant_name:
        return "Applicant name is required.", 400

    try:
        first_name, last_name = applicant_name.strip().split(" ", 1)
    except ValueError:
        return "Please enter both first and last name.", 400

    applications = get_applications()
    scholarships = get_scholarships()

    matched_applicant = next(
        (a for a in applications if a["Applicant First Name"] == first_name and a["Applicant Last Name"] == last_name),
        None
    )

    if not matched_applicant:
        return f"No application found for '{applicant_name}'", 404

    try:
        applicant_gpa = float(matched_applicant.get("GPA", 0))
    except ValueError:
        return f"GPA for {applicant_name} is invalid.", 400

    matched_scholarships = []
    for scholarship in scholarships:
        try:
            required_gpa = float(scholarship.get(required_gpa_copy, 0))
        except ValueError:
            continue
        if applicant_gpa >= required_gpa:
            matched_scholarships.append(scholarship)

    return render_template("applicant-matches.html", applicant=matched_applicant, scholarships=matched_scholarships)

@app.route('/applicant-matches')
def applicant_match_form():
    return render_template("applicant-matches-form.html")

# Route to search for a scholarship
@app.route('/search', methods=['GET', 'POST'])
def searchscholarshiptoedit():
    scholarships = read_scholarships_csv()  # Read all scholarships
    all_scholarships = [scholarship['name'] for scholarship in scholarships]  # Extract scholarship names

    if request.method == 'POST':
        name_to_search = request.form['name'].strip().lower()

        for scholarship in scholarships:
            if scholarship['name'].strip().lower() == name_to_search:
                return render_template('edit.html', scholarship=scholarship)

        return render_template('search.html', not_found=True, all_scholarships=all_scholarships)

    return render_template('search.html', all_scholarships=all_scholarships)


# Route to update scholarship details
@app.route('/update', methods=['POST'])
def updatescholarship():
    original_name = request.form['original_name']
    updated_scholarship = {
        'name': request.form['name'],
        'amount': request.form['amount'],
        'donor_name': request.form['donor_name'],
        'donor_phone': request.form['donor_phone'],
        'donor_email': request.form['donor_email'],
        'num_scholarships': request.form['num_scholarships'],
        'required_majors': request.form['required_majors'],
        'required_gpa': request.form['required_gpa'],
        'app_deadline': request.form['app_deadline'],
        'other_requirements': request.form['other_requirements']
    }

    scholarships = read_scholarships_csv()

    # Update the record in the list
    for i, scholarship in enumerate(scholarships):
        if scholarship['name'].lower() == original_name.lower():
            scholarships[i] = updated_scholarship
            break

    write_scholarships_csv(scholarships)  # Save changes

    return redirect(url_for('searchscholarshiptoedit'))


# Function to read scholarships CSV file
def read_scholarships_csv():
    scholarships = []
    if os.path.exists(scholarships_csv):
        with open(scholarships_csv, 'r', newline='') as file:
            reader = csv.DictReader(file)
            for row in reader:
                scholarships.append(row)
    return scholarships


# Function to write updated scholarships back to CSV
def write_scholarships_csv(scholarships):
    with open(scholarships_csv, 'w', newline='') as file:
        fieldnames = [
            'name', 'amount', 'donor_name', 'donor_phone', 'donor_email',
            'num_scholarships', 'required_majors', 'required_gpa',
            'app_deadline', 'other_requirements'
        ]
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(scholarships)

    
# Route to search for an account
@app.route('/search_account', methods=['GET', 'POST'])
def search_account():
    accounts = read_accounts_csv()  # Read all accounts
    all_usernames = [account['UserName'] for account in accounts]  # Extract usernames

    if request.method == 'POST':
        username_to_search = request.form['username']

        for account in accounts:
            if account['UserName'].lower() == username_to_search.lower():
                return render_template('edit_account.html', account=account)

        return render_template('search_account.html', not_found=True, all_usernames=all_usernames)

    return render_template('search_account.html', all_usernames=all_usernames)


# Route to update account details
@app.route('/update_account', methods=['POST'])
def update_account():
    original_username = request.form['original_username']
    updated_account = {
        'UserName': request.form['UserName'],
        'Password': request.form['Password'],
        'Security Question 1': request.form['Security_Question_1'],
        'Security Question 1 Answer': request.form['Security_Question_1_Answer'],
        'Security Question 2': request.form['Security_Question_2'],
        'Security Question 2 Answer': request.form['Security_Question_2_Answer'],
        'First Name': request.form['First_Name'],
        'Last Name': request.form['Last_Name'],
        'Net ID': request.form['Net_ID'],
        'Phone Number': request.form['Phone_Number'],
        'Email Address': request.form['Email_Address'],
        'User Type': request.form['User_Type']
    }

    accounts = read_accounts_csv()

    # Update the record
    for i, account in enumerate(accounts):
        if account['UserName'].lower() == original_username.lower():
            accounts[i] = updated_account
            break

    write_accounts_csv(accounts)  # Save changes

    return redirect(url_for('search_account'))


# Function to read the accounts CSV file
def read_accounts_csv():
    accounts = []
    if os.path.exists(accounts_csv):
        with open(accounts_csv, 'r', newline='') as file:
            reader = csv.DictReader(file)
            for row in reader:
                accounts.append(row)
    return accounts


# Function to write updated accounts back to CSV
def write_accounts_csv(accounts):
    with open(accounts_csv, 'w', newline='') as file:
        fieldnames = [
            'UserName', 'Password', 'Security Question 1', 'Security Question 1 Answer',
            'Security Question 2', 'Security Question 2 Answer', 'First Name', 'Last Name',
            'Net ID', 'Phone Number', 'Email Address', 'User Type'
        ]
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(accounts)

@app.route('/download_scholarships')
def download_scholarships():
    return send_file(scholarships_csv, as_attachment=True, download_name="Available_Scholarships_Report.csv")

@app.route('/download_donor_report')
def download_donor_report():
    return send_file(scholarships_csv, as_attachment=True, download_name="Active_Donor_Report.csv")

@app.route('/download_student_demographics')
def download_student_demographics():
    return send_file(applications_csv, as_attachment=True, download_name="Student_Demographic_Report.csv")

@app.route('/search_applicants', methods=['GET', 'POST'])
def search_applicants():
    if request.method == 'POST':
        scholarship_id = request.form['scholarship_id'].strip()
        matched_applicants = []

        # Read applications.csv and find matching rows
        if os.path.exists(applications_csv):
            with open(applications_csv, 'r', newline='') as file:
                reader = csv.reader(file)
                header = next(reader)  # Read the header row
                matched_applicants.append(header)  # Include the header in the output

                for row in reader:
                    if row and row[0] == scholarship_id:  # Compare first value with scholarship ID
                        matched_applicants.append(row)

        if len(matched_applicants) > 1:  # If matches found
            output_filename = f"Scholarship_Applicants_{scholarship_id}.csv"
            with open(output_filename, 'w', newline='') as output_file:
                writer = csv.writer(output_file)
                writer.writerows(matched_applicants)

            return send_file(output_filename, as_attachment=True, download_name=output_filename)

        return render_template('search_applicants.html', not_found=True)  # If no matches found

    return render_template('search_applicants.html')

@app.route('/download_awarded_scholarships')
def download_awarded_scholarships():
    return send_file(decisions_csv, as_attachment=True, download_name="Awarded_Scholarships_Report.csv")

@app.route('/download_archived_scholarships')
def download_archived_scholarships():
    return send_file(archived_csv, as_attachment=True, download_name="Archived_Scholarships_Report.csv")

@app.route('/report')
def report_page():
    return render_template('reportspage.html')

@app.route('/create-account', methods=['GET', 'POST'])
def create_user_account():
    if request.method == 'POST':
        user_data = [
            request.form.get('username'),
            request.form.get('password'),
            request.form.get('security_question_1'),
            request.form.get('security_question_1_answer'),
            request.form.get('security_question_2'),
            request.form.get('security_question_2_answer'),
            request.form.get('first_name'),
            request.form.get('last_name'),
            request.form.get('net_id'),
            request.form.get('phone_number'),
            request.form.get('email'),
            request.form.get('user_type')
        ]

        # Save the user data to the CSV file
        with open(unapproved_accounts_csv, mode='a', newline='') as file:
            writer = csv.writer(file)
            writer.writerow(user_data)

        # Redirect to the account created confirmation page
        return redirect(url_for('account_created'))

    return render_template('create_account.html')

@app.route('/account-created')
def account_created():
    return render_template('account_created.html')

@app.route('/pending_accounts', methods=['GET', 'POST'])
def pending_accounts():
    accounts = []

    with open(unapproved_accounts_csv, 'r') as file:
        reader = csv.reader(file)
        next(reader)  # Skip the header row
        accounts = [row for row in reader]

    return render_template('pending_accounts.html', accounts=accounts)

@app.route('/approve_account/<username>', methods=['POST'])
def approve_account(username):
    accounts = []
    approved_account = None

    with open(unapproved_accounts_csv, 'r') as file:
        reader = csv.reader(file)
        header = next(reader)  # Read the header row
        accounts = [row for row in reader]

    # Find the account to approve and remove it from accounts.csv
    with open(unapproved_accounts_csv, 'w', newline='') as file:
        writer = csv.writer(file)
        writer.writerow(header)  # Write back the header row
        for row in accounts:
            if row[0] == username:  # Username is the first column
                approved_account = row
            else:
                writer.writerow(row)

    # Append approved account to approved_accounts.csv
    if approved_account:
        with open(accounts_csv, 'a', newline='') as file:
            writer = csv.writer(file)
            writer.writerow(approved_account)

    return redirect(url_for('pending_accounts'))

@app.route('/deny_account/<username>', methods=['POST'])
def deny_account(username):
    accounts = []

    with open(unapproved_accounts_csv, 'r') as file:
        reader = csv.reader(file)
        header = next(reader)  # Read the header row
        accounts = [row for row in reader]

    # Remove the denied account from accounts.csv
    with open(unapproved_accounts_csv, 'w', newline='') as file:
        writer = csv.writer(file)
        writer.writerow(header)  # Write back the header row
        for row in accounts:
            if row[0] != username:  # Skip the denied account
                writer.writerow(row)

    return redirect(url_for('pending_accounts'))

@app.route('/student_eligible_scholarships')
def display_eligible_scholarships():
    return render_template('scholarships.html', scholarships=student_eligible_scholarships(23000005), role=session["userType"]) 

@app.route('/review-decision', methods=['POST'])
def review_decision():
    full_name = request.form['applicant_name']
    decision = request.form['decision']

    try:
        first_name, last_name = full_name.strip().split(' ', 1)
    except ValueError:
        return redirect(url_for('scholarship_review_step2'))  # fallback

    updated_rows = []
    deleted_row = None

    # Read the CSV and remove the approved/denied applicant
    with open(applications_csv, 'r', newline='') as csvfile:
        reader = csv.DictReader(csvfile)
        for row in reader:
            if row['Applicant First Name'] == first_name and row['Applicant Last Name'] == last_name:
                deleted_row = row  # store for redirect and logging
            else:
                updated_rows.append(row)

    # Write updated applicants back to the file
    with open(applications_csv, 'w', newline='') as csvfile:
        fieldnames = ['Scholarship ID', 'Applicant First Name', 'Applicant Last Name', 'Applicant Pronoun',
                      'Applicant ID', 'Applicant Net ID', 'Major', 'Minor', 'GPA', 'Year', 'Ethnicity',
                      'Academic Achievements', 'Financial Info', 'Written Essay', 'Work Experience']
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(updated_rows)

    # If the applicant was found, get scholarship details
    if deleted_row:
        scholarship_id = deleted_row['Scholarship ID']
        scholarship_name = ''
        scholarship_amount = ''

        # Look up scholarship name and amount by ID
        with open(scholarships_csv, 'r', newline='') as file:
            reader = csv.DictReader(file)
            for row in reader:
                if row['Scholarship ID'] == scholarship_id:
                    scholarship_name = row['Name']
                    scholarship_amount = row['Amount']
                    break

        # Log decision
        with open(decisions_csv, 'a', newline='') as logfile:
            log_writer = csv.writer(logfile)
            log_writer.writerow([
                first_name,
                last_name,
                deleted_row['Applicant ID'],
                scholarship_id,
                scholarship_name,
                scholarship_amount,
                decision
            ])

        return redirect(url_for('scholarship_review_step2', id=scholarship_id))

    return redirect(url_for('scholarship_review_step2'))

@app.route('/archive_scholarship', methods=['GET', 'POST'])
def archive_scholarship():
    scholarships = []
    found_scholarship = None
    fieldnames = []

    if os.path.exists(scholarships_csv):
        with open(scholarships_csv, 'r', newline='') as file:
            reader = csv.DictReader(file)
            fieldnames = reader.fieldnames
            scholarships = list(reader)

    if request.method == 'POST':
        scholarship_id = request.form['scholarship_id'].strip()
        updated_scholarships = []

        for row in scholarships:
            if row['Scholarship ID'] == scholarship_id:
                found_scholarship = row
            else:
                updated_scholarships.append(row)

        if found_scholarship:
            # Append to archived file
            file_exists = os.path.exists(archived_csv)
            with open(archived_csv, 'a', newline='') as file:
                writer = csv.DictWriter(file, fieldnames=fieldnames)
                if not file_exists:
                    writer.writeheader()
                writer.writerow(found_scholarship)

            # Save updated scholarships.csv
            with open(scholarships_csv, 'w', newline='') as file:
                writer = csv.DictWriter(file, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(updated_scholarships)

            scholarships = updated_scholarships  # Update displayed list
            return render_template('archive_scholarship.html', success=True, scholarships=scholarships)

        return render_template('archive_scholarship.html', not_found=True, scholarships=scholarships)

    return render_template('archive_scholarship.html', scholarships=scholarships)

@app.route("/my_applications")
def my_applications():
    if "userType" not in session or session["userType"] != "Student":
        return redirect("/login")

    net_id = session.get("net_id")
    if not net_id:
        return "Net ID not found in session.", 400

    applications = get_applications()
    my_apps = [a for a in applications if a.get("Applicant Net ID") == net_id]

    for app in my_apps:
        app["Scholarship Name"] = get_scholarship_name_by_id(app["Scholarship ID"])

    return render_template("my-applications.html", applications=my_apps)

@app.route('/search_applicantsID', methods=['GET', 'POST'])
def search_applicantsID():
    applicants = []
    if request.method == 'POST':
        scholarship_id = request.form['scholarship_id']
        if os.path.exists(applications_csv):
            with open(applications_csv, 'r', newline='') as file:
                reader = csv.DictReader(file)
                for row in reader:
                    if row['Scholarship ID'] == scholarship_id:
                        applicants.append(row)
        if applicants:
            return render_template('applicant_search.html', applicants=applicants, scholarship_id=scholarship_id)
        else:
            return render_template('applicant_search.html', not_found=True)
    return render_template('applicant_search.html')

@app.route('/view_applicant/<int:index>')
def view_applicant(index):
    scholarship_id = request.args.get('scholarship_id')
    applicants = []
    if os.path.exists(applications_csv):
        with open(applications_csv, 'r', newline='') as file:
            reader = csv.DictReader(file)
            for row in reader:
                if row['Scholarship ID'] == scholarship_id:
                    applicants.append(row)
    if 0 <= index < len(applicants):
        return render_template('view_applicant.html', applicant=applicants[index])
    return render_template('view_applicant.html', applicant=None)
    
#function filter_applications used to filter applications
@app.route('/filter_applications', methods=['GET', 'POST'])
def filter_applications():
    filters = {}
    applications = []

    # Apply filtering logic if form is submitted
    if request.method == 'POST':
        filters = {field: request.form.get(field, '').strip() for field in application_fields}

    if os.path.exists(applications_csv):
        with open(applications_csv, newline='') as file:
            reader = csv.DictReader(file)
            for row in reader:
                match = True
                for field, value in filters.items():
                    if value and value.lower() not in row[field].lower():
                        match = False
                        break
                if match:
                    applications.append(row)

    return render_template('application_filter.html', applications=applications, filters=filters)

@app.route("/edit_application", methods=["GET", "POST"])
def edit_application():
    applicant_id = request.args.get("applicant_id")
    if not applicant_id:
        return "Missing applicant_id", 400

    applications = get_applications()
    application = next((a for a in applications if a["Applicant ID"] == applicant_id), None)

    if not application:
        return f"No application found with ID {applicant_id}", 404

    if request.method == "POST":
        # Update application fields from form data
        for field in [
            "Applicant First Name", "Applicant Last Name", "Applicant Pronoun",
            "Applicant ID", "Major", "Minor", "GPA", "Year", "Ethnicity",
            "Academic Achievements", "Financial Info", "Written Essay", "Work Experience"
        ]:
            form_field = field.replace(" ", "_").lower()
            application[field] = request.form.get(form_field, "")

        # Save all applications back to CSV
        with open(applications_csv, mode="w", newline='', encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=application.keys())
            writer.writeheader()
            writer.writerows(applications)

        return redirect(url_for("my_applications"))

    return render_template("application-form.html", application=application)

@app.route("/duplicate_application", methods=["POST"])
def duplicate_application():
    applicant_id = request.form.get("applicant_id")
    if not applicant_id:
        return "Missing applicant_id", 400

    applications = get_applications()
    original_app = next((a for a in applications if a["Applicant ID"] == applicant_id), None)

    if not original_app:
        return f"No application found with ID {applicant_id}", 404

    # Generate new unique Applicant ID
    existing_ids = {a["Applicant ID"] for a in applications}
    new_id = str(max([int(id) for id in existing_ids if id.isdigit()] + [100]) + 1)

    # Create a new copy of the application
    new_app = original_app.copy()
    new_app["Applicant ID"] = new_id
    applications.append(new_app)

    # Save back to CSV
    with open(applications_csv, mode="w", newline='', encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=new_app.keys())
        writer.writeheader()
        writer.writerows(applications)

    # Redirect to edit the new duplicate
    return redirect(url_for("edit_application", applicant_id=new_id))

@app.route("/scholarship_report/<scholarship_id>")
def scholarship_report(scholarship_id):
    all_matches = generate_ranked_list()
    filtered = [m for m in all_matches if m["Scholarship ID"] == scholarship_id]
    
    scholarship_name = filtered[0]["Scholarship Name"] if filtered else "Unknown"

    return render_template("scholarship-report.html",
                           scholarship_name=scholarship_name,
                           scholarship_id=scholarship_id,
                           applicants=filtered)

#application_fields used with filter_applications function
application_fields = [
    'Scholarship ID', 'Applicant First Name', 'Applicant Last Name', 'Applicant Pronoun', 'Applicant ID',
    'Applicant Net ID', 'Major', 'Minor', 'GPA', 'Year', 'Ethnicity', 'Academic Achievements',
    'Financial Info', 'Written Essay', 'Work Experience'
]

@app.route('/edit-scholarship')
def edit_scholarship():
    scholarships = []

    with open(scholarships_csv, newline='', encoding='utf-8') as csvfile:
        reader = csv.DictReader(csvfile)
        for row in reader:
            scholarships.append(row)

    return render_template('edit-scholarship-list.html', scholarships=scholarships)

@app.route('/edit-scholarship/<scholarship_id>', methods=['GET', 'POST'])
def edit_single_scholarship(scholarship_id):
    scholarships = []

    with open(scholarships_csv, newline='', encoding='utf-8') as csvfile:
        reader = csv.DictReader(csvfile)
        fieldnames = reader.fieldnames
        scholarships = list(reader)

    # Find the scholarship to edit
    scholarship = next((s for s in scholarships if s['Scholarship ID'] == scholarship_id), None)

    if not scholarship:
        return f"Scholarship with ID {scholarship_id} not found.", 404

    if request.method == 'POST':
        # Update scholarship with form data
        for field in fieldnames:
            scholarship[field] = request.form.get(field, '')

        # Write updated scholarships back to file
        with open(scholarships_csv, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(scholarships)

        return redirect('/edit-scholarship')

    return render_template('edit-single-scholarship.html', scholarship=scholarship)


def read_scholarships_from_csv():
    scholarships = []
    with open(scholarships_csv, newline='', encoding='utf-8') as csvfile:
        reader = csv.DictReader(csvfile)
        for row in reader:
            scholarships.append(row)
    return scholarships

def read_applicants_from_csv():
    applicants = []
    with open(applications_csv, newline='') as csvfile:
        reader = csv.DictReader(csvfile)
        for row in reader:
            full_name = f"{row['Applicant First Name']} {row['Applicant Last Name']}"
            applicant = {
                "Scholarship ID": row['Scholarship ID'],
                "Full Name": full_name,
                "Student ID": row["Applicant ID"],
                "Major": row["Major"],
                "Minor": row["Minor"],
                "GPA": row["GPA"],
                "Year": row["Year"],
                "Ethnicity": row["Ethnicity"],
                "Pronoun": row["Applicant Pronoun"],
                "Achievements": row["Academic Achievements"],
                "Financial Info": row["Financial Info"],
                "Essay": row["Written Essay"],
                "Work Experience": row["Work Experience"]
            }
            applicants.append(applicant)
    return applicants


@app.route('/scholarship-search', methods=["GET", "POST"])
def scholarship_search():
    query = request.form.get("query")
    scholarships = read_scholarships_from_csv()

    # Filter scholarships based on the query
    if query:
        scholarships = [scholarship for scholarship in scholarships if
                        query.lower() in scholarship["Name"].lower() or query.lower() in scholarship[
                            "Description"].lower()]

    return render_template('scholarship-search.html', scholarships=scholarships, query=query)

@app.route('/scholarship/admin/<name>')
def scholarship_detail_admin(name):
    decoded_name = urllib.parse.unquote(name)  # Decode name from URL
    scholarships_list = get_scholarships()
    selected_scholarship = next((sch for sch in scholarships_list if sch["Name"] == decoded_name), None)

    if not selected_scholarship:
        return "Scholarship not found", 404

    return render_template('scholarship-search-detail.html', scholarship=selected_scholarship)



@app.route('/applicant-search', methods=["GET", "POST"])
def applicant_search():
    query = request.form.get("query")
    applicants = read_applicants_from_csv()

    # Filter applicants based on the query
    if query:
        applicants = [
            applicant for applicant in applicants
            if query.lower() in applicant["Full Name"].lower()
            or query.lower() in applicant["Student ID"].lower()
            or query.lower() in applicant["Major"].lower()
        ]

    return render_template('applicant-search.html', applicants=applicants, query=query)


@app.route('/applicant/admin/<full_name>')
def applicant_detail_admin(full_name):
    decoded_name = urllib.parse.unquote(full_name)  # Decode name from URL
    applicants = read_applicants_from_csv()
    selected_applicant = next((a for a in applicants if a["Full Name"] == decoded_name), None)

    if not selected_applicant:
        return "Applicant not found", 404

    return render_template('applicant-search-detail.html', applicant=selected_applicant)

@app.route('/scholarships-apply')
def view_scholarships():
    scholarships = []
    try:
        with open(scholarships_csv, mode='r', newline='') as file:
            reader = csv.DictReader(file)
            for row in reader:
                scholarships.append({
                    'id': row.get('Scholarship ID'),
                    'name': row.get('Name'),
                    'amount': row.get('Amount'),
                    'description': row.get('Description'),
                    'deadline': row.get('Application Deadline')
                })
    except Exception as e:
        return f"Error reading scholarships: {str(e)}"

    return render_template('scholarships-apply.html', scholarships=scholarships)

if __name__ == '__main__':
    app.run(debug=True)
