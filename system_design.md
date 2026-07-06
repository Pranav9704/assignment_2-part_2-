# SARS — System Design Document
## Tasks 2.1 and 2.2

---

## Task 2.1 — Requirements and Architecture Choice

### 2.1a — Functional and Non-Functional Requirements

**Functional Requirements**

1. Students log in with their university credentials and can view their marks for each course they're enrolled in.
2. Students can browse the course catalogue and enroll in or drop courses, as long as they meet eligibility rules (prerequisites, course capacity, etc).
3. Admins can create, update, and delete student records, course records, and faculty assignments through the Admin Panel.

**Non-Functional Requirements**

| Requirement | Primary Design Principle | Why it matters |
|---|---|---|
| Needs to handle at least 50,000 concurrent users during result publication, staying under a two-second response time. | **Scalability** | Capacity has to grow fast to match sudden spikes without users noticing any slowdown. |
| 99.9% uptime, including on exam result days, with no single point of failure anywhere in the core data path. | **Availability** | Students and admins need access at all times — going down during result publication would be a genuinely bad day. |
| Auth tokens need industry-standard encryption, student data must never leak across session boundaries, and every admin action gets logged. | **Security** | This system holds sensitive academic records — a leak here isn't just embarrassing, it's a legal problem. |

---

### 2.1b — Monolith vs Microservices

| Dimension | Monolith | Microservices |
|---|---|---|
| **Independent deployment** | Everything gets built and deployed as one unit — even a small Admin Panel change means redeploying the whole system, which adds risk every time. | Each service (Auth, Student Portal, Admin Panel, Email Notification) deploys on its own; fixing one doesn't mean touching the others. |
| **Fault isolation** | A memory leak or unhandled exception in one module — say, the Admin Panel choking on a bulk import — can crash the entire process, and now 50,000 students can't get to the Student Portal either. | Email Notification crashing doesn't touch the Student Portal at all — failures stay contained to whichever service they happened in. |
| **Management complexity** | Simpler to start with: one codebase, one deployment pipeline, one place to check logs. Fine for small teams or an early-stage product. | More moving parts operationally — separate CI/CD per service, service discovery, inter-service networking, distributed tracing, and something like Kubernetes to orchestrate it all. |

**Going with: Microservices**

At 50,000 concurrent users, a monolith's single point of failure is just too risky. A bug in the Admin Panel's bulk-import job could take down the Student Portal at the exact moment everyone's checking their results — that's about the worst possible timing. Microservices mean the Student Portal keeps running even if something like Email or Audit Log falls over. Independent deployment also means you only need to scale what's actually under load — usually the Student Portal and Authentication — instead of scaling the Admin Panel too, which saves on infrastructure cost. The extra operational overhead is worth it at this scale, especially paired with a container orchestration platform.

---

## Task 2.2 — High-Level Design

### 2.2a — Main Components and Responsibilities

| Component | Job | Interface |
|---|---|---|
| **API Gateway** | Routes every incoming HTTP request to the right service downstream; handles TLS termination and rate limiting. | REST API (HTTPS) — the one entry point for all clients. |
| **Authentication Service** | Checks credentials, issues and verifies JWTs, manages session state. | REST API (`/auth/login`, `/auth/logout`, `/auth/verify`). |
| **Student Portal Service** | Lets logged-in students view their marks and enroll in or drop courses. | REST API (`/students/{id}/marks`, `/enrollments`). |
| **Admin Panel Service** | Lets admins manage students, courses, and faculty; kicks off notifications when data changes. | REST API (`/admin/students`, `/admin/courses`, `/admin/faculty`). |
| **Email Notification Service** | Sends emails when marks update or enrollment status changes. | Async message consumer (listens on an internal event queue), plus a REST API as a synchronous fallback. |
| **Audit Log Service** | Logs every admin action with a timestamp, who did it, and what changed — for compliance and for debugging later. | Async message consumer on the same admin-action event queue. |
| **Relational Database (Primary + Replica)** | Stores all student, course, enrollment, and marks data with full ACID guarantees. | SQL, but only ever touched through service-layer DAOs — never directly from the presentation layer. |
| **Shared Cache (Redis)** | Holds session tokens and frequently-read data (like published result sets) so the database isn't hammered during peak load. | Key-value GET/SET, called by whichever service needs it. |

---

### 2.2b — Layered Architecture of the Student Portal Module

**Layer 1 — Presentation Layer**

*What it does:* Takes HTTP requests coming in through the API Gateway, checks the shape of the incoming data (required fields present, correct types), and serialises whatever goes back out to JSON. No business logic lives here.

*Input:* A raw HTTP request with a JWT in the Authorization header, and a JSON body where relevant (e.g. `{ "course_code": "CS303" }`).

*Output:* A proper HTTP response (JSON body + the right status code), built from whatever the Business Layer hands back.

**Layer 2 — Business Logic Layer**

