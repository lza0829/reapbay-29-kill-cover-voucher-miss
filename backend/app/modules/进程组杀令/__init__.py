"""进程组杀令 —— 口径：一个组号一条杀令；成员退出/投递证明集是唯一覆盖凭证。

正确性定死：
1. 组杀只在单事务内「锁名册快照 + 物化成员证明集 + 写宣称」三者同票；没有证明集就没有已杀。
2. 覆盖分母锁死杀令瞬间名册。杀令窗口内入组的新成员不参与覆盖，也不算已覆盖；提交瞬间
   名册若被删/移出/改组（与快照对不上），整条失败闭。
3. 快照内每个成员必须有退出证明（退出账里实有）或投递证明（本杀令信号廊已投递）；缺一条
   即整拒，不写半截、不亮已杀。半截物化一律回滚到杀前存活态（信号与证明都不留痕）。
4. 组杀令只认本组号，禁借邻组杀令；空组/无存活成员的空杀整拒。
5. 覆盖证据只在本表 组杀证明 一处物化；覆盖比、存活数、已杀灯、对拍位全部现算。
   退出账波次筛选只作辅助视图，不充当覆盖证明。
6. 组杀只投递，不代成员退出：存活数一律从进程树现算，绝不假装为零。已杀灯 = 证明齐 且
   存活数 0 且 对拍，缺一不亮；灯与存活数同向，但可拆开核，证明缺时即便已全退也不亮。

证明路径字段：用组杀令号左右兄弟摘要「…‹令号›…」，令号唯一，可回查 组杀令 与 组杀证明。
"""

from __future__ import annotations

import sqlite3
import uuid

__all__ = [
    "启用",
    "名",
    "口径名",
    "证明表",
    "初始化",
    "现存证明表",
    "杀组",
    "组杀页",
    "组杀证明",
    "组杀验",
    "涂证",
    "入组",
    "组已锁",
    "杀中入组演示",
    "退出账波次",
]

启用 = True
名 = "进程组杀令"
口径名 = "成员退出证明集臂"
证明表 = "组杀证明"

终止信号 = {"SIGKILL", "SIGTERM", "SIGINT", "SIGQUIT"}
不可掩信号 = {"SIGKILL", "SIGSTOP"}


def 初始化(c: sqlite3.Connection) -> None:
    c.execute(
        "CREATE TABLE IF NOT EXISTS 组杀令 ("
        "组号 TEXT PRIMARY KEY, "
        "令号 TEXT NOT NULL UNIQUE, "
        "信号名 TEXT NOT NULL DEFAULT 'SIGKILL', "
        "状态 TEXT NOT NULL DEFAULT '已投递', "
        "杀令时 TEXT NOT NULL, "
        "覆盖分母 TEXT NOT NULL DEFAULT '', "
        "证明表 TEXT NOT NULL DEFAULT '', "
        "证明行数 INTEGER NOT NULL DEFAULT 0)"
    )
    c.execute(
        "CREATE TABLE IF NOT EXISTS 组杀证明 ("
        "证明号 TEXT PRIMARY KEY, "
        "令号 TEXT NOT NULL, "
        "组号 TEXT NOT NULL, "
        "成员进程号 TEXT NOT NULL, "
        "证明种类 TEXT NOT NULL, "
        "证明键 TEXT NOT NULL, "
        "证明路径 TEXT NOT NULL, "
        "落证时 TEXT NOT NULL)"
    )
    
    c.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS 组杀证明_唯一 "
        "ON 组杀证明(令号, 成员进程号)"
    )
    _迁移列(c)
    _摘空桩(c)
    if c.in_transaction:
        c.commit()


def _迁移列(c: sqlite3.Connection) -> None:
    """老库补列：进程树.组号 / 信号廊.组杀令号。"""
    cols = {r["name"] for r in c.execute("PRAGMA table_info(进程树)").fetchall()}
    if "组号" not in cols:
        c.execute("ALTER TABLE 进程树 ADD COLUMN 组号 TEXT NOT NULL DEFAULT ''")
    cols = {r["name"] for r in c.execute("PRAGMA table_info(信号廊)").fetchall()}
    if "组杀令号" not in cols:
        c.execute("ALTER TABLE 信号廊 ADD COLUMN 组杀令号 TEXT NOT NULL DEFAULT ''")


