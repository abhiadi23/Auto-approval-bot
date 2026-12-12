from pyrogram import Client, filters, enums
from pyrogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton
from pyrogram.errors import FloodWait, UserIsBlocked, InputUserDeactivated
import asyncio
import re
from config import ADMIN
from .database import tb
from datetime import datetime, timedelta

def parse_button_markup(text: str):
    lines = text.split("\n")
    buttons = []
    final_text_lines = []
    for line in lines:
        row = []
        parts = line.split("||")
        is_button_line = True
        for part in parts:
            match = re.fullmatch(r"\[(.+?)\]\((https?://[^\s]+)\)", part.strip())
            if match:
                row.append(InlineKeyboardButton(match[1], url=match[2]))
            else:
                is_button_line = False
                break
        if is_button_line and row:
            buttons.append(row)
        else:
            final_text_lines.append(line)
    return InlineKeyboardMarkup(buttons) if buttons else None, "\n".join(final_text_lines).strip()

def parse_duration(value: str):
    match = re.fullmatch(r"(\d+)([mhd])", value.lower())
    if not match:
        return None
    seconds = int(match[1]) * {"m": 60, "h": 3600, "d": 86400}[match[2]]
    # Telegram only allows deleting private-chat messages for 48 hours.
    return seconds if 0 < seconds < 48 * 3600 else None

async def delete_worker(client: Client):
    """Deletes expired broadcasts. The schedule is in MongoDB, so it survives restarts."""
    while True:
        try:
            for doc in await tb.get_due_messages(datetime.utcnow()):
                try:
                    await client.delete_messages(doc["chat_id"], doc["message_id"])
                except FloodWait as e:
                    await asyncio.sleep(e.value + 1)
                    continue
                except Exception as e:
                    print(f"Auto-delete failed: {e}")
                await tb.remove_scheduled(doc["_id"])
                await asyncio.sleep(0.05)
        except Exception as e:
            print(f"Delete worker error: {e}")
        await asyncio.sleep(20)

@Client.on_message(filters.command("broadcast") & filters.private & filters.user(ADMIN))
async def broadcasting_func(client: Client, message: Message):
    source = message.reply_to_message
    if not source:
        return await message.reply("<b>Reply to a message with /broadcast or /broadcast 1h</b>")
    lifetime = None
    if len(message.command) > 1:
        lifetime = parse_duration(message.command[1])
        if lifetime is None:
            return await message.reply("<b>Use a time like 30m, 12h or 1d (under 48h).</b>")

    raw = source.caption or source.text
    reply_markup, cleaned = parse_button_markup(raw.html if raw else "")

    async def send(user_id):
        if not reply_markup:
            return await source.copy(user_id)
        if source.text:
            return await client.send_message(user_id, cleaned, reply_markup=reply_markup, parse_mode=enums.ParseMode.HTML)
        return await source.copy(user_id, caption=cleaned, reply_markup=reply_markup, parse_mode=enums.ParseMode.HTML)

    msg = await message.reply_text("📢 Starting broadcast...")
    users = await tb.get_all_users()
    total = len(users)
    sent_count = removed = unreachable = 0

    def report(head):
        return (
            f"<b>{head}</b>\n\n"
            f"👥 Total: <code>{total}</code>\n"
            f"✅ Sent: <code>{sent_count}</code>\n"
            f"🗑 Removed (blocked/deleted): <code>{removed}</code>\n"
            f"🔕 Not reachable: <code>{unreachable}</code>"
        )

    for i, user in enumerate(users, start=1):
        user_id = user.get("user_id")
        if user_id:
            user_id = int(user_id)
            while True:
                try:
                    sent = await send(user_id)
                    sent_count += 1
                    if lifetime:
                        await tb.schedule_delete(user_id, sent.id, datetime.utcnow() + timedelta(seconds=lifetime))
                except FloodWait as e:
                    await asyncio.sleep(e.value + 1)
                    continue
                except (UserIsBlocked, InputUserDeactivated):
                    if await tb.delete_user(user_id):
                        removed += 1
                except Exception as e:
                    unreachable += 1
                    print(f"Broadcast skipped {user_id}: {type(e).__name__}")
                break
        if i % 20 == 0:
            try:
                await msg.edit(report(f"Broadcasting... {i}/{total}"))
            except Exception:
                pass
        await asyncio.sleep(0.05)

    await msg.edit(
        report("🎯 Broadcast Completed"),
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🎭 𝖢𝗅𝗈𝗌𝖾", callback_data="close", style=enums.ButtonStyle.DANGER)]]),
    )
