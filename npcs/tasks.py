"""Huey tasks for NPC LLM calls. Run by `python manage.py run_huey` in production
(or inline, synchronously, in local dev - see HUEY['immediate'] in settings.py).

Signals (signals.py) enqueue these by id rather than passing model instances
directly, since the task may run in a separate worker process with its own
DB connection, and the queue message has to survive a process restart.
"""
from huey.contrib.djhuey import db_task

from . import services

import logging

logger = logging.getLogger(__name__)


@db_task()
def reply_to_debate_task(debate_post_id):
    from voting.models import BillDebatePost

    try:
        debate_post = BillDebatePost.objects.get(pk=debate_post_id)
    except BillDebatePost.DoesNotExist:
        logger.warning('reply_to_debate_task: BillDebatePost %s no longer exists', debate_post_id)
        return
    services.maybe_reply_to_debate(debate_post)


@db_task()
def comment_on_press_release_task(press_release_id):
    from press.models import PressRelease

    try:
        press_release = PressRelease.objects.get(pk=press_release_id)
    except PressRelease.DoesNotExist:
        logger.warning('comment_on_press_release_task: PressRelease %s no longer exists', press_release_id)
        return
    services.maybe_comment_on_press_release(press_release)
