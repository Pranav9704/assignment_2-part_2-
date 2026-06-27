"""
lld_classes.py
Low-Level Design: Student, Enrollment, and EnrollmentRepository
Tasks 2.3a and 2.3b

SOLID principles applied:
  S — Single Responsibility Principle (SRP)
  O — Open/Closed Principle (OCP)
  D — Dependency Inversion Principle (DIP)
"""

from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date
from typing import List, Optional


# =============================================================
# EnrollmentRepository Interface (Task 2.3b)
# =============================================================

class EnrollmentRepository(ABC):
    """
    Abstract interface for all Enrollment persistence operations.

    DEPENDENCY INVERSION PRINCIPLE (DIP):
    High-level modules (the Business Logic Layer, the Enrollment class)
    depend on this abstraction, not on a concrete database implementation.
    Concrete classes such as PostgresEnrollmentRepository or
    InMemoryEnrollmentRepository implement this interface, so the
    business layer is never coupled to a specific storage technology.
    Swapping the database engine requires only a new concrete class;
    the Enrollment business logic is untouched.
    """

    @abstractmethod
    def find_by_student(self, student_id: int) -> List["Enrollment"]:
        """Return all enrollment records for the given student."""
        ...

    @abstractmethod
    def find_by_course(self, course_code: str) -> List["Enrollment"]:
        """Return all enrollment records for the given course."""
        ...

    @abstractmethod
    def save(self, enrollment: "Enrollment") -> None:
        """Persist a new enrollment record."""
        ...

    @abstractmethod
    def delete(self, student_id: int, course_code: str) -> None:
        """Remove the enrollment record for (student_id, course_code)."""
        ...

    @abstractmethod
    def find_by_student_and_course(
        self, student_id: int, course_code: str
    ) -> Optional["Enrollment"]:
        """Return the enrollment for a specific student+course pair, or None."""
        ...


# =============================================================
# Enrollment Class (Task 2.3a)
# =============================================================

@dataclass
class Enrollment:
    """
    Represents a single enrollment of one student in one course.

    OPEN/CLOSED PRINCIPLE (OCP):
    Enrollment is open for extension but closed for modification.
    New enrollment subtypes (e.g., WaitlistedEnrollment,
    AuditEnrollment) extend this class rather than changing it,
    so existing code that works with Enrollment objects is unaffected.

    The class deliberately contains NO notification logic and NO
    database access — those responsibilities belong elsewhere
    (SRP and DIP respectively).
    """

    student_id: int          # FK → Students.student_id
    course_code: str         # FK → Courses.course_code
    marks_obtained: float    # 0.0 – 100.0; validated on assignment
    enrollment_year: int     # Calendar year of enrollment
    enrollment_date: date    # Exact date the record was created

    def is_passing(self, pass_threshold: float = 35.0) -> bool:
        """
        Return True if marks_obtained meets or exceeds pass_threshold.

        :param pass_threshold: Minimum marks required to pass (default 35.0).
        :return: bool
        """
        return self.marks_obtained >= pass_threshold

    def letter_grade(self) -> str:
        """
        Derive a letter grade from marks_obtained.

        :return: One of 'A', 'B', 'C', 'D', 'F'.
        """
        if self.marks_obtained >= 85:
            return "A"
        if self.marks_obtained >= 70:
            return "B"
        if self.marks_obtained >= 55:
            return "C"
        if self.marks_obtained >= 35:
            return "D"
        return "F"

    def update_marks(self, new_marks: float) -> None:
        """
        Update marks_obtained after validating the new value.

        :param new_marks: New marks value; must be between 0.0 and 100.0.
        :raises ValueError: If new_marks is outside the valid range.
        """
        if not (0.0 <= new_marks <= 100.0):
            raise ValueError(
                f"marks_obtained must be between 0 and 100; got {new_marks}."
            )
        self.marks_obtained = new_marks


@dataclass
class WaitlistedEnrollment(Enrollment):
    """
    Extension of Enrollment for students on a course waiting list.

    OPEN/CLOSED PRINCIPLE (OCP):
    This subtype adds wait-list-specific state (position, date added)
    without modifying the base Enrollment class.
    Existing code that handles Enrollment objects remains unchanged.
    """

    waitlist_position: int = 0          # Position in the queue (1 = first)
    waitlisted_date: Optional[date] = None  # Date the student was waitlisted

    def promote_to_enrolled(self) -> Enrollment:
        """
        Promote this waitlisted record to a full Enrollment.

        :return: A new Enrollment with the same core fields.
        """
        return Enrollment(
            student_id=self.student_id,
            course_code=self.course_code,
            marks_obtained=0.0,
            enrollment_year=self.enrollment_year,
            enrollment_date=date.today(),
        )


# =============================================================
# Student Class (Task 2.3a)
# =============================================================

