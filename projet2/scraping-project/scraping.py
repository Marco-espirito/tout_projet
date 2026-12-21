import requests
from bs4 import BeautifulSoup
import time

def scrape_book_detail(book_url):
    try:
        response = requests.get(book_url, timeout=10)
        response.raise_for_status()
    except requests.exceptions.RequestException as e:
        print(f"Error fetching {book_url}: {e}")
        return {}  # 👈 dict vide pour ne pas planter ensuite
    
    soup = BeautifulSoup(response.text, 'html.parser')
    
    # Description
    desc_div = soup.find('div', id='product_description')
    if desc_div:
        description = desc_div.find_next_sibling('p').text.strip()
    else:
        description = ""
    
    # Helper pour le tableau (à toi d'écrire ou utilise mon snippet ci-dessus)
    def get_table_value(label):
        th = soup.find('th', string=label)
        return th.find_next_sibling('td').text.strip() if th else ''
    
    upc = get_table_value('UPC')
    availability = get_table_value('Availability')
    
    # Catégorie
    breadcrumb = soup.find('ul', class_='breadcrumb')
    lis = breadcrumb.find_all('li')
    category = lis[-2].text.strip()
    
    return {
        'description': description,
        'upc': upc,
        'availability': availability,
        'category': category
    }