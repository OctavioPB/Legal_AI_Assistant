import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { match } from "../src/lib/proxy";

// Every call the page makes in lib/api.ts must have a route in the same-origin gateway (lib/proxy.ts).
// Found 2026-11-30 (ADR-093): receipts, the debate, comparisons and impact notes had none, so the real
// page got 404 while the browser checks, which stub the API, passed.
const U = "11111111-2222-3333-4444-555555555555";
const HELPERS: Record<string, string> = {
  lawPath: "laws/LFT",
  matterPath: `matters/${U}`,
  sheetsPath: `matters/${U}/cheatsheets`,
  impactPath: `matters/${U}/impact`,
  reviewPath: `conversations/${U}/reviews/${U}`,
};

function calls(src: string): { method: string; path: string; raw: string }[] {
  const out: { method: string; path: string; raw: string }[] = [];
  // json<T>(`...`) / json<T>("...") / json<T>(helper(x)) and send(`...`, "METHOD") / send("...", "METHOD")
  const re = /\b(json|send)\s*(?:<[^>]*>)?\(\s*(`[^`]*`|"[^"]*"|(\w+)\([^)]*\))(?:\s*,\s*"(GET|POST|PATCH|PUT|DELETE)")?/g;
  for (const m of src.matchAll(re)) {
    let raw = m[2];
    if (m[3]) raw = `\`\${${m[3]}(x)}\``;
    const method = m[4] ?? (m[1] === "json" ? "GET" : "POST");
    let path = raw.slice(1, -1);
    for (const [fn, value] of Object.entries(HELPERS)) path = path.replace(new RegExp(`\\$\\{${fn}\\([^)]*\\)\\}`, "g"), value);
    path = path.replace(/\$\{matterId === null \? "matters-search" : [^}]*\}/g, "matters-search");
    path = path.replace(/\$\{action\}/g, "disable");
    path = path.replace(/^lan\/devices\/\$\{[^}]*\}$/, "lan/devices/0123456789ab"); // a device id is 12 hex
    path = path.replace(/\$\{encodeURIComponent\(email\)\}/g, "ana@example.com");
    path = path.replace(/\$\{encodeURIComponent\(id\)\}/g, U).replace(/\$\{[^}]*\}/g, U);
    out.push({ method, path: path.split("?")[0], raw: m[0] });
  }
  return out;
}

describe("gateway coverage of lib/api.ts", () => {
  const found = calls(readFileSync("src/lib/api.ts", "utf-8"));
  it("finds the calls it checks", () => {
    expect(found.length).toBeGreaterThan(40);
  });
  it("has a route for every call", () => {
    const refused = found.filter((c) => !match(c.method, c.path.split("/"))).map((c) => `${c.method} ${c.path}`);
    expect(refused).toEqual([]);
  });
});
