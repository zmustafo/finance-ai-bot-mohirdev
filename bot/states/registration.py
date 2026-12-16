from aiogram.fsm.state import State, StatesGroup


class Registration(StatesGroup):
    waiting_language = State()  # Шаг 1: выбор языка
    waiting_phone = State()     # Шаг 2: номер телефона
