"""A small fixed dataset that stands in for the academic commands (spec section 13) when TAC runs.

Contract (confirmed by the project owner for Phase 3):
  SEARCH_UNIVERSITY(TEXT location) -> NUM   prints the universities in that location, one per line;
                                            returns how many
  FIND_COURSE(TEXT name)           -> NUM   prints the universities that offer the course; returns how many
  FIND_SCHOLARSHIP(TEXT category)  -> NUM   prints the scholarships of that category; returns how many
  CHECK_ELIGIBILITY(marks, minimum) -> FLAG marks GE minimum; prints nothing
An unknown key prints "No matches" and returns 0. Keys are matched without regard to case.
"""
from __future__ import annotations

UNIVERSITIES: dict[str, list[str]] = {
    "pakistan": ["National University of Sciences and Technology",
                 "Lahore University of Management Sciences",
                 "FAST National University"],
    "uk": ["University of Oxford", "University of Cambridge"],
    "usa": ["Massachusetts Institute of Technology", "Stanford University"],
}

COURSES: dict[str, list[str]] = {
    "computer science": ["FAST National University: BS Computer Science",
                         "National University of Sciences and Technology: BS Computer Science"],
    "electrical engineering": ["National University of Sciences and Technology: BE Electrical Engineering"],
    "business": ["Lahore University of Management Sciences: BSc Management Science"],
}

SCHOLARSHIPS: dict[str, list[str]] = {
    "merit": ["HEC Merit Scholarship", "University Dean's List Award"],
    "need": ["Ehsaas Undergraduate Scholarship"],
}


def _listing(table: dict[str, list[str]], key: str, out: list[str]) -> int:
    rows = table.get(str(key).strip().lower())
    if not rows:
        out.append("No matches")
        return 0
    out.extend(rows)
    return len(rows)


def run_command(name: str, args: list, out: list[str]):
    """Run one academic command with its argument values; printed lines are appended to `out`."""
    if name == "SEARCH_UNIVERSITY":
        return _listing(UNIVERSITIES, args[0], out)
    if name == "FIND_COURSE":
        return _listing(COURSES, args[0], out)
    if name == "FIND_SCHOLARSHIP":
        return _listing(SCHOLARSHIPS, args[0], out)
    if name == "CHECK_ELIGIBILITY":
        return args[0] >= args[1]
    raise ValueError(f"unknown academic command {name}")


ACADEMIC_COMMANDS = ("SEARCH_UNIVERSITY", "FIND_COURSE", "FIND_SCHOLARSHIP", "CHECK_ELIGIBILITY")
