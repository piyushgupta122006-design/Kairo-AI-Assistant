import asyncio
from datetime import datetime
import json
from pathlib import Path
import sys
import unittest.mock as mock

# Ensure project root and server directory are on sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
SERVER_DIR = Path(__file__).resolve().parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from ddgs.exceptions import DDGSException, RatelimitException, TimeoutException

from core import llm
import main
from server.tools import web_search


def _make_mock_ddgs(return_value=None, side_effect=None):
    """Create a mock DDGS context manager matching ddgs 9.16.1 DDGS(timeout=...) + .text(...)."""
    fake_client = mock.MagicMock()
    if side_effect is not None:
        fake_client.text.side_effect = side_effect
    else:
        fake_client.text.return_value = return_value

    fake_cm = mock.MagicMock()
    fake_cm.__enter__.return_value = fake_client
    fake_cm.__exit__.return_value = False
    return fake_cm, fake_client


def test_search_web_happy_path_clamping_and_sanitization():
    print("[TEST 1/4] Testing search_web happy path, ddgs 9.16.1 params, clamping, and URL sanitization...")
    noisy_body = (
        "**Python 3.14** released in October 2025. Check [release notes]"
        "(https://docs.python.org/3.14/whatsnew/3.14.html) or visit https://www.python.org/downloads/ "
        "and www.python.org/dev/peps/ for details • #python `whatsnew` "
        + ("extra context words " * 20)
    )
    raw_items = [
        {
            "title": "<b>Python 3.14</b> Release & News https://docs.python.org/3.14/",
            "href": "https://www.docs.python.org/3.14/whatsnew/3.14.html",
            "body": noisy_body,
        },
        {
            "title": "Python 3.14 Schedule",
            "href": "https://peps.python.org/pep-0745/",
            "body": "PEP 745 tracks the official Python 3.14 release schedule and milestones.",
        },
        {
            "title": "Python Downloads",
            "href": "https://python.org/downloads/",
            "body": "Official installers for Windows and macOS.",
        },
        {
            "title": "Extra fourth item",
            "href": "https://example.org/fourth",
            "body": "Should be excluded by max_results clamping.",
        },
    ]

    # 1. Verify clamping upper bound (10 -> 3), DDGS(timeout=6), and text(query=..., max_results=3)
    fake_cm, fake_client = _make_mock_ddgs(return_value=raw_items)
    with mock.patch.object(web_search, "DDGS", return_value=fake_cm) as mock_ddgs_cls:
        res = web_search.search_web("  Python   3.14   release  ", max_results=10)

    mock_ddgs_cls.assert_called_once_with(timeout=6)
    fake_client.text.assert_called_once_with(query="Python 3.14 release", max_results=3)
    assert res["status"] == "success"
    assert res["query"] == "Python 3.14 release"
    assert len(res["results"]) == 3

    first = res["results"][0]
    assert set(first.keys()) == {"title", "snippet", "source"}
    assert first["source"] == "docs.python.org"
    assert "https://" not in first["title"] and "http://" not in first["title"]
    assert "<b>" not in first["title"]
    assert "https://" not in first["snippet"] and "www." not in first["snippet"]
    assert "**" not in first["snippet"] and "`" not in first["snippet"] and "#" not in first["snippet"]
    assert "release notes" in first["snippet"]
    assert len(first["snippet"]) <= 220

    # 2. Verify lower-bound clamping (0 -> 1, -3 -> 1) and None -> 3
    for requested, expected_limit in [(0, 1), (-3, 1), (2, 2), (None, 3)]:
        cm_i, client_i = _make_mock_ddgs(return_value=raw_items)
        with mock.patch.object(web_search, "DDGS", return_value=cm_i):
            r_i = web_search.search_web("Python 3.14", max_results=requested)
        client_i.text.assert_called_once_with(query="Python 3.14", max_results=expected_limit)
        assert r_i["status"] == "success"
        assert len(r_i["results"]) == expected_limit

    # 3. Verify async wrapper executes without blocking
    cm_async, _ = _make_mock_ddgs(return_value=raw_items[:1])
    with mock.patch.object(web_search, "DDGS", return_value=cm_async):
        res_async = asyncio.run(web_search.search_web_async("Python 3.14", max_results=1))
    assert res_async["status"] == "success" and len(res_async["results"]) == 1
    print("  [OK] search_web happy path, ddgs 9.16.1 params, clamping, and URL/noise stripping verified.")


