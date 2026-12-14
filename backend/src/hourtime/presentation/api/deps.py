"""Composition root.

This is the only module that knows which concrete adapter backs each interface.
Everything above it asks for a use case and gets one fully wired.
"""

from collections.abc import AsyncIterator
from contextlib import suppress
from datetime import timedelta
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from hourtime.config import Settings
from hourtime.domain.errors import InvalidToken
from hourtime.infrastructure.cache import CacheClient
from hourtime.infrastructure.clock import SystemClock
from hourtime.infrastructure.db.cache_aware_unit_of_work import CacheAwareUnitOfWork
from hourtime.infrastructure.db.repositories.cached_session_repository import (
    CachedSessionRepository,
)
from hourtime.infrastructure.db.repositories.cached_user_repository import CachedUserRepository
from hourtime.infrastructure.db.repositories.client_repository import SqlClientRepository
from hourtime.infrastructure.db.repositories.project_repository import SqlProjectRepository
from hourtime.infrastructure.db.repositories.report_repository import SqlReportRepository
from hourtime.infrastructure.db.repositories.session_repository import SqlSessionRepository
from hourtime.infrastructure.db.repositories.tag_repository import SqlTagRepository
from hourtime.infrastructure.db.repositories.task_repository import SqlTaskRepository
from hourtime.infrastructure.db.repositories.time_entry_repository import SqlTimeEntryRepository
from hourtime.infrastructure.db.repositories.user_repository import SqlUserRepository
from hourtime.infrastructure.db.repositories.workspace_invite_repository import (
    SqlWorkspaceInviteRepository,
)
from hourtime.infrastructure.db.repositories.workspace_member_repository import (
    SqlWorkspaceMemberRepository,
)
from hourtime.infrastructure.db.repositories.workspace_repository import (
    SqlWorkspaceRepository,
)
from hourtime.infrastructure.security.token_generator import OpaqueTokenGenerator
from hourtime.interfaces.repositories import (
    ClientRepository,
    ProjectRepository,
    ReportRepository,
    TagRepository,
    TaskRepository,
    TimeEntryRepository,
    WorkspaceInviteRepository,
    WorkspaceMemberRepository,
    WorkspaceRepository,
)
from hourtime.interfaces.services import Clock, PasswordHasher, TokenGenerator, UnitOfWork
from hourtime.use_cases.access import require_member
from hourtime.use_cases.auth import (
    AuthenticateAccessToken,
    ChangePassword,
    LoginUser,
    LogoutUser,
    PurgeExpiredSessions,
    RefreshSession,
    RegisterUser,
    SessionIssuer,
    UpdateProfile,
)
from hourtime.use_cases.clients import CreateClient, DeleteClient, ListClients, UpdateClient
from hourtime.use_cases.dto import AuthenticatedUser, CurrentMember
from hourtime.use_cases.projects import CreateProject, DeleteProject, ListProjects, UpdateProject
from hourtime.use_cases.reports import (
    ExportDetailedReport,
    GetDetailedReport,
    GetSummaryReport,
    GetWeeklyReport,
)
from hourtime.use_cases.tags import CreateTag, DeleteTag, ListTags, UpdateTag
from hourtime.use_cases.tasks import (
    CompleteTask,
    CreateTask,
    DeleteTask,
    ListTasks,
    ReopenTask,
    UpdateTask,
)
from hourtime.use_cases.time_entries import (
    CreateTimeEntry,
    DeleteTimeEntry,
    GetRunningTimer,
    ListTimeEntries,
    SplitTimeEntry,
    StartTimer,
    StopTimer,
    SuggestTimeEntries,
    UpdateTimeEntry,
)
from hourtime.use_cases.workspaces import (
    AcceptInvite,
    CreateInvite,
    CreateWorkspace,
    GetWorkspace,
    ListInvites,
    ListMembers,
    ListWorkspaces,
    PreviewInvite,
    RemoveMember,
    RevokeInvite,
    UpdateMember,
    UpdateWorkspace,
)

# --- process-wide singletons -------------------------------------------------


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_cache(request: Request) -> CacheClient:
    cache: CacheClient = request.app.state.cache
    return cache


