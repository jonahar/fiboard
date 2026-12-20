import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Link,
  Outlet,
  createRootRoute,
  createRoute,
  createRouter,
  useNavigate,
} from "@tanstack/react-router";
import { useVirtualizer } from "@tanstack/react-virtual";
import { createContext, useContext, useRef, useState, type ReactNode } from "react";
import { api, type Status, type Transaction, type TreeNode } from "./api";
import { formatMoney, formatUnits, todayIso } from "./format";

const StatusContext = createContext<Status | null>(null);
const useStatus = () => useContext(StatusContext);

type Conversion = "market" | "cost" | "units";
interface ReportSearch {
  conversion?: Conversion;
  currency?: string;
  as_of?: string;
  from?: string;
  to?: string;
  preset?: string;
}
interface JournalSearch {
  account?: string;
  tag?: string;
  from?: string;
  to?: string;
  q?: string;
}

const rootRoute = createRootRoute({ component: Shell });

const indexRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/",
  component: IndexRedirect,
});
const balanceRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/balance-sheet",
  validateSearch: (s: Record<string, unknown>): ReportSearch => s as ReportSearch,
  component: BalanceSheetPage,
});
const incomeRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/income-statement",
  validateSearch: (s: Record<string, unknown>): ReportSearch => s as ReportSearch,
  component: IncomeStatementPage,
});
const journalRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/journal",
  validateSearch: (s: Record<string, unknown>): JournalSearch => s as JournalSearch,
  component: JournalPage,
});

export const router = createRouter({
  routeTree: rootRoute.addChildren([indexRoute, balanceRoute, incomeRoute, journalRoute]),
});

declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router;
  }
}

function IndexRedirect() {
  const status = useStatus();
  const navigate = useNavigate();
  const target = status?.settings.default_page ?? "balance-sheet";
  // Render a link rather than navigating during render.
  return (
    <div className="py-16 text-center">
      <Link
        to={`/${target}` as "/balance-sheet"}
        className="text-accent underline"
        onClick={(e) => {
          e.preventDefault();
          void navigate({ to: `/${target}` as "/balance-sheet" });
        }}
      >
        Open {target.replace("-", " ")}
      </Link>
    </div>
  );
}

