import json
import os
import tempfile
import threading
import unittest
from pathlib import Path

os.environ["数据目录"] = tempfile.mkdtemp(prefix="reapbay-voucher-test-")

from app import seed
from app.db import 连接
from app.modules import 进程信号收尸, 进程组杀令, 组杀覆盖券

册目录 = Path(__file__).resolve().parent / "fixtures-组杀" / "覆盖券册"


def 读册(名: str) -> dict:
    return json.loads((册目录 / 名).read_text(encoding="utf-8"))


class 基(unittest.TestCase):
    def setUp(self):
        seed.初始化库()
        c = 连接()
        进程信号收尸.演示复位(c)
        c.close()

    def tearDown(self):
        c = 连接()
        进程信号收尸.演示复位(c)
        c.close()

    def 连(self):
        return 连接()

    def 建组(self, c, 组号, 成员数=3, 预退出=0):
        for i in range(1, 成员数 + 1):
            pid = f"{组号}{i:02d}"
            进程信号收尸.登记进程(c, pid, f"{组号}{i}", "1")
            进程组杀令.入组(c, pid, 组号)
        for pid in [f"{组号}{i:02d}" for i in range(成员数 - 预退出 + 1, 成员数 + 1)] if 预退出 else []:
            进程信号收尸.标记退出(c, pid, 0)
        return [f"{组号}{i:02d}" for i in range(1, 成员数 + 1)]

    def 全退(self, c, 组号, 码=0):
        for r in c.execute(
            "SELECT 进程号 FROM 进程树 WHERE 组号=? AND 态='运行'", (组号,)
        ).fetchall():
            进程信号收尸.标记退出(c, r["进程号"], 码)

    def 成真覆盖(self, c, 组号="A", 成员数=3, 预退出=1):
        self.建组(c, 组号, 成员数, 预退出)
        进程组杀令.杀组(c, 组号)
        self.全退(c, 组号)
        return 进程组杀令.组杀验(c, 组号)


class T真覆盖同票(基):
    def test_真覆册_同票落券再杀可核(self):
        册 = 读册("真覆_组杀覆盖同票.json")
        self.assertEqual(册["后缀"], "真覆")
        for 用例 in 册["用例"]:
            with self.subTest(用例=用例["名"]):
                c = self.连()
                try:
                    进程信号收尸.演示复位(c)
                    self.建组(c, 用例["组号"], **用例["建组"])
                    杀后 = 进程组杀令.杀组(c, 用例["组号"], 用例["杀"]["信号名"])
                    # 杀令只投递：有幸存时券必须空，不能预先落券。
                    self.assertFalse(杀后["券有无"], "未真正覆盖不得落券")
                    for 落地 in 用例.get("落地", []):
                        进程信号收尸.标记退出(c, 落地["进程号"], 落地["退出码"])
                    for pid in 用例.get("落地退出", []):
                        进程信号收尸.标记退出(c, pid, 0)
                    验 = 进程组杀令.组杀验(c, 用例["组号"])
                    期 = 用例["预期"]
                    self.assertEqual(验["券有无"], 期["券有无"])
                    self.assertEqual(验["覆盖徽"], 期["覆盖徽"])
                    self.assertTrue(验["券号"].startswith(期["券前缀"] + "-"))
                    self.assertEqual(验["指纹算法"], 期["指纹算法"])
                    self.assertEqual(len(验["证明指纹"]), 期["指纹长度"])
                    self.assertEqual(验["存活数"], 期["覆盖时存活"])
                    self.assertEqual(验["存活快照"], 期["存活快照"])
                    # 指纹原料=退出码集合排序，禁用存活数代替。
                    券 = 组杀覆盖券.取有效券(c, 用例["组号"])
                    self.assertEqual(json.loads(券["退出码集"]), 期["退出码集"])
                    self.assertEqual(
                        组杀覆盖券.杀证八(期["退出码集"]), 券["证明指纹"]
                    )
                    # 再杀同票可核，存活数照实（0），不假降。
                    闸 = 组杀覆盖券.再杀闸(c, 用例["组号"], 验["券号"])
                    self.assertEqual(闸["放行"], 期["再杀放行"])
                    self.assertEqual(闸["存活数"], 期["再杀存活"])
                    self.assertEqual(闸["覆盖徽"], 期["再杀覆盖徽"])
                    self.assertEqual(闸["组键"], 用例["组号"])
                    self.assertEqual(闸["证明指纹"], 券["证明指纹"])
                finally:
                    c.close()

    def test_覆盖瞬间存活快照写入真覆夹具(self):
        c = self.连()
        try:
            验 = self.成真覆盖(c, "A", 3, 1)
            券 = 组杀覆盖券.取有效券(c, "A")
            # 杀令瞬间 2 名运行成员靠投递覆盖 → 快照=2；覆盖刚成时存活=0。
            self.assertEqual(券["存活快照"], 2)
            self.assertEqual(券["覆盖时存活"], 0)
            self.assertEqual(验["存活数"], 0)
        finally:
            c.close()

    def test_指纹原料禁存活数_异码可分辨(self):
        c = self.连()
        try:
            self.建组(c, "C", 2, 0)
            进程组杀令.杀组(c, "C")
            进程信号收尸.标记退出(c, "C01", 7)
            进程信号收尸.标记退出(c, "C02", 15)
            券 = 组杀覆盖券.取有效券(c, "C")
            self.assertEqual(组杀覆盖券.杀证八([7, 15]), 券["证明指纹"])
            self.assertNotEqual(
                组杀覆盖券.杀证八([7, 15]), 组杀覆盖券.杀证八([0, 0])
            )
            # 排序后再哈希：集合乱序同指纹。
            self.assertEqual(
                组杀覆盖券.杀证八([15, 7]), 组杀覆盖券.杀证八([7, 15])
            )
        finally:
            c.close()

    def test_券号前缀分家_不与扇出混用(self):
        c = self.连()
        try:
            验 = self.成真覆盖(c, "A")
            self.assertTrue(验["券号"].startswith(组杀覆盖券.组杀券前缀))
            self.assertNotIn(组杀覆盖券.扇出券前缀, 验["券号"])
            self.assertEqual(组杀覆盖券.组杀券前缀, "杀覆")
            self.assertEqual(组杀覆盖券.扇出券前缀, "扇覆")
        finally:
            c.close()


