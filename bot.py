import os
import sqlite3
from contextlib import closing

from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, ContextTypes, filters

TOKEN = os.environ["9186387855:AAGicvIb3hkI4jYOsjv3kYqlRdm5O39AnLY"]
DB_PATH = os.environ.get("DB_PATH", "bot.db")
AUTHOR = "@wida19"


def init_db():
    with closing(sqlite3.connect(DB_PATH)) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS forwarded (
                owner_msg_id INTEGER,
                owner_chat_id INTEGER,
                sender_id INTEGER,
                PRIMARY KEY (owner_msg_id, owner_chat_id)
            )
        """)
        conn.commit()


def save_forward(owner_msg_id, owner_chat_id, sender_id):
    with closing(sqlite3.connect(DB_PATH)) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO forwarded VALUES (?, ?, ?)",
            (owner_msg_id, owner_chat_id, sender_id),
        )
        conn.commit()


def find_sender(owner_msg_id, owner_chat_id):
    with closing(sqlite3.connect(DB_PATH)) as conn:
        row = conn.execute(
            "SELECT sender_id FROM forwarded WHERE owner_msg_id = ? AND owner_chat_id = ?",
            (owner_msg_id, owner_chat_id),
        ).fetchone()
    return row[0] if row else None


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    # Пользователь перешёл по чужой ссылке: /start <id_получателя>
    if context.args:
        try:
            target_id = int(context.args[0])
        except ValueError:
            await update.message.reply_text("Некорректная ссылка.")
            return
        if target_id == user.id:
            await update.message.reply_text("Нельзя отправить анонимное сообщение самому себе.")
            return
        context.user_data["target"] = target_id
        await update.message.reply_text(
            "Напишите анонимное сообщение. Получатель не узнает, кто его отправил.\n"
            "Можно отправить текст, фото, голосовое или стикер."
        )
        return

    # Обычный /start: показываем владельцу его личную ссылку
    link = f"https://t.me/{context.bot.username}?start={user.id}"
    await update.message.reply_text(
        "Привет! Это бот для анонимных сообщений.\n\n"
        f"Ваша ссылка для получения анонимных сообщений:\n{link}\n\n"
        "Поделитесь ею с друзьями. Когда придёт сообщение, вы сможете ответить на него, "
        "и отправитель получит ответ, не зная вашего имени.\n\n"
        f"Автор: {AUTHOR}"
    )


async def reply_from_owner(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """Если получатель отвечает на анонимное сообщение, пересылаем ответ отправителю."""
    reply_to = update.message.reply_to_message
    sender_id = find_sender(reply_to.message_id, update.effective_chat.id)
    if sender_id is None:
        return False

    await context.bot.send_message(chat_id=sender_id, text="💬 Вам ответили на анонимное сообщение:")
    await context.bot.copy_message(
        chat_id=sender_id,
        from_chat_id=update.effective_chat.id,
        message_id=update.message.message_id,
    )
    await update.message.reply_text("Ответ отправлен.")
    return True


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message

    # Ответ получателя на анонимное сообщение
    if msg.reply_to_message and await reply_from_owner(update, context):
        return

    target_id = context.user_data.get("target")
    if target_id is None:
        await msg.reply_text(
            "Чтобы отправить анонимное сообщение, перейдите по ссылке получателя.\n"
            "Чтобы получить свою ссылку, отправьте /start."
        )
        return

    # Отправляем получателю без указания отправителя
    await context.bot.send_message(chat_id=target_id, text="📩 Новое анонимное сообщение:")
    sent = await context.bot.copy_message(
        chat_id=target_id,
        from_chat_id=update.effective_chat.id,
        message_id=msg.message_id,
    )
    # Запоминаем отправителя, чтобы получатель мог ответить
    save_forward(sent.message_id, target_id, update.effective_user.id)

    await msg.reply_text("Сообщение отправлено анонимно ✅")


def main():
    init_db()
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND, handle_message))
    print("Бот запущен...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
