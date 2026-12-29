# One explicitly approved pair of live checks using fixed fictional content only.
import argparse  # Require an explicit choice so an earlier request cannot repeat by default.
import io  # Read the generated WAV without storing it.
import subprocess  # Use Windows speech synthesis for a fictional test sentence.
import sys  # Require a private interactive terminal.
import wave  # Measure the actual audio duration.
from getpass import getpass  # Keep the key out of shell history.
from knowledgeiq.gemini_chat import Budget, Gemini, Unavailable  # Use production requests and caps.
from knowledgeiq.portfolio import Workspace  # Ingest a fictional profile in memory.

# Generate only the approved synthetic sentence without consulting uploaded files.
def synthetic():  # Use Windows speech synthesis for fixture creation only.
    script = ("Add-Type -AssemblyName System.Speech; "  # Use the installed voice.
              "$voice = New-Object System.Speech.Synthesis.SpeechSynthesizer; "  # Create a synthesizer.
              "$stream = New-Object System.IO.MemoryStream; "  # Keep all audio in memory.
              "$format = [System.Speech.AudioFormat.SpeechAudioFormatInfo]::new(16000,16,1); "  # Match decoded MP4 audio.
              "$voice.SetOutputToAudioStream($stream,$format); "  # Produce mono 16 kHz PCM16 samples.
              "$voice.Speak('The review period is seven days.'); "  # Fixed synthetic sentence.
              "$voice.SetOutputToNull(); $voice.Dispose(); "  # Flush the synthesized samples.
              "$bytes = $stream.ToArray(); [Console]::OpenStandardOutput().Write($bytes,0,$bytes.Length)")  # Return bytes only.
    raw = subprocess.check_output(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", "$ErrorActionPreference='Stop'; " + script], timeout=20)  # Fail on synthesis errors.
    if not raw or len(raw) % 2 or not any(raw):  # Require complete, non-silent samples.
        raise ValueError("Synthetic audio unavailable.")  # Stop before requesting credentials.
    buffer = io.BytesIO()  # Keep the WAV entirely in memory.
    with wave.open(buffer, "wb") as output:  # Write the same header as the video pipeline.
        output.setparams((1, 2, 16000, 0, "NONE", "PCM"))  # Mono signed 16-bit PCM.
        output.writeframes(raw)  # Store the generated sentence.
    return buffer.getvalue()  # Return the complete recording.

# Make at most one audio request and one fictional profile request per invocation.
def main():  # Never trigger this test during discovery.
    if not sys.stdin.isatty():  # Require private input for credentials.
        sys.exit("Use an interactive terminal.")  # Do not read redirected secrets.
    parser = argparse.ArgumentParser()  # Never run both checks implicitly.
    parser.add_argument("stage", choices=("audio", "profile"))  # Select one authorized request.
    stage = parser.parse_args().stage  # Fail before credentials when no choice is given.
    if stage == "audio":  # Only synthesize speech for an authorized audio check.
        audio = synthetic()  # Finish local prerequisites first.
        with wave.open(io.BytesIO(audio)) as clip:  # Use actual duration.
            duration = round(1000 * clip.getnframes() / clip.getframerate())  # Bound timestamps.
    ws = Workspace()  # No external documents.
    ws.add([("fiction.txt", b"Fictional resume. Mira Example is a software engineer. She develops Python services.")])  # Fixed profile.
    print("One synthetic audio request (4096 output tokens)." if stage == "audio" else "One fictional resume question (1024 output tokens). No audio.")  # Preview scope.
    if input("Dedicated free project, billing disabled and quota available? Type YES to send: ") != "YES":  # Confirm once.
        return  # Stop before credentials or network.
    client = Gemini(getpass("Dedicated Gemini key (hidden): "), Budget(1), confirmed=True)  # Keep the key in memory.
    try:  # Stop on errors without printing provider data.
        if stage == "audio":  # Never fall through into a second request.
            cues = client(audio, dict(start_ms=0, end_ms=duration))  # Send only the approved clip.
            words = " ".join(c["text"] for c in cues).lower()  # Check the synthetic fact.
            print("PASS audio" if "seven" in words or "7" in words else "CHECK audio")  # No raw response.
            return  # Finish without asking a question.
        reply = ws.ask("Who is she?", client).answer  # First and only conversation call.
        print("PASS fictional profile" if reply.claims and "engineer" in reply.message.lower() else "CHECK fictional profile")  # Check grounded prose.
    except Unavailable as error:  # Do not repeat a failed request.
        sys.exit(str(error))  # Only sanitized errors reach the console.

if __name__ == "__main__":  # Explicit execution only.
    main()  # No hidden quota checks.