class T假覆盖缺口(基):
    def test_假覆册_揭券再杀只看存活与覆盖徽(self):
        册 = 读册("假覆_假覆盖缺口.json")
        self.assertEqual(册["后缀"], "假覆")
        for 用例 in 册["用例"]:
            with self.subTest(用例=用例["名"]):
                c = self.连()
                try:
                    进程信号收尸.演示复位(c)
                    self.建组(c, 用例["组号"], **用例["建组"])
                    进程组杀令.杀组(c, 用例["组号"])
                    self.全退(c, 用例["组号"])
                    真券 = 进程组杀令.组杀验(c, 用例["组号"])["券号"]
                    self.assertTrue(真券)

                    if 用例["缺口"] == "揭券":
                        组杀覆盖券.揭券(c, 用例["组号"])
                        闸 = 组杀覆盖券.再杀闸(c, 用例["组号"])
                        self.assertFalse(闸["券有无"])
                    elif 用例["缺口"] == "补成员":
                        进程信号收尸.登记进程(
                            c, 用例["补员"]["进程号"], "补员", "1"
                        )
                        回 = 组杀覆盖券.补成员(
                            c, 用例["补员"]["进程号"], 用例["组号"]
                        )
                        # 回包类型锁死、旧券号固定带回。
                        self.assertEqual(回["回包类型"], 用例["回包类型"])
                        self.assertEqual(回["旧券号"], 真券)
                        self.assertEqual(回["旧券处置"], "整拒作废")
                        闸 = 组杀覆盖券.再杀闸(c, 用例["组号"], 真券)
                        self.assertTrue(闸["旧券"])
                    elif 用例["缺口"] == "邻组券":
                        nb = 用例["邻组"]["组号"]
                        # 邻组独立建组（与 A 名册不重叠）。
                        for i in range(1, 用例["邻组"]["成员数"] + 1):
                            pid = f"{nb}{i:02d}"
                            进程信号收尸.登记进程(c, pid, f"{nb}{i}", "1")
                            进程组杀令.入组(c, pid, nb)
                        进程组杀令.杀组(c, nb)
                        self.全退(c, nb)
                        邻券 = 进程组杀令.组杀验(c, nb)["券号"]
                        闸 = 组杀覆盖券.再杀闸(c, 用例["组号"], 邻券)
                        self.assertTrue(闸["邻组券"])
                        self.assertTrue(闸["券有无"])  # 本组 A 券仍在，只是呈验的是邻券
                    elif 用例["缺口"] == "腰斩载荷":
                        c.execute(
                            "UPDATE 组杀覆盖券表 SET 载荷=? WHERE 券号=?",
                            ("{断", 真券),
                        )
                        c.commit()
                        闸 = 组杀覆盖券.再杀闸(c, 用例["组号"], 真券)
                        self.assertTrue(闸["腰斩"])
                        self.assertEqual(闸["存活快照"], 用例["预期"]["存活快照"])

                    期 = 用例["预期"]
                    self.assertEqual(闸["放行"], 期["再杀放行"])
                    self.assertEqual(闸["覆盖徽"], 期["覆盖徽"])
                    if "券有无" in 期:
                        self.assertEqual(闸["券有无"], 期["券有无"])
                    # 存活数照实，绝不假降：与进程树真值逐一对拍。
                    真存活 = c.execute(
                        "SELECT COUNT(*) n FROM 进程树 WHERE 组号=? AND 态='运行'",
                        (用例["组号"],),
                    ).fetchone()["n"]
                    self.assertEqual(闸["存活数"], 真存活)
                    self.assertEqual(闸["存活数"], 期["存活数"])
                    if "裁定含" in 期:
                        self.assertIn(期["裁定含"], 闸["裁定"])
                finally:
                    c.close()

    def test_揭券不动进程树与证明_单轨不破(self):
        c = self.连()
        try:
            self.成真覆盖(c, "A")
            证明前 = c.execute("SELECT COUNT(*) n FROM 组杀证明").fetchone()["n"]
            运行前 = c.execute(
                "SELECT COUNT(*) n FROM 进程树 WHERE 态='运行'"
            ).fetchone()["n"]
            组杀覆盖券.揭券(c, "A")
            self.assertEqual(
                c.execute("SELECT COUNT(*) n FROM 组杀证明").fetchone()["n"], 证明前
            )
            self.assertEqual(
                c.execute("SELECT COUNT(*) n FROM 进程树 WHERE 态='运行'").fetchone()["n"],
                运行前,
            )
            # 券表只剩作废行，无有效券；组杀令宣称仍在。
            self.assertIsNone(组杀覆盖券.取有效券(c, "A"))
            self.assertEqual(
                c.execute(
                    "SELECT 状态 FROM 组杀覆盖券表 WHERE 组键='A'"
                ).fetchone()["状态"],
                "作废",
            )
        finally:
            c.close()

    def test_再杀与补成员入口分键(self):
        c = self.连()
        try:
            self.成真覆盖(c, "A")
            # 正常入组口对已杀组仍顶回，不走补成员券逻辑。
            with self.assertRaises(进程组杀令.组杀异常):
                进程组杀令.入组(c, "A01", "A")
        finally:
            c.close()

    def test_补员后再覆盖发新券_旧券永作废(self):
        c = self.连()
        try:
            旧券 = self.成真覆盖(c, "A", 3, 1)["券号"]
            进程信号收尸.登记进程(c, "A99", "补员", "1")
            组杀覆盖券.补成员(c, "A99", "A")
            self.assertFalse(组杀覆盖券.再杀闸(c, "A", 旧券)["放行"])
            # 新成员真实退出 → 覆盖再成 → 同票发新券。
            进程信号收尸.标记退出(c, "A99", 0)
            新验 = 进程组杀令.组杀验(c, "A")
            self.assertTrue(新验["券号"].startswith("杀覆-"))
            self.assertNotEqual(新验["券号"], 旧券)
            self.assertTrue(新验["覆盖徽"])
            self.assertTrue(组杀覆盖券.再杀闸(c, "A", 新验["券号"])["放行"])
            # 旧券号永远整拒，旧行留作废痕。
            self.assertFalse(组杀覆盖券.再杀闸(c, "A", 旧券)["放行"])
            self.assertEqual(
                c.execute(
                    "SELECT 状态 FROM 组杀覆盖券表 WHERE 券号=?", (旧券,)
                ).fetchone()["状态"],
                "作废",
            )
            # 覆盖分母仍锁杀令瞬间名册，补员不入分母。
            self.assertNotIn("A99", 新验["覆盖分母"])
        finally:
            c.close()

    def test_杀中入组不算已覆盖_券分母不含闯入者(self):
        c = self.连()
        try:
            self.建组(c, "A", 3, 1)
            进程组杀令.杀组(c, "A")
            self.全退(c, "A")  # 原名册全覆盖、落券
            券 = 组杀覆盖券.取有效券(c, "A")
            self.assertIsNotNone(券)
            进程信号收尸.登记进程(c, "N99", "闯入者", "1")
            r = 进程组杀令.杀中入组演示(c, "A", "N99")
            # 闯入者不入分母、不算已覆盖；存活数照实=1，覆盖徽不亮。
            self.assertNotIn("N99", r["覆盖分母"])
            self.assertEqual(r["存活数"], 1)
            self.assertFalse(r["已杀灯"])
            验 = 进程组杀令.组杀验(c, "A")
            self.assertFalse(验["覆盖徽"])
            self.assertIn("N99", 验["快照外组员"])
        finally:
            c.close()


