from rest_framework.pagination import PageNumberPagination


class StandardPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100

    def paginate_queryset(self, queryset, request, view=None):
        # Make ties deterministic for querysets with explicit or default ordering.
        if hasattr(queryset, "ordered"):
            ordering = queryset.query.order_by or queryset.model._meta.ordering or ()
            queryset = queryset.order_by(*ordering, "pk")
        return super().paginate_queryset(queryset, request, view)
