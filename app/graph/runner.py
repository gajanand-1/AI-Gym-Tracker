"""
app/graph/runner.py
─────────────────────────────────────────────
Graph execution wrapper.

Provides GymTrackerRunner — a thin, thread-safe singleton that:
  1. Builds the graph once with MemorySaver checkpointing
  2. Exposes sync wrappers (for Streamlit) and async methods
  3. Handles asyncio event-loop management for Streamlit Cloud

Usage from Streamlit:
    runner = GymTrackerRunner.get_instance()
    result = runner.run(user_message, session_id=session_id)
    print(result["response"])
"""

from __future__ import annotations

import asyncio
import logging
import threading
from typing import Any

from langchain_core.messages import HumanMessage

from app.graph.builder import build_graph
from app.graph.state import make_initial_state, make_state_with_image
from app.models.state_models import GymTrackerState
from app.utils.helpers import new_session_id

logger = logging.getLogger(__name__)


class GymTrackerRunner:
    """
    Thread-safe singleton graph runner.
    Call GymTrackerRunner.get_instance() to get the shared instance.
    """

    _instance: GymTrackerRunner | None = None
    _lock = threading.Lock()

    def __init__(self) -> None:
        from langgraph.checkpoint.memory import MemorySaver
        self._checkpointer = MemorySaver()
        self._graph = build_graph(self._checkpointer)
        logger.info("GymTrackerRunner initialised with MemorySaver checkpointer.")

    @classmethod
    def get_instance(cls) -> "GymTrackerRunner":
        """Return the shared singleton instance (thread-safe)."""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    # ── Async execution ───────────────────────────────────────────────────────

    async def arun(
        self,
        user_message: str,
        user_id: int = 1,
        session_id: str | None = None,
        image_path: str | None = None,
        image_base64: str | None = None,
        confirmed_food_items: list[dict] | None = None,
    ) -> dict[str, Any]:
        """
        Async: run the full graph pipeline.

        Returns the final state dict with at minimum:
          response, intent, nutrition_result, water_amount_ml, weight_kg, error
        """
        sid = session_id or new_session_id()

        # Build initial state
        if image_path or image_base64:
            state = make_state_with_image(
                image_path=image_path or "",
                image_base64=image_base64,
                user_message=user_message or "Analyze this food image",
                user_id=user_id,
                session_id=sid,
                confirmed_items=confirmed_food_items,
            )
        else:
            state = make_initial_state(
                user_message=user_message,
                user_id=user_id,
                session_id=sid,
            )

        # LangGraph config: thread_id for MemorySaver to track conversation
        graph_config = {"configurable": {"thread_id": sid}}

        try:
            final_state = await self._graph.ainvoke(state, config=graph_config)
            return dict(final_state)
        except Exception as e:
            logger.error("Graph execution error: %s", e, exc_info=True)
            return {
                "response": f"An error occurred: {e}. Please try again.",
                "intent": "query",
                "error": str(e),
                "nutrition_result": None,
                "water_amount_ml": None,
                "weight_kg": None,
            }

    # ── Sync wrapper for Streamlit ────────────────────────────────────────────

    def run(
        self,
        user_message: str,
        user_id: int = 1,
        session_id: str | None = None,
        image_path: str | None = None,
        image_base64: str | None = None,
        confirmed_food_items: list[dict] | None = None,
    ) -> dict[str, Any]:
        """
        Synchronous wrapper around arun().
        Handles event loop management for Streamlit Cloud.
        """
        coro = self.arun(
            user_message=user_message,
            user_id=user_id,
            session_id=session_id,
            image_path=image_path,
            image_base64=image_base64,
            confirmed_food_items=confirmed_food_items,
        )
        return _run_async(coro)

    def run_image(
        self,
        image_path: str,
        meal_type: str = "snack",
        user_id: int = 1,
        session_id: str | None = None,
    ) -> dict[str, Any]:
        """
        Convenience method: run image-only detection (no confirmation yet).
        Returns the detected food items for the UI to show the editable table.
        """
        return self.run(
            user_message=f"What food is in this {meal_type} image?",
            user_id=user_id,
            session_id=session_id,
            image_path=image_path,
        )

    def run_with_confirmed_items(
        self,
        confirmed_food_items: list[dict],
        image_path: str | None = None,
        meal_type: str = "snack",
        user_id: int = 1,
        session_id: str | None = None,
    ) -> dict[str, Any]:
        """
        Run pipeline after user has confirmed/edited food items from image.
        Skips vision detection — goes straight to nutrition cascade.
        """
        # Tag all items with meal_type
        for item in confirmed_food_items:
            item.setdefault("meal_type", meal_type)
            item.setdefault("source", "image")

        return self.run(
            user_message="Log these confirmed food items",
            user_id=user_id,
            session_id=session_id,
            image_path=image_path,
            confirmed_food_items=confirmed_food_items,
        )


# ── Asyncio helpers ───────────────────────────────────────────────────────────

def _run_async(coro) -> Any:
    """
    Run a coroutine synchronously.
    Works in Streamlit (which may already have a running event loop).
    """
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            # Streamlit / Jupyter context — use nest_asyncio or a new thread
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                future = executor.submit(_run_in_new_loop, coro)
                return future.result(timeout=120)
        else:
            return loop.run_until_complete(coro)
    except RuntimeError:
        return asyncio.run(coro)


def _run_in_new_loop(coro) -> Any:
    """Run a coroutine in a fresh event loop (used in worker threads)."""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()