CacheDep = Annotated[CacheClient, Depends(get_cache)]


def get_password_hasher(request: Request) -> PasswordHasher:
    # Reused because building an Argon2 hasher per request is pure overhead.
    hasher: PasswordHasher = request.app.state.password_hasher
    return hasher


HasherDep = Annotated[PasswordHasher, Depends(get_password_hasher)]


def get_clock() -> Clock:
    return SystemClock()


ClockDep = Annotated[Clock, Depends(get_clock)]


def get_token_generator() -> TokenGenerator:
    return OpaqueTokenGenerator()


TokensDep = Annotated[TokenGenerator, Depends(get_token_generator)]


# --- per-request database session --------------------------------------------


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    factory: async_sessionmaker[AsyncSession] = request.app.state.sessionmaker
    async with factory() as session:
        try:
            yield session
        except Exception:
            # A failed flush leaves the transaction unusable; drop it so the
            # connection returns to the pool clean. If the connection itself
            # died, the rollback fails too — swallow that so the original error
            # is what the client hears about.
            with suppress(Exception):
                await session.rollback()
            raise


DbSessionDep = Annotated[AsyncSession, Depends(get_db_session)]


# --- repositories ------------------------------------------------------------


def get_user_repository(
    session: DbSessionDep, cache: CacheDep, settings: SettingsDep
) -> CachedUserRepository:
    return CachedUserRepository(
        SqlUserRepository(session), cache, ttl_seconds=settings.cache_ttl_seconds
    )


UsersDep = Annotated[CachedUserRepository, Depends(get_user_repository)]


def get_workspace_repository(session: DbSessionDep) -> WorkspaceRepository:
    return SqlWorkspaceRepository(session)


WorkspacesDep = Annotated[WorkspaceRepository, Depends(get_workspace_repository)]


def get_workspace_member_repository(session: DbSessionDep) -> WorkspaceMemberRepository:
    return SqlWorkspaceMemberRepository(session)


MembersDep = Annotated[WorkspaceMemberRepository, Depends(get_workspace_member_repository)]


def get_workspace_invite_repository(session: DbSessionDep) -> WorkspaceInviteRepository:
    return SqlWorkspaceInviteRepository(session)


InvitesDep = Annotated[WorkspaceInviteRepository, Depends(get_workspace_invite_repository)]


def get_client_repository(session: DbSessionDep) -> ClientRepository:
    return SqlClientRepository(session)


ClientsDep = Annotated[ClientRepository, Depends(get_client_repository)]


def get_tag_repository(session: DbSessionDep) -> TagRepository:
    return SqlTagRepository(session)


TagsDep = Annotated[TagRepository, Depends(get_tag_repository)]


def get_project_repository(session: DbSessionDep) -> ProjectRepository:
    return SqlProjectRepository(session)


ProjectsDep = Annotated[ProjectRepository, Depends(get_project_repository)]


def get_task_repository(session: DbSessionDep) -> TaskRepository:
    return SqlTaskRepository(session)


TasksDep = Annotated[TaskRepository, Depends(get_task_repository)]


def get_time_entry_repository(session: DbSessionDep) -> TimeEntryRepository:
    return SqlTimeEntryRepository(session)


EntriesDep = Annotated[TimeEntryRepository, Depends(get_time_entry_repository)]


def get_report_repository(session: DbSessionDep) -> ReportRepository:
    return SqlReportRepository(session)


ReportsDep = Annotated[ReportRepository, Depends(get_report_repository)]


def get_session_repository(
    session: DbSessionDep,
    cache: CacheDep,
    clock: ClockDep,
    settings: SettingsDep,
) -> CachedSessionRepository:
    return CachedSessionRepository(
        SqlSessionRepository(session),
        cache,
        clock,
        ttl_seconds=settings.cache_ttl_seconds,
    )


SessionsDep = Annotated[CachedSessionRepository, Depends(get_session_repository)]


def get_unit_of_work(session: DbSessionDep, sessions: SessionsDep, users: UsersDep) -> UnitOfWork:
    # FastAPI caches dependencies per request, so these are the very repository
    # instances the use cases got — their pending invalidations are the ones flushed.
    return CacheAwareUnitOfWork(session, sessions.invalidation, users.invalidation)


