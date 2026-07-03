# Enterprise AI Document Assistant

A complete full-stack starter application for securely uploading business documents, extracting their text, and chatting with them through an AI assistant.

## Tech Stack

- Frontend: React, Vite, Tailwind CSS
- Backend: Node.js, Express
- Database: PostgreSQL
- Document extraction and AI: Python, FastAPI, LangChain
- Runtime: Docker Compose

## Project Structure

```text
frontend/   React web app
backend/    Express REST API
python/     Python document extraction and LangChain chat service
database/   PostgreSQL schema and seed SQL
docker/     Dockerfiles and container notes
README.md   Setup and usage guide
```

## Features

- User registration and login with JWT authentication
- Upload PDF, Word, Excel, and TXT documents
- Extract document text through the Python service
- Store document metadata and extracted text in PostgreSQL
- AI chat over uploaded documents
- Conversation history
- Dashboard usage statistics
- Responsive Tailwind UI
- REST API
- Docker support

## Quick Start With Docker

1. Copy environment files:

```bash
cp backend/.env.example backend/.env
cp python/.env.example python/.env
```

2. Start the stack:

```bash
docker compose -f docker/docker-compose.yml up --build
```

3. Open the app:

```text
http://localhost:5173
```

The default services are:

- Frontend: `http://localhost:5173`
- Backend API: `http://localhost:4000`
- Python AI service: `http://localhost:8000`
- PostgreSQL: `localhost:5432`

## Local Development

1. Start PostgreSQL and run the schema:

```bash
psql -U postgres -d enterprise_ai -f database/schema.sql
```

2. Start the Python service:

```bash
cd python
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

3. Start the backend:

```bash
cd backend
npm install
npm run dev
```

4. Start the frontend:

```bash
cd frontend
npm install
npm run dev
```

## Environment Variables

Backend variables live in `backend/.env`:

```text
PORT=4000
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/enterprise_ai
JWT_SECRET=change-me-in-production
PYTHON_SERVICE_URL=http://localhost:8000
UPLOAD_DIR=uploads
```

Python variables live in `python/.env`:

```text
OPENAI_API_KEY=
```

If no OpenAI key is provided, the Python service returns a deterministic local answer based on document snippets. This keeps the project runnable without paid API access.

## REST API

All authenticated routes require:

```text
Authorization: Bearer <jwt>
```

### Auth

- `POST /api/auth/register`
- `POST /api/auth/login`
- `GET /api/auth/me`

### Documents

- `GET /api/documents`
- `POST /api/documents/upload`
- `GET /api/documents/:id`
- `DELETE /api/documents/:id`

### Chat

- `GET /api/conversations`
- `POST /api/chat`
- `GET /api/conversations/:id/messages`

### Dashboard

- `GET /api/dashboard/stats`

## Implementation Steps

1. A user registers or logs in through the React UI.
2. The backend hashes passwords with bcrypt and issues a JWT.
3. The user uploads a supported document.
4. Express stores the file locally and sends it to the Python service.
5. Python extracts text with format-specific libraries.
6. Express stores metadata and extracted text in PostgreSQL.
7. The user asks questions in the chat view.
8. Express loads the user documents and conversation context.
9. Python uses LangChain to answer from the provided document text.
10. Express stores the question and answer in conversation history.
11. The dashboard aggregates usage statistics from PostgreSQL.

## Production Notes

- Replace local file storage with S3, Azure Blob Storage, or GCS.
- Use managed PostgreSQL with backups.
- Store secrets in a secret manager.
- Add rate limiting and request auditing.
- Run document extraction asynchronously with a queue for large files.
- Add vector search using pgvector, Pinecone, Weaviate, or OpenSearch.
- Enforce tenant isolation if used in a multi-organization deployment.

