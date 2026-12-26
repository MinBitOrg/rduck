// The main flow of the example app, in a browser, against the project in RDUCK_PROJECT.
import { readFileSync } from "node:fs";
import { join } from "node:path";

import { type Browser, expect, type Page, test } from "@playwright/test";

const env = Object.fromEntries(
  readFileSync(join(process.env.RDUCK_PROJECT ?? "", ".env"), "utf8")
    .split("\n")
    .filter((line) => line.includes("=") && !line.startsWith("#"))
    .map((line) => [line.slice(0, line.indexOf("=")), line.slice(line.indexOf("=") + 1)]),
);
const URL = `http://localhost:${env.RDUCK_PORT}/`;

async function open(browser: Browser, name: string): Promise<Page> {
  const context = await browser.newContext({ viewport: { width: 1440, height: 800 } });
  const page = await context.newPage();
  await page.goto(URL);
  await page.getByLabel("Email").fill(`${name}@example.com`);
  await page.getByLabel("Password").fill(env.RDUCK_DEMO_PASSWORD ?? "");
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.getByRole("columnheader", { name: "Category" })).toBeVisible();
  await page.getByLabel("Year").selectOption("2026");
  return page;
}

const target = (page: Page, name: string) => page.getByRole("button", { name: `${name}: target` });
const input = (page: Page) => page.getByRole("textbox");
/** A new value each time, so that the tests can run again on the same project. */
const amount = () => String(1000 + Math.floor(Math.random() * 8999));
const shown = (value: string) => Number(value).toLocaleString("en-IE");

test("a manager changes a target and sees it in the history", async ({ browser }) => {
  const page = await open(browser, "bruno");
  const cell = target(page, "Books, March");
  const value = amount();
  await cell.click();
  await page.keyboard.type(value);
  await page.keyboard.press("Enter");
  await expect(cell).toContainText(shown(value));
  await expect(target(page, "Camping, March")).toBeFocused();

  await cell.click();
  const panel = page.getByRole("complementary");
  await expect(panel.getByRole("listitem").first()).toContainText(shown(value));
  await expect(panel.getByRole("listitem").first()).toContainText("Bruno Manager");
  await page.reload();
  await expect(cell).toContainText(shown(value));
});

test("when two people change a target, the second one chooses", async ({ browser }) => {
  const [bruno, carla] = [await open(browser, "bruno"), await open(browser, "carla")];
  const name = "Audio, May";
  const [first, second, third] = [amount(), amount(), amount()];
  const type = async (page: Page, value: string) => {
    await input(page).fill(value);
    await input(page).press("Enter");
  };
  const edit = async (page: Page) => {
    await target(page, name).focus();
    await page.keyboard.press("Enter");
  };

  await edit(carla);
  await edit(bruno);
  await type(bruno, first);
  await expect(target(bruno, name)).toContainText(shown(first));
  await type(carla, second);

  const dialog = carla.getByRole("dialog", { name: "Bruno Manager changed this target first" });
  await expect(dialog).toContainText(shown(first));
  await expect(dialog).toContainText(shown(second));
  await carla.keyboard.press("Escape"); // a choice is needed, so this does nothing
  await expect(dialog).toBeVisible();
  if (process.env.SCREENSHOT) await carla.screenshot({ path: process.env.SCREENSHOT });
  await dialog.getByRole("button", { name: `Save mine, ${shown(second)}` }).click();
  await expect(dialog).toBeHidden();
  await expect(target(carla, name)).toContainText(shown(second));

  // Now the other way round: Bruno still sees his own value, and this time keeps Carla's.
  await edit(bruno);
  await type(bruno, third);
  const answer = bruno.getByRole("dialog", { name: "Carla Manager changed this target first" });
  await answer.getByRole("button", { name: `Keep ${shown(second)}` }).click();
  await expect(target(bruno, name)).toContainText(shown(second));
});

test("a dropped connection does not lose or repeat an edit", async ({ browser }) => {
  const page = await open(browser, "bruno");
  const value = amount();
  let answersToLose = 1;
  await page.route("**/api/targets/1/**", async (route) => {
    if (route.request().method() !== "PUT" || answersToLose-- <= 0) return route.continue();
    await route.fetch(); // the server saves it, and then the answer gets lost
    return route.abort("connectionreset");
  });
  const cell = target(page, "Toys, June");
  await cell.focus();
  await page.keyboard.press("Enter");
  await input(page).fill(value);
  await input(page).press("Enter");
  await expect(cell).not.toHaveAttribute("aria-busy", "true");
  await expect(cell).toContainText(shown(value));
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await cell.focus();
  const entries = page.getByRole("complementary").getByRole("listitem");
  await expect(entries.filter({ hasText: shown(value) }).first()).toContainText("Bruno Manager");
});

test("an unclear amount is not saved", async ({ browser }) => {
  const page = await open(browser, "bruno");
  await target(page, "Wine, July").focus();
  await page.keyboard.press("Enter");
  await input(page).fill("1,5");
  await input(page).press("Enter");
  await expect(page.getByRole("alert")).toContainText("Enter an amount, such as 1,250.50");
  await input(page).press("Escape");
  await expect(target(page, "Wine, July")).toBeFocused();
});

test("other stores and readers cannot edit", async ({ browser }) => {
  const bruno = await open(browser, "bruno");
  await bruno.getByLabel("Store").selectOption({ label: "Antwerp 1" });
  await expect(bruno.getByText("You can only read this store.")).toBeVisible();
  await target(bruno, "Books, March").focus();
  await bruno.keyboard.press("Enter");
  await expect(input(bruno)).toHaveCount(0);

  const dana = await open(browser, "dana");
  await expect(dana.getByText("You can only read this store.")).toBeVisible();
});

test("the API docs work without the internet", async ({ browser }) => {
  const page = await open(browser, "dana");
  const outside: string[] = [];
  page.on("request", (request) => {
    if (!request.url().startsWith(URL) && !request.url().startsWith("data:")) {
      outside.push(request.url());
    }
  });
  await page.goto(`${URL}api/docs`);
  await expect(page.getByText("/api/targets/{store_id}/{category_id}/{month}").first()).toBeVisible();
  expect(outside).toEqual([]);
});
