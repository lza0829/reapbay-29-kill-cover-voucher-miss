#!/usr/bin/env python3
"""断言脚本「覆盖后存活」——比对组杀覆盖券存活快照与进程树现算存活数。

口径：存活数唯一来源是进程树现算，任何券/闸口/前端都不得减一充数；
覆盖瞬间存活快照（杀令时靠投递覆盖的运行成员数）随真覆盖夹具固定，
揭券假覆盖例只对照该快照与覆盖徽，不允许存活假降。

用法：python3 scripts/覆盖后存活.py [数据目录]
"""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("数据目录", tempfile.mkdtemp(prefix="reapbay-assert-"))

from app import seed  # noqa: E402
from app.db import 连接  # noqa: E402
from app.modules import 进程信号收尸, 进程组杀令, 组杀覆盖券  # noqa: E402


def 现算存活(c, 组号: str) -> int:
    return c.execute(
        "SELECT COUNT(*) n FROM 进程树 WHERE 组号=? AND 态='运行'", (组号,)
    ).fetchone()["n"]


def 跑断言() -> list[str]:
    seed.初始化库()
    c = 连接()
    失败: list[str] = []
    try:
        进程信号收尸.演示复位(c)
        # 装一组：3 人、1 人杀前已退 → 杀令瞬间存活快照应为 2。
        for i in range(1, 4):
            pid = f"A{i:02d}"
            进程信号收尸.登记进程(c, pid, f"A{i}", "1")
            进程组杀令.入组(c, pid, "A")
        进程信号收尸.标记退出(c, "A03", 0)
        进程组杀令.杀组(c, "A", "SIGKILL")
        杀后存活 = 现算存活(c, "A")
        if 杀后存活 != 2:
            失败.append(f"杀后存活应=2，实={杀后存活}")
        if 组杀覆盖券.取有效券(c, "A") is not None:
            失败.append("有幸存时不得落券")
        # 真正覆盖。
        进程信号收尸.标记退出(c, "A01", 0)
        进程信号收尸.标记退出(c, "A02", 0)
        券 = 组杀覆盖券.取有效券(c, "A")
        if 券 is None:
            失败.append("覆盖刚成应同票落券")
            return 失败
        if 券["存活快照"] != 2:
            失败.append(f"覆盖瞬间存活快照应=2，实={券['存活快照']}")
        if 券["覆盖时存活"] != 0:
            失败.append(f"覆盖时存活应=0，实={券['覆盖时存活']}")
        if 现算存活(c, "A") != 0:
            失败.append("覆盖后进程树存活应为0")
        # 揭券造假覆盖：存活不许假降、徽不许残绿。
        组杀覆盖券.揭券(c, "A")
        闸 = 组杀覆盖券.再杀闸(c, "A")
        if 闸["存活数"] != 现算存活(c, "A"):
            失败.append("揭券后闸口存活与进程树真值漂移（疑似假降）")
        if 闸["覆盖徽"]:
            失败.append("揭券后覆盖徽残绿")
        if 闸["放行"]:
            失败.append("假覆盖再杀被违规放行")
    finally:
        c.close()
    return 失败


def main() -> int:
    失败 = 跑断言()
    if 失败:
        print("覆盖后存活断言失败：")
        for x in 失败:
            print(" -", x)
        return 1
    print("覆盖后存活断言通过：快照=2、覆盖时存活=0、揭券不假降不残绿")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