UowDep = Annotated[UnitOfWork, Depends(get_unit_of_work)]


# --- auth use cases ----------------------------------------------------------


def get_session_issuer(
    sessions: SessionsDep, tokens: TokensDep, clock: ClockDep, settings: SettingsDep
) -> SessionIssuer:
    return SessionIssuer(
        sessions,
        tokens,
        clock,
        access_ttl=timedelta(minutes=settings.access_token_ttl_minutes),
        refresh_ttl=timedelta(days=settings.refresh_token_ttl_days),
    )


IssuerDep = Annotated[SessionIssuer, Depends(get_session_issuer)]


def get_register_user(
    users: UsersDep,
    workspaces: WorkspacesDep,
    members: MembersDep,
    invites: InvitesDep,
    tokens: TokensDep,
    hasher: HasherDep,
    clock: ClockDep,
    uow: UowDep,
    settings: SettingsDep,
) -> RegisterUser:
    return RegisterUser(
        users,
        workspaces,
        members,
        invites,
        tokens,
        hasher,
        clock,
        uow,
        allow_registration=settings.allow_registration,
        password_min_length=settings.password_min_length,
    )


def get_login_user(
    users: UsersDep, hasher: HasherDep, issuer: IssuerDep, clock: ClockDep, uow: UowDep
) -> LoginUser:
    return LoginUser(users, hasher, issuer, clock, uow)


def get_refresh_session(
    sessions: SessionsDep,
    users: UsersDep,
    tokens: TokensDep,
    issuer: IssuerDep,
    clock: ClockDep,
    uow: UowDep,
) -> RefreshSession:
    return RefreshSession(sessions, users, tokens, issuer, clock, uow)


def get_logout_user(
    sessions: SessionsDep, tokens: TokensDep, clock: ClockDep, uow: UowDep
) -> LogoutUser:
    return LogoutUser(sessions, tokens, clock, uow)


def get_update_profile(
    users: UsersDep, members: MembersDep, clock: ClockDep, uow: UowDep
) -> UpdateProfile:
    return UpdateProfile(users, members, clock, uow)


def get_change_password(
    users: UsersDep,
    sessions: SessionsDep,
    hasher: HasherDep,
    clock: ClockDep,
    uow: UowDep,
    settings: SettingsDep,
) -> ChangePassword:
    return ChangePassword(
        users,
        sessions,
        hasher,
        clock,
        uow,
        password_min_length=settings.password_min_length,
    )


def get_authenticate_access_token(
    sessions: SessionsDep, users: UsersDep, tokens: TokensDep, clock: ClockDep
) -> AuthenticateAccessToken:
    return AuthenticateAccessToken(sessions, users, tokens, clock)


def build_purge_expired_sessions(
    session: AsyncSession, cache: CacheClient, settings: Settings
) -> PurgeExpiredSessions:
    """Used by the background retention task, which has no request to hang off."""
    clock = SystemClock()
    sessions = CachedSessionRepository(
        SqlSessionRepository(session),
        cache,
        clock,
        ttl_seconds=settings.cache_ttl_seconds,
    )
    return PurgeExpiredSessions(
        sessions,
        clock,
        CacheAwareUnitOfWork(session, sessions.invalidation),
        retention=timedelta(days=settings.session_retention_days),
    )


# --- current user ------------------------------------------------------------

bearer_scheme = HTTPBearer(auto_error=False)
BearerDep = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)]


def get_access_token(credentials: BearerDep) -> str:
    if credentials is None or not credentials.credentials.strip():
        raise InvalidToken("Authorization header is missing")
    return credentials.credentials


AccessTokenDep = Annotated[str, Depends(get_access_token)]


async def get_current_user(
    access_token: AccessTokenDep,
    authenticate: Annotated[AuthenticateAccessToken, Depends(get_authenticate_access_token)],
) -> AuthenticatedUser:
    return await authenticate.execute(access_token)


CurrentUserDep = Annotated[AuthenticatedUser, Depends(get_current_user)]