def test_search_web_error_resilience():
    print("[TEST 2/4] Testing search_web error resilience (empty queries, rate limits, timeouts, zero results)...")
    # 1. Empty / blank / non-string queries must never invoke DDGS
    with mock.patch.object(web_search, "DDGS") as mock_ddgs_cls:
        for bad_query in ("", "   \t\n ", None):
            res = web_search.search_web(bad_query)  # type: ignore[arg-type]
            assert res["status"] == "error" and res["message"]
        mock_ddgs_cls.assert_not_called()

    # 2. Rate-limit, timeout, generic DDGSException, and RuntimeError
    error_cases = [
        (RatelimitException("202 Ratelimit"), "rate-limited"),
        (DDGSException("202 Ratelimit"), "rate-limited"),
        (TimeoutException("Request timed out"), "timed out"),
        (TimeoutError("socket timed out"), "timed out"),
        (DDGSException("No results found."), "no web search results"),
        (RuntimeError("Unexpected network glitch"), "failed"),
    ]
    for exc, expected_hint in error_cases:
        fake_cm, _ = _make_mock_ddgs(side_effect=exc)
        with mock.patch.object(web_search, "DDGS", return_value=fake_cm):
            res = web_search.search_web("latest news")
        assert res["status"] == "error", f"Expected error for {exc!r}, got {res}"
        assert expected_hint in res["message"].lower(), f"Unexpected error msg {res['message']!r} for {exc!r}"

    # 3. Empty or unparseable result lists
    for empty_payload in ([], None, [{"title": "", "body": "", "href": "https://example.com"}]):
        fake_cm, _ = _make_mock_ddgs(return_value=empty_payload)
        with mock.patch.object(web_search, "DDGS", return_value=fake_cm):
            res = web_search.search_web("obscure query")
        assert res["status"] == "error"
        assert "no web search results" in res["message"].lower()

    print("  [OK] All error cases returned clean status='error' dicts without unhandled exceptions.")


