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

test("a search moves the marker without submitting the model", async ({ page }) => {
  const queries: URL[] = [];
  page.on("request", (request) => {
    const url = new URL(request.url());
    if (url.pathname === "/web/api/place_search") queries.push(url);
  });
  const map = await openPicker(page);
  const input = page.getByRole("searchbox", { name: "Search for a place" });
  const search = page.getByRole("button", { name: "Search", exact: true });
  await expect(map).toBeVisible();
  const form = page.locator("main form");
  await form.evaluate((node) => {
    node.addEventListener("submit", () => node.setAttribute("data-submitted", "yes"));
  });
  await input.fill(" B ");
  await expect(search).toBeDisabled();
  await input.press("Enter");
  await input.fill("  Bali  ");
  await expect(search).toBeEnabled();
  expect(queries).toHaveLength(0);
  await input.press("Enter");
  const result = page.getByRole("button", { name: "Bali, Indonesia", exact: true });
  await expect(result).toBeVisible();
  await expect(page.getByRole("button", { name: "Bali Sea, Indonesia" })).toBeVisible();
  expect(queries).toHaveLength(1);
  expect(Object.fromEntries(queries[0].searchParams)).toEqual({
    q: "Bali", iso_3: "IDN", lang: "en",
  });
  await result.click();
  await expect(result).toHaveCount(0);
  await expect(page.getByTestId("location-0-latitude")).toHaveValue("-8.409518");
  await expect(page.getByTestId("location-0-longitude")).toHaveValue("115.188916");
  await expect(page.getByTestId("location-0-radius")).toHaveValue("2");
  await search.click();
  await expect(result).toBeVisible();
  expect(queries).toHaveLength(2);
  await page.getByRole("combobox", { name: "Choose language" }).selectOption("es");
  await expect(result).toHaveCount(0);
  await page.getByRole("searchbox", { name: "Buscar un lugar" }).fill("Bali");
  await page.getByRole("button", { name: "Buscar", exact: true }).click();
  await expect(page.getByRole("button", { name: "Mar de Bali, Indonesia" })).toBeVisible();
  expect(queries[2].searchParams.get("lang")).toBe("es");
  await expect(form).not.toHaveAttribute("data-submitted", "yes");
});

test("a place outside the country is clamped without applying a pending radius", async ({ page }) => {
  const bounds = page.waitForResponse("**/web/api/bounds/IDN");
  await openPicker(page);
  const { bbox_north, bbox_west } = await (await bounds).json();
  await page.route("**/web/api/place_search?*", (route) => route.fulfill({
    json: { results: [{ name: "Edge", latitude: 80, longitude: -40 }] },
  }));
  const radius = page.getByTestId("location-0-radius");
  await radius.fill("5");
  const input = page.getByRole("searchbox");
  await input.fill("Edge");
  await input.press("Enter");
  await page.getByRole("button", { name: "Edge", exact: true }).click();
  await expect(page.getByTestId("location-0-latitude")).toHaveValue(String(bbox_north));
  await expect(page.getByTestId("location-0-longitude")).toHaveValue(String(bbox_west));
  await expect(radius).toHaveValue("5");
});

test("old results disappear while a different country's bounds load", async ({ page }) => {
  await openPicker(page);
  const input = page.getByRole("searchbox");
  await input.fill("Bali");
  await input.press("Enter");
  const result = page.getByRole("button", { name: "Bali, Indonesia", exact: true });
  await expect(result).toBeVisible();
  let release!: () => void;
  const held = new Promise<void>((resolve) => { release = resolve; });
  await page.route("**/web/api/bounds/PER", async (route) => {
    await held;
    await route.continue();
  });
  try {
    const pending = page.waitForRequest("**/web/api/bounds/PER");
    await page.getByTestId("sel_country").selectOption("PER");
    await pending;
    await expect(result).toHaveCount(0);
    await expect(input).toHaveCount(0);
  } finally {
    release();
  }
  await expect(input).toBeVisible();
});

test("selecting the same place restores cleared coordinate fields", async ({ page }) => {
  await openPicker(page);
  const input = page.getByRole("searchbox");
  await input.fill("Bali");
  const latitude = page.getByTestId("location-0-latitude");
  const longitude = page.getByTestId("location-0-longitude");
  const choose = async () => {
    await input.press("Enter");
    await page.getByRole("button", { name: "Bali, Indonesia", exact: true }).click();
  };
  await choose();
  await latitude.clear();
  await longitude.clear();
  await choose();
  await expect(latitude).toHaveValue("-8.409518");
  await expect(longitude).toHaveValue("115.188916");
});
