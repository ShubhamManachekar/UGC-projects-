"""The crew: an Opus director with Sonnet workers, blind reviewers and inspectors.

  write():   hook & flow planner -> director brief -> script writer -> free rule review +
             blind reviews (each reviewer sees only the script) -> director decision,
             looping on the director's revision notes up to `max_revisions` times.
  inspect(): measured frame + audio checks -> visuals inspector (contact sheet) ->
             frame inspectors (one per beat) -> director verdict.
  produce(): write -> edit -> inspect, with one automatic re-render when the director asks
             for a different grade, music volume or template.

Every model call is counted in the run's ledger, so a report says what the run cost.
"""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from ..direction.models import DirectedScript, ReelBreakdown, Template
from ..direction.review import Review, review_script
from ..quality import (
    QualityReport,
    check_delivery,
    check_opening,
    check_render,
    check_script,
    check_timeline,
    report,
)
from ..safety import check_generation_prompt
from . import roles
from .inspect import AudioChecks, FrameChecks, check_audio, check_frames, contact_sheet, grab_frames
from .llm import LLM, image_block


@dataclass
class ScriptRound:
    script: DirectedScript
    rules: Review
    blind: list[roles.BlindReview]
    decision: roles.DirectorDecision


@dataclass
class WriteResult:
    plan: roles.HookFlowPlan
    brief: roles.DirectorBrief
    rounds: list[ScriptRound] = field(default_factory=list)

    @property
    def script(self) -> DirectedScript:
        return self.rounds[-1].script

    @property
    def approved(self) -> bool:
        return bool(self.rounds) and self.rounds[-1].decision.approve


@dataclass
class InspectResult:
    frames: FrameChecks
    audio: AudioChecks
    visuals: roles.VisualReport
    frame_reports: list[roles.FrameReport]
    verdict: roles.DirectorVerdict
    sheet: Path
    quality: QualityReport | None = None


def _channel_context(channel_cfg: dict, persona_cfg: dict) -> str:
    return (f"Channel: {channel_cfg.get('display_name', '')}\nNiche: {channel_cfg.get('niche', '')}\n"
            f"Tone: {channel_cfg.get('tone', '')}\nPersona on camera: {persona_cfg.get('description', '')}\n"
            f"Max length: {channel_cfg.get('max_duration_sec', 60)}s, vertical 9:16.")


