"""浏览器指纹生成器

为每个账号生成独立的浏览器指纹，确保账号间指纹隔离
"""

import hashlib
import random
import uuid
from dataclasses import dataclass, field, asdict


@dataclass
class BrowserFingerprint:
    """浏览器指纹配置"""
    # 标识
    fingerprint_id: str = ""

    # 屏幕
    screen_width: int = 1920
    screen_height: int = 1080
    screen_color_depth: int = 24
    device_pixel_ratio: float = 1.0

    # 硬件
    hardware_concurrency: int = 8
    device_memory: int = 8
    max_touch_points: int = 0

    # 平台
    platform: str = "Win32"
    user_agent: str = ""

    # Canvas/WebGL
    canvas_hash: str = ""
    webgl_vendor: str = "Intel Inc."
    webgl_renderer: str = "Intel Iris OpenGL Engine"

    # 音频
    audio_hash: str = ""

    # 字体
    installed_fonts: list = field(default_factory=list)

    # 时区/语言
    timezone: str = "Asia/Shanghai"
    languages: list = field(default_factory=lambda: ["zh-CN", "zh", "en"])

    def to_dict(self) -> dict:
        return asdict(self)

    def get_injection_script(self) -> str:
        """生成注入脚本，覆盖浏览器指纹"""
        return f"""
        (() => {{
            // 屏幕属性
            Object.defineProperty(screen, 'width', {{ get: () => {self.screen_width} }});
            Object.defineProperty(screen, 'height', {{ get: () => {self.screen_height} }});
            Object.defineProperty(screen, 'colorDepth', {{ get: () => {self.screen_color_depth} }});
            Object.defineProperty(window, 'devicePixelRatio', {{ get: () => {self.device_pixel_ratio} }});

            // 硬件
            Object.defineProperty(navigator, 'hardwareConcurrency', {{ get: () => {self.hardware_concurrency} }});
            Object.defineProperty(navigator, 'deviceMemory', {{ get: () => {self.device_memory} }});
            Object.defineProperty(navigator, 'maxTouchPoints', {{ get: () => {self.max_touch_points} }});

            // WebGL
            const getParameter = WebGLRenderingContext.prototype.getParameter;
            WebGLRenderingContext.prototype.getParameter = function(param) {{
                if (param === 37445) return '{self.webgl_vendor}';
                if (param === 37446) return '{self.webgl_renderer}';
                return getParameter.call(this, param);
            }};
        }})();
        """


def generate_fingerprint(seed: str = "") -> BrowserFingerprint:
    """生成唯一浏览器指纹

    Args:
        seed: 用于生成确定性指纹的种子（如账号ID）
    """
    if seed:
        # 使用种子生成确定性随机值
        h = hashlib.md5(seed.encode()).hexdigest()
        random.seed(h)
    else:
        h = uuid.uuid4().hex

    # 屏幕尺寸组合
    screen_configs = [
        (1920, 1080, 1.0), (1920, 1080, 1.25), (1920, 1080, 1.5),
        (1366, 768, 1.0), (1536, 864, 1.25), (1440, 900, 2.0),
        (2560, 1440, 1.5), (1680, 1050, 1.0),
    ]
    w, h_screen, dpr = random.choice(screen_configs)

    # 硬件配置
    cpu_cores = random.choice([4, 6, 8, 12, 16])
    memory = random.choice([4, 8, 16, 32])

    # WebGL 厂商
    webgl_configs = [
        ("Intel Inc.", "Intel Iris OpenGL Engine"),
        ("Intel Inc.", "Intel(R) UHD Graphics 630"),
        ("Google Inc. (Intel)", "ANGLE (Intel, Intel(R) UHD Graphics 630 Direct3D11)"),
        ("Google Inc. (NVIDIA)", "ANGLE (NVIDIA, NVIDIA GeForce GTX 1660)"),
        ("Google Inc. (AMD)", "ANGLE (AMD, AMD Radeon RX 580)"),
    ]
    vendor, renderer = random.choice(webgl_configs)

    # User-Agent
    from src.browser.stealth import get_random_user_agent

    fp = BrowserFingerprint(
        fingerprint_id=h[:16],
        screen_width=w,
        screen_height=h_screen,
        device_pixel_ratio=dpr,
        hardware_concurrency=cpu_cores,
        device_memory=memory,
        platform="Win32",
        user_agent=get_random_user_agent(),
        canvas_hash=hashlib.md5(f"canvas_{h}".encode()).hexdigest()[:16],
        webgl_vendor=vendor,
        webgl_renderer=renderer,
        audio_hash=hashlib.md5(f"audio_{h}".encode()).hexdigest()[:16],
    )

    # 重置随机种子
    random.seed()
    return fp
