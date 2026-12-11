# EduGraph — System Architecture & Technical Specification

## 1. High-Level System Architecture

EduGraph is structured as a containerized four-service architecture orchestrated via Docker Compose (`docker-compose.dev.yml` and `docker-compose.prod.yml`). All services communicate over an isolated Docker bridge network, decoupling document ingestion, LLM extraction, graph persistence, and LMS delivery.

```text
+---------------------------------------------------------------------------+
|                         Moodle 4.5 LMS (kg_moodle)                        |
|        Instructor & Learner Courses · IMS LTI 1.3 Tool Consumer           |
+-------------------------------------+-------------------------------------+
                                      | OIDC Login & RS256 JWT Launch
                                      v
+---------------------------------------------------------------------------+
|                    FastAPI Backend (kg_backend_dev :8000)                 |
|  +------------------+  +--------------------+  +-----------------------+  |
|  |  LTI 1.3 Router  |  | Ingestion & LLM    |  | Graph Normalizer &    |  |
|  |  (PyJWT / JWKS)  |  | (pdfplumber / PIL) |  | DAG Cycle Resolver    |  |
|  +--------+---------+  +---------+----------+  +-----------+-----------+  |
+-----------|----------------------|-------------------------|--------------+
            |                      |                         |
            | Course & Role Params | JSON Schema Prompt      | Bolt / Cypher
            v                      v                         v
+-----------------------+  +------------------+  +--------------------------+
| Next.js Frontend      |  | OpenRouter API   |  | Neo4j 5 Community        |
| (kg_frontend_dev:3000)|  | (DeepSeek LLM)   |  | (kg_neo4j :7474 / :7687) |
| Cytoscape.js + Dagre  |  +------------------+  | Course-Scoped DAGs       |
+-----------------------+                        +--------------------------+
```

### Service Responsibilities

| Service | Container | Stack | Responsibility |
| :--- | :--- | :--- | :--- |
| **Frontend Studio** | `kg_frontend_dev` | Next.js (App Router), TypeScript, Tailwind CSS, Cytoscape.js | Interactive DAG visualization, student prerequisite path tracing, slide inspection modal, and optional lecturer curation controls. |
| **Backend API** | `kg_backend_dev` | Python 3.11, FastAPI, Pydantic V2, PyJWT, Sentence-Transformers | PDF slide parsing, diagram extraction, LLM schema orchestration, vector deduplication, cycle breaking, ablation metrics, and LTI 1.3 OIDC endpoints. |
| **Graph Database** | `kg_neo4j` | Neo4j Community Edition | Persistent storage of multi-course concept graphs, slide provenance, and immutable Stage 1 / Stage 2 evaluation snapshots. |
| **LMS Platform** | `kg_moodle` | Moodle 4.5 | External LTI 1.3 platform consumer launching EduGraph inside course frames with LIS membership role claims. |

---

## 2. Neo4j Graph Data Model & Multi-Course Isolation

To support multiple university courses without cross-subject node collisions, every `:Concept` node is scoped to its parent `:Course` node via a composite unique identifier (`uid = "{course_id}::{concept_id}"`).

### Node Labels & Properties

* **`:Course`**
  * `id` (`STRING`, Unique): Internal UUID or deterministic Moodle context identifier (`lti_{context_id}`).
  * `code` (`STRING`): Course code (e.g., `IP-18cAI`).
  * `title` (`STRING`): Full course title.
  * `is_verified` (`BOOLEAN`): Optional lecturer Gold-Standard certification flag.
  * `stage1_snapshot` / `stage2_snapshot` (`STRING`): Serialized JSON graph snapshots persisted during extraction for reproducible 3-stage ablation benchmarking.
* **`:Concept`**
  * `uid` (`STRING`, Unique Constraint): Composite key `{course_id}::{concept_id}`.
  * `concept_id` (`STRING`): Normalized canonical slug (e.g., `state_space_search`).
  * `name` (`STRING`): Human-readable canonical concept title.
  * `description` (`STRING`): Concise pedagogical definition synthesized from lecture context.
  * `source_slides` (`LIST<INTEGER>`): Ordered list of slide page numbers where the concept appears.
  * `source_files` (`LIST<STRING>`): Lecture PDF filenames contributing to the canonical concept.
  * `synonyms` (`LIST<STRING>`): Merged surface forms clustered during vector normalization.

### Relationships

* `(:Course)-[:HAS_CONCEPT]->(:Concept)`: Links each course workspace to its isolated concept inventory.
* `(:Concept)-[:PREREQUISITE_OF {reasoning: STRING, confidence: FLOAT}]->(:Concept)`: Directed pedagogical dependency indicating that the source concept must be understood prior to the target concept.

