"""
Views for the Store app — CRUD operations with AJAX table support.
"""

import logging
from django.db.models import Q

from django.contrib import messages
from django.shortcuts import render
from django.urls import reverse_lazy
from django.views.generic import CreateView, DeleteView, UpdateView

from base.authorized import RequiredPermissionMixin, required_permission
from base.utils import render_paginated_response, table_sorting
from store.forms import StoreForm
from store.models import Store

logger = logging.getLogger(__name__)

STORES_PER_PAGE = 20

STORE_VALID_SORT_FIELDS = {
    "name",
    "code",
    "email",
    "phone",
    "is_active",
    "created_at",
}


@required_permission("store.view_store")
def store_list_view(request):
    """Render the main store list page (table loaded via AJAX)."""
    stores_count = Store.objects.count()
    context = {
        "title": "Stores",
        "stores_count": stores_count,
    }
    return render(request, "store/main.html", context)


@required_permission("store.view_store")
def store_fetch_view(request):
    """Return store table rows + pagination as JSON for AJAX calls."""
    search_query = request.GET.get("q", "").strip()

    q_filter = Q()
    if search_query:
        terms = search_query.split()
        for word in terms:
            q_filter &= (
                Q(name__icontains=word)
                | Q(code__icontains=word)
                | Q(email__icontains=word)
                | Q(phone__icontains=word)
                | Q(first_line__icontains=word)
                | Q(city__icontains=word)
            )

    valid_sorts = table_sorting(request, STORE_VALID_SORT_FIELDS, "name")
    qs = Store.objects.filter(q_filter).order_by(*valid_sorts)
    return render_paginated_response(
        request, qs, "store/fetch.html", per_page=STORES_PER_PAGE
    )


# ── Create ──────────────────────────────────────────────────────────────
class StoreCreateView(RequiredPermissionMixin, CreateView):
    """CBV to create a new store record."""

    model = Store
    form_class = StoreForm
    template_name = "store/form.html"
    success_url = reverse_lazy("store:list")
    required_permission = "store.add_store"

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        messages.success(self.request, "Store created successfully!")
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = "Create Store"
        context["store"] = None  # For breadcrumb compatibility
        return context

    def form_invalid(self, form):
        logger.error("Form invalid: %s", form.errors)
        messages.error(self.request, "Please correct the errors below.")
        return super().form_invalid(form)

    def get_success_url(self):
        return reverse_lazy("store:list")


# ── Update ──────────────────────────────────────────────────────────────
class StoreUpdateView(RequiredPermissionMixin, UpdateView):
    """CBV to update an existing store record."""

    model = Store
    form_class = StoreForm
    template_name = "store/form.html"
    success_url = reverse_lazy("store:list")
    required_permission = "store.change_store"

    def form_valid(self, form):
        messages.success(self.request, "Store updated successfully!")
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = "Edit Store"
        context["store"] = self.object
        return context

    def form_invalid(self, form):
        logger.error("Form invalid: %s", form.errors)
        messages.error(self.request, "Please correct the errors below.")
        return super().form_invalid(form)

    def get_success_url(self):
        return reverse_lazy("store:list")


# ── Delete ──────────────────────────────────────────────────────────────
class StoreDeleteView(RequiredPermissionMixin, DeleteView):
    """CBV to soft-delete a store after confirmation."""

    model = Store
    template_name = "store/delete.html"
    success_url = reverse_lazy("store:list")
    required_permission = "store.delete_store"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = f"Delete {self.object.name}"
        return context

    def form_valid(self, form):
        messages.success(
            self.request, f"Store '{self.object.name}' deleted successfully!"
        )
        return super().form_valid(form)

    def get_success_url(self):
        return reverse_lazy("store:list")