class T错码与空集(基):
    def test_错码册_组杀覆盖空(self):
        册 = 读册("假覆_错码组杀覆盖空.json")
        for 用例 in 册["用例"]:
            with self.subTest(用例=用例["名"]):
                if "口径直测" in 用例:
                    self.assertEqual(
                        组杀覆盖券.杀证八(用例["输入退出码集"]),
                        用例["预期指纹"],
                    )
                    continue
                c = self.连()
                try:
                    self.建组(c, 用例["组号"], **用例["建组"])
                    r = 进程组杀令.杀组(c, 用例["组号"], 用例["杀"]["信号名"])
                    期 = 用例["预期"]
                    self.assertEqual(r["券有无"], 期["券有无"])
                    self.assertEqual(r["组杀覆盖空"], 期["组杀覆盖空"])
                    self.assertEqual(r["覆盖徽"], 期["覆盖徽"])
                    self.assertEqual(r["证明指纹"], 期["证明指纹"])
                    self.assertEqual(r["存活数"], 期["存活数"])
                    self.assertEqual(r["核对位"], 期["核对位"])
                    # 覆盖空与核对位元同屏。
                    self.assertIn("组杀覆盖空", r)
                    self.assertIn("核对位", r)
                    # 有杀令但无券：再杀闸失败闭返回，不抛异常也不放行。
                    闸 = 组杀覆盖券.再杀闸(c, 用例["组号"])
                    self.assertFalse(闸["放行"])
                    self.assertFalse(闸["覆盖徽"])
                    self.assertFalse(闸["券有无"])
                finally:
                    c.close()

    def test_空集合不得冒充已覆盖(self):
        c = self.连()
        try:
            # 无杀令、无退出码 → 同票落券必须拒绝。
            self.assertIsNone(组杀覆盖券.同票落券(c, "幽灵组"))
            self.assertEqual(组杀覆盖券.杀证八([]), "")
        finally:
            c.close()