def test_llm_web_search_schema_prompt_and_isolation():
    print("[TEST 3/4] Testing LLM web_search registration, SYSTEM_PROMPT invariants, and memory_db isolation...")
    assert "web_search" in llm.TOOL_REGISTRY, "web_search missing from TOOL_REGISTRY"

    schema = next((t["function"] for t in llm.KAIRO_TOOLS if t["function"]["name"] == "web_search"), None)
    assert schema is not None, "web_search missing from KAIRO_TOOLS"
    params = schema["parameters"]
    assert params["required"] == ["query"]
    assert params["properties"]["query"]["type"] == "string"
    max_res_prop = params["properties"]["max_results"]
    assert max_res_prop["type"] == ["integer", "null"]
    assert "minimum" not in max_res_prop and "maximum" not in max_res_prop, (
        "Nullable union max_results must omit minimum/maximum for Groq strict schema compatibility"
    )

    # Prompt rules
    assert "WEB SEARCH:" in llm.SYSTEM_PROMPT
    assert "web_search" in llm.SYSTEM_PROMPT
    assert "2 concise" in llm.SYSTEM_PROMPT
    assert "zero URLs" in llm.SYSTEM_PROMPT
    assert "raw domain names" in llm.SYSTEM_PROMPT
    assert "NEGATIVE COMMAND:" in llm.SYSTEM_PROMPT
    assert "don't search" in llm.SYSTEM_PROMPT
    assert "search mat karo" in llm.SYSTEM_PROMPT

    # Mocked 2-hop tool execution verifying nullable max_results=None, sanitization, and clean memory_db
    tool_call = mock.MagicMock()
    tool_call.id = "call_ws_1"
    tool_call.function = mock.MagicMock()
    tool_call.function.name = "web_search"
    tool_call.function.arguments = json.dumps({"query": "Python 3.14 release date", "max_results": None})

    msg_turn1 = mock.MagicMock(content=None, tool_calls=[tool_call])
    msg_turn2 = mock.MagicMock(
        content="**Python 3.14** was released on October 7, 2025. Check [docs](https://docs.python.org/3.14/) or https://python.org.",
        tool_calls=None,
    )

    fake_cm, _ = _make_mock_ddgs(
        return_value=[
            {
                "title": "Python 3.14.0 Release",
                "href": "https://docs.python.org/3.14/",
                "body": "Python 3.14.0 was released on October 7, 2025 with deferred annotations.",
            }
        ]
    )
    persisted_chat = []

    with (
        mock.patch.object(web_search, "DDGS", return_value=fake_cm),
        mock.patch.object(
            llm.memory_db,
            "add_chat_message",
            side_effect=lambda role, content: persisted_chat.append({"role": role, "content": content}),
        ),
        mock.patch.object(
            llm.groq_brain.client.chat.completions,
            "create",
            side_effect=[
                mock.MagicMock(choices=[mock.MagicMock(message=msg_turn1)]),
                mock.MagicMock(choices=[mock.MagicMock(message=msg_turn2)]),
            ],
        ) as mock_create,
    ):
        res = llm.groq_brain.process_message("search Python 3.14 release date", history=[])

    assert mock_create.call_count == 2
    assert res.tool_events == [
        {
            "tool": "web_search",
            "status": "success",
            "detail": "Searched web: Python 3.14 release date",
        }
    ]
    assert "https://" not in res.text and "**" not in res.text and "`" not in res.text
    assert "Python 3.14 was released on October 7, 2025." in res.text

    # Confirm memory_db persisted only plain-text user/assistant turns (no raw snippet dumps)
    assert persisted_chat == [
        {"role": "user", "content": "search Python 3.14 release date"},
        {"role": "assistant", "content": res.text},
    ]
    assert "deferred annotations" not in json.dumps(persisted_chat)
    print("  [OK] LLM schema, SYSTEM_PROMPT invariants, URL/markdown sanitization, and clean DB persistence verified.")