async def get_current_member(
    workspace_id: UUID, current: CurrentUserDep, members: MembersDep
) -> CurrentMember:
    """For routes under `/workspaces/{workspace_id}`: one indexed lookup per request."""
    member = await require_member(members, workspace_id, current.user.id)
    return CurrentMember(user=current.user, member=member)


CurrentMemberDep = Annotated[CurrentMember, Depends(get_current_member)]


# --- workspace use cases -----------------------------------------------------


def get_list_workspaces(members: MembersDep) -> ListWorkspaces:
    return ListWorkspaces(members)


def get_get_workspace(workspaces: WorkspacesDep) -> GetWorkspace:
    return GetWorkspace(workspaces)


def get_update_workspace(
    workspaces: WorkspacesDep, clock: ClockDep, uow: UowDep
) -> UpdateWorkspace:
    return UpdateWorkspace(workspaces, clock, uow)


def get_create_workspace(
    workspaces: WorkspacesDep, members: MembersDep, clock: ClockDep, uow: UowDep
) -> CreateWorkspace:
    return CreateWorkspace(workspaces, members, clock, uow)


def get_list_members(members: MembersDep, workspaces: WorkspacesDep) -> ListMembers:
    return ListMembers(members, workspaces)


def get_update_member(members: MembersDep, workspaces: WorkspacesDep, uow: UowDep) -> UpdateMember:
    return UpdateMember(members, workspaces, uow)


def get_remove_member(
    members: MembersDep, workspaces: WorkspacesDep, users: UsersDep, clock: ClockDep, uow: UowDep
) -> RemoveMember:
    return RemoveMember(members, workspaces, users, clock, uow)


def get_create_invite(
    invites: InvitesDep, tokens: TokensDep, clock: ClockDep, uow: UowDep
) -> CreateInvite:
    return CreateInvite(invites, tokens, clock, uow)


def get_list_invites(invites: InvitesDep, clock: ClockDep) -> ListInvites:
    return ListInvites(invites, clock)


def get_revoke_invite(invites: InvitesDep, uow: UowDep) -> RevokeInvite:
    return RevokeInvite(invites, uow)


def get_preview_invite(
    invites: InvitesDep,
    workspaces: WorkspacesDep,
    users: UsersDep,
    tokens: TokensDep,
    clock: ClockDep,
) -> PreviewInvite:
    return PreviewInvite(invites, workspaces, users, tokens, clock)


def get_accept_invite(
    invites: InvitesDep,
    members: MembersDep,
    workspaces: WorkspacesDep,
    users: UsersDep,
    tokens: TokensDep,
    clock: ClockDep,
    uow: UowDep,
) -> AcceptInvite:
    return AcceptInvite(invites, members, workspaces, users, tokens, clock, uow)


# --- client use cases --------------------------------------------------------


def get_create_client(clients: ClientsDep, clock: ClockDep, uow: UowDep) -> CreateClient:
    return CreateClient(clients, clock, uow)


def get_list_clients(clients: ClientsDep) -> ListClients:
    return ListClients(clients)


def get_update_client(clients: ClientsDep, clock: ClockDep, uow: UowDep) -> UpdateClient:
    return UpdateClient(clients, clock, uow)


def get_delete_client(clients: ClientsDep, uow: UowDep) -> DeleteClient:
    return DeleteClient(clients, uow)


# --- tag use cases -----------------------------------------------------------


def get_create_tag(tags: TagsDep, clock: ClockDep, uow: UowDep) -> CreateTag:
    return CreateTag(tags, clock, uow)


def get_list_tags(tags: TagsDep) -> ListTags:
    return ListTags(tags)


def get_update_tag(tags: TagsDep, clock: ClockDep, uow: UowDep) -> UpdateTag:
    return UpdateTag(tags, clock, uow)


def get_delete_tag(tags: TagsDep, uow: UowDep) -> DeleteTag:
    return DeleteTag(tags, uow)


# --- project use cases -------------------------------------------------------


def get_create_project(
    projects: ProjectsDep, clients: ClientsDep, clock: ClockDep, uow: UowDep
) -> CreateProject:
    return CreateProject(projects, clients, clock, uow)


def get_list_projects(projects: ProjectsDep) -> ListProjects:
    return ListProjects(projects)


