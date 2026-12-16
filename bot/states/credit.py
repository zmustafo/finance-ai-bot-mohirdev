from aiogram.fsm.state import State, StatesGroup


class AddCredit(StatesGroup):
    enter_bank = State()
    enter_amount = State()
    enter_rate = State()
    enter_duration = State()
    enter_start_date = State()
    confirm = State()


class PayCredit(StatesGroup):
    enter_amount = State()
