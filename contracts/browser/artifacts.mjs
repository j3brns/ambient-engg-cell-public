import { mkdirSync } from "node:fs";
import { fileURLToPath } from "node:url";

export async function capture(page, name) {
  const directory = new URL(
    "../../dist/verification/browser/",
    import.meta.url,
  );
  mkdirSync(directory, { recursive: true });
  await page.screenshot({
    path: fileURLToPath(new URL(`${name}.png`, directory)),
    fullPage: true,
  });
}
