"""APScheduler jobs: weekly Monday 8am, monthly 1st 8am."""
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger


def start_scheduler(weekly_job, monthly_job) -> BackgroundScheduler:
    sched = BackgroundScheduler(timezone="America/New_York")
    sched.add_job(
        weekly_job,
        CronTrigger(day_of_week="mon", hour=8, minute=0),
        id="weekly_recap",
        replace_existing=True,
    )
    sched.add_job(
        monthly_job,
        CronTrigger(day=1, hour=8, minute=0),
        id="monthly_recap",
        replace_existing=True,
    )
    sched.start()
    return sched