def test_router_anti_collision_hud_and_async_dispatch():
    print("[TEST 4/4] Testing router anti-collision, HUD compact normalization, and async command dispatch...")
    should_reach_llm = [
        "google Python 3.14 release",
        "search latest AI news",
        "search weather in Mumbai",
        "hey kairo search battery price",
        "Hairo, search mobile battery price.",
        "A Kairo, search battery price.",
        "okay google CPU benchmark",
        "hey search CPU benchmarks",
        "battery price google karo",
        "latest AI news search karo",
        "Python 3.14 search kar do",
        "look up RAM prices",
        "don't search Python 3.14",
        "search mat karo",
        "open google",
    ]
    for phrase in should_reach_llm:
        routed = main.parse_imperative_os_command(phrase)
        assert routed is None, f"Router hijacked '{phrase}' into {routed}"

    # Existing OS/telemetry/vision fast-paths must stay intact
    assert main.parse_imperative_os_command("open chrome") == {"tool": "launch_app", "args": {"app_name": "chrome"}}
    assert main.parse_imperative_os_command("google chrome kholo") == {"tool": "launch_app", "args": {"app_name": "chrome"}}
    # Current app_patterns / ALLOWED_APPS only map 'chrome'/'browser', so 'open google chrome' routes to LLM -> launch_app('chrome')
    assert main.parse_imperative_os_command("open google chrome") is None
    assert main.parse_imperative_os_command("battery status?") == {"tool": "get_battery", "args": {}}
    assert main.parse_imperative_os_command("cpu usage?") == {"tool": "get_cpu", "args": {}}
    assert main.parse_imperative_os_command("check my screen") == {
        "tool": "analyze_screen",
        "args": {"question": "check my screen"},
    }
    assert main.parse_imperative_os_command("stop") == {"tool": "stop_assistant", "args": {}}

    # HUD detail normalization
    assert main._format_hud_tool_detail("web_search", "success", "Python 3.14 release") == (
        "Searched web: Python 3.14 release"
    )
    assert main._format_hud_tool_detail("web_search", "success", "Searched web: Python 3.14 release") == (
        "Searched web: Python 3.14 release"
    )
    raw_dict_dump = "{'status': 'success', 'query': 'AI news', 'results': [{'snippet': 'SECRET_RAW_SNIPPET'}]}"
    hud_from_dict = main._format_hud_tool_detail("web_search", "success", raw_dict_dump)
    assert hud_from_dict == "Searched web: AI news"
    assert "SECRET_RAW_SNIPPET" not in hud_from_dict

    long_query = "Q" * 160
    hud_long = main._format_hud_tool_detail("web_search", "success", long_query)
    assert len(hud_long) == 120 and hud_long.endswith("...")

    hud_err = main._format_hud_tool_detail("web_search", "error", "E" * 160)
    assert len(hud_err) == 120 and hud_err.endswith("...")

    # Async end-to-end handle_user_command path (via asyncio.to_thread)
    async def _run_async_flow():
        orig_state = main.manager.current_state
        broadcasted = []

        async def _fake_broadcast(msg):
            broadcasted.append(msg)

        tool_call = mock.MagicMock()
        tool_call.id = "call_ws_async"
        tool_call.function = mock.MagicMock()
        tool_call.function.name = "web_search"
        tool_call.function.arguments = json.dumps({"query": "latest AI news", "max_results": 2})

        fake_cm, _ = _make_mock_ddgs(
            return_value=[
                {
                    "title": "AI Weekly Summary",
                    "href": "https://news.ycombinator.com/",
                    "body": "Major model updates released this week.",
                }
            ]
        )

        try:
            with (
                mock.patch.object(main.manager, "broadcast", side_effect=_fake_broadcast),
                mock.patch.object(web_search, "DDGS", return_value=fake_cm),
                mock.patch.object(main.memory_db, "get_recent_chat", return_value=[]),
                mock.patch.object(main.memory_db, "add_chat_message"),
                mock.patch.object(
                    main.groq_brain.client.chat.completions,
                    "create",
                    side_effect=[
                        mock.MagicMock(
                            choices=[mock.MagicMock(message=mock.MagicMock(content=None, tool_calls=[tool_call]))]
                        ),
                        mock.MagicMock(
                            choices=[
                                mock.MagicMock(
                                    message=mock.MagicMock(
                                        content="Several major AI model updates were announced this week.",
                                        tool_calls=None,
                                    )
                                )
                            ]
                        ),
                    ],
                ),
            ):
                await main.handle_user_command("search latest AI news", is_voice=False)

            tool_events = [m["payload"] for m in broadcasted if m.get("type") == "TOOL_EXECUTION"]
            assert tool_events == [
                {
                    "tool": "web_search",
                    "status": "success",
                    "detail": "Searched web: latest AI news",
                }
            ]
            asst_msgs = [
                m["payload"]["text"]
                for m in broadcasted
                if m.get("type") == "TRANSCRIPT" and m["payload"]["role"] == "assistant"
            ]
            assert asst_msgs == ["Several major AI model updates were announced this week."]
            assert main.manager.current_state == "IDLE"
        finally:
            main.manager.current_state = orig_state

    asyncio.run(_run_async_flow())
    print("  [OK] Router anti-collision, HUD compact normalization, and async command dispatch verified.")


