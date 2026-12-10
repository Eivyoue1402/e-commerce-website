import json
import logging

from django.contrib import messages
from django.contrib.auth import authenticate, login
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import exceptions, reverse, reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from django.views.generic import FormView, View, TemplateView
from django.views.generic.detail import DetailView
from django.views.generic.list import ListView
from django.views.generic.edit import CreateView, UpdateView, DeleteView

from . import forms, models
from .forms import ContactForm, UserCreationForm

logger = logging.getLogger(__name__)


def contact(request):
    success = False
    if request.method == "POST":
        form = ContactForm(request.POST)
        if form.is_valid():
            form.send_mail()
            success = True
            form = ContactForm()
    else:
        form = ContactForm()
    return render(request, "Contact.html", {"form": form, "success": success})


class ProductListView(ListView):
    template_name = "main/product_list.html"
    paginate_by = 4

    def get_queryset(self):
        tag = self.kwargs.get("tag", "all")
        self.tag = None
        if tag != "all":
            self.tag = get_object_or_404(models.ProductTag, slug=tag)
        if self.tag:
            products = models.Product.objects.active().filter(tags=self.tag)
        else:
            products = models.Product.objects.active()
        return products.prefetch_related("productimage_set").order_by("name")


class ProductDetailView(DetailView):
    model = models.Product
    template_name = "main/product_detail.html"
    context_object_name = "product"
    slug_field = "slug"
    slug_url_kwarg = "slug"

    def get_queryset(self):
        return models.Product.objects.active().prefetch_related("productimage_set")


class SignupView(FormView):
    template_name = "signup.html"
    form_class = UserCreationForm

    def get_success_url(self):
        next_url = self.request.POST.get("next", "/")
        if url_has_allowed_host_and_scheme(
            next_url,
            allowed_hosts={self.request.get_host()},
            require_https=self.request.is_secure(),
        ):
            return next_url
        return "/"

    def form_valid(self, form):
        user = form.save()
        authenticated_user = authenticate(
            self.request,
            email=form.cleaned_data["email"],
            password=form.cleaned_data["password1"],
        )
        if authenticated_user is None:
            raise RuntimeError("Newly created user could not be authenticated.")
        login(self.request, authenticated_user)
        form.send_mail()
        messages.info(self.request, "You signed up successfully.")
        logger.info("New signup for email=%s through SignupView", user.email)
        return HttpResponseRedirect(self.get_success_url())

    def form_invalid(self, form):
        for field_name, errors in form.errors.items():
            label = form.fields[field_name].label if field_name in form.fields else ""
            for error in errors:
                messages.error(self.request, f"{label}: {error}" if label else error)
        return HttpResponseRedirect(self.get_success_url())
class AddressListView(LoginRequiredMixin, ListView):
    model = models.Address
    template_name = "address_list.html"

    def get_queryset(self):
        return self.model.objects.filter(user=self.request.user)


class AddressCreateView(LoginRequiredMixin, CreateView):
    model = models.Address
    template_name = "address_form.html"
    form_class = forms.AddressForm

    def get_success_url(self):
        next_url = self.request.GET.get("next") or self.request.POST.get("next")
        if next_url and url_has_allowed_host_and_scheme(
            next_url,
            allowed_hosts={self.request.get_host()},
            require_https=self.request.is_secure(),
        ):
            return next_url
        return reverse_lazy("address_list")

    def form_valid(self, form):
        obj = form.save(commit=False)
        obj.user = self.request.user
        obj.save()
        messages.success(self.request, "Address saved successfully.")
        return super().form_valid(form)


class AddressUpdateView(LoginRequiredMixin, UpdateView):
    model = models.Address
    template_name = "address_form.html"
    form_class = forms.AddressForm
    success_url = reverse_lazy("address_list")

    def get_queryset(self):
        return self.model.objects.filter(user=self.request.user)


class AddressDeleteView(LoginRequiredMixin, DeleteView):
    model = models.Address
    template_name = "address_confirm_delete.html"
    success_url = reverse_lazy("address_list")

    def get_queryset(self):
        return self.model.objects.filter(user=self.request.user)


def add_to_basket(request):
    product_id = request.POST.get("product_id") or request.GET.get("product_id")
    quantity = 1

    if not product_id and request.body:
        try:
            body_data = json.loads(request.body)
            product_id = body_data.get("product_id")
            quantity = int(body_data.get("quantity", 1))
        except Exception:
            quantity = 1
    else:
        try:
            quantity = int(request.POST.get("quantity") or request.GET.get("quantity") or 1)
        except (ValueError, TypeError):
            quantity = 1

    if quantity < 1:
        quantity = 1

    product = get_object_or_404(
        models.Product.objects.active().filter(in_stock=True),
        pk=product_id,
    )
    basket = request.basket

    if not basket:
        user = request.user if request.user.is_authenticated else None
        basket = models.Basket.objects.create(user=user)
        request.session["basket_id"] = basket.id
        request.basket = basket

    basketline, created = models.BasketLine.objects.get_or_create(
        basket=basket, product=product
    )
    if created:
        basketline.quantity = quantity
    else:
        basketline.quantity += quantity
    basketline.save()

    is_ajax = (
        request.headers.get("x-requested-with") == "XMLHttpRequest"
        or "application/json" in request.headers.get("accept", "")
        or request.content_type == "application/json"
    )

    if is_ajax:
        return JsonResponse({
            "status": "success",
            "message": f"Added {product.name} to cart.",
            "product_name": product.name,
            "product_id": product.id,
            "quantity": basketline.quantity,
            "basket_count": basket.count(),
            "total_price": f"{basket.total_price:.2f}",
        })

    messages.success(request, f"Added {product.name} to your cart.")
    next_url = request.POST.get("next") or request.META.get("HTTP_REFERER")
    if next_url and url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return HttpResponseRedirect(next_url)

    return HttpResponseRedirect(reverse("basket"))


