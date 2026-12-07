"""Build (or update) the Escenai Discord server from discord_content.py with the official bot API.

  python3 community/discord_setup.py --guild <server id> [--dry-run]

Token: DISCORD_BOT_TOKEN in community/.env (gitignored). Idempotent: matches roles/channels by
name, edits the bot's own posts instead of reposting (ids in community/.discord_state.json).
Never deletes anything. Standard library only.
"""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import discord_content as C  # noqa: E402

API = "https://discord.com/api/v10"
ROOT = HERE.parent
STATE = HERE / ".discord_state.json"

P = {  # permission bits
    "view": 1 << 10, "send": 1 << 11, "react": 1 << 6, "embed": 1 << 14, "attach": 1 << 15, "history": 1 << 16,
    "threads_pub": 1 << 35, "send_threads": 1 << 38, "connect": 1 << 20, "speak": 1 << 21,
    "manage_msgs": 1 << 13, "manage_threads": 1 << 34, "moderate": 1 << 40, "kick": 1 << 1, "ban": 1 << 2,
    "admin": 1 << 3, "mention_all": 1 << 17,
}
TYPES = {"text": 0, "voice": 2, "category": 4, "announce": 5, "stage": 13, "forum": 15}
MOD_PERMS = P["manage_msgs"] | P["manage_threads"] | P["moderate"] | P["kick"]


