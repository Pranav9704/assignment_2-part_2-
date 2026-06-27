# SARS — System Design Document
## Tasks 2.1 and 2.2

---

## Task 2.1 — Requirements and Architecture Choice

### 2.1a — Functional and Non-Functional Requirements

**Functional Requirements**

1. Students can log in using their university credentials and view their marks for each enrolled course.
2. Students can browse the course catalogue and enroll in or drop courses, subject to eligibility rules (e.g., prerequisites met, capacity not exceeded).
3. Administrators can create, update, and delete student records, course records, and faculty assignments through the Admin Panel.

**Non-Functional Requirements**

| Requirement | Primary Design Principle | Explanation |
|---|---|---|
| The system must support at least 50,000 concurrent users during result publication with a response time under two seconds. | **Scalability** | The system must grow its capacity to match sudden demand spikes without degrading user experience. |
| The system must maintain 99.9% uptime, including during exam result days, with no single point of failure in the core data path. | **Availability** | Students and administrators must be able to access the system at all times; downtime during result publication has severe consequences. |
| All authentication tokens must use industry-standard encryption; student data must never be exposed across session boundaries; all admin actions must be logged. | **Security** | The system holds sensitive academic records; unauthorised access or data leakage carries legal and reputational risk. |

---

### 2.1b — Monolithic vs Microservices Architecture

| Dimension | Monolithic | Microservices |
|---|---|---|
| **Independent deployment** | The entire application must be built and deployed as a single unit; a change to the Admin Panel requires redeploying the whole system, increasing deployment risk. | Each service (Authentication, Student Portal, Admin Panel, Email Notification) is deployed independently; a fix to one service does not require touching the others. |
| **Fault isolation** | A memory leak or unhandled exception in one module (e.g., the Admin Panel during bulk imports) can crash the entire process, taking down the Student Portal for all 50,000 users. | A crashed Email Notification service does not affect the Student Portal; failures are contained within service boundaries. |
| **Management complexity** | Lower initial complexity: one codebase, one deployment pipeline, one set of logs. Suitable for small teams and early-stage products. | Higher operational complexity: separate CI/CD pipelines, service discovery, inter-service networking, distributed tracing, and container orchestration (e.g., Kubernetes) are all required. |

**Recommendation: Microservices**

At 50,000 concurrent users, the risk of a single point of failure in a monolith is too high. A fault in the Admin Panel's bulk-import job could bring down the Student Portal at the exact moment students are checking their results. Microservices allow the Student Portal to remain operational even when supporting services (Email, Audit Log) fail. Independent deployment also means the team can scale only the services under peak load — typically the Student Portal and Authentication — without scaling the Admin Panel, reducing infrastructure cost. The operational overhead of microservices is justified at this scale, particularly when combined with a container orchestration platform.

---

## Task 2.2 — High-Level Design

### 2.2a — Main Components and Responsibilities

| Component | Single Responsibility | Interface Exposed |
|---|---|---|
| **API Gateway** | Routes all incoming HTTP requests to the correct downstream service; handles TLS termination and rate limiting. | REST API (HTTPS) — the only entry point for all clients. |
| **Authentication Service** | Validates credentials, issues and verifies JWT tokens, manages session state. | REST API (`/auth/login`, `/auth/logout`, `/auth/verify`). |
| **Student Portal Service** | Allows authenticated students to view their marks and enroll in or drop courses. | REST API (`/students/{id}/marks`, `/enrollments`). |
| **Admin Panel Service** | Allows administrators to manage students, courses, and faculty; triggers notifications on data changes. | REST API (`/admin/students`, `/admin/courses`, `/admin/faculty`). |
| **Email Notification Service** | Sends email notifications when marks are updated or enrollment status changes. | Asynchronous message consumer (subscribes to an internal event queue) and REST API for synchronous fallback. |
| **Audit Log Service** | Records every admin action with a timestamp, actor ID, and changed fields for compliance and debugging. | Asynchronous message consumer (subscribes to the same admin-action event queue). |
| **Relational Database (Primary + Replica)** | Persists all student, course, enrollment, and marks data with ACID guarantees. | SQL query interface (accessed only by service-layer DAOs; never directly by the presentation layer). |
| **Shared Cache (Redis)** | Stores session tokens and frequently read data (e.g., published result sets) to reduce database load at peak. | Key-value GET/SET API called by individual services. |

---

### 2.2b — Layered Architecture of the Student Portal Module

**Layer 1 — Presentation Layer**

*What it does:* Receives HTTP requests from the client (browser or mobile app) through the API Gateway, validates the format of incoming data (e.g., required fields present, data types correct), and serialises outgoing data to JSON. It does not contain business logic.

*Input:* Raw HTTP request with JWT token in the Authorization header and, where applicable, a JSON request body (e.g., `{ "course_code": "CS303" }`).

*Output:* A structured HTTP response (JSON body + appropriate status code) produced by calling into the Business Layer.

**Layer 2 — Business Logic Layer**

