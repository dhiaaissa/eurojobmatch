"""Telegram bot for the autopilot: morning notifications + Send / Skip / Applied buttons.

Uses long polling (getUpdates), so it works on a server without a public webhook URL.
Only TELEGRAM_CHAT_ID may control the bot; any other chat just gets its own chat id back (for setup).
"""
import html
import logging
import threading
import time

import httpx
from sqlalchemy import select

from ..config import get_settings
from ..db import SessionLocal
from ..models import AutoApplication, User
from .autopilot import AutopilotError, mark_applied, run_autopilot, send_application, skip

log = logging.getLogger(__name__)
API = "https://api.telegram.org/bot{token}/{method}"
STATUS_ICON = {"sent": "âœ… Sent", "applied": "âœ… Applied", "skipped": "â­ Skipped", "failed": "âš ï¸ Failed", "sending": "ðŸ“¤ Sendingâ€¦"}


def configured() -> bool:
    s = get_settings()
    return bool(s.telegram_bot_token and s.telegram_chat_id)


def call(method: str, **params) -> dict:
    s = get_settings()
    r = httpx.post(API.format(token=s.telegram_bot_token, method=method), json=params, timeout=60)
    data = r.json()
    if not data.get("ok"):
        log.warning("Telegram %s failed: %s", method, data.get("description"))
    return data


def send_text(text: str, **extra) -> dict:
    return call("sendMessage", chat_id=get_settings().telegram_chat_id, text=text, parse_mode="HTML",
                disable_web_page_preview=True, **extra)


# ---------- rendering ----------

def render(app: AutoApplication) -> str:
    j = app.job
    where = ", ".join(x for x in [j.city, (j.country or "").upper()] if x) or "â€”"
    lines = [
        f"<b>{html.escape(j.title)}</b>",
        f"ðŸ¢ {html.escape(j.company)} Â· ðŸ“ {html.escape(where)}{' Â· ðŸŒ remote' if j.remote else ''}",
        f"ðŸŽ¯ <b>{app.score}%</b> match",
        *[f"â€¢ {html.escape(r)}" for r in (app.reasons or [])[:3]],
        "",
        f"ðŸ“§ Apply by email to <code>{html.escape(app.apply_email)}</code> â€” letter ready ({(app.language or '?').upper()})"
        if app.method == "email" else f"ðŸ”— Apply on the website â€” letter ready to paste ({(app.language or '?').upper()})",
    ]
    if app.status != "ready":
        lines.append(f"\n<b>{STATUS_ICON.get(app.status, app.status)}</b>")
        if app.error:
            lines.append(html.escape(app.error[:300]))
    return "\n".join(lines)


def keyboard(app: AutoApplication) -> dict:
    if app.status in ("sent", "applied", "skipped", "sending"):
        return {"inline_keyboard": []}
    row1 = [{"text": "ðŸ“ Letter", "callback_data": f"ap:letter:{app.id}"}]
    if app.method == "email":
        row1.insert(0, {"text": "ðŸ“¤ Send application", "callback_data": f"ap:send:{app.id}"})
    else:
        row1.insert(0, {"text": "ðŸ”— Open job", "url": app.job.apply_url})
    row2 = [{"text": "â­ Skip", "callback_data": f"ap:skip:{app.id}"}]
    if app.method == "website":
        row2.insert(0, {"text": "âœ… I applied", "callback_data": f"ap:applied:{app.id}"})
    return {"inline_keyboard": [row1, row2]}


def notify_ready(apps: list[AutoApplication]) -> None:
    if not configured():
        return
    db = SessionLocal()
    try:
        apps = [db.merge(a) for a in apps]
        if not apps:
            send_text("ðŸŒ… Autopilot ran â€” no new jobs above your match threshold today.")
            return
        emails = sum(a.method == "email" for a in apps)
        send_text(f"ðŸŒ… <b>{len(apps)} applications ready</b> ({emails} by email, {len(apps) - emails} via website).")
        for app in apps:
            res = send_text(render(app), reply_markup=keyboard(app))
            if res.get("ok"):
                app.telegram_message_id = res["result"]["message_id"]
        db.commit()
    finally:
        db.close()


