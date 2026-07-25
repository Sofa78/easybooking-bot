from aiogram.fsm.state import State, StatesGroup


class BookingStates(StatesGroup):
    service = State()
    date = State()
    time = State()
    name = State()
    phone = State()
    confirmation = State()


class SettingsStates(StatesGroup):
    value = State()


class ReviewStates(StatesGroup):
    comment = State()
