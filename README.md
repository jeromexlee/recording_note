# Recording Note 🎙️

A beautiful web application for transcribing audio recordings and generating AI-powered summary notes.

## Features

- **Audio Upload**: Drag-and-drop or click to upload audio files (MP3, WAV, FLAC, M4A, OGG, WEBM)
- **AI Transcription**: Automatically transcribes audio using advanced speech-to-text AI
- **Smart Summarization**: Generates well-structured Markdown notes from transcripts
- **Beautiful UI**: Modern, dark-themed interface with smooth animations
- **Collapsible Transcript**: Raw transcript hidden by default, expandable when needed

## Tech Stack

- **Backend**: FastAPI (Python)
- **Frontend**: Vanilla HTML/CSS/JavaScript
- **AI APIs**: AI Builder Space Backend
  - Audio Transcription API
  - Chat Completions API (for summarization)

## Local Development

### Prerequisites

- Python 3.11+
- AI Builder Token

### Setup

1. Clone the repository:
```bash
git clone https://github.com/YOUR_USERNAME/recording-note.git
cd recording-note
```

2. Create a virtual environment:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. Create a `.env` file with your AI Builder token:
```bash
echo "AI_BUILDER_TOKEN=your_token_here" > .env
```

5. Run the application:
```bash
python app.py
```

6. Open http://localhost:8000 in your browser

## Deployment

This app is designed to be deployed on the AI Builder Space platform.

### Deploy Steps

1. Push your code to a public GitHub repository

2. Update `deploy-config.json` with your repository URL and desired service name

3. Use the AI Builder deployment API to deploy:
```
POST /v1/deployments
{
  "repo_url": "https://github.com/YOUR_USERNAME/recording-note",
  "service_name": "recording-note",
  "branch": "main",
  "port": 8000
}
```

Your app will be available at `https://recording-note.ai-builders.space`

## API Endpoints

- `POST /api/upload` - Upload an audio file for transcription
- `GET /api/recordings` - List all recordings
- `GET /api/recordings/{id}` - Get a specific recording
- `DELETE /api/recordings/{id}` - Delete a recording
- `GET /health` - Health check endpoint

## License

MIT

