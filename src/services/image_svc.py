"""图片处理服务

封装图片去重、处理、OCR功能
"""

from src.agents.image_agent import ImageAgent
from loguru import logger

_image_agent: ImageAgent = None


def get_image_agent() -> ImageAgent:
    global _image_agent
    if _image_agent is None:
        _image_agent = ImageAgent()
    return _image_agent


async def deduplicate_images(image_paths: list[str], existing_hashes: list[str] = None) -> list[str]:
    """图片去重"""
    agent = get_image_agent()
    return agent.deduplicate_images(image_paths, existing_hashes)


async def process_images_for_publish(image_paths: list[str]) -> list[str]:
    """处理图片用于发布（去重+伪装）"""
    agent = get_image_agent()
    output_dir = "data/images/processed"
    processed = []
    for img_path in image_paths:
        path = agent.process_image(img_path, output_dir)
        processed.append(path)
    return processed


async def ocr_extract(image_path: str) -> str:
    """OCR提取文字"""
    agent = get_image_agent()
    return agent.ocr_image(image_path)
