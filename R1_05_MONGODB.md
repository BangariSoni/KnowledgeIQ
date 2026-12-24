# R1-05 | MongoDB foundation

**Local MongoDB passed · Free Atlas verified · ₹0 · No Gemini calls**

[Checklist](CHECKLIST.html) · [Blueprint](PROJECT_BLUEPRINT.html#R1-05) · [API lesson](R1_04_API.html)

## 1. Understand what we store

Imagine two teams both have a file called lesson.pdf. A tenant identifies an organization. A source identifies an approved location inside that organization. The same file ID can occur in another source without overwriting the first file.

| Collection | Unique identity | Other required strings |
|---|---|---|
| sources | tenant + source_id | kind, root_ref, policy_id |
| documents | tenant + source_id + external_id | path, fingerprint, status |

[Catalog code](knowledgeiq/storage/catalog.py) installs strict MongoDB validators. Each named field must contain nonblank text. MongoDB supplies an ObjectId. Unknown fields are rejected. Never store credentials in a reference. These rules check shape and uniqueness. They cannot verify a source exists, a fingerprint is correct or a policy grants access.

## 2. Separate setup from requests

Provisioning creates missing collections and a unique compound index on each. Running it twice checks that setup can be repeated safely. On a schema mismatch stop and review a migration. Do not drop a collection to fix a failed check. A partial setup can leave earlier successful operations in place.

The Catalog receives a trusted tenant and a frozen set of allowed source IDs. It filters inside the database. Empty access returns nothing. A denied document and a missing document both return no result. The initial source list returns up to 100 IDs and kinds. Authentication, policy resolution and ingestion are separate work. No public catalog endpoint accepts a scope.

## 3. Repeat the offline tests

In PowerShell from D:\KnowledgeIQ with the virtual environment active, run `python -B -m tools.check_setup`. The suite forces storage off and mocks driver failures. No keys, paid resources or hosted calls are needed.

## 4. Reproduce the real local check

With Docker Desktop running, start a disposable instance using `docker run -d --rm --name kiq-r105-demo -p 127.0.0.1::27017 mongo:8.0`. The first use may download the image. Only continue if the new container started.

Run `docker port kiq-r105-demo 27017/tcp`. Substitute the number after the colon for PORT in `python -m tools.mongo_check --port PORT`. Repeat once. The [verification tool](tools/mongo_check.py) checks both validators, duplicate rejection, allowed and denied reads, then deletes and counts only its random probe tenant's rows. On interruption, inspect any leftover probe records before cleanup.

Run `docker stop kiq-r105-demo` to remove that temporary instance. No production or Atlas outage is needed.

## 5. Understand the outage test

[FastAPI](knowledgeiq/api/app.py) owns one optional pool per lifespan. [Readiness](knowledgeiq/api/routes.py) uses a worker thread so a slow database call does not block the event loop. The controlled test used an injected local client and the real HTTP handlers. Both probes returned 200 before shutdown. After stopping MongoDB, ready returned 503 with Retry-After 5 and live returned 200. [Offline tests](tests/test_storage.py) also simulate recovery to 200.

With KIQ_STORAGE disabled, ready only reports local startup. With storage enabled, ready checks that both collections are listed. Provisioning separately verifies validators and indexes. Readiness alone cannot prove write or search permissions.

## 6. Verify free Atlas privately

Start with `python -m tools.mongo_check --atlas-ping` on your authorized unbilled Free cluster. This command stops after an authenticated ping. It never runs setup or writes test records. Manual checks allow 12 seconds for server selection and 10 seconds for connection setup within a 15-second operation budget. FastAPI keeps its shorter limits.

If ping fails, check the cluster is running and your current public IP is in the Atlas project access list. Check the bare hostname and network DNS if indicated. Keep TLS verification enabled. Only share sanitized PASS or CHECK lines. A timeout alone does not identify the cause.

After PASS authenticated ping, run `python -m tools.mongo_check --atlas`. Confirm the target, type yes and enter the bare hostname ending in .mongodb.net, database username and original password in hidden prompts. Do not paste a URI, screenshot or credentials into chat. The tool creates persistent schema and ordinary unique indexes in knowledgeiq_dev.sources and knowledgeiq_dev.documents. Existing Phase 2 search collections are untouched.

Expect a fresh PASS authenticated ping, three catalog PASS lines followed by **MongoDB PASS including cleanup**. If CHECK appears, stop and inspect the last successful stage, cluster availability, current IP access, development database permissions, schema and cleanup. Do not enable billing. Share only the status lines.

**Verified outcome** · The initial timeout and TLS handshake error cleared after the operator added the current IP to the Atlas project access list. The operator reported PASS for authenticated ping, schema and indexes on repeat setup, duplicate and malformed record rejection, scoped reads and isolation, then MongoDB PASS including cleanup. The outage test used only the disposable local server. No further Atlas call is required.

## 7. Connect the API only when needed

The [client](knowledgeiq/storage/client.py) defaults to KIQ_STORAGE=disabled. For an approved Atlas run supply KIQ_STORAGE=atlas and KIQ_ATLAS_HOST, KIQ_ATLAS_USER and KIQ_ATLAS_PASSWORD through private process settings before starting the API per README. Use a runtime account with only required access. The hidden verification prompts do not persist these values. Keep KIQ_MODE=offline. Never commit secrets.

## 8. Keep the preview current

Save CHECKLIST.md, run `python -m tools.preview`, then refresh CHECKLIST.html. In VS Code reopen the saved Markdown with Ctrl+Shift+V. On GitHub select the branch containing your changes. Check only the release row when its full acceptance criteria pass.
