import os
import json
import asyncio
import subprocess
import sys
from pathlib import Path

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

# =========================================================
# SETTINGS
# =========================================================

HOSTING_BOT_TOKEN = os.getenv("HOSTING_BOT_TOKEN", "")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))

BASE_DIR = Path("hosting_data")
FILES_DIR = BASE_DIR / "files"
LOGS_DIR = BASE_DIR / "logs"
CONFIG_FILE = BASE_DIR / "config.json"

FILES_DIR.mkdir(parents=True, exist_ok=True)
LOGS_DIR.mkdir(parents=True, exist_ok=True)

# token index -> subprocess information
processes = {}

# =========================================================
# CONFIG
# =========================================================

def default_config():
    return {
        "admin_id": ADMIN_ID,
        "file": None,
        "tokens": [],
        "autostart": True
    }


def load_config():
    if not CONFIG_FILE.exists():
        data = default_config()
        save_config(data)
        return data

    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        data = default_config()
        save_config(data)
        return data


def save_config(data):
    temp = CONFIG_FILE.with_suffix(".tmp")

    with open(temp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

    temp.replace(CONFIG_FILE)


# =========================================================
# ADMIN CHECK
# =========================================================

def is_admin(update: Update):
    user = update.effective_user

    if not user:
        return False

    config = load_config()

    return user.id == int(config.get("admin_id", ADMIN_ID))


async def unauthorized(update: Update):
    if update.effective_message:
        await update.effective_message.reply_text(
            "❌ Unauthorized."
        )


# =========================================================
# MENU
# =========================================================

def menu_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "📤 Upload File",
                callback_data="upload"
            ),
            InlineKeyboardButton(
                "📁 File",
                callback_data="file"
            )
        ],
        [
            InlineKeyboardButton(
                "🤖 Add Tokens",
                callback_data="addtokens"
            ),
            InlineKeyboardButton(
                "📋 Tokens",
                callback_data="tokens"
            )
        ],
        [
            InlineKeyboardButton(
                "▶️ Start All",
                callback_data="start"
            ),
            InlineKeyboardButton(
                "⏹️ Stop All",
                callback_data="stop"
            )
        ],
        [
            InlineKeyboardButton(
                "🔄 Restart All",
                callback_data="restart"
            ),
            InlineKeyboardButton(
                "📊 Status",
                callback_data="status"
            )
        ],
        [
            InlineKeyboardButton(
                "📜 Logs",
                callback_data="logs"
            ),
            InlineKeyboardButton(
                "👑 Admin",
                callback_data="admin"
            )
        ]
    ])


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):

    if not is_admin(update):
        await unauthorized(update)
        return

    await update.message.reply_text(
        "🔥 Telegram Hosting Panel\n\n"
        "File upload karo → tokens add karo → Start All.",
        reply_markup=menu_keyboard()
    )


# =========================================================
# FILE UPLOAD
# =========================================================

async def upload_command(update: Update, context: ContextTypes.DEFAULT_TYPE):

    if not is_admin(update):
        await unauthorized(update)
        return

    context.user_data["waiting_file"] = True

    await update.message.reply_text(
        "📤 Ab apni `.py` file send karo."
    )


async def receive_file(update: Update, context: ContextTypes.DEFAULT_TYPE):

    if not is_admin(update):
        return

    if not context.user_data.get("waiting_file"):
        return

    document = update.message.document

    if not document:
        return

    filename = document.file_name or ""

    if not filename.lower().endswith(".py"):
        await update.message.reply_text(
            "❌ Sirf `.py` file allowed hai."
        )
        return

    # Basic filename protection
    filename = Path(filename).name

    tg_file = await context.bot.get_file(
        document.file_id
    )

    destination = FILES_DIR / filename

    await tg_file.download_to_drive(
        custom_path=str(destination)
    )

    config = load_config()
    config["file"] = filename
    save_config(config)

    context.user_data["waiting_file"] = False

    await update.message.reply_text(
        f"✅ File uploaded successfully.\n\n"
        f"📁 {filename}"
    )


# =========================================================
# FILE INFO
# =========================================================

async def file_command(update: Update, context: ContextTypes.DEFAULT_TYPE):

    if not is_admin(update):
        await unauthorized(update)
        return

    config = load_config()
    filename = config.get("file")

    if not filename:
        await update.message.reply_text(
            "📁 No file uploaded."
        )
        return

    path = FILES_DIR / filename

    if not path.exists():
        await update.message.reply_text(
            "❌ Configured file does not exist."
        )
        return

    size_mb = path.stat().st_size / (1024 * 1024)

    await update.message.reply_text(
        f"📁 Current file:\n\n"
        f"Name: {filename}\n"
        f"Size: {size_mb:.2f} MB"
    )


