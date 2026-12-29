import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatINR(value: number | string | null | undefined): string {
  const num = Number(value ?? 0);
  if (Number.isNaN(num)) return "₹0.00";
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(num);
}

export function categoryLabel(cat: string): string {
  const map: Record<string, string> = {
    duplicate_payment: "Duplicate Payment",
    duplicate_invoice: "Duplicate Invoice",
    missing_delivery: "Missing Delivery",
    overcharging: "Supplier Overcharge",
    math_error: "Arithmetic Error",
    pending_refund: "Pending Refund",
    inventory_discrepancy: "Inventory Gap",
    unmatched_payment: "Unmatched Payment",
    overdue_receivable: "Overdue Receivable",
    contract_violation: "Contract Violation",
  };
  return map[cat] || cat.replace(/_/g, " ").replace(/\b\w/g, (m) => m.toUpperCase());
}

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("lg_token");
}

export function setToken(token: string) {
  if (typeof window !== "undefined") localStorage.setItem("lg_token", token);
}

export function clearToken() {
  if (typeof window !== "undefined") localStorage.removeItem("lg_token");
}

// Never replay a rejected edit against a new workspace.
export function sessionExpired(res: Response, token: string | null) {
  if (res.status !== 401 || !token || typeof window === "undefined") return false;
  if (getToken() === token) {
    clearToken();
    window.location.replace("/?session=expired");
  }
  return true;
}

export async function apiFetch<T = any>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string>),
  };
  if (!(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  if (token) headers["Authorization"] = `Bearer ${token}`;

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
    cache: "no-store",
  });
  if (!["/api/auth/login", "/api/auth/register", "/api/auth/demo-session"].includes(path)
      && sessionExpired(res, token)) {
    throw new Error("Session expired. Sign in or start a new demo.");
  }
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      detail = err.detail || detail;
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  return res.json();
}
