# RAG Platform

Single-repo platform for document ingestion, vector search, and chat — built with FastAPI, PostgreSQL/pgvector, OpenAI, React, and NATS JetStream.

---

## Architecture overview

### Component map

```mermaid
flowchart TD
    Browser["Browser / User"]

    subgraph frontend ["React Frontend (Vite + Tailwind)"]
        AdminUI["Admin UI\n(Sources · Documents · Jobs)"]
        ChatUI["Chat UI\n(Messages · Citations)"]
    end

    Browser --> AdminUI
    Browser --> ChatUI

    subgraph api ["FastAPI Backend"]
        AdminAPI["Admin API\n/api/admin/…"]
        ChatAPI["Chat API\n/api/chat"]
        HealthAPI["Health /health /ready"]
    end

    AdminUI --> AdminAPI
    ChatUI  --> ChatAPI

    subgraph ragpipeline ["RAG Pipeline"]
        Embedder["Embedder\n(OpenAI Embeddings)"]
        Retriever["Retriever\n(pgvector cosine search)"]
        PromptBuilder["Prompt Builder\n(token-budget context)"]
        Completion["Completion\n(OpenAI Chat)"]
    end

    ChatAPI --> Embedder
    Embedder --> Retriever
    Retriever --> PromptBuilder
    PromptBuilder --> Completion

    subgraph workers ["Background Workers"]
        IngestWorker["Ingest Worker\n(parse · chunk · embed · store)"]
        ChatWorker["Async Chat Worker\n(same RAG pipeline)"]
        NotifyWorker["Notification Worker\n(stub)"]
        Scheduler["Scheduler\n(APScheduler)"]
    end

    AdminAPI --> |"trigger index job"| Queue
    ChatAPI  --> |"async chat job"| Queue
    Scheduler --> |"reindex stale docs"| Queue

    Queue{{"Queue Backend"}}

    Queue --> IngestWorker
    Queue --> ChatWorker
    Queue --> NotifyWorker

    IngestWorker --> DB
    ChatWorker   --> DB
    Retriever    --> DB

    DB[("PostgreSQL\n+ pgvector")]
    OpenAI(["OpenAI API"])

    Embedder   --> OpenAI
    Completion --> OpenAI
```

---

### Single-process mode (`MODE=all`)

All roles — API, scheduler, workers — share one Python process and one **in-memory asyncio queue**. No NATS required.

```mermaid
flowchart LR
    subgraph docker ["Docker Compose (local)"]
        PG[("postgres\npgvector/pgvector:pg16")]

        subgraph app ["app container  MODE=all  QUEUE_BACKEND=memory"]
            API["FastAPI\n+ React static"]
            Sched["APScheduler"]
            MemQ[["asyncio.Queue\n(in-memory)"]]
            WI["Ingest Worker"]
            WC["Chat Worker"]
            WN["Notify Worker"]

            API   --> MemQ
            Sched --> MemQ
            MemQ  --> WI
            MemQ  --> WC
            MemQ  --> WN
        end

        app --> PG
    end

    User(["User :8000"]) --> API
```

---

### Distributed mode (`docker-compose.distributed.yml` / Kubernetes)

Each role runs in its own container. Communication between API/scheduler and workers goes through **NATS JetStream** (durable consumers, at-least-once delivery).

```mermaid
flowchart LR
    User(["User :8000"])

    subgraph compose ["Docker Compose distributed  /  Kubernetes"]

        PG[("postgres")]
        NATS[["NATS JetStream\nStream: rag\nSubjects: rag.ingest\nrag.chat  rag.notify"]]

        subgraph webpod ["api  MODE=web"]
            API["FastAPI\n+ React static"]
        end

        subgraph schedpod ["scheduler  MODE=scheduler"]
            Sched["APScheduler\n(30-min reindex trigger)"]
        end

        subgraph ingestpod ["worker-ingest  MODE=worker-rag-ingestion"]
            WI["Ingest Worker"]
        end

        subgraph chatpod ["worker-chat  MODE=worker-rag-chat"]
            WC["Async Chat Worker"]
        end

        subgraph notifypod ["worker-notify  MODE=worker-notification"]
            WN["Notification Worker"]
        end

        User  --> API
        API   --> NATS
        Sched --> NATS

        NATS  -->|"rag.ingest (durable)"| WI
        NATS  -->|"rag.chat   (durable)"| WC
        NATS  -->|"rag.notify (durable)"| WN

        WI --> PG
        WC --> PG
        API --> PG
    end
```

---

### Distributed request sequence

#### Document ingestion flow

