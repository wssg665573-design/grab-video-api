# video-grabber · Download API

Minimal FastAPI + yt-dlp download service. No auth, no payment — just download.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | API landing page |
| GET | `/health` | Health + versions |
| POST | `/info` | Get video metadata |
| POST | `/download` | Start single download (async) |
| GET | `/task/{id}` | Poll task status |
| GET | `/downloads/{id}` | Download file |
| POST | `/batch` | Start batch (up to 50) + auto-zip |
| GET | `/batch/{id}` | Poll batch status |
| GET | `/batch/{id}/zip` | Download batch zip |

## Deploy to Render (free)

1. Push this folder to a new GitHub repo
2. Go to https://render.com → New Web Service → connect repo
3. Render auto-detects `render.yaml` → click Apply
4. Wait ~3 min → get URL like `https://video-grabber-api.onrender.com`

## Local test

```bash
pip install -r requirements.txt
# Need ffmpeg installed system-wide: brew install ffmpeg / apt install ffmpeg
python download_api.py
# Test: curl http://localhost:8000/health
```

## Environment variables

| Var | Default | Purpose |
|---|---|---|
| `PORT` | 8000 | HTTP port |
| `VG_DOWNLOAD_DIR` | `/tmp/video-grabber-downloads` | Where files go |
| `VG_MAX_FILE_AGE_HOURS` | 6 | Auto-cleanup old files |
| `VG_ALLOWED_ORIGINS` | `*` | CORS allowed origins (comma-separated) |

## License

MIT — part of the video-grabber project.
