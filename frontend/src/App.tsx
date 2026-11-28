import { FormEvent, MouseEvent, ReactNode, useCallback, useEffect, useMemo, useState } from "react";

type Page =
  | "overview"
  | "transactions"
  | "analytics"
  | "budgets"
  | "recurring"
  | "achievements"
  | "notifications"
  | "reports"
  | "profile"
  | "assistant";
type Category = {
  id: number;
  name: string;
  user_id: number | null;
  kind: "expense" | "income";
  icon: string;
  color: string;
  parent_id: number | null;
};
type Account = {
  id: number;
  name: string;
  opening_balance: string;
  balance: string;
  currency_code: string;
  is_active: boolean;
};
type Expense = {
  id: number;
  amount: string;
  kind: "expense" | "income" | "transfer";
  category_id: number | null;
  category: Category | null;
  account_id: number | null;
  source_account_id: number | null;
  destination_account_id: number | null;
  currency_code: string;
  payment_method: string;
  description: string;
  occurred_on: string;
};
type Budget = {
  id: number;
  category: string;
  month_start: string;
  amount: string;
  spent: string;
  utilization_percent: number;
  remaining: string;
  currency_code: string;
};
type Summary = {
  period: string;
  start_date: string;
  end_date: string;
  currency_code: string;
  income: string;
  expenses: string;
  net_balance: string;
  net_cash_flow: string;
  savings_rate_percent: number | null;
  average_daily_spending: string;
  category_expenses: { category: string; amount: string }[];
  account_balances: Account[];
  budgets: Budget[];
};
type Profile = {
  user_id: number;
  email: string;
  full_name: string | null;
  avatar_url: string | null;
  currency_code: string;
  timezone: string;
  current_streak: number;
  longest_streak: number;
  total_completed_days: number;
  account_created_at: string;
  total_achievements_unlocked: number;
  reminders_enabled: boolean;
  reminder_time: string;
  theme: "system" | "light" | "dark";
};
type TransactionPage = { items: Expense[]; total: number; page: number; page_size: number };
type SearchRecord = { query: string; searched_at: string };
type Recurring = {
  id: number;
  kind: "expense" | "income" | "transfer";
  amount: string;
  currency_code: string;
  category_id: number | null;
  account_id: number | null;
  source_account_id: number | null;
  destination_account_id: number | null;
  description: string;
  payment_method: string;
  start_date: string;
  next_due_date: string;
  end_date: string | null;
  interval_unit: string;
  interval_count: number;
  custom_interval_days: number | null;
  is_active: boolean;
};
type Occurrence = {
  id: number;
  template_id: number;
  scheduled_date: string;
  status: string;
  expense_id: number | null;
  description: string;
  amount: string;
  currency_code: string;
  kind: string;
};
type Notification = {
  id: number;
  kind: string;
  title: string;
  message: string;
  read_at: string | null;
  created_at: string;
};
type Achievement = {
  key: string;
  name: string;
  description: string;
  icon: string;
  unlocked_at: string | null;
};
type Analytics = {
  start_date: string;
  end_date: string;
  currency_code: string;
  daily: { date: string; income: string; expenses: string }[];
  category_expenses: { category: string; amount: string }[];
  payment_methods: { payment_method: string; amount: string }[];
  weekday_expenses: { weekday: string; amount: string }[];
  highest_spending_day: { date: string; expenses: string } | null;
  previous_period: { start_date: string; end_date: string; expenses: string };
  expense_change_percent: number | null;
  totals: Summary;
};

