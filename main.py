
import asyncio
import shutil
import zipfile
from pathlib import Path
from uuid import uuid4

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message, FSInputFile
from dotenv import load_dotenv
import os


load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")

BASE_DIR = Path("UserFiles")
BASE_DIR.mkdir(exist_ok=True)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

user_locks: dict[int, asyncio.Lock] = {}


def get_user_dir(user_id: int) -> Path:
    path = BASE_DIR / str(user_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def safe_filename(name: str) -> str:
    bad_chars = '<>:"/\\|?*'
    for ch in bad_chars:
        name = name.replace(ch, "_")
    return name.strip() or f"file_{uuid4().hex}"


def unique_path(folder: Path, filename: str) -> Path:
    filename = safe_filename(filename)
    path = folder / filename

    if not path.exists():
        return path

    stem = path.stem
    suffix = path.suffix

    i = 1
    while True:
        new_path = folder / f"{stem}_{i}{suffix}"
        if not new_path.exists():
            return new_path
        i += 1


def make_zip(folder: Path, archive_path: Path):
    with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for file in folder.iterdir():
            if file.is_file() and file != archive_path:
                archive.write(file, arcname=file.name)


@dp.message(Command("start"))
async def start(message: Message):
    await message.answer(
        "Кидай мне файлы.\n\n"
        "Когда закончишь — напиши /zip.\n"
        "Очистить текущие файлы — /clear."
    )


@dp.message(Command("clear"))
async def clear_files(message: Message):
    user_dir = get_user_dir(message.from_user.id)

    if user_dir.exists():
        shutil.rmtree(user_dir)

    user_dir.mkdir(parents=True, exist_ok=True)

    await message.answer("Файлы очищены.")


@dp.message(Command("zip"))
async def zip_files(message: Message):
    user_id = message.from_user.id
    user_dir = get_user_dir(user_id)

    files = [p for p in user_dir.iterdir() if p.is_file()]

    if not files:
        await message.answer("Пока нет файлов для архива.")
        return

    lock = user_locks.setdefault(user_id, asyncio.Lock())

    async with lock:
        await message.answer("Собираю архив...")

        archive_path = user_dir / f"archive_{uuid4().hex}.zip"

        try:
            await asyncio.to_thread(make_zip, user_dir, archive_path)

            await message.answer_document(
                FSInputFile(archive_path),
                caption=f"Готово. Файлов в архиве: {len(files)}"
            )

            shutil.rmtree(user_dir)
            user_dir.mkdir(parents=True, exist_ok=True)

        except Exception as e:
            await message.answer(f"Ошибка при создании архива:\n{e}")


@dp.message(F.document)
async def handle_document(message: Message):
    user_id = message.from_user.id
    user_dir = get_user_dir(user_id)

    document = message.document

    filename = document.file_name or f"file_{uuid4().hex}"
    save_path = unique_path(user_dir, filename)

    lock = user_locks.setdefault(user_id, asyncio.Lock())

    async with lock:
        await bot.download(document, destination=save_path)

    files_count = len([p for p in user_dir.iterdir() if p.is_file()])

    await message.answer(
        f"Файл сохранён: `{save_path.name}`\n"
        f"Всего файлов: {files_count}",
        parse_mode="Markdown"
    )


@dp.message()
async def unknown(message: Message):
    await message.answer("Пришли файл или используй /zip.")


async def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN не найден в .env")

    print("Bot started")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
