"""图片处理Agent

商品图片AI去重、水印去除、OCR识别
"""

from pathlib import Path
from typing import Optional

import numpy as np
from PIL import Image
import imagehash

from src.agents.base import BaseAgent
from loguru import logger


class ImageAgent(BaseAgent):
    """图片处理Agent

    职责：
    - 图片感知哈希去重
    - 基础图片处理（裁剪、调色、旋转）
    - OCR文字识别
    """

    def __init__(self, **kwargs):
        super().__init__(name="ImageAgent", model_provider="openai", model_name="gpt-4o-mini", **kwargs)

    def compute_hash(self, image_path: str) -> str:
        """计算图片感知哈希"""
        img = Image.open(image_path)
        return str(imagehash.phash(img))

    def is_duplicate(self, hash1: str, hash2: str, threshold: int = 10) -> bool:
        """判断两张图片是否相似（感知哈希距离）"""
        h1 = imagehash.hex_to_hash(hash1)
        h2 = imagehash.hex_to_hash(hash2)
        return abs(h1 - h2) <= threshold

    def deduplicate_images(self, image_paths: list[str], existing_hashes: list[str] = None) -> list[str]:
        """图片去重

        Args:
            image_paths: 待检查的图片路径列表
            existing_hashes: 已存在的图片哈希列表

        Returns:
            去重后的图片路径列表
        """
        seen_hashes = list(existing_hashes or [])
        unique_images = []

        for img_path in image_paths:
            try:
                img_hash = self.compute_hash(img_path)
                is_dup = any(self.is_duplicate(img_hash, h) for h in seen_hashes)

                if not is_dup:
                    seen_hashes.append(img_hash)
                    unique_images.append(img_path)
                    logger.debug(f"图片保留: {img_path}")
                else:
                    logger.info(f"图片重复已过滤: {img_path}")
            except Exception as e:
                logger.warning(f"图片处理失败 {img_path}: {e}")

        logger.info(f"图片去重: {len(image_paths)} -> {len(unique_images)}")
        return unique_images

    def process_image(self, image_path: str, output_dir: str, operations: list[str] = None) -> str:
        """处理单张图片（去重伪装）

        支持的操作：
        - crop: 随机裁剪 5-10%
        - flip: 水平翻转
        - rotate: 小角度旋转
        - adjust: 亮度/对比度微调
        - resize: 调整尺寸

        Returns:
            处理后的图片路径
        """
        from PIL import ImageEnhance, ImageOps
        import random

        operations = operations or ["crop", "adjust", "resize"]
        img = Image.open(image_path)

        for op in operations:
            if op == "crop":
                w, h = img.size
                crop_pct = random.uniform(0.03, 0.08)
                left = int(w * crop_pct)
                top = int(h * crop_pct)
                right = int(w * (1 - crop_pct))
                bottom = int(h * (1 - crop_pct))
                img = img.crop((left, top, right, bottom))

            elif op == "flip" and random.random() < 0.3:
                img = ImageOps.mirror(img)

            elif op == "rotate":
                angle = random.uniform(-3, 3)
                img = img.rotate(angle, expand=False, fillcolor=(255, 255, 255))

            elif op == "adjust":
                enhancer = ImageEnhance.Brightness(img)
                img = enhancer.enhance(random.uniform(0.95, 1.05))
                enhancer = ImageEnhance.Contrast(img)
                img = enhancer.enhance(random.uniform(0.95, 1.05))
                enhancer = ImageEnhance.Color(img)
                img = enhancer.enhance(random.uniform(0.95, 1.05))

            elif op == "resize":
                w, h = img.size
                scale = random.uniform(0.9, 1.0)
                img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)

        # 保存
        output_path = Path(output_dir) / f"processed_{Path(image_path).name}"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        img.save(str(output_path), quality=92)

        return str(output_path)

    def ocr_image(self, image_path: str) -> str:
        """OCR识别图片中的文字"""
        try:
            from paddleocr import PaddleOCR
            ocr = PaddleOCR(use_angle_cls=True, lang="ch", show_log=False)
            result = ocr.ocr(image_path, cls=True)

            texts = []
            if result and result[0]:
                for line in result[0]:
                    text = line[1][0]
                    confidence = line[1][1]
                    if confidence > 0.7:
                        texts.append(text)

            return "\n".join(texts)
        except Exception as e:
            logger.error(f"OCR识别失败: {e}")
            return ""

    async def run(self, state: dict) -> dict:
        """工作流节点入口"""
        images = state.get("source_images", [])
        output_dir = "data/images/processed"

        # 去重
        unique = self.deduplicate_images(images)

        # 处理（去重伪装）
        processed = []
        for img_path in unique:
            processed_path = self.process_image(img_path, output_dir)
            processed.append(processed_path)

        return {"processed_images": processed}
