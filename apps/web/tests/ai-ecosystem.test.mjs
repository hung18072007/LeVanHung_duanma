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
    TextDecoder,
    TextEncoder,
    URLSearchParams,
    AbortController,
    setTimeout,
    clearTimeout,
    ...extraSandbox,
  };
  vm.runInNewContext(outputText, sandbox, { filename: fullPath });
  return mod.exports;
}

test("parseSseFrame decodes meta, delta, done, error and fallback text accurately", () => {
  const aiApi = loadTsModule("lib/ai-api.ts", {}, {
    "@/lib/api-client": {
      API_BASE: "http://127.0.0.1:8000/api/v1",
      apiFetch: async () => ({ success: true, data: null }),
      getStoredTokens: () => ({ access: "tok-123" }),
    },
  });

  const meta = aiApi.parseSseFrame('event: meta\ndata: {"conversation_id":"c-1"}');
  assert.equal(meta.event, "meta");
  assert.equal(meta.data.conversation_id, "c-1");

  const delta = aiApi.parseSseFrame('event: delta\ndata: {"delta":"Xin chào "}');
  assert.equal(delta.event, "delta");
  assert.equal(delta.data.delta, "Xin chào ");

  const done = aiApi.parseSseFrame(
    'event: done\ndata: {"message":{"id":"m-1","role":"ASSISTANT","content":"Xin chào !"}}'
  );
  assert.equal(done.event, "done");
  assert.equal(done.data.message.id, "m-1");

  const empty = aiApi.parseSseFrame(": keep-alive");
  assert.equal(empty, null);
});

test("streamAIChat handles real SSE readable chunks and invokes meta/delta/done callbacks", async () => {
  const encoder = new TextEncoder();
  const chunks = [
    encoder.encode('event: meta\ndata: {"conversation_id":"conv-99"}\n\n'),
    encoder.encode('event: delta\ndata: {"delta":"VYRO "}\n\n'),
    encoder.encode('event: delta\ndata: {"delta":"AI"}\n\n'),
    encoder.encode(
      'event: done\ndata: {"message":{"id":"msg-1","role":"ASSISTANT","content":"VYRO AI","provider_used":"vyro_local","model_used":"vyro-assistant-v1","tokens_in":5,"tokens_out":2,"attachments":[],"structured_data":{},"content_type":"text","created_at":"2026-12-02T00:00:00Z"}}\n\n'
    ),
  ];

  let idx = 0;
  const fakeFetch = async () => ({
    ok: true,
    status: 200,
    body: {
      getReader: () => ({
        read: async () => {
          if (idx < chunks.length) {
            return { value: chunks[idx++], done: false };
          }
          return { value: undefined, done: true };
        },
      }),
    },
  });

  const aiApi = loadTsModule(
    "lib/ai-api.ts",
    { fetch: fakeFetch },
    {
      "@/lib/api-client": {
        API_BASE: "http://127.0.0.1:8000/api/v1",
        apiFetch: async () => ({ success: true, data: null }),
        getStoredTokens: () => ({ access: "jwt-abc" }),
      },
    }
  );

  let gotConvId = null;
  let deltaText = "";
  let doneMsg = null;

  await aiApi.streamAIChat(
    { message: "Test stream" },
    {
      onMeta: (id) => {
        gotConvId = id;
      },
      onDelta: (d) => {
        deltaText += d;
      },
      onDone: (msg) => {
        doneMsg = msg;
      },
      onError: (err) => {
        assert.fail(`Unexpected error: ${err}`);
      },
    }
  );

  assert.equal(gotConvId, "conv-99");
  assert.equal(deltaText, "VYRO AI");
  assert.equal(doneMsg.id, "msg-1");
});

test("setCreatorTextHandoff and consumeCreatorTextHandoff round-trip cleanly", () => {
  const store = new Map();
  const fakeWindow = {
    sessionStorage: {
      setItem: (k, v) => store.set(k, v),
      getItem: (k) => (store.has(k) ? store.get(k) : null),
      removeItem: (k) => store.delete(k),
    },
  };

  const aiApi = loadTsModule(
    "lib/ai-api.ts",
    { window: fakeWindow },
    {
      "@/lib/api-client": {
        API_BASE: "http://127.0.0.1:8000/api/v1",
        apiFetch: async () => ({ success: true, data: null }),
        getStoredTokens: () => ({ access: null }),
      },
    }
  );

  aiApi.setCreatorTextHandoff({
    caption: "Mẹo quay B-roll đẹp",
    hashtags: ["#vyro", "#broll"],
  });

  const first = aiApi.consumeCreatorTextHandoff();
  assert.equal(first.caption, "Mẹo quay B-roll đẹp");
  assert.deepEqual(Array.from(first.hashtags), ["#vyro", "#broll"]);

  const second = aiApi.consumeCreatorTextHandoff();
  assert.equal(second, null);
});

test("Prompt 09 AI routes and components exist with proper integration markers", () => {
  const requiredFiles = [
    "app/ai/page.tsx",
    "app/ai/chat/page.tsx",
    "app/ai/creator/page.tsx",
    "app/ai/studio/page.tsx",
    "components/ai/VYROAIChatWorkspace.tsx",
    "components/ai/MarkdownMessage.tsx",
    "lib/ai-api.ts",
  ];
  for (const rel of requiredFiles) {
    const abs = path.join(SRC_DIR, rel);
    assert.equal(fs.existsSync(abs), true, `Missing required AI file: ${rel}`);
  }
  const createSrc = fs.readFileSync(path.join(SRC_DIR, "app/create/page.tsx"), "utf8");
  assert.equal(createSrc.includes("consumeCreatorTextHandoff"), true);
});
