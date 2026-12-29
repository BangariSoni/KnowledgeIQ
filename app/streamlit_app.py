# Local KnowledgeIQ interface. Each browser session owns one temporary workspace.
import io  # Read PDF pages from memory.
import logging  # Log only fixed diagnostic codes.
from uuid import uuid4  # Give cleared sessions new widget identities.
import os  # Read an optional application key only after explicit consent.
import sys  # Locate the shared package when launched by Streamlit.
from time import monotonic  # Enforce a short pause after repeated failed sign-ins.
from pathlib import Path  # Resolve paths independently of the working directory.

import streamlit as st  # Draw the interactive workspace.
from pypdf import PdfReader  # Read the cited page without executing PDF content.

ROOT = Path(__file__).resolve().parents[1]  # Locate KnowledgeIQ.
if str(ROOT) not in sys.path:  # Avoid adding duplicate paths on reruns.
    sys.path.insert(0, str(ROOT))  # Use this checkout's shared code.
from knowledgeiq.gemini_chat import Budget, Gemini, Unavailable  # Share speech and conversation services.
from knowledgeiq.invitations import admit, allowed  # Gate all workspace access before loading visitor data.
from knowledgeiq.diagnostics import measure  # Emit anonymous operation timings on the server only.
from knowledgeiq.portfolio import Workspace, example_files, reference, validate_upload  # Share workflow rules.
from knowledgeiq.media import MediaFailure  # Distinguish safe video diagnostics.
from knowledgeiq.video_draft import MAX_VIDEO  # Keep the upload widget aligned with the decoder.

st.set_page_config(page_title="KnowledgeIQ · Library", page_icon="📚", layout="wide")  # Name the tab.
st.html(ROOT / "app/workspace.css")  # Load only the application's own styles.
state = st.session_state  # Keep private state out of global caches.

# Recheck the current invitation on every page run and evidence dialog.
def authorized():  # Never trust browser-supplied workspace identifiers.
    grant = state.get("grant")  # Read the server-side session grant.
    return grant is not None and grant.valid(allowed(os.environ.get("KIQ_INVITE_HASHES", "")))  # Recheck expiry and revocation.

# Exchange the password widget value before rendering the next page.
def sign_in():  # Clear the entered code on both success and failure.
    code = state.pop("invite_input", "")  # Discard the plaintext immediately after this callback.
    if monotonic() < state.get("pause_until", 0):  # Check again on submit.
        return  # Do not process more guesses during the pause.
    grant = admit(code.strip(), allowed(os.environ.get("KIQ_INVITE_HASHES", "")))  # Use server configuration only.
    if grant:  # Start a clean workspace.
        state.clear()  # Remove sign-in widget state.
        state.grant = grant  # Retain only the temporary grant.
    else:  # Never reveal the expected code or available invitations.
        state.failures = state.get("failures", 0) + 1  # Count unsuccessful attempts in this connection.
        if state.failures % 5 == 0:  # Slow repeated mistakes.
            state.pause_until = monotonic() + 30  # Apply a per-session delay.

if not authorized():  # Stop before creating any upload, key or inference controls.
    if "workspace" in state:  # Expired or revoked access must not preserve old data.
        state.workspace.clear()  # Revoke old evidence handles.
        state.clear()  # Forget the visitor's key and uploads.
    st.title("KnowledgeIQ")  # Identify the private preview.
    st.subheader("Invitation required")  # Explain the access policy.
    if not allowed(os.environ.get("KIQ_INVITE_HASHES", "")):  # No implicit open mode.
        st.info("Access is closed. Ask the owner to configure invitations.")  # Report configuration status only.
    else:  # Accept codes only through a masked form.
        st.caption("Use your private invite code to open a temporary library for 30 minutes. Clearing the session signs you out.")  # Explain the lifetime.
        if monotonic() < state.get("pause_until", 0):  # Display the active delay.
            st.warning("Too many attempts. Wait 30 seconds before submitting again.")  # Allow a later resubmit.
        elif state.get("failures"):  # Avoid revealing whether an invite previously existed.
            st.error("Invite code not accepted.")  # Generic rejection.
        with st.form("invitation", clear_on_submit=True):  # Avoid submitting while typing.
            st.text_input("Invite code", type="password", key="invite_input", max_chars=64, autocomplete="off")  # No URL tokens.
            st.form_submit_button("Open library", type="primary", on_click=sign_in)  # Validate only on submit.
    st.stop()  # Do not render any workspace elements.

