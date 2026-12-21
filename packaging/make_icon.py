"""Draw the application icon: a play symbol in a navy circle. Run it after a change of the design."""

from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).parent
size = 1024
picture = Image.new("RGBA", (size, size), (0, 0, 0, 0))
pen = ImageDraw.Draw(picture)
pen.ellipse((32, 32, size - 32, size - 32), fill=(6, 26, 51))
pen.ellipse((32, 32, size - 32, size - 32), outline=(47, 127, 184), width=36)
pen.polygon([(400, 290), (760, 512), (400, 734)], fill=(238, 75, 12))
picture.save(HERE / "icon.png")
picture.save(HERE / "icon.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
picture.save(HERE / "icon.icns")
