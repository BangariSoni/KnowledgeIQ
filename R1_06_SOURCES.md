# R1-06 | Register a folder and upload one file

**Verified locally · ₹0 · No Atlas or Gemini requests for R1-06**

[Checklist](CHECKLIST.html) · [Blueprint](PROJECT_BLUEPRINT.html#R1-06) · [MongoDB foundation](R1_05_MONGODB.html)

## 1. Understand the trust boundary

A source is a location the server has approved. For example, a caller sends the word eligibility. Only the server knows which folder that refers to. Sending a drive path, a network share or a parent directory instead returns 403. Registration saves a reference. It does not read the contents of that folder.

| Source ID | Server location | Allowed action |
|---|---|---|
| eligibility | samples/eligibility/library | Register the fictional library as a read-only reference |
| uploads | .local-uploads in the project | Register the destination, then store one bounded file per request |

The demo uses one private operator token and a fixed local-demo tenant. Keep it on localhost with synthetic files. Never enable this on a public host. Identity integration, fine-grained access to nested files and enterprise administration are future work. Treat the demo folder as operator-owned and keep other local users from modifying it.

## 2. Follow the code

[FastAPI routes](knowledgeiq/api/sources.py) check the bearer token, database availability, destination and actual byte count. [Registration service](knowledgeiq/sources.py) maps the approved ID to a root, rejects redirected roots, checks the content and saves the upload. [Catalog](knowledgeiq/storage/catalog.py) scopes reads by tenant and source. [Tests](tests/test_sources.py) exercise these boundaries without using credentials.

| Route | Request | Verified result |
|---|---|---|
| POST /api/v1/sources | JSON containing source_id only | 200 for an approved alias, 403 for a host path |
| GET /api/v1/sources | Private bearer token | Registered IDs and kinds without host paths |
| POST /api/v1/documents?source_id=uploads | X-Filename header and application/octet-stream body | 200 and document_id for a registered upload |

Default storage and Atlas modes cannot use these routes. A missing or short operator token disables the demo. A missing catalog returns 503. With the demo enabled, missing or incorrect credentials return 401. Always provision the local catalog explicitly before using the API.

## 3. Prepare a disposable local database

Use a fresh PowerShell terminal in D:\KnowledgeIQ with the virtual environment activated. Use Docker Desktop only on a machine where its use is authorized. Keep each command in the same terminal. No new Python packages or API keys are required.

`python -B -m tools.check_setup`

`docker run -d --rm --name kiq-source-demo -p 127.0.0.1::27017 mongo:8.0`

Continue only if this created your own new container. The initial image download may require internet access. Docker chooses the free loopback port.

`$env:KIQ_LOCAL_PORT = (docker port kiq-source-demo 27017/tcp).Split(':')[-1]`

`python -m tools.mongo_check --port $env:KIQ_LOCAL_PORT`

Wait for MongoDB PASS including cleanup. This creates the schema and indexes on the disposable local server. Stop if the check fails.

## 4. Start the private API

`$env:KIQ_STORAGE = 'local'`

`$env:KIQ_SOURCE_TOKEN = python -c "import secrets; print(secrets.token_hex(32))"`

`$env:KIQ_SOURCE_TOKEN | Set-Clipboard`

This puts a disposable token on the clipboard for the local Swagger session. Avoid shared or synchronized clipboards. Keep it private and clear it after use. Never paste it in chat or Git.

`python -m uvicorn knowledgeiq.api.app:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log`

Open `http://127.0.0.1:8000/api/v1/docs` in a local browser. Click Authorize, paste just the token and confirm. Use the Local sources group and Try it out for each request.

## 5. Register the sample and test denial

In POST /api/v1/sources, execute `{"source_id":"eligibility"}` twice. Both return 200. Now execute `{"source_id":"C:/private"}`. Expect 403. Confirm GET /api/v1/sources contains only the single approved registration on a fresh database.

Execute POST /api/v1/sources with `{"source_id":"uploads"}`. GET /api/v1/sources now shows both approved IDs. No drive paths should appear.

## 6. Upload a synthetic file

In POST /api/v1/documents set source_id to uploads and X-Filename to manual.md. Select samples/eligibility/library/shared/manual.md as the binary body and execute. Repeat with the same filename and bytes. Compare document_id across responses. The document ID stays the same while each HTTP request has its own request ID.

We use a SHA-256 fingerprint and the submitted name to recognize a matching retry within this source. MongoDB stores the generated relative filename, ID, fingerprint and registered state. The bytes stay on disk under a generated name. The original display name is not stored separately in this first schema. A changed name or content produces a new identity.

## 7. Know the limits

The demo accepts simple ASCII basenames with one extension and at most 16 MiB per request. Supported types are UTF-8 TXT and MD, PDF, MP4, MOV and WebM. Header checks are preliminary. Full parsing, malware scanning and large-file streaming are outside this demo. Keep the training video private. Select synthetic data only.

Expect 413 for excess bytes, 415 for the wrong HTTP content type, and 422 for invalid names or recognizable format mismatches. A confirmed validator rejection removes the newly written file. An ambiguous database timeout can leave a file requiring reconciliation. Keep it until you know whether the database accepted the write.

HTTP 200 confirms registration only. Recursive discovery is R1-07. Extraction, indexing and the R1-22 durable job flow with HTTP 202 remain pending. No background AI work starts.

## 8. End the demo safely

Log out in Swagger and press Ctrl+C in PowerShell. Clear the clipboard if it still holds the demo token. Run the following commands only for this disposable session.

`Remove-Item Env:KIQ_SOURCE_TOKEN, Env:KIQ_STORAGE, Env:KIQ_LOCAL_PORT`

`docker stop kiq-source-demo`

Stopping this disposable container discards its metadata. Files in .local-uploads remain on your machine and are ignored by Git. Review your synthetic uploads before removing any manually. Use a persistent database and managed upload store before relying on durable storage.

## Acceptance record

A real MongoDB 8 container and in-process FastAPI client confirmed anonymous denial, repeated folder registration, a denied arbitrary host path, two scoped registrations, one stored document and one exact file after two identical uploads. The test used a temporary upload directory and a disposable database. Both were removed. The browser walkthrough is provided for practice.
