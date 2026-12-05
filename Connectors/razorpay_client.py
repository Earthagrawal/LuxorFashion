import os
import logging
import razorpay
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)

_razorpay_client = None

def get_razorpay_client():
    """Lazily initialize the Razorpay client."""
    global _razorpay_client
    if _razorpay_client is None:
        key_id = os.getenv("RAZORPAY_KEY_ID")
        key_secret = os.getenv("RAZORPAY_KEY_SECRET")
        if not key_id or not key_secret:
            raise RuntimeError(
                "Razorpay credentials not configured. "
                "Set RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET in .env"
            )
        _razorpay_client = razorpay.Client(auth=(key_id, key_secret))
        logger.info("[MPP] Razorpay client initialized (test mode)")
    return _razorpay_client