```mermaid
sequenceDiagram
    actor User
    participant AdminUI  as React Admin UI
    participant API      as FastAPI (MODE=web)
    participant DB       as PostgreSQL
    participant NATS     as NATS JetStream
    participant Worker   as Ingest Worker (MODE=worker-rag-ingestion)
    participant OpenAI   as OpenAI Embeddings API

    User     ->> AdminUI : Upload file + click "Index"
    AdminUI  ->> API     : POST /api/admin/sources/{id}/documents  (multipart)
    API      ->> DB      : INSERT document (status=pending)
    API      -->> AdminUI: 201 { document_id }

    AdminUI  ->> API     : POST /api/admin/documents/{id}/index
    API      ->> DB      : INSERT job (type=rag.ingest, status=pending)
    API      ->> NATS    : publish rag.ingest { job_id, document_id }
    API      -->> AdminUI: 202 { job_id }

    NATS     ->> Worker  : deliver rag.ingest message
    Worker   ->> DB      : UPDATE document status=processing
    Worker   ->> DB      : SELECT document → read file_path
    Worker   ->> Worker  : parse file (txt / md / pdf)
    Worker   ->> Worker  : chunk text (token sliding window)
    Worker   ->> OpenAI  : POST /v1/embeddings (batched chunks)
    OpenAI   -->> Worker : embedding vectors
    Worker   ->> DB      : INSERT chunks with embeddings
    Worker   ->> DB      : UPDATE document status=indexed
    Worker   ->> DB      : UPDATE job status=completed
    Worker   ->> NATS    : ack message

    AdminUI  ->> API     : GET /api/admin/jobs/{job_id}  (poll every 3s)
    API      ->> DB      : SELECT job
    API      -->> AdminUI: { status: "completed", chunks_created: N }
```

#### Async RAG chat flow

```mermaid
sequenceDiagram
    actor User
    participant ChatUI   as React Chat UI
    participant API      as FastAPI (MODE=web)
    participant DB       as PostgreSQL
    participant NATS     as NATS JetStream
    participant Worker   as Chat Worker (MODE=worker-rag-chat)
    participant OpenAI   as OpenAI API

    User    ->> ChatUI  : Type question + Send
    ChatUI  ->> API     : POST /api/chat/async { query }
    API     ->> DB      : INSERT job (type=rag.chat, status=pending)
    API     ->> NATS    : publish rag.chat { job_id }
    API     -->> ChatUI : 202 { job_id }

    NATS    ->> Worker  : deliver rag.chat message
    Worker  ->> DB      : UPDATE job status=running
    Worker  ->> OpenAI  : POST /v1/embeddings (query)
    OpenAI  -->> Worker : query embedding vector
    Worker  ->> DB      : SELECT chunks ORDER BY cosine distance LIMIT k
    DB      -->> Worker : top-k chunks + filenames
    Worker  ->> Worker  : build prompt (system + context blocks)
    Worker  ->> OpenAI  : POST /v1/chat/completions
    OpenAI  -->> Worker : answer text
    Worker  ->> DB      : INSERT message (role=assistant, citations=[…])
    Worker  ->> DB      : UPDATE job status=completed, result={answer, citations}
    Worker  ->> NATS    : ack message

    loop Poll every 2s
        ChatUI ->> API  : GET /api/jobs/{job_id}
        API    ->> DB   : SELECT job
        API    -->> ChatUI : { status, result }
    end

    ChatUI  ->> User    : Display answer + citation pills
```

#### Synchronous RAG chat flow (direct, `MODE=all` / `MODE=web`)

```mermaid
sequenceDiagram
    actor User
    participant ChatUI  as React Chat UI
    participant API     as FastAPI
    participant OpenAI  as OpenAI API
    participant DB      as PostgreSQL

    User   ->> ChatUI : Type question + Send
    ChatUI ->> API    : POST /api/chat { query }
    API    ->> OpenAI : POST /v1/embeddings (query)
    OpenAI -->> API   : query vector
    API    ->> DB     : SELECT chunks ORDER BY <=> LIMIT k
    DB     -->> API   : top-k chunks
    API    ->> API    : build prompt
    API    ->> OpenAI : POST /v1/chat/completions
    OpenAI -->> API   : answer
    API    ->> DB     : INSERT conversation + messages
    API    -->> ChatUI: { answer, citations, conversation_id }
    ChatUI ->> User   : Display answer + citation pills
```

---

## Repository layout

```text
rag/
├── backend/
│   ├── app/
│   │   ├── main.py            FastAPI app factory + lifespan (MODE dispatch)
│   │   ├── config.py          pydantic-settings (all env vars)
│   │   ├── db/                SQLAlchemy models, session, Alembic base
│   │   ├── api/               HTTP routers (health, admin, chat)
│   │   ├── queue/             QueueBackend protocol · MemoryQueue · NatsQueue
│   │   ├── rag/               chunker · embedder · retriever · prompt · pipeline
│   │   ├── workers/           ingest · chat · notification · runner
│   │   └── scheduler/         APScheduler jobs + runner
│   ├── alembic/               migrations (001: pgvector schema)
│   └── pyproject.toml
├── frontend/
│   └── src/
│       ├── pages/             AdminPage · ChatPage
│       ├── components/        JobsTable
│       └── api/client.ts      typed API client
├── docker/
│   └── Dockerfile             multi-stage: node build → python runtime
├── k8s/                       Deployment/Service/Ingress manifests per role
├── scripts/entrypoint.sh      MODE-based process selector
├── docker-compose.yml         local single-container mode
├── docker-compose.distributed.yml  distributed NATS mode
└── .env.example
```

