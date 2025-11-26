import requests
from typing import List, Dict, Any, Optional

SALLA_API_BASE_URL = "https://api.salla.dev/admin/v2"

def get_products_with_images(access_token: str) -> List[Dict[str, Any]]:
    """
    جلب قائمة المنتجات وعناوين URL لصورها من Salla API.
    يتم التعامل مع الترحيل (Pagination) لجلب جميع المنتجات.
    """
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json"
    }
    products_data = []
    next_page_url = f"{SALLA_API_BASE_URL}/products"

    while next_page_url:
        try:
            response = requests.get(next_page_url, headers=headers, timeout=30)
            response.raise_for_status()
            data = response.json()
            
            # استخراج بيانات المنتجات
            for product in data.get("data", []):
                product_id = product.get("id")
                images = product.get("images", [])
                
                for image in images:
                    # نركز على الصور التي لها URL (قد تكون هناك صور بدون URL إذا كانت جديدة)
                    if image.get("url"):
                        products_data.append({
                            "product_id": product_id,
                            "image_id": image.get("id"),
                            "original_url": image["url"]
                        })

            # التحقق من وجود صفحة تالية
            next_page_url = data.get("pagination", {}).get("next")
            
        except requests.RequestException as e:
            print(f"خطأ في جلب المنتجات من Salla: {e}")
            return []
        except Exception as e:
            print(f"خطأ غير متوقع أثناء جلب المنتجات: {e}")
            return []

    return products_data

def upload_optimized_image(access_token: str, product_id: int, image_file_path: str) -> Optional[str]:
    """
    تحميل صورة محسّنة إلى منتج معين في Salla.
    يتم استخدام نقطة النهاية POST /products/{product_id}/images
    """
    url = f"{SALLA_API_BASE_URL}/products/{product_id}/images"
    headers = {
        "Authorization": f"Bearer {access_token}"
        # لا نحدد Content-Type هنا، requests ستقوم بتحديدها كـ multipart/form-data
    }

    try:
        with open(image_file_path, "rb") as f:
            files = {
                "image": (image_file_path, f, "image/webp") # نفترض أننا نحول إلى WebP
            }
            
            # يمكن إضافة معلمة "is_main" إذا أردنا جعلها الصورة الرئيسية
            # data = {"is_main": 1} 

            response = requests.post(url, headers=headers, files=files, timeout=60)
            response.raise_for_status()
            data = response.json()
            
            # التحقق من نجاح الرفع والحصول على رابط الصورة الجديدة
            if data.get("status") == 200 and data.get("data"):
                new_image_url = data["data"].get("url")
                return new_image_url
            
            print(f"فشل الرفع لـ product_id {product_id}. الاستجابة: {data}")
            return None

    except requests.RequestException as e:
        print(f"خطأ في رفع الصورة إلى Salla: {e}")
        return None
    except FileNotFoundError:
        print(f"ملف الصورة غير موجود: {image_file_path}")
        return None
    except Exception as e:
        print(f"خطأ غير متوقع أثناء رفع الصورة: {e}")
        return None

# ملاحظة: يمكن إضافة وظيفة لحذف الصورة الأصلية إذا لزم الأمر، لكن الرفع الجديد عادةً ما يضيفها.
# لتجنب تكرار الصور، يجب أن نستخدم نقطة نهاية تحديث الصورة إذا كانت متاحة أو حذف الصورة الأصلية أولاً.
# في الوقت الحالي، سنعتمد على إضافة الصورة المحسّنة.
