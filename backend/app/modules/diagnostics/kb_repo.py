"""Read-only access to approved knowledge articles."""

from app.db.base_repository import BaseRepository
from app.modules.diagnostics.article_catalog import APPROVED_ARTICLE_IDS


class KnowledgeRepository(BaseRepository):
    def get(self, article_id: str) -> dict | None:
        if article_id not in APPROVED_ARTICLE_IDS:
            return None
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT id, slug, title, category, symptoms_summary, diagnostic_guidance, safe_solutions_summary, updated_at FROM knowledge_articles WHERE id = ?",
                (article_id,),
            ).fetchone()
        return dict(row) if row else None