class Crew:
    def __init__(self, llm: LLM | None = None):
        self.llm = llm or LLM()
        self.cfg = self.llm.cfg

    # ── writing ───────────────────────────────────────────────────────────────

    def write(self, *, channel_cfg: dict, persona_cfg: dict, policy: dict, brief: str,
              style_ref: ReelBreakdown | None = None, template: str | None = None) -> WriteResult:
        check_generation_prompt(brief, policy)
        ctx = _channel_context(channel_cfg, persona_cfg)
        ref = f"\nReference reel to match:\n{style_ref.style_notes()}" if style_ref else ""
        want = f"\nTemplate requested: {template}" if template else ""

        plan = self.llm.ask_json(roles.HookFlowPlan, role="hook_flow_planner", tier="worker",
                                 system=roles.PLANNER, content=f"{ctx}{ref}{want}\n\nBrief: {brief}")
        dbrief = self.llm.ask_json(
            roles.DirectorBrief, role="director_brief", tier="director", system=roles.DIRECTOR_BRIEF,
            content=f"{ctx}{ref}{want}\n\nBrief: {brief}\n\nPlanner's proposal:\n{plan.model_dump_json(indent=1)}")
        if template:
            dbrief.template = template

        max_sec = int(channel_cfg.get("max_duration_sec", 60))
        result = WriteResult(plan=plan, brief=dbrief)
        notes: list[str] = []
        for _ in range(int(self.cfg["max_revisions"]) + 1):
            script = self._write_once(ctx, brief, dbrief, notes, result)
            check_generation_prompt(script.all_text(), policy)
            rules = review_script(script, max_duration_sec=max_sec)
            blind = self._blind_reviews(script, max_sec)
            decision = self._decide(script, dbrief, rules, blind)
            result.rounds.append(ScriptRound(script, rules, blind, decision))
            if decision.approve and rules.passed:
                break
            notes = decision.revision_notes or [i.message for i in rules.issues if i.severity == "error"]
        return result

    def _write_once(self, ctx, brief, dbrief, notes, result) -> DirectedScript:
        content = f"{ctx}\n\nBrief: {brief}\n\nDirector's brief:\n{dbrief.model_dump_json(indent=1)}"
        if notes and result.rounds:
            content += ("\n\nYour previous draft:\n" + result.rounds[-1].script.model_dump_json(indent=1)
                        + "\n\nDirector's revision notes (apply all):\n- " + "\n- ".join(notes))
        script = self.llm.ask_json(DirectedScript, role="script_writer", tier="worker",
                                   system=roles.WRITER, content=content)
        script.template = Template(dbrief.template) if dbrief.template in Template._value2member_map_ \
            else script.template
        if dbrief.comment_keyword and not script.comment_keyword:
            script.comment_keyword = dbrief.comment_keyword
        return script

    def _blind_reviews(self, script: DirectedScript, max_sec: int) -> list[roles.BlindReview]:
        n = max(0, int(self.cfg["blind_reviewers"]))
        text = roles.script_as_text(script)
        content = f"Platform: Instagram Reels / YouTube Shorts, at most {max_sec}s.\n\n{text}"

        def one(i: int) -> roles.BlindReview:
            lens = roles.REVIEW_LENSES[i % len(roles.REVIEW_LENSES)]
            return self.llm.ask_json(roles.BlindReview, role="blind_reviewer", tier="worker",
                                     system=roles.BLIND_REVIEWER.format(lens=lens), content=content)

        with ThreadPoolExecutor(max_workers=max(1, n)) as pool:
            return list(pool.map(one, range(n)))

    def _decide(self, script, dbrief, rules, blind) -> roles.DirectorDecision:
        reviews = "\n\n".join(f"Reviewer {i + 1} (avg {r.average}/10):\n{r.model_dump_json(indent=1)}"
                              for i, r in enumerate(blind))
        content = (f"Your brief:\n{dbrief.model_dump_json(indent=1)}\n\nScript:\n"
                   f"{script.model_dump_json(indent=1)}\n\nRule-based review:\n{rules.summary()}\n\n"
                   f"Blind reviews:\n{reviews or '(none)'}")
        return self.llm.ask_json(roles.DirectorDecision, role="director_decision", tier="director",
                                 system=roles.DIRECTOR_DECIDE, content=content)

    # ── inspection ────────────────────────────────────────────────────────────

    def inspect(self, *, video: Path, script: DirectedScript, spans, work: Path) -> InspectResult:
        frames = check_frames(video)
        audio = check_audio(video)
        mids = [round((s.start + s.end) / 2, 3) for s in spans]
        stills = grab_frames(video, mids, work / "frames")
        sheet = contact_sheet(stills, work / "contact_sheet.jpg")

        visuals = self.llm.ask_json(
            roles.VisualReport, role="visuals_inspector", tier="worker", system=roles.VISUALS_INSPECTOR,
            content=[image_block(sheet), {"type": "text", "text":
                     f"{len(stills)} frames, one from the middle of each beat, left to right, top to "
                     f"bottom. Template: {script.template.value}."}])

        def one(k: int) -> roles.FrameReport:
            s = spans[k]
            beat = script.beats[s.index]
            expect = (f"Beat {k + 1} of {len(spans)} at {mids[k]:.1f}s. Expected headline: "
                      f"{beat.on_screen or '(none)'}; label: {beat.label or '(none)'}; counter: "
                      f"{s.counter or '(none)'}; spoken: \"{beat.vo}\". Return beat={k + 1}.")
            return self.llm.ask_json(roles.FrameReport, role="frame_inspector", tier="worker",
                                     system=roles.FRAME_INSPECTOR,
                                     content=[image_block(stills[k]), {"type": "text", "text": expect}])

        with ThreadPoolExecutor(max_workers=4) as pool:
            frame_reports = list(pool.map(one, range(len(spans))))

        quality = report(check_script(script),
                         check_timeline([s.start for s in spans], frames.duration,
                                        sfx_at=[s.start for s in spans if s.sfx] or None,
                                        caption_words=3, fps=frames.fps),
                         check_render(frames, audio), check_opening(video),
                         check_delivery(video))
        measured = {"frames": frames.model_dump(), "audio": audio.model_dump(),
                    "quality_report": quality.summary()}
        verdict = self.llm.ask_json(
            roles.DirectorVerdict, role="director_verdict", tier="director",
            system=roles.DIRECTOR_VERDICT,
            content=[image_block(sheet), {"type": "text", "text":
                     f"Script:\n{script.model_dump_json(indent=1)}\n\nMeasured checks:\n"
                     f"{json.dumps(measured, indent=1)}\n\nVisuals inspector:\n"
                     f"{visuals.model_dump_json(indent=1)}\n\nFrame inspectors:\n"
                     + "\n".join(r.model_dump_json() for r in frame_reports)}])
        return InspectResult(frames, audio, visuals, frame_reports, verdict, sheet, quality)