def test_post_tool_fallback_and_dynamic_date():
    print("[TEST 5/5] Testing honest post-tool fallback and dynamic per-request date injection...")

    def _make_tool_call(call_id: str, name: str, args: dict):
        tc = mock.MagicMock()
        tc.id = call_id
        tc.function = mock.MagicMock()
        tc.function.name = name
        tc.function.arguments = json.dumps(args)
        return tc

    # (a) All tools failed + post-tool completion exception
    ws_call = _make_tool_call("call_fail_1", "web_search", {"query": "xyzzy nonexistent query"})
    msg_fail_t1 = mock.MagicMock(content=None, tool_calls=[ws_call])
    fake_cm_empty, _ = _make_mock_ddgs(return_value=[])
    with (
        mock.patch.object(web_search, "DDGS", return_value=fake_cm_empty),
        mock.patch.object(llm.memory_db, "add_chat_message"),
        mock.patch.object(
            llm.groq_brain.client.chat.completions,
            "create",
            side_effect=[
                mock.MagicMock(choices=[mock.MagicMock(message=msg_fail_t1)]),
                RuntimeError("400 tool_use_failed"),
            ],
        ),
    ):
        res_fail = llm.groq_brain.process_message("search xyzzy nonexistent query", history=[])

    assert res_fail.text != "Actions executed successfully."
    assert "success" not in res_fail.text.lower()
    assert "couldn't complete" in res_fail.text.lower()
    assert "no web search results" in res_fail.text.lower()

    # (a2) Failed tool + empty HTTP 200 post-tool content must NOT claim "Action completed."
    with (
        mock.patch.object(web_search, "DDGS", return_value=fake_cm_empty),
        mock.patch.object(llm.memory_db, "add_chat_message"),
        mock.patch.object(
            llm.groq_brain.client.chat.completions,
            "create",
            side_effect=[
                mock.MagicMock(choices=[mock.MagicMock(message=msg_fail_t1)]),
                mock.MagicMock(choices=[mock.MagicMock(message=mock.MagicMock(content="   ", tool_calls=None))]),
            ],
        ),
    ):
        res_empty = llm.groq_brain.process_message("search xyzzy nonexistent query", history=[])

    assert res_empty.text != "Action completed."
    assert "couldn't complete" in res_empty.text.lower()

    # (a3) Partial failure (1 succeeded, 1 failed) + post-tool completion exception
    vol_call = _make_tool_call("call_ok_1", "set_volume", {"level": 50})
    ws_fail_call = _make_tool_call("call_fail_2", "web_search", {"query": "missing topic"})
    msg_partial_t1 = mock.MagicMock(content=None, tool_calls=[vol_call, ws_fail_call])
    with (
        mock.patch.dict(
            llm.TOOL_REGISTRY,
            {"set_volume": lambda level: {"status": "success", "message": f"Volume set to {level} percent."}},
        ),
        mock.patch.object(web_search, "DDGS", return_value=fake_cm_empty),
        mock.patch.object(llm.memory_db, "add_chat_message"),
        mock.patch.object(
            llm.groq_brain.client.chat.completions,
            "create",
            side_effect=[
                mock.MagicMock(choices=[mock.MagicMock(message=msg_partial_t1)]),
                RuntimeError("400 tool_use_failed"),
            ],
        ),
    ):
        res_partial = llm.groq_brain.process_message("set volume to 50 and search missing topic", history=[])

    assert res_partial.text != "Actions executed successfully."
    assert "1 of 2" in res_partial.text
    assert "failed" in res_partial.text.lower()

    # (b) All tools succeeded + post-tool completion exception
    msg_ok_t1 = mock.MagicMock(content=None, tool_calls=[vol_call])
    with (
        mock.patch.dict(
            llm.TOOL_REGISTRY,
            {"set_volume": lambda level: {"status": "success", "message": f"Volume set to {level} percent."}},
        ),
        mock.patch.object(llm.memory_db, "add_chat_message"),
        mock.patch.object(
            llm.groq_brain.client.chat.completions,
            "create",
            side_effect=[
                mock.MagicMock(choices=[mock.MagicMock(message=msg_ok_t1)]),
                RuntimeError("Groq API timeout"),
            ],
        ),
    ):
        res_ok = llm.groq_brain.process_message("set volume to 50", history=[])

    assert res_ok.text == "Volume set to 50 percent."

    # Helper scoping checks: whitespace detail and non-web_search "no results found"
    assert llm._build_post_tool_fallback([{"tool": "set_volume", "status": "error", "detail": "   "}]) == (
        "I couldn't complete that action: set_volume failed"
    )
    assert llm._is_failed_tool_event(
        {"tool": "list_reminders", "status": "success", "detail": "No results found."}
    ) is False
    assert llm._is_failed_tool_event(
        {"tool": "web_search", "status": "success", "detail": "No results found."}
    ) is True

    # (c) Dynamic per-request date injected into system prompt
    captured_system_prompts = []

    def _capture_create(**kwargs):
        captured_system_prompts.append(kwargs["messages"][0]["content"])
        return mock.MagicMock(choices=[mock.MagicMock(message=mock.MagicMock(content="Okay.", tool_calls=None))])

    with (
        mock.patch.object(llm, "datetime") as mock_dt,
        mock.patch.object(llm.memory_db, "add_chat_message"),
        mock.patch.object(llm.groq_brain.client.chat.completions, "create", side_effect=_capture_create),
    ):
        mock_dt.now.return_value = datetime(2027, 3, 15, 10, 30, 0)
        llm.groq_brain.process_message("latest AI news", history=[])
        mock_dt.now.return_value = datetime(2028, 1, 2, 9, 0, 0)
        llm.groq_brain.process_message("latest Gemini updates", history=[])

    assert "Current date: 2027-03-15" in captured_system_prompts[0]
    assert "Current date: 2028-01-02" in captured_system_prompts[1]
    print("  [OK] Honest post-tool fallbacks (error, empty, partial, success), helper guards, and dynamic date verified.")


