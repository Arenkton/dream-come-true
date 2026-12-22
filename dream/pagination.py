from rest_framework.pagination import PageNumberPagination


class DreamPagination(PageNumberPagination):
    page_size = 12
    page_size_query_param = "quantity"
    max_page_size = 100
