import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ["数据目录"] = tempfile.mkdtemp(prefix="reapbay-pg-test-")

from app import seed
from app.db import 连接
from app.modules import 进程信号收尸, 进程组杀令

册目录 = Path(__file__).resolve().parent / "fixtures-组杀"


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
        成员 = [f"{组号}{i:02d}" for i in range(1, 成员数 + 1)]
        for pid in 成员[-预退出:] if 预退出 else []:
            进程信号收尸.标记退出(c, pid, 0)
        return 成员


class T正例(基):
    def test_正例册全跑(self):
        for 组 in ("证明集册/正例.json",):
            册 = 读册(组)
            for 用例 in 册["用例"]:
                with self.subTest(用例=用例["名"]):
                    进程信号收尸.演示复位(self.连())
                    self._跑(用例)

    def _跑(self, 用例):
        c = self.连()
        try:
            self.建组(c, 用例["组号"], **用例["建组"])
            r = 进程组杀令.杀组(c, 用例["组号"], 用例["杀"]["信号名"])
            self.assertTrue(r["ok"])
            for k, v in 用例["预期_杀后"].items():
                self.assertEqual(r[k], v, f"杀后 {k}")
            self.assertEqual(r["存活数"], len(r["快照内存活"]))
            落地 = 用例.get("落地后")
            if 落地:
                for pid in 用例["预期_杀后"]["覆盖分母"]:
                    if c.execute("SELECT 态 FROM 进程树 WHERE 进程号=?", (pid,)).fetchone()["态"] == "运行":
                        进程信号收尸.标记退出(c, pid, 0)
                验 = 进程组杀令.组杀验(c, 用例["组号"])
                for k, v in 落地.items():
                    self.assertEqual(验[k], v, f"落地后 {k}")
        finally:
            c.close()

    def test_杀中入组册全跑(self):
        册 = 读册("证明集册/杀中入组.json")
        for 用例 in 册["用例"]:
            with self.subTest(用例=用例["名"]):
                c = self.连()
                进程信号收尸.演示复位(c)
                try:
                    self.建组(c, 用例["组号"], **用例["建组"])
                    进程组杀令.杀组(c, 用例["组号"], 用例["杀"]["信号名"])
                    if 用例.get("落地退出"):
                        for pid in 用例["预期"]["覆盖分母"]:
                            if c.execute("SELECT 态 FROM 进程树 WHERE 进程号=?", (pid,)).fetchone()["态"] == "运行":
                                进程信号收尸.标记退出(c, pid, 0)
                    进程信号收尸.登记进程(c, "N99", "闯入者", "1")
                    r = 进程组杀令.杀中入组演示(c, 用例["组号"], 用例["杀中入组"]["进程号"])
                    for k, v in 用例["预期"].items():
                        self.assertEqual(r.get(k), v, f"杀中入组 {k}")
                finally:
                    c.close()


