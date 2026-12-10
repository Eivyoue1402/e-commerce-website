from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.core import mail
from django.contrib.auth import get_user_model
from django.core.files.images import ImageFile
from django.test import override_settings
from tempfile import TemporaryDirectory
from unittest.mock import patch
from django.contrib import auth

from main import forms, models
from main.models import Product, ProductImage, ProductTag


class TestPublicPages(TestCase):
    def test_home_page_works(self):
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'home.html')
        self.assertContains(response, 'BookTime')
    def test_about_us_page_works(self):
        response = self.client.get(reverse("aboutUs"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'aboutUs.html')
        self.assertContains(response, 'BookTime')

    def test_contact_page_works(self):
        response = self.client.get(reverse("contact"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "Contact.html")
        self.assertContains(response, "Contact Us")

    def test_contact_form_sends_message(self):
        response = self.client.post(
            reverse("contact"),
            {"name": "Reader", "message": "Hello BookTime"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Your message has been sent.")
        self.assertEqual(len(mail.outbox), 1)

    def test_signup_page_creates_and_logs_in_user(self):
        response = self.client.get(reverse("signup"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "signup.html")
        self.assertContains(response, 'name="email"')
        self.assertContains(response, reverse("login"))

        response = self.client.post(
            reverse("signup"),
            {
                "email": "reader@example.com",
                "password1": "A-strong-password-123!",
                "password2": "A-strong-password-123!",
                "next": "/products/#signup-panel",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "/products/#signup-panel")
        self.assertTrue(
            get_user_model().objects.filter(email="reader@example.com").exists()
        )
        self.assertIn("_auth_user_id", self.client.session)
        self.assertEqual(len(mail.outbox), 1)

    def test_invalid_signup_returns_to_same_page_with_errors(self):
        response = self.client.post(
            reverse("signup"),
            {
                "email": "not-an-email",
                "password1": "short",
                "password2": "different",
                "next": "/aboutUs/#signup-panel",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "/aboutUs/#signup-panel")
        response = self.client.get(response["Location"])
        self.assertContains(response, "Enter a valid email address")

    def test_login_page_authenticates_user(self):
        user = get_user_model().objects.create_user(
            email="reader@example.com",
            password="A-strong-password-123!",
        )

        response = self.client.get(reverse("login"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "login.html")
        self.assertContains(response, "Log in")
        self.assertContains(response, reverse("signup"))
        self.assertContains(response, reverse("login"))

        response = self.client.post(
            reverse("login"),
            {
                "username": user.email,
                "password": "A-strong-password-123!",
            },
        )

        self.assertRedirects(response, "/")
        self.assertIn("_auth_user_id", self.client.session)

    def test_products_page_lists_active_products(self):
        Product.objects.create(
            name="Available book",
            price="12.50",
            slug="available-book",
            description="A book for readers.",
        )
        Product.objects.create(
            name="Unavailable book",
            price="8.00",
            slug="unavailable-book",
            active=False,
        )

        response = self.client.get(reverse("products-all"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Available book")
        self.assertContains(response, reverse("product", args=["available-book"]))
        self.assertNotContains(response, "Unavailable book")

    def test_product_detail_page_shows_product_and_links_back(self):
        product = Product.objects.create(
            name="Available book",
            price="12.50",
            slug="available-book",
            description="A book for readers.",
        )
        tag = ProductTag.objects.create(name="Fiction", slug="fiction")
        product.tags.add(tag)

        response = self.client.get(reverse("product", args=["available-book"]))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "main/product_detail.html")
        self.assertContains(response, "A book for readers.")
        self.assertContains(response, "Fiction")
        self.assertContains(response, reverse("products-all"))

    def test_product_detail_page_hides_inactive_products(self):
        Product.objects.create(
            name="Unavailable book",
            price="8.00",
            slug="unavailable-book",
            active=False,
        )

        response = self.client.get(reverse("product", args=["unavailable-book"]))

        self.assertEqual(response.status_code, 404)

    def test_products_page_shows_product_image(self):
        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            product = Product.objects.create(
                name="Book with cover",
                price="12.50",
                slug="book-with-cover",
            )
            with open("main/fixtures/the-cathedral-the-bazaar.jpg", "rb") as image_file:
                ProductImage.objects.create(
                    product=product,
                    image=ImageFile(image_file, name="cover.jpg"),
                )

            response = self.client.get(reverse("products-all"))

            self.assertEqual(response.status_code, 200)
            self.assertContains(response, 'src="/media/product-thumbnails/cover.jpg"')
            self.assertContains(response, 'alt="Book with cover"')

    def test_product_admin_has_inline_image_upload(self):
        user = get_user_model().objects.create_superuser(
            email="admin@example.com",
            password="test-password",
        )
        self.client.force_login(user)

        response = self.client.get(reverse("admin:main_product_add"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="productimage_set-0-image"')
        self.assertContains(response, 'enctype="multipart/form-data"')

    def test_product_image_admin_changelist_renders_thumbnail(self):
        user = get_user_model().objects.create_superuser(
            email="admin@example.com",
            password="test-password",
        )
        self.client.force_login(user)
        product = Product.objects.create(
            name="Book with cover",
            price="12.50",
            slug="book-with-cover",
        )

        with open("main/fixtures/the-cathedral-the-bazaar.jpg", "rb") as image_file:
            ProductImage.objects.create(
                product=product,
                image=ImageFile(image_file, name="cover.jpg"),
            )

        response = self.client.get(reverse("admin:main_productimage_changelist"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "<img")


from decimal import Decimal
from main import forms, models


class TestProductsPage(TestCase):
    def test_products_page_returns_active(self):
        models.Product.objects.create(
            name="The cathedral and the bazaar",
            slug="cathedral-bazaar",
            price=Decimal("10.00"),
        )
        response = self.client.get(reverse("products", kwargs={"tag": "all"}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "BookTime")
        product_list = models.Product.objects.active().order_by("name")
        self.assertEqual(
            list(response.context["object_list"]),
            list(product_list),
        )

    def test_products_page_filters_by_tags_and_active(self):
        cb = models.Product.objects.create(
            name="The cathedral and the bazaar",
            slug="cathedral-bazaar",
            price=Decimal("10.00"),
        )
        cb.tags.create(name="Open source", slug="opensource")
        models.Product.objects.create(
            name="Microsoft Windows guide",
            slug="microsoft-windows-guide",
            price=Decimal("12.00"),
        )
        response = self.client.get(reverse("products", kwargs={"tag": "opensource"}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "BookTime")
        product_list = (
            models.Product.objects.active()
            .filter(tags__slug="opensource")
            .order_by("name")
        )
        self.assertEqual(
            list(response.context["object_list"]),
            list(product_list),
        )
        
class TestAccountPages(TestCase):
    def test_authenticated_user_sees_signup_and_login_buttons_without_logout(self):
        user = get_user_model().objects.create_user(
            email="signed-in@example.com",
            password="A-strong-password-123!",
        )
        self.client.force_login(user)

        response = self.client.get(reverse("home"))
        self.assertContains(response, reverse("signup"))
        self.assertContains(response, reverse("login"))
        self.assertNotContains(response, "Log out")

    def test_user_signup_page_loads_correctly(self):
        response = self.client.get(reverse("signup"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "signup.html")
        self.assertContains(response, "BookTime")
        self.assertIsInstance(
        response.context["form"], forms.UserCreationForm
        )

    def test_user_signup_page_submission_works(self):
        post_data = {
            "email": "youe945@gmail.com",
            "password1": "stevie1280",
            "password2": "stevie1280",
            "next": "/products/",
        }
        with patch.object(forms.UserCreationForm, "send_mail") as mock_send:
            response = self.client.post(reverse("signup"), post_data)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "/products/")
        self.assertTrue(
            get_user_model().objects.filter(email="youe945@gmail.com").exists()
        )
        self.assertIn("_auth_user_id", self.client.session)
        mock_send.assert_called_once()
        
    def test_address_list_page_returns_only_owned(self):
        user1 = models.User.objects.create_user(
        "user1", "pw432joij"
        )
        user2 = models.User.objects.create_user(
        "user2", "pw432joij"
        )
        models.Address.objects.create(
        user=user1,
        name="john kimball",
        address1="flat 2",
        address2="12 Stralz avenue",
        city="London",
        country="uk",
        )
        models.Address.objects.create(
        user=user2,
        name="marc kimball",
        address1="123 Deacon road",
        city="London",
        country="uk",
        )
        self.client.force_login(user2)
        response = self.client.get(reverse("address_list"))
        self.assertEqual(response.status_code, 200)
        address_list = models.Address.objects.filter(user=user2)
        self.assertEqual(
        list(response.context["object_list"]),
        list(address_list),
        )
    
    def test_address_create_stores_user(self):
        user1 = models.User.objects.create_user(
            "user1@example.com", "pw432joij"
        )
        post_data = {
            "name": "john kercher",
            "address1": "1 av st",
            "address2": "",
            "zip_code": "MA12GS",
            "city": "Manchester",
            "country": "uk",
        }
        self.client.force_login(user1)
        response = self.client.post(reverse("address_create"), post_data)
        self.assertRedirects(response, reverse("address_list"))
        self.assertTrue(models.Address.objects.filter(user=user1).exists())
            
class TestBasketViews(TestCase):
    def test_add_to_basket_loggedin_works(self):
        user1 = models.User.objects.create_user("user1@a.com", "pw432joij")
        cb = models.Product.objects.create(
            name="The cathedral and the bazaar",
            slug="cathedral-bazaar",
            price=Decimal("10.00"),
        )
        w = models.Product.objects.create(
            name="Microsoft Windows guide",
            slug="microsoft-windows-guide",
            price=Decimal("12.00"),
        )
        self.client.force_login(user1)
        response = self.client.post(
            reverse("add_to_basket"), {"product_id": cb.id}
        )
        self.assertEqual(response.status_code, 302)
        # Second addition of same product
        response = self.client.post(
            reverse("add_to_basket"), {"product_id": cb.id}
        )
        self.assertEqual(response.status_code, 302)
        # Verify basket exists
        self.assertTrue(
            models.Basket.objects.filter(user=user1).exists()
        )
        basket = models.Basket.objects.get(user=user1)
        # Verify the repeated addition increments the existing line.
        self.assertEqual(
            models.BasketLine.objects.filter(basket=basket).count(), 1
        )
        self.assertEqual(
            models.BasketLine.objects.get(basket=basket, product=cb).quantity,
            2,
        )

        # Add a different product.
        response = self.client.post(
            reverse("add_to_basket"), {"product_id": w.id}
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            models.BasketLine.objects.filter(basket=basket).count(), 2
        )
        response = self.client.get(reverse("basket"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "3 items in basket")
        self.assertContains(response, "Basket")
        self.assertContains(response, "Quantity:")
        self.assertContains(response, "Delete:")
        self.assertContains(response, 'type="checkbox"')


class TestPage(TestCase):
    def test_add_to_basket_loggedin_works(self):
        user1 = models.User.objects.create_user(
            "user1@a.com", "pw432joij"
        )
        cb = models.Product.objects.create(
            name="The cathedral and the bazaar",
            slug="cathedral-bazaar",
            price=Decimal("10.00"),
        )
        w = models.Product.objects.create(
            name="Microsoft Windows guide",
            slug="microsoft-windows-guide",
            price=Decimal("12.00"),
        )
        self.client.force_login(user1)
        response = self.client.get(
            reverse("add_to_basket"), {"product_id": cb.id}
        )
        # Second addition of same product
        response = self.client.get(
            reverse("add_to_basket"), {"product_id": cb.id}
        )
        # Verify basket exists
        self.assertTrue(
            models.Basket.objects.filter(user=user1).exists()
        )
        # Verify single line item (quantity should increment)
        self.assertEqual(
            models.BasketLine.objects.filter(
                basket__user=user1
            ).count(),
            1,
        )
        # Add different product
        response = self.client.get(
            reverse("add_to_basket"), {"product_id": w.id}
        )
        # Verify two line items now
        self.assertEqual(
            models.BasketLine.objects.filter(
                basket__user=user1
            ).count(),
            2,
        )
