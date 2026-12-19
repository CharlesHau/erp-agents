// Génère src/api/schema.d.ts depuis le schéma OpenAPI de l'API.
//   node scripts/gen-api.mjs            -> source : OPENAPI_SRC, sinon http://localhost:8000/openapi.json
//   node scripts/gen-api.mjs --check    -> source : python scripts/export_openapi.py (sans serveur),
//                                          échoue si src/api/schema.d.ts versionné diffère.
import { execFileSync } from "node:child_process";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const repo = resolve(root, "..");
const target = join(root, "src/api/schema.d.ts");
const check = process.argv.includes("--check");
const tmp = join(root, ".tmp");
mkdirSync(tmp, { recursive: true });

function exportOpenapi() {
  const out = join(tmp, "openapi.json");
  const python = process.env.PYTHON ?? "python";
  execFileSync(python, [join(repo, "scripts/export_openapi.py"), out], { cwd: repo, stdio: "inherit" });
  return out;
}

const source = check
  ? exportOpenapi()
  : (process.env.OPENAPI_SRC ?? "http://localhost:8000/openapi.json");
const output = check ? join(tmp, "schema.d.ts") : target;
const bin = join(root, "node_modules/.bin/openapi-typescript");
execFileSync(bin, [source, "-o", output], { cwd: root, stdio: "inherit" });

if (check) {
  if (readFileSync(output, "utf8") !== readFileSync(target, "utf8")) {
    console.error("src/api/schema.d.ts n'est pas à jour : lancer `npm run gen:api` (API démarrée) et le versionner.");
    process.exit(1);
  }
  console.log("Client d'API à jour.");
} else {
  writeFileSync(target, readFileSync(output, "utf8"));
}
