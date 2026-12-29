# Verify real CPU speech recognition and mixed answers using only generated video and approved sample documents.
import io  # Keep the extracted PDF page in memory.
import os  # Disable remote model access in the test process.
import subprocess  # Generate a real video using the installed FFmpeg.
import sys  # Allow the isolated speech environment to supply optional inference packages.
import tempfile  # Remove the synthetic MP4 after the check.
from pathlib import Path  # Limit fixture access to known project files.
from time import perf_counter  # Report end-to-end local transcription time.

from pypdf import PdfReader, PdfWriter  # Extract the searchable fixture page only.

from knowledgeiq.answers import ask_session  # Use real shared validation and citation rendering.
from knowledgeiq.config import find_ffmpeg  # Locate the existing offline decoder.
from knowledgeiq.local_speech import LocalSpeech  # Same callback as the durable worker.
from knowledgeiq.session_library import SessionLibrary  # Isolate synthetic evidence from the private database.
from knowledgeiq.video_draft import draft_mp4  # Decode the MP4 without a supplied transcript.
from tools.speech_benchmark import ROOT, sample  # Reuse the three installed synthetic sentences.


# Generate a short MP4 with one color video stream, one AAC stream and no subtitle stream.
def fixture(*, dense=False):  # Use only local synthetic speech for either workload.
    with tempfile.TemporaryDirectory(dir=ROOT) as folder:  # Isolate each test under the ignored fixture directory.
        path = Path(folder) / "synthetic.mp4"  # The output is never published.
        audio, _, duration = sample(510 if dense else 30, compact=dense)  # Repeat 51 short statements for the load test.
        command = [  # Supply raw fixture speech through a pipe.
            find_ffmpeg(), "-v", "error", "-f", "lavfi", "-i", f"color=c=navy:s=320x180:r=5:d={duration / 1000}",  # Match audio length.
            "-f", "wav", "-i", "pipe:0", "-map", "0:v", "-map", "1:a", "-sn",  # No caption track.
            "-c:v", "libx264", "-threads", "1", "-c:a", "aac", "-shortest", str(path),  # Bounded local output.
        ]  # No shell interpolation.
        subprocess.run(command, input=audio, check=True, timeout=60)  # Fail on encoding errors.
        return path.read_bytes()  # Keep only the bytes until the test exits.


# Enforce checks even under optimized Python execution.
def require(ok, label):  # Fixed diagnostics only.
    if not ok:  # Stop on the first broken contract.
        raise RuntimeError(label)  # No raw content from uploads.


# Exercise transcription, review, evidence selection and revocation as a single local flow.
def main():  # No server or hosted provider.
    os.environ["HF_HUB_OFFLINE"] = "1"  # Use only installed model files.
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"  # Disable optional telemetry.
    packages = ROOT / "venv/Lib/site-packages"  # Keep the optional Windows environment separate.
    if packages.is_dir():  # Existing project packages keep priority.
        sys.path.append(str(packages))  # Never modify installation state.
    raw = fixture()  # No prewritten subtitles.
    start = perf_counter()  # Include model loading and decoding in the reported time.
    draft = draft_mp4(raw, speech=LocalSpeech(ROOT / "model"))  # No manual correction before scoring.
    print(f"MP4 bytes={len(raw)} duration_ms={draft.duration_ms} elapsed_s={perf_counter() - start:.2f}")  # Safe counts.
    require(draft.method == "local-speech", "Expected local inference")  # Reject a supplied track.
    library = SessionLibrary()  # One synthetic visitor.
    video = library.approve_video("training", raw, draft, draft.text)  # Auto-accept only this known synthetic fixture.
    library.check_video(video, raw)  # Original bytes must match before playback.
    rows = library.select([video])  # Inspect only the published recording.
    print("Video cues", [(c.spans[0].location.start_ms, c.text) for c in rows])  # Fixed synthetic phrases only.
    manual = (ROOT.parent / "samples/eligibility/library/shared/manual.md").read_bytes()  # Approved sample.
    doc = library.put("manual", ".md", manual)  # Use the real Markdown parser.
    note = library.put("note", ".txt", b"The dispatch desk is Coral.")  # Independent text evidence.
    pdf = PdfWriter()  # Keep the searchable table without any image-only gaps.
    pdf.add_page(PdfReader(ROOT.parent / "samples/feasibility/review.pdf").pages[1])  # Approved table.
    buffer = io.BytesIO()  # Avoid persisting an extracted PDF.
    pdf.write(buffer)  # Standalone one-page fixture.
    table = library.put("table", ".pdf", buffer.getvalue())  # Preserve page provenance.
    sources = [video, doc, note, table]  # Require four distinct sources in one answer.
    question = "What is the review period and where do I log the reason and what is the dispatch desk and what is NR-50?"  # Mixed.
    answer = ask_session(library, sources, question)  # No generative selector.
    print("Answer", answer.status, [(c.document_id, c.text) for c in answer.claims])  # Approved test data only.
    claims = {c.document_id: c for c in answer.claims}  # Resolve each expected citation.
    require(answer.status == "supported" and len(answer.claims) == len(claims) == 4, "Expected four claims")  # No extras.
    loc = claims["training"].spans[0].location  # The second sentence begins ten seconds into this MP4.
    require(abs(loc.start_ms - 10000) <= 500 and loc.end_ms > loc.start_ms, "Wrong video timestamp")  # Seek target.
    require("seven" in claims["training"].text.lower() or "7" in claims["training"].text, "Missing spoken fact")  # Speech.
    require("NW_REVIEW_REASON" in claims["manual"].text and claims["manual"].spans[0].location.line_end == 12, "Manual")  # Line.
    require("Coral" in claims["note"].text and claims["note"].spans[0].location.line_start == 1, "Text")  # Numbered text.
    require("NR-50" in claims["table"].text and claims["table"].spans[0].location.page == 1, "PDF")  # Extracted page.
    partial = ask_session(library, [doc], "Where do I log the reason and what is the review period?")  # Exclude video.
    require(partial.status == "partial" and len(partial.claims) == 1 and partial.missing, "Selection failed")  # Honest gap.
    refusal = ask_session(library, sources, "How much is the dispatch fee?")  # Absent fact.
    require(refusal.status == "insufficient" and not refusal.claims, "Expected refusal")  # No invented amount.
    print("PASS caption-free MP4, four-source answer, timestamp, page, lines, partial and refusal")  # Final marker.


if __name__ == "__main__":  # Never process recordings on import.
    main()  # Run only the synthetic integration check.
