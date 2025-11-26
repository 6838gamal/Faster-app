import requests
from io import BytesIO
from PIL import Image
from typing import Optional
import os

# استيراد وظيفة الرفع من Salla API
from .salla_api import upload_optimized_image
from .main import ProductImage # لاستخدام نموذج بيانات الصورة

def optimize_image_and_upload(merchant_id: int, access_token: str, image_data: ProductImage) -> bool:
    """
    تحميل الصورة الأصلية، معالجتها (ضغط وتحويل إلى WebP)، ورفعها إلى سلة.
    """
    print(f"بدء معالجة الصورة: {image_data.original_url}")
    
    # 1. تحميل الصورة الأصلية
    try:
        response = requests.get(image_data.original_url, stream=True, timeout=30)
        response.raise_for_status()
        image_bytes = BytesIO(response.content)
    except requests.RequestException as e:
        print(f"خطأ في تحميل الصورة من {image_data.original_url}: {e}")
        return False

    # 2. معالجة الصورة باستخدام Pillow
    try:
        img = Image.open(image_bytes)
        
        # تحسين: يمكن إضافة منطق لتغيير الحجم هنا إذا لزم الأمر
        # مثال: img.thumbnail((1200, 1200))
        
        # حفظ الصورة كـ WebP في ذاكرة مؤقتة (BytesIO)
        optimized_image_bytes = BytesIO()
        # جودة 80 عادة ما تكون توازناً جيداً بين الحجم والجودة
        img.save(optimized_image_bytes, format="WEBP", quality=80)
        optimized_image_bytes.seek(0)
        
    except Exception as e:
        print(f"خطأ في معالجة الصورة باستخدام Pillow: {e}")
        return False

    # 3. حفظ الصورة المحسّنة مؤقتاً كملف لغرض الرفع
    # يجب أن يكون لدينا مسار مؤقت آمن
    temp_dir = f"/tmp/salla_opt_{merchant_id}"
    os.makedirs(temp_dir, exist_ok=True)
    temp_file_path = os.path.join(temp_dir, f"product_{image_data.product_id}_{image_data.image_id}.webp")
    
    try:
        with open(temp_file_path, "wb") as f:
            f.write(optimized_image_bytes.read())
    except Exception as e:
        print(f"خطأ في حفظ الملف المؤقت: {e}")
        return False

    # 4. رفع الصورة المحسّنة إلى سلة
    new_image_url = upload_optimized_image(access_token, image_data.product_id, temp_file_path)
    
    # 5. تنظيف الملف المؤقت
    try:
        os.remove(temp_file_path)
        # يمكن أيضاً حذف المجلد المؤقت إذا كان فارغاً
        # os.rmdir(temp_dir)
    except Exception as e:
        print(f"تحذير: فشل في حذف الملف المؤقت {temp_file_path}: {e}")

    if new_image_url:
        image_data.optimized_url = new_image_url
        image_data.status = "uploaded"
        print(f"تم رفع الصورة بنجاح: {new_image_url}")
        return True
    else:
        image_data.status = "upload_failed"
        print(f"فشل رفع الصورة لـ product_id {image_data.product_id}")
        return False

# ملاحظة: تم افتراض أن ProductImage يحتوي على image_id لإنشاء اسم ملف فريد.
# إذا لم يكن image_id متاحاً، يمكن استخدام hash لـ original_url.
