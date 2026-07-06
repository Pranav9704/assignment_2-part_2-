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

SARS is built as a microservices app sitting behind an API Gateway. The three core pieces — Authentication, Student Portal, and Admin Panel — are separate services talking to each other over REST. Two supporting services, Email Notification and Audit Log, just listen for events asynchronously rather than being called directly.

I went with microservices over a monolith for a few reasons. First, being able to deploy independently means the team can push a fix to the Admin Panel without touching the Student Portal — which matters a lot during result publication, when you really don't want to be redeploying things that don't need to change. Second, fault isolation means a crash in Email Notification doesn't take the Student Portal down with it. Third, you can scale selectively — during result publication, only the Student Portal and Authentication services actually need more capacity, so the Admin Panel can just sit at whatever its normal load is.

The non-functional requirements basically drove every big decision here:

- Scalability: stateless web servers auto-scaling horizontally behind a round-robin load balancer, with session state pushed out to a shared external cache instead of living on any one instance.
- Availability: primary-replica database replication, at least two instances running for every critical service, and a session store that's replicated too (no single point of failure there either).
- Security: JWT-based auth from a dedicated Authentication Service, tokens checked at the API Gateway before anything reaches the actual services downstream, and admin actions logged to an audit log that can't be altered after the fact.

---

## SOLID Principles Applied (Task 2.3a–b)

### Student class — Single Responsibility Principle (SRP)

Student just holds student data and answers domain questions about it — average marks, whether they're enrolled somewhere, that kind of thing. It doesn't send emails, write to a database, or format an HTTP response. Those all live elsewhere. If the email logic changes later, Student doesn't need to.

### Enrollment class — Open/Closed Principle (OCP)

Enrollment covers the basic idea of a student paired with a course and a mark. WaitlistedEnrollment builds on that by adding a wait-list position, without touching any of Enrollment's existing code. And because of Liskov Substitution (LSP), anything written to handle an Enrollment object also works fine with a WaitlistedEnrollment — it's still an Enrollment in every way that matters, just with something extra bolted on rather than something changed.

### EnrollmentRepository interface — Dependency Inversion Principle (DIP)

The business logic layer depends on the abstract EnrollmentRepository interface, not on any specific implementation. Tests use InMemoryEnrollmentRepository; production would use something like PostgresEnrollmentRepository. Swapping out the database driver just means writing a new concrete class — none of the business logic has to change. It also makes testing a lot easier: plug in InMemoryEnrollmentRepository and you don't need an actual database connection at all.

### Interface Segregation Principle (ISP)

MarksObserver, in observer_demo.py, only has one method: update(student_id, new_marks). No observer is ever stuck implementing a method it has no use for.

---

## Observer Pattern Rationale (Task 2.3d)

The Admin Panel's job stops at saving a marks change and announcing that it happened. Without the Observer pattern, it would have to call EmailService.send() and AuditLogService.write() directly — and every time you wanted a new notification channel, you'd be back in the Admin Panel code again, which breaks both SRP and OCP pretty quickly.

With Observer, the Admin Panel only holds a reference to MarksUpdateNotifier (the subject). EmailNotifier and AuditLogNotifier just register themselves as observers. When marks change, notify_all() fires the event out to everyone registered. Want to add SMS notifications later? Write an SMSNotifier and call register() — no changes needed in the Admin Panel. Want to drop a channel? Just deregister() it. The Admin Panel never has to know or care how notifications actually get delivered.

---

## Redundancy and Fault Tolerance (Task 2.4)

### 2.4a — Database Redundancy

SARS runs primary-replica replication. The primary handles all the writes, one or more replicas handle read traffic, and data streams over to them continuously. If the primary goes down, a replica gets promoted and read/write traffic gets redirected there. Point-in-time recovery from the write-ahead log (WAL) can recover anything that was committed on the primary but hadn't made it to the replica yet.

### 2.4b — Fault Isolation in Microservices

What actually lets the Student Portal keep running when Email Notification crashes is fault isolation (or bulkhead isolation, if you want the more specific term). Each service is its own process, so a crash in one only kills that process — everything else keeps going.

In a monolith, everything shares one process and one heap. An unhandled exception or a memory leak in the email module can crawl up the call stack and take the whole app down with it — Student Portal, Authentication, all of it, at once.

Wherever the Student Portal calls out to Email Notification, that call needs to sit inside a try-except. If it times out or the connection drops, the Student Portal just logs it and moves on, still returning the marks or enrollment data the student actually asked for. The email failure is treated as something that doesn't matter to the main flow — it fails quietly on its own without dragging the rest of the request down with it.

### 2.4c — Synchronous vs Asynchronous Replication

With synchronous replication, every write goes to the replica and has to be acknowledged there before the primary tells the application "done." That guarantees zero lag on anything that's been acknowledged, but it costs you in latency — every write waits on a round trip to the replica, which really adds up if you're doing something write-heavy like a bulk marks import.

Now say the primary crashes before the replica gets the last committed transaction:

(i) The replica only has data up through the last transaction it actually acknowledged. Anything the primary committed after that last ack simply isn't there.

(ii) If a student reads from the newly-promoted replica, they'll see things as they stood at that last replicated point — any marks updates that only made it to the primary just look like they never happened.

(iii) At that point the DBA needs to dig into the crashed primary's WAL or binary log and compare it against wherever the replica left off. If those log files are still reachable, the missing transactions can be replayed onto the promoted replica via point-in-time recovery, and everything ends up consistent again. If the logs are gone too — say, because of a storage failure — then the DBA has to accept the data loss, treat the replica's last known state as the new source of truth, and get whatever was lost re-entered or re-imported through the application itself.
