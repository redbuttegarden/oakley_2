import json
import logging

import requests
from bs4 import BeautifulSoup
from embedding_utils import get_embedding

logging.basicConfig(format='%(asctime)s - %(levelname)s - %(message)s', level=logging.INFO)

logger = logging.getLogger(__name__)
DEFAULT_FAQ_URL = "https://redbuttegarden.org/concerts/concert-faq/"
DEFAULT_OUTPUT_PATH = "cache/faq_cache_with_embeddings.json"


def extract_faqs_from_html(html: bytes | str) -> list[dict[str, str]]:
    soup = BeautifulSoup(html, 'html.parser')
    faqs: list[dict[str, str]] = []
    for faq in soup.select('.accordion-item'):
        question = faq.select_one('.accordion-button')
        answer = faq.select_one('.accordion-body')
        if not question or not answer:
            continue
        faqs.append(
            {
                "question": question.get_text(strip=True),
                "answer": answer.get_text(strip=True),
            }
        )
    return faqs


def build_faq_cache(
    faqs: list[dict[str, str]],
    embedding_fn=get_embedding,
) -> list[dict[str, str | list[float] | None]]:
    faq_cache: list[dict[str, str | list[float] | None]] = []
    for faq in faqs:
        faq_cache.append(
            {
                "question": faq["question"],
                "answer": faq["answer"],
                "embedding": embedding_fn(faq["question"] + " " + faq["answer"]),
            }
        )
    return faq_cache


def generate_faq_cache(
    url: str = DEFAULT_FAQ_URL,
    output_path: str = DEFAULT_OUTPUT_PATH,
    request_get=requests.get,
    embedding_fn=get_embedding,
) -> list[dict[str, str | list[float] | None]]:
    response = request_get(url)
    response.raise_for_status()
    faqs = extract_faqs_from_html(response.content)

    logger.info(f"FAQ data extracted successfully from {url}.")
    logger.info(f"Number of FAQs: {len(faqs)}")
    if faqs:
        logger.info(f"Example FAQ: {faqs[0]}")

    faq_cache = build_faq_cache(faqs, embedding_fn=embedding_fn)
    with open(output_path, 'w') as output_file:
        json.dump(faq_cache, output_file)

    return faq_cache


def main() -> None:
    generate_faq_cache()
    print("FAQ cache with embeddings generated successfully.")


if __name__ == "__main__":
    main()
