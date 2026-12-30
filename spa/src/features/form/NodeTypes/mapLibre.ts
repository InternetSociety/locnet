import { useCallback, useEffect, useRef } from 'react';
import { useIntlIdOrText } from '../Intl.utils';
import { NavigationControl, setWorkerUrl, type Map as MapLibreMap } from 'maplibre-gl';
import mapLibreWorkerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';
import 'maplibre-gl/dist/maplibre-gl.css';

// MapLibre resolves its worker relative to the application bundle, but Vite
// does not discover that runtime-generated URL. Importing the worker as a Vite
// worker entry emits it (and its dependencies) and gives MapLibre a valid URL.
setWorkerUrl(mapLibreWorkerUrl);

// The style URL is provided by the browser-service route so the tile
// provider and its API key stay server-side. Cache the lookup for the session.
let mapStyleUrlPromise: Promise<string> | undefined;

export const getMapStyleUrl = (): Promise<string> => {
  if (!mapStyleUrlPromise) {
    mapStyleUrlPromise = fetch('/web/api/map_config')
      .then((response) => {
        if (!response.ok) {
          throw new Error(`Map configuration returned HTTP ${response.status}`);
        }
        return response.json();
      })
      .then((body: { style_url: string }) => body.style_url);
  }
  return mapStyleUrlPromise;
};

export const setZoomLabels = (
  container: HTMLElement,
  zoomIn: string,
  zoomOut: string,
) => {
  const label = (direction: string, text: string) => {
    const button = container.querySelector<HTMLButtonElement>(
      `.maplibregl-ctrl-zoom-${direction}`,
    );
    if (button) {
      button.title = text;
      button.setAttribute('aria-label', text);
    }
  };
  label('in', zoomIn);
  label('out', zoomOut);
};

export const addMapControls = (
  map: MapLibreMap,
  zoomIn: string,
  zoomOut: string,
) => {
  map.addControl(
    new NavigationControl({ showZoom: true, showCompass: false }),
    'top-right',
  );
  setZoomLabels(map.getContainer(), zoomIn, zoomOut);

  let link: HTMLAnchorElement;
  map.addControl({
    onAdd() {
      link = document.createElement('a');
      link.className = 'maplibregl-ctrl';
      link.href = 'https://www.maptiler.com/';
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      const image = document.createElement('img');
      image.alt = 'MapTiler';
      image.src = '/web/api/tiles/resources/logo.svg';
      image.width = 100;
      link.append(image);
      return link;
    },
    onRemove() {
      link.remove();
    },
  }, 'bottom-left');
};

// MapLibre creates the buttons once. A language change must preserve the viewport.
export const useMapControls = () => {
  const zoomIn = useIntlIdOrText('map_zoom_in', undefined) ?? 'Zoom in';
  const zoomOut = useIntlIdOrText('map_zoom_out', undefined) ?? 'Zoom out';
  const container = useRef<HTMLElement | null>(null);
  const labels = useRef({ zoomIn, zoomOut });
  useEffect(() => {
    labels.current = { zoomIn, zoomOut };
    if (container.current) setZoomLabels(container.current, zoomIn, zoomOut);
  }, [zoomIn, zoomOut]);

  return useCallback((map: MapLibreMap) => {
    container.current = map.getContainer();
    addMapControls(map, labels.current.zoomIn, labels.current.zoomOut);
  }, []);
};