def test_sequential_multi_round_tool_loop():
    print("[TEST 6/6] Testing bounded sequential multi-round tool loop (MAX_TOOL_ROUNDS=3)...")
    assert llm.MAX_TOOL_ROUNDS == 3

    def _make_tool_call(call_id: str, name: str, args: dict):
        tc = mock.MagicMock()
        tc.id = call_id
        tc.function = mock.MagicMock()
        tc.function.name = name
        tc.function.arguments = json.dumps(args)
        return tc

    # 1. 2-round sequential tool sequence: set_volume(30) -> get_battery_status() -> combined reply
    tc_vol = _make_tool_call("call_seq_1", "set_volume", {"level": 30})
    tc_bat = _make_tool_call("call_seq_2", "get_battery_status", {})
    msg_r1 = mock.MagicMock(content=None, tool_calls=[tc_vol])
    msg_r2 = mock.MagicMock(content=None, tool_calls=[tc_bat])
    msg_r3 = mock.MagicMock(
        content="Volume set to 30 percent and battery is at 80 percent and charging.",
        tool_calls=None,
    )

    mock_vol = mock.MagicMock(return_value={"status": "success", "message": "Volume set to 30%"})
    mock_bat = mock.MagicMock(return_value={"status": "success", "message": "Battery is at 80% and charging."})
    persisted_chat = []

    with (
        mock.patch.dict(
            llm.TOOL_REGISTRY,
            {"set_volume": mock_vol, "get_battery_status": mock_bat},
        ),
        mock.patch.object(
            llm.memory_db,
            "add_chat_message",
            side_effect=lambda role, content: persisted_chat.append({"role": role, "content": content}),
        ),
        mock.patch.object(
            llm.groq_brain.client.chat.completions,
            "create",
            side_effect=[
                mock.MagicMock(choices=[mock.MagicMock(message=msg_r1)]),
                mock.MagicMock(choices=[mock.MagicMock(message=msg_r2)]),
                mock.MagicMock(choices=[mock.MagicMock(message=msg_r3)]),
            ],
        ) as mock_create,
    ):
        res = llm.groq_brain.process_message("Set volume to 30% and check battery status", history=[])

    assert mock_create.call_count == 3
    for call in mock_create.call_args_list:
        assert call.kwargs.get("tools") is llm.KAIRO_TOOLS
        assert call.kwargs.get("tool_choice") == "auto"

    mock_vol.assert_called_once_with(level=30)
    mock_bat.assert_called_once_with()
    assert res.tool_events == [
        {"tool": "set_volume", "status": "success", "detail": "Volume set to 30%"},
        {"tool": "get_battery_status", "status": "success", "detail": "Battery is at 80% and charging."},
    ]
    assert "30 percent" in res.text and "80 percent" in res.text
    # Saved history must stay clean (only user + final assistant reply, no intermediate tool messages)
    assert persisted_chat == [
        {"role": "user", "content": "Set volume to 30% and check battery status"},
        {"role": "assistant", "content": res.text},
    ]

    # 2. MAX_TOOL_ROUNDS cap terminates cleanly with a final summary-only call (no tools)
    tc_cpu = _make_tool_call("call_cap_2", "get_cpu_status", {})
    msg_cap_1 = mock.MagicMock(content=None, tool_calls=[tc_vol])
    msg_cap_2 = mock.MagicMock(content=None, tool_calls=[tc_cpu])
    msg_cap_3 = mock.MagicMock(content=None, tool_calls=[tc_bat])
    msg_summary = mock.MagicMock(
        content="Volume is at 30 percent, CPU is at 20 percent, and battery is at 80 percent.",
        tool_calls=None,
    )
    mock_cpu = mock.MagicMock(return_value={"status": "success", "message": "CPU is at 20 percent."})
    mock_vol.reset_mock()
    mock_bat.reset_mock()

    with (
        mock.patch.dict(
            llm.TOOL_REGISTRY,
            {"set_volume": mock_vol, "get_cpu_status": mock_cpu, "get_battery_status": mock_bat},
        ),
        mock.patch.object(llm.memory_db, "add_chat_message"),
        mock.patch.object(
            llm.groq_brain.client.chat.completions,
            "create",
            side_effect=[
                mock.MagicMock(choices=[mock.MagicMock(message=msg_cap_1)]),
                mock.MagicMock(choices=[mock.MagicMock(message=msg_cap_2)]),
                mock.MagicMock(choices=[mock.MagicMock(message=msg_cap_3)]),
                mock.MagicMock(choices=[mock.MagicMock(message=msg_summary)]),
            ],
        ) as mock_create_cap,
    ):
        res_cap = llm.groq_brain.process_message("Set volume to 30%, check CPU and battery", history=[])

    assert mock_create_cap.call_count == 4
    for i in range(3):
        assert mock_create_cap.call_args_list[i].kwargs.get("tools") is llm.KAIRO_TOOLS
    assert "tools" not in mock_create_cap.call_args_list[3].kwargs
    assert len(res_cap.tool_events) == 3
    assert [e["tool"] for e in res_cap.tool_events] == [
        "set_volume",
        "get_cpu_status",
        "get_battery_status",
    ]
    assert res_cap.text == msg_summary.content

    # 3. MAX_TOOL_ROUNDS cap + final summary 400 error triggers honest post-tool fallback
    import httpx
    bad_req = llm.BadRequestError(
        "Tool choice is none, but model called a tool",
        response=httpx.Response(400, request=httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")),
        body={"error": {"code": "tool_use_failed"}},
    )
    mock_bat_fail = mock.MagicMock(return_value={"status": "error", "message": "Battery sensor unavailable"})
    with (
        mock.patch.dict(
            llm.TOOL_REGISTRY,
            {"set_volume": mock_vol, "get_cpu_status": mock_cpu, "get_battery_status": mock_bat_fail},
        ),
        mock.patch.object(llm.memory_db, "add_chat_message"),
        mock.patch.object(
            llm.groq_brain.client.chat.completions,
            "create",
            side_effect=[
                mock.MagicMock(choices=[mock.MagicMock(message=msg_cap_1)]),
                mock.MagicMock(choices=[mock.MagicMock(message=msg_cap_2)]),
                mock.MagicMock(choices=[mock.MagicMock(message=msg_cap_3)]),
                bad_req,
            ],
        ) as mock_create_err,
    ):
        res_err = llm.groq_brain.process_message("Set volume to 30%, check CPU and battery", history=[])

    assert mock_create_err.call_count == 4
    assert "2 of 3" in res_err.text
    assert "Battery sensor unavailable" in res_err.text

    print("  [OK] Sequential multi-round loop, MAX_TOOL_ROUNDS=3 cap, clean history, and honest fallback verified.")


if __name__ == "__main__":
    print("==================================================")
    print("  KAIRO Live Web Search Verification Suite")
    print("==================================================")
    try:
        test_search_web_happy_path_clamping_and_sanitization()
        test_search_web_error_resilience()
        test_llm_web_search_schema_prompt_and_isolation()
        test_router_anti_collision_hud_and_async_dispatch()
        test_post_tool_fallback_and_dynamic_date()
        test_sequential_multi_round_tool_loop()
        print("\n==================================================")
        print("  ALL 6 WEB SEARCH, LLM FALLBACK & MULTI-ROUND TESTS PASSED [OK]")
        print("==================================================")
    finally:
        main.tts_worker.shutdown()