if "workspace" not in state:  # Initialize once for this connection.
    with measure("workspace"):  # Capture the empty workspace baseline after authorization.
        state.workspace = Workspace()  # Give this visitor an independent library.
    state.session_id = uuid4().hex  # Keep browser widget keys unique across resets.
    state.sequence = 0  # Distinguish new upload and editor widgets.
    state.example = False  # Offer preset questions only for the sample.
ws = state.workspace  # Shorten references in the view.

# Keep an application-wide ceiling across resets and visitor sessions.
@st.cache_resource(show_spinner=False)  # Share the counter without storing credentials.
def allowance():  # Bound user-initiated actions until restart.
    return Budget(10)  # No retries, including after a failed attempt.

# Construct a client only for a deliberate, permitted action.
def provider():  # Never store credentials in the library.
    if not authorized():  # Check the grant immediately before a provider action.
        st.rerun()  # Let the page clear revoked access.
    if not confirmed:  # Require explicit consent before accessing configuration.
        raise Unavailable("Review and enable Gemini access in the sidebar.")  # Block external transfer.
    return Gemini(personal or os.environ.get("KIQ_GEMINI_APP_KEY", ""), allowance(), confirmed=confirmed)  # Use one key.

# Apply a change and replace any previous file selection or editor.
def change(action):  # Centralize failure recovery for uploads and review.
    try:  # Leave the current view available on errors.
        with st.spinner("Preparing your library…", show_time=True):  # Show progress during inference.
            action()  # Run the requested workspace operation.
    except Unavailable as error:  # Surface safe service messages.
        st.error(str(error))  # Explain missing consent or quota.
        return  # Keep existing sources.
    except MediaFailure as error:  # Show only predefined codes and messages.
        logging.getLogger("knowledgeiq").warning("Upload failed [%s]", error.code)  # Never log exception details.
        st.error(f"{error.code} · {error}")  # Give the operator a safe status to share.
        return  # Do not retry or publish any staged input.
    except Exception:  # Withhold filenames, local paths and parser diagnostics.
        logging.getLogger("knowledgeiq").warning("Upload failed [LIBRARY_INPUT]")  # Never dump the exception.
        st.error("LIBRARY_INPUT · Check file sizes, duplicate names, supported formats and transcript edits.")  # Fixed fallback.
        return  # Keep the editable draft.
    state.sequence += 1  # Release previous widget values.
    st.rerun()  # Present updated sources.

# Check metadata before making copies of uploaded files.
def ingest(files):  # Accept a bounded batch.
    if len(files) > 7:  # Limit memory before copying bytes.
        raise ValueError("Too many files.")  # Reject the whole batch.
    for file in files:  # Check each upload first.
        validate_upload(file.name, file.size)  # Apply the shared size and name policy.
    types = {Path(f.name).suffix.lower() for f in files}  # Determine whether any speech request is needed.
    speech = provider() if ".mp4" in types and not types.intersection({".vtt", ".srt"}) else None  # Prefer supplied captions.
    stage = "transcription" if speech else "captions" if ".mp4" in types else "documents"  # Use fixed labels.
    with measure(stage):  # Measure processing after the upload reaches the server.
        ws.add([(f.name, f.getvalue()) for f in files], speech)  # Transcribe only after file validation.

# Load only the reviewed synthetic fixture for a quick interview walkthrough.
@measure("sample")  # Include parsing and approval of the bundled fixtures.
def sample():  # Keep the example separate from visitor uploads.
    demo = Workspace()  # Stage all changes until validation succeeds.
    demo.add(example_files())  # Use the shared ingestion path.
    demo.approve(demo.pending.draft.text)  # Only the bundled sample is pre-reviewed.
    state.workspace = demo  # Publish the complete example.
    state.example = True  # Enable the matching questions.

# Clear before rebuilding the page so old widgets cannot repopulate the session.
@measure("clear")  # Measure state reset without promising immediate memory reclamation.
def clear_session():  # Leave the shared request allowance untouched.
    state.workspace.clear()  # Revoke source handles and remove pending work.
    state.clear()  # Discard credentials, consent and widget values.

