#!/usr/bin/env python3
"""
Crop Image Generator for Smart Well System
Generates crop images with theme colors and gradients
"""

from PIL import Image, ImageDraw, ImageFont
import os
import io
import base64

# Color palette matching the theme
COLORS = {
    'paddy': {
        'primary': (34, 139, 34),      # Dark green
        'secondary': (60, 179, 113),   # Medium sea green
        'accent': (0, 255, 136)         # Neon green
    },
    'maize': {
        'primary': (184, 134, 11),     # Dark goldenrod
        'secondary': (255, 165, 0),    # Orange
        'accent': (255, 184, 0)         # Neon amber
    },
    'wheat': {
        'primary': (160, 82, 45),      # Sienna
        'secondary': (210, 180, 140),  # Tan
        'accent': (255, 184, 0)         # Neon amber
    },
    'sugarcane': {
        'primary': (50, 100, 50),      # Dark green
        'secondary': (100, 150, 100),  # Medium green
        'accent': (0, 255, 136)         # Neon green
    },
    'cotton': {
        'primary': (240, 240, 240),    # White
        'secondary': (200, 200, 200),  # Light gray
        'accent': (255, 255, 255)       # Pure white
    }
}

CROP_DATA = {
    'paddy': {
        'name': '🌾 Paddy Rice',
        'emoji': '🌾',
        'symbol': 'P',
    },
    'maize': {
        'name': '🌽 Maize',
        'emoji': '🌽',
        'symbol': 'M',
    },
    'wheat': {
        'name': '🌾 Wheat',
        'emoji': '🌾',
        'symbol': 'W',
    },
    'sugarcane': {
        'name': '🎋 Sugarcane',
        'emoji': '🎋',
        'symbol': 'S',
    },
    'cotton': {
        'name': '☁️ Cotton',
        'emoji': '☁️',
        'symbol': 'C',
    }
}


def generate_crop_image(crop_type, width=300, height=200):
    """
    Generate a crop image with gradient and theme styling
    
    Args:
        crop_type: Type of crop ('paddy', 'maize', 'wheat', 'sugarcane', 'cotton')
        width: Image width in pixels
        height: Image height in pixels
    
    Returns:
        PIL Image object
    """
    
    if crop_type not in COLORS:
        crop_type = 'paddy'
    
    colors = COLORS[crop_type]
    crop_info = CROP_DATA[crop_type]
    
    # Create image with gradient background
    img = Image.new('RGB', (width, height), color=colors['primary'])
    draw = ImageDraw.Draw(img)
    
    # Create gradient effect
    for y in range(height):
        # Interpolate between primary and secondary colors
        ratio = y / height
        r = int(colors['primary'][0] * (1 - ratio) + colors['secondary'][0] * ratio)
        g = int(colors['primary'][1] * (1 - ratio) + colors['secondary'][1] * ratio)
        b = int(colors['primary'][2] * (1 - ratio) + colors['secondary'][2] * ratio)
        draw.line([(0, y), (width, y)], fill=(r, g, b))
    
    # Add accent stripe
    stripe_height = 5
    for y in range(height - stripe_height, height):
        draw.line([(0, y), (width, y)], fill=colors['accent'])
    
    # Add text overlay
    # Try to use a nice font, fall back to default
    try:
        font_large = ImageFont.truetype("arial.ttf", 48)
        font_small = ImageFont.truetype("arial.ttf", 24)
    except:
        font_large = ImageFont.load_default()
        font_small = ImageFont.load_default()
    
    # Draw emoji (centered)
    text_color = (255, 255, 255)
    text_bbox = draw.textbbox((0, 0), crop_info['emoji'], font=font_large)
    text_width = text_bbox[2] - text_bbox[0]
    text_height = text_bbox[3] - text_bbox[1]
    
    x = (width - text_width) // 2
    y = (height - text_height) // 2 - 20
    draw.text((x, y), crop_info['emoji'], fill=text_color, font=font_large)
    
    # Draw crop name below emoji
    name_bbox = draw.textbbox((0, 0), crop_type.upper(), font=font_small)
    name_width = name_bbox[2] - name_bbox[0]
    x = (width - name_width) // 2
    y += text_height + 10
    draw.text((x, y), crop_type.upper(), fill=text_color, font=font_small)
    
    return img


def generate_all_crop_images(output_dir='frontend/static/img/crops'):
    """
    Generate all crop images and save them to the output directory
    
    Args:
        output_dir: Directory to save generated images
    """
    
    # Create output directory if it doesn't exist
    os.makedirs(output_dir, exist_ok=True)
    
    crops = ['paddy', 'maize', 'wheat', 'sugarcane', 'cotton']
    
    for crop_type in crops:
        print(f"Generating {crop_type} image...")
        
        # Generate image
        img = generate_crop_image(crop_type)
        
        # Save as PNG
        filename = os.path.join(output_dir, f'{crop_type}.png')
        img.save(filename, 'PNG')
        print(f"  ✓ Saved: {filename}")
        
        # Also save as JPG for web optimization
        filename_jpg = os.path.join(output_dir, f'{crop_type}.jpg')
        img.save(filename_jpg, 'JPEG', quality=85)
        print(f"  ✓ Saved: {filename_jpg}")
    
    print("\n✓ All crop images generated successfully!")


def get_crop_image_base64(crop_type):
    """
    Get a crop image as base64 string for embedding in HTML
    
    Args:
        crop_type: Type of crop
    
    Returns:
        Base64 encoded image string
    """
    
    img = generate_crop_image(crop_type)
    
    # Convert to base64
    img_io = io.BytesIO()
    img.save(img_io, 'PNG')
    img_io.seek(0)
    img_base64 = base64.b64encode(img_io.getvalue()).decode()
    
    return f"data:image/png;base64,{img_base64}"


if __name__ == '__main__':
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] == '--base64':
        crop_type = sys.argv[2] if len(sys.argv) > 2 else 'paddy'
        b64 = get_crop_image_base64(crop_type)
        print(b64)
    else:
        generate_all_crop_images()
