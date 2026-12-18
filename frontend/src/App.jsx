
import { useEffect, useMemo, useRef, useState } from "react";
import axios from "axios";
import { AnimatePresence, motion } from "framer-motion";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  Activity,
  ArrowRight,
  ArrowUpRight,
  BarChart3,
  Bell,
  Bot,
  Check,
  CheckCircle2,
  Code2,
  Copy,
  ChevronDown,
  CircleHelp,
  Command,
  Cpu,
  Database,
  LayoutDashboard,
  LoaderCircle,
  Menu,
  MessageSquare,
  MoreHorizontal,
  Network,
  Plus,
  Search,
  Send,
  Settings,
  ShieldCheck,
  Sparkles,
  Workflow,
  X,
  Zap,
} from "lucide-react";

const API_URL =
  import.meta.env.VITE_API_URL ||
  "https://multi-agent-orchestrator-zdpq.onrender.com";

const api = axios.create({
  baseURL: API_URL,
  timeout: 90000,
  headers: { "Content-Type": "application/json" },
});

const COLORS = ["#9b7bff", "#28c9e8", "#19c99a", "#f4a261"];

const QUICK_PROMPTS = [
  "Which product has the highest revenue?",
  "Which customer state has the highest revenue?",
  "Show me the total sales revenue.",
  "What is the total quantity sold?",
];

const AGENTS = [
  {
    name: "Supervisor",
    description: "Classifies and routes incoming requests",
    icon: Network,
    color: "purple",
  },
  {
    name: "Sales Analyst",
    description: "Sales intelligence and business insights",
    icon: BarChart3,
    color: "cyan",
  },
  {
    name: "Geography Analyst",
    description: "Customer-state and warehouse-state sales analysis",
    icon: Activity,
    color: "cyan",
  },
  {
    name: "SQL Agent",
    description: "Natural language to SQL generation",
    icon: Database,
    color: "purple",
  },
  {
    name: "MCP Server",
    description: "Secure database tool execution",
    icon: Cpu,
    color: "cyan",
  },
  {
    name: "Response Agent",
    description: "Natural language answer generation",
    icon: MessageSquare,
    color: "purple",
  },
];


const money = (value) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(Number(value) || 0);


const compactMoney = (value) => {
  const number = Number(value) || 0;
  if (number >= 10000000) return `₹${(number / 10000000).toFixed(2)}Cr`;
  if (number >= 100000) return `₹${(number / 100000).toFixed(2)}L`;
  if (number >= 1000) return `₹${(number / 1000).toFixed(2)}K`;
  return money(number);
};

const firstValue = (object, keys, fallback = 0) => {
  if (!object || typeof object !== "object") return fallback;

  for (const key of keys) {
    if (object[key] !== undefined && object[key] !== null) {
      return object[key];
    }
  }

  return fallback;
};

const normalizeAnalytics = (raw) => {
  const data = raw?.data ?? raw ?? {};
  const insights = Array.isArray(data.insights) ? data.insights : [];

  const summary =
    data.overall ??
    data.summary ??
    data.overview ??
    data.metrics ??
    data;

  const products =
    data.product_performance ??
    data.products ??
    data.product_breakdown ??
    data.product_revenue ??
    data.revenue_by_product ??
    [];

  const customerStates = data.customer_state_performance ?? [];
  const warehouseStates = data.warehouse_state_performance ?? [];

  const monthly =
    data.monthly_performance ??
    data.monthly_revenue ??
    data.monthly_sales ??
    data.revenue_trend ??
    data.monthly ??
    [];

  return {
    revenue: Number(
      firstValue(summary, [
        "total_revenue",
        "total_sales",
        "revenue",
        "totalRevenue",
      ])
    ),
    transactions: Number(
      firstValue(summary, [
        "total_transactions",
        "transactions",
        "transaction_count",
        "totalTransactions",
      ])
    ),
    units: Number(
      firstValue(summary, [
        "total_units_sold",
        "total_units",
        "total_quantity",
        "units_sold",
        "quantity_sold",
        "totalUnits",
      ])
    ),
    average: Number(
  firstValue(summary, [
    "average_transaction_value",
    "avg_transaction_value",
    "average_order_value",
    "average",
  ], 0)
) || (
  Number(firstValue(summary, [
    "total_revenue",
    "total_sales",
    "revenue",
    "totalRevenue",
  ])) /
  Math.max(
    Number(firstValue(summary, [
      "total_transactions",
      "transactions",
      "transaction_count",
      "totalTransactions",
    ])),
    1
  )
),
    products: Array.isArray(products)
      ? products.map((item) => ({
          name: firstValue(
            item,
            ["product", "name", "product_name", "label"],
            "Unknown"
          ),
          revenue: Number(
            firstValue(item, [
              "revenue",
              "total_revenue",
              "total_sales",
              "value",
            ])
          ),
          units: Number(
            firstValue(item, [
              "units_sold",
              "units",
              "quantity",
              "total_quantity",
            ])
          ),
        }))
      : [],
    customerStates: Array.isArray(customerStates)
      ? customerStates.map((item) => ({
          name: firstValue(item, ["state", "customer_state", "name", "label"], "Unknown"),
          revenue: Number(firstValue(item, ["revenue", "total_revenue", "total_sales", "value"])),
          units: Number(firstValue(item, ["units_sold", "total_units", "units", "quantity"])),
          transactions: Number(firstValue(item, ["transactions", "total_transactions", "transaction_count"])),
        }))
      : [],
    warehouseStates: Array.isArray(warehouseStates)
      ? warehouseStates.map((item) => ({
          name: firstValue(item, ["state", "warehouse_state", "name", "label"], "Unknown"),
          revenue: Number(firstValue(item, ["revenue", "total_revenue", "total_sales", "value"])),
          units: Number(firstValue(item, ["units_sold", "total_units", "units", "quantity"])),
          transactions: Number(firstValue(item, ["transactions", "total_transactions", "transaction_count"])),
        }))
      : [],
    monthly: Array.isArray(monthly)
      ? monthly.map((item) => {
          const rawMonth = firstValue(
            item,
            ["month", "label", "period"],
            ""
          );

          const monthDate = /^\d{4}-\d{2}$/.test(String(rawMonth))
            ? new Date(`${rawMonth}-01T00:00:00`)
            : null;

          return {
            month: monthDate
              ? monthDate.toLocaleDateString("en-IN", {
                  month: "short",
                  year: "2-digit",
                })
              : String(rawMonth),
            revenue: Number(
              firstValue(item, [
                "revenue",
                "total_revenue",
                "sales",
                "value",
              ])
            ),
            units: Number(
              firstValue(item, [
                "units_sold",
                "units",
                "quantity",
                "total_quantity",
              ])
            ),
            transactions: Number(
              firstValue(item, [
                "total_transactions",
                "transactions",
                "transaction_count",
              ])
            ),
          };
        })
      : [],
      insights,
  };
};

// Convert the selected date range into API query parameters.
const getAnalyticsDateParams = (range) => {
  if (range === "all") return {};

  const end = new Date();
  const start = new Date(end);

  if (range === "30d") {
    start.setDate(start.getDate() - 29);
  } else if (range === "3m") {
    start.setMonth(start.getMonth() - 3);
  } else if (range === "6m") {
    start.setMonth(start.getMonth() - 6);
  }

  const formatDate = (date) => {
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, "0");
    const day = String(date.getDate()).padStart(2, "0");

    return `${year}-${month}-${day}`;
  };

  return {
    start_date: formatDate(start),
    end_date: formatDate(end),
  };
};

function IconButton({ children, onClick, label, className = "" }) {
  return (
    <button
      type="button"
      title={label}
      aria-label={label}
      onClick={onClick}
      className={`grid h-10 w-10 place-items-center rounded-xl border border-white/[0.07] bg-white/[0.025] text-slate-400 transition hover:border-violet-400/30 hover:bg-violet-500/10 hover:text-white ${className}`}
    >
      {children}
    </button>
  );
}

function Panel({ children, className = "", ...props }) {
  return (
    <motion.section
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35 }}
      className={`rounded-2xl border border-violet-200/[0.09] bg-[#12111f]/95 shadow-[0_16px_48px_rgba(3,2,12,0.22)] transition-colors duration-300 ${className}`}
      {...props}
    >
      {children}
    </motion.section>
  );
}

function SectionHeading({ title, subtitle, action }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h2 className="text-lg font-semibold tracking-tight text-white">
          {title}
        </h2>
        {subtitle && (
          <p className="mt-1 text-sm text-slate-500">{subtitle}</p>
        )}
      </div>
      {action}
    </div>
  );
}

