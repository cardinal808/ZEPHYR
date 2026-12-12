// OPDRACHT-ui-paneelversie-controle: a stamp of the panel sources, the same for the same sources.
// The backend reads it from the bundle on disk; a browser running another bundle shows a bar.
import { createHash } from "node:crypto";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

export function buildStamp() {
  const hash = createHash("sha256");
  const walk = (dir) => {
    for (const e of readdirSync(dir, { withFileTypes: true }).sort((a, b) => a.name.localeCompare(b.name))) {
      const path = join(dir, e.name);
      if (e.isDirectory()) walk(path);
      else hash.update(path).update(readFileSync(path));
    }
  };
  walk("src");
  return hash.digest("hex").slice(0, 12);
}
