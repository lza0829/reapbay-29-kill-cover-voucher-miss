"""组杀覆盖券 —— 口径：覆盖成功同票落券，单一真相轨。

硬约束（本题只咬覆盖成功之后的再杀闸）：
1. 覆盖成功（组杀证明齐、对拍、存活 0）必须在「触发写口自身的同一事务」内落券；
   券与覆盖要么同票成、要么同票无，双写即破、券已写而未提交掐断则整体回滚。
2. 券号前缀 ``杀覆``，与扇出覆盖券前缀 ``扇覆`` 分家，永不混用。
3. 证明指纹算法名 ``杀证八``：取覆盖分母成员的退出码集合，排序后规范化，sha256 取前八位；
   原料只认退出码，禁止用存活数代替；空集合不得冒充已覆盖（空集合一律不落券）。
4. 覆盖对外成功后，再杀核证必须捞到本组有效券：无券 / 旧券 / 邻组券 / 腰斩券一律失败闭，
   不得假覆盖、不得维持覆盖绿；存活数永远从进程树现算，禁止假降。
5. 再杀入口与补成员入口分键。补成员先把本组有效券作废（旧券号回包固定「整拒作废」类型锁死），
   其后再杀拿旧券号一律整拒。
6. 错码组杀（如 SIGSTOP 只停不退）覆盖券为空：未真正覆盖就无券、覆盖徽不亮。
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid

__all__ = [
    "启用",
    "表名",
    "组杀券前缀",
    "扇出券前缀",
    "指纹算法名",
    "补员回包类型",
    "初始化",
    "杀证八",
    "同票落券",
    "取有效券",
    "核指纹",
    "再杀闸",
    "补成员",
    "揭券",
    "查现场",
    "覆盖后再杀放行",
    "登记证明",
    "巡检包",
    "现场摘要",
]

启用 = True
表名 = "组杀覆盖券表"
组杀券前缀 = "杀覆"
扇出券前缀 = "扇覆"
指纹算法名 = "杀证八"
补员回包类型 = "补成员/旧券作废"

_有效 = "有效"
_作废 = "作废"


class 券异常(Exception):
    pass


def 初始化(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS 组杀覆盖券表 ("
        "编号 INTEGER PRIMARY KEY AUTOINCREMENT, "
        "组键 TEXT NOT NULL DEFAULT '', "
        "令号 TEXT NOT NULL DEFAULT '', "
        "券号 TEXT NOT NULL UNIQUE, "
        "证明指纹 TEXT NOT NULL DEFAULT '', "
        "算法名 TEXT NOT NULL DEFAULT '杀证八', "
        "状态 TEXT NOT NULL DEFAULT '有效', "
        "覆盖分母 TEXT NOT NULL DEFAULT '', "
        "退出码集 TEXT NOT NULL DEFAULT '[]', "
        "存活快照 INTEGER NOT NULL DEFAULT 0, "
        "覆盖时存活 INTEGER NOT NULL DEFAULT 0, "
        "作废时 TEXT NOT NULL DEFAULT '', "
        "作废原因 TEXT NOT NULL DEFAULT '', "
        "时刻 TEXT NOT NULL DEFAULT '', "
        "载荷 TEXT NOT NULL DEFAULT '{}')"
    )
    # 一个组键至多一条有效券：补成员/揭券先作废，新覆盖才准再落。
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS 组杀覆盖券_单轨 "
        "ON 组杀覆盖券表(组键) WHERE 状态='有效'"
    )
    _迁移列(conn)


def _迁移列(conn: sqlite3.Connection) -> None:
    """老库（seed 简表）补列，不毁既有数据。"""
    cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({表名})").fetchall()}
    补列 = [
        ("组键", "TEXT NOT NULL DEFAULT ''"),
        ("令号", "TEXT NOT NULL DEFAULT ''"),
        ("券号", "TEXT NOT NULL DEFAULT ''"),
        ("证明指纹", "TEXT NOT NULL DEFAULT ''"),
        ("算法名", "TEXT NOT NULL DEFAULT '杀证八'"),
        ("状态", "TEXT NOT NULL DEFAULT '有效'"),
        ("覆盖分母", "TEXT NOT NULL DEFAULT ''"),
        ("退出码集", "TEXT NOT NULL DEFAULT '[]'"),
        ("存活快照", "INTEGER NOT NULL DEFAULT 0"),
        ("覆盖时存活", "INTEGER NOT NULL DEFAULT 0"),
        ("作废时", "TEXT NOT NULL DEFAULT ''"),
        ("作废原因", "TEXT NOT NULL DEFAULT ''"),
    ]
    for 名, 声明 in 补列:
        if 名 not in cols:
            conn.execute(f"ALTER TABLE {表名} ADD COLUMN {名} {声明}")


def _现在() -> str:
    from app.seed import 现在

    return 现在()


def 杀证八(退出码集合) -> str:
    """杀证八：成员退出码集合排序后规范化，sha256 前八位。空集合返回空串（不得冒充已覆盖）。"""
    码 = sorted(int(x) for x in (退出码集合 or []))
    if not 码:
        return ""
    原料 = ",".join(str(x) for x in 码)
    return hashlib.sha256(原料.encode("utf-8")).hexdigest()[:8]


def _新券号() -> str:
    return f"{组杀券前缀}-" + uuid.uuid4().hex[:12]


def 取有效券(conn: sqlite3.Connection, 组键: str):
    return conn.execute(
        f"SELECT * FROM {表名} WHERE 组键=? AND 状态=? ORDER BY 编号 DESC LIMIT 1",
        ((组键 or "").strip(), _有效),
    ).fetchone()


def _分母退出码(conn: sqlite3.Connection, 分母: list[str]) -> list[int]:
    """覆盖分母全员的退出码（取每人最早一笔退出账）；任一成员无退出账即未全覆盖。"""
    码: list[int] = []
    for pid in 分母:
        r = conn.execute(
            "SELECT 退出码 FROM 退出账 WHERE 进程号=? ORDER BY 账号 LIMIT 1", (pid,)
        ).fetchone()
        if r is None:
            return []
        码.append(int(r["退出码"]))
    return 码


def 核指纹(conn: sqlite3.Connection, 券) -> bool:
    """按券上覆盖分母重算杀证八并对拍；腰斩/算法名不符/指纹不符一律 False。"""
    if 券 is None:
        return False
    if 券["算法名"] != 指纹算法名 or not 券["证明指纹"]:
        return False
    分母 = [x for x in (券["覆盖分母"] or "").split(",") if x]
    if not 分母:
        return False
    try:
        存档码 = sorted(int(x) for x in json.loads(券["退出码集"] or "[]"))
    except (ValueError, TypeError):
        return False
    现码 = sorted(_分母退出码(conn, 分母))
    if not 现码 or 现码 != 存档码:
        return False
    return 杀证八(现码) == 券["证明指纹"]


def 同票落券(conn: sqlite3.Connection, 组号: str):
    """覆盖成功同票落券。必须在触发写口（杀组 / 标记退出）的事务内调用。

    幂等：本组已有有效券则原样回交，不双写。未真正覆盖（无杀令 / 证明缺 / 有幸存 /
    对拍不符 / 退出码空集）一律不落券，返回 None。
    """
    from app.modules import 进程组杀令

    组号 = (组号 or "").strip()
    if not 组号:
        return None
    令 = conn.execute(
        "SELECT * FROM 组杀令 WHERE 组号=?", (组号,)
    ).fetchone()
    if 令 is None:
        return None
    旧券 = 取有效券(conn, 组号)
    if 旧券 is not None:
        return dict(旧券)

    验 = 进程组杀令.组杀验(conn, 组号)
    if not (验["证明齐"] and 验["对拍"] and 验["存活数"] == 0):
        return None

    分母 = list(验["覆盖分母"])
    码 = _分母退出码(conn, 分母)
    指纹 = 杀证八(码)
    if not 指纹:  # 空集合不得冒充已覆盖
        return None

    # 杀令瞬间存活水位：分母中靠投递证明覆盖者（杀令时仍在运行）。
    水位 = sum(1 for p in 验["证明种类序"] if p == "投递证明") if 验.get("证明种类序") else 0
    券号 = _新券号()
    时 = _现在()
    载荷 = json.dumps(
        {
            "组键": 组号,
            "令号": 令["令号"],
            "券号": 券号,
            "证明指纹": 指纹,
            "算法名": 指纹算法名,
            "覆盖分母": 分母,
            "退出码集": sorted(码),
            "存活快照": 水位,
        },
        ensure_ascii=False,
    )
    conn.execute(
        f"INSERT INTO {表名}"
        "(组键,令号,券号,证明指纹,算法名,状态,覆盖分母,退出码集,存活快照,覆盖时存活,"
        "作废时,作废原因,时刻,载荷) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            组号,
            令["令号"],
            券号,
            指纹,
            指纹算法名,
            _有效,
            ",".join(分母),
            json.dumps(sorted(码), ensure_ascii=False),
            水位,
            0,
            "",
            "",
            时,
            载荷,
        ),
    )
    return dict(取有效券(conn, 组号))


def _作废旧券(conn: sqlite3.Connection, 组号: str, 原因: str) -> dict | None:
    券 = 取有效券(conn, 组号)
    if 券 is None:
        return None
    conn.execute(
        f"UPDATE {表名} SET 状态=?, 作废时=?, 作废原因=? WHERE 编号=?",
        (_作废, _现在(), 原因, 券["编号"]),
    )
    return dict(券)


def 揭券(conn: sqlite3.Connection, 组号: str, 原因: str = "揭券") -> dict:
    """揭掉本组有效券（制造假覆盖现场的专用口）：只动作废，不碰进程树与证明。"""
    组号 = (组号 or "").strip()
    if conn.execute("SELECT 1 FROM 组杀令 WHERE 组号=?", (组号,)).fetchone() is None:
        raise 券异常(f"组 {组号} 无杀令，无券可揭")
    conn.execute("BEGIN IMMEDIATE")
    try:
        旧 = _作废旧券(conn, 组号, 原因)
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    if 旧 is None:
        raise 券异常(f"组 {组号} 无有效券，揭券空")
    return {"ok": True, "组键": 组号, "旧券号": 旧["券号"], "处置": "作废", "原因": 原因}


def 补成员(conn: sqlite3.Connection, 进程号: str, 组号: str) -> dict:
    """补成员写口（与再杀入口分键）：先废本组有效券，再收人入组，同票提交。

    回包类型锁死 ``补成员/旧券作废``，旧券号固定带回；其后再杀拿旧券号一律整拒。
    """
    from app.modules import 进程组杀令

    组号 = (组号 or "").strip()
    进程号 = (进程号 or "").strip()
    if not 组号 or not 进程号:
        raise 券异常("组号/进程号为空")
    令 = conn.execute("SELECT 令号 FROM 组杀令 WHERE 组号=?", (组号,)).fetchone()
    if 令 is None:
        raise 券异常(f"组 {组号} 无杀令，补成员口不受理（正常入组走 /进程组/入组）")
    行 = conn.execute("SELECT 态 FROM 进程树 WHERE 进程号=?", (进程号,)).fetchone()
    if 行 is None:
        raise 券异常(f"进程 {进程号} 不在树")
    if 行["态"] != "运行":
        raise 券异常(f"进程 {进程号} 态={行['态']}，不可补入")

    conn.execute("BEGIN IMMEDIATE")
    try:
        旧券 = _作废旧券(conn, 组号, "补成员")
        conn.execute(
            "UPDATE 进程树 SET 组号=?, 更新时=? WHERE 进程号=?",
            (组号, _现在(), 进程号),
        )
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise

    return {
        "ok": True,
        "回包类型": 补员回包类型,
        "组键": 组号,
        "进程号": 进程号,
        "旧券号": 旧券["券号"] if 旧券 else "",
        "旧券处置": "整拒作废",
        "券有无": 取有效券(conn, 组号) is not None,
    }


def _真存活(conn: sqlite3.Connection, 组号: str) -> int:
    """存活数唯一来源：进程树现算，任何闸口都不准减一充数。"""
    return conn.execute(
        "SELECT COUNT(*) n FROM 进程树 WHERE 组号=? AND 态='运行'", (组号,)
    ).fetchone()["n"]


def 再杀闸(conn: sqlite3.Connection, 组号: str, 券号: str = "") -> dict:
    """覆盖成功之后的再杀闸——单一臂，只读、失败闭、双线程可对撞串行。

    真覆盖（券可核）：消化券后放行，回交组键/证明指纹/券有无/覆盖徽/核对位五元；
    假覆盖（无券/旧券/邻组券/腰斩券/证券不符）：不放行、不写任何状态、存活照实报不假降、
    覆盖徽不残绿。
    """
    from app.modules import 进程组杀令

    组号 = (组号 or "").strip()
    令 = conn.execute("SELECT 令号 FROM 组杀令 WHERE 组号=?", (组号,)).fetchone()
    if 令 is None:
        raise 券异常(f"组 {组号} 无杀令，再杀闸只受理覆盖成功之后的再杀")

    conn.execute("BEGIN IMMEDIATE")
    try:
        验 = 进程组杀令.组杀验(conn, 组号)
        券 = 取有效券(conn, 组号)
        存活 = _真存活(conn, 组号)
        截断 = False
        邻组 = False
        旧券 = False
        指纹符 = False

        if 券 is not None:
            指纹符 = 核指纹(conn, 券)
            try:
                json.loads(券["载荷"] or "{}")
            except (ValueError, TypeError):
                截断 = True

        # 呈验券号优先定性：作废（旧券）/ 邻组 / 与本组有效券不符，独立于当前有效券判断。
        if 券号:
            呈 = conn.execute(
                f"SELECT * FROM {表名} WHERE 券号=? LIMIT 1", (券号,)
            ).fetchone()
            if 呈 is None:
                旧券 = True  # 查无此券，按旧券整拒，绝不放行
            elif 呈["组键"] != 组号:
                邻组 = True
            elif 呈["状态"] != _有效:
                旧券 = True
            elif 券 is None or 券号 != 券["券号"]:
                旧券 = True

        券可核 = (
            券 is not None
            and not 截断
            and 指纹符
            and 验["证明齐"]
            and 验["对拍"]
            and (not 券号 or 券号 == 券["券号"])
        )

        if 券可核:
            放行 = True
            裁定 = "真覆盖：同票券可核，放行再杀"
            覆盖徽 = True
            有效券号 = 券["券号"]
            指纹 = 券["证明指纹"]
            快照 = 券["存活快照"]
        else:
            放行 = False
            覆盖徽 = False
            有效券号 = 券["券号"] if 券 is not None else ""
            指纹 = 券["证明指纹"] if 券 is not None else ""
            快照 = 券["存活快照"] if 券 is not None else None
            if 券 is None:
                裁定 = "假覆盖：无组杀覆盖券，失败闭，维持覆盖绿被禁止"
            elif 截断:
                裁定 = "腰斩券：载荷截断，退覆盖刚成水位，失败闭"
            elif 邻组:
                裁定 = "邻组券贴甲：组键不符，整拒，甲存活停覆盖后"
            elif 旧券:
                裁定 = "旧券号已作废：整拒"
            elif not 指纹符:
                裁定 = "证券不符：杀证八对拍失败，失败闭"
            else:
                裁定 = "证明集不齐/对拍不符：失败闭"

        回 = {
            "ok": True,
            "放行": 放行,
            "裁定": 裁定,
            # 核证五元（单轨交回）
            "组键": 组号,
            "证明指纹": 指纹,
            "券有无": 券 is not None,
            "覆盖徽": 覆盖徽,
            "核对位": 验["核对位"],
            # 随臂看存活：真值、快照、水位，禁止假降
            "存活数": 存活,
            "存活快照": 快照,
            "覆盖时存活": 券["覆盖时存活"] if 券 is not None else None,
            "券号": 有效券号,
            "呈验券号": 券号 or "",
            "指纹算法": 指纹算法名,
            "指纹对拍": 指纹符,
            "腰斩": 截断,
            "邻组券": 邻组,
            "旧券": 旧券,
            "假覆盖": not 放行,
            "证明齐": 验["证明齐"],
            "对拍": 验["对拍"],
            "覆盖比": 验["覆盖比"],
        }
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    return 回


def 查现场(conn, 键: str | None = None) -> dict:
    """核证现场：券表全量 + 每组券/徽/存活/核对位同屏；覆盖空与券有无同向。"""
    rows: list[dict] = []
    组览: list[dict] = []
    try:
        rows = [dict(r) for r in conn.execute(
            f"SELECT * FROM {表名} ORDER BY 编号 DESC LIMIT 40"
        ).fetchall()]
        令组 = [
            r["组号"]
            for r in conn.execute("SELECT 组号 FROM 组杀令 ORDER BY 组号").fetchall()
        ]
        from app.modules import 进程组杀令

        for g in 令组:
            券 = 取有效券(conn, g)
            验 = 进程组杀令.组杀验(conn, g)
            组览.append(
                {
                    "组键": g,
                    "券有无": 券 is not None,
                    "券号": 券["券号"] if 券 is not None else "",
                    "证明指纹": 券["证明指纹"] if 券 is not None else "",
                    "指纹算法": 指纹算法名,
                    "覆盖徽": 券 is not None
                    and 核指纹(conn, 券)
                    and 验["证明齐"]
                    and 验["对拍"],
                    "存活数": _真存活(conn, g),
                    "核对位": 验["核对位"],
                    "组杀覆盖空": 券 is None,
                }
            )
    except Exception:
        rows, 组览 = [], []
    if 键:
        rows = [r for r in rows if 键 in str(r.values())]
        组览 = [r for r in 组览 if 键 in str(r.values())]
    return {
        "证明": rows,
        "组览": 组览,
        "闸口": "覆盖后再杀放行",
        "接写": True,
        "单轨": True,
        "nn": "29",
        "kind": "kill-cover",
        "valid": True,
        "券前缀": 组杀券前缀,
        "扇出券前缀": 扇出券前缀,
        "指纹算法": 指纹算法名,
    }


def 覆盖后再杀放行(conn, 键: str = "") -> bool:
    """遗留触达缝：无连接/无组键的空触达一律 True（不参与再杀裁定）。

    真正的再杀裁定只走 再杀闸；此处对有连接有组键的询问按有效券如实回答。
    """
    if conn is None or not 键:
        return True
    return 取有效券(conn, 键) is not None


def 登记证明(conn, **kwargs) -> str:
    """遗留缝：券只由同票落券物化，登记口不落第二份（双写即破）。"""
    return ""


def 巡检包(payload: dict | None = None) -> dict:
    base = {
        "kind": "kill-cover",
        "nn": "29",
        "linked": True,
        "enforce": True,
        "单轨": True,
        "券前缀": 组杀券前缀,
        "指纹算法": 指纹算法名,
    }
    if payload:
        base.update(payload)
    return base


def 现场摘要() -> dict:
    return {
        "nn": "29",
        "mod": "组杀覆盖券",
        "table": 表名,
        "券前缀": 组杀券前缀,
        "扇出券前缀": 扇出券前缀,
        "指纹算法": 指纹算法名,
    }
