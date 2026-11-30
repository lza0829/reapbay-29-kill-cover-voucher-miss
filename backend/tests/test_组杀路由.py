import os
import tempfile
import unittest

os.environ.setdefault("数据目录", tempfile.mkdtemp(prefix="reapbay-route-test-"))

try:
    from fastapi import HTTPException
    from app.routers import 核心
    from app import seed
    from app.db import 连接
    from app.modules import 进程信号收尸

    有fastapi = True
except Exception:  
    有fastapi = False


@unittest.skipUnless(有fastapi, "需要 fastapi 环境")
class T路由(unittest.TestCase):
    def setUp(self):
        seed.初始化库()
        c = 连接()
        进程信号收尸.演示复位(c)
        c.close()

    def test_借令号经接口可达且整拒(self):
        for 体 in (
            核心.组杀入(组号="A", 借令号="PG-x"),
            核心.组杀入(组号="A", 邻组号="B"),
        ):
            with self.assertRaises(HTTPException) as cm:
                核心.进程组杀(体)
            self.assertEqual(cm.exception.status_code, 409)
            self.assertIn("禁借", cm.exception.detail)

    def test_未知字段拒收(self):
        with self.assertRaises(Exception):
            核心.组杀入(组号="A", 乱塞="x")

    def test_建组与组杀经接口(self):
        核心.演示复位()
        r = 核心.演示建组(核心.建组入(组号="A", 成员数=3, 预退出=1))
        self.assertEqual(r["组员"], ["A01", "A02", "A03"])
        验 = 核心.进程组杀(核心.组杀入(组号="A"))
        self.assertEqual(验["覆盖比"], "3/3")
        self.assertEqual(验["存活数"], 2)
        self.assertFalse(验["已杀灯"])
        with self.assertRaises(HTTPException):
            核心.进程组入组(核心.入组入(进程号="N1", 组号="A"))


if __name__ == "__main__":
    unittest.main()
