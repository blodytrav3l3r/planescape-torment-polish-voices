import { copyFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const launcherRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const repoRoot = resolve(launcherRoot, "..");
const resources = join(launcherRoot, "resources");
const promo = join(repoRoot, "promo-site", "assets");

function copyChecked(source, destination) {
  if (!existsSync(source)) {
    throw new Error(`Missing launcher asset: ${source}`);
  }
  mkdirSync(dirname(destination), { recursive: true });
  copyFileSync(source, destination);
}

for (const font of ["Cinzel-Variable.ttf", "Cinzel-OFL.txt", "CrimsonPro-Variable.ttf", "CrimsonPro-OFL.txt"]) {
  copyChecked(join(promo, "fonts", font), join(resources, "assets", "fonts", font));
}
copyChecked(join(promo, "sigil-voices-mark.svg"), join(resources, "assets", "sigil-voices-mark.svg"));
copyChecked(join(promo, "torment-inspired-backdrop.webp"), join(resources, "assets", "torment-inspired-backdrop.webp"));

const weiduRoot = join(repoRoot, ".tools", "weidu-v250", "WeiDU-Windows");
copyChecked(join(weiduRoot, "weidu.exe"), join(resources, "engine", "weidu.exe"));
copyChecked(join(weiduRoot, "COPYING"), join(resources, "engine", "COPYING-WeiDU.txt"));

const version = readFileSync(join(repoRoot, "VERSION"), "utf8").trim();
const defaultManifest = {
  schema_version: 1,
  mod_id: "PST_PL_Voices",
  mod_root: "PST_PL_Voices",
  tp2_file: "setup-PST_PL_Voices.tp2",
  mod_folder: "PST_PL_Voices",
  version,
  release_type: "full",
  package_scope: "full",
  line_count: 14303,
  components: ["companions", "key_npcs", "side_npcs", "minor_npcs", "nameless", "nameless_preview", "game_strref_toggle"],
  payload: ["setup-PST_PL_Voices.tp2", "PST_PL_Voices"],
  site_url: "https://blodytrav3l3r.github.io/planescape-torment-polish-voices/",
  issues_url: "https://github.com/blodytrav3l3r/planescape-torment-polish-voices/issues/new?template=audio-bug.yml",
  github_url: "https://github.com/blodytrav3l3r/planescape-torment-polish-voices",
  demo: true,
};
const defaultManifestPath = join(resources, "default-manifest.json");
writeFileSync(defaultManifestPath, `${JSON.stringify(defaultManifest, null, 2)}\n`, "utf8");
console.log("Launcher assets ready.");
