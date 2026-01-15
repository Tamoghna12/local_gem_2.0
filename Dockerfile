# Dockerfile for LocalGEM v2.0
# Provides a reproducible environment with all dependencies pre-installed.

# Base image with Python 3.10
FROM python:3.10-slim

# Set environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DEBIAN_FRONTEND=noninteractive \
    LOCALGEM_GAPSEQ_PATH=/opt/gapseq/gapseq

# Install system dependencies
# - diamond: required for CarveMe
# - git, wget: for fetching tools
# - libglpk-dev: for COBRApy solvers
# - r-base: required for gapseq
# - barrnap, bedtools, blast, etc.: required for gapseq
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    git \
    wget \
    diamond-aligner \
    libglpk-dev \
    r-base \
    ncbi-blast+ \
    barrnap \
    bedtools \
    prodigal \
    hmmer \
    parallel \
    && rm -rf /var/lib/apt/lists/*

# Install CarveMe
RUN pip install carveme==1.6.0

# Install gapseq
WORKDIR /opt
RUN git clone https://github.com/jotech/gapseq.git && \
    cd gapseq && \
    # Using a specific commit for reproducibility if needed, or latest stable tag
    # git checkout v1.2 && \
    chmod +x gapseq && \
    ./install_dependencies.sh

# Add gapseq to PATH
ENV PATH="/opt/gapseq:$PATH"

# Install LocalGEM
WORKDIR /app
COPY . /app
RUN pip install -e ".[all]"

# Download necessary databases (This step is large, users might want to mount volumes instead)
# For the Dockerfile to be fully self-contained, we would need to download them.
# However, to keep the image size manageable, we recommend mounting a volume for databases.
# ENV CARVEME_DB_PATH=/data/carveme_db
# ENV GAPSEQ_DB_PATH=/data/gapseq_db

# Create entrypoint
ENTRYPOINT ["localgem"]
CMD ["--help"]

# Instructions:
# 1. Build: docker build -t localgem .
# 2. Run: docker run -v $(pwd):/data localgem audit --proteins /data/proteome.faa ...
