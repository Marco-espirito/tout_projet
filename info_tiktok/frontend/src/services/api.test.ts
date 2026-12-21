import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
const memory = new Map<string, string>();
vi.stubGlobal("sessionStorage", {
  getItem: (key: string) => memory.get(key) ?? null,
  setItem: (key: string, value: string) => memory.set(key, value),
  removeItem: (key: string) => memory.delete(key),
});
let client: typeof import("./api");
beforeAll(async () => {
  client = await import("./api");
});
afterEach(() => {
  vi.restoreAllMocks();
  client.setToken("");
});
describe("Authenticated API client", () => {
  it("sends bearer sessions with mutations", async () => {
    const mock = vi
      .fn()
      .mockResolvedValue(
        new Response(JSON.stringify({ id: 1 }), { status: 201 }),
      );
    vi.stubGlobal("fetch", mock);
    client.setToken("test-session");
    await client.post("/events/1/generate-script", { duration: 60 });
    expect(mock).toHaveBeenCalledWith(
      "/api/events/1/generate-script",
      expect.objectContaining({
        method: "POST",
        headers: expect.objectContaining({
          Authorization: "Bearer test-session",
        }),
        body: '{"duration":60}',
      }),
    );
  });
  it("reports provider failures rather than success", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ detail: "Provider unavailable" }), {
          status: 503,
        }),
      ),
    );
    await expect(client.post("/events/1/generate-video")).rejects.toThrow(
      "Provider unavailable",
    );
  });
  it("distinguishes unknown scores from zero", () => {
    expect(client.formattedScore(null)).toBe("À évaluer");
    expect(client.formattedScore(0)).toBe("0");
  });
});
