import asyncio
import random
from pyrogram.errors import FloodWait, UserAlreadyParticipant
from pyrogram import Client, filters, enums
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from config import API_ID, API_HASH, LOG_CHANNEL, PICS, NEW_REQ_MODE, ADMIN
from Script import text
from .database import tb
from .welcome import send_welcome, is_admin_chat

@Client.on_message(filters.command("start") & filters.private)
async def start_cmd(client, message):
    bot = await client.get_me()
    if await tb.get_user(message.from_user.id) is None:
        await tb.add_user(message.from_user.id, message.from_user.first_name)
        await client.send_message(
            LOG_CHANNEL,
            text.LOG.format(
                message.from_user.id,
                getattr(message.from_user, "dc_id", "N/A"),
                message.from_user.first_name or "N/A",
                f"@{message.from_user.username}" if message.from_user.username else "N/A",
                bot.username
            )
        )
    await message.reply_photo(
        photo=random.choice(PICS),
        caption=text.START.format(message.from_user.mention),
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton('⇆ 𝖠𝖽𝖽 𝖬𝖾 𝖳𝗈 𝖸𝗈𝗎𝗋 𝖦𝗋𝗈𝗎𝗉 ⇆', url=f"https://telegram.me/{bot.username}?startgroup=true&admin=invite_users", style=enums.ButtonStyle.PRIMARY)],
            [InlineKeyboardButton('ℹ️ 𝖠𝖻𝗈𝗎𝗍', callback_data='about'),
             InlineKeyboardButton('📚 𝖧𝖾𝗅𝗉', callback_data='help')],
            [InlineKeyboardButton('⇆ 𝖠𝖽𝖽 𝖬𝖾 𝖳𝗈 𝖸𝗈𝗎𝗋 𝖢𝗁𝖺𝗇𝗇𝖾𝗅 ⇆', url=f"https://telegram.me/{bot.username}?startchannel=true&admin=invite_users", style=enums.ButtonStyle.PRIMARY)]
            ])
        )

@Client.on_message(filters.command("help") & filters.private)
async def help_cmd(client, message):
    msg = await message.reply(text.GUIDE,
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🎬 𝖶𝖺𝗍𝖼𝗁 𝖳𝗎𝗍𝗈𝗋𝗂𝖺𝗅", url="https://youtu.be/_n3V0gFZMh8", style=enums.ButtonStyle.PRIMARY)]])
    )
    await asyncio.sleep(300)
    try:
        await msg.delete()
        await message.delete()
    except Exception:
        pass

@Client.on_message(filters.command('accept') & filters.private)
async def accept(client, message):
    show = await message.reply("**Please Wait.....**")
    user_data = await tb.get_session(message.from_user.id)
    if user_data is None:
        return await show.edit("**To accept join requests, please /login first.**")
    try:
        acc = Client("joinrequest", session_string=user_data, api_id=API_ID, api_hash=API_HASH)
        await acc.connect()
    except:
        return await show.edit("**Your login session has expired. Use /logout first, then /login again.**")
    await show.edit("**Forward a message from your Channel or Group (with forward tag).\n\nMake sure your logged-in account is an admin there with full rights.**")
    fwd_msg = await client.listen(message.chat.id)
    if fwd_msg.forward_from_chat and fwd_msg.forward_from_chat.type not in [enums.ChatType.PRIVATE, enums.ChatType.BOT]:
        chat_id = fwd_msg.forward_from_chat.id
        try:
            info = await acc.get_chat(chat_id)
        except:
            return await show.edit("**Error: Ensure your account is admin in this Channel/Group with required rights.**")
    else:
        return await message.reply("**Message not forwarded from a valid Channel/Group.**")
    await fwd_msg.delete()
    msg = await show.edit("**Accepting all join requests... Please wait.**")
    title = getattr(info, "title", None) or str(chat_id)
    with_link = message.from_user.id == ADMIN
    seen = set()
    approved = messaged = failed = 0

    async def progress(head):
        try:
            await msg.edit(f"**{head}**\n\n✅ Approved: `{approved:,}`\n📨 Messaged: `{messaged:,}`\n🔕 Could not message: `{approved - messaged:,}`\n❌ Failed: `{failed:,}`")
        except Exception:
            pass

    try:
        while True:
            batch = [req.user async for req in acc.get_chat_join_requests(chat_id) if req.user.id not in seen]
            if not batch:
                break
            for user in batch:
                seen.add(user.id)
                while True:
                    try:
                        await acc.approve_chat_join_request(chat_id, user.id)
                    except FloodWait as e:
                        await asyncio.sleep(e.value + 1)
                        continue
                    except UserAlreadyParticipant:
                        pass
                    except Exception as e:
                        failed += 1
                        print(f"Approve failed for {user.id}: {e}")
                        break
                    approved += 1
                    await tb.save_joiner(user.id, user.first_name, chat_id)
                    if await send_welcome(client, user.id, user.first_name, title, with_link):
                        messaged += 1
                    break
                if len(seen) % 50 == 0:
                    await progress("Working...")
                await asyncio.sleep(0.1)
        await progress("Finished.")
    except Exception as e:
        await progress(f"Stopped by an error: {e}")
    finally:
        await tb.record_approved_requests(approved, chat_id, title, getattr(info, "type", "unknown"))
        await acc.disconnect()

@Client.on_chat_join_request()
async def approve_new(client, m):
    await tb.record_approved_requests(
        0,
        m.chat.id,
        getattr(m.chat, "title", None) or str(m.chat.id),
        getattr(m.chat, "type", "unknown"),
    )
    if not NEW_REQ_MODE:
        return
    # Message first: Telegram lets a bot contact a non-starter only while the request is pending.
    with_link = await is_admin_chat(client, m.chat.id)
    await send_welcome(client, m.from_user.id, m.from_user.first_name, m.chat.title, with_link)
    try:
        await client.approve_chat_join_request(m.chat.id, m.from_user.id)
    except Exception as e:
        print(f"Approve failed: {e}")
        return
    await tb.save_joiner(m.from_user.id, m.from_user.first_name, m.chat.id)
    await tb.record_approved_requests(
        1,
        m.chat.id,
        getattr(m.chat, "title", None) or str(m.chat.id),
        getattr(m.chat, "type", "unknown"),
    )
