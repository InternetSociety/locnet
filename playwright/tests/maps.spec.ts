import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";

const style = "/web/api/tiles/maps/hybrid-v4/style.json";
const logo = "/web/api/tiles/resources/logo.svg";

async function openPicker(page: Page) {
  await page.goto("/");
  await page.getByTestId("sel_country").selectOption("IDN");
  await page.getByTestId("sel_tech").click();
  await page.locator('input[value="FWA"]').check();
  await page.getByTestId("net_elements").click();
  await page.getByTestId("add_network_location").click();
  return page.getByTestId("location-0-map");
}

test("tile requests without page headers are forbidden", async ({ request }) => {
  expect((await request.get(style)).status()).toBe(403);
});

test("the picker loads the style and logo and zooms by one level", async ({ page }) => {
  const responses = new Map<string, number>();
  page.on("response", (response) => {
    responses.set(new URL(response.url()).pathname, response.status());
  });
  const map = await openPicker(page);
  const zoomIn = map.getByRole("button", { name: "Zoom in" });
  const zoomOut = map.getByRole("button", { name: "Zoom out" });
  await expect(zoomIn).toBeVisible();
  await expect(zoomOut).toBeVisible();
  await expect(map.locator(".maplibregl-ctrl-compass")).toHaveCount(0);
  const link = map.getByRole("link", { name: "MapTiler", exact: true });
  await expect(link).toHaveAttribute("href", "https://www.maptiler.com/");
  await expect(link.getByRole("img")).toBeVisible();
  await expect.poll(() => responses.get(style)).toBe(200);
  await expect.poll(() => responses.get(logo)).toBe(200);

  const offset = () => map.evaluate((element) => {
    const box = element.getBoundingClientRect();
    const marker = element.querySelector(".maplibregl-marker")!.getBoundingClientRect();
    return marker.x + marker.width / 2 - box.x - box.width / 2;
  });
  await expect.poll(offset).toBeCloseTo(0, 0);
  const width = await map.evaluate((element) => element.clientWidth);
  await map.click({ position: { x: width / 2 + 50, y: 150 } });
  await expect.poll(offset).toBeGreaterThan(45);
  const start = await offset();
  await zoomIn.click();
  await expect.poll(async () => Math.abs(await offset() - 2 * start)).toBeLessThan(2);
  await zoomOut.click();
  await expect.poll(async () => Math.abs(await offset() - start)).toBeLessThan(2);
  await page.getByRole("combobox", { name: "Choose language" }).selectOption("es");
  await expect(map.getByRole("button", { name: "Acercar" })).toBeVisible();
  await expect(map.getByRole("button", { name: "Alejar" })).toBeVisible();
});
