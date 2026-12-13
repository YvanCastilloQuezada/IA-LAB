import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, iaLabApi } from "./api";

afterEach(() => vi.unstubAllGlobals());

describe("IA-LAB shared API client", () => {
  it("loads GPU telemetry through the common client", async () => {
    const payload = { available: true, devices: [] };
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify(payload), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(iaLabApi.gpus()).resolves.toEqual(payload);
    expect(fetchMock).toHaveBeenCalledOnce();
    expect(fetchMock.mock.calls[0][0]).toContain("/api/system/gpus");
  });

  it("normalizes API error responses", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(
      JSON.stringify({ detail: "Runtime no configurado" }), { status: 404 },
    )));

    await expect(iaLabApi.chat({
      runtime_id: "missing",
      model: "default",
      messages: [{ role: "user", content: "test" }],
    })).rejects.toMatchObject({
      name: "ApiError",
      status: 404,
      message: "Runtime no configurado",
    });
  });

  it("represents network failures as ApiError with status zero", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
    await expect(iaLabApi.health()).rejects.toBeInstanceOf(ApiError);
    await expect(iaLabApi.health()).rejects.toMatchObject({ status: 0 });
  });


  it("forwards sampling parameters to the chat endpoint", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({
      runtime_id: "runtime-a", upstream_status: 200, response: {},
    }), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    }));
    vi.stubGlobal("fetch", fetchMock);

    await iaLabApi.chat({
      runtime_id: "runtime-a",
      model: "default",
      messages: [{ role: "user", content: "test" }],
      temperature: 0.3,
      top_p: 0.9,
      top_k: 32,
      min_p: 0.04,
      repeat_penalty: 1.08,
      max_tokens: 512,
    });

    const request = JSON.parse(fetchMock.mock.calls[0][1].body as string);
    expect(request).toMatchObject({
      temperature: 0.3, top_p: 0.9, top_k: 32,
      min_p: 0.04, repeat_penalty: 1.08, max_tokens: 512,
      stream: false,
    });
  });

});