def _摘空桩(c: sqlite3.Connection) -> None:
    c.execute("DELETE FROM 空桩 WHERE 名=?", (名,))


def 现存证明表(c: sqlite3.Connection) -> list[str]:
    return [
        r["name"]
        for r in c.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE '%证明%' ORDER BY name"
        ).fetchall()
    ]


def _路径(令号: str) -> str:
    return f"…‹{令号}›…"


def _现在() -> str:
    from app.seed import 现在

    return 现在()


def _掩码列(文本: str) -> list[str]:
    return [x for x in (文本 or "").split(",") if x]


class 组杀异常(Exception):
    pass


def _读快照(c: sqlite3.Connection, 组号: str) -> list[tuple[str, str, str]]:
    rows = c.execute(
        "SELECT 进程号, 态, 信号掩码 FROM 进程树 "
        "WHERE 组号=? AND 态!='已收' ORDER BY 进程号",
        (组号,),
    ).fetchall()
    return [(r["进程号"], r["态"], r["信号掩码"]) for r in rows]


def 杀组(
    c: sqlite3.Connection,
    组号: str,
    信号名: str = "SIGKILL",
    借令号: str | None = None,
    提交钩子=None,
    故障: str | None = None,
) -> dict:
    """组杀：快照名册 → 逐员固化退出/投递证明 → 同票写宣称（只投递，不代成员退出）。

    失败即整条回滚：不写半截证明、不写已杀、信号不留痕，存活回杀前。
    提交钩子 / 故障 仅供夹具与测试在事务内制造交错与半截，生产接口不暴露。
    """
    组号 = (组号 or "").strip()
    信号名 = (信号名 or "").strip()
    if not 组号:
        raise 组杀异常("组号为空，空组拒绝宣称已杀")
    if 借令号:
        raise 组杀异常("组杀令只认本组号，禁借邻组杀令")
    if not 信号名.startswith("SIG"):
        raise 组杀异常(f"信号名 {信号名!r} 非法")

    旧 = c.execute("SELECT 状态, 令号 FROM 组杀令 WHERE 组号=?", (组号,)).fetchone()
    if 旧 is not None:
        raise 组杀异常(f"组 {组号} 已有杀令（令 {旧['令号']}，状态 {旧['状态']}），不重复宣称")

    c.execute("BEGIN IMMEDIATE")
    try:
        快照 = _读快照(c, 组号)
        if not 快照:
            raise 组杀异常(f"组 {组号} 无成员，空组拒绝宣称已杀")

        令号 = "PG-" + uuid.uuid4().hex[:10]
        路径 = _路径(令号)
        时 = _现在()
        证明行: list[tuple[str, str, str]] = []
        存活报数 = 0

        for pid, 态, 掩码 in 快照:
            if 态 == "僵尸":
                退 = c.execute(
                    "SELECT 账号 FROM 退出账 WHERE 进程号=? ORDER BY 账号 LIMIT 1", (pid,)
                ).fetchone()
                if 退 is None:
                    raise 组杀异常(f"僵尸成员 {pid} 缺退出账，禁止宣称已杀")
                证明行.append((pid, "退出证明", 退["账号"]))
                continue
            if 态 != "运行":
                raise 组杀异常(f"成员 {pid} 态={态}，不可组杀")

            存活报数 += 1
            if 信号名 in _掩码列(掩码) and 信号名 not in 不可掩信号:
                c.execute(
                    "INSERT INTO 信号廊(令号,目标进程号,信号名,状态,投递时,说明,组杀令号) "
                    "VALUES(?,?,?,'掩码忽略',?,?,?)",
                    ("SIG-" + uuid.uuid4().hex[:10], pid, 信号名, 时, "命中掩码", 令号),
                )
                raise 组杀异常(f"成员 {pid} 掩码忽略 {信号名}，无投递证明，禁止宣称已杀")

            信号令 = "SIG-" + uuid.uuid4().hex[:10]
            c.execute(
                "INSERT INTO 信号廊(令号,目标进程号,信号名,状态,投递时,说明,组杀令号) "
                "VALUES(?,?,?,'已投递',?,?,?)",
                (信号令, pid, 信号名, 时, "组杀投递", 令号),
            )
            证明行.append((pid, "投递证明", 信号令))

        if 提交钩子 is not None:
            提交钩子(c)

        
        现有 = [pid for pid, _, _ in _读快照(c, 组号)]
        if 现有 != [pid for pid, _, _ in 快照]:
            raise 组杀异常(
                f"提交瞬间名册变更（快照 {[p for p, _, _ in 快照]} ≠ 现存 {现有}），失败闭"
            )

        
        for pid, 种类, 键 in 证明行:
            c.execute(
                "INSERT INTO 组杀证明"
                "(证明号,令号,组号,成员进程号,证明种类,证明键,证明路径,落证时) "
                "VALUES(?,?,?,?,?,?,?,?)",
                ("ZF-" + uuid.uuid4().hex[:10], 令号, 组号, pid, 种类, 键, 路径, 时),
            )

        
        if 故障 == "半截":
            raise 组杀异常("注入故障：证明已落、宣称未提交")

        
        状态 = "已杀" if 存活报数 == 0 else "已投递"
        c.execute(
            "INSERT INTO 组杀令"
            "(组号,令号,信号名,状态,杀令时,覆盖分母,证明表,证明行数) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (
                组号,
                令号,
                信号名,
                状态,
                时,
                ",".join(pid for pid, _, _ in 快照),
                证明表,
                len(证明行),
            ),
        )

        # 覆盖成功同票落券（券与宣称同事务，双写即破；错码/有幸存则券空）。
        from app.modules import 组杀覆盖券

        券 = 组杀覆盖券.同票落券(c, 组号)
        c.execute("COMMIT")
    except BaseException:
        c.execute("ROLLBACK")
        raise

    return 组杀验(c, 组号) | {"ok": True}


