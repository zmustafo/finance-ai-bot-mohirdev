from html import escape

from aiogram import F, Router
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton, InlineKeyboardMarkup,
    KeyboardButton, Message, ReplyKeyboardMarkup,
    MenuButtonWebApp, MenuButtonCommands, WebAppInfo,
)

from bot.keyboards.main_menu import main_menu_keyboard
from bot.states.registration import Registration
from config.settings import settings
from db.base import async_session_maker
from db.repositories.user_repo import UserRepository

router = Router()

# ── Тексты на двух языках ────────────────────────────────────────────────────
_T = {
    "ru": {
        "choose_lang":  "👋 Добро пожаловать в <b>Finance AI Bot</b>!\n\nВыберите язык / Tilni tanlang:",
        "ask_phone":    "📱 Для регистрации нажмите кнопку ниже и поделитесь своим номером телефона.\n\n<i>Номер нужен для защиты вашего аккаунта.</i>",
        "phone_btn":    "📱 Поделиться номером",
        "wrong_contact":"❌ Пожалуйста, поделитесь <b>своим</b> номером телефона, а не контактом другого человека.",
        "wrong_input":  "📱 Нажмите кнопку <b>«Поделиться номером»</b> чтобы продолжить.",
        "registered":   lambda name: (
            f"✅ Регистрация завершена, <b>{name}</b>!\n\n"
            "Теперь просто пиши о своих расходах и доходах:\n"
            "• <i>«Такси 35к»</i>\n"
            "• <i>«Зарплата 5 млн»</i>\n"
            "• <i>«Санжар должен мне 300к»</i>"
        ),
        "welcome_back": lambda name: (
            f"👋 С возвращением, <b>{name}</b>!\n\n"
            "Напиши о любой финансовой операции:\n"
            "• <i>«Поел в кафе 45000»</i>\n"
            "• <i>«Получил зарплату 3 млн»</i>\n"
            "• <i>«Дал Санжару 200к до 15-го»</i>"
        ),
        "help": (
            "📖 <b>Как пользоваться:</b>\n\n"
            "Просто пиши обычным текстом — бот сам распознает:\n"
            "▫️ <code>Купил продукты 150 000</code>\n"
            "▫️ <code>Такси 35к</code>\n"
            "▫️ <code>Зарплата 5 млн</code>\n"
            "▫️ <code>Санжар должен мне 300 тысяч до пятницы</code>\n\n"
            "📱 Вся статистика и история — в приложении."
        ),
    },
    "uz": {
        "choose_lang":  "👋 <b>Finance AI Bot</b>ga xush kelibsiz!\n\nTilni tanlang / Выберите язык:",
        "ask_phone":    "📱 Ro'yxatdan o'tish uchun quyidagi tugmani bosing va telefon raqamingizni ulashing.\n\n<i>Raqam hisobingizni himoya qilish uchun kerak.</i>",
        "phone_btn":    "📱 Raqamni ulashish",
        "wrong_contact":"❌ Iltimos, <b>o'z</b> telefon raqamingizni ulashing, boshqa kishining emas.",
        "wrong_input":  "📱 Davom etish uchun <b>«Raqamni ulashish»</b> tugmasini bosing.",
        "registered":   lambda name: (
            f"✅ Ro'yxatdan o'tdingiz, <b>{name}</b>!\n\n"
            "Endi xarajat va daromadlaringizni yozing:\n"
            "• <i>«Taksi 35k»</i>\n"
            "• <i>«Maosh 5 mln»</i>\n"
            "• <i>«Sanjar menga 300k qarzdor»</i>"
        ),
        "welcome_back": lambda name: (
            f"👋 Qaytib keldingiz, <b>{name}</b>!\n\n"
            "Istalgan moliyaviy operatsiya haqida yozing:\n"
            "• <i>«Kafe 45000»</i>\n"
            "• <i>«Maosh 3 mln oldim»</i>\n"
            "• <i>«Sanjarga 200k berdim»</i>"
        ),
        "help": (
            "📖 <b>Qanday foydalanish:</b>\n\n"
            "Oddiy matn yozing — bot o'zi tushunadi:\n"
            "▫️ <code>Oziq-ovqat 150 000</code>\n"
            "▫️ <code>Taksi 35k</code>\n"
            "▫️ <code>Maosh 5 mln</code>\n"
            "▫️ <code>Sanjar 300 ming gacha qarzdor</code>\n\n"
            "📱 Barcha statistika va tarix — ilovada."
        ),
    },
}

