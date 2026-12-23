"""Exercise both bundled tag geometries and the image block wire layout."""
import io
import unittest

from PIL import Image

from paperlink.images import decode_preview, encode
from paperlink.oepl.blocks import parts
from paperlink.oepl.constants import DataType
from paperlink.tag_profiles import TAG_PROFILES, TagProfile


class ImageTests(unittest.TestCase):
    def test_bundled_framebuffer_sizes_and_preview_colors(self):
        for hardware, profile in TAG_PROFILES.items():
            for color in (False, True):
                with self.subTest(hardware=hardware, color=color):
                    image = Image.new("RGB", (profile.width, profile.height), "white")
                    image.putpixel((0, 0), (0, 0, 0))
                    image.putpixel((1, 0), (255, 0, 0))
                    data, kind = encode(image, profile, color)
                    self.assertEqual(len(data), profile.width * profile.height // 8 * (1 + color))
                    self.assertEqual(kind, DataType.IMAGE_COLOR if color else DataType.IMAGE_MONO)
                    with Image.open(io.BytesIO(decode_preview(data, profile, color))) as preview:
                        self.assertEqual(preview.size, image.size)
                        self.assertEqual(preview.getpixel((0, 0)), (0, 0, 0))
                        if color:
                            self.assertEqual(preview.getpixel((1, 0)), (255, 0, 0))

    def test_invalid_framebuffer_dimensions(self):
        with self.assertRaises(ValueError):
            TagProfile("Invalid", 296, 151).validate()

    def test_partial_block_checksum_and_padding(self):
        # Known input fixture, independent of the display encoding.
        data = b"\x01\x02\x03"
        result = list(parts(data, 0, b"\x01\0\0\0\0\0"))
        self.assertEqual(len(result), 1)
        payload = b"\0\0\x03\0\x06\0\x01\x02\x03" + b"\0" * 92
        self.assertEqual(result[0], bytes([15]) + payload)


if __name__ == "__main__":
    unittest.main()
