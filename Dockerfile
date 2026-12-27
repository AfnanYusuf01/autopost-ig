FROM node:22-bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    CHROMIUM_EXECUTABLE=/usr/bin/chromium \
    REMOTION_GL=swangle \
    PATH="/root/.local/bin:/opt/venv/bin:$PATH"

# Install Chromium, ffmpeg, fonts, and Python 3
RUN apt-get update && apt-get install -y --no-install-recommends \
    chromium \
    ffmpeg \
    python3 \
    python3-pip \
    python3-venv \
    fonts-noto-core \
    fonts-noto-color-emoji \
    fonts-liberation \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Install official Antigravity CLI (`agy`) — zero GEMINI_API_KEY needed!
RUN curl -fsSL https://antigravity.google/cli/install.sh | bash

WORKDIR /app

COPY pyproject.toml ./
RUN python3 -m venv /opt/venv
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -e ".[instagrapi]"

COPY renderer/package.json renderer/package-lock.json* ./renderer/
RUN cd renderer && npm install --no-audit --no-fund

COPY . .

RUN mkdir -p data/public_media out renderer/public/audio

CMD ["python3", "-m", "bot.cli", "bot"]
