# Docker Notes

Run the complete stack from the repository root:

```bash
docker compose -f docker/docker-compose.yml up --build
```

The compose file starts PostgreSQL, the Python LangChain service, the Express API, and the Vite frontend.

