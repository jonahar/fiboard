import {
  keepPreviousData,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import {
  Link,
  Outlet,
  createRootRoute,
  createRoute,
  createRouter,
  redirect,
  useNavigate,
} from "@tanstack/react-router";
import { useVirtualizer } from "@tanstack/react-virtual";
import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import {
  api,
  type DashboardWidget,
  type HoldingRow,
  type Status,
  type Transaction,
  type TreeNode,
} from "./api";
import { basePath } from "./base";
import { categoryBreakdown } from "./breakdown";
import { Donut, GroupedBars, LineChart } from "./charts";
import { priceChartSeries } from "./commodity-chart";
import { searchAccounts } from "./account-search";
import {
  currencyBlurCommit,
  currencyEnterCommit,
  fuzzyBlurCommit,
  fuzzyEnterCommit,
} from "./combobox";
import { filterCurrencies } from "./currency";
import { useDebouncedSearchText } from "./debounce";
import { formatMoney, formatPercent, formatUnits, todayIso } from "./format";
import {
  activePreset,
  monthLabel,
  presetRange,
  rangeEditPatch,
  wholeMonthRange,
  wholeMonthValue,
} from "./presets";
import {
  defaultDirection,
  isHoldingsSortKey,
  sortHoldings,
  type HoldingsSortKey,
  type SortDirection,
} from "./holdings-sort";
import { errorMessage, listKind } from "./query-state";
import { scrollOptionIntoView } from "./scroll-option";
import {
  validateCommoditiesSearch,
  validateDashboardSearch,
  validateHoldingsSearch,
  validateIncomeSearch,
  validateJournalSearch,
  validateReportSearch,
  type Conversion,
  type DashboardSearch,
  type JournalSearch,
  type ReportSearch,
} from "./search-params";
import { parseTreeSort, sortSections, type TreeSort } from "./tree-sort";
import logoMark from "./logo-mark.svg";

type StatusState = {
  status: Status | null;
  error: Error | null;
  retry: () => void;
};
const StatusContext = createContext<StatusState>({
  status: null,
  error: null,
  retry: () => {},
});
const useStatus = () => useContext(StatusContext).status;
const useStatusState = () => useContext(StatusContext);

// Actual account root names from the ledger's name_* options; the
// English defaults until status loads.
const DEFAULT_ROOTS = {
  assets: "Assets",
  liabilities: "Liabilities",
  equity: "Equity",
  income: "Income",
  expenses: "Expenses",
};
const useRoots = () => useStatus()?.account_roots ?? DEFAULT_ROOTS;

const rootRoute = createRootRoute({ component: Shell });

const indexRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/",
  component: IndexRedirect,
});
const dashboardRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/dashboard",
  validateSearch: validateDashboardSearch,
  component: DashboardPage,
});
const balanceRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/balance-sheet",
  validateSearch: validateReportSearch,
  component: BalanceSheetPage,
});
const incomeRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/income-statement",
  validateSearch: validateIncomeSearch,
  component: IncomeStatementPage,
});
const holdingsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/holdings",
  validateSearch: validateHoldingsSearch,
  component: HoldingsPage,
});
const commoditiesRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/commodities",
  validateSearch: validateCommoditiesSearch,
  component: CommoditiesPage,
});
const commodityRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/commodities/$commodity",
  component: CommodityPage,
});
const diagnosticsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/diagnostics",
  component: DiagnosticsPage,
});
const warningsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/warnings",
  beforeLoad: () => {
    throw redirect({ to: "/diagnostics" });
  },
});
const journalRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/journal",
  validateSearch: validateJournalSearch,
  component: JournalPage,
});

export const router = createRouter({
  // Set when served under a reverse-proxy sub-path (--prefix).
  basepath: basePath() || undefined,
  routeTree: rootRoute.addChildren([
    indexRoute,
    dashboardRoute,
    balanceRoute,
    incomeRoute,
    holdingsRoute,
    commoditiesRoute,
    commodityRoute,
    journalRoute,
    diagnosticsRoute,
    warningsRoute,
  ]),
});

declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router;
  }
}

function IndexRedirect() {
  const { status, error, retry } = useStatusState();
  const navigate = useNavigate();
  const target = status?.settings.default_page;
  useEffect(() => {
    if (target) {
      void navigate({ to: `/${target}` as "/balance-sheet", replace: true });
    }
  }, [target, navigate]);
  if (!status && error) {
    return (
      <div className="py-16">
        <ErrorNotice
          message={`Couldn't load the ledger status (${errorMessage(error)}). FiBoard may still be starting, or the server is unreachable.`}
          onRetry={retry}
        />
      </div>
    );
  }
  return <p className="py-16 text-center text-muted">Loading…</p>;
}

/** Distinct failure state: never rendered as an empty/clean result. */
function ErrorNotice({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="mb-4 flex flex-wrap items-center gap-3 rounded-xl bg-error-bg px-4 py-3 text-sm text-error-ink ring-1 ring-error-ink/30"
    >
      <span>{message}</span>
      {onRetry && (
        <button onClick={onRetry} className="font-medium underline">
          Retry
        </button>
      )}
    </div>
  );
}

const THEMES = [
  { id: "calm", label: "Calm" },
  { id: "terminal", label: "Terminal" },
  { id: "editorial", label: "Editorial" },
] as const;
type ThemeId = (typeof THEMES)[number]["id"];

function currentTheme(): ThemeId {
  const applied = document.documentElement.dataset.theme;
  return THEMES.some((t) => t.id === applied) ? (applied as ThemeId) : "calm";
}

