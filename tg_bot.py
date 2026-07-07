import os
import sys
import time
import re
import requests
from dotenv import load_dotenv

load_dotenv()


def get_config():
    required = {
        "DEVMAN_TOKEN": "Токен от сайта Devman",
        "BOT_TOKEN": "Токен Telegram бота",
        "CHAT_ID": "Ваш chat_id в Telegram"
    }

    config = {}
    missing = []

    for key, description in required.items():
        value = os.getenv(key)
        if not value:
            missing.append(f"{key} ({description})")
        else:
            config[key] = value

    if missing:
        print("\n❌ Ошибка: Не найдены обязательные настройки!")
        print("Проверьте файл .env. Отсутствуют:\n")
        for item in missing:
            print(f"  • {item}")
        print("\nПример содержимого .env:")
        print("DEVMAN_TOKEN=ваш_токен_девмана")
        print("BOT_TOKEN=ваш_токен_телеграм_бота")
        print("CHAT_ID=ваш_chat_id")
        print("\nИнструкция по получению chat_id:")
        print("  1. Напишите в Telegram @userinfobot")
        print("  2. Нажмите Start")
        print("  3. Скопируйте ваш ID")
        sys.exit(1)

    return config


config = get_config()
DEVMAN_TOKEN = config["DEVMAN_TOKEN"]
BOT_TOKEN = config["BOT_TOKEN"]
CHAT_ID = config["CHAT_ID"]

print(f"\n✅ Настройки загружены!")
print(f"   📍 CHAT_ID: {CHAT_ID}")
print(f"   🔑 DEVMAN_TOKEN: {DEVMAN_TOKEN[:10]}...")
print(f"   🤖 BOT_TOKEN: {BOT_TOKEN[:10]}...\n")

# URL для API
DEVMAN_URL = "https://dvmn.org/api/long_polling/"
TELEGRAM_URL = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

headers = {"Authorization": f"Token {DEVMAN_TOKEN}"}
timestamp = None


def get_lesson_url(lesson_title):
    slug = lesson_title.lower()
    slug = re.sub(r'[^\w\s-]', '', slug)
    slug = re.sub(r'[-\s]+', '-', slug)
    return f"https://dvmn.org/lessons/{slug}/"


def send_telegram_message(text, parse_mode="HTML"):
    try:
        payload = {
            "chat_id": CHAT_ID,
            "text": text,
            "parse_mode": parse_mode,
            "disable_web_page_preview": False
        }
        response = requests.post(TELEGRAM_URL, json=payload, timeout=10)

        if response.status_code == 200:
            print("✅ Уведомление отправлено в Telegram")
            return True
        else:
            print(f"❌ Ошибка отправки в Telegram: {response.status_code}")
            print(f"   Ответ: {response.text}")
            return False
    except requests.exceptions.Timeout:
        print("⚠️ Таймаут при отправке в Telegram")
        return False
    except Exception as e:
        print(f"❌ Ошибка при отправке в Telegram: {e}")
        return False


def format_review_message(attempt):
    lesson_title = attempt.get('lesson_title', 'Неизвестный урок')
    is_negative = attempt.get('is_negative', False)
    submitted_at = attempt.get('submitted_at', '')

    lesson_url = get_lesson_url(lesson_title)

    if is_negative:
        status_text = "❌ <b>Есть замечания</b>"
        emoji = "😔"
        color_emoji = "🔴"
        result_text = "нужно доработать"
    else:
        status_text = "✅ <b>Принято!</b>"
        emoji = "🎉"
        color_emoji = "🟢"
        result_text = "принята без замечаний"

    message = f"""
{emoji} <b>Проверка урока!</b>

📚 <b>Название:</b> {lesson_title}

📊 <b>Результат:</b> {status_text}

🕐 <b>Дата проверки:</b> {submitted_at}

🔗 <b>Ссылка на урок:</b> <a href="{lesson_url}">Перейти к уроку</a>

{color_emoji} Работа {result_text}
"""
    return message


def wait_for_internet():
    print("\n🌐 Интернет отключен. Жду восстановления...")
    send_telegram_message("🌐 Интернет отключен. Ожидаю восстановления...")

    while True:
        try:
            time.sleep(5)
            requests.get("https://dvmn.org", timeout=5)
            print("🌐 Интернет восстановлен!")
            send_telegram_message("🌐 Интернет восстановлен! Продолжаю работу.")
            return True
        except requests.exceptions.ConnectionError:
            print(".", end="", flush=True)
            continue
        except requests.exceptions.Timeout:
            print(".", end="", flush=True)
            continue


def main():
    global timestamp

    send_telegram_message(
        f"👋 <b>Бот запущен!</b>\n\n"
        f"Я буду присылать уведомления о проверках на Девмане.\n"
        f"Каждое сообщение будет содержать:\n"
        f"• Название урока\n"
        f"• Результат проверки\n"
        f"• Ссылку на урок\n\n"
        f"<i>Ожидаем новые проверки...</i>"
    )

    print("🔄 Бот запущен. Ожидаем новые проверки на Девмане...")
    print("   (Нажмите Ctrl+C для остановки)\n")

    while True:
        try:
            params = {"timestamp": timestamp} if timestamp else {}
            response = requests.get(
                DEVMAN_URL,
                headers=headers,
                params=params,
                timeout=95
            )

            if response.status_code == 200:
                data = response.json()

                request_query = data.get('request_query', [])
                if request_query:
                    print(f"🔍 Request query: {request_query}")

                if data.get('status') == 'found':
                    new_attempts = data.get('new_attempts', [])
                    last_timestamp = data.get('last_attempt_timestamp')

                    if new_attempts:
                        print(f"\n📬 Получено {len(new_attempts)} новых проверок!")

                        for attempt in new_attempts:
                            lesson_title = attempt.get('lesson_title', 'Неизвестный урок')
                            is_negative = attempt.get('is_negative', False)

                            status = "❌ Есть замечания" if is_negative else "✅ Принято"
                            print(f"  {status} - {lesson_title}")

                            message = format_review_message(attempt)
                            send_telegram_message(message)

                        timestamp = last_timestamp
                        print(f"🕐 Timestamp обновлен: {timestamp}")
                    else:
                        print("⚠️ Получен статус 'found', но нет новых проверок")

                elif data.get('status') == 'timeout':
                    timestamp = data.get('timestamp_to_request')
                    print(".", end="", flush=True)

                else:
                    print(f"⚠️ Неизвестный статус: {data.get('status')}")

            else:
                print(f"❌ Ошибка API: {response.status_code}")
                print(f"   Ответ: {response.text}")
                time.sleep(10)

        except requests.exceptions.Timeout:
            print("⏳ Таймаут запроса (95 секунд). Пробую снова...")

        except requests.exceptions.ConnectionError:
            wait_for_internet()

        except KeyboardInterrupt:
            print("\n\n👋 Бот остановлен пользователем")
            send_telegram_message("👋 Бот остановлен пользователем.")
            break

        except Exception as e:
            error_msg = f"⚠️ Непредвиденная ошибка: {e}"
            print(error_msg)
            send_telegram_message(f"⚠️ Ошибка: {e}")
            time.sleep(10)


if __name__ == "__main__":
    main()