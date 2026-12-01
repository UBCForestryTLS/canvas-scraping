import requests
from datetime import datetime, timedelta
import csv
import re
import os
import logging
logging.getLogger("pypdf").setLevel(logging.ERROR)
from datetime import datetime
from zoneinfo import ZoneInfo
from dotenv import load_dotenv

load_dotenv()

# Canvas API URL and account ID
BASE_URL = "https://canvas.ubc.ca/api/v1"
TOP_LEVEL_ACCOUNT_ID = "1108"

# Authorization headers
headers = {'Authorization': f'Bearer {os.environ.get("ACCESS_TOKEN")}'}

TERM = os.environ.get("COURSE_TERM")

# File to save names of courses without a syllabus
MIDTERM_TABLE_FILENAME = f"scraped_midterms_{TERM}.csv"

TIME_ZONE = ZoneInfo("America/Vancouver")

# Get all sub-accounts recursively
def get_sub_accounts(account_id):
    sub_accounts = []
    url = f"{BASE_URL}/accounts/{account_id}/sub_accounts"
    response = requests.get(url, headers=headers, timeout=5)
    if response.status_code == 200:
        sub_accounts = response.json()
        for sub_account in sub_accounts:
            # Recursively get sub-accounts of each sub-account
            sub_accounts += get_sub_accounts(sub_account['id'])
    return sub_accounts

# Get all courses in a specific account with pagination
def get_courses_in_account(account_id):
    page = 1
    courses = []
    while True:
        url = f"{BASE_URL}/accounts/{account_id}/courses?per_page=100&page={page}"
        response = requests.get(url, headers=headers)
        if response.status_code == 200:
            page_courses = response.json()
            if not page_courses:
                break  # No more courses to fetch
            courses.extend(page_courses)
            page += 1
        else:
            break  # Error occurred, stop pagination
    return courses


# Get midterm exams from assignments in the course with pagination
def get_assignments_from_course(course_id):
    url = f"{BASE_URL}/courses/{course_id}/assignments"
    all_assignments = []
    
    while url:
        response = requests.get(url, headers=headers)
        if response.status_code == 200:
            assignments = response.json()
            all_assignments.extend(assignments)
            
            # Check for pagination
            if "next" in response.links:
                url = response.links["next"]["url"]
            else:
                break
        else:
            print(f"Failed to fetch assignments for course {course_id}. Response Data: {response.text}")
            break

    # Filter all assignments for 'midterm'
    midterm_assignments = []
    for a in all_assignments:
        if "midterm" in a['name'].lower() or "mid term" in a['name'].lower() or "mid-term" in a['name'].lower():
            a['title'] = a['name']
            midterm_assignments.append(a)
    return midterm_assignments

# Get midterm exams from quizzes in the course with pagination
def get_quizzes_from_course(course_id):
    url = f"{BASE_URL}/courses/{course_id}/quizzes"
    all_quizzes = []
    
    while url:
        response = requests.get(url, headers=headers)
        if response.status_code == 200:
            quizzes = response.json()
            all_quizzes.extend(quizzes)
            
            # Check for pagination
            if "next" in response.links:
                url = response.links["next"]["url"]
            else:
                break
        else:
            print(f"Failed to fetch quizzes for course {course_id}. Response Data: {response.text}")
            break
    # Filter all quizzes for 'midterm'
    all_quizzes = [
        a for a in all_quizzes 
        if "midterm" in a['title'].lower() or "mid term" in a['title'].lower()
        ]
    return all_quizzes

# Get the due date from an assignment or quiz
def get_due_date(midterm):
    # Get the due date from the object itself
    due_date = midterm.get("due_at")
    if due_date is None:
        # Check quiz overrides
        overrides = midterm.get("all_dates")
        if overrides:
            # Find most common due date for all students
            everyone = next((o for o in overrides if "everyone" in o["title"].lower()), None)
            if everyone is not None:
                most_common_due = everyone
            else:
                most_common_due = max(
                    (o for o in overrides if re.match(r"\d+", o["title"])),
                    key=lambda o: int(re.match(r"\d+", o["title"]).group()),
                    default=overrides[0],
                )
                # Get the due date for the most common override
                due_date = most_common_due.get("due_at")
                # Otherwise use the lock date of the override
                if due_date is None:
                    due_date = most_common_due.get("lock_at")
    # Default to the lock date
    if due_date is None:
        due_date = midterm.get("lock_at")
    return due_date


# Find and return a list of midterms with their due dates
def get_midterms_from_course(course_id):
    midterms = []
    quiz_midterms = get_quizzes_from_course(course_id)
    assignment_midterms = get_assignments_from_course(course_id)
    midterms.extend(quiz_midterms + assignment_midterms)

    if not midterms:
        return None

    return remove_duplicates(midterms)