# =========================================================
# REMOVE FILE
# =========================================================

async def remove_file(update: Update, context: ContextTypes.DEFAULT_TYPE):

    if not is_admin(update):
        await unauthorized(update)
        return

    if processes:
        await update.message.reply_text(
            "⚠️ Pehle /stopall karo."
        )
        return

    config = load_config()
    filename = config.get("file")

    if not filename:
        await update.message.reply_text(
            "❌ No file configured."
        )
        return

    path = FILES_DIR / filename

    if path.exists():
        path.unlink()

    config["file"] = None
    save_config(config)

    await update.message.reply_text(
        "🗑️ File removed."
    )


# =========================================================
# ADD TOKENS
# =========================================================

async def addtoken_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if not is_admin(update):
        await unauthorized(update)
        return

    context.user_data["waiting_tokens"] = True

    await update.message.reply_text(
        "🤖 Bot tokens bhejo.\n\n"
        "Har token new line mein:\n\n"
        "TOKEN_1\n"
        "TOKEN_2\n"
        "TOKEN_3\n\n"
        "5, 10, 15, 20 ya jitne authorized bots "
        "chalaane hain utne add kar sakte ho."
    )


async def receive_tokens(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if not is_admin(update):
        return

    if not context.user_data.get("waiting_tokens"):
        return

    text = update.message.text

    if not text:
        return

    new_tokens = [
        line.strip()
        for line in text.splitlines()
        if line.strip()
    ]

    config = load_config()
    tokens = config.get("tokens", [])

    added = 0

    for token in new_tokens:

        if token not in tokens:
            tokens.append(token)
            added += 1

    config["tokens"] = tokens
    save_config(config)

    context.user_data["waiting_tokens"] = False

    await update.message.reply_text(
        f"✅ Added: {added}\n"
        f"🤖 Total tokens: {len(tokens)}"
    )


# =========================================================
# TOKEN LIST
# =========================================================

async def tokens_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if not is_admin(update):
        await unauthorized(update)
        return

    config = load_config()
    tokens = config.get("tokens", [])

    if not tokens:
        await update.message.reply_text(
            "🤖 No tokens saved."
        )
        return

    result = []

    for i, token in enumerate(tokens, 1):

        if len(token) > 13:
            masked = (
                token[:7]
                + "..."
                + token[-5:]
            )
        else:
            masked = "***"

        result.append(
            f"{i}. {masked}"
        )

    await update.message.reply_text(
        "🤖 Saved Tokens\n\n"
        + "\n".join(result)
    )


# =========================================================
# REMOVE TOKEN
# =========================================================

async def removetoken_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if not is_admin(update):
        await unauthorized(update)
        return

    if not context.args:
        await update.message.reply_text(
            "Usage:\n/removetoken 1"
        )
        return

    try:
        number = int(context.args[0])
    except ValueError:
        await update.message.reply_text(
            "❌ Invalid number."
        )
        return

    index = number - 1

    config = load_config()
    tokens = config.get("tokens", [])

    if index < 0 or index >= len(tokens):
        await update.message.reply_text(
            "❌ Token not found."
        )
        return

    # Stop process belonging to this token
    stop_process(index)

    tokens.pop(index)

    config["tokens"] = tokens
    save_config(config)

    # Re-index process dictionary
    reindex_processes()

    await update.message.reply_text(
        "🗑️ Token removed."
    )


# =========================================================
# PROCESS FUNCTIONS
# =========================================================

def start_process(index, token, filename):

    script = FILES_DIR / filename

    if not script.exists():
        return False

    log_path = LOGS_DIR / f"bot_{index + 1}.log"

    log_file = open(
        log_path,
        "a",
        encoding="utf-8"
    )

    env = os.environ.copy()

    # The uploaded authorized bot script reads these.
    env["BOT_TOKEN"] = token
    env["ADMIN_ID"] = str(
        load_config()["admin_id"]
    )

    process = subprocess.Popen(
        [
            sys.executable,
            str(script)
        ],
        stdout=log_file,
        stderr=subprocess.STDOUT,
        env=env
    )

    processes[index] = {
        "process": process,
        "log": log_path
    }

    return True


def stop_process(index):

    info = processes.get(index)

    if not info:
        return

    process = info["process"]

    try:

        if process.poll() is None:
            process.terminate()

            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()

    except Exception:
        pass

    try:
        info["log"]
    except Exception:
        pass

    processes.pop(index, None)


def stop_all_processes():

    for index in list(processes.keys()):
        stop_process(index)


def reindex_processes():

    global processes

    new_processes = {}

    for new_index, old_index in enumerate(
        sorted(processes.keys())
    ):

        new_processes[new_index] = processes[old_index]

    processes = new_processes


# =========================================================
# START ALL
# =========================================================

async def run_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if not is_admin(update):
        await unauthorized(update)
        return

    config = load_config()

    filename = config.get("file")
    tokens = config.get("tokens", [])

    if not filename:
        await update.message.reply_text(
            "❌ Pehle file upload karo."
        )
        return

    if not tokens:
        await update.message.reply_text(
            "❌ Pehle bot tokens add karo."
        )
        return

    started = 0

    for index, token in enumerate(tokens):

        if index in processes:
            existing = processes[index]["process"]

            if existing.poll() is None:
                continue

        try:

            if start_process(
                index,
                token,
                filename
            ):
                started += 1

        except Exception as e:

            print(
                f"Bot {index + 1} start error:",
                e
            )

    await update.message.reply_text(
        f"▶️ Started: {started}\n"
        f"🤖 Total configured: {len(tokens)}"
    )


# =========================================================
# STOP ALL
# =========================================================

async def stopall_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if not is_admin(update):
        await unauthorized(update)
        return

    stop_all_processes()

    await update.message.reply_text(
        "⏹️ All bots stopped."
    )


# =========================================================
# RESTART ALL
# =========================================================

async def restartall_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if not is_admin(update):
        await unauthorized(update)
        return

    stop_all_processes()

    await asyncio.sleep(2)

    config = load_config()

    filename = config.get("file")
    tokens = config.get("tokens", [])

    if not filename or not tokens:
        await update.message.reply_text(
            "❌ File or tokens missing."
        )
        return

    started = 0

    for index, token in enumerate(tokens):

        try:

            if start_process(
                index,
                token,
                filename
            ):
                started += 1

        except Exception as e:

            print(
                f"Bot {index + 1} restart error:",
                e
            )

    await update.message.reply_text(
        f"🔄 Restarted: {started}"
    )


# =========================================================
# STATUS
# =========================================================

async def status_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if not is_admin(update):
        await unauthorized(update)
        return

    config = load_config()
    tokens = config.get("tokens", [])

    if not tokens:
        await update.message.reply_text(
            "🤖 No bots configured."
        )
        return

    lines = []

    for index in range(len(tokens)):

        info = processes.get(index)

        if info:
            process = info["process"]

            if process.poll() is None:
                state = "🟢 ONLINE"
            else:
                state = "🔴 OFFLINE"
        else:
            state = "🔴 OFFLINE"

        lines.append(
            f"Bot {index + 1}: {state}"
        )

    await update.message.reply_text(
        "📊 BOT STATUS\n\n"
        + "\n".join(lines)
    )


# =========================================================
# LOGS
# =========================================================

async def logs_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if not is_admin(update):
        await unauthorized(update)
        return

    if not context.args:
        await update.message.reply_text(
            "Usage:\n/logs 1"
        )
        return

    try:
        number = int(context.args[0])
    except ValueError:
        await update.message.reply_text(
            "❌ Invalid bot number."
        )
        return

    if number < 1:
        await update.message.reply_text(
            "❌ Invalid bot number."
        )
        return

    path = LOGS_DIR / f"bot_{number}.log"

    if not path.exists():
        await update.message.reply_text(
            "📜 No logs available."
        )
        return

    text = path.read_text(
        encoding="utf-8",
        errors="replace"
    )

    # Telegram message size protection
    text = text[-3500:]

    await update.message.reply_text(
        f"📜 Bot {number} logs:\n\n{text}"
    )


# =========================================================
# ADMIN
# =========================================================

async def setadmin_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if not is_admin(update):
        await unauthorized(update)
        return

    if not context.args:
        await update.message.reply_text(
            "Usage:\n/setadmin 123456789"
        )
        return

    try:
        new_admin = int(
            context.args[0]
        )
    except ValueError:
        await update.message.reply_text(
            "❌ Invalid Telegram ID."
        )
        return

    config = load_config()
    config["admin_id"] = new_admin
    save_config(config)

    await update.message.reply_text(
        "👑 Admin ID updated."
    )


# =========================================================
# AUTO START
# =========================================================

async def auto_start(application):

    config = load_config()

    if not config.get("autostart", True):
        return

    filename = config.get("file")
    tokens = config.get("tokens", [])

    if not filename or not tokens:
        return

    for index, token in enumerate(tokens):

        try:

            start_process(
                index,
                token,
                filename
            )

        except Exception as e:

            print(
                f"Auto-start error "
                f"for bot {index + 1}:",
                e
            )


# =========================================================
# BUTTONS
# =========================================================

async def button_handler(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    if not is_admin(update):
        await query.message.reply_text(
            "❌ Unauthorized."
        )
        return

    action = query.data

    if action == "upload":

        context.user_data["waiting_file"] = True

        await query.message.reply_text(
            "📤 `.py` file send karo."
        )

    elif action == "file":

        config = load_config()

        filename = config.get("file")

        await query.message.reply_text(
            f"📁 Current file:\n"
            f"{filename or 'None'}"
        )

    elif action == "addtokens":

        context.user_data["waiting_tokens"] = True

        await query.message.reply_text(
            "🤖 Tokens new line mein bhejo."
        )

    elif action == "tokens":

        config = load_config()

        await query.message.reply_text(
            f"🤖 Total bots: "
            f"{len(config.get('tokens', []))}"
        )

    elif action == "start":

        await query.message.reply_text(
            "▶️ Start karne ke liye /run use karo."
        )

    elif action == "stop":

        stop_all_processes()

        await query.message.reply_text(
            "⏹️ All bots stopped."
        )

    elif action == "restart":

        await query.message.reply_text(
            "🔄 Restart karne ke liye "
            "/restartall use karo."
        )

    elif action == "status":

        config = load_config()
        tokens = config.get("tokens", [])

        online = 0

        for index in range(len(tokens)):

            info = processes.get(index)

            if (
                info
                and info["process"].poll() is None
            ):
                online += 1

        await query.message.reply_text(
            f"📊 Status\n\n"
            f"Total: {len(tokens)}\n"
            f"Online: {online}\n"
            f"Offline: {len(tokens) - online}"
        )

    elif action == "logs":

        await query.message.reply_text(
            "📜 Example:\n/logs 1"
        )

    elif action == "admin":

        config = load_config()

        await query.message.reply_text(
            f"👑 Admin ID:\n"
            f"{config['admin_id']}"
        )


# =========================================================
# MAIN
# =========================================================

def main():

    if not HOSTING_BOT_TOKEN:
        print(
            "ERROR: HOSTING_BOT_TOKEN "
            "environment variable missing."
        )
        return

    if ADMIN_ID == 0:
        print(
            "ERROR: ADMIN_ID "
            "environment variable missing."
        )
        return

    application = (
        Application.builder()
        .token(HOSTING_BOT_TOKEN)
        .post_init(auto_start)
        .build()
    )

    # Commands
    application.add_handler(
        CommandHandler("start", start)
    )

    application.add_handler(
        CommandHandler("upload", upload_command)
    )

    application.add_handler(
        CommandHandler("file", file_command)
    )

    application.add_handler(
        CommandHandler("removefile", remove_file)
    )

    application.add_handler(
        CommandHandler("addtoken", addtoken_command)
    )

    application.add_handler(
        CommandHandler("tokens", tokens_command)
    )

    application.add_handler(
        CommandHandler(
            "removetoken",
            removetoken_command
        )
    )

    application.add_handler(
        CommandHandler("run", run_command)
    )

    application.add_handler(
        CommandHandler(
            "startall",
            run_command
        )
    )

    application.add_handler(
        CommandHandler(
            "stopall",
            stopall_command
        )
    )

    application.add_handler(
        CommandHandler(
            "restartall",
            restartall_command
        )
    )

    application.add_handler(
        CommandHandler(
            "status",
            status_command
        )
    )

    application.add_handler(
        CommandHandler(
            "logs",
            logs_command
        )
    )

    application.add_handler(
        CommandHandler(
            "setadmin",
            setadmin_command
        )
    )

    # Buttons
    application.add_handler(
        CallbackQueryHandler(button_handler)
    )

    # File receiving
    application.add_handler(
        MessageHandler(
            filters.Document.ALL,
            receive_file
        )
    )

    # Token receiving
    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            receive_tokens
        )
    )

    print("🔥 Hosting Bot Started")

    application.run_polling()


if __name__ == "__main__":
    main()
