"""
Recording Note - Audio Transcription and Note-Taking Web App
"""
import os
import uuid
import json
import asyncio
import tempfile
import shutil
from datetime import datetime
from pathlib import Path
from typing import Optional, List

import httpx
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
from dotenv import load_dotenv
from pydub import AudioSegment

load_dotenv()

app = FastAPI(title="Recording Note", description="Audio transcription and note-taking app")

# Configuration
UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)
DATA_FILE = UPLOAD_DIR / "recordings.json"

API_BASE_URL = "https://space.ai-builders.com/backend/v1"
AI_BUILDER_TOKEN = os.getenv("AI_BUILDER_TOKEN", "")

# Max file size for API (10MB to be safe, API limit is usually 25MB)
MAX_CHUNK_SIZE_MB = 10
MAX_CHUNK_DURATION_MS = 5 * 60 * 1000  # 5 minutes per chunk

# In-memory storage (persisted to JSON file)
recordings: dict = {}


def load_recordings():
    """Load recordings from JSON file"""
    global recordings
    if DATA_FILE.exists():
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                recordings = json.load(f)
        except Exception:
            recordings = {}


def save_recordings():
    """Save recordings to JSON file"""
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(recordings, f, ensure_ascii=False, indent=2)


# Load existing recordings on startup
load_recordings()


def get_audio_format(file_path: str) -> str:
    """Get audio format from file extension"""
    ext = Path(file_path).suffix.lower()
    format_map = {
        ".mp3": "mp3",
        ".wav": "wav",
        ".flac": "flac",
        ".m4a": "m4a",
        ".ogg": "ogg",
        ".webm": "webm"
    }
    return format_map.get(ext, "mp3")


def split_audio_file(file_path: str, max_duration_ms: int = MAX_CHUNK_DURATION_MS) -> List[str]:
    """Split audio file into smaller chunks if needed"""
    try:
        # Load audio file
        audio_format = get_audio_format(file_path)
        audio = AudioSegment.from_file(file_path, format=audio_format)
        
        # Check file size
        file_size_mb = os.path.getsize(file_path) / (1024 * 1024)
        duration_ms = len(audio)
        
        print(f"Audio file: {file_size_mb:.1f}MB, duration: {duration_ms/1000:.1f}s")
        
        # If file is small enough, return as-is
        if file_size_mb <= MAX_CHUNK_SIZE_MB and duration_ms <= max_duration_ms:
            return [file_path]
        
        # Split into chunks
        chunks = []
        chunk_dir = Path(file_path).parent / f"{Path(file_path).stem}_chunks"
        chunk_dir.mkdir(exist_ok=True)
        
        # Calculate number of chunks based on both size and duration
        num_chunks_by_size = int(file_size_mb / MAX_CHUNK_SIZE_MB) + 1
        num_chunks_by_duration = int(duration_ms / max_duration_ms) + 1
        num_chunks = max(num_chunks_by_size, num_chunks_by_duration)
        
        chunk_duration = duration_ms // num_chunks
        
        print(f"Splitting into {num_chunks} chunks of ~{chunk_duration/1000:.1f}s each")
        
        for i in range(num_chunks):
            start = i * chunk_duration
            end = min((i + 1) * chunk_duration, duration_ms)
            
            if start >= duration_ms:
                break
                
            chunk = audio[start:end]
            chunk_path = chunk_dir / f"chunk_{i:03d}.mp3"
            
            # Export as mp3 with reasonable quality
            chunk.export(str(chunk_path), format="mp3", bitrate="128k")
            chunks.append(str(chunk_path))
            
            print(f"Created chunk {i+1}/{num_chunks}: {start/1000:.1f}s - {end/1000:.1f}s")
        
        return chunks
        
    except Exception as e:
        print(f"Error splitting audio: {e}")
        # If splitting fails, try with original file
        return [file_path]


def cleanup_chunks(chunk_paths: List[str], original_path: str):
    """Clean up temporary chunk files"""
    for path in chunk_paths:
        if path != original_path:
            try:
                os.remove(path)
            except:
                pass
    
    # Remove chunk directory if it exists
    chunk_dir = Path(original_path).parent / f"{Path(original_path).stem}_chunks"
    if chunk_dir.exists():
        try:
            shutil.rmtree(chunk_dir)
        except:
            pass


async def transcribe_single_chunk(file_path: str) -> dict:
    """Transcribe a single audio chunk"""
    async with httpx.AsyncClient(timeout=300.0) as client:
        with open(file_path, "rb") as f:
            files = {"audio_file": (Path(file_path).name, f, "audio/mpeg")}
            headers = {"Authorization": f"Bearer {AI_BUILDER_TOKEN}"}
            
            response = await client.post(
                f"{API_BASE_URL}/audio/transcriptions",
                files=files,
                headers=headers
            )
            
            if response.status_code != 200:
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"Transcription failed: {response.text}"
                )
            
            return response.json()


async def transcribe_audio(file_path: str) -> dict:
    """Call the AI Builder transcription API, splitting large files if needed"""
    # Split audio into chunks if necessary
    chunk_paths = split_audio_file(file_path)
    
    try:
        if len(chunk_paths) == 1:
            # Single file, transcribe directly
            return await transcribe_single_chunk(chunk_paths[0])
        
        # Multiple chunks, transcribe each and combine
        print(f"Transcribing {len(chunk_paths)} chunks...")
        
        all_text = []
        total_duration = 0
        detected_language = None
        
        for i, chunk_path in enumerate(chunk_paths):
            print(f"Transcribing chunk {i+1}/{len(chunk_paths)}...")
            result = await transcribe_single_chunk(chunk_path)
            
            text = result.get("text", "")
            all_text.append(text)
            
            if result.get("duration_seconds"):
                total_duration += result["duration_seconds"]
            
            if not detected_language and result.get("detected_language"):
                detected_language = result["detected_language"]
        
        # Combine results
        combined_result = {
            "request_id": str(uuid.uuid4()),
            "text": " ".join(all_text),
            "detected_language": detected_language,
            "duration_seconds": total_duration if total_duration > 0 else None,
            "chunks_processed": len(chunk_paths)
        }
        
        return combined_result
        
    finally:
        # Clean up chunk files
        cleanup_chunks(chunk_paths, file_path)