*What it does:* Enforces all domain rules — verifying the JWT is valid and not expired (by calling the Authentication Service), checking enrollment prerequisites, enforcing course capacity limits, and computing any derived data (e.g., grade letter from marks). This layer is entirely independent of HTTP and database technology.

*Input:* Plain domain objects or primitive values received from the Presentation Layer (e.g., `student_id: int`, `course_code: str`).

*Output:* Domain objects or exceptions passed back to the Presentation Layer, and data-access calls made downward to the Data Access Layer.

**Layer 3 — Data Access Layer (DAL)**

*What it does:* Translates domain operations into SQL queries against the relational database (or cache lookups against Redis). It exposes repository interfaces (see Task 2.3b) so that the Business Layer never knows whether data comes from a database, a cache, or a test fixture. It handles connection pooling, query parameterisation, and result mapping.

*Input:* Method calls from the Business Layer (e.g., `enrollment_repository.find_by_student(student_id)`).

*Output:* Populated domain objects or `None`/exceptions returned to the Business Layer; SQL statements sent to the database.

---

### 2.2c — Horizontal vs Vertical Scaling and Load Balancing

**Scaling strategy: Horizontal scaling**

For 50,000 concurrent users, horizontal scaling (adding more web server instances) is the correct choice for the following reasons:

- Vertical scaling (increasing CPU and RAM on a single server) hits hardware limits quickly and requires downtime during upgrades. A single large server is also a single point of failure.
- Horizontal scaling allows new instances to be added dynamically (elastically) in response to demand, and each instance is commodity hardware, reducing cost.
- Stateless web servers (with session state stored externally in Redis) can be added and removed freely without data loss.

**Load balancing algorithm: Round Robin**

A load balancer (e.g., NGINX or a cloud provider's application load balancer) sits in front of the web server pool and distributes each incoming request to the next server in a circular sequence.

Round Robin is suitable here because:
- All requests to the Student Portal (viewing marks, enrolling in courses) are approximately uniform in processing cost — there is no significant skew between heavy and light requests.
- The web servers are identical instances with equal capacity, so no weighting is needed.
- Round Robin is simple, has zero overhead, and distributes load evenly under high throughput, which is exactly the pattern during result publication.

If request costs were highly variable (e.g., some requests triggering expensive report generation), Least Connections would be preferable. For SARS's uniform workload, Round Robin is optimal.

---

### 2.2d — Elasticity During Off-Peak and Peak Periods

Elasticity is the ability of the system to automatically provision additional resources when load increases and release those resources when load decreases, paying only for what is used.

**During semester break (off-peak):** Very few users access SARS. An auto-scaling policy (configured in cloud infrastructure such as AWS Auto Scaling or Kubernetes Horizontal Pod Autoscaler) detects that CPU utilisation and request rate are low, and gradually terminates excess web server instances until a minimum baseline (e.g., two instances for availability) remains. The cost of running the Student Portal drops proportionally.

**During result publication (peak):** The auto-scaler detects rising CPU utilisation or request queue depth crossing a threshold. It provisions additional web server instances within minutes (or seconds, if pre-warmed containers are used). The load balancer automatically registers new instances and begins routing traffic to them.

This elasticity means the university pays for large-scale infrastructure only on the few days per semester when result publication occurs, rather than provisioning for peak capacity year-round. The database tier handles peak read load through the read replica, and the cache layer absorbs repeated reads of the same published result set, reducing database pressure during the surge.

---

### 2.2e — Session Affinity Problem and Resolution Strategies

**The problem: Session inconsistency (sticky session mismatch)**

When a student logs in and Server A handles the request, Server A creates a session record in its local in-memory store and returns a session cookie to the student's browser. When the student's next request is routed by Round Robin to Server B, Server B has no record of that session and treats the student as unauthenticated, forcing a re-login. This problem is called **session affinity inconsistency** (also described as the stateful session routing problem or sticky session mismatch).

---

**Strategy 1 — Routing-based: Sticky sessions (session affinity at the load balancer)**

The load balancer is configured to inspect each request's session cookie and always route requests from the same session to the same server (Server A in the example above). This is called sticky sessions or session affinity.

*Trade-off:* Sticky sessions undermine even load distribution. If Server A accumulates many long-lived sessions while Server B has fewer, Server A carries a disproportionate share of the load even though round-robin was chosen for balance. More critically, if Server A crashes, all sessions pinned to it are lost and those students must re-authenticate, reducing fault tolerance.

---

**Strategy 2 — Storage-based: Centralised external session store**

All web servers share a single external session store (such as an in-memory key-value cache). When a student logs in on Server A, the session record is written to the shared store, not to Server A's local memory. When the next request reaches Server B, Server B reads the same session record from the shared store and authenticates the student successfully. The load balancer remains stateless and continues using round-robin.

*Trade-off:* The shared session store becomes an additional infrastructure component that must itself be made highly available (e.g., with a primary-replica pair or cluster). Its failure would invalidate all active sessions across all servers simultaneously. There is also a small latency cost for every request due to the network round-trip to the external store, and the store must be provisioned to handle 50,000 concurrent session lookups at peak.
