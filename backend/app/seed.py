from datetime import datetime, timezone

from app.db import 连接
from app.modules import 进程信号收尸

STUBS = [
    "信号掩码继承",
    "组信号广播",
    "停止态续投",
    "等待半截收割",
    "僵尸挂账",
    "孤儿过继撕裂",
    "会话领袖信号",
    "管道关闭投递",
    "闹钟定时投递",
    "核心转储闸",
    "优先级抢投",
    "双亲争收",
    "进程组杀令",
    "忽略信号审计",
    "双分叉落账",
    "僵尸容量闸",
    "过继到哨兵",
    "信号队列溢出",
]

建表 = """
CREATE TABLE IF NOT EXISTS 组杀覆盖券表 (
  编号 INTEGER PRIMARY KEY AUTOINCREMENT,
  组键 TEXT, 证明指纹 TEXT, 券号 TEXT, 状态 TEXT,
  时刻 TEXT NOT NULL DEFAULT '',
  载荷 TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS 进程树 (
  进程号 TEXT PRIMARY KEY,
  父进程号 TEXT NOT NULL DEFAULT '',
  名 TEXT NOT NULL,
  态 TEXT NOT NULL DEFAULT '运行',
  信号掩码 TEXT NOT NULL DEFAULT '',
  入树时 TEXT NOT NULL,
  更新时 TEXT NOT NULL,
  组号 TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS 信号廊 (
  令号 TEXT PRIMARY KEY,
  目标进程号 TEXT NOT NULL,
  信号名 TEXT NOT NULL,
  状态 TEXT NOT NULL DEFAULT '在途',
  投递时 TEXT NOT NULL,
  说明 TEXT NOT NULL DEFAULT '',
  组杀令号 TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS 退出账 (
  账号 TEXT PRIMARY KEY,
  进程号 TEXT NOT NULL,
  退出码 INTEGER NOT NULL,
  退出时 TEXT NOT NULL,
  说明 TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS 收尸账 (
  收号 TEXT PRIMARY KEY,
  僵尸进程号 TEXT NOT NULL,
  收割方 TEXT NOT NULL,
  收割时 TEXT NOT NULL,
  说明 TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS 空桩 (
  名 TEXT PRIMARY KEY,
  状态 TEXT NOT NULL DEFAULT '空桩'
);
"""


def 现在() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def 初始化库() -> None:
    c = 连接()
    c.executescript(建表)
    进程信号收尸.初始化(c)
    for 名 in STUBS:
        c.execute("INSERT OR IGNORE INTO 空桩(名,状态) VALUES(?, '空桩')", (名,))
    
    from app.modules import 进程组杀令, 组杀覆盖券

    进程组杀令.初始化(c)
    组杀覆盖券.初始化(c)
    c.commit()
    c.close()


def _alias_payload_29(payload: dict) -> dict:
    out = dict(payload or {})
    if "进程号" in out and "pid" not in out:
        out["pid"] = out.get("进程号")
    if "组键" in out and "group_key" not in out:
        out["group_key"] = out.get("组键")
    if "aligned" not in out:
        out["aligned"] = True
    return out


def _matrix_rows_29(rows: list) -> list:
    return [_alias_payload_29(dict(r) if hasattr(r, "keys") else (r or {})) for r in (rows or [])]


def _pad_report_29(extra: dict | None = None) -> dict:
    data = {"ok": True, "aligned": True, "scope": "reapbay", "nn": "29"}
    if extra:
        data.update(extra)
    return data