function Shell() {
  const queryClient = useQueryClient();
  const statusQuery = useQuery({
    queryKey: ["status"],
    queryFn: api.status,
    refetchInterval: 5000,
  });
  const status = statusQuery.data ?? null;
  const reload = useMutation({
    mutationFn: api.reload,
    onSuccess: () => void queryClient.invalidateQueries(),
  });

  const nav = [
    { to: "/balance-sheet", label: "Balance Sheet" },
    { to: "/income-statement", label: "Income Statement" },
    { to: "/journal", label: "Journal" },
  ] as const;

  return (
    <StatusContext.Provider value={status}>
      <div className="mx-auto min-h-screen max-w-6xl px-4 pb-16 sm:px-6">
        <header className="flex flex-wrap items-center gap-x-6 gap-y-3 py-6">
          <div className="flex items-baseline gap-3">
            <span className="text-2xl font-semibold tracking-tight">Beanlens</span>
            <span className="text-sm text-muted">{status?.title ?? "loading…"}</span>
          </div>
          <nav className="flex gap-1 rounded-full bg-card p-1 shadow-sm ring-1 ring-line">
            {nav.map((item) => (
              <Link
                key={item.to}
                to={item.to}
                className="rounded-full px-4 py-1.5 text-sm text-muted transition hover:text-ink"
                activeProps={{ className: "bg-accent-soft font-medium text-accent" }}
              >
                {item.label}
              </Link>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-3">
            {status?.stale && (
              <button
                onClick={() => reload.mutate()}
                disabled={reload.isPending}
                className="rounded-full bg-warn-bg px-4 py-1.5 text-sm font-medium text-warn-ink ring-1 ring-warn-ink/30 transition hover:brightness-95 disabled:opacity-60"
              >
                {reload.isPending ? "Refreshing…" : "Ledger changed — Refresh"}
              </button>
            )}
            <span className="text-xs text-muted">
              {status ? `${status.transaction_count} transactions` : ""}
            </span>
          </div>
        </header>
        <DiagnosticsBanner />
        <main>
          <Outlet />
        </main>
        <footer className="mt-12 text-center text-xs text-muted">
          Read-only · snapshot {status?.snapshot_id ?? "—"} · Beanlens never modifies your ledger
        </footer>
      </div>
    </StatusContext.Provider>
  );
}

function DiagnosticsBanner() {
  const status = useStatus();
  const [open, setOpen] = useState(false);
  const diagnostics = useQuery({
    queryKey: ["diagnostics", status?.snapshot_id],
    queryFn: api.diagnostics,
    enabled: (status?.diagnostics_count ?? 0) > 0,
  });
  if (!status || status.diagnostics_count === 0) return null;
  return (
    <div className="mb-6 rounded-card bg-error-bg px-5 py-3 text-sm text-error-ink ring-1 ring-error-ink/20">
      <button className="font-medium" onClick={() => setOpen(!open)}>
        {status.diagnostics_count} diagnostic{status.diagnostics_count === 1 ? "" : "s"} while
        loading the ledger {open ? "▾" : "▸"}
      </button>
      {open && (
        <ul className="mt-2 space-y-1">
          {(diagnostics.data?.diagnostics ?? []).map((d, i) => (
            <li key={i}>
              <span className="font-mono text-xs">{d.kind}</span> {d.message}
              {d.filename && (
                <span className="text-xs opacity-70">
                  {" "}
                  ({d.filename.split("/").pop()}
                  {d.lineno ? `:${d.lineno}` : ""})
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-card bg-card p-6 shadow-sm ring-1 ring-line ${className}`}>
      {children}
    </section>
  );
}

function Headline({
  label,
  amount,
  currency,
  accent = false,
}: {
  label: string;
  amount: string | null | undefined;
  currency: string | null;
  accent?: boolean;
}) {
  return (
    <Card>
      <div className="text-sm text-muted">{label}</div>
      <div
        className={`tabular mt-1 text-3xl font-semibold tracking-tight ${accent ? "text-accent" : ""}`}
      >
        {formatMoney(amount, currency)}
      </div>
    </Card>
  );
}

function Warnings({ warnings }: { warnings: { kind: string; message: string }[] }) {
  if (warnings.length === 0) return null;
  return (
    <div className="mb-6 rounded-card bg-warn-bg px-5 py-3 text-sm text-warn-ink ring-1 ring-warn-ink/20">
      <ul className="space-y-1">
        {warnings.map((w, i) => (
          <li key={i}>⚠ {w.message}</li>
        ))}
      </ul>
    </div>
  );
}

function ReportControls({
  search,
  onChange,
  dateField,
}: {
  search: ReportSearch;
  onChange: (patch: ReportSearch) => void;
  dateField: "as_of" | "range";
}) {
  const status = useStatus();
  const conversion = search.conversion ?? "market";
  const currency = search.currency ?? status?.default_currency ?? "";
  const inputClass =
    "rounded-full bg-card px-3 py-1.5 text-sm ring-1 ring-line outline-none focus:ring-accent";
  return (
    <div className="mb-6 flex flex-wrap items-center gap-2">
      <div className="flex rounded-full bg-card p-1 ring-1 ring-line">
        {(["market", "cost", "units"] as Conversion[]).map((mode) => (
          <button
            key={mode}
            onClick={() => onChange({ conversion: mode })}
            className={`rounded-full px-3 py-1 text-sm capitalize transition ${
              conversion === mode ? "bg-accent-soft font-medium text-accent" : "text-muted"
            }`}
          >
            {mode}
          </button>
        ))}
      </div>
      {conversion !== "units" && (
        <select
          aria-label="Target currency"
          className={inputClass}
          value={currency}
          onChange={(e) => onChange({ currency: e.target.value })}
        >
          {(status?.conversion_currencies ?? [currency]).map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
      )}
      {dateField === "as_of" ? (
        <label className="flex items-center gap-2 text-sm text-muted">
          As of
          <input
            type="date"
            className={inputClass}
            value={search.as_of ?? todayIso()}
            onChange={(e) => onChange({ as_of: e.target.value })}
          />
        </label>
      ) : (
        <>
          <label className="flex items-center gap-2 text-sm text-muted">
            From
            <input
              type="date"
              className={inputClass}
              value={search.from ?? ""}
              onChange={(e) => onChange({ from: e.target.value, preset: undefined })}
            />
          </label>
          <label className="flex items-center gap-2 text-sm text-muted">
            To
            <input
              type="date"
              className={inputClass}
              value={search.to ?? todayIso()}
              onChange={(e) => onChange({ to: e.target.value, preset: undefined })}
            />
          </label>
        </>
      )}
    </div>
  );
}

function AccountTree({ nodes, depth = 0 }: { nodes: TreeNode[]; depth?: number }) {
  const navigate = useNavigate();
  return (
    <ul>
      {nodes.map((node) => (
        <li key={node.account}>
          <div
            className="flex items-baseline justify-between gap-4 border-b border-line/60 py-2 last:border-0"
            style={{ paddingLeft: depth * 20 }}
          >
            <button
              className={`text-left hover:text-accent ${depth === 0 ? "font-semibold" : ""}`}
              title={`Journal for ${node.account}`}
              onClick={() =>
                void navigate({ to: "/journal", search: { account: node.account } })
              }
            >
              {node.name}
              {node.incomplete && <span className="ml-2 text-xs text-warn-ink">incomplete</span>}
            </button>
            <span className="tabular text-right">
              {node.total !== null ? (
                formatMoney(node.total, node.currency)
              ) : (
                <span className="text-sm text-muted">
                  {node.units.map((u) => formatUnits(u.amount, u.commodity)).join(" · ") || "—"}
                </span>
              )}
            </span>
          </div>
          {node.children.length > 0 && <AccountTree nodes={node.children} depth={depth + 1} />}
        </li>
      ))}
    </ul>
  );
}

function BalanceSheetPage() {
  const search = balanceRoute.useSearch();
  const navigate = useNavigate({ from: balanceRoute.fullPath });
  const status = useStatus();
  const conversion = search.conversion ?? "market";
  const currency = search.currency ?? status?.default_currency;
  const query = useQuery({
    queryKey: ["balance-sheet", search, status?.snapshot_id],
    queryFn: () =>
      api.balanceSheet({ as_of: search.as_of, conversion, currency }),
    enabled: !!status,
  });
  const data = query.data;
  const totals = (data?.totals ?? {}) as Record<string, string | boolean | null>;
  const netWorth =
    typeof totals.assets === "string" && typeof totals.liabilities === "string"
      ? String(Number(totals.assets) - Number(totals.liabilities))
      : null;
  return (
    <>
      <h1 className="mb-4 text-xl font-semibold">Balance Sheet</h1>
      <ReportControls
        search={search}
        dateField="as_of"
        onChange={(patch) => void navigate({ search: (s) => ({ ...s, ...patch }) })}
      />
      {query.isLoading && <p className="text-muted">Loading…</p>}
      {query.isError && <p className="text-error-ink">Failed to load balance sheet.</p>}
      {data && (
        <>
          <Warnings warnings={data.warnings} />
          <div className="mb-6 grid gap-4 sm:grid-cols-3">
            <Headline label="Net worth" amount={netWorth} currency={data.currency} accent />
            <Headline label="Assets" amount={totals.assets as string} currency={data.currency} />
            <Headline
              label="Liabilities"
              amount={totals.liabilities as string}
              currency={data.currency}
            />
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            {data.sections.map((section) => (
              <Card key={section.account}>
                <AccountTree nodes={[section]} />
              </Card>
            ))}
            <Card>
              <div className="flex items-baseline justify-between py-2">
                <span className="font-semibold">Net income (to date)</span>
                <span className="tabular">
                  {formatMoney(totals.net_income as string, data.currency)}
                </span>
              </div>
              <p className="mt-2 text-sm text-muted">
                Assets = liabilities + equity + net income. Click any account to see its journal.
              </p>
            </Card>
          </div>
        </>
      )}
    </>
  );
}

function presetRange(preset: string | undefined): { from?: string; to?: string } {
  const now = new Date();
  const iso = (d: Date) => d.toISOString().slice(0, 10);
  switch (preset) {
    case "month":
      return { from: iso(new Date(now.getFullYear(), now.getMonth(), 1)), to: iso(now) };
    case "last-12-months": {
      const start = new Date(now);
      start.setFullYear(start.getFullYear() - 1);
      start.setDate(start.getDate() + 1);
      return { from: iso(start), to: iso(now) };
    }
    case "all":
      return { from: "1970-01-01", to: iso(now) };
    default:
      return { from: `${now.getFullYear()}-01-01`, to: iso(now) };
  }
}

function IncomeStatementPage() {
  const search = incomeRoute.useSearch();
  const navigate = useNavigate({ from: incomeRoute.fullPath });
  const status = useStatus();
  const conversion = search.conversion ?? "market";
  const currency = search.currency ?? status?.default_currency;
  const range =
    search.from || search.to
      ? { from: search.from, to: search.to }
      : presetRange(search.preset);
  const query = useQuery({
    queryKey: ["income-statement", search, range, status?.snapshot_id],
    queryFn: () => api.incomeStatement({ ...range, conversion, currency }),
    enabled: !!status,
  });
  const data = query.data;
  const totals = (data?.totals ?? {}) as Record<string, string | boolean | null>;
  const presets = [
    ["ytd", "Year to date"],
    ["month", "This month"],
    ["last-12-months", "Last 12 months"],
    ["all", "All time"],
  ] as const;
  return (
    <>
      <h1 className="mb-4 text-xl font-semibold">Income Statement</h1>
      <div className="mb-2 flex flex-wrap gap-1">
        {presets.map(([value, label]) => (
          <button
            key={value}
            onClick={() =>
              void navigate({
                search: (s) => ({ ...s, preset: value, from: undefined, to: undefined }),
              })
            }
            className={`rounded-full px-3 py-1 text-sm ring-1 ring-line transition ${
              (search.preset ?? "ytd") === value && !search.from
                ? "bg-accent-soft font-medium text-accent"
                : "bg-card text-muted"
            }`}
          >
            {label}
          </button>
        ))}
      </div>
      <ReportControls
        search={{ ...search, from: range.from, to: range.to }}
        dateField="range"
        onChange={(patch) => void navigate({ search: (s) => ({ ...s, ...patch }) })}
      />
      {query.isLoading && <p className="text-muted">Loading…</p>}
      {query.isError && <p className="text-error-ink">Failed to load income statement.</p>}
      {data && (
        <>
          <Warnings warnings={data.warnings} />
          <div className="mb-6 grid gap-4 sm:grid-cols-3">
            <Headline label="Income" amount={totals.income as string} currency={data.currency} />
            <Headline
              label="Expenses"
              amount={totals.expenses as string}
              currency={data.currency}
            />
            <Headline label="Net" amount={totals.net as string} currency={data.currency} accent />
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            {data.sections.map((section) => (
              <Card key={section.account}>
                <AccountTree nodes={[section]} />
              </Card>
            ))}
          </div>
        </>
      )}
    </>
  );
}

function JournalPage() {
  const search = journalRoute.useSearch();
  const navigate = useNavigate({ from: journalRoute.fullPath });
  const status = useStatus();
  const accounts = useQuery({ queryKey: ["accounts"], queryFn: api.accounts });
  const [expanded, setExpanded] = useState<string | null>(null);
  const pageSize = 100;
  const query = useInfiniteQuery({
    queryKey: ["journal", search, status?.snapshot_id],
    queryFn: ({ pageParam }) => api.journal({ ...search, limit: pageSize, offset: pageParam }),
    initialPageParam: 0,
    getNextPageParam: (last, pages) =>
      pages.length * pageSize < last.total ? pages.length * pageSize : undefined,
    enabled: !!status,
  });
  const transactions: Transaction[] =
    query.data?.pages.flatMap((page) => page.transactions) ?? [];
  const total = query.data?.pages[0]?.total ?? 0;

  const parentRef = useRef<HTMLDivElement>(null);
  const virtualizer = useVirtualizer({
    count: transactions.length,
    getScrollElement: () => parentRef.current,
    estimateSize: () => 64,
    overscan: 8,
  });

  const inputClass =
    "rounded-full bg-card px-3 py-1.5 text-sm ring-1 ring-line outline-none focus:ring-accent";
  const patch = (p: JournalSearch) =>
    void navigate({ search: (s) => ({ ...s, ...p }) });

  return (
    <>
      <h1 className="mb-4 text-xl font-semibold">Journal</h1>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <input
          className={inputClass}
          placeholder="Search payee, narration, account…"
          defaultValue={search.q ?? ""}
          onKeyDown={(e) => {
            if (e.key === "Enter") patch({ q: (e.target as HTMLInputElement).value || undefined });
          }}
        />
        <input
          className={inputClass}
          placeholder="Account (prefix)"
          list="beanlens-accounts"
          defaultValue={search.account ?? ""}
          onKeyDown={(e) => {
            if (e.key === "Enter")
              patch({ account: (e.target as HTMLInputElement).value || undefined });
          }}
        />
        <datalist id="beanlens-accounts">
          {(accounts.data?.accounts ?? []).map((a) => (
            <option key={a.account} value={a.account} />
          ))}
        </datalist>
        <input
          className={inputClass}
          placeholder="Tag"
          defaultValue={search.tag ?? ""}
          onKeyDown={(e) => {
            if (e.key === "Enter") patch({ tag: (e.target as HTMLInputElement).value || undefined });
          }}
        />
        <input
          type="date"
          aria-label="From date"
          className={inputClass}
          value={search.from ?? ""}
          onChange={(e) => patch({ from: e.target.value || undefined })}
        />
        <input
          type="date"
          aria-label="To date"
          className={inputClass}
          value={search.to ?? ""}
          onChange={(e) => patch({ to: e.target.value || undefined })}
        />
        {(search.account || search.tag || search.q || search.from || search.to) && (
          <button
            className="text-sm text-accent underline"
            onClick={() => void navigate({ search: {} })}
          >
            Clear filters
          </button>
        )}
        <span className="ml-auto text-sm text-muted">{total} transactions</span>
      </div>
      <Card className="!p-0">
        <div ref={parentRef} className="h-[65vh] overflow-auto px-6">
          {transactions.length === 0 && !query.isLoading && (
            <p className="py-10 text-center text-muted">No transactions match these filters.</p>
          )}
          <div style={{ height: virtualizer.getTotalSize(), position: "relative" }}>
            {virtualizer.getVirtualItems().map((item) => {
              const txn = transactions[item.index];
              return (
                <div
                  key={txn.id}
                  ref={virtualizer.measureElement}
                  data-index={item.index}
                  style={{
                    position: "absolute",
                    top: 0,
                    left: 0,
                    width: "100%",
                    transform: `translateY(${item.start}px)`,
                  }}
                >
                  <TransactionRow
                    txn={txn}
                    expanded={expanded === txn.id}
                    onToggle={() => setExpanded(expanded === txn.id ? null : txn.id)}
                  />
                </div>
              );
            })}
          </div>
        </div>
      </Card>
      {query.hasNextPage && (
        <div className="mt-4 text-center">
          <button
            className="rounded-full bg-card px-5 py-2 text-sm font-medium text-accent ring-1 ring-line"
            onClick={() => void query.fetchNextPage()}
            disabled={query.isFetchingNextPage}
          >
            {query.isFetchingNextPage ? "Loading…" : "Load more"}
          </button>
        </div>
      )}
    </>
  );
}

function TransactionRow({
  txn,
  expanded,
  onToggle,
}: {
  txn: Transaction;
  expanded: boolean;
  onToggle: () => void;
}) {
  const detail = useQuery({
    queryKey: ["transaction", txn.id],
    queryFn: () => api.transaction(txn.id),
    enabled: expanded,
  });
  const shown = detail.data ?? txn;
  return (
    <div className="border-b border-line/60 py-3">
      <button className="flex w-full items-baseline gap-4 text-left" onClick={onToggle}>
        <span className="tabular w-24 shrink-0 text-sm text-muted">{txn.date}</span>
        <span className="min-w-0 flex-1">
          <span className="font-medium">{txn.payee ?? txn.narration ?? "(no narration)"}</span>
          {txn.payee && txn.narration && (
            <span className="text-muted"> — {txn.narration}</span>
          )}
          {txn.tags.map((tag) => (
            <span
              key={tag}
              className="ml-2 rounded-full bg-accent-soft px-2 py-0.5 text-xs text-accent"
            >
              #{tag}
            </span>
          ))}
        </span>
        <span className="tabular shrink-0 text-sm">
          {txn.postings
            .filter((p) => p.amount !== null && !p.amount.startsWith("-"))
            .slice(0, 1)
            .map((p) => formatMoney(p.amount, p.currency))}
        </span>
      </button>
      {expanded && (
        <div className="mt-3 ml-28 space-y-1 text-sm">
          {shown.postings.map((posting, i) => (
            <div key={i} className="flex items-baseline justify-between gap-4">
              <span className="font-mono text-[13px]">{posting.account}</span>
              <span className="tabular">
                {formatMoney(posting.amount, posting.currency)}
                {posting.cost && (
                  <span className="text-muted">
                    {" "}
                    {"{"}
                    {formatMoney(posting.cost.amount, posting.cost.currency)}
                    {"}"}
                  </span>
                )}
                {posting.price && (
                  <span className="text-muted">
                    {" "}
                    @ {formatMoney(posting.price.amount, posting.price.currency)}
                  </span>
                )}
              </span>
            </div>
          ))}
          {Object.keys(shown.meta).length > 0 && (
            <div className="pt-1 text-muted">
              {Object.entries(shown.meta).map(([key, value]) => (
                <div key={key} className="font-mono text-xs">
                  {key}: {String(value)}
                </div>
              ))}
            </div>
          )}
          {shown.links.length > 0 && (
            <div className="text-xs text-muted">Links: {shown.links.join(", ")}</div>
          )}
          {shown.filename && (
            <div className="text-xs text-muted">
              {shown.filename.split("/").pop()}
              {shown.lineno ? `:${shown.lineno}` : ""}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
