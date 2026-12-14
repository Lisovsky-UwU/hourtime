from datetime import timedelta
from itertools import pairwise
from uuid import uuid4

from hourtime.domain.entities import TimeEntry
from hourtime.domain.errors import ValidationError
from hourtime.interfaces.repositories import (
    ProjectRepository,
    TagRepository,
    TaskRepository,
    TimeEntryRepository,
)
from hourtime.interfaces.services import Clock, UnitOfWork
from hourtime.use_cases.access import get_owned_time_entry_for_update
from hourtime.use_cases.dto import SplitTimeEntryInput
from hourtime.use_cases.time_entries.rules import resolve_entry_metadata


class SplitTimeEntry:
    def __init__(
        self,
        entries: TimeEntryRepository,
        projects: ProjectRepository,
        tags: TagRepository,
        tasks: TaskRepository,
        clock: Clock,
        uow: UnitOfWork,
    ) -> None:
        self._entries = entries
        self._projects = projects
        self._tags = tags
        self._tasks = tasks
        self._clock = clock
        self._uow = uow

    async def execute(self, data: SplitTimeEntryInput) -> list[TimeEntry]:
        entry = await get_owned_time_entry_for_update(
            self._entries, data.user_id, data.workspace_id, data.entry_id
        )
        stopped_at = entry.stopped_at
        if stopped_at is None:
            raise ValidationError("A running timer cannot be split")
        if data.started_at != entry.started_at or data.stopped_at != stopped_at:
            raise ValidationError("The entry's times have changed. Reopen the split dialog.")

        # Whole-second offsets conserve both the exact interval and the sum of
        # per-entry seconds in reports, even with fractional-second endpoints.
        offsets = sorted(data.offsets_seconds)
        duration = (stopped_at - entry.started_at) // timedelta(seconds=1)
        if (
            not offsets
            or len(set(offsets)) != len(offsets)
            or offsets[0] <= 0
            or offsets[-1] >= duration
        ):
            raise ValidationError(
                "Split points must be distinct and leave at least one second per part"
            )

        drafts = data.parts
        if drafts is not None and (
            len(drafts) != len(offsets) + 1 or offsets != data.offsets_seconds
        ):
            raise ValidationError("Provide one edit per part and split points in time order")

        cuts = [entry.started_at + timedelta(seconds=n) for n in offsets]
        bounds = [entry.started_at, *cuts, stopped_at]
        now = self._clock.now()
        parts: list[TimeEntry] = []
        for i, (start, end) in enumerate(pairwise(bounds)):
            # Unedited assignments stay even when the project or task is now inactive.
            changes = (
                await resolve_entry_metadata(
                    entry, drafts[i], self._projects, self._tags, self._tasks
                )
                if drafts is not None
                else {}
            )
            parts.append(
                entry.evolve(
                    id=uuid4() if i else entry.id,
                    started_at=start,
                    stopped_at=end,
                    created_at=now if i else entry.created_at,
                    updated_at=now,
                    **changes,
                )
            )

        saved = [await self._entries.update(parts[0])]
        for part in parts[1:]:
            saved.append(await self._entries.add(part))
        await self._uow.commit()
        return saved