class Discord:
    def __init__(self, token: str, dry: bool) -> None:
        self.token, self.dry = token, dry

    def call(self, method: str, path: str, body: Any = None, files: list[Path] | None = None) -> Any:
        if self.dry and method != "GET":
            print(f"DRY {method} {path} {json.dumps(body, ensure_ascii=False)[:160] if body else ''}")
            return {"id": f"dry-{uuid.uuid4().hex[:6]}"}
        headers = {"Authorization": f"Bot {self.token}", "User-Agent": "EscenaiSetup (github.com, 1.0)"}
        data: bytes | None = None
        if files:
            boundary = uuid.uuid4().hex
            parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="payload_json"\r\n'
                     f"Content-Type: application/json\r\n\r\n{json.dumps(body)}\r\n".encode()]
            for i, f in enumerate(files):
                ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
                parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="files[{i}]"; '
                             f'filename="{f.name}"\r\nContent-Type: {ctype}\r\n\r\n'.encode() + f.read_bytes() + b"\r\n")
            parts.append(f"--{boundary}--\r\n".encode())
            data = b"".join(parts)
            headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
        elif body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        for _ in range(6):
            req = urllib.request.Request(API + path, data=data, method=method, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    raw = r.read()
                    return json.loads(raw) if raw else None
            except urllib.error.HTTPError as e:
                detail = e.read().decode(errors="replace")
                if e.code == 429:
                    time.sleep(float(json.loads(detail).get("retry_after", 1)) + 0.2)
                    continue
                raise SystemExit(f"{method} {path} → {e.code}: {detail[:600]}") from None
        raise SystemExit(f"{method} {path}: rate-limited too long")


def load_token() -> str:
    env = HERE / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("DISCORD_BOT_TOKEN="):
                return line.split("=", 1)[1].strip().strip('"')
    raise SystemExit("Falta DISCORD_BOT_TOKEN en community/.env")


def roles(d: Discord, g: str) -> dict[str, str]:
    existing = {r["name"]: r["id"] for r in d.call("GET", f"/guilds/{g}/roles")}
    out: dict[str, str] = {"everyone": g}
    for r in C.ROLES:
        perms = {"admin": P["admin"], "mod": MOD_PERMS}.get(r.get("perms", ""), 0)
        body = {"name": r["name"], "color": r["color"], "hoist": r.get("hoist", False), "mentionable": False,
                "permissions": str(perms)}
        if r["name"] in existing:
            out[r["key"]] = existing[r["name"]]
            d.call("PATCH", f"/guilds/{g}/roles/{existing[r['name']]}", body)
        else:
            out[r["key"]] = d.call("POST", f"/guilds/{g}/roles", body)["id"]
    return out


def overwrites(ch: dict[str, Any], staff: bool, rid: dict[str, str], g: str) -> list[dict[str, Any]]:
    mod = rid.get("mod", "")
    if staff:
        return [{"id": g, "type": 0, "allow": "0", "deny": str(P["view"])},
                {"id": mod, "type": 0, "allow": str(P["view"] | P["send"] | P["history"]), "deny": "0"}]
    if ch.get("ro"):
        deny = P["send"] | P["threads_pub"] | P["send_threads"]
        return [{"id": g, "type": 0, "allow": str(P["view"] | P["react"] | P["history"]), "deny": str(deny)},
                {"id": mod, "type": 0, "allow": str(P["send"]), "deny": "0"}]
    return [{"id": g, "type": 0, "allow": str(P["view"] | P["attach"] | P["embed"]), "deny": str(P["mention_all"])}]


def channels(d: Discord, g: str, rid: dict[str, str], community: bool) -> dict[str, str]:
    existing = d.call("GET", f"/guilds/{g}/channels")
    by_name = {(c["name"], c["type"]): c for c in existing}
    plain = {c["name"]: c for c in existing}  # Discord's defaults: "general", "General"
    ids: dict[str, str] = {}
    for pos, cat in enumerate(C.CATEGORIES):
        key = (cat["name"], TYPES["category"])
        cat_id = by_name[key]["id"] if key in by_name else d.call(
            "POST", f"/guilds/{g}/channels", {"name": cat["name"], "type": TYPES["category"], "position": pos})["id"]
        d.call("PATCH", f"/channels/{cat_id}", {"position": pos})
        for cpos, ch in enumerate(cat["channels"]):
            ctype = ch["type"]
            if not community and ctype in ("stage", "forum"):
                continue  # need Community: created on the second pass
            if not community and ctype == "announce":
                ctype = "text"  # converted to announcement on the second pass
            body: dict[str, Any] = {"name": ch["name"], "type": TYPES[ctype], "parent_id": cat_id, "position": cpos,
                                    "permission_overwrites": overwrites(ch, cat.get("staff", False), rid, g)}
            if ch.get("topic") and ctype != "voice":
                body["topic"] = ch["topic"]
            if ctype == "forum":
                body["available_tags"] = [{"name": n, "emoji_name": e} for n, e in ch.get("tags", [])]
                body["default_reaction_emoji"] = {"emoji_name": "🔥"}
            found = (by_name.get((ch["name"], TYPES[ctype]))
                     or by_name.get((ch["name"], TYPES["text"]))
                     or by_name.get((ch["name"], TYPES["announce"]))
                     or (plain.get("general") if ch["key"] == "general" else None)
                     or (plain.get("General") if ch["key"] == "sala" else None))
            if found:
                if found["type"] != TYPES[ctype] and ctype in ("announce",) and found["type"] == 0:
                    body["type"] = TYPES["announce"]  # text → announcement can be converted in place
                elif found["type"] == TYPES["announce"] and ctype == "text":
                    body.pop("type", None)  # already upgraded on an earlier run
                elif found["type"] != TYPES[ctype]:
                    body.pop("type", None)
                    if ctype == "forum" or ctype == "stage":  # can't convert: create the real one
                        found = None
                if found:
                    if ctype != "forum":
                        body.pop("available_tags", None); body.pop("default_reaction_emoji", None)
                    ids[ch["key"]] = d.call("PATCH", f"/channels/{found['id']}", body)["id"]
                    continue
            ids[ch["key"]] = d.call("POST", f"/guilds/{g}/channels", body)["id"]
    if community:  # Discord's empty starter categories
        for c in d.call("GET", f"/guilds/{g}/channels"):
            if c["type"] == TYPES["category"] and c["name"] in ("Text Channels", "Voice Channels", "Canales de texto",
                                                                  "Canales de voz"):
                if not any(x.get("parent_id") == c["id"] for x in d.call("GET", f"/guilds/{g}/channels")):
                    d.call("DELETE", f"/channels/{c['id']}")
    return ids


def enable_community(d: Discord, g: str, ids: dict[str, str]) -> bool:
    guild = d.call("GET", f"/guilds/{g}")
    if "COMMUNITY" in guild.get("features", []):
        d.call("PATCH", f"/guilds/{g}", {"rules_channel_id": ids["reglas"], "public_updates_channel_id": ids["modlog"],
                                         "preferred_locale": "es-ES"})
        return True
    feats = sorted(set(guild.get("features", [])) | {"COMMUNITY"})
    d.call("PATCH", f"/guilds/{g}", {
        "features": feats, "verification_level": 1, "explicit_content_filter": 2,
        "default_message_notifications": 1, "rules_channel_id": ids["reglas"],
        "public_updates_channel_id": ids["modlog"], "preferred_locale": "es-ES",
        "description": "Tu guion → video animado, con tu voz. Comunidad de Escenai (gratis, open source).",
    })
    return True


def server_look(d: Discord, g: str, ids: dict[str, str]) -> None:
    icon = base64.b64encode((ROOT / "brand/escenai-icon-512.png").read_bytes()).decode()
    d.call("PATCH", f"/guilds/{g}", {"name": "Escenai", "icon": f"data:image/png;base64,{icon}",
                                     "system_channel_id": ids["general"], "system_channel_flags": 0,
                                     "afk_channel_id": None})
    d.call("PATCH", "/users/@me", {"username": "Escenai", "avatar": f"data:image/png;base64,{icon}"})


def welcome_and_onboarding(d: Discord, g: str, ids: dict[str, str], rid: dict[str, str]) -> None:
    ws = C.WELCOME_SCREEN
    d.call("PATCH", f"/guilds/{g}/welcome-screen", {
        "enabled": True, "description": ws["description"],
        "welcome_channels": [{"channel_id": ids[k], "description": desc, "emoji_name": e} for k, desc, e in ws["channels"]],
    })
    base = (int(time.time() * 1000) - 1420070400000) << 22
    prompts = []
    for i, p in enumerate(C.ONBOARDING_PROMPTS):
        opts = [{"id": str(base + i * 10 + j + 1), "title": t, "description": desc, "emoji": {"name": e},
                 "role_ids": [rid[r]] if r else [], "channel_ids": [] if r else [ids["anuncios"]]} for j, (t, desc, e, r) in enumerate(p["options"])]
        prompts.append({"id": str(base + i * 10), "type": 0, "title": p["title"], "single_select": p["single"],
                        "required": False, "in_onboarding": True, "options": opts})
    d.call("PUT", f"/guilds/{g}/onboarding", {
        "prompts": prompts, "default_channel_ids": [ids[k] for k in C.DEFAULT_CHANNELS], "enabled": True, "mode": 0,
    })


def automod(d: Discord, g: str, ids: dict[str, str]) -> None:
    have = {r["name"]: r["id"] for r in d.call("GET", f"/guilds/{g}/auto-moderation/rules")}
    for rule in C.AUTOMOD:
        actions: list[dict[str, Any]] = [{"type": 1, "metadata": {"custom_message": rule["message"]} if rule["message"] else {}},
                                         {"type": 2, "metadata": {"channel_id": ids["modlog"]}}]
        body = {"name": rule["name"], "event_type": 1, "trigger_type": rule["trigger_type"],
                "trigger_metadata": rule["trigger_metadata"], "actions": actions, "enabled": True,
                "exempt_roles": [], "exempt_channels": [ids["modlog"], ids["staff"]]}
        if rule["name"] in have:
            body.pop("trigger_type")
            d.call("PATCH", f"/guilds/{g}/auto-moderation/rules/{have[rule['name']]}", body)
        else:
            d.call("POST", f"/guilds/{g}/auto-moderation/rules", body)


def publish(d: Discord, ids: dict[str, str], state: dict[str, Any]) -> None:
    mentions = {k: f"<#{v}>" for k, v in ids.items()}
    for key, msgs in C.posts(mentions).items():
        sent: list[str] = state.setdefault("posts", {}).get(key, [])
        new_ids: list[str] = []
        for i, m in enumerate(msgs):
            body = {"content": m.get("content", ""), "embeds": m.get("embeds", []), "allowed_mentions": {"parse": []}}
            files = [ROOT / m["file"]] if m.get("file") else None
            if i < len(sent) and not files:
                d.call("PATCH", f"/channels/{ids[key]}/messages/{sent[i]}", body)
                new_ids.append(sent[i])
            elif i < len(sent):
                new_ids.append(sent[i])  # image post: keep as is
            else:
                msg = d.call("POST", f"/channels/{ids[key]}/messages", body, files)
                new_ids.append(msg["id"])
                if key in ("instalacion", "reglas", "faq") and i == 0:
                    d.call("PUT", f"/channels/{ids[key]}/pins/{msg['id']}")
        state["posts"][key] = new_ids


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--guild", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--skip-posts", action="store_true")
    a = ap.parse_args()
    d = Discord(load_token() if not a.dry_run else "dry", a.dry_run)
    g = a.guild
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    step = lambda s: print(f"· {s}", flush=True)  # noqa: E731
    step("roles"); rid = roles(d, g)
    step("channels (pass 1)"); ids = channels(d, g, rid, community=False)
    step("community"); enable_community(d, g, ids)
    step("channels (forums, announcements, stage)"); ids = channels(d, g, rid, community=True)
    step("icon + bot profile"); server_look(d, g, ids)
    step("automod"); automod(d, g, ids)
    step("welcome screen + onboarding"); welcome_and_onboarding(d, g, ids, rid)
    if not a.skip_posts:
        step("posts"); publish(d, ids, state)
    state["channels"], state["roles"] = ids, rid
    if not a.dry_run:
        STATE.write_text(json.dumps(state, indent=1))
    print(json.dumps({"ok": True, "channels": len(ids), "roles": len(rid) - 1}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
