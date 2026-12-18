from aiogram.fsm.state import State, StatesGroup


class PersonDebt(StatesGroup):
    waiting_income_amount = State()   # человек вернул мне деньги
    waiting_expense_amount = State()  # я дал ему деньги
    waiting_currency = State()        # сумма есть, ждём кнопку валюты; в данных side и amount
    writing = State()                 # кнопка валюты нажата, идёт запись: второе нажатие не пишет