class T负例(基):
    def test_涂证册(self):
        册 = 读册("覆盖哈希册/负例_涂证.json")
        for 用例 in 册["用例"]:
            c = self.连()
            try:
                self.建组(c, 用例["组号"], **用例["建组"])
                进程组杀令.杀组(c, 用例["组号"], 用例["杀"]["信号名"])
                for pid in c.execute(
                    "SELECT 进程号 FROM 进程树 WHERE 组号=? AND 态='运行'", (用例["组号"],)
                ).fetchall():
                    进程信号收尸.标记退出(c, pid["进程号"], 0)
                before = 进程组杀令.组杀验(c, 用例["组号"])
                self.assertTrue(before["已杀灯"], "涂证前应灯亮")
                涂 = 进程组杀令.涂证(c, 用例["组号"])
                for k, v in 用例["预期_涂后"].items():
                    self.assertEqual(涂[k], v, f"涂后 {k}")
                
                self.assertEqual(涂["存活数"], 0)
                self.assertFalse(涂["已杀灯"])
                
                self.assertEqual(len(进程组杀令.现存证明表(c)), 1)
                self.assertEqual(进程组杀令.组杀证明(c, 用例["组号"]), [])
                
                with self.assertRaises(进程组杀令.组杀异常) as cm:
                    进程组杀令.杀组(c, 用例["组号"], "SIGKILL")
                self.assertIn("不重复宣称", str(cm.exception))
                
                self.assertEqual(
                    c.execute(
                        "SELECT COUNT(*) n FROM 进程树 WHERE 组号=? AND 态='运行'",
                        (用例["组号"],),
                    ).fetchone()["n"],
                    0,
                )
            finally:
                c.close()

    def test_空组与邻组册(self):
        册 = 读册("覆盖哈希册/负例_空组与邻组.json")
        for 用例 in 册["用例"]:
            with self.subTest(用例=用例["名"]):
                c = self.连()
                进程信号收尸.演示复位(c)
                try:
                    if 用例.get("建组"):
                        self.建组(c, 用例["组号"], **用例["建组"])
                    if 用例["名"] == "空组误杀对照须失败":
                        with self.assertRaises(进程组杀令.组杀异常) as cm:
                            进程组杀令.杀组(c, 用例["组号"])
                        self.assertIn("空组", str(cm.exception))
                        self.assertEqual(
                            c.execute("SELECT COUNT(*) n FROM 组杀令").fetchone()["n"], 0
                        )
                    elif 用例["名"] == "邻组杀令禁借":
                        
                        self.建组(c, "B", 2, 0)
                        进程组杀令.杀组(c, "B")
                        with self.assertRaises(进程组杀令.组杀异常) as cm:
                            进程组杀令.杀组(c, 用例["组号"], "SIGKILL", 借令号="x")
                        self.assertIn("禁借", str(cm.exception))
                        
                        r = 进程组杀令.杀组(c, 用例["组号"])
                        self.assertTrue(r["ok"])
                    elif 用例.get("交错") == "删成员":
                        杀前 = c.execute(
                            "SELECT COUNT(*) n FROM 进程树 WHERE 组号='A' AND 态='运行'"
                        ).fetchone()["n"]

                        def 钩子(cc):
                            cc.execute("UPDATE 进程树 SET 组号='' WHERE 进程号='A02'")

                        with self.assertRaises(进程组杀令.组杀异常) as cm:
                            进程组杀令.杀组(c, "A", "SIGKILL", 提交钩子=钩子)
                        self.assertIn("名册变更", str(cm.exception))
                        
                        self.assertEqual(
                            c.execute("SELECT COUNT(*) n FROM 组杀令").fetchone()["n"], 0
                        )
                        self.assertEqual(
                            c.execute("SELECT COUNT(*) n FROM 组杀证明").fetchone()["n"], 0
                        )
                        self.assertEqual(
                            c.execute(
                                "SELECT COUNT(*) n FROM 进程树 WHERE 组号='A' AND 态='运行'"
                            ).fetchone()["n"],
                            杀前,
                        )
                    elif 用例.get("故障") == "半截":
                        信号前 = c.execute("SELECT COUNT(*) n FROM 信号廊").fetchone()["n"]
                        with self.assertRaises(进程组杀令.组杀异常) as cm:
                            进程组杀令.杀组(c, "A", "SIGKILL", 故障="半截")
                        self.assertIn("宣称未提交", str(cm.exception))
                        self.assertEqual(
                            c.execute("SELECT COUNT(*) n FROM 组杀证明").fetchone()["n"], 0
                        )
                        self.assertEqual(
                            c.execute("SELECT COUNT(*) n FROM 组杀令").fetchone()["n"], 0
                        )
                        
                        self.assertEqual(
                            c.execute("SELECT COUNT(*) n FROM 信号廊").fetchone()["n"], 信号前
                        )
                        self.assertEqual(
                            c.execute(
                                "SELECT COUNT(*) n FROM 进程树 WHERE 组号='A' AND 态='运行'"
                            ).fetchone()["n"],
                            3,
                        )
                finally:
                    c.close()


class T错码(基):
    def test_错码册(self):
        册 = 读册("覆盖哈希册/负例_错码有幸存.json")
        for 用例 in 册["用例"]:
            c = self.连()
            进程信号收尸.演示复位(c)
            try:
                self.建组(c, 用例["组号"], **用例["建组"])
                r = 进程组杀令.杀组(c, 用例["组号"], 用例["杀"]["信号名"])
                for k, v in 用例["预期"].items():
                    if k == "状态":
                        self.assertEqual(r["记录"]["组杀令"]["状态"], v)
                    else:
                        self.assertEqual(r[k], v, f"错码 {k}")
            finally:
                c.close()


