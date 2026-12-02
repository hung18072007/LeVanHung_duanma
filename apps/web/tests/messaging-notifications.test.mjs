import assert from "node:assert/strict";
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import test from "node:test";
import vm from "node:vm";

const require = createRequire(import.meta.url);
const ts = require("typescript");

const WEB_ROOT = path.resolve(import.meta.dirname, "..");
const SRC_DIR = path.join(WEB_ROOT, "src");

function loadTsModule(relPath, extraSandbox = {}, mocks = {}) {
  const fullPath = path.join(SRC_DIR, relPath);
  const source = fs.readFileSync(fullPath, "utf8");
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2022,
      esModuleInterop: true,
    },
  });
  const mod = { exports: {} };
  const customRequire = (id) => {
    if (mocks[id]) return mocks[id];
    if (id.startsWith("@/")) {
      return loadTsModule(`${id.slice(2)}.ts`, extraSandbox, mocks);
    }
    return require(id);
  };
  const sandbox = {
    module: mod,
    exports: mod.exports,
    require: customRequire,
    console,
    encodeURIComponent,
    setTimeout,
    clearTimeout,
    setInterval,
    clearInterval,
    ...extraSandbox,
  };
  vm.runInNewContext(outputText, sandbox, { filename: fullPath });
  return mod.exports;
}

test("ws-client normalizes unified envelopes and deduplicates duplicate event_id", async () => {
  const createdSockets = [];
  class FakeWebSocket {
    static OPEN = 1;
    constructor(url) {
      this.url = url;
      this.readyState = 1;
      createdSockets.push(this);
    }
    send() {}
    close() {
      this.readyState = 3;
    }
  }

  const wsMod = loadTsModule(
    "lib/ws-client.ts",
    {
      WebSocket: FakeWebSocket,
      process: { env: {} },
    },
    {
      "@/lib/api-client": {
        apiFetch: async () => ({ success: true, data: { ticket: "wst_test_123" } }),
      },
    }
  );

  const received = [];
  const unsub = wsMod.wsClient.subscribe((ev) => received.push(ev));
  await wsMod.wsClient.connect();
  assert.equal(createdSockets.length, 1);

  const frame = JSON.stringify({
    event_id: "evt-dup-001",
    event_type: "message:new",
    conversation_id: "conv-1",
    sender_id: "user-1",
    payload: { id: "msg-1", body: "Xin chào" },
    created_at: "2026-12-02T12:00:00Z",
  });
  createdSockets[0].onmessage({ data: frame });
  createdSockets[0].onmessage({ data: frame });

  assert.equal(received.length, 1);
  assert.equal(received[0].event_type, "message:new");
  assert.equal(received[0].type, "message:new");
  assert.equal(received[0].payload.body, "Xin chào");

  unsub();
  wsMod.wsClient.disconnect();
});

test("messaging-api uploads VOICE and DOCUMENT media through existing Media Pipeline", async () => {
  const apiCalls = [];
  const msgApi = loadTsModule(
    "lib/messaging-api.ts",
    {
      fetch: async (url, init) => {
        apiCalls.push(`${init?.method || "GET"} ${url}`);
        return {
          ok: true,
          headers: { get: () => '"etag-1"' },
          json: async () => ({ data: { etag: '"etag-1"' } }),
        };
      },
    },
    {
      "@/lib/api-client": {
        getStoredTokens: () => ({ access: "acc-123" }),
        apiFetch: async (pathUrl, opts) => {
          apiCalls.push(`${opts?.method || "GET"} ${pathUrl}`);
          if (pathUrl === "/media/uploads/init") {
            return {
              success: true,
              data: {
                media_id: "med-voice-1",
                chunk_size_bytes: 1048576,
                upload_urls: [{ part_number: 1, url: "/api/v1/media/uploads/med-voice-1/chunks/1" }],
              },
            };
          }
          if (pathUrl.endsWith("/status")) {
            return {
              success: true,
              data: { status: "READY", progress_pct: 100, public_url: "https://cdn/voice.ogg" },
            };
          }
          return { success: true, data: {} };
        },
      },
    }
  );

  const fakeBlob = {
    size: 64,
    type: "audio/ogg",
    slice: () => new Uint8Array(64),
  };
  const out = await msgApi.uploadChatMediaToPipeline(fakeBlob, "voice.ogg", "AUDIO");
  assert.equal(out.mediaId, "med-voice-1");
  assert.equal(out.previewUrl, "https://cdn/voice.ogg");
  assert.ok(apiCalls.some((c) => c.includes("POST /media/uploads/init")));
  assert.ok(apiCalls.some((c) => c.includes("POST /media/uploads/med-voice-1/complete")));
});

test("PWA Service Worker handles push notifications without faking push when unsupported", async () => {
  const swSource = fs.readFileSync(path.join(WEB_ROOT, "public", "sw.js"), "utf8");
  assert.match(swSource, /addEventListener\("push"/);
  assert.match(swSource, /addEventListener\("notificationclick"/);

  const pushMod = loadTsModule(
    "lib/push-client.ts",
    { window: undefined },
    {
      "@/lib/api-client": {
        apiFetch: async () => ({ success: false }),
      },
    }
  );
  const outcome = await pushMod.subscribeBrowserWebPush();
  assert.equal(outcome.supported, false);
  assert.equal(outcome.subscribed, false);
});
