import { apiFetch, apiUrl } from "@/lib/api";

const BASE = "/api/v1/accounts";

/** An account of the owner's group. */
export interface GroupAccount {
  id: string;
  email: string;
  display_name: string;
  role: "owner" | "learner";
  avatar: string;
  created_at: string;
  /** The signed-in owner. */
  you: boolean;
}

/** A refusal the page shows as it is, in the reader's language. */
export class AccountRefused extends Error {}

async function refusal(response: Response): Promise<AccountRefused> {
  const body = (await response.json().catch(() => ({}))) as { detail?: unknown };
  return new AccountRefused(typeof body.detail === "string" ? body.detail : `HTTP ${response.status}`);
}

export async function listAccounts(): Promise<GroupAccount[]> {
  const response = await apiFetch(apiUrl(BASE));
  if (!response.ok) throw await refusal(response);
  return ((await response.json()) as { accounts: GroupAccount[] }).accounts;
}

export async function createAccount(email: string, password: string): Promise<GroupAccount> {
  const response = await apiFetch(apiUrl(BASE), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  // 422 is a malformed field; the form checks length itself, so it is the email.
  if (response.status === 422) throw new AccountRefused("Enter a valid email address.");
  if (!response.ok) throw await refusal(response);
  return ((await response.json()) as { account: GroupAccount }).account;
}

/** Removes a learner with everything theirs. */
export async function deleteAccount(id: string): Promise<void> {
  const response = await apiFetch(apiUrl(`${BASE}/${encodeURIComponent(id)}`), { method: "DELETE" });
  if (!response.ok) throw await refusal(response);
}

/** Accounts whose name or email contains *query*, ignoring case. */
export function filterAccounts(accounts: GroupAccount[], query: string): GroupAccount[] {
  const wanted = query.trim().toLowerCase();
  if (!wanted) return accounts;
  return accounts.filter((account) =>
    `${account.display_name}\n${account.email}`.toLowerCase().includes(wanted),
  );
}
