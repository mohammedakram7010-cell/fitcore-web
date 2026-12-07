import os
import uuid
from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename

from flask import current_app

ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}


def is_allowed_image(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_IMAGE_EXTENSIONS


def save_uploaded_image(file_storage: FileStorage | None, folder: str = "general") -> str | None:
    """
    Upload image to Supabase Storage when SUPABASE_URL and SUPABASE_SERVICE_KEY
    are configured; otherwise save locally under app/static/uploads/<folder>/.
    """
    if not file_storage or not file_storage.filename:
        return None
    if not is_allowed_image(file_storage.filename):
        raise ValueError("Unsupported image format. Please upload PNG, JPG, JPEG, or WEBP.")

    ext = file_storage.filename.rsplit(".", 1)[1].lower()
    safe_base = secure_filename(file_storage.filename.rsplit(".", 1)[0])[:40] or "image"
    unique_name = f"{safe_base}-{uuid.uuid4().hex[:10]}.{ext}"

    supabase_url = current_app.config.get("SUPABASE_URL", "")
    supabase_key = current_app.config.get("SUPABASE_SERVICE_KEY", "")
    bucket = current_app.config.get("SUPABASE_STORAGE_BUCKET", "fitcore-media")

    if supabase_url and supabase_key:
        try:
            from supabase import create_client

            client = create_client(supabase_url, supabase_key)
            storage_path = f"{folder}/{unique_name}"
            file_bytes = file_storage.read()
            content_type = file_storage.mimetype or f"image/{'jpeg' if ext == 'jpg' else ext}"
            client.storage.from_(bucket).upload(
                storage_path,
                file_bytes,
                {"content-type": content_type},
            )
            return client.storage.from_(bucket).get_public_url(storage_path)
        except Exception as exc:
            print(f"[FITCORE STORAGE] Supabase upload failed ({exc}), falling back to local uploads.")
            file_storage.seek(0)

    target_dir = os.path.join(current_app.config["UPLOAD_FOLDER"], folder)
    os.makedirs(target_dir, exist_ok=True)
    target_path = os.path.join(target_dir, unique_name)
    file_storage.save(target_path)
    return f"/static/uploads/{folder}/{unique_name}"
