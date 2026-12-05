from pathlib import Path

DEFAULT_TEMPLATE_PATH = Path(__file__).resolve().parent.parent / "templates" / "agent_template.md"


def default_template() -> str:
    try:
        return DEFAULT_TEMPLATE_PATH.read_text(encoding="utf-8")
    except FileNotFoundError:
        return "# Шаблон недоступен\n"
