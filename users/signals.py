from django.db.models.signals import post_save
from django.dispatch import receiver

from users.models import Profile, User


@receiver(post_save, sender=User)
def create_user_profile(
    sender,
    instance,
    created,
    raw,
    using,
    **kwargs,
):
    if created and not raw:
        Profile.objects.using(using).get_or_create(
            user=instance,
        )


@receiver(post_save, sender=Profile)
def sync_user_full_name(
    sender,
    instance,
    raw,
    using,
    update_fields,
    **kwargs,
):
    if raw:
        return

    if update_fields is not None and not {
        "first_name",
        "last_name",
    }.intersection(update_fields):
        return

    if not instance.first_name or not instance.last_name:
        return

    full_name = f"{instance.first_name} {instance.last_name}"

    user = instance.user

    if user.full_name != full_name:
        User.objects.using(using).filter(
            pk=instance.user_id
        ).update(full_name=full_name)

        user.full_name = full_name
