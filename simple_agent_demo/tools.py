import ast
import operator
from typing import Dict, Optional


FAQ = {
    "refund": "退款规则：付款后 7 天内可申请退款，已发货商品需要先退回。",
    "install": "安装建议：先确认 Python 3.10+，然后运行 python main.py。",
    "pricing": "定价示例：基础版免费，进阶版支持更多工具和更长记忆。",
}


ALLOWED_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def search_faq(query: str) -> Optional[str]:
    lowered = query.lower()
    if any(keyword in lowered for keyword in ["退款", "退货", "退款规则", "refund"]):
        return FAQ["refund"]
    if any(keyword in lowered for keyword in ["安装", "运行", "启动", "install"]):
        return FAQ["install"]
    if any(keyword in lowered for keyword in ["价格", "收费", "定价", "pricing"]):
        return FAQ["pricing"]
    return None


def evaluate_expression(expression: str) -> str:
    try:
        tree = ast.parse(expression, mode="eval")
        value = _eval_node(tree.body)
        return str(value)
    except Exception as exc:
        return f"无法计算该表达式: {exc}"


def _eval_node(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp):
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        op_type = type(node.op)
        if op_type in ALLOWED_OPERATORS:
            return ALLOWED_OPERATORS[op_type](left, right)
    if isinstance(node, ast.UnaryOp):
        operand = _eval_node(node.operand)
        op_type = type(node.op)
        if op_type in ALLOWED_OPERATORS:
            return ALLOWED_OPERATORS[op_type](operand)
    raise ValueError("只支持数字、括号和 + - * / ** 运算")


def extract_memory_note(text: str) -> Optional[str]:
    text = text.strip()
    triggers = ["记住", "我的名字是", "你要记住", "以后叫我"]
    if not any(trigger in text for trigger in triggers):
        return None

    for trigger in triggers:
        if trigger in text:
            note = text.split(trigger, 1)[1].strip(" ：:，。!！")
            if note:
                return note
    return None


def build_memory_reply(note: str) -> str:
    return f"我记住了：{note}"