class T对撞截断与互杀(基):
    def test_双线程再杀对撞_串行单券(self):
        册 = 读册("真覆_对撞截断.json")
        用例 = next(x for x in 册["用例"] if "双线程" in x["名"])
        c = self.连()
        try:
            self.建组(c, 用例["组号"], **用例["建组"])
            进程组杀令.杀组(c, 用例["组号"])
            self.全退(c, 用例["组号"])
            真券 = 进程组杀令.组杀验(c, 用例["组号"])["券号"]
            结果, 障 = [], threading.Barrier(用例["线程数"])

            def 闸():
                cc = self.连()
                障.wait()
                try:
                    结果.append(组杀覆盖券.再杀闸(cc, 用例["组号"], 真券))
                finally:
                    cc.close()

            ts = [threading.Thread(target=闸) for _ in range(用例["线程数"])]
            [t.start() for t in ts]
            [t.join() for t in ts]
            self.assertTrue(all(r["放行"] for r in 结果))
            self.assertTrue(all(r["券号"] == 真券 for r in 结果))
            n = c.execute(
                "SELECT COUNT(*) n FROM 组杀覆盖券表 WHERE 组键=? AND 状态='有效'",
                (用例["组号"],),
            ).fetchone()["n"]
            self.assertEqual(n, 用例["预期"]["有效券条数"])
        finally:
            c.close()

    def test_券已写未提交掐断_回滚回覆盖前(self):
        c = self.连()
        try:
            self.建组(c, "D", 2, 0)
            进程组杀令.杀组(c, "D")
            进程信号收尸.标记退出(c, "D01", 0)
            # 模拟最后退出同票落券后、COMMIT 前掐断。
            c.execute("BEGIN IMMEDIATE")
            c.execute("UPDATE 进程树 SET 态='僵尸' WHERE 进程号='D02'")
            c.execute(
                "INSERT INTO 退出账(账号,进程号,退出码,退出时) VALUES('EX-roll','D02',0,'t')"
            )
            券 = 组杀覆盖券.同票落券(c, "D")
            self.assertIsNotNone(券)
            c.execute("ROLLBACK")
            self.assertIsNone(组杀覆盖券.取有效券(c, "D"))
            self.assertEqual(
                c.execute(
                    "SELECT COUNT(*) n FROM 进程树 WHERE 组号='D' AND 态='运行'"
                ).fetchone()["n"],
                1,  # 拉起回覆盖前水位
            )
            self.assertIsNone(
                c.execute("SELECT 1 FROM 退出账 WHERE 进程号='D02'").fetchone()
            )
        finally:
            c.close()

    def test_甲乙互杀再杀_被杀填方存活停覆盖前(self):
        c = self.连()
        try:
            self.成真覆盖(c, "甲", 2, 0)
            self.成真覆盖(c, "乙", 2, 0)
            甲券 = 进程组杀令.组杀验(c, "甲")["券号"]
            乙券 = 进程组杀令.组杀验(c, "乙")["券号"]
            # 乙券贴甲：邻组券整拒，甲存活数停在覆盖后（0），不被牵动。
            闸 = 组杀覆盖券.再杀闸(c, "甲", 乙券)
            self.assertTrue(闸["邻组券"])
            self.assertFalse(闸["放行"])
            self.assertEqual(闸["存活数"], 0)
            # 甲本券再杀仍可核。
            self.assertTrue(组杀覆盖券.再杀闸(c, "甲", 甲券)["放行"])
        finally:
            c.close()


