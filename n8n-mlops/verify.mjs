// Print only the model report. The internal n8n execution record stays in tmpfs.
import assert from "node:assert/strict";

async function request(path, method = "GET") {
  const response = await fetch("http://registry:8080/" + path, {
    method, signal: AbortSignal.timeout(5000)
  });
  assert.equal(response.status, 200, path);
  return response.json();
}

const result = await request("verify");
assert.equal(result.status, "PASS");
const served = await request("forecast");
assert.equal(served.active, result.active);
assert.equal(Number(served.requests_per_second.toFixed(3)), result.forecast_at_minute_12960);
const restored = await request("rollback", "POST");
assert.equal(restored.kind, "baseline");
const after = await request("forecast");
assert.equal(after.active, 0);
assert.notEqual(after.requests_per_second, served.requests_per_second);
console.log(JSON.stringify({ ...result, rollback: restored }, null, 2));
