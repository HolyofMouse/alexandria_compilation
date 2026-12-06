import io
from PIL import Image
from django.core.files.uploadedfile import InMemoryUploadedFile


MAX_DIMENSION = 2000
JPEG_QUALITY = 82


def optimize_uploaded_image(uploaded_file, max_dim=MAX_DIMENSION, quality=JPEG_QUALITY):
    """
    Optimize uploaded photo:
    - Verifies image integrity
    - Downscales proportionally if larger than 2000px on long side
    - Converts RGBA/P to RGB
    - Compresses as JPEG with quality=82, optimize=True
    Returns a new InMemoryUploadedFile ready to be saved.
    """
    uploaded_file.seek(0)
    img = Image.open(uploaded_file)
    img.verify()

    uploaded_file.seek(0)
    img = Image.open(uploaded_file)

    # Convert to RGB if needed
    if img.mode in ('RGBA', 'LA', 'P'):
        background = Image.new('RGB', img.size, (255, 255, 255))
        if img.mode == 'P':
            img = img.convert('RGBA')
        background.paste(img, mask=img.split()[-1] if 'A' in img.mode else None)
        img = background
    elif img.mode != 'RGB':
        img = img.convert('RGB')

    # Downscale if larger than max_dim
    width, height = img.size
    if width > max_dim or height > max_dim:
        if width >= height:
            new_width = max_dim
            new_height = int(height * (max_dim / width))
        else:
            new_height = max_dim
            new_width = int(width * (max_dim / height))
        
        # Pillow 10+ uses Resampling.LANCZOS
        resample = getattr(Image, 'Resampling', Image).LANCZOS
        img = img.resize((new_width, new_height), resample)

    # Save to buffer
    output_io = io.BytesIO()
    img.save(output_io, format='JPEG', quality=quality, optimize=True)
    output_io.seek(0)

    # Clean file name with .jpg
    orig_name = uploaded_file.name
    base_name = orig_name.rsplit('.', 1)[0] if '.' in orig_name else orig_name
    new_name = f"{base_name}.jpg"

    return InMemoryUploadedFile(
        file=output_io,
        field_name='image',
        name=new_name,
        content_type='image/jpeg',
        size=output_io.getbuffer().nbytes,
        charset=None,
    )
