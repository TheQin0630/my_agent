import ast
import operator

from .base import ToolResult


ALLOWED_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


class CalculatorTool:
    name = "calculator"
    description = "Safely evaluates simple arithmetic expressions."

    def run(self, input_text: str) -> ToolResult:
        try:
            output = _evaluate_expression_or_raise(input_text)
            return ToolResult(tool_name=self.name, success=True, output=str(output))
        except Exception as exc:
            return ToolResult(
                tool_name=self.name,
                success=False,
                output="",
                error=f"无法计算该表达式: {exc}",
            )


def evaluate_expression(expression: str) -> str:
    result = CalculatorTool().run(expression)
    return result.output if result.success else result.error


def _evaluate_expression_or_raise(expression: str):
    tree = ast.parse(expression, mode="eval")
    return _eval_node(tree.body)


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