# ---------- handling updates ----------

def _owner(db) -> User | None:
    s = get_settings()
    if s.owner_email:
        return db.scalar(select(User).where(User.email == s.owner_email.lower()))
    return db.scalar(select(User).order_by(User.id))


def refresh_message(app: AutoApplication) -> None:
    if app.telegram_message_id:
        call("editMessageText", chat_id=get_settings().telegram_chat_id, message_id=app.telegram_message_id,
             text=render(app), parse_mode="HTML", disable_web_page_preview=True, reply_markup=keyboard(app))


def _run_now(user_id: int) -> None:
    db = SessionLocal()
    try:
        notify_ready(run_autopilot(db, [user_id]))
    except Exception:  # noqa: BLE001
        log.exception("Autopilot run from Telegram failed")
        send_text("âš ï¸ Autopilot run failed â€” check the server logs.")
    finally:
        db.close()


def handle_update(update: dict) -> None:
    s = get_settings()
    msg = update.get("message")
    cb = update.get("callback_query")
    chat_id = str((msg or (cb or {}).get("message") or {}).get("chat", {}).get("id", ""))
    if not chat_id:
        return
    if chat_id != s.telegram_chat_id:
        call("sendMessage", chat_id=chat_id, text=f"Your chat id is {chat_id}. Put it in TELEGRAM_CHAT_ID to link this bot.")
        return

    db = SessionLocal()
    try:
        owner = _owner(db)
        if msg:
            text = (msg.get("text") or "").strip().lower()
            if text.startswith("/run"):
                send_text("â³ Running the autopilot nowâ€¦ this can take a few minutes.")
                threading.Thread(target=_run_now, args=(owner.id,), daemon=True).start()
            elif text.startswith("/today"):
                ready = db.scalars(select(AutoApplication).where(
                    AutoApplication.user_id == owner.id, AutoApplication.status.in_(("ready", "failed")))
                    .order_by(AutoApplication.score.desc()).limit(15)).all()
                if not ready:
                    send_text("Nothing waiting. ðŸŽ‰")
                for app in ready:
                    res = send_text(render(app), reply_markup=keyboard(app))
                    if res.get("ok"):
                        app.telegram_message_id = res["result"]["message_id"]
                db.commit()
            else:
                send_text("ðŸ‘‹ EuroJobMatch autopilot\n/today â€” applications waiting for you\n/run â€” find & prepare new ones now")
            return

        _, action, app_id = (cb.get("data") or "x:x:0").split(":")
        app = db.get(AutoApplication, int(app_id))
        if not app or app.user_id != owner.id:
            call("answerCallbackQuery", callback_query_id=cb["id"], text="Not found")
            return
        note = ""
        if action == "letter":
            send_text(f"<b>{html.escape(app.subject)}</b>\n\n{html.escape(app.body)}")
        elif action == "send":
            try:
                send_application(db, app)
                note = "Sent âœ…"
            except AutopilotError as e:
                note = str(e)
            db.refresh(app)
        elif action == "applied":
            mark_applied(db, app)
            note = "Marked as applied"
        elif action == "skip":
            skip(db, app)
            note = "Skipped"
        call("answerCallbackQuery", callback_query_id=cb["id"], text=note[:190])
        if action != "letter":
            refresh_message(app)
    finally:
        db.close()


def poll_forever(stop: threading.Event) -> None:
    offset = 0
    s = get_settings()
    log.info("Telegram bot polling started")
    while not stop.is_set():
        try:
            r = httpx.get(API.format(token=s.telegram_bot_token, method="getUpdates"),
                          params={"timeout": 50, "offset": offset}, timeout=65)
            for update in r.json().get("result", []):
                offset = update["update_id"] + 1
                try:
                    handle_update(update)
                except Exception:  # noqa: BLE001
                    log.exception("Telegram update failed")
        except httpx.HTTPError:
            time.sleep(5)


def start_bot() -> threading.Event | None:
    if not get_settings().telegram_bot_token:
        return None
    stop = threading.Event()
    threading.Thread(target=poll_forever, args=(stop,), daemon=True, name="telegram-bot").start()
    return stop
