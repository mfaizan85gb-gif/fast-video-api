import os
import uuid
import subprocess
import yt_dlp
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

app = FastAPI()

# Har website/frontend ko connect hone ki ijazat
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DOWNLOAD_DIR = "downloads"
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

class VideoRequest(BaseModel):
    url: str
    quality: str = "720p"      # "1080p", "720p", "480p", "audio"
    compress: bool = True      # Lambi videos fast compress karne ke liye

def cleanup_file(path: str):
    if os.path.exists(path):
        try:
            os.remove(path)
        except Exception:
            pass

def process_video(url: str, quality: str = "720p", compress: bool = True):
    file_id = str(uuid.uuid4())[:8]
    raw_path = os.path.join(DOWNLOAD_DIR, f"{file_id}_raw.mp4")
    final_path = os.path.join(DOWNLOAD_DIR, f"{file_id}_fast.mp4")

    if quality == "audio":
        fmt = "bestaudio/best"
        raw_path = os.path.join(DOWNLOAD_DIR, f"{file_id}_audio.mp3")
    elif quality == "480p":
        fmt = "bestvideo[height<=480]+bestaudio/best[height<=480]/best"
    elif quality == "1080p":
        fmt = "bestvideo[height<=1080]+bestaudio/best[height<=1080]/best"
    else:
        fmt = "bestvideo[height<=720]+bestaudio/best[height<=720]/best"

    ydl_opts = {
        "format": fmt,
        "outtmpl": raw_path,
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
    }

    if os.path.exists("cookies.txt"):
        ydl_opts["cookiefile"] = "cookies.txt"

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        title = info.get("title", "video")

    if quality == "audio" or not compress:
        return raw_path, title

    # Lambi videos ko tezi se compress karne ka command
    cmd = [
        "ffmpeg", "-y", "-i", raw_path,
        "-vcodec", "libx264",
        "-crf", "28",
        "-preset", "ultrafast",
        "-acodec", "aac",
        "-b:a", "96k",
        "-movflags", "+faststart",
        final_path
    ]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    if os.path.exists(final_path):
        cleanup_file(raw_path)
        return final_path, title

    return raw_path, title

@app.get("/")
def home():
    return {"status": "online", "message": "All-Website Fast Downloader & Compressor API"}

@app.post("/api/download")
async def api_download(req: VideoRequest):
    try:
        file_path, title = process_video(req.url, req.quality, req.compress)
        filename = os.path.basename(file_path)
        return {
            "status": "success",
            "title": title,
            "download_url": f"/files/{filename}"
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/files/{filename}")
async def get_file(filename: str, background_tasks: BackgroundTasks):
    file_path = os.path.join(DOWNLOAD_DIR, filename)
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found")
    # Download mukammal hone ke baad file delete kar dein taake free storage full na ho
    background_tasks.add_task(cleanup_file, file_path)
    return FileResponse(file_path, media_type="application/octet-stream", filename=filename)
