"""
observer_demo.py
Observer pattern - marks update notifications
Task 2.3d

Pieces:
  MarksUpdateNotifier  - the subject: keeps a list of observers and pings them
  MarksObserver        - abstract observer interface
  EmailNotifier        - concrete observer, sends an email on a marks update
  AuditLogNotifier     - concrete observer, writes an audit log entry

The write-up on why this pattern makes sense here is at the bottom of
the file (also in README.md).
"""

from __future__ import annotations
from abc import ABC, abstractmethod
from datetime import datetime
from typing import List


# =============================================================
# Observer interface
# =============================================================

class MarksObserver(ABC):
    """
    Base class for anything that wants to know when marks change.

    Every observer just needs update() - that's what the subject
    calls whenever a student's marks get updated.
    """

    @abstractmethod
    def update(self, student_id: int, new_marks: float) -> None:
        """
        Handle a marks-update event.

        :param student_id: whose marks changed.
        :param new_marks:  the new value (0.0-100.0).
        """
        ...


# =============================================================
# Concrete observers
# =============================================================

class EmailNotifier(MarksObserver):
    """
    Sends an email when marks get updated.

    In a real system this would hit the Email Notification Service's
    REST API or drop a message on a queue. Here it just prints, so the
    behavior's visible without needing actual infrastructure.
    """

    def update(self, student_id: int, new_marks: float) -> None:
        """Send an email notification for the marks update."""
        print(
            f"[EmailNotifier] Sending email to student {student_id}: "
            f"your marks have been updated to {new_marks:.2f}."
        )


class AuditLogNotifier(MarksObserver):
    """
    Logs every marks change to the audit trail.

    Keeps the Admin Panel from having to know anything about how
    the audit log actually works - it can be swapped out or extended
    later without touching Admin Panel or EmailNotifier code.
    """

    def __init__(self) -> None:
        # in-memory for the demo, would be a DB write in practice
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
        """Return all audit log entries (handy for checking things in tests)."""
        return list(self._log)


# =============================================================
# Subject (the notifier)
# =============================================================

class MarksUpdateNotifier:
    """
    The subject side of the Observer pattern.

    Admin Panel code holds onto one of these. Whenever it updates a
    student's marks, it calls notify_all(), and this fans the event
    out to whoever's registered.

    The Admin Panel doesn't know or care about email sending or audit
    logging - it just knows about this notifier. Adding something new,
    like SMS notifications, is just a new observer class plus a call
    to register() - nothing in the Admin Panel needs to change.
    """

    def __init__(self) -> None:
        self._observers: List[MarksObserver] = []

    def register(self, observer: MarksObserver) -> None:
        """
        Register an observer to start receiving marks-update events.

        :param observer: anything implementing MarksObserver.
        """
        if observer not in self._observers:
            self._observers.append(observer)
            print(f"[MarksUpdateNotifier] Registered: {type(observer).__name__}")

    def deregister(self, observer: MarksObserver) -> None:
        """
        Stop sending updates to an observer.

        :param observer: the observer to remove.
        :raises ValueError: if it wasn't registered in the first place.
        """
        self._observers.remove(observer)  # raises ValueError if it's not there
        print(f"[MarksUpdateNotifier] Deregistered: {type(observer).__name__}")

    def notify_all(self, student_id: int, new_marks: float) -> None:
        """
        Push a marks-change event out to every registered observer.

        :param student_id: whose marks changed.
        :param new_marks:  the new value.
        """
        print(
            f"\n[MarksUpdateNotifier] Notifying {len(self._observers)} observer(s) "
            f"— student {student_id}, new marks {new_marks:.2f}."
        )
        for observer in self._observers:
            observer.update(student_id, new_marks)

    def update_marks(self, student_id: int, new_marks: float) -> None:
        """
        Stand-in for the Admin Panel actually updating a student's marks.

        In production this would:
          1. Save the new marks via a repository/database call.
          2. Call notify_all() to let observers know.

        :param student_id: student being updated.
        :param new_marks:  new marks value (0.0-100.0).
        :raises ValueError: if new_marks isn't in [0, 100].
        """
        if not (0.0 <= new_marks <= 100.0):
            raise ValueError(f"Marks must be 0–100; got {new_marks}.")

        # --- pretend to save to the database ---
        print(
            f"\n[AdminPanel] Persisting marks update: "
            f"student={student_id}, marks={new_marks:.2f}"
        )

        # --- let everyone registered know ---
        self.notify_all(student_id, new_marks)


# =============================================================
# Demo
# =============================================================

if __name__ == "__main__":
    # set up the subject
    notifier = MarksUpdateNotifier()

    # set up the observers
    email_notifier = EmailNotifier()
    audit_log_notifier = AuditLogNotifier()

    # register both
    notifier.register(email_notifier)
    notifier.register(audit_log_notifier)

    # admin updates student 101's marks
    notifier.update_marks(student_id=101, new_marks=88.5)

    # and student 102's
    notifier.update_marks(student_id=102, new_marks=54.0)

    # student opts out of emails, so drop that observer
    print()
    notifier.deregister(email_notifier)

    # only the audit log gets notified now
    notifier.update_marks(student_id=103, new_marks=71.0)

    # dump the audit log
    print("\n--- Audit Log ---")
    for entry in audit_log_notifier.get_log():
        print(entry)


# =============================================================
# Why Observer pattern here (also in README.md)
# =============================================================
"""
Observer pattern - keeping the Admin Panel loosely coupled

When it comes to updating marks, the Admin Panel's only job is to save
the change and announce that it happened. It shouldn't need to know
what happens after that announcement goes out.

Without Observer, the Admin Panel would be calling EmailService.send()
and AuditLogService.write() directly. Every time you wanted a new
channel - SMS, push notifications, a webhook, whatever - you'd be back
in Admin Panel code again, which breaks SRP and OCP pretty fast.

With Observer instead:
  - The Admin Panel only holds a reference to MarksUpdateNotifier.
  - EmailNotifier and AuditLogNotifier register themselves as observers.
  - When marks change, MarksUpdateNotifier.notify_all() calls
    observer.update() on each one in turn.
  - A new channel just means a new observer class and a call to
    register() - no changes needed in the Admin Panel.
  - Dropping a channel (say, a student opts out of emails) is just a
    deregister() call at runtime - again, nothing in the Admin Panel
    has to change.

What this buys you:
  - SRP: the Admin Panel sticks to business logic; delivering
    notifications is the observer's job.
  - OCP: new observers extend the system without touching the subject
    or any of the existing observers.
  - DIP: the Admin Panel only depends on the MarksObserver abstraction,
    never on EmailNotifier or AuditLogNotifier directly.
"""
