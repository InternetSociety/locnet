import { expect, signIn, test } from './fixtures';

const editor = '/admin/database/';
const tables = [
  'backhaul', 'countries', 'country_bounds', 'damodaran_risk', 'defaults',
  'imf_inf_2024', 'iso_639_3', 'midhaul', 'power', 'solar_cache', 'solarstats',
  'technology', 'terrain', 'text', 'tower', 'un_hh_size', 'undesa_labour_share_gdp',
  'unpop_2024', 'vegetation', 'wb_gdp_cap', 'wb_pop_growth', 'wb_power_install',
  'wb_power_price',
];

test('an administrator can browse reference data through Database Admin', async ({ page }) => {
  await signIn(
    page,
    process.env.E2E_ADMIN_EMAIL ?? 'admin-e2e@example.com',
    process.env.E2E_ADMIN_PASSWORD ?? 'admin-password',
  );
  await page.getByRole('link', { name: 'Admin Panel' }).click();
  await page.getByRole('link', { name: 'Database Admin' }).click();
  await expect(page).toHaveURL(editor);

  const links = page.getByRole('complementary').getByRole('link');
  await expect(links).toHaveCount(tables.length);
  const names = await links.evaluateAll(items =>
    items.map(item => item.getAttribute('title')?.toLowerCase()),
  );
  expect(names.sort()).toEqual(tables);
  await page.getByRole('link', { name: /^Power$/i }).click();
  const content = page.getByRole('main');
  await expect(content.getByRole('cell', { name: 'power_mains_rel', exact: true })).toBeVisible();
  await expect(content.getByRole('cell', { name: 'power_solar', exact: true })).toBeVisible();
});

test('an anonymous editor visitor reaches the sign-in form', async ({ page }) => {
  await page.goto(editor);
  await expect(page).toHaveURL('/login');
  await expect(page.getByRole('button', { name: 'Sign in' })).toBeVisible();
});

test('a signed-in non-administrator cannot open the editor', async ({ page }) => {
  await signIn(page);
  const response = await page.goto(editor);
  expect(response?.status()).toBe(403);
});
