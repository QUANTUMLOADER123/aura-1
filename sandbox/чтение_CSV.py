import csv
import io


def read_csv(text: str) -> list[dict]:
    return list(csv.DictReader(io.StringIO(text)))


if __name__ == "__main__":
    sample = "name,age\nАня,25\nБорис,31\n"
    rows = read_csv(sample)
    print(f"строк: {len(rows)}")
    for r in rows:
        print(r)
