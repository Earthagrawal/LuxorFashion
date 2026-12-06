import { appendFileSync, existsSync, readFileSync, writeFileSync } from "node:fs";
import { config } from "dotenv";

export const ENV_FILE = ".env.local";
config({ path: ENV_FILE });

/** Upsert a key in .env.local and process.env. */
export function setEnv(key: string, value: string, comment?: string) {
  process.env[key] = value;
  const cur = existsSync(ENV_FILE) ? readFileSync(ENV_FILE, "utf8") : "";
  const re = new RegExp(`^${key}=.*$`, "m");
  if (re.test(cur)) writeFileSync(ENV_FILE, cur.replace(re, `${key}=${value}`));
  else appendFileSync(ENV_FILE, `${cur.endsWith("\n") || !cur ? "" : "\n"}${comment ? `# ${comment}\n` : ""}${key}=${value}\n`);
}

export function need(key: string): string {
  const v = process.env[key];
  if (!v) {
    console.error(`✗ ${key} missing in ${ENV_FILE}`);
    process.exit(1);
  }
  return v;
}

export const log = (s: string) => console.log(s);
