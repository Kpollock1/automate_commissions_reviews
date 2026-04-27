import logging
import os
import sys
from logging.handlers import RotatingFileHandler

def setup_logger(name="automation", log_file="logs/automation.log", level=logging.INFO):
    """
    Sets up a logger with both console and rotating file handlers.
    """
    log_dir = os.path.dirname(log_file)
    if log_dir and not os.path.exists(log_dir):
        os.makedirs(log_dir, exist_ok=True)

    logger = logging.getLogger(name)
    logger.setLevel(level)

    # Format for logs
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )

    # Console Handler (directed to stderr so it doesn't pollute data on stdout)
    console_handler = logging.StreamHandler(sys.stderr)
    console_handler.setFormatter(formatter)
    
    # File Handler (Rotating: 1MB per file, max 5 backup files)
    file_handler = RotatingFileHandler(
        log_file, 
        maxBytes=1*1024*1024, 
        backupCount=5
    )
    file_handler.setFormatter(formatter)

    # Avoid duplicate handlers if setup_logger is called multiple times
    if not logger.handlers:
        logger.addHandler(console_handler)
        logger.addHandler(file_handler)

    return logger

# Create a default logger instance
logger = setup_logger()
