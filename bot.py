import json
import subprocess
import requests
import time
import schedule
from datetime import datetime, timezone, UTC, timedelta
from typing import Tuple
import logging
from config import *

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL),
    format=LOG_FORMAT,
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler()
    ]
)

class WeatherBot:
    def __init__(self):
        self.local_tz = None
        self.timezone_offset = None
        
    def get_meshtastic_info(self) -> Tuple[float, float]:
        try:
            result = subprocess.run(['meshtastic', '--info'], 
                                  capture_output=True, 
                                  text=True)
            
            if result.returncode != 0:
                logging.error(f"Meshtastic command failed: {result.stderr}")
                raise ValueError("Meshtastic command failed")
                
            output = result.stdout
            nodes_start = output.find('Nodes in mesh: {')
            if nodes_start == -1:
                logging.error("Не найден раздел 'Nodes in mesh' в выводе")
                raise ValueError("Не найден раздел 'Nodes in mesh' в выводе")
                
            nodes_json = output[nodes_start + len('Nodes in mesh: '):]
            nodes_end = nodes_json.find('\n\nPreferences:')
            if nodes_end == -1:
                nodes_end = len(nodes_json)
            nodes_json = nodes_json[:nodes_end]
            
            data = json.loads(nodes_json)
            
            if not data:
                logging.error("Нет узлов в mesh сети")
                raise ValueError("Нет узлов в mesh сети")
                
            first_node_id = next(iter(data))
            first_node = data[first_node_id]
            
            if "position" not in first_node:
                logging.error("У первого узла нет координат")
                raise ValueError("У первого узла нет координат")
                
            pos = first_node["position"]
            logging.info(f"Получены координаты: {pos['latitude']}, {pos['longitude']}")
            return pos["latitude"], pos["longitude"]
            
        except Exception as e:
            logging.error(f"Ошибка при получении координат: {e}")
            raise

    def get_timezone(self, lat: float, lon: float) -> timezone:
        try:
            url = f"{TIMEZONE_API_URL}?key={TIMEZONE_DB_API_KEY}&format=json&by=position&lat={lat}&lng={lon}"
            
            response = requests.get(url, timeout=10)
            response.raise_for_status()
            data = response.json()
            
            if data['status'] != 'OK':
                logging.warning(f"Timezone API error: {data.get('message', 'Unknown error')}")
                return timezone(timedelta(hours=DEFAULT_TIMEZONE_OFFSET))
                
            gmt_offset = int(data['gmtOffset'])
            self.timezone_offset = gmt_offset
            tz = timezone(timedelta(seconds=gmt_offset))
            logging.info(f"Получен часовой пояс: UTC{gmt_offset//3600:+d}")
            return tz
            
        except Exception as e:
            logging.error(f"Ошибка при получении часового пояса: {e}")
            return timezone(timedelta(hours=FALLBACK_TIMEZONE_OFFSET))

    def get_local_time(self) -> datetime:
        if self.local_tz is None:
            raise ValueError("Часовой пояс не инициализирован")
        return datetime.now(self.local_tz)

    def get_weather(self, lat: float, lon: float) -> str:
        try:
            url = f"{WEATHER_API_URL}?lat={lat}&lon={lon}&appid={OPENWEATHER_API_KEY}&units=metric&lang=ru"
            
            response = requests.get(url, timeout=10)
            response.raise_for_status()
            
            weather_data = response.json()
            
            temp = weather_data["main"]["temp"]
            description = weather_data["weather"][0]["description"]
            humidity = weather_data["main"]["humidity"]
            wind_speed = weather_data["wind"]["speed"]
            
            pressure_mmhg = weather_data["main"]["pressure"] * 0.750062
            
            current_time = self.get_local_time().strftime("%H:%M")
            
            message = f"[{current_time}] Погода: {temp:.0f}°C, {description}, давление {pressure_mmhg:.0f} мм.рт.ст, влажн. {humidity}%, ветер {wind_speed:.0f} м/с"
            
            logging.info(f"Сформировано сообщение о погоде: {message}")
            return message
            
        except Exception as e:
            logging.error(f"Ошибка при получении погоды: {e}")
            current_time = self.get_local_time().strftime("%H:%M")
            return f"[{current_time}] Ошибка получения погоды"

    def send_meshtastic_message(self, message: str) -> bool:
        try:
            result = subprocess.run(
                ['meshtastic', '--ch-index', MESHTASTIC_CHANNEL, '--sendtext', message],
                capture_output=True,
                text=True,
                timeout=30
            )
            
            if result.returncode == 0:
                logging.info("Сообщение отправлено успешно")
                return True
            else:
                logging.error(f"Ошибка отправки сообщения: {result.stderr}")
                return False
                
        except subprocess.TimeoutExpired:
            logging.error("Таймаут при отправке сообщения")
            return False
        except Exception as e:
            logging.error(f"Ошибка при отправке сообщения: {e}")
            return False

    def send_weather_update(self):
        logging.info("Запуск отправки погоды по расписанию")
        
        try:
            lat, lon = self.get_meshtastic_info()
            logging.info(f"Координаты: {lat}, {lon}")
            
            weather_message = self.get_weather(lat, lon)
            logging.info(f"Сообщение для отправки: {weather_message}")
            
            success = self.send_meshtastic_message(weather_message)
            if success:
                logging.info("Отправка завершена успешно")
            else:
                logging.error("Не удалось отправить сообщение")
            
        except Exception as e:
            logging.error(f"Ошибка в send_weather_update: {e}")

    def check_schedule(self):
        jobs = schedule.get_jobs()
        logging.info(f"Активные задания: {len(jobs)}")
        for job in jobs:
            next_run = job.next_run.astimezone(self.local_tz) if job.next_run else "N/A"
            logging.info(f"Задание: {job} - Следующий запуск: {next_run}")

    def schedule_jobs(self):
        schedule.clear()
        
        for time_str in SCHEDULE_TIMES:
            schedule.every().day.at(time_str).do(self.send_weather_update)
            logging.info(f"Запланирована отправка на {time_str} (локальное время)")
        
        next_run_utc = schedule.next_run().astimezone(UTC) if schedule.next_run() else None
        logging.info(f"Следующая отправка в UTC: {next_run_utc}")

    def run(self):
        logging.info("Запуск бота погоды")
        
        try:
            lat, lon = self.get_meshtastic_info()
            self.local_tz = self.get_timezone(lat, lon)
            
            utc_now = datetime.now(UTC)
            local_now = self.get_local_time()
            
            logging.info(f"UTC время: {utc_now.strftime('%Y-%m-%d %H:%M:%S')}")
            logging.info(f"Локальное время: {local_now.strftime('%Y-%m-%d %H:%M:%S')}")
            logging.info(f"Часовой пояс: UTC{self.timezone_offset//3600:+d}")
            
            self.schedule_jobs()
            
            logging.info("Тестовая отправка при запуске...")
            self.send_weather_update()
            
            logging.info("Бот запущен. Расписание отправки (локальное время):")
            logging.info("- 06:00")
            logging.info("- 12:00")
            logging.info("- 18:00")
            logging.info("- 00:00")
            
            self.check_schedule()
            
            while True:
                try:
                    schedule.run_pending()
                    
                    if datetime.now().minute == 0:
                        current_local = self.get_local_time()
                        logging.info(f"Текущее локальное время: {current_local.strftime('%Y-%m-%d %H:%M:%S')}")
                        self.check_schedule()
                    
                    time.sleep(60)
                    
                except KeyboardInterrupt:
                    logging.info("Остановка бота по запросу пользователя")
                    break
                except Exception as e:
                    logging.error(f"Ошибка в основном цикле: {e}")
                    time.sleep(60)
                    
        except Exception as e:
            logging.error(f"Критическая ошибка при запуске: {e}")

def main():
    bot = WeatherBot()
    bot.run()

if __name__ == "__main__":
    main()