function Sidebar({ page, onNavigate, open, onClose }) {
  const navigation = [
    { id: "overview", label: "Overview", icon: LayoutDashboard },
    { id: "workspace", label: "AI Workspace", icon: MessageSquare },
    { id: "analytics", label: "Analytics", icon: BarChart3 },
    { id: "agents", label: "Agent Monitor", icon: Workflow },
  ];

  const preferences = [
    { id: "settings", label: "Settings", icon: Settings },
    { id: "help", label: "Help & Support", icon: CircleHelp },
  ];

  const navItem = (item) => {
    const Icon = item.icon;
    const active = page === item.id;

    return (
      <button
        key={item.id}
        onClick={() => {
          onNavigate(item.id);
          onClose();
        }}
        className={`group flex w-full items-center gap-3 rounded-xl px-3.5 py-3 text-left text-sm transition-all ${
          active
            ? "border border-violet-400/20 bg-violet-500/[0.14] text-violet-200 shadow-[inset_0_0_25px_rgba(139,92,246,0.06)]"
            : "border border-transparent text-slate-400 hover:bg-white/[0.045] hover:text-white"
        }`}
      >
        <Icon size={18} />
        <span className="flex-1">{item.label}</span>
        {active && (
          <span className="h-1.5 w-1.5 rounded-full bg-violet-400 shadow-[0_0_10px_#a78bfa]" />
        )}
      </button>
    );
  };

  return (
    <>
      {open && (
        <button
          aria-label="Close navigation"
          onClick={onClose}
          className="fixed inset-0 z-40 bg-black/60 lg:hidden"
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-50 flex w-[270px] flex-col border-r border-white/[0.07] bg-[#0d1120] transition-transform duration-300 lg:translate-x-0 ${
          open ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-[78px] items-center gap-3 border-b border-white/[0.07] px-6">
          <div className="grid h-11 w-11 place-items-center rounded-2xl bg-gradient-to-br from-violet-500 to-indigo-600 shadow-lg shadow-violet-900/30">
            <svg
              viewBox="0 0 48 48"
              className="h-7 w-7"
              fill="none"
              xmlns="http://www.w3.org/2000/svg"
              aria-hidden="true"
            >
              <path
                d="M24 24L11 12M24 24L37 12M24 24L11 36M24 24L37 36"
                stroke="white"
                strokeWidth="2.5"
                strokeLinecap="round"
                opacity="0.8"
              />
              <rect x="17" y="17" width="14" height="14" rx="4" fill="white" />
              <circle cx="11" cy="11" r="5" fill="#67E8F9" stroke="white" strokeWidth="1.5" />
              <circle cx="37" cy="11" r="5" fill="#C4B5FD" stroke="white" strokeWidth="1.5" />
              <circle cx="11" cy="37" r="5" fill="#C4B5FD" stroke="white" strokeWidth="1.5" />
              <circle cx="37" cy="37" r="5" fill="#67E8F9" stroke="white" strokeWidth="1.5" />
            </svg>
          </div>

          <div>
            <div className="text-[17px] font-bold tracking-wide text-white">
              ORCHESTR<span className="text-violet-400">AI</span>
            </div>
            <div className="text-[9px] tracking-[0.19em] text-slate-500">
              INTELLIGENCE PLATFORM
            </div>
          </div>

          <button
            className="ml-auto text-slate-500 lg:hidden"
            onClick={onClose}
          >
            <X size={19} />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-4 py-7">
          <p className="mb-3 px-3 text-[10px] font-semibold tracking-[0.2em] text-slate-600">
            WORKSPACE
          </p>

          <div className="space-y-1">{navigation.map(navItem)}</div>

          <p className="mb-3 mt-9 px-3 text-[10px] font-semibold tracking-[0.2em] text-slate-600">
            PREFERENCES
          </p>

          <div className="space-y-1">{preferences.map(navItem)}</div>

          <div className="mt-9 rounded-2xl border border-violet-400/15 bg-gradient-to-br from-violet-500/[0.13] to-cyan-500/[0.04] p-4">
            <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-violet-200">
              <Sparkles size={16} />
              AI Orchestration
            </div>

            <p className="text-xs leading-6 text-slate-400">
              Multiple intelligent agents working together to turn questions
              into business insights.
            </p>

            <div className="mt-3 flex items-center gap-2 text-[11px] text-emerald-400">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 shadow-[0_0_8px_#10b981]" />
              Architecture configured
            </div>
          </div>
        </div>

        <div className="border-t border-white/[0.07] p-4">
          <div className="flex items-center gap-3 rounded-xl p-2">
            <div className="grid h-10 w-10 place-items-center rounded-full bg-gradient-to-br from-cyan-400 to-violet-500 text-xs font-bold text-white">
              KJ
            </div>

            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-semibold text-white">
                Workspace Admin
              </p>
              <p className="text-[11px] text-slate-500">
                Personal workspace
              </p>
            </div>

            <MoreHorizontal size={18} className="text-slate-500" />
          </div>
        </div>
      </aside>
    </>
  );
}

function Topbar({ page, onMenu }) {
  const titles = {
    overview: ["Overview", "Workspace / Overview"],
    workspace: ["AI Workspace", "Workspace / AI Workspace"],
    analytics: ["Analytics", "Workspace / Analytics"],
    agents: ["Agent Monitor", "Workspace / Agent Monitor"],
    settings: ["Settings", "Workspace / Settings"],
    help: ["Help & Support", "Workspace / Help"],
  };

  const [title, subtitle] = titles[page] || titles.overview;

  return (
    <header className="sticky top-0 z-30 flex h-[78px] items-center justify-between border-b border-white/[0.07] bg-[#090d19]/90 px-5 backdrop-blur-xl md:px-8">
      <div className="flex items-center gap-4">
        <IconButton
          label="Open navigation"
          onClick={onMenu}
          className="lg:hidden"
        >
          <Menu size={19} />
        </IconButton>

        <div>
          <h1 className="text-sm font-semibold text-white">{title}</h1>
          <p className="mt-1 text-xs text-slate-500">{subtitle}</p>
        </div>
      </div>

      <div className="flex items-center gap-3">
        <div className="hidden h-10 w-60 items-center gap-2 rounded-xl border border-white/[0.08] bg-white/[0.025] px-3 md:flex">
          <Search size={15} className="text-slate-500" />
          <input
            placeholder="Search..."
            className="w-full bg-transparent text-xs text-white outline-none placeholder:text-slate-600"
          />
          <span className="rounded border border-white/10 px-1.5 py-0.5 text-[10px] text-slate-500">
            ⌘K
          </span>
        </div>

        <IconButton label="Notifications">
          <Bell size={18} />
        </IconButton>

        <div className="hidden h-8 w-px bg-white/10 sm:block" />

        <div className="grid h-9 w-9 place-items-center rounded-full bg-gradient-to-br from-cyan-400 to-violet-500 text-xs font-bold text-white">
          KJ
        </div>

        <ChevronDown size={15} className="text-slate-500" />
      </div>
    </header>
  );
}

function MetricCard({
  label,
  value,
  change,
  icon: Icon,
  accent,
  loading,
}) {
  return (
    <Panel className="group relative overflow-hidden p-5 transition duration-300 hover:-translate-y-0.5 hover:border-violet-300/20 hover:bg-[#171426]">
      <div
        className={`pointer-events-none absolute -right-10 -top-10 h-32 w-32 rounded-full blur-[55px] opacity-[0.12] ${accent}`}
      />

      <div className="relative flex items-start justify-between">
        <div className="min-w-0">
          <p className="text-[11px] font-semibold uppercase tracking-[0.13em] text-slate-400">
            {label}
          </p>

          <div className="mt-4 text-[27px] font-semibold leading-none tracking-tight text-white">
            {loading ? (
              <span className="inline-block h-8 w-24 animate-pulse rounded-md bg-white/[0.08]" />
            ) : (
              value
            )}
          </div>
        </div>

        <div
          className={`grid h-11 w-11 shrink-0 place-items-center rounded-xl border border-white/[0.06] ${accent} bg-opacity-10`}
        >
          <Icon size={20} strokeWidth={1.8} />
        </div>
      </div>

      <div className="relative mt-5 flex items-center gap-2 border-t border-white/[0.06] pt-3 text-[11px] text-slate-500">
        <span className="h-1.5 w-1.5 rounded-full bg-violet-300/80" />
        <span>{change}</span>
      </div>
    </Panel>
  );
}

function ChartTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null;

  return (
    <div className="rounded-xl border border-white/10 bg-[#171d30] px-4 py-3 shadow-xl">
      <p className="mb-1 text-xs text-slate-400">{label}</p>
      <p className="text-sm font-semibold text-white">
        {compactMoney(payload[0].value)}
      </p>
    </div>
  );
}

function EmptyChart({ message }) {
  return (
    <div className="flex h-full min-h-48 flex-col items-center justify-center text-center">
      <BarChart3 size={27} className="mb-3 text-slate-600" />
      <p className="max-w-xs text-xs leading-6 text-slate-500">{message}</p>
    </div>
  );
}

function AgentArchitecture({ onNavigate, compact = false }) {
  const items = compact ? AGENTS.slice(0, 4) : AGENTS;

  return (
    <Panel className="p-6">
      <div className="mb-6 flex items-center justify-between">
        <div>
          <h3 className="font-semibold text-white">Agent Architecture</h3>
          <p className="mt-1 text-xs text-slate-500">
            Your multi-agent execution pipeline
          </p>
        </div>

        <span className="flex items-center gap-2 text-xs text-emerald-400">
          <span className="h-2 w-2 rounded-full bg-emerald-400 shadow-[0_0_8px_#10b981]" />
          Ready
        </span>
      </div>

      <div className="space-y-3">
        {items.map((agent, index) => {
          const Icon = agent.icon;

          return (
            <motion.div
              key={agent.name}
              initial={{ opacity: 0, x: -8 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ delay: index * 0.06 }}
              className="flex items-center gap-3 rounded-xl p-2 transition hover:bg-white/[0.035]"
            >
              <div
                className={`grid h-11 w-11 place-items-center rounded-xl border border-violet-400/10 ${
                  agent.color === "cyan"
                    ? "bg-cyan-400/[0.08] text-cyan-300"
                    : "bg-violet-400/[0.09] text-violet-300"
                }`}
              >
                <Icon size={21} />
              </div>

              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold text-white">
                  {agent.name}
                </p>
                <p className="mt-1 truncate text-xs text-slate-500">
                  {agent.description}
                </p>
              </div>

              <CheckCircle2 size={18} className="text-emerald-400" />
            </motion.div>
          );
        })}
      </div>

      <button
        onClick={() => onNavigate("agents")}
        className="mt-5 inline-flex items-center gap-2 text-sm font-medium text-violet-300 transition hover:text-violet-200"
      >
        Explore agent workflow <ArrowUpRight size={15} />
      </button>
    </Panel>
  );
}

function OverviewPage({ analytics, loading, onNavigate }) {
  const productData = analytics.products;
  const monthlyData = analytics.monthly;
  const topProducts = [...productData]
    .sort((a, b) => b.revenue - a.revenue)
    .slice(0, 5);

  return (
    <div className="space-y-7">
      <div className="relative isolate overflow-hidden rounded-3xl border border-violet-300/[0.13] bg-[#100e1c] p-7 shadow-[0_24px_70px_rgba(4,2,15,0.28)] md:p-10">
        <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_78%_48%,rgba(109,72,190,0.17),transparent_42%),linear-gradient(115deg,rgba(43,29,75,0.42),transparent_58%)]" />
        <div className="pointer-events-none absolute inset-y-0 left-0 w-[3px] bg-gradient-to-b from-violet-300/70 via-violet-500/35 to-transparent" />

        <div className="relative z-10 max-w-2xl">
          <div className="mb-6 inline-flex items-center gap-2.5 text-[10px] font-semibold tracking-[0.19em] text-violet-300">
            <span className="h-1.5 w-1.5 rounded-full bg-violet-400 shadow-[0_0_10px_rgba(167,139,250,0.7)]" />
            INTELLIGENT SALES ORCHESTRATION
          </div>

          <h2 className="text-[32px] font-semibold leading-[1.15] tracking-[-0.045em] text-white md:text-[43px]">
            Your data.{" "}
            <span className="text-violet-300">Multiple agents.</span>
            <br />
            One intelligent workspace.
          </h2>

          <p className="mt-5 max-w-xl text-sm leading-7 text-slate-400 md:text-[15px]">
            Explore sales insights, run natural language queries and
            understand what your AI agents are doing ? all in one place.
          </p>

          <button
            onClick={() => onNavigate("workspace")}
            className="mt-7 inline-flex items-center gap-3 rounded-lg border border-violet-300/20 bg-violet-500/[0.16] px-5 py-3 text-sm font-semibold text-violet-100 transition duration-200 hover:border-violet-300/40 hover:bg-violet-500/25"
          >
            <MessageSquare size={17} />
            Open AI Workspace
            <ArrowUpRight size={16} />
          </button>
        </div>

        <div className="pointer-events-none absolute -right-12 top-1/2 hidden h-72 w-72 -translate-y-1/2 items-center justify-center md:flex">
          <div className="absolute h-64 w-64 rounded-full border border-violet-300/[0.09]" />
          <div className="absolute h-48 w-48 rounded-full border border-violet-300/[0.12]" />
          <div className="absolute h-32 w-32 rounded-full border border-violet-300/[0.16]" />
          <div className="flex h-20 w-20 items-center justify-center rounded-2xl border border-violet-200/20 bg-[#211936]/90 shadow-[0_0_55px_rgba(124,83,190,0.2)]">
            <Bot size={38} strokeWidth={1.35} className="text-violet-200" />
          </div>
          <span className="absolute right-[5.3rem] top-12 h-2 w-2 rounded-full bg-violet-300/80" />
          <span className="absolute bottom-14 left-12 h-1.5 w-1.5 rounded-full bg-violet-200/70" />
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          label="Total Revenue"
          value={compactMoney(analytics.revenue)}
          change="Live data"
          icon={BarChart3}
          accent="text-violet-200 bg-violet-400"
          loading={loading}
        />

        <MetricCard
          label="Orders"
          value={analytics.transactions.toLocaleString("en-IN")}
          change="Live data"
          icon={Database}
          accent="text-purple-300 bg-purple-400"
          loading={loading}
        />

        <MetricCard
          label="Units Sold"
          value={analytics.units.toLocaleString("en-IN")}
          change="Live data"
          icon={Activity}
          accent="text-fuchsia-300 bg-fuchsia-400"
          loading={loading}
        />

        <MetricCard
          label="Avg. Order Value"
          value={compactMoney(analytics.average)}
          change="Live data"
          icon={Zap}
          accent="text-indigo-300 bg-indigo-400"
          loading={loading}
        />
      </div>

      <div className="grid gap-5 xl:grid-cols-[1.65fr_0.95fr]">
        <Panel className="p-6">
          <SectionHeading
            title="Revenue Overview"
            subtitle="Revenue trend returned by your analytics API"
            action={
              <span className="rounded-lg border border-white/10 px-3 py-2 text-xs text-slate-400">
                API data
              </span>
            }
          />

          <div className="h-[290px]">
            {monthlyData.length ? (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={monthlyData}>
                  <defs>
                    <linearGradient
                      id="revenueGradient"
                      x1="0"
                      y1="0"
                      x2="0"
                      y2="1"
                    >
                      <stop
                        offset="0%"
                        stopColor="#9b7bff"
                        stopOpacity={0.3}
                      />
                      <stop
                        offset="95%"
                        stopColor="#9b7bff"
                        stopOpacity={0}
                      />
                    </linearGradient>
                  </defs>

                  <CartesianGrid stroke="#ffffff0b" vertical={false} />
                  <XAxis
                    dataKey="month"
                    stroke="#94a3b8"
                    tickLine={false}
                    axisLine={false}
                    fontSize={11}
                    interval={5}
                    minTickGap={24}
                  />
                  <YAxis
                    stroke="#64748b"
                    tickLine={false}
                    axisLine={false}
                    fontSize={11}
                    tickFormatter={compactMoney}
                  />
                  <Tooltip content={<ChartTooltip />} />
                  <Area
                    type="monotone"
                    dataKey="revenue"
                    stroke="#a78bfa"
                    strokeWidth={3}
                    fill="url(#revenueGradient)"
                    activeDot={{ r: 5, fill: "#c4b5fd" }}
                  />
                </AreaChart>
              </ResponsiveContainer>
            ) : (
              <EmptyChart message="Monthly revenue data is not available." />
            )}
          </div>
        </Panel>

        <Panel className="p-6">
          <SectionHeading
            title="Product Performance"
            subtitle="Revenue by product"
          />

          {productData.length ? (
            <div className="space-y-6">
              {topProducts.map((product, index) => {
                const max = Math.max(
                  ...topProducts.map((item) => item.revenue),
                  1
                );

                return (
                  <div key={product.name}>
                    <div className="mb-2 flex justify-between gap-3 text-sm">
                      <span className="text-slate-300">{product.name}</span>
                      <span className="font-semibold text-white">
                        {compactMoney(product.revenue)}
                      </span>
                    </div>

                    <div className="h-2 overflow-hidden rounded-full bg-white/[0.06]">
                      <motion.div
                        initial={{ width: 0 }}
                        animate={{
                          width: `${(product.revenue / max) * 100}%`,
                        }}
                        transition={{
                          duration: 0.8,
                          delay: index * 0.1,
                        }}
                        className="h-full rounded-full"
                        style={{
                          background: COLORS[index % COLORS.length],
                        }}
                      />
                    </div>
                  </div>
                );
              })}

              <div className="flex justify-between border-t border-white/[0.07] pt-4 text-xs text-slate-500">
                <span>{productData.length > topProducts.length
                  ? `Top ${topProducts.length} of ${productData.length} products`
                  : `${productData.length} products`}</span>
                <span>{analytics.units} units sold</span>
              </div>
            </div>
          ) : (
            <EmptyChart message="Product breakdown is not available." />
          )}
        </Panel>
      </div>

      <div className="grid gap-5 xl:grid-cols-2">
        <AgentArchitecture onNavigate={onNavigate} compact />

        <Panel className="p-6">
          <SectionHeading
            title="Quick Queries"
            subtitle="Explore your sales data using natural language"
          />

          <div className="space-y-3">
            {QUICK_PROMPTS.slice(0, 3).map((prompt) => (
              <button
                key={prompt}
                onClick={() => onNavigate("workspace", prompt)}
                className="group flex w-full items-center justify-between rounded-xl border border-white/[0.07] bg-white/[0.025] px-4 py-4 text-left text-sm text-slate-300 transition hover:border-violet-400/30 hover:bg-violet-500/[0.07] hover:text-white"
              >
                {prompt}
                <ArrowUpRight
                  size={16}
                  className="text-violet-300 transition group-hover:-translate-y-0.5 group-hover:translate-x-0.5"
                />
              </button>
            ))}
          </div>
        </Panel>
      </div>
    </div>
  );
}


function parseAssistantPayload(result) {
  // Backend can return either a nested response or a flat response.
  let payload = result?.response ?? result ?? {};

  // Handle JSON-string responses if the backend returns them.
  if (typeof payload === "string") {
    try {
      payload = JSON.parse(payload);
    } catch {
      payload = { answer: payload };
    }
  }

  // Handle JSON stored inside the answer field.
  if (typeof payload.answer === "string") {
    try {
      const parsed = JSON.parse(payload.answer);

      if (
        parsed &&
        typeof parsed === "object" &&
        (
          "answer" in parsed ||
          "data" in parsed ||
          "metadata" in parsed
        )
      ) {
        payload = { ...payload, ...parsed };
      }
    } catch {
      // Keep normal natural-language answers unchanged.
    }
  }

  const answer =
    payload.answer ??
    payload.message ??
    payload.result ??
    payload.output ??
    "The request completed, but the backend did not return an answer field.";

  return {
    answer:
      typeof answer === "string"
        ? answer
        : answer && typeof answer === "object" && answer.answer
          ? String(answer.answer)
          : JSON.stringify(answer, null, 2),

    data: Array.isArray(payload.data) ? payload.data : [],
    metadata: payload.metadata || {},
    raw: payload,
  };
}


function displayCell(value) {
  if (value === null || value === undefined) return "—";

  if (typeof value === "number") {
    return Number.isFinite(value)
      ? value.toLocaleString("en-IN")
      : String(value);
  }

  if (typeof value === "object") return JSON.stringify(value);

  return String(value);
}

function StructuredResultTable({ rows }) {
  if (!rows?.length) return null;

  const columns = [
    ...new Set(
      rows.flatMap((row) =>
        row && typeof row === "object" ? Object.keys(row) : []
      )
    ),
  ];

  if (!columns.length) return null;

  return (
    <div className="mt-4 overflow-hidden rounded-xl border border-white/[0.08]">
      <div className="flex items-center justify-between border-b border-white/[0.07] bg-white/[0.025] px-4 py-3">
        <span className="text-xs font-semibold text-slate-200">
          Query results
        </span>
        <span className="text-[10px] text-slate-500">
          {rows.length} {rows.length === 1 ? "record" : "records"}
        </span>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full min-w-[280px] text-left text-xs">
          <thead className="bg-white/[0.025] text-slate-500">
            <tr>
              {columns.map((column) => (
                <th
                  key={column}
                  className="px-4 py-3 font-medium capitalize"
                >
                  {column.replaceAll("_", " ")}
                </th>
              ))}
            </tr>
          </thead>

          <tbody>
            {rows.map((row, index) => (
              <tr
                key={index}
                className="border-t border-white/[0.06] text-slate-300"
              >
                {columns.map((column) => (
                  <td key={column} className="px-4 py-3">
                    {displayCell(row?.[column])}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function MonthlyAnalyticsReport({
  rows,
  totalRevenue,
  totalUnits,
  totalTransactions,
}) {
  const numberFormat = new Intl.NumberFormat("en-IN", {
    maximumFractionDigits: 0,
  });

  const monthLabel = (value) => {
    const match = String(value ?? "").match(/^(\d{4})-(\d{2})$/);
    if (!match) return String(value ?? "N/A");

    const date = new Date(Number(match[1]), Number(match[2]) - 1, 1);
    return date.toLocaleDateString("en-IN", {
      month: "short",
      year: "numeric",
    });
  };

  const averageKey = [
    "average_transaction_value",
    "avg_transaction_value",
    "average_order_value",
  ].find((key) => rows.some((row) => row?.[key] !== undefined));

  const metrics = [
    {
      label: "Total Revenue",
      value: money(totalRevenue),
      detail: "Across all reported months",
      color: "text-violet-200",
    },
    {
      label: "Units Sold",
      value: numberFormat.format(totalUnits),
      detail: "Total units sold",
      color: "text-cyan-200",
    },
    {
      label: "Transactions",
      value: numberFormat.format(totalTransactions),
      detail: "Completed sales records",
      color: "text-emerald-200",
    },
    {
      label: "Reporting Period",
      value: `${rows.length} months`,
      detail: "Monthly performance",
      color: "text-amber-200",
    },
  ];

  return (
    <div className="mt-4 space-y-4">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {metrics.map((metric) => (
          <div
            key={metric.label}
            className="rounded-xl border border-violet-400/15 bg-gradient-to-br from-violet-500/[0.10] to-cyan-500/[0.04] p-4"
          >
            <p className="text-[10px] font-semibold uppercase tracking-[0.15em] text-slate-500">
              {metric.label}
            </p>
            <p className={`mt-2 text-xl font-bold tracking-tight ${metric.color}`}>
              {metric.value}
            </p>
            <p className="mt-1 text-[11px] text-slate-500">
              {metric.detail}
            </p>
          </div>
        ))}
      </div>

      <div className="overflow-hidden rounded-xl border border-white/[0.08]">
        <div className="flex items-center justify-between border-b border-white/[0.07] bg-white/[0.025] px-4 py-3">
          <span className="text-xs font-semibold text-slate-200">
            Monthly Performance
          </span>
          <span className="text-[10px] text-slate-500">
            {rows.length} reporting periods
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full min-w-[520px] text-left text-xs">
            <thead className="bg-white/[0.025] text-slate-500">
              <tr>
                <th className="px-4 py-3 font-medium">Month</th>
                <th className="px-4 py-3 text-right font-medium">Revenue</th>
                <th className="px-4 py-3 text-right font-medium">Units Sold</th>
                <th className="px-4 py-3 text-right font-medium">Transactions</th>
                <th className="px-4 py-3 text-right font-medium">
                  Avg. Transaction Value
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row, index) => {
                const revenue = Number(row.revenue ?? 0);
                const transactions = Number(row.total_transactions ?? 0);
                const average = averageKey
                  ? Number(row[averageKey] ?? 0)
                  : transactions > 0
                    ? revenue / transactions
                    : 0;

                return (
                  <tr
                    key={`${row.month}-${index}`}
                    className="border-t border-white/[0.06] text-slate-300 transition hover:bg-white/[0.025]"
                  >
                    <td className="whitespace-nowrap px-4 py-3 font-medium text-white">
                      {monthLabel(row.month)}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-right font-semibold text-violet-200">
                      {money(revenue)}
                    </td>
                    <td className="px-4 py-3 text-right">
                      {numberFormat.format(Number(row.units_sold ?? 0))}
                    </td>
                    <td className="px-4 py-3 text-right">
                      {numberFormat.format(transactions)}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-right">
                      {money(average)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
function AssistantResponse({ item }) {
  const [copied, setCopied] = useState(false);

  const metadata = item.metadata || {};
  const rows = Array.isArray(item.data) ? item.data : [];
  const agent = metadata.agent;
  const sql = metadata.generated_sql;
  const firstRow = rows[0];

  // Monthly breakdown detection and aggregate totals
  const isMonthlyBreakdown =
    rows.length > 0 &&
    rows.every(
      (row) =>
        row &&
        typeof row === "object" &&
        "month" in row &&
        "units_sold" in row &&
        "revenue" in row
    );

  const monthlyTotalRevenue = isMonthlyBreakdown
    ? rows.reduce((sum, row) => sum + Number(row.revenue || 0), 0)
    : 0;

  const monthlyTotalUnits = isMonthlyBreakdown
    ? rows.reduce((sum, row) => sum + Number(row.units_sold || 0), 0)
    : 0;

  const monthlyTotalTransactions = isMonthlyBreakdown
    ? rows.reduce(
        (sum, row) => sum + Number(row.total_transactions || 0),
        0
      )
    : 0;


const responseLines = String(item.content || "").split(/\r?\n/);

const sectionHeadings = [
  "Key Findings",
  "Month-over-Month Comparison",
  "Business Risks",
  "Recommendations",
];

const responseSections = [];
let introLines = [];
let currentSection = null;

responseLines.forEach((line) => {
  const heading = sectionHeadings.find(
    (name) => line.trim().replace(/:$/, "") === name
  );

  if (heading) {
    currentSection = {
      title: heading,
      items: [],
    };

    responseSections.push(currentSection);
    return;
  }

  if (currentSection) {
    if (line.trim()) {
      currentSection.items.push(
        line.replace(/^\s*[-•]\s*/, "").trim()
      );
    }
  } else if (line.trim()) {
    introLines.push(line.trim());
  }
});

const hasStructuredSections = responseSections.length > 0;


  const revenueEntry =
    !isMonthlyBreakdown &&
    firstRow &&
    Object.entries(firstRow).find(
      ([key, value]) =>
        /revenue|sales|amount/i.test(key) &&
        typeof value === "number"
    );

  const primaryValue = isMonthlyBreakdown
    ? monthlyTotalRevenue
    : revenueEntry?.[1];

  const primaryLabel = isMonthlyBreakdown
    ? "Total Revenue"
    : revenueEntry?.[0]?.replaceAll("_", " ");
  const copySql = async () => {
    if (!sql) return;

    try {
      await navigator.clipboard.writeText(sql);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div className="w-full max-w-[min(100%,760px)] overflow-hidden rounded-2xl rounded-tl-sm border border-white/[0.08] bg-[#111728] shadow-[0_12px_40px_rgba(0,0,0,0.16)]">
      <div className="flex flex-wrap items-center gap-2 border-b border-white/[0.07] px-5 py-3">
        <div className="grid h-7 w-7 place-items-center rounded-lg bg-violet-500/15 text-violet-300">
          <Sparkles size={15} />
        </div>

        <span className="text-xs font-semibold tracking-wide text-white">
          ORCHESTRAI
        </span>

        <span className="ml-auto flex items-center gap-1.5 text-[10px] text-emerald-400">
          <CheckCircle2 size={12} />
          Response received
        </span>

        {agent && (
          <span className="rounded-full border border-violet-400/20 bg-violet-400/[0.08] px-2.5 py-1 text-[10px] font-medium text-violet-200">
            {String(agent).replaceAll("_", " ")}
          </span>
        )}
      </div>

      <div className="p-5">

{hasStructuredSections ? (
  <div className="space-y-4">
    {introLines.length > 0 && (
      <div className="rounded-xl border border-violet-400/15 bg-violet-500/[0.06] p-4">
        <div className="mb-2 flex items-center gap-2">
          <Sparkles size={14} className="text-violet-300" />
          <span className="text-[10px] font-semibold uppercase tracking-[0.15em] text-violet-300">
            Executive Summary
          </span>
        </div>

        {introLines.map((line, index) => (
          <p
            key={index}
            className="text-sm leading-7 text-slate-200"
          >
            {line}
          </p>
        ))}
      </div>
    )}

    {responseSections.map((section) => {
      const isRisk = section.title === "Business Risks";
      const isRecommendation =
        section.title === "Recommendations";

      return (
        <div
          key={section.title}
          className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-4"
        >
          <div className="mb-3 flex items-center gap-2">
            <span
              className={`h-2 w-2 rounded-full ${
                isRisk
                  ? "bg-amber-400"
                  : isRecommendation
                    ? "bg-emerald-400"
                    : "bg-cyan-400"
              }`}
            />

            <h3 className="text-xs font-semibold uppercase tracking-[0.12em] text-white">
              {section.title}
            </h3>
          </div>

          {section.title === "Month-over-Month Comparison" ? (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[520px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-white/10 text-slate-400">
                    {section.items
                      .filter((line) => line.includes("|"))
                      .slice(0, 1)
                      .flatMap((line) => line.split("|").map((cell) => cell.trim()))
                      .map((heading, index) => (
                        <th key={index} className="px-3 py-3 font-semibold">
                          {heading}
                        </th>
                      ))}
                  </tr>
                </thead>
                <tbody>
                  {section.items
                    .filter((line) => line.includes("|"))
                    .slice(1)
                    .filter((line) => !/^\s*[-:| ]+\s*$/.test(line))
                    .map((line, rowIndex) => (
                      <tr
                        key={rowIndex}
                        className="border-b border-white/[0.06] text-slate-300"
                      >
                        {line.split("|").map((cell, cellIndex) => (
                          <td key={cellIndex} className="whitespace-nowrap px-3 py-3">
                            {cell.trim()}
                          </td>
                        ))}
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          ) : (
            <ul className="space-y-2.5">
              {section.items.map((item, index) => (
                <li
                  key={index}
                  className="flex gap-2.5 text-sm leading-6 text-slate-300"
                >
                  <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-violet-400" />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      );
    })}
  </div>
) : (
  <p className="whitespace-pre-wrap break-words text-sm leading-7 text-slate-200">
    {item.content}
  </p>
)}
        {isMonthlyBreakdown ? (
          <MonthlyAnalyticsReport
            rows={rows}
            totalRevenue={monthlyTotalRevenue}
            totalUnits={monthlyTotalUnits}
            totalTransactions={monthlyTotalTransactions}
          />
        ) : primaryValue !== undefined && (
          <div className="mt-4 rounded-xl border border-violet-400/15 bg-gradient-to-br from-violet-500/[0.10] to-cyan-500/[0.04] p-4">
            <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-slate-500">
              {primaryLabel || "Key result"}
            </p>

            <p className="mt-2 text-2xl font-bold tracking-tight text-white">
              {money(primaryValue)}
            </p>

            {isMonthlyBreakdown ? (
              <>
                <p className="mt-1 text-xs text-violet-200">
                  {rows.length} months
                </p>
                <p className="mt-1 text-xs text-violet-200">
                  Total Units Sold: {displayCell(monthlyTotalUnits)}
                </p>
                <p className="mt-1 text-xs text-violet-200">
                  Total Transactions: {displayCell(monthlyTotalTransactions)}
                </p>
              </>
            ) : (
              firstRow &&
              Object.entries(firstRow)
                .filter(([key]) => !/revenue|sales|amount|total/i.test(key))
                .map(([key, value]) => (
                  <p key={key} className="mt-1 text-xs text-violet-200">
                    {key.replaceAll("_", " ")}: {displayCell(value)}
                  </p>
                ))
            )}
          </div>
        )}
        <StructuredResultTable rows={isMonthlyBreakdown ? [] : rows} />

        {sql && (
          <details className="mt-4 overflow-hidden rounded-xl border border-white/[0.08] bg-[#0b1020]">
            <summary className="flex cursor-pointer list-none items-center gap-2 px-4 py-3 text-xs font-medium text-slate-300 marker:hidden">
              <Code2 size={15} className="text-violet-300" />
              Generated SQL
              <ChevronDown size={14} className="ml-auto text-slate-500" />
            </summary>

            <div className="border-t border-white/[0.07]">
              <div className="flex items-center justify-between px-4 py-2">
                <span className="text-[10px] text-slate-500">
                  Read-only query
                </span>

                <button
                  type="button"
                  onClick={copySql}
                  className="inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-[10px] text-slate-400 transition hover:bg-white/[0.06] hover:text-white"
                >
                  {copied ? <Check size={12} /> : <Copy size={12} />}
                  {copied ? "Copied" : "Copy"}
                </button>
              </div>

              <pre className="overflow-x-auto px-4 pb-4 text-xs leading-6 text-cyan-200">
                <code>{sql}</code>
              </pre>
            </div>
          </details>
        )}

        {metadata.total_records !== undefined && (
          <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-white/[0.06] pt-3 text-[10px] text-slate-500">
            <span>
              {metadata.total_records}{" "}
              {Number(metadata.total_records) === 1 ? "record" : "records"}{" "}
              returned
            </span>
            {agent && (
              <span>
                Executed by {String(agent).replaceAll("_", " ")}
              </span>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

function ChatPage({ initialPrompt, onPromptConsumed }) {
  const [message, setMessage] = useState("");
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(false);
  const [conversationId, setConversationId] = useState(null);
  const [error, setError] = useState("");

  const bottomRef = useRef(null);
  const inputRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  const sendMessage = async (text) => {
    const question = (text || message).trim();

    if (!question || loading) return;

    setError("");
    setMessage("");

    setMessages((previous) => [
      ...previous,
      { role: "user", content: question },
    ]);

    setLoading(true);

    try {
      const payload = { message: question };

      if (conversationId) {
        payload.conversation_id = conversationId;
      }

      const response = await api.post("/chat", payload);
      const result = response.data || {};

      if (result.conversation_id) {
        setConversationId(result.conversation_id);
      }

      const parsed = parseAssistantPayload(result);

      setMessages((previous) => [
        ...previous,
        {
          role: "assistant",
          content: parsed.answer,
          data: parsed.data,
          metadata: parsed.metadata,
          raw: parsed.raw,
        },
      ]);
    } catch (err) {
      const detail =
        err.response?.data?.detail ||
        err.response?.data?.message ||
        err.message ||
        "Unable to connect to the backend.";

      setError(
        `${detail} Check that your FastAPI backend is running and CORS allows this frontend.`
      );
    } finally {
      setLoading(false);
      inputRef.current?.focus();
    }
  };

  useEffect(() => {
    if (!initialPrompt) return;

    sendMessage(initialPrompt);
    onPromptConsumed?.();
  }, [initialPrompt]);

  const resetChat = () => {
    setMessages([]);
    setConversationId(null);
    setError("");
    setMessage("");
  };

  return (
    <div className="mx-auto flex min-h-[calc(100vh-135px)] max-w-5xl flex-col">
      <div className="mb-8 text-center">
        <div className="mx-auto mb-4 grid h-12 w-12 place-items-center rounded-2xl border border-violet-400/20 bg-violet-500/10 text-violet-300">
          <Sparkles size={23} />
        </div>

        <h2 className="text-2xl font-bold tracking-tight text-white md:text-3xl">
          What would you like to know?
        </h2>

        <p className="mx-auto mt-3 max-w-xl text-sm leading-6 text-slate-500">
          Ask questions about sales, products, customer states and warehouse states. Your multi-agent
          system will coordinate the analysis.
        </p>
      </div>

      {messages.length === 0 && (
        <div className="mb-8 grid gap-3 sm:grid-cols-2">
          {QUICK_PROMPTS.map((prompt) => (
            <button
              key={prompt}
              onClick={() => sendMessage(prompt)}
              className="group flex min-h-[76px] items-center gap-3 rounded-2xl border border-white/[0.07] bg-[#101525] p-4 text-left text-sm text-slate-300 transition hover:-translate-y-0.5 hover:border-violet-400/30 hover:bg-violet-500/[0.06]"
            >
              <Sparkles size={17} className="shrink-0 text-violet-300" />
              <span className="flex-1">{prompt}</span>
              <ArrowUpRight
                size={16}
                className="text-slate-600 transition group-hover:text-violet-300"
              />
            </button>
          ))}
        </div>
      )}

      <div className="flex-1 space-y-5">
        <AnimatePresence initial={false}>
          {messages.map((item, index) => (
            <motion.div
              key={`${index}-${item.role}`}
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              className={`flex gap-3 ${
                item.role === "user" ? "justify-end" : "justify-start"
              }`}
            >
              {item.role === "assistant" && (
                <div className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-violet-500/15 text-violet-300">
                  <Bot size={19} />
                </div>
              )}

              {item.role === "user" ? (
                <div className="max-w-[85%] rounded-2xl rounded-tr-sm border border-violet-400/20 bg-violet-500/[0.16] px-5 py-4 text-sm leading-7 text-violet-50">
                  <p className="whitespace-pre-wrap break-words">
                    {item.content}
                  </p>
                </div>
              ) : (
                <AssistantResponse item={item} />
              )}

              {item.role === "user" && (
                <div className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-gradient-to-br from-cyan-400 to-violet-500 text-[10px] font-bold text-white">
                  KJ
                </div>
              )}
            </motion.div>
          ))}
        </AnimatePresence>

        {loading && (
          <div className="flex items-center gap-3">
            <div className="grid h-9 w-9 place-items-center rounded-xl bg-violet-500/15 text-violet-300">
              <Bot size={19} />
            </div>

            <div className="flex items-center gap-2 rounded-2xl border border-white/[0.07] bg-[#111728] px-5 py-4 text-xs text-slate-400">
              <LoaderCircle
                size={15}
                className="animate-spin text-violet-300"
              />
              Coordinating agents and analysing your data...
            </div>
          </div>
        )}

        {error && (
          <div className="rounded-xl border border-red-400/20 bg-red-500/[0.07] p-4 text-xs leading-6 text-red-300">
            {error}
          </div>
        )}

        <div ref={bottomRef} />
      </div>

      <div className="sticky bottom-4 mt-8 rounded-2xl border border-violet-400/20 bg-[#111728] p-3 shadow-2xl shadow-black/20">
        <form
          onSubmit={(event) => {
            event.preventDefault();
            sendMessage();
          }}
        >
          <textarea
            ref={inputRef}
            rows={2}
            value={message}
            onChange={(event) => setMessage(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                sendMessage();
              }
            }}
            placeholder="Ask anything about your sales data..."
            className="max-h-36 min-h-[55px] w-full resize-y bg-transparent px-3 py-2 text-sm text-white outline-none placeholder:text-slate-600"
          />

          <div className="flex items-center justify-between border-t border-white/[0.06] px-2 pt-3">
            <div className="flex items-center gap-2 text-[11px] text-slate-500">
              <Zap size={14} className="text-violet-300" />
              Powered by Multi-Agent Orchestration
            </div>

            <button
              type="submit"
              disabled={!message.trim() || loading}
              className="grid h-10 w-10 place-items-center rounded-xl bg-gradient-to-br from-violet-600 to-purple-500 text-white transition hover:scale-105 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <Send size={17} />
            </button>
          </div>
        </form>
      </div>

      {messages.length > 0 && (
        <button
          onClick={resetChat}
          className="mx-auto mt-4 text-xs text-slate-500 transition hover:text-violet-300"
        >
          <Plus size={13} className="mr-1 inline" />
          Start a new conversation
        </button>
      )}

      <p className="mt-4 text-center text-[10px] text-slate-600">
        AI-generated responses should be checked before making business
        decisions.
      </p>
    </div>
  );
}

// --------------------------------------------------
// ANALYTICS PAGE WITH INTERACTIVE FILTERS
// --------------------------------------------------

function AnalyticsPage({
  analytics,
  loading,
  filters,
  setFilters,
  onApply,
  onReset,
}) {
  const bestRevenueMonth = analytics.monthly.reduce(
    (best, month) =>
      !best || month.revenue > best.revenue ? month : best,
    null
  );

  const bestUnitsMonth = analytics.monthly.reduce(
    (best, month) => (!best || month.units > best.units ? month : best),
    null
  );

  const topProduct = analytics.products.reduce(
    (best, product) =>
      !best || Number(product.revenue) > Number(best.revenue)
        ? product
        : best,
    null
  );

  return (
    <div>
      <SectionHeading
        title="Sales Analytics"
        subtitle="Explore revenue and product performance from your sales database."
        action={
          <span
            className={`rounded-lg border px-3 py-2 text-xs ${
              loading
                ? "border-amber-400/20 text-amber-300"
                : "border-emerald-400/20 text-emerald-300"
            }`}
          >
            {loading ? "Loading..." : "API connected"}
          </span>
        }
      />

      {/* FILTER PANEL */}
      <Panel className="mb-5 p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold text-white">
              Analytics Filters
            </h3>
            <p className="mt-1 text-xs text-slate-500">
              Filter sales by date, product, customer state and warehouse state.
            </p>
          </div>

          <button
            type="button"
            onClick={onReset}
            disabled={loading}
            className="text-xs text-slate-400 transition hover:text-white disabled:opacity-50"
          >
            Reset filters
          </button>
        </div>

        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
          <div>
            <label className="mb-2 block text-xs text-slate-400">
              Date Range
            </label>

            <select
              value={filters.range}
              onChange={(event) =>
                setFilters((previous) => ({
                  ...previous,
                  range: event.target.value,
                }))
              }
              className="w-full rounded-xl border border-white/10 bg-[#171d30] px-3 py-3 text-sm text-white outline-none focus:border-violet-400/50"
            >
              <option value="all">All Time</option>
              <option value="30d">Last 30 Days</option>
              <option value="3m">Last 3 Months</option>
              <option value="6m">Last 6 Months</option>
            </select>
          </div>

          <div>
            <label className="mb-2 block text-xs text-slate-400">
              Product
            </label>

            <select
              value={filters.product}
              onChange={(event) =>
                setFilters((previous) => ({
                  ...previous,
                  product: event.target.value,
                }))
              }
              className="w-full rounded-xl border border-white/10 bg-[#171d30] px-3 py-3 text-sm text-white outline-none focus:border-violet-400/50"
            >
              <option value="">All Products</option>
              {analytics.products.map((product) => (
                <option key={product.name} value={product.name}>
                  {product.name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="mb-2 block text-xs text-slate-400">
              Customer State
            </label>
            <input
              type="text"
              value={filters.customerState}
              onChange={(event) =>
                setFilters((previous) => ({
                  ...previous,
                  customerState: event.target.value,
                }))
              }
              placeholder="All customer states"
              className="w-full rounded-xl border border-white/10 bg-[#171d30] px-3 py-3 text-sm text-white outline-none focus:border-violet-400/50"
            />
          </div>

          <div>
            <label className="mb-2 block text-xs text-slate-400">
              Warehouse State
            </label>
            <input
              type="text"
              value={filters.warehouseState}
              onChange={(event) =>
                setFilters((previous) => ({
                  ...previous,
                  warehouseState: event.target.value,
                }))
              }
              placeholder="All warehouse states"
              className="w-full rounded-xl border border-white/10 bg-[#171d30] px-3 py-3 text-sm text-white outline-none focus:border-violet-400/50"
            />
          </div>

          <div className="flex items-end">
            <button
              type="button"
              onClick={onApply}
              disabled={loading}
              className="w-full rounded-xl bg-gradient-to-r from-violet-600 to-purple-500 px-4 py-3 text-sm font-semibold text-white transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {loading ? "Loading..." : "Apply Filters"}
            </button>
          </div>
        </div>
      </Panel>

      {/* MAIN METRICS */}
      <div className="mb-5 grid gap-4 sm:grid-cols-3">
        <MetricCard
          label="Total Revenue"
          value={compactMoney(analytics.revenue)}
          change="Filtered data"
          icon={BarChart3}
          accent="text-violet-300 bg-violet-400"
          loading={loading}
        />

        <MetricCard
          label="Transactions"
          value={analytics.transactions.toLocaleString("en-IN")}
          change="Filtered data"
          icon={Database}
          accent="text-cyan-300 bg-cyan-400"
          loading={loading}
        />

        <MetricCard
          label="Units Sold"
          value={analytics.units.toLocaleString("en-IN")}
          change="Filtered data"
          icon={Activity}
          accent="text-emerald-300 bg-emerald-400"
          loading={loading}
        />
      </div>

      {/* BUSINESS INSIGHTS SUMMARY */}
      {(bestRevenueMonth || bestUnitsMonth || topProduct) && (
        <Panel className="mb-5 px-5 py-4">
          <div className="mb-4">
            <h3 className="text-sm font-semibold text-white">
              Business Insights
            </h3>
            <p className="mt-1 text-xs text-slate-500">
              Key performance highlights from the selected filters.
            </p>
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <div className="border-l-2 border-violet-400 pl-3">
              <p className="text-xs text-slate-500">Peak Revenue Month</p>
              <p className="mt-1 text-sm font-semibold text-white">
                {bestRevenueMonth?.month || "—"}
              </p>
              <p className="mt-1 text-xs font-medium text-violet-300">
                {bestRevenueMonth ? compactMoney(bestRevenueMonth.revenue) : "No data"}
              </p>
            </div>

            <div className="border-l-2 border-cyan-400 pl-3">
              <p className="text-xs text-slate-500">Peak Units Month</p>
              <p className="mt-1 text-sm font-semibold text-white">
                {bestUnitsMonth?.month || "—"}
              </p>
              <p className="mt-1 text-xs font-medium text-cyan-300">
                {bestUnitsMonth
                  ? `${Number(bestUnitsMonth.units).toLocaleString("en-IN")} units`
                  : "No data"}
              </p>
            </div>

            <div className="border-l-2 border-emerald-400 pl-3">
              <p className="text-xs text-slate-500">Top Product</p>
              <p className="mt-1 text-sm font-semibold text-white">
                {topProduct?.name || "—"}
              </p>
              <p className="mt-1 text-xs font-medium text-emerald-300">
                {topProduct ? compactMoney(topProduct.revenue) : "No data"}
              </p>
            </div>
          </div>
        </Panel>
      )}
        {/* BUSINESS INSIGHTS */}
        {analytics.insights?.length > 0 && (
          <Panel className="mb-5 p-6">
            <SectionHeading
              title="Analysis & Recommendations"
              subtitle="Data-driven observations and recommendations based on the selected filters."
            />

            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {analytics.insights.map((insight, index) => {
                const cardStyle =
                  insight.type === "recommendation"
                    ? "border-amber-400/20 bg-amber-400/[0.04]"
                    : insight.type === "comparison"
                      ? "border-cyan-400/20 bg-cyan-400/[0.04]"
                      : insight.type === "product"
                        ? "border-violet-400/20 bg-violet-400/[0.04]"
                        : ["customer_state", "warehouse_state"].includes(insight.type)
                          ? "border-emerald-400/20 bg-emerald-400/[0.04]"
                          : "border-white/10 bg-white/[0.02]";

                return (
                  <div
                    key={`${insight.title || "insight"}-${index}`}
                    className={`rounded-xl border p-4 ${cardStyle}`}
                  >
                    <h4 className="text-sm font-semibold text-white">
                      {insight.title || "Business Insight"}
                    </h4>

                    <p className="mt-2 text-sm leading-6 text-slate-400">
                      {insight.description || insight.message || ""}
                    </p>

                    {insight.value !== null && insight.value !== undefined && (
                      <div className="mt-3 border-t border-white/[0.08] pt-3">
                        <span className="text-xs font-semibold text-violet-300">
                          {typeof insight.value === "number"
                            ? insight.value.toLocaleString("en-IN")
                            : insight.value}
                          {typeof insight.value === "number" &&
                          (insight.title || "").toLowerCase().includes("contribution")
                            ? "%"
                            : ""}
                        </span>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </Panel>
        )}

      {/* CHARTS */}
      <div className="grid gap-5 xl:grid-cols-2">
        <Panel className="p-6">
          <SectionHeading
            title="Monthly Revenue"
            subtitle="Revenue trend by sale month"
          />

          <div className="h-[320px]">
            {analytics.monthly.length ? (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={analytics.monthly}>
                  <defs>
                    <linearGradient
                      id="monthlyGradient"
                      x1="0"
                      y1="0"
                      x2="0"
                      y2="1"
                    >
                      <stop
                        offset="0%"
                        stopColor="#22d3ee"
                        stopOpacity={0.3}
                      />
                      <stop
                        offset="100%"
                        stopColor="#22d3ee"
                        stopOpacity={0}
                      />
                    </linearGradient>
                  </defs>

                  <CartesianGrid stroke="#ffffff0b" vertical={false} />

                  <XAxis
                    dataKey="month"
                    stroke="#94a3b8"
                    tickLine={false}
                    axisLine={false}
                    fontSize={11}
                    interval={5}
                    minTickGap={24}
                  />

                  <YAxis
                    stroke="#64748b"
                    tickLine={false}
                    axisLine={false}
                    fontSize={11}
                    tickFormatter={compactMoney}
                  />

                  <Tooltip content={<ChartTooltip />} />

                  <Area
                    type="monotone"
                    dataKey="revenue"
                    stroke="#28c9e8"
                    strokeWidth={3}
                    fill="url(#monthlyGradient)"
                  />
                </AreaChart>
              </ResponsiveContainer>
            ) : (
              <EmptyChart message="No monthly revenue data for the selected filters." />
            )}
          </div>
        </Panel>

        <Panel className="p-6">
          <SectionHeading
            title="Monthly Units Sold"
            subtitle="Quantity sold in each month"
          />

          <div className="h-[320px]">
            {analytics.monthly.length ? (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={analytics.monthly}
                  margin={{ top: 12, right: 12, left: 0, bottom: 4 }}
                >
                  <CartesianGrid stroke="#ffffff0b" vertical={false} />

                  <XAxis
                    dataKey="month"
                    stroke="#94a3b8"
                    tickLine={false}
                    axisLine={false}
                    fontSize={11}
                    interval={5}
                    minTickGap={24}
                  />

                  <YAxis
                    stroke="#64748b"
                    tickLine={false}
                    axisLine={false}
                    fontSize={11}
                    allowDecimals={false}
                  />

                  <Tooltip
                    formatter={(value, name) => [
                      Number(value).toLocaleString("en-IN"),
                      name === "units" ? "Units sold" : name,
                    ]}
                    contentStyle={{
                      background: "#171d30",
                      border: "1px solid #ffffff18",
                      borderRadius: 12,
                    }}
                    labelStyle={{ color: "#94a3b8" }}
                  />

                  <Bar
                    dataKey="units"
                    name="Units sold"
                    fill="#9b7bff"
                    radius={[7, 7, 0, 0]}
                  />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <EmptyChart message="No monthly units data for the selected filters." />
            )}
          </div>
        </Panel>

        <Panel className="p-6">
          <SectionHeading
            title="Product Revenue"
            subtitle="Revenue comparison by product"
          />

          <div className="h-[400px]">
            {analytics.products.length ? (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={[...analytics.products]
                    .sort((a, b) => b.revenue - a.revenue)
                    .slice(0, 10)}
                  layout="vertical"
                  margin={{ left: 10, right: 10 }}
                >
                  <CartesianGrid stroke="#ffffff0b" horizontal={false} />

                  <XAxis
                    type="number"
                    stroke="#64748b"
                    tickLine={false}
                    axisLine={false}
                    fontSize={10}
                    tickFormatter={compactMoney}
                  />

                  <YAxis
                    type="category"
                    dataKey="name"
                    stroke="#94a3b8"
                    tickLine={false}
                    axisLine={false}
                    fontSize={11}
                    width={75}
                  />

                  <Tooltip content={<ChartTooltip />} />

                  <Bar dataKey="revenue" radius={[0, 7, 7, 0]}>
                    {[...analytics.products]
                      .sort((a, b) => b.revenue - a.revenue)
                      .slice(0, 10)
                      .map((item, index) => (
                      <Cell
                        key={item.name}
                        fill={COLORS[index % COLORS.length]}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <EmptyChart message="No product revenue data for the selected filters." />
            )}
          </div>
        </Panel>

        {/* MONTHLY PERFORMANCE TABLE */}
        <Panel className="p-6 xl:col-span-2">
          <SectionHeading
            title="Monthly Performance"
            subtitle="Revenue, units and transactions by month"
          />

          {analytics.monthly.length ? (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-white/[0.08] text-xs text-slate-500">
                  <tr>
                    <th className="py-4 font-medium">Month</th>
                    <th className="py-4 font-medium">Revenue</th>
                    <th className="py-4 font-medium">Units sold</th>
                    <th className="py-4 font-medium">Transactions</th>
                  </tr>
                </thead>

                <tbody>
                  {analytics.monthly.map((item) => (
                    <tr
                      key={item.month}
                      className="border-b border-white/[0.05] text-slate-300"
                    >
                      <td className="py-4 font-medium text-white">
                        {item.month}
                      </td>
                      <td className="py-4">{money(item.revenue)}</td>
                      <td className="py-4">
                        {item.units.toLocaleString("en-IN")}
                      </td>
                      <td className="py-4">
                        {item.transactions.toLocaleString("en-IN")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyChart message="No monthly performance for the selected filters." />
          )}
        </Panel>

        {/* PRODUCT BREAKDOWN TABLE */}
        <Panel className="p-6 xl:col-span-2">
          <SectionHeading
            title="Product Breakdown"
            subtitle="Sales performance by product"
          />

          {analytics.products.length ? (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-white/[0.08] text-xs text-slate-500">
                  <tr>
                    <th className="py-4 font-medium">Product</th>
                    <th className="py-4 font-medium">Revenue</th>
                    <th className="py-4 font-medium">Units sold</th>
                  </tr>
                </thead>

                <tbody>
                  {analytics.products.map((item) => (
                    <tr
                      key={item.name}
                      className="border-b border-white/[0.05] text-slate-300"
                    >
                      <td className="py-4 font-medium text-white">
                        {item.name}
                      </td>
                      <td className="py-4">{money(item.revenue)}</td>
                      <td className="py-4">{item.units}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyChart message="No product breakdown for the selected filters." />
          )}
        </Panel>

        {/* CUSTOMER-STATE PERFORMANCE */}
        <Panel className="p-6 xl:col-span-2">
          <SectionHeading
            title="Customer-State Performance"
            subtitle="Revenue grouped by customer location"
          />

          {analytics.customerStates.length ? (
            <div className="grid gap-5 md:grid-cols-2">
              <div className="h-[250px]">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={analytics.customerStates}
                      dataKey="revenue"
                      nameKey="name"
                      innerRadius={60}
                      outerRadius={95}
                      paddingAngle={4}
                    >
                      {analytics.customerStates.map((item, index) => (
                        <Cell
                          key={item.name}
                          fill={COLORS[index % COLORS.length]}
                        />
                      ))}
                    </Pie>
                    <Tooltip formatter={(value) => money(value)} />
                  </PieChart>
                </ResponsiveContainer>
              </div>

              <div className="flex flex-col justify-center gap-4">
                {analytics.customerStates.map((item, index) => (
                  <div
                    key={item.name}
                    className="flex items-center justify-between gap-4 text-sm"
                  >
                    <div className="flex items-center gap-3 text-slate-300">
                      <span
                        className="h-2.5 w-2.5 rounded-full"
                        style={{ background: COLORS[index % COLORS.length] }}
                      />
                      {item.name}
                    </div>
                    <span className="font-semibold text-white">
                      {money(item.revenue)}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <EmptyChart message="No customer-state breakdown for the selected filters." />
          )}
        </Panel>

        {/* WAREHOUSE-STATE PERFORMANCE */}
        <Panel className="p-6 xl:col-span-2">
          <SectionHeading
            title="Warehouse-State Performance"
            subtitle="Revenue grouped by fulfilment warehouse location"
          />

          {analytics.warehouseStates.length ? (
            <div className="grid gap-5 md:grid-cols-2">
              <div className="h-[250px]">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={analytics.warehouseStates}
                      dataKey="revenue"
                      nameKey="name"
                      innerRadius={60}
                      outerRadius={95}
                      paddingAngle={4}
                    >
                      {analytics.warehouseStates.map((item, index) => (
                        <Cell
                          key={item.name}
                          fill={COLORS[index % COLORS.length]}
                        />
                      ))}
                    </Pie>
                    <Tooltip formatter={(value) => money(value)} />
                  </PieChart>
                </ResponsiveContainer>
              </div>

              <div className="flex flex-col justify-center gap-4">
                {analytics.warehouseStates.map((item, index) => (
                  <div
                    key={item.name}
                    className="flex items-center justify-between gap-4 text-sm"
                  >
                    <div className="flex items-center gap-3 text-slate-300">
                      <span
                        className="h-2.5 w-2.5 rounded-full"
                        style={{ background: COLORS[index % COLORS.length] }}
                      />
                      {item.name}
                    </div>
                    <span className="font-semibold text-white">
                      {money(item.revenue)}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <EmptyChart message="No warehouse-state breakdown for the selected filters." />
          )}
        </Panel>
      </div>
    </div>
  );
}

// --------------------------------------------------
// AGENT MONITOR
// --------------------------------------------------

function AgentsPage() {
  return (
    <div className="space-y-6">
      <SectionHeading
        title="Agent Monitor"
        subtitle="Explore the components of your multi-agent architecture."
        action={
          <span className="flex items-center gap-2 rounded-full border border-emerald-400/20 bg-emerald-400/[0.06] px-3 py-2 text-xs text-emerald-400">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
            Architecture configured
          </span>
        }
      />

      <Panel className="overflow-hidden p-6 md:p-9">
        <div className="mx-auto max-w-xl text-center">
          <div className="mx-auto grid h-16 w-16 place-items-center rounded-2xl border border-violet-400/20 bg-violet-500/10 text-violet-300 shadow-[0_0_45px_rgba(139,92,246,0.12)]">
            <Network size={29} />
          </div>

          <h3 className="mt-4 text-lg font-semibold text-white">
            Supervisor Agent
          </h3>

          <p className="mt-1 text-sm text-slate-500">
            Orchestrates incoming user requests
          </p>

          <div className="mx-auto mt-6 h-12 w-px bg-gradient-to-b from-violet-400 to-cyan-400" />
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          {AGENTS.slice(1, 5).map((agent) => {
            const Icon = agent.icon;

            return (
              <motion.div
                key={agent.name}
                whileHover={{ y: -3 }}
                className="rounded-2xl border border-white/[0.08] bg-[#151b2d] p-5 transition hover:border-violet-400/25"
              >
                <div className="flex items-center gap-3">
                  <div
                    className={`grid h-12 w-12 place-items-center rounded-xl ${
                      agent.color === "cyan"
                        ? "bg-cyan-400/10 text-cyan-300"
                        : "bg-violet-400/10 text-violet-300"
                    }`}
                  >
                    <Icon size={23} />
                  </div>

                  <div>
                    <h4 className="text-sm font-semibold text-white">
                      {agent.name}
                    </h4>
                    <p className="mt-1 text-xs text-slate-500">
                      {agent.description}
                    </p>
                  </div>
                </div>

                <div className="mt-5 flex items-center gap-2 text-xs text-emerald-400">
                  <CheckCircle2 size={15} />
                  Configured
                </div>
              </motion.div>
            );
          })}
        </div>

        <div className="mx-auto mt-6 h-10 w-px bg-gradient-to-b from-cyan-400 to-violet-400" />

        <div className="mx-auto flex max-w-md items-center justify-center gap-3 rounded-2xl border border-violet-400/15 bg-violet-500/[0.07] p-5">
          <MessageSquare size={22} className="text-violet-300" />

          <div>
            <p className="text-sm font-semibold text-white">
              Response Agent
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Natural language answer generation
            </p>
          </div>

          <CheckCircle2 size={18} className="ml-auto text-emerald-400" />
        </div>
      </Panel>

      <Panel className="p-6">
        <SectionHeading
          title="Infrastructure Components"
          subtitle="Tools and services supporting the orchestration"
        />

        <div className="grid gap-4 md:grid-cols-3">
          {[
            [Cpu, "MCP Server", "Tool communication"],
            [Database, "SQLite Database", "Sales data storage"],
            [Zap, "LLM Providers", "Gemini and Groq"],
          ].map(([Icon, title, description]) => (
            <div
              key={title}
              className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-5"
            >
              <Icon size={22} className="mb-4 text-violet-300" />
              <p className="text-sm font-semibold text-white">{title}</p>
              <p className="mt-1 text-xs text-slate-500">{description}</p>
            </div>
          ))}
        </div>
      </Panel>
    </div>
  );
}

// --------------------------------------------------
// SETTINGS
// --------------------------------------------------

function SettingsPage() {
  const rows = [
    ["Application", "Multi-Agent Orchestrator"],
    ["Frontend", "React + Vite"],
    ["Styling", "Tailwind CSS"],
    ["Backend", "FastAPI"],
    ["Orchestration", "LangGraph"],
    ["Tool Protocol", "Model Context Protocol (MCP)"],
    ["LLM Providers", "Google Gemini / Groq"],
    ["API endpoint", API_URL],
  ];

  return (
    <div>
      <SectionHeading
        title="Settings"
        subtitle="Application configuration and environment"
      />

      <Panel className="divide-y divide-white/[0.06] px-6">
        {rows.map(([label, value]) => (
          <div
            key={label}
            className="flex flex-wrap items-center justify-between gap-3 py-5 text-sm"
          >
            <span className="text-slate-400">{label}</span>
            <span className="max-w-full break-all text-right font-medium text-white">
              {value}
            </span>
          </div>
        ))}
      </Panel>

      <div className="mt-5 flex items-center gap-3 rounded-xl border border-emerald-400/15 bg-emerald-400/[0.04] p-4 text-xs text-emerald-300">
        <ShieldCheck size={18} />
        This interface uses your existing backend. No database or
        orchestration changes are made here.
      </div>
    </div>
  );
}

// --------------------------------------------------
// HELP
// --------------------------------------------------

function HelpPage() {
  return (
    <div>
      <SectionHeading
        title="Help & Support"
        subtitle="Get started with ORCHESTRAI"
      />

      <div className="grid gap-4 md:grid-cols-2">
        {[
          [
            "AI Workspace",
            "Ask questions in natural language. The backend orchestrates the agents and returns an answer.",
          ],
          [
            "Analytics",
            "Explore the sales metrics and breakdowns returned by your analytics API.",
          ],
          [
            "Agent Monitor",
            "Understand the roles of the supervisor, analyst, SQL, MCP and response components.",
          ],
          [
            "API connection",
            "The frontend communicates with your existing FastAPI service through the configured API URL.",
          ],
        ].map(([title, description]) => (
          <Panel key={title} className="p-6">
            <CircleHelp size={21} className="mb-4 text-violet-300" />
            <h3 className="font-semibold text-white">{title}</h3>
            <p className="mt-2 text-sm leading-6 text-slate-500">
              {description}
            </p>
          </Panel>
        ))}
      </div>
    </div>
  );
}

// --------------------------------------------------
// MAIN APP
// --------------------------------------------------

export default function App() {
  const [page, setPage] = useState("overview");
  const [pendingPrompt, setPendingPrompt] = useState("");
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const [analytics, setAnalytics] = useState({
    revenue: 0,
    transactions: 0,
    units: 0,
    average: 0,
    products: [],
    customerStates: [],
    warehouseStates: [],
    monthly: [],
  });

  const [analyticsLoading, setAnalyticsLoading] = useState(true);
  const [analyticsError, setAnalyticsError] = useState("");

  // Selected filter values shown in the controls.
  const [analyticsFilters, setAnalyticsFilters] = useState({
    range: "all",
  product: "",
  customerState: "",
  warehouseState: "",
  });

  // Only applied filters trigger an API request.
  const [appliedAnalyticsFilters, setAppliedAnalyticsFilters] = useState({
    range: "all",
  product: "",
  customerState: "",
  warehouseState: "",
  });

  // Fetch analytics whenever the applied filters change.
  useEffect(() => {
    let active = true;

    const loadAnalytics = async () => {
      setAnalyticsLoading(true);
      setAnalyticsError("");

      try {
        const dateParams = getAnalyticsDateParams(
          appliedAnalyticsFilters.range
        );

        const params = {
          ...dateParams,
          ...(appliedAnalyticsFilters.product
            ? { product: appliedAnalyticsFilters.product }
            : {}),
          ...(appliedAnalyticsFilters.customerState
            ? { customer_state: appliedAnalyticsFilters.customerState }
            : {}),
          ...(appliedAnalyticsFilters.warehouseState
            ? { warehouse_state: appliedAnalyticsFilters.warehouseState }
            : {}),
        };

        const response = await api.get("/analytics/sales-summary", {
          params,
        });

        if (active) {
          setAnalytics(normalizeAnalytics(response.data));
        }
      } catch (error) {
        if (active) {
          setAnalyticsError(
            error.response?.data?.detail ||
              error.message ||
              "Unable to load analytics."
          );
        }
      } finally {
        if (active) {
          setAnalyticsLoading(false);
        }
      }
    };

    loadAnalytics();

    return () => {
      active = false;
    };
  }, [appliedAnalyticsFilters]);

  const navigateTo = (destination, prompt = "") => {
    if (
      destination === "agents" ||
      destination === "workspace" ||
      destination === "overview" ||
      destination === "analytics" ||
      destination === "settings" ||
      destination === "help"
    ) {
      if (destination === "workspace") {
        setPendingPrompt(prompt || "");
      } else {
        setPendingPrompt("");
      }

      setPage(destination);
      setSidebarOpen(false);
    }
  };

  const pageContent = useMemo(() => {
    switch (page) {
      case "workspace":
        return (
          <ChatPage
            initialPrompt={pendingPrompt}
            onPromptConsumed={() => setPendingPrompt("")}
          />
        );

      case "analytics":
        return (
          <AnalyticsPage
            analytics={analytics}
            loading={analyticsLoading}
            filters={analyticsFilters}
            setFilters={setAnalyticsFilters}
            onApply={() => {
              setAppliedAnalyticsFilters({ ...analyticsFilters });
            }}
            onReset={() => {
              const defaults = {
                range: "all",
  product: "",
  customerState: "",
  warehouseState: "",
              };

              setAnalyticsFilters(defaults);
              setAppliedAnalyticsFilters(defaults);
            }}
          />
        );

      case "agents":
        return <AgentsPage />;

      case "settings":
        return <SettingsPage />;

      case "help":
        return <HelpPage />;

      default:
        return (
          <OverviewPage
            analytics={analytics}
            loading={analyticsLoading}
            onNavigate={navigateTo}
          />
        );
    }
  }, [
    page,
    pendingPrompt,
    analytics,
    analyticsLoading,
    analyticsFilters,
  ]);

  return (
    <div className="min-h-screen bg-[#090d19] text-slate-100">
      <Sidebar
        page={page}
        onNavigate={navigateTo}
        open={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
      />

      <div className="min-h-screen lg:pl-[270px]">
        <Topbar
          page={page}
          onMenu={() => setSidebarOpen(true)}
        />

        <main className="mx-auto max-w-[1700px] px-5 py-7 md:px-8 md:py-9">
          <AnimatePresence mode="wait">
            <motion.div
              key={page}
              initial={{ opacity: 0, y: 9 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -7 }}
              transition={{ duration: 0.2 }}
            >
              {pageContent}
            </motion.div>
          </AnimatePresence>

          {analyticsError && (
            <div className="mt-6 rounded-xl border border-amber-400/15 bg-amber-400/[0.05] px-4 py-3 text-xs leading-6 text-amber-200/80">
              Analytics API could not be loaded: {analyticsError}
            </div>
          )}

          <footer className="mt-12 flex flex-wrap items-center justify-between gap-3 border-t border-white/[0.06] pt-5 text-[11px] text-slate-600">
            <span>© 2026 Multi-Agent Orchestrator</span>

            <span className="flex items-center gap-2">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
              ORCHESTRAI · Intelligence Platform
            </span>
          </footer>
        </main>
      </div>
    </div>
  );
}