def _券核证(c: sqlite3.Connection, 组号: str, 分母: list[str], 证明齐: bool, 对拍: bool, 存活数: int) -> dict:
    """券真相单轨：券有无/证明指纹/覆盖徽全部现算，券表是唯一来源。"""
    from app.modules import 组杀覆盖券

    券 = 组杀覆盖券.取有效券(c, 组号)
    指纹符 = 组杀覆盖券.核指纹(c, 券) if 券 is not None else False
    覆盖徽 = 券 is not None and 指纹符 and 证明齐 and 对拍 and 存活数 == 0
    return {
        "券有无": 券 is not None,
        "券号": 券["券号"] if 券 is not None else "",
        "证明指纹": 券["证明指纹"] if 券 is not None else "",
        "指纹算法": 组杀覆盖券.指纹算法名,
        "指纹对拍": 指纹符,
        "覆盖徽": 覆盖徽,
        "组杀覆盖空": 券 is None,
        "存活快照": 券["存活快照"] if 券 is not None else None,
    }


def 组杀验(c: sqlite3.Connection, 组号: str) -> dict:
    """按组号核证：覆盖比 / 存活数 / 证明有无 / 核对位；灯与对拍拆开返回。

    - 覆盖分子只认 组杀证明 中引用仍有效的证明行（退出账号在账 / 投递令已投递）；
    - 分母锁死杀令瞬间名册；成员号排序后比同构；
    - 存活数一律遍历进程树现算（含杀中入组的新成员），绝不由覆盖推演假零；
    - 已杀灯 = 证明齐 且 存活数 0 且 对拍，缺一不亮；
    - 券核证五元（组键/证明指纹/券有无/覆盖徽/核对位）同屏，覆盖徽只认真券对拍。
    """
    组号 = (组号 or "").strip()
    令 = c.execute("SELECT * FROM 组杀令 WHERE 组号=?", (组号,)).fetchone()
    if 令 is None:
        return {
            "组号": 组号,
            "口径": 口径名,
            "证明表": 证明表,
            "记录": None,
            "覆盖分母": [],
            "覆盖分子": 0,
            "覆盖比": "0/0",
            "证明有无": False,
            "证明齐": False,
            "证明行数": 0,
            "证明种类序": [],
            "证明路径": [],
            "存活数": 0,
            "存活成员": [],
            "快照内存活": [],
            "快照外组员": [],
            "已退出快照": [],
            "无证成员": [],
            "对拍": False,
            "对拍说明": "无杀令",
            "已杀灯": False,
            "核对位": "未杀",
            "涂证": False,
            **_券核证(c, 组号, [], False, False, 0),
        }

    分母 = [x for x in (令["覆盖分母"] or "").split(",") if x]
    分母集 = set(分母)
    证明 = [
        dict(r)
        for r in c.execute(
            "SELECT * FROM 组杀证明 WHERE 令号=? ORDER BY 成员进程号, 证明号", (令["令号"],)
        ).fetchall()
    ]

    覆盖成员: list[str] = []
    种类映射: dict[str, str] = {}
    for p in 证明:
        if p["成员进程号"] not in 分母集:
            continue
        有效 = False
        if p["证明种类"] == "退出证明":
            有效 = (
                c.execute(
                    "SELECT 1 FROM 退出账 WHERE 账号=? AND 进程号=?",
                    (p["证明键"], p["成员进程号"]),
                ).fetchone()
                is not None
            )
        elif p["证明种类"] == "投递证明":
            有效 = (
                c.execute(
                    "SELECT 1 FROM 信号廊 WHERE 令号=? AND 目标进程号=? AND 状态='已投递'",
                    (p["证明键"], p["成员进程号"]),
                ).fetchone()
                is not None
            )
        if 有效:
            覆盖成员.append(p["成员进程号"])
            种类映射.setdefault(p["成员进程号"], p["证明种类"])

    
    证明源对 = (令["证明表"] or "") == 证明表
    证明齐 = (
        bool(分母)
        and 证明源对
        and len(覆盖成员) == len(set(覆盖成员))
        and sorted(set(覆盖成员)) == sorted(分母)
    )
    覆盖分子 = len(set(覆盖成员))
    无证成员 = sorted(分母集 - set(覆盖成员))

    
    已退出快照: list[str] = []
    快照内存活: list[str] = []
    消失: list[str] = []
    for pid in 分母:
        r = c.execute("SELECT 态, 组号 FROM 进程树 WHERE 进程号=?", (pid,)).fetchone()
        if r is None or r["组号"] != 组号:
            消失.append(pid)
        elif r["态"] == "运行":
            快照内存活.append(pid)
        else:  
            已退出快照.append(pid)

    组内现存 = [
        dict(r)
        for r in c.execute(
            "SELECT 进程号, 态 FROM 进程树 WHERE 组号=? AND 态!='已收' ORDER BY 进程号", (组号,)
        ).fetchall()
    ]
    存活成员 = sorted(r["进程号"] for r in 组内现存 if r["态"] == "运行")
    快照外组员 = sorted(r["进程号"] for r in 组内现存 if r["进程号"] not in 分母集)
    存活数 = len(存活成员)

    
    覆盖存活 = [pid for pid in 快照内存活 if 种类映射.get(pid) == "投递证明"]
    对拍 = (
        证明齐
        and not 消失
        and len(已退出快照) + len(快照内存活) == len(分母)
        and len(覆盖存活) == len(快照内存活)
    )
    if not 证明齐:
        对拍说明 = f"覆盖 {覆盖分子}/{len(分母)}，缺证 {无证成员}"
    elif 消失:
        对拍说明 = f"快照成员消失 {消失}（名册被改），对拍不符"
    else:
        对拍说明 = (
            f"已退出快照 {len(已退出快照)} + 快照内存活 {len(快照内存活)} = 分母 {len(分母)}；"
            f"存活经投递证明覆盖 {len(覆盖存活)}/{len(快照内存活)}"
        )

    
    灯亮 = 证明齐 and 存活数 == 0 and 对拍

    if not 证明源对:
        核对位 = "证明源不符"
    elif not 证明齐:
        核对位 = "证明缺"
    elif 存活数 > 0:
        核对位 = "有幸存"
    elif not 对拍:
        核对位 = "对拍不符"
    else:
        核对位 = "对拍"

    return {
        "组号": 组号,
        "口径": 口径名,
        "证明表": 证明表,
        "记录": {"组杀令": dict(令), "证明": 证明},
        "覆盖分母": 分母,
        "覆盖分子": 覆盖分子,
        "覆盖比": f"{覆盖分子}/{len(分母)}" if 分母 else "0/0",
        "证明有无": len(证明) > 0,
        "证明齐": 证明齐,
        "证明行数": len(证明),
        "证明种类序": [p["证明种类"] for p in 证明],
        "证明路径": [p["证明路径"] for p in 证明],
        "存活数": 存活数,
        "存活成员": 存活成员,
        "快照内存活": 快照内存活,
        "快照外组员": 快照外组员,
        "已退出快照": 已退出快照,
        "无证成员": 无证成员,
        "对拍": 对拍,
        "对拍说明": 对拍说明,
        "已杀灯": 灯亮,
        "核对位": 核对位,
        "涂证": False,
        **_券核证(c, 组号, 分母, 证明齐, 对拍, 存活数),
    }