function ThemePicker({
  theme,
  onChange,
}: {
  theme: ThemeId;
  onChange: (theme: ThemeId) => void;
}) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (event: PointerEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  const label = THEMES.find((t) => t.id === theme)?.label ?? "Calm";
  return (
    <div ref={rootRef} className="relative px-3 pt-2">
      <button
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((value) => !value)}
        className="flex items-center gap-1.5 rounded-lg px-2 py-1 text-xs text-muted transition hover:bg-accent-soft/60 hover:text-ink"
      >
        Theme: <span className="font-medium text-ink">{label}</span>
        <span aria-hidden="true" className="text-[10px]">
          {open ? "▾" : "▴"}
        </span>
      </button>
      {open && (
        <div
          role="menu"
          aria-label="Theme"
          className="absolute bottom-full left-3 z-20 mb-1 w-40 rounded-2xl bg-card p-1 shadow-lg ring-1 ring-line"
        >
          {THEMES.map((option) => (
            <button
              key={option.id}
              type="button"
              role="menuitemradio"
              aria-checked={option.id === theme}
              onClick={() => {
                onChange(option.id);
                setOpen(false);
              }}
              className={`flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-sm transition hover:bg-accent-soft/60 ${
                option.id === theme ? "font-medium text-accent" : "text-ink"
              }`}
            >
              {option.label}
              {option.id === theme && <span aria-hidden="true">✓</span>}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function Shell() {
  const queryClient = useQueryClient();
  const statusQuery = useQuery({
    queryKey: ["status"],
    queryFn: ({ signal }) => api.status(signal),
    refetchInterval: 5000,
  });
  const status = statusQuery.data ?? null;
  const reload = useMutation({
    mutationFn: api.reload,
    onSuccess: () => void queryClient.invalidateQueries(),
  });
  const [navOpen, setNavOpen] = useState(false);
  const [theme, setTheme] = useState<ThemeId>(currentTheme);
  const chooseTheme = (next: ThemeId) => {
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem("fiboard-theme", next);
    } catch {
      // Storage unavailable (private mode): theme still applies now.
    }
    setTheme(next);
  };

  const nav = [
    { to: "/dashboard", label: "Dashboard" },
    { to: "/balance-sheet", label: "Balance Sheet" },
    { to: "/income-statement", label: "Income Statement" },
    { to: "/holdings", label: "Holdings" },
    { to: "/commodities", label: "Commodities" },
    { to: "/journal", label: "Journal" },
  ] as const;

  const sidebar = (
    <div className="flex h-full flex-col px-4 py-5">
      <div className="px-2">
        <div className="flex items-center gap-2.5">
          <img src={logoMark} alt="" className="h-12 w-12" />
          <div className="brand-wordmark text-[36px] font-semibold leading-none tracking-tight">FiBoard</div>
        </div>
        <div className="mt-1.5 whitespace-nowrap text-[13px] text-muted">
          Your Beancount dashboard
        </div>
        <div className="mt-5 border-t border-line pt-3">
          <div className="text-[10px] font-semibold uppercase tracking-[0.14em] text-muted">
            Ledger
          </div>
          <div className="mt-0.5 truncate text-sm font-semibold text-ink" title={status?.title}>
            {status?.title ?? (statusQuery.isError ? "unavailable" : "loading…")}
          </div>
        </div>
      </div>
      <nav className="mt-6 flex flex-col gap-1" aria-label="Reports">
        {nav.map((item) => (
          <Link
            key={item.to}
            to={item.to}
            onClick={() => setNavOpen(false)}
            className="rounded-lg px-3 py-2 text-sm text-muted transition hover:bg-accent-soft/60 hover:text-ink"
            activeProps={{ className: "bg-accent-soft font-medium text-accent" }}
          >
            {item.label}
          </Link>
        ))}
      </nav>
      <div className="mt-auto flex flex-col gap-1">
        <Link
          to="/diagnostics"
          onClick={() => setNavOpen(false)}
          className="flex items-center gap-2 rounded-lg px-3 py-2 text-sm text-muted transition hover:bg-accent-soft/60 hover:text-ink"
          activeProps={{ className: "bg-accent-soft font-medium text-accent" }}
        >
          Diagnostics
          <DiagnosticsBadge />
        </Link>
        <ThemePicker theme={theme} onChange={chooseTheme} />
        <div className="px-5 pt-1 text-xs text-muted">
          {status ? `${status.transaction_count} transactions` : ""}
        </div>
      </div>
    </div>
  );

  return (
    <StatusContext.Provider
      value={{
        status,
        error: statusQuery.error,
        retry: () => void statusQuery.refetch(),
      }}
    >
      <div className="min-h-screen lg:flex">
        {/* Desktop sidebar */}
        <aside className="sticky top-0 hidden h-screen w-56 shrink-0 border-r border-line bg-card/60 lg:block">
          {sidebar}
        </aside>
        {/* Mobile drawer */}
        {navOpen && (
          <div className="fixed inset-0 z-40 lg:hidden">
            <button
              aria-label="Close navigation"
              className="absolute inset-0 bg-ink/30"
              onClick={() => setNavOpen(false)}
            />
            <aside className="absolute inset-y-0 left-0 w-64 bg-canvas shadow-xl">
              {sidebar}
            </aside>
          </div>
        )}
        <div className="mx-auto w-full max-w-6xl min-w-0 px-4 pb-16 sm:px-6">
          <header className="flex items-center gap-3 py-4 lg:hidden">
            <button
              aria-label="Open navigation"
              aria-expanded={navOpen}
              onClick={() => setNavOpen(true)}
              className="flex h-9 w-9 items-center justify-center rounded-lg bg-card ring-1 ring-line"
            >
              <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" aria-hidden="true">
                <path
                  d="M4 7h16M4 12h16M4 17h16"
                  stroke="currentColor"
                  strokeWidth="1.8"
                  strokeLinecap="round"
                />
              </svg>
            </button>
            <img src={logoMark} alt="" className="h-10 w-10" />
            <span className="text-2xl font-semibold tracking-tight">FiBoard</span>
            <span className="truncate text-sm text-muted">{status?.title ?? ""}</span>
            <span className="ml-auto">
              <DiagnosticsBadge />
            </span>
          </header>
          {status?.stale && (
            <div className="flex justify-end py-3">
              <button
                onClick={() => reload.mutate()}
                disabled={reload.isPending}
                className="rounded-full bg-warn-bg px-4 py-1.5 text-sm font-medium text-warn-ink ring-1 ring-warn-ink/30 transition hover:brightness-95 disabled:opacity-60"
              >
                {reload.isPending ? "Refreshing…" : "Ledger changed — Refresh"}
              </button>
            </div>
          )}
          {reload.isError && (
            <ErrorNotice
              message={`Refresh failed (${errorMessage(reload.error)}). The ledger shown may be out of date.`}
              onRetry={() => reload.mutate()}
            />
          )}
          {statusQuery.isError && (
            <ErrorNotice
              message={
                status
                  ? `Couldn't refresh the ledger status (${errorMessage(statusQuery.error)}); showing the last known state.`
                  : `Couldn't load the ledger status (${errorMessage(statusQuery.error)}). Reports can't load until this succeeds.`
              }
              onRetry={() => void statusQuery.refetch()}
            />
          )}
          <div className="pt-2 lg:pt-6">
            <PluginBanner />
            <main>
              <Outlet />
            </main>
          </div>
        </div>
      </div>
    </StatusContext.Provider>
  );
}

/** Conversion warnings for the default balance-sheet view (today, market,
 * default currency) — the set the sidebar badge and /diagnostics page report. */
function useConversionWarnings() {
  const status = useStatus();
  return useQuery({
    queryKey: ["conversion-warnings", status?.snapshot_id, status?.default_currency],
    queryFn: ({ signal }) =>
      api.balanceSheet(
        { conversion: "market", currency: status?.default_currency },
        signal,
      ),
    enabled: !!status,
    placeholderData: keepPreviousData,
    select: (data) => data.warnings,
  });
}

function useDiagnostics() {
  const status = useStatus();
  return useQuery({
    queryKey: ["diagnostics", status?.snapshot_id],
    queryFn: ({ signal }) => api.diagnostics(signal),
    enabled: !!status,
    placeholderData: keepPreviousData,
  });
}

/** A skipped plugin can change the numbers, so it banners every page
 * instead of hiding behind the diagnostics count. */
function PluginBanner() {
  const diagnostics = useDiagnostics();
  const skipped = (diagnostics.data?.diagnostics ?? []).filter(
    (d) => d.kind === "PluginLoadError",
  );
  if (skipped.length === 0) return null;
  return (
    <div
      role="alert"
      className="mb-4 rounded-xl bg-error-bg px-4 py-3 text-sm text-error-ink ring-1 ring-error-ink/30"
    >
      {skipped.map((d, i) => (
        <p key={i}>{d.message}</p>
      ))}
      <Link to="/diagnostics" className="font-medium underline">
        Details on the diagnostics page
      </Link>
    </div>
  );
}

/** Warning count badge: ledger diagnostics plus warning-severity
 * conversion diagnostics. Info items (cross-rates) never badge. */
function DiagnosticsBadge() {
  const status = useStatus();
  const conversion = useConversionWarnings();
  const warningCount = (conversion.data ?? []).filter(
    (w) => w.severity === "warning",
  ).length;
  const count = (status?.diagnostics_count ?? 0) + warningCount;
  if (!status) return null;
  if (conversion.isError) {
    return (
      <span
        aria-label="Diagnostics could not be loaded"
        title="Diagnostics could not be loaded"
        className="inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-error-ink px-1.5 text-[11px] font-semibold text-white"
      >
        !
      </span>
    );
  }
  if (count === 0) return null;
  return (
    <span
      aria-label={`${count} warning${count === 1 ? "" : "s"}`}
      title={`${count} warning${count === 1 ? "" : "s"}`}
      className="inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-warn-ink px-1.5 text-[11px] font-semibold text-white"
    >
      {count}
    </span>
  );
}

const WARNING_KIND_LABELS: Record<string, string> = {
  "missing-price": "Missing prices",
  "missing-cost-basis": "Missing cost basis",
  "cross-rate": "Cross / inverse rates",
};

function DiagnosticsPage() {
  const status = useStatus();
  const diagnostics = useDiagnostics();
  const conversion = useConversionWarnings();
  const diag = diagnostics.data?.diagnostics ?? [];
  const errors = diag.filter((d) => d.severity === "error");
  const diagWarnings = diag.filter((d) => d.severity !== "error");
  const warnings = conversion.data ?? [];
  const byKind = new Map<string, { message: string; severity: string }[]>();
  for (const warning of [...diagWarnings, ...warnings]) {
    byKind.set(warning.kind, [...(byKind.get(warning.kind) ?? []), warning]);
  }
  const kind = listKind({
    hasData: !!diagnostics.data && !!conversion.data,
    isLoading: diagnostics.isLoading || conversion.isLoading,
    isError: diagnostics.isError || conversion.isError,
    count: diag.length + warnings.length,
  });
  return (
    <>
      <h1 className="mb-4 text-xl font-semibold">Diagnostics</h1>
      {kind === "loading" && <p className="text-muted">Loading…</p>}
      {kind === "error" && (
        <ErrorNotice
          message={`Couldn't load diagnostics (${errorMessage(diagnostics.error ?? conversion.error)}), so this page can't say whether the ledger is clean.`}
          onRetry={() => {
            void diagnostics.refetch();
            void conversion.refetch();
          }}
        />
      )}
      {kind === "ready" && (diagnostics.isError || conversion.isError) && (
        <ErrorNotice
          message={`Part of the diagnostics failed to load (${errorMessage(diagnostics.error ?? conversion.error)}); what is shown may be incomplete.`}
          onRetry={() => {
            void diagnostics.refetch();
            void conversion.refetch();
          }}
        />
      )}
      {kind === "empty" && (
        <Card>
          <p className="text-muted">Nothing to report. The ledger loaded cleanly and
          every amount converts directly.</p>
        </Card>
      )}
      <StaleSection
        stale={diagnostics.isPlaceholderData || conversion.isPlaceholderData}
        className="space-y-4"
      >
        {errors.length > 0 && (
          <Card>
            <h2 className="mb-2 font-semibold text-error-ink">
              Errors ({errors.length})
            </h2>
            <p className="mb-3 text-sm text-muted">
              Problems reported by Beancount while loading — plugin failures, invalid
              directives, failed balance assertions, config errors.
            </p>
            <ul className="space-y-1.5 text-sm">
              {errors.map((d, i) => (
                <li key={i}>
                  <span className="font-mono text-xs">{d.kind}</span> {d.message}
                  {d.filename && (
                    <span className="text-xs text-muted">
                      {" "}
                      ({d.filename.split("/").pop()}
                      {d.lineno ? `:${d.lineno}` : ""})
                    </span>
                  )}
                  {d.detail && (
                    <details className="mt-1">
                      <summary className="cursor-pointer text-xs text-muted">
                        Show traceback
                      </summary>
                      <pre className="mt-1 overflow-x-auto rounded-lg bg-card p-3 font-mono text-xs whitespace-pre-wrap">
                        {d.detail}
                      </pre>
                    </details>
                  )}
                </li>
              ))}
            </ul>
          </Card>
        )}
        {[...byKind.entries()].map(([kind, items]) => (
          <Card key={kind}>
            <h2
              className={`mb-2 font-semibold ${
                items[0]?.severity === "info" ? "text-muted" : "text-warn-ink"
              }`}
            >
              {items[0]?.severity === "info" ? "Information — " : "Warnings — "}
              {WARNING_KIND_LABELS[kind] ?? kind} ({items.length})
            </h2>
            <ul className="space-y-1.5 text-sm">
              {items.map((w, i) => (
                <li key={i}>{w.message}</li>
              ))}
            </ul>
          </Card>
        ))}
        {warnings.length > 0 && (
          <p className="text-xs text-muted">
            Conversion diagnostics are evaluated for the balance sheet as of today, at
            market value in {status?.default_currency}. Other dates or currencies can
            differ; reports link here when their own view has warnings.
          </p>
        )}
      </StaleSection>
    </>
  );
}

/** Subtle inline hint on a report whose own view has conversion warnings. */
function WarningsHint({ warnings }: { warnings: { severity: string }[] }) {
  const count = warnings.filter((w) => w.severity === "warning").length;
  if (count === 0) return null;
  return (
    <p className="mb-4 text-sm text-warn-ink">
      <Link to="/diagnostics" className="underline decoration-warn-ink/40 underline-offset-2">
        ⚠ {count} conversion warning{count === 1 ? "" : "s"} in this view
      </Link>
    </p>
  );
}

function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-card bg-card p-4 shadow-sm ring-1 ring-line ${className}`}>
      {children}
    </section>
  );
}

/** Previous data kept mounted during a refetch (keepPreviousData)
 * must not read as current: dim it, mark it busy, and show a small
 * fixed "Updating…" pill (fixed, so nothing shifts or scrolls). */
function StaleSection({
  stale,
  className = "",
  children,
}: {
  stale: boolean;
  className?: string;
  children: ReactNode;
}) {
  return (
    <div
      aria-busy={stale}
      className={`${className} transition-opacity ${stale ? "opacity-60" : ""}`}
    >
      {stale && (
        <span
          role="status"
          className="fixed right-4 bottom-4 z-50 rounded-full bg-card px-3 py-1.5 text-sm text-muted shadow-sm ring-1 ring-line"
        >
          Updating…
        </span>
      )}
      {children}
    </div>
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
        className={`tabular mt-0.5 text-2xl font-semibold tracking-tight ${accent ? "text-accent" : ""}`}
      >
        {formatMoney(amount, currency)}
      </div>
    </Card>
  );
}

function CurrencyCombobox({
  value,
  currencies,
  pinned,
  onChange,
  inputClass,
}: {
  value: string;
  currencies: string[];
  pinned: string[];
  onChange: (currency: string) => void;
  inputClass: string;
}) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState(value);
  const [dirty, setDirty] = useState(false);
  const [highlight, setHighlight] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLUListElement>(null);
  // Set before a programmatic blur (select/Enter/Escape) so the blur
  // handler does not commit the same edit a second time.
  const skipBlurCommit = useRef(false);

  // Until the user types, show the full list (pinned first); typing filters.
  const options = filterCurrencies(currencies, dirty ? text : "", pinned);

  useEffect(() => {
    if (!open) setText(value);
  }, [value, open]);

  useEffect(() => {
    scrollOptionIntoView(listRef.current, highlight);
  }, [highlight, open]);

  const openList = () => {
    setText(value);
    setDirty(false);
    setHighlight(Math.max(0, filterCurrencies(currencies, "", pinned).indexOf(value)));
    setOpen(true);
  };

  const select = (currency: string) => {
    if (currency !== value) onChange(currency);
    setText(currency);
    setDirty(false);
    setOpen(false);
    skipBlurCommit.current = true;
    inputRef.current?.blur();
  };

  const revert = () => {
    setText(value);
    setDirty(false);
    setOpen(false);
  };

  const commitBlur = () => {
    if (skipBlurCommit.current) {
      skipBlurCommit.current = false;
      return;
    }
    const commit = currencyBlurCommit(text, value, currencies);
    if (commit.action === "select") {
      onChange(commit.value);
      setText(commit.value);
      setDirty(false);
      setOpen(false);
    } else {
      revert();
    }
  };

  return (
    <div className="relative">
      <input
        ref={inputRef}
        role="combobox"
        aria-label="Target currency"
        aria-expanded={open}
        aria-controls="currency-listbox"
        aria-activedescendant={open && options[highlight] ? `currency-option-${highlight}` : undefined}
        aria-autocomplete="list"
        autoComplete="off"
        spellCheck={false}
        className={`${inputClass} w-32 pr-7 uppercase`}
        value={open ? text : value}
        onFocus={(e) => {
          openList();
          e.target.select();
        }}
        onClick={() => {
          if (!open) openList();
        }}
        onChange={(e) => {
          setText(e.target.value);
          setDirty(true);
          setOpen(true);
          setHighlight(0);
        }}
        onBlur={commitBlur}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown" || e.key === "ArrowUp") {
            e.preventDefault();
            if (!open) {
              openList();
              return;
            }
            const delta = e.key === "ArrowDown" ? 1 : -1;
            setHighlight((h) =>
              options.length ? (h + delta + options.length) % options.length : 0,
            );
          } else if (e.key === "Enter") {
            e.preventDefault();
            // Empty text reverts; it must not select the first currency.
            const commit = currencyEnterCommit(text, open ? options[highlight] : undefined);
            if (commit.action === "select") {
              select(commit.value);
            } else {
              revert();
              skipBlurCommit.current = true;
              inputRef.current?.blur();
            }
          } else if (e.key === "Escape") {
            e.preventDefault();
            revert();
            skipBlurCommit.current = true;
            inputRef.current?.blur();
          }
        }}
      />
      <span aria-hidden className="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 text-xs text-muted">
        ▾
      </span>
      {open && (
        <ul
          ref={listRef}
          id="currency-listbox"
          role="listbox"
          aria-label="Currencies"
          className="absolute left-0 top-full z-20 mt-1 max-h-64 w-40 overflow-y-auto rounded-2xl bg-card p-1 shadow-lg ring-1 ring-line"
        >
          {options.length === 0 ? (
            <li className="px-3 py-1.5 text-sm text-muted">No matches</li>
          ) : (
            options.map((c, i) => (
              <li
                key={c}
                id={`currency-option-${i}`}
                data-index={i}
                role="option"
                aria-selected={c === value}
                className={`cursor-pointer rounded-full px-3 py-1.5 text-sm ${
                  i === highlight ? "bg-accent-soft font-medium text-accent" : ""
                } ${c === value && i !== highlight ? "font-medium" : ""}`}
                onMouseDown={(e) => {
                  e.preventDefault();
                  select(c);
                }}
                onMouseEnter={() => setHighlight(i)}
              >
                {c}
              </li>
            ))
          )}
        </ul>
      )}
    </div>
  );
}

function ReportControls({
  search,
  onChange,
  dateField,
  showConversion = true,
  conversionModes = ["market", "cost", "units"],
  children,
}: {
  search: ReportSearch;
  onChange: (patch: ReportSearch) => void;
  dateField: "as_of" | "range";
  showConversion?: boolean;
  conversionModes?: Conversion[];
  children?: ReactNode;
}) {
  const status = useStatus();
  const conversion = search.conversion ?? "market";
  const currency = search.currency ?? status?.default_currency ?? "";
  const inputClass =
    "rounded-full bg-card px-3 py-1.5 text-sm ring-1 ring-line outline-none focus:ring-accent";
  // Time-span controls first, then the rest (conversion, currency,
  // and any page-specific children such as the tag filter) on
  // their own line.
  return (
    <div className="mb-6 flex flex-wrap items-center gap-2">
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
              onChange={(e) => onChange(rangeEditPatch(search, "from", e.target.value))}
            />
          </label>
          <label className="flex items-center gap-2 text-sm text-muted">
            To
            <input
              type="date"
              className={inputClass}
              value={search.to ?? todayIso()}
              onChange={(e) => onChange(rangeEditPatch(search, "to", e.target.value))}
            />
          </label>
        </>
      )}
      {/* Force the non-time controls onto their own line. */}
      <div aria-hidden="true" className="basis-full" />
      {showConversion && (
        <div className="flex rounded-full bg-card p-1 ring-1 ring-line">
          {conversionModes.map((mode) => (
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
      )}
      {conversion === "units" ? (
        // Placeholder keeps the toolbar layout (and page scroll
        // position) stable when the currency box hides in units mode.
        <div aria-hidden="true" className="h-[34px] w-32" />
      ) : (
        <CurrencyCombobox
          value={currency}
          currencies={status?.conversion_currencies ?? [currency]}
          pinned={status?.operating_currencies ?? []}
          onChange={(c) => onChange({ currency: c })}
          inputClass={inputClass}
        />
      )}
      {children}
    </div>
  );
}
/** Segmented Name | Amount ↓ | Amount ↑ control for account trees. */
function TreeSortControl({
  value,
  onChange,
}: {
  value: TreeSort;
  onChange: (sort: TreeSort) => void;
}) {
  return (
    <div
      className="flex rounded-full bg-card p-1 ring-1 ring-line"
      role="group"
      aria-label="Sort accounts"
    >
      {(
        [
          ["name", "Name", "Sort by account name"],
          ["amount-desc", "Amount ↓", "Sort by amount, largest first"],
          ["amount-asc", "Amount ↑", "Sort by amount, smallest first"],
        ] as [TreeSort, string, string][]
      ).map(([option, label, title]) => (
        <button
          key={option}
          title={title}
          aria-pressed={value === option}
          onClick={() => onChange(option)}
          className={`rounded-full px-3 py-1 text-sm transition ${
            value === option
              ? "bg-accent-soft font-medium text-accent"
              : "text-muted"
          }`}
        >
          {label}
        </button>
      ))}
    </div>
  );
}

function AccountTree({
  nodes,
  depth = 0,
  collapsed,
  onToggle,
  journalSearch,
}: {
  nodes: TreeNode[];
  depth?: number;
  collapsed: ReadonlySet<string>;
  onToggle: (account: string) => void;
  journalSearch?: JournalSearch;
}) {
  const navigate = useNavigate();
  return (
    <ul>
      {nodes.map((node) => {
        const hasChildren = node.children.length > 0;
        const isCollapsed = collapsed.has(node.account);
        return (
          <li key={node.account}>
            <div
              className="flex items-baseline justify-between gap-3 border-b border-line/60 py-[3px] text-sm leading-5 last:border-0"
              style={{ paddingLeft: depth * 16 }}
            >
              <span className="flex min-w-0 items-baseline">
                {hasChildren ? (
                  <button
                    aria-expanded={!isCollapsed}
                    aria-label={`${isCollapsed ? "Expand" : "Collapse"} ${node.account}`}
                    title={`${isCollapsed ? "Expand" : "Collapse"} ${node.account}`}
                    onClick={() => onToggle(node.account)}
                    className="mr-0.5 w-4 shrink-0 text-center text-[10px] text-muted transition hover:text-accent"
                  >
                    {isCollapsed ? "▸" : "▾"}
                  </button>
                ) : (
                  <span className="mr-0.5 w-4 shrink-0" aria-hidden="true" />
                )}
                <button
                  className={`truncate text-left hover:text-accent ${depth === 0 ? "font-semibold" : ""}`}
                  title={`Journal for ${node.account}`}
                  onClick={() =>
                    void navigate({
                      to: "/journal",
                      search: { ...journalSearch, account: node.account },
                    })
                  }
                >
                  {node.name}
                </button>
              </span>
              <span className="tabular shrink-0 text-right">
                {node.total !== null ? (
                  <>
                    {formatMoney(node.total, node.currency)}
                    {node.residuals.map((r) => (
                      <span
                        key={r.commodity}
                        className="ml-2 text-[13px] text-warn-ink"
                        title={`No price path to ${node.currency ?? "the selected currency"}; shown unconverted and excluded from the total`}
                      >
                        {Number(r.amount) < 0 ? "− " : "+ "}
                        {formatUnits(
                          r.amount.startsWith("-") ? r.amount.slice(1) : r.amount,
                          r.commodity,
                        )}
                      </span>
                    ))}
                  </>
                ) : (
                  <span className="text-[13px] text-muted">
                    {node.units.map((u) => formatUnits(u.amount, u.commodity)).join(" · ") ||
                      "—"}
                  </span>
                )}
              </span>
            </div>
            {hasChildren && !isCollapsed && (
              <AccountTree
                nodes={node.children}
                depth={depth + 1}
                collapsed={collapsed}
                onToggle={onToggle}
                journalSearch={journalSearch}
              />
            )}
          </li>
        );
      })}
    </ul>
  );
}

function collectParents(nodes: TreeNode[], into: string[] = []): string[] {
  for (const node of nodes) {
    if (node.children.length > 0) {
      into.push(node.account);
      collectParents(node.children, into);
    }
  }
  return into;
}

/** Report sections with shared collapse state and Expand/Collapse all.
 * When sort props are given, the sort control sits left on the same
 * row, right above the lists. */
function AccountSections({
  sections,
  children,
  journalSearch,
  sort,
  onSortChange,
}: {
  sections: TreeNode[];
  children?: ReactNode;
  journalSearch?: JournalSearch;
  sort?: TreeSort;
  onSortChange?: (sort: TreeSort) => void;
}) {
  const [collapsed, setCollapsed] = useState<ReadonlySet<string>>(new Set());
  const toggle = (account: string) =>
    setCollapsed((prev) => {
      const next = new Set(prev);
      if (next.has(account)) next.delete(account);
      else next.add(account);
      return next;
    });
  const controlClass =
    "rounded-full bg-card px-3 py-1 text-xs text-muted ring-1 ring-line transition hover:text-accent";
  return (
    <>
      <div className="mb-2 flex flex-wrap items-center justify-between gap-1.5">
        {sort !== undefined && onSortChange ? (
          <TreeSortControl value={sort} onChange={onSortChange} />
        ) : (
          <span />
        )}
        <div className="flex gap-1.5">
          <button className={controlClass} onClick={() => setCollapsed(new Set())}>
            Expand all
          </button>
          <button
            className={controlClass}
            onClick={() => setCollapsed(new Set(collectParents(sections)))}
          >
            Collapse all
          </button>
        </div>
      </div>
      <div className="grid items-start gap-3 lg:grid-cols-2">
        {sections.map((section) => (
          <Card key={section.account}>
            <AccountTree
              nodes={[section]}
              collapsed={collapsed}
              onToggle={toggle}
              journalSearch={journalSearch}
            />
          </Card>
        ))}
        {children}
      </div>
    </>
  );
}

function BalanceSheetPage() {
  const roots = useRoots();
  const search = balanceRoute.useSearch();
  const navigate = useNavigate({ from: balanceRoute.fullPath });
  const status = useStatus();
  const conversion = search.conversion ?? "market";
  const currency = search.currency ?? status?.default_currency;
  const query = useQuery({
    // Sort is client-side only; keep it out of the key to avoid refetching.
    queryKey: ["balance-sheet", { ...search, sort: undefined }, status?.snapshot_id],
    queryFn: ({ signal }) =>
      api.balanceSheet({ as_of: search.as_of, conversion, currency }, signal),
    enabled: !!status,
    // Keep previous report mounted while controls refetch; unmounting
    // collapses page height and the browser clamps scroll position.
    placeholderData: keepPreviousData,
  });
  const data = query.data;
  const totals = (data?.totals ?? {}) as Record<string, string | boolean | null>;
  // Supplied by the backend as a decimal string; no float math here.
  const netWorth = typeof totals.net_worth === "string" ? totals.net_worth : null;
  return (
    <>
      <h1 className="mb-4 text-xl font-semibold">Balance Sheet</h1>
      <ReportControls
        search={search}
        dateField="as_of"
        onChange={(patch) => void navigate({ search: (s) => ({ ...s, ...patch }), resetScroll: false })}
      />
      {query.isLoading && <p className="text-muted">Loading…</p>}
      {query.isError && <p className="text-error-ink">Failed to load balance sheet.</p>}
      {data && (
        <StaleSection stale={query.isPlaceholderData}>
          <WarningsHint warnings={data.warnings} />
          <div className="mb-4 grid gap-3 sm:grid-cols-3">
            <Headline label="Net worth" amount={netWorth} currency={data.currency} accent />
            <Headline label={roots.assets} amount={totals.assets as string} currency={data.currency} />
            <Headline
              label={roots.liabilities}
              amount={totals.liabilities as string}
              currency={data.currency}
            />
          </div>
          <AccountSections
            sections={sortSections(data.sections, parseTreeSort(search.sort))}
            sort={parseTreeSort(search.sort)}
            onSortChange={(sort) =>
              void navigate({
                search: (s) => ({ ...s, sort: sort === "name" ? undefined : sort }),
                resetScroll: false,
              })
            }
          >
            <Card>
              <div className="flex items-baseline justify-between py-[3px] text-sm leading-5">
                <span className="font-semibold">Net income (to date)</span>
                <span className="tabular">
                  {formatMoney(totals.net_income as string, data.currency)}
                </span>
              </div>
              <p className="mt-2 text-sm text-muted">
                {roots.assets} = {roots.liabilities} + {roots.equity} + net income. Click any
                account to see its journal.
              </p>
            </Card>
          </AccountSections>
        </StaleSection>
      )}
    </>
  );
}

function gainClass(row: HoldingRow): string {
  if (row.gain === null) return "";
  return Number(row.gain) < 0 ? "text-error-ink" : "text-accent";
}

const HOLDINGS_COLUMNS: { key: HoldingsSortKey; label: string }[] = [
  { key: "holding", label: "Holding" },
  { key: "units", label: "Units" },
  { key: "average_cost", label: "Avg cost" },
  { key: "price", label: "Price" },
  { key: "cost_basis", label: "Cost basis" },
  { key: "market_value", label: "Market value" },
  { key: "gain", label: "Gain" },
  { key: "gain_percent", label: "Gain %" },
];

function SortableHeader({
  label,
  sortKey,
  activeKey,
  direction,
  className,
  onSort,
}: {
  label: string;
  sortKey: HoldingsSortKey;
  activeKey: HoldingsSortKey;
  direction: SortDirection;
  className: string;
  onSort: (key: HoldingsSortKey) => void;
}) {
  const active = sortKey === activeKey;
  return (
    <th
      className={className}
      aria-sort={active ? (direction === "asc" ? "ascending" : "descending") : undefined}
    >
      <button
        onClick={() => onSort(sortKey)}
        title={`Sort by ${label}`}
        className={`inline-flex items-center gap-1 hover:text-ink ${
          active ? "text-ink" : ""
        }`}
      >
        {label}
        <span
          aria-hidden
          className={`text-[10px] ${active ? "text-accent" : "text-transparent"}`}
        >
          {active && direction === "asc" ? "▲" : "▼"}
        </span>
      </button>
    </th>
  );
}

function HoldingsPage() {
  const search = holdingsRoute.useSearch();
  const navigate = useNavigate({ from: holdingsRoute.fullPath });
  const status = useStatus();
  const currency = search.currency ?? status?.default_currency;
  const query = useQuery({
    // Sort state is client-side only; keep it out of the query key so
    // re-sorting never refetches.
    queryKey: ["holdings", search.as_of, currency, status?.snapshot_id],
    queryFn: ({ signal }) => api.holdings({ as_of: search.as_of, currency }, signal),
    enabled: !!status,
    placeholderData: keepPreviousData,
  });
  const data = query.data;
  const totals = (data?.totals ?? {}) as Record<string, string | boolean | null>;
  const sortKey: HoldingsSortKey = isHoldingsSortKey(search.sort)
    ? search.sort
    : "market_value";
  const direction: SortDirection =
    search.dir === "asc" || search.dir === "desc" ? search.dir : "desc";
  const rows = data ? sortHoldings(data.rows, sortKey, direction) : [];
  const onSort = (key: HoldingsSortKey) => {
    const nextDirection =
      key === sortKey
        ? direction === "asc"
          ? "desc"
          : "asc"
        : defaultDirection(key);
    const isDefault = key === "market_value" && nextDirection === "desc";
    void navigate({
      search: (s) => ({
        ...s,
        sort: isDefault ? undefined : key,
        dir: isDefault ? undefined : nextDirection,
      }),
      replace: true,
      resetScroll: false,
    });
  };
  const th =
    "pb-2.5 pl-6 text-right font-medium whitespace-nowrap text-muted first:pl-0 first:text-left";
  const td = "tabular py-3 pl-6 text-right align-top whitespace-nowrap";
  return (
    <>
      <h1 className="mb-4 text-xl font-semibold">Holdings</h1>
      <ReportControls
        search={search}
        dateField="as_of"
        showConversion={false}
        onChange={(patch) => void navigate({ search: (s) => ({ ...s, ...patch }), resetScroll: false })}
      />
      {query.isLoading && <p className="text-muted">Loading…</p>}
      {query.isError && <p className="text-error-ink">Failed to load holdings.</p>}
      {data && (
        <StaleSection stale={query.isPlaceholderData}>
          <WarningsHint warnings={data.warnings} />
          <div className="mb-4 grid gap-3 sm:grid-cols-3">
            <Headline
              label="Market value"
              amount={totals.market_value as string}
              currency={data.currency}
              accent
            />
            <Headline
              label="Cost basis"
              amount={totals.cost_basis as string}
              currency={data.currency}
            />
            <Headline
              label={
                totals.gain_percent
                  ? `Unrealized gain (${formatPercent(totals.gain_percent as string)})`
                  : "Unrealized gain"
              }
              amount={totals.gain as string | null}
              currency={data.currency}
            />
          </div>
          <Card>
            {data.rows.length === 0 ? (
              <p className="text-muted">
                No holdings — no positions with a cost basis as of {data.as_of}.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-line">
                      {HOLDINGS_COLUMNS.map((column) => (
                        <SortableHeader
                          key={column.key}
                          label={column.label}
                          sortKey={column.key}
                          activeKey={sortKey}
                          direction={direction}
                          className={th}
                          onSort={onSort}
                        />
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((row) => (
                      <tr
                        key={`${row.account}:${row.commodity}:${row.cost_currency}`}
                        className="border-b border-line/60 last:border-0"
                      >
                        <td className="py-3 pr-3 align-top">
                          <button
                            className="text-left hover:text-accent"
                            title={`Journal for ${row.account}`}
                            onClick={() =>
                              void navigate({
                                to: "/journal",
                                search: { account: row.account },
                              })
                            }
                          >
                            <span className="font-medium">{row.commodity}</span>
                            <span className="block text-xs text-muted">{row.account}</span>
                          </button>
                          {row.lots.length > 1 && (
                            <span className="block text-xs text-muted">
                              {row.lots
                                .map(
                                  (lot) =>
                                    `${formatUnits(lot.units, "").trim()} @ ${formatMoney(lot.cost_per_unit, row.cost_currency)}`,
                                )
                                .join(" · ")}
                            </span>
                          )}
                        </td>
                        <td className={td}>{formatUnits(row.units, "").trim()}</td>
                        <td className={td}>
                          {formatMoney(row.average_cost, row.cost_currency)}
                        </td>
                        <td className={td}>
                          {formatMoney(row.price, row.cost_currency)}
                          {row.price_date && (
                            <span className="block text-xs text-muted">{row.price_date}</span>
                          )}
                        </td>
                        <td className={td}>{formatMoney(row.cost_basis, data.currency)}</td>
                        <td className={`${td} font-medium`}>
                          {formatMoney(row.market_value, data.currency)}
                        </td>
                        <td className={td}>
                          <span className={gainClass(row)}>
                            {formatMoney(row.gain, data.currency)}
                          </span>
                        </td>
                        <td className={td}>
                          <span className={gainClass(row)}>
                            {formatPercent(row.gain_percent)}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
          <p className="mt-3 text-sm text-muted">
            Positions with a cost basis. Click a column header to sort; click a holding to
            see its account journal.
            {totals.incomplete === true &&
              " Some rows could not be valued, so the totals may be incomplete."}
          </p>
        </StaleSection>
      )}
    </>
  );
}


function metaSummary(meta: Record<string, unknown>): string {
  for (const key of ["name", "title", "issuer", "category"]) {
    const value = meta[key];
    if (typeof value === "string" && value) return value;
  }
  return "";
}

function CommoditiesPage() {
  const search = commoditiesRoute.useSearch();
  const navigate = useNavigate({ from: commoditiesRoute.fullPath });
  const status = useStatus();
  const query = useQuery({
    queryKey: ["commodities", status?.snapshot_id],
    queryFn: ({ signal }) => api.commodities(signal),
    enabled: !!status,
    placeholderData: keepPreviousData,
  });
  const searchText = useDebouncedSearchText(search.q, (q) =>
    void navigate({ search: { q }, replace: true, resetScroll: false }),
  );
  const needle = searchText.text.trim().toLowerCase();
  const rows = (query.data?.commodities ?? []).filter(
    (row) =>
      !needle ||
      row.commodity.toLowerCase().includes(needle) ||
      Object.values(row.meta).some((value) =>
        String(value).toLowerCase().includes(needle),
      ),
  );
  const th =
    "pb-2.5 pl-6 text-right font-medium whitespace-nowrap text-muted first:pl-0 first:text-left";
  const td = "tabular py-3 pl-6 text-right align-top whitespace-nowrap";
  return (
    <>
      <h1 className="mb-4 text-xl font-semibold">Commodities</h1>
      <div className="mb-4">
        <input
          type="search"
          value={searchText.text}
          placeholder="Search commodities…"
          aria-label="Search commodities"
          onChange={(e) => searchText.onChange(e.target.value)}
          onCompositionStart={searchText.onCompositionStart}
          onCompositionEnd={(e) => searchText.onCompositionEnd(e.currentTarget.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") searchText.commitNow();
          }}
          className="w-full max-w-sm rounded-lg bg-card px-3 py-2 text-sm ring-1 ring-line outline-none focus:ring-accent"
        />
      </div>
      {query.isLoading && <p className="text-muted">Loading…</p>}
      {query.isError && <p className="text-error-ink">Failed to load commodities.</p>}
      {query.data && (
        <StaleSection stale={query.isPlaceholderData}>
        <Card>
          {rows.length === 0 ? (
            <p className="text-muted">
              {needle
                ? `No commodities match “${searchText.text}”.`
                : "No commodities in this ledger."}
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-line">
                    <th className={th}>Commodity</th>
                    <th className={th}>Held units</th>
                    <th className={th}>Latest price</th>
                    <th className={th}>Prices</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row) => (
                    <tr
                      key={row.commodity}
                      className="cursor-pointer border-b border-line/60 last:border-0 hover:bg-accent-soft/40"
                      onClick={() =>
                        void navigate({
                          to: "/commodities/$commodity",
                          params: { commodity: row.commodity },
                        })
                      }
                    >
                      <td className="py-3 pr-3 align-top">
                        <span className="font-medium">{row.commodity}</span>
                        {metaSummary(row.meta) && (
                          <span className="block text-xs text-muted">
                            {metaSummary(row.meta)}
                          </span>
                        )}
                      </td>
                      <td className={td}>
                        {row.held_units !== null
                          ? formatUnits(row.held_units, "").trim()
                          : "—"}
                      </td>
                      <td className={td}>
                        {row.latest_prices.length === 0
                          ? "—"
                          : row.latest_prices.map((price) => (
                              <span key={price.currency} className="block">
                                {formatMoney(price.amount, price.currency)}
                                <span className="ml-1.5 text-xs text-muted">
                                  {price.date}
                                </span>
                              </span>
                            ))}
                      </td>
                      <td className={td}>{row.price_count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
        </StaleSection>
      )}
      <p className="mt-3 text-sm text-muted">
        Every commodity in the ledger — declared, priced, or held. Held units are
        asset and liability positions. Click a commodity for its price history.
      </p>
    </>
  );
}

const PRICE_TABLE_CAP = 200;

function CommodityPage() {
  const roots = useRoots();
  const { commodity } = commodityRoute.useParams();
  const navigate = useNavigate();
  const status = useStatus();
  const [showAllPrices, setShowAllPrices] = useState(false);
  const query = useQuery({
    queryKey: ["commodity", commodity, status?.snapshot_id],
    queryFn: ({ signal }) => api.commodity(commodity, signal),
    enabled: !!status,
    retry: false,
    placeholderData: keepPreviousData,
  });
  const data = query.data;
  const th =
    "pb-2.5 pl-6 text-right font-medium whitespace-nowrap text-muted first:pl-0 first:text-left";
  const td = "tabular py-3 pl-6 text-right align-top whitespace-nowrap";
  const priceRows = (data?.price_history ?? [])
    .flatMap((series) =>
      series.points.map((point) => ({ ...point, currency: series.currency })),
    )
    .sort((a, b) => b.date.localeCompare(a.date) || a.currency.localeCompare(b.currency));
  const visiblePrices = showAllPrices ? priceRows : priceRows.slice(0, PRICE_TABLE_CAP);
  const defaultFirst = <T extends { currency: string }>(items: T[]): T[] =>
    [...items].sort((a, b) =>
      a.currency === status?.default_currency
        ? -1
        : b.currency === status?.default_currency
          ? 1
          : a.currency.localeCompare(b.currency),
    );
  const metaEntries = Object.entries(data?.meta ?? {});
  return (
    <>
      <p className="mb-2 text-sm">
        <Link to="/commodities" className="text-muted hover:text-accent">
          ← Commodities
        </Link>
      </p>
      <h1 className="mb-4 text-xl font-semibold">
        {commodity}
        {data && metaSummary(data.meta) && (
          <span className="ml-2 text-base font-normal text-muted">
            {metaSummary(data.meta)}
          </span>
        )}
      </h1>
      {query.isLoading && <p className="text-muted">Loading…</p>}
      {query.isError && (
        <p className="text-error-ink">
          {query.error.message.startsWith("404")
            ? `Unknown commodity “${commodity}”.`
            : "Failed to load commodity."}
        </p>
      )}
      {data && (
        <StaleSection stale={query.isPlaceholderData} className="flex flex-col gap-4">
          <div className="grid gap-3 sm:grid-cols-3">
            <Card>
              <div className="text-sm text-muted">Held units</div>
              <div className="tabular mt-0.5 text-2xl font-semibold tracking-tight">
                {data.held_units !== null
                  ? formatUnits(data.held_units, commodity)
                  : "—"}
              </div>
            </Card>
            <Card>
              <div className="text-sm text-muted">Latest price</div>
              <div className="tabular mt-0.5 text-2xl font-semibold tracking-tight">
                {data.latest_prices.length === 0
                  ? "—"
                  : defaultFirst(data.latest_prices).map((price) => (
                      <span key={price.currency} className="block">
                        {formatMoney(price.amount, price.currency)}
                        <span className="ml-1.5 text-xs font-normal text-muted">
                          {price.date}
                        </span>
                      </span>
                    ))}
              </div>
            </Card>
            <Card>
              <div className="text-sm text-muted">Price directives</div>
              <div className="tabular mt-0.5 text-2xl font-semibold tracking-tight">
                {data.price_count}
              </div>
              {data.first_price_date && (
                <div className="text-xs text-muted">
                  {data.first_price_date} – {data.last_price_date}
                </div>
              )}
            </Card>
          </div>

          {metaEntries.length > 0 && (
            <Card>
              <h2 className="mb-2 text-sm font-semibold">Metadata</h2>
              <dl className="grid max-w-xl gap-x-6 gap-y-1 text-sm">
                {metaEntries.map(([key, value]) => (
                  <div key={key} className="flex justify-between gap-4">
                    <dt className="text-muted">{key}</dt>
                    <dd className="text-right">{String(value)}</dd>
                  </div>
                ))}
              </dl>
            </Card>
          )}

          <Card>
            <h2 className="mb-2 text-sm font-semibold">Price history</h2>
            {data.price_history.length === 0 ? (
              <p className="text-sm text-muted">
                No price directives for {commodity} in this ledger.
              </p>
            ) : (
              <LineChart
                series={priceChartSeries(defaultFirst(data.price_history))}
                currency={defaultFirst(data.price_history)[0].currency}
              />
            )}
          </Card>

          {data.positions.length > 0 && (
            <Card>
              <h2 className="mb-2 text-sm font-semibold">Held positions</h2>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-line">
                      <th className={th}>Account</th>
                      <th className={th}>Units</th>
                      <th className={th}>Avg cost</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.positions.map((position) => (
                      <tr
                        key={`${position.account}:${position.cost_currency ?? ""}`}
                        className="border-b border-line/60 last:border-0"
                      >
                        <td className="py-3 pr-3 align-top">
                          <button
                            className="text-left hover:text-accent"
                            title={`Journal for ${position.account}`}
                            onClick={() =>
                              void navigate({
                                to: "/journal",
                                search: { account: position.account },
                              })
                            }
                          >
                            {position.account}
                          </button>
                          {position.account.split(":")[0] === roots.assets && (
                            <Link
                              to="/holdings"
                              className="ml-2 text-xs text-muted hover:text-accent"
                            >
                              holdings
                            </Link>
                          )}
                        </td>
                        <td className={td}>{formatUnits(position.units, "").trim()}</td>
                        <td className={td}>
                          {position.average_cost !== null && position.cost_currency
                            ? formatMoney(position.average_cost, position.cost_currency)
                            : "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}

          {priceRows.length > 0 && (
            <Card>
              <h2 className="mb-2 text-sm font-semibold">Prices</h2>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-line">
                      <th className={th}>Date</th>
                      <th className={th}>Price</th>
                    </tr>
                  </thead>
                  <tbody>
                    {visiblePrices.map((row, i) => (
                      <tr
                        key={`${row.date}:${row.currency}:${i}`}
                        className="border-b border-line/60 last:border-0"
                      >
                        <td className="py-1.5 pr-3 align-top">{row.date}</td>
                        <td className="tabular py-1.5 text-right align-top">
                          {formatMoney(row.amount, row.currency)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {priceRows.length > PRICE_TABLE_CAP && (
                <p className="mt-2 text-sm text-muted">
                  {showAllPrices
                    ? `Showing all ${priceRows.length} prices. `
                    : `Showing the latest ${PRICE_TABLE_CAP} of ${priceRows.length} prices. `}
                  <button
                    className="text-accent hover:underline"
                    onClick={() => setShowAllPrices(!showAllPrices)}
                  >
                    {showAllPrices ? "Show fewer" : "Show all"}
                  </button>
                </p>
              )}
            </Card>
          )}
        </StaleSection>
      )}
    </>
  );
}

function IncomeStatementPage() {
  const roots = useRoots();
  const search = incomeRoute.useSearch();
  const navigate = useNavigate({ from: incomeRoute.fullPath });
  const status = useStatus();
  // Cost is a holdings/balance-sheet concept; flows offer market/units only.
  const conversion = search.conversion === "units" ? "units" : "market";
  const currency = search.currency ?? status?.default_currency;
  const range =
    search.from || search.to
      ? { from: search.from, to: search.to }
      : presetRange(search.preset);
  const query = useQuery({
    // Sort is client-side only; keep it out of the key to avoid refetching.
    queryKey: [
      "income-statement",
      { ...search, sort: undefined },
      range,
      status?.snapshot_id,
    ],
    queryFn: ({ signal }) =>
      api.incomeStatement({ ...range, conversion, currency, tag: search.tag }, signal),
    enabled: !!status,
    placeholderData: keepPreviousData,
  });
  const data = query.data;
  const totals = (data?.totals ?? {}) as Record<string, string | boolean | null>;
  const presets = [
    ["ytd", "Year to date"],
    ["whole-month", "Whole month"],
    ["last-12-months", "Last 12 months"],
    ["all", "All time"],
  ] as const;
  // Whole month is not a preset state: its button opens a month
  // picker, and choosing a month sets the From/To range. The button
  // stays highlighted, labeled with the month, whenever the current
  // range is exactly one whole month, and the picker reopens on
  // that month, highlighted. (A native month input cannot do both:
  // pre-selecting the month makes clicking it fire no change event,
  // and clearing it loses the selection.)
  const selectedWholeMonth = wholeMonthValue(range);
  const [monthPickerOpen, setMonthPickerOpen] = useState(false);
  const [pickerYear, setPickerYear] = useState(() => new Date().getFullYear());
  const monthPickerRef = useRef<HTMLSpanElement>(null);
  const applyWholeMonth = (month: string) => {
    setMonthPickerOpen(false);
    void navigate({
      search: (s) => ({
        ...s,
        ...wholeMonthRange(month),
        preset: undefined,
      }),
      resetScroll: false,
    });
  };
  const toggleMonthPicker = () => {
    if (!monthPickerOpen) {
      setPickerYear(
        selectedWholeMonth
          ? Number(selectedWholeMonth.slice(0, 4))
          : new Date().getFullYear(),
      );
    }
    setMonthPickerOpen(!monthPickerOpen);
  };
  useEffect(() => {
    if (!monthPickerOpen) return;
    const onPointerDown = (e: PointerEvent) => {
      if (!monthPickerRef.current?.contains(e.target as Node)) {
        setMonthPickerOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMonthPickerOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [monthPickerOpen]);
  const now = new Date();
  const monthNames = Array.from({ length: 12 }, (_, i) =>
    new Date(2000, i, 1).toLocaleDateString("en-US", { month: "short" }),
  );
  return (
    <>
      <h1 className="mb-4 text-xl font-semibold">Income Statement</h1>
      {/* Period presets, directly above the From/To fields: the
          time-span controls form one group, the rest follow. */}
      <div className="mb-2 flex flex-wrap items-center gap-2">
        {presets.map(([value, label]) => {
          const button = (
            <button
              onClick={() =>
                value === "whole-month"
                  ? toggleMonthPicker()
                  : void navigate({
                      search: (s) => ({
                        ...s,
                        preset: value,
                        from: undefined,
                        to: undefined,
                      }),
                      resetScroll: false,
                    })
              }
              className={`rounded-full px-3 py-1 text-sm ring-1 ring-line transition ${
                value === "whole-month"
                  ? selectedWholeMonth
                    ? "bg-accent-soft font-medium text-accent"
                    : "bg-card text-muted"
                  : activePreset(search) === value
                    ? "bg-accent-soft font-medium text-accent"
                    : "bg-card text-muted"
              }`}
            >
              {value === "whole-month" && selectedWholeMonth
                ? `Whole month · ${monthLabel(selectedWholeMonth)}`
                : label}
            </button>
          );
          if (value !== "whole-month") {
            return <span key={value}>{button}</span>;
          }
          return (
            <span key={value} ref={monthPickerRef} className="relative">
              {button}
              {monthPickerOpen && (
                <span className="absolute top-full left-0 z-20 mt-2 block w-64 rounded-xl bg-card p-3 shadow-lg ring-1 ring-line">
                  <span className="mb-2 flex items-center justify-between">
                    <button
                      aria-label="Previous year"
                      title="Previous year"
                      onClick={() => setPickerYear(pickerYear - 1)}
                      className="rounded-full px-2 py-0.5 text-sm text-muted transition hover:bg-accent-soft hover:text-accent"
                    >
                      ‹
                    </button>
                    <span className="text-sm font-medium">{pickerYear}</span>
                    <button
                      aria-label="Next year"
                      title="Next year"
                      disabled={pickerYear >= now.getFullYear()}
                      onClick={() => setPickerYear(pickerYear + 1)}
                      className="rounded-full px-2 py-0.5 text-sm text-muted transition hover:bg-accent-soft hover:text-accent disabled:opacity-40 disabled:hover:bg-transparent"
                    >
                      ›
                    </button>
                  </span>
                  <span className="grid grid-cols-3 gap-1">
                    {monthNames.map((name, i) => {
                      const month = `${pickerYear}-${String(i + 1).padStart(2, "0")}`;
                      const future =
                        pickerYear > now.getFullYear() ||
                        (pickerYear === now.getFullYear() && i > now.getMonth());
                      return (
                        <button
                          key={month}
                          disabled={future}
                          onClick={() => applyWholeMonth(month)}
                          className={`rounded-lg px-2 py-1.5 text-sm transition ${
                            month === selectedWholeMonth
                              ? "bg-accent-soft font-medium text-accent"
                              : "text-muted hover:bg-accent-soft/60 hover:text-ink"
                          } disabled:opacity-40 disabled:hover:bg-transparent`}
                        >
                          {name}
                        </button>
                      );
                    })}
                  </span>
                </span>
              )}
            </span>
          );
        })}
      </div>
      <ReportControls
        search={{ ...search, conversion, from: range.from, to: range.to }}
        dateField="range"
        conversionModes={["market", "units"]}
        onChange={(patch) => void navigate({ search: (s) => ({ ...s, ...patch }), resetScroll: false })}
      >
        <FuzzyAutocomplete
          value={search.tag ?? ""}
          items={status?.tags ?? []}
          label="Tag"
          placeholder="Tag…"
          widthClass="w-44"
          onChange={(tag) => void navigate({ search: (s) => ({ ...s, tag }), resetScroll: false })}
          inputClass="rounded-full bg-card px-3 py-1.5 text-sm ring-1 ring-line outline-none focus:ring-accent"
        />
        {search.tag && (
          <span className="flex items-center gap-2 text-sm text-muted">
            Showing only #{search.tag}
            <button
              className="text-accent underline"
              onClick={() =>
                void navigate({ search: (s) => ({ ...s, tag: undefined }), resetScroll: false })
              }
            >
              Clear
            </button>
          </span>
        )}
      </ReportControls>
      {query.isLoading && <p className="text-muted">Loading…</p>}
      {query.isError && <p className="text-error-ink">Failed to load income statement.</p>}
      {data && (
        <StaleSection stale={query.isPlaceholderData}>
          <WarningsHint warnings={data.warnings} />
          <div className="mb-4 grid gap-3 sm:grid-cols-3">
            <Headline label={roots.income} amount={totals.income as string} currency={data.currency} />
            <Headline
              label={roots.expenses}
              amount={totals.expenses as string}
              currency={data.currency}
            />
            <Headline label="Net" amount={totals.net as string} currency={data.currency} accent />
          </div>
          {/* Units mode has no single currency to break down by. */}
          {conversion !== "units" && data.currency !== null && (
            <div className="mb-4 grid gap-3 lg:grid-cols-2">
              <BreakdownCard
                title={`${roots.income} by category`}
                section={data.sections.find((s) => s.account === roots.income)}
                currency={data.currency}
                emptyLabel="No income in this period."
              />
              <BreakdownCard
                title={`${roots.expenses} by category`}
                section={data.sections.find((s) => s.account === roots.expenses)}
                currency={data.currency}
                emptyLabel="No expenses in this period."
              />
            </div>
          )}
          <AccountSections
            sections={sortSections(data.sections, parseTreeSort(search.sort))}
            journalSearch={{ tag: search.tag, from: range.from, to: range.to }}
            sort={parseTreeSort(search.sort)}
            onSortChange={(sort) =>
              void navigate({
                search: (s) => ({ ...s, sort: sort === "name" ? undefined : sort }),
                resetScroll: false,
              })
            }
          />
        </StaleSection>
      )}
    </>
  );
}

/** Donut of one income-statement section's level-2 categories. It
 * derives from the same tree the page already loaded, so the period
 * presets, custom range, tag filter, and currency all apply. */
function BreakdownCard({
  title,
  section,
  currency,
  emptyLabel,
}: {
  title: string;
  section: TreeNode | undefined;
  currency: string;
  emptyLabel: string;
}) {
  const { rows, total } = categoryBreakdown(section?.children ?? []);
  return (
    <Card className="flex h-full flex-col">
      <h3 className="mb-3 font-semibold">{title}</h3>
      {rows.length === 0 ? (
        <p className="py-6 text-center text-sm text-muted">{emptyLabel}</p>
      ) : (
        <Donut rows={rows} currency={currency} total={total} />
      )}
      {section?.incomplete && (
        <p className="mt-2 text-xs text-warn-ink">
          Incomplete — some amounts had no price and are excluded.
        </p>
      )}
    </Card>
  );
}

function HighlightedAccount({ account, positions }: { account: string; positions: number[] }) {
  if (positions.length === 0) return <>{account}</>;
  const marked = new Set(positions);
  return (
    <>
      {[...account].map((ch, i) =>
        marked.has(i) ? (
          <mark key={i} className="bg-transparent font-semibold text-accent">
            {ch}
          </mark>
        ) : (
          <span key={i}>{ch}</span>
        ),
      )}
    </>
  );
}

/** Filter input with Fava-style fuzzy autocomplete (accounts, tags). */
function FuzzyAutocomplete({
  value,
  items,
  label,
  placeholder,
  widthClass,
  onChange,
  inputClass,
}: {
  value: string;
  items: string[];
  label: string;
  placeholder: string;
  widthClass: string;
  onChange: (item: string | undefined) => void;
  inputClass: string;
}) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState(value);
  const [highlight, setHighlight] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLUListElement>(null);
  // Set before a programmatic blur (select/Enter/Escape) so the blur
  // handler does not commit the same edit a second time.
  const skipBlurCommit = useRef(false);
  const matches = open ? searchAccounts(items, text.replace(/^#/, "")) : [];

  useEffect(() => {
    if (!open) setText(value);
  }, [value, open]);

  useEffect(() => {
    scrollOptionIntoView(listRef.current, highlight);
  }, [highlight, open]);

  const select = (item: string) => {
    if (item !== value) onChange(item || undefined);
    setText(item);
    setOpen(false);
    skipBlurCommit.current = true;
    inputRef.current?.blur();
  };

  const revert = () => {
    setText(value);
    setOpen(false);
  };

  const commitBlur = () => {
    if (skipBlurCommit.current) {
      skipBlurCommit.current = false;
      return;
    }
    const commit = fuzzyBlurCommit(text, value, items);
    if (commit.action === "select") {
      onChange(commit.value);
      setText(commit.value);
      setOpen(false);
    } else if (commit.action === "clear") {
      onChange(undefined);
      setText("");
      setOpen(false);
    } else {
      revert();
    }
  };

  return (
    <div className="relative">
      <input
        ref={inputRef}
        role="combobox"
        aria-label={`${label} filter`}
        aria-expanded={open}
        aria-controls={`${label}-listbox`}
        aria-activedescendant={
          open && matches[highlight] ? `${label}-option-${highlight}` : undefined
        }
        aria-autocomplete="list"
        autoComplete="off"
        spellCheck={false}
        className={`${inputClass} ${widthClass}`}
        placeholder={placeholder}
        value={open ? text : value}
        onFocus={(e) => {
          setText(value);
          const current = searchAccounts(items, value.replace(/^#/, "")).findIndex(
            (match) => match.account === value,
          );
          setHighlight(Math.max(0, current));
          setOpen(true);
          e.target.select();
        }}
        onChange={(e) => {
          setText(e.target.value);
          setHighlight(0);
          setOpen(true);
        }}
        onBlur={commitBlur}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown" || e.key === "ArrowUp") {
            e.preventDefault();
            if (!open) {
              setOpen(true);
              return;
            }
            const delta = e.key === "ArrowDown" ? 1 : -1;
            setHighlight((h) =>
              matches.length ? (h + delta + matches.length) % matches.length : 0,
            );
          } else if (e.key === "Enter") {
            e.preventDefault();
            // Empty text clears the filter; it must not select the
            // first suggestion. Otherwise a highlighted suggestion
            // wins, or the raw text applies as typed.
            const commit = fuzzyEnterCommit(text, matches[highlight]?.account);
            select(commit.action === "select" ? commit.value : "");
          } else if (e.key === "Escape") {
            e.preventDefault();
            revert();
            skipBlurCommit.current = true;
            inputRef.current?.blur();
          }
        }}
      />
      {open && (
        <ul
          ref={listRef}
          id={`${label}-listbox`}
          role="listbox"
          aria-label={label}
          className="absolute left-0 top-full z-20 mt-1 max-h-72 w-96 max-w-[90vw] overflow-y-auto rounded-2xl bg-card p-1 shadow-lg ring-1 ring-line"
        >
          {matches.length === 0 ? (
            <li className="px-3 py-1.5 text-sm text-muted">No matches</li>
          ) : (
            matches.map((match, i) => (
              <li
                key={match.account}
                id={`${label}-option-${i}`}
                data-index={i}
                role="option"
                aria-selected={match.account === value}
                className={`cursor-pointer truncate rounded-full px-3 py-1.5 font-mono text-[13px] ${
                  i === highlight ? "bg-accent-soft text-accent" : ""
                }`}
                onMouseDown={(e) => {
                  e.preventDefault();
                  select(match.account);
                }}
                onMouseEnter={() => setHighlight(i)}
              >
                <HighlightedAccount account={match.account} positions={match.positions} />
              </li>
            ))
          )}
        </ul>
      )}
    </div>
  );
}

function Segmented({
  options,
  value,
  onChange,
  label,
}: {
  options: { value: string; label: string; title?: string }[];
  value: string;
  onChange: (value: string) => void;
  label: string;
}) {
  return (
    <div className="flex rounded-full bg-card p-1 ring-1 ring-line" role="group" aria-label={label}>
      {options.map((option) => (
        <button
          key={option.value}
          onClick={() => onChange(option.value)}
          aria-pressed={value === option.value}
          aria-label={option.title}
          title={option.title}
          className={`rounded-full px-3 py-1 text-sm transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
            value === option.value
              ? "cursor-default bg-accent-soft font-medium text-accent shadow-sm"
              : "cursor-pointer text-muted hover:bg-canvas hover:text-ink hover:shadow-sm active:bg-accent-soft"
          }`}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}

const dashboardStarter = (assetsRoot: string) => `# Add your own charts in fiboard.toml, next to your ledger:
[[dashboard.widgets]]
type = "allocation"
title = "By category"
accounts = ["${assetsRoot}"]
group_by = ["account-metadata:category", "commodity-metadata:category"]
default_label = "Uncategorized"

[[dashboard.widgets]]
type = "allocation"
title = "By location"
accounts = ["${assetsRoot}"]
group_by = "account-metadata:location"
default_label = "Unspecified"`;

function WidgetCard({ widget }: { widget: DashboardWidget }) {
  const warnings = widget.warnings.filter((w) => w.severity === "warning");
  return (
    <Card className="flex h-full flex-col">
      <h3 className="mb-3 font-semibold">{widget.title}</h3>
      {widget.error ? (
        <p className="text-sm text-error-ink">{widget.error}</p>
      ) : widget.type === "allocation" ? (
        widget.rows.length === 0 ? (
          <p className="py-6 text-center text-sm text-muted">No balances match.</p>
        ) : (
          <Donut rows={widget.rows} currency={widget.currency} total={widget.total} />
        )
      ) : widget.type === "series" ? (
        <LineChart
          currency={widget.currency}
          series={widget.series.map((s) => ({
            label: s.label,
            points: s.points.map((p) => ({
              label: p.label,
              value: Number(p.value),
              incomplete: p.incomplete,
            })),
          }))}
        />
      ) : widget.type === "bars" ? (
        <GroupedBars
          currency={widget.currency}
          buckets={widget.buckets.map((b) => ({
            label: b.label,
            incomplete: b.incomplete,
            values: b.values.map((v) => ({ label: v.label, value: Number(v.value) })),
          }))}
        />
      ) : widget.rows.length === 0 ? (
        <p className="py-6 text-center text-sm text-muted">No balances match.</p>
      ) : (
        <ul className="space-y-1.5 text-sm">
          {widget.rows.map((row) => (
            <li key={row.label} className="flex items-baseline gap-3">
              <span className="min-w-0 flex-1 truncate" title={row.label}>
                {row.label}
              </span>
              <span className="tabular">{formatMoney(row.amount, widget.currency)}</span>
              <span className="tabular w-14 text-right text-muted">
                {row.percent !== null ? `${Number(row.percent).toFixed(1)}%` : "—"}
              </span>
            </li>
          ))}
          {widget.total !== null && (
            <li className="flex items-baseline gap-3 border-t border-line pt-1.5 font-medium">
              <span className="flex-1">Total</span>
              <span className="tabular">{formatMoney(widget.total, widget.currency)}</span>
              <span className="w-14" />
            </li>
          )}
        </ul>
      )}
      {!widget.error && widget.incomplete && (
        <p className="mt-2 text-xs text-warn-ink">
          Incomplete — some amounts had no price and are excluded.
        </p>
      )}
      {warnings.map((w, i) => (
        <p key={i} className="mt-1 text-xs text-warn-ink">
          {w.message}
        </p>
      ))}
    </Card>
  );
}

const PERIOD_OPTIONS = [
  { value: "6m", label: "6M" },
  { value: "12m", label: "12M" },
  { value: "2y", label: "2Y" },
  { value: "5y", label: "5Y" },
  { value: "all", label: "All" },
];
const GRANULARITY_OPTIONS = [
  { value: "monthly", label: "M", title: "Monthly" },
  { value: "yearly", label: "Y", title: "Yearly" },
];

function OverviewCard({
  title,
  period,
  granularity,
  onPeriod,
  onGranularity,
  children,
}: {
  title: string;
  period: string;
  granularity: string;
  onPeriod: (value: string) => void;
  onGranularity: (value: string) => void;
  children: ReactNode;
}) {
  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-semibold">{title}</h3>
        <div className="flex flex-wrap items-center gap-2">
          <Segmented
            label={`${title} period`}
            value={period}
            onChange={onPeriod}
            options={PERIOD_OPTIONS}
          />
          <Segmented
            label={`${title} granularity`}
            value={granularity}
            onChange={onGranularity}
            options={GRANULARITY_OPTIONS}
          />
        </div>
      </div>
      {children}
    </Card>
  );
}

function DashboardPage() {
  const roots = useRoots();
  const search = dashboardRoute.useSearch();
  const navigate = useNavigate({ from: dashboardRoute.fullPath });
  const status = useStatus();
  const nwPeriod = search.nw_period ?? "5y";
  const iePeriod = search.ie_period ?? "12m";
  const currency = search.currency ?? status?.default_currency;
  const query = useQuery({
    queryKey: ["dashboard", search, status?.snapshot_id],
    queryFn: ({ signal }) =>
      api.dashboard({
        nw_period: nwPeriod,
        nw_granularity: search.nw_granularity,
        ie_period: iePeriod,
        ie_granularity: search.ie_granularity,
        currency,
        as_of: search.as_of,
      }, signal),
    enabled: !!status,
    // Keep the charts (and their header controls) mounted while a
    // period/granularity change refetches.
    placeholderData: keepPreviousData,
  });
  const data = query.data;
  // Effective granularity mirrors the backend defaults, so the
  // segmented control shows the right selection before data loads.
  const nwGranularity = search.nw_granularity ?? "monthly";
  const ieGranularity =
    search.ie_granularity ??
    (iePeriod === "5y" || iePeriod === "all" ? "yearly" : "monthly");
  const patch = (p: DashboardSearch) =>
    void navigate({ search: (s) => ({ ...s, ...p }), resetScroll: false });
  const inputClass =
    "rounded-full bg-card px-3 py-1.5 text-sm ring-1 ring-line outline-none focus:ring-accent";
  const lastPoint = data?.overview.net_worth[data.overview.net_worth.length - 1];
  // Backend-supplied decimal string; null when the point is incomplete
  // (market excludes unpriced positions, book includes their cost).
  const gain = lastPoint?.gain ?? null;

  return (
    <>
      <h1 className="mb-4 text-xl font-semibold">Dashboard</h1>
      <div className="mb-6 flex flex-wrap items-center gap-2">
        <CurrencyCombobox
          value={currency ?? ""}
          currencies={status?.conversion_currencies ?? [currency ?? ""]}
          pinned={status?.operating_currencies ?? []}
          onChange={(c) => patch({ currency: c })}
          inputClass={inputClass}
        />
        <label className="flex items-center gap-2 text-sm text-muted">
          As of
          <input
            type="date"
            className={inputClass}
            value={search.as_of ?? todayIso()}
            onChange={(e) => patch({ as_of: e.target.value })}
          />
        </label>
      </div>
      {query.isLoading && <p className="text-muted">Loading…</p>}
      {query.isError && <p className="text-error-ink">Failed to load dashboard.</p>}
      {data && (
        <StaleSection stale={query.isPlaceholderData}>
          <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-muted">
            Overview
          </h2>
          {lastPoint && (
            <div className="mb-4 grid gap-3 sm:grid-cols-3">
              <Headline
                label="Net worth (market)"
                amount={lastPoint.market}
                currency={data.currency}
                accent
              />
              <Headline label="Net worth (book)" amount={lastPoint.book} currency={data.currency} />
              <Headline label="Unrealized gain" amount={gain} currency={data.currency} />
            </div>
          )}
          <div className="flex flex-col gap-3">
            <OverviewCard
              title="Net worth"
              period={nwPeriod}
              granularity={nwGranularity}
              onPeriod={(value) => patch({ nw_period: value })}
              onGranularity={(value) => patch({ nw_granularity: value })}
            >
              <LineChart
                currency={data.currency}
                series={[
                  {
                    label: "Market",
                    points: data.overview.net_worth.map((p) => ({
                      label: p.label,
                      value: Number(p.market),
                      incomplete: p.incomplete,
                    })),
                  },
                  {
                    label: "Book",
                    points: data.overview.net_worth.map((p) => ({
                      label: p.label,
                      value: Number(p.book),
                      incomplete: p.incomplete,
                    })),
                  },
                ]}
              />
            </OverviewCard>
            <OverviewCard
              title="Income vs expenses"
              period={iePeriod}
              granularity={ieGranularity}
              onPeriod={(value) => patch({ ie_period: value })}
              onGranularity={(value) => patch({ ie_granularity: value })}
            >
              <GroupedBars
                currency={data.currency}
                buckets={data.overview.income_expenses.map((b) => ({
                  label: b.label,
                  incomplete: b.incomplete,
                  values: [
                    { label: "Income", value: Number(b.income) },
                    { label: "Expenses", value: Number(b.expenses) },
                  ],
                }))}
              />
            </OverviewCard>
          </div>
          <h2 className="mb-3 mt-8 text-sm font-semibold uppercase tracking-wide text-muted">
            Custom
          </h2>
          {data.widgets.length === 0 ? (
            <Card>
              <p className="mb-3 text-sm text-muted">
                No custom charts yet. Declare your own breakdowns in{" "}
                <code className="font-mono text-[13px]">fiboard.toml</code> next to your
                ledger — grouping can follow your account structure or metadata you
                annotate in the ledger:
              </p>
              <pre className="overflow-x-auto rounded-lg bg-canvas p-3 font-mono text-xs leading-relaxed">
                {dashboardStarter(roots.assets)}
              </pre>
            </Card>
          ) : (
            <div className="grid gap-3 lg:grid-cols-2">
              {data.widgets.map((widget, i) => (
                <WidgetCard key={`${widget.title}-${i}`} widget={widget} />
              ))}
            </div>
          )}
        </StaleSection>
      )}
    </>
  );
}

function JournalPage() {
  const search = journalRoute.useSearch();
  const navigate = useNavigate({ from: journalRoute.fullPath });
  const status = useStatus();
  const accounts = useQuery({
    queryKey: ["accounts"],
    queryFn: ({ signal }) => api.accounts(signal),
  });
  const [expanded, setExpanded] = useState<string | null>(null);
  const pageSize = 100;
  const query = useInfiniteQuery({
    queryKey: ["journal", search, status?.snapshot_id],
    queryFn: ({ pageParam, signal }) =>
      api.journal({ ...search, limit: pageSize, offset: pageParam }, signal),
    initialPageParam: 0,
    getNextPageParam: (last, pages) =>
      pages.length * pageSize < last.total ? pages.length * pageSize : undefined,
    enabled: !!status,
    placeholderData: keepPreviousData,
  });
  const transactions: Transaction[] =
    query.data?.pages.flatMap((page) => page.transactions) ?? [];
  const total = query.data?.pages[0]?.total;
  const kind = listKind({
    hasData: !!query.data,
    isLoading: query.isLoading,
    isError: query.isError,
    count: transactions.length,
  });

  const parentRef = useRef<HTMLDivElement>(null);
  const virtualizer = useVirtualizer({
    count: transactions.length,
    getScrollElement: () => parentRef.current,
    estimateSize: () => 64,
    overscan: 8,
  });

  const inputClass =
    "rounded-full bg-card px-3 py-1.5 text-sm ring-1 ring-line outline-none focus:ring-accent";
  const patch = (p: JournalSearch, replace = false) =>
    void navigate({ search: (s) => ({ ...s, ...p }), replace, resetScroll: false });
  const searchText = useDebouncedSearchText(search.q, (q) => patch({ q }, true));

  return (
    <>
      <h1 className="mb-4 text-xl font-semibold">Journal</h1>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <input
          type="search"
          className={inputClass}
          placeholder="Search payee, narration, account…"
          aria-label="Search transactions"
          value={searchText.text}
          onChange={(e) => searchText.onChange(e.target.value)}
          onCompositionStart={searchText.onCompositionStart}
          onCompositionEnd={(e) => searchText.onCompositionEnd(e.currentTarget.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") searchText.commitNow();
          }}
        />
        <FuzzyAutocomplete
          value={search.account ?? ""}
          items={(accounts.data?.accounts ?? []).map((a) => a.account)}
          label="Account"
          placeholder="Account…"
          widthClass="w-72"
          onChange={(account) => patch({ account })}
          inputClass={inputClass}
        />
        <FuzzyAutocomplete
          value={search.tag ?? ""}
          items={status?.tags ?? []}
          label="Tag"
          placeholder="Tag…"
          widthClass="w-44"
          onChange={(tag) => patch({ tag })}
          inputClass={inputClass}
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
        {(search.account || search.tag || searchText.text || search.from || search.to) && (
          <button
            className="text-sm text-accent underline"
            onClick={() => void navigate({ search: {}, resetScroll: false })}
          >
            Clear filters
          </button>
        )}
        <span className="ml-auto text-sm text-muted">
          {total === undefined ? "…" : `${total} transactions`}
        </span>
      </div>
      {accounts.isError && (
        <ErrorNotice
          message={`Account suggestions couldn't load (${errorMessage(accounts.error)}); you can still type an account name.`}
          onRetry={() => void accounts.refetch()}
        />
      )}
      {kind === "ready" && query.isError && (
        <ErrorNotice
          message={`Couldn't load more transactions (${errorMessage(query.error)}); the list below may be incomplete.`}
          onRetry={() => void query.fetchNextPage()}
        />
      )}
      <StaleSection stale={query.isPlaceholderData}>
      <Card className="!p-0">
        <div ref={parentRef} className="h-[65vh] overflow-auto px-6">
          {kind === "loading" && (
            <p className="py-10 text-center text-muted">Loading…</p>
          )}
          {kind === "error" && (
            <div className="py-10">
              <ErrorNotice
                message={`Couldn't load transactions (${errorMessage(query.error)}).`}
                onRetry={() => void query.refetch()}
              />
            </div>
          )}
          {kind === "empty" && (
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
      </StaleSection>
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
    queryFn: ({ signal }) => api.transaction(txn.id, signal),
    enabled: expanded,
  });
  const shown = detail.data ?? txn;
  const detailError = expanded && detail.isError;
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
          {detailError && (
            <p role="alert" className="text-error-ink">
              Couldn't load full transaction detail ({errorMessage(detail.error)});
              showing the summary.
            </p>
          )}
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
