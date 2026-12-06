"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import Link from "next/link";
import { ArrowLeft, RefreshCw, Search, ShieldCheck, Trash2, UserPlus, X } from "lucide-react";
import { useTranslation } from "react-i18next";

import { UserAvatar } from "@/components/UserAvatar";
import { ConfirmDialog } from "@/components/learning/ConfirmDialog";
import { useAppShell } from "@/context/AppShellContext";
import {
  createAccount,
  deleteAccount,
  filterAccounts,
  listAccounts,
  type GroupAccount,
} from "@/features/accounts/api";
import { useModalDialog } from "@/hooks/useModalDialog";
import { formatDate } from "@/lib/datetime";
import Tooltip from "@/shared/ui/Tooltip";

const actionClass =
  "flex items-center gap-1.5 rounded-lg border border-[var(--border)] px-3 py-1.5 text-sm transition-colors hover:bg-[var(--card)] disabled:opacity-50";

/** The group owner's accounts: list, search, add a learner, remove one. */
export default function UsersPage() {
  const { t } = useTranslation();
  const { language } = useAppShell();
  const [accounts, setAccounts] = useState<GroupAccount[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [actionError, setActionError] = useState("");
  const [query, setQuery] = useState("");
  const [creating, setCreating] = useState(false);
  const [target, setTarget] = useState<GroupAccount | null>(null);
  const [deleting, setDeleting] = useState(false);
  const addRef = useRef<HTMLButtonElement>(null);
  const deleteRef = useRef<HTMLButtonElement | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setAccounts(await listAccounts());
      setError("");
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Failed to load users");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    // Fetching on mount; the state is set when it returns.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load();
  }, [load]);

  const remove = async () => {
    if (!target || deleting) return;
    setDeleting(true);
    setActionError("");
    try {
      await deleteAccount(target.id);
      setAccounts((current) => current.filter((account) => account.id !== target.id));
      setTarget(null);
    } catch (failure) {
      setActionError(t(failure instanceof Error ? failure.message : "Failed to delete user"));
      setTarget(null);
    } finally {
      setDeleting(false);
    }
  };

  const shown = filterAccounts(accounts, query);
  const roleLabel = (account: GroupAccount) => t(account.role === "owner" ? "Group owner" : "Learner");

  return (
    <div className="h-dvh overflow-y-auto bg-[var(--background)] px-4 py-10 [scrollbar-gutter:stable]">
      <div className="mx-auto max-w-3xl">
        <div className="mb-8">
          <Link
            href="/"
            className="mb-4 inline-flex items-center gap-1.5 text-sm text-[var(--muted-foreground)] transition-colors hover:text-[var(--foreground)]"
          >
            <ArrowLeft size={16} />
            {t("Back")}
          </Link>
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <h1 className="font-serif text-xl font-semibold text-[var(--foreground)]">
                {t("User Management")}
              </h1>
              <p className="mt-0.5 text-sm text-[var(--muted-foreground)]">
                {t("Manage the accounts of your group")}
              </p>
            </div>
            <div className="flex shrink-0 items-center gap-2">
              <button
                ref={addRef}
                type="button"
                onClick={() => setCreating(true)}
                className={`${actionClass} text-[var(--foreground)]`}
              >
                <UserPlus size={14} />
                {t("Add user")}
              </button>
              <button
                type="button"
                onClick={() => void load()}
                disabled={loading}
                className={`${actionClass} text-[var(--muted-foreground)] hover:text-[var(--foreground)]`}
              >
                <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
                {t("Refresh")}
              </button>
            </div>
          </div>
        </div>

        {actionError && (
          <div
            role="alert"
            className="mb-4 rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-600 dark:text-red-400"
          >
            {actionError}
          </div>
        )}

        {!loading && !error && accounts.length > 0 && (
          <div className="mb-4 flex items-center gap-3">
            <div className="relative flex-1">
              <Search
                size={14}
                className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[var(--muted-foreground)]"
              />
              <input
                type="search"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder={t("Search users…")}
                aria-label={t("Search users")}
                className="w-full rounded-lg border border-[var(--border)] bg-[var(--card)] py-2 pl-9 pr-3 text-sm text-[var(--foreground)] outline-none transition-colors placeholder:text-[var(--muted-foreground)]/70 focus:border-[var(--ring)]"
              />
            </div>
            <span className="shrink-0 text-xs text-[var(--muted-foreground)]">
              {query.trim()
                ? t("{{filtered}} of {{total}}", { filtered: shown.length, total: accounts.length })
                : t(accounts.length === 1 ? "{{count}} user" : "{{count}} users", {
                    count: accounts.length,
                  })}
            </span>
          </div>
        )}

        <div className="overflow-hidden rounded-2xl border border-[var(--border)] bg-[var(--card)] shadow-sm">
          {loading && accounts.length === 0 ? (
            <div className="divide-y divide-[var(--border)]" aria-hidden>
              {[0, 1, 2].map((row) => (
                <div key={row} className="flex animate-pulse items-center gap-3 px-5 py-4">
                  <div className="h-8 w-8 rounded-full bg-[var(--muted)]/60" />
                  <div className="flex-1 space-y-2">
                    <div className="h-3 w-36 rounded bg-[var(--muted)]/60" />
                    <div className="h-2.5 w-24 rounded bg-[var(--muted)]/40" />
                  </div>
                  <div className="h-5 w-16 rounded-full bg-[var(--muted)]/40" />
                </div>
              ))}
            </div>
          ) : error ? (
            <div role="alert" className="flex items-center justify-center py-16 text-sm text-red-500">
              {t(error)}
            </div>
          ) : shown.length === 0 ? (
            <div className="flex flex-col items-center justify-center px-6 py-16 text-center">
              <Search size={28} strokeWidth={1.5} className="text-[var(--muted-foreground)]/50" />
              <p className="mt-3 text-sm font-medium text-[var(--foreground)]">
                {t("No users match “{{query}}”", { query: query.trim() })}
              </p>
              <button
                type="button"
                onClick={() => setQuery("")}
                className="mt-4 rounded-lg border border-[var(--border)] px-3 py-1.5 text-sm text-[var(--muted-foreground)] transition-colors hover:bg-[var(--background)]/60 hover:text-[var(--foreground)]"
              >
                {t("Clear search")}
              </button>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-[var(--border)] text-left text-xs uppercase tracking-wider text-[var(--muted-foreground)]">
                    <th className="px-5 py-3 font-medium">{t("Account")}</th>
                    <th className="px-5 py-3 font-medium">{t("Role")}</th>
                    <th className="px-5 py-3 font-medium">{t("Joined")}</th>
                    <th className="px-5 py-3 text-right font-medium">{t("Actions")}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border)]">
                  {shown.map((account) => {
                    const owner = account.role === "owner";
                    const label = account.you
                      ? t("Cannot delete your own account")
                      : t("Delete {{username}}", { username: account.display_name || account.email });
                    return (
                      <tr key={account.id} className="transition-colors hover:bg-[var(--background)]/50">
                        <td className="px-5 py-3">
                          <div className="flex items-center gap-3">
                            <UserAvatar
                              name={account.display_name || account.email}
                              userId={account.id}
                              avatar={account.avatar}
                              role={account.role}
                              size={32}
                            />
                            <div className="min-w-0">
                              <p className="truncate font-medium text-[var(--foreground)]">
                                {account.display_name || account.email}
                                {account.you && (
                                  <span className="ml-2 text-xs font-normal text-[var(--muted-foreground)]">
                                    {t("(you)")}
                                  </span>
                                )}
                              </p>
                              <p className="truncate text-xs text-[var(--muted-foreground)]">{account.email}</p>
                            </div>
                          </div>
                        </td>
                        <td className="px-5 py-3">
                          <span
                            className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ${
                              owner
                                ? "bg-amber-500/15 text-amber-600 dark:text-amber-400"
                                : "bg-[var(--muted)]/50 text-[var(--muted-foreground)]"
                            }`}
                          >
                            {owner && <ShieldCheck size={11} strokeWidth={2} />}
                            {roleLabel(account)}
                          </span>
                        </td>
                        <td className="whitespace-nowrap px-5 py-3.5 text-[var(--muted-foreground)]">
                          {account.created_at ? formatDate(new Date(account.created_at), language) : ""}
                        </td>
                        <td className="px-5 py-3.5">
                          <div className="flex items-center justify-end gap-1.5">
                            <Tooltip label={label} side="top">
                              <button
                                type="button"
                                onClick={(event) => {
                                  deleteRef.current = event.currentTarget;
                                  setActionError("");
                                  setTarget(account);
                                }}
                                disabled={account.you}
                                aria-label={label}
                                className="rounded-lg p-1.5 text-[var(--muted-foreground)] transition-colors hover:bg-red-500/10 hover:text-red-500 disabled:cursor-not-allowed disabled:opacity-30"
                              >
                                <Trash2 size={15} />
                              </button>
                            </Tooltip>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                  {!query.trim() && accounts.every((account) => account.role === "owner") && (
                    <tr>
                      <td colSpan={4} className="px-5 py-6 text-center text-sm text-[var(--muted-foreground)]">
                        {t("Accounts you create will appear here.")}
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      {target && (
        <ConfirmDialog
          title={t("Delete user")}
          description={t(
            "This permanently removes the account with its conversations, learning paths, documents and files. This cannot be undone.",
          )}
          confirmLabel={deleting ? t("Deleting…") : t("Delete user")}
          cancelLabel={t("Cancel")}
          destructive
          busy={deleting}
          onConfirm={() => void remove()}
          onClose={() => setTarget(null)}
          returnFocusRef={deleteRef}
        >
          <div className="mt-3 flex items-center gap-3 rounded-xl border border-[var(--border)] bg-[var(--background)]/50 px-3 py-2.5">
            <UserAvatar
              name={target.display_name || target.email}
              userId={target.id}
              avatar={target.avatar}
              role={target.role}
              size={32}
            />
            <div className="min-w-0">
              <p className="truncate text-sm font-medium text-[var(--foreground)]">
                {target.display_name || target.email}
              </p>
              <p className="text-xs text-[var(--muted-foreground)]">
                {t("{{role}} · joined {{date}}", {
                  role: roleLabel(target),
                  date: target.created_at ? formatDate(new Date(target.created_at), language) : "",
                })}
              </p>
            </div>
          </div>
        </ConfirmDialog>
      )}

      {creating && (
        <CreateDialog
          onClose={() => setCreating(false)}
          onCreated={(account) => {
            setCreating(false);
            setAccounts((current) => [...current, account]);
          }}
          returnFocusRef={addRef}
        />
      )}
    </div>
  );
}

function CreateDialog({
  onClose,
  onCreated,
  returnFocusRef,
}: {
  onClose: () => void;
  onCreated: (account: GroupAccount) => void;
  returnFocusRef: React.RefObject<HTMLElement | null>;
}) {
  const { t } = useTranslation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const dialogRef = useModalDialog(onClose, submitting, returnFocusRef);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (submitting) return;
    setError("");
    if (!email.trim()) {
      setError(t("Email is required."));
      return;
    }
    if (password.length < 8) {
      setError(t("Password must be at least 8 characters."));
      return;
    }
    setSubmitting(true);
    try {
      onCreated(await createAccount(email.trim(), password));
    } catch (failure) {
      setError(t(failure instanceof Error ? failure.message : "Failed to create user"));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[var(--overlay)] px-4"
      onClick={() => !submitting && onClose()}
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="add-user-title"
        tabIndex={-1}
        onClick={(event) => event.stopPropagation()}
        className="w-full max-w-sm rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5 shadow-xl outline-none"
      >
        <form onSubmit={(event) => void submit(event)} noValidate>
          <div className="mb-4 flex items-center justify-between">
            <h2 id="add-user-title" className="text-base font-semibold text-[var(--foreground)]">
              {t("Add user")}
            </h2>
            <button
              type="button"
              onClick={onClose}
              disabled={submitting}
              className="rounded-md p-1 text-[var(--muted-foreground)] hover:bg-[var(--background)] hover:text-[var(--foreground)] disabled:opacity-40"
              aria-label={t("Close")}
            >
              <X size={16} />
            </button>
          </div>
          <label className="mb-3 block text-xs text-[var(--muted-foreground)]">
            {t("Email")}
            <input
              type="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              disabled={submitting}
              autoComplete="off"
              data-modal-initial-focus
              className="mt-1 w-full rounded-lg border border-[var(--border)] bg-transparent px-3 py-2 text-sm text-[var(--foreground)] outline-none focus:border-[var(--ring)]"
            />
          </label>
          <label className="mb-4 block text-xs text-[var(--muted-foreground)]">
            {t("Password (≥ 8 chars)")}
            <input
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              disabled={submitting}
              autoComplete="new-password"
              className="mt-1 w-full rounded-lg border border-[var(--border)] bg-transparent px-3 py-2 text-sm text-[var(--foreground)] outline-none focus:border-[var(--ring)]"
            />
          </label>
          {error && (
            <p role="alert" className="mb-3 text-xs text-red-500">
              {error}
            </p>
          )}
          <div className="flex items-center justify-end gap-2">
            <button
              type="button"
              onClick={onClose}
              disabled={submitting}
              className="rounded-lg px-3 py-1.5 text-sm text-[var(--muted-foreground)] hover:text-[var(--foreground)] disabled:opacity-40"
            >
              {t("Cancel")}
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-lg bg-[var(--foreground)] px-3 py-1.5 text-sm font-medium text-[var(--background)] hover:opacity-90 disabled:opacity-40"
            >
              {submitting ? t("Creating…") : t("Create")}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
