import asyncio
import logging
import nest_asyncio

logger = logging.getLogger(__name__)

def run_async_in_sync(coroutine):
    """
    Helper to run an async coroutine synchronously.
    Handles cases where an event loop is already running (e.g., in tests or some frameworks)
    by applying nest_asyncio, or creates a new loop if none exists.
    """
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

    if loop.is_running():
        # Apply nest_asyncio to allow nested event loops
        nest_asyncio.apply(loop)
        return loop.run_until_complete(coroutine)
    else:
        return loop.run_until_complete(coroutine)


def run_agent_with_prompt(agent, prompt: str) -> str:
    """
    Helper to run a Google ADK agent with a string prompt and return the final text response.
    Wraps execution using google.adk.runners.Runner.
    """
    from google.adk.runners import Runner
    from google.adk.sessions.in_memory_session_service import InMemorySessionService
    from google.genai import types

    session_service = InMemorySessionService()
    runner = Runner(
        agent=agent,
        app_name=f"app_{agent.name.lower()}",
        session_service=session_service,
        auto_create_session=True
    )

    async def run_agent():
        content = types.Content(role="user", parts=[types.Part.from_text(text=prompt)])
        final_response = None
        async for event in runner.run_async(
            user_id="default_user",
            session_id="default_session",
            new_message=content
        ):
            if event.turn_complete:
                if event.content and event.content.parts:
                    final_response = event.content.parts[0].text
        return final_response

    try:
        return run_async_in_sync(run_agent())
    except Exception as e:
        err_msg = str(e)
        if "dunning" in err_msg or "PERMISSION_DENIED" in err_msg:
            from fastapi import HTTPException
            raise HTTPException(
                status_code=403,
                detail="Your Gemini API key has a billing or permission issue (Google Cloud dunning lock). Please check your payment method on Google AI Studio or configure a different API key under Profile -> API Key."
            )
        elif "API key not found" in err_msg or "API_KEY_INVALID" in err_msg or "API key was provided" in err_msg:
            from fastapi import HTTPException
            raise HTTPException(
                status_code=400,
                detail="Your Gemini API key is invalid or not provided. Please check and update it under Profile -> API Key."
            )
        raise
