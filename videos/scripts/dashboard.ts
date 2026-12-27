import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import type { Page } from 'playwright';

/** `scripts/video-takes.sh` forwards the dashboard and the app to these ports. */
const ASPIRE = 'http://localhost:18898';
export const APP = 'http://localhost:7777';

export function runIdIn(output: string): string {
  const id = /"run_id": "([^"]+)"/.exec(output)?.[1];
  if (id === undefined) {
    throw new Error(`no run_id in the output: ${output.slice(0, 200)}`);
  }
  return id;
}

/** The run of the terminal take that saved its output with `keep`, see `theme/keep.sh`. */
export function keptRunId(lesson: string): string {
  return runIdIn(readFileSync(join(import.meta.dirname, '..', '.takes', lesson, 'kept.txt'), 'utf8'));
}

/** The first page of the dashboard, without the banner about the open endpoint. */
export async function openDashboard(page: Page): Promise<void> {
  await page.goto(ASPIRE);
  await page.getByLabel('Dismiss notification').click();
}

/** The Traces page at its newest rows, without the banner about the open endpoint. The list shows old runs first. */
export async function openTraceList(page: Page, name: string): Promise<void> {
  await page.goto(`${ASPIRE}/traces`);
  await page.getByText(name).first().waitFor();
  await page.getByLabel('Dismiss notification').click();
  await page.getByText(name).first().hover();
  await page.mouse.wheel(0, 100_000);
  await page.waitForTimeout(800);
}

/** Opens the newest trace with this name. The list must be open. */
export async function openNewest(page: Page, name: string): Promise<void> {
  await page.getByText(name).last().click();
  await page.getByText('Trace detail').waitFor();
}
