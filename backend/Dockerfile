FROM python:3.11-slim

WORKDIR /app

# Install system dependencies for OpenCV, PDF and image processing
# fonts-noto-cjk: 涓�枃瀛椾綋锛屼緵 matplotlib/seaborn 鍥捐〃浣跨敤
# fonts-wqy-microhei: TrueType 杞�粨涓�枃瀛椾綋锛屼緵 reportlab/xhtml2pdf锛圡arkdown 杞?PDF锛変娇鐢?
# 鍥藉唴鐜��锛氭浛鎹?Debian 婧愪负闃块噷浜戦暅鍍忥紝鍔犻€?apt 涓嬭浇
RUN if [ -f /etc/apt/sources.list.d/debian.sources ]; then \
        sed -i 's|deb.debian.org|mirrors.tuna.tsinghua.edu.cn|g' /etc/apt/sources.list.d/debian.sources; \
    fi \
    && if [ -f /etc/apt/sources.list ]; then \
        sed -i 's|deb.debian.org|mirrors.tuna.tsinghua.edu.cn|g' /etc/apt/sources.list; \
    fi \
    && apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender-dev \
    libpango-1.0-0 \
    libpangoft2-1.0-0 \
    libgdk-pixbuf-2.0-0 \
    libgomp1 \
    fonts-noto-cjk \
    fonts-wqy-microhei \
    curl \
    libzbar0 \
    default-jre \
    graphviz \
    p7zip-full \
    unar \
    && rm -rf /var/lib/apt/lists/*

# Install Node.js for MCP stdio transport (npx 璋冪敤澶栭儴 MCP Server)
RUN if [ -f /etc/apt/sources.list.d/debian.sources ]; then \
        sed -i 's|deb.debian.org|mirrors.tuna.tsinghua.edu.cn|g' /etc/apt/sources.list.d/debian.sources; \
    fi \
    && if [ -f /etc/apt/sources.list ]; then \
        sed -i 's|deb.debian.org|mirrors.tuna.tsinghua.edu.cn|g' /etc/apt/sources.list; \
    fi \
    && apt-get update && apt-get install -y --no-install-recommends \
    nodejs \
    npm \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies (鍥藉唴鐜��浣跨敤娓呭崕 pip 闀滃儚)
COPY requirements.txt .
RUN pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt \
    && pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple uv

# Copy application
COPY src/ ./src/
COPY run.py .
COPY alembic/ ./alembic/
COPY alembic.ini .

# Create uploads directory
RUN mkdir -p /app/uploads

# Expose port
EXPOSE 9553

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD curl -f http://localhost:9553/health || exit 1

# Start command
CMD ["python", "run.py"]

