import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, expect, test, vi } from 'vitest';
import { IntlContext } from '../Intl.utils';
import { findPlaces, PlaceSearchView, searchKeyDown } from './PlaceSearch';

vi.mock('../domJson', () => ({
  getDomJson: () => [
    { element: 'place_search_label', en: 'Search for a place', es: 'Buscar un lugar' },
    { element: 'place_search_button', en: 'Search', es: 'Buscar' },
    {
      element: 'place_search_no_results',
      en: 'No places found.',
      es: 'No se encontraron lugares.',
    },
    {
      element: 'place_search_unavailable',
      en: 'Place search is not available.',
      es: 'La búsqueda de lugares no está disponible.',
    },
  ],
}));

const place = { name: 'Bali, Indonesia', latitude: -8.409518, longitude: 115.188916 };
const render = (
  text: string,
  results?: typeof place[] | 'failed',
  lang: 'en' | 'es' = 'en',
) => renderToStaticMarkup(
  <IntlContext.Provider value={{ lang, setLang: vi.fn() }}>
    <PlaceSearchView
      text={text}
      results={results}
      onChange={vi.fn()}
      onSearch={vi.fn()}
      onSelect={vi.fn()}
    />
  </IntlContext.Provider>,
);

afterEach(() => vi.unstubAllGlobals());

test('search availability uses the trimmed length', () => {
  for (const text of ['', ' x ', 'a'.repeat(101)]) {
    expect(render(text)).toMatch(/<button[^>]*disabled/);
  }
  for (const text of [' ab ', 'a'.repeat(100)]) {
    expect(render(text)).not.toContain('disabled');
  }
});

test('Enter prevents form submission even when search is disabled', () => {
  const preventDefault = vi.fn();
  const search = vi.fn();
  searchKeyDown({ key: 'a', preventDefault }, search);
  expect(search).not.toHaveBeenCalled();
  searchKeyDown({ key: 'Enter', preventDefault }, undefined);
  expect(preventDefault).toHaveBeenCalledOnce();
  searchKeyDown({ key: 'Enter', preventDefault }, search);
  expect(search).toHaveBeenCalledOnce();
});

test('an explicit search sends the country, query and language once', async () => {
  const fetch = vi.fn().mockResolvedValue(Response.json({ results: [place] }));
  vi.stubGlobal('fetch', fetch);
  const results = await findPlaces('Bali & Co', 'IDN', 'es', new AbortController().signal);
  expect(fetch).toHaveBeenCalledOnce();
  expect(fetch.mock.calls[0][0]).toBe('/web/api/place_search?q=Bali+%26+Co&iso_3=IDN&lang=es');
  expect(results).toEqual([place]);
  expect(render('Bali', results)).toMatch(/Search for a place.*>Search<.*>Bali, Indonesia</);
});

test('empty and failed searches have distinct localised messages', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 502 })));
  const results = await findPlaces('Bali', 'IDN', 'es', new AbortController().signal);
  expect(render('Bali', results)).toContain('Place search is not available.');
  expect(render('Bali', results, 'es')).toContain('La búsqueda de lugares no está disponible.');
  expect(render('Bali', [])).toContain('No places found.');
  expect(render('Bali', [], 'es')).toMatch(/Buscar un lugar.*>Buscar<.*No se encontraron lugares\./);
});
