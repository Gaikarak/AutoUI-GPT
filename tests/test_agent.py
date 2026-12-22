import json

import action_executor as ax
import instruction_parser as ip
import llm_subquery as sq
import pytest

# ---------------------------------------------------------------- instruction parsing


def test_fallback_youtube_flow_extracts_query_and_presses_enter():
    steps = ip.parse_instruction_fallback("open youtube and search for lo-fi beats and play it")
    assert steps[0] == {"action": "navigate", "target": "youtube.com"}
    assert {"action": "type", "text": "lo-fi beats"} in steps
    assert steps[-1] == {"action": "press", "target": "enter"}


def test_fallback_create_folder_uses_requested_name():
    steps = ip.parse_instruction_fallback("create folder on desktop and name it Reports")
    assert {"action": "hotkey", "keys": "ctrl+shift+n"} in steps
    assert {"action": "type", "text": "reports"} in steps


@pytest.mark.parametrize(
    "text,expected",
    [
        ("open Notepad", {"action": "open", "target": "Notepad"}),
        ("click Submit", {"action": "click", "target": "Submit"}),
        ("type hello world", {"action": "type", "text": "hello world"}),
        ("press Enter", {"action": "press", "target": "Enter"}),
        ("dance", {"action": "unknown", "target": "dance"}),
    ],
)
def test_fallback_generic_commands(text, expected):
    assert ip.parse_instruction_fallback(text) == [expected]


def test_extract_json_handles_arrays_fences_prose_and_garbage():
    arr = '[{"action":"open","target":"chrome"},{"action":"wait"}]'
    assert len(ip.extract_json_from_response(arr)) == 2
    assert ip.extract_json_from_response(json.dumps({"action": "wait"})) == [{"action": "wait"}]
    fenced = 'Sure!\n```json\n[{"action":"open","target":"chrome"}, {"action":"wait"}\n```'
    assert [s["action"] for s in ip.extract_json_from_response(fenced)] == ["open", "wait"]
    assert ip.extract_json_from_response("no json here") is None


def test_unknown_actions_from_the_llm_are_dropped():
    steps = ip._valid_steps([{"action": "open", "target": "x"}, {"action": "format_disk"}, "junk", 3])
    assert steps == [{"action": "open", "target": "x"}]


def test_no_api_key_means_no_network_call(monkeypatch):
    monkeypatch.setattr(ip, "GROQ_API_KEY", "")
    monkeypatch.setattr(ip.requests, "post", lambda *a, **k: pytest.fail("network call without a key"))
    assert ip.parse_instruction_with_llm("open notepad") == [{"action": "open", "target": "notepad"}]


class Resp:
    def __init__(self, status, content=""):
        self.status_code = status
        self._c = content

    def json(self):
        return {"choices": [{"message": {"content": self._c}}]}


def test_llm_path_uses_validated_steps_and_falls_back_on_error(monkeypatch):
    monkeypatch.setattr(ip, "GROQ_API_KEY", "k")
    monkeypatch.setattr(ip, "GROQ_BASE_URL", "http://x")
    good = '[{"action":"open","target":"paint"},{"action":"rm_rf"}]'
    monkeypatch.setattr(ip.requests, "post", lambda *a, **k: Resp(200, good))
    assert ip.parse_instruction_with_llm("open paint") == [{"action": "open", "target": "paint"}]
    monkeypatch.setattr(ip.requests, "post", lambda *a, **k: Resp(500))
    assert ip.parse_instruction_with_llm("open paint")[0]["action"] == "open"  # rule-based fallback

    def boom(*a, **k):
        raise TimeoutError("slow")

    monkeypatch.setattr(ip.requests, "post", boom)
    assert ip.parse_instruction_with_llm("click ok") == [{"action": "click", "target": "ok"}]


# ---------------------------------------------------------------- element matching and actions