class T核证与组页(基):
    def test_核证交回五元_组页存活列跟位元同值(self):
        c = self.连()
        try:
            验 = self.成真覆盖(c, "A")
            for k in ("组号", "证明指纹", "券有无", "覆盖徽", "核对位"):
                self.assertIn(k, 验)
            self.assertEqual(验["组号"], "A")
            页 = 进程组杀令.组杀页(c)
            行 = next(x for x in 页["行"] if x["组号"] == "A")
            # 存活列与核证位元同值。
            self.assertEqual(行["存活数"], 验["存活数"])
            # 券号/指纹/覆盖徽分格，不拼串。
            self.assertEqual(行["券号"], 验["券号"])
            self.assertEqual(行["证明指纹"], 验["证明指纹"])
            self.assertEqual(行["覆盖徽"], 验["覆盖徽"])
            self.assertNotEqual(行["券号"], 行["证明指纹"])
        finally:
            c.close()

    def test_涂证后券徽如实回落_无券不假绿(self):
        c = self.连()
        try:
            self.成真覆盖(c, "A")
            进程组杀令.涂证(c, "A")
            验 = 进程组杀令.组杀验(c, "A")
            # 涂证清证明：覆盖徽不得残绿（指纹对拍仍在，但证明齐=False）。
            self.assertFalse(验["覆盖徽"])
            self.assertFalse(验["已杀灯"])
            闸 = 组杀覆盖券.再杀闸(c, "A")
            self.assertFalse(闸["放行"])
            self.assertFalse(闸["覆盖徽"])
        finally:
            c.close()

    def test_查现场_覆盖空与券有无同向(self):
        c = self.连()
        try:
            self.建组(c, "E", 2, 0)
            进程组杀令.杀组(c, "E", "SIGSTOP")  # 错码：覆盖空
            self.成真覆盖(c, "A", 2, 0)
            场 = 组杀覆盖券.查现场(c)
            览 = {x["组键"]: x for x in 场["组览"]}
            self.assertTrue(览["A"]["券有无"] and not 览["A"]["组杀覆盖空"])
            self.assertTrue(览["A"]["覆盖徽"])
            self.assertFalse(览["E"]["券有无"] and 览["E"]["组杀覆盖空"] is False)
            self.assertTrue(览["E"]["组杀覆盖空"])
            self.assertFalse(览["E"]["覆盖徽"])
        finally:
            c.close()


if __name__ == "__main__":
    unittest.main()
