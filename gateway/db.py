import secrets
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Index, String, create_engine, event, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

import config
from arcade import data_dir, is_player, setting

# The Player build keeps accounts in a SQLite file in the player's own data folder (ARCADE_DATA_DIR).
DATABASE_URL = setting("DATABASE_URL", f"sqlite:///{(data_dir() / 'gateway.db').as_posix()}" if is_player() else None)
IS_SQLITE = DATABASE_URL.startswith("sqlite")

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False} if IS_SQLITE else {},
                       pool_pre_ping=not IS_SQLITE)
SessionLocal = sessionmaker(engine, expire_on_commit=False)

if IS_SQLITE:
    @event.listens_for(engine, "connect")
    def sqlite_foreign_keys(connection, record):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def now():
    return datetime.now(timezone.utc)


def aware(moment):
    if moment is None or moment.tzinfo is not None:
        return moment
    return moment.replace(tzinfo=timezone.utc)


def new_game_id():
    return config.GAME_ID_PREFIX + "".join(secrets.choice(config.GAME_ID_ALPHABET)
                                           for _ in range(config.GAME_ID_LENGTH))


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254))
    username: Mapped[str] = mapped_column(String(20))
    game_id: Mapped[str] = mapped_column(String(12), unique=True, default=new_game_id)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="player")
    token_version: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


Index("users_email_unique", func.lower(User.email), unique=True)
Index("users_username_unique", func.lower(User.username), unique=True)


class ResetToken(Base):
    __tablename__ = "reset_tokens"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    family_id: Mapped[str] = mapped_column(String(64), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


def init_db():
    Base.metadata.create_all(engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def bump_token_version(db, user):
    user.token_version = (user.token_version or 0) + 1
    moment = now()
    for token in db.query(RefreshToken).filter(RefreshToken.user_id == user.id,
                                               RefreshToken.revoked_at.is_(None)):
        token.revoked_at = moment
    db.commit()
    return user.token_version
