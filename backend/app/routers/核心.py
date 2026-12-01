import json
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.db import 连接, 预置目录
from app.modules import 进程信号收尸, 进程组杀令
from app.seed import 现在

api = APIRouter()


def 行(r):
    return dict(r) if r is not None else None


@api.get("/健康")
def 健康():
    return {"ok": True, "服务": "收尸湾"}


@api.get("/总览")
def 总览():
    c = 连接()
    try:
        return 进程信号收尸.总览(c)
    finally:
        c.close()


@api.get("/空桩")
def 空桩列表():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 空桩 ORDER BY 名").fetchall()]
    c.close()
    return rows


@api.get("/进程树")
def 列进程():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 进程树 ORDER BY 入树时, 进程号").fetchall()]
    c.close()
    return rows


class 进程入(BaseModel):
    进程号: str
    名: str
    父进程号: str = "1"
    组号: str = ""


@api.post("/进程树")
def 写进程(body: 进程入):
    c = 连接()
    try:
        if body.组号 and 进程组杀令.组已锁(c, body.组号):
            raise 进程组杀令.组杀异常(
                f"组 {body.组号} 杀令已生效，拒入组（顶回），未登记进程"
            )
        out = 进程信号收尸.登记进程(c, body.进程号, body.名, body.父进程号)
        if body.组号:
            进程组杀令.入组(c, body.进程号, body.组号)
        return out
    except 进程信号收尸.收尸异常 as e:
        raise HTTPException(409, str(e)) from e
    except 进程组杀令.组杀异常 as e:
        raise HTTPException(409, str(e)) from e
    finally:
        c.close()


@api.get("/信号廊")
def 列信号():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 信号廊 ORDER BY 投递时 DESC").fetchall()]
    c.close()
    return rows


class 信号入(BaseModel):
    目标进程号: str
    信号名: str = "SIGTERM"


@api.post("/信号廊/投递")
def 投递(body: 信号入):
    c = 连接()
    try:
        return 进程信号收尸.投递信号(c, body.目标进程号, body.信号名)
    except 进程信号收尸.收尸异常 as e:
        raise HTTPException(409, str(e)) from e
    finally:
        c.close()


class 掩码入(BaseModel):
    进程号: str
    信号掩码: str = ""


@api.post("/进程树/掩码")
def 设掩码(body: 掩码入):
    c = 连接()
    p = c.execute("SELECT 1 FROM 进程树 WHERE 进程号=?", (body.进程号,)).fetchone()
    if not p:
        c.close()
        raise HTTPException(404, "进程不存在")
    c.execute(
        "UPDATE 进程树 SET 信号掩码=?, 更新时=? WHERE 进程号=?",
        (body.信号掩码, 现在(), body.进程号),
    )
    c.commit()
    c.close()
    return {"ok": True, "进程号": body.进程号, "信号掩码": body.信号掩码}


@api.get("/退出账")
def 列退出():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 退出账 ORDER BY 退出时 DESC").fetchall()]
    c.close()
    return rows


class 退出入(BaseModel):
    进程号: str
    退出码: int = 0


@api.post("/退出账/标记")
def 标记退出(body: 退出入):
    c = 连接()
    try:
        return 进程信号收尸.标记退出(c, body.进程号, body.退出码)
    except 进程信号收尸.收尸异常 as e:
        raise HTTPException(409, str(e)) from e
    finally:
        c.close()


@api.get("/收尸账")
def 列收尸():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 收尸账 ORDER BY 收割时 DESC").fetchall()]
    c.close()
    return rows


@api.get("/收割队列")
def 列队列():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 收割队列 ORDER BY 编号").fetchall()]
    c.close()
    return rows


class 收割入(BaseModel):
    僵尸进程号: str
    收割方: str | None = None


@api.post("/收尸账/收割")
def 收割(body: 收割入):
    c = 连接()
    try:
        return 进程信号收尸.收割僵尸(c, body.僵尸进程号, body.收割方)
    except 进程信号收尸.收尸异常 as e:
        raise HTTPException(409, str(e)) from e
    finally:
        c.close()


@api.get("/收尸验")
def 收尸验(进程号: str | None = None):
    c = 连接()
    try:
        return 进程信号收尸.校验收尸(c, 进程号)
    finally:
        c.close()


@api.post("/演示/复位")
def 演示复位():
    c = 连接()
    try:
        return 进程信号收尸.演示复位(c)
    finally:
        c.close()


