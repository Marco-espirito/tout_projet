from app.services.company_sites_scraper import scrape_generic_careers_page


def fetch_real_jobs() -> list[dict]:
    all_jobs = []

    targets = [
        {
            "page_url": "https://example.com/careers",
            "source_name": "example_company",
            "card_selector": "a",
            "title_selector": None,
            "location_selector": None,
            "contract_selector": None,
        }
    ]

    for target in targets:
        try:
            jobs = scrape_generic_careers_page(
                page_url=target["page_url"],
                source_name=target["source_name"],
                card_selector=target["card_selector"],
                title_selector=target["title_selector"],
                location_selector=target["location_selector"],
                contract_selector=target["contract_selector"],
            )
            all_jobs.extend(jobs)
        except Exception as e:
            print(f"Erreur scraping {target['page_url']}: {e}")

    return all_jobs