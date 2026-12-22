from rest_framework.permissions import BasePermission


class IsDreamOwner(BasePermission):
    message = "Ви не є власником цієї мрії."

    def has_object_permission(self, request, view, obj):
        return obj.user_id == request.user.id


class HasCompletedProfile(BasePermission):
    message = (
        "Для створення або публікації мрії "
        "необхідно заповнити профіль."
    )

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False

        profile = getattr(request.user, "profile", None)

        return bool(profile and profile.can_submit_wish)
