import requests
import os
import csv
import re
from docx import Document
from pathlib import Path
from pypdf import PdfReader
import logging
logging.getLogger("pypdf").setLevel(logging.ERROR)
from dotenv import load_dotenv

load_dotenv()

# Canvas API URL and account ID
BASE_URL = "https://canvas.ubc.ca/api/v1"
TOP_LEVEL_ACCOUNT_ID = "1108"

# Authorization headers
headers = {'Authorization': f'Bearer {os.environ.get("ACCESS_TOKEN")}'}

TERM = os.environ.get("COURSE_TERM")
# Directory where files will be saved
SCRIPT_DIR = Path(__file__).resolve().parent
DOWNLOAD_DIR = SCRIPT_DIR / f"downloaded_syllabi_{TERM}"
DOWNLOAD_DIR.mkdir(exist_ok=True)
SYLLABUS_TABLE_FILENAME = SCRIPT_DIR / f"scraped_syllabi_{TERM}.csv"

# Get all sub-accounts recursively
def get_sub_accounts(account_id):
    sub_accounts = []
    url = f"{BASE_URL}/accounts/{account_id}/sub_accounts"
    response = requests.get(url, headers=headers, timeout=5)
    # print(response)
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

# Download a file from the given URL
def download_file(file_url, file_name):
    response = requests.get(file_url, headers=headers)
    if response.status_code == 200:
        with open(os.path.join(DOWNLOAD_DIR, file_name), 'wb') as f:
            f.write(response.content)
        print(f"Downloaded: {file_name}")
        return True
    else:
        print(f"Failed to download: {file_name}")
        return False

# Get files from the course with pagination
def get_files_from_course(course_id):
    page = 1
    files = []
    while True:
        url = f"{BASE_URL}/courses/{course_id}/files?per_page=100&page={page}"
        response = requests.get(url, headers=headers)
        if response.status_code == 200:
            page_files = response.json()
            if not page_files:
                break  # No more files to fetch
            files.extend(page_files)
            page += 1
        else:
            break  # Error occurred, stop pagination
    return files

# Find the latest file that contains "syllabus" in the filename
def find_latest_syllabus_file(files):
    # Filter files that contain "syllabus" in the filename
    syllabus_files = [file for file in files if "syllabus" in file['display_name'].lower()]
    
    if not syllabus_files:
        return None
    
    # Sort files by created_at to find the latest one
    latest_file = max(syllabus_files, key=lambda f: f['created_at'])
    return latest_file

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


def load_pdf(filepath):
    """Extract text from a PDF file."""
    reader = PdfReader(filepath)
    pages_text = ""
    for pageNum in range(reader.get_num_pages()):
        page = reader.pages[pageNum]
        pages_text += " "+ page.extract_text()
    print(f"Parsed '{len(pages_text.split())}' words from '{filepath}'")
    return pages_text

def load_docx(filepath):
    """Extract text from a .docx file."""
    doc = Document(filepath)
    paragraphs_text = ""
    for p in doc.paragraphs:
        paragraphs_text += " " + p.text
    print(f"Parsed '{len(paragraphs_text.split())}' words from '{filepath}'")
    return paragraphs_text

def load_document(filepath):
    """Route to the right loader based on file extension."""
    ext = os.path.splitext(filepath)[1].lower()
    if ext == ".pdf":
        return load_pdf(filepath)
    elif ext == ".docx":
        return load_docx(filepath)
    else:
        print (f"{filepath} has unsupported file type: {ext}. Skipped")
        return ""

def find_ai_statement(syllabus):
    """Searches a string for keywords used in a generative AI statement."""
    keywords = [
        r'\bAI\b',
        r'generative ai',
        r'genai',
        r'gen ai',
        r'large language model',
        r'\bllm\b',
        r'chatgpt',
        r'\bgpt\b',
        r'artificial intelligence',
        r'machine learning'
    ]
    ai_pattern = re.compile(keywords[0])
    other_patterns = re.compile('|'.join(keywords[1:]), re.IGNORECASE)
    match = other_patterns.search(syllabus) or ai_pattern.search(syllabus)
    if match:
        return match.group()
    else:
        return None

def find_academic_integrity_statement(syllabus):
    """Searches a string for keywords used in a generative AI statement."""
    keywords = [
        r'academic integrity',
        r'academic misconduct',
        r'integrity',
        r'misconduct',
        r'cheating',
        r'plagiarism'
    ]
    integrity_patterns = re.compile('|'.join(keywords), re.IGNORECASE)
    match = integrity_patterns.search(syllabus)
    if match:
        return match.group()
    else:
        return None

