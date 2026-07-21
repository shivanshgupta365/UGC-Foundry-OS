import logging
import signal
import time
from datetime import datetime, timezone

from sqlalchemy import func, select

from .database import SessionLocal
from .models import AutomationRule, AutomationRun, ContentIdea

logger = logging.getLogger("ugc_foundry.scheduler")
running = True


def evaluate_rules() -> int:
    """Poll persisted rules and record recommendations without ever publishing."""
    completed = 0
    with SessionLocal() as db:
        rules = db.scalars(select(AutomationRule).where(AutomationRule.enabled.is_(True))).all()
        approved_ideas = db.scalar(select(func.count()).select_from(ContentIdea).where(ContentIdea.status == "APPROVED")) or 0
        for rule in rules:
            should_run = False
            reasoning = "Condition not met"
            if rule.trigger_type == "BACKLOG_BELOW":
                threshold = int(rule.conditions.get("approved_ideas_below", 10))
                should_run = approved_ideas < threshold
                reasoning = f"Approved idea backlog is {approved_ideas}; threshold is {threshold}."
            if not should_run:
                continue
            run = AutomationRun(
                rule_id=rule.id,
                status="RECOMMENDED",
                reasoning=reasoning,
                result={"actions_recommended": rule.actions, "published": False, "operator_approval_required": True},
            )
            rule.last_run_at = datetime.now(timezone.utc)
            db.add(run)
            completed += 1
        db.commit()
    return completed


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    signal.signal(signal.SIGINT, lambda *_: globals().__setitem__("running", False))
    signal.signal(signal.SIGTERM, lambda *_: globals().__setitem__("running", False))
    logger.info("Scheduler started; publishing remains disabled")
    while running:
        try:
            logger.info("Automation rules evaluated; runs=%s", evaluate_rules())
        except Exception:
            logger.exception("Automation polling failed")
        time.sleep(60)


if __name__ == "__main__":
    main()
