import { afterEach, beforeEach, describe, it, mock } from "node:test";
import assert from "node:assert/strict";
import type { QueryClient } from "@tanstack/react-query";
import { isLive, onLiveEvent, poll, startLive, type LiveEvent } from "./live.ts";

class FakeWebSocket {
  static instances: FakeWebSocket[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((m: { data: string }) => void) | null = null;
  onclose: (() => void) | null = null;
  onerror: (() => void) | null = null;
  closed = false;
  constructor(public url: string) { FakeWebSocket.instances.push(this); }
  close() { this.closed = true; this.onclose?.(); }
  // helpers the tests use to play the server
  open() { this.onopen?.(); }
  send(obj: unknown) { this.onmessage?.({ data: typeof obj === "string" ? obj : JSON.stringify(obj) }); }
  hello() { this.send({ seq: 0, ts: "t", type: "hello", data: {} }); }
  event(type: string, data = {}) { this.send({ seq: 1, ts: "t", type, data }); }
}

const last = () => FakeWebSocket.instances[FakeWebSocket.instances.length - 1];
type Filter = { queryKey?: unknown[]; predicate?: (q: { meta?: Record<string, unknown> }) => boolean };

function fakeClient() {
  const calls: Filter[] = [];
  return { calls, keys: () => calls.map((c) => (c.queryKey as string[])[0]), client: { invalidateQueries: (f: Filter) => { calls.push(f); return Promise.resolve(); } } as unknown as QueryClient };
}

let stop: (() => void) | undefined;

beforeEach(() => {
  FakeWebSocket.instances = [];
  Object.assign(globalThis, { window: { location: { protocol: "http:", host: "localhost:3000" } }, WebSocket: FakeWebSocket });
  mock.timers.enable({ apis: ["setTimeout"] });
  mock.method(Math, "random", () => 1);           // jitter off: the retry delay equals the full backoff step
});
afterEach(() => { stop?.(); stop = undefined; mock.timers.reset(); mock.restoreAll(); });

describe("connecting", () => {
  it("opens ws://<host>/api/v1/ws and is live only after the hello message", () => {
    const { client } = fakeClient();
    stop = startLive(client);
    assert.equal(last().url, "ws://localhost:3000/api/v1/ws");
    last().open();
    assert.equal(isLive(), false);
    last().hello();
    assert.equal(isLive(), true);
  });
  it("uses wss on an https page", () => {
    (globalThis as unknown as { window: { location: { protocol: string } } }).window.location.protocol = "https:";
    stop = startLive(fakeClient().client);
    assert.match(last().url, /^wss:\/\//);
  });
});

describe("events", () => {
  it("invalidates the matching queries once, after a short delay", () => {
    const f = fakeClient();
    stop = startLive(f.client);
    last().open(); last().hello();
    last().event("incident_created");
    assert.equal(f.calls.length, 0);               // coalescing window still open
    mock.timers.tick(250);
    assert.deepEqual([...f.keys()].sort(), ["activity", "incidents", "overview"]);
  });
  it("coalesces a burst into one refetch per query", () => {
    const f = fakeClient();
    stop = startLive(f.client);
    last().open(); last().hello();
    last().event("tick"); last().event("tick"); last().event("tick");
    mock.timers.tick(250);
    assert.equal(f.keys().filter((k) => k === "overview").length, 1);
    assert.ok(f.keys().includes("history") && f.keys().includes("pred-latest"));
  });
  it("maps healing events to the healing queries", () => {
    const f = fakeClient();
    stop = startLive(f.client);
    last().open(); last().hello();
    last().event("healing_action");
    mock.timers.tick(250);
    assert.ok(f.keys().includes("healing-actions") && f.keys().includes("healing-status"));
  });
  it("skips queries that opted out with meta.paused (the Metrics live toggle)", () => {
    const f = fakeClient();
    stop = startLive(f.client);
    last().open(); last().hello();
    last().event("tick");
    mock.timers.tick(250);
    const predicate = f.calls[0].predicate!;
    assert.equal(predicate({ meta: { paused: true } }), false);
    assert.equal(predicate({ meta: {} }), true);
    assert.equal(predicate({}), true);
  });
  it("ignores ping, pong, unknown types and malformed JSON", () => {
    const f = fakeClient();
    stop = startLive(f.client);
    last().open(); last().hello();
    last().event("ping"); last().event("pong"); last().event("something_new"); last().send("{not json");
    mock.timers.tick(1000);
    assert.equal(f.calls.length, 0);
    assert.equal(isLive(), true);                  // and the connection survives the garbage
  });
  it("hands real events (not hello or ping) to onLiveEvent listeners", () => {
    const seen: LiveEvent[] = [];
    const off = onLiveEvent((e) => seen.push(e));
    stop = startLive(fakeClient().client);
    last().open(); last().hello(); last().event("ping"); last().event("tick", { ticks: 7 });
    off();
    assert.deepEqual(seen.map((e) => e.type), ["tick"]);
    assert.equal(seen[0].data.ticks, 7);
  });
});

describe("reconnecting", () => {
  it("retries after 1 s, then backs off exponentially up to 30 s", () => {
    stop = startLive(fakeClient().client);
    const delays = [1000, 2000, 4000, 8000, 16000, 30000, 30000];
    delays.forEach((d, i) => {
      const before = FakeWebSocket.instances.length;
      last().close();                                // the connection never opens, so the backoff keeps growing
      mock.timers.tick(d - 1);
      assert.equal(FakeWebSocket.instances.length, before, `attempt ${i + 1} fired too early`);
      mock.timers.tick(1);
      assert.equal(FakeWebSocket.instances.length, before + 1, `attempt ${i + 1} did not fire after ${d} ms`);
    });
  });
  it("resets the backoff once a connection opens", () => {
    stop = startLive(fakeClient().client);
    last().close(); mock.timers.tick(1000);
    last().close(); mock.timers.tick(2000);
    last().open(); last().hello();                   // success
    const n = FakeWebSocket.instances.length;
    last().close();
    mock.timers.tick(1000);
    assert.equal(FakeWebSocket.instances.length, n + 1);
  });
  it("does not refetch on the first connect, but refetches everything after a reconnect", () => {
    const f = fakeClient();
    stop = startLive(f.client);
    last().open(); last().hello();
    mock.timers.tick(1000);
    assert.equal(f.calls.length, 0);
    last().close(); mock.timers.tick(1000);
    last().open(); last().hello();
    mock.timers.tick(250);
    for (const k of ["overview", "incidents", "healing-actions", "settings", "history"]) assert.ok(f.keys().includes(k), k);
  });
  it("drops a silent connection after 70 s and reconnects", () => {
    stop = startLive(fakeClient().client);
    const first = last();
    first.open(); first.hello();
    mock.timers.tick(69_999);
    assert.equal(first.closed, false);
    mock.timers.tick(1);
    assert.equal(first.closed, true);
    mock.timers.tick(1000);
    assert.equal(FakeWebSocket.instances.length, 2);
  });
  it("any message (even a ping) keeps the connection alive", () => {
    stop = startLive(fakeClient().client);
    const first = last();
    first.open(); first.hello();
    for (let i = 0; i < 5; i++) { mock.timers.tick(60_000); first.event("ping"); }
    assert.equal(first.closed, false);
  });
});

describe("stopping", () => {
  it("closes the socket and never reconnects", () => {
    const stopIt = startLive(fakeClient().client);
    const ws = last();
    ws.open(); ws.hello();
    stopIt();
    assert.equal(ws.closed, true);
    mock.timers.tick(60_000);
    assert.equal(FakeWebSocket.instances.length, 1);
    assert.equal(isLive(), false);
  });
  it("can be started again afterwards (React StrictMode mounts twice)", () => {
    const c = fakeClient().client;
    startLive(c)();
    stop = startLive(c);
    last().open(); last().hello();
    assert.equal(isLive(), true);
  });
});

describe("poll()", () => {
  it("keeps the normal rate while disconnected and slows to a safety poll while live", () => {
    assert.equal(poll(5_000)(), 5_000);
    stop = startLive(fakeClient().client);
    last().open(); last().hello();
    assert.equal(poll(5_000)(), 60_000);
    assert.equal(poll(120_000)(), 120_000);          // never faster than the page asked for
    last().close();
    assert.equal(poll(5_000)(), 5_000);              // polling resumes the moment the link drops
  });
});
