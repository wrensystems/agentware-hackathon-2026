"""Shared contracts. Types and Protocols only — no behaviour, no I/O.

Every package in ``habitat`` depends on this module and on ``habitat.store`` / ``habitat.config``;
packages do not import each other's internals. The composition root (``habitat.app``) wires them.
"""
from .capabilities import (
    ALL_TOOLS,
    CHECKPOINT,
    CONVERSATION_HISTORY,
    EFFECT_TOOLS,
    KERNEL_TOOLS,
    SAY,
    RuleFn,
    FLAG,
    ORIENT,
    REMEMBER,
    REPORT,
    SERVICE_TOOLS,
    SOURCE_READ,
    TASK_RAISE,
    VAULT_READ,
    VAULT_SEARCH,
    VAULT_WRITE_NOTE,
    WEB_FETCH,
    WEB_SEARCH,
    Capability,
    CapabilityContext,
    CapabilityResult,
)
from .conversation import ConversationStore, Message, Thread
from .world import Organ
from .common import (
    BudgetExceeded,
    HabitatError,
    KillEngaged,
    LeaseConflict,
    NotFound,
    PolicyDenied,
    Unauthorized,
    canonical_json,
    digest,
    new_id,
    utcnow,
)
from .events import Event, K, Ledger, Subscription
from .governance import (
    CallRecord,
    CallRegistry,
    KillReport,
    KillSwitch,
    MissionFacts,
    Policy,
    PolicyDecision,
    Session,
    SessionRegistry,
)
from .inference import (
    ENV_INFERENCE_URL,
    ENV_MAX_TURNS,
    ENV_MCP_URL,
    ENV_MODEL,
    ENV_REASONING_EFFORT,
    ENV_SESSION_TOKEN,
    INHABITANT_ENV,
    INHABITANT_PREAMBLE,
    ModelPrice,
    PriceTable,
    SpendLedger,
    Usage,
)
from .memory import MemoryRecord, MemoryService, RecordKind, RecordStatus
from .missions import (
    Budget,
    Check,
    Checkpoint,
    DetectContext,
    Grant,
    TriggerHit,
    Mission,
    MissionService,
    MissionState,
    Receipt,
    Responsibility,
    VerificationResult,
    VerifyContext,
    receipts_from_events,
)
from .perception import Diagnostic, InboxWatcher, Normaliser, Observation, ObservationStore, QuarantinedSegment
from .web import Page, SearchResult, WebError, WebProvider

__all__ = [name for name in dir() if not name.startswith("_")]
