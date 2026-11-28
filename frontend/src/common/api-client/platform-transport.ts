// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: MIT-0
/** Authenticated platform transport: URLs, headers and response decoding. */
import { fetchAuthSession } from "aws-amplify/auth";

const API_BASE_URL = "/prod";

/**
 * Build request headers, injecting the Cognito id token. Throws if no token
 * is available so callers never silently issue anonymous requests.
 */
const getAuthHeaders = async (): Promise<Record<string, string>> => {
  try {
    const session = await fetchAuthSession();
    const token = session.tokens?.idToken?.toString();
    if (!token) {
      throw new Error("No id token in auth session");
    }
    return {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    };
  } catch (error) {
    console.error("Error getting auth headers:", error);
    throw new Error("Authentication required");
  }
};

/**
 * Input to `apiFetch`. Mirrors the parts of `RequestInit` we actually use;
 * keeping the surface narrow avoids callers sneaking in options that would
 * bypass the shared guarantees (e.g. turning caching back on).
 */
interface ApiFetchInit {
  method?: "GET" | "POST" | "PUT" | "DELETE";
  /** Serialised as JSON; set `Content-Type: application/json` automatically. */
  body?: unknown;
  /** Query-string parameters appended to the path. Falsy values are skipped. */
  query?: Record<string, string | number | undefined | null>;
}

/**
 * Build a `${API_BASE_URL}${path}?${query}` URL, skipping undefined/null/empty
 * values so callers don't have to guard each parameter individually.
 */
const buildUrl = (path: string, query?: ApiFetchInit["query"]): string => {
  if (!query) {
    return `${API_BASE_URL}${path}`;
  }
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value === undefined || value === null || value === "") continue;
    search.append(key, String(value));
  }
  const qs = search.toString();
  return qs ? `${API_BASE_URL}${path}?${qs}` : `${API_BASE_URL}${path}`;
};

/**
 * Issue an authenticated request to the platform API.
 *
 * `operation` is a short human-readable verb phrase ("get agent", "send chat
 * message"); it appears in thrown error messages so the UI can present a
 * useful diagnostic without the caller needing to catch-and-rethrow.
 */
export const apiFetch = async <T>(
  path: string,
  init: ApiFetchInit,
  operation: string
): Promise<T> => {
  const headers = await getAuthHeaders();
  const method = init.method ?? "GET";
  const url = buildUrl(path, init.query);

  const response = await fetch(url, {
    method,
    headers,
    body: init.body === undefined ? undefined : JSON.stringify(init.body),
  });

  if (!response.ok) {
    const errText = await response.text().catch(() => "");
    throw Object.assign(
      new Error(
        `Failed to ${operation} (status ${response.status})${errText ? `: ${errText}` : ""}`
      ),
      { status: response.status }
    );
  }

  // Some responses (e.g. a DELETE returning 204) legitimately have no body.
  // Fall back to an empty object cast so callers with a `{ message: string }`
  // return type don't explode on whitespace-only responses.
  const text = await response.text();
  if (!text) {
    return {} as T;
  }

  try {
    return JSON.parse(text) as T;
  } catch {
    throw new Error(
      `Failed to ${operation}: response was not valid JSON (status ${response.status})`
    );
  }
};
