# EduGraph — User & Administrator Guide

This guide covers end-to-end instructions for deploying EduGraph, connecting it to Moodle 4.5 via LTI 1.3, building multi-lecture course knowledge graphs as a lecturer, and navigating prerequisite study roadmaps as a student.

---

## 1. System Deployment & Startup

### Prerequisites
* **Docker Desktop** (or Docker Engine with Docker Compose v2) running locally.
* An **OpenRouter API Key** (for DeepSeek concept and prerequisite extraction).

### Quick Launch
1. **Configure Environment Variables:**
   Copy `.env.example` to `.env` in the project root and set your credentials:
   ```bash
   cp .env.example .env
   ```
   Key variables:
   * `NEO4J_URI=bolt://neo4j:7687`
   * `NEO4J_USER=neo4j`
   * `NEO4J_PASSWORD=password`
   * `OPENROUTER_API_KEY=sk-or-...`
   * `OPENROUTER_MODEL=deepseek/deepseek-chat`
   * `LTI_CLIENT_ID=<your-moodle-client-id>`

2. **Start All Services:**
   ```bash
   docker compose -f docker-compose.dev.yml up --build -d
   ```

3. **Verify Service Health:**
   * **EduGraph Web App:** `http://localhost:3000`
   * **Backend API & Swagger Docs:** `http://localhost:8000/docs`
   * **Neo4j Browser:** `http://localhost:7474`
   * **Moodle 4.5 LMS:** `http://localhost:8080`

---

## 2. Moodle 4.5 LTI 1.3 Integration Setup (Administrator)

1. Log into Moodle (`http://localhost:8080`) as a **Site Administrator**.
2. Go to **Site administration** $\rightarrow$ **Plugins** $\rightarrow$ **Activity modules** $\rightarrow$ **External tool** $\rightarrow$ **Manage tools**.
3. Click **Configure a tool manually** and enter:
   * **Tool name:** `EduGraph`
   * **Tool URL:** `http://localhost:8000/api/v1/lti/launch`
   * **LTI version:** `LTI 1.3`
   * **Public key type:** `Keyset URL`
   * **Public keyset:** `http://kg_backend_dev:8000/api/v1/lti/jwks`
   * **Initiate login URL:** `http://localhost:8000/api/v1/lti/login`
   * **Redirection URI(s):** `http://localhost:8000/api/v1/lti/launch`
   * **Default launch container:** `Embed, without blocks`
   * **Privacy — Share launcher's name with tool:** `Always`
4. Save the tool, click the **View configuration details** (magnifying glass) icon, copy the **Client ID**, paste it into `.env` as `LTI_CLIENT_ID`, and restart the backend:
   ```bash
   docker compose -f docker-compose.dev.yml up -d backend
   ```
5. Inside any Moodle course, enable **Edit mode**, click **Add an activity or resource**, select **External tool**, choose **EduGraph**, and save.

---

## 3. Lecturer Workflow: Course Graph Studio

When launched by a user with an **Instructor / Teacher** role in Moodle (or opened directly at `http://localhost:3000`), EduGraph opens in **Course Curation Studio** mode.

### Step 1: Select or Create a Course Workspace
* When launched from Moodle, EduGraph automatically provisions and locks the workspace to the active Moodle course (`code` and `title`).
* In standalone mode, use the top **Active Course** dropdown or click **+ New Course** to create a course container.

### Step 2: Upload & Merge Lecture PDFs
1. In the **Course-Wide Lecture Ingestion** panel on the left, ensure **Merge into Course Graph (`append_mode`)** is checked if you are combining multiple weekly lectures into one curriculum graph. *(Uncheck it to replace the graph with a single standalone deck.)*
2. Drag and drop or select a lecture `.pdf` file.
3. EduGraph automatically parses slides, extracts concepts and prerequisite edges via DeepSeek, merges cross-lecture synonyms (`>= 0.82` cosine similarity), prunes backward slide-order cycles, and persists the validated DAG into Neo4j.
4. Check the top metric cards to verify **Course Concepts**, **Prerequisite Links**, **Merged Lecture Decks**, and **Valid DAG (0 Cycles)**.

### Step 3: Explore Graph Layouts
Switch between three interactive Cytoscape.js views in the top-right toolbar:
* **Hierarchical DAG:** Top-to-bottom Sugiyama dependency layout showing foundational concepts at the top and advanced topics below.
* **Force Physics:** Cluster-based CoSE layout highlighting tightly coupled topic communities.
* **Circular:** Perimeter overview of cross-lecture connections.

### Step 4: Optional Human-in-the-Loop Audit & Export
Because the automated pipeline already produces a cycle-free, deduplicated DAG, manual editing is completely optional. If you wish to refine or audit the graph:
* **Inspect / Edit Nodes:** Click any concept node to edit its name, description, or source slide numbers, view the original PDF slide image, or delete the node.
* **Edit / Reverse / Prune Edges:** Click any prerequisite arrow to edit its pedagogical reasoning, reverse its direction, or remove it.
* **Add or Merge Manually:** Use **Lecturer Graph Controls** to add missing concepts, draw new prerequisite links, or merge two duplicate nodes.
* **Export:** Click **CSV** or **PNG** in the top bar to download structured node/edge tables or a high-resolution diagram.

---

## 4. Student Workflow: Interactive Study Roadmap

When a student opens the **EduGraph** activity inside a Moodle course (`membership#Learner`), EduGraph automatically renders the read-only **EduGraph Interactive Study Roadmap**.

1. **Browse the Curriculum Map:** Pan and zoom across the course DAG using the mouse wheel or the floating viewport controls (`+`, `-`, Fit-to-Screen) on the right side of the canvas.
2. **Trace a Prerequisite Learning Path:**
   * Click any target concept node you want to master (for example, *Alpha-Beta Algorithm* or *Recombination*).
   * EduGraph highlights the selected concept and all upstream prerequisite foundations in **emerald green**, dimming unrelated topics.
   * Follow the ordered step-by-step prerequisite list in the inspector panel from foundational concepts to the target topic.
3. **Inspect Original Lecture Slides:**
   * In the concept inspector, click **View Slide #X** to open the exact lecture PDF page where that concept was introduced, without leaving Moodle.
4. **Export Personal Study Map:** Click **CSV** or **PNG** in the top-right header to save the course roadmap for offline revision.