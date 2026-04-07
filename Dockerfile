FROM ubuntu:22.04

# Prevent interactive prompts during build
ENV DEBIAN_FRONTEND=noninteractive

# Set working directory
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    python3 \
    python3-pip \
    libreoffice \
    libreoffice-writer \
    default-jre-headless \
    xvfb \
    fonts-liberation \
    fonts-liberation2 \
    fonts-dejavu-core \
    fonts-dejavu-extra \
    fonts-noto \
    fonts-noto-core \
    fonts-noto-extra \
    fonts-opensymbol \
    fonts-crosextra-carlito \
    fonts-crosextra-caladea \
    fonts-sil-gentium \
    fonts-sil-gentium-basic \
    ttf-mscorefonts-installer \
    fontconfig \
    procps \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/* \
    && fc-cache -fv

# Create a non-root user with proper home directory
RUN useradd -m -u 1000 appuser && \
    mkdir -p /home/appuser/.config/libreoffice && \
    chown -R appuser:appuser /home/appuser && \
    chown -R appuser:appuser /app

# Copy requirements and install Python dependencies
COPY requirements.txt .
RUN pip3 install --no-cache-dir -r requirements.txt

# Copy application code
COPY app.py .

# Create startup script without su commands
RUN echo '#!/bin/bash\n\
export HOME=/home/appuser\n\
export DISPLAY=:99\n\
export LANG=en_US.UTF-8\n\
export LC_ALL=en_US.UTF-8\n\
export TMPDIR=/tmp\n\
\n\
# Start virtual display in background\n\
Xvfb :99 -screen 0 1024x768x24 -ac +extension GLX +render -noreset > /dev/null 2>&1 &\n\
XVFB_PID=$!\n\
\n\
# Wait for Xvfb to start\n\
sleep 3\n\
\n\
# Initialize LibreOffice user profile (run once to create config)\n\
libreoffice --headless --invisible --nocrashreport --nodefault --nofirststartwizard --nologo --norestore --terminate_after_init > /dev/null 2>&1 || true\n\
\n\
# Wait a moment for initialization\n\
sleep 2\n\
\n\
# Kill any remaining LibreOffice processes\n\
pkill -f "soffice" > /dev/null 2>&1 || true\n\
sleep 1\n\
\n\
echo "Environment initialized. Starting Flask application..."\n\
\n\
# Start the Flask application\n\
python3 app.py\n\
' > /app/start.sh && chmod +x /app/start.sh

# Switch to appuser
USER appuser

# Set environment variables
ENV HOME=/home/appuser
ENV PORT=7860
ENV PYTHONUNBUFFERED=1
ENV DISPLAY=:99
ENV LANG=en_US.UTF-8
ENV LC_ALL=en_US.UTF-8

# Expose port
EXPOSE 7860

# Use the startup script
CMD ["/app/start.sh"]
