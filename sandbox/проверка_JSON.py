import json
import sys


def validate_json(text: str) -> tuple[bool, str]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        return False, f"ошибка на строке {e.lineno}, колонке {e.colno}: {e.msg}"
    return True, f"валидный JSON: {type(data).__name__}, элементов: {len(data) if hasattr(data, '__len__') else '—'}"


SAMPLE = '{"name": "Aura", "версия": 1, "готово": true}'

if __name__ == "__main__":
    raw = sys.stdin.read() or SAMPLE
    ok, msg = validate_json(raw)
    print(("✅ " if ok else "❌ ") + msg)
