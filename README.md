# Canvas Scraping Scripts
Python scripts to scrape midterm and syllabus data from Canvas
## Table of Contents

- [Syllabi Scraping](#syllabi-scraping)
    - [Limitations](#limitations)
    - [Access](#access)
- [Midterm Scraping](#midterm-scraping)
    - [Limitations](#limitations-1)
    - [Access](#access-1)
- [Final Scraping](#final-scraping)
    - [Limitations](#limitations-2)
    - [Access](#access-2)
- [Announcements Scraping](#announcements-scraping)
    - [Limitations](#limitations-3)
    - [Access](#access-3)
- [Setup](#setup)
- [Run](#run)

## Syllabi Scraping

The script downloads a syllabus for all courses under an admin account and stores them in a folder along with key datapoints:
- Whether or not the course has a syllabus
- Whether or not the syllabus has an AI statement (required)
- Whether or not the syllabus has an Academic Integrity statement (required)

This script gets syllabi and data from files in a Canvas course, using filename data. 

The script looks for keywords to get the AI and Academic Integrity data, and stores which keywords appear in the syllabus.


### Limitations

If a course does not have a file containing "syllabus," the script will not find a syllabus for that course. Syllabi will sometimes exist in HTML content on the Canvas page instead. In this case:
- Open the Canvas course and navigate to the Syllabus page
- Use `ctrl+p` to download the webpage as a pdf

The keywords for academic integrity might not indicate a full academic integrity statement per UBC guidelines[^1].

The keywords for AI might not indicate a full generative AI usage statement per UBC guidelines[^2].

[^1]: [UBC Academic Integrity Syllabus Statement Guidelines](https://academicintegrity.ubc.ca/academic-integrity-syllabus-statement/)
[^2]: [UBC CTLT Generative Artificial Intelligence Syllabus Language Considerations](https://ctlt.ubc.ca/resources/teaching/course-syllabus/developing-generative-ai-syllabus/)

### Access

The API token provided must include admin-level Canvas access for **all** FES courses in the catalog for the required term.

## Midterm Scraping

The script captures the following info for **each** midterm in a course:
- Course Code
- Term
- Course Title
- Year Level
- Instructor Names
- Midterm Assignment Name
- Whether or not the course has a midterm
- Midterm Date
- Midterm Time


This script gets assignment and quiz data from canvas to find the midterm date/time using a matching keyword.

The script captures the _most common_ midterm assignment time among student assignments as the date/time recorded.


### Limitations

If a course does not have a quiz or assignment containing "midterm," the script will not find a midterm for that course. Midterm assignments often are not created on Canvas before the date or even at all. In this case:
- Manually go to the course with a missing midterm and check the syllabus to see if there is a midterm for that course.
- Record the data manually in the table.

The script records midterm dates **outside** of the requested term. These midterms are relics of copied course data and should be discarded.

The script often flags demo midterms (often using ORCA or Respondus). These datapoints should be discarded.

### Access

The API token provided must include admin-level Canvas access for **all** FES courses in the catalog for the required term.

## Final Scraping

The script captures the following info for **each** final in a course:
- Course Code
- Term
- Course Title
- Year Level
- Instructor Names
- Midterm Assignment Name
- Whether or not the course has a midterm
- Midterm Date
- Midterm Time


This script gets assignment and quiz data from canvas to find the final date/time using a matching keyword.

The script captures the _most common_ final assignment/quiz time among student assignments as the date/time recorded.


### Limitations

If a course does not have a quiz or assignment containing "final," the script will not find a final for that course. Final assignments often are not created on Canvas before the date or even at all. In this case:
- Manually go to the course with a missing final and check the syllabus to see if there is a final for that course.
- Record the data manually in the table.

The script records final dates **outside** of the requested term. These finals are relics of copied course data and should be discarded.

The script often flags non-final exams (final assignments, final submissions, etc.). These datapoints should be discarded.


### Access

The API token provided must include admin-level Canvas access for **all** FES courses in the catalog for the required term.


## Announcements Scraping

The script captures all announcements for every course under the user's admin account.

This script scrapes all announcements, and can include the following filtering parameters:
- Announcements containing "final exam" (case insensitive)
- Start/End date window (announcements inside this window)

Relevant announcements for each course will be recorded in a corresponding Word doc with the filename containing the course code.

To delete announcements from irrelevant courses, use `delete_courses.py` to delete any files that are NOT referenced in the `COURSE_CODES` parameter.


### Limitations

This script may flag announcements that do not indicate a final exam (instructors name an assignment "final exam" or reference the fact that the course "does not have a final exam"). These datapoints should be disregarded.


### Access

The API token provided must include admin-level Canvas access for **all** FES courses in the catalog for the required term.


## Setup

1\. Clone the repo on your local machine

```bash
git clone https://github.com/UBCForestryTLS/catalog-data-extractor.git
```

2\. Change into the repo directory, create a virtual environment and activate it
```bash
cd catalog-data-extractor/
python -m venv venv/
source venv/bin/activate
# [Windows] source venv/Scripts/activate 
```

3\. Install the project dependendcies
```bash
pip install -r requirements.txt
```

4\. Create a `.env` file by copying `.env.example` and replace the placeholder values accordingly:
```bash
cp .env.example .env
```

| Environment Variable | Description | Possible Values |
| -------- | ----------- | --------------- |
| `ACCESS_TOKEN` | The Canvas API access token for an **admin** account. | Token String |
| `TERM` | The UBC term in which you want to recieve course data from. | `^(19\|20)\d{2}(S\|W[12])$`

## Run

To run the script, input the following into the terminal:
### Midterm Scraper
```bash
cd midterm_scraper
```

```bash
python midterm_scraper.py
```
### Syllabus Scraper
```bash
cd syllabus_scraper
```

```bash
python syllabus_scraper.py
```
### Final Scraper
```bash
cd final_scraper
```

```bash
python final_scraper.py
```

### Announcements Scraper
```bash
cd announcements_scraper
```

```bash
python final_scraper.py
```

After running the final scraper, insert courses WITHOUT a final into `COURSE_CODES` in delete_courses.py. Once these courses are recorded, run the delete_courses script:

```bash
python delete_courses.py
```