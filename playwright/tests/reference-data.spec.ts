import { randomUUID } from 'node:crypto';
import { expect, signIn, test } from './fixtures';

const admin = '/admin/reference-data';

test('reference data requires an administrator', async ({ page }) => {
  await page.goto(admin);
  await expect(page).toHaveURL('/login');
  await signIn(page);
  await expect(page.getByRole('link', { name: 'Reference Data' })).toHaveCount(0);
  expect((await page.goto(admin))?.status()).toBe(403);
});

test('review a mapping and publish a release', async ({ page, browser }) => {
  await signIn(page, process.env.E2E_ADMIN_EMAIL ?? 'admin-e2e@example.com',
    process.env.E2E_ADMIN_PASSWORD ?? 'admin-password');
  await page.getByRole('link', { name: 'Reference Data' }).click();
  const section = page.getByRole('region', { name: 'Labour share', exact: true });
  const current = section.locator('dd').first();
  const previous = await current.innerText();
  const id = randomUUID();
  const label = `Release ${id}`;
  // Keep the seed's country values across the two browser projects and retries.
  const values = `ALB=47.3 ARG=51.2 ARM=51.4 AUS=55.4 AUT=60.5 BDI=37.3 BEL=63.9 BEN=36.1 BFA=52.8
BGR=50.5 BIH=53.9 BOL=56.2 BRA=59.7 BRN=25.7 BTN=44.8 BWA=41.3 CAN=60.1 CHE=70.6
CHL=52.6 CIV=30.7 CMR=45.4 COL=47.3 CPV=43.2 CRI=55.5 CYP=46.8 CZE=54.9 DEU=61.0
DNK=58.1 DOM=47.5 ECU=55.2 EGY=41.8 ESP=57.9 EST=58.6 FIN=55.0 FRA=60.1 GBR=58.0
GRC=55.9 GTM=46.6 HND=57.2 HRV=57.1 HUN=46.1 IDN=58.3 IND=56.8 IRL=31.3 ISL=62.7
ITA=56.4 JAM=53.3 JOR=44.8 JPN=53.7 KEN=34.4 LAO=45.7 LKA=34.4 LSO=54.4 LTU=55.7
LUX=55.0 LVA=62.1 MDA=60.6 MEX=35.0 MLI=40.1 MNG=34.0 MRT=38.3 MUS=42.5 NAM=49.8
NER=30.6 NIC=46.7 NLD=62.1 NOR=47.1 NPL=45.4 PAN=37.8 PER=46.2 PHL=44.8 POL=49.2
PRT=57.1 PRY=45.1 ROU=42.2 SEN=39.8 SLE=39.3 SLV=49.3 SRB=51.1 SVK=53.0 SVN=58.9
SWE=52.3 THA=45.6 TJK=20.0 TLS=31.5 TTO=44.7 TUN=44.8 TUR=35.8 TZA=53.5 URY=55.1 VEN=9.7
VUT=59.8 ZMB=37.1 ZWE=51.6`;
  const csv = [
    'ref_area,source,indicator,time,obs_value,obs_status',
    ...values.split(/\s+/).map(item => {
      const [country, rate] = item.split('=');
      return `${country},XA:2137,LAP_2GDP_NOC_RT,2024,${rate},`;
    }),
    `${id},XA:2137,LAP_2GDP_NOC_RT,2024,42,`,
  ].join('\n');
  await section.getByLabel('Release label').fill(label);
  await section.getByLabel('File', { exact: true }).setInputFiles({
    name: 'labour.csv', mimeType: 'text/csv', buffer: Buffer.from(csv),
  });
  await section.getByRole('button', { name: 'Upload' }).click();
  await page.getByLabel(id).selectOption({ label: 'Not a country or territory' });
  await page.getByRole('button', { name: 'Continue' }).click();
  await expect(page.getByRole('heading', { name: 'Import report' })).toBeVisible();
  await expect(page.getByText('95', { exact: true })).toBeVisible();
  await expect(page.getByText('94', { exact: true }).first()).toBeVisible();
  await page.getByRole('button', { name: 'Replace ilo_labour_share' }).click();
  await expect(current).toHaveText(label);
  await section.getByText('Earlier imports').click();
  await expect(section.getByText(previous, { exact: true })).toBeVisible();
  const visitor = await browser.newPage();
  await visitor.goto('/data-sources');
  await expect(visitor.getByText(label, { exact: true })).toBeVisible();
  await visitor.close();
});
