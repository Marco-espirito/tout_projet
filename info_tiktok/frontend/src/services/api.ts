let token = sessionStorage.getItem("geoflash-session") ?? "";
export function setToken(value: string) {
  token = value;
  value
    ? sessionStorage.setItem("geoflash-session", value)
    : sessionStorage.removeItem("geoflash-session");
}
export function hasToken() {
  return Boolean(token);
}
export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch("/api" + path, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: "Bearer " + token } : {}),
      ...init.headers,
    },
  });
  if (!response.ok) {
    const body = await response
      .json()
      .catch(() => ({ detail: "Erreur réseau" }));
    throw new Error(
      typeof body.detail === "string"
        ? body.detail
        : JSON.stringify(body.detail),
    );
  }
  return response.json() as Promise<T>;
}
export const post = <T>(path: string, body: unknown = {}) =>
  api<T>(path, { method: "POST", body: JSON.stringify(body) });
export async function mediaBlob(videoId: number, kind = "video") {
  const response = await fetch(`/api/videos/${videoId}/file?kind=${kind}`, {
    headers: { Authorization: "Bearer " + token },
  });
  if (!response.ok) throw new Error("Média indisponible");
  return URL.createObjectURL(await response.blob());
}
export function formattedScore(value: number | null) {
  return value === null ? "À évaluer" : `${value}`;
}
