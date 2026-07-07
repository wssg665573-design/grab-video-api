"""
video-grabber · Download API (minimal, no auth/payment)
Endpoints:
  GET  /                  - landing
  GET  /health            - health check
  POST /info              - get video metadata
  POST /download          - start single download (async)
  GET  /task/{id}         - poll task status
  GET  /downloads/{id}    - download completed file
  POST /batch             - start batch download (async)
  GET  /batch/{id}        - poll batch status
  GET  /batch/{id}/zip    - download batch zip
"""
import os
import re
import json
import asyncio
import uuid
import zipfile
import logging
import shutil
import subprocess
from pathlib import Path
from datetime import datetime
from typing import Optional, List
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import yt_dlp

# === Config ===
DOWNLOAD_DIR = Path(os.environ.get("VG_DOWNLOAD_DIR", "/tmp/video-grabber-downloads"))
DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
MAX_FILE_AGE_HOURS = int(os.environ.get("VG_MAX_FILE_AGE_HOURS", "6"))  # auto-cleanup
FREE_DAILY_LIMIT = int(os.environ.get("VG_FREE_DAILY_LIMIT", "20"))  # soft limit per IP per day
ALLOWED_ORIGINS = os.environ.get("VG_ALLOWED_ORIGINS", "*").split(",")

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("grab")

TASKS: dict = {}
BATCHES: dict = {}
USAGE: dict = {}  # ip -> count

# === Models ===
class InfoReq(BaseModel):
    url: str

class DownloadReq(BaseModel):
    url: str
    format_id: Optional[str] = None
    audio_only: bool = False
    watermark_removal: str = "auto"

class BatchItem(BaseModel):
    url: str
    format_id: Optional[str] = None
    audio_only: bool = False
    watermark_removal: str = "auto"

class BatchReq(BaseModel):
    items: List[BatchItem]
    zip_name: Optional[str] = None
    max_concurrent: int = 3

