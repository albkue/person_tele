"""Button clicks and chat commands. The Cloudflare Worker in worker/ receives them."""
import logging
from html import escape

import httpx

log = logging.getLogger("digest")

ACTIONS = {"s": "saved", "a": "applied", "i": "ignored"}
TIERS = ("data", "software", "it", "exclude")
HELP = ("/digest  /jobs  /stats  /pause  /resume\n"
        "/addkeyword [data|software|it|exclude] word\n/removekeyword [data|software|it|exclude] word")


def apply_keyword_edits(jobs_cfg: dict, edits: list[tuple[str, str, bool]]) -> dict:
    """Layer /addkeyword and /removekeyword on top of config/jobs.yaml."""
    lists = {t["name"]: t for t in jobs_cfg["tiers"]} | {"exclude": jobs_cfg["exclude"]}
    for tier, word, added in edits:
        target = lists[tier]
        for lang in ("en", "km"):
            target[lang] = [w for w in target[lang] if w.casefold() != word.casefold()]
        if added:
            target["en"].append(word)  # Khmer words match the same way from either list
    return jobs_cfg


def handle_clicks(db, client: httpx.Client, env: dict) -> None:
    """Pull clicks the Worker is holding, save them, then tell it to delete them."""
    if not env["worker_url"]:
        return
    url, headers = env["worker_url"] + "/inbox", {"Authorization": f"Bearer {env['worker_secret']}"}
    try:
        r = client.get(url, headers=headers)
        r.raise_for_status()
        clicks = r.json()
        for c in clicks:
            code, _, item_id = c["data"].partition(":")
            if code in ACTIONS and item_id.isdigit():
                db.set_action(int(item_id), ACTIONS[code])
        if clicks:
            # ponytail: acked before the state branch is pushed; a failed push loses these clicks
            client.request("DELETE", url, headers=headers, json=[c["key"] for c in clicks]).raise_for_status()
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:  # never block the digest on clicks
        log.warning("could not read clicks from the Worker: %r", e)


def parse_command(text: str) -> tuple[str, str]:
    name, _, args = text.strip().partition(" ")
    return name.split("@")[0].lstrip("/").lower(), args.strip()


def keyword_command(db, name: str, args: str) -> str:
    first, _, rest = args.partition(" ")
    tier, word = (first.lower(), rest.strip()) if first.lower() in TIERS and rest else ("data", args)
    if not word:
        return HELP
    db.edit_keyword(tier, word, name == "addkeyword")
    verb = "Added to" if name == "addkeyword" else "Removed from"
    return f"{verb} {tier}: {escape(word)}"
