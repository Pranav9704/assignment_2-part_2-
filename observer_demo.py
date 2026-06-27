"""
observer_demo.py
Observer Design Pattern — Marks Update Notification
Task 2.3d

Components:
  MarksUpdateNotifier  — Subject: holds a list of observers and notifies them.
  MarksObserver        — Abstract observer interface.
  EmailNotifier        — Concrete observer: sends an email on marks update.
  AuditLogNotifier     — Concrete observer: writes an audit log entry.

README section is at the bottom of this file (also duplicated in README.md).
"""

from __future__ import annotations
from abc import ABC, abstractmethod
from datetime import datetime
from typing import List


# =============================================================
# Observer Interface
# =============================================================

class MarksObserver(ABC):
    """
    Abstract base class for all marks-update observers.

    Every concrete observer must implement update(), which the subject
    calls whenever a student's marks change.
    """

    @abstractmethod
    def update(self, student_id: int, new_marks: float) -> None:
        """
        React to a marks-update event.

        :param student_id: The ID of the student whose marks changed.
        :param new_marks:  The new marks value (0.0 – 100.0).
        """
        ...


# =============================================================
# Concrete Observers
# =============================================================

class EmailNotifier(MarksObserver):
    """
    Observer that sends an email notification when marks are updated.

    In production this would call the Email Notification Service via
    its REST API or place a message on a queue.  Here it prints to
    stdout to demonstrate the notification without infrastructure.
    """

    def update(self, student_id: int, new_marks: float) -> None:
        """Send an email notification for the marks update."""
        print(
            f"[EmailNotifier] Sending email to student {student_id}: "
            f"your marks have been updated to {new_marks:.2f}."
        )


class AuditLogNotifier(MarksObserver):
    """
    Observer that records every marks change in the audit log.

    Keeps the Admin Panel decoupled from audit-log implementation details.
    The audit log service can be replaced or extended without modifying
    the Admin Panel or the EmailNotifier.
    """

    def __init__(self) -> None:
        # In-memory audit log for demonstration; replace with DB write.
        self._log: List[str] = []

    def update(self, student_id: int, new_marks: float) -> None:
        """Write an audit log entry for the marks update."""
        timestamp = datetime.utcnow().isoformat(timespec="seconds") + "Z"
        entry = (
            f"[AuditLogNotifier] {timestamp} — "
            f"Marks for student {student_id} updated to {new_marks:.2f}."
        )
        self._log.append(entry)
        print(entry)

    def get_log(self) -> List[str]:
        """Return all audit log entries (for inspection in tests)."""
        return list(self._log)


# =============================================================
# Subject (Notifier)
# =============================================================

class MarksUpdateNotifier:
    """
    Subject in the Observer pattern.

    The Admin Panel holds a reference to this notifier.  When admin
    code updates a student's marks it calls notify_all(), which
    propagates the event to every registered observer.

    The Admin Panel knows nothing about email sending or audit logging —
    it only knows the MarksUpdateNotifier interface.  Adding a new
    notification channel (e.g., SMS) requires only a new observer class
    and one call to register(); no Admin Panel code changes.
    """

    def __init__(self) -> None:
        self._observers: List[MarksObserver] = []

    def register(self, observer: MarksObserver) -> None:
        """
        Register an observer to receive marks-update events.

        :param observer: Any object that implements MarksObserver.
        """
        if observer not in self._observers:
            self._observers.append(observer)
            print(f"[MarksUpdateNotifier] Registered: {type(observer).__name__}")

    def deregister(self, observer: MarksObserver) -> None:
        """
        Remove an observer so it no longer receives updates.

        :param observer: The observer to remove.
        :raises ValueError: If the observer was not registered.
        """
        self._observers.remove(observer)  # raises ValueError if absent
        print(f"[MarksUpdateNotifier] Deregistered: {type(observer).__name__}")

    def notify_all(self, student_id: int, new_marks: float) -> None:
        """
        Notify every registered observer of a marks change.

        :param student_id: The student whose marks were updated.
        :param new_marks:  The new marks value.
        """
        print(
            f"\n[MarksUpdateNotifier] Notifying {len(self._observers)} observer(s) "
            f"— student {student_id}, new marks {new_marks:.2f}."
        )
        for observer in self._observers:
            observer.update(student_id, new_marks)

    def update_marks(self, student_id: int, new_marks: float) -> None:
        """
        Simulate the Admin Panel updating a student's marks.

        In production this method would:
          1. Call the database (via a repository) to persist the new marks.
          2. Call notify_all() to dispatch the event to observers.

        :param student_id: The student to update.
        :param new_marks:  The new marks value (0.0 – 100.0).
        :raises ValueError: If new_marks is outside [0, 100].
        """
        if not (0.0 <= new_marks <= 100.0):
            raise ValueError(f"Marks must be 0–100; got {new_marks}.")

        # --- Persist to database (simulated) ---
        print(
            f"\n[AdminPanel] Persisting marks update: "
            f"student={student_id}, marks={new_marks:.2f}"
        )

        # --- Notify all observers ---
        self.notify_all(student_id, new_marks)


# =============================================================
# Demonstration
# =============================================================

if __name__ == "__main__":
    # Create the subject
    notifier = MarksUpdateNotifier()

    # Create observers
    email_notifier = EmailNotifier()
    audit_log_notifier = AuditLogNotifier()

    # Register both observers
    notifier.register(email_notifier)
    notifier.register(audit_log_notifier)

    # Admin updates marks for student 101
    notifier.update_marks(student_id=101, new_marks=88.5)

    # Admin updates marks for student 102
    notifier.update_marks(student_id=102, new_marks=54.0)

    # Deregister the email notifier (e.g., student opted out of emails)
    print()
    notifier.deregister(email_notifier)

    # Only the audit log is notified this time
    notifier.update_marks(student_id=103, new_marks=71.0)

    # Show audit log
    print("\n--- Audit Log ---")
    for entry in audit_log_notifier.get_log():
        print(entry)


# =============================================================
# README section — Observer Pattern Rationale
# (also present in README.md)
# =============================================================
"""
Observer Pattern — Role in Keeping the Admin Panel Loosely Coupled

The Admin Panel's sole responsibility when updating marks is to persist
the change and announce that the change occurred.  It must not know
how that announcement is acted upon.

Without the Observer pattern, the Admin Panel would call
EmailService.send() and AuditLogService.write() directly.  Every new
notification channel (SMS, push notification, webhook) would require
modifying Admin Panel code, violating both SRP and OCP.

With the Observer pattern:
  - The Admin Panel holds a reference only to MarksUpdateNotifier.
  - EmailNotifier and AuditLogNotifier register themselves as observers.
  - When marks change, MarksUpdateNotifier.notify_all() calls
    observer.update() on each registered observer in turn.
  - Adding a new channel means writing a new observer class and calling
    register() — no Admin Panel code changes.
  - Removing a channel (e.g., a student opts out of emails) means calling
    deregister() at runtime — again, no Admin Panel changes.

This design satisfies:
  - SRP: the Admin Panel is responsible for business logic only;
    notification delivery is the observer's responsibility.
  - OCP: new observers extend the notification system without modifying
    the subject or existing observers.
  - DIP: the Admin Panel depends on the MarksObserver abstraction,
    not on concrete EmailNotifier or AuditLogNotifier classes.
"""
