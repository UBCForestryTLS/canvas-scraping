import requests
from datetime import datetime, timedelta
import csv
import re
import os
import logging
import html
import pytz
from docx import Document
from datetime import datetime
from zoneinfo import ZoneInfo
from dotenv import load_dotenv

load_dotenv()

logging.getLogger("pypdf").setLevel(logging.ERROR)



# Canvas API URL and account ID
BASE_URL = "https://canvas.ubc.ca"
TOP_LEVEL_ACCOUNT_ID = "1108"

# Authorization headers
headers = {
    'Authorization': f'Bearer {os.environ.get("ACCESS_TOKEN")}',
    'Content-Type': 'application/json'
}

TERM = os.environ.get("COURSE_TERM")

# File to save names of courses without a syllabus
FINAL_TABLE_FILENAME = f"scraped_finals_{TERM}.csv"

TIME_ZONE = ZoneInfo("America/Vancouver")

# Get all sub-accounts recursively
def get_sub_accounts(account_id):
    sub_accounts = []
    url = f"{BASE_URL}/api/v1/accounts/{account_id}/sub_accounts"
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
        url = f"{BASE_URL}/api/v1/accounts/{account_id}/courses?per_page=100&page={page}"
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

def get_announcements(course_id, start_date=None, end_date=None):
    """
    Fetch announcements containing "final exam" for a specific course.
    
    Args:
        course_id (int): Canvas course ID
        start_date (str): Start date in YYYY-MM-DD format (optional)
        end_date (str): End date in YYYY-MM-DD format (optional)
    """
    url = f"{BASE_URL}/api/v1/courses/{course_id}/discussion_topics"
    base_params = {
        'only_announcements': True,
        'per_page': 100,
        'order_by': 'posted_at'
    }
    
    # Add date filters if provided
    if start_date:
        base_params['start_time'] = f"{start_date}T00:00:00Z"
    if end_date:
        base_params['end_time'] = f"{end_date}T23:59:59Z"
    
    announcements = []
    
    try:
        while url:
            # Use base_params for all requests (including paginated ones)
            response = requests.get(url, headers=headers, params=base_params)
            response.raise_for_status()
            
            batch = response.json()
            announcements.extend(batch)
            
            # Check for next page
            links = response.headers.get('Link', '')
            url = None
            if 'rel="next"' in links:
                # Parse Link header to get next URL
                for link in links.split(','):
                    if 'rel="next"' in link:
                        url = link.split('<')[1].split('>')[0]
                        # Keep base_params for subsequent requests
                        break
                        
    except requests.exceptions.RequestException as e:
        print(f"Error fetching announcements for course {course_id}: {e}")
    
    # Apply client-side date filtering as backup
    if start_date or end_date:
        filtered_announcements = []
        for announcement in announcements:
            posted_date = announcement.get('posted_at')
            if not posted_date:
                continue
            
            try:
                # Convert posted date to comparable format (in local timezone)
                dt_utc = datetime.fromisoformat(posted_date.replace('Z', '+00:00'))
                # Convert to local date for comparison
                local_tz = pytz.timezone('America/Vancouver')  # UBC timezone
                dt_local = dt_utc.astimezone(local_tz)
                posted_dt = dt_local.date()
                
                # Check date range
                if start_date:
                    start_dt = datetime.strptime(start_date, '%Y-%m-%d').date()
                    if posted_dt < start_dt:
                        continue
                
                if end_date:
                    end_dt = datetime.strptime(end_date, '%Y-%m-%d').date()
                    if posted_dt > end_dt:
                        continue
                
                filtered_announcements.append(announcement)
                
            except (ValueError, TypeError):
                # If date parsing fails, include the announcement
                filtered_announcements.append(announcement)
        
        announcements = filtered_announcements

    filtered_announcements = []
    for announcement in announcements:
        if "final exam" in announcement.get('message').lower():
            filtered_announcements.append(announcement)
            
    announcements = filtered_announcements
    
    return announcements

