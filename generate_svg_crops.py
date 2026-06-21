#!/usr/bin/env python3
"""
SVG Crop Image Generator - No PIL Required
Generates SVG crop images with theme colors
"""

import os

SVG_TEMPLATES = {
    'paddy': '''<svg width="300" height="200" xmlns="http://www.w3.org/2000/svg">
  <!-- Background gradient -->
  <defs>
    <linearGradient id="paddyGrad" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" style="stop-color:#228B22;stop-opacity:1" />
      <stop offset="100%" style="stop-color:#3CB371;stop-opacity:1" />
    </linearGradient>
  </defs>
  <rect width="300" height="200" fill="url(#paddyGrad)"/>
  
  <!-- Accent stripe -->
  <rect y="190" width="300" height="10" fill="#00FF88"/>
  
  <!-- Rice stalks -->
  <circle cx="75" cy="120" r="8" fill="#90EE90" opacity="0.8"/>
  <circle cx="150" cy="100" r="10" fill="#7CFC00" opacity="0.9"/>
  <circle cx="225" cy="115" r="9" fill="#90EE90" opacity="0.8"/>
  
  <!-- Emoji and text -->
  <text x="150" y="70" font-size="48" font-family="Arial" text-anchor="middle" fill="white">🌾</text>
  <text x="150" y="155" font-size="24" font-family="Arial" font-weight="bold" text-anchor="middle" fill="white">PADDY RICE</text>
</svg>''',

    'maize': '''<svg width="300" height="200" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="maizeGrad" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" style="stop-color:#B8860B;stop-opacity:1" />
      <stop offset="100%" style="stop-color:#FFA500;stop-opacity:1" />
    </linearGradient>
  </defs>
  <rect width="300" height="200" fill="url(#maizeGrad)"/>
  <rect y="190" width="300" height="10" fill="#FFB800"/>
  
  <!-- Corn cob -->
  <circle cx="150" cy="120" r="15" fill="#FFD700" opacity="0.9"/>
  <circle cx="140" cy="105" r="6" fill="#FFA500" opacity="0.8"/>
  <circle cx="160" cy="105" r="6" fill="#FFA500" opacity="0.8"/>
  <circle cx="140" cy="135" r="6" fill="#FFA500" opacity="0.8"/>
  <circle cx="160" cy="135" r="6" fill="#FFA500" opacity="0.8"/>
  
  <text x="150" y="70" font-size="48" font-family="Arial" text-anchor="middle" fill="white">🌽</text>
  <text x="150" y="155" font-size="24" font-family="Arial" font-weight="bold" text-anchor="middle" fill="white">MAIZE</text>
</svg>''',

    'wheat': '''<svg width="300" height="200" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="wheatGrad" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" style="stop-color:#A0522D;stop-opacity:1" />
      <stop offset="100%" style="stop-color:#D2B48C;stop-opacity:1" />
    </linearGradient>
  </defs>
  <rect width="300" height="200" fill="url(#wheatGrad)"/>
  <rect y="190" width="300" height="10" fill="#FFB800"/>
  
  <!-- Wheat stalks -->
  <line x1="80" y1="140" x2="90" y2="80" stroke="#DAA520" stroke-width="3"/>
  <line x1="150" y1="145" x2="150" y2="75" stroke="#FFD700" stroke-width="3"/>
  <line x1="220" y1="140" x2="210" y2="80" stroke="#DAA520" stroke-width="3"/>
  
  <!-- Grain heads -->
  <circle cx="90" cy="75" r="8" fill="#F0E68C" opacity="0.9"/>
  <circle cx="150" cy="70" r="8" fill="#FFD700" opacity="0.9"/>
  <circle cx="210" cy="75" r="8" fill="#F0E68C" opacity="0.9"/>
  
  <text x="150" y="70" font-size="48" font-family="Arial" text-anchor="middle" fill="white">🌾</text>
  <text x="150" y="155" font-size="24" font-family="Arial" font-weight="bold" text-anchor="middle" fill="white">WHEAT</text>
</svg>''',

    'sugarcane': '''<svg width="300" height="200" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="sugarcaneGrad" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" style="stop-color:#326432;stop-opacity:1" />
      <stop offset="100%" style="stop-color:#669966;stop-opacity:1" />
    </linearGradient>
  </defs>
  <rect width="300" height="200" fill="url(#sugarcaneGrad)"/>
  <rect y="190" width="300" height="10" fill="#00FF88"/>
  
  <!-- Sugarcane stalks -->
  <rect x="60" y="80" width="20" height="80" rx="10" fill="#2E8B57" opacity="0.9"/>
  <rect x="140" y="70" width="20" height="90" rx="10" fill="#3CB371" opacity="0.9"/>
  <rect x="220" y="75" width="20" height="85" rx="10" fill="#2E8B57" opacity="0.9"/>
  
  <!-- Leaves -->
  <ellipse cx="50" cy="60" rx="15" ry="30" fill="#7CFC00" opacity="0.8" transform="rotate(-30 50 60)"/>
  <ellipse cx="190" cy="50" rx="15" ry="30" fill="#7CFC00" opacity="0.8" transform="rotate(30 190 50)"/>
  
  <text x="150" y="70" font-size="48" font-family="Arial" text-anchor="middle" fill="white">🎋</text>
  <text x="150" y="155" font-size="24" font-family="Arial" font-weight="bold" text-anchor="middle" fill="white">SUGARCANE</text>
</svg>''',

    'cotton': '''<svg width="300" height="200" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="cottonGrad" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" style="stop-color:#F0F0F0;stop-opacity:1" />
      <stop offset="100%" style="stop-color:#C8C8C8;stop-opacity:1" />
    </linearGradient>
  </defs>
  <rect width="300" height="200" fill="url(#cottonGrad)"/>
  <rect y="190" width="300" height="10" fill="#FFFFFF"/>
  
  <!-- Cotton bolls -->
  <circle cx="80" cy="100" r="20" fill="#FFFACD" opacity="0.9"/>
  <circle cx="150" cy="80" r="22" fill="#FFFFE0" opacity="0.9"/>
  <circle cx="220" cy="105" r="20" fill="#FFFACD" opacity="0.9"/>
  
  <!-- Fluffy effect -->
  <circle cx="70" cy="90" r="8" fill="white" opacity="0.7"/>
  <circle cx="160" cy="65" r="10" fill="white" opacity="0.7"/>
  <circle cx="230" cy="95" r="8" fill="white" opacity="0.7"/>
  
  <text x="150" y="70" font-size="48" font-family="Arial" text-anchor="middle" fill="#333">☁️</text>
  <text x="150" y="155" font-size="24" font-family="Arial" font-weight="bold" text-anchor="middle" fill="#333">COTTON</text>
</svg>'''
}


def generate_svg_images(output_dir='frontend/static/img/crops'):
    """Generate SVG crop images"""
    os.makedirs(output_dir, exist_ok=True)
    
    for crop_name, svg_content in SVG_TEMPLATES.items():
        filename = os.path.join(output_dir, f'{crop_name}.svg')
        with open(filename, 'w', encoding='utf-8') as f:
            f.write(svg_content)
        print(f"✓ Generated: {filename}")
    
    print(f"\n✓ All {len(SVG_TEMPLATES)} crop SVGs generated in {output_dir}")


if __name__ == '__main__':
    generate_svg_images()