async def generate_summary(transcript: str) -> str:
    """Generate a summary note from the transcript using AI"""
    async with httpx.AsyncClient(timeout=120.0) as client:
        headers = {
            "Authorization": f"Bearer {AI_BUILDER_TOKEN}",
            "Content-Type": "application/json"
        }
        
        prompt = f"""Please analyze the following audio transcript and create a well-structured summary note.

The note should:
1. Have a clear title based on the content
2. Include key points and main ideas
3. Be organized with proper headings
4. Highlight any action items or important information
5. Be written in Markdown format

Transcript:
---
{transcript}
---

Please provide the summary note in Markdown format:"""

        payload = {
            "model": "grok-4-fast",
            "messages": [
                {
                    "role": "system",
                    "content": "You are a helpful assistant that creates clear, well-organized notes from audio transcripts. Always respond in Markdown format with proper structure."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            "temperature": 0.3,
            "max_tokens": 2000
        }
        
        response = await client.post(
            f"{API_BASE_URL}/chat/completions",
            json=payload,
            headers=headers
        )
        
        if response.status_code != 200:
            raise HTTPException(
                status_code=response.status_code,
                detail=f"Summary generation failed: {response.text}"
            )
        
        result = response.json()
        return result["choices"][0]["message"]["content"]


@app.post("/api/upload")
async def upload_audio(file: UploadFile = File(...)):
    """Upload an audio file for transcription"""
    # Validate file type
    allowed_types = [
        "audio/mpeg", "audio/mp3", "audio/wav", "audio/wave",
        "audio/x-wav", "audio/flac", "audio/m4a", "audio/mp4",
        "audio/x-m4a", "audio/ogg", "audio/webm"
    ]
    
    # Check file extension as fallback
    allowed_extensions = [".mp3", ".wav", ".flac", ".m4a", ".ogg", ".webm"]
    file_ext = Path(file.filename).suffix.lower()
    
    if file.content_type not in allowed_types and file_ext not in allowed_extensions:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file type. Supported: MP3, WAV, FLAC, M4A, OGG, WEBM"
        )
    
    # Generate unique ID and save file
    recording_id = str(uuid.uuid4())
    file_path = UPLOAD_DIR / f"{recording_id}{file_ext}"
    
    # Save uploaded file
    content = await file.read()
    with open(file_path, "wb") as f:
        f.write(content)
    
    # Create recording entry with processing status
    recordings[recording_id] = {
        "id": recording_id,
        "name": file.filename,
        "file_path": str(file_path),
        "status": "processing",
        "created_at": datetime.now().isoformat(),
        "transcript": None,
        "summary": None,
        "error": None
    }
    save_recordings()
    
    # Process in background
    asyncio.create_task(process_recording(recording_id))
    
    return {
        "id": recording_id,
        "name": file.filename,
        "status": "processing",
        "message": "Audio uploaded. Processing started..."
    }


async def process_recording(recording_id: str):
    """Process a recording: transcribe and generate summary"""
    try:
        recording = recordings.get(recording_id)
        if not recording:
            return
        
        file_path = recording["file_path"]
        
        # Step 1: Transcribe audio
        recordings[recording_id]["status"] = "transcribing"
        save_recordings()
        
        transcription_result = await transcribe_audio(file_path)
        transcript = transcription_result.get("text", "")
        
        recordings[recording_id]["transcript"] = transcript
        recordings[recording_id]["detected_language"] = transcription_result.get("detected_language")
        recordings[recording_id]["duration"] = transcription_result.get("duration_seconds")
        
        # Step 2: Generate summary
        recordings[recording_id]["status"] = "summarizing"
        save_recordings()
        
        summary = await generate_summary(transcript)
        
        recordings[recording_id]["summary"] = summary
        recordings[recording_id]["status"] = "completed"
        save_recordings()
        
    except Exception as e:
        recordings[recording_id]["status"] = "error"
        recordings[recording_id]["error"] = str(e)
        save_recordings()


@app.get("/api/recordings")
async def list_recordings():
    """List all recordings"""
    return list(recordings.values())


@app.get("/api/recordings/{recording_id}")
async def get_recording(recording_id: str):
    """Get a specific recording"""
    if recording_id not in recordings:
        raise HTTPException(status_code=404, detail="Recording not found")
    return recordings[recording_id]


@app.delete("/api/recordings/{recording_id}")
async def delete_recording(recording_id: str):
    """Delete a recording"""
    if recording_id not in recordings:
        raise HTTPException(status_code=404, detail="Recording not found")
    
    recording = recordings[recording_id]
    
    # Delete file if exists
    file_path = Path(recording["file_path"])
    if file_path.exists():
        file_path.unlink()
    
    del recordings[recording_id]
    save_recordings()
    
    return {"message": "Recording deleted"}


# Serve static files
static_dir = Path("static")
if static_dir.exists():
    app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/", response_class=HTMLResponse)
async def serve_index():
    """Serve the main HTML page"""
    index_path = Path("static/index.html")
    if index_path.exists():
        return FileResponse(index_path)
    return HTMLResponse("<h1>Recording Note</h1><p>Static files not found</p>")


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "service": "recording-note"}


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run(app, host="0.0.0.0", port=port)

