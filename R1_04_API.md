# KnowledgeIQ · FastAPI foundation

**R1-04 verified · 75 offline tests passed · ₹0 · Zero Gemini calls**

The backend now accepts local HTTP requests. You can check whether the process is alive, whether startup finished and whether a question has the correct shape. This milestone includes no database access, authentication, retrieval or generated answers.

[Quick start](README.md) · [Checklist](CHECKLIST.md) · [Blueprint](PROJECT_BLUEPRINT.md) · [API tests](tests/test_api.py)

## 1. Start the server

Use the feature/fastapi-foundation branch, Windows x64 and CPython 3.11. From the repository root, create the environment with py -3.11 -m venv .venv only if it is missing. Install the updated lock once in a new checkout. The package installation may use the internet. Verification and the server run locally without credentials.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
.\.venv\Scripts\python.exe -B -m tools.check_setup
```

Run the following command in PowerShell. Uvicorn calls the factory, binds to this computer only and keeps the terminal busy until Ctrl+C. The access log is disabled so request paths stay out of the console.

```powershell
.\.venv\Scripts\python.exe -B -m uvicorn knowledgeiq.api.app:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

Open [interactive Swagger docs](http://127.0.0.1:8000/api/v1/docs) or the [OpenAPI JSON](http://127.0.0.1:8000/api/v1/openapi.json). Both require the server to be running. Swagger scripts and styles are local. Leave the historical Gemini experiments paused.

## 2. Trace one request

**Decision D05.** Use a versioned router and a dedicated validation action while the answer pipeline is pending. A successful request proves the JSON is well formed. It grants no access to the selected sources. The future answer endpoint must check identity, permissions and evidence before answering.

1. Open POST /api/v1/answers/validate in Swagger. Choose Try it out and use the synthetic example below.
2. The middleware assigns a fresh UUID. The server ignores any incoming request ID so a caller cannot reuse another trace.
3. FastAPI invokes Pydantic to check the input. Extra fields such as role are rejected. Invalid requests stop before the route executes.
4. The route returns the submitted source count and a status. Compare request_id in the JSON with X-Request-ID in the response headers. Both refer to this one request.

```json
{"question":"Which queue handles cancellation?","source_ids":["sample-manual"]}
```

For a valid request expect HTTP 200, status valid and source_count 1. Replace the question with spaces and execute again. Expect HTTP 422 with code invalid_request, a safe message and a different request ID. The response omits submitted values and parser internals.

### Input limits

These are initial local contract choices for R1-04. Adjust them with tests before expanding the product. They are independent of provider token limits.

| Field | Rule | Reason |
|---|---|---|
| question | A string of 1–2,000 characters containing at least one non-whitespace character | Reject empty questions and keep the exercise bounded. |
| source_ids | A list of 1–20 IDs, each 1–128 characters without whitespace | Make the requested scope explicit. IDs are opaque and unverified. |
| Other fields | Rejected | A caller cannot supply a role or tenant in this body. |

## 3. Inspect health and errors

| Operation | Successful response | Failure scenario |
|---|---|---|
| GET /api/v1/health/live | 200 alive | A stopped process cannot answer a probe. |
| GET /api/v1/health/ready | 200 ready after offline startup | A reachable unready app returns 503 not_ready and Retry-After 5 in seconds. |
| POST /api/v1/answers/validate | 200 valid with the selection count | 422 invalid_request for rejected input. |

Liveness asks whether the process can respond. Readiness asks whether it has finished initializing the current offline service. A successful readiness check makes no claim about Atlas or Gemini. Missing routes return 404, unsupported methods return 405 with Allow, and unexpected application errors return a generic 500. Error responses contain code, message and request_id. The ID supports correlation. Durable request logging is still pending.

To check both probes in a second PowerShell window, run the following while the server is active.

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/live
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/ready
```

## 4. Read the code

| File | What to follow |
|---|---|
| [Application factory](knowledgeiq/api/app.py) | create_app assembles the app. lifespan checks offline configuration and manages readiness. trace sets the ID. invalid, http_error and error_response keep public errors consistent. |
| [Contracts](knowledgeiq/api/contracts.py) | QuestionRequest is the input DTO. TracedResponse gives Health, Validated and ApiError a common identifier. |
| [Versioned routes](knowledgeiq/api/routes.py) | live, ready and validate_question are thin HTTP handlers, similar to controller actions in ASP.NET. They contain no data access or model calls. |
| [API tests](tests/test_api.py) | TestClient exercises the app in memory. Check boundary values, malformed input, status codes, startup, shutdown and documented schemas. |
| [Setup runner](tools/check_setup.py) | local_only wraps Python socket connections during test discovery and execution. It permits numeric loopback addresses for Windows asyncio and rejects remote hosts. This guard applies to the test process only. |

FastAPI defines routes, Pydantic describes their data and Uvicorn hosts the service. fastapi-offline supplies local Swagger files. HTTPX2 supports the installed Starlette test client. The Windows lock now contains 24 distributions including transitive dependencies. Docker, frontend and persistence remain separate milestones.

## 5. Evidence and recovery

**Acceptance record · c12939e.** The working directory and a clean Git clone both passed 75 tests with zero skips. The six API tests and one network-guard test extend the earlier 68 checks. A separate Uvicorn run on loopback returned 200 for both probes and valid input, and 422 for invalid input. All four header IDs matched their JSON bodies. Chrome displayed the three operations and local schemas. No API key, external AI call or Atlas session was required.

The original test guard blocked the internal socket pair Windows uses for asynchronous events. The revised guard allows 127.0.0.1 and ::1 and rejects remote destinations. A mock test verifies both behaviors without connecting externally.

| Symptom | Recovery |
|---|---|
| Missing dependency | Install the current requirements.lock with the same environment interpreter used to launch Uvicorn. |
| Address already in use | Choose another loopback port and change the port in the browser URL. |
| Startup rejects KIQ_MODE | Clear the override or set it to offline. Live mode remains unsupported. |
| 422 when validating a question | Check the required fields, lengths and JSON syntax. Do not paste private data into the example. |

**Teach back.** Why might an application be alive yet unready? How can support trace a request without including the question in an error?

**Interview answer.** I separated the HTTP contract from business logic and tested it with local inputs. I generate a request ID for both successful and rejected requests and verify that OpenAPI documents the response clients receive. This lets the frontend integrate against a stable contract while the storage and retrieval layers are developed separately.

**Next milestone · R1-05.** Introduce scoped persistence, schema validation and index checks with controlled outage tests. G1 remains open. No cloud work is part of R1-04.
