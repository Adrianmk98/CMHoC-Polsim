from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from . import tasks


def _is_npc_user(user):
    profile = getattr(user, 'profile', None)
    return profile is not None and hasattr(profile, 'npc_profile')


@receiver(post_save, sender='voting.BillDebatePost')
def on_bill_debate_post_created(sender, instance, created, **kwargs):
    if not created or _is_npc_user(instance.author):
        return
    transaction.on_commit(lambda: tasks.reply_to_debate_task(instance.pk))


@receiver(post_save, sender='press.PressRelease')
def on_press_release_created(sender, instance, created, **kwargs):
    if not created or _is_npc_user(instance.author):
        return
    transaction.on_commit(lambda: tasks.comment_on_press_release_task(instance.pk))


@receiver(post_save, sender='press.PressComment')
def on_press_comment_created(sender, instance, created, **kwargs):
    if not created or _is_npc_user(instance.author):
        return
    transaction.on_commit(lambda: tasks.comment_on_press_release_task(instance.press_release_id))
