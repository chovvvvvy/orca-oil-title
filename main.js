import { execFile, execFileSync } from "node:child_process";
import { existsSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const script = fileURLToPath(new URL("./orca_title.py", import.meta.url));
const orcaCli = process.env.ORCA_CLI_COMMAND || "orca";
const chatPane = /^structured-agent-session-([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})(?::|$)/i;

function resolvePython() {
  if (process.env.OIL_TITLE_PYTHON) {
    return { cmd: process.env.OIL_TITLE_PYTHON, prefixArgs: [] };
  }
  const candidates = process.platform === "win32"
    ? [
        { cmd: "py", prefixArgs: ["-3"] },
        { cmd: "py", prefixArgs: [] },
        { cmd: join(homedir(), "AppData", "Local", "Programs", "Python", "Launcher", "py.exe"), prefixArgs: ["-3"] },
        { cmd: join(homedir(), "AppData", "Local", "Programs", "Python", "Launcher", "py.exe"), prefixArgs: [] },
        { cmd: "python", prefixArgs: [] },
        { cmd: "python3", prefixArgs: [] },
      ]
    : [
        { cmd: "python3", prefixArgs: [] },
        { cmd: "python", prefixArgs: [] },
      ];
  for (const candidate of candidates) {
    if ((candidate.cmd.includes("/") || candidate.cmd.includes("\\")) && !existsSync(candidate.cmd)) {
      continue;
    }
    try {
      const version = execFileSync(candidate.cmd, [...candidate.prefixArgs, "--version"], {
        encoding: "utf8",
        stdio: ["ignore", "pipe", "pipe"],
        windowsHide: true,
        timeout: 5_000,
      });
      if (/^Python 3\./i.test(version.trim())) {
        return candidate;
      }
    } catch {
      // Try next Python candidate.
    }
  }
  return process.platform === "win32"
    ? { cmd: "py", prefixArgs: [] }
    : { cmd: "python3", prefixArgs: [] };
}

export default function activate(orca) {
  const jobs = new Map();
  let pythonRuntime;
  orca.events.on("agent.status.changed", (event) => {
    const session = chatPane.exec(event.paneKey)?.[1];
    if (!session) return;

    const current = jobs.get(session);
    if (event.mainAgent?.state !== "done" || event.mainAgent?.outcome !== "success") {
      if (current?.timer) {
        clearTimeout(current.timer);
        current.timer = undefined;
      }
      if (current && !current.running) jobs.delete(session);
      return;
    }

    const job = current ?? {};
    const finish = event.mainAgent.stateStartedAt;
    if (job.finish === finish) return;
    job.finish = finish;
    jobs.set(session, job);
    clearTimeout(job.timer);
    job.timer = setTimeout(function runWhenFree() {
      if (job.running) {
        job.timer = setTimeout(runWhenFree, 500);
        return;
      }
      job.timer = undefined;
      job.running = true;
      pythonRuntime ??= resolvePython();
      const args = [...pythonRuntime.prefixArgs, "-B", "-X", "utf8", script, orcaCli, session];
      execFile(pythonRuntime.cmd, args, {
        windowsHide: true,
        timeout: 480_000,
      }, (error, stdout) => {
        job.running = false;
        if (!job.timer) jobs.delete(session);
        const result = stdout.trim();
        orca.log(error ? `title bridge failed (${result || error.code})` : `title bridge: ${result}`);
      });
    }, 2000);
  });
}
