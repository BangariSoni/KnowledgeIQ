# KnowledgeIQ | Phase 2 personal setup

Use this guide with [CHECKLIST.md](CHECKLIST.md). The personal budget is ₹0. Use personal accounts and fictional data. Stop if a flow requires a card, billing link, credits purchase, paid plan or upgrade. Do not send credentials in chat, screenshots, source files, browser code or terminal commands.

## 1. Gemini API

**Why** — The backend will use hosted embeddings, generation and transcription. A key identifies the project whose quota is used. Having a key does not prove free eligibility.

1. Sign in to [Google AI Studio](https://aistudio.google.com/) with a personal Google account. Review the applicable terms. Complete free account or project verification if offered.
2. Open [API Keys](https://aistudio.google.com/apikey). Select **Create API key**. Use a new project named KnowledgeIQ if offered, or a dedicated unbilled free project. If needed, create it under Dashboard → Projects first. Avoid existing billed projects.
3. Name the key knowledgeiq-dev and select that project. Keep the default Gemini-only restriction if shown. Save the key directly into your password manager.
4. Confirm the selected project shows **Free tier** on the dashboard. Leave **Set up billing** alone. Review [active rate limits](https://aistudio.google.com/rate-limit) for text generation, embeddings and audio. Check each model separately. Zero available quota means pause that test.
5. If project creation is restricted, check the personal account, region and verification status. Do not use a work account or attach a billing account to resolve it.
6. Mark the account setup item only after verifying the project and tier. The separate live test must confirm a small synthetic generation, embedding dimensions and transcription quality. Record model, response status and usage only.

[Key management](https://ai.google.dev/gemini-api/docs/api-key) · [Billing](https://ai.google.dev/gemini-api/docs/billing) · [Terms and data use](https://ai.google.dev/gemini-api/terms)

## 2. MongoDB Atlas

**Why** — The application needs a database user for the driver and a network rule for your PC. Your Atlas website login is separate.

1. Sign in or register at [MongoDB Atlas](https://cloud.mongodb.com/). Create a personal project called KnowledgeIQ. If it already has a Free cluster, reuse it for isolated synthetic data.
2. Open **Database → Clusters → Create**. Choose **Free** (formerly M0). Avoid Flex and Dedicated. Select a nearby region that supports Free. Name the cluster knowledgeiq-dev if the name is editable. Skip optional paid services and sample data.
3. Confirm the estimate shows zero cost and deploy. Wait for the cluster to become available. If Free is missing, verify the region and whether the project already has a Free cluster.
4. Under **Database & Network Access → Database Users**, create a password-authenticated user named knowledgeiq_app. Generate a unique password and save it in your password manager. Grant the built-in readWrite role on the knowledgeiq_dev database only. Restrict the user to the development cluster where offered. Avoid project-wide administrative access. Use the project owner separately to manage search indexes.
5. Under **IP Access List**, add your current public IP only. Prefer a temporary entry for testing. Never select access from anywhere (0.0.0.0/0). Recheck after a network change or expiry.
6. Open the cluster's **Connect → Drivers → Python**. Save the generated connection template privately. Keep the username, password and template in your password manager. Do not use the Atlas account password. For a complete URI, percent-encode special characters in the database credentials locally, once. Preserve the driver options and avoid online encoding services.
7. Mark cluster setup after confirming Free, the scoped database user and the IP rule. Live verification still requires an authenticated ping, scoped synthetic reads and writes, text and vector search, and proof that restricted passages stay out of employee results.

[Free cluster guide](https://www.mongodb.com/docs/atlas/tutorial/deploy-free-tier-cluster/) · [Connection prerequisites](https://www.mongodb.com/docs/atlas/connect-to-database-deployment/)

## 3. Private local handoff

The account steps require your own sign-in. Report only “Gemini Free ready” or “Atlas Free ready”. Keep the actual values private. Before a live test, open a fresh personal PowerShell window and use hidden prompts there if needed. Avoid screen sharing while copying secrets.

```powershell
$env:GEMINI_API_KEY = [System.Net.NetworkCredential]::new('', (Read-Host 'Gemini API key' -AsSecureString)).Password
$env:MONGODB_URI = [System.Net.NetworkCredential]::new('', (Read-Host 'Complete MongoDB driver URI' -AsSecureString)).Password
```

These values are available as plain environment variables only in that shell and its child processes. Another already-running app cannot read them through its own environment. Run future checks from that same shell. Never echo them or put them in a Git remote. Close the window after testing. Saving a value is not a live connection check.

## 4. Docker Desktop

**Why** — The client sends commands to an engine. A version number from the client alone cannot prove that the engine runs containers.

```powershell
docker desktop status
docker version
docker compose version
wsl --list --verbose
docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges hello-world:latest
```

If stopped, use `docker desktop start` and wait for the engine. A missing Linux pipe can mean the engine has not started. Check that the intended context is desktop-linux and WSL reports version 2. The first run may pull the official test image. Success prints “Hello from Docker!” and removes the container. The image stays cached. Do not reset Docker or delete existing volumes to troubleshoot startup.

This personal check is separate from the KnowledgeIQ Compose deployment. Review [Docker Desktop licensing](https://docs.docker.com/subscription-billing/desktop-license) before using it for an employer.
