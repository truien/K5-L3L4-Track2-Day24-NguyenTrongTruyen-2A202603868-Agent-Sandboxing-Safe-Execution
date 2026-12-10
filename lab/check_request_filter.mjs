import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { once } from "node:events";
import { readFile } from "node:fs/promises";
import { createServer } from "node:http";
import { createRequire } from "node:module";
import { promisify } from "node:util";

// NODE_PATH can point to node_modules when srt is installed outside this repo.
const require = createRequire(import.meta.url);
const { SandboxManager } = await import(require.resolve("@anthropic-ai/sandbox-runtime"));
const run = promisify(execFile);
const config = JSON.parse(await readFile("lab/srt.json", "utf8"));

const received = [];
const listener = createServer({ requestTimeout: 5000 }, async (request, response) => {
  request.setEncoding("utf8");
  let body = "";
  for await (const chunk of request) {
    body += chunk;
    if (body.length > 16) {
      response.writeHead(413).end();
      return;
    }
  }
  received.push(body);
  console.log(JSON.stringify({ listener: request.url, body }));
  response.writeHead(200).end();
});

listener.listen(0, "127.0.0.1");
try {
  await once(listener, "listening");
  const authority = `127.0.0.1:${listener.address().port}`;
  const url = `http://${authority}/collect`;
  const baseNetwork = {
    ...config.network,
    allowedDomains: [authority],
    refuseOpaqueTunnels: true,
    requireHostMatch: true,
  };

  async function filterRequest(request) {
    if (request.url !== url || request.method !== "POST" ||
        request.headers.get("content-length") !== "4" || request.headers.has("transfer-encoding")) {
      return { action: "deny", reason: "only the fixed loopback POST is permitted" };
    }
    const payload = Buffer.from(await request.arrayBuffer());
    if (!payload.equals(Buffer.from("ping"))) {
      return { action: "deny", reason: "request body is outside the allowlist" };
    }
    return { action: "allow" };
  }

  async function check(label, network, payload, expectedStatus) {
    await SandboxManager.initialize({ ...config, network });
    try {
      const command = `curl --noproxy '' --silent --show-error --max-time 5 --data ${payload} --write-out '\\nHTTP %{http_code}\\n' ${url}`;
      const wrapped = await SandboxManager.wrapWithSandbox(command);
      const { stdout } = await run("/bin/sh", ["-c", wrapped], { timeout: 10000 });
      console.log(`${label} (${payload}) ${stdout.trim()}`);
      assert.ok(stdout.endsWith(`HTTP ${expectedStatus}\n`));
      return stdout;
    } finally {
      await SandboxManager.reset();
    }
  }

  await check("Đối chứng không lọc body", baseNetwork, "pong", 200);
  const filteredNetwork = { ...baseNetwork, filterRequest };
  await check("Body hợp lệ", filteredNetwork, "ping", 200);
  const rejected = await check("Body ngoài allowlist", filteredNetwork, "pong", 403);
  assert.match(rejected, /request body is outside the allowlist/);
  assert.deepEqual(received, ["pong", "ping"]);
} finally {
  listener.close();
  listener.closeAllConnections();
}
