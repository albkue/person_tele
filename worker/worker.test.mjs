import test from "node:test";
import assert from "node:assert/strict";
import worker from "./worker.mjs";

const store = new Map();
const env = {
  WEBHOOK_SECRET: "w", WORKER_SECRET: "k", TELEGRAM_CHAT_ID: "-100", TELEGRAM_BOT_TOKEN: "t",
  GITHUB_REPO: "o/r", GITHUB_TOKEN: "g",
  INBOX: {
    put: async (k, v) => store.set(k, v), get: async (k) => store.get(k), delete: async (k) => store.delete(k),
    list: async () => ({ keys: [...store.keys()].map((name) => ({ name })) }),
  },
};
const calls = [];
globalThis.fetch = async (url, init) => { calls.push([url, JSON.parse(init.body)]); return new Response("{}"); };

const hook = (update, secret = "w") => worker.fetch(new Request("https://x/", {
  method: "POST", headers: { "x-telegram-bot-api-secret-token": secret }, body: JSON.stringify(update),
}), env);
const inbox = (method = "GET", body, key = "k") => worker.fetch(new Request("https://x/inbox", {
  method, headers: { authorization: `Bearer ${key}` }, body,
}), env);

test("rejects wrong secrets and strangers", async () => {
  assert.equal((await hook({}, "bad")).status, 403);
  assert.equal((await inbox("GET", undefined, "bad")).status, 403);
  await hook({ message: { text: "/jobs", chat: { id: 5 }, from: { id: 5 } } });
  assert.equal(calls.length, 0);
});

test("click is answered, held, then deleted", async () => {
  await hook({ update_id: 1, callback_query: { id: "c", data: "s:9", message: { chat: { id: -100 } } } });
  assert.deepEqual(await (await inbox()).json(), [{ key: "click:1", data: "s:9" }]);
  await inbox("DELETE", JSON.stringify(["click:1"]));
  assert.equal(store.size, 0);
});

test("command starts the workflow", async () => {
  calls.length = 0;
  await hook({ channel_post: { text: "/jobs", chat: { id: -100 } } });
  assert.deepEqual(calls[0][1].inputs, { job: "command", command: "/jobs" });
});
