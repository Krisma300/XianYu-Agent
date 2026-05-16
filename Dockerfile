# ============================================================
# 阶段 1：构建阶段 — 安装 Python 依赖 + Playwright Chromium
# ============================================================
FROM python:3.11-slim AS builder

WORKDIR /build

# 系统依赖（Playwright + PaddleOCR + 通用库）
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    gnupg \
    # Playwright Chromium 依赖
    libnss3 \
    libatk1.0-0 \
    libatk-bridge2.0-0 \
    libcups2 \
    libdrm2 \
    libxkbcommon0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxrandr2 \
    libgbm1 \
    libpango-1.0-0 \
    libcairo2 \
    libasound2 \
    libdbus-1-3 \
    libexpat1 \
    libxcb1 \
    libxext6 \
    libx11-6 \
    libx11-xcb1 \
    fonts-noto-cjk \
    # PaddleOCR / OpenCV 依赖
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# 安装 Python 依赖（利用缓存层）
COPY pyproject.toml ./
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir .

# 安装 Playwright Chromium 浏览器
RUN playwright install chromium

# ============================================================
# 阶段 2：运行阶段 — 最小化镜像
# ============================================================
FROM python:3.11-slim AS runtime

# 运行时系统依赖（与构建阶段保持一致，不含 build-essential）
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    libnss3 \
    libatk1.0-0 \
    libatk-bridge2.0-0 \
    libcups2 \
    libdrm2 \
    libxkbcommon0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxrandr2 \
    libgbm1 \
    libpango-1.0-0 \
    libcairo2 \
    libasound2 \
    libdbus-1-3 \
    libexpat1 \
    libxcb1 \
    libxext6 \
    libx11-6 \
    libx11-xcb1 \
    fonts-noto-cjk \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# 从构建阶段拷贝已安装的 Python 包和浏览器
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin
COPY --from=builder /root/.cache/ms-playwright /root/.cache/ms-playwright

# 创建非 root 用户
RUN groupadd -r appuser && useradd -r -g appuser -d /app -s /sbin/nologin appuser

WORKDIR /app

# 复制项目代码
COPY --chown=appuser:appuser . .

# 创建必要目录
RUN mkdir -p /app/data /app/logs && chown -R appuser:appuser /app/data /app/logs

# 切换到非 root 用户
USER appuser

# 暴露端口
EXPOSE 8000

# 健康检查
HEALTHCHECK --interval=30s --timeout=10s --start-period=30s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# 启动命令
CMD ["python", "main.py"]
