"""
工具定义 — 描述一个工具的名字、描述、参数 schema 和实际执行函数。

MCP 兼容：input_schema 使用 JSON Schema 格式，跟 MCP Tool 定义一致。
agent_loop 不需要知道工具内部怎么实现，只知道怎么调。
"""

from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class ToolDef:
    """一个工具的完整定义。

    MCP 标准字段：
      - name: 工具唯一名称
      - description: 给 LLM 看的描述（影响 LLM 选择工具的准确率）
      - input_schema: JSON Schema，定义参数

    运行时字段：
      - handler: 实际执行的 Python 函数
    """
    name: str
    description: str
    input_schema: dict  # JSON Schema
    handler: Callable[..., Any]

    def to_anthropic_format(self) -> dict:
        """转成 Anthropic Messages API 的 tool 格式。

        Anthropic API 接受：
          {
            "name": "get_question",
            "description": "...",
            "input_schema": {"type": "object", "properties": {...}}
          }
        """
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }

    def execute(self, **kwargs) -> Any:
        """执行工具，传入命名参数。"""
        return self.handler(**kwargs)
