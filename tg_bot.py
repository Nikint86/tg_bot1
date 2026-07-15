import os
import sys
import time
import re
import logging
import requests
from dotenv import load_dotenv
from textwrap import dedent

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)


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
        logger.error("Не найдены обязательные настройки!")
        logger.error("Проверьте файл .env. Отсутствуют:")
        for item in missing:
            logger.error(f"  • {item}")
        logger.error("Пример содержимого .env:")
        logger.error("DEVMAN_TOKEN=ваш_токен_девмана")
        logger.error("BOT_TOKEN=ваш_токен_телеграм_бота")
        logger.error("CHAT_ID=ваш_chat_id")
        logger.error("Инструкция по получению chat_id:")
        logger.error("  1. Напишите в Telegram @userinfobot")
        logger.error("  2. Нажмите Start")
        logger.error("  3. Скопируйте ваш ID")
        sys.exit(1)

    return config


def get_lesson_url(lesson_title):
    slug = lesson_title.lower()
    slug = re.sub(r'[^\w\s-]', '', slug)
    slug = re.sub(r'[-\s]+', '-', slug)
    return f"https://dvmn.org/lessons/{slug}/"


def send_telegram_message(text, bot_token, chat_id, parse_mode="HTML"):
    telegram_url = f"https://api.telegram.org/bot{bot_token}/sendMessage"

    try:
        payload = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": parse_mode,
            "disable_web_page_preview": False
        }
        response = requests.post(telegram_url, json=payload, timeout=10)
        response.raise_for_status()
        logger.debug("Сообщение успешно отправлено в Telegram")
        return True
    except requests.exceptions.HTTPError as e:
        logger.error(f"Ошибка HTTP при отправке в Telegram: {e}")
        if response.status_code == 400:
            logger.error("Проверьте правильность CHAT_ID и BOT_TOKEN")
        return False
    except requests.exceptions.Timeout:
        logger.warning("Таймаут при отправке в Telegram")
        return False
    except requests.exceptions.RequestException as e:
        logger.error(f"Ошибка при отправке в Telegram: {e}")
        return False


def format_review_message(review_attempt):
    lesson_title = review_attempt.get('lesson_title', 'Неизвестный урок')
    is_negative = review_attempt.get('is_negative', False)
    submitted_at = review_attempt.get('submitted_at', '')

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

    message = dedent(f"""\
        {emoji} <b>Проверка урока!</b>

        📚 <b>Название:</b> {lesson_title}

        📊 <b>Результат:</b> {status_text}

        🕐 <b>Дата проверки:</b> {submitted_at}

        🔗 <b>Ссылка на урок:</b> <a href="{lesson_url}">Перейти к уроку</a>

        {color_emoji} Работа {result_text}
    """)

    return message


def wait_for_internet(bot_token, chat_id):
    logger.warning("Интернет отключен. Ожидаю восстановления...")

    send_telegram_message(
        "🌐 Интернет отключен. Бот ждет восстановления...",
        bot_token,
        chat_id
    )

    dot_counter = 0
    while True:
        try:
            time.sleep(5)
            response = requests.get("https://dvmn.org", timeout=5)
            response.raise_for_status()

            logger.info("Интернет восстановлен!")
            send_telegram_message(
                "🌐 Интернет восстановлен! Продолжаю работу.",
                bot_token,
                chat_id
            )
            return

        except requests.exceptions.Timeout:
            dot_counter += 1
            if dot_counter % 6 == 0:
                logger.debug("Все еще жду интернет...")
            else:
                print(".", end="", flush=True)

        except requests.exceptions.HTTPError:
            logger.warning("Интернет есть, но сайт недоступен. Пробую снова...")
            continue

        except requests.exceptions.ConnectionError:
            dot_counter += 1
            if dot_counter % 6 == 0:
                logger.debug("Все еще жду интернет...")
            else:
                print(".", end="", flush=True)
            continue


def fetch_devman_updates(devman_url, headers, timestamp):
    query_params = {"timestamp": timestamp} if timestamp else {}

    logger.debug(f"Отправка запроса к Devman API с timestamp={timestamp}")
    response = requests.get(
        devman_url,
        headers=headers,
        params=query_params,
        timeout=95
    )
    response.raise_for_status()

    return response.json()


