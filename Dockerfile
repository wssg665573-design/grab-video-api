FROM python:3.12-slim

# Install ffmpeg (required by yt-dlp for muxing and audio extraction)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY download_api.py .

# Render / Fly / Koyeb: PORT is set by platform
ENV PORT=8000
EXPOSE 8000

CMD ["python", "download_api.py"]
