import logging
import os
import sys
from logging.handlers import RotatingFileHandler

def setup_logging(name: str):
    """
    Sets up logging for an agent.
    Logs to:
    1. Console (StreamHandler)
    2. logs/commerce.log (Centralized system-wide log)
    3. logs/{name}.log (Individual agent log)
    """
    formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    os.makedirs('logs', exist_ok=True)

    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False  # Prevent propagating to root logger to avoid duplicates
    
    # Check if handlers are already configured to avoid duplicates on re-initialization
    if logger.handlers:
        return logger

    # 1. Console Handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # 2. Centralized File Handler
    # central_handler = RotatingFileHandler('logs/commerce.log', maxBytes=10*1024*1024, backupCount=5, encoding='utf-8')
    # central_handler.setFormatter(formatter)
    # logger.addHandler(central_handler)

    # 3. Agent-specific File Handler
    # agent_handler = RotatingFileHandler(f'logs/{name}.log', maxBytes=5*1024*1024, backupCount=3, encoding='utf-8')
    # agent_handler.setFormatter(formatter)
    # logger.addHandler(agent_handler)

    return logger


def setup_future_logging():
    """
    Sets up a dedicated logger for future payment events.
    Logs to:
    1. Console (StreamHandler) — for terminal debugging
    2. logs/future.log — exclusively for background triggers, webhooks, and autonomous charges
    """
    formatter = logging.Formatter('%(asctime)s - [FUTURE] %(name)s - %(levelname)s - %(message)s')
    os.makedirs('logs', exist_ok=True)

    logger = logging.getLogger("future_payments")
    logger.setLevel(logging.INFO)
    logger.propagate = False

    if logger.handlers:
        return logger

    # 1. Console Handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # 2. Future-specific File Handler
    # future_handler = RotatingFileHandler('logs/future.log', maxBytes=5*1024*1024, backupCount=3, encoding='utf-8')
    # future_handler.setFormatter(formatter)
    # logger.addHandler(future_handler)

    return logger

def setup_auth_logging():
    """
    Sets up a dedicated logger for authentication events.
    Logs to:
    1. Console (StreamHandler)
    2. logs/commerce.log (Centralized system-wide log)
    3. logs/auth.log (Dedicated auth log)
    """
    os.makedirs('logs', exist_ok=True)
    
    auth_logger = logging.getLogger("mcp_server.auth")
    auth_logger.setLevel(logging.INFO)
    auth_logger.propagate = False

    if auth_logger.handlers:
        return auth_logger

    # 1. Console Handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(logging.Formatter('[AUTH] %(asctime)s - %(levelname)s - %(message)s'))
    auth_logger.addHandler(console_handler)

    # 2. Centralized File Handler
    # commerce_handler = RotatingFileHandler('logs/commerce.log', maxBytes=10*1024*1024, backupCount=5, encoding='utf-8')
    # commerce_handler.setFormatter(logging.Formatter('[AUTH] %(asctime)s - %(name)s - %(levelname)s - %(message)s'))
    # auth_logger.addHandler(commerce_handler)

    # 3. Dedicated Auth File Handler
    # auth_handler = RotatingFileHandler('logs/auth.log', maxBytes=5*1024*1024, backupCount=3, encoding='utf-8')
    # auth_handler.setFormatter(logging.Formatter('[AUTH] %(asctime)s - %(levelname)s - %(message)s'))
    # auth_logger.addHandler(auth_handler)

    return auth_logger
