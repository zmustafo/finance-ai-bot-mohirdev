from aiogram.fsm.state import State, StatesGroup


class TransactionConfirm(StatesGroup):
    waiting_confirm = State()
    editing_field = State()
