from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class ScheduledStage:
    name: str
    cutoff: str | None = None


def build_stage_schedule(stage_names: list[str], pre_open_cutoff: str) -> list[ScheduledStage]:
    schedule: list[ScheduledStage] = []
    for name in stage_names:
        cutoff = pre_open_cutoff if name == "next_day_secondary_verification" else None
        schedule.append(ScheduledStage(name=name, cutoff=cutoff))
    return schedule