@api.post("/演示/父子退出")
def 演示父子():
    c = 连接()
    try:
        进程信号收尸.演示复位(c)
        进程信号收尸.登记进程(c, "100", "父演示", "1")
        进程信号收尸.登记进程(c, "101", "子演示", "100")
        进程信号收尸.投递信号(c, "100", "SIGTERM")
        ex = 进程信号收尸.标记退出(c, "100", 15)
        child = 行(c.execute("SELECT * FROM 进程树 WHERE 进程号='101'").fetchone())
        return {"退出": ex, "子进程": child, "校验": 进程信号收尸.校验收尸(c)}
    except 进程信号收尸.收尸异常 as e:
        raise HTTPException(409, str(e)) from e
    finally:
        c.close()


@api.post("/演示/收割")
def 演示收割():
    c = 连接()
    try:
        z = c.execute("SELECT 进程号 FROM 进程树 WHERE 态='僵尸' ORDER BY 进程号 LIMIT 1").fetchone()
        if not z:
            进程信号收尸.演示复位(c)
            进程信号收尸.登记进程(c, "200", "待收演示", "1")
            进程信号收尸.标记退出(c, "200", 0)
            zpid = "200"
        else:
            zpid = z["进程号"]
        return 进程信号收尸.收割僵尸(c, zpid)
    except 进程信号收尸.收尸异常 as e:
        raise HTTPException(409, str(e)) from e
    finally:
        c.close()



class 组杀入(BaseModel):
    组号: str
    信号名: str = "SIGKILL"
    借令号: str | None = None
    邻组号: str | None = None

    model_config = {"extra": "forbid"}


@api.get("/进程组/总览")
def 进程组总览():
    c = 连接()
    try:
        return 进程组杀令.组杀页(c)
    finally:
        c.close()


@api.post("/进程组/杀")
def 进程组杀(body: 组杀入):
    c = 连接()
    try:
        if body.借令号:
            raise 进程组杀令.组杀异常("组杀令只认本组号，禁借邻组杀令")
        if body.邻组号 and body.邻组号 != body.组号:
            raise 进程组杀令.组杀异常("组杀令只认本组号，禁借邻组杀令")
        return 进程组杀令.杀组(c, body.组号, body.信号名)
    except 进程组杀令.组杀异常 as e:
        raise HTTPException(409, str(e)) from e
    finally:
        c.close()


@api.get("/进程组/验")
def 进程组验(组号: str):
    c = 连接()
    try:
        return 进程组杀令.组杀验(c, 组号)
    finally:
        c.close()


@api.get("/进程组/证明")
def 进程组证明(组号: str):
    c = 连接()
    try:
        return 进程组杀令.组杀证明(c, 组号)
    finally:
        c.close()


class 涂证入(BaseModel):
    组号: str


@api.post("/进程组/涂证")
def 进程组涂证(body: 涂证入):
    c = 连接()
    try:
        return 进程组杀令.涂证(c, body.组号)
    except 进程组杀令.组杀异常 as e:
        raise HTTPException(409, str(e)) from e
    finally:
        c.close()


class 入组入(BaseModel):
    进程号: str
    组号: str


@api.post("/进程组/入组")
def 进程组入组(body: 入组入):
    c = 连接()
    try:
        return 进程组杀令.入组(c, body.进程号, body.组号)
    except 进程组杀令.组杀异常 as e:
        raise HTTPException(409, str(e)) from e
    finally:
        c.close()


class 再杀入(BaseModel):
    组号: str
    券号: str = ""

    model_config = {"extra": "forbid"}


class 补成员入(BaseModel):
    组号: str
    进程号: str

    model_config = {"extra": "forbid"}


@api.post("/进程组/再杀")
def 进程组再杀(body: 再杀入):
    """覆盖成功之后的再杀闸：再杀核证必须捞到本组组杀覆盖券，无券失败闭、不假覆盖。"""
    from app.modules import 组杀覆盖券

    c = 连接()
    try:
        return 组杀覆盖券.再杀闸(c, body.组号, body.券号)
    except 组杀覆盖券.券异常 as e:
        raise HTTPException(409, str(e)) from e
    finally:
        c.close()


@api.post("/进程组/补成员")
def 进程组补成员(body: 补成员入):
    """补成员写口（与再杀入口分键）：先废本组有效券，旧券号回包固定整拒作废。"""
    from app.modules import 组杀覆盖券

    c = 连接()
    try:
        return 组杀覆盖券.补成员(c, body.进程号, body.组号)
    except 组杀覆盖券.券异常 as e:
        raise HTTPException(409, str(e)) from e
    finally:
        c.close()