def get_update_project(
    projects: ProjectsDep, clients: ClientsDep, clock: ClockDep, uow: UowDep
) -> UpdateProject:
    return UpdateProject(projects, clients, clock, uow)


def get_delete_project(projects: ProjectsDep, uow: UowDep) -> DeleteProject:
    return DeleteProject(projects, uow)


# --- task use cases ----------------------------------------------------------


def get_create_task(
    tasks: TasksDep, projects: ProjectsDep, clock: ClockDep, uow: UowDep
) -> CreateTask:
    return CreateTask(tasks, projects, clock, uow)


def get_list_tasks(tasks: TasksDep, projects: ProjectsDep) -> ListTasks:
    return ListTasks(tasks, projects)


def get_update_task(
    tasks: TasksDep, projects: ProjectsDep, clock: ClockDep, uow: UowDep
) -> UpdateTask:
    return UpdateTask(tasks, projects, clock, uow)


def get_complete_task(
    tasks: TasksDep, projects: ProjectsDep, clock: ClockDep, uow: UowDep
) -> CompleteTask:
    return CompleteTask(tasks, projects, clock, uow)


def get_reopen_task(
    tasks: TasksDep, projects: ProjectsDep, clock: ClockDep, uow: UowDep
) -> ReopenTask:
    return ReopenTask(tasks, projects, clock, uow)


def get_delete_task(tasks: TasksDep, projects: ProjectsDep, uow: UowDep) -> DeleteTask:
    return DeleteTask(tasks, projects, uow)


# --- time entry use cases ----------------------------------------------------


def get_start_timer(
    entries: EntriesDep,
    projects: ProjectsDep,
    tags: TagsDep,
    tasks: TasksDep,
    clock: ClockDep,
    uow: UowDep,
) -> StartTimer:
    return StartTimer(entries, projects, tags, tasks, clock, uow)


def get_stop_timer(entries: EntriesDep, clock: ClockDep, uow: UowDep) -> StopTimer:
    return StopTimer(entries, clock, uow)


def get_running_timer(entries: EntriesDep) -> GetRunningTimer:
    return GetRunningTimer(entries)


def get_list_time_entries(entries: EntriesDep) -> ListTimeEntries:
    return ListTimeEntries(entries)


def get_suggest_time_entries(entries: EntriesDep) -> SuggestTimeEntries:
    return SuggestTimeEntries(entries)


def get_create_time_entry(
    entries: EntriesDep,
    projects: ProjectsDep,
    tags: TagsDep,
    tasks: TasksDep,
    clock: ClockDep,
    uow: UowDep,
) -> CreateTimeEntry:
    return CreateTimeEntry(entries, projects, tags, tasks, clock, uow)


def get_update_time_entry(
    entries: EntriesDep,
    projects: ProjectsDep,
    tags: TagsDep,
    tasks: TasksDep,
    clock: ClockDep,
    uow: UowDep,
) -> UpdateTimeEntry:
    return UpdateTimeEntry(entries, projects, tags, tasks, clock, uow)


def get_split_time_entry(
    entries: EntriesDep,
    projects: ProjectsDep,
    tags: TagsDep,
    tasks: TasksDep,
    clock: ClockDep,
    uow: UowDep,
) -> SplitTimeEntry:
    return SplitTimeEntry(entries, projects, tags, tasks, clock, uow)


def get_delete_time_entry(entries: EntriesDep, uow: UowDep) -> DeleteTimeEntry:
    return DeleteTimeEntry(entries, uow)


# --- report use cases --------------------------------------------------------


def get_get_summary_report(reports: ReportsDep, workspaces: WorkspacesDep) -> GetSummaryReport:
    return GetSummaryReport(reports, workspaces)


def get_get_detailed_report(reports: ReportsDep, workspaces: WorkspacesDep) -> GetDetailedReport:
    return GetDetailedReport(reports, workspaces)


def get_export_detailed_report(
    reports: ReportsDep, workspaces: WorkspacesDep
) -> ExportDetailedReport:
    return ExportDetailedReport(reports, workspaces)


def get_get_weekly_report(reports: ReportsDep, workspaces: WorkspacesDep) -> GetWeeklyReport:
    return GetWeeklyReport(reports, workspaces)
