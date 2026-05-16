"""内容生成Agent

使用 LLM 生成闲鱼标题、详情文案、标签
参考 LangChain 的 PromptTemplate + Chain 模式
"""

from typing import Optional
from pathlib import Path

from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import JsonOutputParser
from pydantic import BaseModel, Field

from src.agents.base import BaseAgent
from loguru import logger

# Prompt模板目录
PROMPTS_DIR = Path(__file__).parent.parent.parent / "config" / "prompts"


class ContentOutput(BaseModel):
    """内容生成输出结构"""
    title: str = Field(description="闲鱼商品标题，15-30字，口语化，吸引人")
    description: str = Field(description="闲鱼商品详情文案，200-500字")
    tags: list[str] = Field(description="5-8个商品标签/关键词")


# 标题生成 Prompt
TITLE_PROMPT = ChatPromptTemplate.from_messages([
    ("system", """你是一个闲鱼卖家专家。根据商品信息，生成一个吸引买家的闲鱼标题。

规则：
- 15-30字之间
- 口语化，像真实卖家写的
- 突出卖点和优势
- 包含核心关键词（方便搜索）
- 禁止使用：微信、VX、转账、线下等违禁词
- 可以适当使用emoji增加吸引力
- 不要写"包邮"（运费另外设置）

输出JSON格式：{{"title": "生成的标题"}}"""),
    ("human", """商品信息：
名称：{product_name}
来源平台：{source_platform}
原价：{source_price}元
售价：{selling_price}元
描述：{product_description}
类目：{category}
规格：{specs}

请生成闲鱼标题："""),
])


# 详情文案 Prompt
DESCRIPTION_PROMPT = ChatPromptTemplate.from_messages([
    ("system", """你是一个闲鱼卖家专家。根据商品信息，生成商品详情文案。

规则：
- 200-500字
- 包含：商品状态、出售原因、亮点介绍、使用场景
- 口语化，真诚自然，像个人卖家
- 适当制造紧迫感（如"只剩最后几件"）
- 不提及具体进货渠道
- 禁止违禁词：微信、VX、转账、线下
- 可以分段，适当使用emoji

输出JSON格式：{{"description": "生成的详情文案"}}"""),
    ("human", """商品信息：
名称：{product_name}
原价：{source_price}元
售价：{selling_price}元
原始描述：{product_description}
类目：{category}

请生成闲鱼详情文案："""),
])


# 标签生成 Prompt
TAGS_PROMPT = ChatPromptTemplate.from_messages([
    ("system", """你是一个闲鱼SEO专家。根据商品信息，生成搜索标签。

规则：
- 5-8个标签
- 包含核心品类词、属性词、场景词
- 参考闲鱼热搜风格
- 每个标签2-6个字

输出JSON格式：{{"tags": ["标签1", "标签2", ...]}}"""),
    ("human", """商品信息：
名称：{product_name}
类目：{category}
规格：{specs}

请生成搜索标签："""),
])


class ContentAgent(BaseAgent):
    """内容生成Agent

    职责：为商品生成闲鱼标题、详情文案、标签
    """

    def __init__(self, **kwargs):
        super().__init__(name="ContentAgent", **kwargs)
        self._parser = JsonOutputParser(pydantic_object=ContentOutput)

    async def generate_title(self, product_info: dict) -> str:
        """生成标题"""
        chain = TITLE_PROMPT | self.llm | JsonOutputParser()
        try:
            result = await chain.ainvoke({
                "product_name": product_info.get("title", ""),
                "source_platform": product_info.get("source_type", ""),
                "source_price": product_info.get("source_price", 0),
                "selling_price": product_info.get("selling_price", 0),
                "product_description": product_info.get("description", "")[:200],
                "category": product_info.get("category", ""),
                "specs": str(product_info.get("specs", {}))[:100],
            })
            return result.get("title", "")
        except Exception as e:
            logger.error(f"标题生成失败: {e}")
            # Fallback: 截取原标题
            title = product_info.get("title", "")[:30]
            return title

    async def generate_description(self, product_info: dict) -> str:
        """生成详情文案"""
        chain = DESCRIPTION_PROMPT | self.llm | JsonOutputParser()
        try:
            result = await chain.ainvoke({
                "product_name": product_info.get("title", ""),
                "source_price": product_info.get("source_price", 0),
                "selling_price": product_info.get("selling_price", 0),
                "product_description": product_info.get("description", "")[:500],
                "category": product_info.get("category", ""),
            })
            return result.get("description", "")
        except Exception as e:
            logger.error(f"文案生成失败: {e}")
            return product_info.get("description", "")[:300]

    async def generate_tags(self, product_info: dict) -> list[str]:
        """生成标签"""
        chain = TAGS_PROMPT | self.llm | JsonOutputParser()
        try:
            result = await chain.ainvoke({
                "product_name": product_info.get("title", ""),
                "category": product_info.get("category", ""),
                "specs": str(product_info.get("specs", {}))[:100],
            })
            return result.get("tags", [])
        except Exception as e:
            logger.error(f"标签生成失败: {e}")
            return [product_info.get("category", "")]

    async def generate_all(self, product_info: dict) -> dict:
        """一次性生成标题+文案+标签"""
        title = await self.generate_title(product_info)
        description = await self.generate_description(product_info)
        tags = await self.generate_tags(product_info)

        return {
            "title": title,
            "description": description,
            "tags": tags,
        }

    async def run(self, state: dict) -> dict:
        """工作流节点入口"""
        product_info = state.get("source_product", {})
        result = await self.generate_all(product_info)
        return {"generated_content": result}
