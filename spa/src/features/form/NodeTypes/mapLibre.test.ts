import type { Map as MapLibreMap } from 'maplibre-gl';
import { expect, test, vi } from 'vitest';
import { addMapControls, setZoomLabels } from './mapLibre';

vi.mock('maplibre-gl', () => ({
  setWorkerUrl: vi.fn(),
  NavigationControl: class {
    options: unknown;
    constructor(options: unknown) {
      this.options = options;
    }
  },
}));

test('maps have zoom only at top right and translated titles and accessible names', () => {
  const button = () => ({ title: '', setAttribute: vi.fn() });
  const plus = button();
  const minus = button();
  const container = {
    querySelector: (selector: string) =>
      selector === '.maplibregl-ctrl-zoom-in' ? plus : minus,
  } as unknown as HTMLElement;
  const addControl = vi.fn();
  const map = { addControl, getContainer: () => container } as unknown as MapLibreMap;
  addMapControls(map, 'Zoom in', 'Zoom out');
  expect(addControl).toHaveBeenCalledWith(
    expect.objectContaining({ options: { showZoom: true, showCompass: false } }),
    'top-right',
  );
  expect(addControl).toHaveBeenCalledWith(expect.anything(), 'bottom-left');
  expect([plus.title, minus.title]).toEqual(['Zoom in', 'Zoom out']);
  setZoomLabels(container, 'Acercar', 'Alejar');
  expect([plus.title, minus.title]).toEqual(['Acercar', 'Alejar']);
  expect(plus.setAttribute).toHaveBeenLastCalledWith('aria-label', 'Acercar');
  expect(minus.setAttribute).toHaveBeenLastCalledWith('aria-label', 'Alejar');
});