*What it does:* Handles all the actual rules — checking the JWT is valid and not expired (via the Authentication Service), checking prerequisites are met, enforcing course capacity, and working out anything derived like a letter grade from marks. Nothing here knows or cares about HTTP or the database.

*Input:* Plain domain objects or values passed down from the Presentation Layer (`student_id: int`, `course_code: str`, that kind of thing).

*Output:* Domain objects (or exceptions) back up to the Presentation Layer, and calls down to the Data Access Layer when it needs data.

**Layer 3 — Data Access Layer (DAL)**

*What it does:* Turns domain operations into actual SQL against the database (or lookups against Redis). It exposes repository interfaces (see Task 2.3b) so the Business Layer genuinely doesn't know or care whether it's talking to a real database, a cache, or a test fixture. Also handles connection pooling, parameterising queries, and mapping results back to objects.

*Input:* Method calls from the Business Layer, e.g. `enrollment_repository.find_by_student(student_id)`.

*Output:* Populated domain objects (or `None`/an exception) back to the Business Layer; actual SQL sent to the database.

---

### 2.2c — Horizontal vs Vertical Scaling and Load Balancing

**Going with: horizontal scaling**

At 50,000 concurrent users, adding more web server instances is the right call, for a few reasons:

- Vertical scaling (bigger CPU/RAM on one box) hits a ceiling fast and usually needs downtime to upgrade. One big server is also, by definition, a single point of failure.
- Horizontal scaling lets you add instances on the fly as demand shifts, and each one is just commodity hardware, which keeps cost down.
- Since the web servers are stateless (session state lives externally in Redis), instances can come and go freely without losing any data.

**Load balancing: Round Robin**

A load balancer (NGINX, or a cloud provider's application load balancer) sits in front of the server pool and hands out each request to the next server in line.

Round Robin works well here because:
- Requests to the Student Portal — viewing marks, enrolling in a course — cost roughly the same to process; there's no big split between heavy and light requests.
- All the web server instances are identical with the same capacity, so there's no need to weight anything.
- It's simple, has essentially zero overhead, and spreads load evenly under high throughput — which is exactly what's happening during result publication.

If request cost varied a lot (say, some requests kicking off an expensive report), Least Connections would make more sense. But since SARS's workload here is pretty uniform, Round Robin is the better fit.

---

### 2.2d — Elasticity During Off-Peak and Peak Periods

Elasticity just means the system can spin up more resources automatically when load goes up, and let them go again when load drops — so you're only paying for what you're actually using.

**Semester break (off-peak):** Barely anyone's touching SARS. An auto-scaling policy (AWS Auto Scaling, Kubernetes HPA, whatever's in use) notices CPU and request rate are low and gradually spins down extra web server instances until it's back at some minimum baseline — say, two instances just for availability's sake. Running cost drops right along with it.

**Result publication (peak):** The auto-scaler picks up on rising CPU usage or a growing request queue crossing some threshold, and spins up more instances within minutes (or seconds, if containers are pre-warmed). The load balancer picks up the new instances automatically and starts sending them traffic.

The upshot: the university only pays for large-scale infrastructure on the handful of days each semester when results actually get published, instead of provisioning for peak capacity all year round. The database handles the extra read load through its replica, and the cache absorbs repeated reads of the same published results, so the database doesn't take the full brunt of the surge.

---

### 2.2e — The Session Affinity Problem, and How to Fix It

**The problem: sessions not matching up across servers**

Say a student logs in and Server A handles it — Server A creates a session in its own local memory and hands back a session cookie. Then Round Robin sends the student's next request to Server B, which has no idea that session exists, so it treats the student as logged out and forces a re-login. This is the **session affinity problem** (sometimes called stateful session routing, or sticky-session mismatch).

---

**Option 1 — Sticky sessions (handle it at the load balancer)**

Configure the load balancer to check each request's session cookie and always send that session back to the same server it started on (Server A, in this case). That's what "sticky sessions" or "session affinity" means.

*Trade-off:* This messes with even load distribution — the whole reason Round Robin was chosen in the first place. If Server A ends up holding a lot of long-lived sessions while Server B has fewer, Server A carries more than its fair share of the load. Worse, if Server A goes down, every session pinned to it is just gone, and those students all have to log in again — not great for fault tolerance.

---

**Option 2 — Shared external session store**

All the web servers point at one shared external store (an in-memory key-value cache, say) for session data. When a student logs in on Server A, the session gets written there instead of to Server A's local memory. When the next request lands on Server B, it just reads the same session record from that shared store and the student's still authenticated. The load balancer stays stateless and keeps doing Round Robin as normal.

*Trade-off:* Now that shared store is its own piece of infrastructure that needs to be highly available too (primary-replica, or a cluster). If it goes down, every active session across every server disappears at once. There's also a small latency hit on every request from the network round-trip to that store, and it needs to be sized to handle 50,000 concurrent session lookups at peak without falling over.
