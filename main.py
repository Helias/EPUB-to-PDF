from telegram import Update
from telegram.ext import (
    Updater,
    CommandHandler,
    MessageHandler,
    Filters,
    CallbackContext,
)

import os
import signal
import subprocess
import tempfile
import logging

# get token from token.conf
TOKEN = open("token.conf", "r").read().strip()

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)

logger = logging.getLogger(__name__)

CONVERSION_TIMEOUT = 15 * 60  # seconds


def start(update: Update, context: CallbackContext):
    update.message.reply_text("Hi! Send me an epub I will convert it into PDF!")


def queue_book(update: Update, context: CallbackContext):
    try:
        update.message.reply_text("Your book is in the queue, I will convert it as soon as possible")
    finally:
        context.dispatcher.run_async(conversion, update, context, update=update)


def ebook_convert(file_epub: str, file_pdf: str, tmp_dir: str):
    with subprocess.Popen(
        ["ebook-convert", file_epub, file_pdf],
        env={"QTWEBENGINE_CHROMIUM_FLAGS": "--no-sandbox", "TMPDIR": tmp_dir},
        start_new_session=True,
    ) as process:
        try:
            process.wait(timeout=CONVERSION_TIMEOUT)
        except BaseException:
            # ebook-convert starts its own child processes, killing only the parent leaves them running
            os.killpg(process.pid, signal.SIGKILL)
            raise


def conversion(update: Update, context: CallbackContext):
    try:
        document = update.message.document
        file_name = os.path.basename(document.file_name or "book.epub")

        with tempfile.TemporaryDirectory(dir=os.path.abspath("files")) as book_dir:
            file_epub = os.path.join(book_dir, "book.epub")
            file_pdf = os.path.join(book_dir, "book.pdf")

            context.bot.getFile(document.file_id).download(file_epub)

            update.message.reply_text("Processing... " + file_name)
            ebook_convert(file_epub, file_pdf, book_dir)

            with open(file_pdf, "rb") as pdf:
                context.bot.send_document(
                    chat_id=update.message.chat_id,
                    document=pdf,
                    filename=os.path.splitext(file_name)[0] + ".pdf",
                    caption="Here your PDF!",
                )
    except subprocess.TimeoutExpired:
        logger.warning("Conversion stopped after %s seconds", CONVERSION_TIMEOUT)
        update.message.reply_text(
            "Error! The conversion took more than %d minutes, so I stopped it"
            % (CONVERSION_TIMEOUT // 60)
        )
    except Exception:
        logger.exception("Conversion failed")
        update.message.reply_text("Error! Please provide valid epub file")


def main():
    # books left behind by a conversion that was running when the bot was killed
    os.system('find files/ -mindepth 1 ! -name ".gitkeep" -delete')

    # one worker, so only one book at a time is converted
    updater = Updater(TOKEN, use_context=True, workers=1)

    dp = updater.dispatcher

    dp.add_handler(MessageHandler(Filters.document, queue_book))
    dp.add_handler(CommandHandler("start", start))
    dp.add_handler(CommandHandler("help", start))

    updater.start_polling()
    updater.idle()


if __name__ == "__main__":
    main()
