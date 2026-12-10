from . import models


def basket_middleware(get_response):
    def middleware(request):
        basket_id = request.session.get("basket_id")
        request.basket = None

        if basket_id is not None:
            try:
                request.basket = models.Basket.objects.get(
                    id=basket_id, status=models.Basket.OPEN
                )
            except models.Basket.DoesNotExist:
                request.session.pop("basket_id", None)

        if (
            request.basket is None
            and request.user.is_authenticated
            and not request.user.is_anonymous
        ):
            basket = models.Basket.objects.filter(
                user=request.user, status=models.Basket.OPEN
            ).last()
            if basket:
                request.basket = basket
                request.session["basket_id"] = basket.id
        elif (
            request.basket
            and request.user.is_authenticated
            and not request.basket.user
        ):
            request.basket.user = request.user
            request.basket.save(update_fields=["user"])

        return get_response(request)

    return middleware