# === App ===
app = FastAPI(title="video-grabber", version="0.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

# === Helpers ===
def _is_valid_url(url: str) -> bool:
    if not url or not isinstance(url, str): return False
    url = url.strip()
    if not url.startswith(("http://", "https://")): return False
    if len(url) < 10 or len(url) > 2048: return False
    return bool(re.match(r'^https?://[^\s<>"\'`]+', url))

def _safe_name(s: str) -> str:
    s = re.sub(r'[\\/*?:"<>|\r\n]', '', s or '')
    return s[:80] or 'video'

def _check_ffmpeg() -> bool:
    return shutil.which("ffmpeg") is not None

def _progress_hook(d: dict, task_id: str):
    if d.get("status") == "downloading":
        total = d.get("total_bytes") or d.get("total_bytes_estimate")
        done = d.get("downloaded_bytes", 0)
        if total and total > 0 and task_id in TASKS:
            TASKS[task_id]["progress"] = min(0.95, done / total)
    elif d.get("status") == "finished" and task_id in TASKS:
        TASKS[task_id]["progress"] = 0.98

def _cleanup_old_files():
    """Delete files older than MAX_FILE_AGE_HOURS"""
    try:
        now = datetime.now().timestamp()
        max_age = MAX_FILE_AGE_HOURS * 3600
        for f in DOWNLOAD_DIR.glob("*"):
            if f.is_file() and (now - f.stat().st_mtime) > max_age:
                try: f.unlink()
                except: pass
    except Exception as e:
        log.warning(f"Cleanup error: {e}")

# === Routes ===
@app.get("/")
async def home():
    html = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>video-grabber API</title>
<style>body{background:#0a0a0a;color:#fff;font-family:system-ui;padding:48px;max-width:720px;margin:0 auto;line-height:1.6}
h1{color:#c8ff00;margin:0 0 8px}a{color:#c8ff00}
code{background:#161616;padding:2px 8px;border-radius:4px;font-size:13px}
.btn{display:inline-block;background:#c8ff00;color:#000;padding:12px 24px;border-radius:8px;text-decoration:none;font-weight:600;margin-top:16px}
.card{background:#141414;border:1px solid #262626;border-radius:12px;padding:20px;margin:16px 0}
table{width:100%;border-collapse:collapse;margin-top:8px}td,th{text-align:left;padding:8px 0;border-bottom:1px solid #262626;font-size:14px}th{color:#888;font-weight:500}</style></head>
<body>
<h1>🎬 video-grabber API</h1>
<p>Download API for 1800+ sites via yt-dlp. Free, no signup.</p>
<a class="btn" href="https://grab-video-249.pages.dev">← Back to landing</a>
<div class="card"><h3>Endpoints</h3><table>
<tr><th>Method</th><th>Path</th><th>Purpose</th></tr>
<tr><td><code>GET</code></td><td><code>/health</code></td><td>Health check + ffmpeg status</td></tr>
<tr><td><code>POST</code></td><td><code>/info</code></td><td>Get video metadata (title, formats, duration)</td></tr>
<tr><td><code>POST</code></td><td><code>/download</code></td><td>Start single download (async)</td></tr>
<tr><td><code>GET</code></td><td><code>/task/{id}</code></td><td>Poll task status + progress</td></tr>
<tr><td><code>GET</code></td><td><code>/downloads/{id}</code></td><td>Download completed file</td></tr>
<tr><td><code>POST</code></td><td><code>/batch</code></td><td>Start batch download + zip (async)</td></tr>
<tr><td><code>GET</code></td><td><code>/batch/{id}</code></td><td>Poll batch status + per-item results</td></tr>
<tr><td><code>GET</code></td><td><code>/batch/{id}/zip</code></td><td>Download batch zip</td></tr>
</table></div>
<p style="color:#666;font-size:12px;margin-top:32px">video-grabber · MIT · powered by yt-dlp</p>
</body></html>"""
    return HTMLResponse(html)

@app.get("/health")
async def health():
    return {
        "status": "ok",
        "yt_dlp": yt_dlp.version.__version__,
        "ffmpeg": _check_ffmpeg(),
        "download_dir": str(DOWNLOAD_DIR),
        "active_tasks": len(TASKS),
        "active_batches": len(BATCHES),
    }

@app.post("/info")
async def get_info(req: InfoReq):
    if not _is_valid_url(req.url):
        raise HTTPException(400, "Invalid URL")
    ydl_opts = {"quiet": True, "no_warnings": True, "skip_download": True, "noplaylist": True}
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = await asyncio.to_thread(ydl.extract_info, req.url, download=False)
        formats = info.get("formats") or []
        clean = [{
            "format_id": f.get("format_id"),
            "ext": f.get("ext"),
            "height": f.get("height"),
            "width": f.get("width"),
            "filesize": f.get("filesize") or f.get("filesize_approx"),
            "tbr": f.get("tbr"),
            "vcodec": (f.get("vcodec") or "")[:20],
            "acodec": (f.get("acodec") or "")[:20],
            "note": f.get("format_note"),
        } for f in formats if f.get("ext") in ("mp4","webm","m4a","mp3","mkv")]
        return {
            "id": info.get("id"),
            "title": info.get("title"),
            "uploader": info.get("uploader") or info.get("channel"),
            "duration": info.get("duration"),
            "view_count": info.get("view_count"),
            "like_count": info.get("like_count"),
            "thumbnail": info.get("thumbnail"),
            "extractor": info.get("extractor"),
            "webpage_url": info.get("webpage_url"),
            "format_count": len(clean),
            "formats": clean[:30],
        }
    except yt_dlp.utils.DownloadError as e:
        raise HTTPException(400, f"yt-dlp error: {str(e)[:300]}")
    except Exception as e:
        log.exception("info error")
        raise HTTPException(500, f"Server error: {str(e)[:300]}")

@app.post("/download")
async def start_download(req: DownloadReq, background_tasks: BackgroundTasks):
    if not _is_valid_url(req.url):
        raise HTTPException(400, "Invalid URL")
    task_id = uuid.uuid4().hex[:12]
    TASKS[task_id] = {
        "task_id": task_id, "status": "pending", "title": None, "progress": 0.0,
        "error": None, "filepath": None, "download_url": None, "filesize": None,
    }
    background_tasks.add_task(_do_download, task_id, req)
    return {"task_id": task_id, "status": "pending"}

@app.get("/task/{task_id}")
async def get_task(task_id: str):
    task = TASKS.get(task_id)
    if not task:
        raise HTTPException(404, "Task not found")
    return task

@app.get("/downloads/{task_id}")
async def download_file(task_id: str):
    task = TASKS.get(task_id)
    if not task or task["status"] != "done" or not task.get("filepath"):
        raise HTTPException(404, "File not available")
    fp = Path(task["filepath"])
    if not fp.exists():
        raise HTTPException(404, "File no longer exists (auto-cleaned)")
    return FileResponse(fp, filename=fp.name, media_type="application/octet-stream")

@app.post("/batch")
async def start_batch(req: BatchReq, background_tasks: BackgroundTasks):
    if not req.items:
        raise HTTPException(400, "Empty batch")
    if len(req.items) > 50:
        raise HTTPException(400, "Max 50 items per batch")
    batch_id = uuid.uuid4().hex[:12]
    BATCHES[batch_id] = {
        "batch_id": batch_id, "status": "pending", "total": len(req.items),
        "completed": 0, "failed": 0,
        "items": [{"status": "pending", "url": it.url, "title": None, "error": None} for it in req.items],
        "zip_url": None, "zip_size": None, "error": None,
    }
    background_tasks.add_task(_run_batch, batch_id, req)
    return {"batch_id": batch_id, "status": "pending", "total": len(req.items)}

@app.get("/batch/{batch_id}")
async def get_batch(batch_id: str):
    batch = BATCHES.get(batch_id)
    if not batch:
        raise HTTPException(404, "Batch not found")
    return batch

@app.get("/batch/{batch_id}/zip")
async def download_batch_zip(batch_id: str):
    batch = BATCHES.get(batch_id)
    if not batch or batch["status"] != "done" or not batch.get("zip_path"):
        raise HTTPException(404, "Zip not available")
    fp = Path(batch["zip_path"])
    if not fp.exists():
        raise HTTPException(404, "Zip no longer exists (auto-cleaned)")
    return FileResponse(fp, filename=fp.name, media_type="application/zip")

# === Workers ===
async def _do_download(task_id: str, req: DownloadReq):
    task = TASKS[task_id]
    try:
        _cleanup_old_files()
        task["status"] = "fetching_info"
        ydl_info = {"quiet": True, "no_warnings": True, "skip_download": True, "noplaylist": True}
        with yt_dlp.YoutubeDL(ydl_info) as ydl:
            info = await asyncio.to_thread(ydl.extract_info, req.url, download=False)
        title = info.get("title", "video")
        safe_title = _safe_name(title)
        task["title"] = title
        task["status"] = "downloading"
        log.info(f"[{task_id}] Start: {title[:60]}")

        outtmpl = str(DOWNLOAD_DIR / f"{task_id}_%(title).80s.%(ext)s")
        ydl_opts = {
            "quiet": True, "no_warnings": True, "noprogress": True,
            "outtmpl": outtmpl,
            "progress_hooks": [lambda d: _progress_hook(d, task_id)],
            "noplaylist": True,
        }
        if req.audio_only:
            ydl_opts.update({
                "format": "bestaudio/best",
                "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}],
            })
        else:
            ydl_opts["format"] = "bestvideo[ext=mp4][height<=1080]+bestaudio[ext=m4a]/best[ext=mp4]/best"
        # Watermark removal hints
        extractor = (info.get("extractor") or "").lower()
        if req.watermark_removal in ("auto", "protocol"):
            if "tiktok" in extractor or "douyin" in extractor:
                ydl_opts["extractor_args"] = {"tiktok": {"api_hostname": "api22-normal-c-useast2a.tiktokv.com"}}

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            await asyncio.to_thread(ydl.download, [req.url])

        # Find file
        candidates = sorted(DOWNLOAD_DIR.glob(f"{task_id}_*"), key=lambda f: -f.stat().st_mtime)
        if not candidates:
            task["status"] = "error"
            task["error"] = "File not found after download"
            return
        fp = candidates[0]
        if req.audio_only and fp.suffix != ".mp3":
            new_fp = fp.with_suffix(".mp3")
            try: fp.rename(new_fp); fp = new_fp
            except: pass
        task["filepath"] = str(fp)
        task["filesize"] = fp.stat().st_size
        task["download_url"] = f"/downloads/{task_id}"
        task["progress"] = 1.0
        task["status"] = "done"
        log.info(f"[{task_id}] Done: {fp.name} ({fp.stat().st_size} bytes)")
    except Exception as e:
        task["status"] = "error"
        task["error"] = str(e)[:500]
        log.exception(f"[{task_id}] Failed")

async def _do_single_in_batch(batch_id: str, idx: int, item: BatchItem):
    item_state = BATCHES[batch_id]["items"][idx]
    item_state["status"] = "downloading"
    item_state["started_at"] = datetime.now().isoformat()
    inner_id = f"{batch_id}_{idx}"
    TASKS[inner_id] = {
        "task_id": inner_id, "status": "pending", "title": None, "progress": 0.0,
        "error": None, "filepath": None, "download_url": None, "filesize": None,
    }
    try:
        await _do_download(inner_id, item)
        inner = TASKS[inner_id]
        if inner["status"] == "done":
            item_state.update({
                "status": "done", "title": inner.get("title"),
                "filepath": inner["filepath"],
                "size": inner.get("filesize", 0),
            })
            BATCHES[batch_id]["completed"] += 1
        else:
            item_state.update({"status": "error", "error": inner.get("error", "Unknown")})
            BATCHES[batch_id]["failed"] += 1
    except Exception as e:
        item_state.update({"status": "error", "error": str(e)[:200]})
        BATCHES[batch_id]["failed"] += 1

async def _run_batch(batch_id: str, req: BatchReq):
    try:
        BATCHES[batch_id]["status"] = "running"
        BATCHES[batch_id]["started_at"] = datetime.now().isoformat()
        sem = asyncio.Semaphore(max(1, min(req.max_concurrent, 5)))
        async def _with_sem(idx, item):
            async with sem:
                await _do_single_in_batch(batch_id, idx, item)
        await asyncio.gather(*[_with_sem(i, it) for i, it in enumerate(req.items)], return_exceptions=True)

        BATCHES[batch_id]["status"] = "packaging"
        zip_name = req.zip_name or f"video-grabber-batch-{batch_id[:8]}.zip"
        zip_path = DOWNLOAD_DIR / batch_id / zip_name
        zip_path.parent.mkdir(parents=True, exist_ok=True)
        success = 0
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for item in BATCHES[batch_id]["items"]:
                if item["status"] == "done" and item.get("filepath") and Path(item["filepath"]).exists():
                    src = Path(item["filepath"])
                    ext = src.suffix or ".mp4"
                    base = _safe_name(item.get("title") or src.stem)
                    arc = f"{base}{ext}"
                    i = 1
                    while arc in zf.namelist():
                        arc = f"{base}_{i}{ext}"; i += 1
                    zf.write(src, arc)
                    item["in_zip"] = arc
                    success += 1
        if success == 0:
            BATCHES[batch_id]["status"] = "error"
            BATCHES[batch_id]["error"] = "All items failed"
            return
        BATCHES[batch_id]["zip_path"] = str(zip_path)
        BATCHES[batch_id]["zip_url"] = f"/batch/{batch_id}/zip"
        BATCHES[batch_id]["zip_size"] = zip_path.stat().st_size
        BATCHES[batch_id]["status"] = "done"
        BATCHES[batch_id]["finished_at"] = datetime.now().isoformat()
        log.info(f"[batch:{batch_id}] Done, {success}/{len(req.items)} succeeded")
    except Exception as e:
        BATCHES[batch_id]["status"] = "error"
        BATCHES[batch_id]["error"] = str(e)[:500]
        log.exception(f"[batch:{batch_id}] Failed")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))
