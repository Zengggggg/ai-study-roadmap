import json
import re
import unicodedata

from app.graph.state import AgentState

FORM_ROUTES = {"create_ticket": "ticket", "create_booking": "booking"}


def normalize(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text.casefold()).replace("đ", "d")
    unaccented = "".join(char for char in folded if not unicodedata.combining(char))
    return " ".join(re.findall(r"[a-z0-9]+", unaccented))


def classify(state: AgentState) -> AgentState:
    content = state["content"]
    if content.startswith("{"):
        try:
            submission = json.loads(content)
        except json.JSONDecodeError:
            submission = None
        if isinstance(submission, dict):
            action = submission.get("action")
            if isinstance(action, str) and action in FORM_ROUTES:
                return {**state, "route": FORM_ROUTES[action], "form": submission}

    text = f" {normalize(content)} "
    if any(phrase in text for phrase in (" chinh sach ", " bao ve du lieu ", " quy dinh ")):
        route = "faq"
    elif any(phrase in text for phrase in (" ticket ", " phieu ho tro ", " bao cao su co ")):
        route = "ticket"
    elif any(phrase in text for phrase in (" booking ", " dat lich ", " dat phong ", " cuoc hen ")):
        route = "booking"
    elif any(
        phrase in text
        for phrase in (
            " vpn ",
            " wi fi ",
            " wifi ",
            " laptop ",
            " may tinh ",
            " mat khau ",
            " it advisor ",
            " tu van it ",
            " kien truc ",
            " khong ket noi ",
        )
    ):
        route = "it_advisor"
    elif any(phrase in text for phrase in (" su co ", " ho tro ky thuat ")):
        route = "ticket"
    elif any(phrase in text for phrase in (" xin chao ", " ban co the giup ", " can giup do ")):
        route = "primary"
    else:
        route = "faq"
    return {**state, "route": route}


def route_name(state: AgentState) -> str:
    return state["route"]
