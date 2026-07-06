"""
lld_classes.py
Low-level design for Student, Enrollment, and EnrollmentRepository
Tasks 2.3a and 2.3b

SOLID principles touched on here:
  S - Single Responsibility (Student)
  O - Open/Closed (Enrollment / WaitlistedEnrollment)
  D - Dependency Inversion (EnrollmentRepository)
"""

from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date
from typing import List, Optional


# =============================================================
# EnrollmentRepository interface (Task 2.3b)
# =============================================================

class EnrollmentRepository(ABC):
    """
    Abstract interface for anything that needs to save/load Enrollments.

    This is the DIP piece: the business logic layer (and Enrollment
    itself) only ever talks to this interface, never to a concrete
    database class directly. Something like PostgresEnrollmentRepository
    or InMemoryEnrollmentRepository just implements this, so swapping
    the storage backend later means writing one new class - nothing
    in the business logic has to change.
    """

    @abstractmethod
    def find_by_student(self, student_id: int) -> List["Enrollment"]:
        """All enrollment records for a given student."""
        ...

    @abstractmethod
    def find_by_course(self, course_code: str) -> List["Enrollment"]:
        """All enrollment records for a given course."""
        ...

    @abstractmethod
    def save(self, enrollment: "Enrollment") -> None:
        """Persist a new enrollment record."""
        ...

    @abstractmethod
    def delete(self, student_id: int, course_code: str) -> None:
        """Remove the enrollment for (student_id, course_code)."""
        ...

    @abstractmethod
    def find_by_student_and_course(
        self, student_id: int, course_code: str
    ) -> Optional["Enrollment"]:
        """Get the enrollment for one specific student+course pair, if it exists."""
        ...


# =============================================================
# Enrollment class (Task 2.3a)
# =============================================================

@dataclass
class Enrollment:
    """
    A single student's enrollment in a single course.

    This is the OCP example: Enrollment is meant to stay closed for
    modification, and new variants (WaitlistedEnrollment, maybe an
    AuditEnrollment down the line) just extend it instead of changing
    it. That way anything already written against Enrollment keeps
    working no matter what gets added on top.

    On purpose, there's no notification logic and no database code
    in here - that stuff lives elsewhere (that's the SRP/DIP side of
    things).
    """

    student_id: int          # FK -> Students.student_id
    course_code: str         # FK -> Courses.course_code
    marks_obtained: float    # 0.0-100.0, checked whenever it's set
    enrollment_year: int     # calendar year of enrollment
    enrollment_date: date    # date the record was actually created

    def is_passing(self, pass_threshold: float = 35.0) -> bool:
        """
        Check whether marks_obtained clears the pass threshold.

        :param pass_threshold: minimum marks needed to pass (35.0 by default).
        :return: bool
        """
        return self.marks_obtained >= pass_threshold

    def letter_grade(self) -> str:
        """
        Work out a letter grade from marks_obtained.

        :return: one of 'A', 'B', 'C', 'D', 'F'.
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
        Update marks_obtained, after checking the new value is valid.

        :param new_marks: new marks value, must be 0.0-100.0.
        :raises ValueError: if new_marks falls outside that range.
        """
        if not (0.0 <= new_marks <= 100.0):
            raise ValueError(
                f"marks_obtained must be between 0 and 100; got {new_marks}."
            )
        self.marks_obtained = new_marks


@dataclass
class WaitlistedEnrollment(Enrollment):
    """
    Enrollment variant for students sitting on a course waitlist.

    Adds the waitlist-specific fields (position, date added) without
    touching anything in the base Enrollment class - the OCP example
    in action. Any existing code written for Enrollment objects doesn't
    need to know or care that this subclass exists.
    """

    waitlist_position: int = 0          # position in the queue (1 = first)
    waitlisted_date: Optional[date] = None  # date the student got waitlisted

    def promote_to_enrolled(self) -> Enrollment:
        """
        Turn this waitlisted record into a full Enrollment.

        :return: a fresh Enrollment carrying over the core fields.
        """
        return Enrollment(
            student_id=self.student_id,
            course_code=self.course_code,
            marks_obtained=0.0,
            enrollment_year=self.enrollment_year,
            enrollment_date=date.today(),
        )


# =============================================================
# Student class (Task 2.3a)
# =============================================================

@dataclass
class Student:
    """
    A university student.

    This is the SRP example: Student just holds student data and
    answers questions about enrollment state. It doesn't send emails,
    touch the database, or format an HTTP response - those live in
    their own services/repositories. So if the notification approach
    changes later, this class never has to.

    Interface-wise, it only exposes student-relevant operations.
    Anything to do with notifications, persistence, or auth is
    handled by separate pieces that just take a Student (or a
    student_id) as input.
    """

    student_id: int                          # surrogate PK
    student_name: str                        # full name
    department_name: str                     # FK -> Departments
    advisor_id: int                          # FK -> Advisors
    enrollment_year: int                     # year first enrolled
    email: str                               # university email
    enrollments: List[Enrollment] = field(default_factory=list)

    def add_enrollment(self, enrollment: Enrollment) -> None:
        """
        Add an Enrollment to this student's local list.

        Doesn't persist anything - saving is EnrollmentRepository's job.

        :param enrollment: an Enrollment belonging to this student.
        :raises ValueError: if the enrollment's student_id doesn't match.
        """
        if enrollment.student_id != self.student_id:
            raise ValueError(
                f"Enrollment belongs to student {enrollment.student_id}, "
                f"not {self.student_id}."
            )
        self.enrollments.append(enrollment)

    def remove_enrollment(self, course_code: str) -> None:
        """
        Drop the enrollment for course_code from the local list.

        :param course_code: the course to remove.
        :raises ValueError: if the student isn't enrolled in it.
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
        Look up the Enrollment for course_code, or None if not enrolled.

        :param course_code: course to look for.
        :return: Enrollment or None.
        """
        for e in self.enrollments:
            if e.course_code == course_code:
                return e
        return None

    def average_marks(self) -> float:
        """
        Average marks across all current enrollments.

        :return: the average, or 0.0 if there are no enrollments.
        """
        if not self.enrollments:
            return 0.0
        return sum(e.marks_obtained for e in self.enrollments) / len(self.enrollments)

    def is_enrolled_in(self, course_code: str) -> bool:
        """
        Whether the student currently has an enrollment in course_code.

        :param course_code: course to check.
        :return: bool
        """
        return any(e.course_code == course_code for e in self.enrollments)

    def passing_courses(self, pass_threshold: float = 35.0) -> List[Enrollment]:
        """
        Enrollments where the marks clear the pass threshold.

        :param pass_threshold: minimum passing marks (35.0 by default).
        :return: list of passing Enrollment objects.
        """
        return [e for e in self.enrollments if e.is_passing(pass_threshold)]


# =============================================================
# Example concrete repository (just for demo purposes)
# =============================================================

class InMemoryEnrollmentRepository(EnrollmentRepository):
    """
    A version of EnrollmentRepository that just keeps everything in a
    plain dict - handy for unit tests where you don't want a real
    database around.

    The business layer never imports this directly - it gets an
    EnrollmentRepository handed to it via the constructor, so this
    can be swapped for a real database-backed version later without
    touching any business logic.
    """

    def __init__(self) -> None:
        # (student_id, course_code) -> Enrollment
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

    # quick OCP check - WaitlistedEnrollment extends Enrollment without changing it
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
