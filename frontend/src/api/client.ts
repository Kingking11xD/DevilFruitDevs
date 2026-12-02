export const API_BASE_URL =
  import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
  token?: string
): Promise<T> {
  const headers = new Headers(options.headers);

  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const rawToken = token ?? localStorage.getItem("access_token") ?? "";
  const cleanToken = rawToken.replace(/^Bearer\s+/i, "").trim();

  if (cleanToken) {
    headers.set("Authorization", `Bearer ${cleanToken}`);
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}));
    let message = `Request failed (${response.status})`;

    if (Array.isArray(errorData.detail)) {
      message = errorData.detail
        .map((err: { msg?: string }) => err.msg || "Invalid input")
        .join(", ");
    } else if (typeof errorData.detail === "string") {
      message = errorData.detail;
    }

    throw new Error(message);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return response.json();
}