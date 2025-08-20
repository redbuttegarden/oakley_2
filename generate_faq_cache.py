import json
import logging
import os

import requests
from bs4 import BeautifulSoup
from openai import OpenAI

from embedding_utils import get_embedding

logging.basicConfig(format='%(asctime)s - %(levelname)s - %(message)s', level=logging.INFO)

client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
logger = logging.getLogger(__name__)

# Fetch FAQ content from the URL
url = "https://redbuttegarden.org/concerts/concert-faq/"
response = requests.get(url)
soup = BeautifulSoup(response.content, 'html.parser')

# Extract questions and answers
faqs = []
for faq in soup.select('.accordion-item'):
    question = faq.select_one('.accordion-button').get_text(strip=True)
    answer = faq.select_one('.accordion-body').get_text(strip=True)
    faqs.append({"question": question, "answer": answer})

logger.info(f"FAQ data extracted successfully from {url}.")
logger.info(f"Number of FAQs: {len(faqs)}")
logger.info(f"Example FAQ: {faqs[0]}")

# Generate embeddings and store data
for faq in faqs:
    faq['embedding'] = get_embedding(faq['question'] + " " + faq['answer'])
    logger.info(f"Generated embedding for FAQ: {faq['question']}")
    logger.info(f"Embedding: {faq['embedding']}")

# Save to JSON file
with open('cache/faq_cache_with_embeddings.json', 'w') as f:
    json.dump(faqs, f)

print("FAQ cache with embeddings generated successfully.")
