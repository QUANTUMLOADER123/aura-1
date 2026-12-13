import time


def retry(times: int = 3, delay: float = 0.5, backoff: float = 2.0):
    def deco(fn):
        def wrapper(*args, **kwargs):
            wait = delay
            for attempt in range(1, times + 1):
                try:
                    return fn(*args, **kwargs)
                except Exception as exc:
                    if attempt == times:
                        raise
                    print(f"попытка {attempt} упала: {exc}; ждём {wait:.1f} с")
                    time.sleep(wait)
                    wait *= backoff
        return wrapper
    return deco


calls = 0


@retry(times=3, delay=0.01)
def flaky():
    global calls
    calls += 1
    if calls < 3:
        raise RuntimeError("временная ошибка")
    return "успех"


if __name__ == "__main__":
    print(flaky())
