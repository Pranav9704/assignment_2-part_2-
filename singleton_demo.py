"""
singleton_demo.py
Singleton pattern - DatabaseConnection
Task 2.3c

Makes sure there's exactly one shared DatabaseConnection instance for
the whole app, even with multiple threads hitting it at once.

Thread safety comes from double-checked locking with threading.Lock.
"""

import threading
from typing import Optional


class DatabaseConnection:
    """
    Singleton database connection for SARS.

    Only one instance of this ever gets created. Any service that
    needs a connection calls DatabaseConnection.get_instance() and
    gets back the same shared object every time.

    WHY THE NAIVE VERSION BREAKS UNDER CONCURRENCY:
    Without a lock, two threads can both slip past the
    `if cls._instance is None` check at basically the same moment,
    before either one has actually finished building the object. Both
    go ahead and create a new instance, and whichever finishes second
    just overwrites the first. Now you've got two connection objects
    floating around at once - which defeats the whole point of a
    Singleton, and in a real system could mean opening two actual DB
    connections, burning through the connection pool, or corrupting
    shared state.
    """

    # holds the one instance; nothing yet at class definition time
    _instance: Optional["DatabaseConnection"] = None

    # lock used to guard the critical section where the instance gets created
    # (this itself only gets created once, when the class is defined)
    _lock: threading.Lock = threading.Lock()

    def __init__(self) -> None:
        """
        Set up the connection.

        A real implementation would open an actual connection pool
        here (psycopg2, SQLAlchemy, whatever driver). Keeping it
        lightweight for this demo.
        """
        # stand-in for a real connection handle
        self._connection_handle: str = "DB_CONNECTION_OPEN"
        print("[DatabaseConnection] New connection object created.")

    @classmethod
    def get_instance(cls) -> "DatabaseConnection":
        """
        Get the one shared DatabaseConnection instance.

        This is double-checked locking:
          1. First check (no lock yet) - the fast path for the common
             case where the instance already exists. Skips grabbing
             the lock on every single call once things are initialized,
             which matters a lot at something like 50,000 concurrent users.
          2. Grab the lock - only threads that saw None on the first
             check get this far.
          3. Second check (now inside the lock) - needed because two
             threads could both have passed the first check before
             either got the lock. This second check makes sure only
             whichever thread grabs the lock first actually builds the
             instance; anyone after that just sees it's already set.
        """
        # --- fast path, no locking ---
        if cls._instance is None:                   # (1) fast path
            with cls._lock:                         # (2) grab the lock
                # --- slow path, now safely inside the lock ---
                if cls._instance is None:           # (3) check again
                    cls._instance = cls()           # only one thread gets here
        return cls._instance                        # always the same object

    def get_connection(self) -> str:
        """
        Get the shared connection handle.

        In production this would return a live connection or a pool
        object (psycopg2.connection, sqlalchemy.engine.Engine, etc).

        :return: the active connection handle.
        """
        return self._connection_handle

    def close(self) -> None:
        """
        Close the connection and reset the singleton so it can be
        rebuilt from scratch - mainly useful in tests.
        """
        self._connection_handle = "DB_CONNECTION_CLOSED"
        DatabaseConnection._instance = None
        print("[DatabaseConnection] Connection closed and instance reset.")


# =============================================================
# Demo: hammer it with threads, still get one instance
# =============================================================

def worker(thread_id: int, results: list) -> None:
    """Thread worker that just grabs the DatabaseConnection instance."""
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

    # every thread should have gotten the exact same object (same id())
    ids = {r[1] for r in results}
    print(f"\nInstances created: {len(ids)}  (expected: 1)")
    assert len(ids) == 1, "SINGLETON VIOLATED — multiple instances detected!"
    print("✓ Singleton verified: all threads share the same instance.")

    conn = DatabaseConnection.get_instance().get_connection()
    print(f"Connection handle: {conn}")
