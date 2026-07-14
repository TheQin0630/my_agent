from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass(frozen=True)
class KnowledgeEntry:
    category: str
    keywords: List[str]
    answer: str


KNOWLEDGE_ENTRIES: Dict[str, List[KnowledgeEntry]] = {
    "sales": [
        KnowledgeEntry(
            category="pricing",
            keywords=["价格", "收费", "定价", "套餐", "pricing", "price"],
            answer="价格说明：基础版适合演示和学习，进阶版可以扩展更多工具、知识库和更长会话记忆。",
        ),
        KnowledgeEntry(
            category="product",
            keywords=["产品", "功能", "购买", "介绍"],
            answer="产品说明：这个系统用于演示多 Agent 智能问答，支持路由、子 Agent 分工、知识库和工具调用。",
        ),
    ],
    "after_sale": [
        KnowledgeEntry(
            category="refund",
            keywords=["退款", "退货", "售后", "多久到账", "refund"],
            answer="退款规则：付款后 7 天内可以申请退款，已发货商品需要先退回，退款通常在 1-3 个工作日到账。",
        ),
        KnowledgeEntry(
            category="complaint",
            keywords=["投诉", "人工", "客服"],
            answer="售后处理：如果问题比较复杂，可以转人工客服，并保留订单号、支付记录和问题截图。",
        ),
    ],
    "tech": [
        KnowledgeEntry(
            category="install",
            keywords=["安装", "配置", "运行", "启动", "报错", "install", "config"],
            answer="安装建议：确认 Python 3.10+，进入 simple_agent_demo 目录，配置 .env 后运行 python main.py。",
        ),
        KnowledgeEntry(
            category="api",
            keywords=["api", "key", "密钥", "模型", "deepseek"],
            answer="接口配置：真实密钥放在 .env，示例占位符放在 .env.example，程序启动时会优先读取 .env。",
        ),
    ],
}


def search_local_knowledge(agent_key: str, query: str) -> Optional[KnowledgeEntry]:
    lowered = query.lower()
    for entry in KNOWLEDGE_ENTRIES.get(agent_key, []):
        if any(keyword.lower() in lowered for keyword in entry.keywords):
            return entry
    return None
