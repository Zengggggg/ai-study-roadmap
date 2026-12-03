from assistant_platform import Database

from app.core.config import get_settings

database = Database(get_settings().database_url)
