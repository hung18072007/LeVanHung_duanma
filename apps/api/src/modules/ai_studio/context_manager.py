from modules.ai_studio.models import AIMessage, AIThread


def build_rolling_context_window(
    messages: list[AIMessage],
    *,
    max_messages: int = 10,
    max_chars_budget: int = 8000,
) -> list[tuple[str, str]]:
    """
    Cắt cửa sổ hội thoại gần nhất theo giới hạn token budget (~4 chars/token),
    luôn ưu tiên giữ các tin nhắn mới nhất người dùng vừa cung cấp.
    """
    selected: list[tuple[str, str]] = []
    used_chars = 0
    for msg in reversed(messages[-max_messages:]):
        txt = msg.content.strip()
        if not txt:
            continue
        if used_chars + len(txt) > max_chars_budget and selected:
            break
        selected.append((msg.role, txt))
        used_chars += len(txt)
    selected.reverse()
    return selected


def update_thread_summary_if_needed(thread: AIThread, messages: list[AIMessage]) -> str | None:
    """Tạo tóm tắt gọn cho hội thoại dài (> 8 tin nhắn) để giữ ngữ cảnh khi trượt cửa sổ."""
    if len(messages) < 8:
        return thread.summary_text
    older = messages[:-6]
    user_topics = [
        m.content.strip()[:100] for m in older if m.role == "USER" and m.content.strip()
    ][-4:]
    if not user_topics:
        return thread.summary_text
    summary = "Chủ đề đã trao đổi trước đó: " + " | ".join(user_topics)
    thread.summary_text = summary[:600]
    return thread.summary_text
