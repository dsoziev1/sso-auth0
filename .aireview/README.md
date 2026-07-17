# .aireview — встроенный AI-ревьюер (день 32)

Движок автоматического AI-ревью PR, вендорнутый из `deepseek-cli-day-32`, чтобы
этот репозиторий был самодостаточным (не клонирует внешний репо в CI).

Запускается GitHub Action `.github/workflows/ai-review.yml` на каждый PR:
`python3 .aireview/review.py --diff pr.diff --target . --post`.

Локально: `python3 .aireview/review.py --base master --target .`
Пересобрать индекс: `python3 .aireview/ingest.py` (TARGET_PROJECT=..).
