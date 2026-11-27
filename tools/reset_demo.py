"""清空独立演示账本。运行方式为 `python tools/reset_demo.py`。"""
from __future__ import annotations

import sys
from pathlib import Path

# 允许从项目根或子目录直接 `python tools/reset_demo.py` 运行。
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from modules.persistence import reset_demo_data  # noqa: E402


def reset() -> Path:
    """将演示文件恢复初始状态并返回文件路径。"""
    return reset_demo_data()


if __name__ == "__main__":
    path = reset()
    print(f"demo 已重置 → {path}")
