"""Convert uploaded images into OEPL bit planes and render their previews."""
import io
from dataclasses import dataclass

from PIL import Image, ImageOps

from .oepl.constants import DataType
from .tag_profiles import TagProfile

MAX_UPLOAD_SIZE = 8 * 1024 * 1024


@dataclass(frozen=True)
class EncodedImage:
    data: bytes
    kind: int
    preview: bytes


def encode(image: Image.Image, profile: TagProfile, color: bool = False) -> tuple[bytes, int]:
    profile.validate()
    width, height = profile.width, profile.height
    fitted = ImageOps.contain(image.convert("RGB"), (width, height))
    canvas = Image.new("RGB", (width, height), "white")
    canvas.paste(fitted, ((width - fitted.width) // 2, (height - fitted.height) // 2))
    canvas = canvas.rotate(profile.rotation, expand=True)

    if not color:
        plane = ImageOps.invert(canvas.convert("L")).convert("1")
        return plane.tobytes(), DataType.IMAGE_MONO

    black = Image.new("1", canvas.size)
    red = Image.new("1", canvas.size)
    pixels = (canvas.get_flattened_data() if hasattr(canvas, "get_flattened_data")
              else canvas.getdata())
    for index, (r, g, b) in enumerate(pixels):
        position = (index % canvas.width, index // canvas.width)
        is_red = r > 100 and r > g * 1.5 and r > b * 1.5
        if is_red:
            red.putpixel(position, 1)
        elif 0.299 * r + 0.587 * g + 0.114 * b < 128:
            black.putpixel(position, 1)
    return black.tobytes() + red.tobytes(), DataType.IMAGE_COLOR


def decode_preview(data: bytes, profile: TagProfile, color: bool) -> bytes:
    size = profile.framebuffer_size
    plane_size = size[0] * size[1] // 8
    black = Image.frombytes("1", size, data[:plane_size])
    preview = Image.new("RGB", size, "white")
    preview.paste("black", mask=black)
    if color:
        preview.paste("red", mask=Image.frombytes("1", size, data[plane_size:]))
    with io.BytesIO() as buffer:
        preview.rotate(-profile.rotation, expand=True).save(buffer, format="PNG")
        return buffer.getvalue()


def prepare_upload(raw: bytes, profile: TagProfile, color: bool) -> EncodedImage:
    if len(raw) > MAX_UPLOAD_SIZE:
        raise ValueError("File too large")
    with Image.open(io.BytesIO(raw)) as image:
        data, kind = encode(image, profile, color)
    return EncodedImage(data, kind, decode_preview(data, profile, color))
