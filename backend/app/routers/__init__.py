"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。"""
from __future__ import annotations

from app.routers import board_review, cross_module, resource

# board_review 是固定前缀 /api/board-review，必须先于 resource 的
# /api/{module}/{entry_id} 动态路由注册，否则固定路径会被动态路由抢先匹配。
ROUTERS = [board_review, resource, cross_module]
