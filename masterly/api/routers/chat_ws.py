"""``/ws``: ask questions and follow the answers as they are written."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from masterly.api.routers.auth import (
    reset_current_user,
    still_signed_in,
    ws_auth_failed,
    ws_require_auth,
)
from masterly.services.session.store import ActiveTurnConflict, PathBusy
from masterly.services.session.turn_protocol import (
    PROTOCOL_VERSION,
    CancelTurn,
    CheckActiveTurn,
    Ping,
    Regenerate,
    StartTurn,
    SubmitReply,
    SubscribeTurn,
    Unsubscribe,
    parse_command,
)
from masterly.services.session.turn_runtime import TurnRejected, get_turn_runtime

logger = logging.getLogger(__name__)

router = APIRouter()


class _Connection:
    """One browser connection and the turns it follows."""

    def __init__(self, ws: WebSocket) -> None:
        self.ws = ws
        self.turns = get_turn_runtime()
        self._send_lock = asyncio.Lock()
        self._following: dict[str, asyncio.Task[None]] = {}

    async def send(self, data: dict[str, Any]) -> None:
        # A send to a closed socket fails; the receive loop notices and ends.
        with contextlib.suppress(Exception):
            async with self._send_lock:
                await self.ws.send_text(
                    json.dumps(
                        {**data, "protocol_version": PROTOCOL_VERSION},
                        ensure_ascii=False,
                        default=str,
                    )
                )

    async def refuse(self, code: str, message: str, **fields: Any) -> None:
        await self.send({"type": "protocol_error", "error_code": code, "message": message, **fields})

    async def follow(self, turn_id: str, after_seq: int = 0) -> None:
        async def forward() -> None:
            try:
                async for event in self.turns.subscribe_turn(turn_id, after_seq):
                    await self.send(event)
            except TurnRejected as exc:
                await self.refuse(exc.code, str(exc), turn_id=turn_id)
            except Exception:
                logger.exception("Following turn %s failed", turn_id)
                await self.refuse(
                    "subscription_failed", "Lost track of the answer.", turn_id=turn_id
                )

        await self.unfollow(turn_id)
        self._following[turn_id] = asyncio.create_task(forward())

    async def unfollow(self, turn_id: str) -> None:
        task = self._following.pop(turn_id, None)
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    async def close(self) -> None:
        for turn_id in list(self._following):
            await self.unfollow(turn_id)

    async def handle(self, command: Any) -> None:
        match command:
            case Ping():
                await self.send({"type": "pong"})
            case StartTurn() | Regenerate():
                await self._start(command)
            case SubscribeTurn():
                await self.follow(command.turn_id, command.after_seq)
            case Unsubscribe():
                await self.unfollow(command.turn_id)
            case CheckActiveTurn():
                turn = await self.turns.active_turn(command.session_id)
                await self.send(
                    {
                        "type": "active_turn_info",
                        "session_id": command.session_id,
                        "turn_id": turn["id"] if turn else "",
                        "status": turn["status"] if turn else "none",
                    }
                )
            case CancelTurn():
                await self._acknowledge(command, await self.turns.cancel_turn(command.turn_id))
            case SubmitReply():
                if not await self._signed_in():
                    return
                accepted = await self.turns.submit_reply(
                    command.turn_id,
                    text=command.text,
                    answers=[
                        {"questionId": answer.question_id, "text": answer.text}
                        for answer in command.answers
                    ],
                )
                await self._acknowledge(command, accepted)

    async def _acknowledge(self, command: CancelTurn | SubmitReply, accepted: bool) -> None:
        await self.send(
            {
                "type": "command_ack",
                "command_id": command.command_id,
                "command_type": command.type,
                "turn_id": command.turn_id,
                "accepted": accepted,
            }
        )

    async def _signed_in(self) -> bool:
        """Whether the account still stands; closes the connection if not.

        A connection can outlive its account: check again before spending the
        group's model on it.
        """
        if await still_signed_in():
            return True
        await self.refuse("not_signed_in", "Please sign in again.")
        await self.ws.close(code=4001)
        return False

    async def _start(self, command: StartTurn | Regenerate) -> None:
        if not await self._signed_in():
            return
        session_id = command.session_id or ""
        chosen: dict[str, Any] = {}
        if command.chooses_model:
            chosen["model"] = command.model.model_dump() if command.model else None
        if command.chooses_knowledge:
            chosen["knowledge_bases"] = list(command.knowledge_bases)
        if command.note is not None:
            chosen["note"] = command.note.model_dump()
        try:
            if isinstance(command, StartTurn):
                turn = await self.turns.start_turn(
                    command.content,
                    session_id=command.session_id,
                    workspace_id=command.workspace_id,
                    branch=command.branches,
                    parent_message_id=command.parent_message_id,
                    path_id=command.path_id,
                    learning_mode=command.learning_mode,
                    attachments=command.attachments,
                    card_answer=(
                        command.mastery_answer.model_dump() if command.mastery_answer else None
                    ),
                    card_skip=command.mastery_skip.model_dump() if command.mastery_skip else None,
                    **chosen,
                )
            else:
                turn = await self.turns.regenerate(command.session_id, **chosen)
        except PathBusy as exc:
            await self.refuse(
                "path_busy",
                "Another conversation of this learning path is still being answered.",
                session_id=session_id,
                turn_id=exc.turn_id,
                busy_session_id=exc.session_id,
            )
            return
        except ActiveTurnConflict as exc:
            await self.refuse(
                "turn_active",
                "The previous answer is still being written.",
                session_id=session_id,
                turn_id=exc.turn_id,
            )
            return
        except TurnRejected as exc:
            await self.refuse(exc.code, str(exc), session_id=session_id)
            return
        await self.follow(turn["id"])


@router.websocket("/ws")
async def chat_websocket(ws: WebSocket) -> None:
    token = await ws_require_auth(ws)
    if token is ws_auth_failed:
        return
    await ws.accept()
    connection = _Connection(ws)
    try:
        while True:
            raw = await ws.receive_text()
            try:
                command = parse_command(json.loads(raw))
            except (json.JSONDecodeError, ValidationError):
                await connection.refuse("invalid_command", "Unknown or malformed command.")
                continue
            try:
                await connection.handle(command)
            except Exception:
                logger.exception("Command %s failed", command.type)
                await connection.refuse("internal_error", "The request failed. Please try again.")
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        await connection.close()
        reset_current_user(token)