---

## Running locally with Docker Compose (recommended)

### 1 — Prerequisites

- Docker Desktop (or Docker Engine + Compose plugin)
- An OpenAI API key

### 2 — Configure

```bash
cp .env.example .env
# Open .env and set:  OPENAI_API_KEY=sk-...
```

### 3 — Start

```bash
docker compose up --build
```

That single command:

1. Starts **PostgreSQL 16 with pgvector**
2. Runs **Alembic migrations** (`migrate` service exits 0 when done)
3. Starts the **app** container — FastAPI API, React UI, scheduler, and all workers in one process with an in-memory queue

Open **http://localhost:8000** when the app container prints `startup_complete`.

### Stopping / resetting

```bash
docker compose down          # stop containers, keep data volumes
docker compose down -v       # stop and delete all data (postgres + uploads)
```

---

## Distributed mode (separate containers + NATS)

Mirrors the Kubernetes topology — one container per role, NATS JetStream as the queue.

```bash
docker compose -f docker-compose.distributed.yml up --build
```

| Container | `MODE` | Role |
|---|---|---|
| `api` | `web` | FastAPI + React static |
| `scheduler` | `scheduler` | APScheduler reindex trigger |
| `worker-ingest` | `worker-rag-ingestion` | Parse/chunk/embed documents |
| `worker-chat` | `worker-rag-chat` | Async RAG chat pipeline |
| `worker-notify` | `worker-notification` | Notification stub |
| `nats` | — | NATS JetStream broker |
| `postgres` | — | pgvector database |

NATS monitoring UI: **http://localhost:8222**

---

## Running the backend without Docker (for development)

```bash
cd backend
python -m venv .venv
# Windows:  .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install uv
uv pip install -e .

cp ../.env.example ../.env   # fill in OPENAI_API_KEY and DATABASE_URL

alembic upgrade head

MODE=all uvicorn app.main:app --reload --port 8000
```

Start the Vite dev server for hot-reloading frontend:

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173 — proxies /api to :8000
```

---

## Kubernetes

```bash
# 1. Build and push
docker build -f docker/Dockerfile -t your-registry/rag:latest .
docker push your-registry/rag:latest

# 2. Edit k8s/secret.yaml with real values, then apply
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/secret.yaml
kubectl apply -f k8s/configmap.yaml
kubectl apply -f k8s/pvc.yaml
kubectl apply -f k8s/web-deployment.yaml
kubectl apply -f k8s/scheduler-deployment.yaml
kubectl apply -f k8s/workers-deployment.yaml
kubectl apply -f k8s/ingress.yaml
```

---

## API reference

Swagger UI: **http://localhost:8000/api/docs**

| Endpoint | Description |
|---|---|
| `GET /health` | Liveness check |
| `GET /ready` | Readiness (DB ping) |
| `GET /api/admin/sources` | List sources |
| `POST /api/admin/sources` | Create source |
| `POST /api/admin/sources/{id}/documents` | Upload file (txt/md/pdf) |
| `POST /api/admin/documents/{id}/index` | Trigger ingestion job |
| `GET /api/admin/jobs` | List jobs (filter by status) |
| `GET /api/admin/jobs/{id}` | Job detail |
| `POST /api/chat` | Synchronous RAG chat |
| `POST /api/chat/async` | Async RAG chat → returns `job_id` |
| `GET /api/jobs/{id}` | Poll async job status |
| `GET /api/conversations` | List conversations |
| `GET /api/conversations/{id}/messages` | Conversation history |

---

## Environment variables

| Variable | Default | Description |
|---|---|---|
| `OPENAI_API_KEY` | *(required)* | OpenAI secret key |
| `MODE` | `all` | Runtime role (see below) |
| `QUEUE_BACKEND` | `memory` | `memory` or `nats` |
| `DATABASE_URL` | `postgresql+asyncpg://rag:rag@...` | Async SQLAlchemy DSN |
| `OPENAI_CHAT_MODEL` | `gpt-4o-mini` | Chat completion model |
| `OPENAI_EMBEDDING_MODEL` | `text-embedding-3-small` | Embedding model |
| `CHUNK_SIZE` | `500` | Tokens per chunk |
| `CHUNK_OVERLAP` | `50` | Token overlap between chunks |
| `RETRIEVAL_TOP_K` | `5` | Chunks returned per query |
| `API_KEY` | *(empty)* | If set, enforces `X-API-Key` header |
| `NATS_URL` | `nats://localhost:4222` | NATS connection string |

### MODE values

| `MODE` | What runs |
|---|---|
| `all` | API + scheduler + all workers (in-memory queue) |
| `web` | API only |
| `scheduler` | APScheduler only |
| `worker-rag-ingestion` | Ingestion worker only |
| `worker-rag-chat` | Async chat worker only |
| `worker-notification` | Notification worker only |
| `worker-all` | All workers (no API) |
| `migrate` | Runs `alembic upgrade head` then exits |
