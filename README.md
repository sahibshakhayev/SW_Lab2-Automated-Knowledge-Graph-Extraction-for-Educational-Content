# EduGraph — Educational Knowledge Graph Extraction & LMS Platform

An end-to-end full-stack platform that ingests multi-lecture course materials (PDF slide decks), extracts domain concepts and directional prerequisite dependencies using Large Language Models (LLMs), normalizes them into cycle-free Directed Acyclic Graphs (DAGs), and embeds role-aware interactive study roadmaps directly into **Moodle LMS via LTI 1.3**.

Developed as part of the Master's Thesis Research and Software Technology Lab II at **Eötvös Loránd University (ELTE)**.

---

## Key Capabilities

- **Multi-Lecture Course Graph Synthesis:** Incrementally merges concepts and prerequisite edges across multiple lecture slide decks (`append_mode`) into a unified Neo4j course graph.
- **Automated DAG Normalization & Cycle Breaking:** Deduplicates synonymous concepts, resolves backward edges using slide-order indexing, and verifies topological acyclicity via Kahn's Algorithm (`0 cycles`).
- **Lecturer Curation & Gold-Standard Sign-Off:** Interactive Cytoscape.js graph studio allowing lecturers to add, edit, merge, reverse, or delete nodes/edges, inspect original PDF slides, and sign off verified Gold-Standard graphs.
- **3-Stage Quantitative Ablation Evaluation:** Benchmarks **Stage 1 (Raw LLM Output)** vs. **Stage 2 (Auto-Normalized DAG)** vs. **Stage 3 (Lecturer-Polished Gold Standard)** using Precision, Recall, F1-score, Graph Edit Distance (GED), and Curation Effort Saved (%).
- **Moodle 4.5 LTI 1.3 Integration:** Full OIDC + RS256 JWT handshake with automatic course context provisioning and strict course-level role separation:
  - **Lecturer Studio (`membership#Instructor`):** Full graph editing, PDF ingestion, and evaluation sign-off.
  - **Student Study Roadmap (`membership#Learner`):** Read-only prerequisite path explorer and source lecture slide viewer.

---

## 🏗️ Tech Stack & Architecture

The repository is structured as a containerized monorepo across four services:

- **Frontend:** Next.js (TypeScript, App Router, Tailwind CSS) with Cytoscape.js + `cytoscape-dagre` for Hierarchical DAG, Force Physics, and Circular layouts.
- **Backend:** FastAPI (Python 3.11) handling PDF parsing (`PyMuPDF` / `pdfplumber`), LLM extraction orchestration, graph normalization, evaluation benchmarks, and LTI 1.3 OIDC/JWKS endpoints (`PyJWT`, `cryptography`).
- **Database:** Neo4j Community Edition storing multi-course concepts, prerequisite edges, slide provenance, and evaluation snapshots.
- **LMS Integration:** Moodle 4.5 container (`kg_moodle`) connected over the internal Docker bridge network for live LTI 1.3 launches.
- **CI/CD:** GitHub Actions running offline `pytest` verification, Next.js typechecks/builds, and Docker Compose checks.

---

## 🚀 Quick Start (Development Mode)

### Prerequisites

- Docker Desktop installed and running
- Git

### 1. Clone & Configure Environment

```bash
git clone https://github.com/YOUR_GITHUB_USERNAME/SW_Lab2-Automated-Knowledge-Graph-Extraction-for-Educational-Content.git
cd SW_Lab2-Automated-Knowledge-Graph-Extraction-for-Educational-Content
cp .env.example .env
```

Update `.env` with your LLM API key, Neo4j credentials, and Moodle LTI 1.3 Client ID:

```env
NEO4J_URI=bolt://neo4j:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=password
LLM_API_KEY=your_api_key_here
LTI_CLIENT_ID=your_moodle_client_id
MOODLE_ISSUER=http://localhost:8080
MOODLE_AUTH_URL=http://localhost:8080/mod/lti/auth.php
MOODLE_JWKS_URL=http://kg_moodle/mod/lti/certs.php
FRONTEND_URL=http://localhost:3000
```

### 2. Launch the Docker Stack

```bash
docker compose -f docker-compose.dev.yml up --build -d
```

Available local endpoints:

- **EduGraph Frontend Studio:** `http://localhost:3000`
- **FastAPI Interactive Swagger Docs:** `http://localhost:8000/docs`
- **Neo4j Browser Console:** `http://localhost:7474`
- **Moodle 4.5 LMS:** `http://localhost:8080`

---

## Moodle LTI 1.3 Configuration

1. In Moodle, navigate to **Site administration $\rightarrow$ Plugins $\rightarrow$ Activity modules $\rightarrow$ External tool $\rightarrow$ Manage tools $\rightarrow$ Configure a tool manually**.
2. Set **LTI version** to **LTI 1.3** and enter:
   - **Tool URL:** `http://localhost:8000/api/v1/lti/launch`
   - **Initiate login URL:** `http://localhost:8000/api/v1/lti/login`
   - **Redirection URI(s):** `http://localhost:8000/api/v1/lti/launch`
   - **Public key type:** `Keyset URL`
   - **Public keyset:** `http://kg_backend_dev:8000/api/v1/lti/jwks`
   - **Default launch container:** `Embed, without blocks`
   - **Privacy — Share launcher's name with tool:** `Always`
3. Copy the generated **Client ID** into `.env` as `LTI_CLIENT_ID=...` and recreate the backend container:
   ```bash
   docker compose -f docker-compose.dev.yml up -d backend
   ```

---

## 🧪 Running Automated Tests

The backend test suite (`pytest` + Starlette `TestClient`) covers LTI 1.3 OIDC/JWT verification and role isolation, DAG cycle breaking and topological sorting, graph connectivity metrics, PDF ingestion, and Pydantic schemas without requiring live external services:

```bash
docker exec kg_backend_dev pytest -v
```

---

## 🔌 Core API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Service health check |
| `GET` / `POST` | `/api/v1/courses` | List or create multi-lecture course workspaces |
| `GET` | `/api/v1/courses/{course_id}/graph` | Fetch concepts, prerequisite edges, and DAG cycle status |
| `POST` | `/api/v1/courses/{course_id}/extract` | Ingest a lecture PDF and merge concepts into the course DAG |
| `POST` | `/api/v1/courses/{course_id}/concepts/merge` | Merge duplicate concepts into a canonical node |
| `GET` | `/api/v1/courses/{course_id}/connectivity` | Compute connected components and isolated node metrics |
| `GET` / `POST` | `/api/v1/courses/{course_id}/evaluation` | Retrieve or sign off Lecturer Gold-Standard rubric evaluation |
| `GET` | `/api/v1/courses/{course_id}/evaluation/ablation` | Compute 3-stage Precision, Recall, F1, and GED benchmark |
| `GET` | `/api/v1/evaluation/cross-course-csv` | Export multi-course ablation benchmark table as CSV |
| `POST` | `/api/v1/lti/login` | Moodle LTI 1.3 OIDC login initiation |
| `POST` | `/api/v1/lti/launch` | Moodle LTI 1.3 RS256 JWT verification and role redirect |
| `GET` | `/api/v1/lti/jwks` | Public RSA JSON Web Key Set for Moodle signature verification |

---

## 👤 Author

- **Sahib Shakhayev** – Master's Student & Lead Developer
- **Supervisor:** Kovan Mzwri
- **Institution:** Eötvös Loránd University (ELTE), Faculty of Informatics, Budapest