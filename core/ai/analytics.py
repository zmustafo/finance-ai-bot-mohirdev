"""
AI-аналитика: ежемесячный отчёт.
"""
import anthropic

from config.settings import settings

client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)


async def generate_monthly_report(summary: dict, category_stats: list[dict], prev_summary: dict | None = None) -> str:
    """Генерирует текстовый AI-отчёт на основе данных за месяц."""
    data_text = f"Данные за текущий месяц:\n{summary}\n\nПо категориям:\n{category_stats}"
    if prev_summary:
        data_text += f"\n\nДанные за прошлый месяц:\n{prev_summary}"

    prompt = (
        "Ты — финансовый аналитик. На основе данных о расходах и доходах пользователя "
        "составь краткий, дружелюбный финансовый отчёт на русском языке.\n\n"
        "Включи:\n"
        "1. Итог месяца (доходы vs расходы)\n"
        "2. Топ-3 категории расходов\n"
        "3. Сравнение с прошлым месяцем (если есть данные)\n"
        "4. Прогноз до конца месяца\n"
        "5. 1-2 конкретных совета по экономии\n\n"
        "Используй эмодзи. Будь лаконичен (до 300 слов).\n\n"
        f"{data_text}"
    )

    response = await client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=800,
        messages=[{"role": "user", "content": prompt}],
    )
    return response.content[0].text