# Send media only through the current session without registering a shared file route.
@measure("playback")  # Time server-side player preparation, not browser buffering.
def play_video(container, raw, captions="", start_ms=0):  # Accept only validated MP4 bytes and approved cues.
    name = "kiq_reviewed" if captions else "kiq_draft"  # Keep each wire format tied to its own component.
    script = (ROOT / "app/player.js").read_text(encoding="utf-8")  # Read trusted application code only.
    mode = "const framed = true;" if captions else "const framed = false;"  # Never interpolate uploaded content into JavaScript.
    player = st.components.v2.component(name, js=mode + "\n" + script, isolate_styles=False)  # Register the selected player.
    with container.container():  # Support the review column and the evidence dialog.
        if captions:  # Pass the original MP4 through unchanged for draft playback.
            text = captions.encode("utf-8")  # Keep caption text out of executable markup.
            raw = len(text).to_bytes(4, "big") + int(start_ms).to_bytes(4, "big") + text + raw  # Frame the reviewed clip.
        player(data=raw, key=name)  # Send binary data on this session only.

# Open a checked citation in the current session.
@st.dialog("Source evidence", width="large")  # Keep the answer visible behind the dialog.
def evidence(claim):  # Resolve the cited version at click time.
    if not authorized():  # Dialog reruns can occur independently of the main page.
        st.rerun()  # Return to the invitation gate.
    source, chunk = ws.open_source(claim.document_id, claim.chunk_id)  # Recheck access.
    loc = chunk.spans[0].location  # Find the source coordinates.
    st.text(f"{source.name}  ·  {reference(loc)}")  # Treat the filename as plain text.
    st.code(claim.text, language=None, wrap_lines=True)  # Highlight the exact supporting passage.
    if source.captions:  # Show the original recording with approved captions.
        play_video(st, source.raw, source.captions, loc.start_ms)  # Show the approved recording.
    elif loc.page is not None:  # Read the original PDF page.
        st.text(PdfReader(io.BytesIO(source.raw)).pages[loc.page - 1].extract_text())  # Show page text safely.
    else:  # Display numbered lines around the quote.
        lines = source.raw.decode("utf-8-sig").splitlines()  # Preserve document line order.
        first = max(1, loc.line_start - 2)  # Include two preceding lines.
        last = min(len(lines), loc.line_end + 2)  # Stop at the end of the file.
        st.text("\n".join(f"{n:>4}   {lines[n-1]}" for n in range(first, last + 1)))  # Render without HTML.

# Ask one self-contained question against the current selection.
def ask(question):  # Support typed questions and example buttons.
    try:  # Keep previous results usable on invalid input.
        with st.spinner("Asking Gemini…"), measure("grounded"):  # Include authorization, retrieval and generation.
            ws.ask(question, provider())  # Never silently use extractive answers.
    except Unavailable as error:  # Handle disabled access and failed responses.
        st.error(str(error))  # Keep previous exchanges intact.
        return  # No retry.
    except (ValueError, PermissionError):  # Handle rejected or unavailable requests.
        st.warning("Check the selected sources and ask a shorter, specific question.")  # Suggest recovery.
        return  # Avoid losing the warning on rerun.
    st.rerun()  # Refresh the conversation.

