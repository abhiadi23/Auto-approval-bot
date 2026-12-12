import html
from pyrogram import Client, filters, enums
from pyrogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton
from config import ADMIN
from .database import tb

DEFAULT_TEXT = "Hi {name},\n\nYour request to join <b>{chat}</b> has been accepted."

async def send_welcome(client: Client, user_id: int, name: str, chat_title: str, with_link: bool) -> bool:
    """Returns False if Telegram does not let the bot message this user."""
    try:
        template = DEFAULT_TEXT
        link = None
        if with_link:
            template = await tb.get_setting("welcome_text") or DEFAULT_TEXT
            link = await tb.get_setting("channel_link")
        safe_name = f"<a href='tg://user?id={user_id}'>{html.escape(name or 'there')}</a>"
        text = template.replace("{name}", safe_name).replace("{chat}", html.escape(chat_title or ""))
        markup = InlineKeyboardMarkup([[InlineKeyboardButton("📢 Join Channel", url=link)]]) if link else None
        await client.send_message(user_id, text, reply_markup=markup, parse_mode=enums.ParseMode.HTML)
        return True
    except Exception as e:
        print(f"Welcome not sent to {user_id}: {type(e).__name__}")
        return False

async def is_admin_chat(client: Client, chat_id: int) -> bool:
    """True if the bot owner is an admin of this chat, so the owner's link is only sent there."""
    try:
        member = await client.get_chat_member(chat_id, ADMIN)
        return member.status in (enums.ChatMemberStatus.OWNER, enums.ChatMemberStatus.ADMINISTRATOR)
    except Exception:
        return False

@Client.on_message(filters.command("setlink") & filters.private & filters.user(ADMIN))
async def set_link(client: Client, message: Message):
    if len(message.command) != 2 or not message.command[1].startswith("https://"):
        return await message.reply("<b>Usage:</b> <code>/setlink https://t.me/yourchannel</code>")
    await tb.set_setting("channel_link", message.command[1])
    await message.reply("<b>Channel link saved.</b>")

@Client.on_message(filters.command("setwelcome") & filters.private & filters.user(ADMIN))
async def set_welcome(client: Client, message: Message):
    reply = message.reply_to_message
    if not reply or not reply.text:
        return await message.reply("<b>Reply to a text message with /setwelcome.</b>\nYou can use {name} and {chat}.")
    await tb.set_setting("welcome_text", reply.text.html)
    await message.reply("<b>Welcome message saved.</b>")
