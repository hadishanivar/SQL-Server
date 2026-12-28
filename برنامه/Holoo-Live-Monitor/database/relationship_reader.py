"""خوانندهٔ ارتباط جداول — نقشهٔ ارتباطات (relationships.md).

از فهرست کلیدهای خارجی، گراف ارتباطات می‌سازد:
- والد/فرزند هر جدول
- فاصلهٔ ارتباطی دو جدول (BFS)
- جدول‌های تنها (بی‌ارتباط) و چرخه‌ها

تمام توابع خالص (pure) هستند و بدون اتصال به دیتابیس با دادهٔ نمونه قابل تست‌اند.
"""
from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Any, Iterable


@dataclass
class RelationshipMap:
    """گراف جهت‌دار ارتباط جداول: فرزند --FK--> والد."""

    parents: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    children: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    edges: list[dict[str, str]] = field(default_factory=list)
    all_tables: set[str] = field(default_factory=set)

    def add_edge(self, child: str, parent: str, name: str = "") -> None:
        self.all_tables.update((child, parent))
        self.parents[child].add(parent)
        self.children[parent].add(child)
        self.edges.append({"child": child, "parent": parent, "name": name})

    def distance(self, a: str, b: str) -> int | None:
        """کوتاه‌ترین فاصلهٔ ارتباطی (تعداد پرش FK)؛ بدون راه → None."""
        if a == b:
            return 0
        visited = {a}
        queue: deque[tuple[str, int]] = deque([(a, 0)])
        while queue:
            node, depth = queue.popleft()
            for neighbor in self.parents.get(node, set()) | self.children.get(node, set()):
                if neighbor == b:
                    return depth + 1
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append((neighbor, depth + 1))
        return None

    def related_tables(self, table: str, max_distance: int = 2) -> set[str]:
        """همهٔ جدول‌هایی که حداکثر با `max_distance` پرش به table وصل‌اند."""
        result: set[str] = set()
        frontier = {table}
        visited = {table}
        for _ in range(max_distance):
            nxt: set[str] = set()
            for node in frontier:
                for neighbor in self.parents.get(node, set()) | self.children.get(node, set()):
                    if neighbor not in visited:
                        visited.add(neighbor)
                        nxt.add(neighbor)
                        result.add(neighbor)
            frontier = nxt
        return result

    def orphans(self) -> set[str]:
        """جدول‌هایی که نه والد دارند نه فرزند."""
        return {
            t for t in self.all_tables
            if not self.parents.get(t) and not self.children.get(t)
        }

    def cycles(self) -> list[list[str]]:
        """یافتن چرخه‌ها با DFS (برای هشدار در مستندات)."""
        found: list[list[str]] = []
        path: list[str] = []
        on_path: set[str] = set()

        def dfs(node: str) -> None:
            path.append(node)
            on_path.add(node)
            for parent in self.parents.get(node, set()):
                if parent in on_path:
                    start = path.index(parent)
                    found.append(path[start:] + [parent])
                elif parent not in path:
                    dfs(parent)
            path.pop()
            on_path.discard(node)

        for table in sorted(self.all_tables):
            if table not in path:
                dfs(table)
        return found

    def to_rows(self) -> list[dict[str, Any]]:
        """سطرهای جدولی برای markdown_generator."""
        return sorted(self.edges, key=lambda e: (e["child"], e["parent"], e.get("name", "")))


def build_relationship_map(fk_rows: Iterable[dict[str, Any]], tables: Iterable[str] | None = None) -> RelationshipMap:
    """ساخت نقشه از خروجی پرس‌وجوی foreign_keys بازرسی."""
    rel = RelationshipMap()
    if tables:
        rel.all_tables.update(tables)
    for row in fk_rows:
        child, parent = row.get("SourceTable"), row.get("TargetTable")
        if child and parent:
            rel.add_edge(child, parent, row.get("ForeignKeyName", "") or "")
    return rel