# Show the evidence trail without rendering uploaded text as Markdown.
def show_turn(index, turn):  # Give every citation a stable position.
    with st.chat_message("user", avatar=":material/person:"):  # Separate questions from evidence.
        st.text(turn.question)  # Display the original input safely.
    with st.chat_message("assistant", avatar=":material/manage_search:"):  # Group claims with their sources.
        answer = turn.answer  # Use the validated answer.
        st.caption(f"SELECTED SOURCES   /   {'CITED' if answer.claims else 'INSUFFICIENT EVIDENCE'}   ·   {turn.elapsed_ms:.0f} ms")  # Identify the evidence scope.
        if answer.message:  # Include refusals and conflicts.
            st.text(answer.message)  # Avoid interpreting source markup.
        for n, claim in enumerate(answer.claims):  # Show each claim exactly once.
            name = ws.sources[claim.document_id].name  # Resolve the original display name.
            with st.container(horizontal=True, vertical_alignment="center"):  # Pair each jump with its file.
                if st.button(reference(claim.spans[0].location), icon=":material/open_in_new:", key=f"cite-{index}-{n}"):  # Link the location.
                    evidence(claim)  # Open the checked source.
                st.text(name)  # Keep filenames out of clickable markup.
        if answer.missing:  # Identify gaps in partial answers.
            st.text("Missing evidence for " + ", ".join(answer.missing))  # Preserve unanswered topics.
        with st.expander(f"Inspect retrieval · {len(turn.hits)} passages"):  # Explain how retrieval worked.
            st.caption("Scores measure keyword overlap. Overview passages can score zero. They are not confidence ratings.")  # Explain limitations.
            for rank, hit in enumerate(turn.hits, 1):  # Preserve retrieval order.
                chunk = hit.chunk  # Retrieve the exact candidate.
                name = ws.sources[chunk.origin.document_id].name  # Identify its source.
                st.text(f"{rank}. {name} · {reference(chunk.spans[0].location)} · {hit.score:.0%}")  # Label rank and match.
                st.code(chunk.text, language=None, wrap_lines=True)  # Show evidence as plain text.
        if answer.status == "insufficient" and not turn.general_text:  # Never automatically switch modes.
            st.caption("Optional · Sends only this question to Gemini. Uses one extra request and won’t cite your files.")  # Explain before sending.
            if st.button("Answer using general knowledge", key=f"general-{index}", disabled=not confirmed):  # Require a click and consent.
                try:  # Preserve the grounded result on failure.
                    with st.spinner("Asking Gemini without your sources…"), measure("general"):  # Measure only explicit fallback.
                        ws.ask_general(turn, provider())  # Use the same budget and credential checks.
                except (Unavailable, PermissionError) as error:  # Show only safe status messages.
                    st.error(str(error))  # Never retry on rerun.
                else:  # Refresh only on success.
                    st.rerun()  # Replace the button with the general reply.
    if turn.general_text:  # Keep general answers apart from source citations and retrieval.
        with st.chat_message("assistant", avatar=":material/public:"):  # Visually distinguish the mode.
            st.badge("General knowledge · Gemini", color="orange")  # Label the origin.
            st.caption("This answer is independent of your files. New questions search your selected sources first.")  # Explain scope.
            st.text(turn.general_text)  # Render untrusted prose without links or HTML.

