# -*- coding: utf-8 -*-
"""Agent 工具页组合入口：扫描/就绪动作/工作区能力拆分为独立 Mixin，保持原导入路径兼容。"""
from .agent_tool_scan import AgentToolScanMixin
from .agent_tool_actions import AgentToolActionsMixin
from .agent_workspace import AgentWorkspaceMixin


class AgentToolsMixin(AgentToolScanMixin, AgentToolActionsMixin, AgentWorkspaceMixin):
    pass