def 组杀证明(c: sqlite3.Connection, 组号: str) -> list[dict]:
    令 = c.execute("SELECT 令号 FROM 组杀令 WHERE 组号=?", (组号,)).fetchone()
    if 令 is None:
        return []
    return [
        dict(r)
        for r in c.execute(
            "SELECT * FROM 组杀证明 WHERE 令号=? ORDER BY 成员进程号, 证明号", (令["令号"],)
        ).fetchall()
    ]


def 组杀页(c: sqlite3.Connection) -> dict:
    行 = []
    for rec in c.execute("SELECT * FROM 组杀令 ORDER BY 杀令时 DESC, 组号").fetchall():
        验 = 组杀验(c, rec["组号"])
        行.append(
            {
                "组号": rec["组号"],
                "令摘要": f"{rec['令号']} · {rec['信号名']} · {rec['状态']}",
                "令号": rec["令号"],
                "信号名": rec["信号名"],
                "状态": rec["状态"],
                "杀令时": rec["杀令时"],

                "覆盖比": 验["覆盖比"],
                # 存活列与核证位元同值：只回引核证现算结果，不另起炉灶。
                "存活数": 验["存活数"],
                "证明行数": 验["证明行数"],
                "证明齐": 验["证明齐"],
                "对拍": 验["对拍"],
                "已杀灯": 验["已杀灯"],
                "核对位": 验["核对位"],
                # 券真相分格：券号 / 证明指纹 / 覆盖徽各占一格，禁止拼串冒充已覆盖。
                "券号": 验["券号"],
                "券有无": 验["券有无"],
                "证明指纹": 验["证明指纹"],
                "指纹算法": 验["指纹算法"],
                "指纹对拍": 验["指纹对拍"],
                "覆盖徽": 验["覆盖徽"],
                "组杀覆盖空": 验["组杀覆盖空"],
            }
        )
    return {
        "口径": 口径名,
        "证明表": 证明表,
        "证明表清单": 现存证明表(c),
        "行": 行,
    }


