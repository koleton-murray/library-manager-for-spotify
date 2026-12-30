from contextlib import contextmanager
from typing import Callable, TypeVar
import streamlit as st

T = TypeVar("T")
_TOAST_KEY = "_queued_toasts"


def queue_toast(message: str, *, icon: str | None = None) -> None:
    """Queue a toast notification to display after the next st.rerun()."""
    toasts = st.session_state.setdefault(_TOAST_KEY, [])
    toasts.append((message, icon))


def flush_toasts() -> None:
    """Display and clear any queued toast notifications."""
    for message, icon in st.session_state.pop(_TOAST_KEY, []):
        st.toast(message, icon=icon)


@contextmanager
def loading_task(
    label: str,
    *,
    done_label: str | None = None,
    expanded: bool = False,
    collapse_on_done: bool = True,
):
    """Consistent status container for multi-step fetches and actions."""
    with st.status(label, expanded=expanded) as status:
        try:
            yield status
        except Exception as exc:
            status.update(label=f"Failed: {exc}", state="error", expanded=True)
            raise
        else:
            status.update(
                label=done_label or "Done!",
                state="complete",
                expanded=not collapse_on_done,
            )


def run_in_batches(
    items: list[T],
    batch_size: int,
    action: Callable[[list[T]], None],
    *,
    label: str = "Processing",
) -> None:
    """Run a chunked Spotify API action with a live progress bar."""
    total = len(items)
    if total == 0:
        return

    bar = st.progress(0.0, text=f"{label} (0 / {total})...")
    try:
        processed = 0
        for i in range(0, total, batch_size):
            batch = items[i : i + batch_size]
            action(batch)
            processed += len(batch)
            bar.progress(
                min(processed / total, 1.0),
                text=f"{label} ({processed} / {total})...",
            )
    finally:
        bar.empty()
