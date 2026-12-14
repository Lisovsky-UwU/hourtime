"""SQLAlchemy tables.

Deliberately separate from the domain entities: the storage shape may drift
(indexes, denormalisation) without dragging the business rules along.
"""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def _uuid_pk() -> Mapped[UUID]:
    return mapped_column(PgUUID(as_uuid=True), primary_key=True)


class UserModel(Base):
    __tablename__ = "users"

    id: Mapped[UUID] = _uuid_pk()
    # Stored already folded to lower case by the domain, so a plain unique
    # index is enough and the citext extension is not needed.
    email: Mapped[str] = mapped_column(sa.String(320), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(sa.String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=True)
    # Users and workspaces point at each other. Registration inserts the user
    # first, so this check waits for the commit; `use_alter` breaks the cycle
    # for metadata sorting.
    default_workspace_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        sa.ForeignKey(
            "workspaces.id",
            name="fk_users_default_workspace_id",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
        nullable=False,
    )
    display_name: Mapped[str | None] = mapped_column(sa.String(100))
    timezone: Mapped[str | None] = mapped_column(sa.String(64))
    week_start: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False, server_default="1")
    duration_format: Mapped[str] = mapped_column(
        sa.String(16), nullable=False, server_default="classic"
    )
    hour_cycle: Mapped[int] = mapped_column(sa.SmallInteger, nullable=False, server_default="24")
    entry_grouping: Mapped[str] = mapped_column(
        sa.String(16), nullable=False, server_default="consecutive"
    )
    created_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False)


class WorkspaceModel(Base):
    __tablename__ = "workspaces"

    id: Mapped[UUID] = _uuid_pk()
    name: Mapped[str] = mapped_column(sa.String(100), nullable=False)
    owner_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    default_hourly_rate: Mapped[Decimal | None] = mapped_column(sa.Numeric(12, 2))
    currency: Mapped[str] = mapped_column(sa.String(3), nullable=False, server_default="USD")
    created_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False)

    __table_args__ = (sa.Index("ix_workspaces_owner_id", "owner_id"),)


class WorkspaceMemberModel(Base):
    __tablename__ = "workspace_members"

    workspace_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
        primary_key=True,
    )
    user_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    role: Mapped[str] = mapped_column(sa.String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False)

    # The primary key covers the membership check; this one, a user's workspace list.
    __table_args__ = (sa.Index("ix_workspace_members_user_id", "user_id"),)


class WorkspaceInviteModel(Base):
    __tablename__ = "workspace_invites"

    id: Mapped[UUID] = _uuid_pk()
    workspace_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(sa.String(64), nullable=False, unique=True)
    role: Mapped[str] = mapped_column(sa.String(16), nullable=False)
    created_by: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))

    __table_args__ = (sa.Index("ix_workspace_invites_workspace_id", "workspace_id"),)


class SessionModel(Base):
    __tablename__ = "sessions"

    id: Mapped[UUID] = _uuid_pk()
    user_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    access_token_hash: Mapped[str] = mapped_column(sa.String(64), unique=True, nullable=False)
    refresh_token_hash: Mapped[str] = mapped_column(sa.String(64), unique=True, nullable=False)
    access_expires_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False)
    refresh_expires_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    rotated_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False)
    last_used_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False)
    user_agent: Mapped[str | None] = mapped_column(sa.String(512))
    ip: Mapped[str | None] = mapped_column(sa.String(45))

    __table_args__ = (
        sa.Index("ix_sessions_user_id", "user_id"),
        # Drives the retention sweep.
        sa.Index("ix_sessions_refresh_expires_at", "refresh_expires_at"),
    )


class ClientModel(Base):
    __tablename__ = "clients"

    id: Mapped[UUID] = _uuid_pk()
    workspace_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(sa.String(100), nullable=False)
    archived_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False)

    __table_args__ = (
        sa.Index("ix_clients_workspace_id", "workspace_id"),
        # Same rule as projects: archived clients may repeat a live one's name.
        sa.Index(
            "uq_clients_workspace_active_name",
            "workspace_id",
            sa.text("lower(name)"),
            unique=True,
            postgresql_where=sa.text("archived_at IS NULL"),
        ),
    )


