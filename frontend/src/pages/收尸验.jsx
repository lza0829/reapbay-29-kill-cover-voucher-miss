import React, { useEffect, useState } from "react";
import { 取 } from "../api.js";
import Table from "../Table.jsx";

export default function 收尸验() {
  const [v, setV] = useState(null);
  const [组, set组] = useState([]);
  const [组号, set组号] = useState("A");
  const [组验, set组验] = useState(null);
  const [err, setErr] = useState("");
  const reload = () => {
    setErr("");
    取("/收尸验").then(setV).catch((e) => setErr(String(e.message || e)));
    取("/进程组/总览")
      .then((r) => set组(r.行 || []))
      .catch((e) => setErr(String(e.message || e)));
    取(`/进程组/验?组号=${encodeURIComponent(组号)}`)
      .then(set组验)
      .catch((e) => setErr(String(e.message || e)));
  };
  useEffect(() => {
    reload();
  }, []);
  const 摘要 = v
    ? [
        { 项: "valid", 值: String(v.valid) },
        { 项: "口径", 值: v.口径 },
        { 项: "僵尸数", 值: v.僵尸数 },
        { 项: "待收数", 值: v.待收数 },
      ]
    : [];
  const 幽灵 = (v?.幽灵僵尸无队 || []).map((x) => ({ 进程号: x }));
  const 多队 = (v?.队列无对应僵尸 || []).map((x) => ({ 进程号: x }));
  return (
    <div>
      <h1 className="题">收尸验</h1>
      <p className="述">
        核对僵尸态与收割队列同票：幽灵僵尸无队 / 队列无对应僵尸 → valid=false。下方并入组杀核证：
        覆盖比与存活数对拍，证明缺则灯灭。
      </p>
      {err && <pre className="码">{err}</pre>}
      <div className="行">
        <button className="次" onClick={reload}>
          刷新
        </button>
      </div>
      <h2 className="节题">校验摘要</h2>
      <Table
        columns={[
          { key: "项", title: "项" },
          {
            key: "值",
            title: "值",
            className: (r) => (r.项 === "valid" ? (r.值 === "true" ? "通" : "拒") : ""),
          },
        ]}
        rows={摘要}
        empty="尚未校验"
      />
      <h2 className="节题">幽灵僵尸无队</h2>
      <Table columns={[{ key: "进程号", title: "进程号" }]} rows={幽灵} empty="无" />
      <h2 className="节题">队列无对应僵尸</h2>
      <Table columns={[{ key: "进程号", title: "进程号" }]} rows={多队} empty="无" />

      <h2 className="节题">组杀核证 · 覆盖比与存活对拍</h2>
      <div className="行">
        <input value={组号} onChange={(e) => set组号(e.target.value)} placeholder="组号" />
        <button className="次" onClick={reload}>
          按组号核
        </button>
      </div>
      <Table
        columns={[
          { key: "组号", title: "组号" },
          { key: "令摘要", title: "令摘要" },
          { key: "覆盖比", title: "覆盖比" },
          { key: "存活数", title: "存活数" },
          { key: "证明齐", title: "证明齐", render: (r) => (r.证明齐 ? "是" : "缺") },
          { key: "对拍", title: "对拍", render: (r) => (r.对拍 ? "符" : "不符") },
          {
            key: "已杀灯",
            title: "已杀灯",
            render: (r) => (r.已杀灯 ? "亮" : "灭"),
            className: (r) => (r.已杀灯 ? "通" : "拒"),
          },
          { key: "核对位", title: "核对位" },
          {
            key: "券有无",
            title: "组杀覆盖券",
            render: (r) => (r.券有无 ? `券·${r.券号}` : "覆盖空"),
            className: (r) => (r.券有无 ? "通" : "拒"),
          },
          { key: "证明指纹", title: "证明指纹（杀证八）", render: (r) => r.证明指纹 || "∅" },
          {
            key: "覆盖徽",
            title: "覆盖徽",
            render: (r) => (r.覆盖徽 ? "绿" : "灭"),
            className: (r) => (r.覆盖徽 ? "通" : "拒"),
          },
        ]}
        rows={组}
        empty="尚未组杀"
      />
      {组验 && 组验.记录 && (
        <pre className="码">{`组 ${组验.组号}：覆盖比 ${组验.覆盖比}，存活 ${组验.存活数}，证明齐 ${组验.证明齐}，对拍 ${组验.对拍 ? "符" : "不符"}，灯 ${组验.已杀灯 ? "亮" : "灭"}，核对位 ${组验.核对位}
${组验.对拍说明}`}</pre>
      )}
    </div>
  );
}
