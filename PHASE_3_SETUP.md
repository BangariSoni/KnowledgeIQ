# KnowledgeIQ · Phase 3 · Offline project setup

**R1-03 verified · Windows x64 · CPython 3.11 · ₹0**

A new developer can clone the project, install six pinned distributions and run the complete offline suite without the previous tutor folder, private recordings, a database connection or an AI key. This is the foundation for a later API. Hosted experiments remain paused.

[Quick start](README.md) · [Delivery checklist](CHECKLIST.md) · [Blueprint](PROJECT_BLUEPRINT.md) · [Architecture review](PHASE_2_REVIEW.md)

## 1. Start from a clean checkout

Use PowerShell, Git and 64-bit Python 3.11 with the Windows launcher. Access to the private GitHub repository is required for cloning. The first installation downloads free packages. After installation the checks run locally. If you already have this branch, open its project root and skip cloning.

```powershell
git clone --branch feature/reproducible-project-setup https://github.com/BangariSoni/KnowledgeIQ.git
Set-Location KnowledgeIQ
```

### Create, install, verify

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
.\.venv\Scripts\python.exe -B -m tools.check_setup
```

1. The virtual environment gives this checkout its own Python packages. Use the explicit interpreter path so activation scripts and global packages cannot select the wrong interpreter.
2. Pip reads the exact versions and SHA-256 hashes in requirements.lock. It accepts only matching wheels. A changed download fails the integrity check. Never remove the hash to get past an error.
3. The verification command reads the offline configuration, checks packages and Git exclusions, runs Ruff and executes the local suite. The -B option prevents Python bytecode writes.

For an existing, prepared checkout, repeat only the verification command. No Gemini, Atlas, Docker, Node or Angular setup is required at this milestone.

## 2. Understand the project boundary

**Decision D04.** Begin with one small Python package. Importing knowledgeiq opens no connections. The configuration functions play the role of typed configuration in a .NET application. Keep the experimental scripts in tools and the fictional inputs in samples. Introduce FastAPI at R1-04 when a request contract needs it.

| File | Responsibility |
|---|---|
| knowledgeiq/__init__.py | Identify the application package without startup work. |
| knowledgeiq/config.py | offline_mode accepts only offline. find_ffmpeg locates a local executable, including paths with spaces. |
| .env.example | Documents the two optional shell variables. It contains no credentials. The application reads the process environment directly and does not load dotenv files. |
| requirements.lock | Pin PyMongo and dnspython for existing Atlas test imports, pypdf and Pillow for the PDF fixture, imageio-ffmpeg for local media and Ruff for code checks. |
| pyproject.toml | Define Ruff's Python target, line width and syntax and name checks. |
| tools/check_setup.py | verify_lock checks versions. verify_git checks exclusions and tracked paths. main runs pip check, lint, formatting and the guarded test suite. |
| tests/test_setup.py and tests/test_feasibility.py | Cover defaults, invalid settings, explicit paths, local audio decoding, PDF extraction and blueprint consistency. |

### Safe defaults

KIQ_MODE defaults to offline. KIQ_FFMPEG is optional. An explicit override must be an absolute path to an existing file. Otherwise the resolver prefers the bundled Windows executable and then looks on PATH. The locked wheel is larger than a system-only dependency, but a new developer needs no separate FFmpeg installation. Only override it with a trusted local executable.

The historical live probes still exist. Do not run them during this pause. The setup runner blocks Python socket connections during test discovery and execution. It is a regression guard, not a machine-wide firewall. The Git check covers designated private paths and cannot detect every secret embedded in source code.

## 3. Read the verification result

```text
Mode: offline | FFmpeg: available
No broken requirements found.
All checks passed!
4 files already formatted
Ran 68 tests
OK
PASS: KnowledgeIQ offline setup verified.
```

Ruff checks syntax and undefined or unused names across the application, tools and tests. Formatting checks cover the new foundation code. Direct fixture tests may skip missing optional tools. The full setup command requires the complete locked environment and treats skips as incomplete.

| Acceptance case | Observed evidence |
|---|---|
| Clean installation | At implementation commit b94a5ca a separate local Git clone with a space in its path used Python 3.11.9 x64, a new .venv and all six locked wheels. The previous tutor folder and working environment were absent from PATH. |
| Offline verification | The clean clone installed with the local wheel cache and passed all 68 tests with zero skips. The working checkout passed too. No model requests or database calls were needed. |
| Boundary | The test suite accepted a decoder path containing spaces. The bundled decoder ran the eight-second synthetic media check without PATH configuration. |
| Failure | Unsupported mode and relative decoder path both stopped with exit code 1. No private values were printed. |
| Repository | Git excluded private environment files, root MP4s, virtual environments and generated audio. The sanitized configuration example remained tracked. |

The first Git check misread Windows line endings. Passing null-separated paths fixed the comparison. Formatting checks also caught two files that needed reflow. Both issues were corrected before the clean-clone pass.

## 4. Recover from setup errors

| Symptom | Action |
|---|---|
| Python launcher cannot select 3.11 | Check py -0p and install the 64-bit 3.11 interpreter. This lock targets Windows x64. Other platforms require separately verified hashes. |
| Missing distribution or version drift | Run the installation command inside a fresh virtual environment. Check the interpreter path before changing any global package. |
| Hash mismatch or missing wheel | Stop. Verify the platform, package source and reviewed lock. Do not disable hash checking. |
| Unsupported mode or decoder override | Clear the optional settings in this shell and verify again. |
| Git check fails | Run from a Git clone. Inspect git status and .gitignore. Keep keys, private recordings and generated captions out of commits. |
| A test fails or skips | Read the first failing test. Check the installed packages and FFmpeg setting. Do not use a live provider to repair an offline test. |

```powershell
$env:KIQ_MODE = $null
$env:KIQ_FFMPEG = $null
.\.venv\Scripts\python.exe -B -m tools.check_setup
```

For an isolated workstation with a trusted matching wheel cache, replace the normal installation line with the command below. Substitute the actual cache folder. This is the installation path used for clean verification.

```powershell
.\.venv\Scripts\python.exe -m pip install --no-index --find-links "C:\path\to\wheels" -r requirements.lock
```

## 5. Teach back

**Why do we need a lock and an isolated environment?** The environment separates projects. The lock identifies which package versions and files are acceptable. A fresh clone tests whether the instructions work without hidden local state.

**Interview answer.** I made the project reproducible on Windows by pinning dependencies and testing a clean clone against synthetic fixtures. A local decoder removed a dependency on a previous project. I blocked Python network connections in the test runner so development checks do not consume model quota.

**Next milestone · R1-04.** Add typed FastAPI requests, request IDs, health routes and safe validation errors. Keep the first text-to-citation journey and deployment as later acceptance checks. G1 remains open.