def export_course_announcements(course_id, start_date=None, end_date=None, debug_dates=False):
    """Export announcements for a specific course."""
    # Get course info
    try:
        course_url = f"{BASE_URL}/api/v1/courses/{course_id}"
        response = requests.get(course_url, headers=headers)
        response.raise_for_status()
        course = response.json()
        course_name = course.get('name', f'Course {course_id}')
    except:
        course_name = f'Course {course_id}'
    
    print(f"Fetching announcements for: {course_name}")
    
    # Get announcements
    announcements = get_announcements(course_id, start_date, end_date)
    
    if not announcements:
        print("No announcements found.")
        return
    
    print(f"Found {len(announcements)} announcements")
    
    # Generate output filename if not provided
    safe_course_name = re.sub(r'[^\w\s-]', '', course_name)
    safe_course_name = re.sub(r'[-\s]+', '_', safe_course_name)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_file = f"{safe_course_name}_announcements_{timestamp}.docx"
    
    # Create Word document
    create_word_document(announcements, course_name, output_file)
    
    # Debug: Show first few announcement dates if requested
    if debug_dates and announcements:
        print("\nDate debugging (first 3 announcements):")
        for i, ann in enumerate(announcements[:3]):
            raw_date = ann.get('posted_at', 'No date')
            formatted_date = format_date(raw_date)
            print(f"  {ann.get('title', 'Untitled')[:50]}...")
            print(f"    Raw API date: {raw_date}")
            print(f"    Formatted:    {formatted_date}")
            print()

def format_date(date_string, timezone='America/Vancouver'):
    """
    Format ISO date string to readable format in specified timezone.
    
    Args:
        date_string (str): ISO format date string from Canvas API
        timezone (str): Target timezone (default: Vancouver for UBC)
    """
    if not date_string:
        return "No date"
    
    try:
        # Parse the datetime - Canvas API returns UTC times
        if date_string.endswith('Z'):
            # UTC format
            dt_utc = datetime.fromisoformat(date_string.replace('Z', '+00:00'))
        else:
            # Already has timezone info
            dt_utc = datetime.fromisoformat(date_string)
            if dt_utc.tzinfo is None:
                # Assume UTC if no timezone info
                dt_utc = dt_utc.replace(tzinfo=pytz.UTC)
        
        # Convert to Vancouver timezone
        vancouver_tz = pytz.timezone(timezone)
        dt_local = dt_utc.astimezone(vancouver_tz)
        
        return dt_local.strftime("%B %d, %Y at %I:%M %p %Z")
    except Exception as e:
        print(f"Date formatting error for '{date_string}': {e}")
        return date_string

def create_word_document(announcements, course_name, output_file):
    """Create Word document with announcements."""
    doc = Document()
    
    # Add title
    title = doc.add_heading(f'Announcements - {course_name}', 0)
    
    # Add generation info
    doc.add_paragraph(f'Generated on: {datetime.now().strftime("%B %d, %Y at %I:%M %p")}')
    doc.add_paragraph(f'Total announcements: {len(announcements)}')
    doc.add_paragraph('')  # Empty line
    
    # Add announcements
    for i, announcement in enumerate(announcements, 1):
        # Add announcement header
        header = doc.add_heading(f"{i}. {announcement.get('title', 'Untitled')}", level=1)
        
        # Add metadata
        author = announcement.get('author', {}).get('display_name', 'Unknown')
        posted_date = format_date(announcement.get('posted_at'))
        
        meta_para = doc.add_paragraph()
        meta_para.add_run('Author: ').bold = True
        meta_para.add_run(f"{author}\n")
        meta_para.add_run('Posted: ').bold = True
        meta_para.add_run(f"{posted_date}\n")
        
        if announcement.get('delayed_post_at'):
            delayed_date = format_date(announcement.get('delayed_post_at'))
            meta_para.add_run('Scheduled for: ').bold = True
            meta_para.add_run(f"{delayed_date}\n")
        
        # Add content
        content = clean_html_content(announcement.get('message', ''))
        if content:
            doc.add_paragraph(content)
        else:
            doc.add_paragraph('[No content]')
        
        # Add separator
        if i < len(announcements):
            doc.add_paragraph('_' * 50)
            doc.add_paragraph('')
    
    # Save document
    doc.save(output_file)
    print(f"Document saved as: {output_file}")


def clean_html_content(html_content):
        """Clean HTML content for Word document."""
        if not html_content:
            return ""
        
        # Decode HTML entities
        content = html.unescape(html_content)
        
        # Remove HTML tags but preserve basic formatting
        content = re.sub(r'<br\s*/?>', '\n', content)
        content = re.sub(r'<p[^>]*>', '\n', content)
        content = re.sub(r'</p>', '\n', content)
        content = re.sub(r'<[^>]+>', '', content)
        
        # Clean up extra whitespace
        content = re.sub(r'\n\s*\n', '\n\n', content)
        content = content.strip()
        
        return content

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
            names += str(instructor.get('name'))
            names += ", "
    return names.rstrip(", ")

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
                course_id = course['id']
                course_name = course['name']
                print(f"Searching for announcements in course: {course_name} (Course ID: {course_id})")
            
                # Get all exams in the course
                export_course_announcements(course_id)
                
                print("\n" + "="*80 + "\n")

    # Print the total number of courses searched

if __name__ == "__main__":
    main()
