# Running the crew on your own sign-ins

The crew is one lead and four workers. Opus leads: it writes or rewrites the shot plan, checks every
worker's answer and can send it back once (`max_redos`). The workers take the jobs that suit them:

| member | jobs, best first | runs through (sign-in) | uses up |
|---|---|---|---|
| opus | shot plan, checking answers | Claude Code, `claude -p --model opus` | your Claude plan's usage limits |
| sonnet | script, motion scenes, frame checks | Claude Code, `--model sonnet` | your Claude plan's usage limits |
| haiku | card words, captions, hashtags | Claude Code, `--model haiku` | your Claude plan's usage limits |
| gemini | picture prompts, fact checks, blind reviews | Google Antigravity CLI, `agy -p` | your Google AI plan's Antigravity limits |
| chatgpt | alternative scripts, blind reviews, motion scenes | OpenAI Codex CLI, `codex exec` | your ChatGPT plan's Codex limits |

Routes live in `ROUTES` in `src/ugc/director/crew.py`. When a member isn't installed, isn't signed
in or is switched off, its job goes to the next member on the route, and when nobody can do it the
run carries on without it and says so.

## What each provider allows (checked December 2026)
- **Claude:** Anthropic lets you sign in to the unmodified Claude Code program with your own Claude
  plan, and its usage limits assume ordinary individual use. Third-party apps may not use a
  Claude.ai login themselves, so this project never touches your Claude login: it starts Claude
  Code on your PC and Claude Code uses its own sign-in. `--bare` is not used because bare mode
  ignores the sign-in. If `ANTHROPIC_API_KEY` is set, it is removed from Claude Code's environment
  so the run uses your plan and not per-token billing (set `prefer: api` to bill the key instead).
- **ChatGPT:** `codex exec` reuses the sign-in from `codex` and draws on your plan's Codex limits.
  OpenAI recommends API keys for automation and says the ChatGPT sign-in must never be used on
  public or shared runners, and that `~/.codex/auth.json` should be treated like a password. Run it
  only on your own PC. `OPENAI_API_KEY` and `CODEX_API_KEY` are removed from its environment.
- **Gemini:** `agy -p` (headless mode) uses the sign-in cached by an interactive `agy` session and
  exits with an error if there is none. Google's Antigravity FAQ says running the unmodified CLI in
  headless mode, "including calling it as a tool or subagent from another harness", is permitted;
  using its sign-in (OAuth tokens) inside other software, using it as a "raw model proxy for an
  external agent loop", or sharing one plan between people is not, and breaking that can suspend
  your Antigravity access (with an appeal path; your wider Google account is not affected). The
  FAQ also says Google AI Pro and Ultra are for personal @gmail.com accounts. So this project only
  starts `agy` itself, one job at a time, and never reads its credentials. With `GEMINI_API_KEY`
  and `modelProvider: gemini` in its settings it bills the key instead.

## Pictures on your sign-ins
- **Gemini pictures (`antigravity_image`):** made by `agy` on your Google sign-in, no key. It is
  the first choice for picture shots when Gemini is connected.
  A test on the PC (agy 1.6.4) made a 756x1344 picture in about 1 minute 40 seconds and used about
  1% of the five-hour limit. Each picture runs in its own empty folder, waits up to
  `picture_timeout_sec` (300 s by default) and is upscaled to the video size (1080x1920, Lanczos).
  If agy needed extra flags on the PC to save the file, put them in `agy_picture_args`.
- **ChatGPT pictures (`codex_image`):** made by `codex exec` on your ChatGPT sign-in, no key.
  OpenAI's Codex pricing page lists `codex exec` and scriptable workflows on paid ChatGPT plans
  and says built-in image generation counts toward the same limits, about 3 to 5 times a text
  turn (the Free plan has no image generation). Its sign-in page says never to expose Codex in
  untrusted or public environments and to treat `~/.codex/auth.json` like a password, so run it
  only on your own PC. A test on the PC (Codex 0.180.0) made a 941x1672 picture in about
  2 minutes. Each picture runs in its own empty folder with `--sandbox workspace-write`, the
  API keys are removed from its environment, and the result is upscaled to 1080x1920. Extra
  flags, if your PC needed any, go in `codex_picture_args`.
- Antigravity is tried first for picture shots, then Codex, then the paid picture APIs.
- When neither runs, picture shots fall back to the Gemini or OpenAI picture APIs (paid, key or
  Google sign-in for the API) and then to a free card.

## Switching it on
1. Open the app and press **Connect** next to Gemini, ChatGPT or Claude, under Tools or at the top
   of the Pictures step. That starts the tool's own sign-in (`agy login`, `codex login`,
   `claude auth login`), which opens your browser. If the tool isn't installed, the app shows the
   one command that installs it.
2. That's all. An account is used as soon as its tool says it's signed in (`agy login --status`,
   `codex login status`, `claude auth status`). A tool that is signed in with an API key isn't
   used, because that would send a bill.
3. `ugc crew-status` shows how each member will run and what it uses up.
4. `ugc plan-shots script.yaml --crew` lets the lead rewrite the plan and the workers fill in
   picture prompts and card words.

## Switching it off
Turn off **Use it** next to an account in the app. The choice is kept in `content/signins.json` and
holds everywhere, the command line included, whatever the settings below say. To switch off all
three, set `crew_signin.enabled: false` in `config/providers.yaml` or `UGC_SIGNIN_CREW=0`.

The tests use stand-in programs that answer the way each tool documents. Pictures through `agy` and
`codex` were made on the Windows PC by hand; Connect and the status checks have not been tried with
the real tools on Windows yet.
