from typing import Callable
import streamlit as st


def pluralize(count: int, singular: str, plural: str | None = None) -> str:
    word = singular if count == 1 else (plural or f"{singular}s")
    return f"{count:,} {word}"


def get_visibility(pl: dict) -> tuple[str, str]:
    if pl.get("is_liked"):
        return "🔒", "Private"
    if pl.get("collaborative"):
        return "🤝", "Collaborative"
    if pl.get("public"):
        return "🌐", "Public"
    return "🔒", "Private"


def format_visibility(pl: dict) -> str:
    emoji, label = get_visibility(pl)
    return f"{emoji} {label}"


def render_page_header(
    title: str,
    *,
    caption: str | None = None,
    refresh_help: str | None = None,
    refresh_key: str | None = None,
) -> bool:
    """Render a standard page title with a right-aligned Refresh button."""
    col_title, col_refresh = st.columns([4, 1], vertical_alignment="center")
    with col_title:
        st.title(title)
        if caption:
            st.caption(caption)
    with col_refresh:
        return st.button("↻ Refresh", width="stretch", help=refresh_help, key=refresh_key)


def render_confirmation_card(
    *,
    state_key: str,
    warning_text: str,
    confirm_label: str,
    key_prefix: str,
    details_fn: Callable[[], None] | None = None,
) -> bool:
    """Render a standardized bordered confirmation card (Cancel left, Primary right).

    Returns True when the user clicks the confirm button.
    """
    with st.container(border=True):
        st.warning(warning_text)
        if details_fn is not None:
            details_fn()
        c_cancel, c_confirm = st.columns(2)
        if c_cancel.button("Cancel", width="stretch", key=f"{key_prefix}_cancel_btn"):
            st.session_state[state_key] = False
            st.rerun()
        return c_confirm.button(
            confirm_label,
            type="primary",
            width="stretch",
            key=f"{key_prefix}_confirm_btn",
        )