class 揭券入(BaseModel):
    组号: str

    model_config = {"extra": "forbid"}


@api.post("/演示/揭券")
def 演示揭券(body: 揭券入):
    """演示口：揭掉本组有效券制造假覆盖现场（只动作废，不碰进程树/组杀证明）。"""
    from app.modules import 组杀覆盖券

    c = 连接()
    try:
        return 组杀覆盖券.揭券(c, body.组号)
    except 组杀覆盖券.券异常 as e:
        raise HTTPException(409, str(e)) from e
    finally:
        c.close()


@api.get("/进程组/退出账波次")
def 进程组波次(组号: str, 波次: str = "组杀后"):
    c = 连接()
    try:
        return 进程组杀令.退出账波次(c, 组号, 波次)
    finally:
        c.close()


class 建组入(BaseModel):
    组号: str = "A"
    成员数: int = 3
    预退出: int = 1


@api.post("/演示/建组")
def 演示建组(body: 建组入):
    """装两组：目标组（含 1 个杀前已退出的成员）+ 邻组，供组杀页对拍。"""
    c = 连接()
    try:
        组号 = body.组号.strip() or "A"
        if 进程组杀令.组已锁(c, 组号):
            raise 进程组杀令.组杀异常(f"组 {组号} 已有杀令，先复位")
        已有 = c.execute(
            "SELECT COUNT(*) n FROM 进程树 WHERE 组号=?", (组号,)
        ).fetchone()["n"]
        if 已有:
            raise 进程组杀令.组杀异常(f"组 {组号} 已有成员，先复位")
        组员 = []
        for i in range(1, max(body.成员数, 1) + 1):
            pid = f"{组号}{i:02d}"
            进程信号收尸.登记进程(c, pid, f"{组号}组员{i}", "1")
            进程组杀令.入组(c, pid, 组号)
            组员.append(pid)
        邻号 = "B" if 组号 != "B" else "C"
        if not c.execute("SELECT 1 FROM 进程树 WHERE 组号=?", (邻号,)).fetchone():
            for i in (1, 2):
                pid = f"{邻号}{i:02d}"
                if c.execute("SELECT 1 FROM 进程树 WHERE 进程号=?", (pid,)).fetchone():
                    continue
                进程信号收尸.登记进程(c, pid, f"{邻号}组员{i}", "1")
                进程组杀令.入组(c, pid, 邻号)
        预退 = 组员[-max(body.预退出, 0):] if body.预退出 > 0 else []
        for pid in 预退:
            进程信号收尸.标记退出(c, pid, 0)
        return {
            "ok": True,
            "组号": 组号,
            "组员": 组员,
            "预退出": 预退,
            "邻组": 邻号,
        }
    except 进程信号收尸.收尸异常 as e:
        raise HTTPException(409, str(e)) from e
    except 进程组杀令.组杀异常 as e:
        raise HTTPException(409, str(e)) from e
    finally:
        c.close()


class 落地入(BaseModel):
    组号: str


@api.post("/演示/组落地退出")
def 演示组落地退出(body: 落地入):
    """模拟组杀后成员真正死掉：按真实退出路径逐一落退出账（不伪造证明）。"""
    c = 连接()
    try:
        组号 = body.组号
        rows = c.execute(
            "SELECT 进程号 FROM 进程树 WHERE 组号=? AND 态='运行' ORDER BY 进程号", (组号,)
        ).fetchall()
        out = []
        for r in rows:
            out.append(进程信号收尸.标记退出(c, r["进程号"], 0))
        return {"ok": True, "落地": out, "验": 进程组杀令.组杀验(c, 组号)}
    except 进程信号收尸.收尸异常 as e:
        raise HTTPException(409, str(e)) from e
    finally:
        c.close()


class 杀中入组入(BaseModel):
    组号: str
    进程号: str


@api.post("/演示/杀中入组")
def 演示杀中入组(body: 杀中入组入):
    c = 连接()
    try:
        return 进程组杀令.杀中入组演示(c, body.组号, body.进程号)
    except 进程组杀令.组杀异常 as e:
        raise HTTPException(409, str(e)) from e
    finally:
        c.close()

from app.modules import 组杀覆盖券 as _bf_mod_29


@api.get("/核证/组杀覆盖")
def 取核证_29(键: str | None = None):
    conn = 连接()
    try:
        return _bf_mod_29.查现场(conn, 键)
    finally:
        conn.close()


@api.post("/核证/组杀覆盖/巡检")
def 巡检核证_29(payload: dict | None = None):
    return _bf_mod_29.巡检包(payload or {})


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

