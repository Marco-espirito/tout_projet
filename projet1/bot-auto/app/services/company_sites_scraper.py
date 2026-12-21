import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin


def scrape_generic_careers_page(
    page_url: str,
    source_name: str = "company_site",
    card_selector: str = "a",
    title_selector: str | None = None,
    location_selector: str | None = None,
    contract_selector: str | None = None,
) -> list[dict]:
    """
    Scraper générique pour pages carrières simples.
    À adapter selon la structure réelle du site ciblé.
    """

    headers = {
        "User-Agent": "Mozilla/5.0"
    }

    response = requests.get(page_url, headers=headers, timeout=20)
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    cards = soup.select(card_selector)

    jobs = []
    seen_urls = set()

    for card in cards:
        href = card.get("href")
        if not href:
            continue

        job_url = urljoin(page_url, href)

        if job_url in seen_urls:
            continue
        seen_urls.add(job_url)

        title = None
        location = None
        contract_type = None

        if title_selector:
            title_el = card.select_one(title_selector)
            if title_el:
                title = title_el.get_text(strip=True)

        if not title:
            title = card.get_text(" ", strip=True)

        if location_selector:
            location_el = card.select_one(location_selector)
            if location_el:
                location = location_el.get_text(strip=True)

        if contract_selector:
            contract_el = card.select_one(contract_selector)
            if contract_el:
                contract_type = contract_el.get_text(strip=True)

        if not title or len(title) < 3:
            continue

        jobs.append(
            {
                "title": title,
                "company": source_name,
                "location": location or "Non précisé",
                "contract_type": contract_type or "Non précisé",
                "source": source_name,
                "url": job_url,
                "description": f"Offre détectée depuis {page_url}",
            }
        )

    return jobs