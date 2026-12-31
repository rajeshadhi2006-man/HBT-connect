import { app, BrowserWindow, ipcMain } from "electron";
import { spawn, type ChildProcess } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import http from "node:http";
import path from "node:path";

let mainWindow: BrowserWindow | null = null;
let backendProcess: ChildProcess | null = null;
let spawnedOwnBackend = false;
let runtimeApiToken: string = process.env.HTB_CONNECT_API_TOKEN || "";

const DEV_SERVER_URL = "http://127.0.0.1:5173";

function getPackagedTokenPath(): string {
  const dataRoot =
    process.env.HTB_CONNECT_DATA_DIR ||
    path.join(process.env.LOCALAPPDATA || app.getPath("home"), "HTB-Connect");
  return path.join(dataRoot, "backend", ".keys", "local_api.token");
}

function resolveDevToken(): string {
  if (runtimeApiToken) return runtimeApiToken;
  const tokenFile = path.resolve(__dirname, "../../backend/.keys/local_api.token");
  if (fs.existsSync(tokenFile)) {
    return fs.readFileSync(tokenFile, "utf-8").trim();
  }
  return "";
}

function readOrCreatePackagedToken(): string {
  if (runtimeApiToken) return runtimeApiToken;
  const tokenPath = getPackagedTokenPath();
  if (fs.existsSync(tokenPath)) {
    const existing = fs.readFileSync(tokenPath, "utf-8").trim();
    if (existing) {
      runtimeApiToken = existing;
      return existing;
    }
  }
  fs.mkdirSync(path.dirname(tokenPath), { recursive: true });
  runtimeApiToken = crypto.randomBytes(32).toString("base64url");
  fs.writeFileSync(tokenPath, runtimeApiToken, { encoding: "utf-8", mode: 0o600 });
  return runtimeApiToken;
}

function isBackendHealthy(): Promise<boolean> {
  return new Promise((resolve) => {
    const req = http.get("http://127.0.0.1:8765/api/v1/health", { timeout: 800 }, (res) => {
      res.resume();
      resolve(res.statusCode === 200);
    });
    req.on("error", () => resolve(false));
    req.on("timeout", () => {
      req.destroy();
      resolve(false);
    });
  });
}

async function ensurePackagedBackend(): Promise<void> {
  if (!app.isPackaged) return;

  readOrCreatePackagedToken();
  const alreadyUp = await isBackendHealthy();
  if (alreadyUp) {
    // Attach to the already-running 24/7 background backend without spawning a duplicate
    spawnedOwnBackend = false;
    return;
  }

  const backendExe = path.join(process.resourcesPath, "backend", "htb-connect-backend.exe");
  if (!fs.existsSync(backendExe)) return;

  spawnedOwnBackend = true;
  backendProcess = spawn(backendExe, [], {
    env: {
      ...process.env,
      HTB_CONNECT_HOST: "127.0.0.1",
      HTB_CONNECT_PORT: "8765",
      HTB_CONNECT_API_TOKEN: runtimeApiToken,
    },
    windowsHide: true,
    stdio: "ignore",
  });
}

function createWindow(): void {
  mainWindow = new BrowserWindow({
    width: 1440,
    height: 900,
    minWidth: 1120,
    minHeight: 720,
    backgroundColor: "#030712",
    title: "HTB Connect — Cybersecurity Lab Manager",
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });

  if (process.env.VITE_DEV_SERVER_URL || !app.isPackaged) {
    const targetUrl = process.env.VITE_DEV_SERVER_URL || DEV_SERVER_URL;
    mainWindow.loadURL(targetUrl).catch(() => {
      mainWindow?.loadFile(path.join(__dirname, "../dist/index.html"));
    });
  } else {
    mainWindow.loadFile(path.join(__dirname, "../dist/index.html"));
  }

  mainWindow.on("closed", () => {
    mainWindow = null;
  });
}

ipcMain.handle("app:get-info", () => ({
  appVersion: app.getVersion(),
  electronVersion: process.versions.electron,
  platform: process.platform,
  backendUrl: process.env.HTB_CONNECT_BACKEND_URL || "http://127.0.0.1:8765",
  apiToken: app.isPackaged ? readOrCreatePackagedToken() : resolveDevToken(),
}));

app.whenReady().then(async () => {
  await ensurePackagedBackend();
  createWindow();

  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createWindow();
    }
  });
});

app.on("will-quit", () => {
  if (spawnedOwnBackend && backendProcess && !backendProcess.killed) {
    backendProcess.kill();
  }
});

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") {
    app.quit();
  }
});
