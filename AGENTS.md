# KnowledgeIQ Python teaching convention

For every new or edited project-owned Python file, including tests and tools, begin with a brief overview of its purpose. Add a short comment immediately before each function or method explaining its job. Add a beginner-friendly side comment to each code line, including continuation lines. Explain what the line does in context and keep the explanation current when editing.

Keep comments outside literal strings, prompts and test data. Preserve the original values and behavior. Exclude virtual environments, generated files and third-party code. After edits, apply the automatic testing exception for R1-26A–E below. Keep the manual workflow for other milestones.

## Delivery priority

Prioritize clean, modular end-to-end implementation, tests and verification across both releases. Keep updates brief. Maintain CHECKLIST.md as the only Markdown project tracker and edit project documentation directly in HTML. Keep setup and recovery instructions current. Defer new tutorials, the complete learning path and interview preparation until end-to-end delivery. Preserve Markdown input fixtures for ingestion tests.

## Standing instructions for KnowledgeIQ milestones

Apply these defaults whenever the user starts or continues a milestone, even with a short prompt like “Start R1-18”. Follow any explicit changes the user makes for the current task.

- Read the relevant sections of PROJECT_BLUEPRINT.html and CHECKLIST.md for scope, dependencies, acceptance criteria and outstanding work. Follow the blueprint and prioritize end-to-end delivery.
- Use clean, modular, production-minded code. Reuse tested components, avoid unnecessary dependencies, preserve authorization boundaries and test success, failure and access cases.
- Keep spending at ₹0. Make no live Gemini calls, including free-tier checks, unless the user explicitly authorizes them. Use local fixtures and network-isolated test doubles. Label simulated results and leave live verification pending.
- Maintain CHECKLIST.md and relevant HTML documentation only. Keep AGENTS.md for project instructions. Avoid duplicate Markdown guides and defer interview lessons until delivery.
- For each new milestone or group of related milestones, create a new descriptive Git branch without “codex” in its name. Resume existing work on its milestone branch. Preserve unrelated edits. Follow the manual command workflow below. Update progress accurately and give the user commands to commit only scoped files, push to GitHub and verify the remote commit. Do not merge unless requested.
- Report the result briefly, including test results, pending limitations and the branch link. These branch and push defaults apply to implementation work, not discussion-only requests.

## Token-efficient development

Apply these defaults in every KnowledgeIQ chat and milestone unless the user explicitly changes them. Preserve the existing quality, security, authorization and ₹0 requirements.

- Prioritize implementation and correctness. Group 2–3 related milestones when scope permits.
- Read only relevant files and sections. Reuse known context, avoid repeated discovery and limit command output to summaries and actionable errors.
- Keep progress updates and explanations brief. Keep CHECKLIST.md and required HTML updates concise. Defer tutorials and interview preparation until delivery.
- R1-26A through R1-26E only, across chats until these tasks are complete, run relevant local test commands automatically without asking the user for approval. This includes unit, integration, regression, local browser tests and offline benchmarks for shared, portfolio and enterprise code affected by this work. Use existing local dependencies, synthetic fixtures and isolated test resources in D:\KnowledgeIQ. Fix failures and rerun affected checks. Report concise results separately from user-reported evidence.
- This exception covers tests only. Keep Gemini and other external inference disabled, spend ₹0 and preserve the existing 8081 stack and volumes. Do not download, install, deploy, publish, access private material or change live services under this exception. Hosted checks and deployment require separate authorization.
- Outside the R1-26A–E test exception, the user runs all commands, including tests, inspection, setup, linting, builds, Docker, browser checks, Git operations and verification. Use direct file reading and editing for implementation. Only execute other commands when the user explicitly requests them.
- For R1-26A–E, run affected local tests and offline diagnostics as part of implementation. Do not pause for confirmation or hand those checks back to the user when they can run locally. If blocked, report the specific prerequisite and continue independent checks. This exception expires when R1-26A–E are complete.
- For commands that remain manual, give short, numbered steps with copy-ready PowerShell commands starting from D:\KnowledgeIQ, prerequisites and expected success markers. Group independent commands and request only the pass summary or relevant error lines with secrets removed. Wait for results before dependent steps. Reuse reported results and avoid unnecessary reruns.
- Record user-reported results accurately. Keep unverified acceptance criteria pending in CHECKLIST.md. Never mark an unverified milestone complete or claim a commit or push without evidence.
- Remind the user to start a fresh chat after completing a milestone group or when visible context usage reaches 65–75%, whichever comes first. If usage is already higher, remind them at the next safe checkpoint. If no meter is available, use milestone boundaries and avoid guessing percentages.
- At each reminder or requested chat switch, provide a short, copy-ready prompt for the next chat. Include D:\KnowledgeIQ, the current branch, commit and push status, completed milestones, work in progress, pending manual checks or approvals, and the next milestones in order. Identify the first action to resume and tell the next chat to follow AGENTS.md and check the relevant tracker and blueprint sections. Use current project facts and flag any unsaved or uncommitted work.
