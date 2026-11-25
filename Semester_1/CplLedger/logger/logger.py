import logging
from dotenv import load_dotenv
from logging import config
import json
import os

# Loading Environment Variables
load_dotenv(".env")

# Loading CONFIG PATH
try:
    # First checking if path is provided
    CONFIG_PATH: str | None = os.getenv("CONFIG_PATH", None)
    if not CONFIG_PATH:
        raise ValueError("Config Path Not Provided")
    
    # Then loading the config
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        confg = json.load(fp=f)
    
    config.dictConfig(confg)
except Exception as e:
    raise ValueError(f"Exception: {e}")

# Then making the loggers
main_logger = logging.getLogger("main")
pipeline_logger = logging.getLogger("pipeline_logger")
test_logger = logging.getLogger("tests_logger")