def remove_term(course_code):
    """Removed Term from course code to isolate"""
    return course_code.rsplit(' ', 1)[0]
    

# Main function to get the latest syllabus for all courses in the main account and sub-accounts
def main():
    # Start with the top-level account (faculty)
    accounts = [{'id': TOP_LEVEL_ACCOUNT_ID, 'name': 'Top Level Account'}]

    # Get all sub-accounts recursively
    sub_accounts = get_sub_accounts(TOP_LEVEL_ACCOUNT_ID)
    accounts += sub_accounts

    # Initialize counters
    total_courses_searched = 0
    syllabi_downloaded = 0
    missing_ai_count = 0
    missing_integrity_count = 0
    rows = []
    dir = Path(__file__).parent / DOWNLOAD_DIR

    # For each account (top-level and sub-accounts), retrieve courses and syllabi
    for account in accounts:
        account_id = account['id']
        account_name = account.get('name', 'Unnamed Account')
        print(f"Fetching courses for account: {account_name} (ID: {account_id})")
    
        courses = get_courses_in_account(account_id)
        for course in courses:
            course_id = course['id']
            course_name = course['name']
            course_code = course.get('course_code', '')
            
            # Check if the course code contains TERM
            if TERM in course_code:
                instructors = get_instructors(course_id)
                if instructors != "":
                    count = instructors.count("\n") + 1
                    print(f"Found {count} instructors in course: {course_code}")
                else:
                    print(f"Unable to find an instructor in course: {course_code}")
                
                print(f"Searching files in course: {course_name} (Course ID: {course_id})")
                # Increment the counter for each course processed
                total_courses_searched += 1
                
                # Get all files in the course
                files = get_files_from_course(course_id)
                
                # Find the latest file that contains "syllabus"
                latest_syllabus_file = find_latest_syllabus_file(files)

                course_code_trimmed = remove_term(course_code)
                if latest_syllabus_file:
                    file_url = latest_syllabus_file['url']
                    file_name = re.sub(r'[\\/:*?"<>|]', "-", course_code) + os.path.splitext(latest_syllabus_file['filename'])[1]
                    if download_file(file_url, file_name):
                        syllabi_downloaded += 1
                        docString = load_document(dir / file_name)
                        ai_match = find_ai_statement(docString)
                        if ai_match:
                            print(f"Found AI statement in {course_code_trimmed} matching: \"{ai_match}\".")
                        else:
                            print(f"No AI statement found in {course_code_trimmed}.")
                        integrity_match = find_academic_integrity_statement(docString)
                        if integrity_match:
                            print(f"Found Acadamic Integrity statement in {course_code_trimmed} matching: \"{integrity_match}\".")
                        else:
                            print(f"No Acadamic Integrity statement found in {course_code_trimmed}.")
                        ai_value = ai_match if ai_match else "EMPTY"
                        integrity_value = integrity_match if integrity_match else "EMPTY"
                        if ai_value == "EMPTY":
                            missing_ai_count += 1
                        if integrity_value == "EMPTY":
                            missing_integrity_count += 1
                        rows.append({
                            "Course": course_code_trimmed,
                            "Term": TERM,
                            "Instructor Names": instructors,
                            "Syllabus Filename": file_name,
                            "Syllabus?": "Yes",
                            "AI Statement?": ai_value,
                            "Academic Integrity Statement?": integrity_value,
                        })
                else:
                    print(f"No syllabus file found for course: {course_code_trimmed}")
                    rows.append({
                        "Course": course_code_trimmed,
                        "Term": TERM,
                        "Instructor Names": instructors,
                        "Syllabus Filename": "",
                        "Syllabus?": "No",
                        "AI Statement?": "",
                        "Academic Integrity Statement?": "",
                    })
                
                print("\n" + "="*80 + "\n")

    # Print the total number of courses searched
    print(f"Total number of courses searched: {total_courses_searched}")
    print(f"Total number of syllabi downloaded: {syllabi_downloaded}")
    print(f"Total number of courses missing an AI statement: {missing_ai_count}")
    print(f"Total number of courses missing an Academic Integrity statement: {missing_integrity_count}")
    with open(SYLLABUS_TABLE_FILENAME, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["Course", "Term", "Instructor Names", "Syllabus Filename", "Syllabus?", "AI Statement?", "Academic Integrity Statement?"])
            writer.writeheader()
            writer.writerows(rows)

if __name__ == "__main__":
    main()
