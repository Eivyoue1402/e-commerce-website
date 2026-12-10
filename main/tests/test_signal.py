from django.test import TestCase
from main import models
from django.core.files.images import ImageFile
from decimal import Decimal
from PIL import Image
from io import BytesIO


class TestSignal(TestCase):
    def test_thumbnails_are_generated_on_save(self):
        # Create a Product
        product = models.Product(
            name="The cathedral and the bazaar",
            price=Decimal("10.00"),
        )
        product.save()

        # Attach a ProductImage
        with open("main/fixtures/the-cathedral-the-bazaar.jpg", "rb") as f:
            image = models.ProductImage(
                product=product,
                image=ImageFile(f, name="tctb.jpg"),
            )

            with self.assertLogs("main", level="INFO") as cm:
                image.save()
            self.assertGreaterEqual(len(cm.output), 1)

            # Get the thumbnail from DB
            image.refresh_from_db()
            thumb_bytes = image.thumbnail.read()

            # Use Pillow to open thumbnail
            thumb_image = Image.open(BytesIO(thumb_bytes))

            # 1. Thumbnail exists
            self.assertIsNotNone(thumb_image)
            # 2. Check size is within 300x300
            self.assertLessEqual(thumb_image.width, 300)
            self.assertLessEqual(thumb_image.height, 300)
            # 3. Check format is JPEG
            self.assertEqual(thumb_image.format, "JPEG")

        # Cleanup (optional but good practice)
        image.thumbnail.delete(save=False)
        image.image.delete(save=False)