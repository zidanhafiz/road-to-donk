import { describe, expect, it } from "vitest";
import { ApiError, makeApi, unwrap } from "./client";

function fakeFetch(status: number, body: unknown, seen: Request[]) {
  return async (input: Request) => {
    seen.push(input);
    return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
  };
}

describe("API client", () => {
  it("sends the header that lets writes past the API's cross-site guard", async () => {
    const seen: Request[] = [];
    const api = makeApi("http://127.0.0.1:8502", fakeFetch(200, [], seen) as typeof fetch);
    await api.POST("/api/import");
    await api.GET("/api/players");
    expect(seen.map((r) => r.headers.get("X-Requested-With"))).toEqual(["road-to-donk", "road-to-donk"]);
  });

  it("returns the data on success", async () => {
    const api = makeApi("http://127.0.0.1:8502", fakeFetch(200, [{ key: "jkowi", matches: 10, default: true }], []) as typeof fetch);
    expect(unwrap(await api.GET("/api/players"))).toEqual([{ key: "jkowi", matches: 10, default: true }]);
  });

  it("throws ApiError with the status and the API's detail", async () => {
    const api = makeApi("http://127.0.0.1:8502", fakeFetch(404, { detail: "match 'x' for player 'jkowi' not found" }, []) as typeof fetch);
    const r = await api.GET("/api/matches/{demo_id}", { params: { path: { demo_id: "x" } } });
    expect(() => unwrap(r)).toThrow(ApiError);
    try {
      unwrap(r);
    } catch (e) {
      expect((e as ApiError).status).toBe(404);
      expect((e as ApiError).message).toBe("match 'x' for player 'jkowi' not found");
    }
  });

  it("joins validation errors into one message", async () => {
    const detail = [{ msg: "Input should be 'donk' or 'jkowi'", loc: ["query", "player"] }];
    const api = makeApi("http://127.0.0.1:8502", fakeFetch(422, { detail }, []) as typeof fetch);
    const r = await api.GET("/api/players");
    expect(() => unwrap(r)).toThrow("Input should be 'donk' or 'jkowi'");
  });
});
