# Ключи API
TIMEZONE_DB_API_KEY = ""  # Ключ от TimeZoneDB
OPENWEATHER_API_KEY = ""  # Ключ от OpenWeatherMap

# Настройки расписания (в 24-часовом формате)
SCHEDULE_TIMES = ["06:00", "12:00", "18:00", "00:00"]

# Настройки логирования
LOG_FILE = "weather_bot.log"
LOG_FORMAT = "%(asctime)s - %(levelname)s - %(message)s"
LOG_LEVEL = "INFO"

# Настройки Meshtastic
MESHTASTIC_CHANNEL = "0"  # Индекс канала для отправки сообщений

# Настройки API
TIMEZONE_API_URL = "http://api.timezonedb.com/v2.1/get-time-zone"
WEATHER_API_URL = "https://api.openweathermap.org/data/2.5/weather"

# Настройки по умолчанию
DEFAULT_TIMEZONE_OFFSET = 3  # Часовой пояс по умолчанию (UTC+3)
FALLBACK_TIMEZONE_OFFSET = 5  # Запасной часовой пояс (UTC+5)
