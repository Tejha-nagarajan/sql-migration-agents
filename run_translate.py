from agents.translator import translate
from samples import SAMPLES


def main():
    for sample in SAMPLES:
        translated_sql = translate(sample["sql"], sample["dialect"])
        print(f"=== {sample['name']} ===")
        print("Original SQL:")
        print(sample["sql"])
        print("\nTranslated SQL:")
        print(translated_sql)
        print()


if __name__ == "__main__":
    main()
