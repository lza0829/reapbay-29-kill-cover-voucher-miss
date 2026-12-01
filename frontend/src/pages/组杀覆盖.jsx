import React, { useEffect, useState } from "react";
import { 取 } from "../api.js";
import Table from "../Table.jsx";

export default function 页组杀覆盖() {
  const [rows, setRows] = useState(null);
  const [err, setErr] = useState("");
  const reload = () => {
    setErr("");
    取("/核证/组杀覆盖").then(setRows).catch((e) => setErr(String(e.message || e)));
  };
  useEffect(() => { reload(); }, []);

  const 组览列 = [
    { key: "组键", title: "组键" },
    {
      key: "券有无",
      title: "券有无 / 组杀覆盖空",
      render: (r) => (r.券有无 ? `有·${r.券号}` : "组杀覆盖空"),
      className: (r) => (r.券有无 ? "通" : "拒"),
    },
    { key: "证明指纹", title: "证明指纹（杀证八）", render: (r) => r.证明指纹 || "∅" },
    {
      key: "覆盖徽",
      title: "覆盖徽",
      render: (r) => (r.覆盖徽 ? "绿" : "灭"),
      className: (r) => (r.覆盖徽 ? "通" : "拒"),
    },
    // 存活列只回显后端现算值，禁止前端减一充数。
    { key: "存活数", title: "存活数（进程树现算）", className: (r) => (r.存活数 === 0 ? "通" : "僵") },
    { key: "核对位", title: "核对位" },
  ];
  const 券列 = [
    { key: "组键", title: "组键" },
    { key: "券号", title: "券号（杀覆）" },
    { key: "状态", title: "状态" },
    { key: "证明指纹", title: "证明指纹" },
    { key: "算法名", title: "算法名" },
    { key: "存活快照", title: "存活快照" },
    { key: "覆盖时存活", title: "覆盖时存活" },
    { key: "作废原因", title: "作废原因", render: (r) => r.作废原因 || "—" },
  ];

  return (
    <div>
      <h1 className="题">组杀覆盖核证 · 券真相单轨</h1>
      <p className="述">
        覆盖成功同票落券（券号前缀「杀覆」，与扇出「扇覆」分家）；再杀核证必须捞到本组有效券，
        无券/旧券/邻组券/腰斩券失败闭、不假覆盖、存活不假降。证明指纹算法「杀证八」：
        成员退出码集合排序后 sha256 前八位，禁用存活数代替。
      </p>
      {err && <pre className="码">{err}</pre>}
      <button className="次" onClick={reload}>刷新</button>

      <h2 className="节题">每组券核证 · 覆盖空与券有无同向 · 存活列跟核证位元同值</h2>
      <Table columns={组览列} rows={rows?.组览 || []} empty="尚无杀令组" />

      <h2 className="节题">组杀覆盖券流水（含作废行，单一真相轨）</h2>
      <Table columns={券列} rows={rows?.证明 || []} empty="无券" />

      <pre className="码">{rows ? JSON.stringify({
        单轨: rows.单轨,
        券前缀: rows.券前缀,
        扇出券前缀: rows.扇出券前缀,
        指纹算法: rows.指纹算法,
        闸口: rows.闸口,
      }, null, 2) : "（空）"}</pre>
    </div>
  );
}