def main():
    load_dotenv()

    config = get_config()

    devman_token = config["DEVMAN_TOKEN"]
    bot_token = config["BOT_TOKEN"]
    chat_id = config["CHAT_ID"]

    logger.info(f"Настройки загружены: CHAT_ID={chat_id}")
    logger.debug(f"DEVMAN_TOKEN={devman_token[:10]}...")
    logger.debug(f"BOT_TOKEN={bot_token[:10]}...")

    devman_url = "https://dvmn.org/api/long_polling/"
    request_headers = {"Authorization": f"Token {devman_token}"}
    last_timestamp = None

    send_telegram_message(
        dedent(f"""\
            👋 <b>Бот запущен!</b>

            Я буду присылать уведомления о проверках на Девмане.
            Каждое сообщение будет содержать:
            • Название урока
            • Результат проверки
            • Ссылку на урок

            <i>Ожидаем новые проверки...</i>
        """),
        bot_token,
        chat_id
    )

    logger.info("Бот запущен. Ожидаем новые проверки на Девмане...")

    while True:
        try:
            long_polling_response = fetch_devman_updates(
                devman_url,
                request_headers,
                last_timestamp
            )

            response_status = long_polling_response.get('status')

            if response_status == 'found':
                new_review_attempts = long_polling_response.get('new_attempts', [])
                new_last_timestamp = long_polling_response.get('last_attempt_timestamp')

                if new_review_attempts:
                    logger.info(f"Получено {len(new_review_attempts)} новых проверок!")

                    for review_attempt in new_review_attempts:
                        lesson_title = review_attempt.get('lesson_title', 'Неизвестный урок')
                        is_negative = review_attempt.get('is_negative', False)

                        review_result = "❌ Есть замечания" if is_negative else "✅ Принято"
                        logger.info(f"  {review_result} - {lesson_title}")

                        review_message = format_review_message(review_attempt)
                        send_telegram_message(review_message, bot_token, chat_id)

                    last_timestamp = new_last_timestamp
                    logger.debug(f"Timestamp обновлен: {last_timestamp}")
                else:
                    logger.warning("Получен статус 'found', но нет новых проверок")

            elif response_status == 'timeout':
                last_timestamp = long_polling_response.get('timestamp_to_request')
                print(".", end="", flush=True)

            else:
                logger.warning(f"Неизвестный статус: {response_status}")

        except requests.exceptions.HTTPError as e:
            logger.error(f"HTTP ошибка при запросе к Devman API: {e}")
            if e.response.status_code == 401:
                logger.error("Неверный токен авторизации. Проверьте DEVMAN_TOKEN в .env")
                send_telegram_message(
                    "❌ Ошибка авторизации на Девмане. Проверьте DEVMAN_TOKEN.",
                    bot_token,
                    chat_id
                )
                time.sleep(60)
            elif e.response.status_code == 403:
                logger.error("Доступ запрещен. Проверьте права доступа.")
                send_telegram_message(
                    "❌ Доступ запрещен. Проверьте токен.",
                    bot_token,
                    chat_id
                )
                time.sleep(60)
            elif e.response.status_code == 404:
                logger.error("API эндпоинт не найден. Проверьте URL.")
                send_telegram_message(
                    "❌ API Девмана недоступен. Проверьте URL.",
                    bot_token,
                    chat_id
                )
                time.sleep(60)
            else:
                logger.error(f"Код ошибки: {e.response.status_code}")
                logger.error(f"Ответ: {e.response.text[:200]}...")
                time.sleep(10)

        except requests.exceptions.Timeout:
            logger.warning("Таймаут запроса (95 секунд). Пробую снова...")

        except requests.exceptions.ConnectionError:
            wait_for_internet(bot_token, chat_id)

        except KeyboardInterrupt:
            logger.info("Бот остановлен пользователем")
            send_telegram_message(
                "👋 Бот остановлен пользователем.",
                bot_token,
                chat_id
            )
            break

        except Exception as e:
            logger.error(f"Непредвиденная ошибка: {e}", exc_info=True)
            send_telegram_message(f"⚠️ Ошибка: {e}", bot_token, chat_id)
            time.sleep(10)


if __name__ == "__main__":
    main()