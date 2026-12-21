export const STORES = [
  { id: 'shein', name: 'SHEIN', origin: 'https://fr.shein.com', initials: 'S', color: '#222222', method: 'search', search: '/pdsearch/{query}/' },
  { id: 'hm', name: 'H&M', origin: 'https://www2.hm.com', initials: 'HM', color: '#be2132', method: 'hm', search: '/fr_fr/search-results.html?q={query}' },
  { id: 'zara', name: 'Zara', origin: 'https://www.zara.com', initials: 'Z', color: '#716752', method: 'search', search: '/fr/fr/search?searchTerm={query}' },
  { id: 'forlife', name: 'Forlife', origin: 'https://forlife-paris.com', initials: 'fl', color: '#ba7555', method: 'sitemap' },
  { id: 'patine', name: 'Patine', origin: 'https://www.patine.fr', initials: 'P', color: '#af564c', method: 'sitemap' },
];

export function storeSearchUrl(store, query) {
  if (!store.search) return null;
  return new URL(store.search.replace('{query}', encodeURIComponent(query)), store.origin).href;
}