def 涂证(c: sqlite3.Connection, 组号: str) -> dict:
    """涂证：只清 组杀证明 这一处覆盖凭证，不动 组杀令 的宣称、也不改进程树。

    涂后再核应：证明缺、覆盖比回落、已杀灯灭（即便成员已全退）；存活数照实报，不假零。
    再对同组宣称：整拒（已有杀令）。
    """
    令 = c.execute("SELECT 令号 FROM 组杀令 WHERE 组号=?", (组号,)).fetchone()
    if 令 is None:
        raise 组杀异常(f"组 {组号} 无杀令，无可涂证明")
    c.execute("BEGIN IMMEDIATE")
    try:
        删 = c.execute("DELETE FROM 组杀证明 WHERE 令号=?", (令["令号"],)).rowcount
        c.execute("COMMIT")
    except BaseException:
        c.execute("ROLLBACK")
        raise
    验 = 组杀验(c, 组号)
    验["涂证"] = True
    验["涂掉行数"] = 删
    return 验


def 组已锁(c: sqlite3.Connection, 组号: str) -> bool:
    """该组是否已有杀令（杀令窗口生效，新成员一律顶回）。"""
    return (
        c.execute("SELECT 1 FROM 组杀令 WHERE 组号=?", ((组号 or "").strip(),)).fetchone()
        is not None
    )


