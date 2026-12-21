import re
import os

# This script deletes scraped announcements files that are not in the COURSE_CODES list (to remove centrally-registered courses)

COURSE_CODES = """
BEST_V 301 101
BEST_V 302 101
BEST_V 400 101
BEST_V 402 101
BEST_V 404 101
CONS_V 210 101
CONS_V 302 101
CONS_V 327 101
CONS_V 440 101 / CONS_V 504C C_102
CONS_V 449C C_102
CONS_V 451 101
CONS_V 491 101
FOPR_V 264 101
FOPR_V 464 201
FRST_V 110 101 / LFS_V 110 101
FRST_V 411 / FRST_V 532F 101
FRST_V 422 101
FRST_V 439 101
FRST_V 475/FRST_V 575/APBI_V 475/PLNT_V 575 101
FRST_V 497 101
HGSE_V 320A A_610
HGSE_V 352 610
HGSE_V 355 610
HGSE_V 356 610
HGSE_V 357 611
HGSE_V 359 611
HGSE_V 383 610
HGSE_V 394 610
ILS_V 100 101
ILS_V 101 101
ILS_V 102 101
ILS_V 200 101
ILS_V 201 101
ILS_V 202 101
ILS_V 203 101
ILS_V 300 101
NRES_V 150 101 / NRES_V 150 102 / LFS_V 150 003
NRES_V 150 103/105
NRES_V 150 104
NRES_V 225 101
NRES_V 241 101
NRES_V 341 101
UFOR_V 200 101
UFOR_V 316 101
UFOR_V 402 101
UFOR_V 415 101
UFOR_V 444 101
WOOD_V 276 101
WOOD_V 386 101
WOOD_V 485 101 2026W1
WOOD_V 488 101
"""

codes = ["_".join(c.split()) for c in COURSE_CODES.splitlines() if c.strip()]

pattern = re.compile(
    r"(?<![A-Za-z0-9])(?:" + "|".join(map(re.escape, codes)) + r")(?![A-Za-z0-9])",
    re.IGNORECASE,
)

deleted = 0

for name in os.listdir(os.path.dirname(__file__)):
    path = os.path.join(os.path.dirname(__file__), name)
    if os.path.realpath(path) != os.path.realpath(__file__) and not "announcements_scraper" in name and not pattern.search(name):
        os.remove(path)
        print("Deleted" + name)
        deleted += 1
print(f"{deleted} files deleted")