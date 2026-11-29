FROM python:3.11-slim

# System libraries for OpenCV video/image decoding & RTSP/MP4 FFmpeg support
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    ffmpeg \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Hugging Face Spaces & non-root cloud runtimes execute containers as UID 1000
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PORT=7860

WORKDIR /home/user/app

# Install CPU-only PyTorch first so ultralytics does not download multi-GB CUDA wheels
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch torchvision

COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy backend source without any local .env, SQLite DB, or private uploads
COPY --chown=user app ./app
COPY --chown=user tests ./tests

# Download verified open-source CC-BY-4.0 12-class waste detection weights into ./models/tideloop_waste.pt
RUN mkdir -p /home/user/app/models /home/user/app/data/vision_uploads /home/user/app/data/field_uploads && \
    curl -fL "https://huggingface.co/kendrickfff/waste-classification-yolov8-ken/resolve/main/yolov8n-waste-12cls-best.pt" \
    -o /home/user/app/models/tideloop_waste.pt

EXPOSE 7860

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860}"]
