# The public demo on Render

**Status: prepared, not online yet.**

Two free services, both described in [render.yaml](../render.yaml):

| Service | What it is | Sleeps? |
|---|---|---|
| `nyayalens` | The React page with five saved answers (static site) | No |
| `nyayalens-api` | The API in Docker: search, checks and live questions | Yes, after 15 minutes |

The page wakes the API when it opens. Until the API is ready, the saved answers still work.

## Why it is built like this

- **The page calls the API directly (CORS).** Render's documentation does not say that a rewrite from the page to the API works for POST requests and slow answers. Only the page's own address is allowed.
- **SQLite, read-only.** One server, 50 judgments, a file of 13 MB and no writes. PostgreSQL would add a network connection, and Render's free one ends after 30 days.
- **The data is not in Git.** One file with the database, vectors, PDFs and number report is attached to a GitHub release. The build checks its SHA-256 ([data-bundle.json](../deploy/data-bundle.json)). The model comes from Hugging Face in a fixed version and is checked too.
- **One model thread.** The free server has 0.1 CPU, and several threads would waste most of it. The vectors are exactly the same.

## Protection

- Off by default. Without `NYAYALENS_PUBLIC_DEMO=true`, the API answers only this computer.
- 3 live questions a day for each visitor, and 15 for everyone. A question that does not use the AI service is not counted. The count is kept in memory, so it starts again when the server restarts. The limit of Groq's free plan stays in any case, and no paid plan is used.
- A visitor may be able to fake their address. The limit for everyone does not depend on it.
- ONNX Runtime on Linux reports its use to Microsoft by default. The image switches this off (`ORT_DISABLE_TELEMETRY=1`).
- The Groq key is only in Render's settings. Questions and visitors' addresses are not logged.

## Change the data or the saved answers

From the project folder:

```powershell
backend\.venv\Scripts\python deploy\make_data_bundle.py
backend\.venv\Scripts\python deploy\make_saved_answers.py
```

The first one writes `data/deploy/nyayalens-demo-data-v1.tar.gz` and its checksum. Attach the file to the release `demo-data-v1`. Neither command uploads anything or calls Groq.

## Try both parts on your own computer

```powershell
cd data\deploy; ..\..\backend\.venv\Scripts\python -m http.server 8099 --bind 127.0.0.1
```

In a second window, from the project folder:

```powershell
docker build -t nyayalens-api --build-arg DATA_URL=http://host.docker.internal:8099/nyayalens-demo-data-v1.tar.gz .
docker run --rm --memory 512m --cpus 0.1 -p 127.0.0.1:10000:10000 -e NYAYALENS_PUBLIC_DEMO=true -e NYAYALENS_PAGE_ORIGIN=http://localhost:4173 nyayalens-api
```

In a third window:

```powershell
cd frontend; $env:VITE_API_URL="http://localhost:10000"; npm run build; npx vite preview --port 4173 --strictPort
```

Without a Groq key, live questions say that they do not work. Everything else does.
