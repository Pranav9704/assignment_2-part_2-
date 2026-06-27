# SARS — Software System Design (Part 2)

## Repository Contents

| File | Purpose |
|---|---|
| `system_design.md` | Tasks 2.1 and 2.2: requirements, architecture comparison, HLD, scaling, session handling |
| `lld_classes.py` | Tasks 2.3a–b: Student, Enrollment, WaitlistedEnrollment, EnrollmentRepository |
| `singleton_demo.py` | Task 2.3c: thread-safe Singleton for DatabaseConnection |
| `observer_demo.py` | Task 2.3d: Observer pattern for marks-update notifications |
| `README.md` | This file |

---

## Architecture Decisions (Task 2.1)

SARS is designed as a microservices application deployed behind an API Gateway. The three core modules — Authentication, Student Portal, and Admin Panel — are independent services that communicate over REST. Two supporting services, Email Notification and Audit Log, consume events asynchronously.

Microservices were chosen over a monolith for three reasons. First, independent deployment allows the team to push fixes to the Admin Panel without redeploying the Student Portal, eliminating unnecessary risk during result publication. Second, fault isolation ensures that a crash in the Email Notification service does not take down the Student Portal. Third, horizontal scaling can be applied selectively: during result publication only the Student Portal and Authentication services need to scale out; the Admin Panel can run at minimum capacity.

The non-functional requirements drive every major design choice:

- Scalability: horizontal auto-scaling of stateless web server instances behind a round-robin load balancer, with session state offloaded to a shared external cache.
- Availability: primary-replica database replication, at least two instances of every critical service, and an external session store that is itself replicated.
- Security: JWT-based authentication issued by a dedicated Authentication Service; all tokens verified at the API Gateway before requests reach downstream services; admin actions logged to an immutable Audit Log Service.

---

## SOLID Principles Applied (Task 2.3a–b)

### Student class — Single Responsibility Principle (SRP)

The Student class stores student data and provides domain queries (average marks, enrollment checks). It contains no methods for sending email, writing to the database, or formatting HTTP responses. Those concerns belong in separate services and repositories. If the email strategy changes, Student is untouched.

### Enrollment class — Open/Closed Principle (OCP)

Enrollment defines the core concept of a student-course pairing with marks. WaitlistedEnrollment extends it with wait-list position without modifying any Enrollment code. Existing code that handles Enrollment objects works unchanged with WaitlistedEnrollment instances because of Liskov Substitution (LSP): WaitlistedEnrollment is an Enrollment in every meaningful sense and adds behaviour rather than changing it.

### EnrollmentRepository interface — Dependency Inversion Principle (DIP)

The Business Logic Layer and the Enrollment-related use cases depend on the abstract EnrollmentRepository interface, not on any concrete class. InMemoryEnrollmentRepository is used in tests; a PostgresEnrollmentRepository would be used in production. Swapping the database driver requires only a new concrete class; no business logic changes. This also enables straightforward unit testing: inject InMemoryEnrollmentRepository and no database connection is needed.

### Interface Segregation Principle (ISP)

The MarksObserver interface in observer_demo.py defines only one method: update(student_id, new_marks). Observers are never forced to implement methods they do not use.

---

## Observer Pattern Rationale (Task 2.3d)

The Admin Panel's responsibility ends at persisting a marks change and announcing that it occurred. Without the Observer pattern, the Admin Panel would call EmailService.send() and AuditLogService.write() directly. Every new notification channel would require modifying Admin Panel code, violating SRP and OCP.

With the Observer pattern, the Admin Panel holds a reference only to MarksUpdateNotifier (the subject). EmailNotifier and AuditLogNotifier register as observers. When marks change, notify_all() dispatches the event to every registered observer. Adding an SMS channel requires writing SMSNotifier and calling register() — no Admin Panel code changes. Removing a channel at runtime requires only deregister(). The Admin Panel is completely decoupled from notification delivery.

---

## Redundancy and Fault Tolerance (Task 2.4)

### 2.4a — Database Redundancy

SARS uses a primary-replica replication topology. The primary server handles all writes; one or more read replicas handle read traffic. Data is replicated continuously. If the primary fails, the replica is promoted to primary and read/write requests are redirected. Point-in-time recovery from the write-ahead log (WAL) can recover any transactions that were committed on the primary but not yet replicated.

### 2.4b — Fault Isolation in Microservices

The specific property that allows the Student Portal to continue operating when the Email Notification service crashes is fault isolation (bulkhead isolation). Each service runs in its own process. A crash in one service terminates only that process; other services are unaffected.

In a monolith, all modules share the same process and heap. An unhandled exception or resource exhaustion in the email module can propagate up the call stack and crash the entire application, taking down the Student Portal and Authentication modules simultaneously.

At the call site in the Student Portal, the code that calls the Email Notification service must wrap the call in a try-except block. If the call raises a network timeout or connection error, the Student Portal catches it, logs the failure, and continues returning the marks or enrollment response to the student. The email failure is treated as a non-critical side effect. The primary operation completes successfully; the secondary operation fails locally and silently without propagating into the main execution path.

### 2.4c — Synchronous vs Asynchronous Replication

In synchronous replication every write is forwarded to the replica, which must acknowledge receipt before the primary confirms success to the application. This guarantees zero replica lag for acknowledged writes. The trade-off is write latency: every write must wait for a replica round-trip, which increases response time for high-throughput write workloads such as bulk marks imports.

If the primary crashes unexpectedly before the replica has received the last committed transaction:

(i) The replica holds all data up to the last transaction it successfully acknowledged. Any transactions committed on the primary after the last acknowledgement are absent from the replica.

(ii) A student reading from the newly promoted replica sees data as it stood at the last replicated transaction. Marks updates that were committed only on the primary appear to have never occurred.

(iii) The database administrator must inspect the crashed primary's write-ahead log (WAL) or binary log and compare it with the replica's last received log position. If the WAL files on the crashed primary are accessible, the DBA applies the missing transactions to the promoted replica using point-in-time recovery, restoring full consistency. If the log files are inaccessible due to storage failure, the DBA must acknowledge the data loss, declare the replica at its last known consistent state as the new authoritative primary, and arrange for any affected data to be re-entered or re-imported through application-level processes.
