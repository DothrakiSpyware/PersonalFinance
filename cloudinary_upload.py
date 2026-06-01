"""Upload a generated PNG to Cloudinary, return the hosted URL."""
import os
import cloudinary
import cloudinary.uploader


def _configure() -> None:
    cloudinary.config(
        cloud_name=os.environ["CLOUDINARY_CLOUD_NAME"],
        api_key=os.environ["CLOUDINARY_API_KEY"],
        api_secret=os.environ["CLOUDINARY_API_SECRET"],
        secure=True,
    )


def upload_png(path: str, public_id: str | None = None) -> str:
    _configure()
    resp = cloudinary.uploader.upload(
        path,
        folder="finance-recaps",
        public_id=public_id,
        overwrite=True,
        resource_type="image",
    )
    return resp["secure_url"]
