from rest_framework.exceptions import APIException


class NovaPostUnavailable(APIException):
    status_code = 503
    default_detail = "Nova Post service is temporarily unavailable."
    default_code = "nova_post_unavailable"
