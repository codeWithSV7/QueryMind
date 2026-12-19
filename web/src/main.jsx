import React, { useEffect, useState, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  AudioLines,
  Workflow,
  LayoutDashboard,
  History,
  Bookmark,
  ChevronDown,
  ChevronRight,
  Database,
  Table2,
  Mic,
  ArrowUp,
  ChartColumn,
  ChartSpline,
  ChartPie,
  Code2,
  Copy,
  Check,
  Download,
  PanelLeft,
  Plus,
  X,
  Clock3,
  ShieldCheck,
  Pencil,
  Trash2,
  FileUp,
  Search,
  LogOut,
  UserRound,
  LoaderCircle,
  Square,
  ArrowRight,
  BookOpen,
  Sparkles,
  Ellipsis,
  Layers3,
  ChartNoAxesCombined,
  CornerDownRight,
  SquareTerminal,
} from "lucide-react";
import "@fontsource-variable/dm-sans";
import "./style.css";
const qs = [
  "Monthly revenue in 2026",
  "Top 5 products by revenue",
  "Best customers",
  "Average salary by department",
];
const tabs = [
  ["Explore", LayoutDashboard],
  ["History", History],
  ["Saved", Bookmark],
  ["Schema", Workflow],
];
const visuals = [
  ["table", Table2],
  ["bar", ChartColumn],
  ["line", ChartSpline],
  ["pie", ChartPie],
];
async function api(path, method = "GET", data) {
  const file = data instanceof FormData;
  const response = await fetch("/api/" + path, {
    method,
    headers: {
      "X-QueryMind": "1",
      ...(file ? {} : { "Content-Type": "application/json" }),
    },
    body: file ? data : JSON.stringify(data),
  });
  let value;
  try {
    value = await response.json();
  } catch {
    throw Error("Could not reach QueryMind. Check the local server.");
  }
  if (!response.ok)
    throw Error(
      typeof value.detail === "string"
        ? value.detail
        : value.detail?.[0]?.msg || "Check your request.",
    );
  return value;
}
function Plot({ run, type, x, y }) {
  const ref = useRef(null);
  useEffect(() => {
    let live = true,
      cleanup = () => {};
    import("plotly.js-basic-dist-min").then(({ default: P }) => {
      if (!live) return;
      const labels = run.rows.map((r) => String(r[x] ?? "—")),
        v = run.rows.map((r) => r[y]);
      const trace =
        type === "pie"
          ? {
              type,
              labels,
              values: v,
              hole: 0.55,
              sort: false,
              marker: {
                colors: [
                  "#6654e8",
                  "#62cabb",
                  "#f6ad59",
                  "#e47e93",
                  "#5494ea",
                  "#9876da",
                  "#65ad7c",
                ],
              },
              textinfo: "percent",
            }
          : {
              type: type === "bar" ? "bar" : "scatter",
              x: labels,
              y: v,
              mode: "lines+markers",
              fill: type === "line" ? "tozeroy" : "none",
              fillcolor: "rgba(106,89,231,.08)",
              marker: {
                size: 8,
                color: "#7056e6",
                line: { color: "white", width: type === "line" ? 2 : 0 },
              },
              line: { shape: "linear", width: 3, color: "#6e55dc" },
              hovertemplate: "%{x} · %{y:,.2f}<extra></extra>",
            };
      const node = ref.current;
      P.newPlot(
        node,
        [trace],
        {
          height: 290,
          bargap: 0.4,
          margin: { t: 14, l: type === "pie" ? 15 : 64, r: 25, b: 50 },
          font: {
            family: "DM Sans Variable, sans-serif",
            color: "#686e85",
            size: 12,
          },
          paper_bgcolor: "transparent",
          plot_bgcolor: "transparent",
          xaxis: {
            type: "category",
            automargin: true,
            showgrid: false,
            tickangle: labels.length > 10 ? -25 : 0,
          },
          yaxis: {
            gridcolor: "#ebebf3",
            zerolinecolor: "#e8e7f1",
            rangemode: "tozero",
            automargin: true,
          },
          showlegend: type === "pie",
          legend: { orientation: "h" },
        },
        {
          displayModeBar: false,
          responsive: true,
          staticPlot: false,
          scrollZoom: false,
        },
      );
      const obs = new ResizeObserver(() => {
        if (live) P.Plots.resize(node).catch(() => {});
      });
      obs.observe(node.parentElement);
      cleanup = () => {
        obs.disconnect();
        P.purge(node);
      };
    });
    return () => {
      live = false;
      cleanup();
    };
  }, [run, type, x, y]);
  return (
    <div
      ref={ref}
      className="plot"
      role="img"
      aria-label={
        type + " chart of " + run.columns[y] + " by " + run.columns[x]
      }
    />
  );
}
function exportCSV(r) {
  const safe = (v) => {
    let s = String(v ?? "");
    if (typeof v === "string" && /^\s*[=+@-]/.test(s)) s = "'" + s;
    return '"' + s.replaceAll('"', '""') + '"';
  };
  const url = URL.createObjectURL(
    new Blob(
      [
        [r.columns, ...r.rows]
          .map((row) => row.map(safe).join(","))
          .join("\r\n"),
      ],
      { type: "text/csv;charset=utf-8" },
    ),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = "querymind-" + r.id + ".csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 800);
}
function Result({ run: r, onSave, onEdit, onFollow }) {
  const [tab, setTab] = useState("Results"),
    [type, visual] = useState(r.chart),
    [x, xset] = useState(r.x),
    [y, yset] = useState(r.y),
    [copied, copy] = useState(false);
  const numeric = r.columns
    .map((_, i) => i)
    .filter(
      (i) =>
        r.rows.some((row) => typeof row[i] === "number") &&
        r.rows.every((row) => row[i] == null || typeof row[i] === "number"),
    );
  const canPlot =
    r.columns.length > 1 && numeric.length > 0 && r.rows.length > 0;
  const plotType = canPlot && numeric.includes(y) && x !== y ? type : "table";
  const currency = (field) =>
    /revenue|salary|payroll|price|average_order/.test(field) &&
    r.source === "demo";
  const display = (v, i) =>
    v == null
      ? "NULL"
      : typeof v === "number"
        ? (currency(r.columns[i]) ? "₹" : "") +
          v.toLocaleString("en-IN", { maximumFractionDigits: 3 })
        : String(v);
  return (
    <section className="result card">
      <div className="result-head">
        <div className="min-w-0">
          <h2>{r.question}</h2>
          <div className="stats">
            <span className="success">
              <Check /> {r.rows.length} rows{r.truncated ? " · limited" : ""}
            </span>
            <span>
              <Clock3 />
              {r.ms} ms
            </span>
            <span>
              {r.engine}
              {r.repaired ? " · corrected" : ""}
            </span>
          </div>
        </div>
        <div className="actions">
          <button
            className={r.starred ? "saved" : ""}
            title={r.starred ? "Unsave" : "Save query"}
            aria-label="Save query"
            onClick={onSave}
          >
            <Bookmark fill={r.starred ? "currentColor" : "none"} />
          </button>
          <button onClick={() => exportCSV(r)} title="Download CSV">
            <Download />
            <span className="hidden sm:inline">CSV</span>
          </button>
        </div>
      </div>
      <div className="tabrow">
        <div className="tabs">
          {[
            ["Results", ChartNoAxesCombined],
            ["SQL", Code2],
            ["Explain", BookOpen],
            ["Plan", Workflow],
          ].map(([t, I]) => (
            <button
              key={t}
              className={tab === t ? "chosen" : ""}
              onClick={() => setTab(t)}
            >
              <I />
              {t}
            </button>
          ))}
        </div>
        {tab === "Results" && (
          <div className="switch">
            {visuals.map(([v, I]) => (
              <button
                key={v}
                title={v === "table" ? "Table" : v + " chart"}
                disabled={
                  v !== "table" &&
                  (!canPlot || (v === "pie" && r.rows.some((a) => a[y] < 0)))
                }
                onClick={() => {
                  if (v !== "table" && !numeric.includes(y)) {
                    yset(numeric[0]);
                    xset(numeric[0] === 0 ? 1 : 0);
                  }
                  visual(v);
                }}
                className={plotType === v ? "on" : ""}
              >
                <I />
              </button>
            ))}
          </div>
        )}
      </div>
      {tab === "Results" ? (
        <>
          {!r.rows.length ? (
            <p className="pad">No matching rows. Try a broader filter.</p>
          ) : plotType === "table" ? (
            <div className="gridview">
              <table>
                <thead>
                  <tr>
                    {r.columns.map((c, i) => (
                      <th key={i}>{c.replaceAll("_", " ")}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {r.rows.map((row, i) => (
                    <tr key={i}>
                      {row.map((v, j) => (
                        <td key={j}>{display(v, j)}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <>
              <div className="axes">
                <label>
                  Y{" "}
                  <select
                    value={y}
                    onChange={(e) => {
                      yset(+e.target.value);
                      if (type === "pie") visual("bar");
                    }}
                  >
                    {numeric.map((i) => (
                      <option key={i} value={i} disabled={x === i}>
                        {r.columns[i]}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  X{" "}
                  <select value={x} onChange={(e) => xset(+e.target.value)}>
                    {r.columns.map((v, i) => (
                      <option value={i} key={i} disabled={i === y}>
                        {v}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              <Plot run={r} x={x} y={y} type={plotType} />
            </>
          )}
          <div className="insight">
            <Sparkles />
            {r.summary}
          </div>
        </>
      ) : tab === "SQL" ? (
        <div className="pad">
          <div className="pair mb-4">
            <button onClick={() => onEdit(r.sql)}>
              <Pencil /> Edit SQL
            </button>
            <button
              onClick={async () => {
                try {
                  await navigator.clipboard.writeText(r.sql);
                  copy(true);
                  setTimeout(() => copy(false), 1800);
                } catch {
                  window.prompt("Copy SQL", r.sql);
                }
              }}
            >
              {copied ? <Check /> : <Copy />}
              {copied ? "Copied" : "Copy SQL"}
            </button>
          </div>
          <pre>{r.sql}</pre>
        </div>
      ) : tab === "Explain" ? (
        <div className="pad">
          {r.explain.map(([label, clause]) => (
            <div key={label} className="explain">
              <b>{label}</b>
              <code>{clause}</code>
            </div>
          ))}
        </div>
      ) : (
        <div className="pad">
          <p>{r.tip}</p>
          <pre className="mt-4">{r.plan.join("\n")}</pre>
        </div>
      )}
      <div className="follow">
        <button onClick={onFollow}>
          <CornerDownRight /> Ask a follow-up
        </button>
        {r.truncated && (
          <small>Showing a limited preview. CSV exports displayed rows.</small>
        )}
      </div>
    </section>
  );
}
function App() {
  const [me, M] = useState(null),
    [source, S] = useState("demo"),
    [space, W] = useState({ schema: {}, history: [] }),
    [current, R] = useState(null),
    [page, P] = useState("Explore"),
    [input, Q] = useState(""),
    [mode, B] = useState("local"),
    [busy, L] = useState(false),
    [notice, N] = useState(""),
    [modal, D] = useState(""),
    [filter, F] = useState(""),
    [open, O] = useState(""),
    [narrow, A] = useState(false),
    [context, C] = useState(null),
    [clarify, K] = useState(null),
    [listen, V] = useState(false);
  const box = useRef(),
    voice = useRef(),
    initiated = useRef(false);
  const user = me?.user,
    src = me?.sources?.find((s) => s.id === source);
  async function task(fn) {
    if (busy) return;
    N("");
    L(true);
    try {
      await fn();
    } catch (e) {
      N(e.message);
    } finally {
      L(false);
    }
  }
  async function init(guest = false, chosen = "demo") {
    let data = await api("me");
    if (!data.user && guest) {
      await api("auth/demo", "POST");
      data = await api("me");
    }
    M(data);
    if (!data.user) {
      D("signin");
      return;
    }
    D("");
    await workspace(chosen);
  }
  async function workspace(id) {
    const info = await api("workspace/" + id);
    S(id);
    W(info);
    F("");
    K(null);
    C(null);
    P("Explore");
    Q("");
    O("");
    R(null);
    D("");
    if (info.history.length)
      R({ ...(await api("run/" + info.history[0].id)), source: id });
    else if (id === "demo") await send(qs[0], null, id, "local");
  }
  useEffect(() => {
    if (!initiated.current) {
      initiated.current = true;
      task(() => init(true));
    }
  }, []);
  function go(page) {
    P(page);
    A(false);
    F("");
    N("");
    window.scrollTo(0, 0);
  }
  function focus(text = "", prev = null) {
    go("Explore");
    Q(text);
    C(prev);
    K(null);
    setTimeout(() => box.current?.focus(), 35);
  }
  async function send(text, prev = context, id = source, engine = mode) {
    if (!text.trim()) return;
    const out = await api("ask", "POST", {
      question: text,
      source: id,
      previous: prev,
      mode: engine,
    });
    if (out.clarify) {
      K(out);
      Q(text);
      return;
    }
    W(await api("workspace/" + id));
    K(null);
    Q("");
    R({ ...out, source: id });
    C(out.id);
    go("Explore");
  }
  async function toggle(id) {
    const v = await api("run/" + id, "POST");
    W({
      ...space,
      history: space.history.map((h) => (h.id === id ? { ...h, ...v } : h)),
    });
    if (current?.id === id) R({ ...current, ...v });
  }
  async function auth(e) {
    e.preventDefault();
    const fields = Object.fromEntries(new FormData(e.target));
    task(async () => {
      await api("auth/" + modal, "POST", fields);
      await init();
    });
  }
  function dictate() {
    if (listen) {
      voice.current.stop();
      return;
    }
    const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Speech) {
      N(
        "Voice input needs a supported browser. Try Chrome or type your question.",
      );
      return;
    }
    const rec = new Speech();
    voice.current = rec;
    rec.lang = "en-IN";
    rec.interimResults = true;
    rec.onresult = (e) => Q(e.results[0][0].transcript);
    rec.onend = () => V(false);
    rec.onerror = () => {
      V(false);
      N("Check microphone permission and connectivity or type your question.");
    };
    try {
      rec.start();
      V(true);
      N("");
    } catch {
      N("Cannot start the microphone.");
    }
  }
  function pick(id) {
    task(async () => {
      R({ ...(await api("run/" + id)), source });
      C(id);
      Q("");
      K(null);
      go("Explore");
    });
  }
  const history = space.history.filter(
    (h) =>
      (page !== "Saved" || h.starred) &&
      h.question.toLowerCase().includes(filter.toLowerCase()),
  );
  const suggestions =
    source === "demo"
      ? qs
      : Object.keys(space.schema)
          .slice(0, 3)
          .map((t) => "Show 10 rows from " + t);
  const err = notice && (
    <div role="alert" className="alert">
      {notice}
      <button onClick={() => N("")}>
        <X />
      </button>
    </div>
  );
  return (
    <div className="shell">
      {narrow && <div className="shade" onClick={() => A(false)} />}
      <aside className={narrow ? "open" : ""}>
        <div className="brand">
          <div className="mark">
            <Layers3 />
          </div>
          QueryMind
        </div>
        <button
          className="new"
          onClick={() => {
            focus();
            R(null);
          }}
        >
          <Plus />
          New query
        </button>
        <nav>
          {tabs.map(([t, I]) => (
            <button
              key={t}
              className={page === t ? "active" : ""}
              onClick={() => go(t)}
            >
              <I />
              {t}
              {t === "Saved" && (
                <small>{space.history.filter((r) => r.starred).length}</small>
              )}
            </button>
          ))}
        </nav>
        <div className="recent">
          <div className="eyebrow">Recent queries</div>
          {space.history.slice(0, 7).map((r) => (
            <button
              className={
                current?.id === r.id && page === "Explore" ? "recent-on" : ""
              }
              key={r.id}
              onClick={() => pick(r.id)}
            >
              <SquareTerminal />
              <span className="truncate">{r.question}</span>
            </button>
          ))}
        </div>
        {user && (
          <div className="account">
            <button onClick={() => D(user.email ? "account" : "register")}>
              <span className="avatar">{user.name[0].toUpperCase()}</span>
              <span className="truncate">
                {user.name}
                <small>
                  {user.email ? "Account settings" : "Create account"}
                </small>
              </span>
              <ChevronRight />
            </button>
          </div>
        )}
      </aside>
      <div className="main">
        <header>
          <div className="row">
            <button
              className="mobile"
              onClick={() => A(true)}
              title="Open navigation"
            >
              <PanelLeft />
            </button>
            <span className="hidden md:inline">Workspace</span>
            <ChevronRight className="hidden md:inline" />
            <b>{page}</b>
          </div>
          <div className="row">
            <span className="safe">
              <ShieldCheck /> Read-only
            </span>
            <button
              className="source"
              disabled={!user || busy}
              onClick={() => D("sources")}
            >
              <Database />
              <span className="truncate">{src?.label || "Database"}</span>
              <ChevronDown />
            </button>
            {user && !user.email && (
              <button className="sign" onClick={() => D("signin")}>
                Sign in
              </button>
            )}
          </div>
        </header>
        <main>
          {page === "Explore" ? (
            <>
              <div className="headline">
                <h1>Ask your data</h1>
                <p>Ask in plain English or enter a SELECT query.</p>
              </div>
              <div className="composer card">
                {context && current && (
                  <div className="context">
                    <CornerDownRight />
                    <span className="truncate">{current.question}</span>
                    <button aria-label="Clear context" onClick={() => C(null)}>
                      <X />
                    </button>
                  </div>
                )}
                <textarea
                  ref={box}
                  maxLength={8000}
                  placeholder={
                    listen
                      ? "Listening…"
                      : context
                        ? "Ask a follow-up or a new question…"
                        : "What would you like to find out?"
                  }
                  value={input}
                  onChange={(e) => {
                    Q(e.target.value);
                    K(null);
                  }}
                  onKeyDown={(e) => {
                    if (
                      e.key === "Enter" &&
                      !e.shiftKey &&
                      !busy &&
                      !listen &&
                      !e.nativeEvent.isComposing
                    ) {
                      e.preventDefault();
                      task(() => send(input));
                    }
                  }}
                />
                <div className="pair">
                  <button className="mode" onClick={() => D("mode")}>
                    <Sparkles />
                    {mode === "local" ? "Built-in engine" : "AI model"}
                    <ChevronDown />
                  </button>
                  <div className="row">
                    <button
                      className={"speak " + (listen ? "rec" : "")}
                      aria-label="Voice input"
                      onClick={dictate}
                      title="Dictate a question. Your browser may use a cloud speech service."
                    >
                      {listen ? <Square /> : <Mic />}
                    </button>
                    <button
                      className="primary"
                      disabled={!input.trim() || busy || listen}
                      onClick={() => task(() => send(input))}
                    >
                      {busy ? <LoaderCircle className="spin" /> : <ArrowUp />}
                      {busy ? "Running" : "Run query"}
                    </button>
                  </div>
                </div>
              </div>
              <div className="suggestions">
                {suggestions.map((s) => (
                  <button
                    key={s}
                    disabled={busy}
                    onClick={() => task(() => send(s, null))}
                  >
                    {s}
                  </button>
                ))}
              </div>
              {!modal && err}
              {clarify && (
                <div className="card clarify">
                  <h3>{clarify.clarify}</h3>
                  <div>
                    {clarify.choices.map((c) => (
                      <button key={c} onClick={() => task(() => send(c))}>
                        {c} <ArrowRight />
                      </button>
                    ))}
                  </div>
                </div>
              )}
              {current && !clarify && (
                <Result
                  key={current.id}
                  run={current}
                  onSave={() => task(() => toggle(current.id))}
                  onEdit={(sql) => focus(sql)}
                  onFollow={() => focus("", current.id)}
                />
              )}
              {!current && !clarify && (
                <div className="empty">
                  <Database />
                  <h3>{Object.keys(space.schema).length} tables available</h3>
                  <button onClick={() => go("Schema")}>
                    Browse schema <ArrowRight />
                  </button>
                </div>
              )}
            </>
          ) : (
            <>
              <div className="headline">
                <h1>
                  {page === "Schema"
                    ? "Database schema"
                    : page === "Saved"
                      ? "Saved queries"
                      : "Query history"}
                </h1>
                <p>
                  {page === "Schema"
                    ? "Inspect columns and foreign keys before asking a question."
                    : "Reopen a snapshot or edit its SQL to run it again."}
                </p>
              </div>
              {!modal && err}
              {page === "Schema" ? (
                <div className="schema">
                  {Object.entries(space.schema).map(([t, v]) => (
                    <section className="card" key={t}>
                      <div className="pair">
                        <h3>
                          <Table2 />
                          {t}
                        </h3>
                        <button
                          onClick={() => {
                            focus("SELECT * FROM `" + t + "` LIMIT 10");
                          }}
                        >
                          Preview SQL <ChevronRight />
                        </button>
                      </div>
                      {Object.entries(v.fields).map(([f, ty]) => (
                        <div className="pair field" key={f}>
                          <code>{f}</code>
                          <span>{ty}</span>
                        </div>
                      ))}
                      {v.links.map(([a, b, c]) => (
                        <p key={a} className="link">
                          <Workflow />
                          {a} → {b}.{c}
                        </p>
                      ))}
                    </section>
                  ))}
                </div>
              ) : (
                <>
                  <div className="search">
                    <Search />
                    <input
                      placeholder="Search questions"
                      value={filter}
                      onChange={(e) => F(e.target.value)}
                    />
                  </div>
                  <div className="card history">
                    {history.length ? (
                      history.map((r) => (
                        <div key={r.id} className="item">
                          <button
                            className="text-left grow"
                            onClick={() => pick(r.id)}
                          >
                            <span>
                              {r.question}
                              <small>
                                {new Date(
                                  r.created.replace(" ", "T") + "Z",
                                ).toLocaleString()}
                              </small>
                            </span>
                          </button>
                          <button
                            title="Bookmark"
                            className={r.starred ? "saved" : ""}
                            onClick={() => task(() => toggle(r.id))}
                          >
                            <Bookmark
                              fill={r.starred ? "currentColor" : "none"}
                            />
                          </button>
                          <button
                            title="Delete"
                            onClick={() => {
                              if (confirm("Delete this query and snapshot?"))
                                task(async () => {
                                  await api("run/" + r.id, "DELETE");
                                  W({
                                    ...space,
                                    history: space.history.filter(
                                      (x) => x.id !== r.id,
                                    ),
                                  });
                                  if (current?.id === r.id) {
                                    R(null);
                                    C(null);
                                  }
                                });
                            }}
                          >
                            <Trash2 />
                          </button>
                        </div>
                      ))
                    ) : (
                      <p className="pad">
                        No matching queries. Run a question and bookmark it to
                        save it here.
                      </p>
                    )}
                  </div>
                </>
              )}
            </>
          )}
        </main>
      </div>
      {modal && (
        <div
          className="overlay"
          onMouseDown={(e) => {
            if (user && e.target === e.currentTarget) {
              D("");
              N("");
            }
          }}
        >
          <div className="dialog card" role="dialog" aria-modal="true">
            {user && (
              <button
                className="close"
                aria-label="Close"
                onClick={() => {
                  D("");
                  N("");
                }}
              >
                <X />
              </button>
            )}
            {modal === "sources" ? (
              <>
                <h2>Data sources</h2>
                <p>Choose a database or import a local SQLite copy.</p>
                {me.sources.map((s) => (
                  <div className="item" key={s.id}>
                    <button
                      className="grow"
                      onClick={() => task(() => workspace(s.id))}
                    >
                      <Database />
                      {s.label}
                      {source === s.id && <Check />}
                    </button>
                    {!["demo", "mysql"].includes(s.id) && (
                      <button
                        onClick={() => {
                          if (
                            confirm(
                              "Remove this imported copy and all its query history?",
                            )
                          )
                            task(async () => {
                              await api("source/" + s.id, "DELETE");
                              await init(
                                false,
                                source === s.id ? "demo" : source,
                              );
                            });
                        }}
                      >
                        <Trash2 />
                      </button>
                    )}
                  </div>
                ))}
                {user.email ? (
                  <label className="upload">
                    <FileUp /> Upload SQLite file · 12 MB max
                    <input
                      type="file"
                      className="hidden"
                      accept=".sqlite,.db,.sqlite3"
                      onChange={(e) => {
                        const file = e.target.files?.[0];
                        if (!file) return;
                        task(async () => {
                          let data = new FormData();
                          data.append("file", file);
                          const res = await api("upload", "POST", data);
                          await init(false, res.id);
                        });
                      }}
                    />
                  </label>
                ) : (
                  <button className="primary" onClick={() => D("register")}>
                    Create account to import data
                  </button>
                )}
              </>
            ) : modal === "mode" ? (
              <>
                <h2>Query engine</h2>
                <p>
                  Built-in mode uses local English patterns for the demo, plus
                  basic previews and aggregates for other tables.
                </p>
                <button
                  className="item w-full"
                  onClick={() => {
                    B("local");
                    D("");
                  }}
                >
                  <SquareTerminal /> Built-in engine{" "}
                  {mode === "local" && <Check />}
                </button>
                <button
                  className="item w-full"
                  disabled={!me.model}
                  onClick={() => {
                    B("model");
                    D("");
                  }}
                >
                  <Sparkles /> AI model {mode === "model" && <Check />}
                </button>
                <p>
                  {me.model
                    ? "Your question, relevant schema, previous SQL and any repair messages will go to the configured model."
                    : "Set LLM_URL and LLM_MODEL in .env to enable open-ended questions."}
                </p>
              </>
            ) : modal === "account" ? (
              <>
                <h2>{user.name}</h2>
                <p>{user.email}</p>
                <small>Account ID · {user.id}</small>
                <button
                  className="primary"
                  onClick={() =>
                    task(async () => {
                      await api("logout", "POST");
                      window.location.reload();
                    })
                  }
                >
                  <LogOut /> Sign out
                </button>
              </>
            ) : (
              <>
                <h2>
                  {modal === "register" ? "Create account" : "Welcome back"}
                </h2>
                <p>
                  {modal === "register"
                    ? "Keep your guest history and import a SQLite database."
                    : "Open your personal query workspace."}
                </p>
                <form onSubmit={auth}>
                  {modal === "register" && (
                    <input
                      name="name"
                      placeholder="Your name"
                      maxLength={50}
                      required
                    />
                  )}
                  <input
                    name="email"
                    type="email"
                    placeholder="Email address"
                    required
                  />
                  <input
                    name="password"
                    type="password"
                    placeholder="Password · 8 characters minimum"
                    required
                    minLength={8}
                  />
                  <button className="primary" disabled={busy}>
                    {modal === "register" ? "Create account" : "Sign in"}
                    <ArrowRight />
                  </button>
                </form>
                <button
                  className="alt"
                  onClick={() => {
                    N("");
                    D(modal === "register" ? "signin" : "register");
                  }}
                >
                  {modal === "register"
                    ? "Already registered? Sign in"
                    : "Create an account"}
                </button>
              </>
            )}
            {err}
          </div>
        </div>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")).render(<App />);
