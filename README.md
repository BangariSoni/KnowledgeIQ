# KnowledgeIQ

KnowledgeIQ aims to answer questions across authorized videos and documents with citations to the original time, page or line. The current milestone is the offline development setup. The API and frontend are pending.

## Quick start on Windows

Use Git and 64-bit CPython 3.11. Run these PowerShell commands in a fresh clone. The package installation needs access to the package index or a matching local wheel cache.

```powershell
git clone --branch feature/reproducible-project-setup https://github.com/BangariSoni/KnowledgeIQ.git
Set-Location KnowledgeIQ
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
.\.venv\Scripts\python.exe -B -m tools.check_setup
```

Already in a prepared checkout? Run only the last line. Expect **PASS: KnowledgeIQ offline setup verified.** The check runs synthetic fixtures with no credentials. Leave historical live experiments paused.

- [Phase 3 lesson and recovery instructions](PHASE_3_SETUP.md) · [Local HTML edition](PHASE_3_SETUP.html)
- [Delivery checklist](CHECKLIST.md) · [Project blueprint](PROJECT_BLUEPRINT.md)
- [Architecture and feasibility review](PHASE_2_REVIEW.md)
