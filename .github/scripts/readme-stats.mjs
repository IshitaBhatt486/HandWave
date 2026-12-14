// Writes "1.2k stars · 3.4k downloads" into README.md, between <!-- stats:start --> and <!-- stats:end -->.
// A number appears only once it reaches THRESHOLD, so small numbers are never shown.
import { readFile, writeFile } from "node:fs/promises";
import { pathToFileURL } from "node:url";

export const THRESHOLD = 1000;
const MARKS = /<!-- stats:start -->[\s\S]*?<!-- stats:end -->/;

// Always rounded down, so the README never claims more than there is.
export function short(n) {
  if (n < 1000) return String(n);
  const [size, unit] = n < 1_000_000 ? [1000, "k"] : [1_000_000, "M"];
  return `${Math.floor((n / size) * 10) / 10}${unit}+`;
}

export function statsLine(counts, threshold = THRESHOLD) {
  return Object.entries(counts)
    .filter(([, n]) => Number.isFinite(n) && n >= threshold)
    .map(([name, n]) => `**${short(n)}** ${name}`)
    .join(" · ");
}

export function updateReadme(text, line) {
  if (!MARKS.test(text)) throw new Error("README.md has no stats markers");
  return text.replace(MARKS, () => `<!-- stats:start -->${line ? `\n${line}\n` : ""}<!-- stats:end -->`);
}

// Checksum files are downloaded by scripts and are not people using the app.
export const countDownloads = (releases) =>
  releases.flatMap((r) => r.assets).filter((a) => !/\.(sha256|sig|yml|blockmap)$/.test(a.name)).reduce((sum, a) => sum + a.download_count, 0);

async function github(path) {
  const res = await fetch(`https://api.github.com/repos/${process.env.GITHUB_REPOSITORY}${path}`, {
    headers: { authorization: `Bearer ${process.env.GITHUB_TOKEN}`, accept: "application/vnd.github+json" },
  });
  if (!res.ok) throw new Error(`GitHub answered ${res.status} for ${path}`);
  return res.json();
}

async function main() {
  const counts = { stars: (await github("")).stargazers_count };
  const releases = [];
  for (let page = 1; ; page++) {
    const batch = await github(`/releases?per_page=100&page=${page}`);
    releases.push(...batch);
    if (batch.length < 100) break;
  }
  counts.downloads = countDownloads(releases);
  if (process.env.GOATCOUNTER) {
    // Needs "Allow adding visitor counts on your website" in the GoatCounter settings.
    const res = await fetch(`https://${process.env.GOATCOUNTER}.goatcounter.com/counter/TOTAL.json`);
    if (res.ok) counts.visits = Number(String((await res.json()).count).replace(/\D/g, ""));
  }
  const old = await readFile("README.md", "utf8");
  const next = updateReadme(old, statsLine(counts));
  console.log(counts, next === old ? "no change" : "README updated");
  if (next !== old) await writeFile("README.md", next);
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) await main();