@require_POST
def update_basket_line(request):
    basket = request.basket
    if not basket:
        return JsonResponse({"status": "error", "message": "No active cart found"}, status=400)

    data = request.POST
    if not data and request.body:
        try:
            data = json.loads(request.body)
        except Exception:
            data = {}

    line_id = data.get("line_id")
    product_id = data.get("product_id")
    action = data.get("action")  # 'plus', 'minus', 'delete'
    quantity = data.get("quantity")

    basketline = None
    if line_id:
        basketline = models.BasketLine.objects.filter(basket=basket, pk=line_id).first()
    elif product_id:
        basketline = models.BasketLine.objects.filter(basket=basket, product_id=product_id).first()

    if not basketline:
        return JsonResponse({"status": "error", "message": "Item not found in cart"}, status=404)

    deleted = False
    if action == "delete":
        basketline.delete()
        deleted = True
    elif action == "plus":
        basketline.quantity += 1
        basketline.save()
    elif action == "minus":
        if basketline.quantity > 1:
            basketline.quantity -= 1
            basketline.save()
        else:
            basketline.delete()
            deleted = True
    elif quantity is not None:
        try:
            q = int(quantity)
            if q <= 0:
                basketline.delete()
                deleted = True
            else:
                basketline.quantity = q
                basketline.save()
        except ValueError:
            return JsonResponse({"status": "error", "message": "Invalid quantity"}, status=400)
    else:
        return JsonResponse({"status": "error", "message": "No valid action or quantity"}, status=400)

    return JsonResponse({
        "status": "success",
        "basket_count": basket.count(),
        "total_price": f"{basket.total_price:.2f}",
        "line_id": line_id or (basketline.id if not deleted else None),
        "line_quantity": basketline.quantity if not deleted else 0,
        "line_total": f"{basketline.line_total:.2f}" if not deleted else "0.00",
        "is_deleted": deleted,
        "is_empty": basket.is_empty(),
    })


def manage_basket(request):
    basket = request.basket
    if not basket:
        return render(request, "main/basket.html", {"formset": None})

    if request.method == "POST":
        formset = forms.BasketLineFormSet(request.POST, instance=basket)
        if formset.is_valid():
            formset.save()
            messages.success(request, "Cart updated successfully.")
            return redirect("basket")
    else:
        formset = forms.BasketLineFormSet(instance=basket)

    if basket.is_empty():
        formset = None
    return render(request, "main/basket.html", {"formset": formset})


class AddressSelectionView(LoginRequiredMixin, FormView):
    template_name = "address_select.html"
    form_class = forms.AddressSelectionForm
    success_url = reverse_lazy("checkout_done")

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def form_valid(self, form):
        basket = self.request.basket
        if not basket or basket.is_empty() or basket.status != models.Basket.OPEN:
            form.add_error(None, "Your basket is empty or has already been submitted.")
            return self.form_invalid(form)

        order = basket.create_order(
            form.cleaned_data["billing_address"],
            form.cleaned_data["shipping_address"],
        )
        self.request.session.pop("basket_id", None)
        self.request.session["last_order_id"] = order.id
        messages.success(self.request, f"Order #{order.id} placed successfully!")
        return super().form_valid(form)


class OrderDoneView(LoginRequiredMixin, TemplateView):
    template_name = "order_done.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        order_id = self.request.session.pop("last_order_id", None)
        if order_id:
            try:
                context["order"] = models.Order.objects.get(
                    id=order_id, user=self.request.user
                )
            except models.Order.DoesNotExist:
                pass
        return context

def create_order(basket, billing_address, shipping_address):
    """Create an order from a basket and mark the basket as submitted."""
    if not basket.user:
        raise ValueError("Cannot create order without a user")
    if basket.basketline_set.count() == 0:
        raise ValueError("Cannot create an order from an empty basket")

    order_data = {
        "user": basket.user,
        "billing_name": billing_address.name,
        "billing_address1": billing_address.address1,
        "billing_address2": billing_address.address2,
        "billing_zip_code": billing_address.zip_code,
        "billing_city": billing_address.city,
        "billing_country": billing_address.country,
        "shipping_name": shipping_address.name,
        "shipping_address1": shipping_address.address1,
        "shipping_address2": shipping_address.address2,
        "shipping_zip_code": shipping_address.zip_code,
        "shipping_city": shipping_address.city,
        "shipping_country": shipping_address.country,
    }

    logger.info(
        "Creating order for basket_id=%d, shipping_address_id=%d, "
        "billing_address_id=%d",
        basket.id,
        shipping_address.id,
        billing_address.id,
    )

    order = models.Order.objects.create(**order_data)
    lines_count = 0
    for line in basket.basketline_set.all():
        if line.quantity < 1:
            continue
        for _ in range(line.quantity):
            models.OrderLine.objects.create(order=order, product=line.product)
            lines_count += 1

    logger.info(
        "Created order with id=%d and lines_count=%d",
        order.id,
        lines_count,
    )
    basket.status = models.Basket.SUBMITTED
    basket.save(update_fields=["status"])
    return order


class HomeView(TemplateView):
    template_name = "home.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["featured_products"] = (
            models.Product.objects.active()
            .prefetch_related("productimage_set")
            .order_by("-date_updated")[:8]
        )
        context["tags"] = models.ProductTag.objects.filter(active=True)
        return context

            