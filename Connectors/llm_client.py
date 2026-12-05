import os
import logging
from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings

load_dotenv()
logger = logging.getLogger(__name__)

# Lazy singletons — created on first call, cached for reuse
_llm_json = None
_llm_standard = None
_embedding_model = None

# Must match the dimension of the Neo4j vector indexes (originally built with
# text-embedding-ada-002 = 1536). gemini-embedding-001 supports 768/1536/3072.
EMBEDDING_DIMENSIONS = int(os.environ.get("GEMINI_EMBEDDING_DIMENSIONS", "1536"))


def _api_key():
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY is not set. Add it to the .env file in the project root.")
    return key


def get_llm(json_mode: bool = True):
    """Returns cached Gemini LLM instance. Creates on first call."""
    global _llm_json, _llm_standard

    model = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")

    if json_mode:
        if _llm_json is None:
            try:
                _llm_json = ChatGoogleGenerativeAI(
                    model=model,
                    google_api_key=_api_key(),
                    temperature=0,
                    response_mime_type="application/json",
                )
                logger.info(f"[INIT] Gemini LLM (JSON mode, {model}) initialized.")
            except Exception as e:
                logger.error(f"[INIT] Failed to initialize Gemini LLM (JSON mode): {e}")
                raise
        return _llm_json
    else:
        if _llm_standard is None:
            try:
                _llm_standard = ChatGoogleGenerativeAI(
                    model=model,
                    google_api_key=_api_key(),
                    temperature=0,
                )
                logger.info(f"[INIT] Gemini LLM (Standard mode, {model}) initialized.")
            except Exception as e:
                logger.error(f"[INIT] Failed to initialize Gemini LLM (Standard mode): {e}")
                raise
        return _llm_standard


def get_embedding_model():
    """Returns cached Gemini embedding model. Creates on first call."""
    global _embedding_model
    if _embedding_model is None:
        model = os.environ.get("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001")
        try:
            _embedding_model = GoogleGenerativeAIEmbeddings(
                model=model,
                google_api_key=_api_key(),
                output_dimensionality=EMBEDDING_DIMENSIONS,
            )
            logger.info(f"[INIT] Gemini embedding model ({model}, {EMBEDDING_DIMENSIONS}d) initialized.")
        except Exception as e:
            logger.error(f"[INIT] Failed to initialize Gemini embedding model: {e}")
            raise
    return _embedding_model
