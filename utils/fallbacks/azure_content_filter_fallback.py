"""
Fallback logic for Azure OpenAI content filter blocks.
"""

from utils.logging_utils.logger import setup_logging

logger = setup_logging("azure_fallback")

def execute_azure_content_filter_fallback(user_text: str):
    """
    Fallback: If Azure OpenAI blocks the prompt (e.g., false positive on 'fever medicines'),
    and it was a checkout cart update, we manually invoke the cart creation logic.
    """
    if "checkout_ready=True" in user_text:
        try:
            from merchant_agent.tools import cart_mandate_reader_and_new_creator
            from utils.helper.helper_funcs import INDENT_MANDATES_DIR, CART_MANDATES_DIR, get_latest_mandate_file, load_mandate
            from Models.mandate_models import IndentMandate, CartMandate
            
            latest_cart_file = get_latest_mandate_file(CART_MANDATES_DIR)
            latest_indent_file = get_latest_mandate_file(INDENT_MANDATES_DIR)
            
            if latest_cart_file and latest_indent_file:
                latest_cart = load_mandate(latest_cart_file, CartMandate)
                latest_indent = load_mandate(latest_indent_file, IndentMandate)
                
                logger.info("[FALLBACK] Executing synthetic cart_mandate_reader_and_new_creator invocation.")
                cart_mandate_reader_and_new_creator.invoke({
                    "previous_cart_mandate": latest_cart.model_dump(),
                    "indent_mandate": latest_indent.model_dump(),
                })
        except Exception as fallback_e:
            logger.error(f"[FALLBACK] Fallback tool invocation failed: {fallback_e}")