const today = () => {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60_000).toISOString().slice(0, 10);
};
const currentMonth = () => today().slice(0, 7);
const currencies = ["INR", "USD", "EUR", "GBP", "CAD", "AUD", "JPY"];
const money = (value: string | number, currency = "INR") =>
  new Intl.NumberFormat(undefined, {
    style: "currency",
    currency,
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(Number(value) || 0);
const errorMessage = (reason: unknown, fallback: string) =>
  reason instanceof Error ? reason.message : fallback;

const navigation: { page: Page; label: string; icon: string }[] = [
  { page: "overview", label: "Overview", icon: "◫" },
  { page: "transactions", label: "Transactions", icon: "↕" },
  { page: "analytics", label: "Analytics", icon: "▥" },
  { page: "budgets", label: "Budgets", icon: "◉" },
  { page: "recurring", label: "Recurring", icon: "⟳" },
  { page: "achievements", label: "Streaks & awards", icon: "✦" },
  { page: "notifications", label: "Notifications", icon: "♢" },
  { page: "reports", label: "Reports", icon: "⇩" },
  { page: "profile", label: "Profile", icon: "◎" },
  { page: "assistant", label: "AI assistant", icon: "✳" },
];

export default function App() {
  const [token, setToken] = useState(localStorage.getItem("access_token") ?? "");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [register, setRegister] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [activePage, setActivePage] = useState<Page>("overview");
  const [profile, setProfile] = useState<Profile | null>(null);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [categories, setCategories] = useState<Category[]>([]);
  const [frequentCategories, setFrequentCategories] = useState<Category[]>([]);
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [budgets, setBudgets] = useState<Budget[]>([]);
  const [budgetMonth, setBudgetMonth] = useState(currentMonth());
  const [recentTransactions, setRecentTransactions] = useState<Expense[]>([]);
  const [transactions, setTransactions] = useState<TransactionPage>({
    items: [],
    total: 0,
    page: 1,
    page_size: 20,
  });
  const [transactionFilters, setTransactionFilters] = useState({
    q: "",
    kind: "",
    start_date: "",
    end_date: "",
    category_id: "",
    account_id: "",
    payment_method: "",
    currency_code: "",
    sort_by: "occurred_on",
    sort_order: "desc",
  });
  const [transactionPage, setTransactionPage] = useState(1);
  const [recentSearches, setRecentSearches] = useState<SearchRecord[]>([]);
  const [selectedTransaction, setSelectedTransaction] = useState<Expense | null>(null);
  const [editingTransaction, setEditingTransaction] = useState<Expense | null>(null);
  const [analytics, setAnalytics] = useState<Analytics | null>(null);
  const [reportStart, setReportStart] = useState(`${currentMonth()}-01`);
  const [reportEnd, setReportEnd] = useState(today());
  const [recurring, setRecurring] = useState<Recurring[]>([]);
  const [occurrences, setOccurrences] = useState<Occurrence[]>([]);
  const [achievements, setAchievements] = useState<Achievement[]>([]);
  const [activity, setActivity] = useState<{ current_streak: number; longest_streak: number; total_completed_days: number; days: { completed_date: string; source: string }[] } | null>(null);
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [assistantQuestion, setAssistantQuestion] = useState("");
  const [assistantAnswer, setAssistantAnswer] = useState("");
  const [assistantHistory, setAssistantHistory] = useState<{ question: string; answer: string }[]>([]);
  const [transactionFormKind, setTransactionFormKind] = useState<Expense["kind"]>("expense");
  const [selectedCategoryId, setSelectedCategoryId] = useState("");
  const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/+$/, "")
    || "http://127.0.0.1:8000";
  const apiUrl = (path: string) => `${apiBaseUrl}${path.startsWith("/") ? path : `/${path}`}`;

  const api = useCallback(async <T,>(path: string, options: RequestInit = {}): Promise<T> => {
    const response = await fetch(apiUrl(path), {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...options.headers,
      },
    });
    const body = response.status === 204 ? {} : await response.json().catch(() => ({}));
    if (!response.ok) {
      if (response.status === 401) {
        localStorage.removeItem("access_token");
        setToken("");
      }
      const statusMessages: Record<number, string> = {
        401: "Your session has expired. Please sign in again.",
        403: "You do not have permission to perform this action.",
        404: "The requested resource was not found.",
        422: "Please check the submitted information.",
        500: "The server encountered an error. Please try again.",
      };
      throw new Error(body.detail ?? statusMessages[response.status] ?? `Request failed (${response.status}).`);
    }
    return body as T;
  }, [token]);

  const loadTransactions = useCallback(async (
    page = transactionPage,
    filters = transactionFilters,
  ) => {
    try {
      const params = new URLSearchParams({
        page: String(page),
        page_size: "20",
        sort_by: filters.sort_by,
        sort_order: filters.sort_order,
      });
      Object.entries(filters).forEach(([key, value]) => {
        if (value) params.set(key, value);
      });
      const result = await api<TransactionPage>(`/api/expenses?${params.toString()}`);
      setTransactions(result);
      setTransactionPage(page);
      if (filters.q.trim()) {
        setRecentSearches(await api<SearchRecord[]>("/api/search-history"));
      }
    } catch (reason) {
      setError(errorMessage(reason, "Could not load transaction history."));
    }
  }, [api, transactionFilters, transactionPage]);

  const refresh = useCallback(async () => {
    if (!token) return;
    try {
      const [dashboard, categoryData, frequentData, unread] = await Promise.all([
        api<{ summary: Summary; profile: Profile; recent_transactions: Expense[] }>("/api/dashboard"),
        api<Category[]>("/api/categories"),
        api<Category[]>("/api/categories/frequent?limit=8"),
        api<Notification[]>("/api/notifications?unread_only=true&limit=100"),
      ]);
      setSummary(dashboard.summary);
      setProfile(dashboard.profile);
      setRecentTransactions(dashboard.recent_transactions);
      setCategories(categoryData);
      setFrequentCategories(frequentData);
      setAccounts(dashboard.summary.account_balances);
      setBudgets(dashboard.summary.budgets);
      setUnreadCount(unread.length);
      setError("");
    } catch (reason) {
      setError(errorMessage(reason, "Could not load your account."));
    }
  }, [api, token]);

  useEffect(() => { void refresh(); }, [refresh]);
  useEffect(() => {
    if (profile?.theme) document.documentElement.dataset.theme = profile.theme;
  }, [profile?.theme]);
  useEffect(() => {
    if (token && activePage === "transactions") void loadTransactions(1);
  }, [activePage, token, loadTransactions]);

  const loadRecurring = useCallback(async () => {
    const [templates, upcoming] = await Promise.all([
      api<Recurring[]>("/api/recurring"),
      api<Occurrence[]>("/api/recurring/occurrences"),
    ]);
    setRecurring(templates);
    setOccurrences(upcoming);
  }, [api]);
  const loadBudgets = useCallback(async () => {
    const rows = await api<Budget[]>(`/api/budgets?month_start=${budgetMonth}-01`);
    setBudgets(rows);
  }, [api, budgetMonth]);
  const loadActivity = useCallback(async () => {
    const [awards, days] = await Promise.all([
      api<Achievement[]>("/api/achievements"),
      api<typeof activity>("/api/activity"),
    ]);
    setAchievements(awards);
    setActivity(days);
  }, [api]);
  const loadNotifications = useCallback(async () => {
    const rows = await api<Notification[]>("/api/notifications?limit=100");
    setNotifications(rows);
    setUnreadCount(rows.filter((item) => !item.read_at).length);
  }, [api]);
  const loadAnalytics = useCallback(async () => {
    try {
      const data = await api<Analytics>(
        `/api/analytics?start_date=${reportStart}&end_date=${reportEnd}&currency_code=${profile?.currency_code ?? "INR"}`,
      );
      setAnalytics(data);
    } catch (reason) {
      setError(errorMessage(reason, "Could not load analytics."));
    }
  }, [api, profile?.currency_code, reportEnd, reportStart]);

  useEffect(() => {
    if (!token) return;
    if (activePage === "recurring") void loadRecurring().catch((reason) => setError(errorMessage(reason, "Could not load recurring entries.")));
    if (activePage === "budgets") void loadBudgets().catch((reason) => setError(errorMessage(reason, "Could not load budgets.")));
    if (activePage === "achievements") void loadActivity().catch((reason) => setError(errorMessage(reason, "Could not load achievements.")));
    if (activePage === "notifications") void loadNotifications().catch((reason) => setError(errorMessage(reason, "Could not load notifications.")));
    if (activePage === "analytics") void loadAnalytics();
  }, [activePage, token, loadActivity, loadAnalytics, loadBudgets, loadNotifications, loadRecurring]);

  async function authenticate(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const result = await api<{ access_token: string }>(
        `/api/auth/${register ? "register" : "login"}`,
        {
          method: "POST",
          body: JSON.stringify({
            email,
            password,
            timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
          }),
        },
      );
      localStorage.setItem("access_token", result.access_token);
      setToken(result.access_token);
      setPassword("");
    } catch (reason) {
      setError(errorMessage(reason, "Sign-in failed."));
    } finally {
      setBusy(false);
    }
  }

  async function addTransaction(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const kind = String(form.get("kind"));
    setBusy(true);
    try {
      await api("/api/expenses", {
        method: "POST",
        body: JSON.stringify({
          amount: form.get("amount"),
          kind,
          category_id: kind === "transfer" || !form.get("category") ? null : Number(form.get("category")),
          account_id: kind === "transfer" || !form.get("account") ? null : Number(form.get("account")),
          source_account_id: kind !== "transfer" || !form.get("source_account") ? null : Number(form.get("source_account")),
          destination_account_id: kind !== "transfer" || !form.get("destination_account") ? null : Number(form.get("destination_account")),
          currency_code: form.get("currency_code"),
          payment_method: form.get("payment_method"),
          description: form.get("description"),
          occurred_on: form.get("date"),
        }),
      });
      formElement.reset();
      setSelectedCategoryId("");
      await refresh();
      await loadTransactions(1);
    } catch (reason) {
      setError(errorMessage(reason, "Could not save this transaction."));
    } finally {
      setBusy(false);
    }
  }

  async function updateTransaction(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editingTransaction) return;
    const form = new FormData(event.currentTarget);
    const kind = String(form.get("kind"));
    setBusy(true);
    try {
      await api(`/api/expenses/${editingTransaction.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          amount: form.get("amount"),
          kind,
          category_id: kind === "transfer" || !form.get("category") ? null : Number(form.get("category")),
          account_id: kind === "transfer" || !form.get("account") ? null : Number(form.get("account")),
          source_account_id: kind !== "transfer" || !form.get("source_account") ? null : Number(form.get("source_account")),
          destination_account_id: kind !== "transfer" || !form.get("destination_account") ? null : Number(form.get("destination_account")),
          currency_code: form.get("currency_code"),
          payment_method: form.get("payment_method"),
          description: form.get("description"),
          occurred_on: form.get("date"),
        }),
      });
      setEditingTransaction(null);
      await refresh();
      await loadTransactions(transactionPage);
    } catch (reason) {
      setError(errorMessage(reason, "Could not update this transaction."));
    } finally {
      setBusy(false);
    }
  }

  async function deleteTransaction(item: Expense) {
    if (!window.confirm("Delete this transaction? This cannot be undone.")) return;
    try {
      await api(`/api/expenses/${item.id}`, { method: "DELETE" });
      setSelectedTransaction(null);
      await refresh();
      await loadTransactions(transactionPage);
    } catch (reason) {
      setError(errorMessage(reason, "Could not delete this transaction."));
    }
  }

  async function addAccount(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    try {
      await api("/api/accounts", {
        method: "POST",
        body: JSON.stringify({
          name: form.get("name"),
          opening_balance: form.get("opening_balance") || "0",
          currency_code: form.get("currency"),
        }),
      });
      formElement.reset();
      await refresh();
    } catch (reason) {
      setError(errorMessage(reason, "Could not create this account."));
    }
  }

  async function editAccount(item: Account) {
    const name = window.prompt("Account name", item.name);
    if (name === null) return;
    const openingBalance = window.prompt("Opening balance", item.opening_balance);
    if (openingBalance === null) return;
    try {
      await api(`/api/accounts/${item.id}`, {
        method: "PATCH",
        body: JSON.stringify({ name, opening_balance: openingBalance }),
      });
      await refresh();
    } catch (reason) {
      setError(errorMessage(reason, "Could not update this account."));
    }
  }

  async function archiveAccount(item: Account) {
    if (!window.confirm(`Archive ${item.name}? Existing transactions will remain.`)) return;
    try {
      await api(`/api/accounts/${item.id}`, { method: "DELETE" });
      await refresh();
    } catch (reason) {
      setError(errorMessage(reason, "Could not archive this account."));
    }
  }

  function beginEditTransaction(item: Expense) {
    setTransactionFormKind(item.kind);
    setSelectedCategoryId(item.category_id ? String(item.category_id) : "");
    setEditingTransaction(item);
  }

  async function addCategory(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    try {
      await api("/api/categories", {
        method: "POST",
        body: JSON.stringify({
          name: form.get("name"),
          kind: form.get("kind"),
          icon: form.get("icon") || "tag",
          color: form.get("color"),
        }),
      });
      formElement.reset();
      await refresh();
    } catch (reason) {
      setError(errorMessage(reason, "Could not create this category."));
    }
  }

  async function editCategory(item: Category) {
    if (item.user_id === null) return;
    const name = window.prompt("Category name", item.name);
    if (name === null) return;
    const icon = window.prompt("Icon name", item.icon);
    if (icon === null) return;
    try {
      await api(`/api/categories/${item.id}`, {
        method: "PATCH",
        body: JSON.stringify({ name, icon }),
      });
      await refresh();
    } catch (reason) {
      setError(errorMessage(reason, "Could not update this category."));
    }
  }

  async function archiveCategory(item: Category) {
    if (item.user_id === null || !window.confirm(`Archive ${item.name}? Existing transactions are preserved.`)) return;
    try {
      await api(`/api/categories/${item.id}`, { method: "DELETE" });
      await refresh();
    } catch (reason) {
      setError(errorMessage(reason, "Could not archive this category."));
    }
  }

  async function addBudget(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const month = String(form.get("month"));
    try {
      await api("/api/budgets", {
        method: "POST",
        body: JSON.stringify({
          category_id: Number(form.get("category")),
          month_start: `${month}-01`,
          amount: form.get("amount"),
          currency_code: form.get("currency"),
        }),
      });
      formElement.reset();
      setBudgetMonth(month);
      await refresh();
      const monthBudgets = await api<Budget[]>(`/api/budgets?month_start=${month}-01`);
      setBudgets(monthBudgets);
    } catch (reason) {
      setError(errorMessage(reason, "Could not create this budget."));
    }
  }

  async function editBudget(item: Budget) {
    const amount = window.prompt(`New ${item.currency_code} limit for ${item.category}`, item.amount);
    if (!amount) return;
    try {
      await api(`/api/budgets/${item.id}`, {
        method: "PATCH",
        body: JSON.stringify({ amount }),
      });
      await refresh();
      await loadBudgets();
    } catch (reason) {
      setError(errorMessage(reason, "Could not update this budget."));
    }
  }

  async function deleteBudget(item: Budget) {
    if (!window.confirm(`Remove the ${item.category} budget for ${item.month_start.slice(0, 7)}?`)) return;
    try {
      await api(`/api/budgets/${item.id}`, { method: "DELETE" });
      await refresh();
      await loadBudgets();
    } catch (reason) {
      setError(errorMessage(reason, "Could not delete this budget."));
    }
  }

  async function addRecurring(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const kind = String(form.get("kind"));
    try {
      await api("/api/recurring", {
        method: "POST",
        body: JSON.stringify({
          kind,
          amount: form.get("amount"),
          currency_code: form.get("currency"),
          category_id: kind === "transfer" || !form.get("category") ? null : Number(form.get("category")),
          account_id: kind === "transfer" || !form.get("account") ? null : Number(form.get("account")),
          source_account_id: kind !== "transfer" || !form.get("source_account") ? null : Number(form.get("source_account")),
          destination_account_id: kind !== "transfer" || !form.get("destination_account") ? null : Number(form.get("destination_account")),
          description: form.get("description"),
          payment_method: form.get("payment_method"),
          start_date: form.get("start_date"),
          end_date: form.get("end_date") || null,
          interval_unit: form.get("interval_unit"),
          interval_count: Number(form.get("interval_count") || 1),
          custom_interval_days: form.get("custom_interval_days") ? Number(form.get("custom_interval_days")) : null,
        }),
      });
      formElement.reset();
      await loadRecurring();
    } catch (reason) {
      setError(errorMessage(reason, "Could not create this recurring transaction."));
    }
  }

  async function toggleRecurring(item: Recurring) {
    try {
      await api(`/api/recurring/${item.id}`, {
        method: "PATCH",
        body: JSON.stringify({ is_active: !item.is_active }),
      });
      await loadRecurring();
    } catch (reason) {
      setError(errorMessage(reason, "Could not update this recurring transaction."));
    }
  }

  async function editRecurring(item: Recurring) {
    const amount = window.prompt(`Recurring amount (${item.currency_code})`, item.amount);
    if (amount === null) return;
    const description = window.prompt("Description", item.description);
    if (description === null) return;
    try {
      await api(`/api/recurring/${item.id}`, {
        method: "PATCH",
        body: JSON.stringify({ amount, description }),
      });
      await loadRecurring();
    } catch (reason) {
      setError(errorMessage(reason, "Could not update this recurring transaction."));
    }
  }

  async function resolveOccurrence(item: Occurrence, action: "post" | "skip") {
    try {
      await api(`/api/recurring/occurrences/${item.id}/${action}`, { method: "POST" });
      await loadRecurring();
      await refresh();
    } catch (reason) {
      setError(errorMessage(reason, `Could not ${action} this recurring entry.`));
    }
  }

  async function markDayComplete() {
    try {
      await api("/api/activity/complete-day", {
        method: "POST",
        body: JSON.stringify({ completed_date: today(), source: "no_transactions" }),
      });
      await loadActivity();
      await refresh();
    } catch (reason) {
      setError(errorMessage(reason, "Could not complete today's check-in."));
    }
  }

  async function markRead(item: Notification) {
    try {
      await api(`/api/notifications/${item.id}/read`, { method: "PATCH" });
      await loadNotifications();
    } catch (reason) {
      setError(errorMessage(reason, "Could not update this notification."));
    }
  }

  async function markAllRead() {
    try {
      await api("/api/notifications/read-all", { method: "PATCH" });
      await loadNotifications();
    } catch (reason) {
      setError(errorMessage(reason, "Could not update notifications."));
    }
  }

  async function saveProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      const updated = await api<Profile>("/api/profile", {
        method: "PATCH",
        body: JSON.stringify({
          full_name: form.get("full_name") || null,
          avatar_url: form.get("avatar_url") || null,
          currency_code: form.get("currency"),
          timezone: form.get("timezone"),
          theme: form.get("theme"),
          reminders_enabled: form.get("reminders_enabled") === "on",
          reminder_time: form.get("reminder_time"),
        }),
      });
      setProfile(updated);
      await refresh();
    } catch (reason) {
      setError(errorMessage(reason, "Could not save your profile."));
    }
  }

  async function askAssistant(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setAssistantAnswer("");
    try {
      const question = assistantQuestion.trim();
      const result = await api<{ answer: string }>("/api/ai/chat", {
        method: "POST",
        body: JSON.stringify({ message: question }),
      });
      setAssistantAnswer(result.answer);
      setAssistantHistory((history) => [...history, { question, answer: result.answer }]);
      setAssistantQuestion("");
    } catch (reason) {
      setError(errorMessage(reason, "Groq AI is unavailable. The rest of the app remains available."));
    } finally {
      setBusy(false);
    }
  }

  async function downloadReport(format: "csv" | "xlsx") {
    const params = new URLSearchParams({
      format,
      start_date: reportStart,
      end_date: reportEnd,
      currency_code: profile?.currency_code ?? "INR",
    });
    try {
      const response = await fetch(apiUrl(`/api/reports/export?${params}`), {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(body.detail ?? "Report export failed.");
      }
      const blob = await response.blob();
      const objectUrl = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = objectUrl;
      link.download = `expense-report-${reportStart}-${reportEnd}.${format}`;
      link.click();
      URL.revokeObjectURL(objectUrl);
    } catch (reason) {
      setError(errorMessage(reason, "Could not export this report."));
    }
  }

  async function suggestCategory(description: string, kind: "expense" | "income") {
    if (!description.trim()) return;
    try {
      const result = await api<{ category: string | null }>("/api/ai/category-suggestion", {
        method: "POST",
        body: JSON.stringify({ description }),
      });
      const match = categories.find((category) => category.kind === kind && category.name === result.category);
      if (match) {
        setSelectedCategoryId(String(match.id));
        setError(`Suggested category selected: ${match.name}.`);
      }
      else setError("The assistant did not match this description to an available category.");
    } catch (reason) {
      setError(errorMessage(reason, "The optional Groq category assistant is unavailable."));
    }
  }

  function signOut() {
    void fetch(apiUrl("/api/auth/logout"), {
      method: "POST",
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    }).catch(() => undefined);
    localStorage.removeItem("access_token");
    setToken("");
    setSummary(null);
    setTransactions({ items: [], total: 0, page: 1, page_size: 20 });
  }

  const maxDailyExpense = useMemo(
    () => Math.max(...(analytics?.daily.map((item) => Number(item.expenses)) ?? [0]), 1),
    [analytics],
  );
  const expenseCategories = categories.filter((item) => item.kind === "expense");
  const incomeCategories = categories.filter((item) => item.kind === "income");

  if (!token) {
    return (
      <main className="auth-page">
        <div className="auth-card">
          <div className="brand-mark">L</div>
          <p className="eyebrow">YOUR MONEY, IN FOCUS</p>
          <h1>{register ? "Create your account" : "Welcome back"}</h1>
          <p className="muted">Private by design. Your financial records stay in your PostgreSQL database.</p>
          <form onSubmit={authenticate} className="stack">
            <label>Email<input type="email" value={email} onChange={(event) => setEmail(event.target.value)} required /></label>
            <label>Password<input type="password" value={password} onChange={(event) => setPassword(event.target.value)} minLength={10} required /></label>
            {error && <p className="error">{error}</p>}
            <button disabled={busy}>{busy ? "Please wait..." : register ? "Create account" : "Sign in"}</button>
          </form>
          <button className="text-button" onClick={() => setRegister(!register)}>
            {register ? "Already registered? Sign in" : "New here? Create an account"}
          </button>
        </div>
      </main>
    );
  }

  const categorySelect = (selected?: number | null) => (
    <select name="category" aria-label="Category" value={selectedCategoryId || (selected ? String(selected) : "")} onChange={(event) => setSelectedCategoryId(event.target.value)}>
      <option value="">No category</option>
      {frequentCategories.map((item) => <option key={`frequent-${item.id}`} value={item.id}>★ {item.name} · {item.kind}</option>)}
      {categories.filter((item) => !frequentCategories.some((frequent) => frequent.id === item.id)).map((item) => (
        <option key={item.id} value={item.id}>{item.parent_id ? "↳ " : ""}{item.name} · {item.kind}</option>
      ))}
    </select>
  );

  const accountSelect = (field: string, label: string, selected?: number | null) => (
    <select name={field} aria-label={label} defaultValue={selected ?? ""}>
      <option value="">Select account</option>
      {accounts.filter((item) => item.is_active).map((item) => (
        <option key={item.id} value={item.id}>{item.name} · {item.currency_code}</option>
      ))}
    </select>
  );

  function TransactionForm({ item, onSubmit }: { item?: Expense; onSubmit: (event: FormEvent<HTMLFormElement>) => void }) {
    const kind = transactionFormKind;
    const requestSuggestion = (event: MouseEvent<HTMLButtonElement>) => {
      const form = event.currentTarget.form;
      if (!form) return;
      const values = new FormData(form);
      const description = String(values.get("description") ?? "");
      const selectedKind = String(values.get("kind"));
      if (selectedKind !== "transfer") void suggestCategory(description, selectedKind as "expense" | "income");
    };
    return (
      <form className="transaction-form expanded-form" onSubmit={onSubmit}>
        <input aria-label="Amount" name="amount" type="number" step="0.01" min="0.01" placeholder="Amount" defaultValue={item?.amount ?? ""} required />
        <select aria-label="Type" name="kind" value={kind} onChange={(event) => { setTransactionFormKind(event.target.value as Expense["kind"]); setSelectedCategoryId(""); }}>
          <option value="expense">Expense</option><option value="income">Income</option><option value="transfer">Transfer</option>
        </select>
        {kind !== "transfer" && categorySelect(item?.category_id)}
        {kind !== "transfer" && accountSelect("account", "Account", item?.account_id)}
        {kind === "transfer" && accountSelect("source_account", "From account", item?.source_account_id)}
        {kind === "transfer" && accountSelect("destination_account", "To account", item?.destination_account_id)}
        <select name="currency_code" aria-label="Currency" defaultValue={item?.currency_code ?? profile?.currency_code ?? "INR"}>
          <option value={profile?.currency_code ?? "INR"}>{profile?.currency_code ?? "INR"}</option>
          {[...new Set(accounts.map((account) => account.currency_code))].filter((code) => code !== profile?.currency_code).map((code) => <option key={code}>{code}</option>)}
        </select>
        <select name="payment_method" aria-label="Payment method" defaultValue={item?.payment_method ?? "other"}>
          <option value="other">Payment method</option><option value="cash">Cash</option><option value="debit_card">Debit card</option><option value="credit_card">Credit card</option><option value="upi">UPI</option><option value="bank_transfer">Bank transfer</option>
        </select>
        <input aria-label="Description" name="description" placeholder="Description" maxLength={240} defaultValue={item?.description ?? ""} />
        {kind !== "transfer" && <button type="button" className="suggest-button" disabled={busy} onClick={requestSuggestion}>Suggest category</button>}
        <input aria-label="Date" name="date" type="date" defaultValue={item?.occurred_on ?? today()} required />
        <button disabled={busy}>{item ? "Save changes" : "Add transaction"}</button>
      </form>
    );
  }

  function TransactionRows({ rows }: { rows: Expense[] }) {
    if (!rows.length) return <p className="empty">No transactions match these filters.</p>;
    return <div className="transaction-list">{rows.map((item) => (
      <div className="transaction-row" key={item.id}>
        <button className={`transaction-icon ${item.kind}`} aria-label={`View ${item.kind}`} onClick={() => setSelectedTransaction(item)}>
          {item.kind === "income" ? "↙" : item.kind === "transfer" ? "⇄" : "↗"}
        </button>
        <button className="transaction-description link-button" onClick={() => setSelectedTransaction(item)}>
          <strong>{item.description || item.category?.name || item.kind}</strong>
          <span>{item.kind === "transfer" ? "Account transfer" : item.category?.name ?? "Uncategorized"} · {item.occurred_on} · {item.payment_method.replace("_", " ")}</span>
        </button>
        <strong className={item.kind === "income" ? "positive" : ""}>{item.kind === "income" ? "+" : item.kind === "expense" ? "−" : ""}{money(item.amount, item.currency_code)}</strong>
        <button className="icon-button" aria-label="Edit transaction" onClick={() => beginEditTransaction(item)}>✎</button>
        <button className="icon-button danger-text" aria-label="Delete transaction" onClick={() => void deleteTransaction(item)}>×</button>
      </div>
    ))}</div>;
  }

  function SummaryCards() {
    return (
      <section className="summary-grid">
        <article className="summary-card"><span className="card-label">Income · {summary?.period ?? "This month"}</span><strong>{money(summary?.income ?? 0, summary?.currency_code)}</strong><small>Money in</small></article>
        <article className="summary-card"><span className="card-label">Expenses · {summary?.period ?? "This month"}</span><strong>{money(summary?.expenses ?? 0, summary?.currency_code)}</strong><small>Money out</small></article>
        <article className="summary-card accent"><span className="card-label">Net Cash Flow</span><strong>{money(summary?.net_cash_flow ?? summary?.net_balance ?? 0, summary?.currency_code)}</strong><small>Income minus expenses for this period</small></article>
        <article className="summary-card"><span className="card-label">Daily average</span><strong>{money(summary?.average_daily_spending ?? 0, summary?.currency_code)}</strong><small>Spending per day in this period</small></article>
      </section>
    );
  }

  function CategoryInsights() {
    return (
      <section className="panel insights">
        <div className="panel-heading"><div><p className="eyebrow">SPENDING BREAKDOWN</p><h2>By category</h2></div></div>
        {!summary?.category_expenses.length && <p className="empty">Add categorized expenses to see your breakdown.</p>}
        {summary?.category_expenses.map((row) => {
          const share = Number(summary.expenses) ? Number(row.amount) / Number(summary.expenses) * 100 : 0;
          return <div className="category-row" key={row.category}><div><span>{row.category}</span><strong>{money(row.amount, summary.currency_code)}</strong></div><div className="bar"><span style={{ width: `${Math.min(share, 100)}%` }} /></div></div>;
        })}
      </section>
    );
  }

  function OverviewPage() {
    return <>
      <SummaryCards />
      <div className="content-grid">
        <section className="panel">
          <div className="panel-heading"><div><p className="eyebrow">YOUR ACTIVITY</p><h2>Recent transactions</h2></div><button className="text-button" onClick={() => setActivePage("transactions")}>View all</button></div>
          {TransactionRows({ rows: recentTransactions })}
        </section>
        {CategoryInsights()}
      </div>
      <div className="content-grid planning-grid">
        <section className="panel">
          <div className="panel-heading"><div><p className="eyebrow">YOUR MONEY</p><h2>Account balances</h2></div></div>
          <form className="manage-form" onSubmit={addAccount}>
            <input name="name" aria-label="Account name" placeholder="Account name" required maxLength={80} />
            <input name="opening_balance" aria-label="Opening balance" type="number" step="0.01" placeholder="Opening balance" />
            <select name="currency" aria-label="Account currency" defaultValue={profile?.currency_code ?? "INR"}>{currencies.map((code) => <option key={code}>{code}</option>)}</select>
            <button>Add account</button>
          </form>
          {accounts.map((account) => <div className="planning-row" key={account.id}><span>{account.name}{account.is_active ? "" : " · archived"}</span><strong>{money(account.balance, account.currency_code)}</strong>{account.is_active && <span><button className="text-button" onClick={() => void editAccount(account)}>Edit</button><button className="text-button danger-text" onClick={() => void archiveAccount(account)}>Archive</button></span>}</div>)}
          {!accounts.length && <p className="empty">Create an account to track its balance.</p>}
        </section>
        <section className="panel">
          <div className="panel-heading"><div><p className="eyebrow">MONTHLY PLAN</p><h2>Budget progress</h2></div><button className="text-button" onClick={() => setActivePage("budgets")}>Manage</button></div>
          {budgets.map((item) => <div className="budget-item" key={item.id}><div className="planning-row"><span>{item.category}</span><strong>{money(item.spent, item.currency_code)} / {money(item.amount, item.currency_code)}</strong></div><div className="bar"><span style={{ width: `${Math.min(item.utilization_percent, 100)}%` }} /></div></div>)}
          {!budgets.length && <p className="empty">Create a monthly limit for a spending category.</p>}
        </section>
      </div>
    </>;
  }

  function TransactionsPage() {
    return <>
      <section className="panel">
        <div className="panel-heading"><div><p className="eyebrow">ADD A RECORD</p><h2>New transaction</h2></div></div>
        {TransactionForm({ onSubmit: addTransaction })}
      </section>
      <section className="panel page-panel">
        <div className="panel-heading"><div><p className="eyebrow">SEARCH AND FILTER</p><h2>Transaction history <span className="count-badge">{transactions.total}</span></h2></div></div>
        <form className="filter-form" onSubmit={(event) => { event.preventDefault(); void loadTransactions(1); }}>
          <input aria-label="Search transaction descriptions or categories" placeholder="Search descriptions or categories" value={transactionFilters.q} onChange={(event) => setTransactionFilters({ ...transactionFilters, q: event.target.value })} />
          <select aria-label="Type filter" value={transactionFilters.kind} onChange={(event) => setTransactionFilters({ ...transactionFilters, kind: event.target.value })}><option value="">All types</option><option value="expense">Expenses</option><option value="income">Income</option><option value="transfer">Transfers</option></select>
          <select aria-label="Category filter" value={transactionFilters.category_id} onChange={(event) => setTransactionFilters({ ...transactionFilters, category_id: event.target.value })}><option value="">All categories</option>{categories.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select>
          <select aria-label="Account filter" value={transactionFilters.account_id} onChange={(event) => setTransactionFilters({ ...transactionFilters, account_id: event.target.value })}><option value="">All accounts</option>{accounts.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select>
          <select aria-label="Payment method filter" value={transactionFilters.payment_method} onChange={(event) => setTransactionFilters({ ...transactionFilters, payment_method: event.target.value })}><option value="">All payment methods</option><option value="cash">Cash</option><option value="debit_card">Debit card</option><option value="credit_card">Credit card</option><option value="upi">UPI</option><option value="bank_transfer">Bank transfer</option><option value="other">Other</option></select>
          <select aria-label="Transaction currency filter" value={transactionFilters.currency_code} onChange={(event) => setTransactionFilters({ ...transactionFilters, currency_code: event.target.value })}><option value="">All currencies</option>{[...new Set(accounts.map((item) => item.currency_code))].map((item) => <option key={item}>{item}</option>)}</select>
          <input aria-label="Start date filter" type="date" value={transactionFilters.start_date} onChange={(event) => setTransactionFilters({ ...transactionFilters, start_date: event.target.value })} />
          <input aria-label="End date filter" type="date" value={transactionFilters.end_date} onChange={(event) => setTransactionFilters({ ...transactionFilters, end_date: event.target.value })} />
          <select aria-label="Sort transactions by" value={transactionFilters.sort_by} onChange={(event) => setTransactionFilters({ ...transactionFilters, sort_by: event.target.value })}><option value="occurred_on">Date</option><option value="amount">Amount</option><option value="created_at">Created</option></select>
          <select aria-label="Sort direction" value={transactionFilters.sort_order} onChange={(event) => setTransactionFilters({ ...transactionFilters, sort_order: event.target.value })}><option value="desc">Newest first</option><option value="asc">Oldest first</option></select>
          <button>Apply</button><button type="button" className="secondary-button" onClick={() => { const clean = { q: "", kind: "", start_date: "", end_date: "", category_id: "", account_id: "", payment_method: "", currency_code: "", sort_by: "occurred_on", sort_order: "desc" }; setTransactionFilters(clean); void loadTransactions(1, clean); }}>Clear</button>
        </form>
        {recentSearches.length > 0 && <div className="search-history"><small>Recent searches</small>{recentSearches.map((item) => <button key={item.query} onClick={() => { const filters = { ...transactionFilters, q: item.query }; setTransactionFilters(filters); void loadTransactions(1, filters); }}>{item.query}</button>)}</div>}
        {TransactionRows({ rows: transactions.items })}
        <div className="pagination"><span>Page {transactions.page} · {transactions.total} records</span><div><button disabled={transactions.page <= 1} onClick={() => void loadTransactions(transactions.page - 1)}>Previous</button><button disabled={transactions.page * transactions.page_size >= transactions.total} onClick={() => void loadTransactions(transactions.page + 1)}>Next</button></div></div>
      </section>
      <section className="panel page-panel">
        <div className="panel-heading"><div><p className="eyebrow">PERSONALIZE</p><h2>Custom categories</h2></div></div>
        <form className="manage-form category-form" onSubmit={addCategory}>
          <input name="name" aria-label="New category name" placeholder="Category name" required maxLength={80} />
          <select name="kind" aria-label="Category type"><option value="expense">Expense</option><option value="income">Income</option></select>
          <input name="icon" aria-label="Category icon" placeholder="Icon name" maxLength={40} />
          <input name="color" aria-label="Category color" type="color" defaultValue="#6C9C78" />
          <button>Create category</button>
        </form>
        <div className="category-chips">{categories.filter((item) => item.parent_id === null).map((item) => <span className="category-chip" key={item.id} style={{ borderColor: item.color }}><i style={{ background: item.color }} />{item.name}<small>{item.kind}</small>{item.user_id !== null && <><button className="mini-action" onClick={() => void editCategory(item)}>Edit</button><button className="mini-action danger-text" onClick={() => void archiveCategory(item)}>Archive</button></>}</span>)}</div>
      </section>
    </>;
  }

  function AnalyticsPage() {
    return <>
      <section className="panel">
        <div className="panel-heading"><div><p className="eyebrow">FINANCIAL TRENDS</p><h2>Analytics period</h2></div></div>
        <form className="filter-form" onSubmit={(event) => { event.preventDefault(); void loadAnalytics(); }}>
          <label>From<input type="date" value={reportStart} onChange={(event) => setReportStart(event.target.value)} /></label>
          <label>To<input type="date" value={reportEnd} onChange={(event) => setReportEnd(event.target.value)} /></label>
          <button>Update analytics</button>
        </form>
      </section>
      {analytics && <>
        <div className="summary-grid page-panel">
          <article className="summary-card"><span className="card-label">Income</span><strong>{money(analytics.totals.income, analytics.currency_code)}</strong></article>
          <article className="summary-card"><span className="card-label">Expenses</span><strong>{money(analytics.totals.expenses, analytics.currency_code)}</strong></article>
          <article className="summary-card accent"><span className="card-label">Net Cash Flow</span><strong>{money(analytics.totals.net_cash_flow ?? analytics.totals.net_balance, analytics.currency_code)}</strong><small>Income minus expenses for this period</small></article>
          <article className="summary-card"><span className="card-label">Highest spend day</span><strong>{analytics.highest_spending_day ? money(analytics.highest_spending_day.expenses, analytics.currency_code) : money(0, analytics.currency_code)}</strong><small>{analytics.highest_spending_day?.date ?? "No spending"}</small></article>
          <article className="summary-card"><span className="card-label">Change vs prior period</span><strong>{analytics.expense_change_percent === null ? "N/A" : `${analytics.expense_change_percent > 0 ? "+" : ""}${analytics.expense_change_percent}%`}</strong><small>Previous: {money(analytics.previous_period.expenses, analytics.currency_code)}</small></article>
        </div>
        <div className="content-grid">
          <section className="panel"><div className="panel-heading"><div><p className="eyebrow">DAILY TREND</p><h2>Income and spending</h2></div></div>
            <div className="chart-bars">{analytics.daily.map((day) => <div className="chart-column" key={day.date} title={`${day.date}: ${money(day.expenses, analytics.currency_code)}`}><div className="chart-pair"><i className="expense-bar" style={{ height: `${Math.max(Number(day.expenses) / maxDailyExpense * 100, day.expenses === "0.00" ? 0 : 4)}%` }} /><i className="income-bar" style={{ height: `${Math.max(Number(day.income) / Math.max(...analytics.daily.map((item) => Number(item.income)), 1) * 100, day.income === "0.00" ? 0 : 4)}%` }} /></div><small>{Number(day.date.slice(-2)) % 5 === 0 || day.date === analytics.start_date ? day.date.slice(5) : ""}</small></div>)}</div>
            <div className="chart-legend"><span><i className="legend-expense" /> Expenses</span><span><i className="legend-income" /> Income</span></div>
          </section>
          <section className="panel"><div className="panel-heading"><div><p className="eyebrow">WHERE IT GOES</p><h2>Category breakdown</h2></div></div>
            {!analytics.category_expenses.length && <p className="empty">No categorized expenses in this period.</p>}
            {analytics.category_expenses.map((item) => <div className="category-row" key={item.category}><div><span>{item.category}</span><strong>{money(item.amount, analytics.currency_code)}</strong></div><div className="bar"><span style={{ width: `${Math.min(Number(item.amount) / Math.max(Number(analytics.totals.expenses), 1) * 100, 100)}%` }} /></div></div>)}
          </section>
        </div>
        <div className="content-grid planning-grid">
          <section className="panel"><div className="panel-heading"><div><p className="eyebrow">PAYMENT METHODS</p><h2>Spending by method</h2></div></div>{analytics.payment_methods.map((item) => <div className="planning-row" key={item.payment_method}><span>{item.payment_method.replace("_", " ")}</span><strong>{money(item.amount, analytics.currency_code)}</strong></div>)}</section>
          <section className="panel"><div className="panel-heading"><div><p className="eyebrow">WEEKLY PATTERN</p><h2>Spending by weekday</h2></div></div>{analytics.weekday_expenses.map((item) => <div className="planning-row" key={item.weekday}><span>{item.weekday}</span><strong>{money(item.amount, analytics.currency_code)}</strong></div>)}</section>
        </div>
      </>}
    </>;
  }

  function BudgetsPage() {
    return <>
      <section className="panel">
        <div className="panel-heading"><div><p className="eyebrow">PLAN YOUR SPENDING</p><h2>Set a category budget</h2></div></div>
        <form className="manage-form budget-form" onSubmit={addBudget}>
          <select name="category" aria-label="Budget category" required><option value="">Expense category</option>{expenseCategories.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select>
          <input name="month" type="month" aria-label="Budget month" value={budgetMonth} onChange={(event) => setBudgetMonth(event.target.value)} required />
          <button type="button" className="secondary-button" onClick={() => void loadBudgets()}>Load month</button>
          <input name="amount" type="number" min="0.01" step="0.01" aria-label="Budget amount" placeholder="Limit" required />
          <select name="currency" aria-label="Budget currency" defaultValue={profile?.currency_code ?? "INR"}>{currencies.map((code) => <option key={code}>{code}</option>)}</select>
          <button>Create budget</button>
        </form>
      </section>
      <section className="panel page-panel"><div className="panel-heading"><div><p className="eyebrow">MONTHLY LIMITS</p><h2>Budget health</h2></div></div>
        {!budgets.length && <p className="empty">No budgets yet. Create one above to track spending progress.</p>}
        {budgets.map((item) => <div className="budget-item budget-detail" key={item.id}>
          <div className="planning-row"><span>{item.category} · {item.month_start.slice(0, 7)}</span><strong>{money(item.spent, item.currency_code)} / {money(item.amount, item.currency_code)}</strong></div>
          <div className="bar"><span className={item.utilization_percent >= 100 ? "over-budget" : ""} style={{ width: `${Math.min(item.utilization_percent, 100)}%` }} /></div>
          <div className="planning-row budget-meta"><small>{money(item.remaining, item.currency_code)} remaining · {item.utilization_percent}% used</small><span><button className="text-button" onClick={() => void editBudget(item)}>Edit</button><button className="text-button danger-text" onClick={() => void deleteBudget(item)}>Delete</button></span></div>
        </div>)}
      </section>
    </>;
  }

  function RecurringPage() {
    return <>
      <section className="panel">
        <div className="panel-heading"><div><p className="eyebrow">AUTOMATE YOUR ROUTINE</p><h2>Create recurring transaction</h2></div></div>
        <form className="manage-form recurring-form" onSubmit={addRecurring}>
          <select name="kind" aria-label="Recurring type"><option value="expense">Expense</option><option value="income">Income</option><option value="transfer">Transfer</option></select>
          <input name="amount" type="number" step="0.01" min="0.01" placeholder="Amount" required />
          <input name="description" placeholder="Description" maxLength={240} />
          <select name="category" aria-label="Recurring category"><option value="">Category</option>{expenseCategories.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}{incomeCategories.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select>
          <select name="account" aria-label="Recurring account"><option value="">Account</option>{accounts.filter((item) => item.is_active).map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select>
          <select name="source_account" aria-label="Source account"><option value="">Source account</option>{accounts.filter((item) => item.is_active).map((item) => <option key={item.id} value={item.id}>{item.name} · {item.currency_code}</option>)}</select>
          <select name="destination_account" aria-label="Destination account"><option value="">Destination account</option>{accounts.filter((item) => item.is_active).map((item) => <option key={item.id} value={item.id}>{item.name} · {item.currency_code}</option>)}</select>
          <select name="payment_method" aria-label="Payment method"><option value="other">Other method</option><option value="cash">Cash</option><option value="debit_card">Debit card</option><option value="credit_card">Credit card</option><option value="upi">UPI</option><option value="bank_transfer">Bank transfer</option></select>
          <input name="start_date" aria-label="Start date" type="date" defaultValue={today()} required />
          <input name="end_date" aria-label="End date optional" type="date" />
          <select name="interval_unit" aria-label="Repeat frequency" defaultValue="monthly"><option value="daily">Daily</option><option value="weekly">Weekly</option><option value="monthly">Monthly</option><option value="custom">Custom days</option></select>
          <input name="interval_count" aria-label="Repeat interval" type="number" min="1" defaultValue="1" />
          <input name="custom_interval_days" aria-label="Custom interval in days" type="number" min="1" placeholder="Custom days" />
          <select name="currency" aria-label="Currency" defaultValue={profile?.currency_code ?? "INR"}>{currencies.map((code) => <option key={code}>{code}</option>)}</select>
          <button>Create schedule</button>
        </form>
      </section>
      <section className="panel page-panel">
        <div className="panel-heading"><div><p className="eyebrow">UPCOMING AND OVERDUE</p><h2>Scheduled occurrences</h2></div></div>
        {!occurrences.length && <p className="empty">No occurrences in the next 30 days. Active schedules will appear here.</p>}
        {occurrences.map((item) => <div className="planning-row occurrence-row" key={item.id}><div><strong>{item.description}</strong><small>{item.scheduled_date} · {item.status} · {item.kind}</small></div><strong>{money(item.amount, item.currency_code)}</strong>{item.status === "scheduled" && <span><button className="small-button" onClick={() => void resolveOccurrence(item, "post")}>Post</button><button className="secondary-button compact" onClick={() => void resolveOccurrence(item, "skip")}>Skip</button></span>}</div>)}
      </section>
      <section className="panel page-panel"><div className="panel-heading"><div><p className="eyebrow">REPEAT RULES</p><h2>Recurring schedules</h2></div></div>
        {!recurring.length && <p className="empty">No recurring transaction rules yet.</p>}
        {recurring.map((item) => <div className="planning-row" key={item.id}><div><strong>{item.description || item.kind}</strong><small>{item.interval_count} {item.interval_unit} · next {item.next_due_date}</small></div><strong>{money(item.amount, item.currency_code)}</strong><span>{item.is_active && <button className="text-button" onClick={() => void editRecurring(item)}>Edit</button>}<button className="secondary-button compact" onClick={() => void toggleRecurring(item)}>{item.is_active ? "Pause" : "Resume"}</button></span></div>)}
      </section>
    </>;
  }

  function AchievementsPage() {
    const achieved = activity?.days.some((day) => day.completed_date === today());
    return <>
      <section className="summary-grid">
        <article className="summary-card accent"><span className="card-label">Current streak</span><strong>{activity?.current_streak ?? profile?.current_streak ?? 0} days</strong><small>Keep your check-ins going</small></article>
        <article className="summary-card"><span className="card-label">Longest streak</span><strong>{activity?.longest_streak ?? profile?.longest_streak ?? 0} days</strong></article>
        <article className="summary-card"><span className="card-label">Completed days</span><strong>{activity?.total_completed_days ?? profile?.total_completed_days ?? 0}</strong></article>
        <article className="summary-card"><span className="card-label">Daily check-in</span><strong>{achieved ? "Complete" : "Open"}</strong><small>You can mark a no-spend day, too</small></article>
      </section>
      {!achieved && <section className="panel"><p className="muted">Record at least one transaction today, or confirm that there were no transactions.</p><button className="primary-button" onClick={() => void markDayComplete()}>Mark today complete</button></section>}
      <section className="panel page-panel"><div className="panel-heading"><div><p className="eyebrow">MILESTONES</p><h2>Achievements</h2></div></div><div className="achievement-grid">{achievements.map((item) => <article className={`achievement-card ${item.unlocked_at ? "unlocked" : "locked"}`} key={item.key}><span>{item.unlocked_at ? "✦" : "◇"}</span><h3>{item.name}</h3><p>{item.description}</p><small>{item.unlocked_at ? `Unlocked ${new Date(item.unlocked_at).toLocaleDateString()}` : "Not unlocked yet"}</small></article>)}</div></section>
    </>;
  }

  function NotificationsPage() {
    return <section className="panel"><div className="panel-heading"><div><p className="eyebrow">ACCOUNT UPDATES</p><h2>Notifications {unreadCount > 0 && <span className="count-badge">{unreadCount} unread</span>}</h2></div><button className="secondary-button" onClick={() => void markAllRead()}>Mark all read</button></div>
      {!notifications.length && <p className="empty">You're all caught up. Budget alerts and reminders will appear here.</p>}
      {notifications.map((item) => <article className={`notification-row ${item.read_at ? "read" : "unread"}`} key={item.id}><div><strong>{item.title}</strong><p>{item.message}</p><small>{new Date(item.created_at).toLocaleString()}</small></div>{!item.read_at && <button className="text-button" onClick={() => void markRead(item)}>Mark read</button>}</article>)}
    </section>;
  }

  function ReportsPage() {
    return <section className="panel"><div className="panel-heading"><div><p className="eyebrow">EXPORT YOUR DATA</p><h2>Financial reports</h2></div></div><p className="muted">Choose a period up to one year. Exports are generated from your user-scoped PostgreSQL records and backend-calculated totals.</p>
      <div className="filter-form report-form"><label>From<input type="date" value={reportStart} onChange={(event) => setReportStart(event.target.value)} /></label><label>To<input type="date" value={reportEnd} onChange={(event) => setReportEnd(event.target.value)} /></label><button onClick={() => void downloadReport("csv")}>Download CSV</button><button className="secondary-button" onClick={() => void downloadReport("xlsx")}>Download Excel</button></div>
      <div className="report-note">Currency: <strong>{profile?.currency_code ?? "INR"}</strong>. Each export includes transaction details, category breakdown and deterministic financial totals.</div>
    </section>;
  }

  function ProfilePage() {
    return <section className="panel"><div className="panel-heading"><div><p className="eyebrow">YOUR PREFERENCES</p><h2>Profile and settings</h2></div></div>
      <div className="profile-stats">
        <span><strong>{profile?.current_streak ?? 0}</strong> Current streak</span>
        <span><strong>{profile?.longest_streak ?? 0}</strong> Longest streak</span>
        <span><strong>{profile?.total_completed_days ?? 0}</strong> Active/logged days</span>
        <span><strong>{profile?.total_achievements_unlocked ?? 0}</strong> Achievements</span>
        <span><strong>{profile?.account_created_at ? new Date(profile.account_created_at).toLocaleDateString() : "Unavailable"}</strong> Account created</span>
      </div>
      <form className="profile-form" onSubmit={saveProfile}>
        <label>Email<input value={profile?.email ?? email} disabled /></label>
        <label>Display name<input name="full_name" maxLength={120} defaultValue={profile?.full_name ?? ""} /></label>
        <label>Avatar URL<input name="avatar_url" type="url" maxLength={500} defaultValue={profile?.avatar_url ?? ""} /></label>
        <label>Preferred currency<select name="currency" defaultValue={profile?.currency_code ?? "INR"}>{currencies.map((item) => <option key={item}>{item}</option>)}</select></label>
        <label>Timezone<input name="timezone" defaultValue={profile?.timezone ?? "Asia/Kolkata"} placeholder="Asia/Kolkata" /></label>
        <label>Theme<select name="theme" defaultValue={profile?.theme ?? "system"}><option value="system">System</option><option value="light">Light</option><option value="dark">Dark</option></select></label>
        <label className="checkbox-label"><input name="reminders_enabled" type="checkbox" defaultChecked={profile?.reminders_enabled ?? false} />Daily reminder</label>
        <label>Reminder time<input name="reminder_time" type="time" defaultValue={profile?.reminder_time ?? "20:00"} /></label>
        <button className="primary-button">Save preferences</button>
      </form>
    </section>;
  }

  function AssistantPage() {
    return <section className="panel assistant-page-panel"><div className="assistant-intro"><div className="assistant-icon">✳</div><div><p className="eyebrow">OPTIONAL GROQ AI</p><h2>Ask about your finances</h2><p className="muted">The model classifies your question only. Verified financial totals are always calculated by your backend.</p></div></div>
      {assistantHistory.map((item, index) => <div className="chat-history" key={`${index}-${item.question}`}><p><strong>You</strong><span>{item.question}</span></p><p><strong>Ledgerly</strong><span>{item.answer}</span></p></div>)}
      <form className="chat-form" onSubmit={askAssistant}><input value={assistantQuestion} onChange={(event) => setAssistantQuestion(event.target.value)} placeholder="How much did I spend this month?" required maxLength={1000} /><button disabled={busy}>{busy ? "Thinking..." : "Ask"}</button></form>
      {assistantAnswer && <div className="answer"><span>✳</span><p>{assistantAnswer}</p></div>}
      <p className="muted ai-privacy-note">Without a configured Groq key, the assistant is unavailable; all other finance features continue to work.</p>
    </section>;
  }

  const pageTitles: Record<Page, string> = {
    overview: "Overview",
    transactions: "Transactions",
    analytics: "Analytics",
    budgets: "Budgets",
    recurring: "Recurring transactions",
    achievements: "Streaks & achievements",
    notifications: "Notifications",
    reports: "Reports",
    profile: "Profile",
    assistant: "AI assistant",
  };
  const pageContent: Record<Page, ReactNode> = {
    overview: OverviewPage(),
    transactions: TransactionsPage(),
    analytics: AnalyticsPage(),
    budgets: BudgetsPage(),
    recurring: RecurringPage(),
    achievements: AchievementsPage(),
    notifications: NotificationsPage(),
    reports: ReportsPage(),
    profile: ProfilePage(),
    assistant: AssistantPage(),
  };

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <div className="brand"><span className="brand-mark small">L</span><strong>ledgerly</strong></div>
        <div className="side-label">YOUR SPACE</div>
        <nav className="nav-list">{navigation.map((item) => <button key={item.page} className={`nav-item ${activePage === item.page ? "active" : ""}`} onClick={() => setActivePage(item.page)}><span>{item.icon}</span>{item.label}{item.page === "notifications" && unreadCount > 0 && <small className="nav-count">{unreadCount}</small>}</button>)}</nav>
        <div className="sidebar-bottom">
          <div className="privacy-card"><span>● Your data stays yours</span><p>Financial records stay in your local PostgreSQL database.</p></div>
          <button className="text-button logout" onClick={signOut}>Sign out</button>
        </div>
      </aside>
      <section className="main-content">
        <header className="topbar"><div><p className="eyebrow">PERSONAL FINANCE</p><h1>{pageTitles[activePage]}</h1></div><button className="avatar" title="Profile" onClick={() => setActivePage("profile")}>{(profile?.full_name ?? profile?.email ?? "U").slice(0, 1).toUpperCase()}</button></header>
        {error && <div className="error-banner">{error}<button onClick={() => setError("")}>Dismiss</button></div>}
        {pageContent[activePage]}
        <footer>Built for clarity. Your data is stored locally and protected by your account.</footer>
      </section>
      {activePage !== "assistant" && <button className="floating-assistant" title="Open AI assistant" onClick={() => setActivePage("assistant")}>✳</button>}
      {selectedTransaction && <div className="modal-backdrop" onClick={() => setSelectedTransaction(null)}><section className="modal-card" onClick={(event) => event.stopPropagation()}><button className="modal-close" onClick={() => setSelectedTransaction(null)}>×</button><p className="eyebrow">TRANSACTION DETAILS</p><h2>{selectedTransaction.description || selectedTransaction.kind}</h2><p className="detail-amount">{money(selectedTransaction.amount, selectedTransaction.currency_code)}</p><dl className="detail-list"><dt>Type</dt><dd>{selectedTransaction.kind}</dd><dt>Date</dt><dd>{selectedTransaction.occurred_on}</dd><dt>Category</dt><dd>{selectedTransaction.category?.name ?? "Uncategorized"}</dd><dt>Payment</dt><dd>{selectedTransaction.payment_method.replace("_", " ")}</dd><dt>Currency</dt><dd>{selectedTransaction.currency_code}</dd></dl><div className="modal-actions"><button className="primary-button" onClick={() => { beginEditTransaction(selectedTransaction); setSelectedTransaction(null); }}>Edit</button><button className="secondary-button danger-text" onClick={() => void deleteTransaction(selectedTransaction)}>Delete</button></div></section></div>}
      {editingTransaction && <div className="modal-backdrop" onClick={() => setEditingTransaction(null)}><section className="modal-card wide-modal" onClick={(event) => event.stopPropagation()}><button className="modal-close" onClick={() => setEditingTransaction(null)}>×</button><p className="eyebrow">UPDATE TRANSACTION</p><h2>Edit record</h2><TransactionForm item={editingTransaction} onSubmit={updateTransaction} /></section></div>}
    </main>
  );
}