class T口径(基):
    def test_组杀页覆盖比与存活分列(self):
        c = self.连()
        try:
            self.建组(c, "A", 3, 1)
            进程组杀令.杀组(c, "A")
            页 = 进程组杀令.组杀页(c)
            self.assertEqual(页["证明表"], "组杀证明")
            self.assertEqual(页["证明表清单"], ["组杀证明"])
            self.assertEqual(len(页["行"]), 1)
            行 = 页["行"][0]
            self.assertIn("覆盖比", 行)
            self.assertIn("存活数", 行)
            self.assertEqual(行["覆盖比"], "3/3")
            self.assertEqual(行["存活数"], 2)
            self.assertIn("令摘要", 行)
        finally:
            c.close()

    def test_空桩已摘除且无组杀资格(self):
        c = self.连()
        try:
            self.assertFalse(进程组杀令.启用 is False)
            n = c.execute("SELECT COUNT(*) n FROM 空桩 WHERE 名='进程组杀令'").fetchone()["n"]
            self.assertEqual(n, 0)
        finally:
            c.close()

    def test_入组顶回(self):
        c = self.连()
        try:
            self.建组(c, "A", 2, 0)
            进程组杀令.杀组(c, "A")
            with self.assertRaises(进程组杀令.组杀异常):
                进程组杀令.入组(c, "A01", "A")
            self.assertTrue(进程组杀令.组已锁(c, "A"))
        finally:
            c.close()

    def test_退出账波次只是辅助_不充当唯一证明(self):
        c = self.连()
        try:
            self.建组(c, "A", 3, 1)
            进程组杀令.杀组(c, "A")
            
            for pid in ("A01", "A02"):
                进程信号收尸.标记退出(c, pid, 0)
            后 = 进程组杀令.退出账波次(c, "A", "组杀后")
            self.assertEqual(sorted(x["进程号"] for x in 后), ["A01", "A02", "A03"])
            self.assertTrue(进程组杀令.组杀验(c, "A")["已杀灯"])
            进程组杀令.涂证(c, "A")
            验 = 进程组杀令.组杀验(c, "A")
            
            self.assertEqual(sorted(x["进程号"] for x in 进程组杀令.退出账波次(c, "A", "组杀后")), ["A01", "A02", "A03"])
            self.assertFalse(验["证明齐"])
            self.assertFalse(验["已杀灯"])
        finally:
            c.close()

    def test_证明乱序插入仍按成员号排序比同构(self):
        c = self.连()
        try:
            self.建组(c, "A", 3, 0)
            r = 进程组杀令.杀组(c, "A")
            令号 = r["记录"]["组杀令"]["令号"]
            
            rows = c.execute(
                "SELECT 证明号 FROM 组杀证明 WHERE 令号=? ORDER BY 成员进程号 DESC", (令号,)
            ).fetchall()
            for i, x in enumerate(rows):
                c.execute("UPDATE 组杀证明 SET 证明号=? WHERE 证明号=?", (f"ZZ-{i:03d}", x["证明号"]))
            c.commit()
            验 = 进程组杀令.组杀验(c, "A")
            self.assertTrue(验["证明齐"])
            self.assertTrue(验["对拍"])
        finally:
            c.close()

    def test_覆盖证据只一处物化_无覆盖比与哈希列(self):
        c = self.连()
        try:
            self.建组(c, "A", 2, 0)
            进程组杀令.杀组(c, "A")
            self.assertEqual(进程组杀令.现存证明表(c), ["组杀证明"])
            cols = {r["name"] for r in c.execute("PRAGMA table_info(组杀令)").fetchall()}
            self.assertNotIn("覆盖比", cols)
            self.assertNotIn("名册哈希", cols)
        finally:
            c.close()

    def test_证明路径为令号左右兄弟摘要(self):
        c = self.连()
        try:
            self.建组(c, "A", 2, 0)
            r = 进程组杀令.杀组(c, "A")
            令号 = r["记录"]["组杀令"]["令号"]
            self.assertTrue(all(p == f"…‹{令号}›…" for p in r["证明路径"]))
        finally:
            c.close()


if __name__ == "__main__":
    unittest.main()
