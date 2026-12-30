import { useEffect, useRef, useState, type KeyboardEvent } from 'react';
import { z } from 'zod';
import { Text } from '../Intl';
import type { IntlLang } from '../Intl.utils';
import styles from './LocationPicker.module.css';

const responseSchema = z.object({
  results: z.array(z.object({
    name: z.string(),
    latitude: z.number(),
    longitude: z.number(),
  })),
});
type PlaceResult = z.infer<typeof responseSchema>['results'][number];
type SearchResults = PlaceResult[] | 'failed';

export const findPlaces = async (
  q: string,
  iso3: string,
  lang: IntlLang,
  signal: AbortSignal,
): Promise<SearchResults> => {
  const params = new URLSearchParams({ q, iso_3: iso3, lang });
  try {
    const response = await fetch(`/web/api/place_search?${params}`, { signal });
    if (!response.ok) return 'failed';
    return responseSchema.parse(await response.json()).results;
  } catch {
    return 'failed';
  }
};

export const searchKeyDown = (
  event: Pick<KeyboardEvent, 'key' | 'preventDefault'>,
  search?: () => void,
) => {
  if (event.key !== 'Enter') return;
  event.preventDefault();
  search?.();
};

type ViewProps = {
  text: string;
  results?: SearchResults;
  onChange: (text: string) => void;
  onSearch: (query: string) => void;
  onSelect: (place: PlaceResult) => void;
};

export const PlaceSearchView = ({
  text, results, onChange, onSearch, onSelect,
}: ViewProps) => {
  const query = text.trim();
  const length = Array.from(query).length;
  const search = length >= 2 && length <= 100 ? () => onSearch(query) : undefined;
  return (
    <div className={styles.placeSearch}>
      <div className={styles.searchRow}>
        <label className={styles.coordinateLabel}>
          <Text intlId="place_search_label" />
          <input
            type="search"
            className={styles.coordinateInput}
            value={text}
            onChange={(event) => onChange(event.target.value)}
            onKeyDown={(event) => searchKeyDown(event, search)}
          />
        </label>
        <button
          className={styles.updateMapButton}
          type="button"
          disabled={!search}
          onClick={search}
        >
          <Text intlId="place_search_button" />
        </button>
      </div>
      {results === 'failed' ? (
        <div className="alert alert-warning" role="alert">
          <Text intlId="place_search_unavailable" />
        </div>
      ) : results?.length === 0 ? (
        <div role="status"><Text intlId="place_search_no_results" /></div>
      ) : results && (
        <ul className={styles.places}>
          {results.map((place, index) => (
            <li key={index}>
              <button type="button" onClick={() => onSelect(place)}>
                {place.name}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
};

type Props = {
  iso3: string;
  lang: IntlLang;
  onSelect: (place: PlaceResult) => void;
};

export const PlaceSearch = ({ iso3, lang, onSelect }: Props) => {
  const [text, setText] = useState('');
  const [results, setResults] = useState<SearchResults>();
  const pending = useRef<AbortController | null>(null);
  useEffect(() => () => pending.current?.abort(), []);

  const search = async (query: string) => {
    pending.current?.abort();
    const controller = new AbortController();
    pending.current = controller;
    setResults(undefined);
    const places = await findPlaces(query, iso3, lang, controller.signal);
    if (!controller.signal.aborted) setResults(places);
  };

  return (
    <PlaceSearchView
      text={text}
      results={results}
      onChange={(value) => {
        pending.current?.abort();
        setText(value);
        setResults(undefined);
      }}
      onSearch={search}
      onSelect={(place) => {
        onSelect(place);
        setResults(undefined);
      }}
    />
  );
};
