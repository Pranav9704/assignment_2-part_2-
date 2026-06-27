"""
singleton_demo.py
Singleton Design Pattern — DatabaseConnection
Task 2.3c

Guarantees exactly one shared DatabaseConnection instance throughout
the application lifecycle, even under concurrent access.

Thread-safety mechanism: double-checked locking using threading.Lock.
"""

import threading
from typing import Optional


class DatabaseConnection:
    """
    Singleton database connection for SARS.

    Only one instance of this class is ever created.  All services that
    need a database connection call DatabaseConnection.get_instance() and
    receive the same shared object.

    WHY NAIVE LAZY INITIALISATION FAILS UNDER CONCURRENCY:
    Without a lock, two threads can both pass the `if cls._instance is None`
    check at almost the same moment (before either has finished creating the
    object).  Both threads then proceed to create a new instance, and the
    second overwrites the first.  The result is two separate connection
    objects in flight simultaneously — violating the Singleton guarantee and
    potentially opening two real database connections, exhausting the
    connection pool, or corrupting shared state.
    """

    # Class-level slot for the single instance; starts as None.
    _instance: Optional["DatabaseConnection"] = None

    # A class-level lock used to serialise the critical initialisation section.
    # Created once at class definition time, so it is itself a singleton.
    _lock: threading.Lock = threading.Lock()

    def __init__(self) -> None:
        """
        Initialise the connection.

        In a real system this would open a connection pool to the database
        using psycopg2, SQLAlchemy, or a similar driver.
        The constructor is intentionally left lightweight here.
        """
        # Simulate a connection handle (replace with real driver call).
        self._connection_handle: str = "DB_CONNECTION_OPEN"
        print("[DatabaseConnection] New connection object created.")

    @classmethod
    def get_instance(cls) -> "DatabaseConnection":
        """
        Return the single shared DatabaseConnection instance.

        Uses double-checked locking:
          1. First check (outside the lock) — fast path for the common case
             where the instance already exists.  Avoids acquiring the lock on
             every call after initialisation, which would be a bottleneck at
             50,000 concurrent users.
          2. Acquire the lock — only reached by threads that saw None on the
             first check.
          3. Second check (inside the lock) — necessary because two threads
             could both pass the first check before either acquires the lock.
             The second check ensures only the first thread to acquire the
             lock creates the instance; subsequent threads see it already set.
        """
        # --- First check (unsynchronised fast path) ---
        if cls._instance is None:                   # (1) fast path
            with cls._lock:                         # (2) acquire lock
                # --- Second check (synchronised slow path) ---
                if cls._instance is None:           # (3) re-check under lock
                    cls._instance = cls()           # Create the sole instance
        return cls._instance                        # Always returns the same object

    def get_connection(self) -> str:
        """
        Return the shared connection handle.

        In production this returns a live database connection or a
        connection pool object (e.g., psycopg2.connection,
        sqlalchemy.engine.Engine).

        :return: The active database connection handle.
        """
        return self._connection_handle

    def close(self) -> None:
        """
        Close the connection and reset the singleton so it can be
        re-initialised (useful in tests).
        """
        self._connection_handle = "DB_CONNECTION_CLOSED"
        DatabaseConnection._instance = None
        print("[DatabaseConnection] Connection closed and instance reset.")


# =============================================================
# Demonstration: concurrent access produces a single instance
# =============================================================

def worker(thread_id: int, results: list) -> None:
    """Thread worker that fetches the DatabaseConnection instance."""
    instance = DatabaseConnection.get_instance()
    results.append((thread_id, id(instance)))


if __name__ == "__main__":
    results: list = []
    threads = [
        threading.Thread(target=worker, args=(i, results))
        for i in range(10)
    ]

    for t in threads:
        t.start()
    for t in threads:
        t.join()

    # All threads must hold the same object (same id()).
    ids = {r[1] for r in results}
    print(f"\nInstances created: {len(ids)}  (expected: 1)")
    assert len(ids) == 1, "SINGLETON VIOLATED — multiple instances detected!"
    print("✓ Singleton verified: all threads share the same instance.")

    conn = DatabaseConnection.get_instance().get_connection()
    print(f"Connection handle: {conn}")