class ProjectModel(Base):
    __tablename__ = "projects"

    id: Mapped[UUID] = _uuid_pk()
    workspace_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    client_id: Mapped[UUID | None] = mapped_column(
        PgUUID(as_uuid=True), sa.ForeignKey("clients.id", ondelete="SET NULL")
    )
    name: Mapped[str] = mapped_column(sa.String(100), nullable=False)
    color: Mapped[str] = mapped_column(sa.String(7), nullable=False)
    billable: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, server_default=sa.false())
    hourly_rate: Mapped[Decimal | None] = mapped_column(sa.Numeric(12, 2))
    archived_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False)

    __table_args__ = (
        sa.Index("ix_projects_workspace_id", "workspace_id"),
        sa.Index("ix_projects_client_id", "client_id"),
        # Names are unique per workspace among live projects; archived ones may repeat.
        sa.Index(
            "uq_projects_workspace_active_name",
            "workspace_id",
            sa.text("lower(name)"),
            unique=True,
            postgresql_where=sa.text("archived_at IS NULL"),
        ),
    )


class TaskModel(Base):
    __tablename__ = "tasks"

    id: Mapped[UUID] = _uuid_pk()
    project_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(sa.String(100), nullable=False)
    estimated_seconds: Mapped[int | None] = mapped_column(sa.Integer)
    completed_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False)

    __table_args__ = (
        sa.CheckConstraint("estimated_seconds > 0", name="ck_tasks_estimated_seconds_positive"),
        sa.Index("ix_tasks_project_id", "project_id"),
        sa.Index(
            "uq_tasks_project_active_name",
            "project_id",
            sa.text("lower(name)"),
            unique=True,
            postgresql_where=sa.text("completed_at IS NULL"),
        ),
    )


class TagModel(Base):
    __tablename__ = "tags"

    id: Mapped[UUID] = _uuid_pk()
    workspace_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(sa.String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False)

    __table_args__ = (
        # Also serves lookups by workspace, so there is no separate workspace index.
        sa.Index("uq_tags_workspace_name", "workspace_id", sa.text("lower(name)"), unique=True),
    )


class TimeEntryModel(Base):
    __tablename__ = "time_entries"

    id: Mapped[UUID] = _uuid_pk()
    user_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    project_id: Mapped[UUID | None] = mapped_column(
        PgUUID(as_uuid=True), sa.ForeignKey("projects.id", ondelete="SET NULL")
    )
    # A deleted task takes itself off the entry, just like a deleted project.
    task_id: Mapped[UUID | None] = mapped_column(
        PgUUID(as_uuid=True), sa.ForeignKey("tasks.id", ondelete="SET NULL")
    )
    description: Mapped[str] = mapped_column(sa.Text, nullable=False, default="")
    billable: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, server_default=sa.false())
    started_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False)
    stopped_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), nullable=False)

    __table_args__ = (
        sa.Index("ix_time_entries_user_started_at", "user_id", sa.text("started_at DESC")),
        sa.Index("ix_time_entries_project_id", "project_id"),
        sa.Index("ix_time_entries_task_id", "task_id"),
        # Team reports: a workspace's entries over a period, whoever tracked them.
        sa.Index(
            "ix_time_entries_workspace_started_at", "workspace_id", sa.text("started_at DESC")
        ),
        # One running timer per user. Lifting this constraint is all it takes to
        # allow parallel timers later.
        sa.Index(
            "uq_time_entries_one_running",
            "user_id",
            unique=True,
            postgresql_where=sa.text("stopped_at IS NULL"),
        ),
    )


class TimeEntryTagModel(Base):
    __tablename__ = "time_entry_tags"

    time_entry_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        sa.ForeignKey("time_entries.id", ondelete="CASCADE"),
        primary_key=True,
    )
    tag_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True), sa.ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True
    )

    # The primary key covers lookups by entry; this one covers the tag filter
    # and the cascade when a tag is deleted.
    __table_args__ = (sa.Index("ix_time_entry_tags_tag_id", "tag_id"),)
