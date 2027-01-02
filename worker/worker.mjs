// Cloudflare Worker (free plan) between Telegram and the bot, which only runs on demand.
//  - button click: answered at once, kept in KV until the next bot run collects it
//  - /command: starts the GitHub workflow with the command text
//  - GET/DELETE /inbox: the bot collects clicks
const ACTIONS = { s: "Saved 💾", a: "Marked applied ✅", i: "Ignored 🙈" };
const telegram = (env, method, body) =>
  fetch(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/${method}`, {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body),
  });

async function inbox(request, env) {
  if (!env.WORKER_SECRET || request.headers.get("authorization") !== `Bearer ${env.WORKER_SECRET}`) {
    return new Response("forbidden", { status: 403 });
  }
  if (request.method === "DELETE") {
    await Promise.all((await request.json()).map((key) => env.INBOX.delete(key)));
    return new Response("ok");
  }
  const { keys } = await env.INBOX.list({ prefix: "click:" });
  return Response.json(await Promise.all(
    keys.map(async ({ name }) => ({ key: name, data: await env.INBOX.get(name) }))));
}

export default {
  async fetch(request, env) {
    if (new URL(request.url).pathname === "/inbox") return inbox(request, env);
    if (request.method !== "POST" || !env.WEBHOOK_SECRET
        || request.headers.get("x-telegram-bot-api-secret-token") !== env.WEBHOOK_SECRET) {
      return new Response("forbidden", { status: 403 });
    }
    const update = await request.json();
    const click = update.callback_query;
    const message = click ? click.message : update.message || update.channel_post;
    const from = (click || message)?.from;
    const chat = message?.chat;
    const mine = (chat && [String(chat.id), `@${chat.username}`].includes(env.TELEGRAM_CHAT_ID))
      || (env.OWNER_ID && String(from?.id) === env.OWNER_ID);
    if (!mine) return new Response("ignored"); // 200, or Telegram keeps retrying

    if (click) {
      const label = ACTIONS[String(click.data).split(":")[0]];
      if (label) await env.INBOX.put(`click:${update.update_id}`, click.data, { expirationTtl: 604800 });
      await telegram(env, "answerCallbackQuery", { callback_query_id: click.id, text: label || "Unknown" });
    } else if (message.text?.startsWith("/")) {
      const r = await fetch(
        `https://api.github.com/repos/${env.GITHUB_REPO}/actions/workflows/digest.yml/dispatches`, {
          method: "POST",
          headers: {
            authorization: `Bearer ${env.GITHUB_TOKEN}`, accept: "application/vnd.github+json",
            "user-agent": "news-digest-worker",
          },
          body: JSON.stringify({ ref: "main", inputs: { job: "command", command: message.text.slice(0, 200) } }),
        });
      await telegram(env, "sendMessage", {
        chat_id: chat.id,
        text: r.ok ? "On it, reply in about a minute." : `Could not start the run (GitHub ${r.status}).`,
      });
    }
    return new Response("ok");
  },
};
