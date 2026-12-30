import esbuild from "esbuild";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const rootDir = path.resolve(__dirname, "..");

await esbuild.build({
  entryPoints: [
    path.join(rootDir, "electron", "main.ts"),
    path.join(rootDir, "electron", "preload.ts"),
  ],
  bundle: true,
  platform: "node",
  format: "cjs",
  target: "node20",
  external: ["electron"],
  outdir: path.join(rootDir, "dist-electron"),
  sourcemap: true,
});
