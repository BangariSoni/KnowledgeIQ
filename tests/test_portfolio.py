# Exercise the same temporary workspace independently of Streamlit and any network service.
import unittest  # Run using standard test discovery.

from knowledgeiq.portfolio import Workspace, example_files, validate_upload  # Exercise shared behavior.

# Verify session boundaries and recovery with synthetic documents.
class PortfolioTests(unittest.TestCase):  # Use independent workspaces in every test.
    # An old source must stay revoked even after an identical upload.
    def test_revoked_after_reset(self):  # Reuse the same display name and bytes in two sessions.
        first, second = Workspace(), Workspace()  # Independent synthetic visitors.
        files = [("note.txt", b"The dispatch desk is Coral.")]  # One authorized fact.
        for visitor in (first, second):  # Give both visitors their own copy.
            visitor.add(files)  # Index independently.
        old = first.sources[first.selected[0]].origin  # Save the original access handle.
        first.clear()  # Rotate identity and remove all source references.
        first.add(files)  # Restore identical content with a fresh identity.
        for visitor in (first, second):  # Neither may reuse the old handle.
            with self.assertRaises(PermissionError):  # Reject stale references.
                visitor.library.select([old])  # Check library scope directly.
            self.assertTrue(visitor.ask("What is the dispatch desk?").answer.claims)  # Each current source remains usable.

    # Reject broken batches without retaining their successful first document.
    def test_atomic(self):  # Cover a malformed video after a valid document.
        ws = Workspace()  # Begin with no sources.
        with self.assertRaises(ValueError):  # Require rejection.
            ws.add([("first.txt", b"One."), ("broken.mp4", b"invalid")])  # Stage both files.
        self.assertFalse(ws.sources)  # Confirm rollback.
        ws.add([("first.txt", b"The desk is Oak.")])  # Allow a corrected retry.
        with self.assertRaises(ValueError):  # Reject a case-only replacement.
            ws.add([("FIRST.txt", b"The desk is Maple.")])  # Keep the original.
        self.assertEqual(len(ws.sources), 1)  # Confirm the source count.

    # Check limits before calling parsers or inference.
    def test_limits(self):  # Exercise invalid batches.
        self.assertEqual(validate_upload("clip.mp4", 30 * 1024**2), ".mp4")  # Accept the exact video limit.
        for name, size in [("../a.txt", 1), ("a.mp4", 30 * 1024**2 + 1), ("a.md", 4194305), ("a.pdf", 0)]:  # Reject one byte over.
            with self.assertRaises(ValueError):  # Require rejection.
                validate_upload(name, size)  # Avoid allocating large blobs.
        with self.assertRaises(ValueError):  # Require the matching video.
            Workspace().add([("a.srt", b"captions")])  # Reject orphan captions.
        with self.assertRaises(ValueError):  # Check the document count.
            Workspace().add([(f"{n}.txt", b"hello") for n in range(6)])  # Exceed the session limit.

    # Keep drafts private until approval and revoke references on scope change.
    def test_sample(self):  # Use real local decoding with the bundled VTT.
        ws = Workspace()  # Create an independent library.
        ws.add(example_files(), lambda *_: self.fail("Unexpected inference"))  # Prefer captions.
        self.assertEqual(len(ws.selected), 2)  # Hide the video draft.
        with self.assertRaises(ValueError):  # Reject malformed edits.
            ws.approve("broken")  # Keep the draft available.
        ws.approve(ws.pending.draft.text)  # Publish reviewed cues.
        turn = ws.ask("Who checks eligibility and where do I log the reason?")  # Combine sources.
        self.assertEqual(turn.answer.status, "supported")  # Require both facts.
        self.assertEqual(len(turn.answer.claims), 2)  # Require separate citations.
        claim = turn.answer.claims[0]  # Pick a supported claim.
        self.assertIn(claim.chunk_id, [h.chunk.chunk_id for h in turn.hits])  # Inspect the actual ranking.
        args = claim.document_id, claim.chunk_id  # Save an old reference.
        ws.open_source(*args)  # Allow current access.
        with self.assertRaises(PermissionError):  # Reject another visitor.
            Workspace().open_source(*args)  # Try replaying the reference.
        ws.choose([])  # Deselect every source.
        self.assertFalse(ws.turns)  # Hide old answers.
        with self.assertRaises(PermissionError):  # Enforce current scope.
            ws.open_source(*args)  # Reject the stale citation.

    # Bound the visible history and remove session data on clear.
    def test_clear(self):  # Exercise repeated questions.
        ws = Workspace()  # Start with a new visitor.
        ws.add([("note.txt", b"The dispatch desk is Coral.")])  # Index one fact.
        for _ in range(10):  # Ask beyond the history limit.
            ws.ask("What is the dispatch desk?")  # Reuse the same selection.
        self.assertEqual(len(ws.turns), 8)  # Keep only the latest exchanges.
        ws.clear()  # Erase workspace references.
        self.assertFalse(ws.sources or ws.selected or ws.turns or ws.pending)  # Leave no active data.
