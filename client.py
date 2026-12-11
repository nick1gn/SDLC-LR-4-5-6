
import requests


def main():
    number = input("Введите натуральное число: ")

    try:
        response = requests.get(
            f"http://127.0.0.1:8000/factorize/{number}"
        )

        if response.status_code == 200:
            data = response.json()
            print("Ответ сервера:", data["result"])
        else:
            print("Ошибка:", response.json()["detail"])

    except requests.exceptions.ConnectionError:
        print("Ошибка: сервер не запущен")


if __name__ == "__main__":
    main()
