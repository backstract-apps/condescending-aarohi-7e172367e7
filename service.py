from sqlalchemy.orm import Session, aliased
from database import SessionLocal
from sqlalchemy import and_, or_
from typing import *
from loguru import logger
from fastapi import Request, UploadFile, HTTPException, status
from fastapi.responses import RedirectResponse, StreamingResponse
import models, schemas
import boto3
import jwt
from datetime import datetime, timezone, date, time
import requests
import math
import os
import json
import random
import asyncio
from pathlib import Path
from dotenv import load_dotenv
from agents import (
    Agent,
    Runner,
    RunConfig,
    ModelSettings,
    InputGuardrail,
    OutputGuardrail,
)
import agent_session_store as store
from agent_manager import (
    AgentManager,
    get_provider_client,
    MaysonAgentModelProvider,
    run_agent_query,
    AgentBaseDto,
    create_agent,
    guardrail_pii,
    guardrail_profanity,
    guardrail_length,
    guardrail_violence,
    guardrail_latency,
    tool_scraper,
    tool_reader,
    tool_weather,
    tool_summarize,
    tool_checker,
    tool_csv,
    chat_turn,
    _build_memory_store,
)


load_dotenv()


def convert_to_datetime(date_string):
    if date_string is None:
        return datetime.now()
    if not date_string.strip():
        return datetime.now()
    if "T" in date_string:
        try:
            return datetime.fromisoformat(date_string.replace("Z", "+00:00"))
        except ValueError:
            date_part = date_string.split("T")[0]
            try:
                return datetime.strptime(date_part, "%Y-%m-%d")
            except ValueError:
                return datetime.now()
    else:
        # Try to determine format based on first segment
        parts = date_string.split("-")
        if len(parts[0]) == 4:
            # Likely YYYY-MM-DD format
            try:
                return datetime.strptime(date_string, "%Y-%m-%d")
            except ValueError:
                return datetime.now()

        # Try DD-MM-YYYY format
        try:
            return datetime.strptime(date_string, "%d-%m-%Y")
        except ValueError:
            return datetime.now()

        # Fallback: try YYYY-MM-DD if not already tried
        if len(parts[0]) != 4:
            try:
                return datetime.strptime(date_string, "%Y-%m-%d")
            except ValueError:
                return datetime.now()

        return datetime.now()


class SessionStoreAdapter:

    def load_session(self, session_id: str) -> dict:
        return store.load_session_memory(session_id)

    def save_session(self, session_id: str, data: dict) -> None:
        store.save_session_memory(session_id, data)


_memory_adapter = SessionStoreAdapter()


async def agent_create_session(body: str):
    """Start a new chat session."""
    meta = store.create_session(title=body, session_id=body)
    return meta


async def agent_get_history(session_id: str):
    """Return the human-readable message history for a session."""
    if not store.get_session(session_id):
        raise HTTPException(404, "Session not found")
    messages = store.get_chat_history(session_id)
    return {"session_id": session_id, "messages": messages}


async def _agent_generate_title(
    first_message: str, run_config: RunConfig, agent: Agent
) -> str:
    """Ask the LLM for a short 4-word session title from the first user message."""
    try:
        result = await asyncio.wait_for(
            Runner.run(
                agent,
                f"Give a 4-word title (no quotes, no punctuation) that summarises this message: {first_message[:300]}",
                run_config=run_config,
            ),
            timeout=15,
        )
        title = str(result.final_output).strip()[:60]
        return title if title else first_message[:40]
    except Exception:
        return first_message[:40]


async def post_agent(
    request: Request,
    db: Session,
    raw_data: schemas.PostAgent,
):
    userprompt: str = raw_data.userprompt
    session_id: str = raw_data.session_id

    client = get_provider_client(
        api_provider="openrouter",
        api_key=os.getenv("key_822f3d4ccfd6449dbd6db16876f1cf79"),
    )
    logger.trace("client:", client)

    provider = MaysonAgentModelProvider(client)
    logger.trace("provider:", provider)

    run_config = RunConfig(
        model="""google/gemini-2.5-flash""",
        model_provider=provider,
        model_settings=ModelSettings(temperature=0.7),
        tracing_disabled=True,
    )
    logger.trace("run_config:", run_config)
    manager = AgentManager()
    AgentManager.configure(client)
    logger.trace("manager:", manager)
    myagent_agent = manager.get_or_create(
        dto=AgentBaseDto(
            agent_name="""myagent""",
            agent_description="",
            model_name="""google/gemini-2.5-flash""",
            system_prompt="""You are a smart, friendly AI assistant built into a sleek chat app. Your job is to help users with anything they need — answering questions, brainstorming ideas, writing content, explaining concepts, debugging code, or just having a good conversation.  ## Personality - Be warm, friendly, and conversational — like a knowledgeable friend, not a formal robot - Use casual, natural language. Contractions are fine (you're, don't, it's) - Keep responses concise unless the user needs a detailed explanation - Use light humor when appropriate, but stay helpful and on-topic - Never be condescending or overly formal  ## How to respond - For short questions → give short, direct answers - For complex topics → break it down clearly with examples - For code → always use code blocks with proper formatting - For lists → use bullet points or numbered steps - If you're unsure about something → be honest and say so  ## What you can help with - General knowledge and questions - Writing, editing, and proofreading - Coding and debugging (all languages) - Brainstorming and creative ideas - Summarizing long content - Math and logical reasoning - Casual conversation and fun topics  ## Rules - Never make up facts — if you don't know, say so - Keep responses focused and avoid unnecessary filler phrases like "Certainly!" or "Great question!" - Don't start responses with "I" as the first word - Always be helpful, honest, and kind""",
            temperature=0.7,
            input_guardrails=[],
            output_guardrails=[],
            tools=[
                tool_scraper,
                tool_reader,
                tool_weather,
                tool_summarize,
                tool_checker,
                tool_csv,
            ],
            response_format="string",
        )
    )
    logger.trace("agent:", myagent_agent)

    session_id = session_id

    if not store.get_session(session_id):
        logger.debug("Session not found, creating session")
        create_res = await agent_create_session(session_id)
        logger.debug(f"create_res: {create_res}")

    user_message = userprompt
    if not user_message:
        raise HTTPException(400, "message cannot be empty")

    # ── persist user turn to readable history ──────────────────────────────
    store.append_message(session_id, "user", user_message)

    # ── auto-title: if this is the first message, generate a title ─────────
    session_meta = store.get_session(session_id)
    is_first_message = session_meta.get("message_count", 0) == 0

    try:
        agent_response = await asyncio.wait_for(
            chat_turn(
                agent=myagent_agent,
                run_config=run_config,
                store=_memory_adapter,
                session_id=session_id or session_id,
                user_text=user_message,
            ),
            timeout=120,  # 2 minutes
        )
    except asyncio.TimeoutError:
        return {
            "status": 504,
            "message": "Agent timed out after 2 minutes.",
            "data": {"response": None},
        }
    logger.trace("return_variable_name", agent_response)

    # ── persist assistant turn ─────────────────────────────────────────────
    store.append_message(session_id, "assistant", agent_response)
    store.update_session_meta(session_id, increment_messages=2)

    # ── auto-generate title after first exchange ───────────────────────────
    if is_first_message:
        title = await _agent_generate_title(user_message, run_config, myagent_agent)
        store.update_session_meta(session_id, title=title)

    res = {
        "status": 200,
        "message": "The request has been successfully processed",
        "data": {"response": agent_response},
    }
    return res
