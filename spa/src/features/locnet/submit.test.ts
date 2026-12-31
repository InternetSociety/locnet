import { afterEach, expect, test, vi } from 'vitest';
import type { NetworkElement } from '../form/NodeTypes/NetworkElements';
import type { LocNetModel } from './model';
import type { BuilderInput } from './api-generated-client';
import {
  GEOSPATIAL_API_ERROR_MESSAGE,
  locnetBuilderInputToModel,
  locnetModelToBuilderInput,
  submitModel,
} from './submit';

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const location = (
  overrides: Partial<NetworkElement> = {},
): NetworkElement => ({
  type: 'NetworkElement',
  isSoftDeleted: false,
  index: 0,
  number: 1,
  location_name: 'Location 1',
  latitude: -36.85,
  longitude: 174.76,
  radius: 3,
  use_model_households: false,
  households: '14',
  networkTypes: [
    {
      key: 'fwa',
      isSoftDeleted: false,
      index: 0,
      type: 'Example FWA',
      unitCount: '2',
    },
  ],
  towerType: {
    name: 'tower',
    cost_USD: '1000',
    opex_USD: '25',
    height_m: '18',
  },
  midhaulLink: [],
  backhaulLinks: [],
  power_type: 'power_mains_rel',
  ...overrides,
});

test('builds version 2 location-derived input without legacy profiles', () => {
  const legacyModel: Partial<LocNetModel> & {
    area_sqkm: number;
    households_total: number;
    debt_proportion: number;
    terrain_type: string;
    vegetation_type: string;
  } = {
    area_sqkm: 999,
    households_total: 999,
    debt_proportion: 50,
    total_potential_users: 999,
    terrain_type: 'High Variation',
    vegetation_type: 'High',
    locations: [location()],
  };

  const input = locnetModelToBuilderInput(legacyModel);

  expect(input.model_version).toBe(2);
  for (const key of ['area_sqkm', 'households_total', 'debt_proportion']) {
    expect(input).not.toHaveProperty(key);
  }
  expect(input.total_potential_users).toBe(999);
  expect(input).not.toHaveProperty('terrain_type');
  expect(input).not.toHaveProperty('vegetation_type');
  expect(input.locations?.[0]).toMatchObject({
    radius: 3,
    households: 14,
    tower_cost: 1000,
    tower_opex: 25,
    tower_height: 18,
  });
});

test('sends a null household override when modelled population is selected', () => {
  const input = locnetModelToBuilderInput({
    locations: [location({ use_model_households: true, households: '' })],
  });

  expect(input.locations?.[0]?.households).toBeNull();
  expect(input).not.toHaveProperty('households_total');
});

test('loads each saved backhaul cost into its matching link', () => {
  const model = locnetBuilderInputToModel({
    locations: [
      {
        location_name: 'Location 1',
        latitude: -36.85,
        longitude: 174.76,
        radius: 3,
        households: 14,
        network_type: [],
        sectors: [],
        network_links: [],
        backhaul_links: ['Fibre', 'Satellite'],
        backhaul_cost_base: [10, 20],
        backhaul_cost_mbps: [0.5, 2],
        power_type: 'power_mains_rel',
      },
    ],
  } as unknown as BuilderInput);

  expect(model.locations[0]?.backhaulLinks).toMatchObject([
    { monthlyCharge: '10', trafficCost_USD: '0.5' },
    { monthlyCharge: '20', trafficCost_USD: '2' },
  ]);
});

test('returns the server error and completes a failed model submission', async () => {
  const message = GEOSPATIAL_API_ERROR_MESSAGE;
  vi.stubGlobal('location', { origin: 'https://locnet.test' });
  vi.stubGlobal(
    'fetch',
    vi.fn().mockResolvedValue({
      ok: false,
      json: async () => ({ detail: message }),
    }),
  );
  vi.spyOn(console, 'error').mockImplementation(() => undefined);

  const result = await submitModel({} as BuilderInput);

  expect(result).toEqual({ type: 'error', message });
});

test('returns the geospatial message for a non-JSON 502 response', async () => {
  vi.stubGlobal('location', { origin: 'https://locnet.test' });
  vi.stubGlobal(
    'fetch',
    vi.fn().mockResolvedValue(
      new Response('<html>Bad Gateway</html>', {
        status: 502,
        statusText: 'Bad Gateway',
      }),
    ),
  );
  vi.spyOn(console, 'error').mockImplementation(() => undefined);

  const result = await submitModel({} as BuilderInput);

  expect(result).toEqual({
    type: 'error',
    message: GEOSPATIAL_API_ERROR_MESSAGE,
  });
});
