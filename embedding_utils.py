import logging
import os

from env_defaults import load_default_env
import numpy as np
from openai import OpenAI, OpenAIError, RateLimitError

load_default_env()

client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
logger = logging.getLogger(__name__)


def cosine_similarity(a, b):
    return np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))


def get_embedding(text : str, model : str="text-embedding-3-small"):
    """
    Generate and return embedding from OpenAI API
    :param text: Input text
    :param model: OpenAI model
    :return: OpenAI embedding
    """
    try:
        return client.embeddings.create(input=text, model=model).data[0].embedding
    except RateLimitError as e:
        logger.error("Rate limit exceeded or insufficient quota:", e)
        return None
    except OpenAIError as e:
        logger.error("OpenAI API error:", e)
        return None
