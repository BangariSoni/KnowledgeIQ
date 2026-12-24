# R1-07 | Recursive file discovery

**Verified locally · ₹0 · No Atlas or Gemini calls · Implementation 97aa658**

[Checklist](CHECKLIST.html) · [Blueprint](PROJECT_BLUEPRINT.html#R1-07) · [Source registration](R1_06_SOURCES.html)

## 1. Run the smallest example

In PowerShell, open D:\KnowledgeIQ with the virtual environment active. Run the following command. No Docker, credentials, internet connection or training video is required.

`python -m tools.inventory`

The [local walkthrough](tools/inventory.py) reads the fixed fictional fixture only. It accepts no folder path from the caller. On the unchanged checkout, look for these two entries, a discovered count of 2 and truncated set to false.

| Relative path | Kind | Meaning |
|---|---|---|
| shared/manual.md | document | Candidate for Markdown extraction |
| shared/training.vtt | subtitle | Caption candidate for later validation |

A discovered file passed a name and read-access check. It may still contain corrupt or unexpected bytes. No text extraction, video decoding, database writes or indexing occur during the scan.

## 2. Start from the permitted folder

R1-06 registered eligibility as a server-owned alias. The [registry](knowledgeiq/sources.py) checks tenant, source ID, kind, root reference and policy on each HTTP request. This demo has no reviewer identity. The [scanner](knowledgeiq/inventory.py) therefore starts inside shared, without listing the parent or reporting restricted siblings. Upload storage is separate. The CLI is a fixture walkthrough, independent of HTTP registration.

## 3. Follow the traversal

Imagine shared contains a/manual.md and b/deep/lesson.MP4. The scanner starts with shared on a list of folders to visit. It takes one folder off the list, checks it, and visits each child. Folders go onto the list for later. Files receive a status. The current folder handle closes before the next folder opens. This explicit stack avoids the Python recursion limit. Output is sorted by relative path using forward slashes.

| Status | Meaning | What to do |
|---|---|---|
| discovered | Readable regular file with a recognized extension | Validate and extract later |
| unsupported | Unknown or missing extension | Review support before adding a parser |
| inaccessible | Nested folder or file disappeared or could not be read | Check access and scan again |
| skipped | Redirect, hard link, changed file or special entry | Check the source without following the link |

Recognized document suffixes are PDF, TXT and MD. Video suffixes are MP4, MOV and WebM. VTT and SRT are subtitle candidates. Matching ignores extension case. The scanner opens supported files to check access and metadata without loading their contents.

## 4. Understand file IDs

A SHA-256 digest of the tenant, source alias and relative path forms external_id. Separators keep these three inputs distinct. Repeating a scan or editing a file in place keeps its identity. The same filename in a second folder gets a different identity. Two independent checkouts agree because the drive prefix is excluded.

This ID identifies a location. It cannot detect a change of content. Renames or moves create new IDs, and replacing a file at the same path reuses its ID. Future version checks need a content fingerprint or a provider version. A connector with a durable provider ID can preserve identity across renames.

## 5. Interpret partial scans

The local synchronous scan stops after 1,000 child entries, including directories. A further entry sets truncated to true. A folder may also be inaccessible even when truncated is false. Inspect both the flag and status counts. Missing counts mean zero. A missing shared root fails the request. A successful empty inventory means an accessible empty tree. Never infer deletions from this preview.

The demo assumes an operator-owned local folder. It skips symbolic links, Windows junctions and other reparse points, hard-linked files and special files. It cannot guarantee a consistent snapshot while another process is changing the tree. Background jobs, permission-aware synchronization and persistent version state remain separate work.

## 6. Repeat the HTTP check

Follow sections 3–5 of the [R1-06 guide](R1_06_SOURCES.html) to start a disposable local database, create its schema, start the local API, authorize in Swagger and register eligibility. No upload is necessary. Keep the database and the API on loopback. Leave Atlas disabled.

Open the GET operation at `/api/v1/sources/{source_id}/inventory` and enter `eligibility`. Select Execute twice. Compare inventory.entries and their external_id values. Each HTTP response has its own request_id. Use the cleanup steps from R1-06 when finished.

| Check with local demo enabled | Expected HTTP result |
|---|---|
| Missing bearer token | 401 |
| Unregistered folder or uploads alias | 403 |
| Registered eligibility | 200 with the two shared entries |
| Missing shared directory | 503 without a host path |

The [API](knowledgeiq/api/sources.py) is read-only for discovery. It does not create jobs or mark files ready.

## 7. Verify the acceptance fixture

`python -B -m unittest discover -s tests -p test_inventory.py`

The [six tests](tests/test_inventory.py) create temporary folders. The baseline tree has four document candidates, a video candidate, a subtitle candidate, an archive and an extensionless file. The exact expected result is six discovered and two unsupported. An excluded sibling never contributes to the count. The tests also cover repeated names, edits, access failures, links, a work limit, missing roots and API permissions. The sample bytes are intentionally synthetic and do not test parsers.

`python -B -m tools.check_setup`

All 98 offline tests passed. A separate in-process FastAPI run against a disposable MongoDB 8 server confirmed access denials, two matching scans, agreement with the local scanner and zero writes to documents. The container was removed. R1-08 will extract PDF, TXT and Markdown content with source locations.
