"""The agentic crew: Opus leads, Sonnet, Haiku, Gemini and ChatGPT do the jobs it hands out.

How each member runs, sign-ins first (what each provider's own docs allow, checked Dec 2026):

- opus / sonnet / haiku: Claude Code on your PC, `claude -p --model <alias>`, signed in with
  your own Claude plan. Anthropic allows your own subscription in the unmodified Claude Code
  binary; it counts against your plan's usage limits. Not `--bare` (bare mode ignores the
  sign-in). Fallback: the Anthropic API (ANTHROPIC_API_KEY or `ant auth login`), billed per token.
- chatgpt: OpenAI Codex CLI, `codex exec`, signed in with ChatGPT; uses your plan's Codex limits.
  OpenAI recommends API keys for automation and says never to use the ChatGPT sign-in on
  public CI runners: run it only on your own PC.
- gemini: Google Antigravity CLI, `agy -p`, using the sign-in cached by an interactive `agy`
  session; uses your Google AI plan's Antigravity limits. With GEMINI_API_KEY it bills the key.

A member works as soon as its tool is installed and signed in (`signin.py` asks the tool itself).
Switch one account off in the app, or all of them with `crew_signin.enabled: false` in
config/providers.yaml or UGC_SIGNIN_CREW=0. A member that can't work is skipped, and the job goes
to the next one on its route; the run carries on.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from .. import config
from ..utils import parse_json
from . import signin


@dataclass(frozen=True)
class Worker:
    name: str
    family: str           # claude | gemini | openai
    cli: str              # command-line tool used when signed in
    model: str            # model alias passed to that tool ("" = its default)
    good_at: tuple[str, ...]
    lead: bool = False


WORKERS: dict[str, Worker] = {w.name: w for w in [
    Worker("opus", "claude", "claude", "opus", ("shot_plan", "lead_review", "final_cut"), lead=True),
    Worker("sonnet", "claude", "claude", "sonnet", ("script", "motion_spec", "frame_check")),
    Worker("haiku", "claude", "claude", "haiku", ("card_text", "captions", "hashtags")),
    Worker("gemini", "gemini", "agy", "", ("picture_prompt", "fact_check", "blind_review")),
    Worker("chatgpt", "openai", "codex", "", ("script_alt", "blind_review", "motion_spec")),
]}

# Which members take which job, best first. The lead checks every answer.
ROUTES: dict[str, tuple[str, ...]] = {
    "shot_plan": ("opus",),
    "script": ("sonnet", "chatgpt", "gemini"),
    "motion_spec": ("sonnet", "chatgpt"),
    "picture_prompt": ("gemini", "chatgpt", "sonnet"),
    "card_text": ("haiku", "sonnet"),
    "captions": ("haiku", "sonnet"),
    "hashtags": ("haiku", "sonnet"),
    "blind_review": ("gemini", "chatgpt", "sonnet"),
    "fact_check": ("gemini", "sonnet"),
    "frame_check": ("sonnet", "gemini"),
}

USES = {
    "claude_code": "your Claude plan's usage limits",
    "codex": "your ChatGPT plan's Codex limits",
    "antigravity": "your Google AI plan's Antigravity limits (or GEMINI_API_KEY if set there)",
    "anthropic_api": "Anthropic API tokens, billed to the key or Console sign-in",
}

DEFAULTS = {"enabled": True, "prefer": "signin", "timeout_sec": 600, "max_redos": 1,
            "claude_bin": "claude", "codex_bin": "codex", "agy_bin": "agy",
            "picture_timeout_sec": 300, "agy_picture_args": [], "codex_picture_args": []}


def settings() -> dict:
    cfg = dict(DEFAULTS)
    cfg.update(config.providers().get("crew_signin", {}) or {})
    if os.environ.get("UGC_SIGNIN_CREW") in ("0", "1"):
        cfg["enabled"] = os.environ["UGC_SIGNIN_CREW"] == "1"
    return cfg


_LIMIT = re.compile(r"(usage|weekly|session|rate|hour|quota)\S*\s+limit|limit (reached|will reset)|hit your .*limit"
                    r"|out of (tokens|usage|credits)|quota (exceeded|reached)|RESOURCE_EXHAUSTED", re.IGNORECASE)


class CrewRunError(RuntimeError):
    pass


@dataclass
class Reply:
    worker: str
    backend: str
    text: str
    cost_usd: float | None = None


@dataclass
class JobResult:
    job: str
    worker: str = ""
    text: str = ""
    attempts: int = 0
    log: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return bool(self.worker)


class Crew:
    """Runs jobs on the members that are available; the lead checks and can send work back."""

    def __init__(self, cfg: dict | None = None, *, which: Callable[[str], str | None] = shutil.which,
                 run: Callable[..., subprocess.CompletedProcess] = signin.run,
                 api_ask: Callable[[Worker, str], str] | None = None):
        self.cfg = cfg or settings()
        self.which = which
        self.run = run
        self.api_ask = api_ask
        self.calls: dict[str, dict] = {}
        self.out: dict[str, str] = {}          # tools that ran out of their plan's limit in this run

    # ── who can work ───────────────────────────────────────────────────────────
    def backend(self, w: Worker) -> tuple[str | None, str]:
        """(backend, reason). backend None means the member sits this run out."""
        if w.cli in self.out:
            signin_why = self.out[w.cli]
        else:
            now = signin.state(signin.BY_BINARY[w.cli].id, self.cfg, which=self.which, runner=self.run)
            if now.ready:
                return {"claude": "claude_code", "codex": "codex", "agy": "antigravity"}[w.cli], ""
            signin_why = now.why
        if w.family == "claude" and self.api_ask is not None:
            return "anthropic_api", ""
        return None, signin_why

    def status(self) -> dict[str, dict[str, str]]:
        out = {}
        for name, w in WORKERS.items():
            b, why = self.backend(w)
            out[name] = {"backend": b or "", "uses": USES.get(b or "", ""), "why_not": why}
        return out

    # ── one call ───────────────────────────────────────────────────────────────
    def ask(self, w: Worker, prompt: str) -> Reply:
        """One call. Any way the call can fail (timeout, missing program, bad output) comes back
        as CrewRunError, so the job moves on to the next member."""
        try:
            return self._ask(w, prompt)
        except CrewRunError as exc:
            if _LIMIT.search(str(exc)):        # its other members share the limit, so don't try them too
                self.out[w.cli] = f"{signin.BY_BINARY[w.cli].tool} has used up its plan's limit for now"
            raise
        except subprocess.TimeoutExpired as exc:
            raise CrewRunError(f"{w.name}: no answer within {exc.timeout:.0f} s") from exc
        except OSError as exc:
            raise CrewRunError(f"{w.name}: could not start ({exc})") from exc

    def _ask(self, w: Worker, prompt: str) -> Reply:
        backend, why = self.backend(w)
        if backend is None:
            raise CrewRunError(f"{w.name}: {why}")
        timeout = float(self.cfg.get("timeout_sec", 600))
        path = signin.find(self.cfg[f"{w.cli}_bin"], self.which) if backend != "anthropic_api" else ""
        if backend == "anthropic_api":
            assert self.api_ask is not None
            text, cost = self.api_ask(w, prompt), None
        elif backend == "claude_code":
            cmd = [path, "-p", "--model", w.model, "--output-format", "json",
                   "--tools", "", "--no-session-persistence"]
            # Drop the API key so Claude Code uses the plan sign-in, not per-token billing.
            env = (os.environ.copy() if self.cfg.get("prefer") == "api"
                   else signin.clean_env("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"))
            p = self.run(cmd, input=prompt, capture_output=True, text=True, timeout=timeout,
                         env=env, check=False)
            try:
                data = json.loads(p.stdout)
            except json.JSONDecodeError as exc:
                raise CrewRunError(f"{w.name}: claude gave no JSON ({p.stderr[-300:]})") from exc
            if data.get("is_error") or p.returncode != 0:
                raise CrewRunError(f"{w.name}: {str(data.get('result', ''))[:300]}")
            text, cost = str(data.get("result", "")), data.get("total_cost_usd")
        elif backend == "codex":
            with tempfile.TemporaryDirectory() as d:
                last = Path(d) / "last.txt"
                cmd = [path, "exec", "--skip-git-repo-check", "--sandbox",
                       "read-only", "-o", last.name]        # a plain name: a path could need quoting for a .cmd
                if w.model:
                    cmd += ["-m", w.model]
                cmd.append("-")                       # prompt on stdin
                env = (os.environ.copy() if self.cfg.get("prefer") == "api"
                       else signin.clean_env("OPENAI_API_KEY", "CODEX_API_KEY"))
                p = self.run(cmd, input=prompt, capture_output=True, text=True, cwd=d,
                             timeout=timeout, env=env, check=False)
                if p.returncode != 0:
                    raise CrewRunError(f"{w.name}: codex failed ({(p.stderr or p.stdout)[-300:]})")
                text = last.read_text(encoding="utf-8") if last.is_file() else p.stdout
                cost = None
        else:                                          # antigravity
            cmd = [path, "-p", prompt, "--output-format", "json",
                   "--print-timeout", f"{int(timeout)}s"]
            if w.model:
                cmd += ["--model", w.model]
            if len(subprocess.list2cmdline(cmd)) > signin.MAX_COMMAND:
                raise CrewRunError(f"{w.name}: this job is too long for agy, which takes it on the command line")
            env = (os.environ.copy() if self.cfg.get("prefer") == "api"
                   else signin.clean_env("GEMINI_API_KEY", "GOOGLE_API_KEY"))
            p = self.run(cmd, capture_output=True, text=True, timeout=timeout + 30, env=env, check=False)
            try:
                data = json.loads(p.stdout)
            except json.JSONDecodeError as exc:
                raise CrewRunError(f"{w.name}: agy gave no JSON ({p.stderr[-300:]})") from exc
            if p.returncode != 0 or str(data.get("status", "success")).lower() not in (
                    "success", "ok", "completed"):
                raise CrewRunError(f"{w.name}: agy status {data.get('status')}")
            text, cost = str(data.get("response", "")), None
        rec = self.calls.setdefault(w.name, {"backend": backend, "calls": 0, "cost_usd": 0.0})
        rec["calls"] += 1
        if cost:
            rec["cost_usd"] = round(rec["cost_usd"] + float(cost), 4)
        if not text.strip():
            raise CrewRunError(f"{w.name}: empty answer")
        return Reply(w.name, backend, text.strip(), cost)

    # ── the lead's check ───────────────────────────────────────────────────────
    def lead_review(self, job: str, brief: str, answer: str) -> tuple[bool, str]:
        lead = WORKERS["opus"]
        if self.backend(lead)[0] is None:
            return True, "lead unavailable; accepted after the mechanical check"
        prompt = (f"You lead a video crew. A worker did the job '{job}'.\nBrief:\n{brief}\n\n"
                  f"Worker's answer:\n{answer[:8000]}\n\nDoes it do what the brief asks, "
                  "accurately and in plain words? Reply ONLY with JSON: "
                  '{"ok": true or false, "note": "what to fix, one sentence"}')
        try:
            verdict = parse_json(self.ask(lead, prompt).text)
        except (CrewRunError, ValueError) as exc:
            return True, f"lead review failed ({exc}); accepted"
        return bool(verdict.get("ok")), str(verdict.get("note", ""))

    # ── a job ──────────────────────────────────────────────────────────────────
    def dispatch(self, job: str, brief: str, *, check: Callable[[str], str | None] | None = None,
                 review: bool = True) -> JobResult:
        """Give `job` to the first available member on its route; the lead checks the answer
        and can send it back (max_redos). A member that fails passes the job on."""
        res = JobResult(job)
        redos = int(self.cfg.get("max_redos", 1))
        for name in ROUTES.get(job, ("sonnet",)):
            w = WORKERS[name]
            backend, why = self.backend(w)
            if backend is None:
                res.log.append(f"{name} skipped: {why}")
                continue
            note = ""
            for attempt in range(redos + 1):
                prompt = brief if not note else (f"{brief}\n\nYour last answer was sent back by "
                                                 f"the lead: {note}\nFix that and answer again.")
                res.attempts += 1
                try:
                    reply = self.ask(w, prompt)
                except CrewRunError as exc:
                    res.log.append(str(exc))
                    break
                problem = check(reply.text) if check else None
                if problem:
                    note = problem
                    res.log.append(f"{name} attempt {attempt + 1}: {problem}")
                    continue
                ok, verdict = (self.lead_review(job, brief, reply.text)
                               if review and not w.lead else (True, ""))
                if ok:
                    res.worker, res.text = name, reply.text
                    res.log.append(f"{name} done ({reply.backend})")
                    return res
                note = verdict
                res.log.append(f"{name} attempt {attempt + 1} sent back: {verdict}")
        res.log.append(f"{job}: no member could do it; the run goes on without it")
        return res

    def usage(self) -> dict[str, dict]:
        """What each member used this run: calls, backend and whose limits or bill it drew on."""
        return {n: {**v, "uses": USES.get(v["backend"], "")} for n, v in self.calls.items()}


def json_check(model_cls) -> Callable[[str], str | None]:
    """A mechanical check: the answer must hold JSON that validates as `model_cls`."""
    def _check(text: str) -> str | None:
        try:
            model_cls.model_validate(parse_json(text))
        except Exception as exc:  # noqa: BLE001  any failure is a reason to redo
            return f"answer was not valid JSON for {model_cls.__name__}: {str(exc)[:300]}"
        return None
    return _check
