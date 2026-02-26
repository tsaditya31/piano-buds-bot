"""
Claude agent loop for Piano Buds Telegram bot.

Exposes Bookwhen API functions as Claude tools and runs an agentic loop
until Claude produces a final text response with no further tool calls.
"""

import json
import os
from datetime import datetime, timezone
from typing import Any

import anthropic

from bookwhen import BookwhenClient

MODEL = "claude-sonnet-4-6"
MAX_TOKENS = 4096

TOOLS: list[dict] = [
    {
        "name": "list_events",
        "description": (
            "List upcoming or past piano class events from the Bookwhen calendar. "
            "Optionally filter by a date range. Dates should be ISO 8601 format "
            "(e.g. '2026-02-26T00:00:00'). Returns a list of events with their "
            "IDs, titles, start/end times, and location info."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "start_from": {
                    "type": "string",
                    "description": "Filter events starting on or after this ISO 8601 datetime.",
                },
                "start_to": {
                    "type": "string",
                    "description": "Filter events starting on or before this ISO 8601 datetime.",
                },
            },
            "required": [],
        },
    },
    {
        "name": "get_event",
        "description": (
            "Get detailed information about a specific piano class event, including "
            "its location and the list of booked tickets (attendees/students). "
            "Use the event ID returned by list_events."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "event_id": {
                    "type": "string",
                    "description": "The Bookwhen event ID to fetch details for.",
                }
            },
            "required": ["event_id"],
        },
    },
    {
        "name": "list_tickets",
        "description": (
            "List all ticket bookings (customers/students) for a specific event. "
            "Returns attendee details such as names and booking status."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "event_id": {
                    "type": "string",
                    "description": "The Bookwhen event ID to list tickets for.",
                }
            },
            "required": ["event_id"],
        },
    },
]


def _build_system_prompt() -> str:
    today = datetime.now(timezone.utc).strftime("%A, %B %d, %Y")
    return (
        f"You are the Piano Buds assistant, a helpful bot for the Piano Buds music school. "
        f"You help teachers and administrators check their class schedules, view upcoming events, "
        f"and look up student bookings via the Bookwhen scheduling platform.\n\n"
        f"Today's date is {today} (UTC). Use this to resolve relative dates like "
        f"'tomorrow', 'this week', 'next Monday', etc.\n\n"
        f"When answering questions about events or students:\n"
        f"- Always fetch fresh data using the available tools rather than guessing.\n"
        f"- Present event times in a friendly, readable format.\n"
        f"- If no events are found for a date range, say so clearly.\n"
        f"- Keep responses concise and easy to read in a chat interface."
    )


async def _execute_tool(
    tool_name: str, tool_input: dict[str, Any], bookwhen: BookwhenClient
) -> str:
    """Execute a tool call and return the result as a JSON string."""
    try:
        if tool_name == "list_events":
            result = await bookwhen.list_events(
                start_from=tool_input.get("start_from"),
                start_to=tool_input.get("start_to"),
            )
        elif tool_name == "get_event":
            result = await bookwhen.get_event(tool_input["event_id"])
        elif tool_name == "list_tickets":
            result = await bookwhen.list_tickets(tool_input["event_id"])
        else:
            result = {"error": f"Unknown tool: {tool_name}"}
    except Exception as e:
        result = {"error": str(e)}

    return json.dumps(result)


async def run_agent(
    user_message: str,
    history: list[dict],
    anthropic_client: anthropic.AsyncAnthropic,
    bookwhen: BookwhenClient,
) -> str:
    """
    Run the Claude agent loop for a single user message.

    Args:
        user_message: The latest message from the user.
        history:      Mutable list of prior messages (modified in-place).
        anthropic_client: Async Anthropic client instance.
        bookwhen:     BookwhenClient instance.

    Returns:
        Final assistant text response.
    """
    history.append({"role": "user", "content": user_message})

    while True:
        response = await anthropic_client.messages.create(
            model=MODEL,
            max_tokens=MAX_TOKENS,
            system=_build_system_prompt(),
            tools=TOOLS,
            messages=history,
        )

        # Collect tool_use blocks and text blocks from the response
        tool_use_blocks = [b for b in response.content if b.type == "tool_use"]
        text_blocks = [b for b in response.content if b.type == "text"]

        # Append assistant turn to history
        history.append({"role": "assistant", "content": response.content})

        if not tool_use_blocks:
            # No more tool calls — return the final text
            if text_blocks:
                return text_blocks[0].text
            return "I'm sorry, I couldn't generate a response."

        # Execute all tool calls and build a tool_result turn
        tool_results = []
        for block in tool_use_blocks:
            result_content = await _execute_tool(block.name, block.input, bookwhen)
            tool_results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": result_content,
                }
            )

        history.append({"role": "user", "content": tool_results})