def 入组(c: sqlite3.Connection, 进程号: str, 组号: str) -> dict:
    """正常入组口：杀令（无论已杀还是已投递）仍生效，新成员一律顶回。"""
    组号 = (组号 or "").strip()
    if not 组号:
        raise 组杀异常("组号为空")
    令 = c.execute("SELECT 令号 FROM 组杀令 WHERE 组号=?", (组号,)).fetchone()
    if 令 is not None:
        raise 组杀异常(f"组 {组号} 杀令（{令['令号']}）已生效，拒入组（顶回）")
    行 = c.execute("SELECT 态 FROM 进程树 WHERE 进程号=?", (进程号,)).fetchone()
    if 行 is None:
        raise 组杀异常(f"进程 {进程号} 不在树")
    if 行["态"] != "运行":
        raise 组杀异常(f"进程 {进程号} 态={行['态']}，不可入组")
    c.execute("UPDATE 进程树 SET 组号=?, 更新时=? WHERE 进程号=?", (组号, _现在(), 进程号))
    c.commit()
    return {"ok": True, "进程号": 进程号, "组号": 组号}


def 杀中入组演示(c: sqlite3.Connection, 组号: str, 进程号: str) -> dict:
    """强制在杀令窗口内把进程挂进已杀组（模拟交错），用于验证覆盖分母锁快照。

    这不是正常入组口（正常口由 入组 顶回）；此口只演示：新成员即使挂进组，也不得算进
    已覆盖分母、不得把已杀灯点亮成假象。
    """
    令 = c.execute("SELECT 令号 FROM 组杀令 WHERE 组号=?", (组号,)).fetchone()
    if 令 is None:
        raise 组杀异常(f"组 {组号} 无杀令，非杀令窗口")
    行 = c.execute("SELECT 态 FROM 进程树 WHERE 进程号=?", (进程号,)).fetchone()
    if 行 is None:
        raise 组杀异常(f"进程 {进程号} 不在树")
    if 行["态"] != "运行":
        raise 组杀异常(f"进程 {进程号} 态={行['态']}，不可入组演示")
    c.execute(
        "UPDATE 进程树 SET 组号=?, 更新时=? WHERE 进程号=?", (组号, _现在(), 进程号)
    )
    c.commit()
    验 = 组杀验(c, 组号)
    return 验 | {
        "ok": True,
        "组号": 组号,
        "进程号": 进程号,
        "入覆盖分母": 进程号 in 验["覆盖分母"],
        "计入已覆盖": 进程号 in 验["覆盖分母"] and 进程号 not in 验["无证成员"],
        "覆盖比": 验["覆盖比"],
        "存活数": 验["存活数"],
        "已杀灯": 验["已杀灯"],
        "核对位": 验["核对位"],
        "说明": "杀中入组挂进组号但不入覆盖分母，不算已覆盖",
    }


def 退出账波次(c: sqlite3.Connection, 组号: str, 波次: str = "组杀后") -> list[dict]:
    """退出账波次筛选：只作辅助视图，不充当覆盖证明。"""
    令 = c.execute("SELECT * FROM 组杀令 WHERE 组号=?", (组号,)).fetchone()
    if 令 is None:
        return []
    比较 = ">=" if 波次 == "组杀后" else "<"
    成员 = {x for x in (令["覆盖分母"] or "").split(",") if x}
    rows = c.execute(
        f"SELECT * FROM 退出账 WHERE 退出时 {比较} ? ORDER BY 退出时 DESC, 进程号",
        (令["杀令时"],),
    ).fetchall()
    return [dict(r) for r in rows if r["进程号"] in 成员]

