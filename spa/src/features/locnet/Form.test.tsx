import { renderToStaticMarkup } from 'react-dom/server';
import { expect, test, vi } from 'vitest';
import type { BuilderInput } from './api-generated-client';
import { ModelSubmissionErrorMessage } from './Form';
import { GEOSPATIAL_API_ERROR_MESSAGE, submitModel } from './submit';

test('displays the detail of a facility-only HTTP 400 response as an alert', async () => {
  const detail =
    'A network needs at least one access technology other than a Public Access Facility.';
  vi.stubGlobal('location', { origin: 'https://locnet.test' });
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({ detail }, { status: 400 })));
  const consoleError = vi.spyOn(console, 'error').mockImplementation(() => undefined);
  try {
    const output = await submitModel({} as BuilderInput);
    const html = renderToStaticMarkup(<ModelSubmissionErrorMessage output={output} />);
    expect(html).toContain('role="alert"');
    expect(html).toContain(detail);
  } finally {
    consoleError.mockRestore();
    vi.unstubAllGlobals();
  }
});

test('renders a model submission error as an accessible alert', () => {
  const html = renderToStaticMarkup(
    <ModelSubmissionErrorMessage
      output={{ type: 'error', message: GEOSPATIAL_API_ERROR_MESSAGE }}
    />,
  );

  expect(html).toContain('role="alert"');
  expect(html).toContain('The model could not be processed');
});

test('renders nothing when there is no model submission error', () => {
  expect(
    renderToStaticMarkup(<ModelSubmissionErrorMessage output={undefined} />),
  ).toBe('');
});
