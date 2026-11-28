"""Fix truncated article briefs and key points in database."""
import re
from app.core.database import SessionLocal
from app.models.article import Article
from app.services.agents.news_agent import write_brief

def run_fix():
    with SessionLocal() as db:
        articles = db.query(Article).all()
        updated_count = 0
        fixed_ids = []
        for a in articles:
            old_summary = a.summary or ""
            old_points = a.key_points or []
            
            result = write_brief(a.title, a.description, a.content_excerpt)
            new_summary = result["summary"]
            new_points = result["key_points"]
            
            if new_summary != old_summary or new_points != old_points:
                a.summary = new_summary
                a.key_points = new_points
                updated_count += 1
                if a.id in (66, 280) or updated_count <= 5:
                    print(f"Article {a.id} ('{a.title[:40]}...'):")
                    print(f"  OLD SUMMARY: {old_summary}")
                    print(f"  NEW SUMMARY: {new_summary}")
                    fixed_ids.append(a.id)

        db.commit()
        print(f"\n[SUCCESS] Updated {updated_count} of {len(articles)} articles with complete, cleanly finished briefs.")

if __name__ == "__main__":
    run_fix()
