import base64
import io
import re

from lxml import etree
from PIL import Image

from odoo import _
from odoo.exceptions import ValidationError


SVG_TAGS = frozenset('svg path g stop line use linearGradient radialGradient defs image clipPath rect circle ellipse polygon polyline mask pattern filter feComponentTransfer feFuncR feFuncG feFuncB feColorMatrix animate animateTransform animateMotion mpath style'.split())
SVG_ATTRIBUTES = frozenset('fill d offset id stop-color x2 y1 y2 x1 stroke-width fill-rule height stroke width style stroke-linecap dur repeatCount viewBox preserveAspectRatio cx cy class gradientUnits y r x opacity gradientTransform clip-path calcMode keySplines values attributeName attributeType clipPathUnits stop-opacity stroke-miterlimit begin type transform stroke-linejoin rx points ry data-forced-size additive fill-opacity maskUnits mask path transform-origin keyTimes filter data-img-aspect-ratio data-img-perspective keyPoints patternUnits tableValues slope intercept patternTransform data-name version in data-color heigth href space'.split())
SVG_STYLE_PROPERTIES = frozenset('fill fill-opacity fill-rule stroke stroke-width stroke-linecap stroke-linejoin stroke-miterlimit stroke-dasharray stroke-dashoffset opacity stop-color stop-opacity width height transform transform-origin transform-box display animation animation-name animation-duration animation-timing-function animation-iteration-count animation-delay mix-blend-mode clip-path enable-background orientation'.split())
SVG_FUNCTIONS = frozenset('url rgb rgba hsl hsla calc polygon matrix matrix3d translate translateX translateY translate3d rotate rotateX rotateY rotateZ scale scaleX scaleY scale3d skew skewX skewY cubic-bezier'.split())


def validate_shape_image(binary):
    try:
        if b'<!DOCTYPE' in binary.upper() or b'<!ENTITY' in binary.upper():
            raise ValueError()
        root = etree.fromstring(binary, etree.XMLParser(resolve_entities=False, no_network=True, remove_comments=True, remove_pis=True))
        if root.tag != '{http://www.w3.org/2000/svg}svg':
            raise ValueError()
        pixels = 0
        nodes = list(root.iter())
        if len(nodes) > 12_000:
            raise ValueError()
        for element in nodes:
            if not isinstance(element.tag, str) or etree.QName(element).namespace != 'http://www.w3.org/2000/svg' or etree.QName(element).localname not in SVG_TAGS:
                raise ValueError()
            if etree.QName(element).localname == 'style':
                _validate_svg_css(element.text or '', stylesheet=True)
            for attribute, value in element.attrib.items():
                name = etree.QName(attribute)
                if name.namespace not in (None, 'http://www.w3.org/1999/xlink', 'http://www.w3.org/XML/1998/namespace') or name.localname not in SVG_ATTRIBUTES:
                    raise ValueError()
                if name.localname == 'href':
                    if re.fullmatch(r'#[a-zA-Z_][\w.-]*', value):
                        continue
                    match = re.fullmatch(r'data:image/(png|jpeg|webp);base64,([a-zA-Z0-9+/=]+)', value)
                    if etree.QName(element).localname != 'image' or not match:
                        raise ValueError()
                    with Image.open(io.BytesIO(base64.b64decode(match[2], validate=True))) as image:
                        if image.format not in ('PNG', 'JPEG', 'WEBP'):
                            raise ValueError()
                        pixels += image.width * image.height
                        image.verify()
                    if pixels > 20_000_000:
                        raise ValueError()
                elif name.localname == 'style':
                    _validate_svg_css(value)
                elif name.localname == 'attributeName':
                    if value not in ('transform', 'd', 'stroke-dasharray'):
                        raise ValueError()
                elif name.localname == 'data-name':
                    if len(value) > 512:
                        raise ValueError()
                elif name.localname == 'data-img-perspective':
                    if not re.fullmatch(r'[\d.\[\], -]{1,512}', value):
                        raise ValueError()
                elif not re.fullmatch(r'[a-zA-Z0-9_#.,%() /:;+=-]*', value):
                    raise ValueError()
                elif any(not re.fullmatch(r'#[a-zA-Z_][\w.-]*', target.strip()) for target in re.findall(r'url\((.*?)\)', value, re.I)):
                    raise ValueError()
        return etree.tostring(root)
    except (ValueError, OSError, etree.XMLSyntaxError, Image.DecompressionBombError):
        raise ValidationError(_('The image shape contains unsupported content.')) from None


def _validate_svg_css(source, stylesheet=False):
    if not re.fullmatch(r'[a-zA-Z0-9_#.,%() /:;{}@+=\s-]*', source):
        raise ValueError()
    if re.search(r'@(?!keyframes\b|media\b)', source) or any(name not in SVG_FUNCTIONS and name != 'media' for name in re.findall(r'([\w-]+)\s*\(', source)):
        raise ValueError()
    if any(not re.fullmatch(r'#[a-zA-Z_][\w.-]*', target.strip()) for target in re.findall(r'url\((.*?)\)', source, re.I)):
        raise ValueError()
    declarations = re.findall(r'([\w-]+)\s*:', source)
    if any(name not in SVG_STYLE_PROPERTIES for name in declarations):
        raise ValueError()
    if not stylesheet and any(char in source for char in '{}@'):
        raise ValueError()
