# KnowledgeIQ Python teaching convention

For every new or edited project-owned Python file, including tests and tools, begin with a brief overview of its purpose. Add a short comment immediately before each function or method explaining its job. Add a beginner-friendly side comment to each code line, including continuation lines. Explain what the line does in context and keep the explanation current when editing.

Keep comments outside literal strings, prompts and test data. Preserve the original values and behavior. Exclude virtual environments, generated files and third-party code. Check the relevant tests after edits.

## Delivery priority

Prioritize clean, modular end-to-end implementation, tests and verification across both releases. Keep updates brief. Maintain CHECKLIST.md as the only Markdown project tracker and edit project documentation directly in HTML. Keep setup and recovery instructions current. Defer new tutorials, the complete learning path and interview preparation until end-to-end delivery. Preserve Markdown input fixtures for ingestion tests.

## Standing instructions for KnowledgeIQ milestones

Apply these defaults whenever the user starts or continues a milestone, even with a short prompt like “Start R1-18”. Follow any explicit changes the user makes for the current task.

- Read PROJECT_BLUEPRINT.html and CHECKLIST.md for scope, dependencies, acceptance criteria and outstanding work. Follow the blueprint and prioritize end-to-end delivery.
- Use clean, modular, production-minded code. Reuse tested components, avoid unnecessary dependencies, preserve authorization boundaries and test success, failure and access cases.
- Keep spending at ₹0. Make no live Gemini calls, including free-tier checks, unless the user explicitly authorizes them. Use local fixtures and network-isolated test doubles. Label simulated results and leave live verification pending.
- Maintain CHECKLIST.md and relevant HTML documentation only. Keep AGENTS.md for project instructions. Avoid duplicate Markdown guides and defer interview lessons until delivery.
- For each new milestone, create a new descriptive Git branch without “codex” in its name. Resume existing work on its milestone branch. Preserve unrelated edits. Run the relevant tests and offline setup checks, update progress accurately, commit only scoped files, push to GitHub and verify the remote commit. Do not merge unless requested.
- Report the result briefly, including test results, pending limitations and the branch link. These branch and push defaults apply to implementation work, not discussion-only requests.
