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
    AbortController,
    encodeURIComponent,
    ...extraSandbox,
  };
  vm.runInNewContext(outputText, sandbox, { filename: fullPath });
  return mod.exports;
}

test("ai-agent-api hits exact Prompt 10 endpoints and streams task SSE events", async () => {
  const calls = [];
  const encoder = new TextEncoder();
  const sseChunks = [
    encoder.encode('event: task_created\ndata: {"event":"task_created","data":{"status":"QUEUED"}}\n\n'),
    encoder.encode('event: step_completed\ndata: {"event":"step_completed","data":{"step_key":"write_script"}}\n\n'),
  ];
  let idx = 0;

  const agentApi = loadTsModule(
    "lib/ai-agent-api.ts",
    {
      fetch: async (url) => {
        calls.push(url);
        return {
          ok: true,
          status: 200,
          body: {
            getReader: () => ({
              read: async () =>
                idx < sseChunks.length
                  ? { value: sseChunks[idx++], done: false }
                  : { value: undefined, done: true },
            }),
          },
        };
      },
    },
    {
      "@/lib/api-client": {
        API_BASE: "http://127.0.0.1:8000/api/v1",
        apiFetch: async (pathUrl, opts) => {
          calls.push(`${opts?.method || "GET"} ${pathUrl}`);
          return { success: true, data: [] };
        },
        getStoredTokens: () => ({ access: "tok-agent" }),
      },
    }
  );

  await agentApi.fetchAutonomousAgents();
  await agentApi.fetchAgentTools();
  await agentApi.fetchWorkflows();
  await agentApi.createAgentTask({ goal: "Test" });
  await agentApi.approveAgentApproval("apr-1", "OK");
  await agentApi.rejectAgentApproval("apr-2", "No");

  assert.equal(calls[0], "GET /ai/agents?autonomous=true");
  assert.equal(calls[1], "GET /ai/agent-tools");
  assert.equal(calls[2], "GET /ai/workflows");
  assert.equal(calls[3], "POST /ai/agent-tasks");
  assert.equal(calls[4], "POST /ai/approvals/apr-1/approve");
  assert.equal(calls[5], "POST /ai/approvals/apr-2/reject");

  const received = [];
  await agentApi.subscribeTaskSseEvents("task-99", (ev) => received.push(ev));
  assert.equal(received.length, 2);
  assert.equal(received[0].event, "task_created");
  assert.equal(received[1].data.step_key, "write_script");
});

test("Prompt 10 frontend routes /ai/agents and /admin/ai-agents exist cleanly", () => {
  for (const rel of ["app/ai/agents/page.tsx", "app/admin/ai-agents/page.tsx", "lib/ai-agent-api.ts"]) {
    assert.equal(fs.existsSync(path.join(SRC_DIR, rel)), true, `Missing ${rel}`);
  }
  const agentsPage = fs.readFileSync(path.join(SRC_DIR, "app/ai/agents/page.tsx"), "utf8");
  assert.equal(agentsPage.includes("Approval Center"), true);
  assert.equal(agentsPage.includes("subscribeTaskSseEvents"), true);
});
