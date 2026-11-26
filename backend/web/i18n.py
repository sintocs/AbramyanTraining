"""Лёгкий слой UI-переводов (ru по умолчанию, en).

Осознанное решение: вместо .po/msgfmt (нужен gettext-тулчейн) —
типизированный словарь в коде. Контент задач переводится отдельно
(модель TaskTranslation), а интерфейс — здесь. Ключи общие для шаблонов,
форм и API-ошибок.
"""

from __future__ import annotations

from typing import Final

Lang = str

_STRINGS: Final[dict[str, tuple[str, str]]] = {
    # --- Общее --------------------------------------------------------------
    "app.name": ("Абрамян Тренажёр", "Abramyan Trainer"),
    "app.tagline": (
        "От чтения задач — к ежедневной практике",
        "From reading tasks to daily practice",
    ),
    "nav.catalog": ("Каталог", "Catalog"),
    "nav.dashboard": ("Прогресс", "Progress"),
    "nav.profile": ("Профиль", "Profile"),
    "nav.admin": ("Админка", "Admin"),
    "nav.login": ("Войти", "Sign in"),
    "nav.register": ("Регистрация", "Sign up"),
    "nav.logout": ("Выйти", "Sign out"),
    "nav.guest_badge": ("Гостевой режим", "Guest mode"),
    "nav.guest_cta": ("Сохранить прогресс", "Save progress"),
    "nav.theme": ("Тема", "Theme"),
    "nav.language": ("Язык", "Language"),
    "common.search": ("Поиск", "Search"),
    "common.filter": ("Фильтр", "Filter"),
    "common.reset": ("Сбросить", "Reset"),
    "common.save": ("Сохранить", "Save"),
    "common.cancel": ("Отмена", "Cancel"),
    "common.close": ("Закрыть", "Close"),
    "common.loading": ("Загрузка…", "Loading…"),
    "common.none": ("—", "—"),
    "common.all": ("Все", "All"),
    "common.back": ("Назад", "Back"),
    "common.next": ("Далее", "Next"),
    "common.prev": ("Назад", "Previous"),
    "common.difficulty": ("Сложность", "Difficulty"),
    "common.status": ("Статус", "Status"),
    "common.section": ("Раздел", "Section"),
    "common.topic": ("Подтема", "Subtopic"),
    "common.tags": ("Теги", "Tags"),
    "common.attempts": ("попыток", "attempts"),
    "common.shortcuts": ("Горячие клавиши", "Keyboard shortcuts"),
    "common.copy": ("Копировать", "Copy"),
    "common.copied": ("Скопировано", "Copied"),
    "common.retry": ("Повторить", "Retry"),
    "common.skip": ("Перейти к содержимому", "Skip to content"),
    # --- Статусы ------------------------------------------------------------
    "status.not_started": ("Не начата", "Not started"),
    "status.in_progress": ("В процессе", "In progress"),
    "status.solved": ("Решена", "Solved"),
    "status.review": ("На повторении", "For review"),
    # --- Вердикты -----------------------------------------------------------
    "verdict.OK": ("Принято", "Accepted"),
    "verdict.WA": ("Неверный ответ", "Wrong Answer"),
    "verdict.RE": ("Ошибка выполнения", "Runtime Error"),
    "verdict.TLE": ("Превышено время", "Time Limit Exceeded"),
    "verdict.MLE": ("Превышена память", "Memory Limit Exceeded"),
    "verdict.OLE": ("Слишком большой вывод", "Output Limit Exceeded"),
    "verdict.CE": ("Ошибка компиляции", "Compilation Error"),
    "verdict.IE": ("Внутренняя ошибка", "Internal Error"),
    "verdict.QUEUED": ("В очереди", "Queued"),
    "verdict.RUNNING": ("Проверяется", "Running"),
    # --- Каталог ------------------------------------------------------------
    "catalog.title": ("Каталог задач", "Task catalog"),
    "catalog.subtitle": (
        "Поиск, фильтры и статус по каждому разделу",
        "Search, filters and per-section status",
    ),
    "catalog.search_placeholder": (
        "Номер, название или текст задачи…",
        "Number, title or task text…",
    ),
    "catalog.sort": ("Сортировка", "Sort"),
    "catalog.sort.number": ("По номеру", "By number"),
    "catalog.sort.difficulty": ("По сложности", "By difficulty"),
    "catalog.sort.status": ("По статусу", "By status"),
    "catalog.sort.newest": ("Сначала новые", "Newest first"),
    "catalog.found": ("Найдено задач", "Tasks found"),
    "catalog.empty": (
        "Ничего не найдено. Попробуйте изменить фильтры.",
        "Nothing found. Try changing filters.",
    ),
    "catalog.load_more": ("Показать ещё", "Load more"),
    "catalog.progress_in_section": ("решено", "solved"),
    "catalog.pick_section": ("Разделы задачника", "Task book sections"),
    # --- Задача -------------------------------------------------------------
    "task.statement": ("Условие", "Statement"),
    "task.input": ("Входные данные", "Input"),
    "task.output": ("Выходные данные", "Output"),
    "task.examples": ("Примеры", "Examples"),
    "task.constraints": ("Ограничения", "Constraints"),
    "task.hints": ("Подсказки", "Hints"),
    "task.hint_idea": ("Идея", "Idea"),
    "task.hint_algorithm": ("Алгоритм", "Algorithm"),
    "task.hint_pseudocode": ("Псевдокод", "Pseudocode"),
    "task.hint_locked": ("Откройте подсказку, если застряли", "Open the hint if you are stuck"),
    "task.solution": ("Решение", "Solution"),
    "task.reference_solution": ("Эталонное решение", "Reference solution"),
    "task.editor": ("Ваш код", "Your code"),
    "task.run": ("Запустить", "Run"),
    "task.saving": ("Сохранение…", "Saving…"),
    "task.saved": ("Черновик сохранён", "Draft saved"),
    "task.submitting": ("Отправка…", "Submitting…"),
    "task.results": ("Результаты", "Results"),
    "task.no_results": ("Здесь появятся результаты проверки.", "Check results will appear here."),
    "task.attempts_history": ("История попыток", "Attempt history"),
    "task.my_solutions": ("Мои решения", "My solutions"),
    "task.next_task": ("Следующая задача", "Next task"),
    "task.prev_task": ("Предыдущая задача", "Previous task"),
    "task.theory": ("Микротеория раздела", "Section micro-theory"),
    "task.theory_cta": ("5 минут теории → 3 примера", "5 minutes of theory → 3 examples"),
    "task.number": ("Задача", "Task"),
    "task.test_case": ("Тест", "Test"),
    "task.expected": ("Ожидалось", "Expected"),
    "task.got": ("Получено", "Got"),
    "task.stdin": ("Ввод", "Input"),
    "task.hint_after_failures": (
        "Три попытки подряд без успеха — вот подсказка, которая не раскрывает решение.",
        "Three unsuccessful attempts — here is a hint that does not give away the solution.",
    ),
    "task.draft_saved_at": ("Сохранено в", "Saved at"),
    # --- Разбор ошибок ------------------------------------------------------
    "diagnosis.title": ("Возможная причина", "Likely cause"),
    "diagnosis.trailing_newline": (
        "Похоже на лишний перевод строки или пробел в конце вывода. Сравнение нормализует пробелы, но проверьте print().",
        "Looks like an extra newline or trailing space. Comparison normalizes whitespace, but check your print().",
    ),
    "diagnosis.off_by_one": (
        "Классический off-by-one: проверьте границы range() и индексы.",
        "Classic off-by-one: check your range() bounds and indices.",
    ),
    "diagnosis.format": (
        "Формат вывода отличается: числа, разделители или порядок значений.",
        "Output format differs: numbers, separators or value order.",
    ),
    "diagnosis.runtime_index": (
        "IndexError: индекс вышел за границы. Проверьте длину списка и доступ к элементам.",
        "IndexError: index out of range. Check list length and element access.",
    ),
    "diagnosis.runtime_zero": (
        "Деление на ноль. Проверьте, может ли делитель быть нулём.",
        "Division by zero. Check whether the divisor can be zero.",
    ),
    "diagnosis.runtime_name": (
        "NameError: переменная используется до определения или опечатка в имени.",
        "NameError: variable used before assignment or a typo in its name.",
    ),
    "diagnosis.time": (
        "Превышено время: вероятно, цикл без выхода или слишком много операций. Оцените сложность.",
        "Time limit: probably an endless loop or too many operations. Estimate the complexity.",
    ),
    "diagnosis.memory": (
        "Превышена память: не храните лишние данные, используйте потоковую обработку.",
        "Memory limit: avoid storing redundant data, process as a stream.",
    ),
    "diagnosis.syntax": (
        "Синтаксическая ошибка: проверьте двоеточия, отступы и скобки.",
        "Syntax error: check colons, indentation and brackets.",
    ),
    # --- Прогресс -----------------------------------------------------------
    "dashboard.title": ("Ваш прогресс", "Your progress"),
    "dashboard.solved_total": ("Решено задач", "Tasks solved"),
    "dashboard.of_total": ("из", "of"),
    "dashboard.streak": ("Серия дней", "Day streak"),
    "dashboard.best_streak": ("Лучшая серия", "Best streak"),
    "dashboard.today": ("Сегодня", "Today"),
    "dashboard.daily_goal": ("Дневная цель", "Daily goal"),
    "dashboard.goal_done": ("Цель выполнена", "Goal reached"),
    "dashboard.activity": ("Календарь активности", "Activity calendar"),
    "dashboard.by_section": ("По разделам", "By section"),
    "dashboard.recent": ("Последние попытки", "Recent attempts"),
    "dashboard.empty": (
        "Пока пусто — решите первую задачу.",
        "Nothing yet — solve your first task.",
    ),
    "dashboard.continue": ("Продолжить", "Continue"),
    "dashboard.next_recommendation": ("Рекомендация", "Recommendation"),
    "dashboard.achievements": ("Достижения", "Achievements"),
    # --- Авторизация --------------------------------------------------------
    "auth.login_title": ("Вход", "Sign in"),
    "auth.register_title": ("Создать аккаунт", "Create account"),
    "auth.email": ("Email", "Email"),
    "auth.password": ("Пароль", "Password"),
    "auth.password_repeat": ("Повторите пароль", "Repeat password"),
    "auth.password_hint": (
        "Минимум 8 символов, не только цифры.",
        "At least 8 characters, not digits only.",
    ),
    "auth.display_name": ("Имя (необязательно)", "Name (optional)"),
    "auth.email_taken": ("Этот email уже зарегистрирован.", "This email is already registered."),
    "auth.password_mismatch": ("Пароли не совпадают.", "Passwords do not match."),
    "auth.submit_login": ("Войти", "Sign in"),
    "auth.submit_register": ("Зарегистрироваться", "Sign up"),
    "auth.or": ("или", "or"),
    "auth.continue_github": ("Продолжить с GitHub", "Continue with GitHub"),
    "auth.continue_google": ("Продолжить с Google", "Continue with Google"),
    "auth.guest_note": (
        "Гостевой прогресс переносится в аккаунт автоматически при регистрации.",
        "Guest progress is transferred to your account automatically on sign-up.",
    ),
    "auth.logged_out": ("Вы вышли из аккаунта.", "You have been signed out."),
    "auth.profile_title": ("Профиль", "Profile"),
    "auth.saved": ("Настройки сохранены.", "Settings saved."),
    # --- Ошибки -------------------------------------------------------------
    "error.title": ("Что-то пошло не так", "Something went wrong"),
    "error.404": ("Страница не найдена.", "Page not found."),
    "error.500": ("Внутренняя ошибка сервера.", "Internal server error."),
    "error.rate_limit": (
        "Слишком много отправок. Подождите минуту.",
        "Too many submissions. Wait a minute.",
    ),
    "error.too_long": ("Код слишком длинный (максимум 64 КБ).", "Code is too long (64 KB max)."),
    "error.empty_code": ("Введите код решения.", "Enter your solution code."),
    "error.not_found_task": ("Задача не найдена.", "Task not found."),
    "error.runner_unavailable": (
        "Проверяющая система недоступна. Попробуйте ещё раз через минуту.",
        "Judge is unavailable. Try again in a minute.",
    ),
    # --- Шпаргалка ----------------------------------------------------------
    "help.title": ("Шпаргалка", "Cheat sheet"),
    "help.run": ("Запустить решение", "Run solution"),
    "help.save": ("Сохранить черновик", "Save draft"),
    "help.help": ("Эта шпаргалка", "This cheat sheet"),
    "help.close": ("Закрыть", "Close"),
    "help.python": ("Полезное в Python", "Python essentials"),
}


def tr(key: str, lang: Lang = "ru") -> str:
    pair = _STRINGS.get(key)
    if pair is None:
        return key
    return pair[1] if lang.startswith("en") else pair[0]


def all_strings() -> dict[str, tuple[str, str]]:
    return dict(_STRINGS)