ELEMENTS = [
    {"text": "Research tips", "bbox": [0, 0, 10, 10]},
    {"text": "Search results for cats", "bbox": [0, 20, 10, 30]},
    {"text": "Search", "bbox": [0, 40, 10, 50]},
]


def test_exact_match_beats_earlier_fuzzy_and_substring_matches():
    assert ax.find_element_bbox(ELEMENTS, "search") == [0, 40, 10, 50]


def test_shorter_substring_match_preferred_and_misses_return_none():
    els = [ELEMENTS[1], {"text": "Search box", "bbox": [1, 1, 2, 2]}]
    assert ax.find_element_bbox(els, "search") == [1, 1, 2, 2]
    assert ax.find_element_bbox(ELEMENTS, "zebra crossing") is None
    assert ax.find_element_bbox([], "x") is None and ax.find_element_bbox(ELEMENTS, "") is None


def test_bbox_center_handles_pixels_normalised_and_dict_forms():
    assert ax._center_of_bbox([100, 100, 200, 300]) == (150, 200)
    assert ax._center_of_bbox([0.0, 0.0, 0.5, 1.0]) == (250, 250)  # 1000x500 screen
    assert ax._center_of_bbox({"left": 10, "top": 10, "right": 30, "bottom": 50}) == (20, 30)
    assert ax._center_of_bbox("nonsense") is None


def test_click_moves_to_the_element_centre(fake_gui):
    assert ax.execute_action({"action": "click", "target": "Search"}, ELEMENTS) is True
    assert ("click", (5, 45), {}) in fake_gui.calls
    assert ax.execute_action({"action": "click", "target": "Missing"}, ELEMENTS) is False
    assert ax.execute_action({"action": "click", "target": "Search"}, None) is False


def test_press_action_is_executed(fake_gui):
    """The parser and the LLM prompt both emit press; it used to fall through and fail forever."""
    assert ax.execute_action({"action": "press", "target": "Enter"}) is True
    assert ("press", ("enter",), {}) in fake_gui.calls
    assert ax.execute_action({"action": "press"}) is False


def test_hotkey_type_scroll_and_unknown(fake_gui):
    assert ax.execute_action({"action": "hotkey", "keys": "ctrl+shift+n"})
    assert ("hotkey", ("ctrl", "shift", "n"), {}) in fake_gui.calls
    assert ax.execute_action({"action": "type", "target": "address bar", "text": "x.com"})
    assert ("hotkey", ("ctrl", "l"), {}) in fake_gui.calls
    assert ax.execute_action({"action": "scroll", "target": "down"})
    assert ("scroll", (-300,), {}) in fake_gui.calls
    assert ax.execute_action({"action": "teleport"}) is False


# ---------------------------------------------------------------- bounded retries


def test_failing_subquery_gives_up_instead_of_looping_forever(monkeypatch, tmp_path):
    attempts = []
    monkeypatch.setattr(sq, "capture_screen", lambda p: p)
    monkeypatch.setattr(sq, "get_ui_elements", lambda p: [])
    monkeypatch.setattr(sq, "parse_instruction_with_llm", lambda q: [{"action": "click", "target": "x"}])
    monkeypatch.setattr(sq, "execute_action", lambda a, e: attempts.append(a) or False)
    monkeypatch.setattr(sq.time, "sleep", lambda s: None)
    assert sq.execute_subquery("click x", str(tmp_path), 1, max_attempts=3) is False
    assert len(attempts) == 3


def test_succeeding_subquery_returns_true(monkeypatch, tmp_path):
    monkeypatch.setattr(sq, "capture_screen", lambda p: p)
    monkeypatch.setattr(sq, "get_ui_elements", lambda p: [])
    monkeypatch.setattr(sq, "parse_instruction_with_llm", lambda q: [{"action": "wait"}])
    monkeypatch.setattr(sq, "execute_action", lambda a, e: True)
    assert sq.execute_subquery("wait", str(tmp_path), 1) is True
