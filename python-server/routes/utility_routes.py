from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse, JSONResponse
import ipaddress
import requests
import logging
from io import BytesIO
from PIL import Image
import os
import socket
from urllib.parse import urlsplit
import uuid
from google import genai
from google.genai import types
from dotenv import load_dotenv
from utils.rate_limiter import limiter, get_utility_rate_limit

load_dotenv()

logger = logging.getLogger(__name__)

utility_router = APIRouter(prefix='/proxy', tags=['utilities'])

_CGNAT_NETWORK = ipaddress.ip_network("100.64.0.0/10")


def _is_safe_ip(ip_str: str) -> bool:
    """Return True only if ip_str is a globally routable, non-restricted IP."""
    try:
        ip = ipaddress.ip_address(ip_str.split("%", 1)[0])
    except ValueError:
        return False

    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped

    if (
        ip.is_loopback
        or ip.is_private
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
        or ip in _CGNAT_NETWORK
        or not ip.is_global
    ):
        return False

    return True


def _validate_image_url(url: str) -> str:
    """Validate that url is an https:// URL resolving only to safe public IPs."""
    if not url or not isinstance(url, str) or not url.strip():
        raise HTTPException(status_code=400, detail="URL parameter required")

    try:
        parsed = urlsplit(url.strip())
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid URL")

    if parsed.scheme.lower() != "https":
        raise HTTPException(status_code=400, detail="Only https:// URLs are allowed")

    if parsed.username is not None or parsed.password is not None:
        raise HTTPException(status_code=400, detail="URL credentials are not allowed")

    hostname = parsed.hostname
    if not hostname or any(ch.isspace() for ch in hostname):
        raise HTTPException(status_code=400, detail="Invalid URL hostname")

    try:
        addr_info = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
    except socket.gaierror:
        raise HTTPException(status_code=400, detail="Unable to resolve URL hostname")

    if not addr_info:
        raise HTTPException(status_code=400, detail="Unable to resolve URL hostname")

    for entry in addr_info:
        ip_str = entry[4][0]
        if not _is_safe_ip(ip_str):
            raise HTTPException(status_code=400, detail="URL resolves to a disallowed IP address")

    return url.strip()


@utility_router.get('/image')
@limiter.limit(get_utility_rate_limit("proxy_image"))
def proxy_image(request: Request, response: Response, url: str = Query(..., description="Image URL to proxy")):
    """Proxy for images to bypass CORS issues"""
    validated_url = _validate_image_url(url)

    try:
        logger.info("Proxying image request to: %s", validated_url)
        upstream_response = requests.get(
            validated_url,
            stream=True,
            timeout=5,
            allow_redirects=False,
        )
        upstream_response.raise_for_status()

        # Get content type
        content_type = upstream_response.headers.get('Content-Type', 'application/octet-stream')

        # Create streaming response
        def generate():
            for chunk in upstream_response.iter_content(chunk_size=8192):
                yield chunk

        return StreamingResponse(
            generate(),
            status_code=upstream_response.status_code,
            media_type=content_type
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error proxying image: %s", e)
        raise HTTPException(status_code=500, detail="Failed to proxy image")

@utility_router.get('/check-image')
@limiter.limit(get_utility_rate_limit("check_image"))
def check_image(request: Request, response: Response, url: str = Query(..., description="Image URL to check")):
    """Check if an image URL is accessible"""
    validated_url = _validate_image_url(url)

    try:
        logger.info("Checking image URL: %s", validated_url)
        upstream_response = requests.head(
            validated_url,
            timeout=5,
            allow_redirects=False,
        )

        return {
            "url": validated_url,
            "status": upstream_response.status_code,
            "content_type": upstream_response.headers.get('Content-Type', 'unknown'),
            "content_length": upstream_response.headers.get('Content-Length', 'unknown'),
            "accessible": upstream_response.status_code == 200
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error checking image: %s", e)
        return {
            "url": validated_url,
            "error": "Failed to check image",
            "accessible": False
        }

@utility_router.get('/direct-image')
@limiter.limit(get_utility_rate_limit("direct_image"))
def generate_direct_image(request: Request, response: Response, prompt: str = Query('A beautiful 3D rendered educational concept', description="Image generation prompt")):
    """Generate an image directly and return it to the browser"""
    try:
        # Get API key
        api_key = os.environ.get('API_KEY')
        if not api_key:
            raise HTTPException(status_code=500, detail="API_KEY not set in environment")
            
        # Initialize Gemini client
        client = genai.Client(api_key=api_key)
        
        # Generate the image
        logger.info(f"Generating direct image with prompt: {prompt}")
        response = client.models.generate_content(
            model="gemini-2.0-flash-exp-image-generation",
            contents=prompt,
            config=types.GenerateContentConfig(
                response_modalities=['TEXT', 'IMAGE']
            )
        )
        
        # Process the response
        for part in response.candidates[0].content.parts:
            if part.inline_data is not None:
                # Extract the image data
                image_data = part.inline_data.data
                
                # Create image from BytesIO
                image = Image.open(BytesIO(image_data))
                img_io = BytesIO()
                image.save(img_io, 'PNG')
                img_io.seek(0)
                
                # Return the image as streaming response
                return StreamingResponse(img_io, media_type="image/png")
        
        # No image found in response
        raise HTTPException(status_code=500, detail="No image was generated")
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error generating direct image: %s", e)
        raise HTTPException(status_code=500, detail="Failed to generate image")