def remove_duplicates(midterms):
    # Remove duplicate assignment names
    seen = set()
    unique_midterms = []
    for m in midterms:
        if 'cfa' in m['title'].lower():
            continue
        if m['title'] not in seen:
            seen.add(m['title'])
            unique_midterms.append({'title': m['title'], 'due_date': get_due_date(m)})
    # Remove midterms within 10 days of each other, keep empty due dates
    dated, undated = [], []
    for m in unique_midterms:
        if m.get('due_date'):
            dated.append(m)
        else:
            undated.append(m)
    parsed = sorted(
        ((datetime.fromisoformat(o['due_date']), o) for o in dated),
        key=lambda t: t[0],
    )
    spaced_midterms = []
    last = None    
    for d, o in parsed:
        if last is None or d - last >= timedelta(days=4):
            o['time'] = format_time(o['due_date'])
            o['due_date'] = format_date(o['due_date'])
            spaced_midterms.append(o)
            last = d
    return spaced_midterms + undated

def format_date(time):
    if time is not None:
        return datetime.fromisoformat(time).astimezone(TIME_ZONE).date()
    return None

def format_time(time):
    if time is not None:
        return datetime.fromisoformat(time).astimezone(TIME_ZONE).time()
    return None

def get_instructors(course_id):
    url = f"{BASE_URL}/courses/{course_id}/users"
    params = {
        "enrollment_type[]": "teacher",
        "include[]": "email"
    }
    instructors = []

    while url:
        response = requests.get(url, headers=headers, params=params)
        instructors.extend(response.json())
        url = response.links.get("next", {}).get("url")
        params = None
    names = ""
    if instructors:
        for instructor in instructors:
            names += str(instructor.get('sortable_name'))
            names += "\n"
    return names.rstrip("\n")

def remove_term(course_code):
    """Removed Term from course code to isolate"""
    return course_code.rsplit(' ', 1)[0]

def get_year(course_code):
    """Get year from course code"""
    n = re.search(r"\d", course_code)
    return n.group() if n else ""
    

# Main function to get the latest syllabus for all courses in the main account and sub-accounts
def main():
    # Start with the top-level account (faculty)
    accounts = [{'id': TOP_LEVEL_ACCOUNT_ID, 'name': 'TOP-LEVEL'}]
    #accounts = []

    # Get all sub-accounts recursively
    sub_accounts = get_sub_accounts(TOP_LEVEL_ACCOUNT_ID)
    accounts += sub_accounts

    # Initialize counters
    total_courses_searched = 0
    courses_with_midterms = 0
    rows = []

    # For each account (top-level and sub-accounts), retrieve courses and syllabi
    for account in accounts:
        account_id = account['id']
        account_name = account.get('name', 'Unnamed Account')
        print(f"Fetching courses for account: {account_name} (ID: {account_id})")
    
        courses = get_courses_in_account(account_id)
        for course in courses:
            course_code = course.get('course_code', '')
            
            # Check if the course code contains TERM
            if TERM in course_code:
                course_code_trimmed = remove_term(course_code)
                course_id = course['id']
                course_name = course['name']
                year_level = get_year(course_code_trimmed)
                total_courses_searched += 1
                print(f"Searching midterms in course: {course_name} (Course ID: {course_id})")
                instructors = get_instructors(course_id)
                if instructors != "":
                    count = instructors.count("\n") + 1
                    print(f"Found {count} instructors in the course")
                else:
                    print(f"Unable to find an instructor in the course")
                
                # Get all exams in the course
                midterms = get_midterms_from_course(course_id)
                if midterms:
                        courses_with_midterms += 1
                        print(f"Found {len(midterms)} midterms in course: {course_name}")
                        for midterm in midterms:
                            print(midterm.get("title"))
                            rows.append({
                                "Course": course_code_trimmed,
                                "Term": TERM,
                                "Title": course_name,
                                "Year Level": year_level,
                                "Instructor Names": instructors,
                                "Assignment Name": midterm.get("title"),
                                "Midterm?": "Yes",
                                "Date": midterm.get("due_date"),
                                "Time": midterm.get("time"),
                            })
                else:
                    print(f"No midterm found for course: {course_code_trimmed}")
                    rows.append({
                        "Course": course_code_trimmed,
                        "Term": TERM,
                        "Title": course_name,
                        "Year Level": year_level,
                        "Instructor Names": instructors,
                        "Assignment Name": "",
                        "Midterm?": "No",
                        "Date": "",
                        "Time": "",
                    })
                
                print("\n" + "="*80 + "\n")

    # Print the total number of courses searched
    print(f"Total number of courses searched: {total_courses_searched}")
    print(f"Total number of courses with midterms found: {courses_with_midterms}")
    print(f"Total number of courses missing a midterm: {total_courses_searched - courses_with_midterms}")
    with open(MIDTERM_TABLE_FILENAME, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["Course", "Term", "Title", "Year Level", "Instructor Names", "Assignment Name", "Midterm?", "Date", "Time"])
            writer.writeheader()
            writer.writerows(rows)

if __name__ == "__main__":
    main()