---

## 3. Extraction, Normalization & DAG Algorithms

### 3.1 Multimodal Slide Chunking (`PDFProcessor`)
Uploaded PDFs are processed in memory via `io.BytesIO` using `pdfplumber` and `Pillow`. Each page is prefixed with `[SLIDE PAGE {n}]` to anchor LLM extractions to exact slide numbers, while embedded figures exceeding a $30\text{ pt} \times 30\text{ pt}$ bounding box are cropped and encoded as Base64 PNG URIs.

### 3.2 Vector Disambiguation & Prior-Graph Anchoring (`ConceptNormalizer`)
1. **Local Dense Encoding:** All candidate concept names (alongside existing Neo4j course concepts when `append_mode=True`) are encoded using `sentence-transformers` (`all-MiniLM-L6-v2`, 384-dimensional embeddings).
2. **Cosine Similarity Clustering:** Pairwise cosine similarity is computed across concept vectors. Pairs meeting $\text{sim}(u, v) \ge 0.82$ are grouped via connected components into a single canonical node, prioritizing existing persisted course nodes to maintain cross-lecture continuity.
3. **Edge Re-Mapping:** All inbound and outbound `PREREQUISITE_OF` edges are redirected to canonical node IDs, and self-loops ($u = v$) are discarded.

### 3.3 Slide-Order Cycle Breaking & Topological Validation
LLMs occasionally emit bidirectional edges for iterative algorithms. EduGraph guarantees a valid Directed Acyclic Graph ($G = (V, E)$) in two steps:
1. **Pedagogical Slide-Order Pruning:** Each concept is assigned its earliest introduction slide index $s(v) = \min(\text{source\_slides}(v))$. Any candidate edge $(u, v)$ where $s(u) > s(v)$ across the same lecture deck is pruned in $O(|E|)$ time.
2. **Kahn's Algorithm Topological Verification:** In-degrees are computed across all $V$ concepts and $E$ edges in $O(|V| + |E|)$ time to verify `cycle_count == 0` and generate ordered student prerequisite study paths.

---

## 4. Moodle LTI 1.3 OIDC Security & RBAC Flow

EduGraph implements the IMS LTI 1.3 Third-Party Initiated Login and `LtiResourceLinkRequest` launch specification in `backend/app/routers/lti.py`:

```text
Moodle 4.5 LMS                        EduGraph FastAPI                    EduGraph Next.js
      |                                      |                                   |
      |--- 1. POST /api/v1/lti/login ------->| (iss, login_hint, target_link)    |
      |<-- 2. 302 Redirect to Moodle Auth ---| (state, single-use nonce)         |
      |                                      |                                   |
      |--- 3. POST /api/v1/lti/launch ------>| (RS256 signed id_token, state)    |
      |                                      |-- Verify state & consume nonce    |
      |                                      |-- Fetch Moodle JWKS & verify sig  |
      |                                      |-- Parse LIS membership claims     |
      |                                      |-- Upsert Neo4j :Course context    |
      |                                      |                                   |
      |                                      |--- 4. 302 Redirect to Frontend -->|
      |                                      |    (?course_id=...&lti_role=...)   |
```

### Role-Based Access Control (RBAC) Resolution
Moodle includes system-level roles (`.../system/person#Administrator`) alongside course-level LIS membership roles (`.../vocab/lis/v2/membership#Learner`). EduGraph filters strictly on course membership claims:
* **Lecturer Mode (`lti_role=lecturer`):** Granted when claims contain `membership#Instructor`, `membership#ContentDeveloper`, or `membership#TeachingAssistant`. Enables PDF ingestion, graph editing, and optional Gold-Standard sign-off.
* **Student Study Mode (`lti_role=student`):** Default for `membership#Learner` (including site administrators enrolled as students). Locks the active course context and renders a read-only topological prerequisite explorer with source slide previews.

---

## 5. Automated Testing & CI/CD Quality Gates

Offline verification runs via `pytest` (`backend/tests/`) without requiring live Neo4j or OpenRouter connections:
* `tests/test_lti_integration.py`: Verifies JWKS public key serialization, OIDC state/nonce generation, RS256 JWT signature validation, replay rejection, and admin-as-learner role isolation.
* `tests/test_graph_algorithms_and_metrics.py`: Verifies slide-order cycle breaking, Kahn's topological sorting, weakly connected component metrics, and Precision/Recall/F1/GED math.
* `tests/test_api.py`, `tests/test_pdf_service.py`, `tests/test_schemas.py`: Validates multi-course REST endpoints, PDF stream chunking, error handling, and Pydantic V2 schemas.