def produce(*, channel: str, brief: str, footage: str | Path | None, out_dir: str | Path,
            style_ref: ReelBreakdown | None = None, template: str | None = None,
            grade: str = "none", music: str | None = None, auto_fix: bool = True,
            crew: Crew | None = None, transcribe: bool | None = None) -> dict:
    """Full run. Without footage it stops after the approved script."""
    from .. import config
    from ..direction.writer import save_script
    from ..editor import Style, edit
    from ..safety import load_policy

    crew = crew or Crew()
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    ch = config.channel(channel)
    w = crew.write(channel_cfg=ch, persona_cfg=config.persona(ch["persona"]),
                   policy=load_policy(ch["policy_profile"]), brief=brief, style_ref=style_ref,
                   template=template)
    save_script(w.script, out / "directed_script.json")
    report: dict = {
        "script_approved": w.approved,
        "rounds": [{"rule_score": r.rules.score, "blind_avg": [b.average for b in r.blind],
                    "director": r.decision.model_dump()} for r in w.rounds],
        "hook": w.brief.chosen_hook,
    }

    if footage:
        style = Style(template=w.script.template, grade=grade, music=music)
        res = edit(footage, w.script, out, style=style, transcribe=transcribe)
        ins = crew.inspect(video=res.video, script=w.script, spans=res.spans, work=out / "inspect")
        ch_style = ins.verdict.style_changes
        if auto_fix and not ins.verdict.ship and any(v is not None for v in ch_style.model_dump().values()):
            if ch_style.grade:
                style.grade = ch_style.grade
            if ch_style.music_volume is not None:
                style.music_volume = ch_style.music_volume
            if ch_style.template:
                style.template = Template(ch_style.template)
            res = edit(footage, w.script, out, style=style, transcribe=transcribe)
            ins = crew.inspect(video=res.video, script=w.script, spans=res.spans, work=out / "inspect2")
            report["re_rendered_with"] = ch_style.model_dump(exclude_none=True)
        report |= {
            "video": str(res.video), "openfilm": str(res.openfilm_dir),
            "ship": ins.verdict.ship, "verdict": ins.verdict.model_dump(),
            "measured": {"frames": ins.frames.model_dump(), "audio": ins.audio.model_dump()},
            "visuals": ins.visuals.model_dump(),
            "quality": {"score": ins.quality.score, "summary": ins.quality.summary(),
                        "results": [r.model_dump() for r in ins.quality.results]} if ins.quality else None,
            "frames_ok": sum(r.matches_script and r.text_readable and not r.overlaps_or_cutoffs
                             for r in ins.frame_reports),
            "frames_checked": len(ins.frame_reports),
        }
    report["usage"] = crew.llm.ledger.summary()
    (out / "crew_report.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    return report
