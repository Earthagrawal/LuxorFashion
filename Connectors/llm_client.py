import os
import logging
from dotenv import load_dotenv
from langchain_openai import AzureChatOpenAI, AzureOpenAIEmbeddings

load_dotenv()
logger = logging.getLogger(__name__)

# Lazy singletons — created on first call, cached for reuse
_llm_json = None
_llm_standard = None
_embedding_model = None

def get_llm(json_mode: bool = True):
    """Returns cached Azure LLM instance. Creates on first call."""
    global _llm_json, _llm_standard
    
    api_key = os.environ.get('AZURE_OPENAI_API_KEY') or os.environ.get('OPEN_AI_API_KEY')
    api_version = os.environ.get('AZURE_API_VERSION') or os.environ.get('API_VERSION') or '2024-02-15-preview'
    deployment = os.environ.get('AZURE_DEPLOYMENT_NAME') or 'gpt-4o'
    endpoint = os.environ.get('AZURE_ENDPOINT')

    if json_mode:
        if _llm_json is None:
            try:
                _llm_json = AzureChatOpenAI(
                    azure_endpoint=endpoint,
                    azure_deployment=deployment,
                    api_version=api_version,
                    api_key=api_key,
                    temperature=0,
                    model_kwargs={'response_format': {'type': 'json_object'}}
                )
                logger.info("[INIT] Azure OpenAI LLM (JSON mode) initialized.")
            except Exception as e:
                logger.error(f"[INIT] Failed to initialize Azure LLM (JSON mode): {e}")
                raise
        return _llm_json
    else:
        if _llm_standard is None:
            try:
                _llm_standard = AzureChatOpenAI(
                    azure_endpoint=endpoint,
                    azure_deployment=deployment,
                    api_version=api_version,
                    api_key=api_key,
                    temperature=0,
                )
                logger.info("[INIT] Azure OpenAI LLM (Standard mode) initialized.")
            except Exception as e:
                logger.error(f"[INIT] Failed to initialize Azure LLM (Standard mode): {e}")
                raise
        return _llm_standard


def get_embedding_model():
    """Returns cached Azure Embedding model. Creates on first call."""
    global _embedding_model
    if _embedding_model is None:
        api_key = os.environ.get('AZURE_OPENAI_API_KEY') or os.environ.get('OPEN_AI_API_KEY')
        api_version = os.environ.get('AZURE_API_VERSION') or os.environ.get('API_VERSION') or '2023-05-15'
        endpoint = os.environ.get('AZURE_ENDPOINT')
        try:
            _embedding_model = AzureOpenAIEmbeddings(
                azure_deployment="text-embedding-ada-002",
                api_version=api_version,
                api_key=api_key,
                azure_endpoint=endpoint,
                timeout=5.0,
                max_retries=1,
            )
            logger.info("[INIT] Azure Embedding model initialized.")
        except Exception as e:
            logger.error(f"[INIT] Failed to initialize Azure Embedding model: {e}")
            raise
    return _embedding_model