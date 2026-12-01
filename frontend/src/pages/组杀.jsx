import React, { useEffect, useState } from "react";
import { 取, 递 } from "../api.js";
import Table from "../Table.jsx";

const 空验 = null;

export default function 组杀() {
  const [页, set页] = useState(null);
  const [组号, set组号] = useState("A");
  const [验, set验] = useState(空验);
  const [证明, set证明] = useState([]);
  const [波次, set波次] = useState("组杀后");
  const [退出波, set退出波] = useState([]);
  const [再杀券号, set再杀券号] = useState("");
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const 刷新页 = () => 取("/进程组/总览").then(set页).catch((e) => setErr(String(e.message || e)));
  const 刷新验 = (g = 组号) =>
    取(`/进程组/验?组号=${encodeURIComponent(g)}`)
      .then(set验)
      .catch((e) => setErr(String(e.message || e)));
  const 刷新证明 = (g = 组号) =>
    取(`/进程组/证明?组号=${encodeURIComponent(g)}`)
      .then(set证明)
      .catch((e) => setErr(String(e.message || e)));
  const 刷新波 = (g = 组号, w = 波次) =>
    取(`/进程组/退出账波次?组号=${encodeURIComponent(g)}&波次=${encodeURIComponent(w)}`)
      .then(set退出波)
      .catch((e) => setErr(String(e.message || e)));
  const 全刷 = async (g = 组号, w = 波次) => {
    await 刷新页();
    await 刷新验(g);
    await 刷新证明(g);
    await 刷新波(g, w);
  };

  useEffect(() => {
    全刷();
  }, []);

  const 动 = (fn, 成功) => async () => {
    setErr("");
    setMsg("");
    try {
      const r = await fn();
      setMsg(成功 ? 成功(r) : "");
      await 全刷();
    } catch (e) {
      setErr(String(e.message || e));
      await 全刷();
    }
  };

  const 建组 = 动(async () => 递("/演示/建组", { 组号, 成员数: 3, 预退出: 1 }), (r) =>
    `建组 ${r.组号}：成员 ${r.组员.join("/")}，预退出 ${r.预退出.join("/") || "无"}，邻组 ${r.邻组}`
  );
  const 杀组 = 动(async () => 递("/进程组/杀", { 组号, 信号名: "SIGKILL" }), (r) =>
    `组杀宣称 ${r.组号}：覆盖比 ${r.覆盖比}，存活 ${r.存活数}，灯 ${r.已杀灯 ? "亮" : "灭"}，核对位 ${r.核对位}`
  );
  const 落地 = 动(async () => 递("/演示/组落地退出", { 组号 }), (r) =>
    `落地退出，存活 ${r.验.存活数}，灯 ${r.验.已杀灯 ? "亮" : "灭"}`
  );
  const 涂证 = 动(async () => 递("/进程组/涂证", { 组号 }), (r) =>
    `涂证 ${r.涂掉行数} 行：覆盖比 ${r.覆盖比}，存活 ${r.存活数}，灯 ${r.已杀灯 ? "亮" : "灭"}，核对位 ${r.核对位}`
  );
  const 入组 = 动(async () => 递("/进程组/入组", { 进程号: `${组号}99`, 组号 }), (r) =>
    `入组 ${r.进程号} → ${r.组号}`
  );
  const 杀中入 = 动(async () => {
    await 递("/进程树", { 进程号: "N99", 名: "闯入者", 父进程号: "1" }).catch(() => {});
    return 递("/演示/杀中入组", { 组号, 进程号: "N99" });
  }, (r) => `杀中入组 N99：入覆盖分母=${r.入覆盖分母}，计入已覆盖=${r.计入已覆盖}，存活 ${r.存活数}，灯 ${r.已杀灯 ? "亮" : "灭"}`);
  const 再杀 = 动(async () => 递("/进程组/再杀", { 组号, 券号: 再杀券号 }), (r) =>
    `再杀闸：${r.裁定}；放行=${r.放行 ? "是" : "否"}，存活 ${r.存活数}（进程树现算），覆盖徽 ${r.覆盖徽 ? "绿" : "灭"}，指纹 ${r.证明指纹 || "∅"}`
  );
  const 补员 = 动(async () => {
    await 递("/进程树", { 进程号: `${组号}98`, 名: "补员", 父进程号: "1" }).catch(() => {});
    return 递("/进程组/补成员", { 组号, 进程号: `${组号}98` });
  }, (r) => `补成员（${r.回包类型}）：旧券 ${r.旧券号 || "∅"} → ${r.旧券处置}，券有无=${r.券有无}`);
  const 揭券 = 动(async () => 递("/演示/揭券", { 组号 }), (r) =>
    `揭券：旧券 ${r.旧券号} 已${r.处置}（只动作废，不碰进程树与证明）`
  );

  return (
    <div>
      <h1 className="题">组杀</h1>
      <p className="述">
        组杀宣称同票物化成员退出/投递证明集（唯一覆盖凭证）。覆盖分母锁杀令瞬间名册；
        覆盖比与存活数分列现算；涂证后再核灯灭且整拒。
      </p>
      {err && <pre className="码">{err}</pre>}
      {msg && <pre className="码">{msg}</pre>}
      <div className="行">
        <input value={组号} onChange={(e) => set组号(e.target.value)} placeholder="组号" />
        <button className="次" onClick={建组}>装一组</button>
        <button className="主钮" onClick={杀组}>组杀 SIGKILL</button>
        <button className="次" onClick={落地}>落地退出</button>
        <button className="次" onClick={涂证}>涂证</button>
        <button className="次" onClick={入组}>正常入组</button>
        <button className="次" onClick={杀中入}>杀中入组 N99</button>
        <button className="主钮" onClick={再杀}>再杀闸</button>
        <button className="次" onClick={补员}>补成员（废券）</button>
        <button className="次" onClick={揭券}>揭券（造假覆盖）</button>
        <input value={再杀券号} onChange={(e) => set再杀券号(e.target.value)} placeholder="呈验券号（可空）" />
        <button className="次" onClick={() => 全刷()}>刷新</button>
      </div>

      <h2 className="节题">组杀页 · 令摘要 / 覆盖比 / 存活分列</h2>
      <Table
        columns={[
          { key: "组号", title: "组号" },
          { key: "令摘要", title: "令摘要" },
          { key: "覆盖比", title: "覆盖比" },
          { key: "存活数", title: "存活数", className: (r) => (r.存活数 === 0 ? "通" : "僵") },
          { key: "证明行数", title: "证明行数" },
          { key: "证明齐", title: "证明齐", render: (r) => (r.证明齐 ? "是" : "缺"), className: (r) => (r.证明齐 ? "通" : "拒") },
          { key: "对拍", title: "对拍", render: (r) => (r.对拍 ? "符" : "不符"), className: (r) => (r.对拍 ? "通" : "拒") },
          {
            key: "已杀灯",
            title: "已杀灯",
            render: (r) => (r.已杀灯 ? "亮" : "灭"),
            className: (r) => (r.已杀灯 ? "通" : "拒"),
          },
          { key: "核对位", title: "核对位" },
          {
            key: "券有无",
            title: "组杀覆盖空/券",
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
        rows={页?.行 || []}
        empty="尚未组杀"
      />
      <p className="述">
        脚注：证明指纹算法名「杀证八」——成员退出码集合排序后 sha256 取前八位，原料只认退出码、禁用存活数代替；
        券号前缀「杀覆」，与扇出覆盖券「扇覆」分家。覆盖徽与证明指纹分格展示，禁止拼串冒充已覆盖。
      </p>

      {验 && (
        <>
          <h2 className="节题">按组号核证 · 覆盖比 / 存活数 / 证明有无 / 核对位</h2>
          <div className="格">
            <div className="格项"><b>{验.覆盖比}</b><span>覆盖比（分子=有效证明）</span></div>
            <div className="格项"><b>{验.存活数}</b><span>存活数（进程树现算）</span></div>
            <div className="格项"><b>{验.证明齐 ? "齐" : "缺"}</b><span>证明有无 / 齐</span></div>
            <div className="格项"><b>{验.对拍 ? "符" : "不符"}</b><span>覆盖比 ↔ 存活对拍</span></div>
            <div className="格项"><b>{验.已杀灯 ? "亮" : "灭"}</b><span>已杀灯（与存活同向）</span></div>
            <div className="格项"><b>{验.核对位}</b><span>核对位</span></div>
            <div className="格项"><b>{验.券有无 ? 验.券号 : "覆盖空"}</b><span>组杀覆盖券（前缀 杀覆）</span></div>
            <div className="格项"><b>{验.证明指纹 || "∅"}</b><span>证明指纹 · 杀证八（退出码集合排序哈希前八位）</span></div>
            <div className="格项"><b>{验.覆盖徽 ? "绿" : "灭"}</b><span>覆盖徽（只认真券对拍）</span></div>
            <div className="格项"><b>{验.存活快照 ?? "∅"}</b><span>覆盖瞬间存活快照</span></div>
          </div>
          <pre className="码">{验.对拍说明}
{`覆盖分母（锁杀令瞬间名册）：${(验.覆盖分母 || []).join(", ") || "∅"}
快照内存活：${(验.快照内存活 || []).join(", ") || "∅"}
快照外组员（杀中入组，不入分母）：${(验.快照外组员 || []).join(", ") || "∅"}
无证成员：${(验.无证成员 || []).join(", ") || "∅"}
证明路径：${(验.证明路径 || []).join("  ") || "∅"}`}</pre>
        </>
      )}

      <h2 className="节题">成员退出证明集（唯一覆盖物化）</h2>
      <Table
        columns={[
          { key: "成员进程号", title: "成员进程号" },
          { key: "证明种类", title: "证明种类" },
          { key: "证明键", title: "证明键" },
          { key: "证明路径", title: "证明路径" },
          { key: "落证时", title: "落证时" },
        ]}
        rows={证明}
        empty="无证明（未杀或已涂证）"
      />

      <h2 className="节题">退出账波次（辅助视图，不充当唯一覆盖证明）</h2>
      <div className="行">
        <button
          className={波次 === "组杀后" ? "主钮" : "次"}
          onClick={() => {
            set波次("组杀后");
            刷新波(组号, "组杀后");
          }}
        >
          组杀后
        </button>
        <button
          className={波次 === "组杀前" ? "主钮" : "次"}
          onClick={() => {
            set波次("组杀前");
            刷新波(组号, "组杀前");
          }}
        >
          组杀前
        </button>
      </div>
      <Table
        columns={[
          { key: "账号", title: "账号" },
          { key: "进程号", title: "进程号" },
          { key: "退出码", title: "退出码" },
          { key: "退出时", title: "退出时" },
          { key: "说明", title: "说明", render: (r) => r.说明 || "—" },
        ]}
        rows={退出波}
        empty="本波次无退出"
      />
    </div>
  );
}