with st.sidebar:  # Keep library controls available while reading.
    st.title("KnowledgeIQ")  # Identify the workspace.
    st.badge("Gemini · Flash-Lite", color="green")  # Identify remote processing.
    with st.expander("Gemini access", expanded=True):  # Require informed opt-in.
        st.warning("Fictional or public non-personal material only. Never use real résumés, private recordings or company data. Google may review free-tier inputs.")  # Explain privacy.
        st.caption("Processing an MP4 without captions sends audio to Google. Asking sends selected excerpts, the question and up to three recent exchanges. No video frames or filenames.")  # Describe transfer.
        personal = st.text_input("Gemini API key", type="password", key=f"visitor-{state.session_id}", autocomplete="off", help="Leave empty to use a configured application key.")  # Mask input and discourage autofill.
        st.caption("Up to 10 attempts per server run. Use a dedicated free project with billing disabled.")  # State session policy.
        confirmed = st.checkbox("I authorize these transfers for non-personal, non-sensitive content only and confirm billing is disabled and free quota available.", key=f"consent-{state.session_id}")  # Default off.
    st.subheader("Your library")  # Introduce source selection.
    st.caption("Temporary session. Changing sources clears chat.")  # Explain temporary storage.
    selected = []  # Rebuild the scope from checked sources.
    for key, source in ws.sources.items():  # Show only this visitor's library.
        with st.container(horizontal=True, vertical_alignment="center"):  # Align controls with names.
            if st.checkbox("Include source", key=key, value=key in ws.selected, label_visibility="collapsed", width="content"):  # Select by opaque ID.
                selected.append(key)  # Include this authorized version.
            st.text(source.name)  # Avoid filename markup.
    ws.choose(selected)  # Drop previous answers on scope changes.
    if not ws.pending:  # Require review before another batch.
        with st.expander("Add files", expanded=not ws.sources):  # Keep uploads accessible.
            st.caption("5 documents · PDF, TXT or MD · 4 MiB each")  # State the document rules.
            st.caption(f"1 MP4 · {MAX_VIDEO // 1024**2} MiB · 3 min with Gemini or 10 min with matching VTT/SRT (512 KB)")  # Explain video limits.
            files = st.file_uploader("Choose files", type=["pdf", "txt", "md", "mp4", "vtt", "srt"], max_upload_size=MAX_VIDEO // 1024**2, accept_multiple_files=True, key=f"files-{state.session_id}-{state.sequence}")  # Rotate the upload after reset.
            if files:  # Show which files reached the server before processing.
                st.caption("Wait until every selected file is ready.")  # Large videos may finish last.
                for upload in files:  # List only received files.
                    st.text(f"✓ {upload.name}")  # Keep names as plain text.
            label = f"Process files ({len(files)} ready)" if files else "Process files"  # Confirm batch size.
            if st.button(label, disabled=not files, width="stretch", key=f"submit-{state.sequence}-{len(files)}"):  # Bind the action to the visible count.
                change(lambda: ingest(files))  # Validate and index.
    st.button("Clear session", icon=":material/delete_outline:", width="stretch", on_click=clear_session)  # Clear before the next render.

if ws.pending:  # Require explicit approval of visitor transcripts.
    item = ws.pending  # Keep the original available during editing.
    st.title("Review transcript")  # Explain the publication gate.
    st.text(f"{item.name} · {item.draft.method} · {item.draft.duration_ms / 1000:.1f} s")  # Identify the draft.
    left, right = st.columns(2)  # Pair playback and editing.
    with right.form(f"review-{state.session_id}-{state.sequence}", enter_to_submit=False):  # Submit edits and the clicked action together.
        text = st.text_area("Edit WebVTT cues before indexing", item.draft.text, height=340, key=f"draft-{state.session_id}-{state.sequence}")  # Isolate edits across sessions.
        approve = st.form_submit_button("Approve transcript", type="primary")  # Only an explicit click publishes the submitted text.
        discard = st.form_submit_button("Discard video")  # Drop this draft without validating or indexing it.
    if approve:  # Validate the exact text from this submission.
        change(measure("approval")(lambda: ws.approve(text)))  # Time approval separately from the page rerun.
    if discard:  # Leave previously indexed sources in place.
        ws.pending = None  # Drop the draft and original.
        state.sequence += 1  # Forget edits.
        st.rerun()  # Return to the library.
    play_video(left, item.raw)  # Skip sending the draft again after successful approval or discard.
elif not ws.sources:  # Introduce the empty state.
    st.html(ROOT / "app/welcome.html")  # Show the static introduction without visitor content.
    with st.container(key="example"):  # Provide an immediate guided demo.
        st.badge("Guided example", color="green")  # Mark the synthetic dataset.
        st.subheader("Cedarline renewals")  # Name the example.
        st.write("Who checks eligibility and where do I log the reason?")  # Preview a mixed question.
        st.caption("15-second training video   ·   Markdown manual   ·   PDF reference table")  # Describe sample sources.
        if st.button("Try sample library", type="primary", icon=":material/play_arrow:"):  # Offer a one-click start.
            change(sample)  # Use approved fixtures.
    st.caption("Open the sidebar to add your own files. Enable Gemini in the sidebar to ask questions.")  # Explain boundaries.
else:  # Show the active research view.
    st.title("Ask your library")  # Introduce the conversation.
    st.caption(f"{len(ws.selected)} of {len(ws.sources)} sources selected · Follow-ups use the last three exchanges. Only the last eight exchanges are shown.")  # State context limits.
    if state.example and ws.selected:  # Provide useful starter questions.
        with st.container(horizontal=True):  # Let buttons wrap on narrow screens.
            for question in ("Who checks eligibility and where do I log the reason?", "What is NR-50?", "How much is the renewal fee?"):  # Cover mixed evidence, PDF and refusal.
                if st.button(question):  # Use the current source selection.
                    ask(question)  # Run the normal search.
    for index, turn in enumerate(ws.turns):  # Show history for the current selection.
        show_turn(index, turn)  # Render citations and rankings.
    if not ws.selected:  # Explain an inactive chat box.
        st.info("Select a source in the sidebar to ask a question.")  # Guide recovery.
    if prompt := st.chat_input("Ask a question about the selected sources", disabled=not ws.selected, max_chars=500):  # Limit typed questions.
        ask(prompt)  # Use the same path as the examples.