@dataclass
class Student:
    """
    Represents a university student.

    SINGLE RESPONSIBILITY PRINCIPLE (SRP):
    Student is responsible only for holding and validating student
    data and querying enrollment state.  It contains NO methods for
    sending emails, writing to a database, or formatting HTTP
    responses — those belong in dedicated services or repositories.
    Adding or changing the email-notification strategy never requires
    touching this class.

    INTERFACE SEGREGATION (ISP) — implicit:
    The class exposes only student-relevant operations.  Notification,
    persistence, and authentication concerns are handled by separate
    components that accept a Student (or student_id) as input.
    """

    student_id: int                          # Surrogate PK
    student_name: str                        # Full name
    department_name: str                     # FK → Departments
    advisor_id: int                          # FK → Advisors
    enrollment_year: int                     # Year first enrolled
    email: str                               # University email address
    enrollments: List[Enrollment] = field(default_factory=list)

    def add_enrollment(self, enrollment: Enrollment) -> None:
        """
        Add an Enrollment to this student's local list.

        This does NOT persist the enrollment; persistence is the
        responsibility of EnrollmentRepository.save().

        :param enrollment: An Enrollment object for this student.
        :raises ValueError: If the enrollment's student_id does not match.
        """
        if enrollment.student_id != self.student_id:
            raise ValueError(
                f"Enrollment belongs to student {enrollment.student_id}, "
                f"not {self.student_id}."
            )
        self.enrollments.append(enrollment)

    def remove_enrollment(self, course_code: str) -> None:
        """
        Remove the enrollment for the given course_code from the local list.

        :param course_code: The course to drop.
        :raises ValueError: If no matching enrollment is found.
        """
        original_count = len(self.enrollments)
        self.enrollments = [
            e for e in self.enrollments if e.course_code != course_code
        ]
        if len(self.enrollments) == original_count:
            raise ValueError(
                f"Student {self.student_id} is not enrolled in {course_code}."
            )

    def get_enrollment(self, course_code: str) -> Optional[Enrollment]:
        """
        Return the Enrollment for course_code, or None if not enrolled.

        :param course_code: Target course code.
        :return: Enrollment or None.
        """
        for e in self.enrollments:
            if e.course_code == course_code:
                return e
        return None

    def average_marks(self) -> float:
        """
        Compute the average marks across all current enrollments.

        :return: Average as a float, or 0.0 if no enrollments exist.
        """
        if not self.enrollments:
            return 0.0
        return sum(e.marks_obtained for e in self.enrollments) / len(self.enrollments)

    def is_enrolled_in(self, course_code: str) -> bool:
        """
        Return True if the student has an active enrollment in course_code.

        :param course_code: The course to check.
        :return: bool
        """
        return any(e.course_code == course_code for e in self.enrollments)

    def passing_courses(self, pass_threshold: float = 35.0) -> List[Enrollment]:
        """
        Return a list of enrollments where marks meet the pass threshold.

        :param pass_threshold: Minimum marks to pass (default 35.0).
        :return: List of passing Enrollment objects.
        """
        return [e for e in self.enrollments if e.is_passing(pass_threshold)]


# =============================================================
# Example concrete repository (for demonstration only)
# =============================================================

class InMemoryEnrollmentRepository(EnrollmentRepository):
    """
    Concrete implementation of EnrollmentRepository that stores data
    in a plain Python dict.  Used for unit testing without a database.

    DIP: The Business Layer never imports this class directly;
    it receives an EnrollmentRepository reference via constructor
    injection, so this implementation can be replaced by a real
    database implementation without changing any business logic.
    """

    def __init__(self) -> None:
        # (student_id, course_code) → Enrollment
        self._store: dict[tuple[int, str], Enrollment] = {}

    def find_by_student(self, student_id: int) -> List[Enrollment]:
        return [e for (sid, _), e in self._store.items() if sid == student_id]

    def find_by_course(self, course_code: str) -> List[Enrollment]:
        return [e for (_, cc), e in self._store.items() if cc == course_code]

    def save(self, enrollment: Enrollment) -> None:
        key = (enrollment.student_id, enrollment.course_code)
        self._store[key] = enrollment

    def delete(self, student_id: int, course_code: str) -> None:
        key = (student_id, course_code)
        if key not in self._store:
            raise KeyError(f"No enrollment found for {key}.")
        del self._store[key]

    def find_by_student_and_course(
        self, student_id: int, course_code: str
    ) -> Optional[Enrollment]:
        return self._store.get((student_id, course_code))


# =============================================================
# Quick smoke test
# =============================================================

if __name__ == "__main__":
    repo: EnrollmentRepository = InMemoryEnrollmentRepository()

    student = Student(
        student_id=101,
        student_name="Aakash Patel",
        department_name="Computer Science",
        advisor_id=1,
        enrollment_year=2023,
        email="aakash.patel@university.edu",
    )

    enrollment = Enrollment(
        student_id=101,
        course_code="CS101",
        marks_obtained=78.0,
        enrollment_year=2023,
        enrollment_date=date(2023, 8, 1),
    )

    repo.save(enrollment)
    student.add_enrollment(enrollment)

    print(f"Student: {student.student_name}")
    print(f"Average marks: {student.average_marks()}")
    print(f"Letter grade for CS101: {enrollment.letter_grade()}")
    print(f"Passing CS101: {enrollment.is_passing()}")

    # Test OCP — WaitlistedEnrollment extends without modifying Enrollment
    waitlisted = WaitlistedEnrollment(
        student_id=102,
        course_code="CS101",
        marks_obtained=0.0,
        enrollment_year=2024,
        enrollment_date=date(2024, 8, 1),
        waitlist_position=3,
        waitlisted_date=date(2024, 7, 15),
    )
    promoted = waitlisted.promote_to_enrolled()
    print(f"\nPromoted from waitlist: student={promoted.student_id}, course={promoted.course_code}")
