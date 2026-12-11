from rest_framework.pagination import PageNumberPagination


class StandardPagination(PageNumberPagination):
    """Long lists come back in pages of 25 to 50 rows, never all at once."""

    page_size = 25
    page_size_query_param = "page_size"
    max_page_size = 50