_LANG_KB = InlineKeyboardMarkup(inline_keyboard=[[
    InlineKeyboardButton(text="🇷🇺 Русский", callback_data="reg_lang_ru"),
    InlineKeyboardButton(text="🇺🇿 O'zbek",  callback_data="reg_lang_uz"),
]])


def _phone_kb(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=_T[lang]["phone_btn"], request_contact=True)]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


# ── /start ───────────────────────────────────────────────────────────────────

@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    user_id = message.from_user.id

    async with async_session_maker() as session:
        repo = UserRepository(session)
        # Всегда фиксируем пользователя в БД при нажатии /start
        user = await repo.upsert_from_start(
            telegram_id=user_id,
            first_name=message.from_user.first_name,
            last_name=message.from_user.last_name,
            username=message.from_user.username,
        )

    # Если уже полностью зарегистрирован — приветствуем
    if user.is_registered:
        lang = user.lang or "ru"
        name = user.first_name or message.from_user.first_name or "друг"
        if settings.mini_app_url:
            await message.bot.set_chat_menu_button(
                chat_id=user_id,
                menu_button=MenuButtonWebApp(
                    text="Открыть" if lang == "ru" else "Ochish",
                    web_app=WebAppInfo(url=settings.mini_app_url),
                ),
            )
        await message.answer(
            _T[lang]["welcome_back"](escape(name)),
            parse_mode="HTML",
            reply_markup=main_menu_keyboard(settings.mini_app_url),
        )
    else:
        # Новый пользователь — просим выбрать язык
        await message.bot.set_chat_menu_button(
            chat_id=user_id,
            menu_button=MenuButtonCommands(),
        )
        await state.set_state(Registration.waiting_language)
        await message.answer(
            _T["ru"]["choose_lang"],
            parse_mode="HTML",
            reply_markup=_LANG_KB,
        )


# ── Выбор языка ───────────────────────────────────────────────────────────────

@router.callback_query(F.data.in_({"reg_lang_ru", "reg_lang_uz"}))
async def handle_language_choice(callback: CallbackQuery, state: FSMContext):
    lang = "ru" if callback.data == "reg_lang_ru" else "uz"
    await state.update_data(lang=lang)
    await state.set_state(Registration.waiting_phone)

    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass

    await callback.message.answer(
        _T[lang]["ask_phone"],
        parse_mode="HTML",
        reply_markup=_phone_kb(lang),
    )
    await callback.answer()


# ── Получение телефона ────────────────────────────────────────────────────────

@router.message(Registration.waiting_phone, F.contact)
async def handle_registration_contact(message: Message, state: FSMContext):
    contact = message.contact
    if contact.user_id != message.from_user.id:
        data = await state.get_data()
        lang = data.get("lang", "ru")
        await message.answer(_T[lang]["wrong_contact"], parse_mode="HTML")
        return

    data = await state.get_data()
    lang = data.get("lang", "ru")

    async with async_session_maker() as session:
        repo = UserRepository(session)
        await repo.complete_registration(
            telegram_id=message.from_user.id,
            phone=contact.phone_number,
            first_name=message.from_user.first_name,
            last_name=message.from_user.last_name,
            username=message.from_user.username,
            lang=lang,
        )

    await state.clear()

    if settings.mini_app_url:
        await message.bot.set_chat_menu_button(
            chat_id=message.from_user.id,
            menu_button=MenuButtonWebApp(
                text="Открыть" if lang == "ru" else "Ochish",
                web_app=WebAppInfo(url=settings.mini_app_url),
            ),
        )

    name = message.from_user.first_name or ("друг" if lang == "ru" else "do'stim")
    await message.answer(
        _T[lang]["registered"](escape(name)),
        parse_mode="HTML",
        reply_markup=main_menu_keyboard(settings.mini_app_url),
    )


@router.message(Registration.waiting_phone)
async def handle_registration_wrong(message: Message, state: FSMContext):
    data = await state.get_data()
    lang = data.get("lang", "ru")
    await message.answer(_T[lang]["wrong_input"], parse_mode="HTML")


# ── /help ────────────────────────────────────────────────────────────────────

@router.message(Command("help"))
@router.message(F.text == "❓ Помощь")
async def cmd_help(message: Message):
    async with async_session_maker() as session:
        repo = UserRepository(session)
        user = await repo.get_by_telegram_id(message.from_user.id)
    lang = (user.lang if user else None) or "ru"
    await message.answer(_T[lang]["help"], parse_mode="HTML")
