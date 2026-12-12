"""Global shared message board with zero private channels (eliminating idea basins)."""

from __future__ import annotations

from typing import Callable

from .models import Post


class SharedBoard:
    """Single global append/edit board. Private DMs are intentionally absent."""

    def __init__(self) -> None:
        self._posts: dict[str, Post] = {}
        self._order: list[str] = []
        self._listeners: list[Callable[[Post], None]] = []

    def subscribe(self, callback: Callable[[Post], None]) -> None:
        """Attach a router hook invoked whenever a post is created or edited."""
        self._listeners.append(callback)

    def publish(self, post: Post) -> Post:
        self._posts[post.post_id] = post
        self._order.append(post.post_id)
        for listener in self._listeners:
            listener(post)
        return post

    def edit(self, post_id: str, *, summary: str | None = None, body: str | None = None) -> Post:
        post = self._posts[post_id]
        if summary is not None:
            post.summary = summary
        if body is not None:
            post.body = body
        post.version += 1
        for listener in self._listeners:
            listener(post)
        return post

    def list_posts(self, *, since_step: int = 0) -> list[Post]:
        return [self._posts[pid] for pid in self._order if self._posts[pid].step >= since_step]

    def __len__(self) -> int:
        return len(self._order)
